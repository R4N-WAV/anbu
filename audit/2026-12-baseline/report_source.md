---
title: Anbu — Baseline engineering brief
subtitle: R4N · optical leveller with colour stage · audited commit e57fd34 (claude/clever-knuth-7syfzn) · source version 1.0.0 · PDF r1 · 2026-12-11
status: PARTIAL — no DAW capture, no Windows/macOS run, no listening verdict
footer: Anbu_Baseline_1.0.0_e57fd34 · R4N plugin baseline audit
---

## Producer summary (one page)

**What it is.** Anbu is a stereo VST3/AU insert compressor for vocals: an opto-style levelling amplifier with a *Color* fader that adds a console tone curve and harmonics. Default settings: Peak Reduction 40, Color 25 %, 4× oversampling, Compress mode.

**Where the sound comes from.** All sound-making DSP is project code in two header files (`Source/DSP/AnbuCore.h`, `AutoGain.h`). JUCE only hosts it, oversamples it and smooths the knobs. The "optical" behaviour is not a physical model of a light-dependent resistor. It is a **behavioural model whose ~90 constants were curve-fitted to the developer's renders of two commercial plug-ins** (header of `AnbuConstants.h`: *"Fitted to renders of the master test file through UADx LA-2A Grey and Lindell 80"*). The fitting script (`gen_consts.py`) and its data (`fit6_E_final.json`) are **not in the repository**, so the fit cannot be reproduced or extended from the repo.

**What I verified on this build (Linux, same source):**

- The built-in 116-check robustness suite passes: sample rates, block sizes, latency, bit-exact bypass, auto gain, presets, state and automation.
- pluginval strictness 5 passes.
- Bypass and Mix 0 are bit-exact delayed copies of the input.
- CPU use is 8.8 % of one core at 48 kHz with 4× oversampling.
- Compression at Peak Reduction 40 starts at about −24 dBFS (1 kHz sine) and reaches about 18.7 dB of gain reduction at 0 dBFS.
- Release is two-stage. It drops from 21 dB to about 3 dB in 0.5 s, then holds about 2 dB for several seconds.

**Main findings.**

| Area | Finding | Severity | Recommendation |
|---|---|---|---|
| Engine | Coherent, tested, light on CPU. The character comes from three places: the fitted opto envelope (three-stage attack/release with level-dependent release), a gain-dependent HF bell, and the always-on output-stage polynomial. | – | **Keep.** Tune only after a listening test. |
| Engine | "Neutral" is not flat. At PR 0, Color 0 and Oversampling Off a fixed bell gives **+1.07 dB at 12 kHz**, and the output stage adds **H2 ≈ −53 dB** at −12 dBFS. | Low | Decide whether this is wanted character or should be removable. Document it. |
| Engine | The fit pipeline is missing from the repo, so a retune can't reproduce the current constants. | Medium | Before any DSP rework, commit `gen_consts.py`, the fit JSON and the reference test file (or record where they live). |
| Naming | Code comments name third-party products ("LA-2A Grey", "Lindell 80"). The product name is not derived from them. | Low (legal hygiene) | Keep these names out of marketing and the UI. A rename must preserve the IDs on the rename page. |
| UI | The rendered "hardware" panel is resizable from 700×490 to 1600×1120 and captured cleanly in the editor harness. It has not been seen in a DAW in this audit. | – | Keep; capture in FL Studio to complete. |

**Report status: PARTIAL.** The UI was captured in the project's own headless editor harness, not in a DAW. Nothing was run on Windows or macOS. No listening verdict was produced; sound approval is Ranuj's.

<div class="pagebreak"></div>

## 1. Identity and version ledger

