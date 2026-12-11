; Instalador de Wii Gamepad para Windows (Inno Setup 6).
; Lo construye .github/workflows/windows.yml después de PyInstaller:
;   iscc /DVersion=1.5-pruebas /DDist=..\..\dist\WiiGamepad /DViGEm=ruta\ViGEmBusSetup_x64.msi wii-gamepad.iss
; Instala el programa y, si falta, el driver ViGEmBus (el mando de Xbox virtual) sin preguntar nada.

#ifndef Version
  #define Version "0.0-dev"
#endif
#ifndef Dist
  #define Dist "..\..\dist\WiiGamepad"
#endif
#ifndef ViGEm
  #define ViGEm "ViGEmBusSetup_x64.msi"
#endif

[Setup]
AppId={{6F1C2B7E-5A43-4F0B-9E1D-57A1C0D3B2A9}
AppName=Wii Gamepad
AppVersion={#Version}
AppPublisher=AlexDev07
AppPublisherURL=https://github.com/AlexGameDev07/wii-gamepad
AppSupportURL=https://github.com/AlexGameDev07/wii-gamepad/issues
DefaultDirName={autopf}\Wii Gamepad
DefaultGroupName=Wii Gamepad
DisableProgramGroupPage=yes
; El driver ViGEmBus necesita administrador.
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\..\LICENSE
SetupIconFile=wii-gamepad.ico
UninstallDisplayIcon={app}\WiiGamepad.exe
OutputDir=..\..\dist
OutputBaseFilename=WiiGamepad-{#Version}-instalador
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; Al actualizar desde la app: cierra la que esté abierta y no la reabre él (eso lo hace [Run]).
CloseApplications=force
RestartApplications=no

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "escritorio"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"

[Files]
Source: "{#Dist}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "TERCEROS.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#ViGEm}"; DestDir: "{tmp}"; DestName: "ViGEmBusSetup_x64.msi"; Flags: deleteafterinstall; Check: FaltaViGEmBus

[Icons]
Name: "{group}\Wii Gamepad"; Filename: "{app}\WiiGamepad.exe"; WorkingDir: "{app}"
Name: "{group}\Desinstalar Wii Gamepad"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Wii Gamepad"; Filename: "{app}\WiiGamepad.exe"; WorkingDir: "{app}"; Tasks: escritorio

[Registry]
; «Abrir al iniciar Windows» (lo pone la ventana): se quita al desinstalar.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "Wii Gamepad"; Flags: uninsdeletevalue dontcreatekey

[Run]
Filename: "msiexec.exe"; Parameters: "/i ""{tmp}\ViGEmBusSetup_x64.msi"" /qn /norestart"; StatusMsg: "Instalando el driver del mando virtual (ViGEmBus)..."; Flags: waituntilterminated; Check: FaltaViGEmBus
Filename: "{app}\WiiGamepad.exe"; Description: "Abrir Wii Gamepad ahora"; Flags: postinstall nowait skipifsilent
; Actualizando desde la app (/SILENT): se vuelve a abrir sola, como el usuario y no como administrador.
Filename: "{app}\WiiGamepad.exe"; Flags: nowait runasoriginaluser; Check: WizardSilent

[Code]
// ViGEmBus registra su servicio al instalarse: si ya está, no se toca (lo puede usar otro programa).
function FaltaViGEmBus: Boolean;
begin
  Result := not RegKeyExists(HKLM, 'SYSTEM\CurrentControlSet\Services\ViGEmBus');
end;
