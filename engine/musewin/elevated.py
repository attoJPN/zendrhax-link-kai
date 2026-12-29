"""Un comando de PowerShell como administrador, con el aviso de Windows (UAC) por medio.

El motor corre como el usuario, sin privilegios. Para un comando que los
necesita lanza un ayudante con el verbo ``runas``: Windows enseña su aviso de
"¿Quieres permitir que esta aplicación haga cambios?" y solo si el dueño
acepta arranca el ayudante, ya elevado. Nada de esto se puede saltar desde
aquí, ni se intenta.

- El comando viaja en la línea de órdenes del ayudante, que queda fijada en el
  momento del aviso: no hay archivo intermedio que otro programa pueda cambiar
  entre la aceptación y la ejecución.
- El resultado vuelve por una conexión local (127.0.0.1) que abre el motor,
  con un número de un solo uso que solo conoce el ayudante.
- El ayudante pone el límite de tiempo: el motor, sin privilegios, no podría
  matar un proceso elevado.
- No hay sesiones elevadas: una terminal de administrador que siguiera abierta
  y aceptara texto de procesos sin privilegios sería una puerta trasera.

- Lo que corre elevado es solo el PowerShell de Windows, por su ruta en System32 (que solo un
  administrador puede cambiar), con su programa entero en la línea de órdenes. Nada de la carpeta
  de la app, que es del usuario: ni Python ni este archivo. Si lo fueran, cualquier programa del
  usuario podría cambiarlos y esperar al siguiente sí del dueño para correr como administrador.
  Por lo mismo, sus módulos se buscan solo en las carpetas del sistema, y el comando corre con el
  PowerShell que use Muse solo si está en una carpeta protegida; si no, con el de Windows.
"""

from __future__ import annotations

import base64
import contextlib
import ctypes
import json
import os
import re
import secrets
import socket
import subprocess
import time
from collections.abc import Callable
from ctypes import wintypes

MAX_COMMAND_CHARS = 6000        # va entero en una línea de órdenes, con su envoltorio
MAX_LINE_CHARS = 32_000         # lo más largo que Windows acepta en una línea de órdenes
MAX_OUTPUT_BYTES = 96 * 1024
ANSWER_GRACE_S = 30
_ERROR_CANCELLED = 1223
_SHELL_FLAGS = ["-NoLogo", "-NoProfile", "-NonInteractive", "-Command"]
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_NEW_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)


class Declined(Exception):
    """El dueño dijo que no en el aviso de Windows."""


class Failed(Exception):
    """No se pudo ejecutar; el mensaje se le cuenta a Muse."""


class _ShellExecuteInfo(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD), ("fMask", wintypes.ULONG), ("hwnd", wintypes.HWND),
        ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR),
        ("lpParameters", wintypes.LPCWSTR), ("lpDirectory", wintypes.LPCWSTR),
        ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p),
        ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY), ("dwHotKey", wintypes.DWORD),
        ("hIconOrMonitor", wintypes.HANDLE), ("hProcess", wintypes.HANDLE),
    ]


def _launch(program: str, arguments: str, verb: str):
    """Lanza ``program`` oculto y devuelve su identificador de proceso de Windows."""
    with contextlib.suppress(OSError):
        ctypes.WinDLL("ole32").CoInitializeEx(None, 0x2 | 0x4)
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(_ShellExecuteInfo)]
    shell32.ShellExecuteExW.restype = wintypes.BOOL
    info = _ShellExecuteInfo()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = 0x40 | 0x100 | 0x400       # NOCLOSEPROCESS | NOASYNC | FLAG_NO_UI
    info.lpVerb, info.lpFile, info.lpParameters = verb, program, arguments
    info.nShow = 0                          # SW_HIDE
    if not shell32.ShellExecuteExW(ctypes.byref(info)):
        code = ctypes.get_last_error()
        if code == _ERROR_CANCELLED:
            raise Declined()
        raise Failed(f"Windows could not start the administrator helper (error {code})")
    if not info.hProcess:
        raise Failed("Windows did not start the administrator helper")
    return info.hProcess


def _pid(process) -> int:
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetProcessId.argtypes = [wintypes.HANDLE]
    kernel32.GetProcessId.restype = wintypes.DWORD
    return int(kernel32.GetProcessId(process))


class _TcpRow(ctypes.Structure):
    _fields_ = [("state", wintypes.DWORD), ("local_addr", wintypes.DWORD), ("local_port", wintypes.DWORD),
                ("remote_addr", wintypes.DWORD), ("remote_port", wintypes.DWORD), ("pid", wintypes.DWORD)]


