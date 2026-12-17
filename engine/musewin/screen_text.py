"""Lo que hay en una ventana, como texto: lo que hay detrás de ``screen.read``.

Windows deja preguntar a cada programa qué tiene en pantalla (UI Automation):
botones, casillas, enlaces y textos, con su nombre y su posición. Eso viaja
dentro del resultado del comando, así que Muse puede "ver" y comprobar lo que
hizo sin que cada vez aparezca una foto en el chat del dueño.

- La lectura la hace un script de PowerShell (``data/read_window.ps1``) con un poco
  de C# y las clases de .NET que ya trae Windows: no añade dependencias.
- Cada elemento lleva un número. ``screen.input`` puede pulsar "el elemento 12"
  en lugar de adivinar coordenadas sobre una foto reducida.
- De un campo de contraseña solo sale que está ahí: ni lo escrito ni su nombre, que
  en los programas clásicos es lo mismo que lo escrito.
- Esa lista recorta los textos largos y solo trae lo que está a la vista. Para leer (una respuesta en
  un chat, un artículo) está ``page``: el texto entero y en orden, también lo que hay que bajar para
  ver, y esperando si hace falta a que se termine de escribir.
- No todos los programas cuentan lo que tienen (juegos, vídeo, algunos
  antiguos): para esos sigue estando la foto.
"""

from __future__ import annotations

import os
import queue
import re
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from musewin import desktop_input, elevated, screen, vaults
from musewin.desktop_input import Desktop, own

SCRIPT = Path(__file__).with_name("data") / "read_window.ps1"
READ_TIMEOUT_S = 15
EYE_START_S = 10            # lo que se espera a que el ayudante arranque
HELPER_IDLE_S = 180         # sin preguntas en este rato, se cierra
ADDRESS_TIMEOUT_S = 8       # y a que lea la dirección de una pestaña
EYE_ANSWER_S = 4            # y a que diga qué hay en un punto
MAX_READ = 1500             # elementos que se numeran en una lectura
MAX_SHOWN = 250             # los que se le escriben a Muse de una vez
MAX_WAIT_S = 60             # lo más que se espera a que una página termine de cambiar
MAX_TEXT = 40_000           # letras de una página que se le escriben a Muse de una vez
FEW = 8                     # menos que esto: puede que el programa aún esté despertando
_MARKS = {"f": "focused", "d": "disabled", "c": "checked", "s": "selected", "x": "expanded", "p": "password"}


class ReadError(Exception):
    """No se pudo leer; el mensaje se le cuenta a Muse."""


class Minimized(ReadError):
    """La ventana está minimizada. Muse puede restaurarla él mismo: no hace falta pedírselo al dueño."""


@dataclass(frozen=True)
class Element:
    number: int
    kind: str
    name: str
    value: str
    marks: str
    left: int               # en píxeles reales de la pantalla
    top: int
    width: int
    height: int
    identity: str = ""      # el número que le da Windows: lo sigue aunque se mueva; vacío si no lo dio

    @property
    def label(self) -> str:
        """Cómo se le nombra al dueño: «Guardar», o el tipo si no tiene nombre."""
        return self.name or self.kind


@dataclass(frozen=True)
class Reading:
    handle: int
    title: str
    area: dict              # la ventana: x, y, width, height en píxeles reales
    elements: tuple[Element, ...]
    cut: bool               # había más de lo que se leyó
    pid: int = 0


@dataclass(frozen=True)
class Page:
    title: str
    text: str
    cut: bool               # había más de lo que se leyó
    state: str              # now: sin esperar; still: cambió y paró; same: no cambió; moving: aún cambia; gone: se cerró
    handle: int = 0
    mark: str = ""          # la huella de lo que pone: para saber después si ha cambiado


def parse(output: str) -> tuple[list[Element], bool]:
    """Las líneas del script, en elementos numerados desde 1."""
    elements: list[Element] = []
    cut = False
    for line in output.splitlines():
        fields = line.split("\t")
        if fields[0] == "#":
            cut = len(fields) > 1 and fields[1] == "cut"
            continue
        if len(fields) not in (8, 9):
            continue
        try:
            left, top, width, height = (int(part) for part in fields[1:5])
        except ValueError:
            continue
        name, value = (("", "") if "p" in fields[5] else (fields[6], fields[7]))      # dos veces, por si acaso
        elements.append(Element(len(elements) + 1, fields[0], name, value, fields[5],
                                left, top, width, height, fields[8] if len(fields) == 9 else ""))
    return elements, cut


