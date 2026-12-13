"""Data Pack section 5.3/5.4 extra probes through the full plugin (PR0, Compress, wet, Auto off) at the seven knots:
level ladder, bass (60 / 200 Hz THD, 60 Hz H3), IMD (400+430, 60+7000), DC, fold (C100 9700 Hz at -6 dBFS), and
the equal-scaling control for candidate A (u = v chosen to match A's hot C50 THD).
usage: python3 color_extra.py <AnbuRender>"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from concurrent.futures import ThreadPoolExecutor
from mlib import render, harmonics, coherent, tone, db, FS, GUARD

B = sys.argv[1]
ENG = {'beta1': dict(engine=2), 'A': dict(engine=3, colorcand=1), 'B': dict(engine=3, colorcand=2)}
KNOTS = (0, 10, 25, 50, 65, 85, 100)
pool = ThreadPoolExecutor(4)


def spec(y):        # 1 Hz bins, last second before the guard, left channel
    return np.fft.rfft(y[-FS - GUARD:-GUARD, 0]) * 2 / FS


def thd_int(Y, f):
    h1 = abs(Y[f]); m = np.arange(2, 21) * f; m = m[m < len(Y)]
    return 100 * np.sqrt(np.sum(abs(Y[m]) ** 2)) / h1, db(Y[3 * f] / Y[f])


def probes(e, c):
    kw = dict(peakReduction=0, color=c, **ENG[e])
    out = {}
    out['ladder'] = [harmonics(render(B, coherent(lv), **kw))[0]['thd'] for lv in (-36, -24, -12, -3, -1)]
    y60 = render(B, tone(60, -6, 3), **kw); Y60 = spec(y60)
    out['60'] = thd_int(Y60, 60)
    out['dc'] = db(np.mean(y60[-FS - GUARD:-GUARD, 0]))
    out['200'] = thd_int(spec(render(B, tone(200, -6, 3), **kw)), 200)
    Y = spec(render(B, tone(400, -12, 3) + tone(430, -12, 3), **kw))
    out['imd1'] = [db(Y[f] / Y[430]) for f in (30, 370, 460)]
    Y = spec(render(B, tone(60, -9, 3) + tone(7000, -21, 3), **kw))
    out['imd2'] = [db(Y[f] / Y[7000]) for f in (6880, 6940, 7060, 7120)]
    y = render(B, tone(60, -36, 3) + tone(997, -12, 3), **kw)          # common carrier + bass probe
    out['peak'] = db(np.abs(y[:-GUARD]).max())
    return e, c, out


jobs = [pool.submit(probes, e, c) for e in ENG for c in KNOTS]
R = {}
for j in jobs:
    e, c, o = j.result(); R[(e, c)] = o
print('THD20 % ladder at 999 Hz: -36 -24 -12 -3 -1 dBFS')
for e in ENG:
    for c in KNOTS:
        print(f'  {e:5s} C{c:3d}: ' + ' '.join(f'{v:8.4f}' for v in R[(e, c)]['ladder']))
print('\nbass and DC: 60 Hz -6 THD20 % / H3 dBc, 200 Hz -6 THD20 %, DC dBFS at 60 Hz')
for e in ENG:
    print(f'  {e:5s} ' + ' | '.join(f"C{c} {R[(e,c)]['60'][0]:.3f}/{R[(e,c)]['60'][1]:.1f} {R[(e,c)]['200'][0]:.3f} {R[(e,c)]['dc']:.0f}" for c in KNOTS))
print('\nIMD: 400+430 Hz -12 each -> 30 / 370 / 460 Hz dBc re 430;  60 Hz -9 + 7 kHz -21 -> 6880 / 6940 / 7060 / 7120 dBc re 7 kHz')
for e in ENG:
    for c in KNOTS[1:]:
        o = R[(e, c)]
        print(f'  {e:5s} C{c:3d}: ' + ' '.join(f'{v:7.1f}' for v in o['imd1']) + '  |  ' + ' '.join(f'{v:7.1f}' for v in o['imd2']))

print('\nfold: C100, 9700 Hz at -6 dBFS; non-harmonic energy 1..20000 Hz (all bins except 9700 and 19400) re H1')
for e in ENG:
    Y = spec(render(B, tone(9700, -6, 3), peakReduction=0, color=100, **ENG[e]))
    mask = np.ones(20001, bool); mask[[0, 9700, 19400]] = False
    print(f'  {e:5s}: {db(np.sqrt(np.sum(abs(Y[:20001][mask]) ** 2)) / abs(Y[9700])):.2f} dBc')

print('\nequal-scaling control for A at C50 (u = v = k matched to A\'s hot THD; Data Pack section 5.1)')
target = harmonics(render(B, coherent(-6), peakReduction=0, color=50, **ENG['A']))[0]['thd']
lo, hi = 0.0, 1.0
for _ in range(14):
    k = 0.5 * (lo + hi)
    t = harmonics(render(B, coherent(-6), peakReduction=0, color=50, engine=3, colorcand=1, au=k, av=k))[0]['thd']
    lo, hi = (k, hi) if t < target else (lo, k)
h = harmonics(render(B, coherent(-6), peakReduction=0, color=50, engine=3, colorcand=1, au=k, av=k))[0]
a = harmonics(render(B, coherent(-6), peakReduction=0, color=50, **ENG['A']))[0]
print(f'  A table (u .13, v .55): THD {a["thd"]:.4f} %  H2 {a["dbc"][0]:.2f}  H3 {a["dbc"][1]:.2f}  H1 {a["h1"]:+.3f}')
print(f'  equal u = v = {k:.4f}:  THD {h["thd"]:.4f} %  H2 {h["dbc"][0]:.2f}  H3 {h["dbc"][1]:.2f}  H1 {h["h1"]:+.3f}')
