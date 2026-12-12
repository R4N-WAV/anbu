// Anbu 2 - Auto Gain: paired loudness match of the processed mix against the dry input. JUCE-free.
// (Engineering Data Pack §5.2-5.3. A design of its own, not a certified loudness meter.)
//
// Taps: r = delayed dry input before Input gain, m = mix before Auto Gain and before the manual Output trim.
// Both go through the same BS.1770 K-weighting (shelf + RLB high-pass), channel powers summed with unit weights.
//
//  1. 10 ms bins of K-weighted energy (double), closed on a fractional stream clock. Every 100 ms the last 40 bins
//     form a 400 ms window pair that enters the history (up to 60 s).
//  2. Windows count only if they lie wholly inside the current settings epoch and after its settling stretch.
//     Each tap is gated on its own (absolute -70 LUFS, relative -10 LU), over the same span of windows, as an
//     integrated loudness measurement does. A* = L(dry) - L(mix), clamped to +-36 dB (the range 1.0 allowed).
//  3. With less than 400 ms of fresh windows, a bootstrap from the paired active 10 ms bins since the change
//     (at least 50 ms of them); blended into the integrated value over 400-800 ms of fresh data.
//  4. The applied gain follows the target in dB: 350 ms up / 120 ms down, at most 12 dB/s up (80 ms and 36 dB/s
//     during the first 400 ms), linear per-sample ramp between the 10 ms control points. Silence holds; after 2 s
//     the history is forgotten and the gain relaxes to 0 dB over 300 ms.
//  5. Epochs: a new one starts when PR moves >= 10, Input >= 3 dB, Color >= 20, Mix >= 15 or the mode changes
//     (measured against the settings at the epoch start, so slow ramps count too); changes within 100 ms coalesce.
//  6. Stale gain: after a PR decrease, an Input increase or a Mix reduction, positive makeup is capped by what the
//     cell actually released (J, from the cell's smoothed attenuation) and by the 5 ms peak ratio dry/mix + 0.5 dB,
//     until the measurement has 400 ms of fresh data; then the cap opens into the new target over 150 ms.
#pragma once
#include <algorithm>
#include <cmath>
#include <array>

namespace anbu {

class AutoGain {
public:
    struct Settings { double pr = 0, inputDb = 0, color = 0, mix = 1, mode = 0; };

    void prepare(double fs, int channels) {
        fs_ = fs; chans_ = std::clamp(channels, 1, 2);
        binLen_ = 0.010 * fs;
        peakBlk_ = std::max(1, (int) std::lround(0.001 * fs));
        setShelf(fs); setHp(fs);
        const double ctl = 0.010;                                // control period (one bin)
        aUp_ = -std::expm1(-ctl / 0.350); aDn_ = -std::expm1(-ctl / 0.120); aUpStart_ = -std::expm1(-ctl / 0.080);
        aRelax_ = -std::expm1(-ctl / 0.300);
        reset();
    }
    void reset() {
        for (auto& z : kf_) z = {};
        binD_ = binM_ = 0.0; binN_ = 0; clock_ = 0.0; nextEdge_ = binLen_; binCount_ = 0;
        for (auto& b : bins_) b = {};
        histCount_ = 0; histHead_ = 0;
        epochBin_ = 0; epochSet_ = false; lastEpochBin_ = -1000000;
        target_ = 0.0; applied_ = 0.0; prevApplied_ = 0.0; rampPos_ = 0; startupBins_ = 0;
        lastActiveBin_ = -1000000; valid_ = false; clampBins_ = 0;
        trans_ = false; capOpen_ = 1.0; A0_ = J0_ = I0_ = 0.0;
        for (auto& p : pr_) p = 0.0f; for (auto& p : pm_) p = 0.0f; pkPos_ = 0; pkN_ = 0; curPr_ = curPm_ = 0.0f;
    }

