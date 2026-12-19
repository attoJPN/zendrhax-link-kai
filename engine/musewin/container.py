"""El nivel estricto del modo aislado: los comandos de Muse, dentro de un contenedor de Microsoft (MXC).

El dueño lo enciende en la app (Permisos > Modo aislado, ``lock.container``); viene apagado y solo cuenta con el
modo aislado encendido (``isolation``). Con él, lo que la app lanza para Muse (``system.run``, las terminales de
``muse-session`` y los servidores MCP de programa) no nace con el nivel Bajo y la barrera de ``isolated_launch``,
sino dentro de un contenedor de proceso de Windows 11 (``container_launch``, con el ejecutor ``wxc-exec.exe`` de
Microsoft). La diferencia: el modo aislado de siempre deja leer casi todo el PC salvo lo cerrado; el contenedor
solo deja leer lo que se le nombra.

Lo que se le nombra (``policy``):

- Escribir: los proyectos donde Muse puede escribir, la carpeta temporal de sus comandos (``isolation.work_folder``)
  y, de los datos de la app, solo ``sessions`` y ``watches``.
- Solo leer: los proyectos de solo lectura, el Python y las herramientas del motor, y las carpetas del PATH (sin
  eso no arrancan python, npm ni las demás herramientas del dueño).
- Negadas: las carpetas cerradas, los datos de la app y las carpetas de las apps excluidas y de los gestores de
  contraseñas, también donde están instaladas (Archivos de programa), que el modo de siempre no puede cerrar.
- Lo demás (el resto del perfil del dueño, otros discos) queda negado sin nombrarlo. Windows y Archivos de programa
  se leen sin nombrarlos.

Se probó con Windows de verdad (ver ``docs/TECNICO.md``): una concesión manda sobre la marca de «cerrado» del modo
aislado, así que aquí lo que cierra es la política; por eso nada se concede dentro de una carpeta cerrada.

Lo que cambia para Muse, y la app lo dice:

- Lo que un comando deja en marcha muere al acabar el comando. Por eso las terminales de ``muse-session`` no las
  arranca el comando: las arranca el motor (``Hosts``), cada una en su contenedor.
- ``localhost`` y la red de casa quedan cerrados; internet sigue. A los servidores MCP de programa sí se les deja
  ``localhost``: es como hablan con el programa del dueño. Un servidor que Muse arranque en una terminal no se ve
  desde el navegador del dueño ni desde otro comando, solo desde esa terminal.
- Un comando sigue pudiendo fotografiar la pantalla: cortarla impide arrancar a git, node y PowerShell.
- Hace falta Windows 11 24H2 o posterior con las actualizaciones al día. Donde no lo hay (``probe``), sigue el modo
  aislado de siempre y la app lo avisa.
- El ejecutor de Microsoft envía a Microsoft datos de diagnóstico de cada ejecución (inicio, fin, fallos); no se
  puede apagar.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Callable

from musewin import folder_lock, isolation, own_files, sessions

log = logging.getLogger(__name__)

KEY = "lock.container"
ON = "allow"
EXE = Path(__file__).with_name("bin") / "wxc-exec.exe"
LAUNCHER = Path(__file__).with_name("container_launch.py")
SESSION_TOOL = Path(sessions.__file__)
FOLDER = "containers"           # dentro de los datos de la app: la política de cada lanzamiento, mientras dura
MAX_PATH_FOLDERS = 80
PROBE_S = 20.0
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_NEW_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)

TOPIC = """\
Isolated mode is ON, at its strict level. The owner turned it on in the app; only they can turn it off.

- Your commands (`system.run`, the terminals of `muse-session`, MCP servers the app starts) run inside a Microsoft
  container (MXC). Windows itself refuses everything outside the list below, whatever path or program is used. Do
  not look for a way around: there is none, and the owner does not want one.
- They can WRITE only inside these folders: {open}.
- They can READ, besides those: {read}; Windows and Program Files; and the folders of the PATH (your tools).
  Everything else is "Access is denied", including the rest of the owner's profile and other drives: it is not a
  bug. Work inside a project folder (`cwd`), or ask the owner to add the folder as a project in the app.
- What a command leaves running is killed when the command ends. For anything that must keep running (a server, a
  build, a watcher) use `muse-session`: its terminals stay.
