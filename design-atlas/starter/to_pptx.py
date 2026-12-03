"""to_pptx.py — папка PNG → PPTX 16:9, каждый PNG на весь слайд.

    pip install python-pptx
    python3 to_pptx.py out/ deck.pptx [--notes notes.txt]

notes.txt (необязательно): заметки докладчика, по абзацу на слайд, абзацы через пустую строку.
"""
import argparse
import pathlib

from pptx import Presentation
from pptx.util import Emu

ap = argparse.ArgumentParser()
ap.add_argument('src')
ap.add_argument('dst')
ap.add_argument('--notes')
a = ap.parse_args()

pngs = sorted(pathlib.Path(a.src).glob('*.png'))
notes = pathlib.Path(a.notes).read_text(encoding='utf-8').split('\n\n') if a.notes else []
prs = Presentation()
prs.slide_width, prs.slide_height = Emu(12192000), Emu(6858000)  # 13.333 × 7.5 дюйма
blank = prs.slide_layouts[6]
for i, png in enumerate(pngs):
    s = prs.slides.add_slide(blank)
    s.shapes.add_picture(str(png), 0, 0, prs.slide_width, prs.slide_height)
    if i < len(notes) and notes[i].strip():
        s.notes_slide.notes_text_frame.text = notes[i].strip()
prs.save(a.dst)
print(f'{len(pngs)} слайдов → {a.dst}')