| Item | Value | Source |
|---|---|---|
| Public name / descriptor | Anbu (அன்பு) — "Optical leveler with a console colour stage, made for vocals" | release manifest `r4n-manifest.json` (v1.0.0); `INSTALL.md` |
| Maker | R4N (`COMPANY_NAME "R4N"`) | `CMakeLists.txt:60` |
| Internal project / targets | CMake project `Anbu`; targets `Anbu` (VST3, + AU on Mac), `AnbuRender`, `AnbuStress`, `AnbuSnapshot` | `CMakeLists.txt` |
| Repo / branch / commit | R4N-WAV/anbu · `claude/clever-knuth-7syfzn` · **e57fd34** (2026-12-06) | `git log` |
| Dirty state | Clean. Exported with `git archive`, no local edits. | audit procedure |
| Source vs release commit | The v1.0.0 release was built from **497f1d2**. e57fd34 differs from it only in `.github/` (release tooling: 3 files, no source change). | `git diff --stat 497f1d2 e57fd34` |
| Audit date | 2026-12-11 | – |
| Formats | VST3 (Windows, Mac), AU (Mac only) | `CMakeLists.txt:47-50` |
| OS / arch tested here | Linux x86_64 (Ubuntu 24.04 container), GCC, JUCE 8.0.8, Release | this audit |
| Host tested here | pluginval 1.0.4 (in-process, headless); project harnesses AnbuStress / AnbuRender / AnbuSnapshot. **No DAW.** | `out/anbu/*.log` |
| Source-declared version | 1.0.0 | `CMakeLists.txt:10` `project(Anbu VERSION 1.0.0)` |
| Built binary version (this audit) | 1.0.0 (Linux `Anbu.vst3/Contents/Resources/moduleinfo.json`) | local build |
| Published binary version | 1.0.0. Windows moduleinfo says 1.0.0, buildId `r4n.anbu@1.0.0+497f1d2aaf20.fc87427e1c60`. An older `latest` release has the same bytes and target. | GitHub releases, manifest |
| Installed / tested in FL Studio | **Unknown.** No access to the user machine. | – |
| Engine revision | Untracked. The code says "Anbu v1"; the constants come from "fit6_E_final" (fit 6, variant E). | `AnbuCore.h:1`, `AnbuConstants.h:1` |
| UI / design number | **Untracked.** History mentions "Preview B hardware panel" (2a63ce0) and "Rendered 3D hardware panel" (78e4dbe). | git history |
| Baseline screenshot ID (audit reference) | ANBU-B1-panel / -analyser / -out / -clean. Newly assigned here; not historical evidence. | this audit |
| PDF revision | r1 | – |

**Discrepancies.** The v1.0.0 tag points at 497f1d2, while the newest branch is e57fd34. The audio code is identical between them. The README was deleted (bd968b5); `INSTALL.md` serves as the user documentation.

## 2. What the musician does

**Purpose.** A stereo (or mono) insert that levels a vocal like an opto compressor and thickens it with harmonics. Input = track audio; output = processed audio, same channel count.

**Example, load to render (FL Studio, Windows).**
1. Run `Anbu-1.0.0-Windows-x64-Setup.exe`. It installs to `C:\Program Files\Common Files\VST3\Anbu.vst3`.
2. In FL Studio, rescan plugins and insert **R4N › Anbu** on the vocal mixer track.
3. Choose the preset **Vocals › Lead Vocal – Smooth** (PR 24, Color 25, Output +4).
4. Raise Peak Reduction until the GR needle swings 3–6 dB on loud phrases.
5. Optionally turn Auto Gain on to compare at equal loudness.
6. Render. The reported latency is compensated by the host (4× low-latency setting = 4 samples at 48 kHz, as measured here).

**Controls (all automatable; parameter IDs in brackets).** *Intended* comes from `INSTALL.md`; *implemented* from `PluginProcessor.cpp:6-35`; *exercised* means it was driven in this audit through AnbuStress, AnbuRender or the snapshot harness.

