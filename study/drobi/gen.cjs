// Лист «Сокращение дробей» на А4 с местом под решение: node gen.cjs → PDF и PNG
const { chromium } = require('playwright');
const f = s => { const [a, b] = s.split('/'); return `<span class="f"><i>${a}</i><i>${b}</i></span>`; };
const R = `2/4 3/9 5/10 6/9 4/6 3/6
10/15 12/16 12/20 9/27 16/36 11/33
25/45 28/77 21/105 29/87 26/39 20/65
36/81 35/95 33/72 38/94 39/169 32/64
51/170 72/342 81/207 144/180 200/360 155/225
348/924 132/286 204/432 729/999 625/1000 632/744
525/700 864/2592 832/1872 1440/3168 1155/2871 1134/1260`.split('\n').map(r => r.split(' '));
const L = 'Ы24/50 Л5/20 Р8/26 Г18/27 И17/51 Ш16/32 Й20/35 А35/49 Н2/12 У21/70 Х6/15 О33/55 Д15/27 К16/36'.split(' ');
const rows = (from, to, c) => `<div class="g" style="grid-template-columns:repeat(${c},1fr)">` + R.slice(from, to).map((r, k) =>
  r.map((x, j) => `<div class="c${j < c && k ? ' top' : ''}"><b>${j ? '' : from + k + 1 + ')'}</b>${f(x)} =</div>`).join('')).join('') + '</div>';
const tab = s => { const a = s.split(' '); return `<table style="width:${a.length * 17.5}mm"><tr>${a.map(x => `<td>${f(x)}</td>`).join('')}</tr><tr>${'<td class="e"></td>'.repeat(a.length)}</tr></table>`; };
const html = `<meta charset="utf8"><style>@page{size:A4;margin:0}*{box-sizing:border-box}body{margin:0;font:13pt "DejaVu Sans",sans-serif;color:#000}
.p{width:210mm;height:297mm;padding:12mm 14mm 10mm;display:flex;flex-direction:column;break-after:page;overflow:hidden}.p:last-child{break-after:auto}
h1{font-size:16pt;text-align:center;margin:0 0 4mm}h2{font-size:13pt;font-weight:400;margin:0 0 4mm;line-height:1.35}
.g{flex:1;display:grid;grid-auto-rows:1fr}.c{display:flex;align-items:flex-start;gap:2mm;line-height:11.5mm;padding-top:3mm}.top{border-top:.25mm solid #bbb}
.c b{width:7mm;font-weight:400}.f{display:inline-flex;flex-direction:column;text-align:center;line-height:1.15;vertical-align:middle;font-size:14pt}
i{font-style:normal;padding:.5mm 1mm}i+i{border-top:.35mm solid #000}
table{border-collapse:collapse;margin-top:4mm}td{border:.3mm solid #000;text-align:center;padding:1mm;width:17.5mm}.e{height:11mm}</style>
<div class="p"><h1>Сокращение дробей</h1><h2>1. Сократи дроби.</h2>${rows(0, 4, 3)}</div>
<div class="p">${rows(4, 7, 2)}</div>
<div class="p"><h2>2. Сократи дроби, и ты узнаешь, какого «доктора» можно поселить у себя в аквариуме.</h2>
<div class="g" style="grid-template-columns:1fr 1fr">${L.map(x => `<div class="c"><b>${x[0]}</b>${f(x.slice(1))} =</div>`).join('')}</div>
${tab('1/2 3/5 4/9 3/5 1/4 5/7 5/9 1/6 12/25 4/7')}${tab('2/5 1/3 4/13 3/10 4/13 2/3')}</div>`;
(async () => {
  const b = await chromium.launch(), p = await b.newPage({ viewport: { width: 794, height: 1123 }, deviceScaleFactor: 3 });
  await p.setContent(html);
  await p.pdf({ path: __dirname + '/drobi-A4.pdf', preferCSSPageSize: true, printBackground: true });
  const s = await p.$$('.p');
  for (let i = 0; i < s.length; i++) await s[i].screenshot({ path: `${__dirname}/drobi-A4-${i + 1}.png` });
  await b.close();
})();
