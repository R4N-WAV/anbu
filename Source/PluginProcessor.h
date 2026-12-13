#pragma once
#include <juce_audio_processors/juce_audio_processors.h>
#include <juce_dsp/juce_dsp.h>
#include <array>
#include <atomic>
#include <memory>
#include "DSP/AnbuCore.h"
#include "DSP/AutoGain.h"
#include "DSP/PeakGuard.h"
#include "Presets.h"

namespace ids {
inline constexpr auto pr = "peakReduction";
inline constexpr auto color = "color";
inline constexpr auto input = "inputGain";
inline constexpr auto output = "outputGain";
inline constexpr auto mix = "mix";
inline constexpr auto mode = "mode";
inline constexpr auto bypass = "bypass";
inline constexpr auto autoGain = "autoGain";
}

// Fixed processing policy (no user quality choices): the internal rate reaches at least 176.4 kHz with the
// lowest of 1/2/4/8x, linear-phase half-band FIR, the same offline and live.
struct AnbuRatePolicy
{
    static int factorFor (double fs) noexcept
    {
        for (int f : { 1, 2, 4, 8 })
            if (fs * f >= 176400.0 - 1.0) return f;
        return 8;
    }
};

class AnbuProcessor : public juce::AudioProcessor
{
public:
    AnbuProcessor();
    ~AnbuProcessor() override = default;

    void prepareToPlay (double sampleRate, int samplesPerBlock) override;
    void releaseResources() override {}
    void reset() override;
    bool isBusesLayoutSupported (const BusesLayout& layouts) const override;
    void processBlock (juce::AudioBuffer<float>&, juce::MidiBuffer&) override;
    void processBlockBypassed (juce::AudioBuffer<float>&, juce::MidiBuffer&) override;
    using AudioProcessor::processBlock;
    using AudioProcessor::processBlockBypassed;
    juce::AudioProcessorParameter* getBypassParameter() const override { return apvts.getParameter (ids::bypass); }

    juce::AudioProcessorEditor* createEditor() override;
    bool hasEditor() const override { return true; }

    const juce::String getName() const override { return "Anbu"; }
    bool acceptsMidi() const override { return false; }
    bool producesMidi() const override { return false; }
    bool isMidiEffect() const override { return false; }
    double getTailLengthSeconds() const override { return 0.0; }

    int getNumPrograms() override { return 1; }
    int getCurrentProgram() override { return 0; }
    void setCurrentProgram (int) override {}
    const juce::String getProgramName (int) override { return "Default"; }
    void changeProgramName (int, const juce::String&) override {}

    void getStateInformation (juce::MemoryBlock& destData) override;
    void setStateInformation (const void* data, int sizeInBytes) override;

    // schema 3 (beta.2): adds uiZoom (the window's absolute scale, see the editor) and keeps every v2 key.
    // engineRevision: 2 = the 2.0.0-beta.1 sound (restored for sessions saved by beta.1 or earlier), 3 = beta.2.
    static constexpr int kSchemaVersion = 3, kEngineRevision = 3, kLegacyEngineRevision = 2;
    int getEngineRevision() const noexcept { return engineRev.load(); }
    // one-way, on the message thread: a session restored with the beta.1 engine moves to the current one
    void useCurrentEngine() { engineRev.store (kEngineRevision); }

    juce::AudioProcessorValueTreeState apvts;
    static juce::AudioProcessorValueTreeState::ParameterLayout createLayout();
    anbu::PresetManager presets { apvts };

    // ---- A/B compare (top bar): two complete sound states in memory, message thread only
    void abSelect (int slot);
    int abActive() const noexcept { return abSlot; }
    void abCopy();
    void abPaste();
    bool abCanPaste() const noexcept { return abClipboard != nullptr; }

    // ---- meters for the editor (written on the audio thread, read by the editor's timer)
    //   meterGrDb : gain reduction shown on the needle: optical cell (re idle) plus, in Limit, the sample guard (dB)
    //   meterOutDb: output level for the OUT needle position, 0 on the scale = -18 dBFS RMS
    std::atomic<float> meterGrDb { 0.0f }, meterOutDb { -100.0f }, meterAgDb { 0.0f }, meterGuardDb { 0.0f };
    bool uiMeterOut = false;                 // (kept in the state for later; the v2 meter shows GR)
    float uiScale = 0.0f;                    // editor size relative to the 520 x 1240 design (absolute; 0 = default); saved
    bool uiScaleExplicit = false;            // the user chose this size (menu or resizing); otherwise reopen at the default

