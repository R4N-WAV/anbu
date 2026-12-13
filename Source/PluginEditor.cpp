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

// The kit's keyboard-focus cue (CONTROL_BEHAVIOUR_SPEC §5, TOP_BAR_SPEC §5): the bar's 75-degree cut outline,
// 2 px outside the control, ink at 70 %. Drawn only for keyboard focus (a click never takes the focus, so no ring or
// circle is left behind after a click: owner, beta.1 "Clicks leave a highlighted circle"). Black ink on the ivory
// plate, white ink on the oxblood subpanel (the ink that passes contrast there).
void focusCue (juce::Graphics& g, juce::Rectangle<float> r, bool onOxblood)
{
    const auto ink = onOxblood ? juce::Colours::white : juce::Colours::black;
    four::ui::Style::drawCutFrame (g, r.expanded ((float) four::ui::topbar::kFocusOffset),
                                   ink.withAlpha ((float) four::ui::topbar::kFocusOpacity), juce::Colours::transparentBlack, true);
}
constexpr float kOxbloodTop = 690.0f;   // design units: the oxblood subpanel starts here (tools/face/studies3.py)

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
        setMouseClickGrabsKeyboardFocus (false);              // focus (and its cue) is for keyboard use only
        setTitle (param.getName (64));
        setDescription ("Drag up or right to increase; Shift for fine control; double-click resets");
        setBounds (R (k.sprite).expanded (cueRoom).toNearestInt());   // room for the focus cue outside the sprite
        param.addListener (this);
    }
    ~Knob() override { param.removeListener (this); }
    static constexpr float cueRoom = 4.0f;

    void paint (juce::Graphics& g) override
    {
        const auto& img = art.at (anbu::ui::devicePixelsPerUnit (g));
        if (! img.isValid()) return;
        const int n = info.frames;
        const int f = juce::jlimit (0, n - 1, juce::roundToInt (param.getValue() * (float) (n - 1)));
        const float fh = (float) img.getHeight() / (float) n;
        const auto b = getLocalBounds().toFloat().reduced (cueRoom);
        juce::Path clip; clip.addEllipse (b.reduced (1.0f));          // b is the sprite (the component adds room for the cue)
        g.saveState();
        g.reduceClipRegion (clip);
        g.drawImage (img, b.getX(), b.getY(), b.getWidth(), b.getHeight(), 0, juce::roundToInt ((float) f * fh), img.getWidth(), juce::roundToInt (fh));
        g.restoreState();
        if (hasKeyboardFocus (false) || (forcedFocusForSnapshot.isNotEmpty() && forcedFocusForSnapshot == getTitle())) focusCue (g, b, (float) getY() > kOxbloodTop);
    }
    bool hitTest (int x, int y) override { return getLocalBounds().toFloat().getCentre().getDistanceFrom ({ (float) x, (float) y }) <= getWidth() * 0.5f - cueRoom; }

    void mouseDown (const juce::MouseEvent& e) override
    {
        if (e.mods.isPopupMenu()) { hostMenu(); return; }
        if (e.mods.isCommandDown() || e.mods.isCtrlDown()) { resetToDefault(); return; }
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
        te->setMouseClickGrabsKeyboardFocus (true);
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
        setMouseClickGrabsKeyboardFocus (false);              // keyboard-only focus cue (no circle after a click)
        setTitle (name);
        setBounds (R (b.rect).toNearestInt());
        param.addListener (this);
    }
    ~Button() override { param.removeListener (this); }

    bool isOn() const { return pos < 0 ? param.getValue() > 0.5f : juce::roundToInt (param.convertFrom0to1 (param.getValue())) == pos; }
    void paint (juce::Graphics& g) override
    {
        if (isOn()) drawArt (g, down, getLocalBounds().toFloat());
        if (hasKeyboardFocus (false) || (forcedFocusForSnapshot.isNotEmpty() && forcedFocusForSnapshot == getTitle())) focusCue (g, getLocalBounds().toFloat().reduced (6.0f), (float) getY() > kOxbloodTop);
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

// ============================================================================================ toggle switch
// Auto Gain (beta.2): a rendered two-position latching toggle, lever up = ON, down = OFF, with its lamp beside it.
// One hit target. A click toggles once; a deliberate vertical drag (more than 6 px) selects the detent it points to,
// once, and the release then does nothing more; Space / Return toggle (CONTROL_BEHAVIOUR_SPEC §3). Every change is
// one host gesture on the original Boolean; the short lever travel is purely visual and never delays the parameter.
class AnbuEditor::Toggle : public juce::Component, private juce::Timer, private juce::AudioProcessorParameter::Listener
{
public:
    Toggle (AnbuEditor& ed, anbu::ui::ArtLibrary& lib, const FA::Toggle& t, const FA::Button& lamp, juce::RangedAudioParameter& p)
        : editor (ed), art (lib.get (t.strip)), lit (lib.get (lamp.sprite)), info (t), lampInfo (lamp), param (p)
    {
        setWantsKeyboardFocus (true);
        setMouseClickGrabsKeyboardFocus (false);
        setTitle ("Auto Gain");
        setDescription ("Two-position switch: up is on, down is off");
        setBounds (R (t.sprite).toNearestInt());
        shown = target();
        param.addListener (this);
    }
    ~Toggle() override { param.removeListener (this); }

    bool isOn() const { return param.getValue() > 0.5f; }
    void paint (juce::Graphics& g) override
    {
        const auto& img = art.at (anbu::ui::devicePixelsPerUnit (g));
        if (img.isValid())
        {
            const int n = info.frames;
            const int f = juce::jlimit (0, n - 1, juce::roundToInt (shown * (float) (n - 1)));
            const float fh = (float) img.getHeight() / (float) n;
            g.drawImage (img, 0.0f, 0.0f, (float) getWidth(), (float) getHeight(), 0, juce::roundToInt ((float) f * fh), img.getWidth(), juce::roundToInt (fh));
        }
        if (hasKeyboardFocus (false) || (forcedFocusForSnapshot.isNotEmpty() && forcedFocusForSnapshot == getTitle())) focusCue (g, getLocalBounds().toFloat().reduced (2.0f), true);
    }
    void paintLamp (juce::Graphics& g) { if (isOn()) drawArt (g, lit, R (lampInfo.rect)); }

    void mouseDown (const juce::MouseEvent& e) override
    {
        if (e.mods.isPopupMenu())
        {
            if (auto* ctx = editor.getHostContext())
                if (auto menu = ctx->getContextMenuForParameter (&param)) menu->showNativeMenu (editor.getMouseXYRelative());
            pressed = false;
            return;
        }
        pressed = true; dragged = false;
        downY = e.getScreenPosition().toFloat().y;
    }
    void mouseDrag (const juce::MouseEvent& e) override
    {
        if (! pressed || dragged) return;
        const float dy = e.getScreenPosition().toFloat().y - downY;
        if (std::abs (dy) < 6.0f) return;
        dragged = true;                                       // the detent the lever is pushed towards, once
        const bool wantOn = dy < 0.0f;
        if (wantOn != isOn()) set (wantOn);
    }
    void mouseUp (const juce::MouseEvent& e) override
    {
        const bool click = pressed && ! dragged && getLocalBounds().contains (e.getPosition());
        pressed = false;
        if (click) set (! isOn());                            // one click = one change
    }
    bool keyPressed (const juce::KeyPress& k) override
    {
        if (k.getKeyCode() == juce::KeyPress::spaceKey || k.getKeyCode() == juce::KeyPress::returnKey) { set (! isOn()); return true; }
        return false;
    }
    void focusGained (FocusChangeType) override { repaint(); }
    void focusLost (FocusChangeType) override { repaint(); }

    std::unique_ptr<juce::AccessibilityHandler> createAccessibilityHandler() override
    {
        struct Handler : public juce::AccessibilityHandler
        {
            explicit Handler (Toggle& t)
                : juce::AccessibilityHandler (t, juce::AccessibilityRole::toggleButton,
                                              juce::AccessibilityActions().addAction (juce::AccessibilityActionType::press, [&t] { t.set (! t.isOn()); })
                                                                          .addAction (juce::AccessibilityActionType::toggle, [&t] { t.set (! t.isOn()); })),
                  tg (t) {}
            juce::AccessibleState getCurrentState() const override
            {
                auto st = juce::AccessibilityHandler::getCurrentState().withCheckable();
                return tg.isOn() ? st.withChecked() : st;
            }
            juce::String getTitle() const override { return tg.isOn() ? "Auto Gain, on" : "Auto Gain, off"; }
            Toggle& tg;
        };
        return std::make_unique<Handler> (*this);
    }

    void set (bool on)
    {
        param.beginChangeGesture(); param.setValueNotifyingHost (on ? 1.0f : 0.0f); param.endChangeGesture();
    }

private:
    float target() const { return isOn() ? 1.0f : 0.0f; }
    void parameterValueChanged (int, float) override
    {
        juce::MessageManager::callAsync ([sp = juce::Component::SafePointer<Toggle> (this)]
        {
            if (sp == nullptr) return;
            sp->startTimerHz (60);                            // the lever travels over a few frames (visual only)
            if (auto* p = sp->getParentComponent()) p->repaint (R (sp->lampInfo.rect).toNearestInt());
            if (auto* h = sp->getAccessibilityHandler()) h->notifyAccessibilityEvent (juce::AccessibilityEvent::valueChanged);
        });
    }
    void parameterGestureChanged (int, bool) override {}
    void timerCallback() override
    {
        const float t = target(), step = 1.0f / 3.0f;
        shown = std::abs (t - shown) <= step ? t : shown + (t > shown ? step : -step);
        repaint();
        if (shown == t) stopTimer();
    }

    AnbuEditor& editor;
    Art& art;
    Art& lit;
    const FA::Toggle& info;
    const FA::Button& lampInfo;
    juce::RangedAudioParameter& param;
    float shown = 0.0f, downY = 0.0f;
    bool pressed = false, dragged = false;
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
        needle = &lib->get ("needle_png");
        needleShadow = &lib->get ("needle_shadow_png");
        occlusion = &lib->get ("needle_occlusion_png");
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
        for (auto& b : buttons) addAndMakeVisible (*b);
        autoSwitch = std::make_unique<Toggle> (editor, *lib, FA::toggles[0], FA::lamps[2], *ag);
        addAndMakeVisible (*autoSwitch);
        addAndMakeVisible (bar);
        addChildComponent (menu);
        setFocusContainerType (FocusContainerType::keyboardFocusContainer);
    }

    void paint (juce::Graphics& g) override
    {
        drawArt (g, *bg, getLocalBounds().toFloat());
        for (auto& b : buttons) b->paintLamp (g);
        autoSwitch->paintLamp (g);
        // GR meter, all layers rendered in the face's rig (tools/face/assets.py part_meter): the needle's occlusion of the
        // fill (turns with it), its key-light shadow (turns with it but keeps the light's fixed offset), the rendered
        // needle, the pivot dome over its root, then the glass pane over everything
        const auto faceR = R (FA::meterFace);
        g.saveState();
        g.reduceClipRegion (faceR.toNearestInt());
        g.setImageResamplingQuality (juce::Graphics::highResamplingQuality);
        const float a = -FA::span + 2.0f * FA::span * (1.0f - juce::jlimit (-0.3f, 20.6f, needleDb) / 20.0f);
        const float ppu = anbu::ui::devicePixelsPerUnit (g);
        auto place = [&] (Art& art, float dx, float dy, float opacity)
        {
            const auto& img = art.at (ppu);
            if (! img.isValid()) return;
            const auto t = juce::AffineTransform::scale (FA::needleW / (float) img.getWidth(), FA::needleH / (float) img.getHeight())
                               .translated (FA::needleX, FA::needleY)
                               .rotated (a, FA::pivotX, FA::pivotY)
                               .translated (dx, dy);
            g.setOpacity (opacity);
            g.drawImageTransformed (img, t);
            g.setOpacity (1.0f);
        };
        place (*occlusion, 0.0f, 0.0f, FA::occlusionDepth);
        place (*needleShadow, FA::shadowDx, FA::shadowDy, FA::shadowDepth);
        place (*needle, 0.0f, 0.0f, 1.0f);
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
    Art *bg = nullptr, *pivot = nullptr, *glass = nullptr, *needle = nullptr, *needleShadow = nullptr, *occlusion = nullptr;
    std::vector<std::unique_ptr<Knob>> knobs;
    std::vector<std::unique_ptr<Button>> buttons;
    std::unique_ptr<Toggle> autoSwitch;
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
        if (proc.getEngineRevision() < AnbuProcessor::kEngineRevision)
        {
            // a session saved by 2.0.0-beta.1 keeps the beta.1 sound until the user moves it on (never silently)
            m.addSeparator();
            m.addItem ("This session plays the 2.0.0-beta.1 sound", false, false, {});
            m.addItem ("Use the " + juce::String (ANBU_VERSION_STRING) + " sound for this session", [this] { proc.useCurrentEngine(); });
        }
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
    // a saved explicit size is kept exactly (absolute scale: never relabelled or multiplied again); otherwise the new
    // 100 % (the old 80 %), smaller only where the screen's work area needs it
    const bool explicitSize = proc.uiScaleExplicit && proc.uiScale > 0.0f;
    setUiScale (explicitSize ? proc.uiScale : defaultScale(), explicitSize);
    refreshPresetName();
    startTimerHz (60);
}

AnbuEditor::~AnbuEditor() { stopTimer(); }

float AnbuEditor::defaultScale() const
{
    float s = kScaleAt100;
    if (auto* d = juce::Desktop::getInstance().getDisplays().getPrimaryDisplay())
        s = juce::jmin (s, (float) (d->userArea.getHeight() - 140) / (float) designH);
    return juce::jlimit (0.5f, kScaleAt100, s);
}

juce::String AnbuEditor::zoomLabel (float absoluteScale)
{
    const double pct = std::round (absoluteScale / kScaleAt100 * 1000.0) / 10.0;   // one decimal at most: 87.5, 112.5
    return (std::abs (pct - std::round (pct)) < 1e-9 ? juce::String ((int) std::round (pct)) : juce::String (pct, 1)) + " %";
}

void AnbuEditor::setUiScale (float s, bool explicitChoice)
{
    s = juce::jlimit (0.5f, 2.0f, s);
    proc.uiScaleExplicit = explicitChoice;
    lastSetWidth = (float) juce::roundToInt (designW * s);
    setSize (juce::roundToInt (designW * s), juce::roundToInt (designH * s));
}

void AnbuEditor::paint (juce::Graphics& g) { g.fillAll (juce::Colour (0xffe5dcc6)); }

void AnbuEditor::resized()
{
    const float s = (float) getWidth() / (float) designW;
    proc.uiScale = s;
    if (lastSetWidth > 0.0f && std::abs ((float) getWidth() - lastSetWidth) > 1.0f) proc.uiScaleExplicit = true;   // the user resized
    face->setTransform (juce::AffineTransform::scale (s));
    face->setBounds (0, 0, designW, designH);
}

void AnbuEditor::showSettingsMenu()
{
    juce::PopupMenu m;
    m.addSectionHeader ("Window size");
    const float cur = (float) getWidth() / (float) designW;
    // the same physical stops as beta.1 (absolute 0.6 .. 1.5), labelled against the new 100 % (old 80 %)
    for (float abs : { 0.6f, 0.7f, 0.8f, 0.9f, 1.0f, 1.25f, 1.5f })
        m.addItem (zoomLabel (abs), true, std::abs (cur - abs) * designW < 1.0f, [this, abs] { setUiScale (abs, true); });
    m.addSeparator();
    m.addItem ("Reset size (100 %)", [this] { setUiScale (defaultScale(), false); });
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
