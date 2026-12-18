"""Las carpetas que el dueño le cierra a Muse: las personales, las del sistema y las que él excluya.

Tres cosas que el dueño enciende en la app (Permisos > Excluidas), apagadas de fábrica:

- ``lock.personal``: Escritorio, Documentos, Descargas, Imágenes, Vídeos, Música y OneDrive.
- ``lock.system``: Windows, Archivos de programa, ProgramData y las carpetas de los demás usuarios.
- ``folder.<ruta>``: cada carpeta que el dueño añade a mano.

Como con las apps excluidas (``exclusions``), cubre los archivos, las búsquedas, los comandos, los servidores MCP y lo
que se escribe con el teclado:

1. Archivos (``file.*``): exacto. La ruta se compara ya resuelta: enlaces, nombres cortos, ``\\\\?\\``, otra unidad.
2. Búsquedas: no entran en esas carpetas.
3. Comandos y MCP: lo que nombre la carpeta no se ejecuta, se escriba con la ruta entera, con una variable
   (``%USERPROFILE%``, ``$env:windir``, ``$HOME``, ``~``) o, desde una carpeta de más arriba, con su nombre a secas.

Lo tercero mira el texto: frena, no es una garantía. Un comando que llegue a la carpeta sin nombrarla (un comodín, un
programa que la busque por su cuenta) no se ve. Con la misma cuenta de Windows no hay forma de cerrarlo del todo: se
probó un candado del propio Windows y un comando se lo salta pidiéndoselo a otro programa del dueño.
"""

from __future__ import annotations

import ctypes
import json
import os
import re
import threading
import time
from ctypes import wintypes
from pathlib import Path
from typing import Callable

PERSONAL, SYSTEM = "lock.personal", "lock.system"
PREFIX = "folder."
ON = "allow"            # un interruptor encendido, como el de los gestores de contraseñas
SHUT = "deny"           # una carpeta excluida, como una app excluida
MAX_FOLDERS = 60

REFUSAL = ("that is inside a folder the owner closed to Muse (a personal folder, a system folder or one they "
           "excluded). Muse may not reach it in any way: files, searches, commands or MCP. Do not try another way: "
           "tell the owner, who can do it themselves or open that folder to you in the app (Permissions > Excluded)")

READS = ("file.read", "file.text", "file.glob", "file.grep")
WRITES = ("file.write", "file.edit", "file.create", "file.restore", "file.backups")
COMMANDS = ("system.run", "system.admin")

# Lo que el dueño tiene elegido ahora: lo pone el servicio (``permissions.as_dict``).
current: Callable[[], dict] = lambda: {}

_KNOWN = ("{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}", "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}",     # Escritorio, Documentos
          "{374DE290-123F-4565-9164-39C4925E467B}", "{4BD8D571-6D19-48D3-BE97-422220080E43}",     # Descargas, Música
          "{33E28130-4E1E-4676-835A-98395C3BC3BB}", "{18989B1D-99B5-455B-841C-AB7C74E4DDFC}")     # Imágenes, Vídeos
_PLAIN = ("Desktop", "Documents", "Downloads", "Music", "Pictures", "Videos")
_CLOUD = ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")
_SYSTEM_VARS = ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "ProgramData")
# Formas de pedirle a Windows una carpeta personal sin escribir su ruta.
_ASKING = ("getfolderpath", "specialfolder", "knownfolder", "shell:", "mydocuments")
_CACHE_S = 60.0
_lock = threading.Lock()
_cache: dict[tuple, tuple[float, tuple[str, ...]]] = {}


class _Guid(ctypes.Structure):
    _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]


def _known(guid: str) -> str:
    """Dónde tiene el dueño esa carpeta (OneDrive puede haberla movido); vacío si Windows no lo dice."""
    try:
        ole32, shell32 = ctypes.WinDLL("ole32"), ctypes.WinDLL("shell32")
        ident, found = _Guid(), ctypes.c_wchar_p()
        if ole32.CLSIDFromString(guid, ctypes.byref(ident)) != 0:
            return ""
        shell32.SHGetKnownFolderPath.argtypes = [ctypes.POINTER(_Guid), wintypes.DWORD, wintypes.HANDLE,
                                                 ctypes.POINTER(ctypes.c_wchar_p)]
        if shell32.SHGetKnownFolderPath(ctypes.byref(ident), 0, None, ctypes.byref(found)) != 0:
            return ""
        try:
            return found.value or ""
        finally:
            ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
            ole32.CoTaskMemFree(found)
    except (OSError, AttributeError):
        return ""


