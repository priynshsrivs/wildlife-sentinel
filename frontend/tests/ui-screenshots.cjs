/*
 * Demo screenshots with a mocked API: no backend, model weights or camera needed.
 * Usage: node tests/ui-screenshots.cjs [output-dir]
 *        README=1 node tests/ui-screenshots.cjs ../docs/media   (curated README set)
 * Every /api/* call is answered from the fixtures below and the alert
 * WebSocket is accepted locally, so each page renders in its "live" state.
 */
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const frontend = path.resolve(__dirname, "..");
const repository = path.resolve(frontend, "..");
const out = path.resolve(process.argv[2] || path.join(frontend, "screenshots"));
fs.mkdirSync(out, { recursive: true });

const now = Date.now();
const ago = (minutes) => new Date(now - minutes * 60000).toISOString();
const person = fs.readFileSync(
  path.join(repository, "ai_service/test_samples/poachers/person.jpg"),
);
const elephant = fs.readFileSync(
  path.join(repository, "ai_service/test_samples/wildlife/elephant.jpg"),
);
// Real outputs of ai_service.association and the bounded TDOA solver,
// generated once from the project's own code.
const fusion = JSON.parse(fs.readFileSync(path.join(__dirname, "fixtures/fusion.json"), "utf8"));
const localize = JSON.parse(fs.readFileSync(path.join(__dirname, "fixtures/localize.json"), "utf8"));

const alertSpecs = [
  ["CRITICAL", "COMPUTER_1", "Fused", ["person", 0.94, "object"], ["Chainsaw", 0.81, "audio"], 4, false, "person"],
  ["HIGH", "COMPUTER_3", "Vision", ["car", 0.88, "object"], null, 19, false, "person"],
  ["HIGH", "ACOUSTIC_EDGE_SENSOR_01", "Acoustic", ["Gunshot, gunfire", 0.77, "audio"], null, 42, false, null],
  ["MONITORED", "COMPUTER_2", "Vision", ["elephant", 0.92, "species"], null, 63, false, "elephant"],
  ["MEDIUM", "COMPUTER_1", "Vision", ["person", 0.58, "object"], null, 95, true, "person"],
  ["MONITORED", "COMPUTER_2", "Vision", ["elephant", 0.89, "species"], null, 140, true, "elephant"],
  ["MONITORED", "CAM_MANUAL_FEED", "Vision", ["zebra", 0.84, "species"], null, 210, true, null],
  ["CRITICAL", "COMPUTER_3", "Fused", ["person", 0.91, "object"], ["Gunshot, gunfire", 0.86, "audio"], 320, true, "person"],
  ["MONITORED", "COMPUTER_1", "Vision", ["bird", 0.71, "species"], null, 400, true, null],
];
const cameraLocations = {
  COMPUTER_1: { lat: 12.9735, lng: 79.1585 },
  COMPUTER_2: { lat: 12.9642, lng: 79.1512 },
  COMPUTER_3: { lat: 12.9698, lng: 79.166 },
};
const alerts = alertSpecs.map(
  ([level, camera, modality, first, second, minutes, resolved, image], i) => {
    const detections = [first, second].filter(Boolean).map(([label, confidence, kind]) => ({ label, confidence, kind }));
    const base = cameraLocations[camera] || { lat: 12.9698, lng: 79.1559 };
    return {
      id: `demo-${i + 1}`,
      incident_id: `demo-${i + 1}`,
      threat_level: level,
      camera_id: camera,
      modality,
      detections,
      label: detections[0].label,
      confidence: detections[0].confidence,
      max_confidence: Math.max(...detections.map((d) => d.confidence)),
      timestamp: ago(minutes),
      first_seen: ago(minutes + 2),
      last_seen: ago(minutes),
      resolved,
      location: { lat: base.lat + (i % 3) * 0.0012, lng: base.lng - (i % 2) * 0.0011 },
      image_url: image ? `/api/alerts/demo-${i + 1}/image` : null,
      image_kind: image,
      dispatch_status: ["CRITICAL", "HIGH"].includes(level) ? "sent" : null,
      model_versions: { vision: "yolo-3df4ada6", audio: "yamnet-672af6e1", risk: "fusion-2" },
    };
  },
);
// Fields the suspicion engine adds to live alerts (not stored in /api/alerts).
// LEGACY=1 drops every new-feature field to check the fallbacks.
const legacy = process.env.LEGACY === "1";
if (!legacy)
  Object.assign(alerts[0], {
    suspicion_level: "CRITICAL",
    suspicion_score: 0.91,
    suspicion_reasons: [
      "Person detected at night inside the core zone",
      "Chainsaw heard within 5 s of the sighting",
      "No ranger tag or permit active for this zone",
    ],
    authorization_status: "UNAUTHORIZED",
  });
