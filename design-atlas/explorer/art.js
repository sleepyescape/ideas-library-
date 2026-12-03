// art.js — иллюстрации для вкладок «Идеи» (IDEA_ART по коду I01…) и «Приёмы» (THEME_ART по теме).
// Один язык рисунка: бумага, тушь, один акцент. SVG 320×180, лёгкая анимация классами .ia-*.
(() => {
const P = '#f3efe6', K = '#1d1d1b', A = '#e8552b', B = '#2f5bd3', Y = '#f2c94c', G = '#b9b4a8', W = '#ffffff';
const svg = (body, bg = P) => `<svg viewBox="0 0 320 180" xmlns="http://www.w3.org/2000/svg" role="img" aria-hidden="true" style="display:block;width:100%;height:100%"><rect width="320" height="180" fill="${bg}"/>${body}</svg>`;
const r = (x, y, w, h, f = 'none', s = K, rx = 0, sw = 2, cls = '') => `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${rx}" fill="${f}" stroke="${s}" stroke-width="${sw}"${cls ? ` class="${cls}"` : ''}/>`;
const c = (x, y, rad, f = 'none', s = K, sw = 2, cls = '') => `<circle cx="${x}" cy="${y}" r="${rad}" fill="${f}" stroke="${s}" stroke-width="${sw}"${cls ? ` class="${cls}"` : ''}/>`;
const l = (x1, y1, x2, y2, s = K, sw = 2, extra = '') => `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${s}" stroke-width="${sw}" stroke-linecap="round" ${extra}/>`;
const p = (d, f = 'none', s = K, sw = 2, cls = '') => `<path d="${d}" fill="${f}" stroke="${s}" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round"${cls ? ` class="${cls}"` : ''}/>`;
const t = (x, y, s, size = 14, f = K, w = 700, anchor = 'start', cls = '') => `<text x="${x}" y="${y}" font-family="Onest,Inter,system-ui,sans-serif" font-size="${size}" font-weight="${w}" fill="${f}" text-anchor="${anchor}"${cls ? ` class="${cls}"` : ''}>${s}</text>`;
const lines = (x, y, w, n, gap = 10, s = G) => Array.from({ length: n }, (_, i) => l(x, y + i * gap, x + w * (i % 3 === 2 ? .6 : 1), y + i * gap, s, 3)).join('');
const person = (x, y, f = K, sc = 1) => `<g transform="translate(${x} ${y}) scale(${sc})" fill="${f}"><circle cx="0" cy="-14" r="5"/><path d="M-7 10 v-12 a7 7 0 0 1 14 0 v12z"/></g>`;

const css = `
.ia-blink{animation:ia-blink 1.6s steps(2) infinite}
.ia-grow{transform-box:fill-box;transform-origin:50% 100%;animation:ia-grow 2.4s cubic-bezier(.2,.8,.2,1) infinite}
.ia-slide{animation:ia-slide 3s ease-in-out infinite alternate}
.ia-spin{transform-box:fill-box;transform-origin:center;animation:ia-spin 6s linear infinite}
.ia-float{animation:ia-float 2.6s ease-in-out infinite alternate}
.ia-draw{stroke-dasharray:400;stroke-dashoffset:400;animation:ia-draw 2.8s ease-out infinite}
.ia-fade{animation:ia-fade 2.4s ease-in-out infinite alternate}
@keyframes ia-blink{50%{opacity:0}}
@keyframes ia-grow{0%{transform:scaleY(.1)}40%,100%{transform:scaleY(1)}}
@keyframes ia-slide{to{transform:translateX(26px)}}
@keyframes ia-spin{to{transform:rotate(360deg)}}
@keyframes ia-float{to{transform:translateY(-6px)}}
@keyframes ia-draw{60%,100%{stroke-dashoffset:0}}
@keyframes ia-fade{from{opacity:.15}to{opacity:1}}
@media (prefers-reduced-motion:reduce){[class^="ia-"],[class*=" ia-"]{animation:none!important;stroke-dashoffset:0!important}}`;
const st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);

const IDEA = {
 // экран продукта: окно браузера с поисковой строкой
 I01: svg(r(40, 22, 240, 140, W, K, 10) + l(40, 44, 280, 44) + c(54, 33, 3, A, 'none') + c(64, 33, 3, Y, 'none') + c(74, 33, 3, G, 'none') +
   r(64, 60, 192, 26, P, K, 13) + c(80, 73, 6) + l(84, 77, 88, 81) + t(96, 78, 'где учиться дизайну', 12, K, 500) + l(212, 66, 212, 80, A, 2, 'class="ia-blink"') +
   r(64, 98, 92, 52, A, 'none', 6) + r(164, 98, 92, 22, G, 'none', 6) + r(164, 126, 92, 24, Y, 'none', 6)),
 // чек
 I02: svg(p('M110 10 h100 v150 l-10 8 -10 -8 -10 8 -10 -8 -10 8 -10 -8 -10 8 -10 -8 -10 8 -10 -8z', W) + t(160, 32, 'ЧЕК № 2026', 11, K, 700, 'middle') +
   lines(122, 48, 76, 5, 11) + l(122, 108, 198, 108, K, 1, 'stroke-dasharray="3 3"') + t(122, 126, 'ИТОГО', 12) + t(198, 126, '29,6', 14, A, 800, 'end') +
   r(142, 134, 36, 18, 'none', K, 0, 1.5) + l(146, 138, 146, 148) + l(152, 138, 152, 148) + l(158, 138, 158, 148) + l(166, 138, 166, 148) + l(172, 138, 172, 148)),
 // посадочный талон
 I03: svg(r(30, 40, 260, 100, W, K, 10) + l(220, 40, 220, 140, K, 2, 'stroke-dasharray="4 5"') + t(48, 70, 'MOW', 26, K, 800) + t(156, 70, 'RES', 26, K, 800) +
   p('M118 62 h26 m-8 -6 l8 6 -8 6', 'none', A, 3) + t(48, 90, 'проблема', 10, K, 500) + t(156, 90, 'результат', 10, K, 500) +
   t(48, 124, 'ВЫХОД 7 · МЕСТО 1A', 11, K, 600) + t(255, 80, '1A', 22, A, 800, 'middle') + t(255, 104, 'посадка', 9, K, 500, 'middle')),
 // медицинская карта
 I04: svg(r(70, 16, 180, 150, W, K, 4) + r(140, 8, 40, 16, G, K, 3) + t(86, 48, 'ДИАГНОЗ', 12) + lines(86, 60, 120, 3, 10) +
   p('M86 120 h30 l8 -22 10 40 10 -30 8 12 h40', 'none', A, 2.5, 'ia-draw') + r(86, 138, 60, 18, 'none', A, 3, 1.5) + t(116, 151, 'рецепт', 10, A, 700, 'middle')),
 // досье с нитками
 I05: svg(r(0, 0, 320, 180, '#c9a77c', 'none') + r(30, 24, 70, 54, W, K, 0, 2) + r(150, 18, 60, 70, W, K) + r(232, 40, 60, 50, W, K) + r(70, 104, 90, 56, W, K) + r(196, 112, 80, 48, W, K) +
   l(65, 30, 180, 24, A, 1.5) + l(180, 24, 262, 46, A, 1.5) + l(65, 30, 115, 110, A, 1.5) + l(262, 46, 236, 118, A, 1.5) + [65, 180, 262, 115, 236].map((x, i) => c(x, [30, 24, 46, 110, 118][i], 4, A, 'none')).join('') +
   `<g transform="rotate(-12 236 136)">${r(196, 122, 84, 26, 'none', A, 3, 2.5)}${t(238, 141, 'РЕШЕНО', 14, A, 800, 'middle')}</g>`),
 // меню ресторана
 I06: svg(r(90, 12, 140, 156, W, K, 2) + t(160, 38, 'МЕНЮ', 16, K, 800, 'middle') + l(120, 46, 200, 46, K, 1) +
   [62, 86, 110].map((y, i) => t(104, y, ['Охват', 'Конверсия', 'Выручка'][i], 11, K, 500) + l(160, y - 3, 190, y - 3, G, 1, 'stroke-dasharray="1 3"') + t(216, y, ['12к', '8%', '3,1'][i], 11, K, 700, 'end')).join('') +
   r(104, 126, 112, 28, Y, 'none', 4) + t(160, 144, '★ шеф рекомендует', 11, K, 700, 'middle')),
 // IKEA-инструкция
 I07: svg(r(40, 70, 60, 40, W) + r(140, 50, 40, 60, W) + p('M100 90 q20 -30 40 -10', 'none', A, 2, 'ia-draw') + p('M134 80 l6 0 0 -6', 'none', A, 2) + t(70, 128, 'A', 16, K, 800, 'middle') + t(160, 128, 'B', 16, K, 800, 'middle') +
   person(240, 112, K, 1.6) + c(268, 60, 14, W) + t(268, 66, '?', 18, K, 800, 'middle') + t(20, 30, '1', 22, K, 800)),
 // переписка
 I08: svg(r(100, 6, 120, 168, W, K, 16) + r(110, 28, 72, 22, G, 'none', 10) + r(138, 58, 72, 22, B, 'none', 10) + r(110, 88, 60, 22, G, 'none', 10) +
   r(130, 118, 80, 22, B, 'none', 10, 'ia-fade') + p('M116 158 h88', 'none', G, 3) + c(206, 158, 6, A, 'none')),
 // тетрадь в клетку
 I09: svg(`<defs><pattern id="ia-g" width="10" height="10" patternUnits="userSpaceOnUse"><path d="M10 0H0V10" fill="none" stroke="#c7d4e8" stroke-width="1"/></pattern></defs>` + r(0, 0, 320, 180, 'url(#ia-g)', 'none') + l(60, 0, 60, 180, A, 1.5) +
   t(80, 50, 'Задача: 2 + 2 =', 16, B, 500) + t(80, 86, 'Ответ: 4 кафе', 16, B, 500) + p('M228 70 c10 20 30 20 40 -14', 'none', A, 3, 'ia-draw') + t(250, 130, '5', 40, A, 700, 'middle')),
 // кассета
 I10: svg(r(50, 30, 220, 120, K, 'none', 10) + r(70, 44, 180, 50, Y, 'none', 4) + t(84, 64, 'A · ТРЕК 01', 12, K, 700) + lines(84, 76, 140, 1) +
   r(96, 100, 128, 34, P, 'none', 16) + `<g class="ia-spin">${c(122, 117, 11, W, K)}${l(122, 106, 122, 128)}${l(111, 117, 133, 117)}</g>` + `<g class="ia-spin">${c(198, 117, 11, W, K)}${l(198, 106, 198, 128)}${l(187, 117, 209, 117)}</g>`),
 // изометрический город
 I11: svg(p('M160 150 L60 100 L160 50 L260 100 Z', '#e6dfd0') + [[120, 92, 30, A], [170, 82, 44, W], [200, 104, 24, W], [140, 110, 20, W]].map(([x, y, h, f]) =>
   p(`M${x} ${y} l20 -10 l20 10 v-${h} l-20 -10 l-20 10z`, f) + p(`M${x} ${y - h} l20 -10 l20 10 l-20 10z`, W) + l(x + 20, y + 10 - h, x + 20, y + 10)).join('') + c(100, 100, 7, '#7db26b', 'none') + c(232, 96, 6, '#7db26b', 'none')),
 // бесконечный холст
 I12: svg(r(14, 20, 70, 44, W) + r(120, 16, 70, 44, W) + r(230, 30, 70, 44, W) + r(60, 110, 70, 44, W) + r(190, 116, 70, 44, W) +
   p('M84 42 C100 40 104 38 120 38 M190 38 C210 40 220 50 230 52 M150 60 C140 90 120 100 110 110 M265 74 C260 92 240 104 230 116', 'none', G, 1.5) +
   r(112, 8, 86, 60, 'none', A, 4, 3, 'ia-slide')),
 // лифт
 I13: svg(r(100, 20, 120, 150, '#d9d4c8') + r(120, 54, 40, 116, G, K, 0, 2, '') + r(160, 54, 40, 116, G, K) + l(160, 54, 160, 170) +
   r(130, 28, 60, 18, K, 'none', 3) + t(160, 42, '▲ 7', 13, Y, 800, 'middle', 'ia-blink') + c(236, 100, 6, W) + c(236, 120, 6, A, K)),
 // разрез
 I14: svg(p('M80 160 V80 L160 30 L240 80 V160 Z', W) + p('M160 30 L240 80 V160 H160 Z', '#efe6d6') + l(160, 30, 160, 160, A, 2, 'stroke-dasharray="5 4"') +
   r(172, 92, 24, 22, Y, K) + r(206, 120, 22, 40, G, K) + r(172, 128, 24, 32, B, K) + [[184, 103, 1], [217, 140, 2], [184, 144, 3]].map(([x, y, n]) => c(x, y, 8, A, 'none') + t(x, y + 4, n, 10, W, 800, 'middle')).join('')),
 // метро
 I15: svg(p('M30 130 H120 Q140 130 150 110 L190 50 H290', 'none', A, 6) + p('M100 30 Q140 60 150 110 L170 160', 'none', B, 6) +
   [[30, 130], [80, 130], [190, 50], [240, 50], [290, 50]].map(([x, y]) => c(x, y, 6, W, K, 3)).join('') + c(150, 110, 9, W, K, 3) +
   t(150, 140, 'пересадка', 11, K, 600, 'start') + c(30, 130, 4, A, 'none', 0, 'ia-blink')),
 // один кадр по столу
 I16: svg(p('M0 120 L320 110 V180 H0Z', '#d8c7aa', 'none') + r(40, 96, 40, 30, W) + c(140, 110, 16, W) + c(140, 110, 8, '#7a5233', 'none') + r(200, 92, 60, 36, Y) +
   `<g class="ia-slide">${p('M20 40 h34 l10 -8 v28 l-10 -8 h-34z', K, 'none')}${l(54, 48, 110, 92, A, 1.5, 'stroke-dasharray="3 4"')}</g>`),
 // микро → макро
 I17: svg([10, 22, 40, 64].map((s, i) => r(160 - s, 90 - s * .56, s * 2, s * 1.12, 'none', i === 3 ? A : K, 2, 2)).join('') + c(160, 90, 4, A, 'none') +
   t(160, 176, '×10 · ×10 · ×10', 12, K, 600, 'middle')),
 // одна огромная цифра
 I18: svg(t(160, 128, '59', 120, K, 900, 'middle') + t(160, 160, 'миллионов капучино', 13, A, 700, 'middle'), W),
 // данные как предметы (кубики сахара)
 I19: svg([[60, 3], [110, 5], [160, 2], [210, 7], [260, 4]].map(([x, n], i) => Array.from({ length: n }, (_, k) => r(x - 16, 150 - (k + 1) * 16, 32, 15, i === 3 ? A : W, K, 2, 1.5, i === 3 ? 'ia-grow' : '')).join('')).join('') + l(30, 151, 290, 151)),
 // изотип
 I20: svg(Array.from({ length: 10 }, (_, i) => person(52 + (i % 5) * 54, i < 5 ? 70 : 140, i % 5 < 2 ? A : K, 1.6)).join('')),
 // сравнение с бытовым
 I21: svg(t(30, 70, '29,6 млрд ₽', 26, K, 800) + t(30, 98, '= 59 млн капучино', 15, A, 700) +
   Array.from({ length: 5 }, (_, i) => p(`M${220} ${150 - i * 22} h40 l-4 20 h-32z`, W) + l(260, 140 - i * 22, 268, 140 - i * 22)).join('')),
 // радар
 I22: svg(c(160, 90, 70, 'none', '#3a5', 1.5) + c(160, 90, 46, 'none', '#3a5', 1.5) + c(160, 90, 22, 'none', '#3a5', 1.5) + l(90, 90, 230, 90, '#3a5', 1) + l(160, 20, 160, 160, '#3a5', 1) +
   `<g class="ia-spin" style="transform-origin:160px 90px;transform-box:view-box">${p('M160 90 L160 20 A70 70 0 0 1 214 46 Z', '#3a5', 'none', 0)}</g>` + c(196, 60, 5, A, 'none', 0, 'ia-blink') + c(124, 124, 4, A, 'none', 0, 'ia-blink'), '#0f1a14'),
 // звук данных
 I23: svg(Array.from({ length: 30 }, (_, i) => { const h = 6 + i * 3.4 * (0.6 + 0.4 * Math.abs(Math.sin(i))); return r(20 + i * 9.6, 90 - h / 2, 5, h, i > 24 ? A : K, 'none', 2, 2, 'ia-fade'); }).join('')),
 // манифест
 I24: svg(t(30, 70, 'МЫ НЕ', 40, W, 900) + t(30, 120, 'ДЕЛАЕМ', 40, W, 900) + t(30, 150, 'СКУЧНО.', 26, A, 900, 'start', 'ia-blink'), K),
 // слово-архитектура
 I25: svg(p('M0 140 L320 130 V180 H0Z', '#d9d4c8', 'none') + p('M80 140 V50 h40 v34 h40 V50 h40 v90 h-40 V104 h-40 V140z', W) + p('M200 50 l20 -12 v90 l-20 12', '#e8e2d4') + p('M80 50 l20 -12 h40 l-20 12', '#f5f1e8') +
   r(126, 110, 28, 30, K, 'none') + c(140, 160, 3, A, 'none', 0, 'ia-float')),
 // перечёркнутое
 I26: svg(t(30, 70, 'Студенты не едят', 24, G, 700) + l(26, 62, 240, 62, A, 4, 'class="ia-draw"') + t(30, 130, 'Студенты ищут быстро', 24, K, 800) + p('M30 142 q60 10 210 0', 'none', A, 3)),
 // субтитры
 I27: svg(r(0, 0, 320, 180, '#2b2b2b', 'none') + t(160, 92, 'и тогда мы', 22, '#888', 600, 'middle') + t(160, 128, 'ПОНЯЛИ', 34, Y, 900, 'middle', 'ia-fade') + c(30, 30, 6, A, 'none', 0, 'ia-blink'), K),
 // стол дизайнера
 I28: svg(r(0, 0, 320, 180, '#c9a77c', 'none') + `<g transform="rotate(-6 100 80)">${r(40, 40, 120, 76, W, '#999', 0, 1)}${lines(54, 60, 80, 3)}</g>` + `<g transform="rotate(5 220 100)" class="ia-slide">${r(170, 60, 120, 76, W, '#999', 0, 1)}${r(184, 74, 50, 30, A, 'none')}</g>` +
   r(30, 120, 34, 34, Y, 'none') + c(270, 40, 18, '#7a5233', W, 4)),
 // бумажный театр
 I29: svg(c(220, 50, 22, Y, 'none') + p('M0 120 Q60 70 120 110 T240 100 T320 90 V180 H0Z', '#b0634b', 'none') + p('M0 140 Q80 100 160 136 T320 124 V180 H0Z', '#5a3d4a', 'none') +
   p('M0 0 H60 Q40 90 70 180 H0Z', A, 'none', 0, 'ia-float') + p('M320 0 H260 Q280 90 250 180 H320Z', A, 'none', 0, 'ia-float')),
 // пластилин
 I30: svg(`<ellipse cx="160" cy="150" rx="110" ry="14" fill="#d6cfc0"/>` + `<g class="ia-float">${p('M120 150 q-6 -60 40 -64 q46 4 40 64 z', '#f08a5d', 'none')}${c(146, 104, 6, W, 'none')}${c(174, 104, 6, W, 'none')}${c(147, 105, 3, K, 'none')}${c(175, 105, 3, K, 'none')}${p('M150 124 q10 8 20 0', 'none', K, 3)}</g>` + c(246, 136, 14, '#6fa8dc', 'none') + c(76, 140, 10, Y, 'none')),
 // ризограф-зин
 I31: svg(`<g style="mix-blend-mode:multiply">${c(140, 90, 52, '#ff48b0', 'none')}${c(180, 92, 52, '#0078bf', 'none')}</g>` + t(30, 40, 'ZINE', 28, K, 900) + l(150, 0, 150, 18, G, 3) + l(150, 162, 150, 180, G, 3), '#f6f0e2'),
 // скан руками
 I32: svg(r(0, 0, 320, 180, '#111', 'none') + p('M80 140 C60 90 100 40 150 30 C140 80 130 110 80 140 Z', '#5f8f3e', 'none') + l(82, 138, 146, 34, '#3d6b25', 2) +
   c(220, 100, 34, '#e7b32f', 'none') + c(220, 100, 26, '#f3d36b', 'none') + l(0, 90, 320, 90, '#9cf', 2, 'class="ia-fade"'), '#111'),
 // логотип-маскот
 I33: svg(r(110, 50, 100, 90, A, 'none', 24) + `<g class="ia-blink">${c(142, 86, 8, W, 'none')}${c(178, 86, 8, W, 'none')}</g>` + c(144, 88, 3, K, 'none') + c(180, 88, 3, K, 'none') + p('M146 112 q14 10 28 0', 'none', W, 4) +
   p('M210 100 l40 -20', 'none', K, 4) + p('M244 74 l10 4 -6 8', 'none', K, 3)),
 // голос зрителя
 I34: svg(r(20, 20, 200, 140, W) + t(40, 60, 'Рынок — 29,6 млрд', 15) + lines(40, 80, 150, 4, 12) +
   `<g class="ia-float">${r(190, 108, 116, 52, Y, K, 12)}${t(204, 130, 'А как считали?', 12, K, 700)}${t(204, 148, 'вопрос из зала', 10, K, 500)}</g>`),
 // антипрезентация
 I35: svg(r(14, 30, 130, 90, '#e8eef8', '#88a') + t(30, 64, 'Наша миссия', 14, '#336', 700) + lines(30, 82, 96, 3, 10, '#aac') +
   l(14, 30, 144, 120, A, 4) + l(144, 30, 14, 120, A, 4) + t(236, 104, 'СТОП!', 34, A, 900, 'middle', 'ia-blink'), W),
 // живой прототип
 I36: svg(r(120, 10, 82, 160, K, 'none', 14) + r(126, 22, 70, 136, W, 'none', 6) + r(134, 34, 54, 26, Y, 'none', 4) + r(134, 68, 54, 14, G, 'none', 4) + r(134, 88, 54, 14, G, 'none', 4) +
   r(134, 130, 54, 18, A, 'none', 9) + c(170, 139, 12, 'rgba(0,0,0,.15)', 'none', 0, 'ia-fade') + p('M178 146 l8 22 4 -8 8 4z', W, K, 1.5)),
 // голосование зала
 I37: svg(r(24, 46, 70, 70, W) + [[30, 52], [72, 52], [30, 94]].map(([x, y]) => r(x, y, 16, 16, K, 'none')).join('') + r(54, 74, 8, 8, K, 'none') + r(70, 92, 12, 12, K, 'none') +
   [[130, 70, A], [180, 40, B], [230, 24, Y]].map(([x, h, f]) => r(x, 150 - h, 36, h, f, 'none', 3, 2, 'ia-grow')).join('') + l(120, 151, 280, 151)),
 // до/после
 I38: svg(r(0, 0, 160, 180, '#9a9a9a', 'none') + t(40, 96, 'до', 22, W, 700) + r(160, 0, 160, 180, Y, 'none') + t(240, 96, 'после', 22, K, 800) +
   `<g class="ia-slide">${l(160, 0, 160, 180, W, 4)}${c(160, 90, 14, W, K)}${p('M154 90 l-4 0 M166 90 l4 0', 'none', K, 3)}</g>`),
 // выбери историю
 I39: svg(c(40, 90, 10, K, 'none') + p('M50 90 H120', 'none', K, 3) + p('M120 90 C160 90 160 40 200 40 H280', 'none', A, 3, 'ia-draw') + p('M120 90 C160 90 160 140 200 140 H280', 'none', G, 3) +
   c(280, 40, 8, A, 'none') + c(280, 140, 8, G, 'none') + t(200, 30, 'А', 14, A, 800) + t(200, 162, 'Б', 14, K, 800)),
 // логотип из элементов
 I40: svg([[60, 40, 0], [250, 30, 1], [40, 140, 2], [270, 150, 3], [160, 20, 4]].map(([x, y, i]) => `<g class="ia-float">${i % 2 ? r(x - 8, y - 8, 16, 16, A, 'none', 3) : c(x, y, 8, B, 'none')}${l(x, y, 160, 90, G, 1, 'stroke-dasharray="2 4"')}</g>`).join('') +
   c(160, 90, 30, K, 'none') + t(160, 98, 'Л', 24, W, 900, 'middle')),
 // кольцевой текст
 I41: svg(`<defs><path id="ia-r1" d="M160 90 m-60 0 a60 60 0 1 1 120 0 a60 60 0 1 1 -120 0"/><path id="ia-r2" d="M160 90 m-38 0 a38 38 0 1 1 76 0 a38 38 0 1 1 -76 0"/></defs>` +
   `<g class="ia-spin" style="transform-origin:160px 90px;transform-box:view-box"><text font-family="Onest,sans-serif" font-size="12" font-weight="700" fill="${K}"><textPath href="#ia-r1">ДЕЛАЕМ · ПРОВЕРЯЕМ · ПОКАЗЫВАЕМ · ДЕЛАЕМ · ПРОВЕРЯЕМ ·</textPath></text></g>` +
   `<text font-family="Onest,sans-serif" font-size="10" font-weight="600" fill="${A}"><textPath href="#ia-r2">ИДЕЯ · ДАННЫЕ · ИСТОРИЯ · ИДЕЯ ·</textPath></text>` + c(160, 90, 14, A, 'none')),
 // обратная перемотка
 I42: svg([0, 1, 2, 3].map(i => r(40 + i * 18, 40 + i * 6, 120, 76, i === 3 ? W : '#e2dccf', '#999', 2, 1)).join('') + p('M250 70 l-24 20 24 20z M280 70 l-24 20 24 20z', A, 'none', 0, 'ia-blink')),
 // пустой слайд
 I43: svg(c(160, 90, 5, '#4ade80', 'none', 0, 'ia-blink'), '#0b0b0b'),
};

// иллюстрации тем для «Приёмов», когда у источника нет скриншота
const THEME = {
 'Переходы и смена сцен': svg(r(40, 40, 120, 100, W) + r(160, 40, 120, 100, A, 'none') + `<g class="ia-slide">${l(160, 30, 160, 150, K, 4)}</g>`),
 'Типографика и текст': svg(t(40, 120, 'Аа', 96, K, 900) + t(200, 80, 'Шрифт', 22, A, 700) + lines(200, 100, 80, 4)),
 'Данные и графики': svg([40, 70, 50, 110, 85].map((h, i) => r(56 + i * 44, 150 - h, 30, h, i === 3 ? A : K, 'none', 2, 2, 'ia-grow')).join('') + l(40, 151, 280, 151)),
 '3D, свет, материалы': svg(p('M120 70 l40 -22 40 22 v48 l-40 22 -40 -22z', W) + p('M120 70 l40 22 40 -22 M160 92 v48', 'none') + c(250, 40, 14, Y, 'none') + p('M236 52 l-50 30', 'none', Y, 2, 'class="ia-fade"')),
 'Цвет и палитра': svg([A, Y, B, K, G].map((f, i) => r(30 + i * 54, 40, 50, 100, f, 'none', 4)).join('')),
 'Композиция и сетка': svg([0, 1, 2, 3, 4, 5].map(i => l(40 + i * 48, 20, 40 + i * 48, 160, '#c9c2b2', 1)).join('') + r(40, 30, 140, 70, A, 'none') + r(184, 30, 92, 34, K, 'none') + r(184, 110, 92, 40, G, 'none')),
 'Движение и тайминг': svg(p('M30 150 C110 150 110 30 290 30', 'none', A, 3, 'ia-draw') + l(30, 150, 290, 150, G) + l(30, 30, 30, 150, G) + c(290, 30, 6, A, 'none')),
 'Фото, иллюстрация, фактура': svg(r(40, 30, 150, 110, W) + p('M50 130 l40 -50 30 30 20 -20 40 40z', G, 'none') + c(160, 60, 10, Y, 'none') + `<g transform="rotate(8 230 100)">${r(190, 50, 90, 90, A, 'none')}</g>`),
 'Звук и ритм': svg(Array.from({ length: 24 }, (_, i) => { const h = 10 + 50 * Math.abs(Math.sin(i * .7)); return r(30 + i * 11, 90 - h / 2, 6, h, i % 6 ? K : A, 'none', 3, 2, 'ia-fade'); }).join('')),
 'Сторителлинг и структура': svg([0, 1, 2, 3].map(i => r(24 + i * 74, 60, 60, 44, i === 2 ? A : W)).join('') + p('M84 82 h14 M158 82 h14 M232 82 h14', 'none', K) + t(160, 140, 'завязка → поворот → итог', 12, K, 600, 'middle')),
 'Разное': svg(c(110, 90, 36, A, 'none') + r(150, 54, 72, 72, K, 'none') + p('M240 126 l30 -60 30 60z', Y, 'none')),
};

window.IDEA_ART = IDEA;
window.THEME_ART = THEME;
})();
