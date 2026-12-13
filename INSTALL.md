# Anbu 2 (4 Audio) – install, use and build

Anbu is an optical-style leveling amplifier with a colour stage, made mainly for vocals.

- **Windows** (10 or 11): VST3, 64-bit. Developed and tested in FL Studio; works in any VST3 host.
- **Mac** (macOS 10.13 or newer, Apple Silicon and Intel): VST3 and Audio Unit (AU), for Logic Pro,
  GarageBand, Ableton Live, FL Studio, Cubase, Studio One, Reaper, Bitwig and other hosts.

Downloads: `Anbu-<version>-Windows-x64-Setup.exe` (or the VST3 zip) and `Anbu-<version>-macOS.zip`, from the
[releases page](https://github.com/R4N-WAV/anbu/releases) (or install it with the R4N Launcher) on GitHub.

## Install on Windows
**With the setup wizard (easiest):**
1. Close your music app, then run **Anbu-Setup-Windows.exe**.
2. Anbu isn't code-signed yet, so Windows may show *Windows protected your PC*: click **More info** → **Run anyway**. Allow the admin prompt (the VST3 folder is a system folder).
3. Click through the wizard. It installs `Anbu.vst3` into `C:\Program Files\Common Files\VST3` (you can choose another VST3 folder), replaces an older version cleanly and adds an uninstaller (**Settings → Apps → Anbu**). Your own presets in Documents are never touched.
4. In your host, rescan plugins (FL Studio: **Options → Manage plugins → Find installed plugins**) and load **Anbu** (listed under **4 Audio**) on an insert.

**By hand, with the zip:**
1. Right-click the zip → **Properties** → tick **Unblock** → **OK**. Unzip it.
2. Copy the folder **`Anbu.vst3`** into `C:\Program Files\Common Files\VST3`.
3. Rescan plugins in your host, as above.

## Install on Mac
Anbu isn't notarized by Apple (that needs a paid Apple developer account), so the first time macOS
asks you to allow it. This is a one-time step.

1. Double-click `Anbu-macOS.zip` to unzip it, then double-click **Install Anbu.pkg**.
2. macOS says it can't verify the installer: click **Done** (or **OK**). Open **System Settings → Privacy & Security**,
   scroll down to *“Install Anbu.pkg” was blocked* and click **Open Anyway**, then confirm with your password.
   (macOS 14 Sonoma and older: you can instead right-click the pkg → **Open** → **Open**.)
3. Click through the installer. It installs both formats for all users:
   `/Library/Audio/Plug-Ins/VST3/Anbu.vst3` and `/Library/Audio/Plug-Ins/Components/Anbu.component`
   (under **Customize** you can leave one out).
4. Restart your host or rescan plugins and load **Anbu** (listed under **4 Audio**) on an insert.
   - Logic Pro / GarageBand: restart the app. Still missing: Logic Pro → Settings → Plug-in Manager → select Anbu → **Reset & Rescan Selection**.
   - FL Studio: **Options → Manage plugins → Find installed plugins**.
   - Ableton Live: Settings → Plug-Ins → turn on **Use VST3 Plug-In System Folders** → **Rescan**.

To uninstall, delete those two files (Finder: **Go → Go to Folder…**, `/Library/Audio/Plug-Ins`).

## Controls
| Control | What it does |
|---|---|
| Peak Reduction | How hard the optical cell works (0–100). The big knob. |
| Compress / Limit | Compress is the gentle optical curve. Limit is steeper and holds every peak at or below −1 dBFS (sample peak), even with Output turned up. |
| Color | 0 is clean; turning it up adds thickness and warmth from harmonics. The middle of the range is the sweet spot for vocals. |
| Input / Output | −24 to +24 dB. Input drives the cell and the colour; Output is a trim. |
| Mix | Dry to wet, with the dry signal perfectly in time (parallel compression without comb filtering). |
| Auto Gain | Matches the output loudness to the input so you hear the character, not a level change. It never jumps up when you turn Peak Reduction down. |
| GR meter | The needle shows the gain reduction (in Limit it includes the peak ceiling). |

The top bar holds the presets (◀ ▶, the preset window opens the browser), Save, Revert, the A/B slots with Copy/Paste,
the window size (gear) and BYPASS.

**Knobs:** drag up or right; Shift for fine; double-click or Ctrl+click resets; the mouse wheel moves 1 %
(Shift 0.1 %); with a knob focused, the arrow keys step and Return lets you type a value. Right-click opens your
host's menu (FL Studio: automation, link to controller).

Quality is fixed (linear-phase oversampling up to at least 176.4 kHz); the latency is 109 samples at 48 kHz and
your host compensates it.

## Presets
- 32 factory presets in five categories, plus your own.
- A preset holds the sound (Peak Reduction, Color, Input, Output, Mix, mode). Auto Gain and Bypass stay as they are.
- Your presets are files in your Documents folder, `4 Audio/Anbu/Presets` (Windows: `Documents\4 Audio\Anbu\Presets`, Mac: `~/Documents/4 Audio/Anbu/Presets`), one `*.anbupreset` file each. Sub-folders there show up as categories.

## Troubleshooting
**Windows**
- **The host doesn't list Anbu:** check that the folder is exactly `C:\Program Files\Common Files\VST3\Anbu.vst3`, that the zip was unblocked before unzipping, then rescan.
- **Windows blocks the plugin:** the plugin is not code-signed; unblocking the zip (step 1) avoids the warning.

**Mac**
- **The host doesn't list Anbu:** restart the host (Logic Pro and GarageBand only look for new Audio Units at start-up), then rescan.
  Still missing: log out of macOS and back in, which refreshes the Audio Unit list.
- **No “Open Anyway” button:** it shows up in Privacy & Security for about an hour after macOS blocked the installer.
  Double-click the pkg again, then look again.
- **“Anbu is damaged and can't be opened” or “Apple could not verify Anbu”:** this shouldn't happen with the installer.
  If it does, run in Terminal:
  `sudo xattr -dr com.apple.quarantine /Library/Audio/Plug-Ins/VST3/Anbu.vst3 /Library/Audio/Plug-Ins/Components/Anbu.component`

## Building from source
Requirements: CMake 3.22+, a C++17 compiler (Visual Studio 2022 on Windows, Xcode or its command line tools on Mac).
JUCE 8.0.8 is fetched automatically.

```
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DANBU_BUILD_TOOLS=ON
cmake --build build --config Release --target Anbu_VST3 AnbuStress        # Mac: add Anbu_AU
build/AnbuStress_artefacts/Release/AnbuStress      # robustness checks (sample rates, block sizes, latency, state ...)
packaging/mac/package.sh build                     # Mac: Anbu-macOS.zip with the installer
```

On Mac the build is universal (Apple Silicon and Intel) and runs on macOS 10.13 and newer.

GitHub Actions builds both platforms on every push (`.github/workflows/build.yml`): it runs the robustness checks,
validates the Windows VST3 with pluginval, and on Mac installs the package and validates the VST3 and AU with
pluginval and Apple's auval, on an Apple Silicon and on an Intel Mac. Builds from `main` that pass everything are
published as the `latest` release. Other tools (`-DANBU_BUILD_TOOLS=ON`, `-DANBU_BUILD_SNAPSHOT=ON`):
`AnbuRender` runs the processor over a raw float32 stereo file; `AnbuSnapshot` renders the panel to PNG.

## Source layout
- `Source/DSP/AnbuCore.h` – the DSP (control path, audio path, colour stage, side lift); `AutoGain.h`, `PeakGuard.h` (Limit ceiling); `AnbuConstants.h` holds the fitted model constants.
- `Source/PluginProcessor.*` – parameters, oversampling, mix, meters, state.
- `Source/DSP/AutoGain.h` – Auto Gain (loudness match). `Source/Presets.*` – the factory bank and user presets.
- `Source/PluginEditor.*` – the panel; `Source/HwAssets.h` – geometry of the rendered art.
- `Resources/hw` – rendered panel art; `Resources/ui` – fonts (Catamaran and Barlow Semi Condensed, SIL Open Font License, see `Resources/FONT_LICENSE_*.txt`).
- `tools/hw` – the panel renderer (below). `tools/presets/makeup.py` – calibrates the factory presets (Peak reduction for a target amount of leveling, Output for equal loudness).
- `packaging/mac` – the Mac installer (`package.sh` builds `Anbu-macOS.zip`).
- `packaging/windows` – the Windows setup wizard (Inno Setup 6.7: `anbu.iss`; artwork from `make_images.py`, cut from the rendered panel).

## Panel artwork
The face is rendered offline in the 4 UI KIT's studio light (rig L1): `python3 tools/face/assets.py <render_rig> <work dir>`
writes `Resources/face/` and `Source/FaceAssets.h`. `tools/face/studies*.py` hold the design studies.
