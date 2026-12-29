"""Sesiones de PowerShell que siguen abiertas entre un comando de Muse y el siguiente.

``system.run`` es de un solo tiro: arranca PowerShell, ejecuta y termina. Esto
da a Muse una terminal que conserva su estado (carpeta, variables, programas
en marcha) y trabajos que siguen cuando el comando que los lanzó ya acabó.

No añade nada al protocolo: Muse lo usa con ``muse-session ...`` dentro de un
``system.run`` normal, así que cada uso pasa por los permisos, la ventana de
aprobación y el registro de actividad de siempre.

Piezas:

- La orden (``main``): lo que ejecuta ``muse-session``. Dura un instante.
- El anfitrión (``host``): un proceso suelto por sesión. Mantiene vivo un
  PowerShell con la entrada y la salida en tuberías, guarda la salida en
  ``output.log`` y lee de ``input.jsonl`` lo que la orden le pide.
- El motor cierra todas las sesiones al arrancar y al salir (``stop_all``), y
  cada anfitrión se cierra solo si el motor desaparece: con la app cerrada no
  queda nada de Muse en marcha.

Un comando no se escribe en la entrada del PowerShell: va a un archivo y por
la entrada solo viaja la orden de ejecutarlo. Así la entrada queda libre para
contestar a lo que el comando pregunte, y el aviso de "terminado" lo imprime
PowerShell al acabar, no una línea en cola que el comando podría tragarse.

Una sesión abierta con ``-Tty`` es una terminal de verdad: su PowerShell vive
en una pseudoconsola (``terminal.py``), así que funcionan los programas de
pantalla completa, las teclas y las preguntas que se leen de la consola. Ahí
no hay "comando terminado": Muse escribe, pulsa teclas y mira la pantalla.
El anfitrión guarda la pantalla en ``screen.json`` y en ``output.log`` las
líneas que ya salieron por arriba.

Este archivo solo usa la biblioteca estándar: se ejecuta suelto, con
``python -I``, sin importar el resto del motor.
"""

from __future__ import annotations

import codecs
import contextlib
import ctypes
import importlib.util
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

MAX_SESSIONS = 8
MAX_CLOSED_KEPT = 20
PRINT_LIMIT = 64 * 1024             # system.run corta la salida a los 96 KiB
LOG_LIMIT = 64 * 1024 * 1024
DEFAULT_WAIT_S = 15
# Menos de lo que tarda system.run en pasar a segundo plano (long_commands.HAND_OVER_S): lo largo no se espera
# mirando, lo avisa el PC con muse-watch.
MAX_WAIT_S = 75
QUIET_S = 1.5
START_TIMEOUT_S = 15
POLL_S = 0.1

_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}\Z")
_MARKER = re.compile(rb"##muse-done:(\d+):(True|False):(-?\d*)##\r?\n?")
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_NEW_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
_DETACHED = getattr(subprocess, "DETACHED_PROCESS", 0)


def _host_flags() -> int:
    """Cómo se arranca el proceso de una sesión: suelto y sin ventana.

    En un entorno virtual (desarrollo y pruebas), ``python.exe`` es un lanzador
    que arranca el intérprete real como hijo; sin consola que heredar, Windows
    le abriría una ventana a cada sesión. Con una consola oculta, la hereda.
    """
    if sys.prefix != sys.base_prefix:
        return _NO_WINDOW | _NEW_GROUP
    return _DETACHED | _NEW_GROUP

# Lo primero que recibe el PowerShell de una sesión, en una sola línea: salida en
# UTF-8 y la función que ejecuta un comando guardado y avisa al terminar.
_BOOT = (
    "try { [Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false) } catch {}; "
    "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); "
    "$OutputEncoding = [Console]::OutputEncoding; $ProgressPreference = 'SilentlyContinue'; "
    "function __muse { $__muse_n = $args[0]; $__muse_e = $Error[0]; $global:LASTEXITCODE = 0; "
    "try { . ([scriptblock]::Create([IO.File]::ReadAllText("
    "(Join-Path $env:MUSEWIN_SESSION_DIR \"cmd-$__muse_n.ps1\")))) | Out-Default } "
    "catch { [Console]::Error.WriteLine(($_ | Out-String).TrimEnd()) }; "
    # Fue bien si no dejó ningún error nuevo, ni de los que no detienen el comando.
    "$__muse_ok = [object]::ReferenceEquals($Error[0], $__muse_e); "
    "[Console]::Out.WriteLine(\"##muse-done:${__muse_n}:${__muse_ok}:${LASTEXITCODE}##\") }\n"
)
_SHELL_ARGS = "-NoLogo -NoProfile -Command -"
# El PowerShell de una terminal: interactivo, y con UTF-8 para lo que escriban los programas.
_TTY_ARGS = ("-NoLogo -NoProfile -NoExit -Command \"[Console]::InputEncoding = [Console]::OutputEncoding = "
             "[System.Text.UTF8Encoding]::new($false); $OutputEncoding = [Console]::OutputEncoding\"")
_EXIT_AFTER = "; exit $(if ($LASTEXITCODE) { $LASTEXITCODE } elseif ($__muse_ok) { 0 } else { 1 })"

