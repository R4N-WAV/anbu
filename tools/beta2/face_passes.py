"""Data Pack section 8.6.1: locate the plate clouding with separated passes of the real face scene.
Builds the full face exactly as tools/face/assets.py does and writes, into <out dir>:
  albedo.png    the albedo map only (no light)            -> blotches here = material
  rough.png     the roughness map
  neutral.png   a render with every albedo set to one grey -> blotches here = normals / roughness / light sampling
  full.png      the normal composite
Optionally disables named procedural noise fields (comma list, or 'all') to isolate each one.
usage: python3 face_passes.py <render_rig> <work dir> <out dir> [noise_off=plate_c,plate_h,...] [samples=48]"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'face'))
import numpy as np
from PIL import Image

rig, work, out = sys.argv[1:4]
opts = dict(a.split('=', 1) for a in sys.argv[4:])
off = set(opts.get('noise_off', '').split(',')) - {''}
samples = int(opts.get('samples', 48))
sys.argv = [sys.argv[0], rig, work]           # assets.py reads argv[1:3]
import assets as A                            # noqa: E402
import strip                                   # noqa: E402

_noise = strip.noise
def noise(sc, sl, name, sigma_u, amp):
    if 'all' in off or name in off:
        return np.zeros((sl[0].stop - sl[0].start, sl[1].stop - sl[1].start), np.float32)
    return _noise(sc, sl, name, sigma_u, amp)
strip.noise = noise
A.hw.noise = noise
A.S.strip.noise = noise if hasattr(A.S, 'strip') else noise

os.makedirs(out, exist_ok=True)
st = A.rest_state()
A.T.ST.clear(); A.T.ST.update(st)
A.T.ELEMENTS.clear(); A.T.PRINTED.clear(); A.S.GLASS.clear()
sc = A.Scene((0, 0, A.W, A.H), A.hw.K)
A.T.build(sc, A.VARIANT)

def srgb(lin):
    a = np.clip(lin, 0, 1)
    return (np.where(a <= 0.0031308, a * 12.92, 1.055 * np.power(a, 1 / 2.4) - 0.055) * 255 + 0.5).astype(np.uint8)

ss = A.hw.SS
def down(a):
    H, W = a.shape[0] // ss * ss, a.shape[1] // ss * ss
    return a[:H, :W].reshape(H // ss, ss, W // ss, ss, *a.shape[2:]).mean(axis=(1, 3))

Image.fromarray(srgb(down(sc.alb))).save(os.path.join(out, 'albedo.png'))
Image.fromarray((np.clip(down(sc.rough), 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(out, 'rough.png'))
full = A.S.render(sc, rig, os.path.join(work, 'a'), samples)
Image.fromarray(full).save(os.path.join(out, 'full.png'))
alb = sc.alb.copy()
sc.alb[:] = 0.40
Image.fromarray(A.S.render(sc, rig, os.path.join(work, 'a'), samples)).save(os.path.join(out, 'neutral.png'))
sc.alb[:] = alb
print('passes written to', out, 'noise off:', sorted(off) or 'none')
