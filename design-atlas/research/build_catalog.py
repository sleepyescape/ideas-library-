"""Собирает ../catalog.json и ../catalog.md из verified/*.jsonl.

    python3 design-atlas/research/build_catalog.py
"""
import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent

TITLES = {
    'presentation': 'Презентации и слайды', 'web-animation': 'Веб-анимация: библиотеки и демо',
    'motion-app': 'Моушн-инструменты', 'video-code': 'Видео кодом', '3d': '3D и Blender',
    'motion-principles': 'Принципы движения', 'creative-coding': 'Креативное программирование',
    'studio': 'Студии и агентства', 'inspiration': 'Галереи, Pinterest, вдохновение', 'type': 'Шрифты и типографика',
    'color': 'Цвет', 'illustration': 'Иллюстрация', 'photo': 'Фото и текстуры',
    'dataviz': 'Визуализация данных', 'thinking': 'Сторителлинг и мышление', '_extra': 'Найдено по ходу',
}


def cell(s, n=160):
    s = re.sub(r'\s+', ' ', str(s or '')).replace('|', '/').strip()
    return s if len(s) <= n else s[:n - 1].rstrip() + '…'


rows = []
for f in sorted((HERE / 'verified').glob('*.jsonl')):
    for line in f.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        r.setdefault('category', f.stem)
        if f.stem == '_extra':
            r['category'] = '_extra'
        rows.append(r)

seen, uniq = set(), []
for r in rows:
    key = (r.get('url') or r.get('name') or '').rstrip('/').lower()
    if key in seen:
        continue
    seen.add(key)
    uniq.append(r)

(ROOT / 'catalog.json').write_text(json.dumps(uniq, ensure_ascii=False, indent=1), encoding='utf-8')

ok = sum(1 for r in uniq if str(r.get('status', '')).startswith('ok'))
part = sum(1 for r in uniq if str(r.get('status', '')).startswith('partial'))
out = ['# Каталог изученных ресурсов', '',
       f'Всего **{len(uniq)}**: прочитано полностью {ok}, частично {part}, недоступно {len(uniq) - ok - part}. '
       'Каждый открыт в браузере; описания — по тому, что было на странице. '
       'Скриншоты — в `research/shots/`, полные записи — `catalog.json`.', '',
       'Колонки: **что это** · **приём, который стоит взять** · лицензия/цена · кириллица.', '']
cats = sorted({r['category'] for r in uniq}, key=lambda c: (c == '_extra', list(TITLES).index(c) if c in TITLES else 99, c))
out.append(' · '.join(f'[{TITLES.get(c, c)}](#{c.strip("_")})' for c in cats))
for c in cats:
    group = [r for r in uniq if r['category'] == c]
    out += ['', f'<a id="{c.strip("_")}"></a>', f'## {TITLES.get(c, c)} ({len(group)})', '',
            '| Ресурс | Что это | Что взять | Лицензия | Кир. |', '|---|---|---|---|---|']
    for r in group:
        st = str(r.get('status', ''))
        mark = '' if st.startswith('ok') else (' ⚠️' if st.startswith('partial') else ' ❌')
        shot = f' [📷](research/shots/{pathlib.Path(r["shot"]).name})' if r.get('shot') else ''
        cyr = {True: '✅', False: '—'}.get(r.get('cyrillic'), '')
        out.append(f'| [{cell(r.get("name"), 60)}]({r.get("url", "")}){mark}{shot} | {cell(r.get("what"))} | '
                   f'{cell(r.get("steal_this"), 200)} | {cell(r.get("license_or_price"), 50)} | {cyr} |')
(ROOT / 'catalog.md').write_text('\n'.join(out) + '\n', encoding='utf-8')
print(f'{len(uniq)} записей, ok {ok}, partial {part}')
