"""Leer el texto de un documento del disco: Word, Excel, PowerPoint o PDF (``file.doc``).

``file.text`` lee archivos de texto; un .docx o un .xlsx son para él bytes sin sentido, y Muse tenía que
apañarse con comandos. Aquí el motor saca el texto él mismo:

- **Es leer un archivo.** Va con el permiso de leer archivos y pasa por lo mismo que ``file.text``: carpetas
  cerradas, apps excluidas, gestores de contraseñas, lo que es de la propia app y los permisos de cada proyecto.
- **Word, Excel y PowerPoint** (.docx, .xlsx, .pptx y sus variantes con macros) son un zip con XML dentro:
  se leen con lo que trae Python, sin abrir Office y sin ejecutar nada del documento (ni macros ni enlaces).
- **Un PDF no trae su texto de una forma que Windows sepa dar**, así que cada página se dibuja y se lee con
  el reconocimiento de texto de Windows (``data/read_pdf.ps1``). Sirve también para los escaneados, pero es
  una lectura óptica: un número puede salir mal, y eso se le dice a Muse.
- **Por partes.** Un documento son partes (trozos de un Word, hojas de un Excel, diapositivas, páginas de
  un PDF); cada respuesta trae las que caben desde ``part`` y dice cuál pedir después.

Lo que no se lee: los formatos antiguos (.doc, .xls, .ppt), los protegidos con contraseña y OpenDocument.
"""

from __future__ import annotations

import datetime
import io
import json
import logging
import os
import re
import zipfile
from pathlib import Path
from typing import Callable
from xml.etree import ElementTree

from musewin import elevated

log = logging.getLogger(__name__)

COMMAND = "file.doc"
SCRIPT = Path(__file__).with_name("data") / "read_pdf.ps1"
MAX_FILE_BYTES = 200 * 1024 * 1024
MAX_PART_BYTES = 48 * 1024 * 1024       # lo más que ocupa, ya descomprimida, una pieza del zip que se abre
MAX_ZIP_ENTRIES = 20_000
MAX_TEXT_CHARS = 60_000                 # por respuesta
MAX_PARTS = 100_000
MAX_ROW = 1_048_576                     # las filas que admite Excel
MAX_ROWS_SHOWN = 2000                   # filas de una hoja por respuesta
MAX_COLUMNS = 60
MAX_CELL_CHARS = 500
WORD_PART_CHARS = 40_000                # un Word no tiene páginas dentro: se parte en trozos de este tamaño
PDF_PAGES = 5                           # páginas de un PDF que se leen de una vez
PDF_SIDE = 2600                         # píxeles del lado largo al dibujar la página para leerla
READ_TIMEOUT_S = 90.0
CHANGED = ("nothing returned: the file changed while it was being read, so it is no longer the one the owner accepted. "
           "Call it again to ask them")
OCR_NOTE = ("Read from the page's picture with Windows' text recognition, not from the PDF's own text: a digit or "
            "an accent can come out wrong, and columns or tables may be out of order. Before you rely on a figure, "
            "look at that page with file.view.")

SPEC = {
    "description": (
        "Read the text of a document on the owner's PC: Word (.docx), Excel (.xlsx), PowerPoint (.pptx) or a "
        "PDF. Nothing in the document runs: no macros, no links. A document comes in parts: a Word file in "
        "pieces of text, a workbook one sheet per part (rows as lines, cells separated by tabs, each line "
        "starting with its row number), a presentation one slide per part, a PDF one page per part. Each "
        "answer brings the parts that fit from `part` on and says which one to ask for next. A PDF is read "
        "with Windows' text recognition, so it works on scans too but can misread a digit: for a figure that "
        "matters, look at the page with file.view. For plain text files use file.text."
    ),
    "required": {"path": {"type": "string", "description": "Absolute Windows path of the document."}},
    "optional": {
        "part": {"type": "integer", "description": "Which part to start at, from 1: the page of a PDF, the sheet of a workbook, the slide, or the piece of a Word file. Default 1."},
        "row": {"type": "integer", "description": "Only for a workbook: the first row of that sheet to return, from 1. Default 1."},
    },
}

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"      # los Office antiguos, y los modernos cifrados con contraseña
_HEADING = re.compile(r"(?i)^(?:heading|t[ií]?tulo|titre|berschrift|titolo)\s*([1-6])$")
# Formatos de número de Excel que son fechas u horas, de los que vienen de fábrica.
_DATE_FORMATS = frozenset({*range(14, 23), *range(27, 37), *range(45, 48), *range(50, 59)})
_TIME_ONLY = frozenset({18, 19, 20, 21, 45, 46, 47})


