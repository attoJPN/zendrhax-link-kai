"""El asistente de vinculación: lo que hay detrás de «Vincular» en Conexión.

Windows no sabe emitir el anuncio Bluetooth que la app de Muse busca, así que
la vinculación se hace una vez con el SDK oficial dentro de WSL, prestándole
el adaptador Bluetooth unos minutos. Antes eran cinco pasos a mano en una
terminal; esto los da por el usuario, comprobando cada uno:

1. ``wsl``: WSL instalado y al día, y Windows capaz de arrancar su máquina
   virtual (administrador; la primera vez pide reiniciar).
2. ``linux``: un Ubuntu propio, ``MuseVincular``, que no toca los del usuario.
3. ``usbipd``: usbipd-win, que es quien presta dispositivos USB a WSL.
4. ``share``: permiso para prestar el adaptador Bluetooth (administrador). Se da solo cuando el dueño
   acepta vincular y se retira al acabar, salga bien o mal: mientras dura, usbipd escucha en la red local.
5. ``pair``: prestar el adaptador, prepararlo, vincular con el móvil y devolverlo.

- Nada se instala ni se presta sin que el dueño lo pida desde la app; el paso
  5 necesita además su confirmación expresa (``lend``), porque Windows se
  queda sin Bluetooth mientras dura.
- **El adaptador siempre vuelve a Windows**: al acabar, al fallar y al
  cancelar. Si el motor muere a medias, queda una marca y lo devuelve al
  arrancar.
- La copia de la identidad y del token que la vinculación deja dentro del
  Linux se borra al terminar.
- A la app solo le llegan códigos y el registro técnico; los textos son suyos.
- Probado de principio a fin solo con el adaptador Realtek de un PC; con
  otros, el script pide a kernel.org el firmware que el núcleo eche en falta.
"""

from __future__ import annotations

import collections
import contextlib
import ctypes
import json
import logging
import os
import queue
import re
import subprocess
import threading
import time
from ctypes import wintypes
from pathlib import Path
from typing import Callable

from musegadget import config

from musewin import elevated, secret_store

log = logging.getLogger(__name__)

DISTRO = "MuseVincular"
UBUNTU = "Ubuntu-24.04"
MIN_WSL = (2, 6, 0)             # con la que se probó: su núcleo trae el controlador btusb
WINGET_ID = "dorssel.usbipd-win"
STEPS = ("wsl", "linux", "usbipd", "share", "pair")
OWNER = "wsl-managed.json"
MARKER = "bluetooth-lent.json"
# Dentro del Linux puede haber una copia de las claves: se borra al acabar y, si no se pudo, al arrancar y de
# vez en cuando. La marca solo se quita cuando es seguro que la copia ya no está.
COPY = "linux-copy.pending"
COPY_WAITS = (600, 1800, 3600, 6 * 3600)        # segundos entre un intento y el siguiente; el último se repite
# usbipd comparte un dispositivo hasta que se le diga lo contrario, también tras reiniciar, y su servicio
# escucha en la red local. Si el permiso lo dio esta app, lo retira al acabar de vincular.
SHARED = "bluetooth-shared.json"
LXSS = r"Software\Microsoft\Windows\CurrentVersion\Lxss"
LINUX_STATE = "/var/lib/musegadget-windows"     # donde pair.sh deja la copia de identidad y token
BACK_WAIT_S = 60
KEYS_TRIES = 8              # cada una espera unos segundos a que otro programa suelte el archivo de las claves
IDENTITY_WAIT_S = 20        # lo que se espera a que Windows apunte la distribución recién creada
AWAKE_S = 3600              # lo más que se mantiene despierto el Linux de vinculación

# Instalar WSL como administrador. El wsl.exe que trae Windows a veces solo dice que no está
# instalado (visto el 2026-12-11 en un PC nuevo, lanzado sin ventana): si no lo instala él, se
# baja el instalador oficial de Microsoft, se comprueba su firma y se instala. Sin comillas dobles.
# Se baja a una carpeta nueva que solo pueden tocar los administradores: en la del usuario, otro
# programa suyo podría cambiar el archivo entre la comprobación y la instalación. Los programas de
# Windows van por su ruta, no por el PATH, que es del usuario.
WSL_RELEASE = "https://api.github.com/repos/microsoft/WSL/releases/latest"
_INSTALL_WSL = r"""
$ProgressPreference = 'SilentlyContinue'
$windows = [Environment]::GetFolderPath('Windows')
$system = [Environment]::GetFolderPath('System')
$real = Join-Path ([Environment]::GetFolderPath('ProgramFiles')) 'WSL\wsl.exe'
if (-not (Test-Path $real)) { & (Join-Path $system 'wsl.exe') --install --no-distribution }
if (-not (Test-Path $real)) {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $arch = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { 'arm64' } else { 'x64' }
    $asset = (Invoke-RestMethod -UseBasicParsing -Uri '%s').assets |
        Where-Object { $_.name -like ('wsl.*.' + $arch + '.msi') } | Select-Object -First 1
    if (-not $asset) { 'No hay instalador de WSL para este equipo.'; exit 21 }
    'Descargando ' + $asset.name + ' de github.com/microsoft/WSL (' + [int]($asset.size / 1MB) + ' MB)'
    $box = Join-Path $windows ('Temp\zendrhax-wsl-' + [guid]::NewGuid().ToString('N'))
    $acl = New-Object Security.AccessControl.DirectorySecurity
    $acl.SetAccessRuleProtection($true, $false)
    foreach ($sid in 'S-1-5-32-544', 'S-1-5-18') {
        $who = New-Object Security.Principal.SecurityIdentifier $sid
        $acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule($who, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow')))
    }
    $folder = New-Object IO.DirectoryInfo $box
    if ($PSVersionTable.PSEdition -eq 'Core') { [IO.FileSystemAclExtensions]::Create($folder, $acl) } else { $folder.Create($acl) }
    try {
        $msi = Join-Path $box $asset.name
        Invoke-WebRequest -UseBasicParsing -Uri $asset.browser_download_url -OutFile $msi
        $signed = Get-AuthenticodeSignature $msi
        if ($signed.Status -ne 'Valid' -or $signed.SignerCertificate.Subject -notmatch 'O=Microsoft Corporation') {
            'El instalador de WSL descargado no lleva la firma de Microsoft: no se instala.'; exit 22
        }
        $done = Start-Process (Join-Path $system 'msiexec.exe') -Wait -PassThru -ArgumentList ('/i ' + [char]34 + $msi + [char]34 + ' /quiet /norestart')
    } finally {
        Remove-Item $box -Recurse -Force -ErrorAction SilentlyContinue
    }
    'Instalador de WSL: codigo ' + $done.ExitCode
}
if (-not (Test-Path $real)) { 'WSL sigue sin instalarse.'; exit 23 }
& $real --install --no-distribution
$code = $LASTEXITCODE
try { 'MUSE_VMP=' + (Get-WindowsOptionalFeature -Online -FeatureName VirtualMachinePlatform -ErrorAction Stop).State }
catch { 'MUSE_VMP=Unknown' }
exit $code
""".strip() % WSL_RELEASE
# La última línea dice cómo queda el componente de Windows que WSL necesita: «Enabled» es que ya
# funciona; «EnablePending», que falta reiniciar. Cualquier otra cosa se trata como pendiente.
_VM_STATE = re.compile(r"MUSE_VMP=(\w+)")

# WSL 2 es una máquina virtual: sin el componente «Plataforma de máquina virtual», sin el hipervisor
# de Windows en marcha o con la virtualización apagada en la BIOS, el Linux no llega a crearse (visto
# el 2026-12-13 en el PC de un usuario). Esto solo mira, sin administrador. Con el hipervisor en
# marcha no hace falta saber más; el resto (unos segundos) solo se pregunta si no lo está o si se pide.
_VM_LOOK = (
    "$all = %s; $f = 0; $c = $null; "
    "$s = try { Get-CimInstance Win32_ComputerSystem -ErrorAction Stop } catch { $null }; "
    "$h = if ($s) { [bool]$s.HypervisorPresent } else { $null }; "
    "if ($all -or $h -ne $true) { "
    "$f = try { [int](Get-CimInstance Win32_OptionalFeature -Filter ('Name=' + [char]39 + 'VirtualMachinePlatform' "
    "+ [char]39) -ErrorAction Stop).InstallState } catch { 0 }; "
    "$c = try { Get-CimInstance Win32_Processor -ErrorAction Stop | Select-Object -First 1 } catch { $null } }; "
    "ConvertTo-Json -Compress @{ feature = $f; hypervisor = $h; "
    "firmware = if ($c) { [bool]$c.VirtualizationFirmwareEnabled } else { $null } }")
