"""El PC avisa a Muse: lo que hay detrás de ``muse-watch``.

Muse solo se entera de lo que pasa en el PC cuando pregunta. Con esto deja un
encargo ("cuando termine la compilación", "a las 17:00", "cuando el dueño
vuelva") y el motor le escribe en el chat cuando ocurre, con la nota que él
mismo dejó.

- Este archivo es dos cosas: la herramienta que Muse llama dentro de
  ``system.run`` (se ejecuta suelta, con ``python -I``: solo biblioteca
  estándar) y el vigilante que el motor importa (``Watcher``).
- Cada encargo es un archivo JSON en ``%LOCALAPPDATA%\\MuseWindows\\watches``.
  Sobreviven a un reinicio de la app: un recordatorio para mañana sigue ahí.
- El dueño los ve en la app y puede quitar cualquiera; con el permiso
  "Avisar a Muse" apagado no se crean ni se envían.
- Un encargo avisa una vez, salvo que se pida ``-Repeat``. Hay un tope de
  encargos y de avisos por hora: un aviso es un mensaje en el chat del dueño.
"""

from __future__ import annotations

import contextlib
import ctypes
import json
import os
import re
import shutil
import stat
import sys
import time
from ctypes import wintypes
from pathlib import Path
from typing import Callable

try:
    from musewin import notices
except ModuleNotFoundError:
    # muse-watch ejecuta este archivo suelto y aislado (``python -I``): su carpeta no está en la ruta
    # de módulos, así que el que redacta los avisos se carga por su ruta, de al lado de este archivo.
    import importlib.util
    _spec = importlib.util.spec_from_file_location("musewin_notices", Path(__file__).with_name("notices.py"))
    notices = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(notices)
Fact = notices.Fact

MAX_WATCHES = 20
MAX_NOTE_CHARS = 500
MAX_ROUTINE_CHARS = 60      # el nombre de la rutina que un encargo lanza al ocurrir (``-Routine``)
MAX_PER_HOUR = 20           # avisos que salen hacia Muse en una hora
POLL_S = 2.0
SETTLE_S = 3.0              # un archivo que se está escribiendo: se espera a que deje de cambiar
MIN_REPEAT_S = 60           # entre dos avisos del mismo encargo
KEEP_UNSENT_S = 24 * 3600   # un aviso que no pudo salir en un día ya no interesa
MAX_TIMER_S = 366 * 24 * 3600
MAX_FOLDER_NAMES = 5000
BACK_S = 30                 # menos que esto sin tocar el PC: el dueño está delante
MAX_WINDOWS = 3             # encargos de ventana a la vez: cada uno tiene su lector en marcha
ONCE_ONLY = ("in", "session", "process", "window")
_PARTIAL = (".crdownload", ".part", ".partial", ".download", ".tmp")
# PowerShell lee 30s y 1d como números (les quita la letra): por eso las unidades largas.
_DURATION = re.compile(r"(\d+)\s*(s|secs?|seconds?|m|mins?|minutes?|h|hours?|d|days?)\Z", re.IGNORECASE)
_CLOCK = re.compile(r"(\d{1,2}):(\d{2})\Z")
_ID = re.compile(r"w\d{1,4}\Z")

USAGE = """\
muse-watch: have this PC message you when something happens.

  muse-watch in <30sec|20min|2h|1day> '<note>'
  muse-watch at <HH:mm> '<note>'            also 'yyyy-MM-dd HH:mm'
  muse-watch session <name> '<note>'        what runs in that muse-session ends
  muse-watch process <name|pid> '<note>'    that program closes
  muse-watch window <title> '<note>'        what that window says changed and has
                                            been still for 10 seconds: someone
                                            answered. Part of its title is enough
  muse-watch file <path> '<note>'           it appears, changes or is deleted;
                                            a folder: something new in it
  muse-watch battery <percent> '<note>'     on battery, at or below that
  muse-watch disk <drive> <GB> '<note>'     less free space than that
  muse-watch back [minutes] '<note>'        the owner uses the PC again after
                                            that long away (5 by default)
  muse-watch away <minutes> '<note>'        nobody touched the PC for that long
  muse-watch list
  muse-watch cancel <id> | -All

When it happens you get a chat message from this PC with your note, so write
in the note what you will want to do then. It tells you once; add -Repeat to
keep watching (at HH:mm then means every day; not for in, session, process,
window).
Add -Routine '<name>' and, when it happens, this PC first runs that step
routine of the owner by itself, then messages you with how it went. Only a
routine the owner marked to run by itself (routine.list: `alone` true).
The owner sees these in the app and can remove any. They survive a restart.
"""


