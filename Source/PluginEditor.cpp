#include "PluginEditor.h"
#include "FaceAssets.h"
#include "BinaryData.h"
#include "ControlTokens.h"

namespace FA = anbu::face;
namespace CT = four::ui::controls;
using anbu::ui::Art;

// ============================================================================================ art
namespace
{
juce::Image loadImage (const char* name)
{
    int size = 0;
    if (auto* data = BinaryData::getNamedResource (name, size))
        return juce::ImageFileFormat::loadFrom (data, (size_t) size).convertedToFormat (juce::Image::ARGB);
    return {};
}

// area-average downscale (no aliasing of the 2x renders); high-quality upscale otherwise
juce::Image resample (const juce::Image& src, int w, int h)
{
    w = juce::jmax (1, w); h = juce::jmax (1, h);
    if (w >= src.getWidth() && h >= src.getHeight())
        return src.rescaled (w, h, juce::Graphics::highResamplingQuality);
    const int sw = src.getWidth(), sh = src.getHeight();
    const juce::Image::BitmapData in (src, juce::Image::BitmapData::readOnly);
    std::vector<float> tmp ((size_t) (w * sh * 4), 0.0f);
    const double fx = (double) sw / w, fy = (double) sh / h;
    for (int y = 0; y < sh; ++y)
    {
        const auto* row = in.getLinePointer (y);
        for (int x = 0; x < w; ++x)
        {
            const double a0 = x * fx, a1 = (x + 1) * fx;
            float acc[4] = { 0, 0, 0, 0 };
            for (int sx = (int) a0; sx < juce::jmin (sw, (int) std::ceil (a1)); ++sx)
            {
                const double wgt = juce::jmin (a1, (double) sx + 1) - juce::jmax (a0, (double) sx);
                const auto* p = row + sx * in.pixelStride;
                for (int c = 0; c < 4; ++c) acc[c] += (float) wgt * p[c];
            }
            for (int c = 0; c < 4; ++c) tmp[(size_t) ((y * w + x) * 4 + c)] = acc[c] / (float) fx;
        }
    }
    juce::Image out (juce::Image::ARGB, w, h, false, juce::SoftwareImageType());
    juce::Image::BitmapData o (out, juce::Image::BitmapData::writeOnly);
    for (int y = 0; y < h; ++y)
    {
        const double b0 = y * fy, b1 = (y + 1) * fy;
        auto* orow = o.getLinePointer (y);
        for (int x = 0; x < w; ++x)
        {
            float acc[4] = { 0, 0, 0, 0 };
            for (int sy = (int) b0; sy < juce::jmin (sh, (int) std::ceil (b1)); ++sy)
            {
                const double wgt = juce::jmin (b1, (double) sy + 1) - juce::jmax (b0, (double) sy);
                for (int c = 0; c < 4; ++c) acc[c] += (float) wgt * tmp[(size_t) ((sy * w + x) * 4 + c)];
            }
            auto* p = orow + x * o.pixelStride;
            for (int c = 0; c < 4; ++c) p[c] = (juce::uint8) juce::jlimit (0, 255, juce::roundToInt (acc[c] / (float) fy));
        }
    }
    return out;
}

juce::Rectangle<float> R (const FA::Rect& r) { return { (float) r.x, (float) r.y, (float) r.w, (float) r.h }; }
}

const juce::Image& anbu::ui::Art::at (float ppu)
{
    if (! src.isValid()) return src;
    ppu = std::round (ppu * 8.0f) / 8.0f;                                   // a few cached steps, not one per pixel of zoom
    for (size_t i = 0; i < scaled.size(); ++i)
        if (std::abs (scaled[i].first - ppu) < 1.0e-3f)
        {
            if (i > 0) std::rotate (scaled.begin(), scaled.begin() + (std::ptrdiff_t) i, scaled.begin() + (std::ptrdiff_t) i + 1);
            return scaled.front().second;
        }
    const float f = ppu / FA::scale;
    juce::Image img = std::abs (f - 1.0f) < 1.0e-3f ? src
                    : resample (src, juce::roundToInt ((float) src.getWidth() * f), juce::roundToInt ((float) src.getHeight() * f));
    scaled.insert (scaled.begin(), { ppu, img });
    if (scaled.size() > 3) scaled.pop_back();
    return scaled.front().second;
}

