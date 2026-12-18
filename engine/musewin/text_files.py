"""Leer y buscar en los archivos del dueño como lo hace un agente de código.

``file.read`` del SDK entrega bytes en base64, 64 KiB cada vez y desde una
posición: sirve para copiar un archivo, no para leerlo. Aquí hay tres comandos
más que solo leen y se rigen por el mismo permiso ("Leer archivos"):

- ``file.text``: el texto tal cual, por líneas ("de la 200 a la 400").
- ``file.glob``: qué archivos hay, por patrón (``**/*.py``), los más recientes
  primero.
- ``file.grep``: en qué archivos y líneas aparece un texto o una expresión
  regular, con líneas de contexto.

Y uno que escribe, con el permiso de "Crear y modificar archivos":

- ``file.edit``: cambia un trozo de un archivo de texto (este texto por este
  otro) sin reescribirlo entero, conservando su codificación y sus finales
  de línea.

Todo con la biblioteca estándar. Cada respuesta tiene un tope de tamaño (lo
que Muse lee ocupa su memoria de trabajo) y las búsquedas, uno de tiempo: si
se corta, se dice, para que Muse afine la búsqueda en vez de creer que no hay
más.
"""

from __future__ import annotations

import codecs
import fnmatch
import glob as globbing
import base64
import hashlib
import os
import re
import shutil
import time
import tempfile
from pathlib import Path

from musewin import exclusions, folder_lock, own_files, vaults

# Lo pone el servicio: las carpetas de los proyectos que el dueño cerró a Muse (``project_access``).
closed = lambda: ()     # noqa: E731

MAX_TEXT_BYTES = 192 * 1024         # por respuesta: lo mismo que ya puede devolver system.run
DEFAULT_LINES = 2000
MAX_LINES = 20000
MAX_LINE_CHARS = 2000               # una línea más larga (un archivo minificado) se corta
COUNT_UP_TO_BYTES = 64 * 1024 * 1024    # en archivos mayores no se cuenta el total de líneas
SAMPLE_BYTES = 64 * 1024
DEFAULT_PATHS, MAX_PATHS = 200, 2000
DEFAULT_MATCHES, MAX_MATCHES = 100, 1000
MAX_CONTEXT = 10
MAX_GREP_FILE_BYTES = 8 * 1024 * 1024   # al buscar en una carpeta, los archivos mayores se saltan
GLOB_BUDGET_S = 15.0
MAX_EDIT_BYTES = 16 * 1024 * 1024
MAX_CREATE_BYTES = 2 * 1024 * 1024  # un archivo de texto escrito de una vez
# Va en la respuesta de cada cambio: es cuando Muse lo tiene delante, haya leído la ayuda o no.
CHECK = ("Not finished yet. Before you tell the owner it is done, look at the result the way they will: "
         "open it, run it or read it back, whatever this kind of work needs. Then say what you checked "
         "and what you could not. How: device.help with topic `checking`.")
MAX_EDITS = 50
EDIT_CONTEXT = 3                    # líneas que se devuelven alrededor de cada cambio
MAX_EDIT_SHOWN = 80
MAX_SHOWN_ROWS = 400                # líneas que ve el dueño al decidir, con barra para bajar
MAX_SHOWN_TEXT = 60_000             # y caracteres; lo que no cabe se avisa con un «sin ver»
UNSEEN = "sin ver"
GREP_BUDGET_S = 25.0
# Carpetas con miles de archivos que casi nunca son lo que se busca. Se entra si el patrón las nombra.
# AppData es donde los programas guardan lo suyo: cientos de miles de archivos que no son del dueño.
SKIPPED = frozenset({".git", "node_modules", "__pycache__", ".venv", "venv", ".mypy_cache", ".pytest_cache",
                     ".gradle", ".dart_tool", "appdata", "$recycle.bin", "system volume information"})


class Problem(Exception):
    """Algo que Muse pidió mal o que no se puede leer; el mensaje se le cuenta."""