def _peer_pid(server_port: int, client_port: int) -> int | None:
    """El proceso que abrió esta conexión local, según Windows; None si no se puede saber.

    Así la respuesta solo vale si viene del ayudante que lanzó el motor: el código de un solo uso va en su línea
    de órdenes, que otros programas del usuario pueden leer, y con él solo podrían fingir una respuesta."""
    iphlpapi = ctypes.WinDLL("iphlpapi")
    size = wintypes.DWORD(0)
    iphlpapi.GetExtendedTcpTable(None, ctypes.byref(size), False, 2, 5, 0)     # AF_INET, TCP_TABLE_OWNER_PID_ALL
    for _ in range(3):
        buffer = ctypes.create_string_buffer(size.value + 4096)
        size = wintypes.DWORD(len(buffer))
        if iphlpapi.GetExtendedTcpTable(buffer, ctypes.byref(size), False, 2, 5, 0) == 0:
            break
    else:
        return None
    count = ctypes.cast(buffer, ctypes.POINTER(wintypes.DWORD))[0]
    rows = ctypes.cast(ctypes.addressof(buffer) + 4, ctypes.POINTER(_TcpRow * count)).contents
    swap = lambda port: ((port & 0xFF) << 8) | ((port >> 8) & 0xFF)     # noqa: E731 - orden de red
    for row in rows:
        if swap(row.local_port) == client_port and swap(row.remote_port) == server_port:
            return int(row.pid)
    return None


def _exited(process) -> bool:
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    return kernel32.WaitForSingleObject(process, 0) == 0


def _close(process) -> None:
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle(process)


def _known_folder(csidl: int) -> str:
    """Una carpeta del sistema según Windows, no según las variables de entorno (las cambia el usuario)."""
    buffer = ctypes.create_unicode_buffer(260)
    if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buffer) != 0:
        return ""
    return buffer.value


def system_folder() -> str:
    buffer = ctypes.create_unicode_buffer(260)
    ctypes.windll.kernel32.GetSystemDirectoryW(buffer, 260)
    return buffer.value or r"C:\Windows\System32"


def windows_powershell() -> str:
    return os.path.join(system_folder(), "WindowsPowerShell", "v1.0", "powershell.exe")


def protected(path: str) -> bool:
    """Si ``path`` es un PowerShell que solo un administrador puede cambiar: el de Windows, o PowerShell 7
    instalado en Archivos de programa. No vale «cualquier cosa bajo Windows»: ahí hay carpetas en las que
    el usuario escribe (Tasks, Temp, tracing...)."""
    try:
        full = os.path.normcase(os.path.realpath(path))
    except (OSError, ValueError):
        return False
    if not os.path.isfile(full):
        return False
    if full == os.path.normcase(os.path.realpath(windows_powershell())):
        return True
    programs = _known_folder(0x26)
    if not programs:
        return False
    base = os.path.normcase(os.path.realpath(programs))
    return re.fullmatch(re.escape(base) + r"\\powershell\\[^\\]+\\pwsh\.exe", full) is not None


# Variables que meten código en cualquier programa .NET que arranque, también en el PowerShell elevado.
_LOADERS = re.compile(r"^(COR_ENABLE_PROFILING|COR_PROFILER(_PATH(_32|_64)?)?|COMPLUS_\w+|APPDOMAIN_MANAGER_\w+|"
                      r"DOTNET_\w+|CORECLR_\w+|PSMODULEPATH)$", re.IGNORECASE)
_DANGEROUS = re.compile(r"^(COR_ENABLE_PROFILING|COR_PROFILER(_PATH(_32|_64)?)?|COMPLUS_\w+|APPDOMAIN_MANAGER_\w+|"
                        r"DOTNET_STARTUP_HOOKS|CORECLR_PROFILER\w*|CORECLR_ENABLE_PROFILING)$", re.IGNORECASE)


def tampered() -> list[str]:
    """Las variables del usuario que cargarían código en el PowerShell elevado. Windows se las pasa al
    proceso elevado (salen de HKCU\\Environment), y el motor no puede quitárselas antes de que arranque."""
    found = {name for name in os.environ if _DANGEROUS.match(name)}
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            index = 0
            while True:
                try:
                    name = winreg.EnumValue(key, index)[0]
                except OSError:
                    break
                if _DANGEROUS.match(name):
                    found.add(name)
                index += 1
    except OSError:
        pass
    return sorted(found)


