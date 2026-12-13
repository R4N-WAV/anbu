// Anbu 2 - DSP core. JUCE-free, sample-rate independent.
//
//   base rate : input -> Color tone EQ (linear) -> linked sidechain (45 Hz HPF, plus a 20 Hz copy at high PR)
//               -> optical cell model -> conductance G[n]
//   OS rate   : Color tone EQ -> Color residual (variant A/B/C) -> audio path
//               (HF bells, shunt cell with series cap, bounded bass escape at high PR, cell modulation, output stage)
//   after OS  : side lift, output, mix, Auto Gain, Limit guard (done by the processor)
//
// v2 changes against 1.0.0 (see docs/v2/ENGINEERING_REPORT.md):
//   - sub at high Peak Reduction: the detector also reads a 20 Hz high-passed copy (half of its excess over the
//     45 Hz reading is added), and the series-cap bass escape is bounded to +3 dB over the direct path; both fade
//     in from PR 60 to PR 90 (PR <= 60 is bit-identical to v1)
//   - Color 0 is neutral: the fixed 12 kHz bell and the output stage's curvature fade in over Color 0..25 %
//     (identical to v1 from 25 % up)
//   - Color drive variants: A = v1, B = v1 residuals with a remapped drive, C = split asymmetric residual
//   - no noise generator, no display-only outputs
//
// All constants come from AnbuConstants.h, generated from the fits to the reference renders.
#pragma once
#include <cmath>
#include <algorithm>
#include <vector>
#include "AnbuConstants.h"

namespace anbu {

constexpr double kPi = 3.14159265358979323846;
inline double smoothstep01(double u) noexcept { u = std::clamp(u, 0.0, 1.0); return u * u * (3.0 - 2.0 * u); }

// v2 sub control: onset of both bass corrections (Peak Reduction), detector blend, escape limit
namespace subfix {
constexpr double kOnPR = 60.0, kSpanPR = 30.0;  // fades in from PR 60 to PR 90; zero at or below PR 60
constexpr double kBeta = 0.5;                    // weight of the 20 Hz detector excess (1.0 = stronger listening alternative)
constexpr double kEscapeDb = 3.0;                // series-cap path may add at most this much over the direct path
constexpr double kDetHpf = 20.0;
inline double amount(double pr) noexcept { return smoothstep01((pr - kOnPR) / kSpanPR); }
}
// harness-only switch for listening comparisons (not a parameter, never saved):
// 0 = 1.0 behaviour (no bass correction), 1 = shipped (beta 0.5 + bounded escape), 2 = stronger alternative (beta 1.0)
struct SubFixMode { int mode = 1; double beta() const noexcept { return mode == 0 ? 0.0 : mode == 2 ? 1.0 : subfix::kBeta; } bool escape() const noexcept { return mode != 0; } };

// ------------------------------------------------------------------------------------------ voicing (engine revision)
// Which engine a session plays. kEngineRevision 2 = 2.0.0-beta.1 exactly (restored for sessions saved by beta.1);
// 3 = 2.0.0-beta.2. Every term can also be chosen on its own by the test harness (never a parameter, never saved), so
// each change is reproducible in isolation (Data Pack section 1, Master Prompt section 1.5).
struct Voicing
{
    // beta.1's "L/R component tolerance": terms that differ between the channels (bit set = channel 1 differs)
    enum : int { asymToneAudio = 1, asymToneDetector = 2, asymResidual = 4, asymSilk = 8, asymCellMod = 16, asymAll = 31 };
    enum ColorEngine : int { colorBeta1 = 0, colorA = 1, colorB = 2 };
    int asym = 0;                   // beta.1: asymAll
    int color = colorA;             // beta.1: colorBeta1 (drive remapped by colorDriveB, even and odd together)
    bool toneAudition = false;      // section 4 half-depth post-wet audition cascade (harness only so far)
    int timing = 0;                 // 0 = the fitted three-stage cell smoothing; 1 = section 6.2 two-state trial (harness only)
    double lowOdd = 0.64;           // candidate B: weight of low-band odd products ("b")
    double uFix = -1.0, vFix = -1.0; // harness: candidate A with fixed even / odd weights at every position (< 0 = table)

