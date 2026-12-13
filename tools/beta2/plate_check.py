"""Data Pack section 8.6.7: clouding on blank plate patches of a rendered face (2 px per design unit).
For each patch: luminance (linear), fit a plane (the intended lighting), low-pass the residual at ~3 % of the panel
width (sigma 15.6 design units) -> 'cloud' RMS; the high-pass remainder -> 'grain' RMS. In % of the patch mean.
usage: python3 plate_check.py <bg.jpg|png> [more faces ...]"""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

K = 2.0
PATCHES = {   # design units: x0, y0, x1, y1 (no print, no intended shadows)
    'cream top left': (12, 230, 120, 380),
    'cream left of dial': (40, 690, 120, 700 - 2) if False else (8, 700, 22, 1120),
    'cream bottom': (40, 1196, 180, 1232),
    'cream inside DYNAMICS': (40, 600, 110, 660),
    'burgundy lower left': (40, 1000, 110, 1080),
    'burgundy right of Mix': (230, 1010, 300, 1080),
    'burgundy right edge': (440, 1000, 470, 1080),
}


def lum(a):
    c = a.astype(np.float64) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]


def measure(path):
    a = np.asarray(Image.open(path).convert('RGB'))
    L = lum(a)
    out = {}
    for name, (x0, y0, x1, y1) in PATCHES.items():
        p = L[int(y0 * K):int(y1 * K), int(x0 * K):int(x1 * K)]
        yy, xx = np.mgrid[0:p.shape[0], 0:p.shape[1]]
        A = np.stack([np.ones(p.size), xx.ravel(), yy.ravel()], 1)
        co, *_ = np.linalg.lstsq(A, p.ravel(), rcond=None)
        r = p - (A @ co).reshape(p.shape)
        lo = ndimage.gaussian_filter(r, 15.6 * K * 0.33, mode='reflect')   # ~3 % width scale (sigma = 1/3 of it)
        mid = ndimage.gaussian_filter(r, 2.0 * K, mode='reflect') - lo     # 2..15 unit mottling
        m = p.mean()
        out[name] = (100 * lo.std() / m, 100 * mid.std() / m, 100 * (r - lo - mid).std() / m)
    return out


faces = sys.argv[1:]
res = [measure(f) for f in faces]
print('patch'.ljust(30) + ''.join(f'| {f[-28:]:>28s} ' for f in faces))
print(''.ljust(30) + ''.join('|  cloud %  mottle %  grain % ' for _ in faces))
for name in PATCHES:
    print(name.ljust(30) + ''.join(f'|  {r[name][0]:6.3f}   {r[name][1]:6.3f}   {r[name][2]:6.3f} ' for r in res))
for i, f in enumerate(faces):
    c = np.sqrt(np.mean([v[0] ** 2 + v[1] ** 2 for v in res[i].values()]))
    print(f'{f}: combined cloud+mottle RMS {c:.3f} %')
