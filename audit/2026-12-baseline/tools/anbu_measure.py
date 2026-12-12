#!/usr/bin/env python3
"""Anbu baseline measurements through the real processor (AnbuRender, Linux build of the audited commit).
Writes a JSON of results and two plots into the given output folder."""
import json, os, subprocess, sys
import numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

R = sys.argv[1]            # path to AnbuRender binary
OUT = sys.argv[2]; os.makedirs(OUT, exist_ok=True)
FS = 48000
TMP = os.path.join(OUT, "tmp"); os.makedirs(TMP, exist_ok=True)

def render(x, **params):
    xi = np.stack([x, x], 1).astype(np.float32) if x.ndim == 1 else x.astype(np.float32)
    fi, fo = os.path.join(TMP, "in.f32"), os.path.join(TMP, "out.f32")
    xi.tofile(fi)
    args = [R, fi, fo] + [f"{k}={v}" for k, v in params.items()]
    r = subprocess.run(args, capture_output=True, text=True, check=True)
    y = np.fromfile(fo, dtype=np.float32).reshape(-1, 2)
    return y, r.stderr.strip()

def sine(f, dbfs, sec):
    t = np.arange(int(sec * FS)) / FS
    return (10 ** (dbfs / 20) * np.sin(2 * np.pi * f * t)).astype(np.float64)

def rms_db(y): return 20 * np.log10(np.sqrt(np.mean(y ** 2)) + 1e-20)

def thd(y, f0, nh=9):
    w = np.hanning(len(y)); Y = np.abs(np.fft.rfft(y * w)); fr = np.fft.rfftfreq(len(y), 1 / FS)
    def pk(f): i = np.argmin(abs(fr - f)); return np.max(Y[max(i - 3, 0):i + 4])
    a = [pk(f0 * k) for k in range(1, nh + 1)]
    return 100 * np.sqrt(sum(v * v for v in a[1:])) / a[0], [20 * np.log10(v / a[0] + 1e-20) for v in a[1:6]]

res = {}
base = dict(oversampling=2, osPhase=0, autoGain=0, noiseOn=0)

# 1. neutral setting: PR 0, Color 0, unity gains, OS off -> deviation from input (pink-ish noise)
rng = np.random.default_rng(1); n = rng.standard_normal(FS * 4);
b = np.cumsum(n); b -= np.convolve(b, np.ones(400) / 400, mode="same"); x = 0.1 * n + 0.002 * b; x *= 10 ** (-20 / 20) / np.sqrt(np.mean(x ** 2))
for os_ in (0, 2):
    y, lat = render(x, peakReduction=0, color=0, inputGain=0, outputGain=0, mix=100, mode=0, oversampling=os_, osPhase=0, noiseOn=0, autoGain=0)
    d = y[:, 0] - x
    res[f"neutral_os{os_}"] = dict(null_residual_db_rel=round(rms_db(d[FS:]) - rms_db(x[FS:]), 1), gain_db=round(rms_db(y[FS:, 0]) - rms_db(x[FS:]), 3), latency=lat)

# 2. bypass / mix 0 at default 4x: bit-exact?
y, lat = render(x, peakReduction=40, color=25, mix=0, **base)
res["mix0_max_abs_diff"] = float(np.max(np.abs(y[:, 0] - x.astype(np.float32))))
res["mix0_latency"] = lat

# 3. static curve: 1 kHz sine, 3 s each level, PR 40/60/80, compress vs limit; GR = in - out (Color 0)
levels = list(range(-40, 1, 4))
curves = {}
for pr in (40, 60, 80):
    for mode in (0, 1):
        outs = []
        for L in levels:
            y, _ = render(sine(1000, L, 2.5), peakReduction=pr, color=0, mode=mode, **base)
            outs.append(round(rms_db(y[-FS // 2:, 0]) - (L - 3.0103), 2))
        curves[f"PR{pr}_{'Limit' if mode else 'Compress'}"] = outs
res["static_gain_change_db"] = dict(levels_dbfs=levels, curves=curves)

# 4. harmonic profile vs Color at PR 0 (Color only) and PR 40, 100 Hz and 1 kHz at -12 dBFS
harm = {}
for col in (0, 25, 50, 100):
    for pr in (0, 40):
        for f in (100, 1000):
            y, _ = render(sine(f, -12, 2.0), peakReduction=pr, color=col, **base)
            t, h = thd(y[FS:, 0].astype(np.float64), f)
            harm[f"C{col}_PR{pr}_{f}Hz"] = dict(thd_pct=round(t, 3), h2_h6_db=[round(v, 1) for v in h])
res["harmonics"] = harm

# 5. attack / release: 1 kHz tone burst -30 -> -6 -> -30 dBFS at PR 60, envelope of GR
seg = [(-30, 1.0), (-6, 2.0), (-30, 4.0)]
x = np.concatenate([sine(1000, L, s) for L, s in seg])
y, _ = render(x, peakReduction=60, color=0, **base)
win = 240
def env(z): return np.sqrt(np.convolve(z ** 2, np.ones(win) / win, mode="same")) + 1e-12
gr = 20 * np.log10(env(y[:, 0]) / env(x))
t = np.arange(len(x)) / FS
res["burst_gr_db"] = dict(at_1_05s=round(float(gr[int(1.05 * FS)]), 2), at_1_5s=round(float(gr[int(1.5 * FS)]), 2), at_2_9s=round(float(gr[int(2.9 * FS)]), 2),
                          at_3_5s=round(float(gr[int(3.5 * FS)]), 2), at_4_5s=round(float(gr[int(4.5 * FS)]), 2), at_6_9s=round(float(gr[int(6.9 * FS)]), 2))

fig, ax = plt.subplots(1, 2, figsize=(10, 3.6))
for k, v in curves.items():
    ax[0].plot(levels, [L + g for L, g in zip(levels, v)], label=k, lw=1.4, ls="--" if "Limit" in k else "-")
ax[0].plot(levels, levels, color="#999", lw=0.8)
ax[0].set_xlabel("input sine peak (dBFS)"); ax[0].set_ylabel("output peak-equivalent (dBFS)"); ax[0].set_title("Static curve, 1 kHz, Color 0, 4x OS"); ax[0].grid(alpha=.3); ax[0].legend(fontsize=7)
ax[1].plot(t, gr, lw=1); ax[1].set_xlabel("time (s)"); ax[1].set_ylabel("gain change (dB)"); ax[1].set_title("Tone burst -30/-6/-30 dBFS, PR 60"); ax[1].grid(alpha=.3)
for tt in (1, 3): ax[1].axvline(tt, color="#c00", lw=.6)
fig.tight_layout(); fig.savefig(os.path.join(OUT, "anbu_measure.png"), dpi=150)
json.dump(res, open(os.path.join(OUT, "anbu_measure.json"), "w"), indent=1, default=float)
print(json.dumps(res, indent=1, default=float))
