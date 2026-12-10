/*
 * Scripted demo video of the dashboard, recorded against the mocked API.
 *
 * Usage:
 *   FFMPEG=/path/to/ffmpeg CHROMIUM_PATH=/path/to/chrome \
 *     node tests/demo-video.cjs [output-dir]
 *
 * Frames come from the Chrome DevTools screencast (only changed frames are
 * sent), so the recording runs at the page's own frame rate. With FFMPEG set,
 * the frames are assembled into demo.mp4 at a constant 30 fps; without it the
 * JPEG frames and frames.ffconcat are left in the output directory.
 */
const fs = require("node:fs");
const path = require("node:path");
const { execFileSync } = require("node:child_process");
const { chromium } = require("playwright");
const { alerts, cameraLocations, mockApi } = require("./demo-harness.cjs");

const frontend = path.resolve(__dirname, "..");
const out = path.resolve(process.argv[2] || path.join(frontend, "demo-video"));
const framesDir = path.join(out, "frames");
fs.rmSync(framesDir, { recursive: true, force: true });
fs.mkdirSync(framesDir, { recursive: true });

const VIEWPORT = { width: 1440, height: 900 };

/* A visible pointer: headless screencasts do not draw the system cursor. */
const CURSOR_SCRIPT = `
  addEventListener("DOMContentLoaded", () => {
    const style = document.createElement("style");
    style.textContent = \`
      #demo-cursor { position: fixed; left: 0; top: 0; z-index: 2147483647; pointer-events: none;
        width: 22px; height: 22px; margin: -3px 0 0 -3px; transition: transform 60ms linear; }
      #demo-cursor svg { filter: drop-shadow(0 2px 3px rgba(0,0,0,.55)); }
      .demo-ripple { position: fixed; z-index: 2147483646; pointer-events: none; width: 44px; height: 44px;
        margin: -22px 0 0 -22px; border-radius: 50%; border: 2px solid rgba(143,240,164,.95);
        animation: demo-ripple 520ms ease-out forwards; }
      @keyframes demo-ripple { from { transform: scale(.3); opacity: 1 } to { transform: scale(1.5); opacity: 0 } }
    \`;
    document.head.appendChild(style);
    const cursor = document.createElement("div");
    cursor.id = "demo-cursor";
    cursor.innerHTML = '<svg width="22" height="22" viewBox="0 0 24 24"><path d="M4 2l15 11.2-6.6.9 3.9 7.4-2.9 1.5-3.9-7.5L4 20z" fill="#fff" stroke="#0b130e" stroke-width="1.4" stroke-linejoin="round"/></svg>';
    document.body.appendChild(cursor);
    addEventListener("mousemove", (e) => { cursor.style.transform = \`translate(\${e.clientX}px, \${e.clientY}px)\`; }, true);
    addEventListener("mousedown", (e) => {
      const ripple = document.createElement("div");
      ripple.className = "demo-ripple";
      ripple.style.left = e.clientX + "px";
      ripple.style.top = e.clientY + "px";
      document.body.appendChild(ripple);
      setTimeout(() => ripple.remove(), 600);
    }, true);
  });
`;

let pointer = { x: VIEWPORT.width / 2, y: VIEWPORT.height / 2 };

async function moveTo(page, x, y, ms = 700) {
  const steps = Math.max(8, Math.round(ms / 16));
  const from = { ...pointer };
  for (let i = 1; i <= steps; i++) {
    const t = i / steps;
    const e = t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
    await page.mouse.move(from.x + (x - from.x) * e, from.y + (y - from.y) * e);
    await page.waitForTimeout(ms / steps);
  }
  pointer = { x, y };
}

async function clickOn(page, locator, ms = 700) {
  await locator.scrollIntoViewIfNeeded();
  const box = await locator.boundingBox();
  await moveTo(page, box.x + box.width / 2, box.y + box.height / 2, ms);
  await page.waitForTimeout(120);
  await page.mouse.down();
  await page.waitForTimeout(70);
  await page.mouse.up();
}

/* Eased window scroll, so scroll-driven scenes play as a visitor sees them. */
async function scrollTo(page, y, ms) {
  await page.evaluate(
    ([target, duration]) =>
      new Promise((resolve) => {
        const start = scrollY;
        const t0 = performance.now();
        const tick = (now) => {
          const t = Math.min(1, (now - t0) / duration);
          const e = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
          scrollTo(0, start + (target - start) * e);
          if (t < 1) requestAnimationFrame(tick);
          else resolve();
        };
        requestAnimationFrame(tick);
      }),
    [y, ms],
  );
}

