"""Data Pack section 6.1 protocol on the real processor (Gray and Lindell columns: pending, no binaries here).
  r = T(f, L, 0) - T(f, L, p): positive incremental reduction against the same engine's own PR0, same render sequence
  1. PR for 3 / 6 / 10 dB settled r at 1 kHz -12 dBFS (closest integer PR step; misses reported)
  2. static ladder -48..-3 dBFS in 3 dB steps (fresh reset per step), local slope d(L+T)/dL
  3. holds: -36 dBFS 5 s, -12 dBFS for 50/250/1000/8000 ms, -36 dBFS 30 s; attack 10/50/90 %, recovery 50/90 % and
     residual reduction at 50/250/500 ms, 1/2/5/10/30 s (four-cycle least-squares windows, hop one cycle)
  4. two 500 ms bursts with 50/200/750/2000 ms gaps: second-onset reduction relative to the first
usage: python3 comp_tests.py <AnbuRender> <out.json> [engines...]   engines: beta1 beta2 trial"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from concurrent.futures import ThreadPoolExecutor
from mlib import render, FS

B, OUT = sys.argv[1], sys.argv[2]
ENGINES = {'beta1': dict(engine=2), 'beta2': dict(engine=3), 'trial': dict(engine=3, timing=1)}
sel = sys.argv[3:] or list(ENGINES)
BASE = dict(color=0, mix=100, autoGain=0, mode=0, inputGain=0, outputGain=0)
pool = ThreadPoolExecutor(4)


def seg(f, lv, sec, ph):
    n = int(round(sec * FS)); t = (np.arange(n) + ph) / FS
    return 10 ** (lv / 20) * np.sin(2 * np.pi * f * t), ph + n


def sequence(f, parts):                 # continuous-phase sine through (level, seconds) parts
    out, ph = [], 0
    for lv, s in parts:
        x, ph = seg(f, lv, s, ph); out.append(x)
    return np.concatenate(out)


def envelope(y, f):
    """four-cycle LS amplitude, hop one cycle (f divides 48000): returns centre times (s) and amplitudes"""
    P = int(round(FS / f)); W = 4 * P
    t = np.arange(W) / FS
    A = np.stack([np.cos(2 * np.pi * f * t), np.sin(2 * np.pi * f * t), np.ones(W)], 1)
    pinv = np.linalg.pinv(A)
    n = (len(y) - W) // P
    idx = np.arange(n)[:, None] * P + np.arange(W)[None, :]
    co = y[idx] @ pinv.T
    return (np.arange(n) * P + W / 2) / FS, np.hypot(co[:, 0], co[:, 1])


def red(eng, pr, f, parts):
    x = sequence(f, parts)
    y0 = render(B, x, peakReduction=0, **BASE, **ENGINES[eng])[:, 0]
    yp = render(B, x, peakReduction=pr, **BASE, **ENGINES[eng])[:, 0]
    t, a0 = envelope(y0, f); _, ap = envelope(yp, f)
    return t, 20 * np.log10(np.maximum(a0, 1e-12) / np.maximum(ap, 1e-12))


def settled(eng, pr, f=1000, lv=-12, sec=4.0):
    t, r = red(eng, pr, f, [(lv, sec)])
    return float(np.mean(r[t > sec - 1.0]))


result = {}
for eng in sel:
    R = {}
    # 1. PR search (integer steps; the reduction rises with PR)
    prs = list(range(0, 101, 5))
    curve = dict(zip(prs, pool.map(lambda p: settled(eng, p), prs)))
    R['pr_curve'] = curve
    match = {}
    for target in (3, 6, 10):
        cands = [p for p in prs if p > 0]
        p0 = min(cands, key=lambda p: abs(curve[p] - target))
        fine = list(range(max(1, p0 - 5), min(100, p0 + 5) + 1))
        vals = dict(zip(fine, pool.map(lambda p: settled(eng, p), fine)))
        best = min(fine, key=lambda p: abs(vals[p] - target))
        match[target] = (best, vals[best])
    R['match'] = match
    print(f'[{eng}] settled r at 1 kHz -12 dBFS vs PR: ' + ' '.join(f'{p}:{curve[p]:.2f}' for p in prs))
    print(f'[{eng}] matched PR: ' + ', '.join(f'{t} dB -> PR {p} ({v:.2f} dB{"" if abs(v-t)<=0.25 else " MISS"})' for t, (p, v) in match.items()))
    # 2. static ladder at the 6 dB PR, fresh reset per step
    p6 = match[6][0]
    levels = list(range(-48, -2, 3))
    lad = list(pool.map(lambda lv: settled(eng, p6, lv=lv, sec=3.0), levels))
    out = [lv - r for lv, r in zip(levels, lad)]
    slope = np.gradient(out, levels)
    R['ladder'] = dict(pr=p6, levels=levels, r=lad, slope=list(slope))
    print(f'[{eng}] ladder PR {p6}: ' + ' '.join(f'{lv}:{r:.2f}' for lv, r in zip(levels, lad)))
    print(f'[{eng}]   local slope d(out)/d(in): ' + ' '.join(f'{s:.2f}' for s in slope))
    # 3. holds at 3/6/10 dB
    holds = {}
    for target, (pr, _) in match.items():
        for hold in (0.05, 0.25, 1.0, 8.0):
            parts = [(-36, 5.0), (-12, hold), (-36, 30.0)]
            t, r = red(eng, pr, 1000, parts)
            on, off = 5.0, 5.0 + hold
            r0 = float(np.median(r[(t > 4.0) & (t < 4.9)]))
            rh = match[target][1]
            pre = (t > on + 0.002) & (t < off - 0.002)
            re = float(r[pre][-1]) if pre.any() else float('nan')
            def first(mask):
                ii = np.where(mask[:-1] & mask[1:])[0]
                return float(t[ii[0]]) if len(ii) else None
            att = {}
            for q in (0.1, 0.5, 0.9):
                m = (t > on) & (t < off) & ((r - r0) >= q * (rh - r0))
                att[q] = None if rh - r0 < 0.25 else (lambda v: None if v is None else 1000 * (v - on))(first(m))
            rec = {}
            for q in (0.5, 0.9):
                m = (t > off + 0.002) & ((re - r) >= q * (re - r0))
                rec[q] = None if re - r0 < 0.25 else (lambda v: None if v is None else 1000 * (v - off))(first(m))
            resid = {lab: float(np.interp(off + s, t, r)) for lab, s in
                     (('50ms', .05), ('250ms', .25), ('500ms', .5), ('1s', 1), ('2s', 2), ('5s', 5), ('10s', 10), ('30s', 29.9))}
            overshoot = float(np.max(r[pre]) - rh) if pre.any() else float('nan')
            holds[f'{target}dB_{int(hold*1000)}ms'] = dict(pr=pr, r_end=re, attack_ms=att, recovery_ms=rec, residual_db=resid, overshoot_db=overshoot)
            fmt = lambda v: '  -  ' if v is None else f'{v:6.1f}'
            print(f'[{eng}] {target:2d} dB PR{pr:3d} hold {int(hold*1000):5d} ms: r_end {re:5.2f}  attack 10/50/90 {fmt(att[0.1])}/{fmt(att[0.5])}/{fmt(att[0.9])} ms'
                  f'  recovery 50/90 {fmt(rec[0.5])}/{fmt(rec[0.9])} ms  resid ' + ' '.join(f'{k}:{v:.2f}' for k, v in resid.items()))
    R['holds'] = holds
    # 4. two bursts
    pr = match[6][0]
    gaps = {}
    for gap in (0.05, 0.2, 0.75, 2.0):
        parts = [(-36, 5.0), (-12, 0.5), (-36, gap), (-12, 0.5), (-36, 3.0)]
        t, r = red(eng, pr, 1000, parts)
        w1 = (t > 5.0) & (t < 5.05); w2 = (t > 5.5 + gap) & (t < 5.55 + gap)
        gaps[f'{int(gap*1000)}ms'] = dict(first=float(np.mean(r[w1])), second=float(np.mean(r[w2])))
    R['two_bursts'] = gaps
    print(f'[{eng}] two 500 ms bursts at PR {pr}, mean r over the first 50 ms of each: ' +
          ' '.join(f'gap {k}: {v["first"]:.2f}->{v["second"]:.2f}' for k, v in gaps.items()))
    result[eng] = R
json.dump(result, open(OUT, 'w'), indent=1, default=float)