| Control [ID] | Range / unit | Default | Exercised |
|---|---|---|---|
| Peak Reduction [`peakReduction`] | 0–100, step 1 | 40 | yes (curves below) |
| Color [`color`] | 0–100 %, step 1 | 25 | yes (harmonics) |
| Input [`inputGain`] / Output [`outputGain`] | −24…+24 dB, step 1 | 0 / 0 | stress suite |
| Mix [`mix`] | 0–100 % | 100 | yes (Mix 0 bit-exact) |
| Mode [`mode`] | Compress / Limit | Compress | yes |
| Noise [`noiseOn`], Noise Level [`noiseLevel`] | on/off; −120…−60 dB | off; −96 | stress suite |
| Oversampling [`oversampling`] | Off / 2× / 4× / 8× | 4× | yes |
| OS Phase [`osPhase`] | Low Latency (IIR) / Linear (FIR) | Low Latency | stress suite |
| Bypass [`bypass`] (host bypass parameter) | on/off, 20 ms crossfade | off | yes |
| Auto Gain [`autoGain`] | on/off, BS.1770 loudness match | off | stress suite |

**Presets.** 33 factory presets in 5 categories (Vocals, Instruments, Mix & Master, Color, Creative), compiled into the plugin (`Presets.cpp:21-53`). User presets are `*.anbupreset` XML files in `Documents/R4N/Anbu/Presets`; sub-folders become categories. A preset stores only the sound parameters (PR, Color, In, Out, Mix, Mode, Noise, Noise Level), not OS, Phase, Auto Gain or Bypass. MIDI: none. Routing: main stereo or mono in = out. There is no sidechain input.

**Save/recall.** The APVTS state is saved as XML with root tag `ANBU`, plus the `meterOut` UI flag and the current preset name (`PluginProcessor.cpp:323-338`). A state round trip and garbage-state rejection pass in AnbuStress.

## 3. What it was built on

| Layer | What | Version / licence | Evidence |
|---|---|---|---|
| Language | C++17 | – | `CMakeLists.txt:12` |
| Plugin framework / SDK | JUCE (VST3 SDK bundled; AU on Mac) | 8.0.8, FetchContent; AGPLv3 / commercial | `CMakeLists.txt:24-31` |
| Build | CMake ≥ 3.22; CI: VS 2022 (Win), Xcode (Mac, universal arm64+x86_64, macOS ≥ 10.13) | – | `.github/workflows/build.yml` |
| UI rendering | JUCE 2D graphics over pre-rendered bitmaps (`Resources/hw/*.jpg/png`, made offline by `tools/hw` with Python/NumPy/PIL and a C++ renderer). Fonts: Catamaran and Barlow Semi Condensed (OFL). | – | `tools/hw/hw.py`, `Resources/FONT_LICENSE_*` |
| Installers | Inno Setup (Windows); `pkgbuild`/`productbuild` (Mac) | – | `packaging/` |
| Sound-making algorithm | Project-specific (`anbu::` namespace, JUCE-free) | – | `Source/DSP/*.h` |

**Framework vs. algorithm.** JUCE supplies the host wrapper, the parameter tree, `dsp::Oversampling` (half-band polyphase IIR or equiripple FIR), `dsp::DelayLine` (dry alignment) and `SmoothedValue` (knob smoothing). Everything that shapes the sound is in `anbu::OptoControl`, `anbu::AudioPath`, `anbu::SideLift`, `anbu::NoiseGen` and `anbu::AutoGain`.

**Commands actually run in this audit**

```
cmake -S src/anbu -B build/anbu -G Ninja -DCMAKE_BUILD_TYPE=Release -DANBU_JUCE_DIR=deps/JUCE-8.0.8 \
      -DANBU_BUILD_TOOLS=ON -DANBU_BUILD_SNAPSHOT=ON          # ok
cmake --build build/anbu -j4                                    # ok, 137/137 steps
build/anbu/AnbuStress_artefacts/Release/AnbuStress              # ALL CHECKS PASSED (116 ok, 0 failed), 46 s
pluginval --strictness-level 5 --validate-in-process --skip-gui-tests --validate Anbu.vst3   # SUCCESS
AnbuSnapshot <png> {1|2} {panel|out|analyser|clean}             # 5 PNGs, under xvfb
tools/anbu_measure.py, tools/anbu_fr.py (drive AnbuRender)      # measurements in §6
```

