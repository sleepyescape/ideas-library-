"""Слои из layers.js → PPTX с родными анимациями PowerPoint (появляются сами, без кликов)."""
import json, sys, pathlib, glob
from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.util import Emu
from lxml import etree

L = pathlib.Path(sys.argv[1]); dst = sys.argv[2]; notes = pathlib.Path(sys.argv[3]).read_text(encoding='utf-8').split('\n\n')
MEGA = sorted(glob.glob(sys.argv[4] + '/f*.png'))
K = 9525  # EMU на css-пиксель (1280 → 12192000)
meta = json.load(open(L / 'layers.json'))
NS = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'


def trim(png):
    im = Image.open(png).convert('RGBA'); bb = im.getchannel('A').getbbox()
    if not bb: return None
    out = png.with_name(png.stem + '_t.png'); im.crop(bb).save(out)
    return out, bb


def mega_gif(i, box, bg):
    x, y, w, h = box; m = 70
    x0, y0, x1, y1 = max(0, x - m), max(0, y - m), min(1280, x + w + m), min(720, y + h + m)
    s = 1.5
    base = Image.open(bg).convert('RGBA').crop((int(x0 * s), int(y0 * s), int(x1 * s), int(y1 * s)))
    frames0 = [Image.open(f).convert('RGBA') for f in MEGA]
    bb = frames0[0].getbbox()
    for f in frames0[1:]:
        b2 = f.getbbox(); bb = (min(bb[0], b2[0]), min(bb[1], b2[1]), max(bb[2], b2[2]), max(bb[3], b2[3]))
    frames0 = [f.crop(bb) for f in frames0]
    fw, fh = frames0[0].size; k = min(w * s / fw, h * s / fh)
    mw, mh = int(fw * k), int(fh * k); ox, oy = int((x - x0) * s + (w * s - mw) / 2), int((y - y0) * s + (h * s - mh) / 2)
    cx, cy = (x - x0 + w * .62) * s, (y - y0 + h * .58) * s
    out = []
    N, T = 30, 2.4
    for j in range(N):
        t = j / N * T
        fr = base.copy(); ov = Image.new('RGBA', fr.size, (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
        for r in range(3):
            p = ((t - r * .8) % T) / T; e = 1 - (1 - p) ** 2.2
            rad = 60 * s * (.6 + 3.6 * e); a = int(255 * .9 * (1 - p))
            d.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), outline=(215, 38, 30, a), width=int(5 * s))
        fr.alpha_composite(ov)
        mf = frames0[int(t / T * len(frames0)) % len(frames0)].resize((mw, mh), Image.LANCZOS)
        fr.alpha_composite(mf, (ox, oy))
        out.append(fr.convert('RGB').quantize(256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE))
    f = L / f's{i}_mega.gif'
    out[0].save(f, save_all=True, append_images=out[1:], duration=int(T * 1000 / N), loop=0, disposal=1)
    return f, (x0, y0, x1 - x0, y1 - y0)


ids = iter(range(3, 10 ** 6))


def eff(spid, fx, delay):
    a, b = next(ids), next(ids)
    vis = f'<p:set><p:cBhvr><p:cTn id="{b}" dur="1" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst></p:cTn><p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl><p:attrNameLst><p:attrName>style.visibility</p:attrName></p:attrNameLst></p:cBhvr><p:to><p:strVal val="visible"/></p:to></p:set>'
    def anim(attr, v0, v1, dur=750):
        return (f'<p:anim calcmode="lin" valueType="num"><p:cBhvr additive="base"><p:cTn id="{next(ids)}" dur="{dur}" fill="hold" decel="100000"/><p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>'
                f'<p:attrNameLst><p:attrName>{attr}</p:attrName></p:attrNameLst></p:cBhvr><p:tavLst><p:tav tm="0"><p:val><p:strVal val="{v0}"/></p:val></p:tav>'
                f'<p:tav tm="100000"><p:val><p:strVal val="{v1}"/></p:val></p:tav></p:tavLst></p:anim>')
    def fade(dur=600, flt='fade'):
        return f'<p:animEffect transition="in" filter="{flt}"><p:cBhvr><p:cTn id="{next(ids)}" dur="{dur}"/><p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl></p:cBhvr></p:animEffect>'
    if fx == 'rise':
        pid, sub, body = 42, 0, fade(700) + anim('ppt_x', '#ppt_x', '#ppt_x') + anim('ppt_y', '#ppt_y+0.04', '#ppt_y')
    elif fx == 'left':
        pid, sub, body = 47, 0, fade(700) + anim('ppt_x', '#ppt_x-0.04', '#ppt_x') + anim('ppt_y', '#ppt_y', '#ppt_y')
    elif fx == 'wipe':
        pid, sub, body = 22, 8, fade(1200, 'wipe(left)')
    elif fx == 'pop':
        pid, sub, body = 53, 16, fade(500) + anim('ppt_w', '#ppt_w*0.6', '#ppt_w', 650) + anim('ppt_h', '#ppt_h*0.6', '#ppt_h', 650)
    elif fx == 'stamp':
        pid, sub, body = 53, 16, fade(250) + anim('ppt_w', '#ppt_w*2.4', '#ppt_w', 380) + anim('ppt_h', '#ppt_h*2.4', '#ppt_h', 380)
    else:  # gif / fade
        pid, sub, body = 10, 0, fade(700)
    return (f'<p:par><p:cTn id="{a}" presetID="{pid}" presetClass="entr" presetSubtype="{sub}" fill="hold" nodeType="withEffect">'
            f'<p:stCondLst><p:cond delay="{int(delay)}"/></p:stCondLst><p:childTnLst>{vis}{body}</p:childTnLst></p:cTn></p:par>')


