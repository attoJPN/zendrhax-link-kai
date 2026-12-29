"""Si el dueño está delante del PC, para que Muse elija cuándo y cómo avisarle.

``device.presence`` responde en el momento, sin preguntar al dueño y sin
ejecutar nada:

- cuánto hace que nadie toca el teclado ni el ratón,
- si la sesión está bloqueada,
- si hay algo a pantalla completa (un juego, una película, una presentación),
- desde dónde escribió su último mensaje a Muse (``writing_from``).

Con eso Muse no abre ventanas en medio de una partida, no pregunta en el PC a
quien lleva dos horas fuera y no mueve el ratón mientras el dueño lo usa.

Privacidad. Lo normal dice si el dueño está, no con qué. El programa que tiene
delante solo se dice si el dueño enciende un interruptor aparte, que viene
apagado, y aun así es solo el nombre del programa: el título de la ventana (la
página, el documento, con quién habla) no sale nunca de aquí.
"""

from __future__ import annotations

import ctypes
import logging
import os
from ctypes import wintypes

from musegadget.executor import error, ok

from musewin import writing_from

log = logging.getLogger(__name__)

COMMAND = "device.presence"
DETAIL = "presence.app"             # el permiso de decir también qué programa hay delante
AWAY_S = 300                        # sin tocar nada este tiempo, se da al dueño por ausente

SPEC = {
    "description": (
        "Where the owner is writing to you from, and whether they are at this PC right now. The app on this "
        "PC shows your chat as a web page, so a message marked as from the web may have been typed right "
        "here: `writing_from` says so. Call it, without mentioning it, before you assume they are on "
        "another device or ask which computer they mean. It also says how long since the keyboard or mouse was "
        "touched, whether the session is locked, and whether something is full screen (a game, a "
        "film, a presentation). Never asks the owner and changes nothing. Call it before you open "
        "a window, use the mouse or keyboard, or need an answer at the PC: if they are busy or "
        "away, use the chat or wait instead. It does not say what they are doing unless the owner "
        "turned that on, and then only the program's name: do not comment on it unless it matters "
        "for what they asked."
    ),
    "required": {},
    "optional": {},
}

_ADVICE = {
    "here": ("The owner is using the PC right now. A window on the PC or the chat both reach them. "
             "If you are about to use the mouse or keyboard, say so first: they are using them."),
    "busy": ("Something is full screen: the owner is in the middle of something (a game, a film, a "
             "presentation). Do not open windows, do not take the focus and do not use the mouse or "
             "keyboard now. Leave what you have to say in the chat, or wait: `muse-watch` can message "
             "you later."),
    "away": ("Nobody has touched the PC for a while. A window on the PC would wait unanswered: tell "
             "them in the chat, which they may read on their phone. `muse-watch back` (in `system.run`) "
             "messages you when they return."),
    "locked": ("The session is locked: the owner is not at the PC. Nothing on its screen reaches them: "
               "use the chat. `muse-watch back` (in `system.run`) messages you when they return."),
}

# Lo que dice Windows con SHQueryUserNotificationState.
_QUNS_NOT_PRESENT, _QUNS_BUSY, _QUNS_D3D_FULL_SCREEN, _QUNS_PRESENTATION = 1, 2, 3, 4
# Ventanas que ocupan toda la pantalla y no son «algo a pantalla completa»: el escritorio.
_SHELL_CLASSES = ("Progman", "WorkerW", "Shell_TrayWnd", "XamlExplorerHostIslandWindow")


class _LastInput(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD)]


