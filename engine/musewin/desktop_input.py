"""El ratón y el teclado del dueño, movidos por Muse: lo que hay detrás de ``screen.input``.

Muse manda una lista corta de pasos (clic, escribir, pulsar teclas...) y aquí
se hacen con ``SendInput``, como si los hiciera el dueño. Usa la API de
Windows con ``ctypes``: no añade dependencias.

- Muse señala con el número de un elemento de su última lectura
  (``screen.read``, ver ``screen_text``) o con píxeles de **lo último que
  vio**: una foto de ``screen.capture`` o esa lectura. Sin nada reciente no
  hay clics. Si lo que vio era una ventana, se trae al frente y se comprueba
  que nada la tapa en ese punto.
- Antes de pulsar un elemento numerado se mira si sigue ahí: una página puede
  haberse movido desde que Muse la leyó. Si no es el mismo, no se pulsa.
- Hay ventanas que Muse no puede tocar: las de esta app (ahí es donde el dueño
  le da o le quita permiso), los avisos de seguridad de Windows y los programas
  que corren como administrador (Windows tampoco lo permitiría).
- El dueño manda: si mueve el ratón o mantiene pulsada Esc, se deja de hacer
  lo que quedaba.
"""

from __future__ import annotations

import ctypes
import hashlib
import logging
import os
import threading
import time
from ctypes import wintypes
from dataclasses import dataclass, replace
from typing import Callable, NamedTuple

from musewin import clipboard, folder_lock, other_ai, press_brake, screen, vaults

log = logging.getLogger(__name__)

MAX_STEPS = 20
MAX_TEXT_CHARS = 2000
MAX_WAIT_S = 5.0
LONG_WAIT_S = 1.5           # una pausa así, al final, puede acabar antes si la ventana ya se quedó quieta
MAX_SCROLL = 30
MAX_VIEW_AGE_S = 300        # una foto más vieja ya no dice dónde están las cosas
SAME_PLACE_PX = 3           # lo que puede variar un elemento y seguir estando «en el mismo sitio»
TAKEOVER_PX = 12            # lo que tiene que moverse el ratón para entender que lo cogió el dueño
# La propia app, por su nombre de hoy y por el anterior al cambio de nombre. La app
# dice además su número de proceso al arrancar el motor: vale aunque el ejecutable
# se llame de otra forma.
OWN_APPS = ("zendrhaxlink.exe", "musewindows.exe")
APP_PID_VAR = "MUSEWIN_APP_PID"
SECURITY_PROMPTS = ("consent.exe", "credentialuibroker.exe", "logonui.exe")

POINTER_STEPS = ("click", "double_click", "right_click", "move", "drag", "scroll")
PRESS_STEPS = ("click", "double_click", "right_click", "drag")      # los que hacen algo donde apuntan
KEY_STEPS = ("type", "key")                 # van a la ventana de delante: solo si es la del permiso
DIRECT = ("invoke", "toggle", "select", "expand", "collapse")
WAIT_FOR = "wait_for"       # espera a que algo aparezca o se vaya de la ventana: lo mira el PC, no Muse
NAMED_STEPS = ("click", "double_click", "right_click", "move", "scroll")     # los que pueden señalar por el nombre
ALL_STEPS = (*DIRECT, *POINTER_STEPS, "type", "key", "wait", WAIT_FOR)
MAX_NAME_CHARS = 120
MAX_WAIT_FOR_S = 30.0       # lo más que espera un paso a que algo aparezca o se vaya
MAX_FLOW_WAIT_S = 60.0      # y todos los de una petición juntos
MAX_SEEK_ROUNDS = 15        # veces que un paso desplaza buscando un texto (``until``)
SEEK_ROUNDS = 8             # ...si no se dice
SEEK_SETTLE_S = 0.25        # lo que se deja a la lista para cargar lo que asoma, antes de volver a leerla
MAX_STOPS = 5               # nombres ante los que una petición puede decir que se pare
POLL_S = 0.15               # cada cuánto se mira la ventana mientras se espera: leerla cuesta centésimas
NAME_WAIT_S = 1.0           # lo que un paso por nombre aguarda a que su control esté: el clic anterior puede tardar en notarse
NAME_POLL_S = 0.05
QUICK_PAUSE_S = 0.02        # tras un clic al que sigue otro paso que mira la ventana por sí mismo: no hace falta esperar a ciegas

_KEYS = {
    "enter": 0x0D, "return": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B, "space": 0x20,
    "backspace": 0x08, "delete": 0x2E, "del": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23,
    "pageup": 0x21, "pagedown": 0x22, "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "ctrl": 0x11, "control": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B, "windows": 0x5B,
    "menu": 0x5D, "plus": 0xBB, "minus": 0xBD, "comma": 0xBC, "period": 0xBE,
    **{f"f{n}": 0x6F + n for n in range(1, 13)},
    **{chr(code): code for code in range(ord("0"), ord("9") + 1)},
    **{chr(code).lower(): code for code in range(ord("A"), ord("Z") + 1)},
}
_MODIFIERS = (0x11, 0x12, 0x10, 0x5B)
_EXTENDED = (0x2E, 0x2D, 0x24, 0x23, 0x21, 0x22, 0x26, 0x28, 0x25, 0x27, 0x5B, 0x5D)
_SHOWN = {"ctrl": "Ctrl", "control": "Ctrl", "alt": "Alt", "shift": "Shift", "win": "Win",
          "windows": "Win", "esc": "Esc", "escape": "Esc", "del": "Delete", "return": "Enter"}


class InputError(Exception):
    """No se hizo; el mensaje se le cuenta a Muse."""


class Stale(InputError):
    """Lo último que Muse vio es demasiado viejo para pulsar sobre ello. No se hizo nada."""


class Changed(InputError):
    """En ese punto ya no está lo que Muse eligió. No se pulsó; ``done`` pasos anteriores sí se hicieron."""

    def __init__(self, message: str, done: int = 0) -> None:
        super().__init__(message)
        self.done = done


class Stopped(InputError):
    """El dueño cogió el ratón o el teclado: no se sigue."""


class Mark(NamedTuple):
    """Un elemento de la última lectura: dónde se pulsa, desde la esquina de la ventana, y cómo reconocerlo."""
    x: int
    y: int
    label: str
    kind: str = ""
    name: str = ""
    value: str = ""
    identity: str = ""
    width: int = 0
    height: int = 0
    only: bool = True       # no hay otro de su tipo con ese nombre en la ventana
    marks: str = ""


@dataclass(frozen=True)
class View:
    """Lo último que Muse vio: de dónde salen sus coordenadas."""
    area: dict
    scale: float
    width: int
    height: int
    handle: int             # la ventana fotografiada o leída, o 0 si fue la pantalla
    what: str
    taken: float
    elements: dict[int, Mark] | None = None     # solo si fue una lectura: número -> elemento
    pid: int = 0
    title: str = ""
    image_digest: bytes = b""
    text_digest: bytes = b""        # en una ventana dibujada, la huella del texto que se reconoció en ella


@dataclass(frozen=True)
class Step:
    do: str
    x: int | None = None            # en píxeles de lo último que vio Muse
    y: int | None = None
    to_x: int | None = None
    to_y: int | None = None
    element: int | None = None      # o el número de un elemento de su última lectura
    to_element: int | None = None
    text: str = ""
    keys: tuple[str, ...] = ()      # nombres de teclas, los modificadores primero
    amount: int = 0                 # muescas de la rueda; positivo, hacia abajo
    seconds: float = 0.0
    name: str = ""                  # o el nombre de un control, que se busca en la ventana justo antes (``screen_flow``)
    kind: str = ""                  # y, si hace falta, su tipo: Button, Edit...
    gone: bool = False              # ``wait_for``: se espera a que deje de estar
    until: str = ""                 # ``scroll`` por nombre: se desplaza hasta que haya un control con este texto
    times: int = 0                  # ...como mucho estas veces


def shape(raw: object) -> str:
    """La forma de unos pasos para el registro: qué hace cada uno y qué campos trae, sin ningún valor."""
    if not isinstance(raw, list):
        return type(raw).__name__
    return ", ".join(
        f"{str(item.get('do'))[:20] if isinstance(item.get('do'), str) else '?'}"
        f"[{','.join(sorted(str(key)[:12] for key in item if key != 'do')[:8])}]" if isinstance(item, dict)
        else type(item).__name__ for item in raw[:MAX_STEPS + 1])


