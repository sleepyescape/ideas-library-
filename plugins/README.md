# Плагины Claude Code в репозитории

Плагины хранятся здесь, в `plugins/`, а не на компьютере. Репозиторий работает как
маркетплейс плагинов: Claude Code сам подключает их, когда открывает этот репозиторий
(в облаке на claude.ai/code или локально). Ставить что-то вручную не нужно.

## Как это устроено

| Файл | Что делает |
|------|------------|
| `plugins/<имя>/` | сам плагин: навыки, команды, агенты, хуки, MCP |
| `.claude-plugin/marketplace.json` | список плагинов (генерируется автоматически) |
| `.claude/settings.json` | подключает маркетплейс и включает плагины (генерируется автоматически) |
| `tools/plugins.py` | программа для управления плагинами |
| `.github/workflows/sync-plugins.yml` | пересобирает списки после загрузки через сайт GitHub |

## Способ 1: загрузить через сайт GitHub (без компьютера)

1. Откройте папку `plugins/` на GitHub → **Add file → Upload files**.
2. Перетащите папку плагина (например, `my-plugin/` с `.claude-plugin/plugin.json` внутри).
3. Нажмите **Commit changes**.

GitHub Actions сам обновит `marketplace.json` и `settings.json`, и при следующем
запуске Claude Code плагин будет включён.

## Способ 2: программой

```bash
python3 tools/plugins.py new my-plugin -d "Что делает плагин"     # создать заготовку
python3 tools/plugins.py add ~/Downloads/some-plugin              # добавить из папки
python3 tools/plugins.py add https://github.com/user/repo --subdir plugins/x   # из git
python3 tools/plugins.py list                                     # список
python3 tools/plugins.py remove my-plugin                         # удалить
python3 tools/plugins.py sync                                     # пересобрать списки
```

После этого сделайте коммит и пуш.

Чтобы выключить плагин, не удаляя его, поставьте `false` у него в
`.claude/settings.json` → `enabledPlugins`; `sync` это значение сохранит.

## Подключённые сторонние плагины

Они не лежат в `plugins/`, а подключены прямо из своих репозиториев через
`.claude/settings.json` (`extraKnownMarketplaces` и `enabledPlugins`):

| Плагин | Что делает | Источник |
|--------|------------|----------|
| `claude-code-setup` | читает проект и советует, какие хуки, навыки и MCP поставить | [anthropics/claude-plugins-official](https://github.com/anthropics/claude-plugins-official) |
| `claude-mem` | память между сессиями | [thedotmack/claude-mem](https://github.com/thedotmack/claude-mem) |
| `headroom` | сжимает логи и JSON перед отправкой модели, экономит токены | [headroomlabs-ai/headroom](https://github.com/headroomlabs-ai/headroom) |
| `task-observer` | замечает ваши исправления и предлагает обновить навыки | [rebelytics/one-skill-to-rule-them-all](https://github.com/rebelytics/one-skill-to-rule-them-all) |

`claude-mem` и `headroom` нужны свои программы. В облачных сессиях их ставит
`tools/session-setup.sh` (хук SessionStart); на компьютере он ничего не делает.
Учтите: облачный контейнер временный, поэтому память `claude-mem` в облаке
не сохраняется между сессиями (только с их сервисом cmem.ai).

Выключить любой плагин — поставить `false` у него в `enabledPlugins`.

### OmniRoute (не плагин)

[OmniRoute](https://github.com/diegosouzapw/OmniRoute) — шлюз: один адрес вместо
ключей ко многим моделям, с переключением на другую модель при исчерпании лимита.
Это отдельный сервер с вашими аккаунтами, поэтому в репозиторий его не положить.
Запустите его у себя или на сервере и направьте Claude Code на него переменной
`ANTHROPIC_BASE_URL` (подробности — в их README). При этом действуют правила
каждого провайдера, к которому идут запросы.

## Структура плагина

```
my-plugin/
├── .claude-plugin/plugin.json   # имя, описание, версия
├── skills/<навык>/SKILL.md      # навыки
├── commands/<команда>.md        # слэш-команды: /<команда>
├── agents/<агент>.md            # субагенты (необязательно)
├── hooks/hooks.json             # хуки (необязательно)
└── .mcp.json                    # MCP-серверы (необязательно)
```

Примеры:
- [`hello-ideas`](hello-ideas) — навык и команда `/hello-ideas`, подбирают референсы из этой библиотеки;
- [`cartoon-reel`](cartoon-reel) — пошагово ведёт от идеи до готового мультика: герой, тема, план сцен, озвучка, субтитры, правки по номерам.
- [`audio-transcribe`](audio-transcribe) — расшифровка аудио и видео в текст и субтитры: `/transcribe файл`
  или просто «расшифруй». Whisper работает прямо в сессии, без ключей; запись никуда не уходит.
  Нужна библиотека `faster-whisper` (в облаке её ставит `tools/session-setup.sh`,
  на компьютере — `python3 -m pip install --user faster-whisper`) и желательно `ffmpeg`.
- [`raster-anim`](raster-anim) — рисованная покадровая анимация: Claude сам рисует кадры кистью
  (тушь, карандаш, мел, акварель, заливка ведром), делает ключи и фазовки, «дрожание линии»,
  проверяет кадры по сетке и собирает GIF/MP4. Команда `/raster-anim <задумка>`. Нужны Pillow и numpy.
  Плюс ротоскоп `/roto <видео>`: живое видео → рисованная анимация (персонаж отделяется от фона
  нейросетью, плоские тона, чистая линия). Нужны `opencv-contrib-python-headless` и `rembg[cpu]`.
  И аниме-сцены (навык `anime-scene`, `scripts/scene.py`): фото → нарисованный фон с аниме-небом
  и облаками, камера с параллаксом по карте глубины, лучи, блик, частицы (лепестки, снег, дождь,
  светлячки), персонажи из ротоскопа (`roto.py --alpha`). Нужен ещё `onnxruntime`.
  И аниме-персонажи `/toon <видео>` (навык `anime-character`, `scripts/toon.py`): актёр из видео
  становится аниме-героем — говорит и двигается как в съёмке, лицо рисуется заново (глаза, моргание,
  рот в такт речи), рот можно вести по своей озвучке. Нужен ещё `mediapipe` (в Linux — `libegl1`).
- [`web-agent`](web-agent) — агент, который делает задачи в интернете за вас: ищет, читает сайты,
  открывает страницы в настоящем браузере (Playwright), жмёт кнопки, делает скриншоты и приносит
  итог со ссылками. Команда `/web <задача>` или просто «найди в интернете…».
  **Работа в ваших аккаунтах:** добавьте в настройки облачного окружения (меню окружения в
  заголовке сессии → Edit → Environment variables) строки `<САЙТ>_LOGIN=...` и `<САЙТ>_PASSWORD=...`
  (например `AVITO_LOGIN`, `AVITO_PASSWORD`) и начните новую сессию. Пароль в чат не пишите:
  агент подставляет его в форму сам и не видит его, в выводе он скрыт. Вход сохраняется в
  `~/.web-agent/state/` (вне репозитория). Код 2FA агент спросит. Оплату, отправку сообщений,
  удаление и смену пароля он делает только после вашего «да». На компьютере логины можно
  положить в `~/.web-agent/secrets.json`. В облаке Playwright уже есть; на компьютере —
  `npm i -g playwright && npx playwright install chromium`. В облаке открываются только сайты,
  разрешённые сетью окружения (настройка Network access).