def _quote(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def _program(command: str, cwd: str, timeout_s: float, shell: str, port: int, nonce: str,
             hide: tuple[str, str] | None = None) -> str:
    """Lo que corre elevado: lanza el comando, espera, recorta y manda el resultado al motor."""
    # Las claves del dueño en su entorno: Windows se las da al proceso elevado, así que se quitan aquí.
    secret = (f" -or $name -match {_quote(hide[0])} -or [string]$info.EnvironmentVariables[$name] -cmatch {_quote(hide[1])}"
              if hide else "")
    modules = os.path.join(system_folder(), "WindowsPowerShell", "v1.0", "Modules")
    if os.path.basename(shell).lower() == "pwsh.exe":
        modules = os.path.join(os.path.dirname(shell), "Modules") + ";" + modules
    # Solo los módulos de Windows y de PowerShell: PowerShell 7 vuelve a poner los de Documentos al arrancar.
    inner = subprocess.list2cmdline([*_SHELL_FLAGS, f"$env:PSModulePath = {_quote(modules)}; "
                                     "[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false); " + command])
    taskkill = os.path.join(system_folder(), "taskkill.exe")
    data = lambda text: _quote(base64.b64encode(text.encode("utf-8")).decode("ascii"))     # noqa: E731
    return f"""
$env:PSModulePath = {_quote(modules)}
$utf8 = [Text.UTF8Encoding]::new($false)
$answer = [ordered]@{{ nonce = {_quote(nonce)} }}
# Primero pregunta al motor si sigue: el dueño pudo pausar mientras contestaba el aviso de Windows.
$client = [Net.Sockets.TcpClient]::new('127.0.0.1', {int(port)})
$link = $client.GetStream()
$go = [byte[]]::new(1)
$link.ReadTimeout = 30000
try {{ $heard = $link.Read($go, 0, 1) }} catch {{ $heard = 0 }}
try {{
  if ($heard -ne 1 -or $go[0] -ne 71) {{ throw [OperationCanceledException]::new('paused') }}
  $info = [Diagnostics.ProcessStartInfo]::new({_quote(shell)})
  $info.Arguments = $utf8.GetString([Convert]::FromBase64String({data(inner)}))
  $cwd = $utf8.GetString([Convert]::FromBase64String({data(cwd or "")}))
  if ($cwd -and [IO.Directory]::Exists($cwd)) {{ $info.WorkingDirectory = $cwd }}
  $info.UseShellExecute = $false
  $info.CreateNoWindow = $true
  $info.RedirectStandardInput = $true
  $info.RedirectStandardOutput = $true
  $info.RedirectStandardError = $true
  foreach ($name in @($info.EnvironmentVariables.Keys)) {{
    if ($name -match '^(MUSEGADGET_|MUSEWIN_|WEBVIEW2_)' -or $name -match {_quote(_LOADERS.pattern)}{secret}) {{
      $info.EnvironmentVariables.Remove($name)
    }}
  }}
  $info.EnvironmentVariables['PSModulePath'] = {_quote(modules)}
  $info.EnvironmentVariables['NO_COLOR'] = '1'
  $child = [Diagnostics.Process]::Start($info)
  $child.StandardInput.Close()
  $out = [IO.MemoryStream]::new(); $err = [IO.MemoryStream]::new()
  $reading = @($child.StandardOutput.BaseStream.CopyToAsync($out), $child.StandardError.BaseStream.CopyToAsync($err))
  $limit = [Diagnostics.Stopwatch]::StartNew()
  $timedOut = $false; $stopped = $false
  while (-not $child.WaitForExit(250)) {{
    if ($link.DataAvailable) {{ $stopped = $true }}
    elseif ($limit.ElapsedMilliseconds -ge {int(max(1.0, float(timeout_s or 120)) * 1000)}) {{ $timedOut = $true }}
    if ($stopped -or $timedOut) {{
      $null = & {_quote(taskkill)} /PID $child.Id /T /F 2>&1
      $null = $child.WaitForExit(5000)
      break
    }}
  }}
  $answer.stopped = $stopped
  $null = [Threading.Tasks.Task]::WaitAll($reading, 5000)
  $cut = $false
  $texts = foreach ($stream in $out, $err) {{
    $bytes = $stream.ToArray()
    if ($bytes.Length -gt {MAX_OUTPUT_BYTES}) {{ $cut = $true; $bytes = $bytes[0..({MAX_OUTPUT_BYTES} - 1)] }}
    $utf8.GetString([byte[]]$bytes)
  }}
  $answer.stdout = [string]$texts[0]
  $answer.stderr = [string]$texts[1]
  $answer.timed_out = $timedOut
  $answer.truncated = $cut
  $answer.exit_code = if ($child.HasExited) {{ $child.ExitCode }} else {{ -1 }}
  $principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
  $answer.elevated = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}} catch [OperationCanceledException] {{
  $answer.stopped = $true
}} catch {{
  $answer.error = 'could not start command: ' + $_.Exception.Message
}}
$json = $answer | ConvertTo-Json -Compress
$bytes = $utf8.GetBytes($json)
$link.Write($bytes, 0, $bytes.Length)
while ($link.DataAvailable) {{ $null = $link.ReadByte() }}      # un «para» sin leer cortaría la respuesta
$client.Client.Shutdown([Net.Sockets.SocketShutdown]::Send)
$client.Close()
"""


# Si el dueño puso la pausa (lo pone el servicio). Solo cuenta para los comandos de Muse (``stoppable``).
halted: Callable[[], bool] = lambda: False     # noqa: E731

# Las reglas (nombre, valor) de las variables que el comando elevado no debe heredar; None si ninguna.
hide: Callable[[], tuple[str, str] | None] = lambda: None

STOPPED = ("stopped: the owner paused Zendrhax Link, so this administrator command did not run or was cut. "
           "Do not run it again until they resume")
STOPPED_BY_OWNER = ("stopped: the owner stopped this administrator command from the app. "
                    "Do not run it again unless they ask for it")


def run(command: str, cwd: str, timeout_s: float, shell: str, *, verb: str = "runas",
        stoppable: bool = False, unwanted: Callable[[], bool] = lambda: False) -> dict:
    """Ejecuta ``command`` elevado y devuelve stdout, stderr y código de salida.

    ``stoppable``: la pausa del dueño lo corta. ``unwanted``: si el dueño paró este en concreto.

    ``Declined`` si el dueño rechaza el aviso de Windows; ``Failed`` si algo no
    funciona. ``verb="open"`` lo lanza sin elevar: solo para las pruebas.
    """
    if len(command) > MAX_COMMAND_CHARS:
        raise Failed(f"an administrator command can be {MAX_COMMAND_CHARS} characters at most; "
                     "write a script file and run that")
    planted = tampered()
    if planted:
        raise Failed("not run: this PC's user environment has variables that would load other code into the "
                     f"administrator PowerShell ({', '.join(planted)}). Tell the owner; only they should decide "
                     "whether to remove them (Windows Settings › Environment variables)")
    launcher = windows_powershell()
    shell = shell if shell and os.path.isabs(shell) and protected(shell) else launcher
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        server.listen(4)
        nonce = secrets.token_hex(16)
        program = _program(command, cwd, timeout_s, shell, server.getsockname()[1], nonce, hide())
        encoded = base64.b64encode(program.encode("utf-16-le")).decode("ascii")
        arguments = f"-NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand {encoded}"
        if len(arguments) > MAX_LINE_CHARS:
            raise Failed("that administrator command is too long for Windows; write a script file and run that")
        stop = (lambda: halted() or unwanted()) if stoppable else (lambda: False)
        if stop():
            raise Failed(STOPPED)
        process = _launch(launcher, arguments, verb)
        try:
            return _receive(server, process, nonce, timeout_s + ANSWER_GRACE_S, _pid(process), stop)
        finally:
            _close(process)


def _receive(server: socket.socket, process, nonce: str, wait_s: float, helper: int = 0,
             stop: Callable[[], bool] = lambda: False) -> dict:
    deadline = time.monotonic() + wait_s
    gone_at = None
    server.settimeout(0.5)
    while time.monotonic() < deadline:
        try:
            connection, peer = server.accept()
        except socket.timeout:
            if _exited(process):
                # El ayudante acabó; se le da un momento por si su respuesta viene de camino.
                gone_at = gone_at or time.monotonic()
                if time.monotonic() - gone_at > 3:
                    raise Failed("the administrator helper ended without an answer") from None
            continue
        with connection:
            if helper and _peer_pid(server.getsockname()[1], peer[1]) != helper:
                continue            # no es el ayudante: otro programa que leyó el código o probó suerte
            data = bytearray()
            try:
                told = stop()
                connection.sendall(b"S" if told else b"G")     # empezar o no: pudo pausarse durante el aviso
                connection.settimeout(0.25)
                while time.monotonic() < deadline:
                    try:
                        chunk = connection.recv(65536)
                    except ConnectionResetError:
                        if data:
                            break           # ya llegó la respuesta entera; el ayudante cerró de golpe
                        raise
                    except socket.timeout:
                        if not told and stop():
                            told = True
                            connection.sendall(b"S")            # corta lo que está corriendo
                        continue
                    if not chunk:
                        break
                    data.extend(chunk)
                    if len(data) > 4 * MAX_OUTPUT_BYTES + 65536:
                        break
                answer = json.loads(data.decode("utf-8"))
            except (OSError, ValueError):
                continue
        # Solo vale la respuesta del ayudante que lanzó este motor.
        if isinstance(answer, dict) and secrets.compare_digest(str(answer.get("nonce", "")), nonce):
            if answer.get("stopped"):
                raise Failed(STOPPED)
            if answer.get("error"):
                raise Failed(str(answer["error"]))
            return answer
    raise Failed("the administrator command did not answer in time")
