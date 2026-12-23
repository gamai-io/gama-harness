; Inno Setup installer for GAMACODE - GAMA Harness (per-user, Windows x64).
; Build with: ISCC.exe /DMyAppVersion=1.0.0 /DBundleDir=dist\GAMACODE packaging\windows\gamacode.iss
#ifndef MyAppVersion
  #define MyAppVersion "0.0.0"
#endif
#ifndef BundleDir
  #define BundleDir "dist\GAMACODE"
#endif
#ifndef MyOutputDir
  #define MyOutputDir "..\..\dist"
#endif
#define MyAppName "GAMACODE"
#define MyAppPublisher "GAMA"
#define MyAppURL "https://gamai.io"

[Setup]
AppId={{8C8F6E7A-7D4F-4F6E-9A5B-2F6D6C0B2A11}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
DefaultDirName={localappdata}\GAMACODE
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#MyOutputDir}
OutputBaseFilename=GAMACODE-Setup-{#MyAppVersion}-windows-x64
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName={#MyAppName}
UninstallDisplayIcon={app}\app.ico
SetupLogging=yes
SetupIconFile=app.ico

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &Desktop shortcut"; GroupDescription: "Additional icons:"; Flags: checkedonce

[Files]
Source: "{#BundleDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "GAMACODE.vbs"; DestDir: "{app}"; Flags: ignoreversion
Source: "app.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\{#MyAppName}"; Filename: "{app}\GAMACODE-App.exe"; IconFilename: "{app}\app.ico"; WorkingDir: "{app}"; Comment: "GAMACODE - GAMA Harness"
Name: "{userdesktop}\{#MyAppName}"; Filename: "{app}\GAMACODE-App.exe"; IconFilename: "{app}\app.ico"; WorkingDir: "{app}"; Tasks: desktopicon; Comment: "GAMACODE - GAMA Harness"

[Run]
Filename: "{app}\GAMACODE-App.exe"; WorkingDir: "{app}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "taskkill.exe"; Parameters: "/IM gamacode.exe /F"; Flags: runhidden; RunOnceId: "StopGamacode"

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