def timing(effects):
    global ids
    ids = iter(range(5, 10 ** 6))
    inner = ''.join(eff(*e) for e in effects)
    return etree.fromstring(
        f'<p:timing {NS}><p:tnLst><p:par><p:cTn id="1" dur="indefinite" restart="never" nodeType="tmRoot"><p:childTnLst>'
        f'<p:seq concurrent="1" nextAc="seek"><p:cTn id="2" dur="indefinite" nodeType="mainSeq"><p:childTnLst>'
        f'<p:par><p:cTn id="3" fill="hold"><p:stCondLst><p:cond delay="indefinite"/><p:cond evt="onBegin" delay="0"><p:tn val="2"/></p:cond></p:stCondLst><p:childTnLst>'
        f'<p:par><p:cTn id="4" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst><p:childTnLst>{inner}</p:childTnLst></p:cTn></p:par>'
        f'</p:childTnLst></p:cTn></p:par></p:childTnLst></p:cTn>'
        f'<p:prevCondLst><p:cond evt="onPrev" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:prevCondLst>'
        f'<p:nextCondLst><p:cond evt="onNext" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:nextCondLst></p:seq>'
        f'</p:childTnLst></p:cTn></p:par></p:tnLst></p:timing>')


prs = Presentation(); prs.slide_width, prs.slide_height = Emu(12192000), Emu(6858000)
for i, sm in enumerate(meta, 1):
    sl = prs.slides.add_slide(prs.slide_layouts[6])
    bg = L / f's{i}_bg.png'
    sl.shapes.add_picture(str(bg), 0, 0, prs.slide_width, prs.slide_height)
    effects = []
    for ly in sorted(sm['layers'], key=lambda l: l['delay']):
        if ly['fx'] == 'gif':
            f, (x, y, w, h) = mega_gif(i, ly['box'], bg)
            pic = sl.shapes.add_picture(str(f), Emu(int(x * K)), Emu(int(y * K)), Emu(int(w * K)), Emu(int(h * K)))
            # GIF ниже текста: сразу после фона
            sp = pic._element; tree = sp.getparent(); tree.remove(sp); tree.insert(3, sp)
        else:
            r = trim(L / ly['file'])
            if not r: continue
            f, (bx0, by0, bx1, by1) = r
            x, y = ly['clip'][0] + bx0 / 1.5, ly['clip'][1] + by0 / 1.5
            pic = sl.shapes.add_picture(str(f), Emu(int(x * K)), Emu(int(y * K)), Emu(int((bx1 - bx0) / 1.5 * K)), Emu(int((by1 - by0) / 1.5 * K)))
        effects.append((pic.shape_id, ly['fx'], ly['delay'] - 350))
    if i - 1 < len(notes): sl.notes_slide.notes_text_frame.text = notes[i - 1].strip()
    el = sl._element
    if i > 1:
        tr = etree.fromstring(f'<p:transition {NS} spd="slow"><p:push dir="l"/></p:transition>')
        P = '{http://schemas.openxmlformats.org/presentationml/2006/main}'
        anc = el.find(P + 'clrMapOvr'); anc = anc if anc is not None else el.find(P + 'cSld')
        el.insert(list(el).index(anc) + 1, tr)
    el.append(timing(effects))
prs.save(dst); print('ok', dst)
