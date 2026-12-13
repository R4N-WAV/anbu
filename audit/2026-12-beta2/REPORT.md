# Anbu 2.0.0-beta.2: implementation report

**Status: evaluation build. Measured changes passed; listening, FL Studio and reference-plugin comparisons are pending.**
All measurements below were made in this session on Linux (Xeon 2.1 GHz VM, GCC 13, JUCE 8.0.8) through the real
`AnbuProcessor` (AnbuRender / AnbuStress / AnbuSnapshot). None is an FL Studio or Windows measurement. No listening
judgment was made or is implied.

## 0. Baseline and identity

| Item | Value |
|---|---|
| Tested beta.1 | tag `v2.0.0-beta.1` = `4c90b3b` (branch `claude/laughing-cori-xumalm` fast-forwarded from 1.0.0 `497f1d2` to it) |
| beta.2 commits | engine `a37eb9c`, editor/face `919a9e1`, this report (same branch) |
| 4 UI KIT | beta.1 pinned 1.4.0 `193f2b4`; beta.2 pins **1.5.0 proposed** `e4726fa` (kit branch `claude/laughing-cori-xumalm`, not tagged, not merged) |
| Archive [A] | `Anbu_Research_Phase1.zip` SHA-256 `dffd3010…862ec` ✔; PDF [B] `6692887a…0862` ✔ |
| The 4 | supplied PNG SHA-256 `370aa40a…189a1c`, 1254 × 1254 RGBA, glyph 897 × 1126 (as BRAND.md); body alpha 255 here vs 254 in BRAND.md's notes |
| Version | `ANBU_RELEASE_VERSION 2.0.0-beta.2` (numeric 2.0.0, as beta.1); VST3 IDs, vendor 4 Audio, code `4Aud`, parameter IDs unchanged |
| Session engine | `engineRevision` 2 = beta.1 sound (beta.1 and untagged sessions), 3 = beta.2 (fresh). Schema 3 adds `uiZoomExplicit` |
| beta.1 control | untouched worktree build; `engine=2` in the beta.2 binary is **bit-identical** to it (tone and PR60/Limit/Auto/Mix-70 noise, max diff 0) |

**Replication of [A].** beta.1 rendered at the archive's conditions (48 kHz, Compress, wet, trims 0, Auto off, PR 0,
coherent bin 341/16384) reproduces Pack §2.2: C50 −6 dBFS graph 0 THD20 **2.491728 %** (archive 2.491729), graph 1
2.568379 % (2.568377), H2 −32.26 dBc, S/M −28.47/−24.01/−16.54 dB. So graph 0 = left, graph 1 = right, the input was
identical, and calibration agrees: no offsets to document. (A harness artefact was found and excluded: a
latency-compensated linear-phase FIR sees the zeros after the input in the last ~32 samples; analysis ends 4096
samples before the end.)

## 1. Engine

### 1.1 Stable coloration (Pack §3): passed
- **Cause (first divergence):** beta.1 deliberately ran an "L/R component tolerance": a different fitted tone EQ per
  channel (`LIN_EQ_L` / `LIN_EQ_R`, also in the detector) and right-channel factors on the residual (`LN_TOL_*`), Silk
  bias (`SILK_TOL`) and cell modulation (`LA_TOL_MU`). Neutralizing one at a time (C50 −6, L = R input):

  | beta.1 term left on | S/M H1 / H2 / H3 dB | L−R at H1 |
  |---|---|---|
  | all (beta.1) | −28.47 / −24.01 / −16.54 | +0.316 dB −3.78° |
  | tone EQ (audio) only | −28.39 / −22.28 / −18.66 | +0.322 dB −3.81° |
  | Silk bias only | −68.0 / −29.7 / −31.5 | −0.006 dB |
  | residual tolerance only | −88.9 / −45.6 / −42.8 | +0.0004 dB |
  | cell modulation only (PR 60) | −91.2 / −56.2 / −44.6 | +0.0005 dB |
  | detector tone only, PR 0 | none | 0 |
  | **none (beta.2)** | **exactly zero** | **0.0000 dB 0.000°** |

  420 Hz H2 vs direct 840 Hz (beta.1): +1.05 dB −10.0° vs +0.39 dB −4.2°: not one downstream linear mismatch.
- **Fix:** one centered voicing. A single physical tone set fitted to the mean dB of the L/R curves
  (`tools/beta2/tone_eq.py`: shelf 36.5 Hz +1.21, bell 117 Hz +0.41, bell 2.76 kHz +2.17, shelf 20 kHz −0.68, G0 −1.95;
  RMS 0.0009 dB at 192 kHz, 0.013 dB at 48 kHz, 1 kHz within 0.001 dB); nominal constants on both channels; independent
  histories kept. No output shelf. Both tone sets run warm, so a session's engine change never starts a filter cold.
