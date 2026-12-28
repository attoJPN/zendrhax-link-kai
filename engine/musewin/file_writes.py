"""Las escrituras por trozos de Muse (``file.write``) en Windows.

El SDK reparte el trabajo: su ``Executor`` lleva la cuenta de las escrituras a medias (de quién son, cuál sustituye a
cuál, qué se borra al cambiar de dueño) y ``fileops`` toca los archivos. Lo segundo no funciona en Windows: abre cada
cosa relativa a una carpeta ya abierta (``dir_fd``) y mira dueños y permisos de Unix. Aquí se hace eso mismo con lo
que ofrece Windows, contestando igual, para que lo primero se use tal cual.

- Cada escritura va a un archivo nuevo, de nombre al azar, en la carpeta de destino. Ocupa su sitio de una vez, con
  el último trozo y si su SHA-256 es el que Muse dijo.
- Entre trozos no queda nada abierto. Cada trozo comprueba que el archivo sigue siendo el mismo, en la misma carpeta
  y con un solo nombre; si no, la escritura se acaba.
- Un trozo que falla se deshace: el archivo queda como estaba y Muse puede mandarlo otra vez.
- Sin permiso para reemplazar, ``os.rename`` se niega si ya hay algo con ese nombre: en Windows es un solo paso,
  también donde no hay enlaces duros (FAT, exFAT).

El motor ya corre como el usuario, así que todo pasa en este proceso.
"""

from __future__ import annotations

import base64
import hashlib
import os
import stat
import time

from musegadget import fileops
from musegadget.fileops import FileOpError, MaybePublished, NotWritten

_BUSY = (32, 33)                # otro programa tiene el archivo cogido (ERROR_SHARING_VIOLATION, ERROR_LOCK_VIOLATION)
_TRIES, _WAIT_S = 10, 0.1       # lo que se espera a que lo suelte
_BINARY = getattr(os, "O_BINARY", 0) | getattr(os, "O_NOINHERIT", 0)


def key(path: object) -> str | None:
    """Con qué nombre se recuerda una escritura a medias: el mismo archivo escrito de otra manera (mayúsculas, ``/``,
    ``..``) es la misma, como lo es para Windows."""
    if not isinstance(path, str):
        return None
    return os.path.normcase(os.path.normpath(path)) if os.path.isabs(path) else path


def _identity(info: os.stat_result) -> list:
    return [info.st_dev, info.st_ino]


def _is(path: str, identity: list) -> bool | None:
    """Si en ``path`` está ese archivo. ``None``: no se pudo mirar."""
    try:
        return _identity(os.lstat(path)) == identity
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError:
        return None


def _patiently(work):
    """Hace algo con un archivo; si otro programa lo tiene cogido, espera un momento antes de rendirse."""
    for _ in range(_TRIES - 1):
        try:
            return work()
        except OSError as exc:
            if getattr(exc, "winerror", None) not in _BUSY:
                raise
            time.sleep(_WAIT_S)
    return work()


def _remove(path: str, identity: list) -> bool:
    """Borra el archivo de una escritura si sigue siendo ese. ``False``: sigue ahí y no se pudo."""
    def work() -> None:
        if _identity(os.lstat(path)) == identity:
            os.unlink(path)
    try:
        _patiently(work)
    except (FileNotFoundError, NotADirectoryError):
        pass
    except OSError:
        return False
    return True


def _asked(request: dict) -> tuple[str, int, bytes]:
    """La petición, revisada antes de tocar nada: si está mal, la escritura a medias sigue como estaba."""
    try:
        path = request.get("path")
        if not isinstance(path, str) or not os.path.isabs(path):
            raise FileOpError("path must be an absolute path")
        offset = int(request.get("offset") or 0)
        data = base64.b64decode(request.get("data_b64") or "", validate=True)
        if len(data) > fileops.MAX_CHUNK_BYTES:
            raise FileOpError(f"chunk larger than {fileops.MAX_CHUNK_BYTES} bytes")
        if offset < 0:
            raise FileOpError("offset must be >= 0")
        if os.path.basename(path) in ("", ".", "..") or "\0" in path:
            raise FileOpError("path must name a file")
    except (FileOpError, ValueError, TypeError) as exc:
        raise NotWritten(str(exc) or type(exc).__name__) from None
    return path, offset, data


