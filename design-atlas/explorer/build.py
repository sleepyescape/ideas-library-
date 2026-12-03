"""Собирает explorer/data.json из материалов атласа.

    python3 design-atlas/explorer/build.py

Коды (их владелец присылает в чат, Claude по ним находит источник):
  S01–S32  стили            styles.md
  I01–I43  идеи             ideas.md
  M1–M8    переходы         motion.md §3;  E1–E5 кривые;  D1–D8 действия с данными (motion.md §4)
  F…       шрифты           fonts.md
  R001…    ресурсы          research/sources.tsv (номер строки) → catalog.json
  X01…     найдено по ходу  research/verified/_extra.jsonl
  B1–B6    3D-сцены         blender/atlas3d.py
"""
import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
ATLAS = HERE.parent
RES = ATLAS / 'research'


def bullets(block):
    out = {}
    for m in re.finditer(r'^- \*\*(.+?):\*\*\s*(.+)$', block, re.M):
        out[m.group(1).strip()] = m.group(2).strip()
    return out


# ── стили ──
styles, group = [], ''
text = (ATLAS / 'styles.md').read_text(encoding='utf-8')
for part in re.split(r'^(?=## |### )', text, flags=re.M):
    if part.startswith('## '):
        group = part.splitlines()[0][3:].strip()
        continue
    m = re.match(r'### (\d+)\. (.+)', part)
    if not m:
        continue
    b = bullets(part)
    styles.append({
        'id': f'S{int(m.group(1)):02d}', 'title': m.group(2).strip(), 'group': group,
        'when': b.get('Когда', ''), 'palette': b.get('Палитра', ''),
        'colors': re.findall(r'#[0-9A-Fa-f]{6}\b|#[0-9A-Fa-f]{3}\b', b.get('Палитра', '')),
        'fonts': b.get('Шрифты', ''), 'layout': b.get('Композиция', ''), 'motion': b.get('Движение', ''),
        'image': b.get('3D', '') or b.get('Картинки', '') or b.get('3D/картинки', ''),
        'look': b.get('Смотреть', '') or b.get('На что смотреть', ''), 'trap': b.get('Ловушка', ''),
    })

# живое превью стиля: фон, текст, акцент, второй цвет, шрифт заголовка, шрифт текста
PREVIEW = {
 'S01': ['#E7EEF3','#21201F','#FFDB4D','#2DB84D','Onest','Onest'],
 'S02': ['#F4F4F2','#111111','#FF5A1F','#111111','Unbounded','Manrope'],
 'S03': ['#08090A','#EDEDEF','#5E6AD2','#8A8F98','Inter Tight','Inter Tight'],
 'S04': ['#0C0C0C','#33FF66','#FFB000','#5A5A5A','JetBrains Mono','JetBrains Mono'],
 'S05': ['#F3EFE7','#141414','#D7261E','#55504A','Playfair Display','Golos Text'],
 'S06': ['#FFFFFF','#000000','#E30613','#000000','Inter Tight','Inter Tight'],
 'S07': ['#111111','#F2F0EA','#0033FF','#F2F0EA','Unbounded','Onest'],
 'S08': ['#FFDB4D','#111111','#111111','#FF5A1F','Unbounded','Onest'],
 'S09': ['#FFFFFF','#000000','#C6FF00','#FF3EA5','Dela Gothic One','JetBrains Mono'],
 'S10': ['#FFF8E7','#111111','#FFE66D','#A0E7E5','Unbounded','Manrope'],
 'S11': ['#E9DFCC','#121319','#E5392C','#F2E3A8','Oswald','PT Serif'],
 'S12': ['#F7F3EA','#0078BF','#FF48B0','#FFE800','Geologica','Golos Text'],
 'S13': ['#F4EBDD','#5B3A3A','#D9906A','#B85C44','Lora','Golos Text'],
 'S14': ['#EFE6DA','#2F3A56','#E86A4F','#F2B33D','Unbounded','Onest'],
 'S15': ['#FFFFFF','#141414','#FFE45C','#E5392C','Caveat','Golos Text'],
 'S16': ['#F6F1E4','#1B1B1B','#B3261E','#3B5BA5','PT Serif','IBM Plex Mono'],
 'S17': ['#E9E2D6','#2B2A28','#FC3F1D','#9FC9EA','Onest','Onest'],
 'S18': ['#D9D4CC','#1E1C1A','#B98A5E','#F2EDE4','Manrope','Manrope'],
 'S19': ['#DDE3F0','#1A1F2E','#6E8BFF','#FF9E7A','Manrope','Manrope'],
 'S20': ['#F2EDE4','#16161A','#3D7BE0','#C9CED6','Dela Gothic One','Onest'],
 'S21': ['#F1EEE8','#1D1D1F','#FC3F1D','#C9C3B8','Geologica','Golos Text'],
 'S22': ['#2E4A3A','#FFFFFF','#FFD166','#9FC9EA','Onest','Onest'],
 'S23': ['#F5F0E8','#3D3A35','#C4A484','#E8DFD0','Cormorant Garamond','Manrope'],
 'S24': ['#FF5A1F','#1B1464','#1B1464','#FFC2E0','Unbounded','Montserrat'],
 'S25': ['#0B0B12','#F2F2F7','#FF2E88','#2EF2FF','Russo One','Onest'],
 'S26': ['#E8DCC4','#1D3557','#C1272D','#F4A259','Ruslan Display','PT Serif'],
 'S27': ['#D8DDE6','#1A1A2E','#7FD6FF','#FF7AD9','Tektur','Exo 2'],
 'S28': ['#F2F2F2','#1A1A1A','#FF4D00','#8C8C8C','Inter Tight','Inter Tight'],
 'S29': ['#FBE9D7','#2A2433','#3E7C6B','#F28C6B','Onest','Onest'],
 'S30': ['#1A1C2C','#F4F4F4','#FFCD75','#41A6F6','Press Start 2P','IBM Plex Mono'],
 'S31': ['#FFDB4D','#21201F','#FFFFFF','#2DB84D','Unbounded','Onest'],
 'S32': ['#0E3A5B','#FFFFFF','#FFD166','#7FB2D9','Jost','IBM Plex Mono'],
}
for st in styles:
    st['p'] = PREVIEW.get(st['id'])
    if not st['colors'] and st['p']:
        st['colors'] = st['p'][:4]

