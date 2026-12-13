// Headless editor snapshot and editor behaviour checks (harness).
// usage: AnbuSnapshot out.png [scale=2] [what]
//          what: panel (default, design size) | menu (the preset menu open) | limit (Limit + Auto Gain on, needle at
//                8 dB) | focus (keyboard focus on Peak Reduction) | clicked (Peak Reduction clicked and released: no
//                cue may remain) | autoon (Auto Gain switch ON) | slotb (A/B switched to B) | default (the editor's own
//                fresh size, the new 100 %)
//        AnbuSnapshot --checks      editor behaviour checks (beta.2 items 1, 2, 4, 5, 7); prints PASS or FAIL
// A Linux/xvfb render of the editor: not an FL Studio or Windows capture.
#include <juce_audio_utils/juce_audio_utils.h>
#include "PluginProcessor.h"
#include "PluginEditor.h"
#include "ControlTokens.h"

namespace
{
int checks = 0, failures = 0;
void check (bool ok, const juce::String& what)
{
    ++checks; if (! ok) ++failures;
    std::printf ("%s  %s\n", ok ? "ok  " : "FAIL", what.toRawUTF8());
}
void pump (int n = 10) { for (int i = 0; i < n; ++i) juce::MessageManager::getInstance()->runDispatchLoopUntil (5); }

juce::Component* find (juce::Component& root, const juce::String& title)
{
    if (root.getTitle() == title) return &root;
    for (auto* c : root.getChildren())
        if (auto* f = find (*c, title)) return f;
    return nullptr;
}
juce::Component* findPrefix (juce::Component& root, const juce::String& prefix)
{
    if (root.getTitle().startsWith (prefix)) return &root;
    for (auto* c : root.getChildren())
        if (auto* f = findPrefix (*c, prefix)) return f;
    return nullptr;
}

struct Gestures : juce::AudioProcessorParameter::Listener
{
    int begins = 0, ends = 0, changes = 0;
    void parameterValueChanged (int, float) override { ++changes; }
    void parameterGestureChanged (int, bool starting) override { (starting ? begins : ends)++; }
};

juce::MouseEvent mouse (juce::Component& c, juce::Point<float> local, juce::ModifierKeys mods = {})
{
    auto src = juce::Desktop::getInstance().getMainMouseSource();
    const auto now = juce::Time::getCurrentTime();
    return juce::MouseEvent (src, local, mods, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, &c, &c, now, local, now, 1, false);
}

// drag a control by dy logical screen px (negative = up). The knob reads screen positions, so build events whose
// screen position moves by dy: localToScreen scales with the editor transform; screen deltas do not.
void drag (juce::Component& c, float dy, juce::ModifierKeys mods = {})
{
    const auto centre = c.getLocalBounds().toFloat().getCentre();
    c.mouseDown (mouse (c, centre, mods));
    const auto s0 = c.localPointToGlobal (centre);
    const int steps = 20;
    for (int i = 1; i <= steps; ++i)
    {
        const auto sp = s0 + juce::Point<float> (0.0f, dy * (float) i / steps);
        c.mouseDrag (mouse (c, c.getLocalPoint (nullptr, sp), mods));
    }
    c.mouseUp (mouse (c, c.getLocalPoint (nullptr, s0 + juce::Point<float> (0.0f, dy)), mods));
}

int runChecks()
{
    // ---- item 1: size. New 100 % = old 80 % (absolute 0.8); labels; saved explicit sizes kept; beta.1 sizes kept
    {
        check (AnbuEditor::zoomLabel (0.8f) == "100 %" && AnbuEditor::zoomLabel (1.0f) == "125 %" && AnbuEditor::zoomLabel (0.7f) == "87.5 %"
               && AnbuEditor::zoomLabel (0.6f) == "75 %" && AnbuEditor::zoomLabel (1.5f) == "187.5 %", "size: labels are old % / 0.8 (80 -> 100, 100 -> 125, 70 -> 87.5)");
        AnbuProcessor p; p.setPlayConfigDetails (2, 2, 48000, 512); p.prepareToPlay (48000, 512);
        std::unique_ptr<juce::AudioProcessorEditor> ed (p.createEditor());
        const auto* d = juce::Desktop::getInstance().getDisplays().getPrimaryDisplay();
        const float fit = d != nullptr ? (float) (d->userArea.getHeight() - 140) / 1240.0f : 1.0f;
        const int expectW = juce::roundToInt (520.0f * juce::jlimit (0.5f, 0.8f, fit));
        check (std::abs (ed->getWidth() - expectW) <= 1, "size: a fresh instance opens at the new 100 % (old 80 %: 416 x 992) or smaller only to fit the work area ("
                                                          + juce::String (ed->getWidth()) + " x " + juce::String (ed->getHeight()) + ", expected width " + juce::String (expectW) + ")");
        check (! p.uiScaleExplicit, "size: the default size is not recorded as a choice");
        juce::MemoryBlock mb; p.getStateInformation (mb);
        AnbuProcessor q; q.setStateInformation (mb.getData(), (int) mb.getSize());
        check (! q.uiScaleExplicit && q.uiScale == 0.0f, "size: a default-size session reopens at the default");
    }
    {
        // a beta.1 session saved at old 100 % (absolute 1.0, no uiZoomExplicit): the physical size is kept, labelled 125 %
        AnbuProcessor p;
        auto st = p.apvts.copyState(); st.setProperty ("schemaVersion", 2, nullptr); st.setProperty ("engineRevision", 2, nullptr);
        st.setProperty ("uiScale", 1.0f, nullptr);
        juce::MemoryBlock mb; p.copyXmlToBinary (*st.createXml(), mb);
        for (int pass = 0; pass < 2; ++pass)        // migrate, save, reopen, save, reopen: the size never moves
        {
            AnbuProcessor q; q.setPlayConfigDetails (2, 2, 48000, 512); q.prepareToPlay (48000, 512);
            q.setStateInformation (mb.getData(), (int) mb.getSize());
            std::unique_ptr<juce::AudioProcessorEditor> ed (q.createEditor());
            check (ed->getWidth() == 520 && ed->getHeight() == 1240, "size: beta.1 session at old 100 % reopens at the same 520 x 1240 (pass " + juce::String (pass + 1) + ")");
            ed.reset();
            mb.reset(); q.getStateInformation (mb);
        }
    }
    // ---- items 2, 4, 5, 7 on one editor
    AnbuProcessor p; p.setPlayConfigDetails (2, 2, 48000, 512); p.prepareToPlay (48000, 512);
    std::unique_ptr<juce::AudioProcessorEditor> edp (p.createEditor());
    auto& ed = *edp;
    juce::Component host; host.setBounds (0, 0, 1200, 1400); host.addAndMakeVisible (ed); host.setVisible (true);
    pump();
    // item 5: drag. 375 logical px for the full range (kit 1.5.0, proposed), Shift 10x finer; zoom does not change it
    {
        auto* pr = find (ed, "Peak Reduction");
        auto* prm = p.apvts.getParameter (ids::pr);
        check (pr != nullptr, "drag: Peak Reduction knob found");
        if (pr != nullptr)
        {
            Gestures g; prm->addListener (&g);
            prm->setValueNotifyingHost (0.0f); g = Gestures {}; prm->addListener (&g);
            drag (*pr, -150.0f);                            // 150 px up
            const float v = p.apvts.getRawParameterValue (ids::pr)->load();
            check (std::abs (v - 40.0f) <= 1.0f, "drag: 150 px moves Peak Reduction by 40 of 100 (375 px full range; beta.1 moved 60). got " + juce::String (v));
            check (g.begins == 1 && g.ends == 1, "drag: one drag is one host gesture (" + juce::String (g.begins) + "/" + juce::String (g.ends) + ")");
            prm->setValueNotifyingHost (prm->convertTo0to1 (50.0f));
            drag (*pr, -37.5f, juce::ModifierKeys::shiftModifier);
            const float vf = p.apvts.getRawParameterValue (ids::pr)->load();
            check (std::abs (vf - 51.0f) <= 0.5f, "drag: Shift-drag of 37.5 px reaches exactly one legal step (50 -> 51). got " + juce::String (vf));
            for (float sc : { 0.6f, 1.0f, 1.5f })
            {
                ed.setSize (juce::roundToInt (520 * sc), juce::roundToInt (1240 * sc)); pump (2);
                prm->setValueNotifyingHost (0.0f);
                drag (*pr, -150.0f);
                check (std::abs (p.apvts.getRawParameterValue (ids::pr)->load() - 40.0f) <= 1.0f, "drag: same travel at window scale " + juce::String (sc));
            }
            prm->removeListener (&g);
            ed.setSize (416, 992); pump (2);
        }
    }
    // item 4: a click leaves no focus (so no cue or circle); Tab focus shows the cue
    {
        auto* pr = find (ed, "Peak Reduction");
        if (pr != nullptr)
        {
            const auto c = pr->getLocalBounds().toFloat().getCentre();
            pr->mouseDown (mouse (*pr, c)); pr->mouseUp (mouse (*pr, c)); pump();
            check (! pr->hasKeyboardFocus (false), "focus: clicking a knob does not take the keyboard focus (no ring left behind)");
            check (! pr->getMouseClickGrabsKeyboardFocus(), "focus: knobs are set never to take focus from a click");
            // (no window peer in this harness, so Tab itself cannot run: check the knob is in JUCE's keyboard traversal)
            juce::KeyboardFocusTraverser tr;
            const auto order = tr.getAllComponents (pr->getParentComponent());
            check (std::find (order.begin(), order.end(), pr) != order.end(), "focus: Tab still reaches the knob (it is in the keyboard focus traversal)");
            check (pr->getWantsKeyboardFocus(), "focus: knobs stay keyboard-operable");
        }
        auto* comp = find (ed, "Compress");
        check (comp != nullptr && ! comp->getMouseClickGrabsKeyboardFocus(), "focus: mode buttons never take focus from a click");
    }
    // item 7: Auto Gain switch: one event per action, drag selects a detent, keys, accessibility
    {
        auto* sw = find (ed, "Auto Gain");
        auto* ag = p.apvts.getParameter (ids::autoGain);
        check (sw != nullptr, "switch: the Auto Gain switch is one component, one hit target");
        if (sw != nullptr)
        {
            Gestures g; ag->addListener (&g);
            ag->setValueNotifyingHost (0.0f); g = Gestures {}; ag->addListener (&g);
            const auto c = sw->getLocalBounds().toFloat().getCentre();
            sw->mouseDown (mouse (*sw, c)); sw->mouseUp (mouse (*sw, c)); pump();
            check (ag->getValue() > 0.5f && g.begins == 1 && g.ends == 1, "switch: a click turns Auto Gain on as one gesture");
            sw->mouseDown (mouse (*sw, c)); sw->mouseUp (mouse (*sw, c)); pump();
            check (ag->getValue() < 0.5f && g.begins == 2, "switch: the next click turns it off");
            drag (*sw, -20.0f); pump();
            check (ag->getValue() > 0.5f && g.begins == 3, "switch: pushing the lever up selects ON once, the release adds nothing");
            drag (*sw, -20.0f); pump();
            check (ag->getValue() > 0.5f && g.begins == 3, "switch: pushing up again at ON changes nothing");
            drag (*sw, 20.0f); pump();
            check (ag->getValue() < 0.5f && g.begins == 4, "switch: pushing down selects OFF");
            sw->keyPressed (juce::KeyPress (juce::KeyPress::spaceKey)); pump();
            check (ag->getValue() > 0.5f && g.begins == 5, "switch: Space toggles once");
            auto made = sw->createAccessibilityHandler();      // getAccessibilityHandler needs a window peer
            auto* h0 = made.get();
            check (h0 != nullptr, "switch: has an accessibility handler");
            if (auto* h = h0)
                check (h->getRole() == juce::AccessibilityRole::toggleButton && h->getCurrentState().isChecked() && h->getTitle() == "Auto Gain, on",
                       "switch: screen readers get a toggle, checked, \"Auto Gain, on\"");
            ag->setValueNotifyingHost (0.0f); pump();
            if (auto* h = made.get())
                check (! h->getCurrentState().isChecked(), "switch: host automation to off is reflected (no stale state)");
            ag->removeListener (&g);
        }
    }
    // item 2: one A/B key; 100 switches; distinct settings survive; copy/paste
    {
        auto* abKey = findPrefix (ed, "Compare, ");
        check (abKey != nullptr, "A/B: one key, titled with its state");
        auto* pr = p.apvts.getParameter (ids::pr);
        pr->setValueNotifyingHost (pr->convertTo0to1 (30.0f));                      // A = 30
        if (auto* b = dynamic_cast<juce::Button*> (abKey))
        {
            b->triggerClick(); pump();
            check (p.abActive() == 1 && abKey->getTitle() == "Compare, B active, switch to A", "A/B: one click switches to B");
            pr->setValueNotifyingHost (pr->convertTo0to1 (70.0f));                  // B = 70
            b->triggerClick(); pump();
            check (p.abActive() == 0 && std::abs (p.apvts.getRawParameterValue (ids::pr)->load() - 30.0f) < 0.5f, "A/B: back on A, A's value (30) is restored");
            b->triggerClick(); pump();
            check (p.abActive() == 1 && std::abs (p.apvts.getRawParameterValue (ids::pr)->load() - 70.0f) < 0.5f, "A/B: on B, B's edit (70) was kept");
            for (int i = 0; i < 100; ++i) { b->triggerClick(); pump (1); }
            pump();
            check (p.abActive() == 1 && std::abs (p.apvts.getRawParameterValue (ids::pr)->load() - 70.0f) < 0.5f, "A/B: 100 more switches end on B with B's value");
            b->triggerClick(); pump();
            check (p.abActive() == 0 && std::abs (p.apvts.getRawParameterValue (ids::pr)->load() - 30.0f) < 0.5f, "A/B: and A still holds 30");
            const int latency = p.getLatencySamples();
            b->triggerClick(); pump();
            check (p.getLatencySamples() == latency, "A/B: switching does not change the reported latency");
        }
    }
    host.removeChildComponent (&ed);
    std::printf ("%s (%d checks)\n", failures ? "FAIL" : "PASS", checks);
    return failures ? 1 : 0;
}
}

