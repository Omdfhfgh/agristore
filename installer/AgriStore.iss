; AgriStore (المخزن) — Windows installer
;
; Built by ISCC from the GitHub Actions workflow:
;   ISCC.exe /DAppVersion=1.0.0 installer\AgriStore.iss
;
; It packages the PyInstaller one-folder output in dist\AgriStore into a single
; setup file. Per-user by default (no administrator rights needed, installs to
; %LOCALAPPDATA%\Programs\AgriStore); the user can still choose "install for all
; users" in the wizard, which asks for elevation.
;
; The customer's database and license live in %LOCALAPPDATA%\AgriStore\ (the app
; creates them on first launch), so they are outside {app} and are never touched
; by an upgrade or by the uninstaller.

#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

#define AppName "AgriStore"
#define AppDisplayName "المخزن — لإدارة المبيعات والمخزون"
#define AppExeName "AgriStore.exe"
#define AppPublisher "AgriStore"
#define SourceDir "..\dist\AgriStore"

[Setup]
; A stable AppId keeps one entry in Apps & features across upgrades.
AppId={{539465CA-C053-4F34-92DE-100825568411}
AppName={#AppDisplayName}
AppVersion={#AppVersion}
AppVerName={#AppDisplayName} {#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\AgriStore
DefaultGroupName={#AppDisplayName}
DisableProgramGroupPage=yes
DisableDirPage=auto
AllowNoIcons=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\release
OutputBaseFilename=AgriStore-Setup-{#AppVersion}
SetupIconFile=..\assets\app_icon.ico
UninstallDisplayIcon={app}\{#AppExeName}
UninstallDisplayName={#AppDisplayName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no
MinVersion=10.0

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppDisplayName}"; Filename: "{app}\{#AppExeName}"; IconFilename: "{app}\{#AppExeName}"; IconIndex: 0
Name: "{autodesktop}\{#AppDisplayName}"; Filename: "{app}\{#AppExeName}"; IconFilename: "{app}\{#AppExeName}"; IconIndex: 0; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "{cm:LaunchProgram,{#AppDisplayName}}"; Flags: nowait postinstall skipifsilent
