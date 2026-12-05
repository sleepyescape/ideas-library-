import json, sys
from docx import Document
from docx.shared import Pt, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
S=json.load(open(sys.argv[1])); out=sys.argv[2]
names=['Егор','Злата','Альбина']; cols={'Егор':RGBColor(0x1F,0x6F,0xD1),'Злата':RGBColor(0xD9,0x3A,0x2B),'Альбина':RGBColor(0x1F,0x8F,0x4E)}
d=Document()
for s in d.sections: s.left_margin=s.right_margin=Cm(2); s.top_margin=s.bottom_margin=Cm(1.8)
st=d.styles['Normal']; st.font.name='Arial'; st.font.size=Pt(12)
st.element.rPr.rFonts.set(qn('w:eastAsia'),'Arial')
h=d.add_heading('Мировой фондовый рынок и ловушки мышления инвестора',0)
p=d.add_paragraph('Текст выступления по слайдам. Порядок: Егор → Злата → Альбина, по одному слайду, дальше по кругу. 25 слайдов, ≈40–60 с на слайд, всего ≈20 минут.')
# сводная таблица
t=d.add_table(rows=1,cols=3); t.style='Light Grid Accent 1'
for i,n in enumerate(names):
    c=t.rows[0].cells[i]; c.text=''; r=c.paragraphs[0].add_run(n); r.bold=True; r.font.color.rgb=cols[n]
row=t.add_row().cells
for i,n in enumerate(names):
    row[i].text=', '.join(str(k+1) for k in range(len(S)) if k%3==i)
d.add_paragraph()
for k,(title,text) in enumerate(S):
    n=names[k%3]
    hp=d.add_paragraph(); hp.paragraph_format.space_before=Pt(14); hp.paragraph_format.keep_with_next=True
    r=hp.add_run(f'Слайд {k+1}. {title}'); r.bold=True; r.font.size=Pt(14)
    r=hp.add_run(f'   — {n}'); r.bold=True; r.font.size=Pt(14); r.font.color.rgb=cols[n]
    tp=d.add_paragraph(text); tp.paragraph_format.line_spacing=1.25
    w=len(text.split()); tp2=d.add_paragraph(); r=tp2.add_run(f'≈{round(w/2.3)} с · {w} слов'); r.italic=True; r.font.size=Pt(9); r.font.color.rgb=RGBColor(0x88,0x88,0x88)
d.save(out); print('ok',out)
