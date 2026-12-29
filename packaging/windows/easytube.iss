; Instalador de EasyTube para Windows (Inno Setup 6).
; packaging/build.py lo compila así:
;   ISCC /DAppVersion=2.0.0 /DDistDir=<dist\EasyTube> /DIconFile=<easytube.ico> /O<dist> easytube.iss

#ifndef AppVersion
  #define AppVersion "2.0.0"
#endif
#ifndef DistDir
  #define DistDir "..\..\dist\EasyTube"
#endif
#ifndef IconFile
  #define IconFile "..\assets\easytube.ico"
#endif

[Setup]
AppId={{6F0B6C1E-9A57-4E4B-9C34-3E2B7A1D5E21}
AppName=EasyTube
AppVersion={#AppVersion}
AppVerName=EasyTube {#AppVersion}
AppPublisher=lexmares
AppPublisherURL=https://github.com/lexmares/EasyTube2
DefaultDirName={autopf}\EasyTube
DefaultGroupName=EasyTube
DisableProgramGroupPage=yes
; Se instala para el usuario actual, sin pedir permisos de administrador
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputBaseFilename=EasyTube-{#AppVersion}-Setup
SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\EasyTube.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#DistDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\EasyTube"; Filename: "{app}\EasyTube.exe"
Name: "{autodesktop}\EasyTube"; Filename: "{app}\EasyTube.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\EasyTube.exe"; Description: "{cm:LaunchProgram,EasyTube}"; Flags: nowait postinstall skipifsilent
