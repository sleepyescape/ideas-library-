#!/usr/bin/env node
/*
 * slop_check — «оценщик вкуса»: открывает страницу в браузере, меряет вычисленные стили
 * и находит признаки шаблонного ИИ-дизайна. Печатает балл 0–100, список проблем с советами
 * и делает скриншоты (десктоп 1440 и телефон 390) для визуальной критики.
 *
 *   node slop_check.cjs page.html [-o outdir] [--json]
 *   node slop_check.cjs https://example.com -o shots
 *
 * Балл — не истина, а сигнал: финальное решение — по скриншотам и рубрике из SKILL.md.
 */
const path = require("path");
const fs = require("fs");
let playwright;
try { playwright = require("playwright"); } catch (e) {
  console.error("Нужен Playwright: npm i playwright (в облаке Claude уже есть)"); process.exit(2);
}

const args = process.argv.slice(2);
if (!args.length) { console.error("usage: slop_check.cjs <file.html|url> [-o outdir] [--json]"); process.exit(2); }
const target = args[0];
const outdir = args.includes("-o") ? args[args.indexOf("-o") + 1] : "slop_out";
const asJson = args.includes("--json");
const url = /^https?:/.test(target) ? target : "file://" + path.resolve(target);

// Шаблонные фразы (рус/англ). Каждая — «пустое слово» вместо конкретики.
const CLICHES = [
  "unlock", "empower", "seamless", "revolutioni", "next-level", "next level", "elevate", "supercharge",
  "game-chang", "cutting-edge", "cutting edge", "harness the power", "in today's", "take your", "to the next",
  "effortless", "all-in-one", "boost your", "transform your", "lorem ipsum", "get started today", "why choose us",
  "раскрой", "раскройте", "революц", "инновацион", "бесшовн", "экосистем", "синерги", "уникальн", "в один клик",
  "новый уровень", "на новый уровень", "мощн", "современные решения", "индивидуальный подход", "команда профессионалов",
  "почему выбирают нас", "мы предлагаем", "широкий спектр", "высочайш", "лучшие специалисты", "под ключ",
];

