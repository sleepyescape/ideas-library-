// HTML-слайды → фон + прозрачные PNG-слои каждого анимированного элемента + layers.json
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const [src, out] = process.argv.slice(2);
const SEL = '.a, [data-words], #s5 .line, #s7 .flow svg, .mark';
(async () => {
  fs.mkdirSync(out, { recursive: true });
  const b = await chromium.launch();
  const page = await b.newPage({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1.5 });
  const meta = [];
  const n = 10;
  for (let i = 1; i <= n; i++) {
    await page.goto('about:blank'); await page.goto('file://' + path.resolve(src) + '#' + i);
    await page.addStyleTag({ content: `#ui,#progress,.grain,.ring,.pulse{display:none!important}.kb{animation:none!important}
      .cap,.cap *{visibility:hidden!important}.cap .show,.cap .show *{visibility:visible!important}
      .cap .show .hideL,.cap .show .hideL *{visibility:hidden!important}
      .capbg{background:transparent!important}.capbg::before,.capbg::after{display:none!important}
      html.tr,html.tr body,html.tr #viewport{background:transparent!important}
      .bgmode .lay,.bgmode .lay *{visibility:hidden!important}` });
    await page.waitForTimeout(5200);
    const info = await page.evaluate(sel => {
      const s = document.querySelector('.slide.on');
      const ls = [...s.querySelectorAll(sel)].filter(e => !e.closest('.mega') || e.classList.contains('mega'));
      return { id: s.id, layers: ls.map((e, k) => {
        e.classList.add('lay'); e.dataset.k = k;
        const cs = getComputedStyle(e);
        let d = parseFloat(cs.getPropertyValue('--d')) || 0;
        let delay = 520 + d * 110, fx = 'rise';
        if (e.matches('[data-words]')) { delay = 450; fx = 'rise'; }
        if (e.matches('.mark')) { delay = 1400; fx = 'wipe'; }
        if (e.matches('#s5 .line')) { delay = 700; fx = 'wipe'; }
        if (e.matches('#s7 .flow svg')) { delay = 800; fx = 'wipe'; }
        if (e.classList.contains('pop')) fx = 'pop';
        if (e.classList.contains('stamp')) fx = 'stamp';
        if (e.classList.contains('left')) fx = 'left';
        if (e.classList.contains('mega')) fx = 'gif';
        let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
        for (const q of [e, ...e.querySelectorAll('*')]) { const r = q.getBoundingClientRect(); if (!r.width || !r.height) continue;
          x0 = Math.min(x0, r.left); y0 = Math.min(y0, r.top); x1 = Math.max(x1, r.right); y1 = Math.max(y1, r.bottom); }
        if (e.classList.contains('mega')) { const r = e.getBoundingClientRect(); x0 = r.left; y0 = r.top; x1 = r.right; y1 = r.bottom; }
        return { k, fx, delay, box: [x0, y0, x1 - x0, y1 - y0] };
      }) };
    }, SEL);
    // фон
    await page.evaluate(() => document.querySelector('.slide.on').classList.add('bgmode'));
    await page.screenshot({ path: `${out}/s${i}_bg.png` });
    await page.evaluate(() => { const s = document.querySelector('.slide.on'); s.classList.remove('bgmode'); s.classList.add('cap', 'capbg'); document.documentElement.classList.add('tr'); });
    for (const L of info.layers) {
      if (L.fx === 'gif') continue;
      await page.evaluate(k => {
        const s = document.querySelector('.slide.on');
        s.querySelectorAll('.show,.hideL').forEach(e => e.classList.remove('show', 'hideL'));
        const e = s.querySelector(`.lay[data-k="${k}"]`); e.classList.add('show');
        e.querySelectorAll('.lay').forEach(c => c.classList.add('hideL'));
      }, L.k);
      const [x, y, w, h] = L.box, m = 50;
      const x0 = Math.max(0, x - m), y0 = Math.max(0, y - m), x1 = Math.min(1280, x + w + m), y1 = Math.min(720, y + h + m);
      L.clip = [x0, y0, x1 - x0, y1 - y0];
      L.file = `s${i}_l${L.k}.png`;
      await page.screenshot({ path: `${out}/${L.file}`, omitBackground: true, clip: { x: x0, y: y0, width: x1 - x0, height: y1 - y0 } });
    }
    await page.evaluate(() => { document.querySelector('.slide.on').classList.remove('cap', 'capbg'); document.documentElement.classList.remove('tr'); });
    meta.push(info);
    console.log(i, info.id, info.layers.length);
  }
  fs.writeFileSync(`${out}/layers.json`, JSON.stringify(meta, null, 1));
  await b.close();
})();