    // ---- harness-only options (never parameters, never saved). Apply before prepareToPlay.
    struct LabOptions
    {
        anbu::ColorVariant colorVariant = anbu::ColorVariant::B;
        bool iirOversampling = false;        // compare the low-latency IIR against the default FIR
        int forceFactor = 0;                 // 0 = the fixed policy
        int subFix = 1;                      // 0 = off (1.0 behaviour), 1 = shipped (beta 0.5), 2 = stronger (beta 1.0)
        bool sideLift = true;                // false: skip the M/S side lift (crossfeed diagnosis only)
        bool overrideVoicing = false;        // true: play 'voicing' whatever the session's engine revision
        anbu::Voicing voicing;
    };
    void setLabOptions (const LabOptions& o) { lab = o; }
    const LabOptions& getLabOptions() const noexcept { return lab; }
    int getOversamplingFactor() const noexcept { return factor; }
    int getIslandLatency() const noexcept { return osLat; }
    int getUpLatency() const noexcept { return upLat; }

private:
    void processChunk (float* L, float* R, int n, bool mono, bool hostBypass);
    struct Ring
    {
        std::vector<float> d; int len = 1, pos = 0;
        void prepare (int delay) { len = juce::jmax (1, delay + 1); d.assign ((size_t) len, 0.0f); pos = 0; }
        void clear() { std::fill (d.begin(), d.end(), 0.0f); pos = 0; }
        inline float push (float x) noexcept { d[(size_t) pos] = x; pos = (pos + 1) % len; return d[(size_t) pos]; }   // returns x delayed by len-1
    };

    struct DRing
    {
        std::vector<double> d; int len = 1, pos = 0;
        void prepare (int delay, double init) { len = juce::jmax (1, delay + 1); d.assign ((size_t) len, init); pos = 0; }
        void fill (double v) { std::fill (d.begin(), d.end(), v); pos = 0; }
        inline double push (double x) noexcept { d[(size_t) pos] = x; pos = (pos + 1) % len; return d[(size_t) pos]; }
    };
    // the cell's control signals are delayed by the up-sampler's own delay, so the gain meets the audio it was
    // computed from (as in 1.0, where the IIR island delayed the audio by about one base sample)
    std::array<DRing, 3> ctlDelay;
    int upLat = 0;

    LabOptions lab;
    double fs = 48000.0;
    int maxBlock = 512, factor = 4, osLat = 0, guardN = 48, totalLat = 0, numCh = 2;
    std::unique_ptr<juce::dsp::Oversampling<float>> os;

    anbu::OptoControl control;
    anbu::AudioPath audio;
    anbu::SideLift side;
    anbu::ToneAudition toneAudition;
    std::atomic<int> engineRev { kEngineRevision };
    anbu::Voicing appliedVoicing;
    void applyVoicing();
    anbu::AutoGain autoGain;
    anbu::PeakGuard guard;

    std::array<Ring, 2> rawDelay, mixDryDelay;    // bypass endpoint (D) and the mix node (island latency)
    std::vector<Ring> cellDelay;                  // the cell's attenuation, aligned with the wet signal
    std::vector<double> gBuf, gsBuf, capBuf;
    std::vector<float> monoR, rawL, rawR, dmL, dmR, depthBuf, cellDb;
    std::vector<anbu::Settings> subSettings;
    std::vector<double> subColor;

    juce::SmoothedValue<float> inGain, outGain, mixAmt, bypassMix, agMix, guardDepth;
    // Peak Reduction and Color drive coefficients; they are read once per 32-sample cell of the stream, at the
    // cell's end, so the result does not depend on where the host's blocks begin and end
    struct StreamRamp
    {
        double from = 0, to = 0; long long t0 = 0; double len = 1;
        void reset (double v) { from = to = v; t0 = 0; }
        double at (long long t) const noexcept { const double u = juce::jlimit (0.0, 1.0, (double) (t - t0) / len); return from + u * (to - from); }
        void setTarget (double v, long long now) { if (v == to) return; from = at (now); to = v; t0 = now; }
    } prRamp, colorRamp;
    double outMs = 0.0;
    long long streamPos = 0;                      // samples since reset: the 32-sample settings clock runs on it
    std::vector<int> subStart, subLen;

    std::atomic<float>* pPr = nullptr; std::atomic<float>* pColor = nullptr; std::atomic<float>* pIn = nullptr; std::atomic<float>* pOut = nullptr;
    std::atomic<float>* pMix = nullptr; std::atomic<float>* pMode = nullptr; std::atomic<float>* pBypass = nullptr; std::atomic<float>* pAuto = nullptr;

    // A/B
    std::array<std::unique_ptr<juce::XmlElement>, 2> abState;
    std::unique_ptr<juce::XmlElement> abClipboard;
    int abSlot = 0;
};
