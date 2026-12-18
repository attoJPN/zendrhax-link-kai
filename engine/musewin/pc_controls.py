"""Los mandos del PC que Muse puede tocar sin pasar por un comando libre: volumen, brillo, bloquear y apagar.

Cada cosa hace una sola cosa y dice qué hizo. El volumen, el brillo y bloquear van con el permiso ``pc.controls``.
Suspender, apagar y reiniciar van con ``pc.power``, que se pregunta siempre: cierran lo que el dueño tenga abierto.

- **Volumen:** el del altavoz que Windows usa por defecto (Core Audio).
- **Brillo:** el de los monitores que lo admiten por el cable (DDC/CI); si ninguno, el de la pantalla de un portátil.
- **Apagar y reiniciar** usan el apagado de Windows con cuenta atrás: sale su aviso y ``cancel`` lo anula.
"""

from __future__ import annotations

import ctypes
import logging
import subprocess
import threading
import uuid
from ctypes import wintypes

log = logging.getLogger(__name__)

KIND, POWER_KIND = "pc.controls", "pc.power"
VOLUME, BRIGHTNESS, LOCK, POWER = "pc.volume", "pc.brightness", "pc.lock", "pc.power"
COMMANDS = (VOLUME, BRIGHTNESS, LOCK, POWER)
MAX_MINUTES = 24 * 60
SLEEP_AFTER_S = 5.0         # da tiempo a que la respuesta llegue a Muse antes de suspender
_REASON = {"type": "string", "description": "Why, one short line the owner will read."}

SPECS = {
    VOLUME: {
        "description": ("See or change the PC's speaker volume. With no parameters it only tells the current level. "
                        "level is 0 to 100; mute turns the sound off or on without changing the level."),
        "required": {},
        "optional": {"level": {"type": "integer", "description": "0 to 100."},
                     "mute": {"type": "boolean", "description": "true silences, false brings the sound back."},
                     "reason": _REASON},
    },
    BRIGHTNESS: {
        "description": ("See or change the screen brightness, 0 to 100. With no level it only tells the current one. "
                        "It works on laptop screens and on monitors that accept it over the cable; others say so."),
        "required": {},
        "optional": {"level": {"type": "integer", "description": "0 to 100."},
                     "screen": {"type": "integer", "description": "Only that screen, counting from 1 as the result lists them. Default: all."},
                     "reason": _REASON},
    },
    LOCK: {
        "description": ("Lock the Windows session, as Win+L does. Nothing is closed; the owner unlocks with their "
                        "password or PIN. After it, screen commands wait until they unlock."),
        "required": {},
        "optional": {"reason": _REASON},
    },
    POWER: {
        "description": ("Suspend, shut down or restart the PC, now or in some minutes, or cancel a shutdown that is "
                        "counting down. The owner is always asked. Shutting down closes what they have open and "
                        "disconnects you: say so, and only do it when they asked for it."),
        "required": {"action": {"type": "string", "description": "sleep, shutdown, restart or cancel."}},
        "optional": {"minutes": {"type": "integer", "description": (
                         f"For shutdown and restart: how long to wait, 0 to {MAX_MINUTES}. Default 1, so the owner can cancel.")},
                     "reason": _REASON},
    },
}
ACTIONS = ("sleep", "shutdown", "restart", "cancel")


class Problem(Exception):
    """Algo que decirle a Muse en vez de hacerlo."""


def _whole(params: dict, name: str, low: int, high: int) -> int | None:
    value = params.get(name)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise Problem(f"{name} must be a whole number from {low} to {high}")
    return value