USAGE = """\
muse-session: PowerShell sessions that stay open between commands.

  muse-session start [name] [-Cwd <folder>]
      Open a session. It keeps its folder, variables and running programs.
  muse-session send <name> '<text>' [-Wait <seconds>]
      If the session is ready, run <text> in it. If something is still running
      there, <text> is typed as its input (an answer to a question it asked).
      Prints the new output. -Raw always types it as input.
  muse-session run '<command>' [-Name <name>] [-Cwd <folder>] [-Wait <seconds>]
      Run one command in the background; its session closes when it ends.
  muse-session read <name> [-Wait <seconds>] [-All] [-Tail <lines>]
      Print the output since the last read. -Wait waits for the running
      command to finish, up to that many seconds.
  muse-session list
  muse-session stop <name> | -All
      Stop a session and everything it started, and forget it.

-Wait is 15 seconds by default and 75 at most. The last line always says whether
the session is ready, still running or closed. For something longer, do not keep
waiting: muse-watch session <name> '<note>' makes this PC message you when it
ends, so you can end your turn.

A real terminal, for full-screen programs (editors, menus, installers that
use the arrow keys) and for programs that read from the console:

  muse-session start <name> -Tty [-Cols 120] [-Rows 30] [-Cwd <folder>]
  muse-session send <name> '<text>' [-NoEnter] [-Wait <seconds>] [-Until '<text>']
      Type <text> and press Enter. Prints the lines that scrolled off the top
      since the last read, then the screen as it is now.
  muse-session keys <name> <key> [<key> ...]
      Press keys: enter tab esc space backspace delete up down left right home
      end pageup pagedown f1..f12 shift+tab ctrl+c (ctrl+ any letter) alt+x.
      A word that is not a key is typed as it is: keys vim esc ':wq' enter
  muse-session read <name> [-Wait <seconds>] [-Until '<text>']
      The screen now. -Until waits until that text is on the screen.
  muse-session resize <name> [-Cols <n>] [-Rows <n>]

The screen is text without colors. Text that is highlighted (reverse video or a
background color: the selected item of a menu, a status bar) is listed under
the screen. There is no mouse: use the keys. The owner can watch the terminal,
and type in it, from the app.

-Until looks at the whole screen, the line you typed included: wait for text
that is not in your own command.

A terminal has no "command finished": answers come back when the screen has
been still for a moment, or when -Until appears. What you type is kept in the
owner's activity log, so never type their passwords: when a program asks for
one, tell the owner.
"""


class Problem(Exception):
    """Un error que se le cuenta a Muse tal cual."""


# --- Archivos de una sesión ---------------------------------------------------

def _read_json(path: Path) -> dict | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _write_json(path: Path, value: dict) -> None:
    temp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    temp.write_text(json.dumps(value), encoding="utf-8")
    for _ in range(50):
        try:
            os.replace(temp, path)
            return
        except PermissionError:      # otro proceso lo está leyendo
            time.sleep(0.02)
    os.replace(temp, path)


def _update_meta(directory: Path, **changes) -> dict:
    meta = _read_json(directory / "meta.json") or {}
    meta.update(changes)
    _write_json(directory / "meta.json", meta)
    return meta


def _log_size(directory: Path) -> int:
    try:
        return (directory / "output.log").stat().st_size
    except OSError:
        return 0


@contextlib.contextmanager
def _locked(directory: Path):
    """Un envío cada vez por sesión: Muse puede lanzar varios comandos a la par."""
    lock = directory / "lock"
    deadline = time.monotonic() + 10
    while True:
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            break
        except FileExistsError:
            if time.monotonic() > deadline:     # quien lo tenía murió a medias
                break
            time.sleep(0.05)
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            lock.unlink()


# --- Procesos -------------------------------------------------------------------

def _open_process(pid: int):
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
    return kernel32.OpenProcess(0x00100000 | 0x1000, False, pid)   # SYNCHRONIZE | QUERY_LIMITED


def _handle_alive(handle) -> bool:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    return kernel32.WaitForSingleObject(handle, 0) == 0x102          # WAIT_TIMEOUT


def _pid_alive(pid: object) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return False
    handle = _open_process(pid)
    if not handle:
        return False
    try:
        return _handle_alive(handle)
    finally:
        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel32.CloseHandle(handle)


# Dentro de un contenedor (el nivel estricto del modo aislado, ``container.py``) un proceso no ve los de otro
# contenedor ni el del motor, así que «sigue vivo» no se pregunta por su número de proceso: quien vive tiene tomado
# un candado sobre un archivo, y Windows lo suelta solo cuando el proceso termina.
ALIVE = "alive.lock"            # el del anfitrión de una sesión, en su carpeta
ENGINE_LOCK = "engine.lock"     # el del motor, en la carpeta de las sesiones
KILL = "kill.request"           # «mata tú esta sesión»: se lo pide al motor quien no puede verla
_held: list[int] = []           # los que tiene este proceso, hasta que termine
_LOCK_AT = 1 << 30              # el byte que se toma: lejos del principio, para que el archivo (vacío) se pueda leer


def _hold(path: Path) -> int | None:
    """Toma el candado de ``path`` y lo conserva mientras este proceso viva (o hasta ``_release``). None si no pudo."""
    import msvcrt
    for _ in range(40):
        try:
            handle = os.open(path, os.O_RDWR | os.O_CREAT)
        except OSError:
            return None
        try:
            os.lseek(handle, _LOCK_AT, os.SEEK_SET)
            msvcrt.locking(handle, msvcrt.LK_NBLCK, 1)
        except OSError:                 # alguien lo está mirando justo ahora
            os.close(handle)
            time.sleep(0.05)
            continue
        _held.append(handle)
        return handle
    return None


def _release(handle: int | None) -> None:
    """Suelta un candado tomado con ``_hold``."""
    if handle in _held:
        _held.remove(handle)
        with contextlib.suppress(OSError):
            os.close(handle)