    static Voicing forRevision (int rev) noexcept
    {
        Voicing v;
        if (rev <= 2) { v.asym = asymAll; v.color = colorBeta1; }
        return v;
    }
    bool operator== (const Voicing& o) const noexcept
    {
        return asym == o.asym && color == o.color && toneAudition == o.toneAudition && timing == o.timing && lowOdd == o.lowOdd
            && uFix == o.uFix && vFix == o.vFix;
    }
    bool operator!= (const Voicing& o) const noexcept { return ! (*this == o); }
};

// ------------------------------------------------------------------------------------------ biquad
struct Biquad {
    double b0 = 1, b1 = 0, b2 = 0, a1 = 0, a2 = 0, z1 = 0, z2 = 0;
    inline double run(double x) noexcept { const double y = b0 * x + z1; z1 = b1 * x - a1 * y + z2; z2 = b2 * x - a2 * y; return y; }
    void reset() noexcept { z1 = z2 = 0; }
    void set(double B0, double B1, double B2, double A0, double A1, double A2) noexcept {
        b0 = B0 / A0; b1 = B1 / A0; b2 = B2 / A0; a1 = A1 / A0; a2 = A2 / A0;
    }
    static double clampF(double f0, double fs) { return std::min(f0, 0.45 * fs); }
    void peaking(double fs, double f0, double q, double gdb) {      // magnitude-matched to the analog bell (Vicanek 2016)
        f0 = std::min(f0, 0.49 * fs);
        const double G = std::pow(10.0, gdb / 20.0), A = std::sqrt(G), w0 = 2 * kPi * f0 / fs, z = 1.0 / (2 * A * q);
        const double p_a1 = -2 * std::exp(-z * w0) * (z <= 1 ? std::cos(std::sqrt(1 - z * z) * w0) : std::cosh(std::sqrt(z * z - 1) * w0));
        const double p_a2 = std::exp(-2 * z * w0);
        const double s = std::pow(std::sin(w0 / 2), 2), p0 = 1 - s, p1 = s, p2 = 4 * p0 * p1;
        const double A0 = (1 + p_a1 + p_a2) * (1 + p_a1 + p_a2), A1 = (1 - p_a1 + p_a2) * (1 - p_a1 + p_a2), A2 = -4 * p_a2;
        const double R1 = (A0 * p0 + A1 * p1 + A2 * p2) * G * G, R2 = (-A0 + A1 + 4 * (p0 - p1) * A2) * G * G;
        const double B0 = A0, B2 = (R1 - R2 * p1 - B0) / (4 * p1 * p1), B1 = R2 + B0 + 4 * (p1 - p0) * B2;
        const double sB1 = std::sqrt(std::max(B1, 0.0)), W = 0.5 * (std::sqrt(B0) + sB1);
        const double nb0 = 0.5 * (W + std::sqrt(std::max(W * W + B2, 0.0)));
        b0 = nb0; b1 = 0.5 * (std::sqrt(B0) - sB1); b2 = -B2 / (4 * nb0);
        a1 = p_a1; a2 = p_a2;
    }
    void lowshelf(double fs, double f0, double q, double gdb) {
        f0 = clampF(f0, fs);
        const double A = std::pow(10.0, gdb / 40.0), w = 2 * kPi * f0 / fs, c = std::cos(w), al = std::sin(w) / (2 * q), sa = 2 * std::sqrt(A) * al;
        set(A * ((A + 1) - (A - 1) * c + sa), 2 * A * ((A - 1) - (A + 1) * c), A * ((A + 1) - (A - 1) * c - sa),
            (A + 1) + (A - 1) * c + sa, -2 * ((A - 1) + (A + 1) * c), (A + 1) + (A - 1) * c - sa);
    }
    void highshelf(double fs, double f0, double q, double gdb) {
        f0 = clampF(f0, fs);
        const double A = std::pow(10.0, gdb / 40.0), w = 2 * kPi * f0 / fs, c = std::cos(w), al = std::sin(w) / (2 * q), sa = 2 * std::sqrt(A) * al;
        set(A * ((A + 1) + (A - 1) * c + sa), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - sa),
            (A + 1) - (A - 1) * c + sa, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - sa);
    }
    void highpass(double fs, double f0, double q) {
        f0 = clampF(f0, fs);
        const double w = 2 * kPi * f0 / fs, al = std::sin(w) / (2 * q), c = std::cos(w);
        set((1 + c) / 2, -(1 + c), (1 + c) / 2, 1 + al, -2 * c, 1 - al);
    }
    void lowpass(double fs, double f0, double q) {
        f0 = clampF(f0, fs);
        const double w = 2 * kPi * f0 / fs, al = std::sin(w) / (2 * q), c = std::cos(w);
        set((1 - c) / 2, 1 - c, (1 - c) / 2, 1 + al, -2 * c, 1 - al);
    }
    void section(double fs, const EqSection& s) {
        if (s.kind == 0) lowshelf(fs, s.f0, s.q, s.g);
        else if (s.kind == 1) peaking(fs, s.f0, s.q, s.g);
        else highshelf(fs, s.f0, s.q, s.g);
    }
};

struct OnePole {               // y += a (x - y)
    double a = 1, y = 0;
    void lp(double fs, double fc) { a = 1.0 - std::exp(-2 * kPi * fc / fs); }
    void tau(double fs, double t) { a = 1.0 - std::exp(-1.0 / (t * fs)); }
    inline double run(double x) noexcept { y += a * (x - y); return y; }
};

// Data Pack section 6.2 two-state smoother on linked reduction demand D (dB): a fast state f and an exposure state s,
// r = f + 0.32 z^2 / (z + 0.10), z = max(s - f, 0). Each update is a convex combination, so f <= r <= max(f, s).
struct TwoStateSmoother {
    double fA = 0, fR = 0, sA = 0, sR = 0, f = 0, s = 0;
    void prepare(double rate) {
        auto al = [rate](double t) { return -std::expm1(-1.0 / (rate * t)); };
        fA = al(0.006); fR = al(0.075); sA = al(0.650); sR = al(1.350);
        reset();
    }
    void reset() noexcept { f = s = 0.0; }
    inline double run(double D) noexcept {
        f += (D > f ? fA : fR) * (D - f);
        s += (D > s ? sA : sR) * (D - s);
        const double z = std::max(s - f, 0.0);
        return f + 0.32 * z * z / (z + 0.10);
    }
};

inline double interpTable(const double* tab, double pr) {        // tables at PR 0,25,50,75,100
    pr = std::clamp(pr, 0.0, 100.0);
    const double p = pr / 25.0; const int i = std::min(3, (int)p); const double f = p - i;
    return tab[i] + f * (tab[i + 1] - tab[i]);
}
inline double interpTableLog(const double* tab, double pr) {     // geometric interpolation; tab[0] may be 0
    pr = std::clamp(pr, 0.0, 100.0);
    if (pr <= 0.0) return tab[0];
    const double p = pr / 25.0; const int i = std::min(3, (int)p); const double f = p - i;
    const double a = std::max(tab[i], tab[1] * 1e-3), b = std::max(tab[i + 1], 1e-12);
    if (i == 0) return tab[1] * std::pow(f, 1.5);                 // smooth onset from PR 0 to 25
    return std::exp(std::log(a) + f * (std::log(b) - std::log(a)));
}
inline double Tsh(double a, double th, double p, double q) noexcept {
    const double r = std::max(a / th, 1e-9), rp = std::pow(r, p);
    return rp / (1 + rp) * std::pow(r, q);
}

// ------------------------------------------------------------------------------------------ settings
struct Settings {
    double peakReduction = 50.0;   // 0..100 (LA-2A knob scale)
    bool limit = false;
    double color = 0.25;           // 0..1   (0 = off, ~0.25 = Lindell default, ~0.8 = Lindell THD max, 1 = overkill)
};

