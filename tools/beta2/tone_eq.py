"""Python port of AnbuCore's Color tone EQ (LIN_EQ_L / LIN_EQ_R) and the centered-mean fit (Data Pack section 3.1).

beta.1 runs a different fitted EQ per channel ("L/R component tolerance"). This script
  1. evaluates both channels' curves at the audio-path rate,
  2. fits ONE set of physical sections (same kinds: low shelf, two bells, high shelf, plus G0) to the mean dB curve
     on the Pack's 241-point grid, and
  3. prints C++ constants for LIN_EQ_C / LIN_EQ_G0C.
usage: python3 -I tone_eq.py [fs]
"""
import sys
import numpy as np
from scipy.optimize import least_squares

LIN_EQ_L = [(0, 32.17768506, 0.5200662133, 2.346868356), (1, 103.6128103, 0.2285238213, 1.708946567),
            (1, 2945.745546, 0.1519583267, 2.796360899), (2, 20000, 1.215910573, -0.4844031877)]
LIN_EQ_R = [(0, 43.85527521, 0.5629557641, 0.6833456376), (1, 45.35346644, 1.747025947, -0.03397529672),
            (1, 2840.423593, 0.1578263514, 2.505642677), (2, 20000, 1.130084762, -0.5932698258)]
G0 = (-2.552747163, -2.329852374)


def peaking(fs, f0, q, gdb):        # Vicanek 2016 magnitude-matched bell, as in AnbuCore Biquad::peaking
    f0 = min(f0, 0.49 * fs)
    G = 10 ** (gdb / 20); A = np.sqrt(G); w0 = 2 * np.pi * f0 / fs; z = 1 / (2 * A * q)
    if z <= 1:
        a1 = -2 * np.exp(-z * w0) * np.cos(np.sqrt(1 - z * z) * w0)
    else:
        a1 = -2 * np.exp(-z * w0) * np.cosh(np.sqrt(z * z - 1) * w0)
    a2 = np.exp(-2 * z * w0)
    s = np.sin(w0 / 2) ** 2; p0 = 1 - s; p1 = s; p2 = 4 * p0 * p1
    A0 = (1 + a1 + a2) ** 2; A1 = (1 - a1 + a2) ** 2; A2 = -4 * a2
    R1 = (A0 * p0 + A1 * p1 + A2 * p2) * G * G; R2 = (-A0 + A1 + 4 * (p0 - p1) * A2) * G * G
    B0 = A0; B2 = (R1 - R2 * p1 - B0) / (4 * p1 * p1); B1 = R2 + B0 + 4 * (p1 - p0) * B2
    sB1 = np.sqrt(max(B1, 0)); W = 0.5 * (np.sqrt(B0) + sB1)
    b0 = 0.5 * (W + np.sqrt(max(W * W + B2, 0))); b1 = 0.5 * (np.sqrt(B0) - sB1); b2 = -B2 / (4 * b0)
    return np.array([b0, b1, b2]), np.array([1, a1, a2])


def shelf(fs, f0, q, gdb, low):
    f0 = min(f0, 0.45 * fs)
    A = 10 ** (gdb / 40); w = 2 * np.pi * f0 / fs; c = np.cos(w); al = np.sin(w) / (2 * q); sa = 2 * np.sqrt(A) * al
    if low:
        b = [A * ((A + 1) - (A - 1) * c + sa), 2 * A * ((A - 1) - (A + 1) * c), A * ((A + 1) - (A - 1) * c - sa)]
        a = [(A + 1) + (A - 1) * c + sa, -2 * ((A - 1) + (A + 1) * c), (A + 1) + (A - 1) * c - sa]
    else:
        b = [A * ((A + 1) + (A - 1) * c + sa), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - sa)]
        a = [(A + 1) - (A - 1) * c + sa, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - sa]
    b, a = np.array(b), np.array(a)
    return b / a[0], a / a[0]


def section(fs, s):
    k, f0, q, g = s
    if k == 1:
        return peaking(fs, f0, q, g)
    return shelf(fs, f0, q, g, k == 0)


