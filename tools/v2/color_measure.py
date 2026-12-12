import sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rlib import *
import json
res = {}
print(f"{'path':8} {'f':>5} " + " ".join(f"{c:>18}" for c in (0, 10, 25, 50, 65, 100)))
for f in (100, 1000):
    for name, b, extra in (('v1', V1, {}), ('A', V2, {'variant': 'A'}), ('B', V2, {'variant': 'B'}), ('C', V2, {'variant': 'C'})):
        row = []
        for c in (0, 10, 25, 50, 65, 100):
            x = sine(f, -12, 1.5)
            y = render(b, x, peakReduction=0, color=c, mix=100, **extra)
            a, dc = harmonics(y[:, 0], f)
            thd = 100 * np.linalg.norm(a[1:]) / a[0]
            row.append((thd, db(a[1] / a[0]), db(a[2] / a[0]), db(a[0] / 10 ** (-12 / 20))))
            res[f"{name}_{f}_{c}"] = dict(thd=thd, h2=db(a[1]/a[0]), h3=db(a[2]/a[0]), fund_db=db(a[0]/10**(-12/20)), dc=dc)
        print(f"{name:8} {f:5d} " + " ".join(f"{t:5.2f}%{h2:6.1f}{h3:6.1f}" for t, h2, h3, g in row))
json.dump(res, open(os.environ.get('ANBU_OUT', '.') + '/color_measure.json', 'w'), indent=1)