def render(reading: Reading, find: str | None = None, limit: int = MAX_SHOWN) -> str:
    """La lectura como se le escribe a Muse: una línea por elemento, con su número."""
    wanted = find.lower() if find else ""
    chosen = [element for element in reading.elements
              if not wanted or wanted in element.name.lower() or wanted in element.value.lower()]
    lines = [f'Window "{reading.title}", {reading.area["width"]}x{reading.area["height"]}. '
             f'{len(reading.elements)} elements; a number is an `element` for screen.input, '
             "(x,y) is its centre from the window's top-left corner."]
    for element in chosen[:limit]:
        x = element.left + element.width // 2 - reading.area["x"]
        y = element.top + element.height // 2 - reading.area["y"]
        line = f"{element.number} {element.kind}"
        if element.name:
            line += f' "{element.name}"'
        if element.value and element.value != element.name:
            line += f' = "{element.value}"'
        marks = [_MARKS[mark] for mark in element.marks if mark in _MARKS]
        if marks:
            line += f" [{', '.join(marks)}]"
        lines.append(f"{line} ({x},{y})")
    if not reading.elements:
        lines.append("Nothing readable: this program does not describe its window. Use screen.capture.")
    elif wanted and not chosen:
        lines.append(f"No element has {find!r} in its name or text.")
    if any(element.name.endswith("…") or element.value.endswith("…") for element in chosen[:limit]):
        lines.append("Texts that end in … are shortened. To read them, do not take a picture: `full_text`: true "
                     "gives everything whole, also what is scrolled out of view.")
    hidden = len(chosen) - limit
    if hidden > 0:
        lines.append(f"{hidden} more not listed: pass `find` with part of a name to search them.")
    if reading.cut:
        lines.append("The window has more than was read; `find` only searches what was read.")
    return "\n".join(lines)


_STATES = {
    "still": "It changed while waiting and then stayed still, so it has probably finished. If it ends in a sign "
             "such as Thinking… instead of an answer, call again.",
    "same": "Nothing changed while waiting. Either it had finished before you asked or it has not started: look at "
            "the end of the text. If the answer you expect is not there, call again; never report an earlier one as new.",
    "moving": "It was still changing when the wait ended, so the end is not finished: call again before you report it.",
    "gone": "The window closed while waiting; this is the last that was read.",
}


def render_page(page: Page, find: str | None = None) -> str:
    """El texto de una página como se le escribe a Muse, y qué es lo que tiene delante."""
    text = "\n".join(line.rstrip() for line in page.text.replace("\r", "\n").split("\n") if line.strip())
    notes = [f'Window "{page.title}", its text in order, word for word, also what is scrolled out of view.']
    words = find.split() if find else []
    if words:
        places = list(re.finditer(r"\s+".join(re.escape(word) for word in words), text, re.IGNORECASE))
        if places:
            text = text[text.rfind("\n", 0, places[-1].start()) + 1:]
            notes.append("It starts at the last place where your `find` appears.")
        else:
            notes.append(f"{find!r} is not in it.")
    over = len(text) - MAX_TEXT
    if over > 0 and (words or page.state == "now"):
        text = text[:MAX_TEXT]
        notes.append(f"{over} more characters follow: call again with `find`: {' '.join(text.split()[-8:])!r}.")
    elif over > 0:
        text = text[-MAX_TEXT:]         # se esperaba algo nuevo: está al final
        notes.append(f"{over} characters before this are left out.")
    if page.state in _STATES:
        notes.append(_STATES[page.state])
    if page.cut:
        notes.append("The window has more than could be read.")
    if not text:
        notes.append("Nothing readable: this program does not describe its text. Use screen.capture.")
    return "\n".join(notes) + ("\n---\n" + text if text else "")


def _command(*arguments: str) -> list[str]:
    return [elevated.windows_powershell(), "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
            "-File", str(SCRIPT), *arguments]


def _environment() -> dict[str, str]:
    return {key: value for key, value in os.environ.items() if not key.upper().startswith("MUSEGADGET_")}


_PAGES: dict[tuple[int, str], tuple[float, bool]] = {}
_PAGES_LOCK = threading.Lock()
PAGE_TTL_S = 20.0          # «es una página de contraseñas»: se recuerda 20 s
CLEAR_TTL_S = 3.0          # «no lo es»: solo 3 s, y nada tras usar el ratón o el teclado (``forget_pages``)


