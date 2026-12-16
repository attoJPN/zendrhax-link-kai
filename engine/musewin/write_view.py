"""Lo que el dueño ve antes de dejar que Muse escriba un archivo (``file.create``, ``file.edit``, ``file.write``).

- En el PC, todo: el visor de la ventana de permiso enseña el archivo entero (``full``) y, si ya existía,
  solo lo que cambia (``changes``), con números de línea.
- En el chat, lo que cabe (``chat``): lo que cambia, si el archivo ya existía; si no, cómo empieza. Si no
  cabe entero (``unseen``), el «sí» normal no vale: hace falta «sí, sin verlo entero», o decir que no y
  aprobarlo luego en el PC (``chat_approval``).
"""

from __future__ import annotations

import base64
import bisect
import collections
import difflib
import os
from dataclasses import dataclass

from musewin import text_files

WRITES = frozenset({"file.create", "file.edit", "file.write"})
MAX_FULL_CHARS = 2_200_000      # lo más grande que crea file.create (2 MB), con sus números de línea
MAX_OLD_BYTES = 4 * 1024 * 1024  # contra qué se compara: el archivo de antes, si es texto y no enorme
CHAT_LINES = 40
CHAT_CHARS = 3000
CONTEXT = 2                     # líneas iguales alrededor de cada cambio


@dataclass(frozen=True)
class View:
    full: str = ""          # el archivo entero tal como quedaría, con números de línea
    changes: str = ""       # solo lo que cambia: «- » lo que se quita, «+ » lo que se pone
    chat: str = ""          # lo que cabe en el chat
    unseen: bool = False    # el chat no lo enseña entero
    lines: int = 0          # líneas del archivo como quedaría
    blind: bool = False     # el chat no lleva nada del archivo de ahora: Muse no puede leerlo sin permiso
    binary: bool = False    # datos que no son texto: solo se ve su tamaño y cómo empiezan
    replaces: bool = False  # pisa un archivo cuyo contenido de ahora no se enseña


def _numbered(text: str) -> str:
    rows = text.replace("\r\n", "\n").split("\n")
    width = len(str(len(rows)))
    return "\n".join(f"{at:>{width}}  {row}" for at, row in enumerate(rows, 1))[:MAX_FULL_CHARS]


def _exists(params: dict) -> bool:
    path = params.get("path")
    try:
        return isinstance(path, str) and os.path.lexists(path)
    except (OSError, ValueError):
        return True


def _old_text(path: object) -> str | None:
    if not isinstance(path, str) or not os.path.isfile(path):
        return None
    try:
        if os.path.getsize(path) > MAX_OLD_BYTES:
            return None
        with open(path, "rb") as file:
            return file.read().decode(text_files.encoding_of(path))
    except (OSError, UnicodeDecodeError, LookupError, ValueError, text_files.Problem):
        return None


def _after_edit(old: str, params: dict) -> str | None:
    """El archivo como quedaría tras los cambios de ``file.edit``, para enseñarlo; None si no se puede."""
    try:
        changes = text_files._edit_list(params)
    except text_files.Problem:
        return None
    text = old.replace("\r\n", "\n")
    for old_part, new_part, every in changes:
        old_part, new_part = old_part.replace("\r\n", "\n"), new_part.replace("\r\n", "\n")
        if old_part not in text:
            return None
        times = text.count(old_part) if every else 1
        if len(text) + (len(new_part) - len(old_part)) * times > text_files.MAX_EDIT_BYTES:
            return None     # no se calcula: el cambio no se haría (text_files lo rechaza)
        text = text.replace(old_part, new_part) if every else text.replace(old_part, new_part, 1)
    return text


# Comparar línea con línea crece con el producto de las dos: un archivo hecho para eso tendría al motor horas.
_PAIRS_EACH = 40_000        # un hueco de 200 × 200 líneas
_PAIRS_TOTAL = 1_000_000