(async () => {
  const browser = await playwright.chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  await page.goto(url, { waitUntil: "networkidle", timeout: 45000 }).catch(() => {});
  await page.waitForTimeout(600);

  const m = await page.evaluate((CLICHES) => {
    const els = [...document.querySelectorAll("body *")].filter(e => {
      const r = e.getBoundingClientRect(); const cs = getComputedStyle(e);
      return r.width > 0 && r.height > 0 && cs.visibility !== "hidden" && cs.display !== "none";
    });
    const textEls = els.filter(e => [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim().length > 1));
    const fam = {}, sizes = {}, colors = {}, radii = {}, weights = {};
    let centered = 0, gradients = 0, purpleGrad = 0, gradText = 0, glass = 0, glow = 0, shadows = 0;
    let boxes = 0, bigRadius = 0;
    const hue = (r, g, b) => { r /= 255; g /= 255; b /= 255; const mx = Math.max(r, g, b), mn = Math.min(r, g, b), d = mx - mn;
      if (d < 0.08) return -1; let h = mx === r ? ((g - b) / d) % 6 : mx === g ? (b - r) / d + 2 : (r - g) / d + 4; h *= 60; return h < 0 ? h + 360 : h; };
    const rgbs = s => [...s.matchAll(/rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)/g)].map(x => [+x[1], +x[2], +x[3]]);
    for (const e of textEls) {
      const cs = getComputedStyle(e);
      const f = cs.fontFamily.split(",")[0].replace(/["']/g, "").trim().toLowerCase();
      const len = e.textContent.trim().length;
      fam[f] = (fam[f] || 0) + len;
      sizes[Math.round(parseFloat(cs.fontSize))] = (sizes[Math.round(parseFloat(cs.fontSize))] || 0) + len;
      weights[cs.fontWeight] = 1;
      colors[cs.color] = 1;
      if (cs.textAlign === "center" && len > 20) centered += len;
      if (cs.backgroundClip === "text" || cs.webkitBackgroundClip === "text") gradText++;
    }
    for (const e of els) {
      const cs = getComputedStyle(e); const r = e.getBoundingClientRect();
      const bg = cs.backgroundImage || "";
      if (bg.includes("gradient")) {
        gradients++;
        const hs = rgbs(bg).map(c => hue(...c)).filter(h => h >= 0);
        if (hs.some(h => h >= 220 && h <= 300) && hs.length >= 2 && (Math.max(...hs) - Math.min(...hs) > 25)) purpleGrad++;
      }
      if ((cs.backdropFilter && cs.backdropFilter !== "none") || (cs.webkitBackdropFilter && cs.webkitBackdropFilter !== "none")) glass++;
      if (cs.boxShadow && cs.boxShadow !== "none") {
        shadows++;
        const blur = [...cs.boxShadow.matchAll(/(\d+)px\s+(\d+)px\s+(\d+)px/g)].map(x => +x[3]);
        const cols = rgbs(cs.boxShadow).filter(c => hue(...c) >= 0);
        if (blur.some(b => b >= 30) && cols.length) glow++;
      }
      if (r.width > 120 && r.height > 60 && (cs.backgroundColor !== "rgba(0, 0, 0, 0)" || cs.borderStyle !== "none" || cs.boxShadow !== "none")) {
        boxes++;
        const rad = Math.round(parseFloat(cs.borderTopLeftRadius) || 0);
        radii[rad] = (radii[rad] || 0) + 1;
        if (rad >= 16) bigRadius++;
      }
    }
    // «три одинаковые карточки»: родитель с 3–4 детьми одинаковой структуры (иконка/эмодзи + заголовок + абзац)
    let cardRows = 0;
    for (const p of els) {
      const kids = [...p.children];
      if (kids.length < 3 || kids.length > 6) continue;
      const sig = kids.map(k => [...k.querySelectorAll("*")].map(x => x.tagName).join(",").slice(0, 80));
      const same = sig.every(s => s === sig[0]) && sig[0].length > 0;
      const hasHead = kids.every(k => k.querySelector("h2,h3,h4,strong"));
      const r0 = kids[0].getBoundingClientRect(), r1 = kids[1].getBoundingClientRect();
      if (same && hasHead && Math.abs(r0.top - r1.top) < 4 && Math.abs(r0.width - r1.width) < 4) cardRows++;
    }
    const text = document.body.innerText;
    const low = text.toLowerCase();
    const cliches = CLICHES.filter(c => low.includes(c));
    const emoji = (text.match(/\p{Extended_Pictographic}/gu) || []).length;
    const heads = [...document.querySelectorAll("h1,h2,h3")];
    const emojiHeads = heads.filter(h => /\p{Extended_Pictographic}/u.test(h.textContent)).length;
    const h1 = document.querySelector("h1");
    const h1cs = h1 ? getComputedStyle(h1) : null;
    const bodySize = Object.entries(sizes).sort((a, b) => b[1] - a[1])[0];
    const sections = [...document.querySelectorAll("section, main > div, body > div > div")].slice(0, 20)
      .map(s => { const c = getComputedStyle(s); return c.paddingTop + "/" + c.paddingBottom + "/" + c.textAlign; });
    const imgs = [...document.images].filter(i => i.getBoundingClientRect().width > 80);
    const svgs = [...document.querySelectorAll("svg")].filter(s => s.getBoundingClientRect().width > 120).length;
    const buttons = [...document.querySelectorAll("a,button")].map(b => b.textContent.trim().toLowerCase()).filter(t => t && t.length < 30);
    const btnDup = buttons.length - new Set(buttons).size;
    const totalLen = Object.values(fam).reduce((a, b) => a + b, 0) || 1;
    return {
      families: Object.fromEntries(Object.entries(fam).map(([k, v]) => [k, +(v / totalLen).toFixed(2)])),
      sizeCount: Object.keys(sizes).length, sizes: Object.keys(sizes).map(Number).sort((a, b) => a - b),
      bodySize: bodySize ? +bodySize[0] : 16, h1Size: h1cs ? parseFloat(h1cs.fontSize) : 0, h1Center: h1cs ? h1cs.textAlign === "center" : false,
      weights: Object.keys(weights).length, colorCount: Object.keys(colors).length,
      centeredShare: +(centered / totalLen).toFixed(2), gradients, purpleGrad, gradText, glass, glow, shadows,
      boxes, bigRadiusShare: boxes ? +(bigRadius / boxes).toFixed(2) : 0, radii,
      cardRows, cliches, emoji, emojiHeads, sectionsSame: sections.length > 3 && new Set(sections).size <= 2,
      images: imgs.length, bigSvgs: svgs, btnDup, words: text.split(/\s+/).length,
    };
  }, CLICHES);

  // ---- штрафы: каждый — признак, почему он выдаёт шаблон, и что делать
  const issues = [];
  const pen = (n, what, fix) => issues.push({ n, what, fix });
  const fams = Object.keys(m.families);
  const generic = ["inter", "roboto", "arial", "helvetica", "system-ui", "-apple-system", "segoe ui", "open sans", "poppins", "montserrat", "sans-serif", "times new roman"];
  if (fams.every(f => generic.includes(f))) pen(12, `Только «дефолтные» шрифты (${fams.join(", ")})`, "Подбери шрифт из характера предмета: акцидентный для заголовков + рабочий для текста (design-atlas/fonts.md)");
  if (fams.length > 3) pen(6, `Шрифтов ${fams.length} — разнобой`, "1–2 семейства, иерархия весом и размером");
  if (m.sizeCount > 10) pen(6, `${m.sizeCount} разных размеров шрифта — нет шкалы`, "Модульная шкала (1.25–1.5), 5–7 ступеней");
  if (m.h1Size && m.h1Size / m.bodySize < 2.6) pen(8, `Заголовок всего в ${(m.h1Size / m.bodySize).toFixed(1)}× крупнее текста — плоская иерархия`, "Контраст масштаба: H1 ≥ 3–6× основного текста, или наоборот — тихий заголовок и громкий образ");
  if (m.centeredShare > 0.5) pen(10, `${Math.round(m.centeredShare * 100)}% текста по центру`, "Выравнивание по левому краю и модульная сетка; центр — только для 1–2 акцентов");
  if (m.h1Center && m.centeredShare > 0.3) pen(3, "Герой-блок «всё по центру» — самая частая шаблонная композиция", "Асимметрия: текст в 5–7 колонках, образ/фото рядом или под обрез");
  if (m.purpleGrad) pen(14, `Фиолетово-синие градиенты: ${m.purpleGrad}`, "Палитра из материала темы; плоский цвет или реальная фотография");
  else if (m.gradients > 3) pen(6, `Градиентов: ${m.gradients}`, "Градиент — только если он есть в предмете (небо, металл, свет)");
  if (m.gradText) pen(8, "Градиентный текст", "Цвет текста один; акцент — размером, весом, курсивом или подчёркиванием");
  if (m.glass) pen(8, `Стекло (backdrop-filter): ${m.glass}`, "Убрать матовое стекло; плашки — сплошным цветом или линией");
  if (m.glow) pen(8, `Цветное «свечение» теней: ${m.glow}`, "Тень — нейтральная, короткая, контактная, или вовсе без теней");
  if (m.boxes > 6 && m.bigRadiusShare > 0.6) pen(8, `${Math.round(m.bigRadiusShare * 100)}% блоков со скруглением ≥16px — «пухлые карточки»`, "Одно решение по углам: 0, 2–4px или одно большое для одного типа блоков");
  if (m.cardRows >= 2) pen(12, `Ряды одинаковых карточек: ${m.cardRows}`, "Разная композиция у секций: список с номерами, таблица, крупная цифра, фото с подписью, цитата");
  else if (m.cardRows === 1) pen(5, "Ряд одинаковых карточек «иконка + заголовок + текст»", "Если это действительно 3 пункта — сделай их разными по весу или в виде нумерованного списка");
  if (m.cliches.length) pen(Math.min(16, 4 * m.cliches.length), `Пустые слова: ${m.cliches.join(", ")}`, "Конкретика: глагол + цифра + имя («печём с 6:30, 14 видов хлеба»)");
  if (m.emojiHeads) pen(8, `Эмодзи в заголовках: ${m.emojiHeads}`, "Без эмодзи; если нужен знак — своя иконка в стиле страницы или цифра");
  else if (m.emoji > 3) pen(5, `Эмодзи в тексте: ${m.emoji}`, "Эмодзи как иконки читаются как заполнитель");
  if (m.sectionsSame) pen(5, "Все секции с одинаковыми отступами и выравниванием — монотонный ритм", "Меняй плотность: плотная секция → воздух → полноэкранный образ");
  if (m.images === 0 && m.bigSvgs === 0) pen(6, "Нет ни одного изображения", "Реальные фото предмета, скриншоты продукта, своя иллюстрация");
  if (m.btnDup > 2) pen(3, `Повторы кнопок: ${m.btnDup}`, "Одна главная кнопка с конкретным действием («Записаться на четверг»)");
  if (m.colorCount > 12) pen(4, `${m.colorCount} цветов текста`, "Палитра: 1 основной, 1 нейтральный, 1 акцент (60/30/10)");

  const score = Math.max(0, 100 - issues.reduce((a, b) => a + b.n, 0));

  fs.mkdirSync(outdir, { recursive: true });
  await page.screenshot({ path: path.join(outdir, "desktop.png"), fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(300);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 2);
  if (overflow) { issues.push({ n: 6, what: "На телефоне страница шире экрана (горизонтальная прокрутка)", fix: "Проверь фиксированные ширины, длинные слова, таблицы" }); }
  await page.screenshot({ path: path.join(outdir, "mobile.png"), fullPage: true });
  await browser.close();
  const final = Math.max(0, 100 - issues.reduce((a, b) => a + b.n, 0));

  const res = { score: final, verdict: final >= 85 ? "чисто" : final >= 65 ? "есть шаблонность" : "слоп", issues, metrics: m,
    shots: [path.join(outdir, "desktop.png"), path.join(outdir, "mobile.png")] };
  fs.writeFileSync(path.join(outdir, "report.json"), JSON.stringify(res, null, 2));
  if (asJson) { console.log(JSON.stringify(res, null, 2)); return; }
  console.log(`Балл: ${final}/100 — ${res.verdict}`);
  for (const i of issues.sort((a, b) => b.n - a.n)) console.log(`  −${i.n}  ${i.what}\n        → ${i.fix}`);
  console.log(`Шрифты: ${JSON.stringify(m.families)}  размеры: ${m.sizes.join(",")}  H1/текст: ${m.h1Size}/${m.bodySize}`);
  console.log(`Скриншоты: ${res.shots.join("  ")}`);
})();
