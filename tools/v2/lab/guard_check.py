import numpy as np, subprocess
for fs in (44100, 48000, 96000, 192000):
    x = np.random.default_rng(42).normal(0, 0.5, (2, fs)); x[:, ::401] *= 15
    x.T.astype(np.float32).tofile('g_in.f32')
    subprocess.run(['./guard_oracle', str(fs), 'g_in.f32', 'g_out.f32'], check=True, capture_output=True)
    y = np.fromfile('g_out.f32', np.float32).reshape(-1, 2).T.astype(np.float64)
    xf = x.astype(np.float32).astype(np.float64)
    # oracle
    N = int(round(0.001 * fs)); C = -1.0
    p = np.max(np.abs(xf), 0); r = np.maximum(0, 20 * np.log10(np.maximum(p, 1e-300)) - C)
    rp = np.concatenate([r, np.zeros(N)]); u = np.array([rp[i:i + N + 1].max() for i in range(len(r))])
    v = np.empty_like(u); d = np.exp(-1 / (0.080 * fs)); acc = 0
    for i in range(len(u)): acc = max(u[i], d * acc); v[i] = acc
    vp = np.concatenate([np.full(N, v[0]), v]); cs = np.cumsum(np.concatenate([[0], vp]))
    b = (cs[N + 1:] - cs[:-N - 1]) / (N + 1); b = np.maximum(b, r)
    yo = xf * 10 ** (-b / 20)
    print(fs, "N", N, "max out dBFS %.6f" % (20 * np.log10(np.abs(y).max())), "oracle %.6f" % (20 * np.log10(np.abs(yo).max())),
          "max |stream-oracle| %.2e" % np.abs(y - yo).max(), "worst b-r %.2e" % (b - r).min())