# ── идеи ──
ideas, group = [], ''
for line in (ATLAS / 'ideas.md').read_text(encoding='utf-8').splitlines():
    if line.startswith('## ') and 'Как генерировать' not in line:
        group = line[3:].strip()
    m = re.match(r'(\d+)\. (🟢|🟡|🔴) \*\*(.+?)\*\*\s*(.*)', line)
    if m:
        body = re.sub(r'^\((.+?)\)\s*—?\s*', r'\1. ', m.group(4)).lstrip('— ').strip()
        ideas.append({'id': f'I{int(m.group(1)):02d}', 'level': {'🟢': 'однозначно', '🟡': 'смело', '🔴': 'неоднозначно'}[m.group(2)],
                      'title': m.group(3), 'text': body, 'group': group})

# ── шрифты ──
fonts = []
for line in (ATLAS / 'fonts.md').read_text(encoding='utf-8').split('## Проверенные пары')[0].splitlines():
    cells = [c.strip() for c in line.strip('|').split('|')]
    if len(cells) != 3 or cells[0] in ('Роль', '---'):
        continue
    for name in cells[1].split(','):
        name = re.sub(r'\*|\(.*?\)|\b\d{3}\b', '', name).strip()
        if name:
            fonts.append({'name': name, 'role': cells[0], 'feel': cells[2]})
seen = set()
fonts = [f for f in fonts if not (f['name'] in seen or seen.add(f['name']))]
for i, f in enumerate(fonts, 1):
    f['id'] = f'F{i:02d}'
pairs = []
for line in (ATLAS / 'fonts.md').read_text(encoding='utf-8').split('## Проверенные пары')[1].split('## ')[0].splitlines():
    cells = [c.strip() for c in line.strip('|').split('|')]
    if len(cells) == 2 and '+' in cells[0]:
        pairs.append({'pair': cells[0], 'use': cells[1]})

# ── ресурсы ──
order = {}
for n, line in enumerate((RES / 'sources.tsv').read_text(encoding='utf-8').splitlines()[1:], 1):
    cat, name, url = (line.split('\t') + ['', '', ''])[:3]
    order[url.rstrip('/').lower()] = (n, cat, name, url)

records = {}
for f in sorted((RES / 'verified').glob('*.jsonl')):
    for line in f.read_text(encoding='utf-8').splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        r['_extra'] = f.stem == '_extra'
        records[(r.get('url') or '').rstrip('/').lower()] = r

res, extra_n = [], 0
for key, (n, cat, name, url) in sorted(order.items(), key=lambda kv: kv[1][0]):
    r = records.pop(key, None)
    if r is None:  # адрес мог измениться (редирект) — ищем по названию
        k2 = next((k for k, v in records.items() if (v.get('name') or '').strip().lower() == name.strip().lower()), None)
        r = records.pop(k2, None) if k2 else None
    res.append({'id': f'R{n:03d}', 'cat': cat, 'name': (r or {}).get('name') or name, 'url': url,
                'read': r is not None, **({k: r.get(k) for k in ('status', 'what', 'what_ru', 'visual_style', 'signature',
                                                               'steal_this', 'steal_ru', 'license_or_price', 'cyrillic', 'featured', 'shot')} if r else {})})
for key, r in records.items():  # _extra и всё, чего нет в sources.tsv
    extra_n += 1
    res.append({'id': f'X{extra_n:02d}', 'cat': r.get('category') if not r['_extra'] else 'extra', 'url': r.get('url'), 'read': True,
                **{k: r.get(k) for k in ('name', 'status', 'what', 'what_ru', 'visual_style', 'signature', 'steal_this', 'steal_ru',
                                         'license_or_price', 'cyrillic', 'featured', 'shot')}})
for r in res:
    if r.get('shot'):
        r['shot'] = pathlib.Path(r['shot']).name

data = {'styles': styles, 'ideas': ideas, 'fonts': fonts, 'pairs': pairs, 'resources': res}
(HERE / 'data.json').write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
print(f'стилей {len(styles)}, идей {len(ideas)}, шрифтов {len(fonts)}, пар {len(pairs)}, '
      f'ресурсов {len(res)} (прочитано {sum(r["read"] for r in res)}, со скрином {sum(bool(r.get("shot")) for r in res)})')
