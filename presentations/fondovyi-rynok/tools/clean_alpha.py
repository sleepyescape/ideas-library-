import sys, glob, os, numpy as np
from PIL import Image
src, dst = sys.argv[1:3]; os.makedirs(dst, exist_ok=True)
for f in sorted(glob.glob(src + '/f_*.png')):
    a = np.array(Image.open(f).convert('RGBA'))
    al = a[..., 3].astype(np.int16)
    al = np.where(al < 10, 0, al)              # убрать почти нулевую прозрачность «ловца теней»
    a[..., 3] = al.astype(np.uint8)
    a[al == 0, :3] = 0                          # пустые пиксели — без цвета, чтобы не всплывал ореол
    Image.fromarray(a).save(os.path.join(dst, os.path.basename(f)))
