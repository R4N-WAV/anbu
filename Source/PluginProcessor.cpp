#include "PluginProcessor.h"
#include "PluginEditor.h"

using APVTS = juce::AudioProcessorValueTreeState;

APVTS::ParameterLayout AnbuProcessor::createLayout()
{
    using namespace juce;
    std::vector<std::unique_ptr<RangedAudioParameter>> p;
    // whole-number steps everywhere; true minus sign in displayed values
    auto pct = [] (float v, int) { return String (juce::roundToInt (v)) + " %"; };
    auto dbs = [] (float v, int) { const int i = juce::roundToInt (v); return (i > 0 ? "+" : (i < 0 ? String (CharPointer_UTF8 ("\xe2\x88\x92")) : String())) + String (std::abs (i)) + " dB"; };
    auto num = [] (const String& t)
    {
        auto s = t.replace (CharPointer_UTF8 ("\xe2\x88\x92"), "-").trim();
        return s.retainCharacters ("-+0123456789.").getFloatValue();
    };
    p.push_back (std::make_unique<AudioParameterFloat> (ParameterID { ids::pr, 1 }, "Peak Reduction", NormalisableRange<float> (0.0f, 100.0f, 1.0f), 40.0f,
                                                        AudioParameterFloatAttributes().withStringFromValueFunction ([] (float v, int) { return String (juce::roundToInt (v)); })
                                                                                       .withValueFromStringFunction (num)));
    p.push_back (std::make_unique<AudioParameterFloat> (ParameterID { ids::color, 1 }, "Color", NormalisableRange<float> (0.0f, 100.0f, 1.0f), 25.0f,
                                                        AudioParameterFloatAttributes().withStringFromValueFunction (pct).withValueFromStringFunction (num)));
    p.push_back (std::make_unique<AudioParameterFloat> (ParameterID { ids::input, 1 }, "Input", NormalisableRange<float> (-24.0f, 24.0f, 1.0f), 0.0f,
                                                        AudioParameterFloatAttributes().withStringFromValueFunction (dbs).withValueFromStringFunction (num)));
    p.push_back (std::make_unique<AudioParameterFloat> (ParameterID { ids::output, 1 }, "Output", NormalisableRange<float> (-24.0f, 24.0f, 1.0f), 0.0f,
                                                        AudioParameterFloatAttributes().withStringFromValueFunction (dbs).withValueFromStringFunction (num)));
    p.push_back (std::make_unique<AudioParameterFloat> (ParameterID { ids::mix, 1 }, "Mix", NormalisableRange<float> (0.0f, 100.0f, 1.0f), 100.0f,
                                                        AudioParameterFloatAttributes().withStringFromValueFunction (pct).withValueFromStringFunction (num)));
    p.push_back (std::make_unique<AudioParameterChoice> (ParameterID { ids::mode, 1 }, "Mode", StringArray { "Compress", "Limit" }, 0));
    p.push_back (std::make_unique<AudioParameterBool> (ParameterID { ids::bypass, 1 }, "Bypass", false));
    p.push_back (std::make_unique<AudioParameterBool> (ParameterID { ids::autoGain, 1 }, "Auto Gain", false));
    return { p.begin(), p.end() };
}

AnbuProcessor::AnbuProcessor()
    : AudioProcessor (BusesProperties().withInput ("Input", juce::AudioChannelSet::stereo(), true)
                                       .withOutput ("Output", juce::AudioChannelSet::stereo(), true)),
      apvts (*this, nullptr, "ANBU", createLayout())
{
    pPr = apvts.getRawParameterValue (ids::pr); pColor = apvts.getRawParameterValue (ids::color);
    pIn = apvts.getRawParameterValue (ids::input); pOut = apvts.getRawParameterValue (ids::output);
    pMix = apvts.getRawParameterValue (ids::mix); pMode = apvts.getRawParameterValue (ids::mode);
    pBypass = apvts.getRawParameterValue (ids::bypass); pAuto = apvts.getRawParameterValue (ids::autoGain);
}

