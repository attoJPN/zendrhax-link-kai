"""El modo aislado: los comandos de Muse se ejecutan con el nivel de integridad Bajo de Windows y una barrera propia.

El dueño lo enciende en la app (Permisos > Modo aislado, ``lock.isolated``); viene apagado. Con él:

- Los comandos (``system.run``), las terminales que abren y los servidores MCP que arranca la app nacen con el nivel
  Bajo (``isolated_launch``). Es la misma cuenta de Windows: no hace falta otro usuario ni ser administrador.
- Cada carpeta cerrada (``folder_lock``: las personales y las elegidas), cada proyecto cerrado y la carpeta de datos de
  la app llevan una marca de Windows, «lo de nivel Bajo no lee, ni escribe, ni ejecuta» (``CLOSED``). La comprueba
  Windows al abrir cada archivo, llegue como llegue el comando: con otra ruta, con un enlace, con otro programa.
- Un proceso de nivel Bajo no escribe en casi ningún sitio. Se le abren (``OPEN``) los proyectos del dueño que no
  estén en solo lectura ni cerrados. Lo temporal y las cachés van a ``LocalLow\\ZendrhaxLink``, que Windows ya
  tiene para los procesos de nivel Bajo (``work_folder``).
- Las carpetas de datos de las apps excluidas y de los gestores de contraseñas llevan otra cosa (``bar``): un
  permiso que niega todo al grupo ``BARRIER``, que solo llevan los programas aislados (``isolated_launch``). La
  marca de «cerrado» no sirve ahí: esas apps tienen procesos propios de nivel Bajo y dejarían de funcionar. La
  barrera solo la ve lo que lanza Muse. Las carpetas donde están instaladas (Archivos de programa) no son del
  dueño y no se pueden tocar: no la llevan, y tampoco guardan sus datos.
- ``system.admin`` se rechaza: un comando de administrador no pasa por nada de esto.

Lo que se probó desde un proceso aislado contra una carpeta cerrada, todo negado: leerla con PowerShell, cmd, Python y
robocopy, la ruta ``\\\\?\\``, un enlace duro, quitar la marca (icacls, Set-Acl, takeown), pedírselo al Explorador por
COM, una tarea programada, WMI, BITS, ``\\\\localhost\\C$`` y WSL.

Lo que no cierra, y la app lo dice:

- Un archivo *movido* dentro de una carpeta cerrada desde la misma unidad conserva su marca anterior. Un vigilante
  (``_Watch``) se la pone en cuanto llega; al arrancar y al cambiar algo se repasan todas.
- El ratón y el teclado (``screen.input``) actúan en la sesión del dueño, con su nivel.
- Un comando aislado puede fotografiar la pantalla. No lee el portapapeles ni los títulos de otras ventanas.
- Un programa del dueño que atienda por la red del propio PC no está aislado: un servidor MCP por dirección, o
  Blender y Unity detrás de su servidor MCP. Lo que ese programa pueda leer, lo puede leer su herramienta.
- Las carpetas del sistema (``lock.system``) no llevan marca: Windows las necesita y no son del dueño.
- Un archivo de una app excluida que tenga permisos propios (herencia cortada) no hereda la barrera: se le pone a
  él al repasar la carpeta, una vez por arranque. Uno movido dentro después la recibe en el repaso siguiente.
- Los archivos sueltos de contraseñas de los navegadores (``Login Data``) solo quedan cerrados si el dueño excluye
  el navegador: sin eso sigue el freno de ``vaults``.
- Con el token restringido Windows no presta su TLS: ``curl.exe`` y las descargas de PowerShell y .NET fallan. A
  git se le pide OpenSSL (``environment``); node, npm y Python traen el suyo.
- Mientras una carpeta esté cerrada, tampoco la leen por su cuenta las apps de la Tienda, que son de nivel Bajo.
- En una unidad sin permisos de Windows (FAT, exFAT, muchas de red) la marca no se puede poner: se avisa (``failed``).
"""