// ------------------------------------------------------------------------------------------ control path (base rate)
class OptoControl {
public:
    void prepare(double fs) {
        fs_ = fs; dt_ = 1.0 / fs;
        using namespace consts;
        aA_ = 1.0 - std::exp(-dt_ / TDA); aR_ = 1.0 - std::exp(-dt_ / TDR);
        aM_ = 1.0 - std::exp(-dt_ / RIP_TM);
        for (auto* b : { &hpL_, &hpR_ }) b->highpass(fs, SC_HPF, SC_HPQ);
        for (auto* b : { &hp20L_, &hp20R_ }) b->highpass(fs, subfix::kDetHpf, SC_HPQ);
        for (auto* b : { &sh20L_, &sh20R_ }) b->highshelf(fs, SC_SHF, 0.7071, SC_SHG);
        for (auto* b : { &shL_, &shR_ }) b->highshelf(fs, SC_SHF, 0.7071, SC_SHG);
        rip_.lowpass(fs, RIP_FC, 0.7071);
        aLF_ = 1.0 - std::exp(-2 * kPi * CAP_LF / fs); aW_ = 1.0 - std::exp(-dt_ / 0.05);
        for (int c = 0; c < 2; ++c) for (int k = 0; k < 4; ++k) eq_[c][k].section(fs, c == 0 ? LIN_EQ_L[k] : LIN_EQ_R[k]);
        eqG0_[0] = std::pow(10.0, LIN_EQ_G0[0] / 20.0); eqG0_[1] = std::pow(10.0, LIN_EQ_G0[1] / 20.0);
        for (int c = 0; c < 2; ++c) for (int k = 0; k < 4; ++k) eqC_[c][k].section(fs, LIN_EQ_C[k]);
        eqG0C_ = std::pow(10.0, LIN_EQ_G0C / 20.0);
        trial_.prepare(fs);           // section 6.2 two-state trial, one update per base-rate sample
        reset();
    }
    void setVoicing(const Voicing& v) noexcept { voicing_ = v; }
    double idleConductance() const noexcept { return Gidle_; }
    void reset() {
        env_ = um_ = 0; G_[0] = G_[1] = G_[2] = 0; lfy_ = eLF_ = eAll_ = 0;
        for (auto* b : { &hpL_, &hpR_, &shL_, &shR_, &rip_, &hp20L_, &hp20R_, &sh20L_, &sh20R_ }) b->reset();
        for (auto& c : eq_) for (auto& b : c) b.reset();
        for (auto& c : eqC_) for (auto& b : c) b.reset();
        trial_.reset();
    }
    void setSettings(const Settings& s, double toneAmt) {
        using namespace consts;
        const bool L = s.limit;
        k_ = L ? K_L : K_C; a_ = L ? AEXP_L : AEXP_C; invAsat2_ = 1.0 / ((L ? ASAT_L : ASAT_C) * (L ? ASAT_L : ASAT_C));
        Pamp_ = std::pow(10.0, interpTable(P_TAB, s.peakReduction) / 20.0);
        Gidle_ = interpTableLog(GIDLE_TAB, s.peakReduction);
        if (s.peakReduction <= 0.0) Pamp_ = 0.0;
        toneAmt_ = toneAmt;
        beta_ = sub_.beta() * subfix::amount(s.peakReduction);
    }
    // x: input at base rate (after input gain). out: conductance (signal part, with ripple), slow part, and
    // capW = how far the series cap is allowed to act (bass dominance of the programme; 1 = a pure bass tone).
    void process(const float* xL, const float* xR, int n, double* Gout, double* Gslow, double* capW) noexcept {
        using namespace consts;
        const double q[3] = { Q1, Q2, 1.0 - Q1 - Q2 }, ta[3] = { TA1, TA2, TA3 }, tr[3] = { TR1, TR2, TR3 };
        for (int i = 0; i < n; ++i) {
            double l = xL[i], r = xR[i];
            const double xm = 0.5 * (l + r);
            lfy_ += aLF_ * (xm - lfy_);
            eLF_ += aW_ * (lfy_ * lfy_ - eLF_); eAll_ += aW_ * (xm * xm - eAll_);
            capW[i] = std::max(std::pow(std::clamp(eLF_ / (eAll_ + 1e-15), 0.0, 1.0), CAP_K), 1e-4);
            // the sidechain sees the Color tone curve (the cell sits after it). beta.1: a different fitted curve per
            // channel; beta.2: the centered curve on both (both sets always run, so a change never starts cold)
            const double tl = eq_[0][3].run(eq_[0][2].run(eq_[0][1].run(eq_[0][0].run(l)))) * eqG0_[0];
            const double trr = eq_[1][3].run(eq_[1][2].run(eq_[1][1].run(eq_[1][0].run(r)))) * eqG0_[1];
            const double cl = eqC_[0][3].run(eqC_[0][2].run(eqC_[0][1].run(eqC_[0][0].run(l)))) * eqG0C_;
            const double cr = eqC_[1][3].run(eqC_[1][2].run(eqC_[1][1].run(eqC_[1][0].run(r)))) * eqG0C_;
            if (voicing_.asym & Voicing::asymToneDetector) { l += toneAmt_ * (tl - l); r += toneAmt_ * (trr - r); }
            else { l += toneAmt_ * (cl - l); r += toneAmt_ * (cr - r); }
            const double sL = shL_.run(hpL_.run(l)), sR = shR_.run(hpR_.run(r));
            double u = std::max(std::fabs(sL), std::fabs(sR));
            {   // v2: a 20 Hz high-passed copy of the same detector; at high PR its excess over the 45 Hz reading is added,
                // so deep bass is not under-read (the filters always run, so engaging it never starts from cold state)
                const double u20 = std::max(std::fabs(sh20L_.run(hp20L_.run(l))), std::fabs(sh20R_.run(hp20R_.run(r))));
                if (beta_ > 0.0) u += beta_ * std::max(0.0, u20 - u);
            }
            env_ += (u > env_ ? aA_ : aR_) * (u - env_);
            const double A = Pamp_ * env_, Ae = A / std::sqrt(1.0 + A * A * invAsat2_);
            double Gs = 0.0;
            if (Ae > 1e-9) Gs = k_ * std::exp(a_ * std::log(Ae)) / (1.0 + std::exp(MEXP * std::log(ATH / Ae)));
            double tot = 0.0;
            if (voicing_.timing == 1) {
                // section 6.2 trial, in place of the three-stage smoothing: linked demand D in dB re idle, a fast and
                // an exposure state, r = f + 0.32 z^2 / (z + 0.1), z = max(s - f, 0); f <= r <= max(f, s)
                const double base = 1.0 + Gidle_;
                const double D = std::clamp(20.0 * std::log10((base + Gs) / base), 0.0, 60.0);
                tot = base * std::pow(10.0, trial_.run(D) / 20.0) - base;
            } else {
                const double speed = 1.0 + CSLOW * std::exp(-Gs / GA);
                for (int s = 0; s < 3; ++s) {
                    const double Gt = q[s] * Gs;
                    if (Gt > G_[s]) G_[s] += std::min(1.0, dt_ / (ta[s] * speed)) * (Gt - G_[s]);
                    else {
                        const double rate = (1.0 / tr[s]) * (1.0 + std::exp(BETA * std::log(G_[s] / GR + 1e-30)));
                        G_[s] -= std::min(1.0, dt_ * rate) * (G_[s] - Gt);
                    }
                    tot += G_[s];
                }
            }
            const double ul = rip_.run(u);
            um_ += aM_ * (u - um_);
            double rr = 0.0;
            if (um_ > 1e-6) rr = std::clamp(RIP_RHO * (ul - um_) / um_, -0.5, 1.0);
            Gslow[i] = Gidle_ + tot;
            Gout[i] = Gidle_ + tot * (1.0 + rr);
        }
    }
private:
    double fs_ = 48000, dt_ = 1 / 48000.0, aA_ = 0, aR_ = 0, aM_ = 0;
    double k_ = 1, a_ = 1, invAsat2_ = 1, Pamp_ = 1, Gidle_ = 0, toneAmt_ = 0;
    double env_ = 0, um_ = 0, G_[3] = { 0, 0, 0 }, aLF_ = 0, aW_ = 0, lfy_ = 0, eLF_ = 0, eAll_ = 0, eqG0_[2] = { 1, 1 };
    Biquad hpL_, hpR_, shL_, shR_, rip_, eq_[2][4], hp20L_, hp20R_, sh20L_, sh20R_, eqC_[2][4];
    double beta_ = 0.0, eqG0C_ = 1.0;
    TwoStateSmoother trial_;
    Voicing voicing_ = Voicing::forRevision(2);
public:
    void setSubFix(SubFixMode m) noexcept { sub_ = m; }
private:
    SubFixMode sub_;
};

