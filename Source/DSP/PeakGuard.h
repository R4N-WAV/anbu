// Anbu 2 - Limit mode's sample-peak guard (Engineering Data Pack §6.2). JUCE-free.
//
// A linked, look-ahead gain computer that holds every output sample at or below the ceiling C (sample peak,
// not true peak) without a hard clipper, and without the overshoot of a smoothed required gain:
//
//   r_i = max(0, dB(max_ch |y_ch[i]|) - C)                 required attenuation for sample i
//   u_i = max(r_i .. r_(i+N))                              forward maximum over the look-ahead window
//   v_i = max(u_i, exp(-1/(0.080 Fs)) v_(i-1))             80 ms release
//   b_i = mean(v_(i-N) .. v_i)                             box average over N+1 values
//   out[i+N] = y[i] lin(-max(b_i, r_i) * depth_i)
//
// Every u in the box average covers sample i, so b_i >= r_i exactly (the max() is a round-off guard).
// The delay is always N samples, in every mode, so the plugin's latency never changes. Depth (0..1) comes in
// with the audio and is applied at the delayed sample it belongs to. Control in double; no allocation after prepare.
#pragma once
#include <algorithm>
#include <cmath>
#include <vector>

namespace anbu {

class PeakGuard {
public:
    static int lookaheadFor(double fs) noexcept { return std::max(1, (int) std::lround(0.001 * fs)); }

    void prepare(double fs, double ceilingDb = -1.0) {
        n_ = lookaheadFor(fs);
        ceil_ = ceilingDb;
        decay_ = std::exp(-1.0 / (0.080 * fs));
        const size_t len = (size_t) n_ + 1;
        aL_.assign(len, 0.0f); aR_.assign(len, 0.0f); depth_.assign(len, 0.0f); r_.assign(len, 0.0);
        vring_.assign(len, 0.0);
        dqIdx_.assign((size_t) n_ + 2, 0); dqVal_.assign((size_t) n_ + 2, 0.0);
        reset();
    }
    void reset() {
        std::fill(aL_.begin(), aL_.end(), 0.0f); std::fill(aR_.begin(), aR_.end(), 0.0f);
        std::fill(depth_.begin(), depth_.end(), 0.0f); std::fill(r_.begin(), r_.end(), 0.0);
        std::fill(vring_.begin(), vring_.end(), 0.0);
        dqHead_ = dqTail_ = 0; count_ = 0; t_ = 0; v_ = 0.0; sum_ = 0.0; primed_ = false; sinceRebuild_ = 0;
        lastAtt_ = 0.0;
    }
    int latency() const noexcept { return n_; }

    // in place: L/R in, delayed and limited L/R out. depth: 0 = no limiting (pure delay), 1 = full guard.
    void process(float* L, float* R, const float* depth, int n) noexcept {
        const size_t len = (size_t) n_ + 1;
        for (int k = 0; k < n; ++k) {
            const long long i = t_++;
            const size_t w = (size_t) (i % (long long) len);              // slot for sample i
            const size_t ro = (size_t) ((i + 1) % (long long) len);       // slot holding sample i - N (len = N + 1)
            const float oL = aL_[ro], oR = aR_[ro], od = depth_[ro];
            const double oR_req = r_[ro];
            const double p = std::max(std::fabs((double) L[k]), std::fabs((double) R[k]));
            const double req = p > 0.0 ? std::max(0.0, 20.0 * std::log10(p) - ceil_) : 0.0;
            aL_[w] = L[k]; aR_[w] = R[k]; depth_[w] = depth[k]; r_[w] = req;
            // decreasing deque of (index, r) over the window [i - N, i]
            while (dqTail_ > dqHead_ && dqVal_[(size_t) ((dqTail_ - 1) % (long long) dqVal_.size())] <= req) --dqTail_;
            dqIdx_[(size_t) (dqTail_ % (long long) dqIdx_.size())] = i; dqVal_[(size_t) (dqTail_ % (long long) dqVal_.size())] = req; ++dqTail_;
            while (dqIdx_[(size_t) (dqHead_ % (long long) dqIdx_.size())] < i - n_) ++dqHead_;
            if (i < n_) { L[k] = 0.0f; R[k] = 0.0f; continue; }        // the delay starts filled with silence
            // u for sample j = i - N is the max over [j, j + N] = the current window
            const double u = dqVal_[(size_t) (dqHead_ % (long long) dqVal_.size())];
            v_ = std::max(u, decay_ * v_);
            const size_t vw = (size_t) ((i - n_) % (long long) len);
            if (! primed_) { std::fill(vring_.begin(), vring_.end(), v_); sum_ = v_ * (double) len; primed_ = true; }
            else { sum_ += v_ - vring_[vw]; vring_[vw] = v_; }
            if (++sinceRebuild_ >= 65536) {                            // bounded re-sum: keeps the running mean exact
                double s = 0.0; for (double q : vring_) s += q; sum_ = s; sinceRebuild_ = 0;
            }
            const double b = std::max(sum_ / (double) len, oR_req);
            const double att = b * (double) od;
            lastAtt_ = att;
            if (att > 0.0) {
                const double g = std::pow(10.0, -att / 20.0);
                L[k] = (float) (oL * g); R[k] = (float) (oR * g);
            } else { L[k] = oL; R[k] = oR; }
        }
    }
    double lastAttenuationDb() const noexcept { return lastAtt_; }

private:
    int n_ = 48;
    double ceil_ = -1.0, decay_ = 0.0, v_ = 0.0, sum_ = 0.0, lastAtt_ = 0.0;
    std::vector<float> aL_, aR_, depth_;
    std::vector<double> r_, vring_;
    std::vector<long long> dqIdx_;
    std::vector<double> dqVal_;
    long long dqHead_ = 0, dqTail_ = 0, t_ = 0;
    int count_ = 0, sinceRebuild_ = 0;
    bool primed_ = false;
};

} // namespace anbu