class Problem(Exception):
    """Algo que Muse pidió mal; el mensaje se le cuenta."""


# ---------------------------------------------------------------- archivos

def _read(path: Path) -> dict | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) and _ID.match(str(value.get("id", ""))) else None


def _write(directory: Path, watch: dict, *, new: bool = False) -> None:
    path = directory / f"{watch['id']}.json"
    if not new and not path.exists():
        return          # lo quitaron mientras se miraba: no se resucita
    directory.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(f".{os.getpid()}.tmp")
    temporary.write_text(json.dumps(watch, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, path)


def load(directory: Path) -> list[dict]:
    """Los encargos guardados, del más antiguo al más nuevo."""
    try:
        paths = sorted(directory.glob("w*.json"))
    except OSError:
        return []
    found = [watch for watch in (_read(path) for path in paths) if watch is not None]
    return sorted(found, key=lambda watch: watch.get("created", 0))


def cancel(directory: Path, watch_id: object) -> bool:
    if not isinstance(watch_id, str) or not _ID.match(watch_id):
        return False
    try:
        (directory / f"{watch_id}.json").unlink()
    except OSError:
        return False
    return True


def public(watch: dict) -> dict:
    """Lo que la app enseña de un encargo."""
    return {"id": watch["id"], "kind": watch.get("kind", ""), "target": str(watch.get("target", "")),
            "amount": watch.get("amount"), "due": watch.get("due"), "note": watch.get("note", ""),
            "repeat": bool(watch.get("repeat")), "routine": str(watch.get("routine") or "")}


# ---------------------------------------------------------------- lo que se mira en el PC

class _PowerStatus(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_ubyte),
                ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_byte),
                ("BatteryLifeTime", wintypes.DWORD), ("BatteryFullLifeTime", wintypes.DWORD)]


class _LastInput(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


class _ProcessEntry(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260)]


