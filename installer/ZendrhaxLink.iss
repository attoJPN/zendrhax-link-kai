; Instalador de Zendrhax Link (Inno Setup 6).
; No se compila a mano: installer\build.ps1 prepara build\stage y llama a ISCC
; con /DAppVersion, /DStage y /DOutput.
;
; Se instala solo para el usuario actual, sin pedir permisos de administrador.
; Los datos del usuario (vinculación con Muse, permisos, historial) viven en
; %LOCALAPPDATA%\MuseWindows y el instalador nunca los toca; al desinstalar se
; pregunta si se borran, con "No" por defecto.

#ifndef AppVersion
  #define AppVersion "0.1.143-kai.1"
#endif
#ifndef AppVersionNumeric
  #define AppVersionNumeric "0.1.143.1"
#endif
#ifndef Stage
  #define Stage "..\build\stage"
#endif
#ifndef Output
  #define Output "..\dist"
#endif

#define AppName "Zendrhax Link"
#define AppExe "ZendrhaxLink.exe"
; Como se llamaba hasta la 0.1.14: al actualizar se cierra y se quita lo que dejó.
#define OldExe "MuseWindows.exe"
#define OldName "Muse para" + " Windows"
#define RunKey "Software\Microsoft\Windows\CurrentVersion\Run"
#define RunName "MuseWindows"