from __future__ import annotations

import ctypes
import functools
import json
import logging
import os
import re
import sys
import threading
from ctypes import byref, wintypes
from pathlib import Path
from typing import Callable

from musewin import exclusions, folder_lock, vaults
from musewin.isolated_launch import BARRIER

log = logging.getLogger(__name__)

KEY = "lock.isolated"
ON = "allow"
CLOSED = "S:(ML;OICI;NRNWNX;;;ME)"      # por debajo del nivel Medio: ni leer, ni escribir, ni ejecutar
OPEN = "S:(ML;OICI;NW;;;LW)"            # el nivel Bajo puede escribir
PLAIN = "S:(ML;OICI;NW;;;ME)"           # como una carpeta sin marca: para lo que vive dentro de una cerrada
_LABELS = {"closed": CLOSED, "open": OPEN, "plain": PLAIN}
LAUNCHER = Path(__file__).with_name("isolated_launch.py")
STATE_FILE = "isolation.json"
WORK = "ZendrhaxLink"                   # dentro de LocalLow: lo temporal y las cachés de los comandos aislados
_OPEN_DATA = ("sessions", "watches")    # lo que los comandos de Muse escriben de la app
_PLAIN_DATA = ("WebView2",)             # el navegador del chat usa procesos de nivel Bajo
_OPEN_LEVELS = ("general", "ask", "edit", "free")

ADMIN_REFUSAL = ("isolated mode is on: administrator commands are off, because they would run outside the "
                 "isolation. Tell the owner; only they can turn isolated mode off in the app (Permissions > "
                 "Isolated mode).")
TOPIC = """\
Isolated mode is ON. The owner turned it on in the app; only they can turn it off.

- Your commands (`system.run`, the terminals of `muse-session`, MCP servers the app starts) run at Windows' Low
  integrity level. They read most of the PC, but Windows itself refuses the folders the owner closed, whatever
  path or program is used. Do not look for a way around: there is none, and the owner does not want one.
- They can only WRITE inside these folders: {open}. Elsewhere "Access is denied" is expected: it is not a bug.
  Work inside a project folder (`cwd`), or ask the owner to add the folder as a project in the app.
- The temporary folder of your commands is %TEMP% (already pointed at a folder you can write). The caches of
  npm, pip and uv are there too: the first run of a tool may download again.
- Programs that install things or save settings for the whole PC (installers, `winget`, `npm -g`, the registry)
  will fail. Tell the owner what to run themselves.
- Windows also refuses your commands the data folders of the apps the owner excluded and of password managers.
- `curl.exe`, `Invoke-WebRequest` and .NET downloads fail (Windows' own TLS is not lent to isolated programs).
  Download with git, node, npm or python instead.
- A command cannot read the clipboard: use `clipboard.read`.
- `system.admin` is off while isolated mode is on.
- `file.write` and the other file tools still work anywhere your permissions allow; outside the folders above
  the owner is always asked.
"""

current: Callable[[], dict] = lambda: {}

_SE_FILE_OBJECT = 1
_LABEL_INFORMATION = 0x10
_DACL_INFORMATION = 0x4
_PROTECTED = 0x1000             # SE_DACL_PROTECTED: no hereda los permisos de su carpeta
_lock = threading.Lock()
_busy = threading.Lock()
_status: dict = {"busy": False, "closed": [], "open": [], "failed": [], "barred": []}
_passed: set[str] = set()       # las carpetas ya repasadas desde que arrancó este motor


def enabled(saved: dict | None = None) -> bool:
    saved = current() if saved is None else saved
    return saved.get(KEY) == ON


# --- las marcas de Windows ---