def personal() -> list[str]:
    home = os.environ.get("USERPROFILE") or str(Path.home())
    found = [_known(guid) for guid in _KNOWN] + [os.path.join(home, name) for name in _PLAIN]
    found += [os.environ.get(name, "") for name in _CLOUD]
    return [folder for folder in found if folder]


def system() -> list[str]:
    found = [os.environ.get(name, "") for name in _SYSTEM_VARS]
    home = os.environ.get("USERPROFILE") or str(Path.home())
    users = os.path.dirname(home.rstrip("\\/"))
    try:        # las carpetas de los demás usuarios: todo lo que hay junto a la del dueño
        mine = os.path.normcase(home.rstrip("\\/"))
        found += [entry.path for entry in os.scandir(users) if entry.is_dir() and os.path.normcase(entry.path) != mine]
    except OSError:
        pass
    return [folder for folder in found if folder]


def chosen(saved: dict | None = None) -> list[str]:
    """Las carpetas que el dueño excluyó a mano."""
    saved = current() if saved is None else saved
    return sorted(key[len(PREFIX):] for key, value in saved.items() if key.startswith(PREFIX) and value == SHUT)


def _essential() -> list[str]:
    """Lo que la app necesita para funcionar: una carpeta que lo contenga no se puede cerrar."""
    from . import own_files
    needed = [str(own_files.data_folder()), os.environ.get("TEMP", ""), os.environ.get("LOCALAPPDATA", ""),
              os.environ.get("APPDATA", ""), os.environ.get("SystemRoot", ""), os.path.dirname(os.__file__)]
    program = own_files.program_folder()
    return [folder for folder in (*needed, str(program) if program else "") if folder]


def too_wide(folder: str) -> bool:
    """Una carpeta que no se puede excluir: un disco entero, o una que lleva dentro lo que la app o Muse necesitan."""
    from . import own_files
    plain = own_files._plain(folder)
    if len(plain) <= 3 or not os.path.isabs(folder):
        return True
    return any(own_files.within(needed, Path(folder)) for needed in _essential())


def roots(saved: dict | None = None) -> tuple[str, ...]:
    """Todas las carpetas cerradas ahora, cada una en sus formas (como está escrita y resuelta), para comparar."""
    saved = current() if saved is None else saved
    personal_on, system_on = saved.get(PERSONAL) == ON, saved.get(SYSTEM) == ON
    picked = tuple(chosen(saved))
    key = (personal_on, system_on, picked)
    now = time.monotonic()
    with _lock:
        cached = _cache.get(key)
        if cached is not None and now - cached[0] < _CACHE_S:
            return cached[1]
    from . import own_files
    folders = [folder for folder in picked if not too_wide(folder)]
    folders += personal() if personal_on else []
    folders += system() if system_on else []
    forms: dict[str, None] = {}
    for folder in folders:
        for form in (own_files._plain(folder), own_files._real(folder), _short(folder)):
            if len(form) > 3:
                forms[form] = None
    result = tuple(forms)
    with _lock:
        if len(_cache) > 20:
            _cache.clear()
        _cache[key] = (now, result)
    return result


def _short(folder: str) -> str:
    """El nombre corto (DOCUME~1) de una carpeta, si lo tiene."""
    try:
        room = ctypes.create_unicode_buffer(600)
        size = ctypes.WinDLL("kernel32").GetShortPathNameW(folder, room, 600)
        return os.path.normcase(room.value).rstrip("\\") if 0 < size < 600 else ""
    except (OSError, AttributeError):
        return ""


def active(saved: dict | None = None) -> bool:
    saved = current() if saved is None else saved
    return saved.get(PERSONAL) == ON or saved.get(SYSTEM) == ON or any(
        key.startswith(PREFIX) and value == SHUT for key, value in saved.items())


