import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright-core');

const QA_DIR = process.env.QA_OUT_DIR || path.join(tmpdir(), 'feline-atlas-qa');
mkdirSync(QA_DIR, { recursive: true });

const URL = process.env.QA_URL || 'http://localhost:3098';
const CHROME_PATH =
  process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe';

const browser = await chromium.launch({
  executablePath: CHROME_PATH,
  headless: true,
  args: ['--no-sandbox', '--disable-gpu'],
});

const context = await browser.newContext({
  viewport: { width: 390, height: 844 },
  deviceScaleFactor: 2,
  hasTouch: true,
  isMobile: true,
});

const page = await context.newPage();

const consoleErrors = [];
const pageErrors = [];
const failedRequests = [];

page.on('console', (msg) => {
  if (msg.type() === 'error') consoleErrors.push(msg.text());
});
page.on('pageerror', (err) => pageErrors.push(err.message));
page.on('response', (res) => {
  if (res.status() >= 400 && !res.url().includes('favicon')) {
    failedRequests.push(`${res.status()} ${res.url()}`);
  }
});

async function assertCleanLayout(label) {
  const audit = await page.evaluate(() => {
    const imgs = Array.from(document.querySelectorAll('img')).filter((img) => {
      const style = window.getComputedStyle(img);
      return style.display !== 'none' && style.visibility !== 'hidden' && img.offsetParent !== null;
    });
    const broken = imgs
      .filter((img) => !img.complete || img.naturalWidth === 0)
      .map((img) => img.getAttribute('src'));
    return {
      overflow: document.documentElement.scrollWidth - window.innerWidth,
      visibleImgCount: imgs.length,
      broken,
    };
  });
  console.log(`[${label}] imgs=${audit.visibleImgCount}, overflow=${audit.overflow}px, broken=${audit.broken.length}`);
  assert.equal(audit.broken.length, 0, `[${label}] Broken images: ${audit.broken.join(', ')}`);
  assert.ok(audit.overflow <= 1, `[${label}] Horizontal overflow: ${audit.overflow}px`);
}

// 1. Initial Canvas Room Screen — wait 1.4s so sprites load and cat starts walking!
await page.goto(URL, { waitUntil: 'networkidle' });
await page.waitForTimeout(1400);
await assertCleanLayout('01-canvas-room');
await page.screenshot({ path: path.join(QA_DIR, '01-canvas-room.png') });

// Verify canvas actually drew non-blank pixels AND changes frame-to-frame (true animation!)
const animDiff = await page.evaluate(async () => {
  const c = document.querySelector('canvas');
  if (!c) return { ok: false, reason: 'no canvas' };
  const s1 = c.toDataURL('image/png');
  await new Promise((r) => setTimeout(r, 700));
  const s2 = c.toDataURL('image/png');
  return { ok: s1.length > 5000 && s1 !== s2, len1: s1.length, changed: s1 !== s2 };
});
console.log('Canvas live animation proof:', JSON.stringify(animDiff));
assert.equal(animDiff.ok, true, 'Canvas must actively animate frame-to-frame!');

// 2. Tap Decor -> Buy Box (10) & Cat Bed (14) -> Capture Canvas Decorate Mode -> Tap Done -> Watch Mochi sleep in bed!
await page.getByRole('button', { name: /Decor/i }).first().click();
await page.waitForTimeout(350);
await page.screenshot({ path: path.join(QA_DIR, '02-decorate-canvas.png') });

await page.getByRole('button', { name: /Box/i }).click();
await page.waitForTimeout(200);
await page.getByRole('button', { name: /Cat Bed/i }).click();
await page.waitForTimeout(250);

// Drag the Sakura Cat Bed directly on the unified Canvas!
const roomCanvas = page.locator('section canvas').first();
const rBox = await roomCanvas.boundingBox();
assert.ok(rBox, 'Room canvas should exist');
await page.mouse.move(rBox.x + rBox.width * 0.46, rBox.y + rBox.height * 0.74);
await page.mouse.down();
await page.mouse.move(rBox.x + rBox.width * 0.50, rBox.y + rBox.height * 0.70, { steps: 6 });
await page.mouse.up();
await page.waitForTimeout(200);