@functools.lru_cache(maxsize=1)
def _advapi():
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p]
    advapi.GetSecurityDescriptorDacl.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(wintypes.BOOL), ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.BOOL)]
    advapi.GetSecurityDescriptorSacl.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(wintypes.BOOL), ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.BOOL)]
    advapi.SetNamedSecurityInfoW.argtypes = [wintypes.LPCWSTR, ctypes.c_int, wintypes.DWORD, ctypes.c_void_p,
                                             ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    advapi.SetNamedSecurityInfoW.restype = wintypes.DWORD
    advapi.GetNamedSecurityInfoW.argtypes = [wintypes.LPCWSTR, ctypes.c_int, wintypes.DWORD, ctypes.c_void_p,
                                             ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
                                             ctypes.POINTER(ctypes.c_void_p)]
    advapi.GetNamedSecurityInfoW.restype = wintypes.DWORD
    advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = [
        ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(wintypes.LPWSTR), ctypes.c_void_p]
    advapi.ConvertStringSidToSidW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p)]
    advapi.GetSecurityDescriptorControl.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.WORD),
                                                    ctypes.POINTER(wintypes.DWORD)]
    advapi.SetEntriesInAclW.argtypes = [wintypes.ULONG, ctypes.c_void_p, ctypes.c_void_p,
                                        ctypes.POINTER(ctypes.c_void_p)]
    advapi.SetEntriesInAclW.restype = wintypes.DWORD
    return advapi


def _free(pointer) -> None:
    if pointer:
        kernel = ctypes.WinDLL("kernel32")
        kernel.LocalFree.argtypes = [ctypes.c_void_p]
        kernel.LocalFree(pointer)


def set_label(path: str | os.PathLike, sddl: str) -> int:
    """Pone la marca ``sddl`` en ``path`` (y Windows la hereda hacia dentro). 0 si salió bien; si no, el error.

    Con ``"S:"`` se quita la propia y vuelve a heredar la de la carpeta que lo contiene."""
    advapi = _advapi()
    descriptor = ctypes.c_void_p()
    if not advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, 1, byref(descriptor), None):
        return ctypes.get_last_error() or 87
    try:
        present, sacl, defaulted = wintypes.BOOL(), ctypes.c_void_p(), wintypes.BOOL()
        advapi.GetSecurityDescriptorSacl(descriptor, byref(present), byref(sacl), byref(defaulted))
        return int(advapi.SetNamedSecurityInfoW(str(path), _SE_FILE_OBJECT, _LABEL_INFORMATION,
                                                None, None, None, sacl))
    finally:
        _free(descriptor)


def label(path: str | os.PathLike) -> str | None:
    """La marca de ``path`` como texto (``S:AI(ML;ID;NWNRNX;;;ME)``), vacía si no lleva; None si no se pudo leer."""
    advapi = _advapi()
    sacl, descriptor, text = ctypes.c_void_p(), ctypes.c_void_p(), wintypes.LPWSTR()
    if advapi.GetNamedSecurityInfoW(str(path), _SE_FILE_OBJECT, _LABEL_INFORMATION, None, None, None,
                                    byref(sacl), byref(descriptor)):
        return None
    try:
        if not advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW(descriptor, 1, _LABEL_INFORMATION,
                                                                           byref(text), None):
            return None
        found = text.value or ""
        _free(ctypes.cast(text, ctypes.c_void_p))
        return found if "(ML;" in found else ""
    finally:
        _free(descriptor)


_ACE = re.compile(r"\(ML;([A-Z]*);([A-Z]*);;;([^)]+)\)")


def _own(text: str | None) -> str:
    """De una marca leída, solo la parte propia (no la heredada), lista para volver a ponerla. Vacía si no hay."""
    kept = [match.group(0) for match in _ACE.finditer(text or "") if "ID" not in match.group(1)]
    return "S:" + "".join(kept) if kept else ""


def _holds(path: str, kind: str) -> bool:
    """Si la carpeta lleva ya, propia, la marca de ese tipo."""
    own = _own(label(path))
    if kind == "closed":
        return "NR" in own and own.endswith(";ME)")
    return own.endswith(";LW)") if kind == "open" else own.endswith(";ME)") and "NR" not in own


