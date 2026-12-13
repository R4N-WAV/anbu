"""Anbu 2.0.0-beta.2 listening kit (Data Pack section 10). The owner makes the listening judgment; this only prepares
fair, anonymous material from the owner's own dry takes.

For every dry take (WAV, any rate; mono or stereo) it
  1. renders through the real processor (AnbuRender, harness keys) every contender in a pass:
       beta1 (2.0.0-beta.1 engine), beta2 (as shipped), center (beta.1 voicing centered only), body (beta.2 + the
       section 4 tone audition), colorB (candidate B), equal (candidate A with u = v matched in THD), timing (section 6.2 trial)
     plus any external prints placed next to the take as <take>__<name>.wav (e.g. lindell, gray, lindell_gray,
     gray_lindell): printed by the owner in FL Studio from the same take and start sample, 100 % wet, delay compensated;
  2. optionally matches Peak Reduction per contender so the mean gain reduction on the active interval hits a target
     (--reduction 3|6|10; the PR0 render of the same contender is the reference);
  3. keeps the untrimmed renders (raw/), then writes level-matched copies: one constant trim per file so the BS.1770
     gated loudness of the common active interval matches the pass's reference within 0.1 LU; all files of a pass are
     then lowered together if any exceeds -1 dBTP (4x oversampled peak);
  4. names the matched files with random codes (blind/) and writes the key separately (KEY_do_not_open.json).
Auto Gain is never used here (it is evaluated on its own, unmatched).

usage: python3 listening_kit.py <AnbuRender> <takes dir> <out dir> [--color 50] [--pr 0] [--reduction 6] [--seed 1]
needs: python3 with numpy and scipy.
"""
import argparse, json, os, random, subprocess, sys, tempfile
import numpy as np
from scipy.io import wavfile
from scipy.signal import lfilter, bilinear, resample_poly

PASSES = {   # pass -> contenders (render keys); each pass compares one main contrast (Data Pack 10.1)
    'center':      {'beta1': dict(engine=2), 'center': dict(engine=2, asym=0)},
    'body':        {'center': dict(engine=2, asym=0), 'body': dict(engine=2, asym=0, tonea=1)},
    'texture':     {'beta1': dict(engine=2), 'beta2_A': dict(engine=3), 'colorB': dict(engine=3, colorcand=2),
                    'equal': dict(engine=3, au=0.1645, av=0.1645)},
    'compression': {'beta1': dict(engine=2), 'beta2': dict(engine=3), 'timing': dict(engine=3, timing=1)},
    'product':     {'beta1': dict(engine=2), 'beta2': dict(engine=3)},   # + external prints and the dry anchor
}


def read(path):
    fs, x = wavfile.read(path)
    if x.dtype.kind == 'i':
        x = x.astype(np.float64) / float(np.iinfo(x.dtype).max)
    x = x.astype(np.float64)
    if x.ndim == 1:
        x = np.stack([x, x], 1)
    return fs, x[:, :2]


def write(path, fs, x):
    wavfile.write(path, fs, x.astype(np.float32))


def render(binary, x, fs, **kw):
    with tempfile.TemporaryDirectory() as d:
        fi, fo = os.path.join(d, 'i.f32'), os.path.join(d, 'o.f32')
        x.astype('<f4').tofile(fi)
        r = subprocess.run([binary, fi, fo, f'fs={fs}', 'block=512', 'autoGain=0', 'mix=100'] + [f'{k}={v}' for k, v in kw.items()],
                           capture_output=True, text=True)
        if r.returncode:
            sys.exit(r.stderr)
        return np.fromfile(fo, '<f4').reshape(-1, 2).astype(np.float64)


# ---- ITU-R BS.1770 K-weighting and gated loudness (any rate: the analog prototypes through the bilinear transform)
def k_weight(x, fs):
    G, Q, fc = 3.999843853973347, 0.7071752369554196, 1681.974450955533       # shelf (the standard's 48 kHz design)
    K = np.tan(np.pi * fc / fs); Vh = 10 ** (G / 20); Vb = Vh ** 0.4996667741545416
    a0 = 1 + K / Q + K * K
    b1 = [(Vh + Vb * K / Q + K * K) / a0, 2 * (K * K - Vh) / a0, (Vh - Vb * K / Q + K * K) / a0]
    a1 = [1, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0]
    Q2, fc2 = 0.5003270373253953, 38.13547087613982                            # high-pass
    K2 = np.tan(np.pi * fc2 / fs)
    b2 = [1, -2, 1]; a2 = [1, 2 * (K2 * K2 - 1) / (1 + K2 / Q2 + K2 * K2), (1 - K2 / Q2 + K2 * K2) / (1 + K2 / Q2 + K2 * K2)]
    return lfilter(b2, a2, lfilter(b1, a1, x, axis=0), axis=0)