class Probes:
    """El PC de verdad. Las pruebas ponen otro."""

    def __init__(self, sessions_root: Path | None = None, windows=None) -> None:
        self.sessions_root = sessions_root
        self.windows = windows      # ``window_watch.Windows``; solo en el motor

    def now(self) -> float:
        return time.time()

    def session(self, name: str) -> tuple[str, str]:
        """("busy" | "ready" | "closed" | "gone", cómo acabó)."""
        directory = (self.sessions_root or Path()) / name
        meta = _read_any(directory / "meta.json")
        if self.sessions_root is None or meta is None:
            return "gone", ""
        if meta.get("state") != "running":
            code = meta.get("exit_code")
            return ("closed", "" if code is None else f"exit code {code}") if meta.get("state") == "closed" \
                else ("busy", "")
        try:
            from musewin import sessions      # solo en el motor: la herramienta no llega aquí
        except ImportError:
            return "busy", ""
        state = sessions.State(directory)
        if state.kind in ("busy", "starting"):
            return "busy", ""
        if state.kind == "closed":
            code = state.meta.get("exit_code")
            return "closed", "" if code is None else f"exit code {code}"
        if state.result is None:
            return "ready", ""
        fine, code = state.result
        return "ready", "it went well" if fine else f"it failed, exit code {code or '?'}"

    def processes(self) -> dict[int, str]:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ProcessEntry)]
        kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ProcessEntry)]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        snapshot = kernel32.CreateToolhelp32Snapshot(0x2, 0)
        if snapshot in (None, wintypes.HANDLE(-1).value):
            raise OSError("no process list")
        found: dict[int, str] = {}
        try:
            entry = _ProcessEntry()
            entry.dwSize = ctypes.sizeof(_ProcessEntry)
            more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
            while more:
                found[int(entry.th32ProcessID)] = entry.szExeFile.lower()
                more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
        finally:
            kernel32.CloseHandle(snapshot)
        return found

    def running(self, target: str) -> bool:
        processes = self.processes()
        if target.isdigit():
            return int(target) in processes
        name = target.lower()
        return any(exe in (name, name + ".exe") for exe in processes.values())

    def titled(self, title: str) -> str:
        """El título entero de una ventana a la vista que contiene ese texto, o ""."""
        user32 = ctypes.WinDLL("user32")
        found: list[str] = []

        def visit(window, _data) -> int:
            if user32.IsWindowVisible(wintypes.HWND(window)):
                text = ctypes.create_unicode_buffer(512)
                user32.GetWindowTextW(wintypes.HWND(window), text, 512)
                if title.lower() in text.value.lower():
                    found.append(text.value)
            return 1
        user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)(visit), None)
        return found[0] if found else ""

    def window(self, watch_id: str, title: str, state: dict) -> str:
        """Cómo acabó de cambiar esa ventana, o "" si todavía nada."""
        return self.windows.look(watch_id, title, state) if self.windows is not None else ""

    def keep_windows(self, wanted: set[str]) -> None:
        if self.windows is not None:
            self.windows.keep(wanted)

    def signature(self, path: str) -> list | None:
        try:
            status = os.stat(path)
            if stat.S_ISDIR(status.st_mode):
                names = sorted(name for name in os.listdir(path) if not name.lower().endswith(_PARTIAL))
                return ["dir", names[:MAX_FOLDER_NAMES]]
        except OSError:
            return None
        return ["file", status.st_mtime_ns, status.st_size]

    def battery(self) -> tuple[bool, int] | None:
        """(con batería, porcentaje), o None si el PC no tiene."""
        status = _PowerStatus()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
            return None
        if status.BatteryFlag & 128 or status.BatteryLifePercent > 100:
            return None
        return status.ACLineStatus == 0, int(status.BatteryLifePercent)

    def free_gb(self, drive: str) -> float | None:
        try:
            return shutil.disk_usage(f"{drive}:\\").free / 1024 ** 3
        except OSError:
            return None

    def idle_s(self) -> float:
        last = _LastInput()
        last.cbSize = ctypes.sizeof(_LastInput)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(last)):
            return 0.0
        return ((ctypes.windll.kernel32.GetTickCount() - last.dwTime) & 0xFFFFFFFF) / 1000


def _read_any(path: Path) -> dict | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


# ---------------------------------------------------------------- cuándo ocurre

def _next_clock(hour: int, minute: int, after: float) -> float:
    """La próxima vez que el reloj del PC marca esa hora."""
    day = time.localtime(after)
    due = time.mktime((day.tm_year, day.tm_mon, day.tm_mday, hour, minute, 0, 0, 0, -1))
    if due <= after:
        due = time.mktime((day.tm_year, day.tm_mon, day.tm_mday + 1, hour, minute, 0, 0, 0, -1))
    return due


def _minutes(seconds: float) -> str:
    minutes = max(1, round(seconds / 60))
    return f"{minutes} minute{'s' if minutes != 1 else ''}" if minutes < 120 else f"{round(minutes / 60)} hours"


