# shared render helpers for the v2 measurements (harness only)
import numpy as np, subprocess, os, tempfile
# AnbuRender binaries: ANBU_RENDER_V1 = a build of 1.0.0 (e57fd34), ANBU_RENDER_V2 = this tree's build
V1 = os.environ.get('ANBU_RENDER_V1', '../anbu-v1/build/AnbuRender_artefacts/Release/AnbuRender')
V2 = os.environ.get('ANBU_RENDER_V2', 'build/AnbuRender_artefacts/Release/AnbuRender')
TMP = os.environ.get('ANBU_TMP', tempfile.gettempdir())
def render(binary, x, fs=48000, **params):
    x = np.asarray(x, np.float64)
    xi = np.stack([x, x], 1) if x.ndim == 1 else x
    fd, fi = tempfile.mkstemp(dir=TMP, suffix='.f32'); os.close(fd); fo = fi + '.out'
    xi.astype(np.float32).tofile(fi)
    args = [binary, fi, fo] + [f'{k}={v}' for k, v in params.items()]
    if binary == V2: args.append(f'fs={fs}')
    elif 'noiseOn' not in params: args += ['noiseOn=0', 'oversampling=2', 'osPhase=0']
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode: raise RuntimeError(r.stderr)
    y = np.fromfile(fo, np.float32).reshape(-1, 2).astype(np.float64)
    os.remove(fi); os.remove(fo)
    return y
def sine(f, dbfs, sec, fs=48000):
    t = np.arange(int(sec * fs)) / fs
    return 10 ** (dbfs / 20) * np.sin(2 * np.pi * f * t)
def harmonics(y, f0, fs=48000, nh=20):
    # integer number of cycles window from the end
    per = fs / f0; ncyc = int((len(y) * 0.5) // per); n = int(round(ncyc * per))
    seg = y[-n:]; Y = np.abs(np.fft.rfft(seg)) / n * 2
    k0 = ncyc
    a = np.array([Y[k0 * h] if k0 * h < len(Y) else 0 for h in range(1, nh + 1)])
    dc = np.mean(seg)
    return a, dc
def db(v): return 20 * np.log10(np.maximum(np.abs(v), 1e-20))
