; Inno Setup 6: run build_windows.bat first, then compile this file.
[Setup]
AppName=Vantablack
AppVersion=1.14.0
DefaultDirName={autopf}\Vantablack
DefaultGroupName=Vantablack
PrivilegesRequired=lowest
SetupIconFile=logo.ico
OutputDir=installer
OutputBaseFilename=Vantablack-setup

[Files]
Source: "dist\Vantablack\*"; DestDir: "{app}"; Flags: recursesubdirs

[Icons]
Name: "{group}\Vantablack"; Filename: "{app}\Vantablack.exe"
Name: "{autodesktop}\Vantablack"; Filename: "{app}\Vantablack.exe"