def vault_page(info) -> bool:
    """Si la ventana de un navegador tiene delante un gestor de contraseñas (``vaults.PAGES``).

    Se lee la dirección de la pestaña, sin dársela a Muse. Que lo es se recuerda 20 segundos por ventana y
    título; que no lo es, solo 3, y se olvida en cuanto Muse usa el ratón o el teclado: la pestaña puede
    llevar a la bóveda sin que cambie el título. Si la dirección no se deja leer, decide el título.
    """
    key = (int(getattr(info, "handle", 0) or 0), getattr(info, "title", "") or "")
    now = time.monotonic()
    with _PAGES_LOCK:
        known = _PAGES.get(key)
        if known is not None and now - known[0] < (PAGE_TTL_S if known[1] else CLEAR_TTL_S):
            return known[1]
    answer = _address(key[0])
    found = vaults.page(answer[1:]) if answer.startswith("=") else vaults.titled(key[1])
    with _PAGES_LOCK:
        if len(_PAGES) > 200:
            _PAGES.clear()
        _PAGES[key] = (now, found)
    return found


def forget_pages() -> None:
    """Olvida las pestañas que no eran de contraseñas: tras un clic o una tecla pueden serlo."""
    with _PAGES_LOCK:
        for key in [key for key, (_, found) in _PAGES.items() if not found]:
            del _PAGES[key]


def _address(handle: int) -> str:
    """Lo que pone en la barra de direcciones, tras un «=»; «?» si no se pudo saber."""
    began = time.monotonic()
    answer = helper.ask(f"address,{handle}", ADDRESS_TIMEOUT_S)
    if answer is not None:
        return answer[0].strip() if answer[1] == "seen" else "?"
    if time.monotonic() - began >= ADDRESS_TIMEOUT_S:
        return "?"
    try:
        done = subprocess.run(_command("-Address", "-Handles", str(handle)), capture_output=True,
                              timeout=ADDRESS_TIMEOUT_S, env=_environment(), stdin=subprocess.DEVNULL,
                              creationflags=subprocess.CREATE_NO_WINDOW)
        return done.stdout.decode("utf-8", "replace").strip()
    except (OSError, subprocess.TimeoutExpired):
        return "?"


class Helper:
    """El lector, abierto entre una orden y la siguiente: arrancarlo cuesta más que todo lo que hace.

    Contesta de una en una y solo a lo que se le pregunta: entre medias no mira nada. Se abre con la primera
    pregunta, se cierra tras un rato sin ninguna, y Windows lo cierra si el motor desaparece (se queda sin
    entrada). Si algo falla o tarda se cierra, y la siguiente pregunta abre otro.
    """

    def __init__(self, idle_s: float = HELPER_IDLE_S) -> None:
        self._idle_s = idle_s
        self._turn = threading.Lock()
        self._process: subprocess.Popen | None = None
        self._ready = False
        self._lines: queue.Queue[str | None] = queue.Queue()
        self._last = 0.0
        self._resting: threading.Timer | None = None

    def start(self) -> None:
        """Que vaya arrancando, sin esperarlo."""
        if self._turn.acquire(blocking=False):      # si está contestando, ya está abierto
            try:
                self._open()
            finally:
                self._turn.release()

    def ask(self, question: str, timeout: float) -> tuple[str, str] | None:
        """Lo que contesta y cómo acabó. None si no contestó a tiempo, o si está con otra cosa."""
        if not self._turn.acquire(timeout=timeout):
            return None
        try:
            return self._query(question, timeout)
        finally:
            self._last = time.monotonic()
            self._turn.release()

    def close(self) -> None:
        with self._turn:
            self._shut()

    def _rest(self) -> None:
        """Se cierra si lleva un rato sin preguntas; si no, se vuelve a mirar cuando toque."""
        with self._turn:
            self._resting = None
            if self._process is None:
                return
            left = self._last + self._idle_s - time.monotonic()
            if left <= 0:
                self._shut()
            else:
                self._rest_in(left)

    def _rest_in(self, seconds: float) -> None:
        self._resting = threading.Timer(seconds, self._rest)
        self._resting.daemon = True
        self._resting.start()

    def _open(self) -> None:
        if self._process is not None and self._process.poll() is None:
            return
        self._shut()
        # Cola nueva: lo que quedara del anterior no puede pasar por respuesta de este.
        self._ready, self._lines, self._last = False, queue.Queue(), time.monotonic()
        try:
            self._process = subprocess.Popen(
                _command("-Follow"), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                env=_environment(), creationflags=subprocess.CREATE_NO_WINDOW)
        except OSError:
            return
        threading.Thread(target=self._listen, args=(self._process.stdout, self._lines), daemon=True).start()
        if self._resting is None:
            self._rest_in(self._idle_s)

    @staticmethod
    def _listen(output, lines: queue.Queue) -> None:
        try:
            for line in output:
                lines.put(line.decode("utf-8", "replace").rstrip("\r\n"))
        except (OSError, ValueError):
            pass            # se cerró mientras se leía
        lines.put(None)

    def _answer(self, limit: float) -> tuple[str, str] | None:
        """Lo que contesta hasta su línea de cierre, y cómo acabó. None si no llega a tiempo."""
        until, lines = time.monotonic() + limit, []
        while True:
            try:
                line = self._lines.get(timeout=max(0.0, until - time.monotonic()))
            except queue.Empty:
                line = None
            if line is None:
                self._shut()        # una respuesta que llegara tarde se tomaría por la de otra pregunta
                return None
            if line.startswith("#\t"):
                return "\n".join(lines), line[2:]
            lines.append(line)

    def _query(self, question: str, timeout: float) -> tuple[str, str] | None:
        self._open()
        if self._process is None:
            return None
        if not self._ready:
            if self._answer(EYE_START_S) is None:
                return None
            self._ready = True
        try:
            self._process.stdin.write((question + "\n").encode("ascii"))
            self._process.stdin.flush()
        except (OSError, ValueError):
            self._shut()
            return None
        return self._answer(timeout)

    def _shut(self) -> None:
        process, self._process = self._process, None
        if process is None:
            return
        process.kill()
        process.wait(5)
        for pipe in (process.stdin, process.stdout):
            try:
                pipe.close()
            except OSError:
                pass