    // per sub-block, from the processor (smoothed values, in their own units; color and mix 0..1)
    void noteSettings(const Settings& s) noexcept {
        if (! epochSet_) { ep_ = s; epochSet_ = true; prMax_ = s.pr; inMin_ = s.inputDb; mixMax_ = s.mix; return; }
        // the stale-gain cap arms on any real move that can expose old positive makeup (PR down, Input up, Mix down),
        // measured from the extremes since the last epoch, so a fall right after a slow rise is caught at once
        const bool exposes = s.pr <= prMax_ - 2.0 || s.inputDb >= inMin_ + 1.0 || s.mix <= mixMax_ - 0.05;
        if (exposes) {
            if (! trans_) { A0_ = applied_; J0_ = Jnow_; I0_ = inMin_; }
            trans_ = true; capOpen_ = 0.0; transBin_ = binCount_;
            prMax_ = s.pr; inMin_ = s.inputDb; mixMax_ = s.mix;
        }
        prMax_ = std::max(prMax_, s.pr); inMin_ = std::min(inMin_, s.inputDb); mixMax_ = std::max(mixMax_, s.mix);
        const bool change = std::abs(s.pr - ep_.pr) >= 10.0 || std::abs(s.inputDb - ep_.inputDb) >= 3.0
                         || std::abs(s.color - ep_.color) >= 0.20 || std::abs(s.mix - ep_.mix) >= 0.15 || s.mode != ep_.mode;
        if (! change) return;
        newEpoch();
        ep_ = s; prMax_ = s.pr; inMin_ = s.inputDb; mixMax_ = s.mix;
    }
    void forceEpoch() noexcept { newEpoch(); }          // preset load etc.

    // per sample. dry/mix: stereo (mono: pass the same channel twice, channels = 1 in prepare).
    // cellDb: the cell's actual smoothed attenuation (dB, >= 0), aligned with the mix; w: Mix 0..1; inputDb: Input gain.
    inline void push(double dL, double dR, double mL, double mR, double cellDb, double w, double inputDb) noexcept {
        const double a = kw(0, dL), c = kw(2, mL);
        double ed = a * a, em = c * c;
        if (chans_ > 1) { const double b = kw(1, dR), d = kw(3, mR); ed += b * b; em += d * d; }
        binD_ += ed; binM_ += em; ++binN_;
        // J: the loss the cell causes in the mix at this Mix setting (for the stale-gain cap)
        Jnow_ = -20.0 * std::log10(std::max(1.0 - w + w * std::pow(10.0, -cellDb / 20.0), 1e-12));
        w_ = w; inNow_ = inputDb;
        // 5 ms rolling peaks (five 1 ms blocks)
        curPr_ = std::max(curPr_, (float) std::max(std::fabs(dL), std::fabs(dR)));
        curPm_ = std::max(curPm_, (float) std::max(std::fabs(mL), std::fabs(mR)));
        if (++pkN_ >= peakBlk_) { pr_[(size_t) pkPos_] = curPr_; pm_[(size_t) pkPos_] = curPm_; pkPos_ = (pkPos_ + 1) % 5; curPr_ = curPm_ = 0.0f; pkN_ = 0; }
        clock_ += 1.0;
        if (++rampPos_ > rampLen_) rampPos_ = rampLen_;
        if (clock_ >= nextEdge_) { closeBin(); nextEdge_ += binLen_; }
    }

    // gain (linear) to apply to the current sample's mix, before the manual Output trim
    inline double gain() const noexcept { return std::pow(10.0, gainDb() / 20.0); }
    inline double gainDb() const noexcept {
        const double f = rampLen_ > 0 ? (double) rampPos_ / (double) rampLen_ : 1.0;
        double g = prevApplied_ + f * (applied_ - prevApplied_);
        if (g > 0.0) g = std::min(g, positiveCap());
        const double mixCap = 36.0 * smooth01(w_ / 0.10);       // no jump at the Mix 0 endpoint
        return std::clamp(g, -mixCap, mixCap);
    }
    double targetDb() const noexcept { return target_; }
    bool valid() const noexcept { return valid_; }
    bool inTransition() const noexcept { return trans_; }
    double secondsAtClamp() const noexcept { return clampBins_ * 0.010; }

private:
    static double smooth01(double u) noexcept { u = std::clamp(u, 0.0, 1.0); return u * u * (3 - 2 * u); }
    static double lufs(double e) noexcept { return -0.691 + 10.0 * std::log10(std::max(e, 1e-15)); }
    static constexpr double kAbsE = 1.1724653045822964e-07;      // -70 LUFS as mean energy
    static constexpr double kFloorE = 1.1724653045822964e-09;    // -90 LUFS