def _start(head: str, name: object) -> tuple[int, dict]:
    name = name if fileops._is_name(name) else fileops.new_name()
    parent = _identity(os.stat(head))
    fd = os.open(os.path.join(head, name), os.O_RDWR | os.O_CREAT | os.O_EXCL | _BINARY, 0o600)
    return fd, {"dir": "", "name": name, "file": _identity(os.fstat(fd)), "sub": None, "parent": parent}


def _reopen(head: str, record: object) -> int:
    """El archivo de una escritura ya empezada, si sigue siendo el suyo."""
    if (not isinstance(record, dict) or not fileops._is_name(record.get("name"))
            or not isinstance(record.get("file"), list)):
        raise FileOpError(fileops.NO_WRITE)
    try:
        if _identity(os.stat(head)) != record.get("parent"):
            raise NotWritten("the target directory isn't the write's now; send the chunk again")
        fd = _patiently(lambda: os.open(os.path.join(head, record["name"]), os.O_RDWR | _BINARY))
    except FileNotFoundError:
        if os.path.isdir(head):
            raise FileOpError(fileops.NO_WRITE) from None
        raise NotWritten("couldn't open the target directory; send the chunk again") from None
    except OSError as exc:
        raise NotWritten(f"couldn't open the write's file ({type(exc).__name__}); send the chunk again") from None
    info = os.fstat(fd)
    if _identity(info) != record["file"] or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        os.close(fd)
        raise FileOpError(fileops.NO_WRITE)
    return fd


def _undo(partial: str, record: dict, offset: int, why: str) -> None:
    """Deja el archivo como estaba antes del trozo, para que Muse lo mande otra vez. Siempre lanza."""
    try:
        fd = _patiently(lambda: os.open(partial, os.O_RDWR | _BINARY))
        try:
            if _identity(os.fstat(fd)) != record["file"]:
                raise OSError("not the write's file")
            os.ftruncate(fd, offset)
        finally:
            os.close(fd)
    except OSError:
        raise FileOpError(f"couldn't undo a failed chunk ({why})") from None
    raise NotWritten(f"chunk not written ({why}); send it again")


def _in_use(exc: OSError, path: str) -> bool:
    """Si el destino no se dejó reemplazar porque otro programa lo tiene abierto. Windows contesta entonces «acceso
    denegado», igual que con uno de solo lectura o sin permiso: cambiarle el nombre por el mismo, que no hace nada,
    sí dice cuál de los dos es."""
    if getattr(exc, "winerror", None) != 5:
        return getattr(exc, "winerror", None) in _BUSY
    try:
        os.rename(path, path)
    except OSError as why:
        return getattr(why, "winerror", None) in _BUSY
    return False


def _publish(partial: str, path: str, record: dict, offset: int, overwrite: bool) -> None:
    """El archivo ocupa su sitio, en un solo paso."""
    try:
        for left in reversed(range(_TRIES)):
            try:
                return (os.replace if overwrite else os.rename)(partial, path)
            except OSError as exc:
                if not left or isinstance(exc, FileExistsError) or not _in_use(exc, path):
                    raise
                time.sleep(_WAIT_S)
    except FileExistsError:
        raise FileOpError("file exists and overwrite is false") from None
    except OSError as exc:
        failed = exc
    # Falló, pero en una carpeta de red puede haberse hecho: se mira dónde está el archivo.
    if _is(path, record["file"]):
        return
    if _is(partial, record["file"]) is not True:
        raise MaybePublished(record) from None
    if _in_use(failed, path):
        _undo(partial, record, offset, "another program is using the file")
    raise FileOpError(failed.strerror or type(failed).__name__) from None