- **Proof** (`stereo_tests.py`, beta.2): dual mono C0/25/50/100 at −18/−6: L−R 0.00000 dB, S/M −400 dB; tones 60…2000 Hz
  PR 0 and 60: 0.0000 dB / 0.000°; swap max diff 0; three fresh instances identical; mono fold exact. One-sided input:
  −65.3 dBFS appears in the silent channel **only through beta.1's documented M/S side lift** (+1.2 dB at 5 kHz on S);
  with that stage skipped (harness) −400 dBFS.
- **Mean tone kept:** C50 shape vs beta.1's L/R mean ≤ 0.022 dB (50 Hz…16 kHz); absolute 1 kHz within 0.032 dB.

### 1.2 Richer vocal body (§4): implemented, **pending listening**; not shipped
The half-depth audition cascade is in the engine (harness `tonea=1`, post-wet, pre-mix, t from Color, 15 ms). Measured
effect at C50: +0.658 / +0.646 / +0.592 / +0.285 / 0 / −0.269 / −0.362 / −0.189 dB at 50…16 kHz: exactly the Pack's
figures. Off in beta.2 until the owner prefers it (listening kit pass "body").

### 1.3 Console and optical color (§5): candidate A shipped for evaluation; B measured and not shipped
Full plugin, PR 0, 999.02 Hz, left channel (`color_sweep.py`, all 101 positions; `color_extra.py`):

| Color | beta.1 THD20 −18 / −6 | **beta.2 (A)** −18 / −6 | A H2 / H3 hot | cand. B −18 / −6 |
|---|---|---|---|---|
| 10 | 0.051 / 0.178 % | 0.043 / 0.145 % | −57.2 / −67.6 | 0.029 / 0.131 % |
| 25 | 0.227 / 0.849 % | 0.129 / 0.460 % | −47.5 / −54.7 | 0.076 / 0.337 % |
| 50 | 0.637 / **2.492 %** | 0.167 / **0.649 %** | −44.9 / −50.1 | 0.038 / 0.397 % |
| 65 | 1.025 / 4.055 % | 0.274 / 1.080 % | −40.0 / −47.6 | 0.134 / 0.643 % |
| 85 | 2.029 / 8.196 % | 0.625 / 2.444 % (= old C50, centered) | −32.4 / −46.1 | 0.515 / 1.696 % |
| 100 | 3.227 / 13.27 % | 3.148 / 12.95 % (= old C100) | −17.8 / −36.2 | 0.993 / 3.415 % |

- **A** reweights the existing residual's even (u) and odd (v) parts by the Pack's table, computed in one pass (the
  residual filters are linear and its envelopes even, so r(−x) comes from the same states; weights before the shared
  post-filters). Bit-identical to a mirrored two-chain implementation at rest; differs only while Color moves
  (−72 dB re peak in a 3 s sweep). No §5.4 flags (H1 steps, harmonic jumps, reversals). C50 sits in the audition
  region (0.3–0.9 %, |H2−H3| 5.2 dB). IMD at C50: 400+430 Hz → 30 Hz −42.3 dBc (beta.1 −29.0); 60+7000 Hz sidebands
  −51.1/−45.4/−45.3/−49.2 (beta.1 −45.1/−42.3/−41.6/−43.3). 60 Hz −6 dBFS THD 0.73 % (2.56 %). Fold C100 9.7 kHz −127 dBc.
  **Trade-off to judge by ear:** quiet density is much lower (−24 dBFS C50 0.086 % vs 0.32 %).
- **B** (§5.2) reproduces the Pack's isolated reference exactly (`Beta2Unit`: C50 hot 0.42427 %, all 12 points), but in
  the full plugin its even term cancels against the existing output-stage curvature (C2 < 0): H2 −60 dBc instead of
  −50, 22 THD reversals at −18 dBFS between C25 and ~C47, |H2−H3| 11.7 dB. Kept in the harness (`colorcand=2`).
- Equal-scaling control for A at C50: u = v = 0.1645 gives the same 0.6488 % with H2 −44.0 / H3 −56.6 (harness `au/av`).

### 1.4 Compression (§6): measured; timing trial **pending listening and Gray**; not shipped
At C0, 1 kHz, −12 dBFS: PR 25 / 31 / 42 give 3.24 / 5.81 / 9.88 dB (all engines; static curves identical within
0.05 dB with the trial). Knee −24…−15 dBFS, slope 0.17–0.26 above it. Recovery (6 dB, PR 31):

| hold | beta.1 = beta.2 t50 / t90 | trial t50 / t90 | Pack closed form (trial) |
|---|---|---|---|
| 50 ms | 157 / 1010 ms | 65 / 187 ms | 52 / 173 |
| 250 ms | 145 / 983 | 66 / 284 | 52 / 262 |
| 1 s | 145 / 983 | 83 / 1188 | 70 / 1177 |
| 8 s | 145 / 983 | 102 / 1511 | 90 / 1503 |

