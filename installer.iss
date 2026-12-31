; Instalador do ShortsEdit (Inno Setup 6)
#define MyAppName "ShortsEdit"
#define MyAppVersion "0.5.0"
#define MyAppPublisher "Hiseg-dev"
#define MyAppURL "https://github.com/Hiseg-dev/ShortsEdit"
#define MyAppExeName "ShortsEdit.exe"

[Setup]
AppId={{7E2A3E6B-5C1B-4E56-8C71-9D2B5A4F1C10}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}/releases
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=ShortsEdit_Setup_v{#MyAppVersion}
SetupIconFile=shortsedit\assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=LICENSE
InfoBeforeFile=docs\DIVULGACAO.md

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na Area de Trabalho"; GroupDescription: "Atalhos:"; Flags: unchecked

[Files]
Source: "dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Desinstalar {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Abrir {#MyAppName}"; Flags: nowait postinstall skipifsilent

[Code]
function NeedsFfmpeg(): Boolean;
var
  ResultCode: Integer;
begin
  Result := not Exec('cmd.exe', '/c where ffmpeg >nul 2>nul', '', SW_HIDE, ewWaitUntilTerminated, ResultCode) or (ResultCode <> 0);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and NeedsFfmpeg() then
    MsgBox('FFmpeg/FFprobe nao foram encontrados no PATH.' + #13#10 +
           'Instale o FFmpeg e adicione a pasta bin ao PATH para renderizar/baixar videos.',
           mbInformation, MB_OK);
end;
