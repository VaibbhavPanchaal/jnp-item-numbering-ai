; Inno Setup 6 script for JNP AI Item Numbering System (Windows x64 CPU-only).
; DiskSpanning=yes with DiskSliceSize=1900000000 (~1.9 GB) guarantees every slice fits
; under GitHub Releases' 2 GB single-file upload limit.
; IMPORTANT: data\ is marked onlyifdoesntexist + uninsneveruninstall so upgrades preserve DB & photos.

#define MyAppName "JNP AI Item Numbering"
#define MyAppVersion "1.0.2"
#define MyAppPublisher "JNP Megastructures Limited"
#define MyAppExeName "JNP-ItemNumbering.exe"
#define StageDir "..\..\build-stage\JNP-ItemNumbering"

[Setup]
AppId={{8F3B9A20-4C11-4F88-9B7A-100100100101}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\JNP-ItemNumbering
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\..\dist-installer
OutputBaseFilename=JNP-ItemNumbering-Setup
Compression=lzma2/fast
SolidCompression=no
DiskSpanning=yes
DiskSliceSize=1900000000
SlicesPerDisk=1
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Dirs]
Name: "{app}\data"; Flags: uninsneveruninstall
Name: "{app}\data\images\orig"; Flags: uninsneveruninstall
Name: "{app}\data\images\thumbs"; Flags: uninsneveruninstall
Name: "{app}\data\backups"; Flags: uninsneveruninstall
Name: "{app}\data\logs"; Flags: uninsneveruninstall

[Files]
; App binaries, UI, runtime & AI models (updated cleanly on upgrades)
Source: "{#StageDir}\*"; DestDir: "{app}"; Excludes: "data\*"; Flags: ignoreversion recursesubdirs createallsubdirs

; Pre-seeded DB & data directory — NEVER overwrite or delete user data on upgrade/uninstall!
Source: "{#StageDir}\data\*"; DestDir: "{app}\data"; Flags: onlyifdoesntexist uninsneveruninstall skipifsourcedoesntexist recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
