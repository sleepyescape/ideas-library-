# ideas-library

Библиотека референсов для генераций + маркетплейс плагинов Claude Code.
Владелец пишет по-русски, часто с телефона — отвечай по-русски, коротко и с готовыми шагами.

## Память между чатами (обязательно)

@memory/MEMORY.md

## Не писать «как ИИ» (обязательно, всегда)

@memory/no-ai-style.md

Касается всего: ответов в чате, презентаций, речей, документов, сайтов. Перед сдачей перечитать по чек-листу.

- В начале чата память выше уже загружена: не переспрашивай то, что там есть.
- **В конце каждой законченной задачи** (в любом репозитории) допиши 1–3 строки сверху в «Журнал»
  `memory/MEMORY.md`: что сделали, где лежит (файл, ветка, ссылка), что осталось. Новое умение/плагин —
  в «Карту», новая ошибка — в «Уроки», новое предпочтение владельца — в «Как работать».
  Коммить вместе с работой. Если задача в другом репо — добавь ideas-library в сессию (`add_repo`) и запиши сюда.
- Репозиторий публичный: в память никаких ключей, паролей и личных данных владельца.
- **Личная память** — закрытый репозиторий `sleepyescape/memory-private` (`MEMORY.md`): ФИО для документов,
  учёба, личные дела. Если его нет в сессии — подключи `add_repo` (owner `sleepyescape`, repo `memory-private`),
  склонируй и прочитай `MEMORY.md`; личное записывай туда, не сюда. Пароли и ключи — нигде.

@../memory-private/MEMORY.md

## Плагины: как добавлять по просьбе владельца

Владелец присылает ссылку, название или ролик (TikTok и т. п.) и просит «установи плагины».
Плагины должны работать без установки на ПК: подключаются через репозиторий.

1. **Найди плагин.** Если прислан ролик — вытащи кадры ffmpeg-ом (`fps=1/3`, склейка `tile=4x2`)
   и прочитай названия. Найди репозиторий на GitHub, склонируй его в scratchpad и проверь:
   есть ли `.claude-plugin/marketplace.json`, какие хуки (`hooks/hooks.json`) и какие внешние
   программы (CLI, pip/npm) нужны.
2. **Подключи правильным способом:**
   - **У плагина есть свой маркетплейс** (большинство чужих плагинов) — НЕ копируй его.
     Добавь в `.claude/settings.json` маркетплейс в `extraKnownMarketplaces`
     (`{"source": {"source": "github", "repo": "owner/repo"}}`) и плагин в `enabledPlugins`
     как `"<плагин>@<name из marketplace.json>": true`. Так сохраняются обновления автора.
   - **Плагин без маркетплейса или свой** — положи в `plugins/<имя>/`
     (`python3 tools/plugins.py add <папка|git-url> [--subdir ...]` или `new <имя>`).
   - **Нужна внешняя программа** — добавь её установку в `tools/session-setup.sh`
     (он работает только в облаке, `CLAUDE_CODE_REMOTE=true`; на ПК ничего не ставит).
   - **Это не плагин** (сервер, шлюз, как OmniRoute) — не ставь, опиши в `plugins/README.md`.
   - **Это инструкция без плагина** (например, гайд за Telegram-ботом) — можно написать
     свой навык в `plugins/<имя>/skills/`, не копируя чужой платный контент.
3. После правок: `python3 tools/plugins.py sync`, обнови таблицу в `plugins/README.md`.
4. Перед подключением плагинов с хуками или установкой программ — коротко скажи владельцу,
   что это сторонний код, и получи «да». Если авто-фильтр блокирует коммит/пуш, не обходи
   его: попроси переключить режим на **Accept edits** (на телефоне — в меню «+» или в заголовке
   чата) и написать «пушь».
5. Коммит в отдельную ветку → pull request в `main` → владелец сам жмёт
   **Merge pull request → Confirm merge**. Сам не сливай.

## Устройство

- `video-prompts/` — шаблоны промптов для роликов. Правишь `prompts/*.md` → `python3 tools/video_prompts.py`
  (пересобирает `catalog.json` и список в `video-prompts/README.md`).
- `design-atlas/` — база для презентаций и анимаций. Заказ на презентацию/ролик → сначала
  `design-atlas/playbook.md`, движок `starter/deck.html`, 3D — `blender/atlas3d.py`.
  Каталог: `python3 design-atlas/research/build_catalog.py`.
  Атлас-страница https://claude.ai/artifact/QPyS36hxYkCWewR2JMVo4c: владелец присылает бриф с кодами
  (S стиль, I идея, M переход, E кривая, D данные, W текст, F шрифт, B 3D-сцена, P набор, R/X ресурс) —
  расшифровка в `design-atlas/explorer/data.json` (и `explorer/index.html` для M/E/D/W/B).
  После правок атласа: `build.py`, затем `pack.py <папка>` и переопубликовать страницу по той же ссылке.
- `ios/` — iOS-приложения. «Сделай приложение / ipa» → новая папка `ios/apps/<имя>/` по образцу
  `hello` (XcodeGen `project.yml` + SwiftUI в `Sources/`), пуш → `build-ipa.yml` собирает на macOS
  неподписанный `.ipa` в релиз `ipa-<имя>`. Дождись сборки (`gh api .../actions/runs?head_sha=`), скачай
  `.ipa` через REST (`releases/tags/ipa-<имя>` → `releases/assets/<id>` с `Accept: application/octet-stream`;
  `gh release` не работает) и пришли владельцу (SendUserFile) + ссылку на релиз. Подпись — на телефоне
  (TrollStore/Feather/SideStore), подробности в `ios/README.md`. Swift тут не компилируется — ошибки смотри в логе Actions.
- `plugins/` — свои плагины; `plugins/README.md` — инструкция и список всех подключённых.
- `.claude-plugin/marketplace.json` — генерируется `tools/plugins.py sync`, руками не править.
- `.claude/settings.json` — маркетплейсы, включённые плагины, хук SessionStart.
  `sync` сохраняет чужие маркетплейсы и выключенные (`false`) плагины.
- `.github/workflows/sync-plugins.yml` — пересобирает списки после загрузки в `plugins/`
  через сайт GitHub (нужно Settings → Actions → Workflow permissions → Read and write).
- Плагины подключаются только из ветки `main`.

## Подключено сейчас

claude-code-setup (Anthropic), claude-mem, headroom, task-observer — из своих маркетплейсов;
hello-ideas, cartoon-reel, audio-transcribe, web-agent, raster-anim, design-taste, photo-to-3d — свои, в `plugins/`. OmniRoute — только описан (это сервер).
