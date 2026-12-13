import json, sys, pathlib
from pptx import Presentation
from pptx.util import Emu
src, dst, script = sys.argv[1:4]
S = json.load(open(script)); names = ['Егор', 'Злата', 'Альбина']
pngs = sorted(pathlib.Path(src).glob('[0-9][0-9].png'))
prs = Presentation(); prs.slide_width, prs.slide_height = Emu(12192000), Emu(6858000)
for i, png in enumerate(pngs):
    sl = prs.slides.add_slide(prs.slide_layouts[6])
    sl.shapes.add_picture(str(png), 0, 0, prs.slide_width, prs.slide_height)
    if i < len(S):
        sl.notes_slide.notes_text_frame.text = f'Говорит: {names[i % 3]}\n\n{S[i][1]}'
prs.save(dst); print(len(pngs), 'slides ->', dst)