    double positiveCap() const noexcept {
        if (! trans_ && capOpen_ >= 1.0) return 1e9;
        double cap = 1e9;
        if (trans_ || capOpen_ < 1.0) {
            const double released = std::max(0.0, J0_ - Jnow_);
            double c = std::max(0.0, A0_ - released - w_ * std::max(0.0, inNow_ - I0_));
            // 5 ms peak containment: positive makeup may not lift the mix above the dry peak + 0.5 dB
            float pr = curPr_, pm = curPm_;
            for (int k = 0; k < 5; ++k) { pr = std::max(pr, pr_[(size_t) k]); pm = std::max(pm, pm_[(size_t) k]); }
            if (pr > 1e-6f && pm > 1e-9f) c = std::min(c, std::max(0.0, 20.0 * std::log10((double) pr / (double) pm) + 0.5));
            // after the transition, the cap opens into the measured target over 150 ms
            cap = c + capOpen_ * std::max(0.0, std::max(applied_, target_) - c);
        }
        return cap;
    }
    void newEpoch() noexcept {
        startupBins_ = 0;                        // rises after a change may use the start-up speed (80 ms, 36 dB/s);
                                                 // falls are guarded by the stale-gain cap
        if (binCount_ - lastEpochBin_ < 10) { epochBin_ = binCount_ + 1; return; }   // coalesce within 100 ms
        epochBin_ = binCount_ + 1; lastEpochBin_ = binCount_;
    }
    void closeBin() noexcept {
        const double n = std::max(1, binN_);
        Bin& b = bins_[(size_t) (binCount_ % kBins)];
        b.ed = binD_ / n; b.em = binM_ / n; b.idx = binCount_;
        binD_ = binM_ = 0.0; binN_ = 0;
        const bool active = b.ed > kAbsE;
        if (active) lastActiveBin_ = binCount_;
        ++binCount_;
        // every 100 ms: a 400 ms window pair into the history
        if (binCount_ % 10 == 0 && binCount_ >= 40) {
            double d = 0, m = 0;
            for (long long k = binCount_ - 40; k < binCount_; ++k) { const Bin& q = bins_[(size_t) (k % kBins)]; d += q.ed; m += q.em; }
            Win& wn = hist_[(size_t) histHead_];
            wn.ed = d / 40.0; wn.em = m / 40.0; wn.firstBin = binCount_ - 40;
            histHead_ = (histHead_ + 1) % kHist; histCount_ = std::min(histCount_ + 1, kHist);
        }
        control();
    }
    void control() noexcept {
        const long long nowBin = binCount_;
        // long silence: forget, relax to 0 dB
        if (nowBin - lastActiveBin_ > 200) {
            epochBin_ = nowBin; target_ += aRelax_ * (0.0 - target_);
            valid_ = false; trans_ = false; capOpen_ = 1.0; startupBins_ = 0;
            stepApplied(target_, true);
            return;
        }
        // fresh paired windows inside the epoch, after its settling stretch
        const long long since = nowBin - epochBin_;
        const long long skip = std::min<long long>(150, (long long) (0.3 * (double) std::max<long long>(since - 40, 0)));
        const long long firstOk = epochBin_ + skip;
        // each tap gated on its own (absolute -70 LUFS, then relative -10 LU), over the same span of windows: this is
        // what an integrated loudness measurement of each signal does. (Gating both on the dry signal, the first
        // design, read 0.5-0.9 LU low against independent integrated meters on compressed vocals: the compressor
        // lifts the soft phrases that the dry gate drops.)
        double Along = 0; int nAcc = 0; bool haveLong = false;
        {
            double sD = 0, sM = 0; int nD = 0, nM = 0, span = 0;
            for (int k = 0; k < histCount_; ++k) {
                const Win& q = hist_[(size_t) ((histHead_ - 1 - k + kHist) % kHist)];
                if (q.firstBin < firstOk) break;
                ++span;
                if (q.ed > kAbsE) { sD += q.ed; ++nD; }
                if (q.em > kAbsE) { sM += q.em; ++nM; }
            }
            if (nD > 0 && nM > 0) {
                const double gD = std::max(kAbsE, 0.1 * sD / nD), gM = std::max(kAbsE, 0.1 * sM / nM);
                double er = 0, em = 0; int aD = 0, aM = 0;
                for (int k = 0; k < span; ++k) {
                    const Win& q = hist_[(size_t) ((histHead_ - 1 - k + kHist) % kHist)];
                    if (q.ed > gD) { er += q.ed; ++aD; }
                    if (q.em > gM) { em += q.em; ++aM; }
                }
                nAcc = aD;
                if (aD > 0 && aM > 0 && em / aM > kFloorE) { Along = 10.0 * std::log10((er / aD) / (em / aM)); haveLong = true; }
            }
        }
        // bootstrap: paired active bins since the change (at least 5 = 50 ms), most recent 400 ms
        double Afast = 0; bool haveFast = false;
        {
            double er = 0, em = 0; int na = 0;
            for (long long k = nowBin - 1; k >= std::max<long long>(epochBin_, nowBin - 40) && k >= 0; --k) {
                const Bin& q = bins_[(size_t) (k % kBins)];
                if (q.idx != k) break;
                if (q.ed > kAbsE) { er += q.ed; em += q.em; ++na; }
            }
            if (na >= 5 && em / na > kFloorE) { Afast = 10.0 * std::log10(er / em); haveFast = true; }
        }
        const double fresh = nAcc * 0.1;                     // seconds of accepted fresh windows
        double A = target_; bool have = false;
        if (haveLong && haveFast) { const double a = std::clamp((fresh - 0.4) / 0.4, 0.0, 1.0); A = (1 - a) * Afast + a * Along; have = true; }
        else if (haveLong) { A = Along; have = true; }
        else if (haveFast) { A = Afast; have = true; }
        if (have) {
            if (A > 36.0 || A < -36.0) ++clampBins_;
            A = std::clamp(A, -36.0, 36.0);
            if (std::abs(A - target_) >= 0.10 || ! valid_) target_ = A;
            valid_ = true;
        }
        // the stale-gain transition ends once the measurement has 400 ms of fresh windows
        if (trans_ && fresh >= 0.4 && binCount_ - transBin_ >= 80) trans_ = false;   // and at least 800 ms after arming
        if (! trans_ && capOpen_ < 1.0) capOpen_ = std::min(1.0, capOpen_ + 0.010 / 0.150);
        stepApplied(target_, false);
    }
    void stepApplied(double tgt, bool relax) noexcept {
        prevApplied_ = gainDbUncapped();
        const bool startup = startupBins_ < 80;          // first 800 ms after a reset or a settings change
        double next = applied_;
        if (relax) next = tgt;
        else if (tgt > applied_) {
            next = applied_ + (startup ? aUpStart_ : aUp_) * (tgt - applied_);
            next = std::min(next, applied_ + (startup ? 0.36 : 0.12));     // 36 / 12 dB per second
        } else next = applied_ + aDn_ * (tgt - applied_);
        if (valid_) ++startupBins_;
        applied_ = next;
        rampLen_ = std::max(1, (int) std::lround(binLen_)); rampPos_ = 0;
    }
    double gainDbUncapped() const noexcept {
        const double f = rampLen_ > 0 ? (double) rampPos_ / (double) rampLen_ : 1.0;
        return prevApplied_ + f * (applied_ - prevApplied_);
    }