No build or test failures. The AU target and the Windows/Mac installers were not built (they need macOS or Windows).

## 4. Signal path and ownership

```dot
digraph G { rankdir=TB; nodesep=0.25; ranksep=0.3; size="7.5,10"; node [shape=box, style="rounded,filled", fillcolor="#f7efe9", fontname="DejaVu Sans", fontsize=10]; edge [fontname="DejaVu Sans", fontsize=8];
in [label="Host input\n(stereo or mono→dup)", fillcolor="#e8e8e8"];
dry [label="Dry delay\njuce::dsp::DelayLine\n= reported latency"];
ig [label="Input gain\n(SmoothedValue 30 ms)"];
subgraph cluster_c { label="Control path — base rate, settings every 32 samples"; style=dashed; fontname="DejaVu Sans"; fontsize=9;
 tone1 [label="Color tone EQ\n4 fitted biquads/ch"]; sc [label="SC HPF 45 Hz +\nHF shelf −1.2 dB"]; det [label="Peak detector\nmax(|L|,|R|)\natt/rel envelope"]; law [label="Gain law\nsoft-sat + power law\n(Compress/Limit consts)"]; opto [label="3-stage opto cell\nlevel-dep. release\n→ conductance G"]; rip [label="Ripple term\n(LP 358 Hz)"]; capw [label="Bass dominance\n→ capW"]; }
subgraph cluster_a { label="Audio path — oversampled (Off/2×/4×/8×)"; style=dashed; fontname="DejaVu Sans"; fontsize=9;
 up [label="Upsample\njuce::dsp::Oversampling\n(IIR or FIR)"]; tone2 [label="Color tone EQ"]; harm [label="Color harmonics\nLindell-fit residual (κ)\n+ Silk 3-band (σ)"]; bell [label="HF bells\nGR-dependent 10.5 kHz\n+ fixed 12 kHz +1.08 dB"]; cell [label="Shunt cell + series cap\n+ instantaneous modulation"]; outst [label="Output stage\ntanh + polynomial\n(+5 dB op. level)"]; down [label="Downsample"]; }
side [label="3D side lift\n(HF shelf on S only)"]; noise [label="Noise / hum\n(optional)"]; mix [label="Output gain · Mix\n· Auto Gain · Bypass xfade"]; out [label="Host output", fillcolor="#e8e8e8"];
ag [label="Auto Gain\nBS.1770 dry vs wet\n(measures always)"];
in -> dry; in -> ig -> tone1 -> sc -> det -> law -> opto; ig -> rip -> opto [style=dotted]; ig -> capw;
ig -> up -> tone2 -> harm -> bell -> cell -> outst -> down -> side -> noise -> mix -> out;
opto -> cell [label="G, Gslow\n(interp. per OS sample)", color="#a33"]; opto -> bell [label="Gslow", color="#a33"]; capw -> cell [color="#a33"];
dry -> mix; dry -> ag; mix -> ag [dir=back, label="wet (pre-Output)"];
}
```
<p class="foot">Figure 1 — Signal flow traced from <code>AnbuProcessor::processBlock</code> (PluginProcessor.cpp:109-265) through <code>OptoControl::process</code> (AnbuCore.h:138-175) and <code>AudioPath::process</code> (AnbuCore.h:223-279). Red edges are control-rate modulation; the control path runs at the base rate, the audio path at the oversampled rate.</p>

