; Installatore di Audislate (Inno Setup 6). Si compila con tools/crea_installatore.py dopo aver ricostruito dist\Audislate.
#define NomeApp "Audislate"
#define Versione "0.1.0"

[Setup]
AppId={{4AC9A479-7E39-49B4-B715-B4E7496B1E41}
AppName={#NomeApp}
AppVersion={#Versione}
DefaultDirName={autopf}\{#NomeApp}
DefaultGroupName={#NomeApp}
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=Audislate-setup
SetupIconFile=..\ui\risorse\audislate.ico
UninstallDisplayIcon={app}\Audislate.exe
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern

[Languages]
Name: "italian"; MessagesFile: "compiler:Languages\Italian.isl"

[Tasks]
Name: "desktopicon"; Description: "Crea un collegamento sul desktop"; Flags: unchecked

[Files]
Source: "..\dist\Audislate\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion; Excludes: "portable.txt,dati"

[Icons]
Name: "{group}\Audislate"; Filename: "{app}\Audislate.exe"
Name: "{autodesktop}\Audislate"; Filename: "{app}\Audislate.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Audislate.exe"; Description: "Avvia Audislate"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    MsgBox('Modelli, progetti e impostazioni non sono stati cancellati. ' +
           'Si trovano in %LOCALAPPDATA%\Audislate: puoi cancellarli a mano.', mbInformation, MB_OK);
end;
