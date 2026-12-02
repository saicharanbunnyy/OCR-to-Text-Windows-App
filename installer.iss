[Setup]
AppId={{B7D41E92-3A5C-4F68-8E21-6C9D0A7F1B34}
AppName=ocrdrop
AppVersion=0.1.0
DefaultDirName={autopf}\ocrdrop
DefaultGroupName=ocrdrop
PrivilegesRequired=lowest
OutputBaseFilename=ocrdrop-setup
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
Compression=lzma2
SolidCompression=yes

[Files]
Source: "dist\ocrdrop\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"

[Icons]
Name: "{group}\ocrdrop"; Filename: "{app}\ocrdrop.exe"
Name: "{autodesktop}\ocrdrop"; Filename: "{app}\ocrdrop.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\ocrdrop.exe"; Description: "Open ocrdrop"; Flags: nowait postinstall skipifsilent