def _lock_held(path: Path) -> bool | None:
    """Si otro proceso tiene tomado el candado de ``path``. None si no hay tal archivo o no se deja abrir."""
    import msvcrt
    try:
        handle = os.open(path, os.O_RDWR)
    except OSError:
        return None
    try:
        try:
            os.lseek(handle, _LOCK_AT, os.SEEK_SET)
            msvcrt.locking(handle, msvcrt.LK_NBLCK, 1)
        except OSError:
            return True
        os.lseek(handle, _LOCK_AT, os.SEEK_SET)
        msvcrt.locking(handle, msvcrt.LK_UNLCK, 1)
        return False
    finally:
        os.close(handle)


def _host_alive(directory: Path, pid: object) -> bool:
    """Si el anfitrión de una sesión sigue en marcha: por su candado y, si no lo hay, por su proceso."""
    held = _lock_held(directory / ALIVE)
    return _pid_alive(pid) if held is None else held


def _engine_gone(env: dict, directory: Path):
    """Una función que dice si el motor ya no está: la app se cerró y no queda nada de Muse en marcha."""
    if env.get("MUSEWIN_CONTAINED") == "1":
        lock = directory.parent / ENGINE_LOCK
        return lambda: _lock_held(lock) is False
    pid = env.get("MUSEWIN_ENGINE_PID", "")
    engine = _open_process(int(pid)) if pid.isdigit() else None
    return lambda: bool(engine) and not _handle_alive(engine)


def _shell(meta: dict, env: dict) -> str:
    """El intérprete de la sesión. Dentro de un contenedor, uno instalado desde la Tienda de Microsoft no arranca
    desde otro programa (se probó: «The file cannot be accessed by the system»), así que ahí se usa el PowerShell
    que trae Windows."""
    shell = meta.get("shell") or env.get("MUSEWIN_SHELL") or "powershell.exe"
    if env.get("MUSEWIN_CONTAINED") == "1" and "\\windowsapps\\" in shell.lower():
        return os.path.join(env.get("SystemRoot") or "C:\\Windows", "System32", "WindowsPowerShell", "v1.0",
                            "powershell.exe")
    return shell


def _taskkill() -> str:
    """El de Windows, por su carpeta, no el primero del PATH. (Este archivo corre solo: no importa ``elevated``.)"""
    room = ctypes.create_unicode_buffer(260)
    ctypes.WinDLL("kernel32").GetSystemDirectoryW(room, 260)
    return os.path.join(room.value or r"C:\Windows\System32", "taskkill.exe")


def _kill_tree(pid: object) -> None:
    if not isinstance(pid, int) or pid <= 0:
        return
    with contextlib.suppress(OSError, subprocess.TimeoutExpired):
        subprocess.run([_taskkill(), "/PID", str(pid), "/T", "/F"], capture_output=True,
                       timeout=10, creationflags=_NO_WINDOW)


# --- El anfitrión: un proceso por sesión ---------------------------------------------

def _terminal():
    """``terminal.py``, que está junto a este archivo (con ``python -I`` no se puede importar sin más)."""
    name = "musewin_terminal"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name("terminal.py"))
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            del sys.modules[name]
            raise
    return sys.modules[name]


def _host_tty(directory: Path, meta: dict, env: dict) -> int:
    """El anfitrión de una terminal: mantiene la pseudoconsola y publica su pantalla."""
    terminal = _terminal()
    cols, rows = meta["tty"]
    shell = _shell(meta, env)
    lock = threading.Lock()
    gone: list[str] = []                    # líneas que salieron por arriba y aún no están en el registro
    screen = terminal.Screen(cols, rows, gone.append)
    env = dict(env)
    if env.get("TERM", "").lower() == "dumb":
        env["TERM"] = "xterm-256color"
    env.pop("NO_COLOR", None)       # en una consola de verdad el resalte dice qué está elegido
    try:
        pty = terminal.Pty(f'"{shell}" {_TTY_ARGS}', meta.get("cwd") or None, env, cols, rows)
    except OSError as exc:
        _update_meta(directory, state="closed", exit_code=-1, problem=str(exc), ended=time.time())
        return 1
    dirty = threading.Event()

    def pump() -> None:
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        while data := pty.read():
            with lock:
                answer = screen.feed(decoder.decode(data))
            dirty.set()
            if answer:
                pty.write(answer.encode("utf-8"))

    written, sequence = 0, 0

    def publish() -> None:
        nonlocal written, sequence
        with lock:
            lines, gone[:] = list(gone), []
            sequence += 1
            picture = {"seq": sequence, "cols": screen.cols, "rows": screen.rows, "lines": screen.lines(),
                       "cursor": [screen.row + 1, screen.col + 1], "alt": screen.alt,
                       "shown": screen.cursor_shown, "title": screen.title,
                       "marks": [list(mark) for mark in screen.highlights()]}
        if lines and written <= LOG_LIMIT:
            data = ("\n".join(lines) + "\n").encode("utf-8")
            written += len(data)
            with open(directory / "output.log", "ab") as log:
                log.write(data)
        _write_json(directory / "screen.json", picture)

    reader = threading.Thread(target=pump, daemon=True)
    reader.start()
    publish()
    _update_meta(directory, state="running", pid=os.getpid(), child_pid=pty.pid)
    engine_gone = _engine_gone(env, directory)
    position, stopped, code = 0, False, None
    while (code := pty.exit_code()) is None:
        position, messages = _new_inputs(directory, position)
        for message in messages:
            if message.get("stop"):
                stopped = True
            elif isinstance(message.get("type"), str):
                pty.write(message["type"].encode("utf-8"))
            elif isinstance(message.get("resize"), list) and len(message["resize"]) == 2:
                new_cols, new_rows = message["resize"]
                with lock:
                    screen.resize(new_cols, new_rows)
                pty.resize(new_cols, new_rows)
                _update_meta(directory, tty=[new_cols, new_rows])
                dirty.set()
        if engine_gone():
            stopped = True
        if stopped:
            _kill_tree(pty.pid)
            break
        if dirty.is_set():
            dirty.clear()
            publish()
        time.sleep(POLL_S)
    time.sleep(0.3)                         # lo último que pintó antes de irse
    pty.close()
    reader.join(5)
    publish()
    _update_meta(directory, state="closed", exit_code=-1 if code is None else code, stopped=stopped,
                 ended=time.time())
    return 0


