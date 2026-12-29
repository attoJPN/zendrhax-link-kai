"""Lo que el dueño deja hacer a Muse en este PC, por tipo de comando.

Cada tipo tiene un modo, que el usuario cambia con interruptores en la app:

- ``ask``: se pregunta cada vez (lo normal).
- ``allow``: se ejecuta sin preguntar.
- ``deny``: desactivado; Muse recibe un error que lo dice.

Se guarda en ``%LOCALAPPDATA%\\MuseWindows\\permissions.json``. Un archivo
dañado o un valor desconocido vuelven a lo normal, nunca a algo más permisivo.
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from pathlib import Path
from typing import Callable

from musewin import own_files

log = logging.getLogger(__name__)

ASK, ALLOW, DENY = "ask", "allow", "deny"

# Los modos que admite cada tipo. El estado del PC no lee datos ni cambia nada:
# no tiene sentido preguntar por él, solo permitirlo o no. Como administrador
# se pregunta siempre: el aviso de Windows no dice qué comando va a ejecutarse,
# así que la ventana de la app es el único sitio donde el dueño lo ve.
MODES = {
    "system.run": (ASK, ALLOW, DENY),
    "system.admin": (ASK, DENY),
    "screen.capture": (ASK, ALLOW, DENY),
    "screen.input": (ASK, ALLOW, DENY),
    "file.read": (ASK, ALLOW, DENY),
    "file.write": (ASK, ALLOW, DENY),
    "device.health": (ALLOW, DENY),
    # Si el dueño está delante del PC, sin decir con qué (presence.py). No lee datos: se permite o no.
    "device.presence": (ALLOW, DENY),
    # Y decir además el nombre del programa que tiene delante (nunca el título de la ventana).
    "presence.app": (ALLOW, DENY),
    # Tampoco es un comando: que el PC no se suspenda mientras Muse trabaja (awake.py).
    "pc.awake": (ALLOW, DENY),
    # Tampoco: que la pausa cierre además las terminales que Muse dejó abiertas (pause.py).
    "pause.terminals": (ALLOW, DENY),
    # Tampoco: que lo que no tiene vuelta atrás se pregunte aunque los comandos no se pregunten (brake.py).
    "system.brake": (ALLOW, DENY),
    # Tampoco: lo mismo con los botones que borran, envían o compran (press_brake.py).
    "screen.brake": (ALLOW, DENY),
    # Tampoco: que los gestores de contraseñas y autenticadores queden fuera de todo (vaults.py). De fábrica.
    "system.vaults": (ALLOW, DENY),
    # Tampoco: que lo que lanza Muse nazca sin las variables de entorno que parecen una clave (secret_env.py).
    "system.secrets": (ALLOW, DENY),
    # No es un comando de Muse: es que el PC le escriba cuando ocurre algo que él encargó (muse-watch).
    "pc.notice": (ALLOW, DENY),
    # Tampoco: es que el dueño pueda responder a los permisos desde el chat cuando no está en el PC.
    "chat.approve": (ALLOW, DENY),
    # Y que eso valga también para system.admin. Aparte, porque un «sí» en el chat a lo que Muse
    # cuenta es entonces lo único que hay entre él y el sistema entero donde Windows no avisa.
    "chat.approve.admin": (ALLOW, DENY),
    # Lo que el PC vigila por su cuenta para contárselo a Muse (senses.py), cada cosa con su interruptor.
    "sense.disk": (ALLOW, DENY),
    "sense.crash": (ALLOW, DENY),
    "sense.downloads": (ALLOW, DENY),
    "sense.restart": (ALLOW, DENY),
    # Y si ante esos avisos Muse puede arreglarlo él, en vez de contarlo y esperar al dueño.
    "sense.act": (ALLOW, DENY),
    # El portapapeles del dueño: leer lo que copió y dejarle un texto listo para pegar (clipboard.py).
    "pc.clipboard": (ASK, ALLOW, DENY),
    # Volumen, brillo y bloquear la sesión (pc_controls.py).
    "pc.controls": (ASK, ALLOW, DENY),
    # Suspender, apagar o reiniciar: cierra lo que el dueño tenga abierto, así que se pregunta siempre.
    "pc.power": (ASK, DENY),
    # Usar otras IA desde este PC, con un comando o en su ventana (other_ai.py): lo que hagan ya no pasa por aquí.
    "ai.use": (ASK, ALLOW, DENY),
    # Las rutinas de pasos del dueño (step_routines.py): que Muse las lance y las proponga. Cada paso sigue con su permiso.
    "routine.run": (ALLOW, DENY),
    # Cerrarle a Muse las carpetas personales y las del sistema (folder_lock.py). «allow» es el bloqueo puesto.
    "lock.personal": (ALLOW, DENY),
    "lock.system": (ALLOW, DENY),
    # El modo aislado: los comandos de Muse, con el nivel Bajo de Windows (isolation.py). «allow» es encendido.
    "lock.isolated": (ALLOW, DENY),
    # Su nivel estricto: esos comandos, dentro de un contenedor de Microsoft (container.py). «allow» es encendido.
    "lock.container": (ALLOW, DENY),
}
DEFAULTS = {
    "system.run": ASK, "system.admin": DENY, "screen.capture": ASK, "screen.input": DENY, "file.read": ASK, "file.write": ASK,
    "device.health": ALLOW, "device.presence": ALLOW, "presence.app": DENY, "pc.awake": ALLOW, "pc.notice": ALLOW, "chat.approve": DENY,
    "chat.approve.admin": DENY, "pause.terminals": DENY, "system.brake": ALLOW, "screen.brake": ALLOW, "system.vaults": ALLOW,
    "system.secrets": DENY,
    "sense.disk": DENY, "sense.crash": DENY, "sense.downloads": DENY, "sense.restart": DENY, "sense.act": DENY,
    "pc.clipboard": ASK, "pc.controls": ASK, "pc.power": DENY, "ai.use": ASK, "routine.run": ALLOW, "lock.personal": DENY, "lock.system": DENY, "lock.isolated": DENY,
    "lock.container": DENY,
}


# Lo que se rige por el permiso de otro comando: leer la pantalla es verla.
SAME_AS = {"screen.read": "screen.capture",
           # Leer texto, listar archivos y buscar en ellos es leer archivos.
           "file.text": "file.read", "file.glob": "file.read", "file.grep": "file.read",
           # Y mirar una imagen del disco, también.
           "file.view": "file.read",
           # Y sacar el texto de un documento (Word, Excel, PowerPoint, PDF).
           "file.doc": "file.read",
           # Cambiar un trozo de un archivo es modificarlo.
           "file.edit": "file.write",
           "file.create": "file.write",
           # Deshacer un cambio también es modificar el archivo.
           "file.restore": "file.write",
           # Leer lo copiado y dejar un texto para pegar: el portapapeles.
           "clipboard.read": "pc.clipboard", "clipboard.write": "pc.clipboard",
           # Volumen, brillo y bloquear: los mandos del PC.
           "pc.volume": "pc.controls", "pc.brightness": "pc.controls", "pc.lock": "pc.controls",
           # La lista de ventanas es mirar la pantalla; colocarlas o cerrarlas, actuar en ella.
           "screen.windows": "screen.capture", "screen.arrange": "screen.input",
           # Ver las rutinas de pasos y proponer una van con lanzarlas.
           "routine.list": "routine.run", "routine.save": "routine.run"}


# Lo que solo le enseña algo al dueño: se apaga con el permiso del otro, pero no pregunta. Señalar en la
# pantalla (``pointing``) no le cuenta nada nuevo a Muse ni cambia nada.
SHOWS = {"screen.point": "screen.capture"}


# Cada servidor MCP que añade el dueño (``mcp_servers``) tiene su interruptor, ``mcp.<servidor>``,
# que vale para todas sus herramientas (``mcp.<servidor>.<herramienta>``). Empieza apagado.
_MCP_KIND = re.compile(r"mcp\.[a-z][a-z0-9_]{0,19}")
# Las exclusiones se guardan en el mismo archivo sellado. Los perfiles no las cambian.
BLOCK_PREFIX = "block."
_BLOCK_APP = re.compile(r'block\.[^\\/:*?"<>|\x00-\x1f]{1,240}\.exe')
# Y las carpetas que el dueño le cierra a Muse (``folder.<ruta en minúsculas>``), igual.
FOLDER_PREFIX = "folder."
# Los interruptores en los que «allow» es la protección puesta: apagarlos («deny») le deja a Muse más, no menos.
PROTECTS = frozenset({"lock.personal", "lock.system", "lock.isolated", "lock.container", "system.vaults", "system.brake", "screen.brake",
                      "system.secrets",
                      "pause.terminals"})
# Lo que el dueño puede dejar «sin preguntar» durante un rato (``Permissions.free_for``): solo lo que tiene en
# «preguntar», y vuelve solo. Fuera queda lo que se pregunta siempre (administrador, apagar el PC) y los servidores
# MCP, que tienen cada uno su «sí»; y usar otra IA, porque lo que haga ella no se ve. Lo apagado sigue apagado.
FREE_KINDS = ("system.run", "screen.capture", "screen.input", "file.read", "file.write", "pc.clipboard", "pc.controls")
MIN_FREE_S, MAX_FREE_S = 60, 4 * 3600
_FOLDER = re.compile(r'folder\.(?:[a-z]:|\\\\[^\\/:*?"<>|\x00-\x1f]+\\[^\\/:*?"<>|\x00-\x1f]+)(?:\\[^\\/:*?"<>|\x00-\x1f]+){1,40}')
MCP_MODES = (ASK, ALLOW, DENY)


def kind_of(command: str) -> str:
    """El permiso que rige un comando: el suyo, el de otro (``SAME_AS``) o el de su servidor MCP."""
    parts = command.split(".")
    if len(parts) == 3 and parts[0] == "mcp" and _MCP_KIND.fullmatch(f"mcp.{parts[1]}"):
        return f"mcp.{parts[1]}"
    return SAME_AS.get(command, command)


def modes_of(command: object) -> tuple:
    """Los modos que admite un permiso; () si no existe."""
    if not isinstance(command, str):
        return ()
    if command in MODES:
        return MODES[command]
    if _BLOCK_APP.fullmatch(command) and command == command.lower():
        return (DENY, ALLOW)
    if len(command) <= 420 and _FOLDER.fullmatch(command) and command == command.lower():
        return (DENY, ALLOW)
    return MCP_MODES if _MCP_KIND.fullmatch(command) else ()


def restricts(command: str, mode: str, before: str | None) -> bool:
    """Si pasar de ``before`` a ``mode`` le deja a Muse menos que antes. Lo que no restringe no vale sin guardarse."""
    if command.startswith((BLOCK_PREFIX, FOLDER_PREFIX)):
        return mode == DENY and before != DENY          # excluir una app, cerrar una carpeta
    order = (ALLOW, ASK, DENY) if command in PROTECTS else (DENY, ASK, ALLOW)
    return order.index(mode) < order.index(before if before in order else order[0])


def default_mode(command: str) -> str:
    """Un comando que no está en la lista (uno añadido por el dueño) se pregunta siempre."""
    if kind_of(command).startswith("mcp."):
        return DENY
    if command in SHOWS:
        return DENY if DEFAULTS[SHOWS[command]] == DENY else ALLOW
    return DEFAULTS.get(SAME_AS.get(command, command), ASK)


class Permissions:
    def __init__(self, path: Path, on_change: Callable[[dict], None] | None = None) -> None:
        self.path = path
        self._on_change = on_change
        self._lock = threading.Lock()
        self._unsaved = False       # una restricción que el disco no dejó guardar
        self._tightened: dict[str, int] = {}        # cuántas veces el dueño apretó cada permiso esta sesión
        # «Sin preguntar» durante un rato. Solo en memoria: no se guarda, y al cerrar la app se acaba.
        self._free_until = 0.0      # reloj que no salta (``time.monotonic``); 0 si no hay
        # El archivo no es el que la app guardó: se cambió con la app cerrada. Se vuelve a lo de fábrica.
        state = own_files.seal_state(path)
        self.tampered = state in (own_files.BROKEN, own_files.UNREADABLE)
        # El sello está y no se dejó leer: no se sabe si el archivo es el del dueño. De él se conserva solo lo que
        # le deja a Muse MENOS que lo de fábrica (carpetas cerradas, apps excluidas, protecciones); lo demás, de fábrica.
        self.unverified = state == own_files.UNREADABLE
        self._modes = (self._kept(self._on_disk()) if self.unverified else dict(DEFAULTS) if self.tampered
                       else self._on_disk() or dict(DEFAULTS))
        if self.unverified:
            log.warning("permissions: the seal cannot be read; what protects is kept, the rest goes back to the defaults")
        elif self.tampered:
            log.warning("permissions: the file is not the one this app saved; back to the defaults")
            try:
                self._save(self._modes)
            except OSError:
                pass
        else:
            own_files.seal(path)

    @classmethod
    def _kept(cls, found: dict | None) -> dict:
        """De unos permisos sin comprobar, lo que restringe frente a lo de fábrica. Lo que amplía no se cree."""
        kept = dict(DEFAULTS)
        for command, mode in (found or {}).items():
            if restricts(command, mode, DEFAULTS.get(command, cls._absent(command))):
                kept[command] = mode
        return kept

    def _on_disk(self) -> dict | None:
        """Lo que el archivo dice ahora, completo; None si está pero no se entiende."""
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return dict(DEFAULTS)
        except (OSError, ValueError):
            return None
        if not isinstance(saved, dict):
            return None
        found = dict(DEFAULTS)
        for command, mode in saved.items():
            if mode in modes_of(command):
                found[command] = mode
        return found

    def _save(self, current: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        partial = self.path.with_suffix(".tmp")
        partial.write_text(json.dumps(current, indent=1), encoding="utf-8")
        os.replace(partial, self.path)
        own_files.seal(self.path)

    def verify(self) -> bool:
        """True si el archivo ya no dice lo que la app guardó (alguien lo cambió por fuera): se repone."""
        with self._lock:
            changed = not self._unsaved and (self._on_disk() != self._modes or own_files.broken(self.path))
            if changed or self._unsaved:
                try:
                    self._save(self._modes)
                    self._unsaved = False
                except OSError:
                    pass
            return changed

    def mode(self, command: str) -> str:
        with self._lock:
            if command in SHOWS:
                return DENY if self._modes[SHOWS[command]] == DENY else ALLOW
            kind = kind_of(command)
            saved = self._modes.get(kind, DENY if kind.startswith("mcp.") else ASK)
            return ALLOW if saved == ASK and kind in FREE_KINDS and self._free_now() else saved

    def as_dict(self) -> dict:
        """Lo que el dueño tiene guardado, sin el «sin preguntar» de un rato: es lo que enseñan los interruptores."""
        with self._lock:
            return dict(self._modes)

    def effective(self) -> dict:
        """Lo que vale ahora mismo: lo guardado y, si el dueño abrió un rato, lo que eso deja sin preguntar."""
        with self._lock:
            free = self._free_now()
            return {command: ALLOW if free and mode == ASK and command in FREE_KINDS else mode
                    for command, mode in self._modes.items()}

    def free_for(self, seconds: object) -> float:
        """El dueño deja «sin preguntar», durante ``seconds``, lo que tiene en «preguntar» (``FREE_KINDS``).

        Devuelve la hora de reloj a la que acaba; 0 si no se abrió. No se guarda en disco: cerrar la app lo acaba.
        """
        if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not MIN_FREE_S <= seconds <= MAX_FREE_S:
            return 0.0
        with self._lock:
            self._free_until = time.monotonic() + seconds
            return time.time() + seconds

    def free_end(self) -> bool:
        """Se vuelve a preguntar ya. True si había un rato abierto."""
        with self._lock:
            return self._end_free()

    def free_until(self) -> float:
        """La hora de reloj a la que se vuelve a preguntar; 0 si no hay nada abierto (o ya se acabó).

        Se calcula al pedirla con lo que queda de verdad: si alguien cambió la hora de Windows a mitad, sigue bien.
        """
        left = self.free_left()
        return time.time() + left if left else 0.0

    def free_left(self) -> float:
        """Los segundos que le quedan; 0 si no hay nada abierto. Es lo que decide: no depende de la hora de Windows."""
        with self._lock:
            return self._free_until - time.monotonic() if self._free_now() else 0.0

    def free_kinds(self) -> list[str]:
        """Lo que ese rato deja sin preguntar ahora: lo que el dueño tiene en «preguntar»."""
        with self._lock:
            return [kind for kind in FREE_KINDS if self._modes.get(kind, ASK) == ASK] if self._free_now() else []

    def _free_now(self) -> bool:
        """Con el cerrojo cogido: si el rato sigue abierto. Si se pasó la hora, lo cierra."""
        if self._free_until and time.monotonic() >= self._free_until:
            self._end_free()
        return bool(self._free_until)

    def _end_free(self) -> bool:
        if not self._free_until:
            return False
        self._free_until = 0.0
        # A Muse se le deja menos que hace un momento: lo que empezó con el rato abierto no sigue (``tightened``).
        for kind in FREE_KINDS:
            if self._modes.get(kind, ASK) == ASK:
                self._tightened[kind] = self._tightened.get(kind, 0) + 1
        return True

    def set(self, command: object, mode: object) -> bool:
        """False si no se pudo guardar. No amplía permisos sin persistencia."""
        if mode not in modes_of(command):
            return False
        with self._lock:
            current = {**self._modes, command: mode}
            if command.startswith((BLOCK_PREFIX, FOLDER_PREFIX)) and mode == ALLOW:
                current.pop(command, None)
            try:
                self._save(current)
            except OSError:
                # Una restricción sigue activa durante la sesión aunque falle el disco. Lo que amplía (y apagar
                # una protección amplía) se queda como estaba.
                if restricts(command, mode, self._modes.get(command, self._absent(command))):
                    self._modes[command] = mode
                    self._unsaved = True
                    self._tightened[command] = self._tightened.get(command, 0) + 1
                return False
            if restricts(command, mode, self._modes.get(command, self._absent(command))):
                self._tightened[command] = self._tightened.get(command, 0) + 1
            self._modes = current
        if self._on_change is not None:
            self._on_change(current)
        return True

    def tightened(self, command: str) -> int:
        """Cuántas veces, desde que arrancó la app, el dueño le dejó a Muse menos que antes en ese permiso.

        Quien empezó algo con el permiso de entonces lo compara al seguir: si el número cambió, el dueño lo retiró
        entretanto, aunque después lo haya vuelto a dar (lo ya empezado no resucita).
        """
        with self._lock:
            self._free_now()        # un rato de «sin preguntar» que se acabó cuenta como retirado
            return self._tightened.get(command, 0)

    @staticmethod
    def _absent(command: str) -> str:
        """Lo que vale un permiso que no está guardado: una app sin excluir, una carpeta sin cerrar, un MCP apagado."""
        return ALLOW if command.startswith((BLOCK_PREFIX, FOLDER_PREFIX)) else DENY

    def drop(self, command: str) -> None:
        """Olvida el interruptor de un servidor MCP que el dueño quitó."""
        if not _MCP_KIND.fullmatch(command or ""):
            return
        with self._lock:
            if command not in self._modes:
                return
            current = {k: v for k, v in self._modes.items() if k != command}
            try:
                self._save(current)
            except OSError:
                return
            self._modes = current
        if self._on_change is not None:
            self._on_change(current)

    def set_many(self, modes: object) -> bool:
        """Varios permisos de una vez (un perfil): o se guardan todos, o ninguno se amplía.

        Con un permiso o un modo que no existe no se cambia nada. Si falla el disco,
        lo que el perfil restringe queda restringido durante la sesión, como en ``set``.
        """
        if not isinstance(modes, dict) or not modes:
            return False
        if any(command not in MODES or mode not in MODES[command] for command, mode in modes.items()):
            return False
        with self._lock:
            current = {**self._modes, **modes}
            try:
                self._save(current)
            except OSError:
                for command, mode in modes.items():
                    if restricts(command, mode, self._modes[command]):
                        self._modes[command] = mode
                        self._unsaved = True
                        self._tightened[command] = self._tightened.get(command, 0) + 1
                return False
            for command, mode in modes.items():
                if restricts(command, mode, self._modes[command]):
                    self._tightened[command] = self._tightened.get(command, 0) + 1
            self._modes = current
        if self._on_change is not None:
            self._on_change(current)
        return True
