// node study/innovations/render.js  →  tablica-A5.pdf (A5, 6 страниц, поля под дырокол зеркальные)
const { chromium } = require('playwright');
const path = require('path');
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage();
  await p.goto('file://' + path.join(__dirname, 'table.html'));
  await p.pdf({ path: path.join(__dirname, 'tablica-A5.pdf'), preferCSSPageSize: true, printBackground: true });
  await b.close();
})();