bool AnbuProcessor::isBusesLayoutSupported (const BusesLayout& layouts) const
{
    const auto& out = layouts.getMainOutputChannelSet();
    if (out != juce::AudioChannelSet::stereo() && out != juce::AudioChannelSet::mono()) return false;
    return layouts.getMainInputChannelSet() == out;
}

void AnbuProcessor::prepareToPlay (double sampleRate, int samplesPerBlock)
{
    fs = sampleRate;
    maxBlock = juce::jmax (1, samplesPerBlock);
    numCh = juce::jmax (1, juce::jmin (2, getTotalNumOutputChannels()));
    factor = lab.forceFactor > 0 ? lab.forceFactor : AnbuRatePolicy::factorFor (fs);
    const int stages = factor == 8 ? 3 : factor == 4 ? 2 : factor == 2 ? 1 : 0;
    os.reset();
    osLat = 0;
    if (stages > 0)
    {
        os = std::make_unique<juce::dsp::Oversampling<float>> (2, (size_t) stages,
                 lab.iirOversampling ? juce::dsp::Oversampling<float>::filterHalfBandPolyphaseIIR
                                     : juce::dsp::Oversampling<float>::filterHalfBandFIREquiripple,
                 true, true);                                     // integer latency
        os->initProcessing ((size_t) maxBlock);
        osLat = juce::roundToInt (os->getLatencyInSamples());
        // measure the up-path delay (base samples) with an impulse through a scratch copy of the same filters
        juce::dsp::Oversampling<float> probe (1, (size_t) stages,
            lab.iirOversampling ? juce::dsp::Oversampling<float>::filterHalfBandPolyphaseIIR
                                : juce::dsp::Oversampling<float>::filterHalfBandFIREquiripple, true, true);
        const int len = 512;
        probe.initProcessing ((size_t) len);
        juce::HeapBlock<float> imp ((size_t) len, true); imp[0] = 1.0f;
        float* ch[1] = { imp.get() };
        juce::dsp::AudioBlock<float> b (ch, 1, (size_t) len);
        auto up = probe.processSamplesUp (b);
        int arg = 0; float best = 0.0f;
        for (int i = 0; i < (int) up.getNumSamples(); ++i)
            if (std::abs (up.getSample (0, i)) > best) { best = std::abs (up.getSample (0, i)); arg = i; }
        upLat = juce::roundToInt ((double) arg / factor);
    }
    else upLat = 0;
    guard.prepare (fs, -1.0);
    guardN = guard.latency();
    totalLat = osLat + guardN;
    setLatencySamples (totalLat);                                 // fixed for this prepared configuration, every mode

    for (auto& r : rawDelay) r.prepare (totalLat);
    for (auto& r : mixDryDelay) r.prepare (osLat);
    cellDelay.assign (1, Ring {}); cellDelay[0].prepare (juce::jmax (0, osLat - upLat));
    ctlDelay[0].prepare (upLat, 0.0); ctlDelay[1].prepare (upLat, 0.0); ctlDelay[2].prepare (upLat, 1.0);

    const auto mb = (size_t) maxBlock;
    gBuf.assign (mb, 0.0); gsBuf.assign (mb, 0.0); capBuf.assign (mb, 1.0);
    for (auto* v : { &monoR, &rawL, &rawR, &dmL, &dmR, &depthBuf, &cellDb }) v->assign (mb, 0.0f);
    subSettings.assign (mb / 32 + 3, anbu::Settings {});
    subColor.assign (mb / 32 + 3, 0.25);
    subStart.assign (mb / 32 + 3, 0); subLen.assign (mb / 32 + 3, 0);

    control.prepare (fs);
    control.setSubFix ({ lab.subFix }); audio.setSubFix ({ lab.subFix });
    audio.setVariant (lab.colorVariant);
    audio.prepare (fs * factor, factor);
    side.prepare (fs);
    toneAudition.prepare (fs);
    appliedVoicing = anbu::Voicing::forRevision (-1); appliedVoicing.asym = -1;   // forces the first applyVoicing
    applyVoicing();
    autoGain.prepare (fs, numCh);

    inGain.reset (fs, 0.03); outGain.reset (fs, 0.03); mixAmt.reset (fs, 0.03);
    bypassMix.reset (fs, 0.02); agMix.reset (fs, 0.02); guardDepth.reset (fs, 0.01);
    prRamp.len = colorRamp.len = 0.05 * fs;
    bypassMix.setCurrentAndTargetValue (pBypass->load() > 0.5f ? 1.0f : 0.0f);
    agMix.setCurrentAndTargetValue (pAuto->load() > 0.5f ? 1.0f : 0.0f);
    inGain.setCurrentAndTargetValue (juce::Decibels::decibelsToGain (pIn->load()));
    outGain.setCurrentAndTargetValue (juce::Decibels::decibelsToGain (pOut->load()));
    mixAmt.setCurrentAndTargetValue (pMix->load() / 100.0f);
    prRamp.reset (pPr->load());
    colorRamp.reset (pColor->load() / 100.0);
    guardDepth.setCurrentAndTargetValue (0.0f);
    reset();
}