def flows(steps: list[Step]) -> bool:
    """Si algún paso espera a algo o lo busca por su nombre: entonces los lleva ``screen_flow``."""
    return any(step.do == WAIT_FOR or step.name for step in steps)


def sends(steps: list[Step]) -> bool:
    """Si los pasos acaban enviando algo: Intro, o un clic justo después de escribir."""
    done = [step for step in steps if step.do not in ("wait", WAIT_FOR)]
    if not done:
        return False
    last = done[-1]
    return ((last.do == "key" and last.keys[-1:] in (("enter",), ("return",)) and "shift" not in last.keys)
            or (last.do == "type" and last.text.endswith("\n"))
            or (last.do == "click" and len(done) > 1 and done[-2].do == "type"))


@dataclass(frozen=True)
class WindowInfo:
    handle: int = 0
    pid: int = 0
    title: str = ""
    process: str = ""               # el nombre del programa, en minúsculas
    elevated: bool = False          # corre como administrador (o no se deja mirar)


# Un motor por PC conectado. Consultar las exclusiones actuales incluso en mitad de un lote.
def blocked_apps() -> frozenset[str]:
    return frozenset()


BLOCKED = ("That window is blocked from screen access: an app the owner excluded, a password manager, or a browser "
           "showing its saved passwords. Do not use another tool to access it.")


def vault_page(info: WindowInfo) -> bool:
    """Si un navegador tiene abierto un gestor de contraseñas. El servicio pone el que lee la pestaña."""
    return False


def forget_pages() -> None:
    """Tras usar el ratón o el teclado, lo que se sabía de las pestañas ya no vale. Lo pone el servicio."""


def blocked(info: WindowInfo) -> bool:
    names = blocked_apps()
    if vaults.on():
        process = (info.process or "").lower()
        if vaults.is_app(process) or (process in vaults.BROWSERS and vault_page(info)):
            return True
    if names and (not info.process or info.process.lower() in names):
        return True
    # El Explorador enseñando una carpeta que el dueño le cerró a Muse.
    return (info.process or "").lower() == "explorer.exe" and folder_lock.explorer_title(info.title)


def blocked_name(process: str) -> bool:
    """Lo mismo, con solo el nombre del programa."""
    name = (process or "").lower()
    return name in blocked_apps() or (vaults.on() and vaults.is_app(name))


def guarding() -> bool:
    """Si hay algo que vigilar al mover el ratón o escribir: exclusiones del dueño o el bloqueo de fábrica."""
    return bool(blocked_apps()) or vaults.on() or folder_lock.active()


def whole_screen_blocked(desktop: "Desktop | None" = None) -> bool:
    """Una foto de la pantalla entera enseñaría una ventana bloqueada: con exclusiones, o con un gestor
    de contraseñas abierto."""
    if blocked_apps():
        return True
    if not vaults.on() and not folder_lock.active():
        return False
    desktop = desktop or Desktop()
    try:
        for handle in desktop.open_windows():
            info = desktop.info(handle)
            process = (info.process or "").lower()
            if vaults.on() and (vaults.is_app(process) or (process in vaults.BROWSERS and vault_page(info))):
                return True
            if process == "explorer.exe" and folder_lock.explorer_title(info.title):
                return True     # el Explorador, con una carpeta que el dueño le cerró a Muse
        return False
    except Exception:
        return True     # si no se puede mirar, no se arriesga


def visible_titles() -> list[str]:
    if not guarding():
        return screen.window_titles()
    desktop = Desktop()
    return [i.title for h in desktop.open_windows() if not blocked(i := desktop.info(h))
            and not own(i)][:screen.MAX_LISTED_WINDOWS]


def own(info: WindowInfo) -> bool:
    """La ventana es de la propia app: ahí decide el dueño, y Muse ni la toca ni la lee."""
    if info.process in OWN_APPS:
        return True
    try:
        app = int(os.environ.get(APP_PID_VAR, "") or 0)
    except ValueError:
        app = 0
    return bool(app) and info.pid == app


_view: View | None = None
_refused: tuple[int, Mark, float] | None = None     # el último clic que no se dio porque algo había cambiado
_busy = threading.Lock()


def remember(shot: screen.Capture) -> None:
    """Muse acaba de recibir esta foto: sus próximas coordenadas se refieren a ella."""
    global _view
    _view = View(dict(shot.area), shot.scale, shot.width, shot.height, shot.handle, shot.what, time.monotonic(),
                 image_digest=hashlib.sha256(shot.image).digest())


def remember_reading(reading) -> None:
    """Muse acaba de recibir esta lectura (``screen_text.Reading``): sus números y píxeles se refieren a ella."""
    global _view
    _view = view_of(reading)


def view_of(reading) -> View:
    """Una lectura, como vista con la que señalar. No se recuerda: Muse aún no la ha recibido."""
    area = reading.area
    named: dict[tuple[str, str], int] = {}
    for element in reading.elements:
        named[element.kind, element.name] = named.get((element.kind, element.name), 0) + 1
    elements = {
        element.number: Mark(element.left + element.width // 2 - area["x"], element.top + element.height // 2 - area["y"],
                             element.label, element.kind, element.name, element.value, element.identity,
                             element.width, element.height, named[element.kind, element.name] == 1, element.marks)
        for element in reading.elements
    }
    return View(dict(area), 1.0, area["width"], area["height"], reading.handle,
                f"the window {reading.title!r}", time.monotonic(), elements, reading.pid, reading.title)


def remember_text(digest: bytes) -> None:
    """El texto reconocido en la ventana que Muse acaba de leer: también cuenta como algo que cambió."""
    global _view
    if _view is not None:
        _view = replace(_view, text_digest=digest)


def current_view() -> View | None:
    return _view


def forget() -> None:
    global _view, _refused
    _view = _refused = None


def _whole(value: object, name: str, index: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise InputError(f"step {index}: give `element` (a number from your last screen.read) or {name} as a "
                         "whole number of pixels")
    return value


def _spot(item: dict, index: int, prefix: str = "") -> tuple[int | None, int | None, int | None]:
    """Dónde apunta un paso: el número de un elemento, o x e y."""
    number = item.get(prefix + "element")
    if number is not None:
        if isinstance(number, bool) or not isinstance(number, int) or number < 1:
            raise InputError(f"step {index}: {prefix}element must be a number from your last screen.read")
        return None, None, number
    return _whole(item.get(prefix + "x"), prefix + "x", index), _whole(item.get(prefix + "y"), prefix + "y", index), None


def _name(value: object, index: int) -> str:
    """El texto de un control, como lo pide Muse: una línea corta."""
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"step {index}: name must be the text of a control, as screen.read shows it")
    value = " ".join(value.split())
    if len(value) > MAX_NAME_CHARS or not value.isprintable():
        raise InputError(f"step {index}: name must be one short line, up to {MAX_NAME_CHARS} characters")
    return value


def _kind(item: dict, index: int) -> str:
    kind = item.get("kind")
    if kind is None:
        return ""
    if not isinstance(kind, str) or not kind.isalpha() or len(kind) > 30:
        raise InputError(f"step {index}: kind is a control type as screen.read shows it, such as Button or Edit")
    return kind


def keys_of(combo: object, index: int = 1) -> tuple[str, ...]:
    """``"ctrl+shift+s"`` en nombres de teclas conocidos, los modificadores delante."""
    if not isinstance(combo, str) or not combo.strip():
        raise InputError(f"step {index}: keys must be text such as 'enter' or 'ctrl+s'")
    names = tuple(part.strip().lower() for part in combo.split("+"))
    unknown = [name for name in names if name not in _KEYS]
    if unknown or len(names) > 4:
        raise InputError(f"step {index}: unknown key {unknown[0] if unknown else combo!r}; use names such as "
                         "enter, tab, esc, backspace, delete, up, f5, a, 7, plus, and ctrl, alt, shift, win")
    if any(_KEYS[name] in _MODIFIERS for name in names[1:]) and _KEYS[names[0]] not in _MODIFIERS:
        raise InputError(f"step {index}: put ctrl, alt, shift and win first, as in 'ctrl+s'")
    return names


