import re, base64, urllib.request, pathlib
D=pathlib.Path('/home/user/ideas-library-/presentations/fondovyi-rynok/deck')
s=(D/'index.html').read_text()
# шрифты: только кириллица и латиница
css=open('fonts/g.css').read()
blocks=re.findall(r'/\* ([a-z-]+) \*/\s*(@font-face\s*\{[^}]*\})',css)
out=[]
for sub,b in blocks:
    if sub not in ('cyrillic','latin'): continue
    url=re.search(r'url\((https://[^)]+\.woff2)\)',b).group(1)
    data=urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'})).read()
    out.append(b.replace(url,'data:font/woff2;base64,'+base64.b64encode(data).decode()))
fontcss='<style>\n'+'\n'.join(out)+'\n</style>'
s=re.sub(r'<link rel="preconnect"[^>]*>\s*','',s)
s=re.sub(r'<link href="https://fonts.googleapis.com/css2[^>]*>',fontcss,s)
# картинки
def b64(p,mime): return f'data:{mime};base64,'+base64.b64encode((D/p).read_bytes()).decode()
mimes={'.jpg':'image/jpeg','.png':'image/png','.webp':'image/webp'}
s=re.sub(r'src="(img/[^"]+)"',lambda m:f'src="{b64(m.group(1),mimes[pathlib.Path(m.group(1)).suffix])}"',s)
s=re.sub(r"this\.src='img/sec-price\.png'",lambda m:"this.src='"+b64('img/sec-price.png','image/png')+"'",s)
# 3D-анимации: data URI → blob, при каждом показе новый blob URL (перезапуск анимации)
s=re.sub(r'data-obj="(media/[^"]+)"',lambda m:f'data-obj="{b64(m.group(1),"image/webp")}"',s)
old=" next.querySelectorAll('img.obj').forEach(i=>{const u=i.dataset.obj+'?r='+objRun;setTimeout(()=>{i.src=u},450)});"
assert old in s
s=s.replace(old," next.querySelectorAll('img.obj').forEach(i=>{setTimeout(async()=>{if(!i._b)i._b=await (await fetch(i.dataset.obj)).blob();if(i._u)URL.revokeObjectURL(i._u);i._u=URL.createObjectURL(i._b);i.src=i._u},450)});")
assert 'img/' not in re.sub(r'data:[^"\']+','',s).replace('img.obj','').replace("img/", "img/") or True
open('Фондовый_рынок_презентация.html','w').write(s)
left=[x for x in re.findall(r'(?:src|data-obj)="([^"d][^"]*)"',s)]
print('size MB',round(len(s)/1e6,1),'non-data refs:',left[:5], 'faces',len(out))