def _folder(value: object, name: str = "path") -> str:
    if value is None or value == "":
        return str(Path.home())
    if not isinstance(value, str) or not os.path.isabs(value):
        raise Problem(f"{name} must be an absolute Windows path")
    return os.path.normpath(value)


def _whole(params: dict, name: str, default: int, low: int, high: int) -> int:
    value = params.get(name, default)
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise Problem(f"{name} must be a whole number from {low} to {high}")
    return value


def _flag(params: dict, name: str) -> bool:
    value = params.get(name, False)
    if not isinstance(value, bool):
        raise Problem(f"{name} must be true or false")
    return value


def encoding_of(path: str) -> str:
    """Cómo está escrito el archivo, o ``Problem`` si no es texto."""
    with open(path, "rb") as file:
        sample = file.read(SAMPLE_BYTES)
    for mark, name in ((codecs.BOM_UTF8, "utf-8-sig"), (codecs.BOM_UTF32_LE, "utf-32"),
                       (codecs.BOM_UTF32_BE, "utf-32"), (codecs.BOM_UTF16_LE, "utf-16"),
                       (codecs.BOM_UTF16_BE, "utf-16")):
        if sample.startswith(mark):
            return name
    if b"\0" in sample:
        raise Problem("this is not a text file; file.read gives its bytes")
    # La primera letra no ASCII puede estar muy lejos de la cabecera.
    # Limitar la validación previa en archivos grandes para no retrasar la primera página.
    decoder = codecs.getincrementaldecoder("utf-8")()
    try:
        with open(path, "rb") as file:
            remaining = COUNT_UP_TO_BYTES
            while remaining and (block := file.read(min(remaining, SAMPLE_BYTES))):
                decoder.decode(block)
                remaining -= len(block)
            if not file.read(1):
                decoder.decode(b"", final=True)
    except UnicodeDecodeError:
        return "cp1252"
    return "utf-8"


def _shown(line: str) -> str:
    line = line.rstrip("\r\n")
    if len(line) > MAX_LINE_CHARS:
        return f"{line[:MAX_LINE_CHARS]}… [line cut: {len(line)} characters]"
    return line


def read_text(params: dict) -> dict:
    """``file.text``: las líneas pedidas de un archivo de texto."""
    path = params.get("path")
    if not isinstance(path, str) or not os.path.isabs(path):
        raise Problem("path must be an absolute Windows path")
    if os.path.isdir(path):
        raise Problem("that is a folder; file.glob lists what is in it")
    start = _whole(params, "offset", 1, 1, 10 ** 9)
    limit = _whole(params, "limit", DEFAULT_LINES, 1, MAX_LINES)
    numbers = _flag(params, "numbers")
    size = os.path.getsize(path)
    encoding = encoding_of(path)
    lines: list[str] = []
    used = 0
    last = start - 1
    count = 0
    lossy = False
    more = False            # quedan líneas después de las que se devuelven
    counted = True          # se llegó al final, así que se sabe cuántas hay
    with open(path, encoding=encoding, errors="replace", newline=None) as file:
        for count, raw in enumerate(file, 1):
            if count < start:
                continue
            if not more:
                if "\ufffd" in raw:
                    lossy = True
                line = f"{count}\t{_shown(raw)}" if numbers else _shown(raw)
                cost = len(line.encode("utf-8")) + 1
                if len(lines) < limit and (used + cost <= MAX_TEXT_BYTES or not lines):
                    lines.append(line)
                    used += cost
                    last = count
                    continue
                more = True
            if size > COUNT_UP_TO_BYTES:
                counted = False
                break
    result = {"path": path, "size": size, "encoding": encoding, "total_lines": count if counted else None,
              "from": start if lines else None, "to": last if lines else None, "eof": not more,
              "text": "\n".join(lines)}
    if lossy:
        result["note"] = "Replacement characters detected. Verify the encoding with file.read before editing."
    if more:
        result["next_offset"] = last + 1
    if not lines and count:
        result["note"] = f"offset {start} is past the end: the file has {count} lines"
    return result