def shown_keys(names: tuple[str, ...]) -> str:
    """Como se le enseña al dueño: ``Ctrl+S``."""
    return "+".join(_SHOWN.get(name, name.upper() if len(name) <= 3 else name.capitalize()) for name in names)


def parse(raw: object) -> list[Step]:
    """Los pasos que pide Muse, comprobados. ``InputError`` dice qué está mal."""
    if not isinstance(raw, list) or not raw:
        raise InputError("steps is required: a list such as "
                         '[{"do": "click", "x": 420, "y": 300}, {"do": "type", "text": "hello"}]')
    if len(raw) > MAX_STEPS:
        raise InputError(f"at most {MAX_STEPS} steps per call; take a screen.capture and continue from there")
    steps = []
    looked = 0          # el primer paso que mira la ventana de nuevo: desde ahí, los números de antes ya no valen
    waiting = 0.0
    for index, item in enumerate(raw, 1):
        do = item.get("do") if isinstance(item, dict) else None
        if do not in ALL_STEPS:
            raise InputError(f"step {index}: do must be one of {', '.join(ALL_STEPS)}")
        if do in DIRECT:
            if len(raw) != 1 or set(item) != {"do", "element"}:
                raise InputError("use exactly one direct step with do and element, without coordinates")
            steps.append(Step(do, element=_spot(item, index)[2]))
        elif do == WAIT_FOR:
            name, gone = item.get("name"), item.get("gone")
            if (name is None) == (gone is None):
                raise InputError(f"step {index}: wait_for takes `name` (wait until a control with that text is "
                                 "there) or `gone` (wait until none is), not both")
            seconds = item.get("seconds")
            if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not 0 < seconds <= MAX_WAIT_FOR_S:
                raise InputError(f"step {index}: seconds is the longest to wait, a number up to {MAX_WAIT_FOR_S:g}")
            waiting += float(seconds)
            if waiting > MAX_FLOW_WAIT_S:
                raise InputError(f"the wait_for steps of one call may wait {MAX_FLOW_WAIT_S:g} seconds in all; "
                                 "send the rest in another call")
            steps.append(Step(do, name=_name(name if gone is None else gone, index), kind=_kind(item, index),
                              gone=gone is not None, seconds=float(seconds)))
            looked = looked or index
        elif do in POINTER_STEPS and isinstance(item, dict) and item.get("name") is not None:
            if do not in NAMED_STEPS or any(key in item for key in ("element", "x", "y")):
                raise InputError(f"step {index}: `name` goes alone, without element, x or y, and only with "
                                 f"{', '.join(NAMED_STEPS)}")
            amount = 0
            if do == "scroll":
                amount = item.get("amount")
                if isinstance(amount, bool) or not isinstance(amount, int) or not 0 < abs(amount) <= MAX_SCROLL:
                    raise InputError(f"step {index}: amount is the number of wheel notches, 1 to {MAX_SCROLL}; "
                                     "negative scrolls up")
            until, times = "", 0
            if do == "scroll" and item.get("until") is not None:
                until = _name(item["until"], index)
                times = item.get("times", SEEK_ROUNDS)
                if isinstance(times, bool) or not isinstance(times, int) or not 0 < times <= MAX_SEEK_ROUNDS:
                    raise InputError(f"step {index}: times is how many times to scroll at most while looking for "
                                     f"`until`, 1 to {MAX_SEEK_ROUNDS}")
            elif "until" in item or "times" in item:
                raise InputError(f"step {index}: `until` and `times` go with scroll and `name`: scroll that control "
                                 "until one with that text is in the window")
            steps.append(Step(do, name=_name(item["name"], index), kind=_kind(item, index), amount=amount,
                              until=until, times=times))
            looked = looked or index
        elif do in POINTER_STEPS:
            if looked:
                raise InputError(f"step {index}: step {looked} looks at the window again, so the numbers and pixels "
                                 "of your last reading may no longer be right after it; point with `name` from there on")
            x, y, element = _spot(item, index)
            if do == "drag":
                to_x, to_y, to_element = _spot(item, index, "to_")
                steps.append(Step(do, x, y, to_x, to_y, element=element, to_element=to_element))
            elif do == "scroll":
                amount = item.get("amount")
                if isinstance(amount, bool) or not isinstance(amount, int) or not 0 < abs(amount) <= MAX_SCROLL:
                    raise InputError(f"step {index}: amount is the number of wheel notches, 1 to {MAX_SCROLL}; "
                                     "negative scrolls up")
                steps.append(Step(do, x, y, amount=amount, element=element))
            else:
                steps.append(Step(do, x, y, element=element))
        elif do == "type":
            text = item.get("text")
            if not isinstance(text, str) or not text:
                raise InputError(f"step {index}: text is required")
            text = text.replace("\r\n", "\n").replace("\r", "\n")
            if len(text) > MAX_TEXT_CHARS:
                raise InputError(f"step {index}: text is over {MAX_TEXT_CHARS} characters; "
                                 "for long text write a file with file.write instead")
            if any(ord(char) < 32 and char not in "\n\t" for char in text):
                raise InputError(f"step {index}: text has control characters; use a key step for keys")
            steps.append(Step(do, text=text))
        elif do == "key":
            steps.append(Step(do, keys=keys_of(item.get("keys"), index)))
        else:
            seconds = item.get("seconds")
            if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not 0 < seconds <= MAX_WAIT_S:
                raise InputError(f"step {index}: seconds must be a number up to {MAX_WAIT_S:g}")
            steps.append(Step(do, seconds=float(seconds)))
    return steps


def window_of(params: dict) -> str | None:
    window = params.get("window")
    if window is None:
        return None
    if not isinstance(window, str) or not window.strip():
        raise InputError("window must be part of a window's title")
    return window.strip()


def _to_screen(view: View, origin: tuple[int, int], x: int | None, y: int | None, index: int,
               element: int | None = None) -> tuple[int, int]:
    if element is not None:
        found = (view.elements or {}).get(element)
        if found is None:
            raise InputError(f"step {index}: there is no element {element} in your last screen.read; "
                             "read the window again and use its numbers")
        return origin[0] + found.x, origin[1] + found.y
    if x >= view.width or y >= view.height:
        raise InputError(f"step {index}: ({x}, {y}) is outside what you last saw, which is "
                         f"{view.width}x{view.height}")
    return origin[0] + round(x / view.scale), origin[1] + round(y / view.scale)


def plan(params: dict, desktop: "Desktop | None" = None) -> list[dict]:
    """Los pasos, contados para el dueño: qué se hace y en qué ventana. Vacío si la petición no vale."""
    try:
        steps, window = parse(params.get("steps")), window_of(params)
    except InputError:
        return []
    view = _view
    lines: list[dict] = [{"do": "focus", "where": window}] if window and steps[0].do not in DIRECT else []
    try:
        desktop = desktop or Desktop()
    except OSError:
        desktop = None
    # Adónde va lo que se escribe: el dueño lo ve en el permiso, y luego no puede ir a otra ventana.
    destination = window or (view.title or view.what if view is not None and view.handle else "")
    labels = press_brake.of_steps(steps, view)
    stops = stops_of(params)
    if stops:
        lines.append({"do": "stop_if", "where": "», «".join(stops)})
    for step, risky in zip(steps, labels):
        line: dict = {"do": step.do}
        if step.do in DIRECT:
            mark = (view.elements or {}).get(step.element) if view else None
            line["where"] = f"{mark.label} — {view.title}" if mark else ""
        elif step.do == WAIT_FOR:
            line = {"do": "wait_gone" if step.gone else WAIT_FOR, "where": step.name, "seconds": step.seconds}
        elif step.do in POINTER_STEPS and step.name:
            # El nombre es lo que se buscará y lo único que se pulsará: el dueño lo lee tal cual.
            line["where"] = step.name
            if step.do == "scroll":
                line["amount"] = step.amount
            destination = destination or window
        elif step.do in POINTER_STEPS:
            named = (view.elements or {}).get(step.element) if view is not None and step.element else None
            line["where"] = named.label if named else window or _where(view, step, desktop)
            if risky and (named is None or not named.name):
                line["where"] = " — ".join(part for part in (risky[1], line["where"]) if part)
            if step.do == "scroll":
                line["amount"] = step.amount
            if step.do == "drag":
                # Dónde se suelta: la papelera, la carpeta de inicio o una subida web no son lo mismo.
                to = (view.elements or {}).get(step.to_element) if view is not None and step.to_element else None
                line["text"] = (to.label if to else _where(view, step, desktop, end=True)) or "?"
            destination = destination or (_where(view, step, desktop) if step.do in PRESS_STEPS else "")
        elif step.do == "type":
            line["text"] = step.text
            line["where"] = destination
        elif step.do == "key":
            line["keys"] = shown_keys(step.keys)
            line["where"] = " — ".join(part for part in (risky[1], destination) if part) if (
                risky and len(step.keys) == 1) else destination
            if clipboard.pastes(step.keys):
                line["paste"], line["text"] = clipboard.peek(blocked_name)
        else:
            line["seconds"] = step.seconds
        lines.append(line)
    return lines


