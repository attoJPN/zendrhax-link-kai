"""Si una ruta se queda en los discos de este PC.

Abrir (o solo mirar) ``\\\\equipo\\carpeta`` hace que Windows mande a ese equipo tu usuario y la huella de tu
contraseña (NTLM). Una ruta que parece de aquí también puede llevar fuera, por un enlace o un junction: aquí se
mira cada trozo sin seguirlo.
"""
from __future__ import annotations

import ctypes
import os
import re
import socket

_NAME_SURROGATE = 0x20000000    # el punto de análisis lleva a otra ruta; los de OneDrive y parecidos, no


def stays_local(path: str, depth: int = 0) -> bool:
    """Si ``path`` no pasa por un enlace o junction que lleve a otro equipo. Mira cada trozo sin seguirlo
    (``lstat``, ``readlink``): seguirlo ya mandaría tu usuario al otro equipo."""
    if depth > 8:
        return False
    # Dentro de un enlace, Windows no deshace «..» antes de seguirlo: en «enlace\\..\\x» pasa por «enlace»
    # aunque la ruta escrita parezca no tocarlo. Un destino así no se sigue.
    if depth and re.search(r"(^|[\\/])\.\.?([\\/]|$)", path):
        return False
    current = os.path.abspath(path)
    parts = []
    while True:
        head, tail = os.path.split(current)
        if not tail:
            parts.append(head)
            break
        parts.append(tail)
        current = head
    walked = ""
    for part in reversed(parts):
        walked = os.path.join(walked, part) if walked else part
        try:
            info = os.lstat(walked)
        except OSError:
            return True         # no existe: nada que seguir (y quien lo use después no encontrará nada)
        if getattr(info, "st_file_attributes", 0) & 0x400:          # FILE_ATTRIBUTE_REPARSE_POINT
            tag = getattr(info, "st_reparse_tag", 0)
            if isinstance(tag, int) and tag and not tag & _NAME_SURROGATE:
                continue
            try:
                target = os.readlink(walked)
            except OSError:
                return False    # un enlace que no se sabe adónde va
            if target.startswith("\\\\?\\") and not target.startswith("\\\\?\\UNC"):
                target = target[4:]
            if not on_this_pc(target) or not stays_local(target, depth + 1):
                return False
    return True


def on_this_pc(path: str) -> bool:
    if not re.match(r"^[A-Za-z]:[\\/]", path) or path[2:].startswith(("\\\\", "//")):
        return False
    try:
        kind = ctypes.windll.kernel32.GetDriveTypeW(path[:3])
    except (AttributeError, OSError):
        return True
    return kind not in (4, 1)       # DRIVE_REMOTE, DRIVE_NO_ROOT_DIR


# --- Otros equipos: no se toca una ruta suya hasta que el dueño diga que sí ---

UNKNOWN = "?"               # un enlace que no se sabe adónde va
_granted: set[str] = set()  # los equipos que el dueño aceptó, hasta que se cierre la app


def _unc_host(path: str) -> str | None:
    """El equipo de ``\\\\equipo\\...``, también escrito ``\\\\?\\UNC\\equipo``; None si no es una ruta de red."""
    text = path.replace("/", "\\")
    if text[:8].lower() in ("\\\\?\\unc\\", "\\\\.\\unc\\", "\\??\\unc"):
        text = "\\\\" + text[8:].lstrip("\\")
    elif text.startswith(("\\\\?\\", "\\\\.\\", "\\??\\")):
        rest = text[4:]
        if re.match(r"^[A-Za-z]:(\\|$)", rest) or rest.lower().startswith("volume{"):
            return None
        return UNKNOWN      # \\?\GLOBALROOT\Device\Mup\equipo y parecidos
    if not text.startswith("\\\\"):
        return None
    host = text.lstrip("\\").split("\\", 1)[0].strip().lower()
    here = {"localhost", "127.0.0.1", "::1", socket.gethostname().lower()}
    return None if host in here else host or UNKNOWN


def foreign(path: object) -> str | None:
    """El equipo al que lleva una ruta, por sí misma o por un enlace de en medio; None si se queda aquí.

    Solo mira cada trozo en los discos de este PC, sin seguirlo. Una unidad de red (``Z:``) no cuenta: la
    conectó el dueño, y Windows ya entra en ella con su cuenta."""
    if not isinstance(path, str) or not path.strip():
        return None
    text = path.strip()
    host = _unc_host(text)
    if host is not None:
        return host
    if re.match(r"^\\\\[?.]\\", text.replace("/", "\\")):
        text = text[4:]
    if text.replace("/", "\\").startswith("\\\\"):
        return None             # \\localhost: es este PC
    drive, rest = os.path.splitdrive(os.path.abspath(text))
    spot, pending, steps, links = drive + "\\", re.split(r"[\\/]+", rest), 0, 0
    while pending:
        steps += 1
        part = pending.pop(0)
        if steps > 1000 or links > 40:
            return UNKNOWN
        if part in ("", "."):
            continue
        if part == "..":
            spot = os.path.dirname(spot)
            continue
        ahead = os.path.join(spot, part)
        try:
            info = os.lstat(ahead)
        except (FileNotFoundError, NotADirectoryError, ValueError):
            return None         # no existe: no hay nada que seguir
        except OSError:
            spot = ahead        # no se deja mirar, así que tampoco es un enlace que se pueda abrir
            continue
        tag = getattr(info, "st_reparse_tag", 0)
        if not getattr(info, "st_file_attributes", 0) & 0x400 or isinstance(tag, int) and tag and not tag & _NAME_SURROGATE:
            spot = ahead
            continue
        links += 1
        try:
            target = os.readlink(ahead)
        except (OSError, ValueError):
            return UNKNOWN
        host = _unc_host(target)
        if host is not None:
            return host
        target = re.sub(r"^(\\\\[?.]\\|\\\?\?\\)", "", target.replace("/", "\\"))
        if target.lower().startswith("volume{"):
            spot = ahead        # otro disco de este PC montado en una carpeta
            continue
        if target.startswith("\\\\"):
            return None         # \\localhost
        drive, rest = os.path.splitdrive(target)
        if drive:
            spot = drive + "\\"
        elif rest.startswith("\\"):
            spot = os.path.splitdrive(spot)[0] + "\\"
        # Si no, es relativa a la carpeta del enlace: ``spot``, que ya se miró.
        pending = re.split(r"\\+", rest) + pending
    return None


def opens(path: object) -> bool:
    """Si se puede tocar esa ruta ya: es de este PC, o de un equipo que el dueño aceptó."""
    host = foreign(path)
    return host is None or host in _granted


def grant(host: str) -> None:
    if host and host != UNKNOWN:
        _granted.add(host)


def real(path: str) -> str:
    """``os.path.realpath``, sin salir de este PC: lo de otro equipo se queda como está escrito."""
    return os.path.realpath(path) if opens(path) else os.path.abspath(path)