_VM_FEATURE = {1: "enabled", 2: "disabled", 3: "absent"}
# Activar el componente, como administrador. DISM devuelve 3010 cuando queda pendiente de reiniciar.
# Como administrador, cada programa por su ruta de Windows: nunca uno que se encuentre en el PATH del usuario.
_SYSTEM = "[Environment]::GetFolderPath('System')"
_ENABLE_VM = (f"& (Join-Path {_SYSTEM} 'dism.exe') /online /enable-feature /featurename:VirtualMachinePlatform /all "
              "/norestart; exit $LASTEXITCODE")
_UPDATE_WSL = f"& (Join-Path {_SYSTEM} 'wsl.exe') --update"
_VM_ENABLED = (0, 3010)
# Lo que WSL escribe, en cualquier idioma, cuando no puede arrancar su máquina virtual.
_NO_VM = re.compile(r"HCS_E_HYPERV_NOT_INSTALLED|0x80370102|VirtualMachinePlatform", re.IGNORECASE)
VM_PROBLEMS = {"feature_off": "vm_feature_off", "firmware_off": "vm_firmware_off",
               "not_running": "vm_not_running", "unavailable": "vm_unavailable"}


def vm_problem(vm: dict, refused: bool = False) -> str:
    """Por qué Windows no puede arrancar la máquina virtual de WSL 2; vacío si puede.

    Se da por bueno salvo que el hipervisor no esté en marcha (entonces es seguro que no puede) o
    que el propio WSL lo haya rechazado (``refused``). ``firmware`` solo significa algo sin
    hipervisor: con él en marcha, Windows siempre dice que no.
    """
    feature, hypervisor = vm.get("feature"), vm.get("hypervisor")
    if hypervisor is not False and not refused:
        return ""
    if feature == "disabled":
        return "feature_off"            # lo activa la app, con permiso de administrador
    if hypervisor is False and feature != "absent":
        return "firmware_off" if vm.get("firmware") is False else "not_running"
    return "unavailable"

LOG_LINES = 400
# Firmware que se sabe que pide cada adaptador (VID:PID), para no recargar el controlador de más.
KNOWN_FIRMWARE = {
    "13D3:3586": ("rtl_bt/rtl8852cu_fw_v2.bin", "rtl_bt/rtl8852cu_fw.bin", "rtl_bt/rtl8852cu_config.bin"),
    "2357:0604": ("rtl_bt/rtl8761bu_fw.bin", "rtl_bt/rtl8761bu_config.bin"),  # TP-Link UB500 v3 (RTL8761BU)
}
_SETUP_PROBLEMS = {10: "packages_failed", 11: "no_btusb", 12: "no_controller", 13: "no_controller"}
_VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)")
_BUSID = re.compile(r"\d+-\d+(\.\d+)*\Z")
_VID_PID = re.compile(r"VID_([0-9A-F]{4})&PID_([0-9A-F]{4})", re.IGNORECASE)
_OPEN = re.compile(r"como (MuseGadget[\w-]*)")
_RESULT = re.compile(r"Resultado: (\w+)")
# pair_wsl.py espera al dueño: el código que enseñan los dos aparatos, o un móvil que ya lo pasó otra vez.
_ASK = re.compile(r"^ZL-(?:CONFIRMAR (\d+)|CODIGO (\d+) (\d{6}))$")
CONFIRM_TIMEOUT_S = 55          # el móvil espera 60 s
CODE_TIMEOUT_S = 25             # el Bluetooth corta un emparejado parado 30 s
_CONTROL = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|[\x00-\x08\x0b-\x1f]")
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# Qué programa no dejó que Windows soltara un dispositivo: lo apunta el propio Windows, con campos que no cambian con
# el idioma. Se lee sin administrador.
_BLOCKERS_LOOK = (
    "$since = (Get-Date).AddSeconds(-%d); ConvertTo-Json -Compress -InputObject @(Get-WinEvent -FilterHashtable "
    "@{ LogName = 'System'; ProviderName = 'Microsoft-Windows-Kernel-PnP'; Id = 225; StartTime = $since } "
    "-ErrorAction SilentlyContinue | ForEach-Object { $told = @{}; "
    "foreach ($one in ([xml]$_.ToXml()).Event.EventData.Data) { $told[$one.Name] = $one.'#text' }; "
    "@{ device = $told.DeviceInstance; program = $told.ProcessName } })")
# Piezas de Windows: decirle al dueño que las cierre no sirve de nada (o le deja sin escritorio).
_NOT_TO_CLOSE = {"", "system", "svchost", "services", "wudfhost", "explorer", "dwm", "winlogon", "wininit", "csrss",
                 "lsass", "taskhostw", "runtimebroker", "sihost", "fontdrvhost", "usbipd"}


