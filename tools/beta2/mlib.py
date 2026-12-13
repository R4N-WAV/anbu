"""Anbu 2.0.0-beta.2 measurement library (Data Pack sections 2-7).

Drives the real AnbuProcessor through an AnbuRender binary (raw float32 stereo, 48 kHz default, latency-compensated)
and analyses the result. No reference plugins are run here: Lindell / Gray columns come only from the archive [A].

    render(binary, x, **params)  -> y (n, 2)
    harmonics(y, k=341, N=16384)  -> per-channel H1 dBFS, H2..H20 dBc, THD20 %, side/mid per order
"""
import os, subprocess, tempfile
import numpy as np

FS = 48000
N, K = 16384, 341                       # the archive's coherent bin: 341 * 48000 / 16384 = 999.0234375 Hz
F_COH = K * FS / N


def db(z):
    return 20 * np.log10(np.maximum(np.abs(z), 1e-20))


def render(binary, x, fs=FS, block=512, **params):
    """x: (n,) or (n, 2) float array. params: parameter IDs / harness keys (variant, engine, ...)."""
    x = np.asarray(x, np.float32)
    if x.ndim == 1:
        x = np.stack([x, x], 1)
    with tempfile.TemporaryDirectory() as d:
        fi, fo = os.path.join(d, 'in.f32'), os.path.join(d, 'out.f32')
        x.astype('<f4').tofile(fi)
        args = [binary, fi, fo, f'block={block}', f'fs={fs}'] + [f'{k}={v}' for k, v in params.items()]
        r = subprocess.run(args, capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(r.stderr)
        y = np.fromfile(fo, '<f4').reshape(-1, 2).astype(np.float64)
    return y


def tone(f, dbfs, seconds, fs=FS, phase=0.0):
    t = np.arange(int(round(seconds * fs))) / fs
    return 10 ** (dbfs / 20) * np.sin(2 * np.pi * f * t + phase)


def coherent(dbfs, seconds=3.0, fs=FS):
    """The archive's 999.0234375 Hz tone; the last N samples hold an integer number of cycles."""
    return tone(F_COH, dbfs, seconds, fs)


GUARD = 4096   # samples excluded at the end: a latency-compensated linear-phase FIR sees the zeros after the input


def spectrum(y, n=N, guard=GUARD):
    return np.fft.rfft(y[-n - guard:-guard], axis=0) * 2 / n


def harmonics(y, k=K, n=N, orders=20):
    """Per channel: H1 dBFS peak, Hm dBc (m=2..orders), THD20 %; complex mid/side per order."""
    v = spectrum(y, n)
    out = {}
    for c in range(y.shape[1]):
        h = np.array([v[m * k, c] if m * k < v.shape[0] else 0 for m in range(1, orders + 1)])
        d = db(h[1:] / h[0])
        out[c] = dict(h1=db(h[0]), dbc=d, thd=100 * np.sqrt(np.sum(10 ** (d / 10))), cplx=h)
    if y.shape[1] == 2:
        h0, h1 = out[0]['cplx'], out[1]['cplx']
        M, S = (h0 + h1) / 2, (h0 - h1) / 2
        out['side_over_mid_db'] = db(S / np.where(np.abs(M) > 0, M, 1e-30))
        out['ratio_db'] = db(h0 / np.where(np.abs(h1) > 0, h1, 1e-30))
        out['ratio_deg'] = np.angle(h0 / np.where(np.abs(h1) > 0, h1, 1e-30), deg=True)
    return out


def impulse_response(binary, level_db=-18.0, n=65536, **params):
    """PluginDoctor-like 'Linear': an impulse at level_db, gain relative to it (dB) per channel at the rfft grid."""
    x = np.zeros(n)
    x[1024] = 10 ** (level_db / 20)
    y = render(binary, x, **params)
    H = np.fft.rfft(y, axis=0) / np.fft.rfft(x)[:, None]
    f = np.fft.rfftfreq(n, 1 / FS)
    return f, H


def at(f, H, freqs):
    return np.array([[np.interp(q, f, np.abs(H[:, c])) for c in range(H.shape[1])] for q in freqs])


def tone_gain(binary, f, dbfs, seconds=3.0, **params):
    """Steady complex gain at an integer-Hz tone (last second, exact cycles) per channel."""
    x = tone(f, dbfs, seconds)
    y = render(binary, x, **params)
    nn = FS  # 1 s, integer Hz -> exact bin
    X = np.fft.rfft(x[-nn - GUARD:-GUARD]) * 2 / nn
    Y = np.fft.rfft(y[-nn - GUARD:-GUARD], axis=0) * 2 / nn
    b = int(round(f))
    return Y[b] / X[b], Y, X