const suspicion = [
  { sensor_id: "COMPUTER_1", zone: "core", suspicion: 0.91, suspicion_level: "CRITICAL", authorization_factor: 1,
    authorization: { status: "UNAUTHORIZED", rationale: "No tag or permit", explained_by: [] },
    audio_wake: { awake: true, threshold: 0.5, remaining_seconds: 22, trigger_label: "Chainsaw", trigger_confidence: 0.81 },
    policy: { level: "ESCALATE", model: "yolov8x", input_size: 1280, fps: 5, rationale: ["Suspicion critical"] } },
  { sensor_id: "COMPUTER_3", zone: "buffer", suspicion: 0.48, suspicion_level: "MEDIUM", authorization_factor: 0.6,
    authorization: { status: "PARTIAL", rationale: "One of two people tagged", explained_by: ["ranger-07"] },
    audio_wake: { awake: false, threshold: 0.5, remaining_seconds: 0 },
    policy: { level: "WATCH", model: "yolov8s", input_size: 640, fps: 3, rationale: ["Vehicle seen recently"] } },
  { sensor_id: "COMPUTER_2", zone: "river", suspicion: 0.12, suspicion_level: "LOW", authorization_factor: 0,
    authorization: { status: "NO_HUMANS", rationale: "Only wildlife", explained_by: [] },
    audio_wake: { awake: false, threshold: 0.5, remaining_seconds: 0 },
    policy: { level: "SCAN", model: "yolov8n", input_size: 416, fps: 1, rationale: ["Quiet"] } },
];
const count = (fn) => alerts.filter(fn).length;
const stats = {
  total_events: alerts.length,
  critical_intrusions: count((a) => a.threat_level === "CRITICAL"),
  high_threats: count((a) => a.threat_level === "HIGH"),
  wildlife_sightings: count((a) => a.threat_level === "MONITORED"),
  active_camera_nodes: 3,
  total_camera_nodes: 7,
  dispatch: { sent: 4, pending: 0, failed: 0 },
};
const hours = [0, 0, 1, 2, 0, 1, 3, 2, 1, 0, 2, 4, 3, 1, 2, 0, 1, 3, 5, 6, 4, 3, 2, 1];
const analytics = {
  species_distribution: { elephant: 6, zebra: 3, bird: 4, deer: 2 },
  threat_object_distribution: { person: 4, car: 2 },
  audio_event_distribution: { Chainsaw: 2, "Gunshot, gunfire": 2 },
  threat_severity_distribution: { CRITICAL: 2, HIGH: 2, MEDIUM: 1, MONITORED: 4 },
  modality_distribution: { Vision: 6, Fused: 2, Acoustic: 1 },
  hourly_trend: hours.map((intrusions, h) => ({ hour: String(h).padStart(2, "0"), intrusions })),
  most_frequent_target: "elephant",
};
const camera = (id, name, status, extra = {}) => ({
  id, name, status, location: cameraLocations[id], fps: status === "ONLINE" ? 5 : 0,
  inference_latency_ms: status === "ONLINE" ? 182 : 0, dropped_frames: 0,
  activity_mode: "IDLE", battery_pct: null, signal_dbm: null, stream_configured: true, ...extra,
});
const cameras = [
  camera("COMPUTER_1", "North Outpost", "ONLINE", { activity_mode: "MOTION", inference_latency_ms: 214 }),
  camera("COMPUTER_2", "South River", "ONLINE"),
  camera("COMPUTER_3", "East Corridor", "DEGRADED", { fps: 2, inference_latency_ms: 390, dropped_frames: 14 }),
  { id: "LAPTOP_WEBCAM_EDGE", name: "Browser Camera", status: "UNKNOWN", fps: 0, inference_latency_ms: 0, dropped_frames: 0, activity_mode: "IDLE", stream_configured: false },
  { id: "CAM_MANUAL_FEED", name: "Image Upload", status: "ONLINE", fps: 0, inference_latency_ms: 0, dropped_frames: 0, activity_mode: "IDLE", stream_configured: false },
  { id: "CAM_VIDEO_CCTV", name: "Video Upload", status: "UNKNOWN", fps: 0, inference_latency_ms: 0, dropped_frames: 0, activity_mode: "IDLE", stream_configured: false },
  { id: "ACOUSTIC_EDGE_SENSOR_01", name: "Audio Upload", status: "ONLINE", fps: 0, inference_latency_ms: 0, dropped_frames: 0, activity_mode: "IDLE", stream_configured: false },
];
const settings = {
  confidence_threshold: 0.45,
  geofence_core_radius_m: 800,
  response_speed_kmh: 25,
  ranger_hq: { name: "Ranger Station", lat: 12.97, lng: 79.155 },
  remote_streams: { COMPUTER_2: true },
  available_streams: ["COMPUTER_1", "COMPUTER_2", "COMPUTER_3"],
  discord_webhook_configured: true,
};