// the session's voicing (engine revision), or the harness's; only flags and fixed coefficients change, nothing is
// allocated, and every filter of both voicings is already running warm
void AnbuProcessor::applyVoicing()
{
    const auto v = lab.overrideVoicing ? lab.voicing : anbu::Voicing::forRevision (engineRev.load());
    if (v == appliedVoicing) return;
    control.setVoicing (v);
    audio.setVoicing (v);
    appliedVoicing = v;
}

void AnbuProcessor::reset()
{
    if (os != nullptr) os->reset();
    control.reset(); audio.reset(); side.reset(); toneAudition.reset(); autoGain.reset(); guard.reset();
    for (auto& r : rawDelay) r.clear();
    for (auto& r : mixDryDelay) r.clear();
    for (auto& r : cellDelay) r.clear();
    ctlDelay[0].fill (0.0); ctlDelay[1].fill (0.0); ctlDelay[2].fill (1.0);
    outMs = 0.0;
    streamPos = 0;
    prRamp.reset (prRamp.to); colorRamp.reset (colorRamp.to);    // stream time restarts: a finished or running ramp settles on its target
}

void AnbuProcessor::processBlock (juce::AudioBuffer<float>& buffer, juce::MidiBuffer&)
{
    juce::ScopedNoDenormals noDenormals;
    const int n = buffer.getNumSamples(), nch = buffer.getNumChannels();
    if (n <= 0 || nch <= 0) return;
    for (int c = 2; c < nch; ++c) buffer.clear (c, 0, n);
    const bool mono = nch < 2;
    for (int start = 0; start < n; start += maxBlock)                      // hosts may send more than announced
    {
        const int m = juce::jmin (maxBlock, n - start);
        float* L = buffer.getWritePointer (0) + start;
        float* R = mono ? monoR.data() : buffer.getWritePointer (1) + start;
        processChunk (L, R, m, mono, false);
    }
}

// Host bypass (hosts that bypass without the parameter): the same aligned, delayed dry path
void AnbuProcessor::processBlockBypassed (juce::AudioBuffer<float>& buffer, juce::MidiBuffer&)
{
    juce::ScopedNoDenormals noDenormals;
    const int n = buffer.getNumSamples(), nch = buffer.getNumChannels();
    if (n <= 0 || nch <= 0) return;
    for (int c = 2; c < nch; ++c) buffer.clear (c, 0, n);
    const bool mono = nch < 2;
    for (int start = 0; start < n; start += maxBlock)
    {
        const int m = juce::jmin (maxBlock, n - start);
        float* L = buffer.getWritePointer (0) + start;
        float* R = mono ? monoR.data() : buffer.getWritePointer (1) + start;
        processChunk (L, R, m, mono, true);
    }
}

