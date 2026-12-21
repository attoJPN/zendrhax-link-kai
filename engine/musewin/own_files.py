"""Los archivos de la propia app: Muse no los lee ni los cambia, y si cambian por fuera, se nota.

En la carpeta de datos de la app están los permisos, las reglas de «permitir
siempre», la pausa, el token y las claves del dispositivo, la sesión del chat
y el registro de Actividad. Quien pueda escribir ahí se da permisos a sí mismo
sin pasar por ninguna ventana (lo avisó un usuario el 2026-12-14). Tres frenos:

1. Los comandos de archivos (``file.*``) rechazan siempre lo que esté en esa
   carpeta, diga lo que diga el permiso de archivos. Lo mismo al escribir en la
   carpeta donde está instalado el programa. Solo se deja leer la salida larga
   de un comando, que el propio Muse generó.
2. Un comando (``system.run``) que nombre esa carpeta se pregunta siempre en la
   ventana del PC, aunque los comandos estén en «sin preguntar», y nunca por el
   chat ni con «permitir siempre».
3. Lo que la app guarda lleva un sello (la huella de lo guardado). Si el
   archivo deja de coincidir con lo que la app tiene en memoria, se repone y se
   avisa al dueño; si no coincide con su sello al arrancar, se cambió con la app
   cerrada y se vuelve a lo seguro.

Lo que esto no impide: con los comandos en «sin preguntar», Muse actúa con el
usuario de Windows del dueño y puede escribir donde quiera escondiendo la ruta
(el freno 2 solo lee el texto del comando) y rehacer el sello. Eso lo dice la
app al quitar la pregunta; aquí se cierra el camino fácil y se deja rastro.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import time
from pathlib import Path
from typing import Callable

from musegadget import config

from musewin import local_paths

log = logging.getLogger(__name__)

READS = ("file.read", "file.text", "file.view", "file.doc", "file.glob", "file.grep")
WRITES = ("file.write", "file.edit", "file.create", "file.restore")
COMMANDS = ("system.run", "system.admin")
TAMPER = "app.tamper"       # así se anota en Actividad un cambio hecho por fuera

REFUSAL = ("that is inside the Muse app's own folder (its settings, permissions, keys and records). Only the owner "
           "changes those, from the app: you cannot read or change anything there with file commands, whatever "
           "the permissions say. `device.help` tells you what the app has and what it lets you do")
PROGRAM_REFUSAL = ("that is inside the folder where the Muse app is installed. You cannot change the app's own "
                   "program, whatever the permissions say")

STREAM_REFUSAL = ("that path names an alternate data stream (a ':' after the drive). The file tools only work on "
                  "a file's normal contents: use the path without ':'")

_APP_FILES = ("ZendrhaxLink.exe", "MuseWindows.exe")
_PREFIXES = ("\\\\?\\unc\\", "\\\\?\\", "\\\\.\\")
_ADMIN_SHARE = re.compile(r"\\\\[^\\]+\\([a-z])\$(?:\\|$)")


def data_folder() -> Path:
    """Donde la app guarda lo suyo (``%LOCALAPPDATA%\\MuseWindows``)."""
    return config.state_dir().parent


def program_folder() -> Path | None:
    """Donde está instalada la app; None al ejecutarla desde el código (ahí no hay nada que proteger)."""
    root = Path(__file__).resolve().parents[2]
    return root if any((root / name).is_file() for name in _APP_FILES) else None


def _plain(path: str) -> str:
    plain = os.path.normcase(os.path.abspath(path))
    for prefix in _PREFIXES:
        if plain.startswith(prefix):
            plain = ("\\\\" if "unc" in prefix else "") + plain[len(prefix):]
            break
    # \\equipo\C$\...: el disco C por la puerta de administración. Se cuenta como el disco, sea el equipo que sea.
    share = _ADMIN_SHARE.match(plain)
    if share is not None:
        plain = f"{share.group(1)}:\\{plain[share.end():]}"
    return plain.rstrip("\\") or plain


def canonical(path: str) -> str:
    """La ruta real, con sus mayúsculas: sin \\\\?\\, con nombres largos (no PROGRA~1) y sin enlaces."""
    text = path
    if text[:8].lower() == "\\\\?\\unc\\":
        text = "\\\\" + text[8:]
    elif text[:4] in ("\\\\?\\", "\\\\.\\"):
        text = text[4:]
    try:
        return local_paths.real(text)
    except (OSError, ValueError):
        return os.path.abspath(text)


def stream(path: object) -> bool:
    """Si la ruta nombra un flujo de datos alternativo (``archivo:flujo``, ``archivo::$DATA``)."""
    if not isinstance(path, str):
        return False
    text = path.replace("/", "\\")
    if text[:8].lower() == "\\\\?\\unc\\":
        text = text[8:]
    elif text[:4] in ("\\\\?\\", "\\\\.\\"):
        text = text[4:]
    return ":" in (text[2:] if len(text) > 1 and text[1] == ":" else text)


def _real(path: str) -> str:
    try:
        return _plain(local_paths.real(path))
    except (OSError, ValueError):
        return _plain(path)


def within(path: object, folder: Path | None) -> bool:
    """Si ``path`` es ``folder`` o está dentro, se escriba como se escriba (enlaces, nombres cortos, \\\\?\\...)."""
    if folder is None or not isinstance(path, str) or not path.strip():
        return False
    try:
        bases = {_plain(str(folder)), _real(str(folder))}
        for candidate in (_plain(path), _real(path)):
            if any(candidate == base or candidate.startswith(base + "\\") for base in bases):
                return True
        if not local_paths.opens(path):
            return False        # de otro equipo, sin el sí del dueño: se compara lo escrito y no se toca
        # Por otro camino (\\localhost\C$\..., una unidad montada): se mira si alguna carpeta de la ruta es la misma.
        spot = Path(os.path.abspath(path))
        for parent in (spot, *spot.parents):
            try:
                if os.path.samefile(parent, folder):
                    return True
            except OSError:
                continue
    except (OSError, ValueError):
        return True     # una ruta que no se deja entender no se da por buena
    return False


def refusal(command: str, params: dict, where: Callable[[str, dict], str] | None = None,
            readable: Callable[[object], bool] | None = None) -> str | None:
    """Por qué un comando de archivos no se ejecuta, o None si no toca nada de la app."""
    if command not in READS and command not in WRITES:
        return None
    path = params.get("path")
    if command in ("file.glob", "file.grep") and where is not None:
        try:
            path = where(command, params) or path
        except Exception:
            pass
    if not isinstance(path, str) or not path.strip():
        return None
    if stream(path):
        return STREAM_REFUSAL
    if within(path, data_folder()):
        if command in READS and readable is not None and readable(path):
            return None
        return REFUSAL
    if command in WRITES and within(path, program_folder()):
        return PROGRAM_REFUSAL
    return None


def shut() -> tuple[str, ...]:
    """Las carpetas en las que una búsqueda no entra, listas para comparar con ``os.path.normcase``."""
    data = data_folder()
    return tuple({_plain(str(data)), _real(str(data))})


def names(command: str, params: dict) -> bool:
    """Un comando cuyo texto nombra la carpeta de la app o la de su programa. Es un freno, no un muro."""
    if command not in COMMANDS:
        return False
    text = " ".join(str(params.get(key) or "") for key in ("command", "cwd")).casefold().replace("/", "\\")
    data, program = data_folder(), program_folder()
    # Y las variables que cambian dónde guarda la app lo suyo o cómo abre el chat (setx MUSEGADGET_STATE_DIR...).
    marks = {data.name.casefold(), _plain(str(data)).casefold(), "programs\\zendrhaxlink", "musewi~",
             "musegadget_", "musewin_", "webview2_"}
    if program is not None:
        marks.add(_plain(str(program)).casefold())
    return any(mark and mark in text for mark in marks)


# --- El sello: la huella de lo último que la app guardó en un archivo ---

def _seal_path(path: Path) -> Path:
    return path.with_name(path.name + ".seal")


def _print_of(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except FileNotFoundError:
        return "absent"


def seal(path: Path) -> None:
    """Tras guardar ``path`` (o quitarlo): se anota su huella. Nunca lanza."""
    try:
        mark = _seal_path(path)
        mark.parent.mkdir(parents=True, exist_ok=True)
        partial = mark.with_name(mark.name + ".tmp")
        partial.write_text(_print_of(path), encoding="ascii")
        os.replace(partial, mark)
    except OSError as exc:
        log.warning("could not seal %s: %s", path.name, type(exc).__name__)


SEALED, UNSEALED, BROKEN, UNREADABLE = "sealed", "unsealed", "broken", "unreadable"
_SEAL_TRIES, _SEAL_WAIT_S = 4, 0.1     # un antivirus o una copia pueden tenerlo ocupado un instante


def seal_state(path: Path) -> str:
    """Qué dice el sello de ``path``: coincide, no hay sello (una versión anterior), no coincide, o está y no se
    deja leer. Que no se pueda leer NO es que no haya: sin poder comprobarlo, el archivo no se da por bueno."""
    mark = _seal_path(path)
    kept = None
    for attempt in range(_SEAL_TRIES):
        try:
            kept = mark.read_text(encoding="ascii").strip()
            break
        except FileNotFoundError:
            return UNSEALED
        except ValueError:          # no es una huella: lo escribió otro
            return BROKEN
        except OSError:
            if attempt + 1 < _SEAL_TRIES:
                time.sleep(_SEAL_WAIT_S)
    if kept is None:
        log.warning("the seal of %s is there but cannot be read", path.name)
        return UNREADABLE
    try:
        return SEALED if kept == _print_of(path) else BROKEN
    except OSError:
        return BROKEN


def broken(path: Path) -> bool:
    """El archivo no es el que la app guardó, o no se puede comprobar. Sin sello (una versión anterior) se da por bueno."""
    return seal_state(path) in (BROKEN, UNREADABLE)