| Stage | Role | File / symbol | Underlying implementation | Provenance class | Confidence and evidence |
|---|---|---|---|---|---|
| Host I/O, params | Wrapper, automation, state | `PluginProcessor.cpp` `AnbuProcessor` | `juce::AudioProcessor`, APVTS | Framework primitive | High: code read |
| Dry delay, smoothing | Latency-aligned dry signal; knob ramps | `processBlock` L158-164 | `juce::dsp::DelayLine`, `SmoothedValue` | Framework primitive | High |
| Color tone EQ | Console tone curve (L/R differ slightly) | `OptoControl::process` L147-150; `AudioPath::process` L240-241 | RBJ-style biquads; bells magnitude-matched per Vicanek 2016; coefficients from the fit | Project-specific algorithm, fitted | High (code); fit data absent |
| Sidechain filter + detector | What the cell "sees" | `OptoControl::process` L151-153 | HPF 45 Hz, HF shelf −1.19 dB @ 7.8 kHz, stereo-linked peak envelope | Custom composition | High |
| Gain law | Level → target conductance | L154-155 | `k·A^a / (1+(ATH/A)^MEXP)` with soft saturation; separate Compress/Limit constants | Project-specific algorithm (fitted) | High (code); medium for the physical interpretation |
| Opto cell dynamics | Attack/release "memory" | L157-167 | Three parallel first-order stages (weights 0.10/0.49/0.41; attack τ 0.2 / 7.3 / 28 ms; release τ 30 / 534 / 69 ms) with release slowed as G rises (`BETA`, `GR`) and attack slowed near idle (`CSLOW`) | Project-specific algorithm (fitted behavioural model, **not** an LDR/EL-panel physics model) | High (code); the constants' meaning is inferred |
| Ripple | Programme-dependent wobble of G | L168-173 | 358 Hz LP of the detector, ±ρ modulation | Project-specific | High |
| Oversampling | Aliasing control for the nonlinear stages | `rebuildOversampling` L95-107 | `juce::dsp::Oversampling` half-band polyphase IIR (low latency) or equiripple FIR (linear) | Framework primitive | High |
| Color harmonics | κ residual (flux-modulated gain + curvature) and Silk (biased triode-like curve in 3 bands, linear part subtracted) | `colorResidual`, `silkResidual`; knob mapping `colorKappa/Silk/Tone` L340-343 | Custom equations; κ fitted "at THD max" to the Lindell renders | Project-specific algorithm (κ fitted; Silk hand-designed) | High (code) |
| HF bells | Gain-dependent 10.5 kHz bell + a 20.6 kHz partner + **fixed** 12.1 kHz +1.08 dB bell | `AudioPath::process` L231-234, `hf0` | Biquads updated every 32 OS samples | Project-specific (fitted) | High; confirmed by measurement (§6) |
| Shunt cell + series cap | Gain reduction, letting bass escape when bass-dominated | L250-263 | Divider `v = modg·(vin + G·vc)/(G+1)` with a 1-pole cap state; instantaneous modulation `dG` from three `Tsh` shaping terms | Project-specific (fitted) | High |
| Output stage | Tube/transformer curvature | L265-270 | `1.6·tanh(u/1.6)` feeding a 7th-order polynomial; DC-blocked | Project-specific (fitted) | High; H2 −53 dB measured at neutral |
| 3D side lift | HF emphasis of the side signal only | `SideLift` L383-394 | High shelf on S | Custom composition | High |
| Noise | Hiss + 50 Hz hum (−8 dB re hiss) | `NoiseGen` L397-419 | `std::mt19937`-style RNG + sines; per-instance seed | Custom composition | High |
| Auto Gain | Loudness-matched output | `AutoGain.h` | ITU-R BS.1770 K-weighting, 400 ms blocks, gates; project's own implementation | Standard method, project implementation | High; checked by the independent meter in AnbuStress |

**Optical behaviour — what contributes.**

1. **Envelope and law.** A stereo-linked peak detector feeds a soft-saturating power law, which sets how hard the cell closes.
2. **Cell memory.** The three-stage cell gives a fast and a slow release. Its release rate depends on how far the cell is closed (`BETA`), which produces the "hold then let go" tail measured below.
3. **Spectral coloration.** A GR-dependent HF bell and the series-capacitor bass path change the tone with compression.
4. **Audible nonlinearity.** The instantaneous cell modulation (`dG`) and the output-stage polynomial add distortion that grows with compression and level.

There is no thermal or photocell model. "Optical" is reproduced as fitted input/output behaviour.

