; installer.iss -- Inno Setup script for PicalocoAgent.
;
; Produces a single-file installer .exe from dist/PicalocoAgent/ (the folder
; build_exe.py assembles: PicalocoAgent.exe + _internal/ + runtime/ +
; vendor/ + workers/). Run build_exe.py FIRST -- this script only packages
; what's already there, it doesn't invoke PyInstaller itself.
;
; Compile with the Inno Setup Compiler (ISCC.exe), either via its GUI or, on
; the dev machine this was actually built on, a per-user install (not
; Program Files):
;     "C:\Users\si_wh\AppData\Local\Programs\Inno Setup 6\ISCC.exe" installer.iss
; (winget's install location varies by machine -- if ISCC.exe isn't there,
; check both that path and "C:\Program Files (x86)\Inno Setup 6\".)
; Output lands in dist\installer\PicalocoAgent-Setup-<version>.exe.
;
; Install scope is deliberately per-user, no admin rights required
; (PrivilegesRequired=lowest): the app writes vendor\config.toml and logs\
; next to its own exe on every run (see sync_runner.py), and the ODBC DSN it
; creates is a User DSN under HKCU (see src/odbc_setup.py) -- there is
; nothing here that needs, or should ask for, elevation on a volunteer's
; machine. Default install dir is the per-user Programs folder, not
; "Program Files" (which a non-admin account can't write to).
;
; AppVersion is set by hand below -- keep it in sync with src/version.py's
; __version__ when bumping (no build-time link between the two; both are
; small, rarely-changing, hand-edited values, same as elsewhere in this repo).
;
; --onedir, not --onefile (2026-09-12): see build_exe.py's own docstring --
; a real install on the dev machine vanished entirely (no folder, no
; uninstall registry entry) after Norton flagged it, most likely an
; auto-quarantine of the self-extracting --onefile exe rather than an Inno
; failure. --onedir avoids the %TEMP% self-extraction step that heuristic
; AV keys on. Desktop shortcut now defaults to CHECKED (was unchecked) --
; a real user lost track of where the installed app was after a normal
; install completed; a desktop icon by default is a cheap way to avoid a
; repeat, independent of the AV question.
;
; 0.3.0: the window is now an Edge WebView2 page (pywebview), not Tkinter.
; WebView2 ships with Windows 10/11 but can be missing on old or stripped
; installs, so Microsoft's Evergreen bootstrapper (assets\MicrosoftEdgeWebview2Setup.exe,
; downloaded from https://go.microsoft.com/fwlink/p/?LinkId=2124703 -- not
; committed) is bundled and run silently ONLY when WebView2Installed() says
; it's absent. The bootstrapper itself downloads the runtime, so this needs
; internet on first install on such a machine.
;
; 0.4.0: sync goes through the agent API over HTTPS with the registration
; key. No Tailscale and no database password are needed on the PC.

#define MyAppName "Picaloco Agent"
#define MyAppVersion "0.4.0"
#define MyAppPublisher "RAT / picaloco"
#define MyAppExeName "PicalocoAgent.exe"
#define MySourceDir "dist\PicalocoAgent"

[Setup]
AppId={{8F2C6D5E-9B7A-4B2E-9C1D-2E6C9F3E7A11}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\PicalocoAgent
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=dist\installer
OutputBaseFilename=PicalocoAgent-Setup-{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
; No custom icon shipped yet (assets/ is empty) -- uses Inno's default.
UninstallDisplayIcon={app}\{#MyAppExeName}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional shortcuts:"

[Files]
; Ship the exe, its --onedir _internal/ support folder, the portable
; runtime, and the vendored scripts/workers as-is. config.toml/logs are NOT
; part of the source tree (build_exe.py doesn't generate them) -- the app
; creates both fresh in {app} on first real run.
Source: "{#MySourceDir}\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#MySourceDir}\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#MySourceDir}\runtime\*"; DestDir: "{app}\runtime"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#MySourceDir}\vendor\*"; DestDir: "{app}\vendor"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#MySourceDir}\workers\*"; DestDir: "{app}\workers"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "assets\MicrosoftEdgeWebview2Setup.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall skipifsourcedoesntexist; Check: not WebView2Installed

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{tmp}\MicrosoftEdgeWebview2Setup.exe"; Parameters: "/silent /install"; StatusMsg: "Installing Microsoft Edge WebView2 Runtime..."; Flags: skipifdoesntexist; Check: not WebView2Installed
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Generated at runtime, not part of [Files] -- clean them up explicitly so
; an uninstall doesn't leave a half-empty {app} folder behind. vendor/logs
; is where the vendored scripts land their own ./logs (their subprocess cwd
; is {app}\vendor -- see sync_runner.py's VENDOR_DIR). Deliberately NOT
; touching %LOCALAPPDATA%\PicalocoAgent\config.json (local_config.py) --
; that holds the admin's FileMaker connection + registration key, which
; should survive an uninstall/reinstall (e.g. an upgrade), same reasoning as
; any normal Windows app keeping its user settings.
Type: filesandordirs; Name: "{app}\vendor\config.toml"
Type: filesandordirs; Name: "{app}\vendor\logs"

[Code]
const
  WebView2ClientKey = 'Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';

function HasRuntimeVersion(RootKey: Integer; SubKey: String): Boolean;
var
  Version: String;
begin
  Result := RegQueryStringValue(RootKey, SubKey, 'pv', Version)
            and (Version <> '') and (Version <> '0.0.0.0');
end;

{ Microsoft's documented detection: a non-empty "pv" under the runtime's
  EdgeUpdate client key, machine-wide (WOW6432Node) or per-user. }
function WebView2Installed: Boolean;
begin
  Result := HasRuntimeVersion(HKLM, 'SOFTWARE\WOW6432Node\' + WebView2ClientKey)
         or HasRuntimeVersion(HKCU, 'Software\' + WebView2ClientKey);
end;