// ------------------------------------------------------------------------------------------ Color drive mapping
// v1 mapping (variant A). 0..25 %: the fitted console character fades in; above that the Silk stage takes over.
inline double colorPush(double c) { const double u = std::clamp((c - 0.75) / 0.25, 0.0, 1.0); return u * u * (3.0 - 2.0 * u); }
inline double colorKappa(double c) { c = std::clamp(c, 0.0, 1.0); const double x = 2.0 * c * c * c / 0.22; return 0.22 * x / std::sqrt(1.0 + x * x); }
inline double colorSilk(double c) { c = std::clamp(c, 0.0, 1.0); return 1.3 * c * c * c * (1.0 + 0.3 * colorPush(c)); }
inline double colorTone(double c) { c = std::clamp(c, 0.0, 1.0); return std::min(1.0, c / 0.25) + 0.2 * colorPush(c); }
// Variant B: the knob position drives the same residuals as a higher v1 position, so the lower half does more.
// (new %, old %) = (0,0) (10,18) (25,38) (50,61) (65,73) (100,100), linear in between. The tone curve keeps its own mapping.
inline double colorDriveB(double c) {
    static constexpr double xs[] = { 0.0, 0.10, 0.25, 0.50, 0.65, 1.0 }, ys[] = { 0.0, 0.18, 0.38, 0.61, 0.73, 1.0 };
    c = std::clamp(c, 0.0, 1.0);
    for (int k = 0; k < 5; ++k)
        if (c <= xs[k + 1]) return ys[k] + (c - xs[k]) / (xs[k + 1] - xs[k]) * (ys[k + 1] - ys[k]);
    return 1.0;
}
// Character that v1 had even at Color 0 (fixed 12 kHz bell, output-stage curvature): fades in over Color 0..25 %.
inline double colorFixedCharacter(double c) { return smoothstep01(c / 0.25); }

// 2.0.0-beta.2 Color candidates (Data Pack section 5). Tables in Color 0..1, linear between knots.
namespace color2 {
inline double lerpTable(const double* xs, const double* ys, int n, double c) {
    c = std::clamp(c, xs[0], xs[n - 1]);
    for (int k = 0; k < n - 1; ++k)
        if (c <= xs[k + 1]) return ys[k] + (c - xs[k]) / (xs[k + 1] - xs[k]) * (ys[k + 1] - ys[k]);
    return ys[n - 1];
}
constexpr double kX[7] = { 0.0, 0.10, 0.25, 0.50, 0.65, 0.85, 1.0 };
// Candidate A (section 5.1): the beta.1 residual at an "old position", its even part weighted u and odd part v
constexpr double kAOld[7] = { 0.0, 0.10, 0.25, 0.50, 0.50, 0.50, 1.0 };
constexpr double kAU[7] = { 0.0, 0.10, 0.13, 0.13, 0.35, 1.0, 1.0 };
constexpr double kAV[7] = { 0.0, 0.55, 0.55, 0.55, 0.80, 1.0, 1.0 };
// Candidate B (section 5.2): even and odd amplitudes of the split rational residual
constexpr double kBE[7] = { 0.0, 0.0018, 0.006, 0.014, 0.032, 0.083, 0.145 };
constexpr double kBO[7] = { 0.0, 0.009, 0.020, 0.046, 0.071, 0.115, 0.240 };
inline double aOld(double c) { return lerpTable(kX, kAOld, 7, c); }
inline double aU(double c) { return lerpTable(kX, kAU, 7, c); }
inline double aV(double c) { return lerpTable(kX, kAV, 7, c); }
inline double bE(double c) { return lerpTable(kX, kBE, 7, c); }
inline double bO(double c) { return lerpTable(kX, kBO, 7, c); }
}

enum class ColorVariant { A = 0, B = 1, C = 2 };