class Problem(Exception):
    """Algo que decirle a Muse en vez del texto."""


def _whole(params: dict, name: str, high: int) -> int:
    value = params.get(name)
    if value is None:
        return 1
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= high:
        raise Problem(f"{name} must be a whole number, from 1")
    return value


def part_of(params: dict) -> int:
    return _whole(params, "part", MAX_PARTS)


def row_of(params: dict) -> int:
    return _whole(params, "row", MAX_ROW)


def objection(params: object) -> str | None:
    """Lo que está mal en la petición, antes de preguntar al dueño."""
    if not isinstance(params, dict):
        return "parameters must be an object"
    path = params.get("path")
    if not isinstance(path, str) or not os.path.isabs(path):
        return "path must be an absolute Windows path"
    try:
        part_of(params)
        row_of(params)
    except Problem as exc:
        return str(exc)
    return None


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
        raise Problem("Windows does not let this PC open that file (if it is open in Office, close it there or try again)") from None
    except OSError as exc:
        raise Problem(f"that file could not be opened ({type(exc).__name__})") from None
    if len(data) > MAX_FILE_BYTES:
        raise Problem(f"that file is over {MAX_FILE_BYTES // (1024 * 1024)} MB, too big to read here")
    if not data:
        raise Problem("that file is empty")
    return data


# ---------------------------------------------------------------------------------------------------------------
# El zip de Office


class _Package:
    """Un documento de Office abierto: piezas XML dentro de un zip, leídas con límite."""

    def __init__(self, data: bytes) -> None:
        try:
            self._zip = zipfile.ZipFile(io.BytesIO(data))
            self._names = {info.filename: info for info in self._zip.infolist()}
        except (zipfile.BadZipFile, ValueError, OSError, NotImplementedError):
            raise Problem("that file is damaged: it is not a document Office could open either") from None
        if len(self._names) > MAX_ZIP_ENTRIES:
            raise Problem("that file has too many pieces inside to be a normal document")

    def has(self, name: str) -> bool:
        return name in self._names

    def xml(self, name: str):
        """La raíz de una pieza. Sin DTD ni entidades: un documento de Office no las lleva."""
        return ElementTree.fromstring(self._bytes(name))

    def stream(self, name: str):
        return io.BytesIO(self._bytes(name))

    def _bytes(self, name: str) -> bytes:
        info = self._names.get(name)
        if info is None:
            raise Problem("that document is missing a piece it should have; it may be damaged")
        if info.file_size > MAX_PART_BYTES:
            raise Problem(f"a piece of that document is over {MAX_PART_BYTES // (1024 * 1024)} MB once unpacked, too big to read here")
        try:
            with self._zip.open(info) as piece:
                data = piece.read(MAX_PART_BYTES + 1)
        except (zipfile.BadZipFile, RuntimeError, OSError, EOFError, NotImplementedError, ValueError) as exc:
            # RuntimeError: una pieza cifrada con la contraseña del zip.
            raise Problem(f"a piece of that document could not be unpacked ({type(exc).__name__})") from None
        if len(data) > MAX_PART_BYTES:
            raise Problem("a piece of that document is bigger than it says; it is not read")
        head = data[:256]
        if head[:2] in (b"\xff\xfe", b"\xfe\xff") or b"\x00" in head or b"<!DOCTYPE" in data or b"<!ENTITY" in data:
            raise Problem("that document is written in a way Office does not use; it is not read")
        return data

    def relations(self, name: str) -> dict[str, str]:
        """De una pieza, a qué otra pieza apunta cada identificador (solo las de dentro del documento)."""
        folder, _, leaf = name.rpartition("/")
        rels = f"{folder}/_rels/{leaf}.rels" if folder else f"_rels/{leaf}.rels"
        if not self.has(rels):
            return {}
        found = {}
        for relation in self.xml(rels).iter(f"{_REL}Relationship"):
            if relation.get("TargetMode") == "External":
                continue        # un enlace a otro sitio: no se sigue
            target = relation.get("Target") or ""
            joined = target.lstrip("/") if target.startswith("/") else os.path.normpath(f"{folder}/{target}").replace("\\", "/")
            if relation.get("Id") and not joined.startswith(".."):
                found[relation.get("Id")] = joined
        return found