def happened(watch: dict, probes: Probes) -> str | None:
    """Qué ocurrió, o None si todavía nada. Apunta en ``watch["state"]`` lo que va viendo."""
    kind, target, state = watch["kind"], str(watch.get("target", "")), watch.setdefault("state", {})
    now = probes.now()
    if kind in ("in", "at"):
        due = float(watch["due"])
        if now < due:
            return None
        late = now - due
        when = time.strftime("%H:%M", time.localtime(due))
        if watch.get("repeat") and _CLOCK.match(target):
            hour, minute = (int(part) for part in target.split(":"))
            watch["due"] = _next_clock(hour, minute, now)
        return Fact(f"it is time (set for {when})" + (
            f"; this comes {_minutes(late)} late because the PC or the app was off" if late > 300 else ""),
            "time", when=when, late=late)
    if kind == "session":
        how, result = probes.session(target)
        if how == "busy":
            return None
        if how == "ready":
            return Fact(f"the command in session {target!r} finished" + (f": {result}" if result else ""),
                        "session_done", target=target, result=result)
        return Fact(f"what ran in session {target!r} ended" + (f" ({result})" if result else ""),
                    "session_ended", target=target, result=result)
    if kind == "process":
        return None if probes.running(target) else Fact(
            f"the program {target!r} is no longer running", "closed", target=target)
    if kind == "window":
        how = probes.window(watch["id"], target, state)
        if not how:
            return None
        if how == "gone":
            return Fact(f"the window {target!r} is not open, or it cannot be read", "window_gone", target=target)
        return Fact(f"what the window {target!r} says changed" + (
            " and has been still for a while" if how == "still" else " and is still changing after half an hour"),
            "window_still" if how == "still" else "window_moving", target=target)
    if kind == "file":
        seen = probes.signature(target)
        if "base" not in state:
            state["base"] = seen
            return None
        if seen == state["base"]:
            state.pop("seen", None)
            return None
        if seen != state.get("seen"):       # sigue cambiando: se espera a que pare
            state["seen"], state["since"] = seen, now
            return None
        if now - state.get("since", now) < SETTLE_S:
            return None
        base, state["base"] = state["base"], seen
        state.pop("seen", None)
        if seen is None:
            return Fact(f"{target} was deleted", "file_deleted", target=target)
        if base is None:
            return Fact(f"{target} appeared", "file_appeared", target=target)
        if seen[0] == "dir" and base[0] == "dir":
            new = [name for name in seen[1] if name not in set(base[1])]
            if not new:
                return None                 # solo se quitó algo: no es lo que se esperaba
            more = f" and {len(new) - 5} more" if len(new) > 5 else ""
            return Fact(f"new in {target}: {', '.join(new[:5])}{more}", "file_new",
                        target=target, names=new[:5], more=max(0, len(new) - 5))
        return Fact(f"{target} changed", "file_changed", target=target)
    if kind == "battery":
        level = probes.battery()
        low = level is not None and level[0] and level[1] <= int(watch["amount"])
        if not low:
            state["armed"] = True
            return None
        if not state.get("armed", True):
            return None
        state["armed"] = False
        return Fact(f"the battery is at {level[1]}% and the PC is not plugged in", "battery", level=level[1])
    if kind == "disk":
        free = probes.free_gb(target)
        low = free is not None and free < float(watch["amount"])
        if not low:
            state["armed"] = True
            return None
        if not state.get("armed", True):
            return None
        state["armed"] = False
        return Fact(f"drive {target}: has {free:.1f} GB free", "disk_free", target=target, free=round(free, 1))
    idle = probes.idle_s()
    wanted = float(watch["amount"]) * 60
    if kind == "away":
        if idle < wanted:
            state["armed"] = True
            return None
        if not state.get("armed", True):
            return None
        state["armed"] = False
        return Fact(f"nobody has used the PC for {_minutes(idle)}", "away", idle=idle)
    if kind == "back":
        if idle >= wanted:
            state["away"] = max(float(state.get("away", 0)), idle)
            return None
        if idle < BACK_S and state.get("away"):
            away = state.pop("away")
            return Fact(f"the owner is using the PC again after about {_minutes(away)} away", "back", away=away)
    return None


def message(watch: dict, what: str, pc_name: str, lang: str = notices.ENGLISH) -> str:
    """Lo que sale al chat: una frase para el dueño y, entre corchetes, lo que es para Muse.

    No lo escribió el dueño, y se le dice. Lleva la nota que el propio Muse dejó al pedir el aviso.
    """
    return notices.for_watch(lang, pc_name, notices.sentence(what, lang), watch["id"],
                             str(watch.get("note") or ""), bool(watch.get("repeat")))


