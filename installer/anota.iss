; Instalador do anota.aqui para Windows (por usuario).
; Compile com: "C:\Users\Admin\AppData\Local\Programs\Inno Setup 6\ISCC.exe" installer\anota.iss

#define AppName "anota.aqui"
#define AppVersion "0.2.0.71"
#define AppDisplay "0.2.0-dev.71"
#define AppPublisher "anota.aqui"
#define AppUrl "https://anotaaqui.github.io/"

[Setup]
AppId={{8F1F2B7E-2E1B-4C7B-9E64-2C5A6D1A0B31}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppDisplay}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppUrl}
AppSupportURL={#AppUrl}
DefaultDirName={localappdata}\anota.aqui\app
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=anota-aqui-setup-{#AppDisplay}
SetupIconFile=..\site\assets\anota.ico
UninstallDisplayIcon={app}\anota.ico
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no
AllowNoIcons=yes
LicenseFile=..\LICENSE

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar atalhos na Área de Trabalho"; GroupDescription: "Atalhos:"
Name: "startupicon"; Description: "Abrir o anota.aqui ao iniciar o Windows"; GroupDescription: "Atalhos:"; Flags: unchecked

[Files]
Source: "build\dist\anota-console\*"; DestDir: "{app}\console"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\core\dist\anota-core.exe"; DestDir: "{app}\bin"; Flags: ignoreversion
Source: "..\core\dist\SHA256SUMS"; DestDir: "{app}\bin"; Flags: ignoreversion
Source: "..\scripts\stop-anota.ps1"; DestDir: "{app}\scripts"; Flags: ignoreversion
Source: "start-installed.ps1"; DestDir: "{app}\scripts"; Flags: ignoreversion
Source: "post-install.ps1"; DestDir: "{app}\scripts"; Flags: ignoreversion
Source: "..\site\assets\anota.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\anota.aqui"; Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""{app}\scripts\start-installed.ps1"""; WorkingDir: "{app}"; IconFilename: "{app}\anota.ico"
Name: "{group}\Parar anota.aqui"; Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""{app}\scripts\stop-anota.ps1"""; WorkingDir: "{app}"; IconFilename: "{app}\anota.ico"
Name: "{autodesktop}\anota.aqui"; Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""{app}\scripts\start-installed.ps1"""; WorkingDir: "{app}"; IconFilename: "{app}\anota.ico"; Tasks: desktopicon
Name: "{autodesktop}\Parar anota.aqui"; Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""{app}\scripts\stop-anota.ps1"""; WorkingDir: "{app}"; IconFilename: "{app}\anota.ico"; Tasks: desktopicon
Name: "{userstartup}\anota.aqui"; Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""{app}\scripts\start-installed.ps1"""; WorkingDir: "{app}"; IconFilename: "{app}\anota.ico"; Tasks: startupicon

[Run]
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""{app}\scripts\post-install.ps1"""; StatusMsg: "Configurando Firefox e BiDi..."; Flags: runhidden waituntilterminated
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""{app}\scripts\start-installed.ps1"""; Description: "Abrir o anota.aqui agora"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""{app}\scripts\stop-anota.ps1"""; Flags: runhidden waituntilterminated; RunOnceId: "StopAnota"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\console"
Type: filesandordirs; Name: "{app}\bin"
Type: filesandordirs; Name: "{app}\scripts"
Type: files; Name: "{autodesktop}\anota.aqui (WhatsApp).lnk"
Type: files; Name: "{group}\anota.aqui (WhatsApp).lnk"

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var
  ResultCode: Integer;
  StopScript: String;
begin
  if CurStep = ssInstall then
  begin
    StopScript := ExpandConstant('{app}\scripts\stop-anota.ps1');
    if FileExists(StopScript) then
      Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -File "' + StopScript + '"', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  end;
end;