def _parse(package: _Package, name: str):
    try:
        return package.xml(name)
    except ElementTree.ParseError:
        raise Problem("that document is damaged: one of its pieces cannot be read") from None


# ---------------------------------------------------------------------------------------------------------------
# Word


def _run_text(paragraph) -> str:
    out = []
    for node in paragraph.iter():
        tag = node.tag
        if tag == f"{_W}t":
            out.append(node.text or "")
        elif tag == f"{_W}tab":
            out.append("\t")
        elif tag in (f"{_W}br", f"{_W}cr"):
            out.append("\n")
        elif tag == f"{_W}noBreakHyphen":
            out.append("-")
    return "".join(out)


def _paragraph(node) -> str:
    text = _run_text(node).strip()
    if not text:
        return ""
    properties = node.find(f"{_W}pPr")
    if properties is not None:
        style = properties.find(f"{_W}pStyle")
        heading = _HEADING.match(style.get(f"{_W}val") or "") if style is not None else None
        if heading:
            return "#" * int(heading[1]) + " " + text
        if properties.find(f"{_W}numPr") is not None:
            return "- " + text
    return text


def _blocks(container) -> list[str]:
    """Los párrafos y las tablas de un cuerpo, en su orden. Una tabla, una fila por línea."""
    out = []
    for node in container:
        if node.tag == f"{_W}p":
            text = _paragraph(node)
            if text:
                out.append(text)
        elif node.tag == f"{_W}tbl":
            for row in node.iter(f"{_W}tr"):
                cells = [" ".join(" ".join(_run_text(p).split()) for p in cell.iter(f"{_W}p")).strip()
                         for cell in row.findall(f"{_W}tc")]
                if any(cells):
                    out.append(" | ".join(cells))
        elif node.tag == f"{_W}sdt":
            inner = node.find(f"{_W}sdtContent")
            if inner is not None:
                out += _blocks(inner)
    return out


def _word_parts(package: _Package) -> list[str]:
    body = _parse(package, "word/document.xml").find(f"{_W}body")
    blocks = _blocks(body) if body is not None else []
    for extra, label in (("word/footnotes.xml", "[Footnotes]"), ("word/endnotes.xml", "[Endnotes]"),
                         ("word/comments.xml", "[Comments]")):
        if package.has(extra):
            notes = [text for note in _parse(package, extra) for text in _blocks(note)]
            if notes:
                blocks += [label] + notes
    parts, current, size = [], [], 0
    for block in blocks:
        # Un párrafo enorme se parte él también.
        for piece in (block[i:i + WORD_PART_CHARS] for i in range(0, len(block), WORD_PART_CHARS)):
            if current and size + len(piece) > WORD_PART_CHARS:
                parts.append("\n".join(current))
                current, size = [], 0
            current.append(piece)
            size += len(piece) + 1
    if current:
        parts.append("\n".join(current))
    return parts


