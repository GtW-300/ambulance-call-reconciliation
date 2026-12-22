#define MyAppName "GFAC Ambulance Call Reconciliation"
#define MyAppVersion "0.2.0"
#define MyAppExeName "GFAC_Ambulance_Reconciliation.exe"

[Setup]
AppId={{B7B4F318-39E2-4C1B-A74C-9C47E4A10F51}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName={autopf}\GFAC Ambulance Call Reconciliation
DefaultGroupName=GFAC Ambulance Call Reconciliation
OutputDir=installer_output
OutputBaseFilename=GFAC_Ambulance_Reconciliation_Setup_{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=admin
SetupIconFile=assets\gfac_app.ico
UninstallDisplayIcon={app}\{#MyAppExeName}

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"

[Files]
Source: "dist\GFAC_Ambulance_Reconciliation\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\GFAC Ambulance Call Reconciliation"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\GFAC Ambulance Call Reconciliation"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch GFAC Ambulance Call Reconciliation"; Flags: postinstall nowait skipifsilent
