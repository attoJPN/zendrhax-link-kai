"""Las ventanas del dueño: verlas en una lista y colocarlas, minimizarlas o cerrarlas por su nombre.

Sin esto Muse ordena el escritorio a base de clics y arrastres. Aquí pide una cosa y Windows la hace.

- ``screen.windows`` lista lo que hay abierto. Es mirar la pantalla: va con ese permiso.
- ``screen.arrange`` hace una cosa con una ventana. Es actuar: va con el permiso del ratón y el teclado.
- Las barreras son las de siempre (``desktop_input``): ni la ventana de esta app, ni lo que el dueño excluyó, ni
  los gestores de contraseñas, ni un aviso de seguridad de Windows, ni lo que corre como administrador.
- Cerrar es pedirlo como lo haría la X: si hay algo sin guardar, el programa pregunta al dueño.
"""

from __future__ import annotations

import ctypes
import logging
from ctypes import wintypes

from musewin import desktop_input, screen
from musewin.desktop_input import Desktop, InputError

log = logging.getLogger(__name__)

LIST, ARRANGE = "screen.windows", "screen.arrange"
ACTIONS = ("front", "minimize", "maximize", "restore", "close", "left", "right", "top", "bottom", "screen")
MAX_LISTED = 40
_REASON = {"type": "string", "description": "Why, one short line the owner will read."}

SPECS = {
    LIST: {
        "description": ("List the windows the owner has open, front to back: title, program, whether each is "
                        "minimized or maximized, and which screen it is on. Use it before screen.arrange, or to "
                        "know what is open without taking a picture."),
        "required": {},
        "optional": {"reason": _REASON},
    },
    ARRANGE: {
        "description": ("Do one thing with one window, by its title: bring it to the front, minimize, maximize, "
                        "restore, close it, put it on the left, right, top or bottom half of its screen, or move it "
                        "to another screen. Closing asks the program as the X button does: if something is unsaved, "
                        "the program asks the owner. Faster and safer than dragging with screen.input."),
        "required": {
            "window": {"type": "string", "description": "The window's title, or enough of it to be the only match."},
            "do": {"type": "string", "description": "One of: " + ", ".join(ACTIONS) + "."},
        },
        "optional": {
            "screen": {"type": "integer", "description": "With do=screen: which screen, counting from 1 (the main one)."},
            "reason": _REASON,
        },
    },
}


def objection(command: str, params: dict) -> str | None:
    if command != ARRANGE:
        return None
    window, do = params.get("window"), params.get("do")
    if not isinstance(window, str) or not window.strip():
        return "window must be the title of a window (screen.windows lists them)"
    if do not in ACTIONS:
        return "do must be one of: " + ", ".join(ACTIONS)
    number = params.get("screen")
    if do == "screen" and (isinstance(number, bool) or not isinstance(number, int) or number < 1):
        return "with do=screen, screen must be a number from 1"
    return None


def _work_areas(user32) -> list[tuple[int, int, int, int]]:
    """El sitio útil de cada pantalla (sin la barra de tareas), la principal primero: como las numera ``screen``."""
    found: list[tuple[bool, tuple[int, int, int, int]]] = []

    def visit(monitor, _dc, _rect, _data) -> int:
        info = screen._MonitorInfo()
        info.cbSize = ctypes.sizeof(info)
        if user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            work = info.rcWork
            found.append((bool(info.dwFlags & 1), (work.left, work.top, work.right, work.bottom)))
        return 1

    user32.EnumDisplayMonitors(None, None, screen._MonitorProc(visit), None)
    found.sort(key=lambda one: (not one[0], one[1][0], one[1][1]))
    return [area for _, area in found]


def _screen_of(rect: tuple[int, int, int, int], areas: list[tuple[int, int, int, int]]) -> int:
    """En qué pantalla está casi toda la ventana, contando desde 1."""
    def shared(area) -> int:
        return (max(0, min(rect[2], area[2]) - max(rect[0], area[0]))
                * max(0, min(rect[3], area[3]) - max(rect[1], area[1])))
    best = max(range(len(areas)), key=lambda index: shared(areas[index]), default=0)
    return best + 1