def _where(view: View | None, step: Step, desktop: "Desktop | None", end: bool = False) -> str:
    """El título de la ventana en la que caerá el clic (o donde acaba el arrastre), si se puede saber."""
    if view is None or desktop is None:
        return ""
    try:
        with screen._RealPixels():
            if end:
                origin = desktop.origin(view.handle) if view.handle else (view.area["x"], view.area["y"])
                info = desktop.at(*_to_screen(view, origin, step.to_x, step.to_y, 0, step.to_element))
                return " — ".join(part for part in (info.title, info.process) if part)
            if view.handle:
                return desktop.info(view.handle).title
            if step.element is not None:
                return ""
            point = _to_screen(view, (view.area["x"], view.area["y"]), step.x, step.y, 0)
            return desktop.at(*point).title
    except (InputError, OSError):
        return ""


def _guard(info: WindowInfo, index: int) -> None:
    """Las ventanas que Muse no puede tocar."""
    step = f"step {index}: " if index else ""
    if own(info):
        raise InputError(f"{step}that is the Muse app's own window, where the owner decides what you "
                         "may do; you cannot click or type in it")
    if blocked(info):
        raise InputError(BLOCKED)
    if info.process in SECURITY_PROMPTS:
        raise InputError(f"{step}that is a Windows security prompt; only the owner can answer it")
    if info.elevated:
        raise InputError(f"{step}{info.title or 'that window'!r} runs as administrator and Windows "
                         "does not let it be controlled; ask the owner to do this part")


class HeldAi(InputError):
    """Lo que iba a hacer cae en la ventana de otra IA (``other_ai``), y eso se le pregunta antes al dueño. No se hizo."""

    def __init__(self, name: str, done: int) -> None:
        super().__init__(f"that window belongs to another AI, {name}")
        self.name, self.done = name, done


def _aim(info: WindowInfo, index: int) -> None:
    """Lo que se mira antes de actuar sobre una ventana: que se pueda tocar y, si es la de otra IA, que el dueño lo deje."""
    _guard(info, index)
    name = other_ai.window(info.process)
    if not name:
        return
    now = other_ai.mode()
    if now == "deny":
        raise InputError(other_ai.OFF)
    if other_ai.app() == other_ai.OWN:
        raise InputError(other_ai.APP)
    if now == "allow" and not other_ai.app():
        return
    if not other_ai.was_asked():
        raise HeldAi(name, max(0, index - 1))


def _is(mark: Mark, seen) -> bool:
    """Lo que hay ahora en el punto (``screen_text.Element``) ¿es el elemento que Muse eligió?"""
    if seen.kind != mark.kind:
        return False
    # En muchos programas el «nombre» de un campo sin etiqueta es lo escrito en él, y eso cambia al escribir.
    written = mark.kind in ("Edit", "Document") and mark.name in ("", mark.value)
    same_name = written or seen.name == mark.name
    if mark.identity and seen.identity == mark.identity:
        return same_name        # con otro nombre puede ser una fila reutilizada para otra cosa
    # Otra identidad: o es otra cosa, o la página volvió a crear la misma. Lo segundo solo se da por
    # bueno si no hay con qué confundirla: en una lista, todos los botones «Eliminar» se llaman igual.
    return (mark.only and bool(mark.name) and same_name
            and abs(seen.width - mark.width) <= SAME_PLACE_PX and abs(seen.height - mark.height) <= SAME_PLACE_PX)


def _insists(view: View, mark: Mark) -> bool:
    """Muse volvió a leer, el elemento sigue en el mismo sitio y lo elige otra vez: es lo que quiere.

    Pasa con lo que cambia de nombre solo (un reloj, un contador) o tiene encima una capa que no se ve.
    """
    if _refused is None:
        return False
    handle, before, when = _refused
    same = mark.identity == before.identity if mark.identity else (mark.kind, mark.name) == (before.kind, before.name)
    return (handle == view.handle and view.taken > when and same
            and abs(mark.x - before.x) <= SAME_PLACE_PX and abs(mark.y - before.y) <= SAME_PLACE_PX)


def _still_there(view: View, number: int | None, point: tuple[int, int], eye, index: int) -> bool:
    """Lo último antes de pulsar: que en ese punto siga el elemento que Muse eligió.

    True si se reconoció; False si no se pudo comparar o vale porque Muse insistió. Si no, ``Changed``.
    """
    global _refused
    if eye is None or number is None:
        return False            # señaló con píxeles: no hay nombre con el que comparar
    mark = view.elements[number]
    seen = eye.under(*point)
    if seen is not None and any(_is(mark, element) for element in seen):
        return True
    if _insists(view, mark):
        _refused = None
        return False
    _refused = (view.handle, mark, time.monotonic())
    what = f'{mark.kind} "{mark.name}"' if mark.name else mark.kind
    raise Changed((f"step {index}: " if index else "") + f"element {number} ({what}) " + (
        "is no longer where you last saw it: the window changed" if seen is not None
        else "could not be checked just now"), max(0, index - 1))


class Held(InputError):
    """Iba a pulsar algo que se le pregunta antes al dueño (``press_brake``). No se pulsó."""

    def __init__(self, label: str, done: int) -> None:
        super().__init__(f"what it would press says {label!r}")
        self.label, self.done = label, done


class Unmet(InputError):
    """Lo que un paso esperaba o buscaba por su nombre no está (o apareció algo ante lo que había que parar).

    Los pasos anteriores se hicieron; ese y los siguientes, no.
    """

    def __init__(self, message: str, done: int) -> None:
        super().__init__(message)
        self.done = done


def stops_of(params: dict) -> tuple[str, ...]:
    """``stop_if``: los nombres ante los que se para. ``InputError`` si no vale."""
    raw = params.get("stop_if") if isinstance(params, dict) else None
    if raw is None:
        return ()
    raw = [raw] if isinstance(raw, str) else raw
    if not isinstance(raw, list) or not 0 < len(raw) <= MAX_STOPS:
        raise InputError(f"stop_if is a control name or a list of up to {MAX_STOPS}")
    if not flows(parse(params.get("steps"))):
        raise InputError("stop_if only applies together with wait_for or `name` steps")
    try:
        return tuple(_name(item, 0) for item in raw)
    except InputError:
        raise InputError(f"stop_if: each one is the text of a control, one short line up to {MAX_NAME_CHARS} "
                         "characters") from None


def _same(one: str, other: str) -> bool:
    return " ".join(one.split()).casefold() == " ".join(other.split()).casefold()


def _there(reading, name: str, kind: str = "") -> list:
    """Los controles de la lectura que se llaman así (y son de ese tipo). Uno apagado no cuenta: aún no está."""
    return [element for element in reading.elements
            if _same(element.name, name) and "d" not in element.marks
            and (not kind or element.kind.casefold() == kind.casefold())]


def _holds(reading, text: str) -> bool:
    """Si en la lectura hay un control cuyo texto contiene ``text`` (un mensaje entero no se sabe de antemano)."""
    wanted = " ".join(text.split()).casefold()
    return any(wanted in " ".join(element.name.split()).casefold() for element in reading.elements)