def response(fs, secs, g0, f):
    z = np.exp(-1j * 2 * np.pi * f / fs)
    H = np.full(len(f), 10 ** (g0 / 20), complex)
    for s in secs:
        b, a = section(fs, s)
        H *= (b[0] + b[1] * z + b[2] * z * z) / (a[0] + a[1] * z + a[2] * z * z)
    return H


GRID = np.geomspace(30, 16000, 241)


def fit(fs):
    hl = 20 * np.log10(abs(response(fs, LIN_EQ_L, G0[0], GRID)))
    hr = 20 * np.log10(abs(response(fs, LIN_EQ_R, G0[1], GRID)))
    target = 0.5 * (hl + hr)
    # parameters: per section log f0, log q, gain; plus g0. Kinds fixed (0,1,1,2); start from the mean of L and R.
    kinds = [0, 1, 1, 2]
    p0 = []
    for sl, sr in zip(LIN_EQ_L, LIN_EQ_R):
        p0 += [np.log(np.sqrt(sl[1] * sr[1])), np.log(np.sqrt(sl[2] * sr[2])), 0.5 * (sl[3] + sr[3])]
    p0 += [0.5 * (G0[0] + G0[1])]

    # physical bounds: the high shelf keeps the 20 kHz corner both channels share; Q 0.1..2; low shelf 10..200 Hz
    lo = [np.log(10), np.log(.1), -6, np.log(20), np.log(.1), -6, np.log(1000), np.log(.1), -6, np.log(20000) - 1e-9, np.log(.1), -6, -6]
    hi = [np.log(200), np.log(2), 6, np.log(400), np.log(2), 6, np.log(8000), np.log(2), 6, np.log(20000) + 1e-9, np.log(2), 6, 6]
    p0 = list(np.clip(p0, lo, hi))

    def unpack(p):
        secs = [(kinds[i], float(np.exp(p[3 * i])), float(np.exp(p[3 * i + 1])), float(p[3 * i + 2])) for i in range(4)]
        secs[3] = (2, 20000.0, secs[3][2], secs[3][3])
        return secs, float(p[-1])

    def res(p):
        secs, g0 = unpack(p)
        return 20 * np.log10(abs(response(fs, secs, g0, GRID))) - target

    r = least_squares(res, p0, bounds=(lo, hi), x_scale='jac', max_nfev=20000)
    secs, g0 = unpack(r.x)
    return secs, g0, hl, hr, target, r.fun


if __name__ == '__main__':
    fs = float(sys.argv[1]) if len(sys.argv) > 1 else 192000.0
    secs, g0, hl, hr, target, err = fit(fs)
    i1k = np.argmin(abs(GRID - 1000))
    print(f'fit at {fs:.0f} Hz: RMS {np.sqrt(np.mean(err**2)):.5f} dB, max {abs(err).max():.5f} dB')
    for q in (50, 100, 200, 500, 1000, 5000, 10000, 16000):
        j = np.argmin(abs(GRID - q))
        print(f'{q:6d} Hz  L {hl[j]:+.3f}  R {hr[j]:+.3f}  L-R {hl[j]-hr[j]:+.3f}  mean {target[j]:+.3f}  fit err {err[j]:+.4f}')
    print('// centered tone curve: one physical set fitted to the mean dB of LIN_EQ_L and LIN_EQ_R (tools/beta2/tone_eq.py)')
    print('constexpr EqSection LIN_EQ_C[4] = { ' + ', '.join('{ %d, %.10g, %.10g, %.10g }' % s for s in secs) + ' };')
    print('constexpr double LIN_EQ_G0C = %.10g;' % g0)
    for fs2 in (44100 * 4, 48000.0, 96000 * 2, 44100.0):
        e = 20 * np.log10(abs(response(fs2, secs, g0, GRID))) - 0.5 * (20 * np.log10(abs(response(fs2, LIN_EQ_L, G0[0], GRID))) + 20 * np.log10(abs(response(fs2, LIN_EQ_R, G0[1], GRID))))
        print(f'  check at {fs2:.0f}: RMS {np.sqrt(np.mean(e**2)):.5f} dB, 1 kHz {e[i1k]:+.5f} dB')