def objection(command: str, params: dict) -> str | None:
    """Lo que está mal en la petición, antes de preguntar al dueño."""
    try:
        if command in (VOLUME, BRIGHTNESS):
            _whole(params, "level", 0, 100)
            if command == BRIGHTNESS:
                _whole(params, "screen", 1, 16)
            if command == VOLUME and params.get("mute") is not None and not isinstance(params["mute"], bool):
                return "mute must be true or false"
        if command == POWER:
            if params.get("action") not in ACTIONS:
                return "action must be one of: " + ", ".join(ACTIONS)
            minutes = _whole(params, "minutes", 0, MAX_MINUTES)
            if minutes and params["action"] in ("sleep", "cancel"):
                return "minutes only applies to shutdown and restart"
    except Problem as exc:
        return str(exc)
    return None


def changes(command: str, params: dict) -> bool:
    """Si la petición cambia algo, o solo mira cómo está."""
    return command in (LOCK, POWER) or params.get("level") is not None or params.get("mute") is not None


# --- Volumen (Core Audio, a mano: sin paquetes de más) ---

class _Guid(ctypes.Structure):
    _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

    @classmethod
    def of(cls, text: str) -> "_Guid":
        raw = uuid.UUID(text).bytes_le
        return cls.from_buffer_copy(raw)


def _call(pointer, index: int, restype, *signature):
    """Un método de una interfaz COM, por su sitio en la tabla."""
    table = ctypes.cast(pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *signature)(table[index])


def _release(pointer) -> None:
    if pointer:
        _call(pointer, 2, ctypes.c_ulong)(pointer)


class Speaker:
    """El altavoz por defecto. Se abre para una consulta y se suelta."""

    def __enter__(self) -> "Speaker":
        ole32 = ctypes.WinDLL("ole32")
        ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
        self._ole32, self._started = ole32, ole32.CoInitializeEx(None, 0x2) in (0, 1)
        self._devices = self._device = self._volume = ctypes.c_void_p()
        devices = ctypes.c_void_p()
        ole32.CoCreateInstance.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p]
        ole32.CoCreateInstance.restype = ctypes.c_long
        result = ole32.CoCreateInstance(ctypes.byref(_Guid.of("BCDE0395-E52F-467C-8E3D-C4579291692E")), None, 0x17,
                                        ctypes.byref(_Guid.of("A95664D2-9614-4F35-A746-DE8DB63617E6")), ctypes.byref(devices))
        if result < 0 or not devices:
            self.__exit__()
            raise Problem("this PC's sound could not be reached")
        self._devices = devices
        device = ctypes.c_void_p()
        result = _call(devices, 4, ctypes.c_long, ctypes.c_int, ctypes.c_int, ctypes.c_void_p)(
            devices, 0, 1, ctypes.byref(device))          # eRender, eMultimedia
        if result < 0 or not device:
            self.__exit__()
            raise Problem("this PC has no speaker or headphones in use")
        self._device = device
        volume = ctypes.c_void_p()
        result = _call(device, 3, ctypes.c_long, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p)(
            device, ctypes.byref(_Guid.of("5CDF2C82-841E-4546-9722-0CF74078229A")), 0x17, None, ctypes.byref(volume))
        if result < 0 or not volume:
            self.__exit__()
            raise Problem("this PC's volume could not be reached")
        self._volume = volume
        return self

    def __exit__(self, *_) -> None:
        for pointer in (self._volume, self._device, self._devices):
            _release(pointer)
        self._volume = self._device = self._devices = ctypes.c_void_p()
        if self._started:
            self._ole32.CoUninitialize()
            self._started = False

    def level(self) -> int:
        value = ctypes.c_float()
        if _call(self._volume, 9, ctypes.c_long, ctypes.POINTER(ctypes.c_float))(self._volume, ctypes.byref(value)) < 0:
            raise Problem("the volume could not be read")
        return round(value.value * 100)

    def muted(self) -> bool:
        value = wintypes.BOOL()
        if _call(self._volume, 15, ctypes.c_long, ctypes.POINTER(wintypes.BOOL))(self._volume, ctypes.byref(value)) < 0:
            raise Problem("the volume could not be read")
        return bool(value.value)

    def set_level(self, level: int) -> None:
        if _call(self._volume, 7, ctypes.c_long, ctypes.c_float, ctypes.c_void_p)(self._volume, level / 100, None) < 0:
            raise Problem("the volume could not be changed")

    def set_muted(self, muted: bool) -> None:
        if _call(self._volume, 14, ctypes.c_long, wintypes.BOOL, ctypes.c_void_p)(self._volume, bool(muted), None) < 0:
            raise Problem("the sound could not be silenced")