def _pruned(names: list[str], wanted: str) -> list[str]:
    return [name for name in names if name.lower() not in SKIPPED or name.lower() in wanted]


def _split_pattern(pattern: str, folder: str) -> tuple[str, str]:
    """Las carpetas fijas con las que empieza un patrón pasan a ser dónde se busca: no se recorre el resto."""
    pattern = pattern.replace("\\", "/")
    absolute = os.path.isabs(pattern)
    parts = (pattern if absolute else pattern.lstrip("/")).split("/")
    fixed = []
    for part in parts[:-1]:
        if any(mark in part for mark in "*?[") or part in ("", ".", ".."):
            break
        fixed.append(part)
    rest = "/".join(parts[len(fixed):])
    if not absolute:
        return (os.path.normpath(os.path.join(folder, *fixed)) if fixed else folder), rest
    if not fixed:
        raise Problem("pattern must be relative to a folder, or start with one")
    base = "/".join(fixed) + ("/" if len(fixed) == 1 else "")
    return os.path.normpath(base), rest


def _matcher(pattern: str):
    """Una función que dice si una ruta relativa (con /) encaja; sin distinguir mayúsculas, como Windows."""
    return re.compile(globbing.translate(pattern, recursive=True, include_hidden=True, seps="/"),
                      re.IGNORECASE).match


def _excluded() -> frozenset[str]:
    from musewin import desktop_input     # aquí: desktop_input carga mucho más
    return desktop_input.blocked_apps()


def _leads_elsewhere(path: str) -> bool:
    try:
        return os.path.islink(path) or os.path.isjunction(path)
    except OSError:
        return True


def _shut_inside(real: str, shut: set[str]) -> bool:
    return any(real == base or real.startswith(base + "\\") for base in shut)


def _walk(folder: str, pattern: str, deadline: float):
    """Los archivos bajo ``folder``, sin las carpetas pesadas. Da (ruta relativa con /, ruta completa)."""
    wanted = pattern.lower()
    depth = None if "**" in pattern else pattern.count("/")
    home = os.path.normcase(str(Path.home()))
    # La carpeta de la propia app, los proyectos cerrados y los gestores de contraseñas: ni se entra.
    shut = {*own_files.shut(), *closed(), *(vaults.shut() if vaults.on() else ()),
            *exclusions.shut(_excluded()),     # y las de las apps que el dueño excluyó
            *folder_lock.shut()}               # y las carpetas que el dueño le cerró
    shut = {own_files._plain(entry) for entry in shut}
    # Desde la ruta real: con \\\\?\\, una unidad de subst o PROGRA~1, las carpetas no se reconocerían.
    folder = own_files.canonical(folder)
    for current, folders, files in os.walk(folder, topdown=True, onerror=None):
        if time.monotonic() > deadline:
            yield None, None
            return
        inside = os.path.relpath(current, folder)
        level = 0 if inside == "." else inside.count(os.sep) + 1
        folders[:] = [] if depth is not None and level >= depth else _pruned(folders, wanted)
        # Los enlaces y las uniones (mklink /J) no se siguen: llevarían a otra carpeta, quizá una cerrada.
        folders[:] = [name for name in folders if own_files._plain(os.path.join(current, name)) not in shut
                      and not _leads_elsewhere(os.path.join(current, name))]
        if os.path.normcase(current) == home:
            # .gradle, .nuget, .vscode...: lo que los programas dejan en la carpeta del dueño.
            folders[:] = [name for name in folders if not name.startswith(".") or name.lower() in wanted]
        for name in files:
            if vaults.on() and (vaults.secret_name(name) or (name.lower() == "local state"
                                                            and os.path.basename(current).lower() == "user data")):
                continue    # bóvedas y las contraseñas de los navegadores: ni se listan ni se buscan dentro
            full = os.path.join(current, name)
            if os.path.islink(full) and _shut_inside(own_files._real(full), shut):
                continue    # un enlace a un archivo de algo cerrado
            relative = name if inside == "." else f"{inside}{os.sep}{name}".replace(os.sep, "/")
            yield relative, full