int main (int argc, char** argv)
{
    juce::ScopedJuceInitialiser_GUI init;
    if (argc >= 2 && juce::String (argv[1]) == "--checks") return runChecks();
    if (argc < 2) { std::fprintf (stderr, "usage: AnbuSnapshot out.png [scale] [what] | --checks\n"); return 1; }
    const float scale = argc > 2 ? (float) std::atof (argv[2]) : 2.0f;
    const juce::String what = argc > 3 ? juce::String (argv[3]) : juce::String ("panel");
    AnbuProcessor p;
    p.setPlayConfigDetails (2, 2, 48000, 512);
    p.prepareToPlay (48000, 512);
    if (what != "default") { p.uiScale = 1.0f; p.uiScaleExplicit = true; }
    if (what == "limit")
    {
        p.apvts.getParameter (ids::mode)->setValueNotifyingHost (1.0f);
        p.apvts.getParameter (ids::autoGain)->setValueNotifyingHost (1.0f);
        p.meterGrDb.store (8.0f);
    }
    if (what == "autoon") p.apvts.getParameter (ids::autoGain)->setValueNotifyingHost (1.0f);
    std::unique_ptr<juce::AudioProcessorEditor> ed (p.createEditor());
    if (what != "default") ed->setSize (AnbuEditor::designW, AnbuEditor::designH);
    juce::Component host; host.setBounds (0, 0, 1400, 1400); host.addAndMakeVisible (*ed); host.setVisible (true);
    // let the needle settle and async repaints run
    for (int i = 0; i < 120; ++i) { juce::MessageManager::getInstance()->runDispatchLoopUntil (8); }
    if (what == "menu")
        if (auto* e = dynamic_cast<AnbuEditor*> (ed.get())) e->openPresetMenuForSnapshot();
    if (what == "focus" || what == "clicked")
        if (auto* pr = find (*ed, "Peak Reduction"))
        {
            if (what == "focus") { AnbuEditor::forcedFocusForSnapshot = "Peak Reduction"; pr->repaint(); }
            else { const auto c = pr->getLocalBounds().toFloat().getCentre(); pr->mouseDown (mouse (*pr, c)); pr->mouseUp (mouse (*pr, c)); }
        }
    if (what == "focusswitch") { AnbuEditor::forcedFocusForSnapshot = "Auto Gain"; ed->repaint(); }
    if (what == "slotb")
        if (auto* b = dynamic_cast<juce::Button*> (findPrefix (*ed, "Compare, "))) b->triggerClick();
    for (int i = 0; i < 40; ++i) juce::MessageManager::getInstance()->runDispatchLoopUntil (8);
    auto img = ed->createComponentSnapshot (ed->getLocalBounds(), true, scale);
    juce::File out (juce::File::getCurrentWorkingDirectory().getChildFile (argv[1]));
    out.deleteFile();
    juce::FileOutputStream os (out);
    juce::PNGImageFormat().writeImageToStream (img, os);
    std::printf ("wrote %s (%d x %d; editor %d x %d)\n", out.getFullPathName().toRawUTF8(), img.getWidth(), img.getHeight(), ed->getWidth(), ed->getHeight());
    host.removeChildComponent (ed.get());
    return 0;
}
