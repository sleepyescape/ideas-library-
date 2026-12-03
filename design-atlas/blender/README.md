# Blender: 3D-картинки без «ИИ-вида»

`atlas3d.py` — 9 готовых сцен, рендер в облаке без видеокарты (Cycles CPU, AgX, денойз OIDN).
`post.py` — «плёночная» доводка: зерно, виньетка, лёгкая аберрация.

## Установка (один раз за сессию)

```sh
python3.13 -m venv bl && ./bl/bin/pip install bpy==5.3.0 pillow numpy
```

Блендер ставится как модуль Python — отдельная программа не нужна. Eevee без экрана не работает, только Cycles.

## Команды

```sh
P=./bl/bin/python
$P atlas3d.py iso   --out iso.png  --res 1920x1080 --samples 128 --seed 3
$P atlas3d.py clay  --out clay.png --palette "#F2EDE4,#FC3F1D,#3D7BE0"
$P atlas3d.py type  --out t.png    --text "СПЕЙС" --material ceramic   # ceramic | chrome | clay
$P atlas3d.py type  --out t2.png   --text "ИДЕЯ" --material chrome --font fonts/DelaGothicOne-400.ttf
$P atlas3d.py bars  --out b.png    --data "12,18,9,27,35,22,15"
$P atlas3d.py glass --out g.png --transparent       # PNG с прозрачным фоном для слайда
$P atlas3d.py paper --out p.png
$P atlas3d.py phone --out ph.png --image screenshot.png   # скриншот телефона 390×844
$P atlas3d.py product --out pr.png --palette "#D9D4CC,#B98A5E,#2B2A28,#F2EDE4"
$P atlas3d.py coins --out c.png --data "8,14,11,22,17"
$P atlas3d.py iso   --out frames/ --frames 60 --res 1280x720 --samples 40   # облёт ±5°
ffmpeg -framerate 30 -i frames/%04d.png -c:v libx264 -pix_fmt yuv420p -crf 18 orbit.mp4
$P post.py iso.png iso.jpg --grain 0.035 --vignette 0.25 --ca 1.0
```

Время: черновик 960×540 @ 32 сэмпла — 10–20 с; финал 1920×1080 @ 128 — около 10 минут.
Сначала черновики с разными `--seed` и палитрами, потом один финал.

## Сцены

| Сцена | Что | Для чего |
|---|---|---|
| `iso` | изометрическая диорама на плите: домики, деревья, дороги | город, сервис, «мир продукта» |
| `clay` | матовые «глиняные» фигуры на циклораме | обложки, разделители, мягкий продукт |
| `type` | объёмное слово (керамика / хром / глина) | заглавные слайды, манифест |
| `bars` | 3D-столбики из данных, лидер окрашен | «данные как предметы» |
| `glass` | стеклянные формы с градиентом, прозрачный фон | наложение поверх слайда |
| `paper` | слои вырезанной бумаги | «бумажный театр», заставки |
| `phone` | телефон с вашим скриншотом (`--image`, портрет 9:19.5) | продукт, приложение, «живой экран» |
| `product` | бутылка/ваза и чашка, полосы света на глазури | product shot, упаковка, премиум |
| `coins` | стопки монет по `--data`, подписи | бюджет, выручка, экономия |

## Почему не выглядит как генерация

- настоящая физика света, мягкие тени от больших источников, AgX вместо «пластикового» sRGB;
- микронеровности (шум в bump и шероховатости) — нет идеально гладких поверхностей;
- фаски на всех рёбрах, ограниченная палитра (3–5 цветов), реальные шрифты в 3D-тексте;
- зерно и виньетка в `post.py`, камера с длинным фокусом (меньше перспективных искажений).

## Шрифты

В `fonts/` — Unbounded 900, Onest 800, Dela Gothic One (Google Fonts, лицензия SIL OFL 1.1 —
можно использовать и распространять). Другие — см. [../fonts.md](../fonts.md), скачиваются как TTF.

Превью — в `previews/`.