async function mockApi(page) {
  await page.routeWebSocket(/\/ws\/alerts/, () => {});
  await page.route((u) => u.pathname === "/health", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ status: "ready", vision_ready: true, vision_model_version: "yolo-3df4ada6", service: "backend",
      ...(legacy ? {} : { compute_mode: "ESCALATE", compute_mode_reason: "North Outpost: person and chainsaw, no authorization" }) }) }),
  );
  await page.route((u) => u.pathname.startsWith("/api/"), async (route) => {
    const url = new URL(route.request().url());
    const p = url.pathname.replace(/^.*?\/api/, "");
    const json = (body) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    const image = p.match(/^\/alerts\/(demo-\d+)\/image$/);
    if (image) {
      const alert = alerts.find((a) => a.id === image[1]);
      return route.fulfill({ status: 200, contentType: "image/jpeg", body: alert?.image_kind === "elephant" ? elephant : person });
    }
    if (p.startsWith("/cameras/") && p.endsWith("/frame"))
      return route.fulfill({ status: 200, contentType: "image/jpeg", body: p.includes("COMPUTER_2") ? elephant : person });
    if (p.startsWith("/fusion/recent")) return json(fusion);
    switch (p) {
      case "/auth/me": return json({ role: "admin", open_access: true });
      case "/fusion/recent": return json(fusion);
      case "/localize/simulate": return json(localize);
      case "/auth/ws-ticket": return json({ ticket: "demo-ticket", expires_in: 30 });
      case "/alerts": return json(alerts);
      case "/stats": return json(stats);
      case "/analytics": return json(analytics);
      case "/cameras": return json(cameras);
      case "/settings": return json(settings);
      case "/suspicion":
        return legacy ? route.fulfill({ status: 404, body: "" }) : json(suspicion);
      default: return json({});
    }
  });
}

async function enter(page, url) {
  await page.goto(url);
  await page.getByRole("button", { name: "Enter Sentinel" }).first().waitFor({ timeout: 90000 });
  await page.waitForTimeout(1200);
}

async function openApp(page) {
  await page.getByRole("button", { name: "Enter Sentinel" }).first().click();
  await page.getByRole("heading", { name: "Dashboard", exact: true, level: 1 }).waitFor();
  await page.waitForTimeout(1500);
}

async function go(page, name, mobile) {
  if (mobile) {
    await page.getByRole("button", { name: "Open navigation", exact: true }).click();
    await page.waitForTimeout(300);
  }
  await page.getByRole("navigation", { name: "Main navigation", exact: true }).getByRole("button", { name, exact: true }).click();
  await page.getByRole("heading", { name, exact: true, level: 1 }).waitFor();
  await page.waitForTimeout(name === "Reserve Map" ? 2500 : 1200);
}

/* Scroll so a sticky section sits at a given fraction of its travel. */
async function scrollScene(page, selector, fraction) {
  await page.evaluate(([sel, f]) => {
    const el = document.querySelector(sel);
    window.scrollTo(0, el.offsetTop + (el.offsetHeight - window.innerHeight) * f);
  }, [selector, fraction]);
  await page.waitForTimeout(1200);
}