def _opcodes(a: list[str], b: list[str]) -> list[tuple[str, int, int, int, int]]:
    """Lo mismo que ``SequenceMatcher.get_opcodes``, con un tope de trabajo.

    Las líneas que aparecen una sola vez en cada lado parten el archivo en huecos, y solo los huecos pequeños se
    comparan a fondo. Uno demasiado grande sale como quitado y puesto entero: correcto, aunque menos fino."""
    left = _PAIRS_TOTAL
    blocks: list[tuple[int, int, int]] = []

    def gap(a1: int, a2: int, b1: int, b2: int) -> None:
        nonlocal left
        start = 0
        while a1 + start < a2 and b1 + start < b2 and a[a1 + start] == b[b1 + start]:
            start += 1
        if start:
            blocks.append((a1, b1, start))
            a1, b1 = a1 + start, b1 + start
        end = 0
        while a2 - end > a1 and b2 - end > b1 and a[a2 - end - 1] == b[b2 - end - 1]:
            end += 1
        pairs = (a2 - end - a1) * (b2 - end - b1)
        if 0 < pairs <= min(_PAIRS_EACH, left):
            left -= pairs
            inner = difflib.SequenceMatcher(None, a[a1:a2 - end], b[b1:b2 - end], autojunk=False)
            blocks.extend((a1 + i, b1 + j, size) for i, j, size in inner.get_matching_blocks() if size)
        if end:
            blocks.append((a2 - end, b2 - end, end))

    if len(a) * len(b) <= _PAIRS_EACH:
        gap(0, len(a), 0, len(b))
    else:
        at_a, at_b = 0, 0
        for i, j in _anchors(a, b):
            gap(at_a, i, at_b, j)
            blocks.append((i, j, 1))
            at_a, at_b = i + 1, j + 1
        gap(at_a, len(a), at_b, len(b))
    codes: list[tuple[str, int, int, int, int]] = []
    i = j = 0
    for x, y, size in [*blocks, (len(a), len(b), 0)]:
        if i < x or j < y:
            codes.append(("replace" if i < x and j < y else "delete" if i < x else "insert", i, x, j, y))
        if size:
            if codes and codes[-1][0] == "equal":
                codes[-1] = ("equal", codes[-1][1], x + size, codes[-1][3], y + size)
            else:
                codes.append(("equal", x, x + size, y, y + size))
        i, j = x + size, y + size
    return codes


def _anchors(a: list[str], b: list[str]) -> list[tuple[int, int]]:
    """Las líneas únicas en los dos lados que siguen el mismo orden (la subsecuencia creciente más larga)."""
    times_a, times_b = collections.Counter(a), collections.Counter(b)
    where = {row: at for at, row in enumerate(b) if times_b[row] == 1}
    pairs = [(at, where[row]) for at, row in enumerate(a) if times_a[row] == 1 and row in where]
    tops: list[int] = []
    ends: list[int] = []
    before: list[int] = []
    for index, (_, at) in enumerate(pairs):
        spot = bisect.bisect_left(tops, at)
        before.append(ends[spot - 1] if spot else -1)
        if spot == len(tops):
            tops.append(at)
            ends.append(index)
        else:
            tops[spot], ends[spot] = at, index
    chain, index = [], ends[-1] if ends else -1
    while index >= 0:
        chain.append(pairs[index])
        index = before[index]
    return chain[::-1]


def diff(old: str, new: str) -> str:
    """Lo que cambia, como lo lee una persona: «Línea N», y debajo «- » lo que se quita y «+ » lo que se pone."""
    before, after = old.replace("\r\n", "\n").split("\n"), new.replace("\r\n", "\n").split("\n")
    blocks = []
    matcher = difflib.SequenceMatcher(None, [], [])
    matcher.opcodes = _opcodes(before, after)
    for group in matcher.get_grouped_opcodes(CONTEXT):
        first = group[0][3] + 1
        block = [f"── línea {first} · line {first} ──"]
        for tag, a1, a2, b1, b2 in group:
            if tag == "equal":
                block += [f"  {row}" for row in after[b1:b2]]
                continue
            block += [f"- {row}" for row in before[a1:a2]]
            block += [f"+ {row}" for row in after[b1:b2]]
        blocks.append("\n".join(block))
    return "\n\n".join(blocks)


