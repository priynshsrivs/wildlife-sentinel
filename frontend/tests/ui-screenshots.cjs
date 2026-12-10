/*
 * Demo screenshots with a mocked API: no backend, model weights or camera needed.
 * Usage: node tests/ui-screenshots.cjs [output-dir]
 *        README=1 node tests/ui-screenshots.cjs ../docs/media   (curated README set)
 * The mocked API and fixtures live in demo-harness.cjs; the alert
 * WebSocket is accepted locally, so each page renders in its "live" state.
 */
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const frontend = path.resolve(__dirname, "..");
const out = path.resolve(process.argv[2] || path.join(frontend, "screenshots"));
fs.mkdirSync(out, { recursive: true });

const { enter, go, mockApi, openApp } = require("./demo-harness.cjs");

async function readme(browser, url) {
  const shot = (page, name) => page.screenshot({ path: path.join(out, `${name}.png`) });
  // Landing scenes with motion on, as a visitor sees them.
  const landing = await browser.newPage({ viewport: { width: 1440, height: 900 }, reducedMotion: "no-preference" });
  await mockApi(landing);
  await enter(landing, url);
  await shot(landing, "landing-hero");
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
