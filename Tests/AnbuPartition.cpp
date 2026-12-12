// Partition-invariance probe (harness): the same input in blocks of 512 and of 97 samples; prints the first sample
// where the outputs differ. usage: AnbuPartition [pr] [factor]
#include <juce_audio_processors/juce_audio_processors.h>
#include "PluginProcessor.h"
#include <cstdio>
#include <random>
int main (int argc, char** argv)
{
    juce::ScopedJuceInitialiser_GUI init;
    const float pr = argc > 1 ? (float) atof (argv[1]) : 80.0f; const int factor = argc > 2 ? atoi (argv[2]) : 1;
    const int prepB = argc > 3 ? atoi (argv[3]) : 512; const bool rnd = argc > 4 && atoi (argv[4]) != 0;
    const float lim = argc > 5 ? (float) atof (argv[5]) : 0.0f, ag = argc > 6 ? (float) atof (argv[6]) : 0.0f;
    const int N = 48000;
    std::mt19937 r (1); std::normal_distribution<float> nd (0.0f, 0.2f);
    std::vector<float> x ((size_t) N * 2); for (auto& v : x) v = nd (r);
    std::vector<float> out[2];
    for (int k = 0; k < 2; ++k)
    {
        AnbuProcessor p;
        auto o = p.getLabOptions(); o.forceFactor = factor; p.setLabOptions (o);
        auto* prm = p.apvts.getParameter ("peakReduction"); prm->setValueNotifyingHost (prm->convertTo0to1 (pr));
        auto* c = p.apvts.getParameter ("color"); c->setValueNotifyingHost (0.0f);
        p.apvts.getParameter ("mode")->setValueNotifyingHost (lim); p.apvts.getParameter ("autoGain")->setValueNotifyingHost (ag);
        const int blk = k == 0 ? 512 : 97;
        const int mb = k == 0 ? 512 : prepB; p.setPlayConfigDetails (2, 2, 48000, mb); p.prepareToPlay (48000, mb);
        juce::Random rb (5);
        juce::AudioBuffer<float> b (2, 2048); juce::MidiBuffer m;
        for (int pos = 0; pos < N;)
        {
            const int want = (k == 1 && rnd) ? 1 + rb.nextInt (1024) : blk; const int n = juce::jmin (want, N - pos); b.setSize (2, n, false, false, true);
            for (int i = 0; i < n; ++i) { b.setSample (0, i, x[(size_t) (pos + i) * 2]); b.setSample (1, i, x[(size_t) (pos + i) * 2 + 1]); }
            p.processBlock (b, m);
            for (int i = 0; i < n; ++i) out[k].push_back (b.getSample (0, i));
            pos += n;
        }
    }
    for (int i = 0; i < N; ++i) if (out[0][(size_t) i] != out[1][(size_t) i]) { std::printf ("first difference at sample %d: %.9g vs %.9g\n", i, out[0][(size_t) i], out[1][(size_t) i]); return 1; }
    std::printf ("identical\n"); return 0;
}
