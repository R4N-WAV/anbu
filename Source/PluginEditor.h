#pragma once
#include <juce_audio_processors/juce_audio_processors.h>
#include <four_ui/four_ui.h>
#include <map>
#include "PluginProcessor.h"

// Anbu 2 editor: the rendered "Two-tone" face (tools/face/assets.py) as a 500-series strip, the 4 UI KIT top bar and
// preset menu (four_ui), controls that behave per the kit's CONTROL_BEHAVIOUR_SPEC, and a live GR needle.
// Everything is laid out in design units (520 x 1240, px at 100 %) and scaled as one piece.
namespace anbu::ui
{
// a rendered image at 2 px per design unit, resampled once per device scale
struct Art
{
    juce::Image src;
    std::vector<std::pair<float, juce::Image>> scaled;
    const juce::Image& at (float pixelsPerUnit);
};
struct ArtLibrary
{
    Art& get (const char* resourceName);
    std::map<std::string, std::unique_ptr<Art>> items;
};
float devicePixelsPerUnit (juce::Graphics&);
}

class AnbuEditor : public juce::AudioProcessorEditor, private juce::Timer
{
public:
    explicit AnbuEditor (AnbuProcessor&);
    ~AnbuEditor() override;

    void paint (juce::Graphics&) override;
    void resized() override;

    static constexpr int designW = 520, designH = 1240;
    void openPresetMenuForSnapshot() { openPresetMenu(); }   // harness only
    // harness only (as four_ui's TopBar::setForcedState): draw the keyboard-focus cue on the control with this title
    static inline juce::String forcedFocusForSnapshot;

    // the face in design units; the editor scales it to the window
    class Face;
    class Knob;
    class Button;
    class Toggle;

    // window size (owner, beta.2: "Old 80% is the perfect size"): the design is 520 x 1240 units; the new 100 % is
    // the old 80 %, an absolute scale of 0.8. Labels are absolute scale / 0.8; stored sizes stay absolute.
    static constexpr float kScaleAt100 = 0.8f;
    static juce::String zoomLabel (float absoluteScale);

private:
    void timerCallback() override;
    void refreshPresetName();
    void openPresetMenu();
    void loadPresetNamed (const juce::String&);
    void askForName (const juce::String& title, const juce::String& initial, std::function<void (const juce::String&)> done);
    void showSettingsMenu();
    void setUiScale (float, bool explicitChoice);
    float defaultScale() const;
    float lastSetWidth = 0.0f;

    AnbuProcessor& proc;
    std::unique_ptr<Face> face;
    std::unique_ptr<juce::ComponentBoundsConstrainer> constrainer;
    juce::String shownPreset;
    bool shownEdited = false;
    int ticks = 0;
    std::unique_ptr<juce::AlertWindow> prompt;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (AnbuEditor)
};
