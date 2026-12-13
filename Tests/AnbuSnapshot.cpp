// Headless editor snapshot (harness): renders the real AnbuEditor to a PNG.
// usage: AnbuSnapshot out.png [scale=2] [what]   what: panel (default) | menu (the preset menu open) | limit (Limit +
//        Auto Gain latched, needle at 8 dB)
// A Linux/xvfb render of the editor: not an FL Studio or Windows capture.
#include <juce_audio_utils/juce_audio_utils.h>
#include "PluginProcessor.h"
#include "PluginEditor.h"

int main (int argc, char** argv)
{
    juce::ScopedJuceInitialiser_GUI init;
    if (argc < 2) { std::fprintf (stderr, "usage: AnbuSnapshot out.png [scale] [panel|menu|limit]\n"); return 1; }
    const float scale = argc > 2 ? (float) std::atof (argv[2]) : 2.0f;
    const juce::String what = argc > 3 ? juce::String (argv[3]) : juce::String ("panel");
    AnbuProcessor p;
    p.setPlayConfigDetails (2, 2, 48000, 512);
    p.prepareToPlay (48000, 512);
    p.uiScale = 1.0f;
    if (what == "limit")
    {
        p.apvts.getParameter (ids::mode)->setValueNotifyingHost (1.0f);
        p.apvts.getParameter (ids::autoGain)->setValueNotifyingHost (1.0f);
        p.meterGrDb.store (8.0f);
    }
    std::unique_ptr<juce::AudioProcessorEditor> ed (p.createEditor());
    ed->setSize (AnbuEditor::designW, AnbuEditor::designH);
    // let the needle settle and async repaints run
    for (int i = 0; i < 120; ++i) { juce::MessageManager::getInstance()->runDispatchLoopUntil (8); }
    if (what == "menu")
    {
        if (auto* e = dynamic_cast<AnbuEditor*> (ed.get())) e->openPresetMenuForSnapshot();
        for (int i = 0; i < 20; ++i) juce::MessageManager::getInstance()->runDispatchLoopUntil (8);
    }
    auto img = ed->createComponentSnapshot (ed->getLocalBounds(), true, scale);
    juce::File out (juce::File::getCurrentWorkingDirectory().getChildFile (argv[1]));
    out.deleteFile();
    juce::FileOutputStream os (out);
    juce::PNGImageFormat().writeImageToStream (img, os);
    std::printf ("wrote %s (%d x %d)\n", out.getFullPathName().toRawUTF8(), img.getWidth(), img.getHeight());
    return 0;
}