def _seek(step: Step, see, desktop: "Desktop", point: tuple[int, int], guard, index: int, total: int, sees,
          stops: tuple[str, ...]) -> int:
    """Desplaza sobre ``point`` hasta que en la ventana haya un control con el texto de ``step.until``.

    Devuelve cuántas veces desplazó (0 si ya estaba). ``Unmet`` si no aparece en ``step.times`` veces, o si la
    lista deja de moverse: se llegó al final. Antes de cada vuelta se mira lo mismo que antes de un paso.
    """
    before = None
    for turn in range(step.times + 1):
        _owner_check(desktop, point, index, total)
        if sees is None or not sees():
            raise Stopped(f"the owner no longer lets you see the screen, so this stopped at step {index} of {total}")
        reading = see()
        _stop_seen(reading, stops, index)
        if reading is None:
            raise Unmet(f"step {index}: the window could not be read to look for {step.until!r}", index - 1)
        if _holds(reading, step.until):
            return turn
        now = tuple((element.kind, element.name) for element in reading.elements)
        if turn and now == before:
            raise Unmet(f"step {index}: scrolled {turn} time(s) and the window stopped changing without anything "
                        f"that says {step.until!r}: that is the end of what it loads this way. Use the program's "
                        "own search instead", index - 1)
        if turn == step.times:
            break
        before = now
        guard()
        desktop.wheel(step.amount)
        time.sleep(SEEK_SETTLE_S * desktop.pace)
    raise Unmet(f"step {index}: nothing that says {step.until!r} showed up after scrolling {step.times} time(s) "
                f"of {step.amount} notches; it may be further, or not there", index - 1)


def _stop_seen(reading, stops: tuple[str, ...], index: int) -> None:
    for name in stops:
        if reading is not None and _there(reading, name):
            raise Unmet(f"step {index} was not done: a control named {name!r} is in the window, and you said to "
                        "stop if it showed up", index - 1)


def _await(step: Step, see, desktop: "Desktop", last: tuple[int, int], index: int, total: int, sees,
           stops: tuple[str, ...]) -> None:
    """Mira la ventana hasta que eso esté (o deje de estar). ``Unmet`` si no pasa a tiempo."""
    until = time.monotonic() + step.seconds * desktop.pace
    while True:
        _owner_check(desktop, last, index, total)
        if sees is None or not sees():
            raise Stopped(f"the owner no longer lets you see the screen, so this stopped before step {index} of {total}")
        _guard(desktop.foreground(), index)
        reading = see()
        _stop_seen(reading, stops, index)
        if reading is not None and bool(_there(reading, step.name, step.kind)) != step.gone:
            return
        if time.monotonic() >= until:
            what = f"{step.kind} {step.name!r}" if step.kind else repr(step.name)
            raise Unmet(f"step {index}: " + (
                "the window could not be read" if reading is None
                else f"{what} is still there after {step.seconds:g} s" if step.gone
                else f"nothing named {what} was there (and enabled) within {step.seconds:g} s"), index - 1)
        time.sleep(min(POLL_S, max(0.0, until - time.monotonic())))


def _found(step: Step, see, desktop: "Desktop", last: tuple[int, int], index: int, total: int, sees,
           stops: tuple[str, ...]) -> tuple[View, Step]:
    """El control que un paso señala por su nombre, en la ventana como está ahora: su vista y el paso ya con número.

    Si aún no está, se mira un momento más: así el clic anterior no tiene que esperar a ciegas a que el programa
    reaccione. Dos con ese nombre no se esperan: no va a dejar de haberlos.
    """
    what = f"{step.kind} {step.name!r}" if step.kind else repr(step.name)
    until = time.monotonic() + NAME_WAIT_S * desktop.pace
    while True:
        _owner_check(desktop, last, index, total)
        if sees is None or not sees():
            raise Stopped(f"the owner no longer lets you see the screen, so this stopped before step {index} of {total}")
        reading = see()
        _stop_seen(reading, stops, index)
        matches = _there(reading, step.name, step.kind) if reading is not None else []
        if len(matches) == 1:
            return view_of(reading), replace(step, element=matches[0].number)
        if len(matches) > 1:
            raise Unmet(f"step {index}: {len(matches)} controls are named {what}: add `kind`, or point with "
                        "`element`", index - 1)
        if time.monotonic() >= until:
            raise Unmet(f"step {index}: " + (
                f"the window could not be read to look for {what}" if reading is None
                else f"nothing named {what} is in the window now (or it is disabled)"), index - 1)
        time.sleep(NAME_POLL_S)


def perform(steps: list[Step], window: str | None = None, desktop: "Desktop | None" = None, *, observe=None,
            calm: "Callable[[threading.Event], bool] | None" = None, brake=None, look=None,
            stop_if: tuple[str, ...] = (), still: "Callable[[], bool] | None" = None) -> dict:
    """Hace los pasos, de uno en uno. ``InputError`` si alguno no se pudo; ``Stopped`` si el dueño lo paró.

    ``look(ventana)`` lee una ventana ahora (o None si no se puede): con él, un paso espera a que algo aparezca
    o señala por el nombre. ``stop_if``: nombres ante los que esos pasos paran (``Unmet``).

    ``calm`` mira, en otro hilo, si la ventana ya cambió y se quedó quieta: entonces una pausa larga que sea el
    último paso termina antes. Si no lo sabe, o lo duda, la pausa dura lo que pidió Muse.

    ``brake(vista, paso, punto, hechos, eye)`` se llama con el ratón ya encima de lo que se señaló por píxeles,
    justo antes de pulsar, y lanza ``Held`` si eso se pregunta antes.
    """
    if not _busy.acquire(timeout=30):
        raise InputError("another screen.input is still running; wait for it")
    _running.still = still
    try:
        with screen._RealPixels():
            return _perform(steps, window, desktop or Desktop(), observe, calm, brake, look, stop_if)
    finally:
        _running.still = None
        forget_pages()
        _busy.release()


def _perform(steps: list[Step], window: str | None, desktop: "Desktop", observe=None, calm=None, brake=None,
             look=None, stop_if: tuple[str, ...] = ()) -> dict:
    if any(step.do in DIRECT for step in steps):
        raise InputError("direct steps require the window reader")
    if flows(steps) and (look is None or observe is None or not observe()):
        raise InputError("wait_for and `name` look at the window, and the owner does not let you see the screen here; "
                         "use `wait` and x and y, or ask them")
    view = _view
    pointing = any(step.do in POINTER_STEPS and not step.name for step in steps)
    if pointing:
        if view is None:
            raise InputError("look first with screen.read (or screen.capture): elements and pixels refer "
                             "to what you last saw")
        if time.monotonic() - view.taken > MAX_VIEW_AGE_S:
            raise Stale("what you last saw is over 5 minutes old and the screen may have changed; "
                        "use screen.read again")
    # Arranca ya, mientras la ventana viene al frente, para no hacer esperar al primer clic.
    verify = observe is not None and observe() and isinstance(desktop, Desktop) and any(s.do != "wait" for s in steps)
    aim = any(step.do in PRESS_STEPS and (step.element or step.to_element or step.name or brake is not None)
              for step in steps)
    eye = desktop.eye() if aim or verify else None
    try:
        return _aimed(steps, window, view, pointing, desktop, eye, observe if verify else None, calm, brake,
                      look, observe, stop_if)
    finally:
        if eye is not None:
            eye.close()