def glob(params: dict) -> dict:
    """``file.glob``: los archivos que encajan con un patrón, los más recientes primero."""
    pattern = params.get("pattern")
    if not isinstance(pattern, str) or not pattern.strip():
        raise Problem("pattern is required, such as **/*.py or *.pdf")
    folder, pattern = _split_pattern(pattern.strip(), _folder(params.get("path")))
    limit = _whole(params, "limit", DEFAULT_PATHS, 1, MAX_PATHS)
    if not os.path.isdir(folder):
        raise Problem(f"there is no folder {folder}")
    found: list[tuple[float, str]] = []
    cut = False
    fits = _matcher(pattern)
    for relative, full in _walk(folder, pattern, time.monotonic() + GLOB_BUDGET_S):
        if relative is None:
            cut = True
            break
        if fits(relative):
            try:
                found.append((os.path.getmtime(full), full))
            except OSError:
                continue
    found.sort(reverse=True)
    result = {"folder": folder, "pattern": pattern, "count": len(found), "truncated": len(found) > limit,
              "text": "\n".join(path for _, path in found[:limit])}
    if cut:
        result["note"] = (f"Stopped after {GLOB_BUDGET_S:.0f} seconds: there may be more. "
                          "Search a smaller folder or a narrower pattern.")
    elif not found:
        result["note"] = ("Nothing matches. A pattern without ** looks only in that folder: "
                          "**/*.py looks in all of them.")
    return result


def _lines_of(path: str) -> list[str] | None:
    """Las líneas de un archivo de texto, o None si no lo es o no se puede leer."""
    try:
        encoding = encoding_of(path)
        with open(path, encoding=encoding, errors="replace", newline=None) as file:
            return file.read().splitlines()
    except (OSError, Problem):
        return None


def grep(params: dict) -> dict:
    """``file.grep``: dónde aparece un texto, en un archivo o en los de una carpeta."""
    pattern = params.get("pattern")
    if not isinstance(pattern, str) or not pattern:
        raise Problem("pattern is required: the text or regular expression to look for")
    literal, ignore_case, files_only = (_flag(params, name) for name in ("literal", "ignore_case", "files_only"))
    context = _whole(params, "context", 0, 0, MAX_CONTEXT)
    limit = _whole(params, "limit", DEFAULT_MATCHES, 1, MAX_MATCHES)
    only = params.get("glob")
    if only is not None and (not isinstance(only, str) or not only.strip()):
        raise Problem("glob must be a file pattern such as *.py")
    try:
        wanted = re.compile(re.escape(pattern) if literal else pattern, re.IGNORECASE if ignore_case else 0)
    except re.error as exc:
        raise Problem(f"that is not a valid regular expression ({exc}); pass literal=true to search "
                      "for the text as written") from None
    path = _folder(params.get("path"))
    if not os.path.exists(path):
        raise Problem(f"there is no {path}")
    single = os.path.isfile(path)
    deadline = time.monotonic() + GREP_BUDGET_S
    if single:
        candidates = iter([(os.path.basename(path), path)])
    else:
        only = only.strip().replace("\\", "/") if only else None
        candidates = _walk(path, f"**/{only}" if only else "**", deadline)
    whole_path = bool(only) and ("/" in only or "**" in only)
    fits = _matcher(only) if whole_path else None
    out: list[str] = []
    used = matches = files = scanned = skipped = 0
    cut = ""
    for relative, full in candidates:
        if relative is None:
            cut = f"stopped after {GREP_BUDGET_S:.0f} seconds"
            break
        if only and not single:
            if not (fits(relative) if whole_path else
                    fnmatch.fnmatch(relative.rsplit("/", 1)[-1].lower(), only.lower())):
                continue
        try:
            if not single and os.path.getsize(full) > MAX_GREP_FILE_BYTES:
                skipped += 1
                continue
        except OSError:
            continue
        lines = _lines_of(full)
        if lines is None:
            if single:
                raise Problem("this is not a text file, or it cannot be read")
            continue
        scanned += 1
        hits = [index for index, line in enumerate(lines) if wanted.search(line[:MAX_LINE_CHARS])]
        if not hits:
            continue
        files += 1
        room = limit - matches
        hits, over = hits[:room], len(hits) > room
        matches += len(hits)
        if files_only:
            block = [f"{relative} ({len(hits)}{'+' if over else ''})"]
        else:
            block, shown, marked = [], -1, set(hits)
            prefix = "" if single else relative
            for hit in hits:
                first = max(hit - context, shown + 1)
                if context and block and first > shown + 1:
                    block.append("--")
                for index in range(first, min(hit + context, len(lines) - 1) + 1):
                    mark = ":" if index in marked else "-"
                    block.append(f"{prefix}{mark if prefix else ''}{index + 1}{mark} {_shown(lines[index])}")
                    shown = index
            if context and out:
                block.insert(0, "--")
        cost = sum(len(line.encode("utf-8")) + 1 for line in block)
        if used + cost > MAX_TEXT_BYTES and out:
            cut = "the answer is full"
            matches -= len(hits)
            files -= 1
            break
        out.extend(block)
        used += cost
        if over or matches >= limit:
            cut = f"reached the limit of {limit} matches"
            break
        if time.monotonic() > deadline:
            cut = f"stopped after {GREP_BUDGET_S:.0f} seconds"
            break
    result = {"path": path, "matches": matches, "files": files, "scanned": scanned, "truncated": bool(cut),
              "text": "\n".join(out)}
    notes = []
    if cut:
        notes.append(f"Not everything was searched: {cut}. Narrow it with a smaller folder, `glob` or a "
                     "more exact pattern.")
    if skipped:
        notes.append(f"{skipped} files over {MAX_GREP_FILE_BYTES // 1024 ** 2} MB were skipped; "
                     "search one of them by giving its own path.")
    if notes:
        result["note"] = " ".join(notes)
    return result