helper = Helper()


class Eye:
    """Dice qué hay en un punto de la pantalla justo antes de pulsar ahí.

    Vive lo que dura un ``screen.input``, con el ayudante de siempre: si no estaba abierto, arranca mientras la
    ventana viene al frente. Solo mira; a Muse no le llega lo que ve. Si una vez no contesta, ya no se le
    pregunta más en ese ``screen.input``: sin saber qué hay debajo no se pulsa.
    """

    def __init__(self) -> None:
        self._open = True
        helper.start()

    def _query(self, question: str, timeout: float) -> tuple[str, str] | None:
        answer = helper.ask(question, timeout) if self._open else None
        self._open = answer is not None
        return answer

    def focus(self, pid: int) -> str | None:
        """Huella local del control con foco. No devuelve su texto."""
        answer = self._query(f"focus,{pid}", 0.6)
        return answer[0] if answer and answer[1] == "seen" and answer[0] else None

    def under(self, x: int, y: int) -> list[Element] | None:
        """Lo que hay en ese píxel, de dentro afuera. None si no se pudo mirar."""
        answer = self._query(f"{x},{y}", EYE_ANSWER_S)
        return parse(answer[0])[0] if answer is not None and answer[1] == "seen" else None

    def close(self) -> None:
        self._open = False