def _aimed(steps: list[Step], window: str | None, view: View | None, pointing: bool, desktop: "Desktop", eye, observe=None,
           calm=None, brake=None, look=None, sees=None, stops: tuple[str, ...] = ()) -> dict:
    target = 0
    early = 0.0
    keyboard = any(step.do in KEY_STEPS for step in steps)
    flow = flows(steps)
    if window:
        target = desktop.find(window)
        if not target:
            raise InputError(f"no open window has {window!r} in its title")
    elif (pointing or keyboard or flow) and view is not None and view.handle:
        target = view.handle
        if not desktop.exists(target):
            raise InputError("the window you last saw is closed; use screen.read again")
    if flow and not target:
        raise InputError("wait_for and `name` need to know which window: pass `window`, or read it first with screen.read")
    if target:
        _aim(desktop.info(target), 0)
        desktop.activate(target)
    origin = (0, 0)
    if pointing:
        origin = desktop.origin(view.handle) if view.handle else (view.area["x"], view.area["y"])
    # Un clic solo cae en la ventana de la lectura o en la que se nombró (o en sus menús, del mismo programa).
    anchor = target or (view.handle if view is not None else 0)
    expected = desktop.info(anchor).pid if (pointing or flow) and anchor else 0

    def see():
        """La ventana de los pasos, o el diálogo suyo que esté delante (Guardar como…), leída ahora."""
        front = desktop.foreground()
        return look(front.handle if front.handle and desktop.related(target, front.handle) else target)

    total = len(steps)
    last = desktop.cursor()
    checks = []
    # La ventana que recibe el texto y las teclas, la del permiso. Sin ventana ni lectura, la del primer clic.
    destination = target

    def state(info):
        if (observe and observe() and info.pid and not blocked(info) and not own(info)
                and not info.elevated and info.process not in SECURITY_PROMPTS):
            return eye.focus(info.pid)
        return None

    for index, step in enumerate(steps, 1):
        try:
            _owner_check(desktop, last, index, total)
            before = desktop.foreground()
            previous = state(before) if step.do not in ("wait", WAIT_FOR) else None
            if observe:
                _owner_check(desktop, last, index, total)
                if desktop.foreground().handle != before.handle:
                    raise Stopped("focus changed before the action")
            if step.do == WAIT_FOR:
                _await(step, see, desktop, last, index, total, sees, stops)
            elif step.do in POINTER_STEPS:
                seen, base = view, origin
                quick = False
                if step.name:
                    # Se busca ahora, no cuando Muse lo pidió: lo que apareció entretanto ya está en su sitio.
                    seen, step = _found(step, see, desktop, last, index, total, sees, stops)
                    base = desktop.origin(seen.handle)
                    # Si lo que sigue también mira la ventana antes de actuar, ya espera lo que haga falta.
                    following = steps[index] if index < total else None
                    quick = following is not None and (following.do == WAIT_FOR or bool(following.name))
                point = _to_screen(seen, base, step.x, step.y, index, step.element)
                end = (_to_screen(seen, base, step.to_x, step.to_y, index, step.to_element)
                       if step.do == "drag" else None)
                for spot in (point, end):
                    if spot is not None:
                        under = desktop.at(*spot)
                        _aim(under, index)
                        if expected and (under.pid != expected or not desktop.related(anchor, under.handle)):
                            raise InputError(f"step {index}: another window ({under.title or under.process}) "
                                             "covers that spot; use screen.read again")
                if not destination and step.do in PRESS_STEPS:
                    destination = desktop.at(*point).handle
                def check(view=seen, step=step, point=point, end=end, index=index) -> None:
                    _still_there(view, step.element, point, eye, index)
                    if end is not None:
                        _still_there(view, step.to_element, end, eye, index)
                    if brake is not None and step.do in ("click", "double_click"):
                        brake(view, step, point, index - 1, eye)
                        # Mirar lleva unas décimas: si el dueño cogió el ratón entretanto, el clic caería en otro sitio.
                        _owner_check(desktop, point, index, total)
                if step.until:
                    _tell(point)
                    desktop.move(*point)
                    time.sleep(desktop.pause / 3)

                    def over(point=point, index=index) -> None:
                        # Lo que hay bajo el ratón puede haber cambiado entre una vuelta y otra.
                        under = desktop.at(*point)
                        _aim(under, index)
                        if expected and (under.pid != expected or not desktop.related(anchor, under.handle)):
                            raise InputError(f"step {index}: another window ({under.title or under.process}) "
                                             "covers that spot; use screen.read again")
                    _seek(step, see, desktop, point, over, index, total, sees, stops)
                else:
                    _point(desktop, step, point, end, check if step.do in PRESS_STEPS else None, quick)
                last = end or point     # donde lo dejó Muse: si luego está en otro sitio, lo movió el dueño
            elif step.do == "wait":
                early = _wait(desktop, step.seconds, last, index, total, calm if index == total else None)
            else:
                _aim(desktop.foreground(), index)
                _typing_into(desktop, destination, index)
                if step.do == "type":
                    _type(desktop, step.text, index, destination)
                else:
                    codes = [_KEYS[name] for name in step.keys]
                    for code in codes:
                        desktop.key(code, True)
                    for code in reversed(codes):
                        desktop.key(code, False)
                time.sleep(desktop.pause)
            after = desktop.foreground()
            if step.do == "wait":
                checks.append("waited")
            elif step.do == WAIT_FOR:
                checks.append("gone" if step.gone else "appeared")
            elif step.until:
                checks.append("found")
            elif step.do in POINTER_STEPS and desktop.cursor() != last:
                checks.append("pointer_moved")
            elif after.handle != before.handle:
                checks.append("focus_changed")
            elif after.title != before.title:
                checks.append("title_changed")
            elif previous and (current := state(after)) and current != previous:
                checks.append("focused_control_changed")
            else:
                checks.append("pointer_in_place" if step.do in POINTER_STEPS else "sent_unconfirmed")
            if index < total and blocked(after) and step.do not in ("wait", WAIT_FOR):
                raise Stopped(f"focus entered a blocked app after step {index}")
        except (Stopped, Changed, Held, HeldAi, Unmet):
            raise
        except InputError as problem:
            done = f"; the {index - 1} step(s) before it were done" if index > 1 else ""
            raise InputError(f"{problem}{done}") from None
    front = desktop.foreground()
    ended = {"wait_ended_early": f"{early:.1f} of {steps[-1].seconds:g} s"} if early else {}
    return {"done": total, "checks": checks, "foreground": "" if blocked(front) else front.title, **ended}


def _typing_into(desktop: "Desktop", destination: int, index: int) -> None:
    """El texto y las teclas van solo a la ventana del permiso, o a un diálogo suyo (Guardar como…)."""
    if halted():
        raise Stopped(f"the owner paused Zendrhax Link, so step {index} stopped")
    if _withdrawn():
        raise Stopped("the owner no longer lets you use the mouse and keyboard the way they did when this began, "
                      f"so step {index} stopped")
    if not destination:
        raise InputError(f"step {index}: say which window gets the text or keys with `window`, or look at it first "
                         "with screen.read; typing never goes to whatever window happens to be in front")
    front = desktop.foreground()
    if front.handle != destination and desktop.root_owner(front.handle) != destination:
        raise InputError(f"step {index}: another window ({front.title or front.process}) is in front now, not the one "
                         "this was for, so nothing was typed; look again and send it with `window`")


# Si el dueño puso la pausa: lo pone el servicio. Se mira antes de cada paso y al escribir, para cortar lo que
# esté a medias (un texto largo, una espera) en cuanto se pausa.
halted: Callable[[], bool] = lambda: False     # noqa: E731
# Lo que ``perform`` hace ahora en este hilo: ``still()`` deja de ser cierto si el dueño retiró, a mitad, el permiso
# de ratón y teclado con el que empezó. Se mira donde la pausa: antes de cada paso, en las esperas y al escribir.
_running = threading.local()


# Dónde actúa Muse, para el cursor que dibuja la app (``MuseCursor.cs``): lo pone el servicio. Solo se cuenta.
shown: Callable[[int, int, bool], None] = lambda x, y, press: None     # noqa: E731


def _tell(point: tuple[int, int], press: bool = False) -> None:
    try:
        shown(*point, press)
    except Exception:       # es un adorno: el clic sigue
        log.exception("the app could not be told where Muse is pointing")


def _withdrawn() -> bool:
    still = getattr(_running, "still", None)
    return still is not None and not still()


def _owner_check(desktop: "Desktop", last: tuple[int, int], index: int, total: int) -> None:
    if halted():
        raise Stopped(f"the owner paused Zendrhax Link, so this stopped before step {index} of {total}")
    if _withdrawn():
        raise Stopped("the owner no longer lets you use the mouse and keyboard the way they did when this began, "
                      f"so this stopped before step {index} of {total}")
    held = desktop.escape_held()
    now = desktop.cursor()
    if held or abs(now[0] - last[0]) > TAKEOVER_PX or abs(now[1] - last[1]) > TAKEOVER_PX:
        why = "is holding Esc" if held else "moved the mouse"
        raise Stopped(f"the owner {why}, so this stopped before step {index} of {total}")


