; SiftFlow Windows Installer Script (Inno Setup)
; Preserves user configurations, SQLite DB, backups, and quarantine in %USERPROFILE%\.siftflow

[Setup]
AppId={{8D6B5E2A-4C91-4E53-9D1A-91E4B17F30B2}
AppName=SiftFlow
AppVersion=1.3.0-beta.5
AppPublisher=SiftFlow Contributors
AppPublisherURL=https://github.com/ibarrolasegundo7-sketch/siftflow
AppSupportURL=https://github.com/ibarrolasegundo7-sketch/siftflow/issues
DefaultDirName={autopf}\SiftFlow
DefaultGroupName=SiftFlow
AllowNoIcons=yes
DisableDirPage=no
LicenseFile=..\LICENSE
OutputDir=..\dist
OutputBaseFilename=SiftFlow-Windows-x64-Setup
Compression=lzma
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "autostart"; Description: "Launch SiftFlow automatically on Windows startup"; GroupDescription: "Startup:"; Flags: unchecked

[Files]
Source: "..\dist\SiftFlow-Windows-x64.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\SiftFlow"; Filename: "{app}\SiftFlow-Windows-x64.exe"
Name: "{group}\Uninstall SiftFlow"; Filename: "{uninstallexe}"
Name: "{autodesktop}\SiftFlow"; Filename: "{app}\SiftFlow-Windows-x64.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "SiftFlow"; ValueData: """{app}\SiftFlow-Windows-x64.exe"""; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\SiftFlow-Windows-x64.exe"; Description: "{cm:LaunchProgram,SiftFlow}"; Flags: nowait postinstall skipifsilent
