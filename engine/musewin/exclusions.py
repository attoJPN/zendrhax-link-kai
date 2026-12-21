"""Las apps que el dueño excluye: fuera también de los archivos, los comandos y los servidores MCP.

La pantalla la cubre ``desktop_input.blocked``. Aquí, lo demás, por el nombre del programa
(``block.<ejecutable>`` en los permisos):

1. Archivos: ``file.*`` rechaza el propio .exe y las carpetas del programa (donde está instalado y donde
   guarda sus datos: las de %APPDATA%, %LOCALAPPDATA%, Program Files y los paquetes de la Store cuyo
   nombre lleva el del programa). Las búsquedas no entran.
2. Comandos y MCP: lo que nombre el programa o esas carpetas no se ejecuta, ni preguntando.

Como ``vaults``, solo se mira el nombre y el texto: frena, no es una garantía. Un nombre corto y común
(«code») solo cuenta con su «.exe», para no frenar todo lo que lo mencione.
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

REFUSAL = ("that belongs to an app the owner excluded (its program, its folders or its data). Muse may not "
           "reach it in any way: screen, files, commands or MCP. Do not try another way: tell the owner, who "
           "can do it themselves or remove the exclusion")

MIN_STEM = 5            # un nombre más corto solo cuenta con su «.exe»
_CACHE_S = 60.0
_lock = threading.Lock()
_cache: dict[frozenset[str], tuple[float, tuple[Path, ...]]] = {}

READS = ("file.read", "file.text", "file.view", "file.doc", "file.glob", "file.grep")
WRITES = ("file.write", "file.edit", "file.create", "file.restore")
COMMANDS = ("system.run", "system.admin")


def stem(exe: str) -> str:
    name = (exe or "").strip().lower()
    return name[:-4] if name.endswith(".exe") else name


def _long(exe: str) -> str:
    """El nombre sin «.exe», si es lo bastante largo para no confundirse con otra cosa."""
    word = stem(exe)
    return word if len(word) >= MIN_STEM else ""


# Programas cuya carpeta no lleva el nombre de su .exe: (carpeta de la empresa, cómo empieza la suya).
_NESTED = {"msedge": (("microsoft", "edge"),), "iexplore": (("microsoft", "internetexplorer"),)}


def _roots() -> list[Path]:
    env = os.environ
    roots = [env.get("APPDATA"), env.get("LOCALAPPDATA"), env.get("ProgramFiles"), env.get("ProgramFiles(x86)"),
             env.get("ProgramW6432")]
    found = [Path(root) for root in roots if root]
    if env.get("LOCALAPPDATA"):
        found += [Path(env["LOCALAPPDATA"], "Programs"), Path(env["LOCALAPPDATA"], "Packages")]
    return [root for root in dict.fromkeys(found) if root.is_dir()]


def folders(names: frozenset[str]) -> tuple[Path, ...]:
    """Las carpetas de esos programas en este PC. Se recuerda un minuto."""
    words = {word for word in (_long(name) for name in names) if word}
    if not words:
        return ()
    key = frozenset(names)
    now = time.monotonic()
    with _lock:
        known = _cache.get(key)
        if known is not None and now - known[0] < _CACHE_S:
            return known[1]
    found: list[Path] = []
    nested = {(parent, child) for name in names for parent, child in _NESTED.get(stem(name), ())}
    for root in _roots():
        try:
            entries = [entry for entry in root.iterdir() if entry.is_dir()]
        except OSError:
            continue
        for entry in entries:
            low = entry.name.lower().replace(" ", "")
            if any(word in low for word in words):
                found.append(entry)
                continue
            if low in ("temp", "tmp"):
                continue
            # Muchos guardan sus datos dentro de la carpeta de su empresa: Google\Chrome\User Data,
            # Mozilla\Firefox, BraveSoftware\Brave-Browser… Se mira un nivel más.
            try:
                for child in entry.iterdir():
                    inner = child.name.lower().replace(" ", "")
                    if (any(word in inner for word in words)
                            or any(low == parent and inner.startswith(prefix) for parent, prefix in nested)) \
                            and child.is_dir():
                        found.append(child)
            except OSError:
                continue
    result = tuple(found)
    with _lock:
        if len(_cache) > 20:
            _cache.clear()
        _cache[key] = (now, result)
    return result


def guarded(path: object, names: frozenset[str]) -> bool:
    """Si una ruta es el .exe de una app excluida o está en una de sus carpetas."""
    if not names or not isinstance(path, str) or not path.strip():
        return False
    from . import own_files     # aquí: own_files no depende de esto
    try:
        for form in (path, own_files.canonical(path)):      # también por su nombre corto (NOTEPA~1.EXE)
            if os.path.basename(form.rstrip("\\/")).split(":")[0].rstrip(". ").lower() in names:
                return True
        return any(own_files.within(path, folder) for folder in folders(names))
    except (OSError, ValueError):
        return False


def shut(names: frozenset[str]) -> tuple[str, ...]:
    """Las carpetas en las que una búsqueda no entra, para comparar con ``os.path.normcase``."""
    from . import own_files
    return tuple({form for folder in folders(names) for form in (own_files._plain(str(folder)), own_files._real(str(folder)))})


def _names(text: str, names: frozenset[str]) -> bool:
    low = text.casefold().replace("`", "")
    squeezed = low.replace(" ", "")
    for exe in names:
        word = _long(exe)
        if exe in low or (word and (word in low or word in squeezed)):
            return True
    for folder in folders(names):
        if os.path.normcase(str(folder)).casefold() in low.replace("/", "\\"):
            return True
    return False


def refusal(command: str, params: dict, names: frozenset[str], where=None) -> str | None:
    """Por qué no se ejecuta algo que llega a una app excluida, o None."""
    if not names:
        return None
    if command in READS or command in WRITES:
        path = params.get("path")
        if command in ("file.glob", "file.grep") and where is not None:
            try:
                path = where(command, params) or path
            except Exception:
                pass
        return REFUSAL if guarded(path, names) else None
    if command in COMMANDS:
        from . import shortcuts
        text = " ".join(str(params.get(key) or "") for key in ("command", "cwd"))
        # Un acceso directo con otro nombre abre lo mismo: cuenta lo que lleva dentro.
        return REFUSAL if _names(text, names) or _names(shortcuts.inside(params.get("command"), params.get("cwd")), names) \
            else None
    if command.startswith("mcp."):
        try:
            text = json.dumps(params, ensure_ascii=False)
        except (TypeError, ValueError):
            text = str(params)
        return REFUSAL if _names(text, names) else None
    return None