void AnbuProcessor::processChunk (float* L, float* R, int n, bool mono, bool hostBypass)
{
    // ---- 1. sanitize, keep the raw dry, delay it for the bypass endpoint (D) and for the mix node (island latency)
    if (mono) std::copy (L, L + n, R);
    for (int i = 0; i < n; ++i)
    {
        if (! std::isfinite (L[i])) L[i] = 0.0f;
        if (! std::isfinite (R[i])) R[i] = 0.0f;
        rawL[(size_t) i] = rawDelay[0].push (L[i]); rawR[(size_t) i] = rawDelay[1].push (R[i]);
        dmL[(size_t) i] = mixDryDelay[0].push (L[i]); dmR[(size_t) i] = mixDryDelay[1].push (R[i]);
    }

    // ---- 2. parameters
    applyVoicing();
    inGain.setTargetValue (juce::Decibels::decibelsToGain (pIn->load()));
    outGain.setTargetValue (juce::Decibels::decibelsToGain (pOut->load()));
    mixAmt.setTargetValue (pMix->load() / 100.0f);
    prRamp.setTarget (pPr->load(), streamPos);
    colorRamp.setTarget (pColor->load() / 100.0, streamPos);
    const bool limit = pMode->load() > 0.5f;
    agMix.setTargetValue (pAuto->load() > 0.5f ? 1.0f : 0.0f);
    bypassMix.setTargetValue ((hostBypass || pBypass->load() > 0.5f) ? 1.0f : 0.0f);
    const float inDbNow = pIn->load();

    // ---- 3. input gain (wet only)
    for (int i = 0; i < n; ++i) { const float g = inGain.getNextValue(); L[i] *= g; R[i] *= g; }

    // ---- 4. control path at the base rate, settings refreshed every 32 samples
    // sub-blocks sit on a 32-sample grid of the stream (not of the host block), so the result does not depend
    // on how the host partitions the audio
    constexpr int SUB = 32;
    int nSub = 0;
    for (int i0 = 0; i0 < n;)
    {
        const int m = juce::jmin (SUB - (int) ((streamPos + i0) % SUB), n - i0);
        subStart[(size_t) nSub] = i0; subLen[(size_t) nSub] = m; ++nSub; i0 += m;
    }
    for (int sb = 0; sb < nSub; ++sb)
    {
        const int i0 = subStart[(size_t) sb], m = subLen[(size_t) sb];
        const long long cellEnd = ((streamPos + i0) / SUB + 1) * SUB;    // the end of this 32-sample cell of the stream
        anbu::Settings s;
        s.peakReduction = prRamp.at (cellEnd);
        s.color = colorRamp.at (cellEnd);
        s.limit = limit;
        subSettings[(size_t) sb] = s;
        subColor[(size_t) sb] = s.color;
        control.setSettings (s, anbu::colorTone (s.color));
        control.process (L + i0, R + i0, m, gBuf.data() + i0, gsBuf.data() + i0, capBuf.data() + i0);
        autoGain.noteSettings ({ s.peakReduction, (double) juce::Decibels::gainToDecibels (inGain.getTargetValue()), s.color,
                                 (double) mixAmt.getTargetValue(), limit ? 1.0 : 0.0 });
    }
    streamPos += n;

    // the cell's gain meets the audio it was computed from (the up-sampler delays the audio by upLat base samples)
    if (upLat > 0)
        for (int i = 0; i < n; ++i)
        {
            gBuf[(size_t) i] = ctlDelay[0].push (gBuf[(size_t) i]);
            gsBuf[(size_t) i] = ctlDelay[1].push (gsBuf[(size_t) i]);
            capBuf[(size_t) i] = ctlDelay[2].push (capBuf[(size_t) i]);
        }

    // ---- 5. audio path in the oversampled island (one up, one down)
    auto runAudio = [&] (float* aL, float* aR)
    {
        for (int sb = 0; sb < nSub; ++sb)
        {
            const int i0 = subStart[(size_t) sb], m = subLen[(size_t) sb];
            audio.setSettings (subSettings[(size_t) sb], subColor[(size_t) sb]);
            audio.process (aL + i0 * factor, aR + i0 * factor, m * factor, gBuf.data() + i0, gsBuf.data() + i0, capBuf.data() + i0);
        }
    };
    if (os != nullptr)
    {
        float* chans[2] = { L, R };
        juce::dsp::AudioBlock<float> block (chans, 2, (size_t) n);
        auto up = os->processSamplesUp (block);
        runAudio (up.getChannelPointer (0), up.getChannelPointer (1));
        os->processSamplesDown (block);
    }
    else
        runAudio (L, R);

    if (lab.sideLift) side.process (L, R, n);
    toneAudition.setTarget (anbu::ToneAudition::depthFor (colorRamp.at (streamPos)));
    toneAudition.process (L, R, n, appliedVoicing.toneAudition);   // section 4 audition: wet only, before the mix

    // ---- 6. mix node: Mix, manual Output trim (wet only, as in 1.0), Auto Gain (whole mix, measured before
    //         the trim and before its own gain), Limit guard depth
    const double gIdle = control.idleConductance();
    for (int i = 0; i < n; ++i)
        cellDb[(size_t) i] = cellDelay[0].push ((float) (20.0 * std::log10 ((1.0 + gsBuf[(size_t) i]) / (1.0 + gIdle))));
    guardDepth.setTargetValue (limit ? 1.0f : 0.0f);
    double ss = 0.0, peak = 0.0;
    for (int i = 0; i < n; ++i)
    {
        const float g = outGain.getNextValue(), w = mixAmt.getNextValue(), ag = agMix.getNextValue();
        const float dl = dmL[(size_t) i], dr = dmR[(size_t) i];
        const float mL = w * L[i] + (1.0f - w) * dl, mR = w * R[i] + (1.0f - w) * dr;
        autoGain.push (dl, dr, mL, mR, cellDb[(size_t) i], w, inDbNow);
        float yL = w * L[i] * g + (1.0f - w) * dl, yR = w * R[i] * g + (1.0f - w) * dr;
        if (ag > 0.0f)
        {
            const float k = 1.0f + ag * ((float) autoGain.gain() - 1.0f);
            yL *= k; yR *= k;
        }
        L[i] = yL; R[i] = yR;
        const float wd = juce::jlimit (0.0f, 1.0f, w / 0.05f);
        depthBuf[(size_t) i] = guardDepth.getNextValue() * wd * wd * (3.0f - 2.0f * wd);
    }

    // ---- 7. Limit guard (always delays by N; depth 0 = exact delay), then the aligned bypass blend
    guard.process (L, R, depthBuf.data(), n);
    for (int i = 0; i < n; ++i)
    {
        const float b = bypassMix.getNextValue();
        if (b > 0.0f) { L[i] += b * (rawL[(size_t) i] - L[i]); R[i] += b * (rawR[(size_t) i] - R[i]); }
        if (b >= 1.0f) { L[i] = rawL[(size_t) i]; R[i] = rawR[(size_t) i]; }   // exact at the endpoint
        ss += 0.5 * ((double) L[i] * L[i] + (double) R[i] * R[i]);
        peak = juce::jmax (peak, (double) std::abs (L[i]), (double) std::abs (R[i]));
    }

    // ---- 8. meters (scalars only)
    meterAgDb.store ((float) autoGain.gainDb());
    double gmax = 0.0;
    for (int i = 0; i < n; ++i) gmax = juce::jmax (gmax, gsBuf[(size_t) i]);
    const double cellGr = juce::jmax (0.0, 20.0 * std::log10 ((1.0 + gmax) / (1.0 + gIdle)));
    const double guardGr = limit ? guard.lastAttenuationDb() : 0.0;
    const bool byp = bypassMix.getCurrentValue() >= 1.0f;
    meterGuardDb.store ((float) guardGr);
    meterGrDb.store (byp ? 0.0f : (float) (cellGr + guardGr));   // the two attenuations are in series: their dB add
    const double a = std::exp (-(double) n / (0.05 * fs));
    outMs = a * outMs + (1.0 - a) * ss / n;
    meterOutDb.store ((float) (10.0 * std::log10 (outMs + 1e-20) + 18.0));
}

