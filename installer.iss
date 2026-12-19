#define AppName "GFAC Ambulance Call Reconciliation"
#define AppVersion "0.1.0"
#define AppExe "GFAC_Ambulance_Reconciliation.exe"

[Setup]
AppId={{A9A51BA8-CC10-4D0B-9D0C-8D5B9D7F4A31}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\GFAC Ambulance Call Reconciliation
DefaultGroupName={#AppName}
OutputDir=installer_output
OutputBaseFilename=GFAC_Ambulance_Reconciliation_Setup
SetupIconFile=assets\gfac_app.ico
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=admin
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#AppExe}

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"

[Files]
Source: "dist\GFAC_Ambulance_Reconciliation\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Launch {#AppName}"; Flags: postinstall nowait skipifsilent
