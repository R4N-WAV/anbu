# §3 provisional gates for each variant vs v1
import sys
def load(fn):
    T={}
    for r in (l.split() for l in open(fn)):
        T[(r[4],float(r[1]),float(r[2]),float(r[0]))]=float(r[6].split('=')[1])
    return T
v1=load('grid_v1.txt')
freqs=sorted({k[3] for k in v1})
def E(T,mode,lv,pr,f,ref=1000): return (T[(mode,lv,pr,f)]-T[(mode,lv,0,f)])-(T[(mode,lv,pr,ref)]-T[(mode,lv,0,ref)])
for name in ('esc','det','escdet'):
    T=load(f'grid_{name}.txt')
    print(f"===== {name}")
    # gate 1: absolute T 25-80 Hz at PR100 <= +0.5 dB
    g1=max(T[('tone',lv,100,f)] for lv in (-24,-12,-6) for f in freqs if 25<=f<=80)
    # gate 2: common-carrier E <= 3 (ref 500 Hz to avoid the 997 Hz carrier)
    g2=max(E(T,m,-36,100,f,500) for m in ('carrier','xcarrier') for f in freqs if f<=250)
    # gate 3: PR<=60 unchanged within 0.25 dB
    g3=max(abs(T[k]-v1[k]) for k in T if k[2]<=60)
    print(f"maxT(25-80,PR100)={g1:+.2f}  carrierE={g2:.2f}  maxdev PR<=60={g3:.3f}")
    # gate 4: single-tone excess halved (dB) where v1 E>3
    worst=[]
    for lv in (-36,-24,-12,-6):
        for pr in (80,90,95,100):
            for f in freqs:
                if f>=1000: continue
                e0=E(v1,'tone',lv,pr,f); e1=E(T,'tone',lv,pr,f)
                if e0>3: worst.append((e1/e0, e0, e1, lv, pr, f))
    worst.sort(reverse=True)
    n_ok=sum(1 for w in worst if w[0]<=0.5)
    print(f"cases v1 E>3: {len(worst)}, halved: {n_ok}; worst ratio rows:")
    for w in worst[:6]: print(f"   ratio {w[0]:.2f}  v1 {w[1]:.1f} -> {w[2]:.1f} dB  @ {w[3]} dBFS PR{w[4]} {w[5]} Hz")