anbu::ui::Art& anbu::ui::ArtLibrary::get (const char* name)
{
    auto& slot = items[name];
    if (slot == nullptr) { slot = std::make_unique<Art>(); slot->src = loadImage (name); }
    return *slot;
}

float anbu::ui::devicePixelsPerUnit (juce::Graphics& g)
{
    return juce::jmax (0.25f, g.getInternalContext().getPhysicalPixelScaleFactor());
}

namespace
{
void drawArt (juce::Graphics& g, Art& art, juce::Rectangle<float> dest, float alpha = 1.0f)
{
    if (! art.src.isValid() || alpha <= 0.0f) return;
    const auto& img = art.at (anbu::ui::devicePixelsPerUnit (g));
    g.setOpacity (alpha);
    g.drawImage (img, dest, juce::RectanglePlacement::stretchToFit);
    g.setOpacity (1.0f);
}

// the kit's focus ring: a second outline 2 px outside the control, ink at 70 % (CONTROL_BEHAVIOUR_SPEC §5)
void focusRing (juce::Graphics& g, juce::Rectangle<float> r, bool round)
{
    g.setColour (juce::Colours::black.withAlpha (0.7f));
    const auto o = r.expanded (2.0f);
    if (round) g.drawEllipse (o, 1.0f); else g.drawRoundedRectangle (o, 4.0f, 1.0f);
}

juce::String normaliseTyped (juce::String t)
{
    t = t.replace (juce::CharPointer_UTF8 ("\xe2\x88\x92"), "-").trim();
    const bool kilo = t.containsIgnoreCase ("k");
    auto num = t.retainCharacters ("-+0123456789.");
    if (kilo) num = juce::String (num.getDoubleValue() * 1000.0);
    return num;
}
}

// ============================================================================================ knob
// Continuous control per CONTROL_BEHAVIOUR_SPEC v1.0.1: drag up/right, 250 px = full range, Shift = 0.1x,
// double-click or Ctrl/Cmd+click = default, wheel 1 % (Shift 0.1 %), arrows 1 %, PgUp/PgDn 10 %, Home/Delete =
// default, Return = typed entry, right-click = the host's parameter menu, 6 px centre detent on bipolar controls.
class AnbuEditor::Knob : public juce::Component, private juce::Timer, private juce::AudioProcessorParameter::Listener
{
public:
    Knob (AnbuEditor& ed, anbu::ui::ArtLibrary& lib, const FA::Knob& k, juce::RangedAudioParameter& p, bool bipolar)
        : editor (ed), art (lib.get (k.strip)), info (k), param (p), bip (bipolar)
    {
        setWantsKeyboardFocus (true);
        setTitle (param.getName (64));
        setDescription ("Drag up or right to increase; Shift for fine control; double-click resets");
        setBounds (R (k.sprite).toNearestInt());
        param.addListener (this);
    }
    ~Knob() override { param.removeListener (this); }

    void paint (juce::Graphics& g) override
    {
        const auto& img = art.at (anbu::ui::devicePixelsPerUnit (g));
        if (! img.isValid()) return;
        const int n = info.frames;
        const int f = juce::jlimit (0, n - 1, juce::roundToInt (param.getValue() * (float) (n - 1)));
        const float fh = (float) img.getHeight() / (float) n;
        const auto b = getLocalBounds().toFloat();
        juce::Path clip; clip.addEllipse (b.reduced (1.0f));
        g.saveState();
        g.reduceClipRegion (clip);
        g.drawImage (img, b.getX(), b.getY(), b.getWidth(), b.getHeight(), 0, juce::roundToInt ((float) f * fh), img.getWidth(), juce::roundToInt (fh));
        g.restoreState();
        if (hasKeyboardFocus (false)) focusRing (g, b.reduced (1.0f), true);
    }
    bool hitTest (int x, int y) override { return getLocalBounds().toFloat().getCentre().getDistanceFrom ({ (float) x, (float) y }) <= getWidth() * 0.5f; }