async function sceneY(page, selector, fraction) {
  return page.evaluate(
    ([sel, f]) => {
      const el = document.querySelector(sel);
      return el.offsetTop + Math.max(0, el.offsetHeight - innerHeight) * f;
    },
    [selector, fraction],
  );
}

async function nav(page, name) {
  const item = page
    .getByRole("navigation", { name: "Main navigation", exact: true })
    .getByRole("button", { name, exact: true });
  await clickOn(page, item, 650);
  await page.getByRole("heading", { name, exact: true, level: 1 }).waitFor();
  await page.waitForTimeout(500);
}

function liveAlert() {
  const base = cameraLocations.COMPUTER_3;
  const now = new Date().toISOString();
  return {
    ...alerts[0],
    id: "live-1",
    incident_id: "live-1",
    camera_id: "COMPUTER_3",
    threat_level: "CRITICAL",
    modality: "Fused",
    detections: [
      { label: "person", confidence: 0.93, kind: "object" },
      { label: "Gunshot, gunfire", confidence: 0.88, kind: "audio" },
    ],
    label: "person",
    confidence: 0.93,
    max_confidence: 0.93,
    timestamp: now,
    first_seen: now,
    last_seen: now,
    resolved: false,
    location: { lat: base.lat - 0.0008, lng: base.lng + 0.0006 },
    image_url: "/api/alerts/demo-1/image",
    image_kind: "trail",
    suspicion_level: "CRITICAL",
    suspicion_score: 0.94,
    suspicion_reasons: [
      "Person detected after dark on the eastern corridor",
      "Gunshot heard 0.6 s after the sighting",
      "No ranger tag or permit active for this zone",
    ],
    authorization_status: "UNAUTHORIZED",
  };
}