# ---------------------------------------------------------------------------------------------------------------
# PowerPoint


def _shape_lines(root) -> list[str]:
    lines = []

    def paragraphs(node) -> list[str]:
        found = []
        for paragraph in node.iter(f"{_A}p"):
            text = "".join((run.text or "") if run.tag == f"{_A}t" else "\n" if run.tag == f"{_A}br" else ""
                           for run in paragraph.iter()).strip()
            if text:
                found.append(text)
        return found

    def walk(node) -> None:
        for child in node:
            if child.tag == f"{_A}tbl":
                for row in child.iter(f"{_A}tr"):
                    cells = [" ".join(" ".join(text.split()) for text in paragraphs(cell)) for cell in row.findall(f"{_A}tc")]
                    if any(cells):
                        lines.append(" | ".join(cells))
            elif child.tag == f"{_P}txBody" or child.tag == f"{_A}txBody":
                lines.extend(paragraphs(child))
            else:
                walk(child)

    walk(root)
    return lines


def _slide_parts(package: _Package) -> list[str]:
    deck = _parse(package, "ppt/presentation.xml")
    targets = package.relations("ppt/presentation.xml")
    slides = [targets[slide.get(f"{_R}id")] for slide in deck.iter(f"{_P}sldId") if slide.get(f"{_R}id") in targets]
    parts = []
    for number, name in enumerate(slides, 1):
        if not package.has(name):
            parts.append(f"--- Slide {number} ---\n(this slide is missing from the file)")
            continue
        lines = _shape_lines(_parse(package, name))
        notes = next((target for target in package.relations(name).values() if "notesSlide" in target), None)
        if notes and package.has(notes):
            said = [line for line in _shape_lines(_parse(package, notes)) if not line.isdigit()]
            if said:
                lines += ["[Notes]"] + said
        parts.append(f"--- Slide {number} ---\n" + ("\n".join(lines) if lines else "(no text on this slide)"))
    return parts


# ---------------------------------------------------------------------------------------------------------------
# Excel


def _is_date_format(code: str) -> bool:
    """Si un formato de número propio es de fecha u hora: lleva d, m, y, h o s fuera de comillas y corchetes."""
    bare = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", code)
    # «mm:ss.0» lleva un cero y es una hora; «0.00 m» lleva una m y es un número.
    return bool(re.search(r"[dyhs]", bare, re.I) or (re.search(r"m", bare, re.I) and not re.search(r"[0#?]", bare)))


def _time_only(code: str) -> bool:
    bare = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", code).lower()
    return not re.search(r"[dy]", bare)


def _date_styles(package: _Package) -> dict[int, bool]:
    """De cada estilo de celda que es fecha u hora, si es solo hora."""
    if not package.has("xl/styles.xml"):
        return {}
    root = _parse(package, "xl/styles.xml")
    custom = {}
    for fmt in root.iter(f"{_S}numFmt"):
        try:
            custom[int(fmt.get("numFmtId"))] = fmt.get("formatCode") or ""
        except (TypeError, ValueError):
            continue
    found = {}
    formats = root.find(f"{_S}cellXfs")
    for index, style in enumerate(formats if formats is not None else ()):
        try:
            number = int(style.get("numFmtId") or 0)
        except ValueError:
            continue
        if number in custom:
            if _is_date_format(custom[number]):
                found[index] = _time_only(custom[number])
        elif number in _DATE_FORMATS:
            found[index] = number in _TIME_ONLY
    return found