    void mouseDown (const juce::MouseEvent& e) override
    {
        if (e.mods.isPopupMenu()) { hostMenu(); return; }
        if (e.mods.isCommandDown() || e.mods.isCtrlDown()) { resetToDefault(); return; }
        grabKeyboardFocus();
        param.beginChangeGesture(); dragging = true;
        last = e.getScreenPosition().toFloat();
        rawPx = (param.getValue() - def()) * (float) CT::kDragFullTravelPx;
        detentPx = rawPx;
    }
    void mouseDrag (const juce::MouseEvent& e) override
    {
        if (! dragging) return;
        const auto p = e.getScreenPosition().toFloat();
        float d = (p.x - last.x) - (p.y - last.y);            // up or right increases
        last = p;
        if (e.mods.isShiftDown()) { d *= (float) CT::kFineFactor; detentPx += d; rawPx = detentPx; }
        else
        {
            rawPx += d;
            // bipolar: hold the default inside a 6 px window while dragging through it
            const float w = bip ? (float) CT::kDetentWidthPx : 0.0f;
            detentPx = std::abs (rawPx) <= w * 0.5f ? 0.0f : rawPx - std::copysign (w * 0.5f, rawPx);
        }
        setNorm (def() + detentPx / (float) CT::kDragFullTravelPx);
    }
    void mouseUp (const juce::MouseEvent&) override { if (dragging) { param.endChangeGesture(); dragging = false; } }
    void mouseDoubleClick (const juce::MouseEvent& e) override { if (! e.mods.isPopupMenu()) resetToDefault(); }
    void mouseWheelMove (const juce::MouseEvent& e, const juce::MouseWheelDetails& w) override
    {
        const float dir = (w.deltaY != 0.0f ? w.deltaY : -w.deltaX) * (w.isReversed ? -1.0f : 1.0f);
        if (dir == 0.0f) return;
        if (! wheelGesture) { param.beginChangeGesture(); wheelGesture = true; }
        const float step = (float) (e.mods.isShiftDown() ? CT::kWheelFinePerNotch : CT::kWheelPerNotch);
        setNorm (param.getValue() + (dir > 0 ? step : -step));
        startTimer ((int) CT::kWheelGestureIdleMs);           // the burst ends after 400 ms without a notch
    }
    bool keyPressed (const juce::KeyPress& k) override
    {
        const bool fine = k.getModifiers().isShiftDown();
        const float step = (float) (fine ? CT::kKeyFineStep : CT::kKeyStep);
        auto nudge = [&] (float d) { param.beginChangeGesture(); setNorm (param.getValue() + d); param.endChangeGesture(); return true; };
        const int c = k.getKeyCode();
        if (c == juce::KeyPress::upKey || c == juce::KeyPress::rightKey) return nudge (step);
        if (c == juce::KeyPress::downKey || c == juce::KeyPress::leftKey) return nudge (-step);
        if (c == juce::KeyPress::pageUpKey) return nudge ((float) CT::kKeyPageStep);
        if (c == juce::KeyPress::pageDownKey) return nudge (-(float) CT::kKeyPageStep);
        if (c == juce::KeyPress::homeKey || c == juce::KeyPress::deleteKey || c == juce::KeyPress::backspaceKey) { resetToDefault(); return true; }
        if (c == juce::KeyPress::returnKey) { typedEntry(); return true; }
        return false;
    }
    void focusGained (FocusChangeType) override { repaint(); }
    void focusLost (FocusChangeType) override { repaint(); }

private:
    float def() const { return param.getDefaultValue(); }
    void setNorm (float v)
    {
        v = juce::jlimit (0.0f, 1.0f, v);
        const float snapped = param.convertTo0to1 (param.convertFrom0to1 (v));   // whole-number steps
        if (std::abs (snapped - param.getValue()) > 1.0e-7f) param.setValueNotifyingHost (snapped);
    }
    void resetToDefault() { param.beginChangeGesture(); param.setValueNotifyingHost (def()); param.endChangeGesture(); }
    void timerCallback() override { stopTimer(); if (wheelGesture) { param.endChangeGesture(); wheelGesture = false; } }
    void parameterValueChanged (int, float) override { juce::MessageManager::callAsync ([sp = juce::Component::SafePointer<Knob> (this)] { if (sp) sp->repaint(); }); }
    void parameterGestureChanged (int, bool) override {}
    void hostMenu()
    {
        if (auto* ctx = editor.getHostContext())
            if (auto menu = ctx->getContextMenuForParameter (&param))
                menu->showNativeMenu (editor.getMouseXYRelative());
    }
    void typedEntry()
    {
        auto* te = new juce::TextEditor();
        te->setText (param.getCurrentValueAsText().replace (juce::CharPointer_UTF8 ("\xe2\x88\x92"), "-"), false);
        te->setJustification (juce::Justification::centred);
        te->setSelectAllWhenFocused (true);
        te->setBounds (getBounds().withSizeKeepingCentre (64, 22));
        te->setColour (juce::TextEditor::backgroundColourId, juce::Colour (0xffefe6cf));
        te->setColour (juce::TextEditor::textColourId, juce::Colour (0xff201814));
        te->setColour (juce::TextEditor::outlineColourId, juce::Colours::black.withAlpha (0.7f));
        auto* parent = getParentComponent();
        parent->addAndMakeVisible (te);
        juce::Component::SafePointer<Knob> self (this);
        auto finish = [te, this, parent, self] (bool accept)
        {
            if (accept)
            {
                const float v = param.getValueForText (normaliseTyped (te->getText()));
                param.beginChangeGesture(); setNorm (v); param.endChangeGesture();
            }
            juce::MessageManager::callAsync ([te, parent, sp = self]
            {
                parent->removeChildComponent (te); delete te;
                if (sp) sp->grabKeyboardFocus();
            });
        };
        te->onReturnKey = [finish] { finish (true); };
        te->onEscapeKey = [finish] { finish (false); };
        te->onFocusLost = [finish] { finish (true); };
        te->grabKeyboardFocus();
    }

