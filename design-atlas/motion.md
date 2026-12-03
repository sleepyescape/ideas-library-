# Система движения для презентаций и роликов

## 1. Токены (копировать в `:root`)

```css
:root{
  /* кривые */
  --ease:   cubic-bezier(.2,.8,.2,1);    /* универсальная: появления, линии */
  --out:    cubic-bezier(.16,1,.3,1);    /* expo-out: «дорогие» долгие въезды */
  --spring: cubic-bezier(.3,1.6,.5,1);   /* с перелётом: карточки, маркеры, кнопки */
  --snap:   cubic-bezier(.7,0,.2,1);     /* переходы слайдов, шторки, маски */
  --in:     cubic-bezier(.6,0,.9,.4);    /* уходы: быстрее и без перелёта */
  /* длительности */
  --t-xs: 160ms;  /* ховер, нажатие */
  --t-s:  300ms;  /* мелкие элементы, рамка */
  --t-m:  700ms;  /* карточки, слова */
  --t-l:  1000ms; /* переходы слайдов, графики */
  --t-xl: 1600ms; /* «сцены», заставки */
  /* каскад */
  --step: 100ms; --start: 650ms;
}
.on .a{animation:pop var(--t-m) var(--spring) both;
       animation-delay:calc(var(--d,0) * var(--step) + var(--start))}
@keyframes pop{from{opacity:0;transform:translateY(26px) scale(.92)}}
```

Правила:
- **Уход быстрее появления** (≈60%), без перелёта.
- **Чем больше объект, тем дольше** (кнопка 200 мс, карточка 600 мс, весь слайд 900 мс).
- **Расстояние × время:** длинный путь — длиннее, но не линейно (×1.3 при ×2 пути).
- **Каскад 60–120 мс**, не больше 6–8 элементов в одной волне, иначе раздражает.
- **Одна вещь двигается сильно за раз.** Остальное — тихо или стоит.
- `prefers-reduced-motion` → длительности 0.01 мс; клавиша **L** — «лёгкий режим» (пауза фоновых анимаций).

## 2. Хореография слайда (3 такта)

| Такт | Что | Когда | Как |
|---|---|---|---|
| 1. Рамка | фон, колонтитул, номер, сквозной элемент | 0–400 мс | `--snap` / `--spring`, сдвиг 60–90 px |
| 2. Смысл | заголовок по словам или строкам | 450–1000 мс | маска снизу, 70 мс на слово |
| 3. Доказательства | карточки, графики, фото | 650 мс + каскад | действие под тип данных (см. §4) |
| (4. Вывод) | итоговая плашка/подсветка | после графика | по клику или через 1–2 с |

## 3. Переходы между слайдами (библиотека)

Все на одной кривой `--snap`, 0.85–1 с. Выбрать 1 основной + 2–3 «для смены раздела».

```css
/* 1. Круговая маска из точки клика (задать --cx/--cy в JS) */
.slide.on.t-circle{animation:circIn .9s var(--snap) both}
@keyframes circIn{from{clip-path:circle(0% at var(--cx,50%) var(--cy,50%))}to{clip-path:circle(150% at var(--cx,50%) var(--cy,50%))}}
/* уходящий слайд «оседает» */
.slide.leaving.t-circle{animation:sink .9s ease both}
@keyframes sink{to{transform:scale(.92);filter:brightness(.7)}}

/* 2. Толчок (новый въезжает, старый уходит глубже и темнеет) */
.slide.on.t-push{animation:pushIn .85s var(--snap) both}
@keyframes pushIn{from{transform:translateX(100%)}}
.slide.leaving.t-push{animation:pushOut .85s var(--snap) both}
@keyframes pushOut{to{transform:translateX(-35%) scale(.9);filter:brightness(.6)}}

/* 3. Зум с размытием (новый раздел) */
.slide.on.t-zoom{animation:zoomIn .9s var(--ease) both}
@keyframes zoomIn{from{transform:scale(1.25);opacity:0;filter:blur(14px)}}

/* 4. Перелистывание 3D */
.slide.on.t-flip{animation:flipIn 1s cubic-bezier(.6,0,.2,1) both;transform-origin:left center}
@keyframes flipIn{from{transform:perspective(1600px) rotateY(-70deg) translateX(30%);filter:brightness(.6)}}

/* 5. Жалюзи фирменным цветом */
.slide.on.t-blinds::before{content:"";position:absolute;inset:0;z-index:50;
  background:linear-gradient(90deg,var(--acc) 0 25%,var(--acc-2) 25% 50%,var(--acc) 50% 75%,var(--acc-2) 75%);
  animation:blinds 1s var(--snap) both}
@keyframes blinds{0%{clip-path:inset(0 0 100% 0)}45%{clip-path:inset(0 0 0 0)}100%{clip-path:inset(100% 0 0 0)}}

/* 6. Шторка-диагональ */
.slide.on.t-wipe{animation:wipe .9s var(--snap) both}
@keyframes wipe{from{clip-path:polygon(0 0,0 0,0 100%,0 100%)}to{clip-path:polygon(0 0,130% 0,100% 100%,0 100%)}}

/* 7. Сдвиг «плёнки» (вертикальный, для хронологии) */
.slide.on.t-film{animation:filmIn .9s var(--snap) both}
@keyframes filmIn{from{transform:translateY(100%)}}
.slide.leaving.t-film{animation:filmOut .9s var(--snap) both}
@keyframes filmOut{to{transform:translateY(-30%);opacity:.3}}

/* 8. «Морф»: общий элемент переезжает на новое место (View Transitions API) */
/* document.startViewTransition(()=>show(n)); у общего элемента: view-transition-name: hero; */
::view-transition-group(hero){animation-duration:.9s;animation-timing-function:var(--snap)}
```