def _date_text(serial: float, time_only: bool, from_1904: bool) -> str | None:
    """Un número de Excel escrito como fecha. Excel cuenta los días desde 1900 (con un 29 de febrero de más)."""
    if not -1 < serial < 2_958_466:
        return None
    try:
        if time_only and 0 <= serial < 1:
            seconds = round(serial * 86400)
            return f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"
        base = datetime.datetime(1904, 1, 1) if from_1904 else datetime.datetime(1899, 12, 30)
        if not from_1904 and serial < 60:
            serial += 1         # antes del 1 de marzo de 1900 el calendario de Excel va un día adelantado
        moment = base + datetime.timedelta(days=serial)
        moment = (moment + datetime.timedelta(microseconds=500_000)).replace(microsecond=0)
        return moment.date().isoformat() if moment.time() == datetime.time() else moment.isoformat(sep=" ")
    except (OverflowError, ValueError):
        return None


def _column(reference: str) -> int:
    """La columna de «BC12», desde 0; -1 si no se entiende."""
    number = 0
    for letter in reference:
        if not letter.isalpha():
            break
        number = number * 26 + (ord(letter.upper()) - 64)
        if number > 16_384:
            return -1
    return number - 1


def _letters(column: int) -> str:
    name = ""
    column += 1
    while column:
        column, rest = divmod(column - 1, 26)
        name = chr(65 + rest) + name
    return name


def _shared_strings(package: _Package) -> list[str]:
    if not package.has("xl/sharedStrings.xml"):
        return []
    found = []
    try:
        for _, node in ElementTree.iterparse(package.stream("xl/sharedStrings.xml")):
            if node.tag == f"{_S}si":
                # Lo fonético (rPh) es cómo se pronuncia, no lo escrito.
                for phonetic in node.findall(f"{_S}rPh"):
                    node.remove(phonetic)
                found.append("".join(text.text or "" for text in node.iter(f"{_S}t")))
                node.clear()
    except ElementTree.ParseError:
        raise Problem("that workbook is damaged: its texts cannot be read") from None
    return found


def _cell_text(cell, strings: list[str], dates: dict[int, bool], from_1904: bool) -> str:
    kind = cell.get("t") or "n"
    value = cell.find(f"{_S}v")
    raw = value.text if value is not None and value.text is not None else ""
    if kind == "s":
        try:
            raw = strings[int(raw)]
        except (ValueError, IndexError):
            raw = ""
    elif kind == "inlineStr":
        inline = cell.find(f"{_S}is")
        raw = "".join(text.text or "" for text in inline.iter(f"{_S}t")) if inline is not None else ""
    elif kind == "b":
        raw = "TRUE" if raw == "1" else "FALSE" if raw == "0" else raw
    elif kind == "n" and raw:
        try:
            style = int(cell.get("s") or 0)
        except ValueError:
            style = 0
        if style in dates:
            try:
                raw = _date_text(float(raw), dates[style], from_1904) or raw
            except ValueError:
                pass
        elif re.fullmatch(r"-?\d+\.\d{10,}", raw):
            raw = repr(round(float(raw), 10))       # 0.30000000000000004 es 0.3
    if not raw:
        formula = cell.find(f"{_S}f")
        raw = "=" + formula.text if formula is not None and formula.text else ""
    raw = " ".join(raw.split())
    return raw[:MAX_CELL_CHARS] + "…" if len(raw) > MAX_CELL_CHARS else raw


def _sheets(package: _Package) -> tuple[list[tuple[str, str]], bool]:
    """Las hojas, en el orden de las pestañas: (nombre, pieza). Y si el libro cuenta las fechas desde 1904."""
    book = _parse(package, "xl/workbook.xml")
    targets = package.relations("xl/workbook.xml")
    found = []
    for sheet in book.iter(f"{_S}sheet"):
        target = targets.get(sheet.get(f"{_R}id") or "")
        if target and package.has(target) and "worksheets/" in target:
            name = " ".join((sheet.get("name") or "").split())[:80] or f"Sheet{len(found) + 1}"
            found.append((name + (" (hidden)" if sheet.get("state") in ("hidden", "veryHidden") else ""), target))
    properties = book.find(f"{_S}workbookPr")
    return found, properties is not None and properties.get("date1904") in ("1", "true")