    AnbuEditor& editor;
    Art& art;
    const FA::Knob& info;
    juce::RangedAudioParameter& param;
    bool bip, dragging = false, wheelGesture = false;
    juce::Point<float> last;
    float rawPx = 0.0f, detentPx = 0.0f;
};

// ============================================================================================ push buttons
// Latching buttons (CONTROL_BEHAVIOUR_SPEC §3): a click is the action; Space / Return when focused; right-click =
// the host's parameter menu. Compress and Limit are the two positions of the Mode parameter; Auto Gain toggles.
class AnbuEditor::Button : public juce::Component, private juce::AudioProcessorParameter::Listener
{
public:
    Button (AnbuEditor& ed, anbu::ui::ArtLibrary& lib, const FA::Button& b, const FA::Button& lamp, juce::RangedAudioParameter& p, int position, const juce::String& name)
        : editor (ed), down (lib.get (b.sprite)), lit (lib.get (lamp.sprite)), info (b), lampInfo (lamp), param (p), pos (position)
    {
        setWantsKeyboardFocus (true);
        setTitle (name);
        setBounds (R (b.rect).toNearestInt());
        param.addListener (this);
    }
    ~Button() override { param.removeListener (this); }

    bool isOn() const { return pos < 0 ? param.getValue() > 0.5f : juce::roundToInt (param.convertFrom0to1 (param.getValue())) == pos; }
    void paint (juce::Graphics& g) override
    {
        if (isOn()) drawArt (g, down, getLocalBounds().toFloat());
        if (hasKeyboardFocus (false)) focusRing (g, getLocalBounds().toFloat().reduced (2.0f), true);
    }
    // the lamp is outside this component's bounds: the face draws it
    void paintLamp (juce::Graphics& g) { if (isOn()) drawArt (g, lit, R (lampInfo.rect)); }
    bool hitTest (int x, int y) override { return getLocalBounds().toFloat().getCentre().getDistanceFrom ({ (float) x, (float) y }) <= getWidth() * 0.5f; }
    void mouseDown (const juce::MouseEvent& e) override
    {
        if (e.mods.isPopupMenu())
        {
            if (auto* ctx = editor.getHostContext())
                if (auto menu = ctx->getContextMenuForParameter (&param)) menu->showNativeMenu (editor.getMouseXYRelative());
            return;
        }
        activate();
    }
    bool keyPressed (const juce::KeyPress& k) override
    {
        if (k.getKeyCode() == juce::KeyPress::spaceKey || k.getKeyCode() == juce::KeyPress::returnKey) { activate(); return true; }
        return false;
    }
    void focusGained (FocusChangeType) override { repaint(); }
    void focusLost (FocusChangeType) override { repaint(); }

private:
    void activate()
    {
        const float v = pos < 0 ? (param.getValue() > 0.5f ? 0.0f : 1.0f) : param.convertTo0to1 ((float) pos);
        param.beginChangeGesture(); param.setValueNotifyingHost (v); param.endChangeGesture();
    }
    void parameterValueChanged (int, float) override
    {
        juce::MessageManager::callAsync ([sp = juce::Component::SafePointer<Button> (this)] { if (sp) { sp->repaint(); if (auto* p = sp->getParentComponent()) p->repaint(); } });
    }
    void parameterGestureChanged (int, bool) override {}

