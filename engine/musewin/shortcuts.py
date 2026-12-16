"""Adónde llevan los accesos directos (``.lnk``, ``.url``) que nombra un comando.

«Notas.lnk» puede abrir el navegador que el dueño excluyó o su gestor de contraseñas: el nombre no lo dice, el
archivo sí. No se interpreta el formato: se buscan los nombres dentro, que es de sobra para restringir.
"""
from __future__ import annotations

import fnmatch
import os
import re
from pathlib import Path

from musewin import local_paths

_ENDS = (".lnk", ".url", ".appref-ms", ".website")
_MAX_FILES = 40
_MAX_BYTES = 256 * 1024
_WORD = re.compile(r"\"([^\"]+)\"|'([^']+)'|([^\s\"';,|&<>(){}]+)")


def _places(cwd: str) -> list[str]:
    """Dónde se busca un nombre suelto: la carpeta del comando, el escritorio y el menú Inicio."""
    home = os.path.expanduser("~")
    menu = r"Microsoft\Windows\Start Menu\Programs"
    found = [cwd, home, os.path.join(home, "Desktop"),
             os.path.join(os.environ.get("APPDATA", home), menu),
             os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"), menu)]
    return [place for place in found if place]


def _read(path: str) -> str:
    if not local_paths.on_this_pc(path) or not local_paths.stays_local(path):
        return ""
    try:
        with open(path, "rb") as file:
            data = file.read(_MAX_BYTES)
    except (OSError, ValueError):
        return ""
    # El destino va como ANSI y como UTF-16, que puede empezar en un byte par o impar.
    return "\n".join((data.decode("cp1252", "replace"), data.decode("utf-16-le", "replace"),
                      data[1:].decode("utf-16-le", "replace")))


def inside(command: object, cwd: object = "") -> str:
    """Lo que llevan dentro los accesos directos que nombra ``command``; vacío si no nombra ninguno."""
    if not isinstance(command, str):
        return ""
    base = cwd if isinstance(cwd, str) and cwd.strip() else os.path.expanduser("~")
    words = {next(part for part in found if part) for found in _WORD.findall(command[:20_000])}
    paths: dict[str, None] = {}
    for word in sorted(words):
        word = os.path.expandvars(word.replace("/", "\\").replace("`", ""))
        word = re.sub(r"(?i)\$env:(\w+)", lambda m: os.environ.get(m.group(1), m.group(0)), word)
        low = word.lower()
        names = [word] if low.endswith(_ENDS) or re.search(r"[*?]", word) else [word + ".lnk"]
        for name in names:
            for spot in ([""] if re.match(r"(?i)^[a-z]:\\", name) else _places(base)):
                path = os.path.join(spot, name)
                if not local_paths.on_this_pc(path):
                    continue
                if not re.search(r"[*?]", name):
                    paths[path] = None
                    continue
                folder, pattern = os.path.split(path)
                if re.search(r"[*?]", folder) or not local_paths.stays_local(folder):
                    continue
                try:
                    entries = [entry for entry in os.listdir(folder) if entry.lower().endswith(_ENDS)]
                except OSError:
                    continue
                paths.update(dict.fromkeys(os.path.join(folder, entry) for entry in entries
                                           if fnmatch.fnmatch(entry, pattern)))
    texts = []
    for path in paths:
        text = _read(path) if Path(path).suffix.lower() in _ENDS else ""
        if text:
            texts.append(text)
        if len(texts) >= _MAX_FILES:
            break
    return "\n".join(texts)