**Морф как в Keynote Magic Move / PowerPoint Morph** — самый «дорогой» переход: один объект
(логотип, график, фото) остаётся на экране и меняет размер/место, а всё вокруг сменяется. В HTML —
View Transitions API (`view-transition-name`), в PowerPoint — одинаковые имена объектов `!!name` на
соседних слайдах + переход Morph.

## 4. Данные: какое действие под какой вывод

| Вывод | Действие |
|---|---|
| «Растёт» | столбики/линия растут от оси, `scaleY` + `--spring`, по очереди |
| «Лидер» | все серые → лидер окрашивается и приподнимается, остальные гаснут до 30% |
| «Доля» | кольцо заполняется (`@property --p` + `conic-gradient`), число одометром |
| «Сравнение» | две колонки строятся одновременно, разница подсвечивается скобкой |
| «Слабое место» | радар собирает точки → контур → сканер → рамка с пульсом на оси |
| «Сколько это» | число + бытовое сравнение («как 3 стадиона»), иконки-единицы (изотип) заполняются |
| «Процесс» | линия рисуется, шаги «загораются» по мере прохождения точки |
| «Карта» | точки появляются по времени или по расстоянию от центра, тепловое пятно «дышит» |

Счётчик-одометр (из «Яндекс Спейс»): каждая цифра — колонка `0–9`, `transform: translateY(-N em)`,
`transition: 1.4s cubic-bezier(.2,.9,.2,1)`, цифры `tabular-nums`.

```css
@property --p{syntax:'<number>';inherits:false;initial-value:0}
.donut{--p:0;background:conic-gradient(var(--acc) calc(var(--p)*1%),#eee 0);border-radius:50%}
.on .donut{animation:fill 1.4s var(--ease) 1.2s forwards}
@keyframes fill{to{--p:var(--val)}}
```

## 5. Текст

- **Слова из-под маски** (`.w{overflow:hidden}` + `span{translateY(110%)→0}`), 70 мс на слово.
- **Печать с курсором** — для «голоса пользователя», вопросов, поиска.
- **Растяжение/сжатие ширины** вариативного шрифта (Roboto Flex `wdth` 25→151) — кинетика без JS.
- **Выделение маркером:** `background: linear-gradient(transparent 60%, var(--hl) 0) no-repeat 0 / 0% 100%` → `100% 100%`.
- **Перечёркивание старого и подстановка нового** (цена 49 ₽ → 0 ₽): линия `scaleX(0→1)`, старое уменьшается и сереет, новое въезжает.
- **Бегущая строка** (ticker) — для ритма и «новостного» тона, 1 на раздел.

## 6. Фоновая жизнь («дыхание»)

Амплитуда 4–10 px или 2–6% масштаба, периоды 1.8–22 с, разные фазы (`animation-delay` по индексу).
Примеры: карта медленно приближается (22 с, alternate); маркеры качаются (3 с); точка «онлайн»
пульсирует кольцом (1.8 с); блик проходит по карточке при наведении; зерно сдвигается (`steps(6)`).

## 7. Ролик (15–60 с)

- **Ритм:** смена кадра каждые 1.5–3 с, резче под бит; 24/25/30 к/с; «удержание» финального кадра 1.5 с.
- **Камера в 3D:** движение ≤10–15° за план, всегда с ease-in-out, никаких «облётов на 360°».
- **Звук делает половину:** вжух на переходе (короткий, −18 dB), щелчок на появлении карточки,
  тихий эмбиент. Источники — Freesound, Mixkit, Pixabay Music (см. каталог).
- **12 принципов анимации**, которые чаще всего нужны: сжатие-растяжение, подготовка
  (anticipation — шаг назад перед прыжком), инерция/захлёст (follow-through), slow in/out, дуги.
- **Финал:** логотип + одна строка + 1.5 с тишины. Без «спасибо за внимание».

## 8. Инструменты (что брать)

| Задача | Инструмент |
|---|---|
| Слайды в браузере | свой движок `starter/deck.html` (CSS + немного JS), View Transitions |
| Сложная хореография, скролл, SVG-морф | GSAP (бесплатный, включая плагины SplitText/MorphSVG) |
| React-компоненты | Motion (ex Framer Motion) |
| Видео из HTML | HyperFrames (HTML+GSAP → MP4) или Remotion (React → MP4) |
| Формулы, математика | Manim |
| 3D в браузере | three.js / React Three Fiber, Spline для быстрых сцен |
| 3D рендер «как студия» | Blender (`blender/atlas3d.py`) |
| Интерактивные иконки/персонажи | Rive, Lottie |
| Монтаж, звук | DaVinci Resolve, Kdenlive, ffmpeg |