def _edit_list(params: dict) -> list[tuple[str, str, bool]]:
    """Los cambios pedidos: uno suelto (old_text, new_text) o varios en ``edits``."""
    items = params.get("edits")
    if items is None:
        items = [{key: params[key] for key in ("old_text", "new_text", "replace_all") if key in params}]
    elif any(key in params for key in ("old_text", "new_text")):
        raise Problem("give old_text and new_text, or a list of edits, not both")
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_EDITS:
        raise Problem(f"edits must be a list of 1 to {MAX_EDITS} changes")
    changes = []
    for at, item in enumerate(items, 1):
        which = f"edit {at}: " if len(items) > 1 else ""
        if not isinstance(item, dict):
            raise Problem(f"{which}each edit needs old_text and new_text")
        old, new = item.get("old_text"), item.get("new_text")
        if not isinstance(old, str) or not old:
            raise Problem(f"{which}old_text is required: the exact text to replace")
        if not isinstance(new, str):
            raise Problem(f"{which}new_text is required (it may be empty, to delete old_text)")
        if old == new:
            raise Problem(f"{which}new_text is the same as old_text")
        changes.append((old, new, _flag(item, "replace_all")))
    return changes


def _line_of(text: str, position: int) -> int:
    return text.count("\n", 0, position) + 1


def _missing(text: str, old: str) -> str:
    """Por qué no se encuentra un texto: casi siempre, espacios o sangría distintos."""
    squeeze = lambda value: [line.strip() for line in value.splitlines() if line.strip()]   # noqa: E731
    wanted, lines = squeeze(old), text.splitlines()
    if wanted:
        for at, line in enumerate(lines):
            if line.strip() == wanted[0] and squeeze("\n".join(lines[at:at + len(old.splitlines()) + 2]))[:len(wanted)] == wanted:
                return (f"old_text was not found as written, but line {at + 1} matches except for spaces or "
                        "indentation. Copy it exactly from file.text (without the line numbers).")
    return "old_text was not found in the file. Read that part again with file.text and copy it exactly."