// ------------------------------------------------------------------------------------------ A/B
void AnbuProcessor::abSelect (int slot)
{
    slot = juce::jlimit (0, 1, slot);
    if (slot == abSlot) return;
    abState[(size_t) abSlot] = apvts.copyState().createXml();
    abSlot = slot;
    if (abState[(size_t) slot] != nullptr)
    {
        const auto keepBypass = pBypass->load();
        apvts.replaceState (juce::ValueTree::fromXml (*abState[(size_t) slot]));
        if (auto* b = apvts.getParameter (ids::bypass)) b->setValueNotifyingHost (keepBypass > 0.5f ? 1.0f : 0.0f);
        presets.restoreFromState();
    }
}
void AnbuProcessor::abCopy() { abClipboard = apvts.copyState().createXml(); }
void AnbuProcessor::abPaste()
{
    if (abClipboard == nullptr) return;
    const auto keepBypass = pBypass->load();
    apvts.replaceState (juce::ValueTree::fromXml (*abClipboard));
    if (auto* b = apvts.getParameter (ids::bypass)) b->setValueNotifyingHost (keepBypass > 0.5f ? 1.0f : 0.0f);
    presets.restoreFromState();
}

juce::AudioProcessorEditor* AnbuProcessor::createEditor() { return new AnbuEditor (*this); }

