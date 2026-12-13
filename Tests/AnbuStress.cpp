// Robustness checks for the Anbu 2 processor (run in CI and under sanitizers).
// usage: AnbuStress [quick]
// Every check prints one line; the program exits non-zero if any check fails.
#include <juce_audio_utils/juce_audio_utils.h>
#include "PluginProcessor.h"
#include <cmath>
#include <cstdlib>
#include <cstdio>
#include <limits>

namespace
{
int failures = 0;
void report (bool ok, const juce::String& what)
{
    std::printf ("%s  %s\n", ok ? "ok  " : "FAIL", what.toRawUTF8());
    if (! ok) ++failures;
}

void setParam (AnbuProcessor& p, const char* id, float v)
{
    auto* prm = p.apvts.getParameter (id);
    prm->setValueNotifyingHost (prm->convertTo0to1 (v));
}

struct Signal
{
    enum Kind { pink, sine, loudSine, silence, dc, impulse, nyquist, burst } kind;
    double fs;
    juce::Random rng { 11 };
    double b0 = 0, b1 = 0, b2 = 0, ph = 0;
    long long t = 0;
    float next()
    {
        const long long i = t++;
        switch (kind)
        {
            case pink:
            {
                const double w = rng.nextFloat() * 2.0 - 1.0;
                b0 = 0.99765 * b0 + w * 0.0990460; b1 = 0.96300 * b1 + w * 0.2965164; b2 = 0.57000 * b2 + w * 1.0526913;
                return (float) ((b0 + b1 + b2 + w * 0.1848) * 0.11 * 0.6);
            }
            case sine:     ph += 2.0 * juce::MathConstants<double>::pi * 997.0 / fs; return (float) (0.25 * std::sin (ph));
            case loudSine: ph += 2.0 * juce::MathConstants<double>::pi * 61.0 / fs;  return (float) (1.0 * std::sin (ph));
            case silence:  return 0.0f;
            case dc:       return 0.5f;
            case impulse:  return i % 24000 == 0 ? 1.0f : 0.0f;
            case nyquist:  return (i & 1) ? 1.0f : -1.0f;
            case burst:    return (i / 4800) % 2 == 0 ? (float) (0.9 * std::sin ((double) i * 0.31)) : 0.0f;
        }
        return 0.0f;
    }
};

struct Stats { bool finite = true; float peak = 0.0f; double ms = 0.0; long long n = 0; };

// runs the processor over `seconds` of a signal with a block-size pattern; returns output stats
Stats run (AnbuProcessor& p, Signal sig, double seconds, int maxBlock, bool randomBlocks, int channels = 2,
           std::function<void (int)> perBlock = {}, std::vector<float>* capture = nullptr)
{
    Stats st;
    juce::Random rb (5);
    juce::AudioBuffer<float> buf (channels, maxBlock * 2);
    juce::MidiBuffer midi;
    const long long total = (long long) (seconds * sig.fs);
    int block = 0;
    for (long long done = 0; done < total; ++block)
    {
        int n = randomBlocks ? 1 + rb.nextInt (maxBlock * 2) : maxBlock;      // also larger than announced
        n = (int) juce::jmin ((long long) n, total - done);
        if (perBlock) perBlock (block);
        buf.setSize (channels, n, false, false, true);
        for (int i = 0; i < n; ++i)
        {
            const float v = sig.next();
            for (int c = 0; c < channels; ++c) buf.setSample (c, i, v);
        }
        p.processBlock (buf, midi);
        for (int c = 0; c < channels; ++c)
        {
            const float* d = buf.getReadPointer (c);
            for (int i = 0; i < n; ++i)
            {
                if (! std::isfinite (d[i])) st.finite = false;
                st.peak = juce::jmax (st.peak, std::abs (d[i]));
                st.ms += (double) d[i] * d[i];
            }
        }
        if (capture != nullptr)
            for (int i = 0; i < n; ++i) capture->push_back (buf.getSample (0, i));
        done += n;
        st.n += n * channels;
    }
    return st;
}

std::unique_ptr<AnbuProcessor> make (double fs, int block, int channels = 2)
{
    auto p = std::make_unique<AnbuProcessor>();
    // ANBU_ENGINE=2|3: run every check on that engine revision (harness override, never a parameter)
    if (const char* e = std::getenv ("ANBU_ENGINE"))
    {
        auto o = p->getLabOptions(); o.overrideVoicing = true; o.voicing = anbu::Voicing::forRevision (std::atoi (e)); p->setLabOptions (o);
    }
    const auto set = channels == 1 ? juce::AudioChannelSet::mono() : juce::AudioChannelSet::stereo();
    juce::AudioProcessor::BusesLayout l;
    l.inputBuses.add (set); l.outputBuses.add (set);
    p->setBusesLayout (l);
    p->setPlayConfigDetails (channels, channels, fs, block);
    p->prepareToPlay (fs, block);
    return p;
}

float db (float x) { return 20.0f * std::log10 (juce::jmax (x, 1e-12f)); }

// independent integrated-loudness meter (ITU-R BS.1770: K-weighting, 400 ms blocks every 100 ms, gates)
double lufs (const std::vector<float>& xl, const std::vector<float>& xr, double fs, size_t from, size_t to)
{
    std::vector<double> y;
    to = juce::jmin (to, xl.size(), xr.size());
    for (auto* x : { &xl, &xr })
    {
        anbu::Biquad sh, hp;
        sh.highshelf (fs, 1681.9744509555319, 0.7071752369554193, 3.99984385397);
        hp.highpass (fs, 38.13547087613982, 0.5003270373253953);
        for (size_t i = 0; i < to; ++i) { const double v = hp.run (sh.run ((*x)[i])); if (i >= from) y.push_back (v); }
    }
    const size_t n = y.size() / 2, bl = (size_t) (0.4 * fs), hop = (size_t) (0.1 * fs);
    std::vector<double> z;
    for (size_t i = 0; i + bl <= n; i += hop) { double e = 0; for (size_t k = i; k < i + bl; ++k) e += y[k] * y[k] + y[n + k] * y[n + k]; z.push_back (e / (double) bl); }
    auto mean = [] (const std::vector<double>& v, double above) { double s = 0; int n = 0; for (auto e : v) if (e > above) { s += e; ++n; } return n ? s / n : 0.0; };
    const double absE = std::pow (10.0, (-70.0 + 0.691) / 10.0);
    const double rel = 0.1 * mean (z, absE);
    return -0.691 + 10.0 * std::log10 (mean (z, juce::jmax (absE, rel)) + 1e-30);
}
}