def sealed(path: str | os.PathLike) -> bool:
    """Si Windows le niega ``path`` a un proceso aislado: lleva la marca de cerrado, propia o heredada."""
    found = label(path) or ""
    return any("NR" in match.group(2) and match.group(3) in ("ME", "S-1-16-8192") for match in _ACE.finditer(found))


# --- la barrera: lo que se niega solo a los programas aislados ---

class _Trustee(ctypes.Structure):
    _fields_ = [("multiple", ctypes.c_void_p), ("operation", ctypes.c_int), ("form", ctypes.c_int),
                ("type", ctypes.c_int), ("name", ctypes.c_void_p)]


class _Entry(ctypes.Structure):
    _fields_ = [("rights", wintypes.DWORD), ("mode", ctypes.c_int), ("inheritance", wintypes.DWORD),
                ("trustee", _Trustee)]


_DENY = 3
_EVERYTHING = 0x10000000        # GENERIC_ALL
_BARRED = re.compile(r"\(D;[A-Z]*;[^;]*;;;" + re.escape(BARRIER) + r"\)")


def _dacl_text(path: str) -> tuple[str, bool] | None:
    """Los permisos de ``path`` como texto y si los tiene propios (no hereda). None si no se pudieron leer."""
    advapi = _advapi()
    dacl, descriptor, text = ctypes.c_void_p(), ctypes.c_void_p(), wintypes.LPWSTR()
    if advapi.GetNamedSecurityInfoW(path, _SE_FILE_OBJECT, _DACL_INFORMATION, None, None, byref(dacl), None,
                                    byref(descriptor)):
        return None
    try:
        control, revision = wintypes.WORD(), wintypes.DWORD()
        advapi.GetSecurityDescriptorControl(descriptor, byref(control), byref(revision))
        if not advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW(descriptor, 1, _DACL_INFORMATION,
                                                                           byref(text), None):
            return None
        found = text.value or ""
        _free(ctypes.cast(text, ctypes.c_void_p))
        return found, bool(control.value & _PROTECTED)
    finally:
        _free(descriptor)


def barred(path: str | os.PathLike) -> bool:
    """Si ``path`` lleva la barrera, propia o heredada: Windows se lo niega a los programas aislados."""
    found = _dacl_text(str(path))
    return bool(found and _BARRED.search(found[0]))


def _drop_barrier(path: str) -> int:
    """Quita de ``path`` la barrera propia (la heredada se va al quitarla de su carpeta)."""
    found = _dacl_text(path)
    if found is None:
        return 5
    kept = _BARRED.sub(lambda ace: ace.group(0) if "ID" in ace.group(0).split(";")[1] else "", found[0])
    if kept == found[0]:
        return 0
    advapi = _advapi()
    descriptor = ctypes.c_void_p()
    if not advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW(kept, 1, byref(descriptor), None):
        return ctypes.get_last_error() or 87
    try:
        present, dacl, defaulted = wintypes.BOOL(), ctypes.c_void_p(), wintypes.BOOL()
        advapi.GetSecurityDescriptorDacl(descriptor, byref(present), byref(dacl), byref(defaulted))
        # Solo los permisos: si hereda o no se queda como estaba, y Windows vuelve a repartir hacia dentro.
        return int(advapi.SetNamedSecurityInfoW(path, _SE_FILE_OBJECT, _DACL_INFORMATION, None, None, dacl, None))
    finally:
        _free(descriptor)