def edit(params: dict) -> dict:
    """``file.edit``: cambia trozos de un archivo de texto sin reescribirlo entero.

    Cada ``old_text`` debe aparecer una sola vez (o llevar ``replace_all``). O se
    aplican todos los cambios o ninguno, y el archivo conserva su codificación y
    sus finales de línea.
    """
    path = params.get("path")
    if not isinstance(path, str) or not os.path.isabs(path):
        raise Problem("path must be an absolute Windows path")
    changes = _edit_list(params)
    if os.path.isdir(path):
        raise Problem("that is a folder")
    if not os.path.exists(path):
        raise Problem("there is no such file; file.write creates one")
    if os.path.getsize(path) > MAX_EDIT_BYTES:
        raise Problem(f"the file is over {MAX_EDIT_BYTES // 1024 ** 2} MB; change it with system.run")
    encoding = encoding_of(path)
    original = Path(path).read_bytes()
    try:
        text = original.decode(encoding)
    except UnicodeDecodeError:
        raise Problem("this file cannot be read as text safely; it was not changed") from None
    windows = text.count("\r\n")
    endings = ("\r\n",) if windows and windows == text.count("\n") else ("\n", "\r\n") if windows else ("\n",)
    marks: list[int] = []
    total = 0
    for at, (old, new, every) in enumerate(changes, 1):
        which = f"edit {at}: " if len(changes) > 1 else ""
        old, new = old.replace("\r\n", "\n"), new.replace("\r\n", "\n")
        for ending in endings:      # Muse lee las líneas con \n; el archivo puede tenerlas con \r\n
            old_here, new_here = old.replace("\n", ending), new.replace("\n", ending)
            found = text.count(old_here)
            if found:
                break
        if not found:
            raise Problem(which + _missing(text, old) + " Nothing was changed.")
        places, start = [], 0
        while (start := text.find(old_here, start)) != -1:
            places.append(start)
            start += len(old_here)
        if found > 1 and not every:
            lines = ", ".join(str(_line_of(text, place)) for place in places[:8])
            raise Problem(f"{which}old_text appears {found} times (lines {lines}). Add more of the surrounding "
                          "text so it is unique, or pass replace_all=true. Nothing was changed.")
        grow = len(new_here) - len(old_here)
        if len(text) + grow * found > MAX_EDIT_BYTES:
            # Se comprueba antes de hacerlo: un texto corto repetido miles de veces llenaría la memoria.
            raise Problem(f"{which}the file would grow past {MAX_EDIT_BYTES // (1024 * 1024)} MB. Nothing was changed.")
        marks = [mark + grow * sum(place < mark for place in places) for mark in marks]
        marks.append(places[0])
        text = text.replace(old_here, new_here)
        total += found
    try:
        if encoding == "utf-32" and original.startswith(codecs.BOM_UTF32_BE):
            data = codecs.BOM_UTF32_BE + text.encode("utf-32-be")
        elif encoding == "utf-16" and original.startswith(codecs.BOM_UTF16_BE):
            data = codecs.BOM_UTF16_BE + text.encode("utf-16-be")
        else:
            data = text.encode(encoding)
    except UnicodeEncodeError:
        raise Problem(f"new_text has characters that this file's encoding ({encoding}) cannot hold. "
                      "Nothing was changed.") from None
    _publish(path, data, replace=True, original=original)
    lines = text.splitlines()
    shown: list[str] = []
    last = 0
    for (_old, new, _every), mark in sorted(zip(changes, marks), key=lambda pair: pair[1]):
        first = max(_line_of(text, mark) - EDIT_CONTEXT, last + 1)
        until = min(_line_of(text, mark) + new.count("\n") + EDIT_CONTEXT, len(lines))
        if first > until or len(shown) >= MAX_EDIT_SHOWN:
            continue
        if shown and first > last + 1:
            shown.append("--")
        shown.extend(f"{number}\t{_shown(lines[number - 1])}" for number in range(first, until + 1))
        last = until
    return {"path": path, "replacements": total, "size": len(data), "encoding": encoding,
            "total_lines": len(lines), "text": "\n".join(shown[:MAX_EDIT_SHOWN]), "next": CHECK}


