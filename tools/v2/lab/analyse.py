import sys, collections
rows = [l.split() for l in open(sys.argv[1])]
T = {}
for r in rows:
    f, lv, pr, col, mode, iv = float(r[0]), float(r[1]), float(r[2]), r[3], r[4], r[5]
    T[(mode, lv, pr, f)] = (float(r[6].split('=')[1]), float(r[7].split('=')[1]), float(r[8].split('=')[1]))
def D(mode, lv, pr, f): return T[(mode,lv,pr,f)][0] - T[(mode,lv,0,f)][0]
def E(mode, lv, pr, f): return D(mode,lv,pr,f) - D(mode,lv,pr,1000)
freqs = sorted({k[3] for k in T})
for mode, lv in [('tone',-36),('tone',-24),('tone',-12),('tone',-6),('carrier',-36),('xcarrier',-36)]:
    print(f"== {mode} {lv} dBFS: E(f,PR) dB  [max abs T 25-80 Hz]")
    print("PR  " + " ".join(f"{f:>6g}" for f in freqs))
    for pr in (40,60,80,90,95,100):
        print(f"{pr:<4g}" + " ".join(f"{E(mode,lv,pr,f):6.1f}" for f in freqs) + f"   maxT25-80={max(T[(mode,lv,pr,f)][0] for f in freqs if 25<=f<=80):+.2f}")
