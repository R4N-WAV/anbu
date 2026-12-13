"""Data Pack section 5.4: the full plugin at 999.0234 Hz (the archive's coherent bin), PR0, Compress, wet, Auto off,
unity trims, Color 0..100 in steps of 1, at -18 and -6 dBFS. Engines: beta.1 (engine 2, L/R as shipped, graph 0 = left),
centered beta.1 residual (asym 0, colorcand 0), candidate A, candidate B.
Writes <out>.json and prints the checkpoint table and the section 5.4 flags.
usage: python3 color_sweep.py <AnbuRender> <out prefix> [step]"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from concurrent.futures import ThreadPoolExecutor
from mlib import render, harmonics, coherent

B, OUT = sys.argv[1], sys.argv[2]
STEP = int(sys.argv[3]) if len(sys.argv) > 3 else 1
ENGINES = {
    'beta1': dict(engine=2),
    'centered': dict(engine=3, colorcand=0),
    'A': dict(engine=3, colorcand=1),
    'B': dict(engine=3, colorcand=2),
}
COLORS = list(range(0, 101, STEP))
LEVELS = (-18, -6)
X = {lv: coherent(lv) for lv in LEVELS}


def one(job):
    eng, c, lv = job
    y = render(B, X[lv], peakReduction=0, color=c, **ENGINES[eng])
    h = harmonics(y)[0]
    return job, dict(h1=float(h['h1']), dbc=[float(v) for v in h['dbc']], thd=float(h['thd']))


jobs = [(e, c, lv) for e in ENGINES for c in COLORS for lv in LEVELS]
with ThreadPoolExecutor(4) as ex:
    res = dict(ex.map(one, jobs))
data = {e: {str(lv): {str(c): res[(e, c, lv)] for c in COLORS} for lv in LEVELS} for e in ENGINES}
json.dump(data, open(OUT + '.json', 'w'))

print('Color | ' + ' | '.join(f'{e}: THD-18 THD-6 H2/H3 hot dBc H1-6' for e in ENGINES))
for c in (0, 10, 25, 50, 65, 85, 100):
    if c not in COLORS: continue
    cells = []
    for e in ENGINES:
        q, h = data[e]['-18'][str(c)], data[e]['-6'][str(c)]
        cells.append(f"{q['thd']:.4f} {h['thd']:.4f} {h['dbc'][0]:6.1f}/{h['dbc'][1]:6.1f} {h['h1']:+.3f}")
    print(f'{c:5d} | ' + ' | '.join(cells))

print('\nsection 5.4 flags (H1 step > 0.15 dB per point; > 3 dB jump in a harmonic above -70 dBc after C10; THD reversal)')
for e in ENGINES:
    flags = []
    for lv in LEVELS:
        d = data[e][str(lv)]
        for c0, c1 in zip(COLORS[:-1], COLORS[1:]):
            a, b = d[str(c0)], d[str(c1)]
            if abs(b['h1'] - a['h1']) > 0.15 * STEP: flags.append(f'{lv} H1 step {c0}->{c1} {b["h1"]-a["h1"]:+.3f}')
            if c0 >= 10:
                for m in range(19):
                    if max(a['dbc'][m], b['dbc'][m]) > -70 and abs(b['dbc'][m] - a['dbc'][m]) > 3:
                        flags.append(f'{lv} H{m+2} jump {c0}->{c1} {a["dbc"][m]:.1f}->{b["dbc"][m]:.1f}')
            if c0 >= 1 and b['thd'] < a['thd'] * 0.98: flags.append(f'{lv} THD reversal {c0}->{c1} {a["thd"]:.4f}->{b["thd"]:.4f}')
    print(f'  {e:9s}: ' + ('none' if not flags else f'{len(flags)}: ' + '; '.join(flags[:12]) + (' ...' if len(flags) > 12 else '')))
