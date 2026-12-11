#ifndef MyAppVersion
  #define MyAppVersion "0.2.0"
#endif

[Setup]
AppId={{B7F4E2D1-8A3C-4E9F-9B61-31A0E7C5D201}
AppName=mini-agent
AppVersion={#MyAppVersion}
AppPublisher=JustHeart31
AppPublisherURL=https://github.com/JustHeart31/mini-agent
AppSupportURL=https://github.com/JustHeart31/mini-agent/issues
DefaultDirName={autopf}\mini-agent
DefaultGroupName=mini-agent
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\release-out
OutputBaseFilename=mini-agent-setup-x64
SetupIconFile=..\build\icon.ico
UninstallDisplayIcon={app}\mini-agent.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ChangesEnvironment=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional shortcuts:"
Name: "addtopath"; Description: "Add mini-agent to &PATH (run 'mini-agent' in any terminal)"; GroupDescription: "System integration:"

[Files]
Source: "..\dist\mini-agent\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\mini-agent"; Filename: "{app}\mini-agent.exe"; WorkingDir: "{%USERPROFILE}"; IconFilename: "{app}\mini-agent.exe"
Name: "{group}\Uninstall mini-agent"; Filename: "{uninstallexe}"
Name: "{autodesktop}\mini-agent"; Filename: "{app}\mini-agent.exe"; WorkingDir: "{%USERPROFILE}"; IconFilename: "{app}\mini-agent.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\mini-agent.exe"; Description: "Launch mini-agent now"; WorkingDir: "{%USERPROFILE}"; Flags: nowait postinstall skipifsilent

[Code]
const
  EnvKey = 'Environment';

procedure AddToUserPath(const Dir: string);
var
  PathVal: string;
  UpperPath, UpperDir: string;
begin
  if not RegQueryStringValue(HKEY_CURRENT_USER, EnvKey, 'Path', PathVal) then
    PathVal := '';

  UpperPath := ';' + UpperCase(PathVal) + ';';
  UpperDir := ';' + UpperCase(Dir) + ';';
  if Pos(UpperDir, UpperPath) > 0 then
    Exit;

  if (PathVal <> '') and (Copy(PathVal, Length(PathVal), 1) <> ';') then
    PathVal := PathVal + ';';
  PathVal := PathVal + Dir;
  RegWriteExpandStringValue(HKEY_CURRENT_USER, EnvKey, 'Path', PathVal);
end;

procedure RemoveFromUserPath(const Dir: string);
var
  PathVal: string;
  UpperPath, UpperDir: string;
  P: Integer;
begin
  if not RegQueryStringValue(HKEY_CURRENT_USER, EnvKey, 'Path', PathVal) then
    Exit;

  UpperPath := ';' + UpperCase(PathVal) + ';';
  UpperDir := ';' + UpperCase(Dir) + ';';
  P := Pos(UpperDir, UpperPath);
  if P = 0 then
    Exit;

  Delete(PathVal, P, Length(Dir) + 1);
  if (Length(PathVal) > 0) and (Copy(PathVal, 1, 1) = ';') then
    Delete(PathVal, 1, 1);
  if (Length(PathVal) > 0) and (Copy(PathVal, Length(PathVal), 1) = ';') then
    Delete(PathVal, Length(PathVal), 1);

  RegWriteExpandStringValue(HKEY_CURRENT_USER, EnvKey, 'Path', PathVal);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and WizardIsTaskSelected('addtopath') then
    AddToUserPath(ExpandConstant('{app}'));
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    RemoveFromUserPath(ExpandConstant('{app}'));
end;
