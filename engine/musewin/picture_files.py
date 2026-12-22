"""Enseñarle a Muse una imagen del disco, o una página de un PDF (``file.view``).

Muse ve fotos de la pantalla, pero un archivo de imagen era para él solo un nombre: para mirarlo, el dueño
tenía que subirlo a mano al chat. Con ``file.view`` el PC le manda esa imagen por el mismo camino que una
captura, así que el dueño también la ve en su chat.

- **Es leer un archivo.** Va con el permiso de leer archivos y pasa por lo mismo que ``file.text``: carpetas
  cerradas, apps excluidas, gestores de contraseñas, lo que es de la propia app y los permisos de cada proyecto.
- **El motor lee el archivo y un script lo dibuja** (``data/view_picture.ps1``), con lo que trae Windows: sus
  códecs de imagen y su lector de PDF. El script recibe los bytes, no la ruta, y no escribe nada en disco.
- **Lo que sale es otra foto:** reducida a ``MAX_SIDE`` píxeles de lado, sobre blanco y en JPEG de menos de
  2 MiB, que es lo que admite Muse. Al dibujarla de nuevo no lleva lo que el archivo guardaba dentro (dónde
  y con qué se hizo la foto).
- **La letra pequeña se pide por partes:** ``area`` recorta antes de reducir, en tantos por ciento.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from musewin import elevated

log = logging.getLogger(__name__)

COMMAND = "file.view"
SCRIPT = Path(__file__).with_name("data") / "view_picture.ps1"
MAX_FILE_BYTES = 200 * 1024 * 1024
MAX_SIDE = 2000                 # con menos, la letra de una hoja escaneada no se lee
MAX_BYTES = 1_900_000           # Muse admite 2 MiB por imagen
MAX_PAGE = 100_000
MIN_AREA = 1.0                  # un recorte de menos del 1 % del lado no enseña nada
DRAW_TIMEOUT_S = 40.0
MAX_NOTE_CHARS = 500
_SIDES = ("left", "top", "right", "bottom")
CHANGED = ("nothing sent: the file changed while it was being drawn, so it is no longer the one the owner accepted. "
           "Call it again to ask them")

# En qué chat aparece una foto: el PC no sabe desde cuál se le pide, solo Muse.
CHAT = {"type": "string", "description": (
    "The id of the side chat you are in, so the picture arrives there and only there. Always pass it when you are "
    "in a side chat: without it the picture goes to the owner's main chat. Omit it only in the main chat.")}

SPEC = {
    "description": (
        "Look at a picture file on the owner's PC, or at one page of a PDF: a photo, a scan, a design, a "
        "chart. The picture does not come in this result: it arrives right after as an image message from "
        "this device, with your note, and the owner sees it in their chat too. It is redrawn at most 2000 "
        "pixels on its long side, so for small print look at a part of it with `area`. The result gives its "
        "size and, for a PDF, how many pages there are. To read what a file says use file.text (code, notes) "
        "or file.doc (Word, Excel, PowerPoint, the text of a PDF): this is for what has to be looked at."
    ),
    "required": {"path": {"type": "string", "description": "Absolute Windows path of the picture or the PDF."}},
    "optional": {
        "page": {"type": "integer", "description": "Which page of a PDF (or frame of a TIFF or GIF), from 1. Default 1."},
        "area": {"type": "object", "description": (
            "Only that part, enlarged: left, top, right and bottom as percentages of the page, each 0 to 100. "
            "For example {\"top\": 0, \"bottom\": 30} is the upper third. Sides left out mean the whole side.")},
        "note": {"type": "string", "description": "What you want to look for in the picture. It comes back with it, so you can continue from there."},
        "session_id": CHAT,
    },
}


class Problem(Exception):
    """Algo que decirle a Muse en vez de enseñarle la imagen."""


@dataclass(frozen=True)
class Picture:
    image: bytes
    width: int
    height: int
    full_width: int
    full_height: int
    pages: int
    pdf: bool
    mime: str = "image/jpeg"


def page_of(params: dict) -> int:
    page = params.get("page")
    if page is None:
        return 1
    if isinstance(page, bool) or not isinstance(page, int) or not 1 <= page <= MAX_PAGE:
        raise Problem("page must be a whole number, from 1")
    return page


def area_of(params: dict) -> tuple[float, float, float, float] | None:
    """El recorte pedido, en tantos por ciento, o None si es la imagen entera."""
    area = params.get("area")
    if area is None:
        return None
    if not isinstance(area, dict) or set(area) - set(_SIDES):
        raise Problem("area takes left, top, right and bottom, each a percentage from 0 to 100")
    sides = {"left": 0.0, "top": 0.0, "right": 100.0, "bottom": 100.0}
    for name, value in area.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 100:
            raise Problem(f"area.{name} must be a percentage from 0 to 100")
        sides[name] = float(value)
    if sides["right"] - sides["left"] < MIN_AREA or sides["bottom"] - sides["top"] < MIN_AREA:
        raise Problem("that area is empty: right must be more than left and bottom more than top")
    whole = (0.0, 0.0, 100.0, 100.0)
    found = tuple(sides[name] for name in _SIDES)
    return None if found == whole else found


def objection(params: object) -> str | None:
    """Lo que está mal en la petición, antes de preguntar al dueño."""
    if not isinstance(params, dict):
        return "parameters must be an object"
    path = params.get("path")
    if not isinstance(path, str) or not os.path.isabs(path):
        return "path must be an absolute Windows path"
    for name in ("note", "session_id"):
        if params.get(name) is not None and not isinstance(params[name], str):
            return f"{name} must be text"
    try:
        page_of(params)
        area_of(params)
    except Problem as exc:
        return str(exc)
    return None


def note_of(params: dict) -> str:
    note = params.get("note")
    return " ".join(note.split())[:MAX_NOTE_CHARS] if isinstance(note, str) else ""


def _is_pdf(data: bytes) -> bool:
    # La marca puede ir tras unos bytes de relleno; la extensión no dice nada fiable.
    return b"%PDF-" in data[:1024]


def read(path: str) -> bytes:
    """El archivo entero, si es un archivo y cabe."""
    if os.path.isdir(path):
        raise Problem("that is a folder; file.glob lists what is in it")
    try:
        with open(path, "rb") as file:
            data = file.read(MAX_FILE_BYTES + 1)
    except FileNotFoundError:
        raise Problem("there is no file at that path") from None
    except PermissionError:
        raise Problem("Windows does not let this PC open that file") from None
    except OSError as exc:
        raise Problem(f"that file could not be opened ({type(exc).__name__})") from None
    if len(data) > MAX_FILE_BYTES:
        raise Problem(f"that file is over {MAX_FILE_BYTES // (1024 * 1024)} MB, too big to draw")
    if not data:
        raise Problem("that file is empty")
    return data


# Lo que ejecuta el script: (argv, entrada, segundos) -> (salida, errores, código, si agotó el tiempo).
Run = Callable[[list, bytes, float], tuple[bytes, bytes, int, bool]]


def command(pdf: bool, page: int, area: tuple[float, float, float, float] | None) -> list[str]:
    argv = [elevated.windows_powershell(), "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
            "-File", str(SCRIPT), "-Page", str(page), "-MaxSide", str(MAX_SIDE), "-MaxBytes", str(MAX_BYTES)]
    if pdf:
        argv.append("-Pdf")
    if area is not None:
        for name, value in zip(("-Left", "-Top", "-Right", "-Bottom"), area):
            argv += [name, f"{value:.4f}"]
    return argv


def draw(data: bytes, page: int, area: tuple[float, float, float, float] | None, run: Run) -> Picture:
    """La foto que se le manda a Muse. ``Problem`` si Windows no puede con ese archivo."""
    pdf = _is_pdf(data)
    out, err, code, late = run(command(pdf, page, area), data, DRAW_TIMEOUT_S)
    said = err.decode("utf-8", "replace").strip()
    if late:
        raise Problem("it took too long to draw; ask for a smaller part with `area`")
    if code == 4:
        pages = re.search(r"pages=(\d+)", said)
        count = int(pages[1]) if pages else 1
        raise Problem(f"there is no page {page}: that file has {count} page{'s' if count != 1 else ''}"
                      if count > 1 or page > 1 else "page must be 1 for that file")
    if code == 3:
        raise Problem("that PDF is protected with a password, so this PC cannot open it")
    if code == 5:
        raise Problem("that area is empty")
    if code == 2:
        raise Problem("that PDF could not be opened; it may be damaged" if pdf else
                      "that file is not a picture Windows can open (it opens JPEG, PNG, GIF, BMP, TIFF and WebP, "
                      "and HEIC when the PC has that codec). To read a text file use file.text")
    if code:
        log.warning("file.view: the drawing script ended with code %d (%d bytes of error text)", code, len(said))
        raise Problem(f"Windows could not draw that file (code {code})")
    try:
        told = json.loads(out.decode("utf-8", "replace").strip().splitlines()[-1])
        image = base64.b64decode(told["image"], validate=True)
        picture = Picture(image, int(told["width"]), int(told["height"]), int(told["full_width"]),
                          int(told["full_height"]), int(told["pages"]), pdf)
    except (ValueError, KeyError, IndexError, TypeError):
        log.warning("file.view: the drawing script answered something else (%d bytes)", len(out))
        raise Problem("Windows could not draw that file") from None
    if not image.startswith(b"\xff\xd8") or len(image) > 2 * 1024 * 1024:
        raise Problem("Windows could not draw that file small enough to send")
    return picture