**Provenance note.** The header comment and commit a998c65 say the model was fitted to renders of *UADx LA-2A Grey* and *Lindell 80* made by the developer. That makes the algorithm a project-specific behavioural model, and its target behaviour is defined by third-party products. Local source alone does not prove novelty of method: the equations are compact, conventional building blocks (biquads, one-pole envelopes, polynomial waveshapers). The fit pipeline is missing, which blocks reproduction.

## 5. Actual UI

<figure><img src="../out/anbu/shots/anbu_panel.png"><figcaption>Figure 2 — Main editor. Capture source: <b>AnbuSnapshot</b> (project editor harness, <code>Tests/AnbuSnapshot.cpp</code>), Linux build of e57fd34, JUCE 8.0.8, xvfb, scale 1.0 (1000×736 px). Harness settings: PR 42, Color 35, Output +3, 4×, Low latency, Compress; 200 blocks of pink-noise "vocal" signal. Preset strip shows "Default Setting*" (modified). Audit ID ANBU-B1-panel.</figcaption></figure>

<figure><img src="../out/anbu/shots/anbu_analyser.png" style="max-width:80%"><figcaption>Figure 3 — Pop-out analyser (mode <code>analyser</code>, same build and settings): output, peak hold, added harmonics (orange) and the tone curve. Audit ID ANBU-B1-analyser. More captures (needle on OUT, clean settings, 2× scale) are in the audit folder <code>out/anbu/shots/</code>.</figcaption></figure>

**UI facts from code.** Base size 1000×736. Resizable from 700×490 to 1600×1120 at a fixed aspect ratio (`PluginEditor.cpp:868-871`). The analyser window is resizable from 640×376 to 1840×1080. A start-up intro animation plays once per instance. Bypass plays a "colour drain" animation. The GR needle is zeroed at idle.

**Missing views (capture steps).**
- *FL Studio capture of the installed v1.0.0.* Insert Anbu on a mixer track. Play a vocal loop with the "Lead Vocal – Smooth" preset. Capture the window at 100 % and at FL's 150 % plugin scaling. Also capture the preset menu (click the display) and the Bypass drain animation mid-way.
- *macOS AU in Logic.* Same steps. Not possible here.

## 6. Engineering status

| Topic | Status | Evidence |
|---|---|---|
| State format | XML in a binary chunk. Root `ANBU`, param IDs (version 1), properties `meterOut` and current preset | `PluginProcessor.cpp:323-338`, `Presets.cpp` |
| Parameter / class identity | Manufacturer code `R4Nx`, plugin code `Anb1`. VST3 component CID `ABCDEF019182FAEB52344E78416E6231`. Bundle ID `com.r4n.anbu` | `CMakeLists.txt:59-64`; Windows `moduleinfo.json` |
| Preset locations | Factory bank compiled in. User presets: `~/Documents/R4N/Anbu/Presets/**.anbupreset` | `Presets.cpp:70` |
| Channel layouts | Mono→mono, stereo→stereo | `isBusesLayoutSupported` L44-49 |
| Latency (measured = reported, 48 kHz) | Off 0 · 2× 3 / 49 · **4× 4 (default)** / 61 · 8× 5 / 65 samples (low-latency IIR / linear FIR) | `stress.log` lines 74-81; AnbuRender stderr |
| Sample rates / blocks | 44.1–192 kHz × random blocks 1…2× announced tested; oversize blocks split | AnbuStress §1-2, `processBlock` L114 |
| Real-time behaviour | No allocation in `processBlock`. **However, changing Oversampling/Phase calls `setLatencySamples` and `AudioPath::prepare` on the audio thread** (L127, L95-107). That is not allocating, but some hosts dislike latency changes from the audio thread. | code read |
| Tail length | Reports 0 s although the cell releases over seconds. Harmless for an insert compressor, but offline renders ending in silence won't include a tail. | `PluginProcessor.h` |
| Offline path | Same path as real time (no special offline mode). AnbuRender reproduces it. | code |
| Test coverage | AnbuStress: 116 checks, all passed. CI also runs pluginval on Windows and Mac, auval, and an installer install/uninstall test. | `stress.log`, `build.yml` |
| CPU | 8.8 % of one core, 48 kHz, 4×, stereo (AnbuStress, this container) | `stress.log` |

