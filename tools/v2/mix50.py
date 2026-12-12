import sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rlib import *
fs = 48000; rng = np.random.default_rng(3); x = 0.05 * rng.standard_normal(fs * 4)
def tf(y):
    from scipy.signal import csd, welch
    f, Pxy = csd(x[fs:], y[fs:, 0], fs, nperseg=8192); _, Pxx = welch(x[fs:], fs, nperseg=8192)
    H = Pxy / Pxx; return f, 20 * np.log10(np.abs(H))
for name, b, ex in (('v1 4x IIR', V1, {}), ('v2 4x FIR', V2, {}), ('v2 4x IIR', V2, {'osiir': 1})):
    for mix in (100, 50):
        f, H = tf(render(b, x, peakReduction=0, color=0, mix=mix, **ex))
        sel = lambda lo, hi: H[(f >= lo) & (f <= hi)]
        print(f"{name:10} Mix {mix:3d}: dev 20-5k {np.ptp(sel(20,5000)):.2f} dB, 5-15k min {sel(5000,15000).min():+.2f} max {sel(5000,15000).max():+.2f}, 15-20k min {sel(15000,20000).min():+.2f}")