(async () => {
  const { createServer } = await import("vite");
  const server = await createServer({ root: frontend, logLevel: "error", server: { host: "127.0.0.1", port: 0 } });
  await server.listen();
  const url = `http://127.0.0.1:${server.httpServer.address().port}`;
  const browser = await chromium.launch(
    process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {},
  );
  const frames = [];
  const errors = [];
  try {
    const context = await browser.newContext({ viewport: VIEWPORT, deviceScaleFactor: 1, reducedMotion: "no-preference" });
    await context.addInitScript(CURSOR_SCRIPT);
    const page = await context.newPage();
    page.on("pageerror", (e) => errors.push(e.message));
    let socket = null;
    await mockApi(page, { onSocket: (ws) => (socket = ws) });

    // Warm up before recording so the video opens on a painted hero.
    await page.goto(url);
    await page.getByRole("button", { name: "Enter Sentinel" }).first().waitFor({ timeout: 90000 });
    await page.mouse.move(pointer.x, pointer.y);
    await page.waitForTimeout(1500);

    const cdp = await context.newCDPSession(page);
    cdp.on("Page.screencastFrame", async ({ data, metadata, sessionId }) => {
      const file = path.join(framesDir, `${String(frames.length).padStart(5, "0")}.jpg`);
      fs.writeFileSync(file, Buffer.from(data, "base64"));
      frames.push({ file, t: metadata.timestamp });
      await cdp.send("Page.screencastFrameAck", { sessionId }).catch(() => {});
    });
    await cdp.send("Page.startScreencast", { format: "jpeg", quality: 92, everyNthFrame: 1 });

    // 1. Landing: the hero answers the pointer, then the scenes play on scroll.
    await page.waitForTimeout(500);
    await moveTo(page, 1040, 400, 1100);
    await scrollTo(page, await sceneY(page, ".lx-aperture", 0.85), 2800);
    await page.waitForTimeout(400);
    await scrollTo(page, await sceneY(page, ".lx-lens", 0.45), 1800);
    await moveTo(page, 560, 420, 900);
    await moveTo(page, 900, 460, 1100);
    await moveTo(page, 720, 400, 800);
    await scrollTo(page, await sceneY(page, ".lx-lens", 0.97), 1800);
    await page.waitForTimeout(1600);
    await scrollTo(page, await sceneY(page, ".lx-fusion", 0.9), 2400);
    await page.waitForTimeout(700);
    await scrollTo(page, await sceneY(page, ".lx-pipeline", 0.95), 2600);
    await scrollTo(page, await sceneY(page, ".lx-close", 0.9), 2200);
    await page.waitForTimeout(500);

    // 2. Into the command center.
    await clickOn(page, page.locator(".lx-close").getByRole("button", { name: /Enter Sentinel/ }).first(), 800);
    await page.getByRole("heading", { name: "Dashboard", exact: true, level: 1 }).waitFor();
    await page.waitForTimeout(1300);

    // 3. A live incident arrives over the alert WebSocket.
    await moveTo(page, 1000, 330, 700);
    socket?.send(JSON.stringify({ type: "NEW_ALERT", event_id: "evt-live-1", payload: liveAlert() }));
    await page.waitForTimeout(2200);

    // 4. Open its evidence.
    await clickOn(page, page.locator(".telemetry-card").first(), 800);
    await page.getByRole("dialog").waitFor();
    await page.waitForTimeout(2200);
    await page.keyboard.press("Escape");
    await page.waitForTimeout(500);

    // 5. Threat log with an explanation of the decision.
    await nav(page, "Threat Alerts");
    await page.locator(".glass-panel").first().waitFor();
    await page.waitForTimeout(400);
    await clickOn(page, page.getByRole("button", { name: /Explain Decision/ }).first(), 800);
    await page.waitForTimeout(2000);
    await page.keyboard.press("Escape");
    await page.waitForTimeout(300);

    // 6. Reserve map: locate a gunshot from arrival times at three nodes.
    await nav(page, "Reserve Map");
    await page.locator(".leaflet-tile-loaded").first().waitFor({ timeout: 8000 }).catch(() => {});
    await page.waitForTimeout(600);
    await clickOn(page, page.getByRole("button", { name: "Acoustic triangulation" }), 700);
    await page.waitForTimeout(500);
    const map = page.locator(".sentinel-map");
    await map.scrollIntoViewIfNeeded();
    const box = await map.boundingBox();
    await moveTo(page, box.x + box.width * 0.55, box.y + box.height * 0.55, 900);
    await page.mouse.down();
    await page.mouse.up();
    await page.waitForTimeout(2600);

    // 7. Camera hub: vision and audio fused into one incident.
    await nav(page, "Camera Hub");
    await page.waitForTimeout(400);
    const fusion = await page.evaluate(() => {
      const el = document.querySelector(".live-row");
      return el ? el.getBoundingClientRect().top + scrollY - 90 : 600;
    });
    await scrollTo(page, fusion, 1600);
    await moveTo(page, 560, 560, 700);
    await page.waitForTimeout(1800);

    // 8. Analytics.
    await nav(page, "Analytics");
    await page.waitForTimeout(2600);

    await cdp.send("Page.stopScreencast");
    await page.waitForTimeout(300);
    await context.close();
  } finally {
    await browser.close();
    await server.close();
  }

  // Concat list: each frame lasts until the next one arrived.
  const lines = ["ffconcat version 1.0"];
  frames.forEach((f, i) => {
    const next = frames[i + 1]?.t ?? f.t + 1 / 30;
    lines.push(`file '${path.basename(f.file)}'`, `duration ${Math.max(0.001, next - f.t).toFixed(4)}`);
  });
  lines.push(`file '${path.basename(frames.at(-1).file)}'`);
  const list = path.join(framesDir, "frames.ffconcat");
  fs.writeFileSync(list, lines.join("\n"));
  const seconds = frames.at(-1).t - frames[0].t;
  console.log(`${frames.length} frames over ${seconds.toFixed(1)} s`);

  if (process.env.FFMPEG) {
    const mp4 = path.join(out, "demo.mp4");
    execFileSync(process.env.FFMPEG, [
      "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", list,
      "-vf", "fps=30,scale=1440:900:flags=lanczos", "-c:v", "libx264", "-preset", "slow",
      "-crf", "21", "-pix_fmt", "yuv420p", "-movflags", "+faststart", mp4,
    ]);
    console.log(`Video written to ${mp4}`);
  }
  if (errors.length) {
    console.error("Page errors:\n" + errors.join("\n"));
    process.exitCode = 1;
  }
})();