def _set_barrier(path: str, mode: int = _DENY) -> int:
    advapi = _advapi()
    sid, dacl, descriptor, fresh = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    if not advapi.ConvertStringSidToSidW(BARRIER, byref(sid)):
        return ctypes.get_last_error() or 87
    try:
        code = advapi.GetNamedSecurityInfoW(path, _SE_FILE_OBJECT, _DACL_INFORMATION, None, None, byref(dacl), None,
                                            byref(descriptor))
        if code:
            return int(code)
        entry = _Entry(_EVERYTHING, mode, 3 if os.path.isdir(path) else 0, _Trustee(None, 0, 0, 0, sid))
        code = advapi.SetEntriesInAclW(1, byref(entry), dacl, byref(fresh))
        if code:
            return int(code)
        # Sin tocar si hereda o no: Windows la reparte a lo de dentro que herede.
        return int(advapi.SetNamedSecurityInfoW(path, _SE_FILE_OBJECT, _DACL_INFORMATION, None, None, fresh, None))
    finally:
        _free(descriptor)
        _free(fresh)
        _free(sid)


def _own_rules(root: str):
    """Lo de dentro de ``root`` que tiene permisos propios: no hereda lo que se ponga en ``root``."""
    for folder, names, files in os.walk(root, onerror=lambda error: None):
        for name in (*names, *files):
            path = os.path.join(folder, name)
            found = _dacl_text(path)
            if found and found[1]:
                yield path


def bar(path: str | os.PathLike) -> int:
    """Niega ``path`` y todo lo de dentro a los programas aislados. 0 si salió bien; si no, el error de Windows."""
    code = _set_barrier(str(path))
    if not code and os.path.isdir(path):
        for inner in _own_rules(str(path)):
            if not barred(inner):
                _set_barrier(inner)
    return code


def unbar(path: str | os.PathLike) -> int:
    """Quita la barrera de ``path`` y de lo de dentro."""
    if os.path.isdir(path):
        for inner in list(_own_rules(str(path))):
            _drop_barrier(inner)
    return _drop_barrier(str(path))


# --- qué se marca ---

def _key(path: str) -> str:
    return os.path.normcase(os.path.abspath(path)).rstrip("\\")


def _inside(path: str, folders) -> bool:
    plain = _key(path)
    return any(plain == base or plain.startswith(base + "\\") for base in map(_key, folders))


def _owner_folders(saved: dict, projects: list[dict]) -> dict[str, str]:
    """Las carpetas del dueño que llevan marca: las cerradas y los proyectos donde Muse puede escribir."""
    wanted: dict[str, str] = {}
    closed = list(folder_lock.personal()) if saved.get(folder_lock.PERSONAL) == folder_lock.ON else []
    closed += [folder for folder in folder_lock.chosen(saved) if not folder_lock.too_wide(folder)]
    closed += [item["path"] for item in projects if item.get("access") == "closed" and item.get("path")]
    for folder in closed:
        wanted[_key(folder)] = "closed"
    for item in projects:
        path = item.get("path") or ""
        # Un proyecto dentro de una carpeta cerrada sigue cerrado; uno que contenga lo que la app o Windows
        # necesitan (el perfil entero, un disco) no se abre.
        if (item.get("access", "general") in _OPEN_LEVELS and path and not _inside(path, closed)
                and not folder_lock.too_wide(path)):
            wanted.setdefault(_key(path), "open")
    return wanted


def _app_folders(saved: dict) -> list[str]:
    """Las carpetas de las apps excluidas y de los gestores de contraseñas que hay en este PC."""
    names = frozenset(key[len("block."):] for key, value in saved.items()
                      if key.startswith("block.") and value == "deny")
    found = [str(folder) for folder in exclusions.folders(names)]
    if saved.get(vaults.SWITCH) != "deny":          # el bloqueo de los gestores, puesto de fábrica
        found += [str(folder) for folder in vaults.folders()]
    return found


