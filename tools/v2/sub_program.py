# §3 in the full plugin on programme material: bass (25-80 Hz) vs vocal band (300 Hz-3 kHz) balance change, and
# vocal-band pumping (std of the 50 ms band level in dB), v1 vs v2, Auto Gain off and on.
import sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rlib import *
from corpus import vocal, drums, bass808, FS
from scipy.signal import butter, sosfilt
rng = np.random.default_rng(77); dur = 16
voc = vocal(dur, rng); kick = drums(dur, rng); b808 = bass808(dur, rng, 40)
sigs = {'kick+808 alone': kick * 0.7 + b808, 'vocal+kick+808': voc + 0.5 * kick + 0.6 * b808, '808 sustained alone': b808}
lo = butter(4, [25, 80], 'bandpass', fs=FS, output='sos'); mid = butter(4, [300, 3000], 'bandpass', fs=FS, output='sos')
def band_db(x, sos): y = sosfilt(sos, x); return 10 * np.log10(np.mean(y[4 * FS:] ** 2) + 1e-30)
def pump(x, sos):
    y = sosfilt(sos, x)[4 * FS:]; w = int(0.05 * FS); e = np.array([np.mean(y[i:i + w] ** 2) for i in range(0, len(y) - w, w)])
    e = e[e > e.max() * 1e-3]; return np.std(10 * np.log10(e))
print(f"{'signal':22} {'PR':>4} {'AG':>3}   tilt = (bass - mid) out - in, dB       vocal-band pumping (dB std)")
for name, x in sigs.items():
    xs = np.stack([x, x], 1)
    tin = band_db(x, lo) - band_db(x, mid)
    for pr in (60, 80, 90, 100):
        for ag in (0, 1):
            r = []
            for tag, bn in (('v1', V1), ('v2', V2)):
                y = render(bn, xs, peakReduction=pr, color=25, autoGain=ag)[:, 0]
                r.append((band_db(y, lo) - band_db(y, mid) - tin, pump(y, mid)))
            print(f"{name:22} {pr:4d} {ag:3d}   v1 {r[0][0]:+6.2f}  v2 {r[1][0]:+6.2f}             v1 {r[0][1]:5.2f}  v2 {r[1][1]:5.2f}")