class Problem(Exception):
    """Algo que el dueño tiene que saber, con su código para la app."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code, self.detail = code, detail


class Declined(Exception):
    """El dueño rechazó el aviso de administrador de Windows."""


class Stopped(Exception):
    """El dueño canceló."""


def _text(data: bytes) -> str:
    if data.count(b"\x00") > len(data) // 4:
        return data.decode("utf-16-le", "replace")
    return data.decode("utf-8", "replace")


def _clean(line: str) -> str:
    return _CONTROL.sub("", line).strip()


def _system_program(argv: list[str]) -> list[str]:
    """Los programas de Windows, por su ruta: uno del mismo nombre en el PATH del usuario recibiría el token."""
    if argv and argv[0].lower() in ("wsl.exe", "taskkill", "taskkill.exe"):
        name = argv[0] if argv[0].lower().endswith(".exe") else argv[0] + ".exe"
        return [os.path.join(elevated.system_folder(), name), *argv[1:]]
    if argv and argv[0].lower() == "winget":
        return [_winget() or os.path.join(elevated.system_folder(), "winget.exe"), *argv[1:]]
    return argv


def _winget() -> str | None:
    """El winget de Microsoft, en la carpeta de su paquete, que solo Windows cambia: el del PATH es un alias en
    una carpeta del usuario, y cualquiera puede poner otro delante."""
    count, size = wintypes.UINT(0), wintypes.UINT(0)
    family = "Microsoft.DesktopAppInstaller_8wekyb3d8bbwe"
    try:
        kernel = ctypes.windll.kernel32
        kernel.GetPackagesByPackageFamily(family, ctypes.byref(count), None, ctypes.byref(size), None)
        if not count.value:
            return None
        names, text = (ctypes.c_wchar_p * count.value)(), ctypes.create_unicode_buffer(size.value)
        if kernel.GetPackagesByPackageFamily(family, ctypes.byref(count), names, ctypes.byref(size), text):
            return None
        for name in names:
            room = wintypes.UINT(1024)
            folder = ctypes.create_unicode_buffer(room.value)
            if kernel.GetPackagePathByFullName(name, ctypes.byref(room), folder):
                continue
            program = os.path.join(folder.value, "winget.exe")
            if os.path.isfile(program):
                return program
    except (AttributeError, OSError):
        pass
    return None


class Tools:
    """El PC de verdad. Las pruebas ponen otro."""

    def __init__(self, shell: str = "powershell.exe") -> None:
        self.shell = shell

    def registered(self) -> dict[str, str | None] | None:
        """Los Linux que Windows tiene apuntados: identidad y nombre (``None`` si ese no se deja leer).

        ``None`` en lugar de la lista es que no se pudo preguntar, que no es lo mismo que no haber ninguno.
        No depende de que WSL responda: quitar un Linux borra su apunte.
        """
        import winreg
        found: dict[str, str | None] = {}
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, LXSS) as root:
                for index in range(winreg.QueryInfoKey(root)[0]):
                    key = winreg.EnumKey(root, index)
                    try:
                        with winreg.OpenKey(root, key) as distro:
                            found[key] = str(winreg.QueryValueEx(distro, "DistributionName")[0])
                    except FileNotFoundError:
                        continue            # no es un Linux
                    except OSError:
                        found[key] = None
        except FileNotFoundError:
            return {}                       # este usuario nunca ha tenido ninguno
        except OSError:
            return None
        return found

    def distro_id(self, name: str) -> str | None:
        # La identidad de registro cambia al reinstalar una distribución con el mismo nombre.
        return next((key for key, found in (self.registered() or {}).items()
                     if found is not None and found.casefold() == name.casefold()), None)

    def _env(self) -> dict:
        return {**os.environ, "WSL_UTF8": "1", "NO_COLOR": "1"}

    def run(self, argv: list[str], timeout_s: float = 60) -> tuple[int, str]:
        """Ejecuta y espera. (código de salida, lo que escribió); -1 si no arrancó o tardó demasiado."""
        try:
            done = subprocess.run(_system_program(argv), capture_output=True, timeout=timeout_s, stdin=subprocess.DEVNULL,
                                  env=self._env(), creationflags=_NO_WINDOW)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return -1, type(exc).__name__
        return done.returncode, _text(done.stdout + done.stderr)

    def stream(self, argv: list[str], timeout_s: float, on_line: Callable[[str], None],
               stop: threading.Event, secret: dict[str, str] | None = None,
               answer: Callable[[str], str | None] | None = None) -> int:
        """Como ``run``, pero entrega cada línea según sale. ``Stopped`` si el dueño cancela.

        ``secret``: variables de entorno solo para ese programa, que WSL pasa al Linux (``WSLENV``): ni en la
        línea de comandos, que otros programas ven, ni en un archivo.
        """
        env = self._env()
        if secret:
            env = {**env, **secret}
            env["WSLENV"] = ":".join(filter(None, [env.get("WSLENV", ""), *(f"{name}/u" for name in secret)]))
        try:
            child = subprocess.Popen(_system_program(argv), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     stdin=subprocess.PIPE if answer else subprocess.DEVNULL,
                                     env=env, creationflags=_NO_WINDOW)
        except OSError as exc:
            on_line(f"{argv[0]}: {exc}")
            return -1
        chunks: queue.Queue[bytes | None] = queue.Queue()

        def read() -> None:
            with contextlib.suppress(OSError, ValueError):
                while True:
                    data = child.stdout.read1(4096)
                    if not data:
                        break
                    chunks.put(data)
            chunks.put(None)

        threading.Thread(target=read, daemon=True).start()
        deadline, pending, ended = time.monotonic() + timeout_s, b"", False
        while not ended:
            try:
                data = chunks.get(timeout=0.2)
            except queue.Empty:
                data = b""
            if data is None:
                ended, data = True, b"\n"
            pending += data
            *lines, pending = re.split(rb"[\r\n]+", pending)
            for raw in lines:
                line = _clean(_text(raw))
                if any(char.isalnum() for char in line):    # sin las barras de progreso
                    on_line(line)
                reply = answer(line) if answer else None
                if reply is not None:
                    with contextlib.suppress(OSError, ValueError):
                        child.stdin.write(reply.encode("ascii") + b"\n")
                        child.stdin.flush()
            if not ended and (stop.is_set() or time.monotonic() > deadline):
                subprocess.run(_system_program(["taskkill", "/PID", str(child.pid), "/T", "/F"]), capture_output=True,
                               creationflags=_NO_WINDOW)
                child.wait(10)
                if stop.is_set():
                    raise Stopped()
                return -1
        try:
            return child.wait(10)
        except subprocess.TimeoutExpired:
            return -1

    def hold(self, argv: list[str]) -> subprocess.Popen | None:
        """Deja un programa en marcha, sin esperar por él, hasta ``release``."""
        try:
            return subprocess.Popen(_system_program(argv), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    stdin=subprocess.DEVNULL, env=self._env(), creationflags=_NO_WINDOW)
        except OSError:
            return None

    def release(self, held: subprocess.Popen | None) -> None:
        if held is not None and held.poll() is None:
            subprocess.run(_system_program(["taskkill", "/PID", str(held.pid), "/T", "/F"]), capture_output=True,
                           creationflags=_NO_WINDOW)

    def admin(self, command: str, timeout_s: float) -> tuple[int, str]:
        """Una orden de PowerShell como administrador, con el aviso de Windows por medio."""
        try:
            result = elevated.run("$env:WSL_UTF8 = '1'; " + command, str(Path.home()), timeout_s, self.shell)
        except elevated.Declined:
            raise Declined() from None
        except elevated.Failed as exc:
            raise Problem("admin_failed", str(exc)) from None
        if result.get("error"):
            raise Problem("admin_failed", str(result["error"]))
        code = -1 if result.get("timed_out") else int(result.get("exit_code", -1))
        return code, f"{result.get('stdout', '')}\n{result.get('stderr', '')}".strip()

    def wsl_installed(self) -> bool:
        # Sin WSL, el wsl.exe de Windows se queda esperando una tecla para instalarlo: no se le pregunta.
        return (Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "WSL" / "wsl.exe").is_file()

    def usbipd(self) -> str | None:
        # Solo el instalado en Archivos de programa: se ejecuta como administrador, y uno del PATH podría ser otro.
        usual = Path(elevated._known_folder(0x26) or r"C:\Program Files") / "usbipd-win" / "usbipd.exe"
        return str(usual) if usual.is_file() else None

    def has_winget(self) -> bool:
        return _winget() is not None

    def _powershell(self, script: str) -> str:
        code, out = self.run([self.shell, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command",
                              "[Console]::OutputEncoding = [Text.Encoding]::UTF8; " + script], 40)
        return out if code == 0 else ""

    def radios(self) -> list[dict]:
        """Los adaptadores Bluetooth que Windows tiene ahora: ``instance``, ``name`` y ``status``."""
        out = self._powershell(
            "ConvertTo-Json -Compress -InputObject @(Get-PnpDevice -Class Bluetooth -PresentOnly "
            "-ErrorAction SilentlyContinue | Where-Object { $_.InstanceId -notmatch '^(BTH|SWD)' } | "
            "ForEach-Object { @{ instance = $_.InstanceId; name = $_.FriendlyName; status = \"$($_.Status)\" } })")
        try:
            found = json.loads(out.strip() or "[]")
        except ValueError:
            return []
        return [radio for radio in found if isinstance(radio, dict) and radio.get("instance")]

    def status(self, instance: str) -> str:
        """Cómo ve Windows ese dispositivo: ``OK``, ``Error``… o vacío si no está."""
        quoted = instance.replace("'", "''")
        return self._powershell(f"\"$((Get-PnpDevice -InstanceId '{quoted}' -ErrorAction SilentlyContinue).Status)\"").strip()

    def blockers(self, instance: str, last_s: float) -> list[str]:
        """Los programas (``steam.exe``) que en los últimos ``last_s`` segundos impidieron soltar ese dispositivo."""
        try:
            found = json.loads(self._powershell(_BLOCKERS_LOOK % (int(last_s) + 1)).strip() or "[]")
        except ValueError:
            return []
        names = [str(one.get("program") or "").strip().rsplit("\\", 1)[-1] for one in found if isinstance(one, dict)
                 and str(one.get("device") or "").strip().upper() == instance.upper()] if isinstance(found, list) else []
        return list(dict.fromkeys(names))

    def virtual_machine(self, full: bool = False) -> dict:
        """Lo que WSL 2 necesita para arrancar: ``feature`` (el componente de Windows: ``enabled``,
        ``disabled``, ``absent`` o ``unknown``), ``hypervisor`` y ``firmware`` (o ``None`` si no se supo).
        Con el hipervisor en marcha, lo demás solo se pregunta con ``full``."""
        try:
            found = json.loads(self._powershell(_VM_LOOK % ("$true" if full else "$false")).strip() or "{}")
        except ValueError:
            found = {}
        if not isinstance(found, dict):
            found = {}
        return {"feature": _VM_FEATURE.get(found.get("feature"), "unknown"),
                "hypervisor": found.get("hypervisor") if isinstance(found.get("hypervisor"), bool) else None,
                "firmware": found.get("firmware") if isinstance(found.get("firmware"), bool) else None}

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)


def scripts_dir() -> Path:
    """``engine/tools/wsl``, tanto en el proyecto como instalado."""
    return Path(__file__).resolve().parent.parent / "tools" / "wsl"


def unix_path(path: Path) -> str:
    """Una ruta de Windows tal como se ve desde WSL (``/mnt/c/...``)."""
    text = str(path)
    if len(text) < 3 or text[1] != ":" or not text[0].isalpha():
        raise Problem("bad_location", text)
    return f"/mnt/{text[0].lower()}/" + text[3:].replace("\\", "/")


class Assistant:
    """Lleva la vinculación paso a paso. Una sola tarea a la vez, en su propio hilo."""

    def __init__(self, tools: Tools, folder: Path, state_dir: Path, has_token: Callable[[], bool],
                 paired: Callable[[], bool], on_change: Callable[[dict], None] | None = None,
                 on_log: Callable[[list[str]], None] | None = None, on_paired: Callable[[], None] | None = None,
                 scripts: Path | None = None) -> None:
        self.tools, self.folder, self.state_dir = tools, folder, state_dir
        self.has_token, self.paired = has_token, paired
        self.on_change, self.on_log, self.on_paired = on_change, on_log, on_paired
        self.scripts = scripts or scripts_dir()
        self.log: collections.deque[str] = collections.deque(maxlen=LOG_LINES)
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._facts: dict | None = None
        self._busy = False
        self._running: str | None = None
        self._failed: str | None = None
        self._stage: str | None = None
        self._confirm: bool | None = None       # «¿es tu móvil?»: lo que respondió el dueño
        self._confirmed = threading.Event()
        self._code = ""
        self._problem: dict | None = None
        self._closing = False
        self._ready = False
        self._restart = False
        self._phone_name = ""
        self._accepted = False
        self._bluetooth = "ok"
        self._just_paired = False
        self._vm: dict | None = None        # lo último que se vio de la virtualización de Windows
        self._vm_refused = False            # WSL dijo que no podía arrancar, y el componente está apagado
        self._said = 0
        self._copy_turn, self._copy_timer = 0, None
        self.distro = DISTRO
        self._owner = self.folder / OWNER
        self._return_instance = ""
        self._share_unknown = False
        try:
            name = json.loads(self._owner.read_text(encoding="utf-8"))["name"]
            if isinstance(name, str) and re.fullmatch(r"MuseVincular(?:-[0-9a-f]{8})?", name):
                self.distro = name
        except (OSError, ValueError, TypeError, KeyError):
            pass

    def _owned(self) -> bool:
        try:
            owner = json.loads(self._owner.read_text(encoding="utf-8"))
            return (owner["name"] == self.distro and bool(owner["id"])
                    and owner["id"] == self.tools.distro_id(self.distro))
        except (OSError, ValueError, TypeError, KeyError):
            return False

    # ------------------------------------------------------------ lo que ve la app

    def snapshot(self) -> dict:
        facts = self._facts or {}
        adapter = facts.get("adapter") or {}
        return {
            "event": "pairing", "distro": self.distro,
            "known": self._facts is not None,
            "steps": [{"id": step, "state": self._state(step)} for step in STEPS],
            "busy": self._busy, "stage": self._stage, "ready": self._ready, "problem": self._problem,
            "phone_name": self._phone_name, "phone_again": self._stage == "phone" and self._accepted,
            "adapter": adapter.get("name") or "", "phone_code": self._code,
            "restart": self._restart, "bluetooth": self._bluetooth, "linux": bool(facts.get("linux")),
            "wsl_current": bool(facts.get("wsl", {}).get("current")), "vm": facts.get("vm", {}).get("cause", ""),
            "paired": bool(facts.get("paired")), "just_paired": self._just_paired,
            "shared": bool(adapter.get("shared")), "forced_shared": bool(adapter.get("forced")),
            # Mientras se vincula la hay a propósito; en cualquier otro momento, sobra.
            "copy_left": self._running != "pair" and (self.folder / COPY).exists(),
        }

    def _state(self, step: str) -> str:
        if self._running == step:
            return "running"
        if self._failed == step:
            return "failed"
        return "done" if self._done(step) else "todo"

    def _done(self, step: str) -> bool:
        facts = self._facts or {}
        if step == "wsl":
            return bool(facts.get("wsl", {}).get("ok"))
        if step == "linux":
            return bool(facts.get("linux"))
        if step == "usbipd":
            return bool(facts.get("usbipd"))
        if step == "share":
            return bool(facts.get("adapter", {}).get("shared"))
        return bool(facts.get("paired"))

    def _emit(self) -> None:
        if self.on_change is not None:
            self.on_change(self.snapshot())

    def _say(self, text: str) -> None:
        lines = [line for line in (_clean(raw) for raw in str(text).splitlines()) if line]
        if not lines:
            return
        self.log.extend(lines)
        self._said += len(lines)
        if self.on_log is not None:
            self.on_log(lines)

    def _tail(self, count: int = 3) -> str:
        return " / ".join(list(self.log)[-count:])[:600]

    # ------------------------------------------------------------ mirar

    def _marker(self) -> dict | None:
        try:
            value = json.loads((self.folder / MARKER).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return value if isinstance(value, dict) and _BUSID.match(str(value.get("busid", ""))) else None

    def _no_owner_yet(self) -> None:
        """Apunta que la app no tiene todavía ningún Linux suyo. Uno que ya se llame así no se da por suyo: el
        nombre lo pone cualquiera, y ahí dentro se pasa el token."""
        if self._owner.exists():
            return
        try:
            self._record({"name": "", "id": ""})
        except OSError as exc:
            log.warning("pairing assistant: could not record the Linux owner: %s", type(exc).__name__)

    def look(self) -> dict:
        """Qué hay ya en este PC. Solo apunta, la primera vez, de quién es el Linux de vinculación."""
        tools = self.tools
        version = None
        if tools.wsl_installed():
            code, out = tools.run(["wsl.exe", "--version"], 30)
            found = _VERSION.search(out) if code == 0 else None
            version = tuple(int(part) for part in found.groups()) if found else None
        linux = False
        if version is not None:
            code, out = tools.run(["wsl.exe", "--list", "--quiet"], 30)
            listed = {line.strip().lower() for line in out.splitlines()} if code == 0 else set()
            if code == 0:
                self._no_owner_yet()
            linux = self.distro.lower() in listed and self._owned()
        usbipd, devices = tools.usbipd(), []
        if usbipd:
            code, out = tools.run([usbipd, "state"], 30)
            if code == 0:
                with contextlib.suppress(ValueError, AttributeError, TypeError):
                    devices = [device for device in json.loads(out).get("Devices", []) if isinstance(device, dict)]
        if self._vm is None:
            self._vm = tools.virtual_machine(full=self._vm_refused)
        cause = vm_problem(self._vm, self._vm_refused)
        current = version is not None and version >= MIN_WSL
        facts = {
            # «ok» es el paso entero: WSL al día y Windows capaz de arrancar su máquina virtual.
            "wsl": {"installed": version is not None, "current": current, "ok": current and not cause},
            "vm": {**self._vm, "cause": cause},
            "linux": linux, "usbipd": usbipd,
            "adapter": self._adapter(tools.radios(), devices),
            "token": self.has_token(), "paired": self.paired(),
        }
        self._facts = facts
        adapter = facts["adapter"]
        if self._marker() and (not adapter["known"] or not adapter["busid"]
                               or (not adapter["lent"] and not adapter["working"] and self._bluetooth == "unknown")):
            self._bluetooth = "unknown"
        elif adapter["lent"]:
            self._bluetooth = "lent"
        elif adapter["forced"] and not adapter["present"]:
            # Compartido a la fuerza y sin prestar: Windows no lo tiene
            # hasta el unbind, pero la devolución ya terminó.
            self._bluetooth = "unknown"
        elif (adapter["usb"] and adapter["instance"] and not adapter["working"]
              and (not adapter["shared"] or adapter["present"])):
            # Está en Windows, pero Windows no lo arranca. Compartido y ausente de la clase
            # Bluetooth es lo esperado tras un bind forzado, no una avería; si la radio
            # volvió con estado de error, sí lo es aunque siga compartido.
            self._bluetooth = "broken"
        else:
            self._bluetooth = "ok"
        return facts

    def _adapter(self, radios: list[dict], devices: list[dict]) -> dict:
        def busid_of(device: dict | None) -> str:
            busid = str(device.get("BusId", "")) if device else ""
            return busid if _BUSID.match(busid) else ""

        def device_for(instance: str) -> dict | None:
            if not instance:
                return None
            exact = next((one for one in devices
                          if str(one.get("InstanceId", "")).upper() == instance.upper()), None)
            if exact is not None:
                return exact
            # Adaptador compuesto: Windows lista la función Bluetooth como
            # USB\\VID_xxxx&PID_yyyy&MI_00\\... y usbipd el dispositivo padre
            # USB\\VID_xxxx&PID_yyyy\\...; se busca por VID/PID. También lee
            # marcas viejas que guardaron la función en vez del padre.
            wanted = _VID_PID.search(instance)
            if wanted:
                return next((one for one in devices
                             if (found := _VID_PID.search(str(one.get("InstanceId", ""))))
                             and found.groups() == wanted.groups()), None)
            return None

        usb = [radio for radio in radios if str(radio["instance"]).upper().startswith("USB\\")]
        usb.sort(key=lambda radio: radio.get("status") != "OK")
        marker = self._marker()
        if self._return_instance:
            usb.sort(key=lambda radio: radio["instance"].upper() != self._return_instance.upper())
        radio = None
        device = None
        instance, name = "", ""
        if marker:
            instance, name = str(marker.get("instance", "")), str(marker.get("name", "")) or "Bluetooth"
            device = device_for(str(marker.get("device_instance", "")) or instance)
            radio = next((one for one in usb if one["instance"].upper() == instance.upper()), None)
            if radio is None and device is not None:
                radio = next((one for one in usb
                              if device_for(one["instance"]) is device), None)
                if radio is not None:
                    instance = radio["instance"]
        elif (shared_instance := self._shared_by_us()):
            candidate = device_for(shared_instance)
            # Solo si sigue conectado: una marca de un dongle desenchufado
            # (sin BusId) no debe ganar a una radio integrada que funciona.
            if candidate is not None and busid_of(candidate):
                device = candidate
                radio = next((one for one in usb if device_for(one["instance"]) is device), None)
                instance = radio["instance"] if radio else str(device.get("InstanceId", ""))
                name = (radio.get("name") if radio else "") or str(device.get("Description", "")) or "Bluetooth"
        if device is None and radio is None and not marker:
            if usb:
                radio = usb[0]
                instance, name = radio["instance"], radio.get("name") or "Bluetooth"
                device = device_for(instance)
            else:
                instance, name = "", (radios[0].get("name") or "Bluetooth") if radios else ""
        if device is None and instance:
            device = device_for(instance)
        if device is None and radio is None and not marker:
            # Prestado sin que lo sepamos (a mano, o se borró la marca): se reconoce por su nombre.
            # Sin BusId está desenchufado: no se elige.
            device = next((one for one in devices if busid_of(one) and one.get("ClientIPAddress")
                           and "bluetooth" in str(one.get("Description", "")).lower()), None)
            if device is None:
                # Tras un bind forzado y reiniciar, el adaptador sale de la clase Bluetooth
                # de Windows; usbipd aún lo conoce por su descripción.
                device = next((one for one in devices if busid_of(one)
                               and "bluetooth" in str(one.get("Description", "")).lower()), None)
            if device is not None:
                instance, name = str(device.get("InstanceId", "")), str(device.get("Description", ""))
        return {
            "known": device is not None,
            "found": bool(radios) or device is not None, "usb": radio is not None or device is not None,
            "working": bool(radio) and radio.get("status") == "OK",
            "present": radio is not None,          # la radio aparece en la clase Bluetooth de Windows
            "name": name, "instance": instance,
            "device_instance": str(device.get("InstanceId", "")) if device else "",
            "busid": busid_of(device),
            "shared": bool(device and device.get("PersistedGuid")),
            "forced": bool(device and device.get("IsForced")),
            "lent": bool(device and device.get("ClientIPAddress")),
        }

    # ------------------------------------------------------------ órdenes de la app

    def refresh(self) -> None:
        """Vuelve a mirar y se lo cuenta a la app."""
        if not self._begin_task(self._forget_vm):
            self._emit()

    def start(self, lend: bool = False, force: bool = False) -> bool:
        """Da los pasos que falten. Sin ``lend`` se para antes de prestar el Bluetooth."""
        return self._begin_task(lambda: self._work(lend, force))

    def give_back(self) -> bool:
        def task() -> None:
            self._return_now()
            self._unshare_if_ours()

        return self._begin_task(task)

    def remove_linux(self) -> bool:
        return self._begin_task(self._remove_linux)

    def stop_sharing(self) -> bool:
        """Lo pide el dueño: el adaptador deja de estar compartido por USB/IP."""
        return self._begin_task(self._stop_sharing)

    def recover(self) -> bool:
        """Al arrancar: si el motor murió con el Bluetooth prestado, lo devuelve; y borra lo que quedara en el Linux."""
        if self._marker() is None:
            return (self.folder / COPY).exists() and self._begin_task(self._clean_linux)
        return self._begin_task(self._return_now)

    def _ask_owner(self, line: str) -> str | None:
        """El móvil quiere entrar: solo con el sí del dueño en la app. Sin él, ni hay vínculo ni sale el token."""
        asked = _ASK.match(line)
        if asked is None:
            return None
        number, code = asked.group(1) or asked.group(2), asked.group(3) or ""
        with self._lock:
            self._confirm, self._code, self._accepted = None, code, False
            self._confirmed.clear()
            self._stage = "confirm_phone"
        self._emit()
        deadline = time.monotonic() + (CODE_TIMEOUT_S if code else CONFIRM_TIMEOUT_S)
        while self._confirm is None and not self._stop.is_set() and time.monotonic() < deadline:
            self._confirmed.wait(0.2)
        with self._lock:
            answer = False if self._stop.is_set() else self._confirm
            self._stage, self._confirm, self._code = "phone", None, ""
            # Con el sí no acaba: en el móvil falta continuar y dejar elegida la red, y la app lo dice.
            self._accepted = bool(answer)
            self._confirmed.clear()
        log.info("pairing assistant: the owner %s the phone (%s)",
                 "accepted" if answer else "did not accept" if answer is False else "did not answer about",
                 "code compared" if code else "known from before")
        self._emit()
        # Sin respuesta no se da por perdido: el móvil puede volver a intentarlo.
        return f"{'si' if answer else 'no' if answer is False else 'tarde'} {number}"

    def confirm_phone(self, yes: bool, code: str = "") -> None:
        """La respuesta del dueño, desde la app. ``code``: el que tenía delante; para otro no vale."""
        with self._lock:
            if self._stage == "confirm_phone" and code == self._code:
                self._confirm = bool(yes)
                self._confirmed.set()

    def cancel(self, closing: bool = False) -> None:
        """``closing``: la app se está cerrando; no es momento de que Windows pida permisos."""
        self._closing = self._closing or closing
        if closing and self._copy_timer is not None:
            self._copy_timer.cancel()
        self._stop.set()

    def wait(self, timeout_s: float | None = 30) -> None:
        thread = self._thread
        if thread is not None:
            thread.join(timeout_s)

    def _begin_task(self, task: Callable[[], None]) -> bool:
        with self._lock:
            if self._busy:
                return False
            self._busy = True
            self._stop.clear()

        def body() -> None:
            try:
                task()
            except Problem as problem:
                self._problem = {"code": problem.code, "detail": problem.detail, "step": self._running or ""}
            except Exception:       # noqa: BLE001 - que el hilo no muera sin avisar a la app
                log.exception("pairing assistant: unexpected failure")
                self._problem = {"code": "unexpected", "detail": "", "step": self._running or ""}
            finally:
                self._running = self._stage = None
                with contextlib.suppress(Exception):
                    self.look()
                self._busy = False
                self._emit()
                self._copy_later()

        self._thread = threading.Thread(target=body, name="pairing-assistant", daemon=True)
        self._thread.start()
        return True

    def _copy_later(self) -> None:
        """Si quedó una copia de las claves en el Linux, se vuelve a intentar más tarde sin que nadie lo pida."""
        with self._lock:
            if self._copy_timer is not None:
                self._copy_timer.cancel()
                self._copy_timer = None
            if self._closing or not (self.folder / COPY).exists():
                self._copy_turn = 0
                return
            self._copy_timer = threading.Timer(COPY_WAITS[min(self._copy_turn, len(COPY_WAITS) - 1)], self._copy_again)
            self._copy_timer.daemon = True
            self._copy_timer.start()

    def _copy_again(self) -> None:
        def task() -> None:
            if self._marker() is not None:      # devolver el Bluetooth va antes, y lo pide el dueño
                return
            with contextlib.suppress(Problem):      # lo dice «copy_left»; no tapa otro aviso
                self._clean_linux()

        self._copy_turn += 1
        self._begin_task(task)      # si hay otra tarea en marcha, al acabar se vuelve a apuntar

    # ------------------------------------------------------------ los pasos

    def _forget_vm(self) -> None:
        # Lo que estaba bien no cambia sin reiniciar el PC; lo que estaba mal se vuelve a mirar.
        if self._vm is not None and vm_problem(self._vm, self._vm_refused):
            self._vm = None

    def _work(self, lend: bool, force: bool) -> None:
        self._problem, self._failed, self._ready, self._just_paired = None, None, False, False
        self._phone_name = ""
        self._forget_vm()
        self._emit()
        try:
            facts = self.look()
            if self._marker():
                raise Problem("return_pending")
            if not facts["token"]:
                raise Problem("no_token")
            for step in STEPS[:3]:
                self._do_step(step)
            if self._facts["paired"] and not force:
                return
            if not lend:
                self._running = "share"
                self._check_adapter()   # que se sepa ahora, y no después de aceptar
                self._running = None
                self._ready = True      # todo preparado: falta que el dueño acepte prestar el Bluetooth
                return
            if not secret_store.works():        # las claves no se guardarían cifradas: mejor no crearlas
                raise Problem("no_encryption")
            try:
                before = secret_store.read_pairing(config, self.state_dir)
            except OSError:     # sin saber qué había no se podría saber si lo nuevo quedó cifrado
                raise Problem("keys_unreadable") from None
            self._do_step("share")
            self._check_stop()
            self._running = "pair"
            self._emit()
            log.info("pairing assistant: step pair")
            self._do_pair(force, before)
        except Declined:
            self._problem = {"code": "declined", "detail": "", "step": self._running or ""}
        except Stopped:
            self._problem = {"code": "cancelled", "detail": "", "step": self._running or ""}
        except Problem as problem:
            if problem.code != "restart_needed":
                self._failed = self._running
            log.info("pairing assistant: stopped at %s: %s", self._running, problem.code)
            self._problem = {"code": problem.code, "detail": problem.detail, "step": self._running or ""}
        finally:
            self._running = None
            if lend:
                self._unshare_if_ours()

    def _do_step(self, step: str) -> None:
        self._check_stop()
        if self._done(step):
            return
        self._running = step
        self._emit()
        log.info("pairing assistant: step %s", step)
        getattr(self, "_do_" + step)()
        self.look()
        if not self._done(step):
            raise Problem(step + "_failed", self._tail())
        self._running = None
        self._emit()

    def _check_stop(self) -> None:
        if self._stop.is_set():
            raise Stopped()

    def _do_wsl(self) -> None:
        if not self._facts["wsl"]["current"]:
            installed = self._facts["wsl"]["installed"]
            code, out = self.tools.admin(_UPDATE_WSL if installed else _INSTALL_WSL, 3600)
            found = _VM_STATE.search(out)
            state = found.group(1) if found else ""
            self._say(_VM_STATE.sub("", out))
            # Que el instalador diga que acabó no basta: se mira si WSL está de verdad.
            if not self.tools.wsl_installed() or (
                    code != 0 and (installed or state not in ("Enabled", "EnablePending"))):
                raise Problem("wsl_failed", self._tail(4))
            if not installed and state != "Enabled":
                # Windows termina de activar sus componentes al reiniciar: hasta entonces WSL no arranca.
                # Solo se pide si lo tiene pendiente (o no se sabe): en muchos PC ya estaban activos.
                self._restart = True
                raise Problem("restart_needed")
            self._vm = self.tools.virtual_machine(full=self._vm_refused)
        self._need_vm()

    def _need_vm(self) -> None:
        """WSL está: falta que Windows pueda arrancar su máquina virtual. Activa el componente; lo demás lo dice."""
        vm = self._vm or {}
        cause = vm_problem(vm, self._vm_refused)
        if not cause:
            return
        self._say(f"Windows virtualization: platform feature {vm.get('feature')}, hypervisor running: "
                  f"{vm.get('hypervisor')}" + ("" if vm.get("hypervisor") is not False
                                               else f", enabled in the firmware: {vm.get('firmware')}") + ".")
        if cause == "feature_off":
            if not self._restart:       # si ya se activó en esta sesión, solo falta reiniciar
                code, out = self.tools.admin(_ENABLE_VM, 1800)
                self._say(out)
                if code not in _VM_ENABLED:
                    raise Problem("vm_failed", self._tail(4))
            self._restart = True
            if vm.get("hypervisor") is False and vm.get("firmware") is False:
                raise Problem("vm_firmware_off")        # activado el componente, queda la BIOS
            raise Problem("restart_needed")
        if cause == "not_running":
            self._say("If restarting does not fix it, the Windows hypervisor may be turned off at boot. "
                      "As administrator: bcdedit /set hypervisorlaunchtype auto, then restart.")
        raise Problem(VM_PROBLEMS[cause])

    def _vm_refusal(self, mark: int) -> None:
        """Si WSL acaba de decir que no puede arrancar su máquina virtual, se cuenta esa causa y no otra."""
        count = min(self._said - mark, len(self.log))
        if count <= 0 or not _NO_VM.search("\n".join(list(self.log)[-count:])):
            return
        self._vm = self.tools.virtual_machine(full=True)
        cause = vm_problem(self._vm, refused=True)
        # Con el componente apagado, «Continuar» vuelve al paso 1, que lo activa.
        self._vm_refused = cause == "feature_off"
        raise Problem(VM_PROBLEMS[cause], self._tail(4))

    def _listed(self) -> set[str]:
        code, out = self.tools.run(["wsl.exe", "--list", "--quiet"], 30)
        if code:
            raise Problem("linux_failed", out)
        return {line.strip().lower() for line in out.splitlines()}

    def _record(self, record: dict) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        temp = self._owner.with_suffix(".tmp")
        temp.write_text(json.dumps(record), encoding="utf-8")
        os.replace(temp, self._owner)

    def _pending(self) -> list[str] | None:
        """Si la app empezó a crear su Linux sin llegar a apuntar su identidad: las que ya existían antes."""
        try:
            owner = json.loads(self._owner.read_text(encoding="utf-8"))
            if owner.get("pending") is True and owner["name"] == self.distro and isinstance(owner["before"], list):
                return [str(one) for one in owner["before"]]
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            pass
        return None

    def _do_linux(self) -> None:
        mark = self._said
        listed = self._listed()
        if self.distro.lower() in listed and self._owned():
            return          # es el de la app: antes WSL no respondió, pero no hay nada que descargar
        known = self.tools.registered()
        before = self._pending()
        if self.distro.lower() in listed and before is None and known is None:
            raise Problem("linux_unreadable")       # puede ser el de la app: no se descarga otro sin saberlo
        if before is not None and self.distro.lower() in listed:
            # Un intento anterior la creó: wsl.exe terminó bien con ese nombre (si fallaba, la marca se borra,
            # abajo). No se descarga otra; abajo se mira que su identidad sea nueva de entonces.
            self._say(f"'{self.distro}' was already downloaded by an earlier attempt; checking it again.")
        else:
            if self.distro.lower() in listed:
                # Una instalación anterior sin identificador queda intacta.
                self.distro = f"{DISTRO}-{os.urandom(4).hex()}"
            # Se apunta antes de crearla, y solo porque ese nombre no existe todavía.
            if known is None and listed:
                raise Problem("linux_unreadable")   # sin saber cuáles había, no se sabría cuál es la nueva
            before = list(known or {})
            self._record({"name": self.distro, "id": "", "pending": True, "before": before})
            code = self.tools.stream(["wsl.exe", "--install", UBUNTU, "--name", self.distro, "--no-launch"], 3600,
                                     self._say, self._stop)
            if code != 0:
                # No la creó la app: si ahora aparece con ese nombre, la puso otro programa mientras tanto, y no
                # se adopta en el siguiente intento.
                with contextlib.suppress(OSError):
                    self._owner.unlink()
                self._vm_refusal(mark)
                raise Problem("linux_failed", self._tail())
        registration = None
        for _ in range(IDENTITY_WAIT_S):    # Windows puede tardar un momento en apuntarla
            registration = self.tools.distro_id(self.distro)
            if registration in before:
                registration = None     # ya estaba antes de crearla: se llama igual, pero no es la de la app
            if registration:
                break
            self.tools.sleep(1)
        if not registration:
            # Que se vea cuál de las dos cosas pasó: el mensaje y el arreglo son distintos.
            present = self.distro.lower() in self._listed()
            self._say(f"wsl.exe said it finished, but '{self.distro}' is " + (
                "listed with no readable identity in the registry (HKCU Lxss)." if present
                else "not in the list of distributions: nothing was installed."))
            self._vm_refusal(mark)
            raise Problem("linux_unreadable" if present else "linux_missing", self._tail(4))
        self._record({"name": self.distro, "id": registration})
        code, out = self.tools.run(self._in_linux("true"), 300)
        if code != 0:
            self._say(out)
            self._vm_refusal(mark)
            raise Problem("linux_failed", self._tail())

    def _do_usbipd(self) -> None:
        if not self.tools.has_winget():
            raise Problem("no_winget")
        code = self.tools.stream(
            ["winget", "install", "--exact", "--id", WINGET_ID, "--source", "winget", "--accept-source-agreements",
             "--accept-package-agreements", "--disable-interactivity"], 1800, self._say, self._stop)
        if code != 0 and not self.tools.usbipd():
            raise Problem("usbipd_failed", self._tail())

    def _check_adapter(self) -> None:
        adapter = self._facts["adapter"]
        if not adapter["found"]:
            raise Problem("no_bluetooth")
        if not adapter["usb"] or not adapter["busid"]:
            raise Problem("not_usb", adapter["name"])

    def _write_shared(self, adapter: dict) -> None:
        # La marca guarda el dispositivo de usbipd, no la función Bluetooth:
        # en un adaptador compuesto son instance ids distintos, y tras un bind
        # forzado la función desaparece de Windows hasta el unbind.
        self.folder.mkdir(parents=True, exist_ok=True)
        pending = self.folder / (SHARED + ".tmp")
        pending.write_text(json.dumps({"instance": adapter.get("device_instance") or adapter["instance"]}),
                           encoding="utf-8")
        os.replace(pending, self.folder / SHARED)

    def _forget_shared(self) -> None:
        with contextlib.suppress(OSError):
            (self.folder / SHARED).unlink()

    def _do_share(self) -> None:
        self._check_adapter()
        adapter, usbipd = self._facts["adapter"], self._facts["usbipd"]
        if "'" in usbipd:
            raise Problem("bad_location", usbipd)
        # La marca se escribe antes de compartir: si el comando agota el
        # tiempo pero funcionó, la app sigue sabiendo que debe retirarlo.
        self._share_unknown = False
        self._write_shared(adapter)
        try:
            code, out = self.tools.admin(f"& '{usbipd}' bind --busid {adapter['busid']}", 180)
        except Declined:
            self._forget_shared()
            raise
        except Problem:
            self._share_unknown = True
            raise
        self._say(out)
        # El código de salida no basta: un bind normal que necesita --force
        # avisa y aun así devuelve éxito sin compartir. Lo decide el estado.
        adapter = self.look()["adapter"]
        if adapter["shared"]:
            self._write_shared(adapter)
            return
        if code == -1:
            # Agotó el tiempo y el estado aún no lo confirma: la marca se
            # queda, por si el bind llegó a hacerse.
            self._share_unknown = True
            raise Problem("share_failed", self._tail())
        # Algunos dongles (compuestos) solo se comparten con --force, que puede
        # quitarle el adaptador a Windows: se avisa en la app antes de intentarlo.
        self._stage = "share_force"
        self._emit()
        try:
            code, out = self.tools.admin(f"& '{usbipd}' bind --force --busid {adapter['busid']}", 180)
        except Declined:
            self._stage = None
            self._emit()
            self._forget_shared()
            raise
        except Problem:
            self._stage = None
            self._emit()
            self._share_unknown = True
            raise
        self._say(out)
        self._stage = None
        self._emit()
        adapter = self.look()["adapter"]
        if adapter["shared"]:
            self._write_shared(adapter)
            return
        if code != -1:
            self._forget_shared()
        else:
            self._share_unknown = True
        raise Problem("share_failed", self._tail())

    def _in_linux(self, *command: str) -> list[str]:
        if not self._owned():
            raise Problem("linux_identity")
        # Por su identidad, nunca por el nombre: entre mirarlo y usarlo, otro programa podría poner otro Linux que
        # se llame igual, y aquí dentro se pasa el token. (``MIN_WSL`` ya la admite.)
        identity = self._identity()
        if not identity:
            raise Problem("linux_identity")
        return ["wsl.exe", "--distribution-id", identity, "-u", "root", "--exec", *command]

    def _identity(self) -> str:
        try:
            return str(json.loads(self._owner.read_text(encoding="utf-8"))["id"])
        except (OSError, ValueError, TypeError, KeyError):
            return ""

    def _do_pair(self, force: bool, before: bytes | None) -> None:
        adapter, usbipd = self._facts["adapter"], self._facts["usbipd"]
        if not adapter["busid"] or not usbipd:
            raise Problem("not_usb", adapter["name"])
        setup = unix_path(self.scripts / "setup-bluetooth.sh")
        pair = unix_path(self.scripts / "pair.sh")
        state = unix_path(self.state_dir)
        found = _VID_PID.search(adapter["instance"])
        firmware = KNOWN_FIRMWARE.get(f"{found.group(1)}:{found.group(2)}".upper(), ()) if found else ()
        self.folder.mkdir(parents=True, exist_ok=True)
        pending = self.folder / (MARKER + ".tmp")
        pending.write_text(json.dumps(
            {"busid": adapter["busid"], "instance": adapter["instance"],
             "device_instance": adapter.get("device_instance", ""), "name": adapter["name"]}), encoding="utf-8")
        os.replace(pending, self.folder / MARKER)
        outcome, awake = "", None
        keys = {secret_store.DONE}
        try:
            self._stage, self._bluetooth = "lending", "lent"
            self._emit()
            awake = self._wake_linux()
            self._check_stop()
            current = self.look()["adapter"]
            if not current["known"] or not current["busid"] or current["lent"]:
                raise Problem("lend_failed")
            adapter = current
            if not self._owned():       # usbipd solo entiende nombres: que siga siendo el de la app
                raise Problem("linux_identity")
            asked = time.monotonic()
            code, out = self.tools.run([usbipd, "attach", "--wsl", self.distro, "--busid", adapter["busid"]], 180)
            self._say(out)
            if code != 0:
                raise self._not_lent(adapter["instance"], time.monotonic() - asked)
            self._check_stop()

            self._stage = "preparing"
            self._emit()
            code = self.tools.stream(self._in_linux("sh", setup, *firmware), 1200, self._say, self._stop)
            if code != 0:
                raise Problem(_SETUP_PROBLEMS.get(code, "prepare_failed"), self._tail(4))
            self._check_stop()

            self._clear_state()
            (self.folder / COPY).touch()

            def on_line(line: str) -> None:
                nonlocal outcome
                if not line.startswith("ZL-"):
                    self._say(line)
                opened, result = _OPEN.search(line), _RESULT.search(line)
                if opened:
                    self._phone_name = opened.group(1).rstrip(".")
                    self._emit()
                if result:
                    outcome = result.group(1)

            self._stage, self._accepted = "phone", False
            self._emit()
            code = self.tools.stream(self._in_linux("sh", pair, state, *(["--force"] if force else [])), 900,
                                     on_line, self._stop, self._token_for_linux(), self._ask_owner)
            if outcome == "declined":
                raise Problem("phone_declined")
            if outcome == "invalid_sdk_token":
                raise Problem("invalid_token")
            if outcome == "window_closed":
                raise Problem("window_closed")
            if code != 0 or outcome != "paired":
                raise Problem("pair_failed", self._tail(4))
            self._just_paired = True
            log.info("pairing assistant: paired")
        finally:
            # El Linux deja las claves en claro: lo primero es cifrarlas, antes de nada que pueda fallar o tardar.
            keys = {secret_store.take_in(config, self.state_dir, before)}
            try:
                self._stage = "returning"
                self._emit()
                self._finish_return(awake)
            finally:
                # Y otra vez con el Linux ya parado: si se canceló, pudo dejarlas después.
                last = secret_store.take_in(config, self.state_dir, before)
                for _ in range(KEYS_TRIES):
                    if last != secret_store.PENDING or self._closing:
                        break
                    self.tools.sleep(1)
                    last = secret_store.take_in(config, self.state_dir, before)
                keys = (keys - {secret_store.PENDING}) | {last}
                paired, self._just_paired = self._just_paired, self._just_paired and keys == {secret_store.DONE}
                if last == secret_store.PENDING:
                    # No se dice «vinculado» hasta saber que las claves quedaron cifradas; se sigue intentando.
                    secret_store.keep_trying(lambda: self._keys_again(before, paired))
                if self._just_paired and self.on_paired is not None:
                    self.on_paired()        # vinculado, aunque limpiar o devolver el Bluetooth fallara
        if secret_store.DELETED in keys:        # Windows cifraba hace unos minutos y ya no
            raise Problem("no_encryption")
        if secret_store.PENDING in keys:
            raise Problem("keys_pending")

    def _not_lent(self, instance: str, took_s: float) -> Problem:
        """Por qué no se prestó: si otro programa tenía cogido el Bluetooth (Steam, con los mandos), cuál es."""
        tail = self._tail()
        blockers = self.tools.blockers(instance, took_s + 5)
        if not blockers:        # Windows puede tardar un momento en apuntarlo
            self.tools.sleep(1)
            blockers = self.tools.blockers(instance, took_s + 10)
        if not blockers:
            return Problem("lend_failed", tail)
        self._say("Windows: " + ", ".join(blockers))
        log.info("pairing assistant: Windows did not let go of the Bluetooth adapter; in use by %s", ", ".join(blockers))
        names = [name[:-4] if name.lower().endswith(".exe") else name for name in blockers]
        names = [name[:1].upper() + name[1:] for name in names if name.lower() not in _NOT_TO_CLOSE]
        return Problem("lend_blocked", ", ".join(dict.fromkeys(names)))

    def _keys_again(self, before: bytes | None, paired: bool) -> str:
        """Otro programa tenía cogido el archivo de las claves: se mira otra vez, y al saberlo se cuenta."""
        result = secret_store.take_in(config, self.state_dir, before)
        if result == secret_store.PENDING:
            return result
        if (self._problem or {}).get("code") == "keys_pending":
            self._problem = None if result == secret_store.DONE else {"code": "no_encryption", "detail": "", "step": "pair"}
            self._failed = None if result == secret_store.DONE else "pair"
        self._emit()
        if paired and result == secret_store.DONE and self.on_paired is not None:
            self.on_paired()
        return result

    def _token_for_linux(self) -> dict[str, str]:
        """El token guardado está cifrado para Windows: el Linux no puede leerlo y lo recibe así."""
        try:
            token = config.sdk_token(self.state_dir)
        except ValueError:
            raise Problem("invalid_token") from None
        return {config.SDK_TOKEN_ENV: token} if token else {}

    def _shared_by_us(self) -> str:
        """El adaptador que esta app marcó para compartir, o "" si no fue ella."""
        try:
            saved = json.loads((self.folder / SHARED).read_text(encoding="utf-8"))
            return str(saved.get("instance", "")) if isinstance(saved, dict) else ""
        except (OSError, ValueError):
            return ""

    def _unshare(self) -> None:
        """Retira el permiso de compartir el adaptador. Pide administrador, como darlo."""
        adapter, usbipd = self.look()["adapter"], self.tools.usbipd()
        if self._marker() or adapter["lent"]:
            raise Problem("return_pending")
        if usbipd and not adapter["known"]:     # usbipd no respondió: no saberlo no es que ya no esté compartido
            raise Problem("unshare_failed")
        if not adapter["shared"]:
            (self.folder / SHARED).unlink(missing_ok=True)
            return
        if not usbipd or not adapter["busid"] or "'" in usbipd:
            raise Problem("unshare_failed")
        self._stage = "unsharing"
        self._emit()
        code, out = self.tools.admin(f"& '{usbipd}' unbind --busid {adapter['busid']}", 180)
        self._say(out)
        after = self.look()["adapter"]
        if code != 0 or not after["known"] or after["shared"]:
            raise Problem("unshare_failed", self._tail())
        (self.folder / SHARED).unlink(missing_ok=True)
        log.info("pairing assistant: the Bluetooth adapter is no longer shared")

    def _unshare_if_ours(self) -> None:
        """Acabada la vinculación, bien o mal, el adaptador no se queda compartido si lo compartió esta app.

        Si no se puede (el dueño dice que no, el Bluetooth no ha vuelto o la app se está cerrando), la app
        lo avisa y ofrece retirarlo. Tras un bind forzado la radio no vuelve a
        Windows hasta el unbind, así que ese estado no bloquea la retirada.
        """
        ours = self._shared_by_us()
        if not ours or self._closing or self._share_unknown:
            return
        adapter = self.look()["adapter"]
        if self._bluetooth != "ok" and not (adapter["forced"] and adapter["shared"] and not adapter["lent"]):
            return
        try:
            if self._is_ours(adapter, ours):
                self._unshare()
        except Declined:
            # La app sigue diciendo que está compartido hasta que se retire.
            log.info("pairing assistant: the owner declined to stop sharing the Bluetooth adapter")
        except Problem as problem:
            log.info("pairing assistant: could not stop sharing the Bluetooth adapter: %s", problem.code)

    @staticmethod
    def _is_ours(adapter: dict, ours: str) -> bool:
        if adapter.get("device_instance", "").upper() == ours.upper():
            return True
        # Marca vieja: guardaba la función Bluetooth (&MI_00), no el padre.
        wanted, found = _VID_PID.search(ours), _VID_PID.search(adapter.get("device_instance", ""))
        return bool(wanted and found and wanted.groups() == found.groups())

    def _stop_sharing(self) -> None:
        self._problem = None
        try:
            self._unshare()
        except Declined:
            self._problem = {"code": "unshare_declined", "detail": "", "step": ""}

    def _wake_linux(self):
        """usbipd solo presta a un Linux en marcha, y WSL apaga el que no tiene nada abierto."""
        held = self.tools.hold(self._in_linux("sleep", str(AWAKE_S)))
        for _ in range(30):
            code, out = self.tools.run(["wsl.exe", "--list", "--running", "--quiet"], 30)
            if code == 0 and self.distro.lower() in {line.strip().lower() for line in out.splitlines()}:
                return held
            self.tools.sleep(1)
        # No arranca (lo típico: Windows aún no ha reiniciado tras instalar WSL). Que se vea por qué.
        mark = self._said
        code, out = self.tools.run(self._in_linux("true"), 120)
        self._say(out)
        self.tools.release(held)
        self._vm_refusal(mark)
        raise Problem("linux_asleep", self._tail(4))

    def _rest_linux(self, held=None) -> None:
        """El Linux de vinculación no se queda encendido: solo es suyo, apagarlo no toca otros."""
        self.tools.release(held)
        if self._owned():
            self.tools.run(["wsl.exe", "--terminate", self.distro], 60)

    def _clear_state(self) -> None:
        code, _ = self.tools.run(self._in_linux("rm", "-rf", LINUX_STATE), 60)
        if code:        # ahí hay una copia de las claves: se intenta otra vez antes de darlo por perdido
            self.tools.sleep(2)
            code, _ = self.tools.run(self._in_linux("rm", "-rf", LINUX_STATE), 60)
        if code:
            raise Problem("cleanup_failed")
        (self.folder / COPY).unlink(missing_ok=True)

    def _linux_gone(self) -> bool:
        """Si es seguro que el Linux de vinculación ya no existe. Que no se pueda preguntar no es un «sí»."""
        registered = self.tools.registered()
        if registered is None:
            return False
        try:
            known = json.loads(self._owner.read_text(encoding="utf-8"))["id"]
            if isinstance(known, str) and known:
                return known not in registered
        except (OSError, ValueError, TypeError, KeyError):
            pass
        # Sin su identidad, basta con que haya uno que pudiera ser el suyo para no darlo por quitado.
        return not any(name is None or name.casefold().startswith(DISTRO.casefold()) for name in registered.values())

    def _clean_linux(self) -> None:
        """La copia de las claves que la última vez no se pudo borrar. La marca sigue hasta que sea seguro."""
        if self._linux_gone():
            (self.folder / COPY).unlink(missing_ok=True)        # con el Linux se fue la copia
            log.info("pairing assistant: the Linux with the copy is gone")
        elif not self._owned() or not self.tools.wsl_installed():
            raise Problem("cleanup_failed")
        else:
            try:
                self._clear_state()
                log.info("pairing assistant: the copy left in the Linux is now deleted")
            finally:
                self._rest_linux()
        if (self._problem or {}).get("code") == "cleanup_failed":
            self._problem = None

    def _finish_return(self, held=None) -> None:
        # Incluso si la limpieza falla, se intenta devolver el dispositivo original.
        try:
            if self._owned():
                with contextlib.suppress(OSError, subprocess.SubprocessError):      # parado o no, se borra su copia
                    self.tools.run(self._in_linux("pkill", "-f", "pair_wsl.py"), 30)
                self._clear_state()
            elif self._marker():
                raise Problem("linux_identity")
        finally:
            try:
                adapter = self.look()["adapter"]
                if adapter["known"] and adapter["busid"]:
                    marker = self._marker() or {}
                    self._return(adapter["busid"], str(marker.get("instance", "")) or adapter["instance"])
                else:
                    self._bluetooth = "unknown"
            finally:
                self._rest_linux(held)

    def _return(self, busid: str, instance: str) -> None:
        """Devuelve el adaptador a Windows y espera a que vuelva a funcionar."""
        usbipd = self.tools.usbipd()
        if usbipd:
            code, out = self.tools.run([usbipd, "detach", "--busid", busid], 90)
            self._say(out)
        adapter = self.look()["adapter"]
        # Tras un bind forzado la radio no reaparece hasta el unbind: esperar
        # a que Windows la vea no sirve, y no es que la devolución fallara.
        forced_absent = adapter["forced"] and not adapter["present"]
        waited, status = 0.0, "Unknown" if forced_absent else ""
        while not forced_absent:
            status = self.tools.status(instance) if instance else "OK"
            if status == "OK" or waited >= BACK_WAIT_S:
                break
            self.tools.sleep(3)
            waited += 3
        adapter = self.look()["adapter"]
        if not adapter["known"] or not self._same_device(adapter, instance):
            self._bluetooth = "unknown"
            return
        if adapter["lent"]:
            self._bluetooth = "lent"
            return
        if not adapter["busid"]:
            self._bluetooth = "unknown"
            return
        if adapter["forced"] and not adapter["present"]:
            # Ya no está prestado; falta el unbind para que Windows lo tenga.
            # La marca de préstamo se retira para que «dejar de compartir»
            # no responda que primero hay que devolverlo.
            self._bluetooth = "unknown"
            with contextlib.suppress(OSError):
                (self.folder / MARKER).unlink()
            return
        if status in ("", "Unknown") and not adapter["working"]:
            self._bluetooth = "unknown"
            return
        self._return_instance = instance
        if status != "OK" and not adapter["working"]:
            self._bluetooth = "broken"
        else:
            self._bluetooth = "ok"
        with contextlib.suppress(OSError):
            (self.folder / MARKER).unlink()

    @staticmethod
    def _same_device(adapter: dict, instance: str) -> bool:
        if not instance:
            return True
        if adapter.get("instance", "").upper() == instance.upper():
            return True
        if adapter.get("device_instance", "").upper() == instance.upper():
            return True
        wanted, found = _VID_PID.search(instance), _VID_PID.search(adapter.get("device_instance", ""))
        return bool(wanted and found and wanted.groups() == found.groups())

    def _return_now(self) -> None:
        self._problem = None
        if not self._marker() and not self.look()["adapter"]["lent"]:
            return
        self._stage = "returning"
        self._emit()
        self._finish_return()

    def _remove_linux(self) -> None:
        self._problem = None
        if self._marker() or self.look()["adapter"]["lent"]:
            self._return_now()
        if not self._marker() and (self.folder / COPY).exists() and self._linux_gone():
            (self.folder / COPY).unlink(missing_ok=True)
            return
        if self._marker() or not self._owned():
            raise Problem("linux_identity")
        code, out = self.tools.run(["wsl.exe", "--unregister", self.distro], 300)
        self._say(out)
        if code:
            raise Problem("remove_failed")
        (self.folder / COPY).unlink(missing_ok=True)
        self._owner.unlink(missing_ok=True)