def place(do: str, area: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    """Dónde queda una ventana (x, y, ancho, alto) al ponerla en esa mitad de esa pantalla."""
    left, top, right, bottom = area
    width, height = right - left, bottom - top
    return {
        "left": (left, top, width // 2, height),
        "right": (left + width // 2, top, width - width // 2, height),
        "top": (left, top, width, height // 2),
        "bottom": (left, top + height // 2, width, height - height // 2),
    }[do]


def _typed(user32) -> None:
    """Los tipos de lo que se llama aquí: sin ellos, un identificador de ventana de 64 bits se recorta."""
    try:
        user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, wintypes.UINT]
    except (AttributeError, TypeError):     # un escritorio de mentira, en las pruebas
        pass


def listed(desktop: Desktop | None = None) -> dict:
    desktop = desktop or Desktop()
    user32 = desktop._user32
    areas = _work_areas(user32)
    windows, hidden = [], 0
    for handle in desktop.open_windows():
        info = desktop.info(handle)
        if desktop_input.own(info):
            continue
        if desktop_input.blocked(info):
            hidden += 1
            continue
        state = ("minimized" if user32.IsIconic(handle) else "maximized" if user32.IsZoomed(handle) else "normal")
        entry = {"title": info.title[:200], "program": info.process, "state": state}
        if state != "minimized" and len(areas) > 1:
            entry["screen"] = _screen_of(desktop.rect(handle), areas)
        windows.append(entry)
        if len(windows) >= MAX_LISTED:
            break
    payload: dict = {"windows": windows, "screens": len(areas),
                     "summary": f"{len(windows)} windows, front to back."}
    if hidden:
        payload["not_listed"] = (f"{hidden} more are not listed: apps the owner excluded or password managers. "
                                 "Do not look for them another way.")
    return payload


def arrange(params: dict, desktop: Desktop | None = None) -> dict:
    problem = objection(ARRANGE, params)
    if problem:
        raise InputError(problem)
    desktop = desktop or Desktop()
    user32 = desktop._user32
    do = params["do"]
    handle = desktop.find(params["window"])
    if not handle:
        raise InputError(f"no open window has {params['window']!r} in its title (screen.windows lists them)")
    info = desktop.info(handle)
    desktop_input._guard(info, 0)
    _typed(user32)
    if do == "front":
        desktop.activate(handle)
    elif do == "minimize":
        user32.ShowWindow(handle, 6)
    elif do == "maximize":
        user32.ShowWindow(handle, 3)
    elif do == "restore":
        user32.ShowWindow(handle, 9)
    elif do == "close":
        if not user32.PostMessageW(handle, 0x0010, 0, 0):       # WM_CLOSE: como la X
            raise InputError("Windows did not let that window be asked to close")
    else:
        areas = _work_areas(user32)
        if user32.IsIconic(handle) or user32.IsZoomed(handle):
            user32.ShowWindow(handle, 9)
        rect = desktop.rect(handle)
        current = _screen_of(rect, areas)
        if do == "screen":
            wanted = params["screen"]
            if wanted > len(areas):
                raise InputError(f"there is no screen {wanted}: this PC has {len(areas)}")
            area = areas[wanted - 1]
            width, height = min(rect[2] - rect[0], area[2] - area[0]), min(rect[3] - rect[1], area[3] - area[1])
            spot = (area[0] + (area[2] - area[0] - width) // 2, area[1] + (area[3] - area[1] - height) // 2, width, height)
        else:
            spot = place(do, areas[current - 1])
        if not user32.SetWindowPos(handle, None, *spot, 0x0004 | 0x0010):     # sin cambiar el orden ni activarla
            raise InputError("Windows did not let that window be moved")
    log.info("screen.arrange: %s done", do)
    said = {"front": "is in front", "minimize": "is minimized", "maximize": "is maximized", "restore": "is restored",
            "close": "was asked to close; if it had something unsaved, the program is asking the owner now",
            "screen": f"is on screen {params.get('screen')}"}.get(do, f"is on the {do} half of its screen")
    return {"done": do, "program": info.process, "summary": f"The window {said}."}


def run(command: str, params: dict, desktop: Desktop | None = None) -> tuple[bool, object]:
    """``(ok, payload o mensaje de error)``. Nunca lanza."""
    try:
        return True, listed(desktop) if command == LIST else arrange(params, desktop)
    except InputError as exc:
        return False, str(exc)
    except Exception as exc:
        log.exception("%s failed", command)
        return False, f"{type(exc).__name__}: {exc}"
