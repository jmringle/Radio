; Inno Setup script: wraps the PyInstaller folder (dist\Matchet) in one installer, matchet-Windows-Setup.exe.
; Built by .github/workflows/matchet-app.yml, which runs from the matchet folder and passes the version:
;   ISCC.exe /DAppVersion=0.1.0 packaging\matchet.iss
;
; Why an installer and not a zip: Windows marks a downloaded zip as "from the internet", Explorer copies
; that mark onto every file it extracts, and .NET then refuses to load the window's Python.Runtime.dll
; ("Failed to resolve Python.Runtime.Loader.Initialize"). Files an installer writes don't get the mark.
; Only the setup file itself is marked, which at most makes SmartScreen ask once.
; Paths below are relative to this file (packaging\).

#ifndef AppVersion
  #error Pass the version: ISCC.exe /DAppVersion=0.1.0 packaging\matchet.iss
#endif

[Setup]
; Never change AppId: it's how Windows knows a newer setup is an update of the same app.
AppId={{A6F20594-B242-4A23-BF73-A3ACC9549172}
AppName=Matchet
AppVersion={#AppVersion}
AppPublisher=jmringle
AppPublisherURL=https://github.com/jmringle/Radio
DefaultDirName={autopf}\Matchet
DefaultGroupName=Matchet
DisableProgramGroupPage=yes
; Per user by default (no administrator needed; installs under %LOCALAPPDATA%\Programs). The setup's
; first screen still offers "all users" to anyone who wants it.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
; The build is 64-bit (GitHub's windows-latest runner).
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=matchet-Windows-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\Matchet.exe
SetupIconFile=Matchet.ico
UninstallDisplayName=Matchet

[InstallDelete]
; The app was called Dipstick until 2026-12-09. The same AppId makes this setup an update that
; installs into the old folder, and an update doesn't remove files the new version no longer lists,
; so take away the old exe and its shortcuts, which would still start the old app.
Type: files; Name: "{app}\Dipstick.exe"
Type: files; Name: "{autoprograms}\Dipstick.lnk"
Type: files; Name: "{autodesktop}\Dipstick.lnk"

[Files]
; The whole PyInstaller folder: Matchet.exe and the _internal folder beside it.
Source: "..\dist\Matchet\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Matchet"; Filename: "{app}\Matchet.exe"
Name: "{autodesktop}\Matchet"; Filename: "{app}\Matchet.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; Flags: unchecked

[Run]
Filename: "{app}\Matchet.exe"; Description: "Start Matchet"; Flags: nowait postinstall skipifsilent
