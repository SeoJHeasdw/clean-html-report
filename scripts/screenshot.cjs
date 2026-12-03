// Usage: node scripts/screenshot.cjs out.png page.html [--width 1280] [--scale 1] [--dark] [--height N]
// Requires Playwright (npm i -D playwright && npx playwright install chromium).
const { chromium } = require("playwright");
const path = require("path");

(async () => {
  const args = process.argv.slice(2);
  const opt = (name, def) => {
    const i = args.indexOf(name);
    return i >= 0 ? args[i + 1] : def;
  };
  const [out, page] = args;
  const width = parseInt(opt("--width", "1280"), 10);
  const scale = parseFloat(opt("--scale", "1"));
  const height = opt("--height", null);
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width, height: 900 }, deviceScaleFactor: scale });
  const p = await ctx.newPage();
  const errors = [];
  p.on("pageerror", (e) => errors.push(String(e)));
  p.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  await p.goto("file://" + path.resolve(page));
  await p.waitForTimeout(300);
  await p.addStyleTag({ content: ".toolbar{display:none!important}" });
  if (height) {
    await p.screenshot({ path: out, clip: { x: 0, y: 0, width, height: parseInt(height, 10) } });
  } else {
    await p.screenshot({ path: out, fullPage: true });
  }
  await browser.close();
  if (errors.length) { console.error("page errors:\n" + errors.join("\n")); process.exit(2); }
})();