def guarded(path: object, saved: dict | None = None) -> bool:
    """Si una ruta está en una carpeta cerrada, se escriba como se escriba."""
    if not isinstance(path, str) or not path.strip() or not active(saved):
        return False
    from . import own_files
    try:
        return any(own_files.within(path, Path(folder)) for folder in roots(saved))
    except (OSError, ValueError):
        return True     # una ruta que no se deja mirar no se abre


def shut(saved: dict | None = None) -> tuple[str, ...]:
    """Las carpetas en las que una búsqueda no entra."""
    return roots(saved) if active(saved) else ()


_VARIABLE = re.compile(r"%([a-z0-9_()]+)%|\$\{env:([a-z0-9_()]+)\}|\$env:([a-z0-9_]+)")


def _spelled(text: str) -> str:
    """El texto como lo vería Windows: en minúsculas, con ``\\``, sin comillas y con las variables ya puestas."""
    low = text.casefold().replace("/", "\\")
    for mark in ("`", '"', "'", "^"):
        low = low.replace(mark, "")
    environment = {name.casefold(): value for name, value in os.environ.items()}

    def put(match: re.Match) -> str:
        value = environment.get(next(group for group in match.groups() if group))
        return value.casefold() if value else match.group(0)

    low = _VARIABLE.sub(put, low)
    home = (os.environ.get("USERPROFILE") or str(Path.home())).casefold()
    low = re.sub(r"\$home(?![a-z0-9_])", lambda _: home, low)
    low = re.sub(r"(?<![\w\\.~])~(?=\\|\s|$)", lambda _: home, low)
    while "\\\\" in low[2:]:        # C:\\Users\\yo, como se escribe dentro de un JSON o de un programa
        low = low[:2] + low[2:].replace("\\\\", "\\")
    return low


def _names(text: str, cwd: str, saved: dict) -> bool:
    low = _spelled(text)
    folders = roots(saved)
    if any(folder.casefold() in low for folder in folders):
        return True
    if saved.get(PERSONAL) == ON and any(word in text.casefold() for word in _ASKING):
        return True
    # Desde una carpeta de más arriba basta el nombre: «cd Documents», «type Desktop\nota.txt».
    from . import own_files
    here = own_files._plain(cwd) if cwd else own_files._plain(os.environ.get("USERPROFILE") or str(Path.home()))
    for folder in folders:
        if folder.startswith(here.rstrip("\\") + "\\"):
            rest = folder[len(here.rstrip("\\")) + 1:].casefold()
            if re.search(r"(?<![\w-])" + re.escape(rest) + r"(?![\w-])", low):
                return True
    return False


def refusal(command: str, params: dict, where=None, saved: dict | None = None) -> str | None:
    """Por qué no se hace algo que llega a una carpeta cerrada, o None."""
    saved = current() if saved is None else saved
    if not active(saved):
        return None
    if command in READS or command in WRITES:
        path = params.get("path")
        if command in ("file.glob", "file.grep") and where is not None:
            try:
                path = where(command, params) or path
            except Exception:
                pass
        return REFUSAL if guarded(path, saved) else None
    if command in COMMANDS:
        cwd = str(params.get("cwd") or "")
        text = str(params.get("command") or "")
        if guarded(cwd, saved) or _names(text, cwd, saved):
            return REFUSAL
        try:
            from . import shortcuts
            inside = shortcuts.inside(params.get("command"), params.get("cwd"))
        except Exception:
            inside = ""
        return REFUSAL if inside and _names(inside, cwd, saved) else None
    if command.startswith("mcp.") or command in ("screen.input", "clipboard.write"):
        try:
            text = json.dumps(params, ensure_ascii=False)
        except (TypeError, ValueError):
            text = str(params)
        return REFUSAL if _names(text, "\\\\", saved) else None
    return None


def explorer_title(title: str, saved: dict | None = None) -> bool:
    """Si una ventana del Explorador enseña una carpeta cerrada: por su nombre o por su ruta en el título."""
    if not active(saved) or not title:
        return False
    shown = title.split(" - ")[0].split(" – ")[0].strip().casefold()
    if not shown:
        return False
    for folder in roots(saved):
        low = folder.casefold()
        if shown == low or shown.startswith(low + "\\") or shown == os.path.basename(low):
            return True
    return False
