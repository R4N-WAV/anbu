// beta.2 unit checks (harness only). 1: isolated check of the Color candidate B residual (AnbuCore AudioPath::splitResidualB) against the Data Pack
// section 5.3 reference: 999 Hz cosine at 192 kHz, 2 s, the last second analysed, x + residual only (no tone, cell or
// output stage). Prints THD20 % at -18 / -6 dBFS for the seven table positions. Harness only (opens AudioPath's
// private parts). 2: the section 6.2 two-state smoother against the Pack's closed-form 6 dB step table.
// Build: g++ -O2 -std=c++17 -I Source Tests/Beta2Unit.cpp -o Beta2Unit
// standard headers first: MSVC's library refuses a macro named like a keyword once its own headers start
#include <algorithm>
#include <cmath>
#include <complex>
#include <cstdio>
#include <vector>
#define private public
#include "DSP/AnbuCore.h"
#undef private

static std::complex<double> bin (const std::vector<double>& y, double f, double fs)
{
    std::complex<double> acc = 0; const size_t n = y.size();
    for (size_t i = 0; i < n; ++i) acc += y[i] * std::polar (1.0, -2 * anbu::kPi * f * (double) i / fs);
    return acc * 2.0 / (double) n;
}

int main()
{
    const double fs = 192000;
    const double cs[6] = { 10, 25, 50, 65, 85, 100 }, ref6[6] = { .06930, .18206, .42427, .83608, 1.97807, 3.66465 };
    int bad = 0;
    for (int ci = 0; ci < 6; ++ci)
        for (double L : { -18.0, -6.0 })
        {
            anbu::AudioPath ap; ap.prepare (fs, 1);
            anbu::Voicing v; v.color = anbu::Voicing::colorB; ap.setVoicing (v);
            anbu::Settings s; s.peakReduction = 0; ap.setSettings (s, cs[ci] / 100.0);
            auto& ch = ap.ch_[0];
            std::vector<double> y; y.reserve ((size_t) fs);
            const double a = std::pow (10.0, L / 20.0);
            for (int i = 0; i < 2 * (int) fs; ++i)
            {
                const double x = a * std::cos (2 * anbu::kPi * 999.0 * i / fs);
                const double o = x + ap.splitResidualB (ch, x);
                if (i >= (int) fs) y.push_back (o);
            }
            const auto h1 = bin (y, 999, fs);
            double p = 0;
            for (int m = 2; m <= 20; ++m) p += std::norm (bin (y, 999.0 * m, fs) / h1);
            const double thd = 100 * std::sqrt (p);
            const bool check = L == -6.0;
            const bool ok = ! check || std::abs (thd - ref6[ci]) < 2e-4 * ref6[ci] + 1e-5;
            if (! ok) ++bad;
            std::printf ("C%3.0f %4.0f dBFS  THD20 %.5f %%%s\n", cs[ci], L, thd, check ? (ok ? "   (Pack: match)" : "   MISMATCH") : "");
        }
    // 2. two-state smoother: D = 6 dB from zero for the hold, then 0; recovery t50 / t90 (first sample with
    //    r <= (1 - q) r_end) and r at 250 ms, 1 s, 5 s after release (Data Pack section 6.2 table, 48 kHz)
    const double holds[4] = { 0.05, 0.25, 1.0, 8.0 };
    const double t50[4] = { 52.00, 52.00, 70.25, 89.67 }, t90[4] = { 172.71, 261.54, 1177.13, 1503.42 };
    const double r250[4] = { .2442, .6251, 1.3673, 1.7096 }, r1[4] = { .0460, .2634, .6882, .8845 };
    for (double F : { 48000.0, 44100.0, 192000.0 })
        for (int h = 0; h < 4; ++h)
        {
            anbu::TwoStateSmoother sm; sm.prepare (F);
            const long n = std::lround (holds[h] * F);
            double rEnd = 0;
            for (long i = 0; i < n; ++i) rEnd = sm.run (6.0);
            double c50 = -1, c90 = -1, a250 = 0, a1 = 0;
            for (long i = 1; i <= (long) (10 * F); ++i)
            {
                const double r = sm.run (0.0);
                if (c50 < 0 && r <= 0.5 * rEnd) c50 = 1000.0 * (double) i / F;
                if (c90 < 0 && r <= 0.1 * rEnd) c90 = 1000.0 * (double) i / F;
                if (i == std::lround (0.25 * F)) a250 = r;
                if (i == std::lround (1.0 * F)) a1 = r;
            }
            // the Pack's table counts release samples from the first zero-demand update; one control tick of tolerance
            const double tick = 1000.0 / F + 1e-6;
            const bool ok = std::abs (c50 - t50[h]) <= tick + 0.03 && std::abs (c90 - t90[h]) <= tick + 0.03
                         && std::abs (a250 - r250[h]) < 2e-3 && std::abs (a1 - r1[h]) < 2e-3;
            if (! ok) ++bad;
            std::printf ("two-state %6.0f Hz hold %5.0f ms: t50 %8.2f t90 %8.2f ms, r(250 ms) %.4f r(1 s) %.4f  %s\n",
                         F, holds[h] * 1000, c50, c90, a250, a1, ok ? "ok" : "MISMATCH");
        }
    std::printf ("%s\n", bad ? "FAIL" : "PASS");
    return bad ? 1 : 0;
}
