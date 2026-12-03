// record.js — превращает HTML-презентацию в MP4: листает слайды и записывает экран.
//
//   node record.js deck.html out.mp4 [--hold 4] [--size 1920x1080] [--slides 7] [--key ArrowRight]
//
// Работает с starter/deck.html и explorer/styles.html (листаются стрелкой →).
// Playwright пишет WebM в реальном времени, затем ffmpeg перекодирует в H.264 MP4 (30 к/с).
// --hold — сколько секунд держать каждый слайд (анимации появления успевают доиграть за ~2.5 с).
const { chromium } = require('playwright');
const { execFileSync } = require('child_process');
const fs = require('fs');
const path = require('path');
const os = require('os');

const args = process.argv.slice(2);
const opt = (k, d) => { const i = args.indexOf('--' + k); return i >= 0 ? args[i + 1] : d; };
const [src, out] = args;
if (!src || !out) { console.error('usage: node record.js deck.html out.mp4 [--hold 4] [--size 1920x1080] [--slides N]'); process.exit(1); }
const hold = Number(opt('hold', 4)) * 1000;
const [W, H] = opt('size', '1920x1080').split('x').map(Number);
const key = opt('key', 'ArrowRight');

(async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'rec-'));
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: W, height: H }, recordVideo: { dir, size: { width: W, height: H } } });
  const page = await ctx.newPage();
  const url = /^https?:/.test(src) ? src : 'file://' + path.resolve(src);
  await page.goto(url);
  await page.addStyleTag({ content: '#ui,#tag,#nav{display:none!important}' }); // кнопки не попадают в кадр
  const n = Number(opt('slides', 0)) || await page.evaluate(() => document.querySelectorAll('.slide').length);
  await page.waitForTimeout(1200 + hold);
  for (let i = 1; i < n; i++) { await page.keyboard.press(key); await page.waitForTimeout(hold); }
  await page.waitForTimeout(800);
  const video = page.video();
  await ctx.close(); await browser.close();
  const webm = await video.path();
  execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-ss', '1.0', '-i', webm, '-r', '30', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', '-movflags', '+faststart', out]);
  fs.rmSync(dir, { recursive: true, force: true });
  console.log(`готово: ${out} (${n} слайдов × ${hold / 1000} с)`);
})();