// ------------------------------------------------------------------------------------------ audio path (oversampled rate)
class AudioPath {
public:
    void prepare(double fsOS, int osFactor) {
        fs_ = fsOS; dt_ = 1.0 / fsOS; os_ = osFactor;
        using namespace consts;
        aE_ = 1.0 - std::exp(-dt_ / 0.02);
        aEA_ = 1.0 - std::exp(-dt_ / ENV_A); aER_ = 1.0 - std::exp(-dt_ / ENV_R);
        aLdn_ = -std::expm1(-dt_ / 0.008); aLup_ = -std::expm1(-dt_ / 0.120);
        Cn_ = 1.0 / (2 * kPi * CAP_FP);
        M_ = std::pow(10.0, MAKEUP_DB / 20.0);
        eqG0_[0] = std::pow(10.0, LIN_EQ_G0[0] / 20.0); eqG0_[1] = std::pow(10.0, LIN_EQ_G0[1] / 20.0);
        auto onePole = [&](double f) { return -std::expm1(-2 * kPi * f / fs_); };   // t = 1/(2 pi f)
        aC100_ = onePole(100.0); aC4800_ = onePole(std::min(4800.0, 0.45 * fs_)); aC5_ = onePole(5.0);
        for (int c = 0; c < 2; ++c) {
            for (Ch* p : { &ch_[c] }) {
                Ch& s = *p;
                s.hf0.peaking(fs_, HF0_F, 0.7, HF0_G);
                for (int k = 0; k < 4; ++k) { s.eq[k].section(fs_, c == 0 ? LIN_EQ_L[k] : LIN_EQ_R[k]); s.eqC[k].section(fs_, LIN_EQ_C[k]); }
                s.ex.tau(fs_, 0.02); s.ep.tau(fs_, 0.02);
                s.dcd.lp(fs_, 8.0); s.dco.lp(fs_, 5.0);
                s.post.lp(fs_, std::min(LN_FPOST, 0.45 * fs_));
                s.sLo.lowpass(fs_, SILK_LO, 0.7071); s.sMid.lowpass(fs_, SILK_SPLIT, 0.7071); s.sEnv.tau(fs_, 0.04); s.sDc.lp(fs_, 6.0);
                s.sTop.lp(fs_, std::min(SILK_TOP, 0.45 * fs_));
            }
        }
        setPhi();
        eqG0C_ = std::pow(10.0, LIN_EQ_G0C / 20.0);
        hf0Db_ = HF0_G;
        reset();
    }
    void setVoicing(const Voicing& v) noexcept {
        const bool phiChange = (v.asym & Voicing::asymResidual) != (voicing_.asym & Voicing::asymResidual);
        voicing_ = v;
        if (phiChange) setPhi();
    }
    const Voicing& voicing() const noexcept { return voicing_; }
    void reset() {
        for (Ch* p : { &ch_[0], &ch_[1] }) {
            Ch& c = *p;
            c.bell.reset(); c.bell2.reset(); c.hf0.reset(); for (auto& b : c.eq) b.reset(); for (auto& b : c.eqC) b.reset();
            c.vc = 0; c.em2 = c.em3 = c.ef = 0; c.phi.y = 0; c.ex.y = c.ep.y = 1e-12; c.dcd.y = 0; c.dco.y = 0; c.post.y = 0;
            c.sLo.reset(); c.sMid.reset(); c.sEnv.y = 0; c.sDc.y = 0; c.sTop.y = 0;
            c.cl = c.cu = c.cdc = 0;
            c.bl = c.ba = c.bdc = 0;
        }
        Gprev_ = 0; Gsprev_ = 0; lam_ = 1.0; pendLam_ = 1.0; bellCtr_ = 0;
    }
    void setVariant(ColorVariant v) noexcept { variant_ = v; }
    void setSubFix(SubFixMode m) noexcept { sub_ = m; }
    ColorVariant variant() const noexcept { return variant_; }
    // color: knob position 0..1 (smoothed by the caller)
    void setSettings(const Settings& s, double color) {
        using namespace consts;
        pr_ = s.peakReduction; color_ = std::clamp(color, 0.0, 1.0);
        toneAmt_ = colorTone(color_);                       // the tone curve keeps its own coordinate in every engine
        // the residual's knob position: beta.1 = the knob; candidate A = an "old position" from its table
        const double resPos = voicing_.color == Voicing::colorA ? color2::aOld(color_) : color_;
        const double drive = variant_ == ColorVariant::B ? colorDriveB(resPos) : resPos;
        const bool oldResidual = voicing_.color != Voicing::colorB && variant_ != ColorVariant::C;
        kappa_ = oldResidual ? colorKappa(drive) : 0.0;
        silk_ = oldResidual ? colorSilk(drive) : 0.0;
        uA_ = voicing_.color == Voicing::colorA ? (voicing_.uFix >= 0.0 ? voicing_.uFix : color2::aU(color_)) : 1.0;
        vA_ = voicing_.color == Voicing::colorA ? (voicing_.vFix >= 0.0 ? voicing_.vFix : color2::aV(color_)) : 1.0;
        if (voicing_.color == Voicing::colorB) {
            // section 5.2: factor (E, O) into a magnitude M and normalized terms; the residual's DC memory is then
            // scaled by M, so the C0 endpoint fades without a step. Below C10 the C10 proportions are held.
            const double E = color2::bE(color_), O = color2::bO(color_), M = std::max(E, O);
            mB_ = M;
            if (M > 0.0) { eB_ = E / M; oB_ = O / M; }
            else { eB_ = color2::kBE[1] / color2::kBO[1]; oB_ = 1.0; }
        } else mB_ = 0.0;
        cC_ = variant_ == ColorVariant::C && voicing_.color == Voicing::colorBeta1 ? color_ : 0.0;
        if (cC_ > 0.0) {
            dC_ = 1.0 + 2.0 * cC_; invdC_ = 1.0 / dC_;
            aCoef_ = 0.10 * cC_ + 0.08 * cC_ * cC_; bCoef_ = 0.10 * cC_ + 0.25 * cC_ * cC_;
        }
        fixed_ = colorFixedCharacter(color_);
        const double hf = HF0_G * fixed_;
        if (std::abs(hf - hf0Db_) > 1e-4) { hf0Db_ = hf; for (auto& c : ch_) c.hf0.peaking(fs_, HF0_F, 0.7, hf); }
        mu1_ = interpTableLog(MU1_TAB, pr_); mu2_ = interpTableLog(MU2_TAB, pr_); mu3_ = interpTable(MU3_TAB, pr_);
        bpr_ = interpTable(BPR_TAB, pr_);
        if (pr_ <= 0.0) { mu1_ = mu2_ = mu3_ = 0.0; }
        escAmt_ = sub_.escape() ? subfix::amount(pr_) : 0.0;
    }
    // G / Gslow / capW at base rate for this block (nOS / os samples).
    void process(float* L, float* R, int nOS, const double* G, const double* Gslow, const double* capW) noexcept {
        using namespace consts;
        float* io[2] = { L, R };
        const double lim = std::pow(10.0, subfix::kEscapeDb / 20.0) - 1.0;
        for (int i = 0; i < nOS; ++i) {
            const int bi = i / os_; const double fr = (double)(i % os_ + 1) / os_;
            const double Gc = Gprev_ + fr * (G[bi] - Gprev_);
            const double Gs = Gsprev_ + fr * (Gslow[bi] - Gsprev_);
            if ((i % os_) == os_ - 1) { Gprev_ = G[bi]; Gsprev_ = Gslow[bi]; }
            const bool coefTick = bellCtr_ == 0;
            bellCtr_ = (bellCtr_ + 1) & 31;                  // 32-sample coefficient clock, continuous across blocks
            if (coefTick) {
                const double B = bpr_ / (1.0 + Gs / BELL_D) + BELL_G1 * Gs / (Gs + BELL_G2) * std::exp(-Gs / BELL_G3);
                for (auto& c : ch_) { c.bell.peaking(fs_, BELL_F, BELL_Q, B); c.bell2.peaking(fs_, 20600.0, 0.99, B * BELL2_R); }
                // v2: bound the series-cap (bass) escape for this frozen state: r = max over 16..100 Hz of |G Hvc|,
                // lambda_safe = (lin(3 dB) - 1) / r; blended in with PR and slow GR, shared by both channels
                double tgt = 1.0;
                if (escAmt_ > 0.0) {
                    const double cw = std::max(capW[bi], 1e-4), Rc1 = 1.0 + 1.0 / std::max(Gs, 1e-9);
                    const double fc = cw / (2 * kPi * Cn_ * Rc1);
                    const double r = Gs / std::sqrt(1.0 + (16.0 / fc) * (16.0 / fc));
                    const double lsafe = std::min(1.0, lim / std::max(r, 1e-9));
                    const double h = escAmt_ * smoothstep01((20.0 * std::log10(1.0 + Gs) - 8.0) / 10.0);
                    tgt = 1.0 - h * (1.0 - lsafe);
                }
                pendLam_ = tgt;
            }
            lam_ += (pendLam_ < lam_ ? aLdn_ : aLup_) * (pendLam_ - lam_);   // 8 ms toward less escape, 120 ms back
            const int asym = voicing_.asym;
            const bool mirror = voicing_.color == Voicing::colorA;   // always warm, so moving the knob never restarts it
            for (int c = 0; c < 2; ++c) {
                Ch& s = ch_[c];
                double x = io[c][i];
                // ---- Color: tone curve + harmonic generator. beta.1 ran a different fitted curve and different
                //      residual constants on channel 1 ("L/R component tolerance"); beta.2 runs one centered voicing.
                //      Both tone curves always run, so changing the voicing never starts a filter cold.
                const double t = s.eq[3].run(s.eq[2].run(s.eq[1].run(s.eq[0].run(x)))) * eqG0_[c];
                const double tc = s.eqC[3].run(s.eqC[2].run(s.eqC[1].run(s.eqC[0].run(x)))) * eqG0C_;
                x += toneAmt_ * (((asym & Voicing::asymToneAudio) ? t : tc) - x);
                const int cRes = (asym & Voicing::asymResidual) ? c : 0, cSilk = (asym & Voicing::asymSilk) ? c : 0;
                double hc = 0.0;
                if (mirror) {
                    // candidate A: y = x + u e + v o, e / o the even / odd parts of the residual, r(x) = e + o and
                    // r(-x) = e - o. The residuals' filters are linear (their states for -x are the negated states) and
                    // their envelopes even, so e and o come from the memoryless terms of one pass, weighted before the
                    // shared linear post-filters (u = v = 1 is exactly the beta.1 residual)
                    if (kappa_ > 0.0) hc = kappa_ * colorResidualEO(s, x, cRes, uA_, vA_);
                    if (silk_ > 0.0) hc += silk_ * silkResidualEO(s, x, cSilk, uA_, vA_);
                } else {
                    if (kappa_ > 0.0) hc = kappa_ * colorResidual(s, x, cRes);
                    if (silk_ > 0.0) hc += silk_ * silkResidual(s, x, cSilk);
                }
                if (voicing_.color == Voicing::colorB) hc += splitResidualB(s, x);
                if (cC_ > 0.0) hc += splitResidual(s, x);
                x += hc;
                // ---- optical audio path
                const double ax = std::fabs(x);
                s.ef += (ax > s.ef ? aEA_ : aER_) * (ax - s.ef);
                const double a = std::min(ax, s.ef);
                double d1 = 0, d2 = 0, d3 = 0;
                if (a > 0.25 * std::min(T1, T2) && pr_ > 0.0) {
                    d1 = (x >= 0 ? 1.0 : -1.0) * Tsh(a, T1, P1, Q1D);
                    d2 = Tsh(a, T2, P2, Q2D);
                    d3 = Tsh(a, T1, P1, Q3D);
                }
                s.em2 += aE_ * (d2 - s.em2); s.em3 += aE_ * (d3 - s.em3);
                const double tol = (c == 0 || ! (asym & Voicing::asymCellMod) ? 1.0 : LA_TOL_MU);
                const double dG = tol * (mu1_ * d1 + mu2_ * (d2 - s.em2) + mu3_ * (d3 - s.em3));
                const double modg = (1.0 + Gc) / std::max(1.0 + Gc + dG, 1.0);   // conductance stays >= 0: never louder than fully open
                const double vin = s.hf0.run(s.bell2.run(s.bell.run(x)));
                const double Rc1 = 1.0 + 1.0 / std::max(Gc, 1e-9);
                const double k = 1.0 - std::exp(-dt_ / (Cn_ / capW[bi] * Rc1));
                s.vc += k * (vin - s.vc);                                          // the capacitor's own state is unchanged
                const double v = modg * (vin + lam_ * Gc * s.vc) / (Gc + 1.0);     // only its contribution is bounded
                // ---- output stage (curvature fades in with Color over 0..25 %; identical to v1 from 25 % up)
                const double uo = M_ * v;
                double yo = uo;
                if (fixed_ > 0.0) {
                    const double ul = 1.6 * std::tanh(uo / 1.6);
                    const double u2 = ul * ul;
                    const double curv = C2 * u2 + C3 * u2 * ul + C4 * u2 * u2 + C5 * u2 * u2 * ul + C7 * u2 * u2 * u2 * ul;
                    yo = uo + fixed_ * curv;
                }
                s.dco.run(yo);
                io[c][i] = (float)((yo - s.dco.y) / M_);
            }
        }
    }
    double escapeFactor() const noexcept { return lam_; }
private:
    struct Ch {
        Biquad bell, bell2, hf0, eq[4], eqC[4];
        OnePole phi, ex, ep, dcd, dco, post;
        Biquad sLo, sMid;
        OnePole sEnv, sDc, sTop;
        double vc = 0, em2 = 0, em3 = 0, ef = 0;
        double cl = 0, cu = 0, cdc = 0;          // variant C: split low-passes, DC blocker
        double bl = 0, ba = 0, bdc = 0;          // candidate B: low (100 Hz) and upper (4.8 kHz) low-passes, 5 Hz DC memory
    };
    // the residual's 188 Hz low-pass: channel 1 had a tolerance in beta.1 (only while asymResidual is set)
    void setPhi() noexcept {
        using namespace consts;
        for (int c = 0; c < 2; ++c) {
            const double f = LN_FC * (c == 1 && (voicing_.asym & Voicing::asymResidual) ? LN_TOL_FC : 1.0);
            ch_[c].phi.lp(fs_, f);
        }
    }
    // Candidate B (Data Pack section 5.2): R(t, e, o) = z^2 / (1 + z^2) (e E - o O z) / d, z = d t, d = 1.35,
    // on the body band (100 Hz..4.8 kHz), the low band (even .16, odd b) and the high band (.10, .10); only the
    // residual is high-passed at 5 Hz. E, O enter as M (eB_, oB_), with M applied after the high-pass.
    static inline double ratR(double t, double e, double o) noexcept {
        constexpr double d = 1.35;
        const double z = d * std::clamp(t, -64.0, 64.0), z2 = z * z;
        return z2 / (1.0 + z2) * (e - o * z) / d;
    }
    inline double splitResidualB(Ch& s, double x) noexcept {
        s.bl += aC100_ * (x - s.bl); s.ba += aC4800_ * (x - s.ba);
        const double l = s.bl, v = s.ba - s.bl, h = x - s.ba;
        const double w = ratR(v, eB_, oB_) + ratR(l, 0.16 * eB_, voicing_.lowOdd * oB_) + ratR(h, 0.10 * eB_, 0.10 * oB_);
        s.bdc += aC5_ * (w - s.bdc);
        return mB_ * (w - s.bdc);
    }
    // Silk (v1): a biased triode-like curve, run separately in three bands; only its harmonics are added.
    static inline double silkCurve(double xd, double b) noexcept {
        const double tb = std::tanh(b), d1 = 1.0 - tb * tb, u = consts::SILK_DRIVE * xd;
        return (std::tanh(u + b) - tb) / (consts::SILK_DRIVE * d1) - xd;
    }
    inline double silkResidual(Ch& s, double x, int c) noexcept {
        using namespace consts;
        const double lo = s.sLo.run(x), rest = x - lo, mid = s.sMid.run(rest), hi = rest - mid;
        const double env = s.sEnv.run(std::fabs(x));
        const double b = SILK_BIAS * (c == 0 ? 1.0 : SILK_TOL) * (1.0 + SILK_BREATHE * std::min(env * SILK_DRIVE, 1.0));
        const double r = silkCurve(lo, b) + silkCurve(mid, b) + silkCurve(SILK_HI * hi, b);
        s.sDc.run(r);
        return s.sTop.run(r - s.sDc.y);
    }
    // candidate A forms of the two residuals: the even and odd parts of the memoryless terms, weighted u and v
    inline double silkResidualEO(Ch& s, double x, int c, double u, double v) noexcept {
        using namespace consts;
        const double lo = s.sLo.run(x), rest = x - lo, mid = s.sMid.run(rest), hi = rest - mid;
        const double env = s.sEnv.run(std::fabs(x));
        const double b = SILK_BIAS * (c == 0 ? 1.0 : SILK_TOL) * (1.0 + SILK_BREATHE * std::min(env * SILK_DRIVE, 1.0));
        const double rp = silkCurve(lo, b) + silkCurve(mid, b) + silkCurve(SILK_HI * hi, b);
        const double rm = silkCurve(-lo, b) + silkCurve(-mid, b) + silkCurve(-SILK_HI * hi, b);
        const double r = u * 0.5 * (rp + rm) + v * 0.5 * (rp - rm);
        s.sDc.run(r);
        return s.sTop.run(r - s.sDc.y);
    }
    inline double colorResidualEO(Ch& s, double x, int c, double u, double v) noexcept {
        using namespace consts;
        const double phi = s.phi.run(x);
        double ex = std::sqrt(2.0 * s.ex.run(x * x)) + 1e-6;
        double ep = std::sqrt(2.0 * s.ep.run(phi * phi)) + 1e-6;
        ex = std::max({ ex, std::fabs(x) / 1.5, std::fabs(phi) / 1.5 });
        ep = std::max(ep, std::fabs(phi) / 1.5);
        const double tol2 = (c == 0 ? 1.0 : LN_TOL_K2), tol3 = (c == 0 ? 1.0 : LN_TOL_K3);
        const double xb = 1.2 * std::tanh(x / 1.2), pb = 1.2 * std::tanh(phi / 1.2);
        // under x -> -x: phi, xb, pb change sign; ex, ep do not
        const double odd = tol3 * LN_K3A * x * (phi * phi - 0.5 * ep * ep) / (ex * ex)
                         - tol3 * LN_K3B * 0.3175 * x * ep / ex
                         + tol3 * LN_K3C * xb * (pb * pb - 0.5 * std::min(ep * ep, 1.44))
                         + LN_C3 * xb * xb * xb + LN_C5 * xb * xb * xb * xb * xb;
        const double even = tol3 * LN_K3B * x * phi * std::fabs(phi) / (ex * ep)
                          + tol2 * LN_K2A * x * phi / ex + tol2 * LN_K2B * x * phi / ep + tol2 * LN_K2C * xb * pb
                          + LN_C2 * xb * xb;
        double d = u * even + v * odd;
        s.dcd.run(d);
        d -= s.dcd.y;
        return s.post.run(d);
    }
    // Lindell-style residual (v1, fitted at kappa = 1)
    inline double colorResidual(Ch& s, double x, int c) noexcept {
        using namespace consts;
        const double phi = s.phi.run(x);
        double ex = std::sqrt(2.0 * s.ex.run(x * x)) + 1e-6;
        double ep = std::sqrt(2.0 * s.ep.run(phi * phi)) + 1e-6;
        ex = std::max({ ex, std::fabs(x) / 1.5, std::fabs(phi) / 1.5 });
        ep = std::max(ep, std::fabs(phi) / 1.5);
        const double tol2 = (c == 0 ? 1.0 : LN_TOL_K2), tol3 = (c == 0 ? 1.0 : LN_TOL_K3);
        const double xb = 1.2 * std::tanh(x / 1.2), pb = 1.2 * std::tanh(phi / 1.2);
        double d = tol3 * LN_K3A * x * (phi * phi - 0.5 * ep * ep) / (ex * ex)
                 + tol3 * LN_K3B * x * (phi * std::fabs(phi) / (ex * ep) - 0.3175 * ep / ex)
                 + tol2 * LN_K2A * x * phi / ex
                 + tol2 * LN_K2B * x * phi / ep
                 + tol2 * LN_K2C * xb * pb + tol3 * LN_K3C * xb * (pb * pb - 0.5 * std::min(ep * ep, 1.44))
                 + LN_C2 * xb * xb + LN_C3 * xb * xb * xb + LN_C5 * xb * xb * xb * xb * xb;
        s.dcd.run(d);
        d -= s.dcd.y;
        return s.post.run(d);
    }
    // Variant C (Data Pack §4.2-4.3): R(x,c) = z^2 (A - B z) / (d (1 + z^2)), z = d x; F' >= 0.55 for c in [0,1].
    inline double curveR(double x) const noexcept {
        const double z = dC_ * std::clamp(x, -64.0, 64.0), z2 = z * z;   // guarded range for pathological input
        return z2 * (aCoef_ - bCoef_ * z) * invdC_ / (1.0 + z2);
    }
    // complementary split from two one-poles (l + v + h = x exactly): the mid band takes the drive,
    // the foundation (< 100 Hz) and the air (> 4.8 kHz) only a little; the residual is DC-blocked
    inline double splitResidual(Ch& s, double x) noexcept {
        s.cl += aC100_ * (x - s.cl); s.cu += aC4800_ * (x - s.cu);
        const double l = s.cl, v = s.cu - s.cl, h = x - s.cu;
        const double r = curveR(v) + 0.18 * curveR(l) + 0.12 * curveR(h);
        s.cdc += aC5_ * (r - s.cdc);
        return r - s.cdc;
    }
    double fs_ = 192000, dt_ = 1 / 192000.0, aE_ = 0, aEA_ = 0, aER_ = 0, Cn_ = 0.05, M_ = 1;
    int os_ = 4;
    ColorVariant variant_ = ColorVariant::B;
    SubFixMode sub_;
    double pr_ = 50, color_ = 0.25, toneAmt_ = 0, kappa_ = 0, silk_ = 0, mu1_ = 0, mu2_ = 0, mu3_ = 0, bpr_ = 0, eqG0_[2] = { 1, 1 };
    double cC_ = 0, dC_ = 1, invdC_ = 1, aCoef_ = 0, bCoef_ = 0, aC100_ = 0, aC4800_ = 0, aC5_ = 0;
    double fixed_ = 1.0, hf0Db_ = 0.0, escAmt_ = 0.0, lam_ = 1.0, pendLam_ = 1.0, aLdn_ = 0, aLup_ = 0;
    double Gprev_ = 0, Gsprev_ = 0;
    double eqG0C_ = 1.0, uA_ = 1.0, vA_ = 1.0, mB_ = 0.0, eB_ = 0.2, oB_ = 1.0;
    int bellCtr_ = 0;
    Voicing voicing_ = Voicing::forRevision(2);
    Ch ch_[2];
};