class Watcher:
    """Mira los encargos y guarda los avisos hasta que salen. Lo usa el motor."""

    def __init__(self, directory: Path, probes: Probes | None = None, pc_name: str = "PC",
                 language: Callable[[], str] = lambda: notices.ENGLISH) -> None:
        self.directory = directory
        self.probes = probes or Probes()
        self.pc_name = pc_name
        self.language = language

    def tick(self) -> list[dict]:
        """Una pasada. Devuelve los encargos con un aviso por salir, el más antiguo primero."""
        waiting: list[dict] = []
        now = self.probes.now()
        watching = load(self.directory)
        self.probes.keep_windows({watch["id"] for watch in watching
                                  if watch.get("kind") == "window" and not watch.get("notice")})
        for watch in watching:
            before = json.dumps(watch, sort_keys=True)
            notice = watch.get("notice")
            if notice and now - notice.get("at", now) > KEEP_UNSENT_S:
                if not watch.get("repeat"):
                    cancel(self.directory, watch["id"])
                    continue
                notice = None
                watch.pop("notice", None)
            if not notice and now - watch.get("fired", 0) >= MIN_REPEAT_S:
                try:
                    what = happened(watch, self.probes)
                except (OSError, ValueError, KeyError, TypeError):
                    what = None
                if what:
                    watch["fired"] = now
                    lang = self.language()
                    watch["notice"] = {"at": now, "what": str(what), "said": notices.said(what, lang),
                                       "text": message(watch, what, self.pc_name, lang)}
            if json.dumps(watch, sort_keys=True) != before:
                with contextlib.suppress(OSError):
                    _write(self.directory, watch)
            if watch.get("notice"):
                waiting.append(watch)
        return sorted(waiting, key=lambda watch: watch["notice"]["at"])

    def rest(self) -> None:
        """No se puede avisar ahora (la pausa, o el dueño lo apagó): tampoco se mira nada."""
        self.probes.keep_windows(set())

    def ran(self, watch: dict, how: dict) -> None:
        """La rutina del encargo ya se lanzó (o no se pudo): se apunta, para no lanzarla otra vez si el aviso tarda en salir."""
        current = _read(self.directory / f"{watch['id']}.json")
        if current is not None and current.get("notice"):
            current["notice"]["routine"] = how
            with contextlib.suppress(OSError):
                _write(self.directory, current)

    def sent(self, watch: dict) -> None:
        """El aviso salió: un encargo de una vez se acaba; uno que se repite, sigue."""
        if not watch.get("repeat"):
            cancel(self.directory, watch["id"])
            return
        current = _read(self.directory / f"{watch['id']}.json")
        if current is not None:
            current.pop("notice", None)
            with contextlib.suppress(OSError):
                _write(self.directory, current)

    def listing(self) -> list[dict]:
        return [public(watch) for watch in load(self.directory)]


# ---------------------------------------------------------------- la herramienta que llama Muse

def _describe(watch: dict) -> str:
    kind, target, amount = watch["kind"], watch.get("target", ""), watch.get("amount")
    what = {
        "in": lambda: "at " + time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(watch["due"])),
        "at": lambda: "at " + time.strftime("%Y-%m-%d %H:%M", time.localtime(watch["due"])),
        "session": lambda: f"when session {target!r} finishes",
        "process": lambda: f"when {target!r} closes",
        "window": lambda: f"when what the window {target!r} says changes and then stays still",
        "file": lambda: f"when {target} changes",
        "battery": lambda: f"when the battery is at {amount}% or less",
        "disk": lambda: f"when drive {target}: has less than {amount} GB free",
        "back": lambda: f"when the owner is back after {amount} minutes away",
        "away": lambda: f"when nobody has used the PC for {amount} minutes",
    }[kind]()
    runs = f", and then this PC runs the routine «{watch['routine']}» by itself" if watch.get("routine") else ""
    return f"{watch['id']}  {what}{', every time' if watch.get('repeat') else ''}{runs}  - {watch.get('note', '')}"


def _number(text: str, name: str, low: float, high: float) -> float:
    try:
        value = float(text)
    except ValueError:
        raise Problem(f"{name} must be a number") from None
    if not low <= value <= high:
        raise Problem(f"{name} must be between {low:g} and {high:g}")
    return int(value) if value == int(value) else value