    AnbuEditor& editor;
    Art& down;
    Art& lit;
    const FA::Button& info;
    const FA::Button& lampInfo;
    juce::RangedAudioParameter& param;
    int pos;
};

// ============================================================================================ the face
class AnbuEditor::Face : public juce::Component
{
public:
    explicit Face (AnbuEditor& ed) : editor (ed), proc (ed.proc)
    {
        setSize (designW, designH);
        bg = &lib->get ("bg_jpg");
        pivot = &lib->get ("pivot_png");
        glass = &lib->get ("glass_png");
        auto& ap = proc.apvts;
        for (const auto& k : FA::knobs)
        {
            const juce::String id (k.id);
            auto* p = ap.getParameter (k.param);
            knobs.push_back (std::make_unique<Knob> (editor, *lib, k, *p, id == "input" || id == "output"));
            addAndMakeVisible (*knobs.back());
        }
        auto* mode = ap.getParameter (ids::mode);
        auto* ag = ap.getParameter (ids::autoGain);
        buttons.push_back (std::make_unique<Button> (editor, *lib, FA::buttons[0], FA::lamps[0], *mode, 0, "Compress"));
        buttons.push_back (std::make_unique<Button> (editor, *lib, FA::buttons[1], FA::lamps[1], *mode, 1, "Limit"));
        buttons.push_back (std::make_unique<Button> (editor, *lib, FA::buttons[2], FA::lamps[2], *ag, -1, "Auto Gain"));
        for (auto& b : buttons) addAndMakeVisible (*b);
        addAndMakeVisible (bar);
        addChildComponent (menu);
        setFocusContainerType (FocusContainerType::keyboardFocusContainer);
    }

