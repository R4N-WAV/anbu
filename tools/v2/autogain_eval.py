import sys, json; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rlib import *
from corpus import corpus, FS
import pyloudnorm as pyln
meter = pyln.Meter(FS)
def L(x): return meter.integrated_loudness(x)
rows = []; res = {}
for name, x, st in corpus():
    xs = np.stack([x, x], 1)
    out = {}
    for tag, b in (('v1', V1), ('v2', V2)):
        y = render(b, xs, autoGain=1, outputGain=0, **st)
        e_settled = L(y[3 * FS:]) - L(xs[3 * FS:]); e_full = L(y) - L(xs)
        # 3 s sliding error (hop 1 s) after settling
        sl = []
        for t0 in range(3, 16):
            a, z = t0 * FS, (t0 + 3) * FS
            li, lo = L(xs[a:z]), L(y[a:z])
            if np.isfinite(li) and li > -70: sl.append(lo - li)
        pk = db(np.abs(y).max()) - db(np.abs(xs).max())
        out[tag] = dict(settled=e_settled, full=e_full, slide_max=max(np.abs(sl)) if sl else float('nan'), peak_excess=pk)
    res[name] = dict(settings=st, **out)
    print(f"{name:22} v1 {out['v1']['settled']:+6.2f} (full {out['v1']['full']:+6.2f}, 3s max {out['v1']['slide_max']:5.2f})   v2 {out['v2']['settled']:+6.2f} (full {out['v2']['full']:+6.2f}, 3s max {out['v2']['slide_max']:5.2f})")
for tag in ('v1', 'v2'):
    e = np.abs([r[tag]['settled'] for r in res.values()]); ef = np.abs([r[tag]['full'] for r in res.values()])
    print(f"{tag}: settled |err| median {np.median(e):.2f} LU, p95 {np.percentile(e, 95):.2f}, worst {e.max():.2f};  full-clip median {np.median(ef):.2f}, worst {ef.max():.2f}")
json.dump(res, open(os.environ.get('ANBU_OUT', '.') + '/autogain_eval.json', 'w'), indent=1, default=float)
