// Runs the real AnbuProcessor over raw float32 stereo (48 kHz) and writes raw float32 stereo.
// usage: AnbuRender in.f32 out.f32 key=value ...   (keys are parameter IDs, values in plain units)
//        block=<n> sets the host block size (default 512), fs=<Hz> the sample rate (default 48000).
//        Harness-only (not parameters): variant=A|B|C (Color), osiir=1 (IIR instead of FIR), factor=<1|2|4|8>, subfix=0|1|2.
//        beta.2 voicing (each term on its own; see anbu::Voicing): engine=2|3 (start from beta.1 or beta.2),
//        asym=<bit mask: 1 tone, 2 detector tone, 4 residual, 8 silk, 16 cell modulation>, colorcand=0|1|2 (beta.1 | A | B),
//        tonea=0|1 (section 4 audition), timing=0|1 (section 6.2 trial), lowodd=<b>,
//        au=<u> av=<v> (candidate A with fixed weights), sidelift=0 (skip the M/S side lift).
//        Output is latency-compensated.
#include <juce_audio_processors/juce_audio_processors.h>
#include "PluginProcessor.h"
#include <cstdio>
#include <vector>

int main (int argc, char** argv)
{
    juce::ScopedJuceInitialiser_GUI init;
    if (argc < 3) { std::fprintf (stderr, "usage: AnbuRender in.f32 out.f32 [id=value ...]\n"); return 1; }
    std::vector<float> in;
    {
        FILE* f = std::fopen (argv[1], "rb"); if (! f) return 2;
        float b[4096]; size_t r; while ((r = std::fread (b, 4, 4096, f)) > 0) in.insert (in.end(), b, b + r);
        std::fclose (f);
    }
    const int n = (int) in.size() / 2;
    AnbuProcessor p;
    int block = 512; double fs = 48000.0;
    // timed changes: at=<seconds>:<id>=<value> (applied at the first block that starts at or after that time);
    // ramp=<t0>-<t1>:<id>=<v0>..<v1> moves a parameter linearly, block by block (like a knob being turned)
    struct Timed { double t0, t1; juce::String id; float v0, v1; };
    anbu::Voicing voicing = anbu::Voicing::forRevision (AnbuProcessor::kEngineRevision);
    bool overrideVoicing = false;
    std::vector<Timed> timed;
    for (int i = 3; i < argc; ++i)
    {
        juce::String a (argv[i]); auto k = a.upToFirstOccurrenceOf ("=", false, false); auto v = a.fromFirstOccurrenceOf ("=", false, false);
        if (k == "block") { block = v.getIntValue(); continue; }
        if (k == "fs") { fs = v.getDoubleValue(); continue; }
        if (k == "variant") { auto o = p.getLabOptions(); o.colorVariant = v == "A" ? anbu::ColorVariant::A : v == "C" ? anbu::ColorVariant::C : anbu::ColorVariant::B; p.setLabOptions (o); continue; }
        if (k == "osiir") { auto o = p.getLabOptions(); o.iirOversampling = v.getIntValue() != 0; p.setLabOptions (o); continue; }
        if (k == "subfix") { auto o = p.getLabOptions(); o.subFix = v.getIntValue(); p.setLabOptions (o); continue; }
        if (k == "factor") { auto o = p.getLabOptions(); o.forceFactor = v.getIntValue(); p.setLabOptions (o); continue; }
        if (k == "sidelift") { auto o = p.getLabOptions(); o.sideLift = v.getIntValue() != 0; p.setLabOptions (o); continue; }
        if (k == "engine") { voicing = anbu::Voicing::forRevision (v.getIntValue()); overrideVoicing = true; continue; }
        if (k == "asym") { voicing.asym = v.getIntValue(); overrideVoicing = true; continue; }
        if (k == "colorcand") { voicing.color = v.getIntValue(); overrideVoicing = true; continue; }
        if (k == "tonea") { voicing.toneAudition = v.getIntValue() != 0; overrideVoicing = true; continue; }
        if (k == "timing") { voicing.timing = v.getIntValue(); overrideVoicing = true; continue; }
        if (k == "au") { voicing.uFix = v.getDoubleValue(); overrideVoicing = true; continue; }
        if (k == "av") { voicing.vFix = v.getDoubleValue(); overrideVoicing = true; continue; }
        if (k == "lowodd") { voicing.lowOdd = v.getDoubleValue(); overrideVoicing = true; continue; }
        if (k == "at" || k == "ramp")
        {
            const auto when = v.upToFirstOccurrenceOf (":", false, false), what = v.fromFirstOccurrenceOf (":", false, false);
            const auto id = what.upToFirstOccurrenceOf ("=", false, false), val = what.fromFirstOccurrenceOf ("=", false, false);
            Timed t { when.upToFirstOccurrenceOf ("-", false, false).getDoubleValue(), 0.0, id, val.upToFirstOccurrenceOf ("..", false, false).getFloatValue(), 0.0f };
            t.t1 = k == "ramp" ? when.fromFirstOccurrenceOf ("-", false, false).getDoubleValue() : t.t0;
            t.v1 = k == "ramp" ? val.fromFirstOccurrenceOf ("..", false, false).getFloatValue() : t.v0;
            timed.push_back (t);
            continue;
        }
        if (auto* prm = dynamic_cast<juce::RangedAudioParameter*> (p.apvts.getParameter (k)))
            prm->setValueNotifyingHost (prm->convertTo0to1 (v.getFloatValue()));
        else std::fprintf (stderr, "unknown parameter %s\n", k.toRawUTF8());
    }
    if (overrideVoicing) { auto o = p.getLabOptions(); o.overrideVoicing = true; o.voicing = voicing; p.setLabOptions (o); }
    p.setPlayConfigDetails (2, 2, fs, block);
    p.prepareToPlay (fs, block);
    juce::MidiBuffer midi;
    // warm-up with silence so the parameter smoothers settle, then measure the latency
    {
        juce::AudioBuffer<float> z (2, block); z.clear();
        for (int i = 0; i < 64; ++i) { z.clear(); p.processBlock (z, midi); }
    }
    const int lat = p.getLatencySamples();
    std::vector<float> out ((size_t) (n + lat) * 2, 0.0f);
    juce::AudioBuffer<float> buf (2, block);
    for (int pos = 0; pos < n + lat; pos += block)
    {
        const int m = juce::jmin (block, n + lat - pos);
        const double now = (double) pos / fs;
        for (auto& t : timed)
            if (now >= t.t0 && now <= t.t1 + (double) block / fs)
                if (auto* prm = dynamic_cast<juce::RangedAudioParameter*> (p.apvts.getParameter (t.id)))
                {
                    const double u = t.t1 > t.t0 ? juce::jlimit (0.0, 1.0, (now - t.t0) / (t.t1 - t.t0)) : 1.0;
                    prm->setValueNotifyingHost (prm->convertTo0to1 ((float) (t.v0 + u * (t.v1 - t.v0))));
                }
        buf.setSize (2, m, false, false, true);
        for (int i = 0; i < m; ++i)
        {
            const int s = pos + i;
            buf.setSample (0, i, s < n ? in[(size_t) s * 2] : 0.0f);
            buf.setSample (1, i, s < n ? in[(size_t) s * 2 + 1] : 0.0f);
        }
        p.processBlock (buf, midi);
        for (int i = 0; i < m; ++i) { out[(size_t) (pos + i) * 2] = buf.getSample (0, i); out[(size_t) (pos + i) * 2 + 1] = buf.getSample (1, i); }
    }
    FILE* o = std::fopen (argv[2], "wb");
    std::fwrite (out.data() + (size_t) lat * 2, 4, (size_t) n * 2, o);
    std::fclose (o);
    std::fprintf (stderr, "latency %d samples (island %d, up %d, factor %d)\n", lat, p.getIslandLatency(), p.getUpLatency(), p.getOversamplingFactor());
    return 0;
}
