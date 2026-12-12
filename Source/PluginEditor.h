#pragma once
#include <juce_audio_processors/juce_audio_processors.h>
#include "PluginProcessor.h"

// TEMPORARY engine-stage editor (replaced by the 4 UI KIT strip editor before release).
class AnbuEditor : public juce::GenericAudioProcessorEditor
{
public:
    explicit AnbuEditor (AnbuProcessor& p) : juce::GenericAudioProcessorEditor (p) {}
};
