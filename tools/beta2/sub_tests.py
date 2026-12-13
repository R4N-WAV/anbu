"""Data Pack section 6.3: high-PR sub. T(f,L,p) = steady gain at f; dT = T(p) - T(0); E(f) = dT(f) - dT(1 kHz).
Also a common -12 dBFS 997 Hz carrier with a -36 dBFS bass probe (component gain at PR p vs 0, carrier change removed).
usage: python3 sub_tests.py <AnbuRender>"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from concurrent.futures import ThreadPoolExecutor
from mlib import render, tone, FS, GUARD, db
B = sys.argv[1]
F = [20, 25, 32, 40, 50, 63, 80, 100, 125, 200, 1000]
pool = ThreadPoolExecutor(4)
def T(eng, f, L, pr, col):
    x = tone(f, L, 4)
    y = render(B, x, engine=eng, peakReduction=pr, color=col, autoGain=0, mix=100)
    Y = np.fft.rfft(y[-FS - GUARD:-GUARD, 0]); X = np.fft.rfft(x[-FS - GUARD:-GUARD])
    return db(Y[f] / X[f])
flags = []
for eng in (2, 3):
    for col in (0, 50):
        for L in (-24, -12, -6):
            t0 = dict(zip(F, pool.map(lambda f: T(eng, f, L, 0, col), F)))
            for pr in (40, 80, 100):
                tp = dict(zip(F, pool.map(lambda f: T(eng, f, L, pr, col), F)))
                E = {f: (tp[f] - t0[f]) - (tp[1000] - t0[1000]) for f in F}
                absT = max(tp[f] for f in F if 25 <= f <= 80)
                line = ' '.join(f'{f}:{E[f]:+.2f}' for f in F[:-1])
                mark = ''
                if pr == 100 and absT > 0.5: mark += f' ABS T {absT:+.2f} dB'; flags.append((eng, col, L, pr, 'abs'))
                if max(E[f] for f in F if f <= 100) > 3: mark += ' E > +3 dB'; flags.append((eng, col, L, pr, 'E'))
                print(f'engine {eng} C{col:2d} {L:4d} dBFS PR{pr:3d}: E(f) {line}  | max T 25-80 Hz {absT:+.2f}{mark}')
    # carrier + bass probe
    for pr in (80, 100):
        for fb in (40, 63):
            x = tone(997, -12, 4) + tone(fb, -36, 4)
            Y0 = np.fft.rfft(render(B, x, engine=eng, peakReduction=0, color=0)[-FS - GUARD:-GUARD, 0])
            Yp = np.fft.rfft(render(B, x, engine=eng, peakReduction=pr, color=0)[-FS - GUARD:-GUARD, 0])
            rel = db(Yp[fb] / Y0[fb]) - db(Yp[997] / Y0[997])
            print(f'engine {eng} PR{pr} carrier 997 -12 + {fb} Hz -36: bass relative to carrier change {rel:+.2f} dB')
print('flags:', flags if flags else 'none')
