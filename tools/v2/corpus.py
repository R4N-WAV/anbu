# Synthetic programme corpus for the Auto Gain statistics (no real recordings came with the handoff).
# Generators copied from tools/testsignal/make_testfile.py (vocal proxy, drum proxy, pink), plus bass/808 and mixes.
import numpy as np
from scipy.signal import lfilter, butter
FS = 48000
def db2a(d): return 10 ** (d / 20)
def fade(x, ms=5):
    n = min(len(x) // 2, int(FS * ms / 1000))
    if n > 0:
        w = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, n)); x[:n] *= w; x[-n:] *= w[::-1]
    return x
def pink(n, rms_db, rng):
    w = rng.standard_normal(n); W = np.fft.rfft(w); f = np.fft.rfftfreq(n, 1 / FS)
    W[1:] /= np.sqrt(f[1:]); W[0] = 0; W[f < 10] = 0
    p = np.fft.irfft(W, n); return p / np.sqrt(np.mean(p ** 2)) * db2a(rms_db)
def vocal(dur, rng, f_base=170, phrase_db=-10, period=4.0):
    n = int(dur * FS); t = np.arange(n) / FS
    f0 = f_base + 0.35 * f_base * np.sin(2 * np.pi * 0.23 * t) + 4 * np.sin(2 * np.pi * 5.5 * t)
    frac = (np.cumsum(f0) / FS) % 1.0
    glott = np.where(frac < 0.55, 0.5 - 0.5 * np.cos(np.pi * frac / 0.55), np.where(frac < 0.75, np.cos(0.5 * np.pi * (frac - 0.55) / 0.20), 0.0))
    src = np.diff(glott, prepend=0) * FS / 2000.0
    vowels = [(730, 1090, 2440), (530, 1840, 2480), (270, 2290, 3010), (570, 840, 2410), (300, 870, 2240)]
    seg = int(0.6 * FS); y = np.zeros(n)
    for k in range(0, n, seg):
        F = vowels[(k // seg) % len(vowels)]; part = src[k:k + seg].copy(); acc = np.zeros_like(part)
        for f, bw, g in zip(F, (80, 100, 140), (1.0, 0.8, 0.6)):
            r = np.exp(-np.pi * bw / FS); th = 2 * np.pi * f / FS
            acc += g * 2 * np.sin(th) * lfilter([1 - r], [1, -2 * r * np.cos(th), r * r], part)
        y[k:k + seg] = acc
    syl = 0.5 - 0.5 * np.cos(2 * np.pi * np.clip((t % 0.6) / 0.6, 0, 1))
    phrase = np.where((t % period) < period / 2, 1.0, db2a(phrase_db))
    gaps = ((t % 8.0) < 7.3).astype(float)                       # breaths between lines
    y = y * (0.25 + 0.75 * syl) * phrase * gaps
    b, a = butter(4, 4500 / (FS / 2), 'high')
    hiss = lfilter(b, a, rng.standard_normal(n)) * ((t % 1.2) > 1.05)
    y = y / np.sqrt(np.mean(y ** 2)) * db2a(-18) + hiss * db2a(-34)
    return fade(y, 30)
def drums(dur, rng, bpm=120):
    n = int(dur * FS); y = np.zeros(n); t = np.arange(int(0.35 * FS)) / FS
    kick = np.sin(2 * np.pi * (50 * t + 60 * (1 - np.exp(-t * 30)) / 30)) * np.exp(-t * 9)
    snare = rng.standard_normal(len(t)) * np.exp(-t * 22) * 0.6 + np.sin(2 * np.pi * 190 * t) * np.exp(-t * 18) * 0.5
    beat = int(60 / bpm * FS)
    for i in range(0, n - len(t), beat): y[i:i + len(t)] += kick if (i // beat) % 2 == 0 else snare
    return fade(y / np.max(np.abs(y)) * db2a(-6), 10)
def bass808(dur, rng, f=45):
    n = int(dur * FS); y = np.zeros(n); L = int(1.6 * FS); t = np.arange(L) / FS
    note = np.sin(2 * np.pi * (f * t + 30 * (1 - np.exp(-t * 40)) / 40)) * np.exp(-t * 1.2)
    for i in range(0, n - L, int(2.0 * FS)): y[i:i + L] += note
    return fade(y / np.max(np.abs(y)) * db2a(-8), 10)
def hats(dur, rng):
    n = int(dur * FS); y = np.zeros(n); b, a = butter(4, 7000 / (FS / 2), 'high'); L = int(0.05 * FS)
    for i in range(0, n - L, int(0.125 * FS)): y[i:i + L] += rng.standard_normal(L) * np.exp(-np.arange(L) / FS * 80)
    y = lfilter(b, a, y); return y / np.max(np.abs(y)) * db2a(-20)
def corpus(dur=18.0):
    rng = np.random.default_rng(1234)
    v = lambda **k: vocal(dur, rng, **k)
    clips = [
        ("vocal lead",            v(),                                             dict(peakReduction=40, color=25)),
        ("vocal lead hot",        v(f_base=220),                                   dict(peakReduction=60, color=50)),
        ("vocal low male",        v(f_base=110),                                   dict(peakReduction=50, color=25)),
        ("vocal wide dynamics",   v(phrase_db=-16),                                dict(peakReduction=70, color=40)),
        ("vocal belt PR100",      v(f_base=260, phrase_db=-6),                     dict(peakReduction=100, color=25)),
        ("vocal limit",           v(),                                             dict(peakReduction=60, color=25, mode=1)),
        ("vocal color only",      v(),                                             dict(peakReduction=0, color=80)),
        ("vocal +input",          v(),                                             dict(peakReduction=35, color=30, inputGain=6)),
        ("vocal mix 50",          v(),                                             dict(peakReduction=80, color=50, mix=50)),
        ("vocal + hats",          v() + hats(dur, rng),                            dict(peakReduction=45, color=35)),
        ("drums",                 drums(dur, rng),                                 dict(peakReduction=40, color=45)),
        ("drums smash",           drums(dur, rng, 96),                             dict(peakReduction=80, color=70, mix=35, mode=1)),
        ("808 bass",              bass808(dur, rng),                               dict(peakReduction=50, color=50)),
        ("808 PR100",             bass808(dur, rng, 38),                           dict(peakReduction=100, color=25)),
        ("kick + 808",            drums(dur, rng) * 0.7 + bass808(dur, rng),       dict(peakReduction=90, color=25)),
        ("pink",                  pink(int(dur * FS), -18, rng),                   dict(peakReduction=40, color=25)),
        ("pink hot",              pink(int(dur * FS), -10, rng),                   dict(peakReduction=60, color=60)),
        ("mix: vocal+drums+808",  v() * 0.8 + drums(dur, rng) * 0.5 + bass808(dur, rng) * 0.5, dict(peakReduction=30, color=20)),
        ("mix bus PR55",          v() * 0.6 + drums(dur, rng) * 0.6 + bass808(dur, rng) * 0.4 + hats(dur, rng), dict(peakReduction=55, color=45)),
        ("vocal quiet -30",       v() * db2a(-12),                                 dict(peakReduction=40, color=25)),
        ("vocal very hot +12",    v(),                                             dict(peakReduction=50, color=25, inputGain=12)),
        ("spoken low PR25",       v(f_base=120, phrase_db=-4, period=2.0),         dict(peakReduction=25, color=15)),
    ]
    return clips
