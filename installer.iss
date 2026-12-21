#define AppName "Race Control Écurie"
#define AppVersion "0.21.0"
#define AppExe "GT7-Race-Control-Ecurie.exe"

[Setup]
; Même AppId depuis 0.7 : chaque version remplace la précédente (canaux Stable et Test).
AppId={{8D4D0B18-56DC-4F66-B286-CE425D978ED2}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
VersionInfoVersion=0.21.0.0
DefaultDirName={localappdata}\Programs\Race Control Ecurie
DefaultGroupName={#AppName}
OutputDir=Output
OutputBaseFilename=GT7-Race-Control-Ecurie-Setup-{#AppVersion}-test
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#AppExe}
CloseApplications=yes
LicenseFile=LICENSE.txt
SetupIconFile=racecontrol\assets\race-control.ico
; Demande à Windows de rafraîchir ses icônes en fin d'installation (raccourcis du Bureau).
ChangesAssociations=yes
AppPublisher=Race Control Écurie
AppCopyright=Copyright (C) 2026 glili35

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Files]
Source: "dist\GT7-Race-Control-Ecurie\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; IconFilename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; IconFilename: "{app}\{#AppExe}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Créer un raccourci sur le Bureau"; Flags: unchecked

[InstallDelete]
; Raccourcis de l'ancien nom (jusqu'à 0.19), remplacés par ceux de Race Control Écurie.
Type: files; Name: "{autoprograms}\GT7 Race Control Écurie (Test).lnk"
Type: files; Name: "{autodesktop}\GT7 Race Control Écurie (Test).lnk"
; Variante des versions compilées sans BOM UTF-8 (accent mal lu par Inno Setup).
Type: files; Name: "{autoprograms}\GT7 Race Control Ã‰curie (Test).lnk"
Type: files; Name: "{autodesktop}\GT7 Race Control Ã‰curie (Test).lnk"

[Run]
Filename: "{app}\{#AppExe}"; Description: "Lancer {#AppName}"; Flags: nowait postinstall skipifsilent
; Mise à jour automatique : l'application demande sa relance avec /RELAUNCH=1.
Filename: "{app}\{#AppExe}"; Flags: nowait; Check: ShouldRelaunch

[Code]
function ShouldRelaunch: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:RELAUNCH|0}') = '1');
end;
