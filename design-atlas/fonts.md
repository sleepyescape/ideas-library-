# Шрифты с кириллицей (проверено)

Все шрифты ниже — бесплатные (Google Fonts, лицензия OFL), **проверены скриптом**: в каждом есть
`АБВЖЩЮЯабвжщюяё`. Скачать TTF для Blender/PowerPoint: `fonts.googleapis.com/css2?family=<Имя>&subset=cyrillic`
без заголовка User-Agent отдаёт ссылки на `.ttf` (браузер получает `.woff2`).

⚠️ **Без кириллицы** (несмотря на популярность): Bricolage Grotesque, Fraunces, Instrument Serif, Syne.
Если референс на них — берём замену из таблицы.

## По ролям

| Роль | Шрифты | Характер |
|---|---|---|
| Нейтральный гротеск для интерфейсов и текста | **Onest**, **Golos Text**, **Inter Tight**, Manrope, Commissioner, Wix Madefor Display | современный, «продуктовый», Onest и Golos — российские |
| Акцидентный гротеск, крупные заголовки | **Unbounded** (широкий), **Geologica** (от 300 до 900), Montserrat 900, Raleway 900, Jost | плакатный, уверенный |
| Ультра-жирный дисплей, 3D-текст | **Dela Gothic One**, Russo One, Days One, Rubik 900, Climate Crisis | для обложек и объёмных букв |
| Узкий заголовочный | **Oswald**, Ubuntu Condensed, Advent Pro | газетный, спортивный, коллажный |
| Антиква, журнальный контраст | **Playfair Display**, **Cormorant Garamond**, Prata, Yeseva One, Bona Nova | редакционный, премиальный |
| Книжная антиква для текста | **PT Serif**, Lora, Literata, Spectral, Alice | читаемый длинный текст, документы |
| Моноширинный | **JetBrains Mono**, IBM Plex Mono | код, данные, метки, «технический» тон |
| Рукописный / пометки | **Caveat**, Neucha, Marck Script, Pangolin, Kurale | только пометки и подписи |
| Характерные акценты | Ruslan Display (славянская вязь-модерн), Stalinist One (конструктивизм), Tektur (техно), Exo 2, Press Start 2P (пиксели), Train One, Comfortaa, Podkova, Tenor Sans | 1 слово на слайд, не больше |

## Проверенные пары

| Пара | Для чего |
|---|---|
| Unbounded 800 + Onest 400 | смелый продукт, стартап, молодёжь |
| Geologica 900 + Golos Text 400 | отчёты, данные, госпроекты нового вида |
| Playfair Display 900 + Golos Text 400 | журнальная вёрстка, культура |
| Cormorant Garamond 600 + Manrope 400 | премиум, тёплый минимализм, wellness |
| Oswald 700 + PT Serif 400 | коллаж, история, биография (как KFU) |
| Dela Gothic One + JetBrains Mono | брутализм, музыка, IT-ивенты |
| Inter Tight 600 + JetBrains Mono 400 | тёмный софт, B2B SaaS |
| Ruslan Display + PT Serif | исторические и «народные» темы, аккуратно |
| Jost 600 + IBM Plex Mono | чертёж, инженерия, архитектура |

## Платные с сильной кириллицей (если бюджет позволяет)

Type Today (TT Norms, TT Commons, TT Hoves), Brownfox (Formular, Gilroy-подобные гротески), Contrast
Foundry, ParaType (PT Root, Futura PT), Paratype/Letterhead; зарубежные с кириллицей: Pangram
Pangram (часть семейств), ABC Dinamo (часть), Grilli Type (GT Eesti — изначально кириллический).
Проверять кириллицу у каждого семейства отдельно (см. [каталог](catalog.md), поле `cyrillic`).

## Правила

- Заголовки: трекинг −1…−2% на 40 px+, `text-wrap: balance`; висячие предлоги не оставлять в конце строки (`&nbsp;` после «в, с, к, о, и, а, на, по»).
- Цифры в таблицах и счётчиках — `font-variant-numeric: tabular-nums`.
- Кавычки «ёлочки», внутри „лапки“; тире — длинное `—` с пробелами; ₽ после числа через неразрывный пробел.
- Минимальный кегль на слайде 1280×720 — 14 px, лучше 16+.
