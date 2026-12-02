; WhoSatHere Windows installer (Inno Setup 6).
;
; Build order (both run from the REPO ROOT -- PyInstaller writes dist/ relative
; to the current directory, so running it from packaging/ puts the output in
; packaging/dist/ where [Files] below will not find it):
;   1. pyinstaller packaging/whosathere.spec        -> dist/whosathere/
;   2. iscc packaging/installer.iss                 -> WhoSatHere-Setup.exe
;
; Installs per-user (no admin prompt) into {localappdata}\Programs\WhoSatHere,
; creates Start Menu + Desktop shortcuts, and registers in Windows
; "Add or remove programs" — the standard uninstaller (unins000.exe, created
; by Inno next to whosathere.exe) also removes the autostart entry, the
; Credential Manager secrets, and (after asking) the user's data folder, by
; invoking `whosathere-cli.exe uninstall` before files are deleted.
;
; The portable build's Uninstall.bat is deliberately excluded here: installed
; copies must be removed through Windows so the Add/Remove entry goes away too.

#define MyAppName "WhoSatHere"
#define MyAppVersion "1.1"
#define MyAppPublisher "WhoSatHere contributors"
#define MyAppURL "https://github.com/angochieuq/whosathere"
#define MyAppExeName "whosathere.exe"

[Setup]
AppId={{BB206174-4634-4AB7-AE53-5257A09A279C}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
; Display name for the Setup wizard captions and the "Apps & features" /
; "Add or remove programs" entry. A bare product name plus a separate version
; column reads as neither Vietnamese nor English; "WhoSatHere 1.0" is the same
; string in both. AppName (not this) is what {#MyAppName} keeps driving for
; the install folder, shortcuts and the mutex, so none of those grow a version
; number that would have to change on every release.
AppVerName={#MyAppName} {#MyAppVersion}
UninstallDisplayName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
; Repo root, not dist\. This is the one file end users are meant to download
; and double-click, so it should not be buried next to the PyInstaller output
; (dist\whosathere\ holds two exes and ~350MB of frozen libs -- picking the
; installer out of that is exactly the confusion this avoids). .gitignore
; already carries a /WhoSatHere-Setup.exe rule for this location.
OutputDir=..
OutputBaseFilename=WhoSatHere-Setup
SetupIconFile=..\assets\logo.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; Same mutex the app itself holds (single_instance.py) — Setup asks the user
; to close a running WhoSatHere instead of failing on locked files.
AppMutex=Global\WhoSatHere_SingleInstance_Mutex
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "vietnamese"; MessagesFile: "Vietnamese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\whosathere\*"; DestDir: "{app}"; Excludes: "Uninstall.bat"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  ResultCode: Integer;
  Params: String;
begin
  if CurUninstallStep = usUninstall then
  begin
    { Stop any running instance so files/registry aren't in use. }
    Exec(ExpandConstant('{cmd}'), '/c taskkill /im whosathere.exe /f', '',
         SW_HIDE, ewWaitUntilTerminated, ResultCode);
    { Clean autostart + Credential Manager secrets; optionally the data
      folder (enrolled faces, config, incidents) if the user says yes. }
    Params := 'uninstall --yes';
    if MsgBox('Also delete your data (enrolled faces, config, captured incidents)?'
              + #13#10
              + 'Xoa luon du lieu (khuon mat da dang ky, config, bang chung da chup)?',
              mbConfirmation, MB_YESNO) = IDYES then
      Params := Params + ' --delete-data';
    Exec(ExpandConstant('{app}\whosathere-cli.exe'), Params, '',
         SW_HIDE, ewWaitUntilTerminated, ResultCode);
  end;
end;
