# §7: strongest folded harmonic (dBc) for high tones at Color 100 / 65, PR 0 and PR 40; integer-cycle 1 s windows
import sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rlib import *
fs = 48000
def folds(y, f, fs):
    seg = y[-fs:]; Y = np.abs(np.fft.rfft(seg)) / fs * 2
    fund = Y[f]; worst = -300; tot = 0
    harm = {f * k for k in range(1, 40) if f * k < fs / 2}
    seen = set()
    for k in range(2, 40):
        fk = k * f
        if fk < fs / 2: continue
        a = abs(fk - round(fk / fs) * fs)
        if a in harm or a in seen or a == 0 or a < 20 or a > 20000: continue
        seen.add(a); v = Y[int(a)]; tot += v * v; worst = max(worst, db(v / fund))
    return worst, 10 * np.log10(tot / fund**2 + 1e-30)
configs = [('v1 4x IIR', V1, {}), ('v2 4x FIR', V2, {}), ('v2 4x IIR', V2, {'osiir': 1}), ('v2 8x FIR', V2, {'factor': 8})]
print(f"{'tone':>7} {'col':>4} {'PR':>3} " + " ".join(f"{c[0]:>22}" for c in configs))
for f in (6000, 10000, 15000):
    for col, pr in ((100, 0), (65, 0), (100, 40)):
        out = []
        for name, b, ex in configs:
            y = render(b, sine(f, -6, 2.0), peakReduction=pr, color=col, **ex)
            w, t = folds(y[:, 0], f, fs); out.append(f"{w:7.1f} worst {t:7.1f} sum")
        print(f"{f:7d} {col:4d} {pr:3d} " + " ".join(f"{o:>22}" for o in out))
