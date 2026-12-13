"""Data Pack section 3: stereo symmetry battery. usage: python3 -I stereo_tests.py <AnbuRender> [engine]
Prints a table; exit 1 when the beta.2 proposed pass fails (side >= -100 dB re mid, |H1 L-R| > 0.01 dB or > 0.1 deg)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from mlib import render, harmonics, coherent, tone, db, FS, GUARD

B = sys.argv[1]
ENG = int(sys.argv[2]) if len(sys.argv) > 2 else 3
fails = []


def side_over_mid(y):
    seg = y[-FS - GUARD:-GUARD]
    m, s = 0.5 * (seg[:, 0] + seg[:, 1]), 0.5 * (seg[:, 0] - seg[:, 1])
    return db(np.sqrt(np.mean(s ** 2)) / max(np.sqrt(np.mean(m ** 2)), 1e-30))


print(f'engine {ENG}')
print('1. dual mono (identical L=R), PR0, Compress, wet, Auto off: H1 L/R and side/mid at H1..H3; broadband S/M')
for col in (0, 25, 50, 100):
    for lv in (-18, -6):
        y = render(B, coherent(lv), engine=ENG, peakReduction=0, color=col)
        h = harmonics(y)
        r, d = h['ratio_db'][0], h['ratio_deg'][0]
        sm = side_over_mid(y)
        ok = abs(r) <= 0.01 and abs(d) <= 0.1 and sm < -100
        if not ok: fails.append(f'C{col} {lv}')
        print(f'  C{col:3d} {lv:4d} dBFS  L-R {r:+.5f} dB {d:+.4f} deg  S/M(H1..H3) {np.round(h["side_over_mid_db"][:3], 1)}  broadband S/M {sm:7.1f} dB  {"ok" if ok else "FAIL"}')

print('2. tones 60..2000 Hz, C50, -6 dBFS, PR0 and PR60: |L-R| gain at the tone')
for pr in (0, 60):
    row = []
    for f in (60, 100, 200, 420, 800, 840, 999, 2000):
        y = render(B, tone(f, -6, 3), engine=ENG, peakReduction=pr, color=50)
        Y = np.fft.rfft(y[-FS - GUARD:-GUARD], axis=0)
        z = Y[f, 0] / Y[f, 1]
        row.append(f'{f}:{db(z):+.4f}/{np.angle(z, deg=True):+.3f}')
        if abs(db(z)) > 0.01 or abs(np.angle(z, deg=True)) > 0.1: fails.append(f'tone {f} PR{pr}')
    print(f'  PR{pr}: ' + '  '.join(row))

print('3. 420 Hz H2 vs direct 840 Hz (complex L/R ratio at 840), C50 -6 dBFS PR0')
y1 = render(B, tone(420, -6, 3), engine=ENG, peakReduction=0, color=50)
y2 = render(B, tone(840, -6, 3), engine=ENG, peakReduction=0, color=50)
Y1 = np.fft.rfft(y1[-FS - GUARD:-GUARD], axis=0); Y2 = np.fft.rfft(y2[-FS - GUARD:-GUARD], axis=0)
for name, Y in (('H2 of 420', Y1), ('direct 840', Y2)):
    z = Y[840, 0] / Y[840, 1]
    print(f'  {name:10s}: {db(z):+.4f} dB {np.angle(z, deg=True):+.3f} deg')

print('4. swap, one-sided, inverted right, three resets: C50 PR40 -6 dBFS (active linked cell)')
rng = np.random.default_rng(7)
a = tone(220, -9, 3) + 0.3 * tone(3100, -12, 3)
b = tone(330, -10, 3) + 0.2 * tone(1700, -14, 3)
kw = dict(engine=ENG, peakReduction=40, color=50)
y_ab = render(B, np.stack([a, b], 1), **kw)
y_ba = render(B, np.stack([b, a], 1), **kw)
sw = np.abs(y_ab[:, ::-1] - y_ba).max()
print(f'  swap: max |out(a,b) swapped - out(b,a)| = {sw:.3g}')
if sw > 1e-6: fails.append('swap')
y_l = render(B, np.stack([a, np.zeros_like(a)], 1), **kw)
leak = db(np.sqrt(np.mean(y_l[:-GUARD, 1] ** 2)) + 1e-30)
y_l0 = render(B, np.stack([a, np.zeros_like(a)], 1), sidelift=0, **kw)
leak0 = db(np.sqrt(np.mean(y_l0[:-GUARD, 1] ** 2)) + 1e-30)
print(f'  left only: right channel RMS {leak:.1f} dBFS; with the M/S side lift skipped {leak0:.1f} dBFS')
print('    (the side lift is beta.1\'s documented M/S stage: +1.2 dB shelf at 5 kHz on S, which by design feeds a one-sided')
print('     input into the other channel; every independent stage before it leaks nothing)')
if leak0 > -200: fails.append('leak in independent stages')
y_inv = render(B, np.stack([a, -a], 1), **kw)
print(f'  inverted right: |L + R| peak {np.abs(y_inv[:-GUARD, 0] + y_inv[:-GUARD, 1]).max():.3g} (even products are expected here)')
runs = [render(B, np.stack([a, a], 1), **kw) for _ in range(3)]
print(f'  three fresh instances: max difference {max(np.abs(runs[0] - r).max() for r in runs[1:]):.3g}')
print(f'  mono fold of dual mono: (L+R)/2 vs L max diff {np.abs(0.5 * (runs[0][:, 0] + runs[0][:, 1]) - runs[0][:, 0]).max():.3g}')

print('RESULT', 'PASS' if not fails else 'FAIL ' + ', '.join(fails))
sys.exit(1 if fails and ENG >= 3 else 0)
