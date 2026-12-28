[Setup]
AppId={{8D6B67D9-1B2C-4F18-9A42-7C1234567890}
AppName=Student Card Data Entry Automator
AppVersion=1.0.1
AppPublisher=Student Card Automator
DefaultDirName={autopf}\Student Card Automator
DefaultGroupName=Student Card Automator
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=dist\installer
OutputBaseFilename=StudentCardAutomator-Setup
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\StudentCardAutomator\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Student Card Data Entry Automator"; Filename: "{app}\StudentCardAutomator.exe"
Name: "{autodesktop}\Student Card Data Entry Automator"; Filename: "{app}\StudentCardAutomator.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\StudentCardAutomator.exe"; Description: "Launch Student Card Data Entry Automator"; Flags: nowait postinstall skipifsilent