class Reader:
    """Lo que Windows sabe ahora mismo. Cada método responde ``None`` si no se pudo saber."""

    def idle_s(self) -> float | None:
        try:
            last = _LastInput(cbSize=ctypes.sizeof(_LastInput))
            if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(last)):
                return None
            return ((ctypes.windll.kernel32.GetTickCount() - last.dwTime) & 0xFFFFFFFF) / 1000
        except (OSError, AttributeError):
            return None

    def locked(self) -> bool | None:
        """Bloqueada si el escritorio que recibe el teclado no es el del usuario."""
        try:
            user32 = ctypes.windll.user32
            user32.OpenInputDesktop.restype = wintypes.HANDLE
            desktop = user32.OpenInputDesktop(0, False, 0x0001)     # DESKTOP_READOBJECTS
            if not desktop:
                return True         # el de la pantalla de bloqueo no se deja abrir
            try:
                name = ctypes.create_unicode_buffer(64)
                needed = wintypes.DWORD()
                user32.GetUserObjectInformationW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                             wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
                if not user32.GetUserObjectInformationW(desktop, 2, name, ctypes.sizeof(name), ctypes.byref(needed)):
                    return None
                return name.value.lower() != "default"
            finally:
                user32.CloseDesktop.argtypes = [wintypes.HANDLE]
                user32.CloseDesktop(desktop)
        except (OSError, AttributeError):
            return None

    def notification_state(self) -> int | None:
        try:
            state = ctypes.c_int()
            if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) != 0:
                return None
            return state.value
        except (OSError, AttributeError):
            return None

    def foreground(self) -> tuple[str, bool] | None:
        """El programa de la ventana de delante y si ocupa toda la pantalla. Nunca su título."""
        try:
            user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
            user32.GetForegroundWindow.restype = wintypes.HWND
            window = user32.GetForegroundWindow()
            if not window:
                return None
            class_name = ctypes.create_unicode_buffer(128)
            user32.GetClassNameW(wintypes.HWND(window), class_name, 128)
            full = False
            if class_name.value not in _SHELL_CLASSES:
                rect, info = wintypes.RECT(), _MonitorInfo(cbSize=ctypes.sizeof(_MonitorInfo))
                user32.MonitorFromWindow.restype = wintypes.HANDLE
                monitor = user32.MonitorFromWindow(wintypes.HWND(window), 2)       # el más cercano
                user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
                # Una ventana maximizada, con su marco y la barra de tareas oculta, también llena la pantalla: no cuenta.
                framed = (user32.IsZoomed(wintypes.HWND(window))
                          and user32.GetWindowLongW(wintypes.HWND(window), -16) & 0xC00000 == 0xC00000)
                if (monitor and not framed and user32.GetWindowRect(wintypes.HWND(window), ctypes.byref(rect))
                        and user32.GetMonitorInfoW(monitor, ctypes.byref(info))):
                    screen = info.rcMonitor
                    full = (rect.left <= screen.left and rect.top <= screen.top
                            and rect.right >= screen.right and rect.bottom >= screen.bottom)
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(wintypes.HWND(window), ctypes.byref(pid))
            program = ""
            kernel32.OpenProcess.restype = wintypes.HANDLE
            process = kernel32.OpenProcess(0x1000, False, pid.value)       # PROCESS_QUERY_LIMITED_INFORMATION
            if process:
                try:
                    path = ctypes.create_unicode_buffer(1024)
                    size = wintypes.DWORD(1024)
                    kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p,
                                                                    ctypes.POINTER(wintypes.DWORD)]
                    if kernel32.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size)):
                        program = os.path.basename(path.value)
                finally:
                    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
                    kernel32.CloseHandle(process)
            return program, full
        except (OSError, AttributeError):
            return None


def _ago(seconds: float) -> str:
    if seconds < 90:
        return f"{int(seconds)} seconds"
    if seconds < 5400:
        return f"{int(seconds // 60)} minutes"
    return f"{seconds / 3600:.1f} hours"


def answer(reader: Reader, detail: bool, place: str = "") -> dict:
    """El resultado de ``device.presence``. ``detail``: el dueño deja decir qué programa hay delante. ``place``: desde
    dónde escribió (``writing_from``), si se sabe. Nunca lanza."""
    try:
        idle = reader.idle_s()
        locked = reader.locked()
        notifications = reader.notification_state()
        front = reader.foreground()
    except Exception:       # una consulta que falla no debe tumbar el servicio
        log.exception("device.presence failed")
        return error("the PC could not tell whether the owner is here")
    if idle is None and locked is None and notifications is None and front is None:
        return error("the PC could not tell whether the owner is here")
    # «Ocupado» lo dice Windows también por la capa transparente de otro programa, que puede quedarse puesta todo el
    # día: solo vale si lo que hay delante llena la pantalla, o si no se pudo mirar.
    full_screen = (notifications in (_QUNS_D3D_FULL_SCREEN, _QUNS_PRESENTATION)
                   or notifications == _QUNS_BUSY and front is None or bool(front and front[1]))
    if locked or notifications == _QUNS_NOT_PRESENT:
        state = "locked"
    elif full_screen:
        state = "busy"
    elif idle is not None and idle >= AWAY_S:
        state = "away"
    else:
        state = "here"
    payload: dict = {"state": state}
    if idle is not None:
        payload["idle_seconds"] = int(idle)
    payload["locked"] = state == "locked"
    payload["full_screen"] = full_screen and state != "locked"
    summary = {
        "here": "The owner is at the PC",
        "busy": "The owner is busy: something is full screen",
        "away": "The owner seems to be away",
        "locked": "The session is locked",
    }[state]
    if idle is not None:
        summary += f" (keyboard and mouse last touched {_ago(idle)} ago)"
    payload["summary"] = summary + "."
    payload["writing_from"] = place or "unknown"
    payload["writing_from_means"] = writing_from.MEANS.get(
        place, "No message from the owner has been seen since this PC connected: where they write from is not known yet.")
    if detail and state != "locked":
        from musewin import desktop_input
        if front and front[0] and not desktop_input.blocked_name(front[0]):
            payload["program_in_front"] = front[0]
    payload["what_they_are_doing"] = (
        "The owner lets you see the name of the program in front, never its window title. It is here so "
        "you can judge the moment, not to comment on: do not mention it unless it matters for what they asked."
        if detail else
        "Not shared: the owner keeps what they have in front private. Do not try to find out another way "
        "(listing windows or processes) just to know what they are doing.")
    payload["advice"] = _ADVICE[state]
    return ok(payload)