def host(directory: Path) -> int:
    meta = _read_json(directory / "meta.json") or {}
    env = dict(os.environ)
    env["MUSEWIN_SESSION_DIR"] = str(directory)
    _hold(directory / ALIVE)            # mientras este proceso viva, la sesión está abierta
    if meta.get("tty"):
        return _host_tty(directory, meta, env)
    shell = _shell(meta, env)
    # La consola oculta de la sesión nace con la página de códigos antigua, y
    # PowerShell fija con ella cómo lee su entrada: se cambia a UTF-8 antes de
    # que arranque, o una respuesta con acentos llegaría rota.
    launch = f'"{env.get("COMSPEC") or "cmd.exe"}" /d /s /c "chcp 65001 >nul & "{shell}" {_SHELL_ARGS}"'
    try:
        child = subprocess.Popen(
            launch, cwd=meta.get("cwd") or None, env=env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0,
            creationflags=_NO_WINDOW | _NEW_GROUP)
    except OSError as exc:
        _update_meta(directory, state="closed", exit_code=-1, problem=str(exc), ended=time.time())
        return 1

    # Lo que va a la entrada del PowerShell sale de un hilo aparte: si nadie la
    # lee, la tubería se llena y escribir se queda esperando.
    outbox: queue.Queue = queue.Queue()

    def feed() -> None:
        while (data := outbox.get()) is not None:
            try:
                child.stdin.write(data)
            except (OSError, ValueError):
                return

    def pump() -> None:
        written = 0
        with open(directory / "output.log", "ab", buffering=0) as log:
            try:
                while chunk := child.stdout.read(65536):
                    if written > LOG_LIMIT:
                        continue        # se sigue leyendo para no frenar al programa
                    log.write(chunk)
                    written += len(chunk)
                    if written > LOG_LIMIT:
                        log.write(b"\n[muse-session: output limit reached; the rest is not kept]\n")
            except (OSError, ValueError):
                pass

    threads = [threading.Thread(target=feed, daemon=True), threading.Thread(target=pump, daemon=True)]
    for thread in threads:
        thread.start()
    outbox.put(_BOOT.encode("utf-8"))
    _update_meta(directory, state="running", pid=os.getpid(), child_pid=child.pid)

    engine_gone = _engine_gone(env, directory)
    position, stopped = 0, False
    while child.poll() is None:
        position, messages = _new_inputs(directory, position)
        for message in messages:
            if message.get("stop"):
                stopped = True
            elif isinstance(message.get("run"), int):
                line = f". __muse {message['run']}" + (_EXIT_AFTER if message.get("exit") else "")
                outbox.put((line + "\n").encode("utf-8"))
            elif isinstance(message.get("raw"), str):
                outbox.put((message["raw"] + "\n").encode("utf-8"))
        if engine_gone():
            stopped = True              # la app se cerró: no queda nada de Muse en marcha
        if stopped:
            _kill_tree(child.pid)
            with contextlib.suppress(subprocess.TimeoutExpired):
                child.wait(timeout=5)
            break
        time.sleep(POLL_S)
    outbox.put(None)
    threads[1].join(3)                  # un nieto con la tubería heredada no retiene el cierre
    code = child.returncode if child.returncode is not None else -1
    _update_meta(directory, state="closed", exit_code=code, stopped=stopped, ended=time.time())
    return 0


def _new_inputs(directory: Path, position: int) -> tuple[int, list[dict]]:
    """Las líneas completas de ``input.jsonl`` desde ``position``.

    Lo leído se borra del archivo (se pisa con espacios): lo que se teclea en una
    sesión, que puede ser una clave, no se queda escrito en el disco.
    """
    try:
        with open(directory / "input.jsonl", "r+b") as file:
            file.seek(position)
            data = file.read()
            end = data.rfind(b"\n") + 1
            if end:
                file.seek(position)
                file.write(b" " * (end - 1) + b"\n")
    except OSError:
        return position, []
    messages = []
    for line in data[:end].splitlines():
        with contextlib.suppress(ValueError):
            message = json.loads(line)
            if isinstance(message, dict):
                messages.append(message)
    return position + end, messages


def _ask_host(directory: Path, message: dict) -> None:
    with open(directory / "input.jsonl", "ab") as file:
        file.write(json.dumps(message).encode("utf-8") + b"\n")


# --- Estado de una sesión -------------------------------------------------------