    void paint (juce::Graphics& g) override
    {
        drawArt (g, *bg, getLocalBounds().toFloat());
        for (auto& b : buttons) b->paintLamp (g);
        // GR needle (live), its soft shadow on the dial, then the pivot cover and the glass over it
        const auto faceR = R (FA::meterFace);
        g.saveState();
        g.reduceClipRegion (faceR.toNearestInt());
        const float a = -FA::span + 2.0f * FA::span * (1.0f - juce::jlimit (-0.3f, 20.6f, needleDb) / 20.0f);
        const auto rot = juce::AffineTransform::rotation (a, FA::pivotX, FA::pivotY);
        juce::Path nd;
        nd.startNewSubPath (FA::pivotX, FA::pivotY - 6.0f); nd.lineTo (FA::pivotX, FA::pivotY - FA::scaleRadius - 6.0f);
        g.setColour (juce::Colours::black.withAlpha (0.10f));
        g.strokePath (nd, juce::PathStrokeType (3.2f, juce::PathStrokeType::curved, juce::PathStrokeType::rounded), rot.translated (3.5f, 3.5f));
        g.setColour (juce::Colours::black.withAlpha (0.16f));
        g.strokePath (nd, juce::PathStrokeType (1.8f, juce::PathStrokeType::curved, juce::PathStrokeType::rounded), rot.translated (2.5f, 2.5f));
        g.setColour (juce::Colour (0xff141010));
        g.strokePath (nd, juce::PathStrokeType (1.1f, juce::PathStrokeType::curved, juce::PathStrokeType::rounded), rot);
        g.restoreState();
        drawArt (g, *pivot, R (FA::pivotRect));
        drawArt (g, *glass, faceR);
    }

    void resized() override
    {
        const int h = bar.getHeightForWidth (getWidth());
        bar.setBounds (0, 0, getWidth(), h);
    }

    void tick()
    {
        // VU-like ballistics, about 300 ms rise with a slight overshoot (as in 1.0)
        const float target = juce::jlimit (0.0f, 20.0f, proc.meterGrDb.load());
        const float w = juce::MathConstants<float>::twoPi * 2.1f, z = 0.78f, dt = 1.0f / 240.0f;
        for (int k = 0; k < 4; ++k)
        {
            const float acc = w * w * (target - needleDb) - 2.0f * z * w * needleVel;
            needleVel += acc * dt; needleDb += needleVel * dt;
        }
        if (std::abs (needleDb - drawnDb) > 0.01f) { drawnDb = needleDb; repaint (R (FA::meterFace).expanded (2.0f).toNearestInt()); }
    }

    four::ui::TopBar bar;
    four::ui::PresetMenu menu;

private:
    AnbuEditor& editor;
    AnbuProcessor& proc;
    juce::SharedResourcePointer<anbu::ui::ArtLibrary> lib;
    Art *bg = nullptr, *pivot = nullptr, *glass = nullptr;
    std::vector<std::unique_ptr<Knob>> knobs;
    std::vector<std::unique_ptr<Button>> buttons;
    float needleDb = 0.0f, needleVel = 0.0f, drawnDb = -1.0f;
};