beta.1's recovery does not depend on exposure; the trial does. Attack 90 %: 30 ms (beta.1) vs 12 ms (trial).
The isolated recurrence matches the Pack's table at 44.1 / 48 / 192 kHz within one tick (`Beta2Unit`).
§6.3 sub: no absolute boost (25–80 Hz at PR 100: −15…−28 dB); carrier + −36 dBFS bass probe +0.17/+0.18 dB (limit
+3 dB). Single-tone E(f) +3…+8 dB at 20–40 Hz is the 45 Hz detector under-reading a lone bass tone, in both engines
(beta.2 C50 about 0.5 dB more: centered detector tone). No change made.

### 1.5 The complete plugin (§7, §9)
| Check | Result |
|---|---|
| C0 PR 0 vs beta.1 | **bit-identical** (clean endpoint) |
| Mix 0, bypass vs beta.1 | bit-identical; AnbuStress exact delayed copies at 8 rates |
| Latency 44.1…192 kHz | identical to beta.1 (105/109/137/145/176/192 samples) |
| Partition (512 vs 97, random blocks, Limit, Auto) | identical output |
| AnbuStress (full) | all passed. Two tests changed: the state round trip now expects schema/engine 3 (plus three new session checks), and the Auto Gain stale-gain check allows 0.005 dB over the documented +0.5 dB peak containment (both engines measure exactly +0.500 dB; beta.1's strict `<` passed or failed on float rounding) |
| Sessions | beta.1 session → beta.1 engine through save/reopen; untagged → beta.1 engine; fresh → beta.2; menu ⋯ offers a one-way, explicit move to the beta.2 sound (never silent) |
| CPU (AnbuBench, median per callback, beta.1 → beta.2) | 1 inst /512: 1.326 → 1.438 ms (+8.4 %); 16 /512: 21.95 → 23.79 ms (+8.4 %); 1 /64: 0.165 → 0.179 ms; 16 /64: 2.667 → 2.905 ms; worst settings 16 /512 +7.8 %. Under the 10 % line. On this VM 16 serial instances exceed one core for beta.1 too. **Owner's i5-11600K / FL / ASIO: pending** |
| Render thread | no new allocation, lock, I/O or UI access (flags and fixed coefficients only; voicing applied once per chunk) |

## 2. Editor: the seven requests

| # | Observation | Cause | Change (files) | Proof | Status |
|---|---|---|---|---|---|
| 1 | Old 80 % is the right size | — | New 100 % = absolute 0.8 (416 × 992); same physical stops labelled old/0.8 (75, 87.5, 100, 112.5, 125, 156.3, 187.5 %); fresh/reset → new 100 % (smaller only to fit the work area); saved sizes stay absolute; beta.1 sizes kept; Reset size item (`PluginEditor.*`, `PluginProcessor.*`) | `AnbuSnapshot --checks`: fresh 416 × 992; beta.1 session at old 100 % reopens 520 × 1240 twice; defaults not stored as choices | passed (Linux); DPI 125–200 % and FL wrapper **pending** |
| 2 | A and B are separate buttons | kit bar had two keys | One A/B key (kit 1.5.0 bar 1.4.0, **proposed**): one hit region, active half solid ink (readable without colour), title "Compare, A active, switch to B" | kit JUCE compare PASS (34 checks incl. one switch per click, Space, 100 clicks; 19 cases ≤ 0.05 px); Anbu checks: values kept per slot, 100 switches, latency unchanged | passed; owner approval of kit 1.5.0 **pending** |
| 3 | The 4 is missing | the mark was never supplied | Owner's PNG → kit `make_mark_variants.py` (alpha verified) → bar; private, gitignored; CMake makes variants at configure; CI reads secret `ANBU_MARK_4_PNG_B64` | Linux snapshot shows the 4 at 1× and 2× | passed locally; **CI/installer branding pending the secret** (until then CI builds are unbranded and warn) |
| 4 | Clicks leave a highlighted circle | knobs called `grabKeyboardFocus()` on mouse-down and JUCE gives focus to clicked buttons; the focus ring was drawn as a circle | Controls never take focus from a click; keyboard cue = the kit's 75° cut outline, 2 px out, ink 70 % (white on oxblood) | after-click frame pixel-identical to rest (0 px); knob still in the Tab traversal; cue rendered on focus | passed (Linux); OS-recording check **pending** |
| 5 | Knobs too sensitive | 250 px full range | 375 px (1.5×) as kit 1.5.0 control behaviour 1.1.0 (**proposed**, family rule); Shift 0.1×, wheel, keys unchanged | 150 px = 40 of 100 (was 60); Shift 37.5 px = one step; same at window scale 0.6/1/1.5; one gesture per drag; kit behaviour test PASS | passed (Linux); FL feel **pending** |
| 6 | Cloudy plate, needs convincing 3D | measured: **albedo noise** (`plate_c`, `sub_c`): albedo pass 0.99 % cloud+mottle vs neutral-albedo render 0.16 % | Albedo noise removed, fine enamel normal kept (⅓ depth); every asset re-rendered in the same rig: face 160 spp, sprites 96, each knob frame 64 (was 48/32/24) (`tools/face/*`, `Resources/face/*`, `RENDER_MANIFEST.json`) | `plate_check.py`: cloud+mottle **0.952 % → 0.200 %**, grain 2.2–3.0 % → 0.6–1.7 % | partial: plate and coherent re-render passed; the GR needle is still drawn live (2D strokes with offset shadows), not rendered: **pending** |
| 7 | Auto Gain looks like a button | it was a push button | Rendered two-position bat-handle toggle on a hex nut, ON above / OFF below (kit `switchLabel` print), lamp beside; 4 rendered positions; click toggles once, a >6 px drag selects the detent once, Space/Return; toggle accessibility role; DSP untouched | checks: one gesture per action, no change on a repeated push, host automation reflected | passed (Linux) |

## 3. Verification status
**Passed:**
- §2.2 replication; stereo battery; tone checkpoints.
- Color sweeps and the B isolated checkpoint.
- Compression and sub protocols on Anbu.
- C0, Mix 0 and bypass nulls; latency; partition.
- AnbuStress; Beta2Unit; AnbuSnapshot checks (35).
- Kit checks: bar fit, menu fit, typography, face self-test, controls, JUCE compare.

**Failed (kept, not shipped):** candidate B in the full plugin (reversals, |H2−H3|).

**Pending:**
- Owner listening on all passes (run `tools/beta2/listening_kit.py` with the CI `AnbuRender-Windows` artefact on real takes).
- Lindell / Gray captures and the Lindell→Gray / Gray→Lindell chains.
- FL Studio on Windows (scan path, the binary FL actually loads, DPI, ASIO CPU).
- Auto Gain BS.1770 error on ≥ 20 real excerpts.
- dBTP for Limit.
- The rendered needle.
- Kit 1.5.0 approval.
- The 4 secret for CI builds.

**Windows/macOS CI** (run 49139611283, `f845edc`): **passed**.
- Windows x64: VST3 built (MSVC); AnbuStress all; Beta2Unit PASS; pluginval strictness 5 SUCCESS; Inno installer built and its install/check/uninstall test passed.
- macOS: universal build, auval and pluginval passed.
- Publish job: "v2.0.0-beta.1 is already published; nothing to do", so no release was made.
- Artefacts (Actions, 90 days): `Anbu-VST3-Windows`, `Anbu-Setup-Windows`, `AnbuRender-Windows`, `Anbu-macOS`.
- These builds carry **no 4**: the `ANBU_MARK_4_PNG_B64` secret is not set.

## 4. How to reproduce
```
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DANBU_BUILD_TOOLS=ON -DANBU_BUILD_SNAPSHOT=ON -DFOUR_UI_KIT_DIR=<kit>
cmake --build build
build/Beta2Unit; build/AnbuStress_artefacts/Release/AnbuStress; xvfb-run -a build/AnbuSnapshot_artefacts/Release/AnbuSnapshot --checks
python3 tools/beta2/stereo_tests.py build/AnbuRender_artefacts/Release/AnbuRender 3
python3 tools/beta2/tone_tests.py <AnbuRender>; python3 tools/beta2/color_sweep.py <AnbuRender> out; python3 tools/beta2/color_extra.py <AnbuRender>
python3 tools/beta2/comp_tests.py <AnbuRender> out.json; python3 tools/beta2/sub_tests.py <AnbuRender>
build/AnbuBench_artefacts/Release/AnbuBench 16 512 15 3
python3 tools/beta2/listening_kit.py <AnbuRender> <takes dir> <out dir> --color 50 --reduction 6
python3 tools/face/assets.py <render_rig> <work dir>       # g++ -O3 -std=c++17 -pthread tools/hw/render.cpp -o render_rig
```
Harness keys (never parameters, never saved): `engine=2|3`, `asym=<mask>`, `colorcand=0|1|2`, `tonea=1`, `timing=1`,
`lowodd=`, `au=/av=`, `sidelift=0`. Evidence: `audit/2026-12-beta2/evidence/`.
Rollback: install the published 2.0.0-beta.1; sessions saved by beta.2 load in beta.1 with the beta.1 sound
(beta.1 ignores `engineRevision` and `uiZoomExplicit`).