def plan(saved: dict, projects: list[dict], data: Path) -> dict[str, str]:
    """Qué carpeta lleva qué con estos permisos: ``{ruta: "closed" | "open" | "plain" | "barred"}``."""
    if not enabled(saved):
        return {}
    wanted = _owner_folders(saved, projects)
    for folder in _app_folders(saved):
        # No se le pone a lo que Muse o la app necesitan, ni a lo que ya lleva otra marca del dueño.
        if not folder_lock.too_wide(folder) and not _inside(str(work_folder()), [folder]):
            wanted.setdefault(_key(folder), "barred")
    # La carpeta de datos de la app: cerrada (el token, los permisos, la actividad), salvo lo que los comandos de
    # Muse necesitan escribir y el navegador del chat.
    wanted[_key(str(data))] = "closed"
    for name in _OPEN_DATA:
        wanted[_key(str(data / name))] = "open"
    for name in _PLAIN_DATA:
        wanted[_key(str(data / name))] = "plain"
    return wanted


def writable(projects: list[dict], saved: dict | None = None) -> list[str]:
    """Las carpetas del dueño donde un comando aislado puede escribir (sin las internas de la app)."""
    saved = current() if saved is None else saved
    return sorted(path for path, kind in _owner_folders(saved, projects).items() if kind == "open")


def outside(path: object, projects: list[dict], saved: dict | None = None) -> bool:
    """Si ``path`` queda fuera de lo que el modo aislado deja escribir a los comandos."""
    if not isinstance(path, str) or not path.strip():
        return False
    from musewin import local_paths
    try:
        real = local_paths.real(path)
    except (OSError, ValueError):
        real = path
    return not _inside(real, writable(projects, saved))


# --- ponerlas y quitarlas ---