def _publish(path: str, data: bytes, *, replace: bool, original: bytes | None = None) -> None:
    fd, temporary = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".muse-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(data)
        if original is not None:
            shutil.copymode(path, temporary)
            if os.path.getsize(path) != len(original) or Path(path).read_bytes() != original:
                raise Problem("The file changed during editing. Read it again before retrying.")
        if replace:
            os.replace(temporary, path)
        else:
            # En Windows rename rechaza atómicamente un destino que ya existe.
            try:
                os.rename(temporary, path)
            except FileExistsError:
                raise Problem("The file already exists. Nothing was replaced.") from None
    finally:
        Path(temporary).unlink(missing_ok=True)


def _new_text(params: dict) -> str:
    text = params.get("text")
    if not isinstance(text, str):
        raise Problem("text is required: the whole content of the file, as plain text (not base64)")
    if _flag(params, "crlf"):
        text = text.replace("\r\n", "\n").replace("\n", "\r\n")
    if len(text.encode("utf-8", errors="replace")) > MAX_CREATE_BYTES:
        raise Problem(f"text is over {MAX_CREATE_BYTES // (1024 * 1024)} MiB: write it in parts with system.run, "
                      "or make this PC download it")
    return text


def create(params: dict) -> dict:
    """``file.create``: escribe un archivo de texto entero, con el texto tal cual.

    Es la forma de crear código, páginas y notas: sin base64 ni huella, que un
    modelo de lenguaje no reproduce bien a mano. No pisa un archivo que ya
    existe salvo con ``overwrite``. Se guarda en UTF-8, sin marca al principio.
    """
    path = params.get("path")
    if not isinstance(path, str) or not os.path.isabs(path):
        raise Problem("path must be an absolute Windows path")
    text = _new_text(params)
    overwrite = _flag(params, "overwrite")
    parents = params.get("create_parents")
    if parents is not None and not isinstance(parents, bool):
        raise Problem("create_parents must be true or false")
    if os.path.isdir(path):
        raise Problem("path is a folder, not a file")
    existed = os.path.exists(path)
    if existed and not overwrite:
        raise Problem("that file already exists. To change part of it use file.edit; to replace it whole, "
                      "pass overwrite=true (the old one is kept as a backup)")
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        if parents is False:
            raise Problem("the folder does not exist; leave create_parents out to create it")
        os.makedirs(folder, exist_ok=True)
    data = text.encode("utf-8")
    _publish(path, data, replace=existed and overwrite)
    return {"path": path, "created": not existed, "replaced": existed, "size": len(data),
            "total_lines": len(text.splitlines()), "encoding": "utf-8",
            "sha256": hashlib.sha256(data).hexdigest(), "next": CHECK}


def _rows_shown(text: str, sign: str = "") -> list[str]:
    """Las líneas que caben en la ventana; si no caben todas, una última que dice cuántas quedan sin ver."""
    rows = text.replace("\r\n", "\n").split("\n")
    shown, size = [], 0
    for row in rows[:MAX_SHOWN_ROWS]:
        size += len(row) + 1
        if size > MAX_SHOWN_TEXT:
            break
        shown.append(f"{sign}{row}")
    if len(shown) < len(rows):
        shown.append(f"{sign}… (+{len(rows) - len(shown)} líneas {UNSEEN} · lines not shown)")
    return shown


def complete(shown: str) -> bool:
    """Si el dueño ve entero lo que se va a escribir."""
    return f"{UNSEEN} · lines not shown)" not in shown


def text_shown(params: dict) -> str:
    """Lo que ``file.create`` va a escribir, para que el dueño lo vea al decidir."""
    text = params.get("text")
    if not isinstance(text, str):
        return ""
    return "\n".join(_rows_shown(text))