class State:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.meta = _read_json(directory / "meta.json") or {}
        self.name = directory.name
        self.pending = _read_json(directory / "pending.json")
        self.result: tuple[bool, str] | None = None     # del último comando: fue bien, código
        state = self.meta.get("state")
        if state == "running" and not _host_alive(directory, self.meta.get("pid")):
            # El anfitrión murió sin despedirse.
            self.meta = _update_meta(directory, state="closed", exit_code=None, ended=time.time())
            state = "closed"
        if state != "running":
            self.kind = "closed" if state == "closed" else "starting"
            return
        if self.meta.get("tty"):
            self.kind = "tty"               # una terminal: ni lista ni ocupada, se mira su pantalla
            return
        if self.pending is not None:
            self.result = _find_marker(directory, self.pending)
        # Un trabajo (run) no vuelve a estar listo: tras su comando, se cierra.
        waiting = self.pending is not None and (self.result is None or self.pending.get("exit"))
        self.kind = "busy" if waiting else "ready"

    @property
    def open(self) -> bool:
        return self.kind != "closed"

    def line(self) -> str:
        if self.kind == "closed":
            code = self.meta.get("exit_code")
            how = "stopped" if self.meta.get("stopped") else (
                "closed" if code is None else f"closed, exit code {code}")
            problem = self.meta.get("problem")
            return f"[muse-session {self.name}: {how}{f' ({problem})' if problem else ''}]"
        if self.kind == "tty":
            return (f"[muse-session {self.name}: terminal open. Type: muse-session send {self.name} '<text>'. "
                    f"Keys: muse-session keys {self.name} enter]")
        if self.kind == "busy":
            return (f"[muse-session {self.name}: still running. If it will take long, do not keep waiting: "
                    f"muse-watch session {self.name} '<note>' makes this PC message you when it ends. "
                    f"Output so far: muse-session read {self.name}]")
        if self.result is None:
            return f"[muse-session {self.name}: ready]"
        fine, code = self.result
        outcome = "ok" if fine and code in ("", "0") else "failed"
        return f"[muse-session {self.name}: ready. Last command {outcome}, exit code {code or 0}]"


def _find_marker(directory: Path, pending: dict) -> tuple[bool, str] | None:
    try:
        with open(directory / "output.log", "rb") as log:
            log.seek(int(pending.get("offset", 0)))
            data = log.read()
    except (OSError, ValueError):
        return None
    for match in _MARKER.finditer(data):
        if int(match.group(1)) == pending.get("n"):
            return match.group(2) == b"True", match.group(3).decode()
    return None


def _take(directory: Path, *, everything: bool = False, tail: int | None = None) -> tuple[str, int]:
    """La salida nueva (o toda, o el final) y cuántos bytes quedan por leer."""
    size = _log_size(directory)
    cursor_file = directory / "cursor"
    try:
        cursor = min(int(cursor_file.read_text()), size)
    except (OSError, ValueError):
        cursor = 0
    start = max(0, size - PRINT_LIMIT) if tail is not None else (0 if everything else cursor)
    try:
        with open(directory / "output.log", "rb") as log:
            log.seek(start)
            data = log.read(PRINT_LIMIT + 1)
    except OSError:
        data = b""
    if len(data) > PRINT_LIMIT:
        cut = data.rfind(b"\n", 0, PRINT_LIMIT) + 1 or PRINT_LIMIT
        while 0 < cut < len(data) and data[cut] & 0xC0 == 0x80:     # no partir un carácter
            cut -= 1
        data = data[:cut]
    end = start + len(data)
    if tail is None and not everything:
        cursor_file.write_text(str(end))
    text = _MARKER.sub(b"", data).decode("utf-8", errors="replace")
    if tail is not None:
        text = "".join(text.splitlines(keepends=True)[-tail:]) if tail > 0 else ""
        return text, 0
    return text, size - end


def _stamp(directory: Path) -> tuple[int, int]:
    """Cambia cuando la sesión escribe algo o su pantalla se mueve."""
    try:
        moved = (directory / "screen.json").stat().st_mtime_ns
    except OSError:
        moved = 0
    return _log_size(directory), moved


def _on_screen(directory: Path) -> str:
    return "\n".join((_read_json(directory / "screen.json") or {}).get("lines") or [])


def _wait(directory: Path, seconds: float, *, quiet: bool = False, until: str | None = None) -> State:
    """Espera a que la sesión deje de estar ocupada. ``quiet``: o a que calle un momento.

    ``until`` (terminales): hasta que ese texto esté en la pantalla.
    """
    deadline = time.monotonic() + seconds
    size, changed = _stamp(directory), time.monotonic()
    while True:
        state = State(directory)
        if state.kind in ("closed", "ready") and not (quiet and state.kind == "ready"):
            return state
        now = time.monotonic()
        current = _stamp(directory)
        if current != size:
            size, changed = current, now
        if until:
            if until in _on_screen(directory):
                return state
        elif quiet and now - changed >= QUIET_S:
            return state
        if now >= deadline:
            return state
        time.sleep(POLL_S)


# --- La orden ------------------------------------------------------------------------

def _root() -> Path:
    value = os.environ.get("MUSEWIN_SESSIONS_DIR")
    if not value:
        raise Problem("muse-session only works inside a command that Muse runs on this PC")
    root = Path(value)
    root.mkdir(parents=True, exist_ok=True)
    return root


def _sessions(root: Path) -> list[State]:
    found = [State(entry) for entry in root.iterdir() if (entry / "meta.json").is_file()]
    return sorted(found, key=lambda state: state.meta.get("created", 0))


def _existing(root: Path, name: str) -> State:
    if not _NAME.match(name) or not (root / name / "meta.json").is_file():
        names = ", ".join(state.name for state in _sessions(root)) or "none"
        raise Problem(f"there is no session called {name!r} (sessions: {names})")
    return State(root / name)


def _forget(directory: Path) -> None:
    for _ in range(20):
        shutil.rmtree(directory, ignore_errors=True)
        if not directory.exists():
            return
        time.sleep(0.1)


def _stop(state: State) -> None:
    if state.open:
        _ask_host(state.directory, {"stop": True})
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline and State(state.directory).open:
            time.sleep(POLL_S)
        if State(state.directory).open:
            _kill_tree(state.meta.get("child_pid"))
            _kill_tree(state.meta.get("pid"))
            if state.meta.get("contained"):     # está en otro contenedor y desde este no se ve: la mata el motor
                with contextlib.suppress(OSError):
                    (state.directory / KILL).write_bytes(b"")
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline and _lock_held(state.directory / ALIVE):
                    time.sleep(POLL_S)
    _forget(state.directory)