void AnbuProcessor::getStateInformation (juce::MemoryBlock& destData)
{
    auto state = apvts.copyState();                       // hosts may call this from any thread: write into the copy
    state.setProperty ("schemaVersion", kSchemaVersion, nullptr);
    state.setProperty ("engineRevision", engineRev.load(), nullptr);
    state.setProperty ("meterOut", uiMeterOut, nullptr);
    state.setProperty ("uiScale", uiScaleExplicit ? uiScale : 0.0f, nullptr);   // absolute scale, never a label
    state.setProperty ("uiZoomExplicit", uiScaleExplicit, nullptr);
    if (auto xml = state.createXml()) copyXmlToBinary (*xml, destData);
}

void AnbuProcessor::setStateInformation (const void* data, int sizeInBytes)
{
    if (auto xml = getXmlFromBinary (data, sizeInBytes))
        if (xml->hasTagName (apvts.state.getType()))
        {
            apvts.replaceState (juce::ValueTree::fromXml (*xml));
            // a session keeps the engine it was saved with: beta.1 (revision 2) and anything older or untagged plays
            // the beta.1 voicing, as beta.1 itself played them; revision 3 and newer play the current engine
            const int rev = (int) apvts.state.getProperty ("engineRevision", kLegacyEngineRevision);
            engineRev.store (rev >= kEngineRevision ? kEngineRevision : kLegacyEngineRevision);
            uiMeterOut = (bool) apvts.state.getProperty ("meterOut", false);
            uiScale = (float) (double) apvts.state.getProperty ("uiScale", 0.0);
            // beta.1 wrote its absolute size for every session and cannot say whether it was chosen: keep that size
            // (Reset in the settings menu goes to the new 100 %). beta.2 records the choice explicitly.
            uiScaleExplicit = apvts.state.hasProperty ("uiZoomExplicit") ? (bool) apvts.state.getProperty ("uiZoomExplicit")
                                                                          : uiScale > 0.0f;
            presets.restoreFromState();
        }
}

juce::AudioProcessor* JUCE_CALLTYPE createPluginFilter() { return new AnbuProcessor(); }
