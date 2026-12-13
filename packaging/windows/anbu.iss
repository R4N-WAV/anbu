; Anbu for Windows: setup wizard (Inno Setup 6.7 or newer: dark style, custom colours, PNG artwork).
; Artwork: packaging/windows/make_images.py (wizard.png, wizard-small.png, anbu.ico), cut from the rendered panel.
; Built by GitHub Actions (.github/workflows/build.yml) after the plugin has passed its checks:
;   iscc /DAppVersion=2.0.0-beta.1 /DNumVersion=2.0.0 /DPluginDir=<folder holding Anbu.vst3> /DOutDir=<output folder> packaging\windows\anbu.iss
; Installs Anbu.vst3 into the VST3 folder (C:\Program Files\Common Files\VST3 unless chosen otherwise),
; replaces an earlier version cleanly, keeps the user's presets and registers an uninstaller (Settings -> Apps).

#ifndef AppVersion
  #define AppVersion "2.0.0"
#endif
#ifndef NumVersion
  #define NumVersion "2.0.0"
#endif
#ifndef PluginDir
  #define PluginDir "..\..\dist"
#endif
#ifndef OutDir
  #define OutDir "..\..\installer"
#endif

[Setup]
AppId={{A7C4E1B2-3D5F-4A69-8B0E-2F1D9C6A4E57}
AppName=Anbu
AppVersion={#AppVersion}
AppVerName=Anbu {#AppVersion}
AppPublisher=4 Audio
AppPublisherURL=https://github.com/R4N-WAV/anbu
AppSupportURL=https://github.com/R4N-WAV/anbu/releases
VersionInfoVersion={#NumVersion}
VersionInfoCompany=4 Audio
VersionInfoDescription=Anbu setup
DefaultDirName={commoncf64}\VST3
DirExistsWarning=no
AppendDefaultDirName=no
DisableProgramGroupPage=yes
DisableWelcomePage=no
UsePreviousAppDir=yes
UninstallDisplayName=Anbu (VST3) by 4 Audio
UninstallDisplayIcon={uninstallexe}
; the uninstaller and the guide live in Program Files\4 Audio\Anbu, not in the VST3 folder.
; AppId (and so the uninstall key the R4N Launcher reads) is the one Anbu 1.0 used: 2.0 replaces 1.0 in place.
UninstallFilesDir={commonpf64}\4 Audio\Anbu
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
PrivilegesRequired=admin
WizardStyle=modern dark
WizardBackColor=#160808
WizardImageFile=wizard.png
WizardImageBackColor=#160808
WizardSmallImageFile=wizard-small.png
WizardSmallImageBackColor=#160808
SetupIconFile=anbu.ico
OutputDir={#OutDir}
OutputBaseFilename=Anbu-Setup-Windows
Compression=lzma2/max
SolidCompression=yes
CloseApplications=no

[Messages]
WelcomeLabel1=Welcome to Anbu
WelcomeLabel2=An optical leveller with a colour stage, by 4 Audio.%n%nAnbu smooths a vocal the way an opto cell does and thickens it with harmonics, without sounding squashed.%n%nThis installs Anbu {#AppVersion} (VST3, 64-bit) for FL Studio and every other VST3 host. It replaces Anbu 1.0.%n%nPlease close your music app before you continue.
SelectDirLabel3=Anbu.vst3 goes into this VST3 folder. The standard folder is right for almost every host; only change it if your host scans a different one.
FinishedHeadingLabel=Anbu is ready
FinishedLabelNoIcons=Open your music app and rescan your plugins.%n%nFL Studio: Options > Manage plugins > Find installed plugins. Anbu is listed under 4 Audio.%n%nQuick start: put Anbu on a vocal, open the presets at the top (Vocals > Lead Vocal - Smooth) and turn on Auto Gain to hear what it does at equal loudness.%n%nEnjoy.

[InstallDelete]
; replace an earlier version completely (old and new files are never mixed); the user's presets in Documents stay
Type: filesandordirs; Name: "{app}\Anbu.vst3"
; Anbu 1.0's uninstaller and guide (same AppId: the new uninstaller takes over)
Type: files; Name: "{commonpf64}\R4N\Anbu\unins000.*"
Type: files; Name: "{commonpf64}\R4N\Anbu\INSTALL.md"
Type: dirifempty; Name: "{commonpf64}\R4N\Anbu"
Type: dirifempty; Name: "{commonpf64}\R4N"

[Files]
Source: "{#PluginDir}\Anbu.vst3\*"; DestDir: "{app}\Anbu.vst3"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\INSTALL.md"; DestDir: "{commonpf64}\4 Audio\Anbu"; Flags: ignoreversion

[UninstallDelete]
Type: filesandordirs; Name: "{app}\Anbu.vst3"
Type: dirifempty; Name: "{commonpf64}\4 Audio\Anbu"
Type: dirifempty; Name: "{commonpf64}\4 Audio"
; Anbu 1.0 kept its uninstaller in Program Files\R4N\Anbu
Type: dirifempty; Name: "{commonpf64}\R4N\Anbu"
Type: dirifempty; Name: "{commonpf64}\R4N"

[Code]
// a host that has the plugin loaded keeps its file locked: say so instead of failing halfway
function PrepareToInstall (var NeedsRestart: Boolean): String;
var
  f: String;
begin
  Result := '';
  f := ExpandConstant ('{app}\Anbu.vst3\Contents\x86_64-win\Anbu.vst3');
  if FileExists (f) and not RenameFile (f, f + '.check') then
    Result := 'Anbu is in use (your music app has it loaded). Close the app and click Back, then Next to try again.'
  else if FileExists (f + '.check') then
    RenameFile (f + '.check', f);
end;
