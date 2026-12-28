"""Prepara el SDK de Linux para ejecutarse en Windows.

Estas cosas del SDK no funcionan en Windows tal cual:

- ``config.py`` importa ``fcntl`` para el bloqueo entre procesos.
- ``executor.py`` importa ``pwd`` (cuentas de Unix).
- El estado vive en ``/var/lib/musegadget``.
- ``tls.py`` lee el almacén de certificados como lo hace OpenSSL en Linux
  (archivo y carpeta de CA), que en Windows no existen.
- ``config.py`` guarda las credenciales en claro, confiando en los permisos de
  root; aquí se cifran con Windows (``secret_store``).
- ``config.py`` asegura cada guardado abriendo la carpeta con ``os.open``, que
  en Windows falla siempre: sin sustituirlo, ningún guardado terminaría bien.

Aquí se sustituyen sin tocar el código de ``vendor/``. La ejecución de
comandos (bash, procesos de Unix) se sustituye aparte, en ``executor_win.py``.
"""

from __future__ import annotations

import errno
import os
import ssl
import sys
import time
import types
from pathlib import Path

VENDOR_SRC = Path(__file__).resolve().parents[2] / "vendor" / "muse-gadget-sdk" / "linux" / "src"
APP_DIR_NAME = "MuseWindows"

_installed = False


def default_state_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / APP_DIR_NAME / "state"


def _fcntl_shim() -> types.ModuleType:
    """``fcntl.flock`` con ``LockFileEx``: exclusivo o compartido, y se suelta al cerrar el archivo. Sin espera
    (``LOCK_NB``), lo que otro tiene cogido es ``BlockingIOError``, que es lo que el SDK distingue de un fallo."""
    import ctypes
    import msvcrt
    from ctypes import wintypes

    class Overlapped(ctypes.Structure):
        _fields_ = [("internal", ctypes.c_size_t), ("internal_high", ctypes.c_size_t),
                    ("offset", wintypes.DWORD), ("offset_high", wintypes.DWORD), ("event", wintypes.HANDLE)]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LockFileEx.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
                                    ctypes.POINTER(Overlapped)]
    kernel32.UnlockFileEx.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
                                      ctypes.POINTER(Overlapped)]
    kernel32.LockFileEx.restype = kernel32.UnlockFileEx.restype = wintypes.BOOL
    at_once, exclusive = 0x1, 0x2                   # LOCKFILE_FAIL_IMMEDIATELY, LOCKFILE_EXCLUSIVE_LOCK
    held_elsewhere, not_locked = (33, 997), 158     # ERROR_LOCK_VIOLATION o ERROR_IO_PENDING; ERROR_NOT_LOCKED

    module = types.ModuleType("fcntl")
    module.LOCK_SH, module.LOCK_EX, module.LOCK_NB, module.LOCK_UN = 1, 2, 4, 8

    def flock(fd: int, operation: int) -> None:
        handle = msvcrt.get_osfhandle(fd)
        if operation & module.LOCK_UN:
            if not kernel32.UnlockFileEx(handle, 0, 1, 0, ctypes.byref(Overlapped())):
                code = ctypes.get_last_error()
                if code != not_locked:
                    raise ctypes.WinError(code)
            return
        flags = at_once if operation & module.LOCK_SH else at_once | exclusive
        while not kernel32.LockFileEx(handle, flags, 0, 1, 0, ctypes.byref(Overlapped())):
            code = ctypes.get_last_error()
            if code not in held_elsewhere:
                raise ctypes.WinError(code)
            if operation & module.LOCK_NB:
                raise BlockingIOError(errno.EWOULDBLOCK, "the lock is held elsewhere")
            time.sleep(0.05)        # así Ctrl+C sigue funcionando mientras se espera

    module.flock = flock
    return module


def _pwd_shim() -> types.ModuleType:
    """``executor.py`` importa ``pwd``; en Windows los comandos corren como el usuario actual."""
    import getpass

    module = types.ModuleType("pwd")

    def entry(_key: object = None) -> types.SimpleNamespace:
        return types.SimpleNamespace(pw_name=getpass.getuser(), pw_uid=0, pw_gid=0,
                                     pw_dir=str(Path.home()))

    module.getpwnam = module.getpwuid = entry
    return module


def _sync_dir_windows(directory) -> None:
    """Lo que hace ``config._sync_dir`` (que el cambio de nombre de un archivo recién guardado aguante un corte de
    luz), con lo que Windows ofrece: vaciar a disco la carpeta. Si Windows no deja, no se hace y no es un error: el
    archivo ya está escrito y vaciado, y el SDK también sigue cuando un sistema de archivos no sabe hacerlo."""
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                     wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.FlushFileBuffers.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    # GENERIC_WRITE, compartida con todos, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS (lo que permite abrir una carpeta).
    handle = kernel32.CreateFileW(str(directory), 0x40000000, 0x7, None, 3, 0x02000000, None)
    if handle is None or handle == wintypes.HANDLE(-1).value:
        return
    try:
        kernel32.FlushFileBuffers(handle)
    finally:
        kernel32.CloseHandle(handle)


def _windows_trust_store_check(tls_module) -> None:
    """Misma comprobación que el SDK (raíces comprometidas), sobre el almacén de Windows.

    Python en Windows confía en los almacenes ROOT y CA del sistema, que
    ``ssl.create_default_context()`` carga. Se revisan esos mismos certificados.
    """

    def check_trust_store() -> list[str] | None:
        try:
            ders = ssl.create_default_context().get_ca_certs(binary_form=True)
        except (OSError, ssl.SSLError):
            return None
        if not ders:
            return None
        return sorted({name for der in ders if (name := tls_module.distrusted_name(der))})

    tls_module.check_trust_store = check_trust_store


def install() -> None:
    global _installed
    if _installed:
        return
    if not VENDOR_SRC.is_dir():
        raise RuntimeError(f"Falta el SDK oficial en {VENDOR_SRC}")
    if str(VENDOR_SRC) not in sys.path:
        sys.path.insert(0, str(VENDOR_SRC))
    if sys.platform == "win32":
        sys.modules.setdefault("fcntl", _fcntl_shim())
        sys.modules.setdefault("pwd", _pwd_shim())
        if not hasattr(os, "O_NOFOLLOW"):
            os.O_NOFOLLOW = 0       # Windows no la tiene; el SDK la suma a las demás al guardar sus archivos
    os.environ.setdefault("MUSEGADGET_STATE_DIR", str(default_state_dir()))

    if sys.platform == "win32":
        from musegadget import config, tls
        from musewin import secret_store

        _windows_trust_store_check(tls)
        config._sync_dir = _sync_dir_windows
        secret_store.install(config)
    _installed = True


def use_windows_bluetooth() -> None:
    """Hace que ``musegadget.pair`` use el servidor Bluetooth de Windows en lugar del de BlueZ."""
    from musewin import ble_server_win

    sys.modules["musegadget.ble_server"] = ble_server_win