def build(kind: str, values: list[str], repeat: bool, probes: Probes) -> dict:
    """Un encargo a partir de lo que escribió Muse, o ``Problem`` si no se entiende."""
    if repeat and kind in ONCE_ONLY:
        raise Problem(f"-Repeat does not apply to `{kind}`")
    needed = {"disk": 2, "back": 0}.get(kind, 1)
    if kind == "back" and len(values) == 2:
        needed = 1
    if len(values) != needed + 1:
        raise Problem(f"`{kind}` takes {'its value' + ('s' if needed > 1 else '') + ' and ' if needed else ''}"
                      "one note, in quotes; see `muse-watch help`")
    note = " ".join(values[-1].split())
    if not note:
        raise Problem("write a note: what you will want to do when it happens")
    if len(note) > MAX_NOTE_CHARS:
        raise Problem(f"the note is over {MAX_NOTE_CHARS} characters")
    now = probes.now()
    watch: dict = {"kind": kind, "note": note, "repeat": repeat, "created": now, "state": {}}
    first = values[0] if needed else ""
    if kind == "in":
        match = _DURATION.match(first.strip())
        if not match:
            raise Problem("the time must look like 30sec, 20min, 2h or 1day (PowerShell turns 30s and 1d "
                          "into plain numbers)")
        seconds = int(match.group(1)) * {"s": 1, "m": 60, "h": 3600, "d": 86400}[match.group(2)[0].lower()]
        if not 5 <= seconds <= MAX_TIMER_S:
            raise Problem("the time must be between 5 seconds and a year")
        watch.update(target=first.strip(), due=now + seconds)
    elif kind == "at":
        clock = _CLOCK.match(first.strip())
        if clock:
            hour, minute = int(clock.group(1)), int(clock.group(2))
            if hour > 23 or minute > 59:
                raise Problem("that is not a time of day")
            watch.update(target=f"{hour:02d}:{minute:02d}", due=_next_clock(hour, minute, now))
        else:
            if repeat:
                raise Problem("-Repeat needs a time of day, HH:mm")
            try:
                due = time.mktime(time.strptime(first.strip().replace("T", " "), "%Y-%m-%d %H:%M"))
            except (ValueError, OverflowError):
                raise Problem("the time must be HH:mm or 'yyyy-MM-dd HH:mm'") from None
            if not now < due <= now + MAX_TIMER_S:
                raise Problem("that time is in the past or more than a year away")
            watch.update(target=first.strip(), due=due)
    elif kind == "session":
        if probes.session(first)[0] == "gone":
            raise Problem(f"there is no session called {first!r}; see `muse-session list`")
        watch["target"] = first
    elif kind == "process":
        if not probes.running(first):
            raise Problem(f"no program called {first!r} is running now")
        watch["target"] = first
    elif kind == "window":
        title = " ".join(first.split())
        if not title:
            raise Problem("say part of the window's title")
        if not probes.titled(title):
            raise Problem(f"no open window has {title!r} in its title")
        watch["target"] = title
    elif kind == "file":
        path = os.path.abspath(os.path.expandvars(os.path.expanduser(first)))
        if not os.path.isdir(os.path.dirname(path)):
            raise Problem(f"the folder of {path} does not exist")
        watch["target"] = path
        watch["state"]["base"] = probes.signature(path)
    elif kind == "battery":
        if probes.battery() is None:
            raise Problem("this PC has no battery")
        watch["amount"] = _number(first, "the percentage", 1, 99)
    elif kind == "disk":
        drive = first.strip().rstrip(":\\/").upper()
        if len(drive) != 1 or probes.free_gb(drive) is None:
            raise Problem(f"there is no drive {first!r}")
        watch.update(target=drive, amount=_number(values[1], "the GB", 0.1, 100000))
    elif kind == "back":
        watch["amount"] = _number(first, "the minutes", 1, 1440) if needed else 5
    elif kind == "away":
        watch["amount"] = _number(first, "the minutes", 1, 1440)
    return watch