def _load(data: Path) -> dict[str, dict]:
    try:
        saved = json.loads((data / STATE_FILE).read_text(encoding="utf-8"))
        marks = saved.get("marks") if isinstance(saved, dict) else None
        return {str(k): v for k, v in marks.items() if isinstance(v, dict)} if isinstance(marks, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: Path, marks: dict[str, dict]) -> None:
    target = data / STATE_FILE
    try:
        if not marks:
            target.unlink(missing_ok=True)
            return
        fresh = target.with_suffix(".tmp")
        fresh.write_text(json.dumps({"marks": marks}, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(fresh, target)
    except OSError as exc:
        log.warning("isolation: the list of marks could not be saved (%s)", type(exc).__name__)


def _restore(path: str, before: str, kind: str = "") -> None:
    if kind == "barred":
        if os.path.isdir(path):
            code = unbar(path)
            if code:
                log.warning("isolation: a barrier could not be removed (Windows error %d)", code)
        return
    if os.path.isdir(path):
        code = set_label(path, before or "S:")
        if code:
            log.warning("isolation: a mark could not be removed (Windows error %d)", code)


def sync(saved: dict, projects: list[dict], data: Path) -> dict:
    """Deja las marcas como piden estos permisos: quita las que sobran y pone (o repasa) las demás.

    Repasar una carpeta cerrada vuelve a heredar la marca en todo lo que tenga dentro: así la recibe también lo que
    se movió dentro con el motor apagado. Recorre la carpeta entera, así que se hace una vez por arranque; después,
    mientras la marca siga puesta, de lo que llega se ocupa el vigilante. Devuelve el estado (``status``)."""
    with _busy:
        with _lock:
            _status["busy"] = True
        try:
            wanted = plan(saved, projects, data)
            marks = _load(data)
            for path in sorted(marks, key=len, reverse=True):       # lo de más adentro primero
                if wanted.get(path) != marks[path].get("kind"):
                    _restore(path, str(marks[path].get("before") or ""), str(marks[path].get("kind") or ""))
                    del marks[path]
                    _passed.discard(path)
            _save(data, marks)
            closed, opened, failed, shut = [], [], [], []
            for path in sorted(wanted, key=len):                    # lo de más afuera primero
                kind = wanted[path]
                if kind == "barred":
                    # La carpeta de una app: si no es del dueño (Archivos de programa) Windows no deja, y no es un
                    # fallo: ahí está el programa, no sus datos.
                    if not os.path.isdir(path):
                        continue
                    if path in _passed and barred(path):
                        shut.append(path)
                        continue
                    if path not in marks:
                        marks[path] = {"kind": kind}
                        _save(data, marks)
                    if bar(path):
                        del marks[path]
                    else:
                        _passed.add(path)
                        shut.append(path)
                    continue
                if kind != "closed":
                    try:        # lo que se abre dentro de la carpeta de datos tiene que existir antes de cerrarla
                        if _inside(path, [str(data)]):
                            os.makedirs(path, exist_ok=True)
                    except OSError:
                        pass
                if not os.path.isdir(path):
                    continue
                if path not in marks:
                    marks[path] = {"kind": kind, "before": _own(label(path))}
                    _save(data, marks)      # antes de tocar nada: si esto se corta, se sabe qué deshacer
                code = 0 if path in _passed and _holds(path, kind) else set_label(path, _LABELS[kind])
                if not code:
                    _passed.add(path)
                if code:
                    log.warning("isolation: Windows did not accept the mark on a %s folder (error %d)", kind, code)
                    failed.append(path)
                    del marks[path]
                elif kind == "closed":
                    closed.append(path)
                elif kind == "open":
                    opened.append(path)
            _save(data, marks)
            _watch(closed, set(wanted), data)
            log.info("isolation: %s; %d closed, %d open, %d refused by Windows, %d app folders barred",
                     "on" if enabled(saved) else "off", len(closed), len(opened), len(failed), len(shut))
            inner = [str(data)]         # a la app se le cuentan las carpetas del dueño, no las internas
            with _lock:
                _status.update(closed=[path for path in closed if not _inside(path, inner)],
                               open=[path for path in opened if not _inside(path, inner)], failed=failed,
                               barred=shut)
        finally:
            with _lock:
                _status["busy"] = False
        return status(saved)


def clear(data: Path) -> int:
    """Quita todas las marcas que puso la app (al desinstalar). Devuelve cuántas eran."""
    with _busy:
        marks = _load(data)
        for path in sorted(marks, key=len, reverse=True):
            _restore(path, str(marks[path].get("before") or ""), str(marks[path].get("kind") or ""))
        _save(data, {})
        _passed.clear()
        _watch([], set(), data)
        return len(marks)


def status(saved: dict | None = None) -> dict:
    with _lock:
        return {"event": "isolation", "on": enabled(saved), "busy": _status["busy"],
                "closed": list(_status["closed"]), "open": list(_status["open"]), "failed": list(_status["failed"]),
                "barred": list(_status["barred"])}


# --- lo que llega después a una carpeta cerrada ---

_watches: dict[str, "_Watch"] = {}


class _Watch(threading.Thread):
    """Vigila una carpeta cerrada: a lo que aparece dentro sin la marca (movido desde fuera) se la pone."""

    _LIST, _SHARE, _OPEN, _BACKUP = 0x0001, 0x7, 3, 0x02000000
    _NAMES = 0x1 | 0x2                  # nombres de archivo y de carpeta: crear, mover, renombrar
    _ADDED, _RENAMED = 1, 5

    def __init__(self, root: str, marked: set[str]) -> None:
        super().__init__(name="musewin-isolation-watch", daemon=True)
        self.root, self.marked = root, marked
        self._win = ctypes.WinDLL("kernel32", use_last_error=True)
        self._win.CreateFileW.restype = wintypes.HANDLE
        self._win.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                             wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        self._win.ReadDirectoryChangesW.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, wintypes.BOOL,
                                                       wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                                                       ctypes.c_void_p, ctypes.c_void_p]
        self._win.CancelIoEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
        self._win.CloseHandle.argtypes = [wintypes.HANDLE]
        self._folder = self._win.CreateFileW(root, self._LIST, self._SHARE, None, self._OPEN, self._BACKUP, None)
        self._quit = False

    @property
    def usable(self) -> bool:
        return self._folder not in (None, wintypes.HANDLE(-1).value)

    def stop(self) -> None:
        self._quit = True
        if self.usable:
            self._win.CancelIoEx(self._folder, None)

    def run(self) -> None:
        buffer = ctypes.create_string_buffer(64 * 1024)
        got = wintypes.DWORD()
        while not self._quit:
            if not self._win.ReadDirectoryChangesW(self._folder, buffer, len(buffer), True, self._NAMES,
                                                      byref(got), None, None):
                break
            if self._quit:
                break
            if not got.value:           # llegaron más cambios de los que caben: se repasa la carpeta entera
                set_label(self.root, CLOSED)
                continue
            for action, name in _changes(buffer.raw[:got.value]):
                if action in (self._ADDED, self._RENAMED):
                    self._mark(os.path.join(self.root, name))
        self._win.CloseHandle(self._folder)

    def _mark(self, path: str) -> None:
        if _key(path) in self.marked or _inside(path, [m for m in self.marked if m != _key(self.root)
                                                       and _inside(m, [self.root])]):
            return                      # lleva su propia marca (un proyecto abierto dentro): no se toca
        if sealed(path):
            return                      # creado dentro: ya la heredó
        set_label(path, "S:")           # sin marca propia: hereda la de la carpeta cerrada, con todo lo que lleve


def _changes(raw: bytes):
    offset = 0
    while offset + 12 <= len(raw):
        following = int.from_bytes(raw[offset:offset + 4], "little")
        action = int.from_bytes(raw[offset + 4:offset + 8], "little")
        length = int.from_bytes(raw[offset + 8:offset + 12], "little")
        yield action, raw[offset + 12:offset + 12 + length].decode("utf-16-le", "replace")
        if not following:
            break
        offset += following


def _watch(closed: list[str], marked: set[str], data: Path) -> None:
    """Deja un vigilante por carpeta cerrada del dueño. En la de datos de la app nadie mueve archivos."""
    wanted = {path for path in closed if path != _key(str(data))}
    for path in list(_watches):
        if path not in wanted:
            _watches.pop(path).stop()
    for path in wanted:
        if path in _watches:
            _watches[path].marked = marked
            continue
        watch = _Watch(path, marked)
        if watch.usable:
            watch.start()
            _watches[path] = watch


# --- lanzar aislado ---

def wrap(argv: list) -> list:
    """El mismo programa, lanzado aislado."""
    return [sys.executable, "-I", "-S", str(LAUNCHER), *argv]


def work_folder() -> Path:
    """Donde los comandos aislados dejan lo temporal: ``LocalLow``, que Windows ya abre al nivel Bajo."""
    home = os.environ.get("USERPROFILE") or str(Path.home())
    return Path(home) / "AppData" / "LocalLow" / WORK


def environment(env: dict) -> dict:
    """El entorno de un programa aislado: lo temporal y las cachés, donde puede escribir."""
    work = work_folder()
    changed = dict(env)
    for name, folder in (("TEMP", "tmp"), ("TMP", "tmp"), ("npm_config_cache", "npm-cache"),
                         ("PIP_CACHE_DIR", "pip-cache"), ("UV_CACHE_DIR", "uv-cache")):
        target = work / folder
        try:
            target.mkdir(parents=True, exist_ok=True)
        except OSError:
            continue
        changed[name] = str(target)
    # A un token restringido Windows no le presta su TLS: a git se le pide el suyo.
    try:
        count = int(changed.get("GIT_CONFIG_COUNT") or 0)
    except ValueError:
        count = 0
    changed[f"GIT_CONFIG_KEY_{count}"], changed[f"GIT_CONFIG_VALUE_{count}"] = "http.sslBackend", "openssl"
    changed["GIT_CONFIG_COUNT"] = str(count + 1)
    changed["MUSEWIN_ISOLATED"] = "1"
    return changed


def topic(projects: list[dict], saved: dict | None = None) -> str:
    folders = writable(projects, saved)
    return TOPIC.format(open=", ".join(folders) if folders else "none yet (the owner has not listed a project)")
