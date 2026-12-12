# §6: static slope above the knee (fit over 6-18 dB above the measured onset) and burst peaks, Auto Gain off
import sys, json; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rlib import *
from scipy.signal import resample_poly
fs = 48000; levels = np.arange(-50, 1, 2.0); res = {}
def static(b, f, pr, mode, ex):
    # one render per level would be slow: a staircase of 2.5 s steps, read the last 0.5 s of each
    seg = int(2.5 * fs); x = np.concatenate([sine(f, L, 2.5) for L in levels])
    y = render(b, x, peakReduction=pr, color=0, mode=mode, **ex)[:, 0]
    out = []
    for k, L in enumerate(levels):
        s = y[k * seg + seg - fs // 2:(k + 1) * seg]; out.append(db(np.sqrt(2 * np.mean(s ** 2))))
    return np.array(out)
def slope(out):
    g = out - levels; onset = None
    for k in range(len(levels)):
        if g[k] < g[0] - 1.0: onset = levels[k]; break
    if onset is None: return None, None
    sel = (levels >= onset + 6) & (levels <= onset + 18)
    if sel.sum() < 3: return onset, None
    s = np.polyfit(levels[sel], out[sel], 1)[0]
    return onset, (1 / s if s > 1e-3 else float('inf'))
print("static ratio above knee (1 kHz unless noted): onset dBFS / ratio")
for name, b, ex in (('v1', V1, {}), ('v2', V2, {})):
    for f in (100, 997, 5000):
        row = []
        for pr in (20, 40, 60, 80, 100):
            for mode in (0, 1):
                o, r = slope(static(b, f, pr, mode, ex)); res[f"{name}_{f}_{pr}_{mode}"] = (o, r)
                row.append(f"{'C' if mode == 0 else 'L'}{pr}:{'-' if o is None else int(o)}/{'-' if r is None else f'{r:.1f}'}")
        print(f"{name} {f:5d} Hz  " + "  ".join(row))
# bursts: 1/10/100 ms at 0 dBFS after -30 dBFS, PR 40 and 80, Limit; first/final sample peaks, true peak (4x)
print("\nburst peaks in Limit, Output 0 and +6 dB: sample peak dBFS / true peak dBTP (4x)")
for name, b, ex in (('v1', V1, {}), ('v2', V2, {})):
    for pr in (40, 80):
        for outg in (0, 6):
            row = []
            for ms in (1, 10, 100):
                x = np.concatenate([sine(997, -30, 1.0), sine(997, 0, ms / 1000), sine(997, -30, 1.0)])
                y = render(b, x, peakReduction=pr, color=25, mode=1, outputGain=outg, **ex)
                sp = db(np.abs(y).max()); tp = db(np.abs(resample_poly(y, 4, 1, axis=0)).max())
                row.append(f"{ms}ms {sp:+.2f}/{tp:+.2f}"); res[f"burst_{name}_{pr}_{outg}_{ms}"] = (sp, tp)
            print(f"{name} PR{pr} Out{outg:+d}  " + "   ".join(row))
json.dump(res, open(os.environ.get('ANBU_OUT', '.') + '/limit_measure.json', 'w'), indent=1, default=float)