def _run_script(handles: list[int]) -> str:
    began = time.monotonic()
    answer = helper.ask(f"read,{MAX_READ}," + ",".join(str(handle) for handle in handles), READ_TIMEOUT_S)
    if answer is not None:
        if answer[1] == "failed":
            raise ReadError("the window reader failed")
        return answer[0] + "\n#\t" + answer[1]
    if time.monotonic() - began >= READ_TIMEOUT_S:
        raise ReadError("reading the window took too long; use screen.capture for this one")
    try:        # el ayudante no está: se lee con uno nuevo, solo para esto
        done = subprocess.run(
            _command("-Handles", ",".join(str(handle) for handle in handles), "-MaxElements", str(MAX_READ)),
            capture_output=True, timeout=READ_TIMEOUT_S, env=_environment(), stdin=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except subprocess.TimeoutExpired:
        raise ReadError("reading the window took too long; use screen.capture for this one") from None
    except OSError as exc:
        raise ReadError(f"could not start the window reader ({type(exc).__name__})") from None
    if done.returncode != 0:
        problem = done.stderr.decode("utf-8", "replace").strip().splitlines()
        raise ReadError("the window reader failed" + (f": {problem[0][:200]}" if problem else ""))
    return done.stdout.decode("utf-8", "replace")


def _in_front(desktop: Desktop) -> int:
    """La ventana que el dueño tiene delante, sin contar las de Muse.

    Quien habla con Muse desde esta app tiene delante la app (o su ventana de
    permiso, que se está cerrando): "la de delante" es la que hay justo detrás.
    """
    front = desktop.foreground()
    if front.handle and not own(front):
        return front.handle
    for handle in desktop.open_windows():
        if not desktop.minimized(handle) and not own(desktop.info(handle)):
            return handle
    return 0


def _aim(window: str | int | None, desktop: Desktop) -> tuple[int, str, dict, list[int]]:
    """Qué ventana se va a leer: su número, su título, dónde está, y ella con sus menús abiertos."""
    with screen._RealPixels():
        if window:
            try:
                handle = window if isinstance(window, int) else desktop.find(window)
            except desktop_input.InputError as exc:
                raise ReadError(str(exc)) from None
            if not handle:
                raise ReadError(f"no open window has {window!r} in its title")
            if own(desktop.info(handle)):
                raise ReadError("that is the Muse app's own window, where the owner decides what you may do; "
                                "you cannot read it or act on it. `device.help` says what the app has")
        else:
            handle = _in_front(desktop)
            if not handle:
                raise ReadError("no window is in front right now; name one with `window`")
        if desktop_input.blocked(desktop.info(handle)):
            raise ReadError(desktop_input.BLOCKED)
        if desktop.minimized(handle):
            raise Minimized(f"that window is minimized. {screen.Minimized.HOW}")
        title = desktop.info(handle).title
        left, top, right, bottom = desktop.rect(handle)
        # Después de una acción directa solo se comprueba la ventana de destino.
        handles = [handle]
        if not isinstance(window, int):
            handles.extend(h for h in desktop.family(handle) if not desktop_input.blocked(desktop.info(h)))
    return handle, title, {"x": left, "y": top, "width": right - left, "height": bottom - top}, handles


def page(window: str | None, wait: float, desktop: Desktop | None, run) -> Page:
    """El texto entero de una ventana. ``run`` lanza el lector: (orden, segundos) -> salida, código, si agotó el tiempo."""
    desktop = desktop or Desktop()
    handle, title, _, handles = _aim(window, desktop)
    pid = desktop.info(handle).pid
    output, code, late = run(
        _command("-Page", "-Handles", ",".join(str(handle) for handle in handles), "-WaitMs", str(int(wait * 1000))),
        READ_TIMEOUT_S + wait)
    if late:
        raise ReadError("reading the window took too long; use screen.capture for this one")
    text, _, end = output.decode("utf-8", "replace").replace("\r\n", "\n").rstrip("\n").rpartition("\n")
    fields = end.split("\t")
    if code != 0 or len(fields) != 4 or fields[0] != "#":
        raise ReadError("the window reader failed")
    info = desktop.info(handle)
    forget_pages()      # la pestaña pudo cambiar mientras se leía: se mira otra vez, sin lo recordado
    if desktop_input.blocked(info) or (info.pid and info.pid != pid):
        raise ReadError("window changed or blocked during reading")
    return Page(title, text, fields[1] == "cut", fields[2], handle, fields[3])


def read(window: str | int | None = None, desktop: Desktop | None = None, run=_run_script) -> Reading:
    """Lee la ventana cuyo título contiene ``window``, o la que el dueño tiene delante."""
    desktop = desktop or Desktop()
    handle, title, area, handles = _aim(window, desktop)
    pid = desktop.info(handle).pid
    elements, cut = parse(run(handles))
    if len(elements) < FEW:
        # Los programas hechos con un navegador no cuentan nada hasta que alguien pregunta: se pregunta otra vez.
        time.sleep(0.6)
        again, again_cut = parse(run(handles))
        if len(again) > len(elements):
            elements, cut = again, again_cut
    info = desktop.info(handle)
    forget_pages()      # la pestaña pudo cambiar mientras se leía: se mira otra vez, sin lo recordado
    if pid != info.pid or desktop_input.blocked(info):
        raise ReadError("window changed or blocked during reading")
    return Reading(handle, title, area, tuple(elements), cut, pid)