def _sheet_rows(package: _Package, name: str, strings: list[str], dates: dict[int, bool], from_1904: bool,
                first: int, room: int) -> tuple[list[str], int, int | None, bool]:
    """Las filas con algo, desde ``first``: (líneas, columnas usadas, fila por la que seguir o None, si se cortaron columnas)."""
    lines, used, wide, size = [], 0, False, 0
    try:
        for _, node in ElementTree.iterparse(package.stream(name)):
            if node.tag != f"{_S}row":
                continue
            try:
                number = int(node.get("r") or 0)
            except ValueError:
                number = 0
            if number >= first:
                cells, position = {}, 0
                for cell in node.findall(f"{_S}c"):
                    column = _column(cell.get("r") or "") if cell.get("r") else position
                    position = column + 1
                    if column < 0:
                        continue
                    text = _cell_text(cell, strings, dates, from_1904)
                    if text:
                        if column >= MAX_COLUMNS:
                            wide = True
                        else:
                            cells[column] = text
                if cells:
                    line = f"{number}\t" + "\t".join(cells.get(column, "") for column in range(max(cells) + 1))
                    if lines and (len(lines) >= MAX_ROWS_SHOWN or size + len(line) > room):
                        return lines, used, number, wide
                    lines.append(line)
                    size += len(line) + 1
                    used = max(used, max(cells) + 1)
            node.clear()
    except ElementTree.ParseError:
        raise Problem("that workbook is damaged: one of its sheets cannot be read") from None
    return lines, used, None, wide


def _excel(package: _Package, part: int, row: int) -> dict:
    sheets, from_1904 = _sheets(package)
    if not sheets:
        raise Problem("that workbook has no sheets with cells (a chart sheet is a picture: look at it another way)")
    if part > len(sheets):
        raise Problem(f"there is no sheet {part}: that workbook has {len(sheets)} ({', '.join(name for name, _ in sheets[:30])})")
    strings, dates = _shared_strings(package), _date_styles(package)
    name, piece = sheets[part - 1]
    lines, used, more, wide = _sheet_rows(package, piece, strings, dates, from_1904, row, MAX_TEXT_CHARS)
    result = {"kind": "excel", "part": part, "parts": len(sheets), "sheet": name,
              "sheets": [sheet for sheet, _ in sheets[:200]]}
    if lines:
        result["text"] = "row\t" + "\t".join(_letters(column) for column in range(used)) + "\n" + "\n".join(lines)
    else:
        result["text"] = ""
        result["note"] = "this sheet has no cells with anything in them" if row == 1 else f"this sheet has nothing from row {row} on"
    if more is not None:
        result["next"] = {"part": part, "row": more}
    elif part < len(sheets):
        result["next"] = {"part": part + 1}
    if wide:
        result["cut"] = f"columns after {_letters(MAX_COLUMNS - 1)} are not shown"
    return result


# ---------------------------------------------------------------------------------------------------------------
# PDF

# Lo que ejecuta el script: (argv, entrada, segundos) -> (salida, errores, código, si agotó el tiempo).
Run = Callable[[list, bytes, float], tuple[bytes, bytes, int, bool]]


def command(first: int, count: int) -> list[str]:
    return [elevated.windows_powershell(), "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
            "-File", str(SCRIPT), "-First", str(first), "-Count", str(count), "-Side", str(PDF_SIDE)]