def _for_chat(text: str, total: int) -> tuple[str, bool]:
    rows = text.split("\n")
    shown, size = [], 0
    for row in rows[:CHAT_LINES]:
        size += len(row) + 1
        if size > CHAT_CHARS:
            break
        shown.append(row)
    if len(shown) == len(rows):
        return text, False
    return "\n".join(shown) + f"\n… ({len(rows) - len(shown)} líneas más de {total} sin enseñar aquí)", True


def view(name: str, params: dict, reveal: bool = True) -> View | None:
    """Lo que se enseña de una escritura; None si no es una escritura o no hay nada que enseñar.

    ``chat`` lo escribe Muse en el chat, así que lo lee. Con ``reveal`` en False (Muse no puede leer ese archivo
    sin permiso) no lleva nada del archivo de ahora: solo lo que Muse mandó. Lo completo (``full``, ``changes``)
    se ve en la ventana del PC, que Muse no lee."""
    if name not in WRITES or not isinstance(params, dict):
        return None
    if not reveal:
        seen = view(name, params)
        if seen is None:
            return None
        if name == "file.edit":
            own = text_files.changes_shown(params)          # lo que quita y pone, tal como lo mandó Muse
        elif name == "file.create":
            own = str(params.get("text") or "")
        else:
            try:
                own = base64.b64decode(str(params.get("data_b64") or ""), validate=True).decode("utf-8")
            except (ValueError, UnicodeDecodeError):
                own = text_files.bytes_shown(params)
        chat, unseen = _for_chat(own, own.count("\n") + 1)
        replaces = name != "file.edit" and _exists(params)      # en el chat no se ve lo que se pierde
        return View(full=seen.full, changes=seen.changes, chat=chat, unseen=unseen or seen.binary or replaces, lines=seen.lines,
                    blind=True, binary=seen.binary, replaces=replaces)
    if name == "file.write":
        try:
            data = base64.b64decode(str(params.get("data_b64") or ""), validate=True)
            text = data.decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            text = None
        whole = text_files.bytes_shown(params) if text is None else text
        chat, unseen = _for_chat(whole, whole.count("\n") + 1)
        # Binario: lo que se enseña es su tamaño y cómo empieza, no lo que es. Nunca cuenta como visto.
        replaces = _exists(params)      # aquí solo se enseña lo que llega, no lo que había
        unseen = unseen or text is None or replaces
        return View(full=whole if text is None else _numbered(text), chat=chat, unseen=unseen, binary=text is None,
                    lines=whole.count("\n") + 1, replaces=replaces)
    old = _old_text(params.get("path"))
    if name == "file.create":
        new = params.get("text")
        if not isinstance(new, str):
            return None
    else:
        new = _after_edit(old, params) if old is not None else None
        if new is None:     # no se puede reconstruir: se enseña la lista de cambios, que es lo que se pide
            changes = text_files.changes_shown(params)
            chat, unseen = _for_chat(changes, changes.count("\n") + 1)
            return View(changes=changes, chat=chat, unseen=unseen)
    lines = new.replace("\r\n", "\n").count("\n") + 1
    changes = diff(old, new) if old is not None else ""
    chat, unseen = _for_chat(changes if old is not None else new.replace("\r\n", "\n"), lines)
    # Lo que hay no se puede leer como texto (binario, demasiado grande, sin acceso): se pisa sin verlo.
    replaces = old is None and _exists(params)
    return View(full=_numbered(new), changes=changes, chat=chat, unseen=unseen or replaces, lines=lines,
                replaces=replaces)