def command(args: list[str], out, directory: Path, probes: Probes, allowed: bool = True,
            may_look: bool = True) -> int:
    repeat = any(arg.lower() == "-repeat" for arg in args)
    everything = any(arg.lower() == "-all" for arg in args)
    args = [arg for arg in args if arg.lower() not in ("-repeat", "-all")]
    routine = ""
    for at, arg in enumerate(args):
        if arg.lower() == "-routine":
            routine = " ".join(args[at + 1].split()) if at + 1 < len(args) else ""
            if not routine or len(routine) > MAX_ROUTINE_CHARS or not routine.isprintable():
                raise Problem("-Routine takes the name of one of the owner's step routines, in quotes "
                              "(routine.list shows them)")
            args = args[:at] + args[at + 2:]
            break
    verb = args[0].lower() if args else "help"
    if verb in ("help", "-h", "--help", "/?"):
        out.write(USAGE)
        return 0
    watches = load(directory)
    if verb == "list":
        out.write("\n".join(_describe(watch) for watch in watches) + "\n" if watches else "Nothing is being watched.\n")
        return 0
    if verb == "cancel":
        chosen = [watch["id"] for watch in watches] if everything else args[1:]
        if not chosen and not everything:
            raise Problem("say which one (`muse-watch list` shows them), or -All")
        for watch_id in chosen:
            if not cancel(directory, watch_id):
                raise Problem(f"there is no {watch_id!r}; see `muse-watch list`")
        out.write(f"Cancelled: {', '.join(chosen) if chosen else 'nothing was being watched'}.\n")
        return 0
    if verb not in ("in", "at", "session", "process", "window", "file", "battery", "disk", "back", "away"):
        raise Problem(f"unknown: {verb!r}; see `muse-watch help`")
    if not allowed:
        raise Problem("the owner has turned off messages from this PC to you (Permissions in the app); "
                      "tell them instead of trying again")
    if len(watches) >= MAX_WATCHES:
        raise Problem(f"there are already {MAX_WATCHES}; cancel one first (`muse-watch list`)")
    if verb == "window":
        if not may_look:
            raise Problem("watching a window needs `See the screen` set to without asking (Permissions in the "
                          "app), and only the owner changes it; use `muse-watch in 2min` and look then")
        if sum(watch.get("kind") == "window" for watch in watches) >= MAX_WINDOWS:
            raise Problem(f"there are already {MAX_WINDOWS} windows being watched; cancel one first")
    watch = build(verb, args[1:], repeat, probes)
    if routine:
        watch["routine"] = routine
    taken = {item["id"] for item in watches}
    watch["id"] = next(f"w{number}" for number in range(1, 10000) if f"w{number}" not in taken)
    _write(directory, watch, new=True)
    out.write(f"Watching: {_describe(watch)}\nYou will get a chat message from this PC when it happens.\n"
              + ("The routine runs only if the owner has marked it to run by itself (routine.list: `alone` true); "
                 "if not, the message says so and nothing runs.\n" if routine else "")
              + ("Leave that window in view: a browser that is minimized or completely covered stops updating, and "
                 "the message waits until it can be seen again.\n" if verb == "window" else ""))
    return 0


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError, ValueError):
            stream.reconfigure(encoding="utf-8", errors="replace", newline="\n")
    packed = os.environ.get("MUSEWIN_WATCH_ARGS")
    if packed is not None and not argv:
        try:
            argv = [str(item) for item in json.loads(packed)]
        except (ValueError, TypeError):
            argv = []
    directory = os.environ.get("MUSEWIN_WATCHES_DIR")
    if not directory:
        print("muse-watch: only works inside a command run by the Muse app", file=sys.stderr)
        return 1
    sessions_root = os.environ.get("MUSEWIN_SESSIONS_DIR")
    probes = Probes(Path(sessions_root) if sessions_root else None)
    try:
        return command(argv, sys.stdout, Path(directory), probes, os.environ.get("MUSEWIN_WATCH") != "off",
                       os.environ.get("MUSEWIN_WATCH_SCREEN") == "on")
    except Problem as problem:
        print(f"muse-watch: {problem}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