**Measurements.** Linux Release build of e57fd34 driven through AnbuRender at 48 kHz, block 512, Noise off, Auto Gain off. Container CPU, not a user machine.

<figure><img src="../out/anbu/anbu_measure.png"><figcaption>Figure 4 — Left: static curve, 1 kHz sine, Color 0, 4× low latency, PR 40/60/80, Compress (solid) vs Limit (dashed). Right: gain change for a −30/−6/−30 dBFS tone burst at PR 60. Data: <code>out/anbu/anbu_measure.json</code>.</figcaption></figure>

- **Static curve.** At PR 40 gain reduction starts near −24 dBFS input. GR is 2.6 dB at −20 dBFS and 18.7 dB (Compress) / 20.6 dB (Limit) at 0 dBFS. That is roughly 5:1 above the knee in Compress and steeper in Limit.
- **Time behaviour.** At PR 60 the cell reaches 21 dB GR about 50 ms after the step. After the burst it returns to −3.3 dB within 0.5 s, then holds −2.2 to −1.9 dB from 1.5 s to 3.9 s after the step. This is the two-stage release.
- **Neutral setting** (PR 0, Color 0, OS Off, −40 dBFS sines): flat to ±0.15 dB from 30 Hz to 3 kHz, then **+0.51 dB at 6 kHz, +1.07 dB at 12 kHz, +0.78 dB at 20 kHz**. That is the fixed `HF0` bell. On white-ish noise the level rises 0.69 dB. With 4× IIR oversampling a sample-wise null against the input is not meaningful (minimum-phase filters).
- **Harmonics, −12 dBFS sine.** Color 0, PR 0: THD 0.23 % (H2 −53 dB, output stage). Color 25: 0.28 %. Color 50: 0.78–0.89 % (H2 −42 to −44 dB). Color 100: 4.1 % at 100 Hz and **6.5 % at 1 kHz** (H2 −24 dB). At PR 40, 100 Hz, H3 rises to −42 dB, from the cell modulation on bass.
- **Mix 0** gives a bit-exact delayed copy of the input (max error 0.0). Bypass behaves the same (AnbuStress 7a/7b).

**Known defects / risks.**
1. The fit source and data are missing (reproducibility).
2. A latency change is reported from the audio thread when Oversampling or Phase changes.
3. Tail length reports 0.
4. "Neutral" is not transparent: +1 dB at 12 kHz and H2 at −53 dB. This may be intended character.
5. Auto Gain lets the output peak 1.4 dB above the input right after PR 100→0 (AnbuStress line "+3.2 vs +1.8 dBFS"). The suite allows this.

**What a rename must preserve** (for old FL Studio projects, automation, presets, installers and launcher discovery):
- Manufacturer code `R4Nx` and plugin code `Anb1`. These determine the VST3 class ID and AU identity; changing either breaks every saved session.
- All 12 parameter IDs and the APVTS root tag `ANBU`.
- The `.anbupreset` extension and the `Documents/R4N/Anbu/Presets` folder. Migrate, don't move silently.
- Launcher product ID `r4n.anbu`, and Inno `AppId`/uninstall key `{A7C4E1B2-3D5F-4A69-8B0E-2F1D9C6A4E57}_is1`, so the new installer replaces the old one.
- Bundle ID `com.r4n.anbu` for AU caching on Mac.
- Only `PRODUCT_NAME` (the `.vst3` file name and display name) can change freely. After a rename the old `Anbu.vst3` must be removed, or the host shows two plugins with the same class ID.

## 7. Decision page