    // K-weighting (BS.1770 stage 1 high shelf + stage 2 high-pass), derived for any sample rate (as in 1.0.0)
    struct BQ { double z1 = 0, z2 = 0; };
    double b_[2][3] {}, a_[2][3] {};
    BQ kf_[4 * 2];
    inline double kw(int ch, double x) noexcept {
        for (int s = 0; s < 2; ++s) {
            BQ& z = kf_[ch * 2 + s];
            const double y = b_[s][0] * x + z.z1;
            z.z1 = b_[s][1] * x - a_[s][1] * y + z.z2;
            z.z2 = b_[s][2] * x - a_[s][2] * y;
            x = y;
        }
        return x;
    }
    void setShelf(double fs) {
        const double G = 3.99984385397, Q = 0.7071752369554193, fc = 1681.9744509555319;
        const double A = std::pow(10.0, G / 40.0), w0 = 2.0 * 3.14159265358979323846 * fc / fs;
        const double al = std::sin(w0) / (2.0 * Q), c = std::cos(w0), sa = 2.0 * std::sqrt(A) * al;
        const double b0 = A * ((A + 1) + (A - 1) * c + sa), b1 = -2 * A * ((A - 1) + (A + 1) * c), b2 = A * ((A + 1) + (A - 1) * c - sa);
        const double a0 = (A + 1) - (A - 1) * c + sa, a1 = 2 * ((A - 1) - (A + 1) * c), a2 = (A + 1) - (A - 1) * c - sa;
        b_[0][0] = b0 / a0; b_[0][1] = b1 / a0; b_[0][2] = b2 / a0; a_[0][0] = 1; a_[0][1] = a1 / a0; a_[0][2] = a2 / a0;
    }
    void setHp(double fs) {
        const double Q = 0.5003270373253953, fc = 38.13547087613982;
        const double w0 = 2.0 * 3.14159265358979323846 * fc / fs, al = std::sin(w0) / (2.0 * Q), c = std::cos(w0);
        const double a0 = 1 + al;
        b_[1][0] = 1.0; b_[1][1] = -2.0; b_[1][2] = 1.0;   // unnormalised: the overall gain cancels in the ratio
        a_[1][0] = 1; a_[1][1] = -2 * c / a0; a_[1][2] = (1 - al) / a0;
    }