def volume(params: dict, speaker=Speaker) -> dict:
    level, mute = _whole(params, "level", 0, 100), params.get("mute")
    with speaker() as sound:
        before = {"level": sound.level(), "muted": sound.muted()}
        if level is not None:
            sound.set_level(level)
        if isinstance(mute, bool):
            sound.set_muted(mute)
        now = {"level": sound.level(), "muted": sound.muted()}
    changed = level is not None or isinstance(mute, bool)
    return {**now, **({"before": before} if changed else {}),
            "summary": f"Volume {now['level']}%" + (", muted" if now["muted"] else "") + ("." if changed else " (not changed).")}


# --- Brillo ---

class _PhysicalMonitor(ctypes.Structure):
    _fields_ = [("handle", wintypes.HANDLE), ("description", wintypes.WCHAR * 128)]


def _monitors() -> list:
    """Los monitores físicos, para hablarles por el cable. Hay que soltarlos con ``_free``."""
    user32, dxva2 = ctypes.WinDLL("user32"), ctypes.WinDLL("dxva2")
    found: list = []
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HANDLE, ctypes.c_void_p, wintypes.LPARAM)

    def each(monitor, _dc, _rect, _extra):
        count = wintypes.DWORD()
        if dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR(wintypes.HANDLE(monitor), ctypes.byref(count)) and count.value:
            block = (_PhysicalMonitor * count.value)()
            if dxva2.GetPhysicalMonitorsFromHMONITOR(wintypes.HANDLE(monitor), count.value, block):
                found.extend(block)
        return True

    user32.EnumDisplayMonitors.argtypes = [wintypes.HANDLE, ctypes.c_void_p, proc, wintypes.LPARAM]
    user32.EnumDisplayMonitors(None, None, proc(each), 0)
    return found


def _free(monitors: list) -> None:
    dxva2 = ctypes.WinDLL("dxva2")
    for monitor in monitors:
        dxva2.DestroyPhysicalMonitor(wintypes.HANDLE(monitor.handle))


def _by_cable(level: int | None, only: int | None = None) -> list[int] | None:
    """El brillo de cada monitor que lo admite, tras cambiarlo si se pide (en todos, o solo en el número ``only``);
    None si ninguno lo admite."""
    dxva2 = ctypes.WinDLL("dxva2")
    monitors = _monitors()
    try:
        levels = []
        for monitor in monitors:
            low, now, high = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
            handle = wintypes.HANDLE(monitor.handle)
            if not dxva2.GetMonitorBrightness(handle, ctypes.byref(low), ctypes.byref(now), ctypes.byref(high)):
                continue
            span = max(1, high.value - low.value)
            if level is not None and only in (None, len(levels) + 1):
                if not dxva2.SetMonitorBrightness(handle, low.value + round(span * level / 100)):
                    continue
                levels.append(level)
            else:
                levels.append(round((now.value - low.value) * 100 / span))
        return levels or None
    finally:
        _free(monitors)


def _powershell(script: str, timeout: float = 15.0) -> tuple[int, str]:
    done = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True,
                          text=True, timeout=timeout, creationflags=0x08000000)       # CREATE_NO_WINDOW
    return done.returncode, (done.stdout or "").strip()


