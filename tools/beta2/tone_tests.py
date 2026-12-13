"""Data Pack section 4: linear shape at C50 (impulse at -18 dBFS, like PluginDoctor 'Linear'), relative to 1 kHz.
usage: python3 tone_tests.py <AnbuRender>"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from mlib import impulse_response, at
B = sys.argv[1]
F = [50, 100, 200, 500, 1000, 5000, 10000, 16000]
def shape(**kw):
    f, H = impulse_response(B, **kw)
    g = 20 * np.log10(at(f, H, F + [1000]))
    return g[:-1] - g[-1], g[-1]
t0 = time.time()
rows = {}
for name, kw in [('beta.1 (L/R mean)', dict(engine=2)), ('beta.1 L', dict(engine=2)), ('beta.2 centered', dict(engine=3)),
                 ('beta.2 + audition', dict(engine=3, tonea=1)), ('beta.2 C0', dict(engine=3)), ('beta.1 C0', dict(engine=2))]:
    col = 0 if 'C0' in name else 50
    s, abs1k = shape(peakReduction=0, color=col, **kw)
    if name == 'beta.1 (L/R mean)': v = s.mean(1)
    elif name == 'beta.1 L': v = s[:, 0]
    else: v = s.mean(1)
    rows[name] = v
    print(f'{name:20s} ' + ' '.join(f'{x:+7.3f}' for x in v) + f'   |abs 1k L,R| {abs1k[0]:+.4f} {abs1k[1]:+.4f}')
print('Hz                   ' + ' '.join(f'{q:7d}' for q in F))
d = rows['beta.2 + audition'] - rows['beta.2 centered']
print('audition effect      ' + ' '.join(f'{x:+7.3f}' for x in d) + '   (Pack: +.658 +.646 +.592 +.285 0 -.269 -.362 -.189)')
print('centered - beta.1 mean ' + ' '.join(f'{x:+7.3f}' for x in rows['beta.2 centered'] - rows['beta.1 (L/R mean)']))
print(f'({time.time()-t0:.1f} s)')