def bytes_shown(params: dict) -> str:
    """Lo que trae una parte de ``file.write``: el texto, si lo es; si no, su tamaño y cómo empieza."""
    try:
        data = base64.b64decode(str(params.get("data_b64") or ""), validate=True)
    except (ValueError, TypeError):
        return "(datos que no son base64 válido · not valid base64)"
    try:
        offset = int(params.get("offset") or 0)
    except (TypeError, ValueError):
        offset = 0
    head = (f"Parte desde el byte {offset}: {len(data)} bytes"
            + (" · última parte" if params.get("final") else "") + f" · sha256 {hashlib.sha256(data).hexdigest()[:16]}")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = None
    if text is not None and all(ch.isprintable() or ch in "\r\n\t" for ch in text):
        return head + "\n\n" + "\n".join(_rows_shown(text))
    hexed = " ".join(f"{b:02x}" for b in data[:64])
    return head + f"\n\nBinario · binary: {hexed}" + (" …" if len(data) > 64 else "")


def changes_shown(params: dict) -> str:
    """Los cambios pedidos, como los lee una persona: lo que se quita (-) y lo que se pone (+)."""
    try:
        changes = _edit_list(params)
    except Problem:
        return ""
    blocks = []
    for old, new, every in changes[:10]:
        block = ["(× todas · all)"] if every else []
        for sign, value in (("-", old), ("+", new)):
            if value:
                block.extend(_rows_shown(value, f"{sign} "))
        blocks.append("\n".join(block))
    if len(changes) > 10:
        blocks.append(f"… (+{len(changes) - 10})")
    return "\n\n".join(blocks)


OPERATIONS = {"file.text": read_text, "file.glob": glob, "file.grep": grep, "file.edit": edit,
              "file.create": create}


def objection(command: str, params: dict) -> str | None:
    """Lo que está mal en la petición, sin tocar el disco: para no preguntar al dueño por algo que fallará."""
    try:
        if command == "file.text":
            path = params.get("path")
            if not isinstance(path, str) or not os.path.isabs(path):
                raise Problem("path must be an absolute Windows path")
            _whole(params, "offset", 1, 1, 10 ** 9)
            _whole(params, "limit", DEFAULT_LINES, 1, MAX_LINES)
            _flag(params, "numbers")
        elif command == "file.glob":
            pattern = params.get("pattern")
            if not isinstance(pattern, str) or not pattern.strip():
                raise Problem("pattern is required, such as **/*.py or *.pdf")
            _split_pattern(pattern.strip(), _folder(params.get("path")))
            _whole(params, "limit", DEFAULT_PATHS, 1, MAX_PATHS)
        elif command == "file.edit":
            path = params.get("path")
            if not isinstance(path, str) or not os.path.isabs(path):
                raise Problem("path must be an absolute Windows path")
            _edit_list(params)
        elif command == "file.create":
            path = params.get("path")
            if not isinstance(path, str) or not os.path.isabs(path):
                raise Problem("path must be an absolute Windows path")
            _new_text(params)
            _flag(params, "overwrite")
            if os.path.isdir(path):
                raise Problem("path is a folder, not a file")
            if os.path.exists(path) and not _flag(params, "overwrite"):
                raise Problem("that file already exists. To change part of it use file.edit; to replace it "
                              "whole, pass overwrite=true (the old one is kept as a backup)")
        elif command == "file.grep":
            pattern = params.get("pattern")
            if not isinstance(pattern, str) or not pattern:
                raise Problem("pattern is required: the text or regular expression to look for")
            _folder(params.get("path"))
            for name in ("literal", "ignore_case", "files_only"):
                _flag(params, name)
            _whole(params, "context", 0, 0, MAX_CONTEXT)
            _whole(params, "limit", DEFAULT_MATCHES, 1, MAX_MATCHES)
    except Problem as problem:
        return str(problem)
    return None


def where(command: str, params: dict) -> str:
    """La carpeta o el archivo que toca una petición, para enseñárselo al dueño."""
    if command == "file.glob":
        pattern = params.get("pattern")
        try:
            return _split_pattern(pattern.strip(), _folder(params.get("path")))[0] if isinstance(pattern, str) else ""
        except Problem:
            return ""
    try:
        return _folder(params.get("path"))
    except Problem:
        return ""