- `localhost` and the home network are closed; the internet is open. A server you start in a `muse-session`
  terminal is reachable only from that same terminal (`muse-session send`), not from another command and not from
  the owner's browser. If the owner needs to open it, tell them to turn the strict level off.
- %TEMP% is emptied when each command ends. The caches of npm, pip and uv are kept elsewhere.
- Programs that install things or save settings for the whole PC (installers, `winget`, `npm -g`, the registry)
  will fail. Tell the owner what to run themselves. git uses a copy of the owner's `.gitconfig`.
- Programs installed from the Microsoft Store (python, winget, anything under `WindowsApps`) may not start here
  ("The file cannot be accessed by the system"); it is not a bug. If PowerShell 7 itself comes from the Store, the
  `muse-session` terminals use Windows PowerShell 5.1 instead: no `&&`, `||` or `?:` there.
- A command cannot read the clipboard: use `clipboard.read`.
- `system.admin` is off while isolated mode is on.
- `file.write` and the other file tools still work anywhere your permissions allow; outside the folders you can
  write the owner is always asked.
"""

projects: Callable[[], list[dict]] = lambda: []
data: Callable[[], Path] = own_files.data_folder

_lock = threading.Lock()
_probed: dict | None = None
_swept = False


# --- si este PC lo tiene ---

def probe(fresh: bool = False) -> dict:
    """Si este Windows puede crear el contenedor: ``{"ok": bool, "why": "" | "missing" | "windows"}``.

    Se le pregunta al ejecutor de Microsoft (``--probe``), una vez por arranque del motor."""
    global _probed
    with _lock:
        if _probed is not None and not fresh:
            return dict(_probed)
    found = {"ok": False, "why": "missing"}
    if EXE.is_file():
        found["why"] = "windows"
        try:
            done = subprocess.run([str(EXE), "--probe"], capture_output=True, timeout=PROBE_S,
                                  stdin=subprocess.DEVNULL, creationflags=_NO_WINDOW)
            told = json.loads(done.stdout.decode("utf-8", "replace") or "{}")
            facts = told.get("probes") if isinstance(told, dict) else None
            if (done.returncode == 0 and told.get("tier") == "base-container" and isinstance(facts, dict)
                    and facts.get("baseContainerSupportsDenyPaths")):
                found = {"ok": True, "why": ""}
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            log.warning("container: the probe did not answer (%s)", type(exc).__name__)
    log.info("container: %s", "available" if found["ok"] else f"not available ({found['why']})")
    with _lock:
        _probed = found
    return dict(found)


def wanted(saved: dict | None = None) -> bool:
    """Si el dueño pidió el nivel estricto (y el modo aislado está encendido)."""
    saved = isolation.current() if saved is None else saved
    return isolation.enabled(saved) and saved.get(KEY) == ON


def active(saved: dict | None = None) -> bool:
    """Si lo que se lance ahora va dentro del contenedor."""
    return wanted(saved) and probe()["ok"]


# --- qué se le nombra al contenedor ---

def _path_folders() -> list[str]:
    """Las carpetas del PATH que existen: sin poder leerlas no arrancan las herramientas del dueño."""
    found = []
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        entry = os.path.expandvars(entry.strip().strip('"'))
        if entry and os.path.isabs(entry) and os.path.isdir(entry):
            found.append(entry)
    return found[:MAX_PATH_FOLDERS]


def _broad(folder: str) -> bool:
    """Una carpeta que no se concede entera: un disco, o una que lleve dentro el perfil o los datos de la app."""
    if len(own_files._plain(folder)) <= 3:
        return True
    home = os.environ.get("USERPROFILE") or str(Path.home())
    return any(own_files.within(inner, Path(folder)) for inner in (home, str(data())))


def _tools() -> list[str]:
    """El Python del motor y sus herramientas (``muse-session``, ``muse-watch``), y las carpetas del PATH."""
    own = [os.path.dirname(sys.executable), sys.prefix, sys.base_prefix, str(Path(__file__).parent)]
    return [folder for folder in own + _path_folders() if not _broad(folder)]


def policy(saved: dict, listed: list[dict], data_folder: Path, loopback: bool = False) -> dict:
    """Lo que un contenedor puede escribir, leer y tiene negado con estos permisos y proyectos.

    Sale de las mismas zonas que las marcas del modo aislado (``isolation.plan``). Nada se concede dentro de una
    carpeta cerrada o de una app excluida: ahí una concesión ganaría a la negación."""
    key, inside = isolation._key, isolation._inside
    zones = isolation._zones(saved, listed)
    shut = [path for path, kind in zones.items() if kind in ("closed", "barred")]
    own = key(str(data_folder))
    write = [path for path, kind in zones.items() if kind == "open"]
    read = [path for path, kind in zones.items() if kind == "plain"]
    for item in listed:
        path = item.get("path") or ""
        if item.get("access") == "read" and path and not folder_lock.too_wide(path):
            read.append(key(path))
    work = isolation.work_folder()
    with contextlib.suppress(OSError):
        work.mkdir(parents=True, exist_ok=True)
    write.append(key(str(work)))
    read += [key(folder) for folder in _tools()]

    def free(path: str) -> bool:
        return not inside(path, shut) and not inside(path, [own]) and os.path.isdir(path)

    write = [path for path in dict.fromkeys(write) if free(path)]
    read = [path for path in dict.fromkeys(read) if free(path) and path not in write]
    # De los datos de la app, solo lo que los comandos de Muse escriben; lo demás (el token, los permisos) negado.
    for name in isolation._OPEN_DATA:
        folder = data_folder / name
        with contextlib.suppress(OSError):
            folder.mkdir(parents=True, exist_ok=True)
        write.append(key(str(folder)))
    return {"readwrite": write, "readonly": read, "denied": sorted({*shut, own}), "loopback": bool(loopback)}


def _sweep(folder: Path) -> None:
    """Al arrancar el motor no queda ningún lanzamiento suyo: lo que haya de antes sobra."""
    global _swept
    with _lock:
        if _swept:
            return
        _swept = True
    with contextlib.suppress(OSError):
        for entry in folder.iterdir():
            with contextlib.suppress(OSError):
                entry.unlink()


def _policy_file(made: dict) -> Path:
    folder = data() / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    _sweep(folder)
    path = folder / f"{uuid.uuid4().hex}.json"
    path.write_text(json.dumps(made), encoding="utf-8")
    return path


# --- lanzar ---

def wrap(argv: list, loopback: bool = False) -> list:
    """El mismo programa, lanzado aislado: en el contenedor si el nivel estricto está encendido y este Windows lo
    tiene; si no, con el modo aislado de siempre."""
    saved = isolation.current()
    if not active(saved):
        return isolation.wrap(argv)
    path = _policy_file(policy(saved, projects(), data(), loopback))
    return [sys.executable, "-I", "-S", str(LAUNCHER), str(EXE), str(path), *argv]


def _git_config(work: Path) -> str:
    """Una copia del ``.gitconfig`` del dueño donde el contenedor puede leerla: sin él git no arranca."""
    target = work / "gitconfig"
    source = Path(os.environ.get("USERPROFILE") or Path.home()) / ".gitconfig"
    try:
        if source.is_file():
            if not target.is_file() or target.stat().st_mtime < source.stat().st_mtime:
                shutil.copyfile(source, target)
        elif not target.is_file():
            target.write_text("", encoding="utf-8")
    except OSError as exc:
        log.warning("container: the git settings could not be copied (%s)", type(exc).__name__)
    return str(target)


def environment(env: dict) -> dict:
    """El entorno de un programa aislado; en el contenedor, además, lo que no puede leer del perfil del dueño."""
    changed = isolation.environment(env)
    if not active():
        return changed
    work = isolation.work_folder()
    changed.setdefault("GIT_CONFIG_GLOBAL", _git_config(work))
    # El contenedor no lee el ``.npmrc`` del dueño: npm arranca con uno propio, vacío.
    changed.setdefault("npm_config_userconfig", str(work / "npmrc"))
    changed["MUSEWIN_CONTAINED"] = "1"      # ``muse-session`` le pide la terminal al motor en vez de arrancarla
    return changed


def status(saved: dict | None = None) -> dict:
    """Lo que la app enseña del nivel estricto, junto al estado del modo aislado."""
    saved = isolation.current() if saved is None else saved
    asked = saved.get(KEY) == ON
    found = probe() if asked else {"ok": False, "why": ""}
    return {"strict": asked, "strict_ok": bool(found["ok"]), "strict_why": found["why"]}


def topic(listed: list[dict], saved: dict | None = None) -> str:
    saved = isolation.current() if saved is None else saved
    if not active(saved):
        return isolation.topic(listed, saved)
    made = policy(saved, listed, data())
    own = isolation._key(str(data()))
    tools = {isolation._key(folder) for folder in _tools()}
    work = isolation._key(str(isolation.work_folder()))
    write = [path for path in made["readwrite"] if path != work and not isolation._inside(path, [own])]
    read = [path for path in made["readonly"] if path not in tools]
    return TOPIC.format(open=", ".join(write) if write else "none yet (the owner has not listed a project)",
                        read=", ".join(read) if read else "no other project")


# --- las terminales de muse-session ---

class Hosts:
    """Arranca las terminales que ``muse-session`` pide desde dentro de un contenedor.

    Lo que un comando deja en marcha muere al cerrarse su contenedor, así que ``muse-session`` no arranca la
    terminal: deja la carpeta de la sesión con ``"contained": true`` y espera. Aquí se arranca su anfitrión
    (``sessions.py host``) en un contenedor propio, con la misma política que cualquier comando. No arranca otra
    cosa, y como mucho ``LIMIT`` a la vez. También las mata si ``muse-session stop`` no pudo (``kill.request``):
    un contenedor no ve los procesos de otro."""

    LIMIT = 8
    PAUSE_S = 0.2

    def __init__(self, root: Callable[[], Path], options: Callable[[], dict]) -> None:
        self._root, self._options = root, options
        self._running: dict[str, subprocess.Popen] = {}
        self._thread: threading.Thread | None = None
        self._guard = threading.Lock()
        self._lock: int | None = None       # el candado que dice a los contenedores que el motor sigue aquí

    def ensure(self) -> None:
        with self._guard:
            if self._lock is None:
                # Un contenedor no ve el proceso del motor: sabe que sigue aquí por este candado.
                root = self._root()
                with contextlib.suppress(OSError):
                    root.mkdir(parents=True, exist_ok=True)
                self._lock = sessions._hold(root / sessions.ENGINE_LOCK)
                if self._lock is None:
                    log.warning("container: the engine lock could not be taken; terminals would close at once")
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._loop, name="musewin-container-hosts", daemon=True)
                self._thread.start()

    def _loop(self) -> None:
        while True:
            try:
                if active():
                    self.once()
                elif not self._running:
                    time.sleep(1.0)
            except Exception:
                log.exception("container: the terminals could not be looked at")
            time.sleep(self.PAUSE_S)

    def once(self) -> None:
        """Una pasada: arranca las terminales pedidas, mata las que lo piden y olvida las que acabaron."""
        for name, proc in list(self._running.items()):
            if proc.poll() is not None:
                del self._running[name]
        try:
            entries = [entry for entry in self._root().iterdir() if entry.is_dir()]
        except OSError:
            return
        for entry in entries:
            if (entry / sessions.KILL).exists():
                proc = self._running.get(entry.name)
                if proc is not None:
                    _kill_tree(proc.pid)
                with contextlib.suppress(OSError):
                    (entry / sessions.KILL).unlink()
                continue
            if entry.name in self._running or len(self._running) >= self.LIMIT:
                continue
            try:
                meta = json.loads((entry / "meta.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(meta, dict) and meta.get("state") == "starting" and meta.get("contained") is True:
                self._start(entry)

    def _start(self, directory: Path) -> None:
        options = self._options()
        try:
            self._running[directory.name] = subprocess.Popen(
                wrap([sys.executable, "-I", str(SESSION_TOOL), "host", str(directory)]), cwd=str(directory),
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                env=options.get("env"), creationflags=_NO_WINDOW | _NEW_GROUP)
            log.info("container: a muse-session terminal started in its own container")
        except OSError as exc:
            log.warning("container: a muse-session terminal could not be started (%s)", type(exc).__name__)

    def stop(self) -> None:
        """Mata las terminales que arrancó y suelta el candado del motor: para ellas, el motor ya no está."""
        for name, proc in list(self._running.items()):
            _kill_tree(proc.pid)
            self._running.pop(name, None)
        with self._guard:
            sessions._release(self._lock)
            self._lock = None


def _kill_tree(pid: int) -> None:
    taskkill = os.path.join(os.environ.get("SystemRoot", "C:\\Windows"), "System32", "taskkill.exe")
    with contextlib.suppress(OSError, subprocess.TimeoutExpired):
        subprocess.run([taskkill, "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=10,
                       creationflags=_NO_WINDOW)