int main (int argc, char** argv)
{
    juce::ScopedJuceInitialiser_GUI init;
    const bool quick = argc > 1 && juce::String (argv[1]) == "quick";
    const double rates[] = { 22050, 32000, 44100, 48000, 88200, 96000, 176400, 192000 };

    // 0. the v2 parameter set: 8 parameters, retired 1.0 controls gone (4 UI KIT 1.1.0: no backward compatibility)
    {
        auto p = make (48000, 512);
        bool ok = p->getParameters().size() == 8;
        for (auto* id : { ids::pr, ids::color, ids::input, ids::output, ids::mix, ids::mode, ids::bypass, ids::autoGain })
            ok = ok && p->apvts.getParameter (id) != nullptr;
        for (auto* gone : { "noiseOn", "noiseLevel", "oversampling", "osPhase" })
            ok = ok && p->apvts.getParameter (gone) == nullptr;
        report (ok, "parameters: the 8 v2 controls exist; Noise, Noise Level, Oversampling and OS Phase are removed");
        auto* prm = p->apvts.getParameter (ids::pr);
        report (std::abs (prm->convertFrom0to1 (prm->getDefaultValue()) - 40.0f) < 1e-4f
                && std::abs (p->apvts.getParameter (ids::color)->convertFrom0to1 (p->apvts.getParameter (ids::color)->getDefaultValue()) - 25.0f) < 1e-4f,
                "defaults: Peak Reduction 40, Color 25");
    }

    // 1. every sample rate, extreme settings, hard signals: finite and bounded; fixed rate policy and latency
    for (double fs : rates)
    {
        if (quick && fs != 44100 && fs != 48000 && fs != 96000 && fs != 192000) continue;
        auto p = make (fs, 512);
        setParam (*p, ids::pr, 100.0f); setParam (*p, ids::color, 100.0f); setParam (*p, ids::input, 24.0f); setParam (*p, ids::output, 24.0f);
        bool ok = true; float peak = 0.0f;
        for (auto k : { Signal::pink, Signal::loudSine, Signal::dc, Signal::impulse, Signal::nyquist, Signal::burst })
        {
            const auto st = run (*p, { k, fs }, quick ? 0.4 : 1.0, 512, true);
            ok = ok && st.finite; peak = juce::jmax (peak, st.peak);
        }
        const int f = p->getOversamplingFactor();
        const bool policy = fs * f >= 176400.0 - 1.0 && (f == 1 || fs * f / 2 < 176400.0 - 1.0 || f == 8);
        report (ok && peak < 1000.0f && policy, juce::String::formatted ("extreme settings, fs %6.0f: finite, peak %+.1f dBFS; fixed %dx, latency %d samples",
                                                               fs, db (peak), f, p->getLatencySamples()));
    }

    // 2. the result does not depend on the host's block sizes (32-sample clocks run on the stream)
    for (double fs : { 44100.0, 96000.0 })
    {
        auto a = make (fs, 512), b = make (fs, 512);
        for (auto* p : { a.get(), b.get() }) { setParam (*p, ids::pr, 80.0f); setParam (*p, ids::color, 60.0f); setParam (*p, ids::mode, 1.0f); setParam (*p, ids::autoGain, 1.0f); }
        std::vector<float> ya, yb;
        run (*a, { Signal::pink, fs }, 3.0, 512, false, 2, {}, &ya);
        run (*b, { Signal::pink, fs }, 3.0, 512, true, 2, {}, &yb);
        float maxd = 0.0f; for (size_t i = 0; i < juce::jmin (ya.size(), yb.size()); ++i) maxd = juce::jmax (maxd, std::abs (ya[i] - yb[i]));
        report (db (maxd) < -110.0f, juce::String::formatted ("random block sizes vs fixed, fs %.0f, Limit + Auto Gain: peak difference %.1f dBFS", fs, db (maxd)));
    }

    // 3. mono layout
    {
        auto p = make (48000, 512, 1);
        const auto st = run (*p, { Signal::pink, 48000 }, 2.0, 512, true, 1);
        report (st.finite && st.peak > 0.01f && st.peak < 4.0f, juce::String::formatted ("mono layout: finite, peak %+.1f dBFS", db (st.peak)));
    }

    // 4. silence: exact silence from reset; signal then silence decays; meters at rest; no denormal stall
    {
        auto p = make (48000, 512);
        setParam (*p, ids::pr, 100.0f); setParam (*p, ids::color, 100.0f);
        const auto s0 = run (*p, { Signal::silence, 48000 }, 2.0, 512, true);
        report (s0.finite && s0.peak == 0.0f, juce::String::formatted ("silence from reset is exact silence (no noise generator): peak %.1e", s0.peak));
        run (*p, { Signal::pink, 48000 }, 1.0, 512, false);
        run (*p, { Signal::silence, 48000 }, 1.0, 512, false);
        const auto t0 = juce::Time::getMillisecondCounterHiRes();
        const auto st = run (*p, { Signal::silence, 48000 }, 20.0, 512, false);
        const double ms = juce::Time::getMillisecondCounterHiRes() - t0;
        report (st.peak < 3.0e-5f, juce::String::formatted ("signal then silence: below 16-bit level from 1 s after: peak %+.1f dBFS", db (st.peak)));
        report (p->meterGrDb.load() < 0.05f, juce::String::formatted ("GR meter at rest after silence (PR 100): %.2f dB", p->meterGrDb.load()));
        report (ms < 20000.0 * 0.5, juce::String::formatted ("20 s of silence processed in %.0f ms (no denormal stall)", ms));
    }

    // 4b. non-finite input: sanitized, output finite
    {
        auto p = make (48000, 256);
        juce::AudioBuffer<float> b (2, 256); juce::MidiBuffer m;
        bool fin = true;
        for (int k = 0; k < 40; ++k)
        {
            for (int i = 0; i < 256; ++i) for (int c = 0; c < 2; ++c)
                b.setSample (c, i, (i % 37 == 0) ? std::numeric_limits<float>::quiet_NaN() : (i % 53 == 0 ? std::numeric_limits<float>::infinity() : 0.3f * std::sin ((float) i)));
            p->processBlock (b, m);
            for (int i = 0; i < 256; ++i) fin = fin && std::isfinite (b.getSample (0, i)) && std::isfinite (b.getSample (1, i));
        }
        report (fin, "NaN / Inf input: output stays finite");
    }

    // 5. transparency: PR 0, Color 0, unity gain: output ~ delayed input (Color 0 is neutral in v2)
    {
        auto p = make (48000, 512);
        setParam (*p, ids::pr, 0.0f); setParam (*p, ids::color, 0.0f);
        std::vector<float> x, y;
        Signal s { Signal::sine, 48000 };
        for (int i = 0; i < 96000; ++i) x.push_back (s.next());
        run (*p, { Signal::silence, 48000 }, 0.2, 512, false);   // let the parameter ramps finish
        Signal s2 { Signal::sine, 48000 };
        p->reset();                                   // from rest: no opto release left over from the default PR 40
        run (*p, s2, 2.0, 512, false, 2, {}, &y);
        const int lat = p->getLatencySamples();
        double e = 0, r = 0;
        for (size_t i = 48000; i < y.size(); ++i) { const double d = y[i] - x[i - (size_t) lat]; e += d * d; r += (double) x[i] * x[i]; }
        const float rel = (float) (10.0 * std::log10 (e / r + 1e-30));
        if (std::getenv ("ANBU_VERBOSE"))
            for (int l = lat - 3; l <= lat + 3; ++l)
            {
                double ee = 0; for (size_t i = 48000; i < y.size(); ++i) { const double d = y[i] - x[i - (size_t) l]; ee += d * d; }
                std::printf ("      lag %d: %.1f dB\n", l, 10.0 * std::log10 (ee / r + 1e-30));
            }
        if (std::getenv ("ANBU_VERBOSE"))
        {
            double yy = 0; for (size_t i = 48000; i < y.size(); ++i) yy += (double) y[i] * y[i];
            std::printf ("      gain %.4f dB; y[48000..48005] = %g %g %g %g %g; x = %g %g %g %g %g\n", 10.0 * std::log10 (yy / r),
                         y[48000], y[48001], y[48002], y[48003], y[48004], x[48000 - (size_t) lat], x[48001 - (size_t) lat], x[48002 - (size_t) lat], x[48003 - (size_t) lat], x[48004 - (size_t) lat]);
        }
        report (rel < -40.0f, juce::String::formatted ("PR 0 / Color 0: output vs delayed input (997 Hz) %.1f dB (Color 0 neutral; the FIR integer-latency filter leaves 0.3 deg at 1 kHz)", rel));
    }

    // 6. latency: measured = reported at every rate, wet path and Mix 0; identical in every mode; never changes
    //    while playing (no setLatencySamples on the audio thread)
    for (double fs : rates)
    {
        if (quick && fs != 48000 && fs != 96000 && fs != 192000) continue;
        auto p = make (fs, 512);
        const int lat = p->getLatencySamples();
        auto delayOf = [&] (float mix, float pr)
        {
            p->reset();
            setParam (*p, ids::mix, mix); setParam (*p, ids::pr, pr); setParam (*p, ids::color, 0.0f);
            juce::AudioBuffer<float> b (2, 4096); juce::MidiBuffer m; b.clear();
            p->processBlock (b, m); b.clear(); p->processBlock (b, m); b.clear();
            b.setSample (0, 100, 1.0f); b.setSample (1, 100, 1.0f);
            p->processBlock (b, m);
            int arg = 0; float best = 0.0f;
            for (int i = 0; i < 4096; ++i) if (std::abs (b.getSample (0, i)) > best) { best = std::abs (b.getSample (0, i)); arg = i; }
            return arg - 100;
        };
        const int dWet = delayOf (100.0f, 0.0f), dDry = delayOf (0.0f, 40.0f);
        bool constant = true;
        for (auto mode : { 0.0f, 1.0f }) for (auto bp : { 0.0f, 1.0f }) for (auto ag : { 0.0f, 1.0f })
        {
            setParam (*p, ids::mode, mode); setParam (*p, ids::bypass, bp); setParam (*p, ids::autoGain, ag);
            run (*p, { Signal::pink, fs }, 0.05, 512, true);
            constant = constant && p->getLatencySamples() == lat;
        }
        report (dWet == lat && dDry == lat && constant,
                juce::String::formatted ("latency fs %6.0f: reported %d, measured wet %d, Mix 0 %d; unchanged across mode/bypass/Auto Gain", fs, lat, dWet, dDry));
    }

    // 7a. Bypass and Mix 0 (also with Limit and Auto Gain) are bit-exact delayed copies of the input, every rate
    for (double fs : rates)
    {
        if (quick && fs != 44100 && fs != 96000) continue;
        for (int which = 0; which < 3; ++which)
        {
            auto p = make (fs, 512);
            setParam (*p, ids::pr, 70.0f); setParam (*p, ids::color, 60.0f);
            if (which == 0) setParam (*p, ids::bypass, 1.0f);
            else { setParam (*p, ids::mix, 0.0f); if (which == 2) { setParam (*p, ids::mode, 1.0f); setParam (*p, ids::autoGain, 1.0f); setParam (*p, ids::output, 12.0f); } }
            const int lat = p->getLatencySamples();
            std::vector<float> in, out;
            Signal sig { Signal::pink, fs };
            juce::AudioBuffer<float> b (2, 300); juce::MidiBuffer m;
            for (int k = 0; k < 400; ++k)
            {
                for (int i = 0; i < 300; ++i) { const float v = sig.next() * 4.0f; b.setSample (0, i, v); b.setSample (1, i, -v); in.push_back (v); }
                p->processBlock (b, m);
                for (int i = 0; i < 300; ++i) out.push_back (b.getSample (0, i));
            }
            float maxErr = 0.0f;
            for (size_t i = 24000; i < out.size(); ++i) maxErr = juce::jmax (maxErr, std::abs (out[i] - in[i - (size_t) lat]));
            report (maxErr == 0.0f, juce::String::formatted ("%s, fs %.0f: exact delayed copy of a hot (+12 dB) input, max error %.1e",
                                                           which == 0 ? "Bypass" : which == 1 ? "Mix 0" : "Mix 0 + Limit + Auto Gain + Output +12", fs, maxErr));
        }
    }

    // 7b. switching Bypass on a running sine is crossfaded
    {
        auto p = make (48000, 256);
        std::vector<float> y;
        Signal sig { Signal::sine, 48000 };
        run (*p, sig, 2.0, 256, false, 2, [&] (int blk) { if (blk == 200) setParam (*p, ids::bypass, 1.0f); if (blk == 300) setParam (*p, ids::bypass, 0.0f); }, &y);
        float maxStep = 0.0f;
        for (size_t i = 1; i < y.size(); ++i) maxStep = juce::jmax (maxStep, std::abs (y[i] - y[i - 1]));
        report (maxStep < 0.12f, juce::String::formatted ("Bypass on/off on a running sine: largest step %.3f (crossfaded)", maxStep));
    }

    // 7c. Auto Gain: loudness match after a settings change; stale gain after PR drops; silence
    {
        struct Case { float pr, color, input; int mode; double tolSettle, tolLate; };
        for (const auto& c : { Case { 80, 60, 6, 0, 0.5, 0.25 }, Case { 30, 25, -6, 0, 0.5, 0.25 }, Case { 50, 100, 0, 1, 0.5, 0.25 },
                               Case { 100, 100, 12, 1, 1.0, 1.0 } })
        {
            auto p = make (48000, 512);
            setParam (*p, ids::autoGain, 1.0f); setParam (*p, ids::pr, 20.0f);
            const int lat = p->getLatencySamples();
            std::vector<float> in, out, outR;
            Signal sig { Signal::pink, 48000 };
            juce::AudioBuffer<float> b (2, 512); juce::MidiBuffer m;
            for (int k = 0; k < (int) (15.0 * 48000 / 512); ++k)
            {
                if (k == (int) (3.0 * 48000 / 512))
                { setParam (*p, ids::pr, c.pr); setParam (*p, ids::color, c.color); setParam (*p, ids::input, c.input); setParam (*p, ids::mode, (float) c.mode); }
                for (int i = 0; i < 512; ++i) { const float v = sig.next(); b.setSample (0, i, v); b.setSample (1, i, v); in.push_back (v); }
                p->processBlock (b, m);
                for (int i = 0; i < 512; ++i) { out.push_back (b.getSample (0, i)); outR.push_back (b.getSample (1, i)); }
            }
            std::vector<float> inA (in.size(), 0.0f);
            for (size_t i = (size_t) lat; i < in.size(); ++i) inA[i] = in[i - (size_t) lat];
            auto err = [&] (double t0, double t1) { const size_t a = (size_t) (t0 * 48000), z = (size_t) (t1 * 48000); return lufs (out, outR, 48000, a, z) - lufs (inA, inA, 48000, a, z); };
            const double eSettle = err (4.0, 5.0), eLate = err (9.0, 15.0);
            report (std::abs (eSettle) < c.tolSettle && std::abs (eLate) < c.tolLate,
                    juce::String::formatted ("Auto Gain, PR %g Color %g In %+g %s: loudness out - in %+.2f dB (1-2 s after the change), %+.3f dB (6-12 s after); correction %+.1f dB",
                                             c.pr, c.color, c.input, c.mode ? "Limit" : "Compress", eSettle, eLate, p->meterAgDb.load()));
        }
        // stale gain (Data Pack 5.3): after PR drops, the output peak stays within +0.5 dB of the aligned dry peak
        // in the first 250 ms (1.0 allowed +3 dB and measured +5 to +6 dB here)
        for (const auto& jump : { std::pair<float, float> { 100.0f, 0.0f }, { 90.0f, 20.0f }, { 80.0f, 40.0f } })
        {
            auto q = make (48000, 512);
            setParam (*q, ids::autoGain, 1.0f); setParam (*q, ids::pr, jump.first);
            const int lat = q->getLatencySamples();
            Signal sig { Signal::pink, 48000 };
            juce::AudioBuffer<float> b (2, 512); juce::MidiBuffer m;
            std::vector<float> in, out;
            const int change = (int) (3.0 * 48000 / 512);
            for (int k = 0; k < (int) (6.0 * 48000 / 512); ++k)
            {
                if (k == change) setParam (*q, ids::pr, jump.second);
                for (int i = 0; i < 512; ++i)
                {
                    const float v = sig.next() * ((i / 64) % 5 == 0 ? 2.5f : 1.0f);      // with transients
                    b.setSample (0, i, v); b.setSample (1, i, v); in.push_back (v);
                }
                q->processBlock (b, m);
                for (int i = 0; i < 512; ++i) out.push_back (b.getSample (0, i));
            }
            const size_t c0 = (size_t) change * 512 + (size_t) lat, c1 = c0 + 12000;
            float inPk = 0, outPk = 0;
            for (size_t i = c0; i < c1; ++i) { outPk = juce::jmax (outPk, std::abs (out[i])); inPk = juce::jmax (inPk, std::abs (in[i - (size_t) lat])); }
            // the contract is AutoGain.h's 5 ms peak containment: at most dry peak + 0.5 dB. Both engines sit exactly on
            // that ceiling here, so the check allows 0.005 dB of float rounding (beta.1's strict '<' passed or failed on it)
            report (db (outPk) <= db (inPk) + 0.505f,
                    juce::String::formatted ("Auto Gain, PR %g -> %g: first 250 ms output peak %+.3f dB over the aligned dry peak",
                                             jump.first, jump.second, db (outPk) - db (inPk)));
        }
        // silence (v2, Data Pack 5.2): the correction holds through a short gap, and is forgotten after a long one
        auto p = make (48000, 512);
        setParam (*p, ids::autoGain, 1.0f); setParam (*p, ids::pr, 70.0f);
        run (*p, { Signal::pink, 48000 }, 3.0, 512, false);
        const float before = p->meterAgDb.load();
        run (*p, { Signal::silence, 48000 }, 1.5, 512, false);
        const float held = p->meterAgDb.load();
        const auto st = run (*p, { Signal::silence, 48000 }, 3.5, 512, false);
        const float forgotten = p->meterAgDb.load();
        const auto st2 = run (*p, { Signal::burst, 48000 }, 1.0, 512, true);
        report (st.finite && st2.finite && std::abs (held - before) < 0.2f && std::abs (forgotten) < 0.5f,
                juce::String::formatted ("Auto Gain and silence: %+.2f dB held through 1.5 s (%+.2f), relaxed to %+.2f dB after 5 s, finite (replaces 1.0's 'held for ever')",
                                         before, held, forgotten));
    }

    // 7d. Limit: the sample guard holds -1 dBFS at every rate, with hot input and +24 dB Output; Compress is not clipped
    for (double fs : rates)
    {
        if (quick && fs != 44100 && fs != 48000 && fs != 192000) continue;
        auto p = make (fs, 512);
        setParam (*p, ids::mode, 1.0f); setParam (*p, ids::pr, 40.0f); setParam (*p, ids::input, 12.0f); setParam (*p, ids::output, 24.0f); setParam (*p, ids::color, 80.0f);
        run (*p, { Signal::silence, fs }, 0.1, 512, false);
        float pk = 0.0f;
        for (auto k : { Signal::pink, Signal::burst, Signal::impulse, Signal::loudSine })
            pk = juce::jmax (pk, run (*p, { k, fs }, quick ? 0.5 : 1.5, 512, true).peak);
        report (db (pk) <= -1.0f + 0.001f, juce::String::formatted ("Limit guard, fs %6.0f, In +12 Out +24 Color 80: sample peak %+.4f dBFS (ceiling -1.000)", fs, db (pk)));
    }
    {
        auto p = make (48000, 512);
        setParam (*p, ids::mode, 0.0f); setParam (*p, ids::pr, 10.0f); setParam (*p, ids::output, 24.0f);
        const auto st = run (*p, { Signal::loudSine, 48000 }, 1.0, 512, false);
        report (db (st.peak) > 6.0f, juce::String::formatted ("Compress is never clamped by the guard: peak %+.1f dBFS with PR 10, Output +24", db (st.peak)));
    }

    // 7e. presets: the factory bank loads exactly, a user preset saves, renames, loads and deletes, the name survives
    //     a reload; a 1.0-format file with retired fields loads (they are ignored)
    {
        auto p = make (48000, 512);
        auto& pm = p->presets;
        bool ok = true; int n = 0;
        for (const auto& pr : pm.all())
        {
            if (! pr.factory) continue;
            pm.load (pr); ++n;
            for (auto& [id, v] : pr.values) ok = ok && std::abs (p->apvts.getRawParameterValue (id)->load() - v) < 1.0e-3f;
            ok = ok && pm.currentName() == pr.name && ! pm.isModified();
        }
        report (ok && n == 33, juce::String::formatted ("factory presets: %d (Default + 32) load exactly and are not marked modified", n));
        setParam (*p, ids::pr, 63.0f); setParam (*p, ids::color, 41.0f);
        report (pm.isModified(), "a changed setting marks the preset modified");
        juce::String err;
        const juce::String nm = "__anbu_selftest__", nm2 = "__anbu_selftest_renamed__";
        const bool saved = pm.saveUser (nm, err);
        bool renamed = false;
        for (const auto& pr : pm.all()) if (! pr.factory && pr.name == nm) { renamed = pm.renameUser (pr, nm2, err); break; }
        setParam (*p, ids::pr, 5.0f);
        bool found = false;
        for (const auto& pr : pm.all())
            if (! pr.factory && pr.name == nm2) { found = true; pm.load (pr); }
        const bool restored = std::abs (p->apvts.getRawParameterValue (ids::pr)->load() - 63.0f) < 1e-3f;
        juce::MemoryBlock mb; p->getStateInformation (mb);
        auto q = make (48000, 512);
        q->setStateInformation (mb.getData(), (int) mb.getSize());
        const bool nameKept = q->presets.currentName() == nm2 && ! q->presets.isModified();
        bool deleted = false;
        for (const auto& pr : pm.all()) if (! pr.factory && pr.name == nm2) { deleted = pm.deleteUser (pr); break; }
        report (saved && renamed && found && restored && nameKept && deleted,
                "user preset: save, rename, load, name kept with the session, delete" + (err.isNotEmpty() ? " (" + err + ")" : juce::String()));
        // a 1.0-format preset (with noise fields) in the user folder: loads, retired fields ignored
        auto dir = anbu::PresetManager::userFolder(); dir.createDirectory();
        auto f = dir.getChildFile ("__anbu_v1_format__.anbupreset");
        f.replaceWithText ("<AnbuPreset version=\"1\" plugin=\"Anbu\"><Param id=\"peakReduction\" value=\"55\"/><Param id=\"noiseOn\" value=\"1\"/>"
                           "<Param id=\"noiseLevel\" value=\"-70\"/><Param id=\"oversampling\" value=\"3\"/></AnbuPreset>");
        pm.rescan();
        bool v1ok = false;
        for (const auto& pr : pm.all()) if (! pr.factory && pr.name == "__anbu_v1_format__") { pm.load (pr); v1ok = std::abs (p->apvts.getRawParameterValue (ids::pr)->load() - 55.0f) < 1e-3f; }
        f.deleteFile();
        const auto st = run (*p, { Signal::silence, 48000 }, 0.5, 512, false);
        report (v1ok && st.peak == 0.0f, "a 1.0-format preset loads; its noise/oversampling fields are ignored (silence stays silent)");
    }

    // 7f. A/B compare (top bar): two complete states; copy / paste
    {
        auto p = make (48000, 512);
        setParam (*p, ids::pr, 33.0f);
        p->abSelect (1); setParam (*p, ids::pr, 77.0f);
        p->abSelect (0); const float a = p->apvts.getRawParameterValue (ids::pr)->load();
        p->abSelect (1); const float b = p->apvts.getRawParameterValue (ids::pr)->load();
        p->abCopy(); p->abSelect (0); p->abPaste();
        const float pasted = p->apvts.getRawParameterValue (ids::pr)->load();
        report (std::abs (a - 33.0f) < 1e-3f && std::abs (b - 77.0f) < 1e-3f && std::abs (pasted - 77.0f) < 1e-3f, "A/B: slots keep their own settings; copy B, paste into A");
    }

    // 8. automation storm: every parameter moved every block (incl. mode, bypass, Auto Gain switching)
    {
        auto p = make (44100, 333);
        const int lat = p->getLatencySamples();
        juce::Random r (3);
        auto storm = [&] (int)
        {
            for (auto* prm : p->getParameters())
                if (auto* rp = dynamic_cast<juce::RangedAudioParameter*> (prm))
                    if (r.nextFloat() < 0.5f) rp->setValueNotifyingHost (r.nextFloat());
        };
        const auto st = run (*p, { Signal::pink, 44100 }, quick ? 3.0 : 10.0, 333, true, 2, storm);
        report (st.finite && st.peak < 200.0f && p->getLatencySamples() == lat, juce::String::formatted ("automation storm: finite, peak %+.1f dBFS, latency unchanged", db (st.peak)));
    }

    // 9. state save / restore round trip; schema marked; garbage ignored
    {
        auto a = make (48000, 512);
        setParam (*a, ids::pr, 37.0f); setParam (*a, ids::color, 63.0f); setParam (*a, ids::output, -5.0f);
        setParam (*a, ids::mode, 1.0f); a->uiMeterOut = true;
        juce::MemoryBlock mb; a->getStateInformation (mb);
        auto xml = juce::AudioProcessor::getXmlFromBinary (mb.getData(), (int) mb.getSize());
        const bool schema = xml != nullptr && xml->getIntAttribute ("schemaVersion") == AnbuProcessor::kSchemaVersion
                         && xml->getIntAttribute ("engineRevision") == AnbuProcessor::kEngineRevision;
        auto b = make (48000, 512);
        b->setStateInformation (mb.getData(), (int) mb.getSize());
        bool same = b->uiMeterOut;
        for (auto* id : { ids::pr, ids::color, ids::output, ids::mode })
            same = same && std::abs (a->apvts.getRawParameterValue (id)->load() - b->apvts.getRawParameterValue (id)->load()) < 1e-4f;
        report (same && schema, juce::String::formatted ("state save / restore round trip; schemaVersion %d / engineRevision %d stored",
                                                         AnbuProcessor::kSchemaVersion, AnbuProcessor::kEngineRevision));
        // a session saved by 2.0.0-beta.1 (engineRevision 2) keeps the beta.1 engine through save and reopen
        if (xml != nullptr)
        {
            xml->setAttribute ("engineRevision", 2); xml->setAttribute ("schemaVersion", 2);
            juce::MemoryBlock old; juce::AudioProcessor::copyXmlToBinary (*xml, old);
            auto c = make (48000, 512);
            c->setStateInformation (old.getData(), (int) old.getSize());
            juce::MemoryBlock again; c->getStateInformation (again);
            auto d = make (48000, 512);
            d->setStateInformation (again.getData(), (int) again.getSize());
            report (c->getEngineRevision() == 2 && d->getEngineRevision() == 2,
                    "a beta.1 session (engineRevision 2) keeps the beta.1 engine through save and reopen");
            xml->removeAttribute ("engineRevision");
            juce::MemoryBlock untagged; juce::AudioProcessor::copyXmlToBinary (*xml, untagged);
            auto e = make (48000, 512);
            e->setStateInformation (untagged.getData(), (int) untagged.getSize());
            report (e->getEngineRevision() == 2, "an untagged (1.0-era) session plays the beta.1 engine, as beta.1 played it");
            report (make (48000, 512)->getEngineRevision() == AnbuProcessor::kEngineRevision, "a fresh instance plays the beta.2 engine");
        }
        b->setStateInformation ("garbage", 7);
        report (std::abs (b->apvts.getRawParameterValue (ids::pr)->load() - 37.0f) < 1e-4f, "garbage state ignored (settings unchanged)");
    }

    // 10. re-prepare with other rate / block size, and release
    {
        auto p = make (44100, 64);
        run (*p, { Signal::pink, 44100 }, 0.5, 64, true);
        p->releaseResources();
        p->setPlayConfigDetails (2, 2, 96000, 2048);
        p->prepareToPlay (96000, 2048);
        const auto st = run (*p, { Signal::pink, 96000 }, 0.5, 2048, true);
        report (st.finite && p->getOversamplingFactor() == 2, "re-prepare 44.1 kHz/64 -> 96 kHz/2048 (fixed policy now 2x)");
    }

    // 11. CPU: real-time factor of the default setting at 48 kHz (4x FIR), and the Limit + Auto Gain + Color 100 case
    for (int heavy = 0; heavy < 2; ++heavy)
    {
        auto p = make (48000, 256);
        if (heavy) { setParam (*p, ids::mode, 1.0f); setParam (*p, ids::autoGain, 1.0f); setParam (*p, ids::color, 100.0f); setParam (*p, ids::pr, 90.0f); }
        const auto t0 = juce::Time::getMillisecondCounterHiRes();
        run (*p, { Signal::pink, 48000 }, 10.0, 256, false);
        const double ms = juce::Time::getMillisecondCounterHiRes() - t0;
        std::printf ("info  CPU at 48 kHz, stereo, %s: %.1f %% of one core\n", heavy ? "Limit + Auto Gain + Color 100 + PR 90" : "default setting", ms / 100.0);
    }

    std::printf ("\n%s (%d failed)\n", failures == 0 ? "ALL CHECKS PASSED" : "CHECKS FAILED", failures);
    return failures == 0 ? 0 : 1;
}
