# iOS-приложения → .ipa

Claude пишет приложение в `ios/apps/<имя>/`, GitHub Actions собирает его на Mac в облаке
(`.github/workflows/build-ipa.yml`) и кладёт файл в релиз:

```
https://github.com/sleepyescape/ideas-library-/releases/download/ipa-<имя>/<имя>.ipa
```

Компьютер не нужен. Сборка занимает 3–6 минут после пуша.

## Как установить на iPhone

`.ipa` собирается **без подписи** — iPhone ставит только подписанные приложения.
Подписать можно прямо на телефоне, выбери один способ:

| Способ | Цена | ПК нужен? | Срок работы |
|---|---|---|---|
| **TrollStore** (если iOS 14.0–16.6.1 или 17.0) | бесплатно | нет | навсегда |
| **Feather / ESign + сертификат** | сертификат ~$10–20 в год | нет | пока жив сертификат |
| **SideStore** + бесплатный Apple ID | бесплатно | один раз для настройки | 7 дней, потом «Refresh» в приложении |
| **Sideloadly / AltStore** с ПК | бесплатно | каждый раз | 7 дней |
| Apple Developer ($99/год) | $99 | нет | год; можно подписывать прямо в облаке |

Дальше: открой ссылку на `.ipa` в Safari → «Загрузить» → в «Файлах» нажми «Поделиться» →
выбери SideStore / Feather / ESign / TrollStore → «Установить».

## Новое приложение

1. Скопировать `ios/apps/hello/` в `ios/apps/<имя>/` (имя латиницей, без пробелов).
2. В `project.yml` заменить `hello` на `<имя>` (имя проекта, таргета и bundle id)
   и задать `INFOPLIST_KEY_CFBundleDisplayName` — название под иконкой.
3. Код на SwiftUI — в `Sources/`. Иконка — `Sources/Assets.xcassets/AppIcon.appiconset`
   (одна картинка 1024×1024) и `ASSETCATALOG_COMPILER_APPICON_NAME: AppIcon` в `project.yml`.
4. Пуш → вкладка Actions → «Build IPA». Пересобрать вручную: Actions → Build IPA → Run workflow.

Репозиторий публичный: собранные `.ipa` видны всем, кто знает ссылку.
