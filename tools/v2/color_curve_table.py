# Reproduces Data Pack §4.2 isolated-curve table for candidate C (pure F, 1 kHz @192 kHz, one period, -12 dBFS)
import numpy as np
def F(x, c):
    d = 1 + 2*c; z = d*x
    A = .10*c + .08*c*c; B = .10*c + .25*c*c
    return x + z*z*(A - B*z)/(d*(1 + z*z))
def row(c, lvl=-12):
    x = 10**(lvl/20)*np.sin(2*np.pi*np.arange(192)/192)
    a = np.abs(np.fft.rfft(F(x, c))); a0 = np.abs(np.fft.rfft(x))
    db = lambda v: 20*np.log10(max(v, 1e-30))
    return db(a[1]/a0[1]), db(a[2]/a[1]), db(a[3]/a[1]), 100*np.linalg.norm(a[2:21])/a[1]
print("Color  fund_dB   H2dBc   H3dBc   THD%")
for c in (0, .10, .25, .50, .65, 1):
    f, h2, h3, t = row(c); print(f"{c*100:5.0f} {f:8.3f} {h2:7.2f} {h3:7.2f} {t:7.3f}")
print("50% at -24/-3:", round(row(.5,-24)[3],3), round(row(.5,-3)[3],3))
# slope bound check
x = np.linspace(-50, 50, 400001)
print("min F' over c grid:", min(np.min(np.gradient(F(x,c), x)) for c in np.linspace(0,1,21)))
