; ==================================================================
;  Instalador de TrigoTV para Windows (Inno Setup 6)
;  Lo usa herramientas\compilar_windows.bat; también puedes abrirlo con Inno Setup
;  y pulsar "Compile". Resultado: dist\TrigoTV-Instalador.exe
; ==================================================================
#define Nombre "TrigoTV"
#define Version "1.0.0"
#define Exe "TrigoTV.exe"

[Setup]
AppId={{6F3E2C1A-8B4D-4C7E-9A21-5D0B7E9F3A11}
AppName={#Nombre}
AppVersion={#Version}
AppPublisher=IES Felipe Trigo (Móstoles)
DefaultDirName={autopf}\TrigoTV
DefaultGroupName={#Nombre}
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=TrigoTV-Instalador
SetupIconFile=..\app\icono.ico
UninstallDisplayIcon={app}\{#Exe}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; Instalación por usuario: no pide permisos de administrador
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
CloseApplications=yes

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "escritorio"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"

[Files]
Source: "..\dist\TrigoTV\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#Nombre}"; Filename: "{app}\{#Exe}"
Name: "{group}\Desinstalar {#Nombre}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#Nombre}"; Filename: "{app}\{#Exe}"; Tasks: escritorio

[Registry]
; El autoarranque lo crea el propio programa; aquí solo se borra al desinstalar
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "TrigoTV"; Flags: dontcreatekey uninsdeletevalue

[Run]
Filename: "{app}\{#Exe}"; Description: "Abrir {#Nombre} ahora"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{cmd}"; Parameters: "/C taskkill /IM {#Exe} /F"; Flags: runhidden; RunOnceId: "CerrarTrigoTV"