// ============================================================================================ editor
AnbuEditor::AnbuEditor (AnbuProcessor& p) : juce::AudioProcessorEditor (p), proc (p)
{
    face = std::make_unique<Face> (*this);
    addAndMakeVisible (*face);
    auto& bar = face->bar;
    // ink chosen by measurement over the bar zone (TOP_BAR_SPEC §6.3); the ivory plate takes the dark ink
    four::ui::InkMode ink = four::ui::InkMode::dark;
    {
        auto bgImg = loadImage ("bg_jpg");
        if (bgImg.isValid())
        {
            const int zone = juce::roundToInt ((float) bar.getHeightForWidth (designW) * FA::scale);
            four::ui::TopBar::chooseInkMode (bgImg.getClippedImage ({ 0, 0, bgImg.getWidth(), zone }), ink);
        }
    }
    bar.setInkMode (ink);
    face->menu.setInkMode (ink);
    bar.setPlateBase (juce::Colour (0xffebe3cf));
    bar.setProductName ("ANBU");
    bar.setMarkImages (loadImage ("mark_4_white_png"), loadImage ("mark_4_black_png"));   // supplied by the owner (private); empty until then
    if (auto* byp = dynamic_cast<juce::RangedAudioParameter*> (proc.apvts.getParameter (ids::bypass)))
        bar.attachBypassParameter (*byp);
    auto& pm = proc.presets;
    bar.onPrevPreset = [this, &pm] { pm.step (-1); refreshPresetName(); };
    bar.onNextPreset = [this, &pm] { pm.step (1); refreshPresetName(); };
    bar.onOpenPresetMenu = [this] { openPresetMenu(); };
    bar.onSavePreset = [this, &pm]
    {
        askForName ("Save preset", pm.currentIsUser() ? pm.currentName() : juce::String(), [this, &pm] (const juce::String& n)
        { juce::String err; if (! pm.saveUser (n, err)) juce::AlertWindow::showMessageBoxAsync (juce::MessageBoxIconType::WarningIcon, "Save preset", err); refreshPresetName(); });
    };
    bar.onRevertPreset = [this, &pm]
    {
        const int i = pm.currentListIndex();
        if (i >= 0) pm.load (pm.all()[(size_t) i]);
        refreshPresetName();
    };
    bar.onSelectSlot = [this] (int slot) { proc.abSelect (slot); face->bar.setActiveSlot (proc.abActive()); refreshPresetName(); };
    bar.onCopySlot = [this] { proc.abCopy(); face->bar.setPasteEnabled (proc.abCanPaste()); };
    bar.onPasteSlot = [this] { proc.abPaste(); refreshPresetName(); };
    bar.onSettings = [this] { showSettingsMenu(); };
    bar.onMenu = [this]
    {
        juce::PopupMenu m;
        m.addItem ("Show the preset folder", [] { auto f = anbu::PresetManager::userFolder(); f.createDirectory(); f.revealToUser(); });
        m.addSeparator();
        m.addItem ("Anbu " + juce::String (ANBU_VERSION_STRING) + " by 4 Audio", false, false, {});
        m.showMenuAsync (juce::PopupMenu::Options().withTargetComponent (&face->bar));
    };
    bar.setActiveSlot (proc.abActive());
    bar.setPasteEnabled (proc.abCanPaste());

    auto& menu = face->menu;
    menu.onLoad = [this] (const juce::String& name) { loadPresetNamed (name); };
    menu.onSaveAs = [this] { face->bar.onSavePreset(); };
    menu.onRename = [this, &pm]
    {
        const int i = pm.currentListIndex();
        if (i < 0 || pm.all()[(size_t) i].factory) return;
        const auto pr = pm.all()[(size_t) i];
        askForName ("Rename preset", pr.name, [this, &pm, pr] (const juce::String& n)
        { juce::String err; if (! pm.renameUser (pr, n, err)) juce::AlertWindow::showMessageBoxAsync (juce::MessageBoxIconType::WarningIcon, "Rename preset", err); refreshPresetName(); });
    };
    menu.onDelete = [this, &pm]
    {
        const int i = pm.currentListIndex();
        if (i < 0 || pm.all()[(size_t) i].factory) return;
        const auto pr = pm.all()[(size_t) i];
        juce::AlertWindow::showOkCancelBox (juce::MessageBoxIconType::QuestionIcon, "Delete preset", "Delete \"" + pr.name + "\"?", "Delete", "Cancel", this,
            juce::ModalCallbackFunction::create ([this, &pm, pr] (int r) { if (r == 1) pm.deleteUser (pr); refreshPresetName(); }));
    };
    menu.onShowFolder = [] { auto f = anbu::PresetManager::userFolder(); f.createDirectory(); f.revealToUser(); };

    // size: the 520 x 1240 strip, scaled to the screen it opens on (remembered per instance)
    constrainer = std::make_unique<juce::ComponentBoundsConstrainer>();
    constrainer->setFixedAspectRatio ((double) designW / designH);
    constrainer->setSizeLimits (juce::roundToInt (designW * 0.5f), juce::roundToInt (designH * 0.5f), designW * 2, designH * 2);
    setConstrainer (constrainer.get());
    setResizable (true, true);
    float s = proc.uiScale;
    if (s <= 0.0f)
    {
        s = 1.0f;
        if (auto* d = juce::Desktop::getInstance().getDisplays().getPrimaryDisplay())
            s = juce::jlimit (0.5f, 1.0f, (float) (d->userArea.getHeight() - 140) / (float) designH);
    }
    setUiScale (s);
    refreshPresetName();
    startTimerHz (60);
}