def _wait(desktop: "Desktop", seconds: float, last: tuple[int, int], index: int, total: int, calm=None) -> float:
    """Espera. Si acabó antes porque la ventana ya estaba quieta, cuánto esperó; si no, 0."""
    began = time.monotonic()
    until = began + seconds * desktop.pace
    stop, quiet = threading.Event(), threading.Event()
    if calm is not None and seconds >= LONG_WAIT_S:
        # En otro hilo: si el programa tarda en contestar, al dueño se le sigue haciendo caso cada décima.
        threading.Thread(target=lambda: calm(stop) and quiet.set(), daemon=True).start()
    try:
        while time.monotonic() < until:
            if quiet.wait(min(0.1, max(0.0, until - time.monotonic()))):
                _owner_check(desktop, last, index, total)
                return max(0.1, time.monotonic() - began)
            _owner_check(desktop, last, index, total)
        return 0.0
    finally:
        stop.set()


def _point(desktop: "Desktop", step: Step, point: tuple[int, int], end: tuple[int, int] | None, check=None,
           quick: bool = False) -> None:
    """``quick``: el paso siguiente mira la ventana por sí mismo, así que no se espera a que el programa reaccione."""
    pause = desktop.pause
    _tell(point)
    desktop.move(*point)
    time.sleep(min(pause / 3, QUICK_PAUSE_S) if quick else pause / 3)
    if check is not None:
        check()                 # con el ratón ya encima: hay menús que se abren solo con eso
    if guarding():
        _guard(desktop.at(*point), 0)
        if end:
            _guard(desktop.at(*end), 0)
    if step.do in ("click", "double_click", "right_click"):
        button = "right" if step.do == "right_click" else "left"
        _tell(point, press=True)
        for _ in range(2 if step.do == "double_click" else 1):
            desktop.button(button, True)
            time.sleep(pause / 5)
            desktop.button(button, False)
            if not quick or step.do == "double_click":
                time.sleep(pause / 2)
    elif step.do == "scroll":
        desktop.wheel(step.amount)
    elif step.do == "drag":
        _tell(point, press=True)
        desktop.button("left", True)
        _tell(end)
        try:
            for part in range(1, 11):
                time.sleep(pause / 10)
                desktop.move(point[0] + (end[0] - point[0]) * part // 10,
                             point[1] + (end[1] - point[1]) * part // 10)
            time.sleep(pause / 3)
        finally:
            desktop.button("left", False)
    time.sleep(min(pause, QUICK_PAUSE_S) if quick else pause)


def _type(desktop: "Desktop", text: str, index: int, destination: int) -> None:
    for start in range(0, len(text), 40):
        if start:
            _aim(desktop.foreground(), index)     # la ventana de delante puede haber cambiado
            _typing_into(desktop, destination, index)
            if desktop.escape_held():
                raise Stopped(f"the owner is holding Esc, so typing stopped after {start} characters")
        for char in text[start:start + 40]:
            if guarding():
                _aim(desktop.foreground(), index)
                _typing_into(desktop, destination, index)
            if char == "\n":
                desktop.key(0x0D, True)
                desktop.key(0x0D, False)
            elif char == "\t":
                desktop.key(0x09, True)
                desktop.key(0x09, False)
            else:
                desktop.char(char)
        time.sleep(desktop.pause / 10)


# ---------------------------------------------------------------------------
# Windows

_INPUT_MOUSE, _INPUT_KEYBOARD = 0, 1
_KEYUP, _UNICODE, _EXTENDEDKEY = 0x0002, 0x0004, 0x0001
_MOVE, _ABSOLUTE, _VIRTUALDESK, _WHEEL = 0x0001, 0x8000, 0x4000, 0x0800
_BUTTONS = {("left", True): 0x0002, ("left", False): 0x0004, ("right", True): 0x0008, ("right", False): 0x0010}


class _MouseInput(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _KeyInput(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _InputUnion(ctypes.Union):
    _fields_ = [("mi", _MouseInput), ("ki", _KeyInput)]


class _Input(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _InputUnion)]


class _Point(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class Desktop:
    """El escritorio de verdad. Las pruebas ponen otro en su lugar."""

    pause = 0.15        # lo que se espera a que un programa reaccione
    pace = 1.0          # las pruebas aceleran las esperas

    def __init__(self) -> None:
        handle = ctypes.c_void_p
        self._user32 = user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._kernel32 = kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._advapi32 = advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
        user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_Input), ctypes.c_int]
        user32.SendInput.restype = wintypes.UINT
        user32.GetCursorPos.argtypes = [ctypes.POINTER(_Point)]
        user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
        user32.WindowFromPoint.argtypes = [_Point]
        user32.WindowFromPoint.restype = handle
        user32.GetAncestor.argtypes = [handle, wintypes.UINT]
        user32.GetAncestor.restype = handle
        user32.GetForegroundWindow.restype = handle
        user32.GetWindowThreadProcessId.argtypes = [handle, ctypes.POINTER(wintypes.DWORD)]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        user32.GetWindowTextLengthW.argtypes = [handle]
        user32.GetWindowTextW.argtypes = [handle, wintypes.LPWSTR, ctypes.c_int]
        user32.GetWindowRect.argtypes = [handle, ctypes.POINTER(screen._Rect)]
        user32.IsWindow.argtypes = [handle]
        user32.IsWindowVisible.argtypes = [handle]
        user32.EnumWindows.argtypes = [screen._WindowProc, handle]
        user32.IsIconic.argtypes = [handle]
        user32.ShowWindow.argtypes = [handle, ctypes.c_int]
        user32.SetForegroundWindow.argtypes = [handle]
        user32.BringWindowToTop.argtypes = [handle]
        user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
        user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
        user32.GetAsyncKeyState.restype = ctypes.c_short
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = handle
        kernel32.CloseHandle.argtypes = [handle]
        kernel32.QueryFullProcessImageNameW.argtypes = [handle, wintypes.DWORD, wintypes.LPWSTR,
                                                        ctypes.POINTER(wintypes.DWORD)]
        kernel32.GetCurrentProcess.restype = handle
        advapi32.OpenProcessToken.argtypes = [handle, wintypes.DWORD, ctypes.POINTER(handle)]
        advapi32.GetTokenInformation.argtypes = [handle, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                                 ctypes.POINTER(wintypes.DWORD)]
        self._me_elevated = self._elevated(kernel32.GetCurrentProcess()) is True

    # -- mirar ---------------------------------------------------------------

    def cursor(self) -> tuple[int, int]:
        point = _Point()
        self._user32.GetCursorPos(ctypes.byref(point))
        return point.x, point.y

    def escape_held(self) -> bool:
        return bool(self._user32.GetAsyncKeyState(0x1B) & 0x8000)

    def exists(self, handle: int) -> bool:
        return bool(self._user32.IsWindow(handle))

    def find(self, title: str, unique: bool = True) -> int:
        """La ventana con ese título: el exacto si lo hay; si no, la única que lo contiene. Varias que lo contienen
        no valen: el título lo pone la página (una pestaña puede llamarse como otra ventana) y se elegiría a ciegas."""
        wanted = title.strip().lower()
        matches = [(handle, found) for handle, found in screen._windows(self._user32) if wanted in found.lower()]
        exact = [handle for handle, found in matches if found.strip().lower() == wanted]
        if len(exact) == 1 or (exact and not unique):
            return exact[0]
        if len(matches) > 1 and unique:
            raise InputError(f"{len(matches)} open windows have {title!r} in their title; give more of the exact "
                             "title (screen.read without window lists them)")
        return matches[0][0] if matches else 0

    def open_windows(self) -> list[int]:
        """Las ventanas que el dueño tiene a la vista, de delante hacia atrás."""
        return [handle for handle, _ in screen._windows(self._user32)]

    def rect(self, handle: int) -> tuple[int, int, int, int]:
        rect = screen._Rect()
        self._user32.GetWindowRect(handle, ctypes.byref(rect))
        return rect.left, rect.top, rect.right, rect.bottom

    def origin(self, handle: int) -> tuple[int, int]:
        return self.rect(handle)[:2]

    def minimized(self, handle: int) -> bool:
        return bool(self._user32.IsIconic(handle))

    def related(self, handle: int, other: int) -> bool:
        """Si ``other`` es la misma ventana, un diálogo suyo o un menú abierto del mismo programa; no otra de sus
        ventanas (un navegador tiene muchas, y cada una es otra cosa)."""
        if not handle or not other:
            return False
        if handle == other or self.root_owner(handle) == self.root_owner(other):
            return True
        user32, pids = self._user32, []
        for window in (handle, other):
            pid = wintypes.DWORD(0)
            user32.GetWindowThreadProcessId(window, ctypes.byref(pid))
            pids.append(pid.value)
        style = user32.GetWindowLongW(other, -16)
        # Un menú o un desplegable: emergente, sin barra de título ni título.
        return (pids[0] == pids[1] and bool(style & 0x80000000) and style & 0x00C00000 != 0x00C00000
                and user32.GetWindowTextLengthW(other) == 0)

    def own_areas(self) -> list[tuple[int, int, int, int]]:
        """Los trozos de pantalla en los que se ve la propia app, para taparlos en una foto de la pantalla."""
        seen: list[tuple[int, int, int, int]] = []
        front: list[tuple[int, int, int, int]] = []
        user32 = self._user32

        def visit(window, _data) -> int:
            if not user32.IsWindowVisible(window) or user32.IsIconic(window) or screen.cloaked(window):
                return 1
            # El borde, el cursor de Muse y la mascota no salen en las fotos: no hay nada que tapar ahí.
            hidden = wintypes.DWORD(0)
            if user32.GetWindowDisplayAffinity(ctypes.c_void_p(window), ctypes.byref(hidden)) and hidden.value == 0x11:
                return 1
            area = screen.frame(user32, window)
            if area[2] <= area[0] or area[3] <= area[1]:
                return 1
            if own(self.info(window)):
                pieces = [area]
                for cover in front:
                    pieces = [left for piece in pieces for left in screen.minus(piece, cover)]
                seen.extend(pieces)
            elif not user32.GetWindowLongW(window, -20) & (0x80000 | 0x20):     # una transparente no tapa nada
                front.append(area)
            return 1

        user32.EnumWindows(screen._WindowProc(visit), None)     # de delante hacia atrás
        return seen

    def family(self, handle: int, limit: int = 5) -> list[int]:
        """Las otras ventanas visibles que son suyas: sus diálogos, menús y desplegables."""
        user32 = self._user32
        owner = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(handle, ctypes.byref(owner))
        found: list[int] = []

        def visit(window, _data) -> int:
            if window != handle and user32.IsWindowVisible(window):
                pid = wintypes.DWORD(0)
                user32.GetWindowThreadProcessId(window, ctypes.byref(pid))
                if pid.value == owner.value and self.related(handle, int(window)):
                    found.append(int(window))
            return len(found) < limit

        user32.EnumWindows(screen._WindowProc(visit), None)
        return found

    def at(self, x: int, y: int) -> WindowInfo:
        window = self._user32.WindowFromPoint(_Point(x, y))
        return self.info(self._user32.GetAncestor(window, 2) or window) if window else WindowInfo()

    def foreground(self) -> WindowInfo:
        window = self._user32.GetForegroundWindow()
        return self.info(window) if window else WindowInfo()

    def root_owner(self, handle: int) -> int:
        """La ventana dueña de un diálogo (Guardar como…, un aviso): la misma si no tiene dueña."""
        return int(self._user32.GetAncestor(handle, 3) or 0) if handle else 0

    def info(self, handle: int) -> WindowInfo:
        user32, kernel32 = self._user32, self._kernel32
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(handle, ctypes.byref(pid))
        length = user32.GetWindowTextLengthW(handle)
        text = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(handle, text, length + 1)
        name, elevated = "", True       # lo que no se deja mirar se trata como protegido
        process = kernel32.OpenProcess(0x1000, False, pid.value) if pid.value else None
        if process:
            try:
                path = ctypes.create_unicode_buffer(1024)
                size = wintypes.DWORD(len(path))
                if kernel32.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size)):
                    name = os.path.basename(path.value).lower()
                elevated = self._elevated(process) is not False and not self._me_elevated
            finally:
                kernel32.CloseHandle(process)
        return WindowInfo(int(handle or 0), pid.value, text.value, name, elevated)

    def _elevated(self, process) -> bool | None:
        """True o False; None si Windows no deja saberlo."""
        token = ctypes.c_void_p()
        if not self._advapi32.OpenProcessToken(process, 0x0008, ctypes.byref(token)):
            return None
        try:
            value, size = wintypes.DWORD(0), wintypes.DWORD(0)
            if not self._advapi32.GetTokenInformation(token, 20, ctypes.byref(value), ctypes.sizeof(value),
                                                      ctypes.byref(size)):
                return None
            return bool(value.value)
        finally:
            self._kernel32.CloseHandle(token)

    def eye(self):
        """Quien dice qué hay en un punto justo antes de pulsar. Hay que cerrarlo."""
        from musewin import screen_text     # aquí y no arriba: ese módulo usa este
        return screen_text.Eye()

    # -- hacer ---------------------------------------------------------------

    def activate(self, handle: int) -> None:
        user32 = self._user32
        if user32.IsIconic(handle):
            user32.ShowWindow(handle, 9)
        front = user32.GetForegroundWindow()
        if front != handle:
            # Windows solo deja traer una ventana al frente a quien comparte la entrada con la de delante.
            mine = self._kernel32.GetCurrentThreadId()
            theirs = user32.GetWindowThreadProcessId(front, None) if front else 0
            attached = bool(theirs and theirs != mine and user32.AttachThreadInput(mine, theirs, True))
            try:
                user32.BringWindowToTop(handle)
                user32.SetForegroundWindow(handle)
            finally:
                if attached:
                    user32.AttachThreadInput(mine, theirs, False)
        wanted = self.info(handle).pid
        until = time.monotonic() + 1.5
        while time.monotonic() < until:
            if self.foreground().pid == wanted:
                time.sleep(self.pause)
                return
            time.sleep(0.05)
        raise InputError(f"Windows did not bring {self.info(handle).title!r} to the front; "
                         "ask the owner to click that window and try again")

    def _send(self, *inputs: _Input) -> None:
        batch = (_Input * len(inputs))(*inputs)
        if self._user32.SendInput(len(inputs), batch, ctypes.sizeof(_Input)) != len(inputs):
            raise InputError("Windows refused the mouse or keyboard input; the PC may be locked or showing "
                             "a security prompt")

    def move(self, x: int, y: int) -> None:
        metrics = self._user32.GetSystemMetrics
        left, top, width, height = metrics(76), metrics(77), metrics(78), metrics(79)
        event = _Input(_INPUT_MOUSE)
        event.u.mi = _MouseInput((x - left) * 65535 // max(1, width - 1), (y - top) * 65535 // max(1, height - 1),
                                 0, _MOVE | _ABSOLUTE | _VIRTUALDESK, 0, 0)
        self._send(event)
        if self.cursor() != (x, y):
            self._user32.SetCursorPos(x, y)

    def button(self, which: str, down: bool) -> None:
        event = _Input(_INPUT_MOUSE)
        event.u.mi = _MouseInput(0, 0, 0, _BUTTONS[(which, down)], 0, 0)
        self._send(event)

    def wheel(self, notches: int) -> None:
        event = _Input(_INPUT_MOUSE)
        event.u.mi = _MouseInput(0, 0, (-notches * 120) & 0xFFFFFFFF, _WHEEL, 0, 0)
        self._send(event)

    def key(self, code: int, down: bool) -> None:
        flags = (0 if down else _KEYUP) | (_EXTENDEDKEY if code in _EXTENDED else 0)
        event = _Input(_INPUT_KEYBOARD)
        event.u.ki = _KeyInput(code, 0, flags, 0, 0)
        self._send(event)

    def char(self, char: str) -> None:
        units = char.encode("utf-16-le")
        events = []
        for start in range(0, len(units), 2):
            unit = int.from_bytes(units[start:start + 2], "little")
            for flags in (_UNICODE, _UNICODE | _KEYUP):
                event = _Input(_INPUT_KEYBOARD)
                event.u.ki = _KeyInput(0, unit, flags, 0, 0)
                events.append(event)
        self._send(*events)