| Track | Finding | Severity | Evidence | Next action |
|---|---|---|---|---|
| **Naming** | Identity is consistent across CMake, binary and manifest (1.0.0). Third-party product names appear only in code comments and commit text. | Low | `AnbuConstants.h:2`, a998c65 | Rename by changing `PRODUCT_NAME` and the display strings only. Keep every ID listed in §6. |
| **UI** | Finished, resizable rendered panel with an analyser. Captured only in the harness. | Info | Figures 2–3 | **Keep.** Complete the FL Studio capture before the redesign decision. |
| **Engine** | Compact, tested, fitted behavioural opto + colour model with low CPU. Reproducibility gap: no fit pipeline. Neutral is coloured by +1 dB HF. | Medium (process), Low (sound) | §4, §6 | **Keep / tune.** No rebuild is justified: there is no reproducible limitation. First recover and commit the fit pipeline. Possible *tune*: make the fixed 12 kHz bell part of Color, so Color 0 really is neutral, if Ranuj wants that. |

**Recommendation: KEEP (engine and UI). Insufficient evidence for any rebuild.**

**FL Studio listening test (≈15 min, for Ranuj).** Use a dry lead vocal, 48 kHz, with the mixer track at unity.
1. Insert Anbu 1.0.0 with *Default Setting* and Auto Gain **on**. A/B with Bypass at 4–6 dB GR. Listen for: does it smooth without pumping, and does the release "hold" feel natural?
2. Set PR 0. Sweep Color 0 → 25 → 50 → 100 with Auto Gain on. Note where harmonics become audible (expected around 50 %; 6.5 % THD at 100 %).
3. Set PR 0, Color 0, Oversampling Off and flip Bypass. Is the +1 dB top-end lift audible or wanted?
4. Compare Compress vs Limit at PR 60 on a belt.
5. Load *Lead Vocal – Upfront* and *Drum Bus – Glue* on the matching sources.
6. Render the clip offline and confirm it matches the real-time playback.

Record each verdict as keep / adjust / reject.

**Pending product-owner decisions.**
1. Should Color 0 be truly neutral (move the fixed HF bell and output curvature under Color)?
2. Where do the fit scripts and data live, and should they be committed?
3. What is the new name, if any? Should the Tamil logotype stay?
4. Is the macOS AU still a supported deliverable?

## 8. Evidence index

| Claim | Evidence (commit e57fd34 unless noted) | Kind |
|---|---|---|
| Version 1.0.0 in source | `CMakeLists.txt:10` | Verified |
| Release built from 497f1d2, same audio source | GitHub release v1.0.0 manifest; `git diff --stat 497f1d2 e57fd34` (only `.github/`) | Verified |
| Binary version and class ID | `work/releases/moduleinfo_all.txt` (from `Anbu-1.0.0-VST3-Windows-x64.zip`) | Verified |
| Constants fitted to UADx LA-2A Grey + Lindell 80 renders | `Source/DSP/AnbuConstants.h:1-2`; commit a998c65 message | Verified (statement in source); the fit itself is unverifiable |
| Fit script/data absent | `git log --all -- '*gen_consts*' '*fit6*'` returns nothing | Verified |
| Signal order | `PluginProcessor.cpp:109-265`; `AnbuCore.h:138-279, 383-419` | Verified |
| Optical dynamics = 3-stage fitted envelope | `AnbuCore.h:155-167` | Verified (code); "behaves like LA-2A" is an inference / user claim |
| 116 robustness checks pass; CPU 8.8 % | `work/out/anbu/stress.log` (Linux build, this container) | Verified |
| pluginval strictness 5 passes | `work/out/anbu/pluginval.log` | Verified (Linux only) |
| Static curve, release, harmonics, neutral HF lift | `work/out/anbu/anbu_measure.json`, `anbu_fr.json`; scripts `work/tools/anbu_measure.py`, `anbu_fr.py` | Verified (this build) |
| Latency 4 samples @ 4× low latency | AnbuRender stderr in measure run | Verified |
| UI images | `work/out/anbu/shots/*.png`, AnbuSnapshot, e57fd34 Linux build | Verified (harness, not DAW) |
| Works in FL Studio | INSTALL.md says "Developed and tested in FL Studio" | User-reported / not verified here |
| Sounds like an LA-2A | Developer claim | Unknown — needs listening |
