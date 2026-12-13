// Callback-time benchmark (Data Pack 7.2): N independent instances processed one after another per host callback,
// as a host does; reports median / p95 / p99 / max of the whole callback and its share of the block budget.
// usage: AnbuBench <instances> <block> <seconds> <engine 2|3> [worst]   (worst = Limit, Auto Gain, Color 100, PR 90)
// A Linux measurement on this machine: not the owner's i5-11600K / FL Studio / ASIO figures.
#include <juce_audio_utils/juce_audio_utils.h>
#include "PluginProcessor.h"
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <random>

int main (int argc, char** argv)
{
    juce::ScopedJuceInitialiser_GUI init;
    const int n = argc > 1 ? std::atoi (argv[1]) : 1, block = argc > 2 ? std::atoi (argv[2]) : 512;
    const double seconds = argc > 3 ? std::atof (argv[3]) : 20.0;
    const int engine = argc > 4 ? std::atoi (argv[4]) : 3;
    const bool worst = argc > 5 && juce::String (argv[5]) == "worst";
    const double fs = 48000.0;
    std::vector<std::unique_ptr<AnbuProcessor>> ps;
    for (int i = 0; i < n; ++i)
    {
        auto p = std::make_unique<AnbuProcessor>();
        auto o = p->getLabOptions(); o.overrideVoicing = true; o.voicing = anbu::Voicing::forRevision (engine); p->setLabOptions (o);
        auto set = [&p] (const char* id, float v) { auto* q = p->apvts.getParameter (id); q->setValueNotifyingHost (q->convertTo0to1 (v)); };
        set (ids::pr, worst ? 90.0f : 40.0f); set (ids::color, worst ? 100.0f : 25.0f);
        if (worst) { set (ids::mode, 1.0f); set (ids::autoGain, 1.0f); }
        p->setPlayConfigDetails (2, 2, fs, block); p->prepareToPlay (fs, block);
        ps.push_back (std::move (p));
    }
    std::mt19937 rng (1); std::normal_distribution<float> nd (0.0f, 0.15f);
    juce::AudioBuffer<float> buf (2, block); juce::MidiBuffer midi;
    const int calls = (int) (seconds * fs / block), warm = (int) (2.0 * fs / block);
    std::vector<double> t; t.reserve ((size_t) calls);
    float b0 = 0, b1 = 0;
    for (int c = 0; c < calls + warm; ++c)
    {
        const auto t0 = std::chrono::steady_clock::now();
        for (auto& p : ps)
        {
            for (int i = 0; i < block; ++i) { b0 = 0.99f * b0 + nd (rng) * 0.3f; b1 = 0.99f * b1 + nd (rng) * 0.3f; buf.setSample (0, i, b0); buf.setSample (1, i, b1); }
            p->processBlock (buf, midi);
        }
        const auto t1 = std::chrono::steady_clock::now();
        if (c >= warm) t.push_back (std::chrono::duration<double, std::milli> (t1 - t0).count());
    }
    std::sort (t.begin(), t.end());
    auto q = [&t] (double f) { return t[(size_t) std::min ((double) t.size() - 1, f * (double) t.size())]; };
    const double budget = 1000.0 * block / fs;
    std::printf ("engine %d %s, %2d instance(s), 48 kHz / %4d (budget %.3f ms): median %.3f  p95 %.3f  p99 %.3f  max %.3f ms  (median %.1f %% of budget)\n",
                 engine, worst ? "worst" : "default", n, block, budget, q (0.5), q (0.95), q (0.99), t.back(), 100.0 * q (0.5) / budget);
    return 0;
}