[Setup]
AppId={{6F0B8C52-3D0E-4B7C-9C1E-5A6D2E7B41F3}
AppName={#AppName}
AppVersion={#AppVersion}
; Kai（フォーク）: AppId・インストール先・データフォルダはバニラと同一にし、置き換え更新として
; 設定・ペアリングを引き継ぐ。表示名だけKaiと分かるようにする。
AppVerName={#AppName} Kai {#AppVersion}
AppPublisher=Zendrhax Link Kai (fork of Zendrhax Link)
VersionInfoVersion={#AppVersionNumeric}
DefaultDirName={localappdata}\Programs\ZendrhaxLink
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.19041
DisableProgramGroupPage=yes
DisableDirPage=yes
DisableReadyPage=yes
DisableWelcomePage=no
; Kai: バニラの前回インストール言語（スペイン語）を引き継がず、常に言語選択を表示する。
; 既定の選択はWindowsのUI言語で判定し、日本語Windowsでは日本語が選ばれる。
ShowLanguageDialog=yes
LanguageDetectionMethod=uilanguage
UsePreviousLanguage=no
WizardStyle=modern
SetupIconFile=..\app\Assets\zendrhax-link.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName} Kai
Compression=lzma2/max
SolidCompression=yes
; No interrumpir tareas ni la devolución del Bluetooth durante una actualización.
CloseApplications=no
; El registro anterior contiene una eliminación recursiva de {app}. No heredar esa regla.
UninstallLogMode=overwrite
OutputDir={#Output}
OutputBaseFilename=ZendrhaxLink-Kai-Setup-{#AppVersion}

[Languages]
; Japanese.isl viene con Inno Setup 6.5.0+ (traducción oficial).
; Kai: 検出に失敗した場合の既定を日本語にするため ja を先頭に置く。
Name: "ja"; MessagesFile: "compiler:Languages\Japanese.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[CustomMessages]
es.CloseApp=Cierra Zendrhax Link desde el icono de la bandeja y espera a que termine de devolver el Bluetooth antes de continuar.
en.CloseApp=Quit Zendrhax Link from the system tray and wait for Bluetooth to be returned before continuing.
ja.CloseApp=タスクトレイからZendrhax Linkを終了し、Bluetoothが返されるまで待ってから続けてください。
es.TaskDesktop=Crear un acceso directo en el escritorio
en.TaskDesktop=Create a desktop shortcut
ja.TaskDesktop=デスクトップにショートカットを作成する
es.TaskStartup=Abrir Zendrhax Link al iniciar Windows, para que tu PC esté siempre disponible
en.TaskStartup=Open Zendrhax Link when Windows starts, so your PC is always available
ja.TaskStartup=Windows起動時にZendrhax Linkを開く（PCを常時利用可能にするため）
es.OpenNow=Abrir Zendrhax Link ahora
en.OpenNow=Open Zendrhax Link now
ja.OpenNow=今すぐZendrhax Linkを開く
es.NoWebView=Zendrhax Link necesita Microsoft Edge WebView2 para mostrar el chat y en este PC no está instalado.%n%nPuedes seguir con la instalación. Después, instala WebView2 desde la página de Microsoft (busca «WebView2 Runtime») y abre Muse de nuevo.
en.NoWebView=Zendrhax Link needs Microsoft Edge WebView2 to show the chat, and it is not installed on this PC.%n%nYou can continue. Afterwards, install WebView2 from Microsoft's site (search for "WebView2 Runtime") and open Muse again.
ja.NoWebView=Zendrhax Linkはチャット表示にMicrosoft Edge WebView2が必要ですが、このPCにはインストールされていません。%n%nインストールは続行できます。完了後、MicrosoftのサイトからWebView2をインストールし（「WebView2 Runtime」で検索）、Museを開き直してください。
es.DeleteData=¿Borrar también tus datos de Zendrhax Link en este PC?%n%nSe quitaría la vinculación de este PC con Muse, tus permisos, el historial y la sesión de muse.ai. No se puede deshacer.%n%nSi piensas volver a instalar Muse, elige «No».
en.DeleteData=Also delete your Zendrhax Link data on this PC?%n%nThis removes this PC's link with Muse, your permissions, the history and the muse.ai session. It cannot be undone.%n%nIf you plan to install Muse again, choose "No".
ja.DeleteData=このPCのZendrhax Linkのデータも削除しますか？%n%nこのPCとMuseの連携、権限、履歴、muse.aiのセッションが削除されます。元に戻せません。%n%n再インストールする予定がある場合は「いいえ」を選んでください。

[Tasks]
Name: "desktopicon"; Description: "{cm:TaskDesktop}"
Name: "startup"; Description: "{cm:TaskStartup}"

[Files]
Source: "{#Stage}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[InstallDelete]
; Lo que dejó una versión con el nombre anterior: su ejecutable y sus accesos directos.
Type: files; Name: "{app}\MuseWindows.exe"
Type: files; Name: "{app}\MuseWindows.dll"
Type: files; Name: "{app}\MuseWindows.deps.json"
Type: files; Name: "{app}\MuseWindows.runtimeconfig.json"
Type: files; Name: "{app}\MuseWindows.pri"
Type: files; Name: "{app}\Assets\muse.ico"
; Del Python 3.13 que se repartía hasta la 0.1.143: lo que el 3.14 no sustituye. Sin esto quedaría ahí, sin parches.
Type: files; Name: "{app}\python\python313.dll"
Type: files; Name: "{app}\python\DLLs\python_lib.cat"
Type: files; Name: "{app}\python\Lib\_compression.py"
Type: files; Name: "{app}\python\Lib\string.py"
Type: files; Name: "{app}\python\Lib\_pyrepl\_minimal_curses.py"
Type: files; Name: "{app}\python\Lib\_pyrepl\curses.py"
Type: files; Name: "{app}\python\Lib\pathlib\_abc.py"
Type: files; Name: "{app}\python\Lib\site-packages\*.cp313-win_amd64.pyd"
Type: files; Name: "{app}\python\Lib\site-packages\websockets\*.cp313-win_amd64.pyd"
Type: files; Name: "{app}\python\Lib\site-packages\winrt\*.cp313-win_amd64.pyd"
Type: files; Name: "{autoprograms}\{#OldName}.lnk"
Type: files; Name: "{autodesktop}\{#OldName}.lnk"
; Kai: バニラ名のショートカットを消し、Kai名で作り直す（重複残留防止）。
Type: files; Name: "{autoprograms}\{#AppName}.lnk"
Type: files; Name: "{autodesktop}\{#AppName}.lnk"

[Icons]
Name: "{autoprograms}\{#AppName} Kai"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName} Kai"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; La identidad con la que la app muestra sus notificaciones (la escribe la app al abrirse).
Root: HKCU; Subkey: "Software\Classes\AppUserModelId\MuseWindows.App"; Flags: dontcreatekey uninsdeletekey
; La marca de que las rutinas ya tuvieron sello (la escribe la app).
Root: HKCU; Subkey: "Software\ZendrhaxLink"; Flags: dontcreatekey uninsdeletekey
; La entrada «Enseñar a Muse» del menú del Explorador (la escribe la app si el dueño la enciende en Ajustes).
Root: HKCU; Subkey: "Software\Classes\*\shell\ZendrhaxLink.Show"; Flags: dontcreatekey uninsdeletekey

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:OpenNow}"; Flags: nowait postinstall skipifsilent
; Cuando la app se actualiza sola lanza el instalador en silencio con /RELAUNCH=1.
Filename: "{app}\{#AppExe}"; Flags: nowait; Check: WantsRelaunch

[UninstallRun]
; El modo aislado deja marcas de Windows en las carpetas cerradas del dueño: se quitan antes de borrar el motor.
Filename: "{app}\python\python.exe"; Parameters: "-s -E -B -X utf8 -m musewin unseal"; WorkingDir: "{app}\engine"; Flags: runhidden; RunOnceId: "ZendrhaxUnseal"

[UninstallDelete]
; Lo temporal y las cachés de los comandos del modo aislado.
Type: filesandordirs; Name: "{%USERPROFILE}\AppData\LocalLow\ZendrhaxLink"
; Inno elimina solo los archivos del inventario. Se conservan los archivos ajenos.
Type: dirifempty; Name: "{app}"

[Code]
const
  RunKey = '{#RunKey}';
  RunName = '{#RunName}';
  WebViewClient = 'Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';

var
  TasksShown: Boolean;
  Upgrading: Boolean;   { ya había una versión instalada }
  HadStartup: Boolean;  { y arrancaba con Windows }

{ La app mantiene el mutex hasta que termina el cierre del motor. }
function AppRunning: Boolean;
begin
  Result := CheckForMutexes('Local\ZendrhaxLink.Running') or CheckForMutexes('Local\MuseWindowsEngine');
end;

{ La app se actualizó a sí misma y quiere volver a abrirse al terminar. }
function WantsRelaunch: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:RELAUNCH|0}') = '1');
end;

function Installed: Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\{#AppExe}')) or FileExists(ExpandConstant('{app}\{#OldExe}'));
end;

function HasWebView: Boolean;
var
  Version: String;
begin
  Result :=
    (RegQueryStringValue(HKLM32, 'SOFTWARE\' + WebViewClient, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0')) or
    (RegQueryStringValue(HKCU, 'Software\' + WebViewClient, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0'));
end;

function InitializeSetup: Boolean;
begin
  if not HasWebView then
    SuppressibleMsgBox(CustomMessage('NoWebView'), mbInformation, MB_OK, IDOK);
  Result := True;
end;

{ Al actualizar, la casilla de inicio con Windows muestra lo que hay ahora. }
procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = wpSelectTasks) and not TasksShown then
  begin
    TasksShown := True;
    if Installed then
    begin
      if RegValueExists(HKCU, RunKey, RunName) then
        WizardSelectTasks('startup')
      else
        WizardSelectTasks('!startup');
    end;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Attempt: Integer;
begin
  Upgrading := Installed;
  HadStartup := RegValueExists(HKCU, RunKey, RunName);
  if WantsRelaunch then
    for Attempt := 1 to 60 do
    begin
      if not AppRunning then Break;
      Sleep(500);
    end;
  if AppRunning then
    Result := CustomMessage('CloseApp')
  else
    Result := '';
end;

{ En una actualización silenciosa no hay casilla que mirar: se respeta lo que había. }
function WantsStartup: Boolean;
begin
  if WizardSilent and Upgrading then
    Result := HadStartup
  else if WizardSilent then
    Result := False     { instalación silenciosa nueva (winget): nadie eligió arrancar con Windows }
  else
    Result := WizardIsTaskSelected('startup');
end;

{ El mismo valor que escribe la app desde Configuración. }
procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    if WantsStartup then
      RegWriteStringValue(HKCU, RunKey, RunName, '"' + ExpandConstant('{app}\{#AppExe}') + '" --tray')
    else
      RegDeleteValue(HKCU, RunKey, RunName);
  end;
end;

function InitializeUninstall: Boolean;
begin
  Result := not AppRunning;
  if not Result then
    SuppressibleMsgBox(CustomMessage('CloseApp'), mbInformation, MB_OK, IDOK);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
  begin
    RegDeleteValue(HKCU, RunKey, RunName);
    { En una desinstalación silenciosa nunca se borran los datos. }
    if not UninstallSilent then
      if MsgBox(CustomMessage('DeleteData'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(ExpandConstant('{localappdata}\MuseWindows'), True, True, True);
  end;
end;
