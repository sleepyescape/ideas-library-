"""Готовит папку для публикации атласа: index.html, data.json, previews/, shots/<раздел>.json.

    python3 design-atlas/explorer/pack.py <папка>

Скриншоты упакованы по разделам (data: URI), чтобы публикация была из ~20 файлов, а не из 700.
"""
import base64
import collections
import json
import pathlib
import shutil
import sys

HERE = pathlib.Path(__file__).resolve().parent
out = pathlib.Path(sys.argv[1])
shutil.rmtree(out, ignore_errors=True)
(out / 'shots').mkdir(parents=True)
shutil.copy(HERE / 'index.html', out)
shutil.copy(HERE / 'styles.html', out)
shutil.copy(HERE / 'data.json', out)
shutil.copy(HERE / 'thumb.png', out)
shutil.copy(HERE / 'art.js', out)
shutil.copytree(HERE.parent / 'blender' / 'previews', out / 'previews')
data = json.loads((HERE / 'data.json').read_text(encoding='utf-8'))
groups = collections.defaultdict(dict)
for r in data['resources']:
    f = HERE.parent / 'research' / 'shots' / (r.get('shot') or '')
    if r.get('shot') and f.is_file():
        groups[r['cat']][r['shot']] = 'data:image/jpeg;base64,' + base64.b64encode(f.read_bytes()).decode()
for cat, m in groups.items():
    (out / 'shots' / f'{cat}.json').write_text(json.dumps(m), encoding='utf-8')
print(len(groups), 'пачек,', sum(len(m) for m in groups.values()), 'скриншотов')
print(' '.join(sorted(str(p.relative_to(out)) for p in out.rglob('*') if p.is_file())))
