# §5.3: PR jumps with Auto Gain on: output peak excess over the aligned dry peak, first 250 ms and 1 s after the change;
# plus a settled constant -12 dBFS tone.
import sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rlib import *
from corpus import corpus, pink, FS
import pyloudnorm as pyln
rng = np.random.default_rng(11)
p = pink(6 * FS, -18, rng)
x = p * np.where((np.arange(len(p)) // 64) % 5 == 0, 2.5, 1.0)     # with transients (as the 1.0 stress case)
xs = np.stack([x, x], 1)
voc = [c for c in corpus() if c[0] == 'vocal lead'][0][1]; vs = np.stack([voc, voc], 1)
print("PR jump at 3 s, Auto Gain on: peak excess over dry peak (dB), 0-250 ms / 0-1 s / 1-3 s after the change")
for sig_name, s in (('pink+transients', xs), ('vocal proxy', vs[:6 * FS])):
    for a, b in ((100, 0), (90, 20), (80, 40), (100, 40), (0, 100)):
        row = []
        for tag, bn in (('v1', V1), ('v2', V2)):
            y = render(bn, s, autoGain=1, peakReduction=a, color=25, **{'at': f'3.0:peakReduction={b}'})
            c = 3 * FS
            def ex(t0, t1):
                i0, i1 = c + int(t0 * FS), c + int(t1 * FS)
                return db(np.abs(y[i0:i1]).max()) - db(np.abs(s[i0:i1]).max())
            row.append(f"{tag} {ex(0, .25):+6.2f} {ex(0, 1):+6.2f} {ex(1, 3):+6.2f}")
        print(f"{sig_name:16} PR {a:3d} -> {b:3d}   " + "   ".join(row))
m = pyln.Meter(FS)
t = sine(1000, -12, 12)
for tag, bn in (('v1', V1), ('v2', V2)):
    for pr in (40, 80):
        y = render(bn, t, autoGain=1, peakReduction=pr, color=25)
        e = db(np.sqrt(np.mean(y[6 * FS:, 0] ** 2))) - db(np.sqrt(np.mean(t[6 * FS:] ** 2)))
        print(f"{tag} settled -12 dBFS 1 kHz tone, PR {pr}: level error {e:+.3f} dB")