    struct Bin { double ed = 0, em = 0; long long idx = -1; };
    struct Win { double ed = 0, em = 0; long long firstBin = 0; };
    static constexpr int kBins = 64;                // ring of 10 ms bins (needs >= 40)
    static constexpr int kHist = 600;               // 60 s of 400 ms windows every 100 ms
    std::array<Bin, kBins> bins_ {};
    std::array<Win, kHist> hist_ {};
    int histCount_ = 0, histHead_ = 0;
    double fs_ = 48000.0, binLen_ = 480.0, clock_ = 0.0, nextEdge_ = 480.0, binD_ = 0, binM_ = 0;
    int binN_ = 0, chans_ = 2, peakBlk_ = 48;
    long long binCount_ = 0, epochBin_ = 0, lastEpochBin_ = 0, lastActiveBin_ = 0;
    Settings ep_ {}; bool epochSet_ = false; double prMax_ = 0, inMin_ = 0, mixMax_ = 1;
    double target_ = 0, applied_ = 0, prevApplied_ = 0, aUp_ = 0, aDn_ = 0, aUpStart_ = 0, aRelax_ = 0;
    int rampLen_ = 480, rampPos_ = 0, startupBins_ = 0;
    long long clampBins_ = 0;
    bool valid_ = false;
    // transition cap
    long long transBin_ = 0;
    bool trans_ = false; double capOpen_ = 1.0, A0_ = 0, J0_ = 0, I0_ = 0, Jnow_ = 0, w_ = 1, inNow_ = 0;
    std::array<float, 5> pr_ {}, pm_ {}; int pkPos_ = 0, pkN_ = 0; float curPr_ = 0, curPm_ = 0;
};

} // namespace anbu