def _pdf(data: bytes, part: int, run: Run) -> dict:
    out, err, code, late = run(command(part, PDF_PAGES), data, READ_TIMEOUT_S)
    said = err.decode("utf-8", "replace").strip()
    if late:
        raise Problem("it took too long to read those pages; try again, or look at one page with file.view")
    if code == 4:
        pages = re.search(r"pages=(\d+)", said)
        count = int(pages[1]) if pages else 1
        raise Problem(f"there is no page {part}: that PDF has {count} page{'s' if count != 1 else ''}")
    if code == 3:
        raise Problem("that PDF is protected with a password, so this PC cannot open it")
    if code == 2:
        raise Problem("that PDF could not be opened; it may be damaged")
    if code == 6:
        raise Problem("Windows has no text recognition installed for the owner's languages, so this PC cannot read a "
                      "PDF's text. Look at its pages with file.view instead")
    if code:
        log.warning("file.doc: the reading script ended with code %d (%d bytes of error text)", code, len(said))
        raise Problem(f"Windows could not read that PDF (code {code})")
    try:
        told = json.loads(out.decode("utf-8", "replace").strip().splitlines()[-1])
        pages = int(told["pages"])
        read_pages = [(int(page["page"]), str(page["text"])) for page in told["read"]]
    except (ValueError, KeyError, IndexError, TypeError):
        log.warning("file.doc: the reading script answered something else (%d bytes)", len(out))
        raise Problem("Windows could not read that PDF") from None
    texts = [f"--- Page {number} ---\n" + (text.strip() or "(no text was recognised on this page: it may be a picture; look at it with file.view)")
             for number, text in read_pages if part <= number <= pages]
    if not texts:
        raise Problem("Windows could not read that PDF")
    result = _packed("pdf", texts, part, pages, offset=part)
    result["note"] = OCR_NOTE
    return result


# ---------------------------------------------------------------------------------------------------------------


def _packed(kind: str, parts: list[str], start: int, total: int, offset: int = 1) -> dict:
    """Las partes que caben desde ``start`` (la primera va siempre, cortada si hace falta) y cuál pedir después.

    ``parts`` empieza en la parte ``offset`` del documento: de un PDF solo se tienen las páginas leídas.
    """
    chosen, size, cut = [], 0, False
    first = start
    index = first - offset
    while index < len(parts):
        text = parts[index]
        if chosen and size + len(text) > MAX_TEXT_CHARS:
            break
        if len(text) > MAX_TEXT_CHARS:
            text, cut = text[:MAX_TEXT_CHARS], True
        chosen.append(text)
        size += len(text) + 2
        index += 1
    last = offset + index - 1
    result = {"kind": kind, "part": first, "parts": total, "through": last, "text": "\n\n".join(chosen)}
    if last < total:
        result["next"] = {"part": last + 1}
    if cut:
        result["cut"] = f"part {last} is longer than fits in one answer and was cut"
    return result


def extract(data: bytes, part: int, row: int, run: Run) -> dict:
    """El texto de un documento, por partes. ``Problem`` si no es algo que se sepa leer."""
    if b"%PDF-" in data[:1024]:
        return _pdf(data, part, run)
    if data.startswith(_OLE):
        raise Problem("that is an old Office file (.doc, .xls, .ppt) or one protected with a password: this PC only reads "
                      ".docx, .xlsx, .pptx and PDF. The owner can save it in the new format from Office")
    if not data.startswith(b"PK"):
        raise Problem("that is not a Word, Excel, PowerPoint or PDF document. For a text file use file.text; for a picture, file.view")
    package = _Package(data)
    if package.has("xl/workbook.xml"):
        return _excel(package, part, row)
    if package.has("word/document.xml"):
        kind, parts = "word", _word_parts(package)
    elif package.has("ppt/presentation.xml"):
        kind, parts = "powerpoint", _slide_parts(package)
    elif package.has("content.xml") or package.has("mimetype"):
        raise Problem("that is an OpenDocument file (.odt, .ods, .odp): this PC only reads .docx, .xlsx, .pptx and PDF")
    else:
        raise Problem("that is a zip, not a Word, Excel or PowerPoint document")
    if not parts:
        return {"kind": kind, "part": 1, "parts": 0, "through": 0, "text": "", "note": "this document has no text in it"}
    if part > len(parts):
        unit = "slide" if kind == "powerpoint" else "part"
        raise Problem(f"there is no {unit} {part}: that document has {len(parts)}")
    return _packed(kind, parts, part, len(parts))