def _open(root: Path, name: str | None, cwd: str | None, prefix: str,
          tty: tuple[int, int] | None = None) -> Path:
    sessions = _sessions(root)
    if name is None:
        taken = {state.name for state in sessions}
        name = next(f"{prefix}-{n}" for n in range(1, 10_000) if f"{prefix}-{n}" not in taken)
    if not _NAME.match(name):
        raise Problem("a session name is letters, digits, - and _, 32 characters at most")
    for state in sessions:
        if state.name.lower() == name.lower():
            if state.open:
                raise Problem(f"session {state.name} is already open")
            _forget(state.directory)
    running = [state for state in sessions if state.open]
    if len(running) >= MAX_SESSIONS:
        raise Problem(f"{MAX_SESSIONS} sessions are open already; stop one first (muse-session list)")
    closed = [state for state in sessions if not state.open and state.directory.exists()]
    for state in closed[:max(0, len(closed) - MAX_CLOSED_KEPT)]:
        _forget(state.directory)
    folder = os.path.abspath(cwd) if cwd else os.getcwd()
    if not os.path.isdir(folder):
        raise Problem(f"the folder {folder} does not exist")
    directory = root / name
    directory.mkdir()
    # Dentro de un contenedor, lo que este comando arranque muere con él: el anfitrión lo arranca el motor, que ve
    # la carpeta con ``contained`` (``container.Hosts``).
    contained = os.environ.get("MUSEWIN_CONTAINED") == "1"
    _write_json(directory / "meta.json", {
        "state": "starting", "cwd": folder, "created": time.time(),
        "shell": os.environ.get("MUSEWIN_SHELL") or "", "tty": list(tty) if tty else None,
        "contained": contained,
    })
    if not contained:
        subprocess.Popen(
            [sys.executable, "-I", os.path.abspath(__file__), "host", str(directory)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            cwd=str(directory), creationflags=_host_flags())
    deadline = time.monotonic() + START_TIMEOUT_S
    while time.monotonic() < deadline:
        meta = _read_json(directory / "meta.json") or {}
        if meta.get("state") == "running":
            return directory
        if meta.get("state") == "closed":
            problem = meta.get("problem") or "PowerShell did not start"
            _forget(directory)
            raise Problem(f"could not open the session: {problem}")
        time.sleep(POLL_S)
    _forget(directory)
    raise Problem("could not open the session: it did not start in time")


def _submit(directory: Path, text: str, *, raw: bool = False, then_exit: bool = False) -> bool:
    """Manda ``text`` a la sesión. Devuelve True si fue como comando, False si como entrada."""
    with _locked(directory):
        state = State(directory)
        if not state.open:
            raise Problem(f"session {state.name} is closed")
        if raw or state.kind == "busy":
            _ask_host(directory, {"raw": text})
            return False
        number = (state.pending or {}).get("n", -1) + 1
        (directory / f"cmd-{number}.ps1").write_text(text, encoding="utf-8")
        with contextlib.suppress(OSError):
            (directory / f"cmd-{number - 2}.ps1").unlink()
        _write_json(directory / "pending.json", {
            "n": number, "offset": _log_size(directory), "text": text[:200], "at": time.time(),
            "exit": then_exit})
        _ask_host(directory, {"run": number, "exit": then_exit})
        return True


def _type(directory: Path, text: str) -> None:
    """Teclea ``text`` en una terminal, tal cual."""
    with _locked(directory):
        state = State(directory)
        if not state.open:
            raise Problem(f"session {state.name} is closed")
        _ask_host(directory, {"type": text})


def _report(directory: Path, state: State, out, **take) -> None:
    text, left = _take(directory, **take)
    if text:
        out.write(text if text.endswith("\n") else text + "\n")
    if left:
        out.write(f"[{left} more bytes of output waiting: muse-session read {state.name}]\n")
    if state.meta.get("tty"):
        picture = _read_json(directory / "screen.json") or {}
        lines = [str(line) for line in picture.get("lines") or []]
        while lines and not lines[-1]:
            lines.pop()
        row, column = (picture.get("cursor") or [1, 1])[:2]
        what = ", a full-screen program" if picture.get("alt") else ""
        out.write(f"--- screen ({picture.get('cols')}x{picture.get('rows')}{what}; cursor at line {row}, "
                  f"column {column}) ---\n")
        out.write("\n".join(lines) + "\n" if lines else "")
        out.write("--- end of screen ---\n")
        marks = [mark for mark in picture.get("marks") or [] if isinstance(mark, list) and len(mark) == 3]
        if marks:
            out.write("highlighted: " + "; ".join(f"line {mark[0]} \"{mark[2]}\"" for mark in marks) + "\n")
    out.write(state.line() + "\n")


def _size(options: dict, now: tuple[int, int] | None = None) -> tuple[int, int]:
    terminal = _terminal()
    now = now or (terminal.DEFAULT_COLS, terminal.DEFAULT_ROWS)
    size = []
    for name, default, low, high in (("cols", now[0], terminal.MIN_COLS, terminal.MAX_COLS),
                                     ("rows", now[1], terminal.MIN_ROWS, terminal.MAX_ROWS)):
        try:
            value = int(options.get(name, default))
        except ValueError:
            value = -1
        if not low <= value <= high:
            raise Problem(f"-{name.capitalize()} takes a number from {low} to {high}")
        size.append(value)
    return size[0], size[1]


def _parse(args: list[str]) -> tuple[list[str], dict]:
    """Separa las opciones (-Wait 30, -Cwd x, -Name x, -Tail n, -Raw, -All, -Tty…) del resto."""
    valued = {"wait", "cwd", "name", "tail", "cols", "rows", "until"}
    flags = {"raw", "all", "tty", "noenter"}
    words, options = [], {}
    index = 0
    while index < len(args):
        key = args[index].lstrip("-").lower() if args[index].startswith("-") else ""
        if key in flags:
            options[key] = True
        elif key in valued:
            if index + 1 >= len(args):
                raise Problem(f"{args[index]} needs a value")
            index += 1
            options[key] = args[index]
        else:
            words.append(args[index])
        index += 1
    return words, options


def _seconds(options: dict, default: float) -> float:
    if "wait" not in options:
        return default
    try:
        return max(0.0, min(float(options["wait"]), MAX_WAIT_S))
    except ValueError:
        raise Problem("-Wait takes a number of seconds") from None


def _age(since: object) -> str:
    seconds = int(time.time() - since) if isinstance(since, (int, float)) else 0
    if seconds < 90:
        return f"{seconds}s"
    return f"{seconds // 60}m" if seconds < 5400 else f"{seconds // 3600}h"


def command(args: list[str], out) -> int:
    words, options = _parse(args)
    verb = words[0].lower() if words else "help"
    rest = words[1:]
    if verb in ("help", "-h", "--help", "/?"):
        out.write(USAGE)
        return 0
    root = _root()

    if verb == "start":
        name = rest[0] if rest else options.get("name")
        if options.get("tty"):
            size = _size(options)
            directory = _open(root, name, options.get("cwd"), "terminal", tty=size)
            meta = _read_json(directory / "meta.json") or {}
            out.write(f"Terminal {directory.name} is open in {meta.get('cwd')} ({size[0]}x{size[1]}).\n")
            _report(directory, _wait(directory, 6, quiet=True), out)
            return 0
        directory = _open(root, name, options.get("cwd"), "session")
        meta = _read_json(directory / "meta.json") or {}
        out.write(f"Session {directory.name} is open in {meta.get('cwd')}.\n")
        out.write(f"Run commands in it with: muse-session send {directory.name} '<command>'\n")
        return 0

    if verb == "resize":
        if not rest:
            raise Problem("resize needs a terminal: muse-session resize <name> -Cols 160 -Rows 40")
        state = _existing(root, rest[0])
        if state.kind != "tty":
            raise Problem(f"{state.name} is not an open terminal")
        size = _size(options, tuple(state.meta["tty"]))
        with _locked(state.directory):
            _ask_host(state.directory, {"resize": list(size)})
        out.write(f"Terminal {state.name} is now {size[0]}x{size[1]}.\n")
        _report(state.directory, _wait(state.directory, 6, quiet=True), out)
        return 0

    if verb == "keys":
        if len(rest) < 2:
            raise Problem("keys needs a terminal and at least one key: muse-session keys <name> enter")
        state = _existing(root, rest[0])
        if not state.meta.get("tty"):
            raise Problem(f"{state.name} is not a terminal; open one with: muse-session start <name> -Tty")
        terminal = _terminal()
        _type(state.directory, "".join(terminal.key(word) or word for word in rest[1:]))
        after = _wait(state.directory, _seconds(options, DEFAULT_WAIT_S), quiet=True, until=options.get("until"))
        _report(state.directory, after, out)
        return 0

    if verb == "run":
        if not rest:
            raise Problem("run needs a command: muse-session run '<command>'")
        if options.get("tty"):
            raise Problem("run has no terminal; open one with: muse-session start <name> -Tty")
        directory = _open(root, options.get("name"), options.get("cwd"), "job")
        _submit(directory, " ".join(rest), then_exit=True)
        out.write(f"Started {directory.name}.\n")
        _report(directory, _wait(directory, _seconds(options, 0)), out)
        return 0

    if verb == "send":
        if len(rest) < 2:
            raise Problem("send needs a session and a text: muse-session send <name> '<text>'")
        state = _existing(root, rest[0])
        if state.meta.get("tty"):
            text = " ".join(rest[1:]).replace("\r\n", "\r").replace("\n", "\r")
            _type(state.directory, text if options.get("noenter") else text + "\r")
            after = _wait(state.directory, _seconds(options, DEFAULT_WAIT_S), quiet=True,
                          until=options.get("until"))
            _report(state.directory, after, out)
            return 0
        as_command = _submit(state.directory, " ".join(rest[1:]), raw=bool(options.get("raw")))
        after = _wait(state.directory, _seconds(options, DEFAULT_WAIT_S), quiet=not as_command)
        if not as_command:
            out.write("[typed as input to what is running in the session]\n")
        _report(state.directory, after, out)
        return 0

    if verb == "read":
        if not rest:
            raise Problem("read needs a session: muse-session read <name>")
        state = _existing(root, rest[0])
        if state.kind == "tty" and ("wait" in options or "until" in options):
            state = _wait(state.directory, _seconds(options, DEFAULT_WAIT_S), quiet=True,
                          until=options.get("until"))
        elif state.kind == "busy" and "wait" in options:
            state = _wait(state.directory, _seconds(options, 0))
        tail = None
        if "tail" in options:
            try:
                tail = max(0, int(options["tail"]))
            except ValueError:
                raise Problem("-Tail takes a number of lines") from None
        _report(state.directory, state, out, everything=bool(options.get("all")), tail=tail)
        return 0

    if verb == "list":
        sessions = _sessions(root)
        if not sessions:
            out.write("No sessions. Open one with: muse-session start\n")
        for state in sessions:
            last = ((state.pending or {}).get("text") or "").replace("\r", " ").replace("\n", " ")[:70]
            kind = "terminal" if state.kind == "tty" else state.kind
            out.write(f"{state.name}  {kind}  {_age(state.meta.get('created'))}  "
                      f"{state.meta.get('cwd', '')}{'  | ' + last if last else ''}\n")
        return 0

    if verb == "stop":
        targets = _sessions(root) if options.get("all") else [_existing(root, name) for name in rest]
        if not targets and not options.get("all"):
            raise Problem("stop needs a session name, or -All")
        for state in targets:
            _stop(state)
            out.write(f"Stopped {state.name}.\n")
        return 0

    raise Problem(f"unknown action {verb!r}; see muse-session help")


# --- Para la app: que el dueño vea y use lo que Muse tiene abierto ------------------

VIEW_LINES = 200


def listing(root: Path) -> list[dict]:
    """Las sesiones abiertas, para enseñárselas al dueño."""
    try:
        found = _sessions(root)
    except OSError:
        return []
    shown = []
    for state in found:
        if not state.open:
            continue
        pending = state.pending or {}
        shown.append({
            "name": state.name,
            "kind": "terminal" if state.meta.get("tty") else "job" if pending.get("exit") else "session",
            "busy": state.kind == "busy",
            "cwd": state.meta.get("cwd") or "",
            "created": state.meta.get("created") or 0,
            "last": str(pending.get("text") or "").replace("\r", " ").replace("\n", " ")[:120],
        })
    return shown


def view(root: Path, name: object) -> dict | None:
    """Lo que se ve en una sesión: la pantalla de una terminal, o el final de la salida de las demás."""
    if not isinstance(name, str) or not _NAME.match(name) or not (root / name / "meta.json").is_file():
        return None
    directory = root / name
    state = State(directory)
    seen = {"name": name, "open": state.open, "terminal": bool(state.meta.get("tty")), "status": state.line()}
    if seen["terminal"]:
        picture = _read_json(directory / "screen.json") or {}
        seen.update(lines=[str(line) for line in picture.get("lines") or []],
                    cursor=(picture.get("cursor") or [1, 1])[:2], cols=picture.get("cols"),
                    rows=picture.get("rows"), seq=picture.get("seq") or 0)
        return seen
    size = _log_size(directory)
    try:
        with open(directory / "output.log", "rb") as log:
            log.seek(max(0, size - PRINT_LIMIT))
            data = log.read()
    except OSError:
        data = b""
    text = _MARKER.sub(b"", data).decode("utf-8", errors="replace")
    seen.update(lines=text.splitlines()[-VIEW_LINES:], seq=size)
    return seen


def type_into(root: Path, name: object, text: object, enter: bool = True) -> bool:
    """El dueño escribe en una sesión desde la app. No queda en ningún registro."""
    if not isinstance(text, str) or not isinstance(name, str) or not _NAME.match(name):
        return False
    directory = root / name
    if not (directory / "meta.json").is_file():
        return False
    state = State(directory)
    if not state.open or len(text) > 8192:
        return False
    with _locked(directory):
        if state.meta.get("tty"):
            _ask_host(directory, {"type": text.replace("\r\n", "\r").replace("\n", "\r") + ("\r" if enter else "")})
        else:
            _ask_host(directory, {"raw": text})      # la entrada de lo que esté en marcha; el Enter va solo
    return True


def stop(root: Path, name: object) -> bool:
    if not isinstance(name, str) or not _NAME.match(name) or not (root / name / "meta.json").is_file():
        return False
    _stop(State(root / name))
    return True


def stop_open(root: Path, patience_s: float = 3.0) -> int:
    """Cierra todas las sesiones abiertas a la vez. Devuelve cuántas eran.

    Se les pide a todas que cierren y se espera un poco, una sola vez para todas; a la que
    siga abierta (ocupada con algo que no suelta) se le mata el árbol de procesos. Así una
    pausa no tarda más por haber muchas terminales.
    """
    try:
        found = [state for state in _sessions(root) if state.open]
    except OSError:
        return 0
    for state in found:
        with contextlib.suppress(OSError):
            _ask_host(state.directory, {"stop": True})
    deadline = time.monotonic() + patience_s
    while time.monotonic() < deadline and any(State(state.directory).open for state in found):
        time.sleep(POLL_S)
    for state in found:
        latest = State(state.directory)
        if latest.open:
            _kill_tree(latest.meta.get("child_pid"))
            _kill_tree(latest.meta.get("pid"))
        _forget(state.directory)
    return len(found)


def stop_all(root: Path) -> None:
    """Cierra y olvida todas las sesiones. Lo llama el motor al arrancar y al salir."""
    try:
        entries = [entry for entry in root.iterdir() if entry.is_dir()]
    except OSError:
        return
    for entry in entries:
        meta = _read_json(entry / "meta.json") or {}
        if meta.get("state") != "closed" and _pid_alive(meta.get("pid")):
            _kill_tree(meta.get("child_pid"))
            _kill_tree(meta.get("pid"))
        _forget(entry)


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError, ValueError):
            stream.reconfigure(encoding="utf-8", errors="replace", newline="\n")
    if len(argv) == 2 and argv[0] == "host":
        return host(Path(argv[1]))
    # La función de PowerShell pasa los argumentos en JSON: así las comillas llegan enteras.
    packed = os.environ.get("MUSEWIN_SESSION_ARGS")
    if packed is not None and not argv:
        try:
            argv = [str(item) for item in json.loads(packed)]
        except (ValueError, TypeError):
            argv = []
    try:
        return command(argv, sys.stdout)
    except Problem as problem:
        print(f"muse-session: {problem}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