AnbuEditor::~AnbuEditor() { stopTimer(); }

void AnbuEditor::setUiScale (float s)
{
    s = juce::jlimit (0.5f, 2.0f, s);
    setSize (juce::roundToInt (designW * s), juce::roundToInt (designH * s));
}

void AnbuEditor::paint (juce::Graphics& g) { g.fillAll (juce::Colour (0xffe5dcc6)); }

void AnbuEditor::resized()
{
    const float s = (float) getWidth() / (float) designW;
    proc.uiScale = s;
    face->setTransform (juce::AffineTransform::scale (s));
    face->setBounds (0, 0, designW, designH);
}

void AnbuEditor::showSettingsMenu()
{
    juce::PopupMenu m;
    m.addSectionHeader ("Window size");
    const float cur = (float) getWidth() / (float) designW;
    for (auto pct : { 60, 70, 80, 90, 100, 125, 150 })
        m.addItem (juce::String (pct) + " %", true, std::abs (cur * 100.0f - (float) pct) < 1.0f, [this, pct] { setUiScale ((float) pct / 100.0f); });
    m.showMenuAsync (juce::PopupMenu::Options().withTargetComponent (&face->bar));
}

void AnbuEditor::refreshPresetName()
{
    auto& pm = proc.presets;
    const auto name = pm.currentName();
    const bool edited = pm.isModified();
    if (name != shownPreset || edited != shownEdited)
    {
        shownPreset = name; shownEdited = edited;
        face->bar.setPresetName (name.isEmpty() ? juce::String ("No preset") : name, edited);
        face->menu.setCurrent (name, edited);
    }
}

void AnbuEditor::openPresetMenu()
{
    auto& pm = proc.presets;
    pm.rescan();
    std::vector<four::ui::PresetInfo> list;
    juce::StringArray cats;
    for (const auto& p : pm.all())
    {
        list.push_back ({ p.name, p.factory ? (p.category.isEmpty() ? juce::String ("Default") : p.category) : (p.category.isEmpty() ? juce::String ("User") : p.category), p.factory, false });
        if (p.factory) cats.addIfNotAlreadyThere (p.category.isEmpty() ? juce::String ("Default") : p.category);
    }
    face->menu.setPresets (std::move (list), cats);
    face->menu.setCurrent (pm.currentName(), pm.isModified());
    face->menu.showIn (*face);
}

void AnbuEditor::loadPresetNamed (const juce::String& name)
{
    for (const auto& p : proc.presets.all())
        if (p.name == name) { proc.presets.load (p); break; }
    refreshPresetName();
}

void AnbuEditor::askForName (const juce::String& title, const juce::String& initial, std::function<void (const juce::String&)> done)
{
    prompt = std::make_unique<juce::AlertWindow> (title, "Name:", juce::MessageBoxIconType::NoIcon, this);
    prompt->addTextEditor ("name", initial);
    prompt->addButton ("OK", 1, juce::KeyPress (juce::KeyPress::returnKey));
    prompt->addButton ("Cancel", 0, juce::KeyPress (juce::KeyPress::escapeKey));
    juce::Component::SafePointer<AnbuEditor> self (this);
    prompt->enterModalState (true, juce::ModalCallbackFunction::create ([this, done, self] (int r)
    {
        const auto n = prompt != nullptr ? prompt->getTextEditorContents ("name") : juce::String();
        if (r == 1 && n.trim().isNotEmpty()) done (n);
        juce::MessageManager::callAsync ([sp = self] { if (sp) sp->prompt.reset(); });
    }), false);
}

void AnbuEditor::timerCallback()
{
    face->tick();
    if (++ticks % 15 == 0) refreshPresetName();          // the edited mark, 4 times a second
}