// ------------------------------------------------------------------------------------------ tone audition (post, base rate)
// Data Pack section 4: a half-depth inverse of the C50 mean tone shape, after the wet path and before the mix.
// Low shelf +0.77776 dB at 512.9146 Hz (Q 0.567843), RBJ peak -0.268861 dB at 8442.421 Hz (Q 0.664113),
// normalized at 1 kHz at the actual rate. y = x + t (trim H x - x), t from Color, smoothed over 15 ms.
class ToneAudition {
public:
    void prepare(double fs) {
        fs_ = fs;
        for (auto& c : ch_) { c[0].lowshelf(fs, 512.9146, 0.567843, 0.777760); rbjPeak(c[1], fs, 8442.421, 0.664113, -0.268861); }
        // trim = -20 log10 |H(1 kHz)|
        const double w = 2 * kPi * 1000.0 / fs;
        auto mag = [w](const Biquad& b) {
            const double cr = std::cos(w), ci = -std::sin(w), c2r = std::cos(2 * w), c2i = -std::sin(2 * w);
            const double nr = b.b0 + b.b1 * cr + b.b2 * c2r, ni = b.b1 * ci + b.b2 * c2i;
            const double dr = 1 + b.a1 * cr + b.a2 * c2r, di = b.a1 * ci + b.a2 * c2i;
            return std::sqrt((nr * nr + ni * ni) / (dr * dr + di * di));
        };
        trim_ = 1.0 / (mag(ch_[0][0]) * mag(ch_[0][1]));
        aT_ = -std::expm1(-1.0 / (0.015 * fs));
        reset();
    }
    void reset() { for (auto& c : ch_) for (auto& b : c) b.reset(); t_ = target_; }
    static double depthFor(double color) {   // (Color, t) = (0,0) (10,.15) (25,.55) (50,1) (65,.85) (85,.35) (100,0)
        static constexpr double xs[7] = { 0, .10, .25, .50, .65, .85, 1.0 }, ys[7] = { 0, .15, .55, 1.0, .85, .35, 0 };
        return color2::lerpTable(xs, ys, 7, color);
    }
    void setTarget(double t) noexcept { target_ = t; }
    double trimDb() const noexcept { return 20.0 * std::log10(trim_); }
    void process(float* L, float* R, int n, bool active) noexcept {
        float* io[2] = { L, R };
        for (int i = 0; i < n; ++i) {
            t_ += aT_ * ((active ? target_ : 0.0) - t_);
            for (int c = 0; c < 2; ++c) {                  // the cascade always runs: its states stay warm
                const double x = io[c][i];
                const double y = trim_ * ch_[c][1].run(ch_[c][0].run(x));
                if (t_ > 1e-9) io[c][i] = (float)(x + t_ * (y - x));
            }
        }
    }
private:
    static void rbjPeak(Biquad& b, double fs, double f0, double q, double gdb) {
        const double A = std::pow(10.0, gdb / 40.0), w = 2 * kPi * f0 / fs, m = std::cos(w), al = std::sin(w) / (2 * q);
        b.set(1 + al * A, -2 * m, 1 - al * A, 1 + al / A, -2 * m, 1 - al / A);
    }
    double fs_ = 48000, trim_ = 1, aT_ = 0, t_ = 0, target_ = 0;
    Biquad ch_[2][2];
};

// ------------------------------------------------------------------------------------------ side lift (post, base rate)
class SideLift {          // gentle high-frequency emphasis of the Side signal; mono content is untouched
public:
    void prepare(double fs) { sh_.highshelf(fs, consts::SIDE_F, 0.7071, consts::SIDE_G); sh_.reset(); }
    void reset() { sh_.reset(); }
    void process(float* L, float* R, int n) noexcept {
        for (int i = 0; i < n; ++i) {
            const double m = 0.5 * (L[i] + R[i]), s = sh_.run(0.5 * (L[i] - R[i]));
            L[i] = (float)(m + s); R[i] = (float)(m - s);
        }
    }
private:
    Biquad sh_;
};

} // namespace anbu