await page.getByRole('button', { name: /^Done$/i }).click();
await page.waitForTimeout(2000);
await page.screenshot({ path: path.join(QA_DIR, '03-cat-sleeping-in-bed.png') });

// 3. Tap Feed -> Capture Mochi actively eating with the new eating tongue-lapping sprite!
await page.getByRole('button', { name: /Feed/i }).first().click();
await page.waitForTimeout(1600);
await page.screenshot({ path: path.join(QA_DIR, '04-cat-eating-animated.png') });

// 4. Test Live Laser Mode with glowing trail!
await page.getByRole('button', { name: /^Laser$/i }).click();
await page.waitForTimeout(200);
await page.mouse.move(rBox.x + rBox.width * 0.22, rBox.y + rBox.height * 0.75);
await page.mouse.down();
await page.mouse.move(rBox.x + rBox.width * 0.68, rBox.y + rBox.height * 0.64, { steps: 16 });
await page.waitForTimeout(250);
await page.screenshot({ path: path.join(QA_DIR, '05-laser-chase-trail.png') });
await page.mouse.up();
await page.getByRole('button', { name: /^Stop$/i }).click();
await page.waitForTimeout(250);

// 5. Switch to Clean Rainy Tokyo Night? Or open Room Shop to verify all 4 clean rooms!
await page.getByRole('button', { name: /^Room$/i }).first().click();
await page.waitForTimeout(350);
await assertCleanLayout('06-room-themes');
await page.screenshot({ path: path.join(QA_DIR, '06-room-themes.png') });
await page.getByRole('button', { name: /Close room shop/i }).click();
await page.waitForTimeout(250);

// 6. Open Cat Studio to inspect 4-frame animated preview + AI uploader + Bond/Mementos!
await page.locator('header button').first().click();
await page.waitForTimeout(400);
await assertCleanLayout('07-cat-studio');
await page.screenshot({ path: path.join(QA_DIR, '07-cat-studio.png') });
await page.getByRole('button', { name: /Close cat studio/i }).click();
await page.waitForTimeout(250);

// 7. Open Taiyaki Catch & play briefly!
await page.getByRole('button', { name: /Play/i }).first().click();
await page.waitForTimeout(300);
await page.getByRole('button', { name: /Start 25s Round/i }).click();
await page.waitForTimeout(1300);
const gameCanvas = page.locator('dialog canvas');
const gBox = await gameCanvas.boundingBox();
if (gBox) {
  await page.mouse.move(gBox.x + gBox.width * 0.25, gBox.y + gBox.height * 0.7);
  await page.mouse.down();
  await page.mouse.move(gBox.x + gBox.width * 0.75, gBox.y + gBox.height * 0.7, { steps: 12 });
  await page.mouse.up();
}
await page.waitForTimeout(250);
await page.screenshot({ path: path.join(QA_DIR, '08-minigame-animated.png') });
await page.getByRole('button', { name: /Close mini-game/i }).click();
await page.waitForTimeout(250);

// 8. Check Decode, Checkup, Bowls tabs quickly
for (const tabName of ['Decode', 'Checkup', 'Bowls']) {
  await page.getByRole('tab', { name: tabName }).click();
  await page.waitForTimeout(250);
  await assertCleanLayout(tabName);
}

await browser.close();

console.log('Console errors:', consoleErrors);
console.log('Page errors:', pageErrors);
console.log('Failed requests:', failedRequests);

assert.equal(consoleErrors.length, 0, `Console errors: ${consoleErrors.join('; ')}`);
assert.equal(pageErrors.length, 0, `Page errors: ${pageErrors.join('; ')}`);
assert.equal(failedRequests.length, 0, `Failed requests: ${failedRequests.join('; ')}`);
console.log('ALL V2 CANVAS E2E VISUAL QA CHECKS PASSED!');