async function readme(browser, url) {
  const shot = (page, name) => page.screenshot({ path: path.join(out, `${name}.png`) });
  // Landing scenes with motion on, as a visitor sees them.
  const landing = await browser.newPage({ viewport: { width: 1440, height: 900 }, reducedMotion: "no-preference" });
  await mockApi(landing);
  await enter(landing, url);
  await shot(landing, "landing-hero");
  await scrollScene(landing, ".lx-lens", 0.97);
  await shot(landing, "landing-lens-alert");
  await landing.close();

  const app = await browser.newPage({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce" });
  await mockApi(app);
  await enter(app, url);
  await openApp(app);
  await shot(app, "dashboard");
  await go(app, "Camera Hub");
  await app.locator(".live-row").scrollIntoViewIfNeeded();
  await app.waitForTimeout(1500);
  await shot(app, "camera-hub-fusion");
  await go(app, "Reserve Map");
  await app.getByRole("button", { name: "Acoustic triangulation" }).click();
  await app.waitForTimeout(400);
  const map = app.locator(".sentinel-map");
  await map.scrollIntoViewIfNeeded();
  const box = await map.boundingBox();
  await app.mouse.click(box.x + box.width * 0.55, box.y + box.height * 0.55);
  await app.waitForTimeout(3000);
  await shot(app, "map-triangulation");
  await go(app, "Threat Alerts");
  await shot(app, "threat-alerts");
  await go(app, "Analytics");
  await shot(app, "analytics");
  await app.close();

  const phone = await browser.newPage({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, reducedMotion: "no-preference", isMobile: true, hasTouch: true });
  await mockApi(phone);
  await enter(phone, url);
  await shot(phone, "mobile-landing");
  await openApp(phone);
  await shot(phone, "mobile-dashboard");
  await phone.close();
}

(async () => {
  const { createServer } = await import("vite");
  const server = await createServer({ root: frontend, logLevel: "error", server: { host: "127.0.0.1", port: 0 } });
  await server.listen();
  const url = `http://127.0.0.1:${server.httpServer.address().port}`;
  const browser = await chromium.launch(
    process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {},
  );
  const errors = [];
  try {
    if (process.env.README === "1") {
      await readme(browser, url);
    } else {
      for (const viewport of [{ width: 1440, height: 900, tag: "desktop" }, { width: 390, height: 844, tag: "mobile" }]) {
        const page = await browser.newPage({ viewport, deviceScaleFactor: Number(process.env.SCALE || 1), reducedMotion: "reduce" });
        page.on("pageerror", (e) => errors.push(`${viewport.tag}: ${e.message}`));
        await mockApi(page);
        await enter(page, url);
        await page.screenshot({ path: path.join(out, `${viewport.tag}-01-landing.png`) });
        await openApp(page);
        const mobile = viewport.width <= 900;
        const pages = mobile
          ? ["Dashboard", "Threat Alerts"]
          : ["Dashboard", "Camera Hub", "Live Monitoring", "Threat Alerts", "Reserve Map", "Analytics", "Camera Network", "Settings"];
        for (const [i, name] of pages.entries()) {
          if (i > 0) await go(page, name, mobile);
          const file = `${viewport.tag}-${String(i + 2).padStart(2, "0")}-${name.toLowerCase().replace(/\s+/g, "-")}.png`;
          await page.screenshot({ path: path.join(out, file), fullPage: !mobile });
          if (name === "Dashboard" && !mobile) {
            await page.locator(".telemetry-card").first().click();
            await page.getByRole("dialog").waitFor();
            await page.waitForTimeout(900);
            await page.screenshot({ path: path.join(out, `${viewport.tag}-02b-incident-details.png`) });
            await page.keyboard.press("Escape");
            await page.waitForTimeout(400);
          }
        }
        await page.close();
      }
    }
  } finally {
    await browser.close();
    await server.close();
  }
  if (errors.length) {
    console.error("Page errors:\n" + errors.join("\n"));
    process.exitCode = 1;
  }
  console.log(`Screenshots written to ${out}`);
})();
