import sys, os, subprocess, numpy as np, json
R=sys.argv[1]; OUT=sys.argv[2]; FS=48000
def render(x, **p):
    fi,fo=OUT+'/tmp/in.f32',OUT+'/tmp/out.f32'; np.stack([x,x],1).astype(np.float32).tofile(fi)
    subprocess.run([R,fi,fo]+[f"{k}={v}" for k,v in p.items()],capture_output=True,check=True)
    return np.fromfile(fo,dtype=np.float32).reshape(-1,2)
res={}
for name,p in {"neutral_PR0_C0_OSoff":dict(peakReduction=0,color=0,oversampling=0),"PR40_C25_4x_low_level(-40dBFS)":dict(peakReduction=40,color=25,oversampling=2)}.items():
    row={}
    for f in (30,60,100,300,1000,3000,6000,10000,12000,15000,18000,20000):
        t=np.arange(FS)/FS; x=10**(-40/20)*np.sin(2*np.pi*f*t)
        y=render(x,noiseOn=0,autoGain=0,osPhase=0,**p)
        row[f]=round(20*np.log10(np.sqrt(np.mean(y[FS//2:,0]**2))/np.sqrt(np.mean(x[FS//2:]**2))),2)
    res[name]=row
json.dump(res,open(OUT+'/anbu_fr.json','w'),indent=1); print(json.dumps(res))
