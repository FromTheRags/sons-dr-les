; Inno Setup Script for Sons Drôles
; SEE THE DOCUMENTATION FOR DETAILS ON CREATING INNO SETUP SCRIPT FILES!

#define MyAppName "Sons Drôles"
; Version from the git tag, passed by CI: ISCC /DMyAppVersion=... /DMyAppVersionNumeric=...
#ifndef MyAppVersion
  #define MyAppVersion "dev"
#endif
#ifndef MyAppVersionNumeric
  #define MyAppVersionNumeric "0.0.0"
#endif
#define MyAppPublisher "FromTheRags"
#define MyAppURL "https://github.com/FromTheRags/sons-droles"
#define MyAppExeName "sons-droles.exe"

[Setup]
; NOTE: The value of AppId uniquely identifies this application.
AppId={{BFB1691F-B18B-4351-9E0A-A0FB91581901}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
VersionInfoVersion={#MyAppVersionNumeric}
VersionInfoProductTextVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
OutputDir=..\dist
OutputBaseFilename=sons-droles-setup-{#MyAppVersion}
SetupIconFile=..\assets\sons.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; No admin rights needed: installs for the current user by default
; (%LOCALAPPDATA%\Programs), with an option to install for all users.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog commandline

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; The SDL 1.2 and SDL 3 versions share this AppId and install folder: remove the
; DLLs already there, so switching versions leaves no stale libraries behind.
Type: files; Name: "{app}\*.dll"

[Files]
Source: "..\dist\sons-droles-windows\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\sons-droles-windows\assets\*"; DestDir: "{app}\assets"; Flags: ignoreversion recursesubdirs
Source: "..\dist\sons-droles-windows\assets\*"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\sons-droles-windows\*.dll"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\sons-droles-windows\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\sons-droles-windows\OFL.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\sons-droles-windows\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent
