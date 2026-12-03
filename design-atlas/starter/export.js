// export.js — HTML-презентация → PNG каждого слайда → PPTX (через to_pptx.py).
//
//   node export.js deck.html out/            # PNG 1920×1080 в out/01.png, 02.png…
//   python3 to_pptx.py out/ deck.pptx        # каждый PNG — слайд на весь экран (16:9)
//
// Слайд снимается, когда отыграли анимации появления (--wait, по умолчанию 3.5 с).
// Текст в PPTX не редактируется, зато выглядит везде одинаково — так сдают «дизайн-версию».
// Редактируемую версию собирают отдельно (python-pptx / skill pptx) по тем же токенам.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const args = process.argv.slice(2);
const opt = (k, d) => { const i = args.indexOf('--' + k); return i >= 0 ? args[i + 1] : d; };
const [src, outDir] = args;
if (!src || !outDir) { console.error('usage: node export.js deck.html out/ [--wait 3.5] [--key ArrowRight]'); process.exit(1); }
const wait = Number(opt('wait', 3.5)) * 1000;

(async () => {
  fs.mkdirSync(outDir, { recursive: true });
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1.5 });
  const url = /^https?:/.test(src) ? src : 'file://' + path.resolve(src);
  await page.goto(url);
  await page.addStyleTag({ content: '#ui,#tag,#nav{display:none!important}' });
  const n = await page.evaluate(() => document.querySelectorAll('.slide').length);
  for (let i = 0; i < n; i++) {
    if (i) await page.keyboard.press(opt('key', 'ArrowRight'));
    await page.waitForTimeout(wait);
    await page.screenshot({ path: path.join(outDir, String(i + 1).padStart(2, '0') + '.png') });
  }
  await browser.close();
  console.log(`${n} слайдов → ${outDir}`);
})();