def _laptop(level: int | None, only: int | None = None) -> list[int] | None:
    """El brillo de la pantalla de un portátil (WMI)."""
    try:
        if level is not None and only in (None, 1):
            code, _ = _powershell(
                "$m = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods -ErrorAction Stop; "
                f"$m | Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=1;Brightness={int(level)}}} | Out-Null")
            if code != 0:
                return None
        code, out = _powershell("(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness -ErrorAction Stop)"
                                ".CurrentBrightness")
        levels = [int(line) for line in out.split() if line.isdigit()]
        return levels or None if code == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def brightness(params: dict, by_cable=_by_cable, laptop=_laptop) -> dict:
    level, only = _whole(params, "level", 0, 100), _whole(params, "screen", 1, 16)
    try:
        levels = by_cable(level, only)
    except (OSError, AttributeError):
        levels = None
    levels = levels or laptop(level, only)
    if not levels:
        raise Problem("no screen on this PC lets its brightness be read or changed from Windows; "
                      "the owner has to use the monitor's own buttons")
    if only is not None and only > len(levels):
        raise Problem(f"there is no screen {only}: {len(levels)} let their brightness be changed")
    return {"levels": levels, "screens": len(levels),
            "summary": "Brightness " + ", ".join(f"{one}%" for one in levels) + ("." if level is not None else " (not changed).")}


# --- Bloquear y apagar ---

def lock() -> dict:
    if not ctypes.WinDLL("user32").LockWorkStation():
        raise Problem("Windows did not lock the session")
    return {"summary": "The session is locked. Screen commands wait until the owner unlocks it."}


def _shutdown(*arguments: str) -> tuple[int, str]:
    done = subprocess.run(["shutdown.exe", *arguments], capture_output=True, text=True, timeout=15,
                          creationflags=0x08000000)
    return done.returncode, ((done.stderr or "") + (done.stdout or "")).strip()


def _sleep_soon(after: float = SLEEP_AFTER_S) -> None:
    def go() -> None:
        try:
            ctypes.WinDLL("powrprof").SetSuspendState(False, False, False)
        except (OSError, AttributeError):
            log.exception("pc.power: could not suspend")

    timer = threading.Timer(after, go)
    timer.daemon = True
    timer.start()


def power(params: dict, shutdown=_shutdown, sleep_soon=_sleep_soon) -> dict:
    action = params.get("action")
    if action not in ACTIONS:
        raise Problem("action must be one of: " + ", ".join(ACTIONS))
    minutes = _whole(params, "minutes", 0, MAX_MINUTES)
    if action == "sleep":
        sleep_soon()
        return {"summary": "The PC goes to sleep in a few seconds. You will be disconnected until the owner wakes it."}
    if action == "cancel":
        code, said = shutdown("/a")
        if code != 0:
            raise Problem("there was no shutdown counting down to cancel")
        return {"summary": "The shutdown that was counting down is cancelled."}
    minutes = 1 if minutes is None else minutes
    code, said = shutdown("/r" if action == "restart" else "/s", "/t", str(minutes * 60))
    if code != 0:
        raise Problem("Windows refused: " + (said[:200] or f"code {code}")
                      + ". If a shutdown is already counting down, cancel it first")
    what = "restarts" if action == "restart" else "shuts down"
    return {"minutes": minutes, "summary": (
        f"The PC {what} in {minutes} minute(s). Windows shows the owner a warning; action 'cancel' stops it. "
        "You will be disconnected when it happens.")}


def run(command: str, params: dict) -> tuple[bool, object]:
    """``(ok, payload o mensaje de error)``. Nunca lanza."""
    try:
        if command == VOLUME:
            return True, volume(params)
        if command == BRIGHTNESS:
            return True, brightness(params)
        if command == LOCK:
            return True, lock()
        if command == POWER:
            return True, power(params)
        return False, "unknown command"
    except Problem as exc:
        return False, str(exc)
    except Exception as exc:        # una API de Windows que falla no tumba el servicio
        log.exception("%s failed", command)
        return False, f"{type(exc).__name__}: {exc}"