def loudness(x, fs):
    y = k_weight(x, fs)
    n, hop = int(0.4 * fs), int(0.1 * fs)
    if len(y) < n:
        return -np.inf
    z = np.array([np.mean(y[i:i + n] ** 2, axis=0).sum() for i in range(0, len(y) - n + 1, hop)])
    L = -0.691 + 10 * np.log10(np.maximum(z, 1e-20))
    g = z[L > -70]
    if not len(g):
        return -np.inf
    rel = -0.691 + 10 * np.log10(g.mean()) - 10
    g = z[(L > -70) & (L > rel)]
    return -0.691 + 10 * np.log10(g.mean())


def true_peak(x):
    return 20 * np.log10(max(np.abs(resample_poly(x, 4, 1, axis=0)).max(), 1e-12))


def active_interval(x, fs):
    """the common active interval: from the first to the last 400 ms block above -50 dBFS RMS (whole phrase)"""
    n = int(0.4 * fs)
    r = [np.sqrt(np.mean(x[i:i + n] ** 2)) for i in range(0, max(1, len(x) - n), n)]
    on = [i for i, v in enumerate(r) if 20 * np.log10(v + 1e-12) > -50]
    return (on[0] * n, (on[-1] + 1) * n) if on else (0, len(x))


def mean_reduction(y0, yp, fs, a, b):
    """mean gain reduction (dB) over 50 ms windows of the active interval, re the same contender at PR0"""
    n = int(0.05 * fs)
    r = []
    for i in range(a, b - n, n):
        e0, ep = np.sqrt(np.mean(y0[i:i + n] ** 2)), np.sqrt(np.mean(yp[i:i + n] ** 2))
        if e0 > 10 ** (-50 / 20):
            r.append(20 * np.log10(e0 / max(ep, 1e-12)))
    return float(np.mean(r)) if r else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('binary'); ap.add_argument('takes'); ap.add_argument('out')
    ap.add_argument('--color', type=float, default=50); ap.add_argument('--pr', type=float, default=0)
    ap.add_argument('--reduction', type=float, default=None); ap.add_argument('--seed', type=int, default=None)
    ap.add_argument('--passes', default=','.join(PASSES))
    o = ap.parse_args()
    rnd = random.Random(o.seed)
    key = {}
    for take in sorted(f for f in os.listdir(o.takes) if f.lower().endswith('.wav') and '__' not in f):
        name = os.path.splitext(take)[0]
        fs, x = read(os.path.join(o.takes, take))
        a, b = active_interval(x, fs)
        for pname in o.passes.split(','):
            files = {'dry': x}
            for cname, kw in PASSES[pname].items():
                pr = o.pr
                if o.reduction is not None:      # bracket search on whole PR steps for the target mean reduction
                    y0 = render(o.binary, x, fs, peakReduction=0, color=o.color, **kw)
                    lo, hi = 0, 100
                    while hi - lo > 1:
                        mid = (lo + hi) // 2
                        if mean_reduction(y0, render(o.binary, x, fs, peakReduction=mid, color=o.color, **kw), fs, a, b) < o.reduction:
                            lo = mid
                        else:
                            hi = mid
                    pr = hi
                files[cname] = render(o.binary, x, fs, peakReduction=pr, color=o.color, **kw)
                key.setdefault(name, {}).setdefault(pname, {})[cname] = dict(render=kw, peakReduction=pr, color=o.color)
            if pname == 'product':
                for ext in sorted(f for f in os.listdir(o.takes) if f.startswith(name + '__') and f.lower().endswith('.wav')):
                    efs, ex = read(os.path.join(o.takes, ext))
                    if efs == fs:
                        files[os.path.splitext(ext)[0].split('__', 1)[1]] = ex[:len(x)]
            raw = os.path.join(o.out, 'raw', name, pname); os.makedirs(raw, exist_ok=True)
            for c, y in files.items():
                write(os.path.join(raw, f'{c}.wav'), fs, y)
            # one constant trim per file to the pass's first contender (within 0.1 LU), then common headroom
            ref = loudness(files[list(PASSES[pname])[0]][a:b], fs)
            trims = {c: ref - loudness(y[a:b], fs) for c, y in files.items()}
            out = {c: y * 10 ** (trims[c] / 20) for c, y in files.items()}
            over = max(true_peak(y) for y in out.values()) - (-1.0)
            common = -over if over > 0 else 0.0
            blind = os.path.join(o.out, 'blind', name, pname); os.makedirs(blind, exist_ok=True)
            codes = rnd.sample(range(100, 1000), len(out))
            for (c, y), code in zip(out.items(), codes):
                y = y * 10 ** (common / 20)
                write(os.path.join(blind, f'{code}.wav'), fs, y)
                lu = loudness(y[a:b], fs) - (ref + common)
                k = key.setdefault(name, {}).setdefault(pname, {}).setdefault(c, {})
                k.update(code=code, trim_db=round(trims[c] + common, 3), residual_lu=round(lu, 3))
                assert abs(lu) <= 0.1, f'{name}/{pname}/{c}: {lu:.3f} LU off'
            print(f'{name}: {pname}: {len(out)} files matched (common headroom {common:+.2f} dB)')
    json.dump(dict(note='Open only after scoring. trim_db: constant gain applied; residual_lu: matched loudness error.',
                   key=key), open(os.path.join(o.out, 'KEY_do_not_open.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