def _write(request: dict, path: str, partial: str, fd: int, record: dict, offset: int, data: bytes) -> dict:
    final = bool(request.get("final"))
    try:
        size = os.fstat(fd).st_size
        if size != offset:
            raise NotWritten(f"expected offset {size}, got {offset}")
        try:
            os.lseek(fd, offset, os.SEEK_SET)
            view = memoryview(data)
            while view:
                view = view[os.write(fd, view):]
            os.fsync(fd)
            digest = hashlib.sha256()
            if final:
                os.lseek(fd, 0, os.SEEK_SET)
                for block in iter(lambda: os.read(fd, 1 << 20), b""):
                    digest.update(block)
        except OSError as exc:
            failed = exc
        else:
            failed = None
    finally:
        os.close(fd)            # Windows no deja cambiar de nombre un archivo abierto
    if failed is not None:
        _undo(partial, record, offset, failed.strerror or type(failed).__name__)
    if not final:
        return {"path": path, "received": offset + len(data), "complete": False}
    expected = request.get("sha256")
    if expected and str(expected).lower() != digest.hexdigest():
        raise FileOpError("sha256 mismatch; write discarded")
    _publish(partial, path, record, offset, bool(request.get("overwrite", True)))
    return {"path": path, "size": offset + len(data), "sha256": digest.hexdigest(), "complete": True}


def write(request: dict) -> dict:
    path, offset, data = _asked(request)
    head, tail = os.path.split(path)
    if offset:
        record = request.get(fileops.UPLOAD)
        fd = _reopen(head, record)
    else:
        if request.get("create_parents"):
            os.makedirs(head, exist_ok=True)
        fd, record = _start(head, request.get(fileops.NAME))
    partial = os.path.join(head, record["name"])
    try:
        result = _write(request, path, partial, fd, record, offset, data)
    except MaybePublished:
        raise                   # no se sabe cuál de los dos es: no se toca ninguno
    except BaseException as exc:
        if not offset or not isinstance(exc, NotWritten):       # se acabó: no queda nada suyo
            if not _remove(partial, record["file"]) and isinstance(exc, Exception):
                exc.left_record = record        # que lo borre luego el servicio
        raise
    if not offset:
        result[fileops.UPLOAD] = record
    # Otras escrituras a medias del mismo archivo, llamado de otra manera: esta las sustituye.
    same = [name for parent, name in request.get(fileops.VARIANTS) or []
            if parent == record["parent"] and isinstance(name, str) and os.path.normcase(name) == os.path.normcase(tail)]
    if same:
        result[fileops.ALIASES] = same
    return result


def drop(request: dict) -> dict:
    """Borra el archivo de una escritura que ya no sigue, si todavía es el suyo."""
    path, record = request.get("path"), request.get(fileops.UPLOAD)
    if not isinstance(path, str) or not os.path.isabs(path):
        raise FileOpError("path must be an absolute path")
    if not isinstance(record, dict) or not fileops._is_name(record.get("name")):
        return {}
    partial = os.path.join(os.path.dirname(path), record["name"])
    identity = record.get("file")
    if identity is None:        # no se llegó a saber cuál era: su nombre, al azar, solo lo pudo poner esta escritura
        try:
            identity = _identity(os.lstat(partial))
        except (FileNotFoundError, NotADirectoryError):
            return {}
    if not _remove(partial, identity):
        raise FileOpError("couldn't remove the write's file")
    return {}


OPERATIONS = {"read": fileops.read, "write": write, "drop": drop}


def run(op: str, request: dict) -> dict:
    """Lo que contesta el proceso hijo del SDK (``fileops.main``), con las mismas señales para su ``Executor``."""
    try:
        return {"ok": True, "payload": OPERATIONS[op](request)}
    except (FileOpError, OSError, ValueError, KeyError) as exc:
        result = {"ok": False, "error": str(exc) or type(exc).__name__}
        if isinstance(exc, NotWritten):
            result[fileops.RETRY] = True
        elif isinstance(exc, MaybePublished):
            result.update({fileops.MAYBE: True, fileops.UPLOAD: exc.record})
        left = getattr(exc, "left_record", None)
        if left is not None:
            result.update({fileops.UPLOAD: left, fileops.LEFT: True})
        return result
