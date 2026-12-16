"""Mira una ventana hasta que cambia lo que pone y se queda quieta: ``muse-watch window``.

Muse escribe a otra IA, que tarda minutos en contestar. Esperar con ``screen.read`` ocupa su turno y
tiene un tope; con esto lo deja, y el PC le escribe cuando la otra parte parece haber terminado.

- Cada encargo tiene un lector propio (``data/read_window.ps1 -Watch``), que mira cada 3 segundos. Del
  texto solo sale una huella: ni el motor ni Muse reciben por aquí lo que pone.
- Se parte de lo último que Muse leyó en esa ventana, si no ha tocado nada después. Así se entera
  también de lo que llegó entre esa lectura y el encargo.
- No mira si el dueño no deja ver la pantalla sin preguntar, ni con la pausa puesta, ni las ventanas
  de la propia app.
"""

from __future__ import annotations

import logging
import os
import subprocess
import threading
from typing import Callable

from musewin import screen, screen_text
from musewin.desktop_input import Desktop, own, blocked, blocked_apps

log = logging.getLogger(__name__)


class _Lookout:
    """Un lector en marcha."""

    def __init__(self, handles: list[int], base: str) -> None:
        self.base = base
        self.end = ""
        self.handles = tuple(handles)
        self._process = subprocess.Popen(
            screen_text._command("-Watch", "-Handles", ",".join(str(handle) for handle in handles),
                                 "-Parent", str(os.getpid()), *(("-Base", base) if base else ())),
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env=screen_text._environment(), creationflags=subprocess.CREATE_NO_WINDOW)
        self._thread = threading.Thread(target=self._listen, name="musewin-window-watch", daemon=True)
        self._thread.start()

    def _listen(self) -> None:
        with self._process.stdout as output:
            for line in output:
                word = line.decode("ascii", "replace").strip()
                if word.startswith("from "):
                    self.base = word[5:]
                elif word:
                    self.end = word
        self._process.wait()

    @property
    def broken(self) -> bool:
        return not self._thread.is_alive() and not self.end

    def close(self) -> None:
        if self._process.poll() is None:
            self._process.kill()
        self._thread.join(5)


class Windows:
    """Los lectores de los encargos de ventana, uno por encargo."""

    def __init__(self, may_look: Callable[[], bool], last_read: Callable[[int], str] = lambda handle: "",
                 desktop: Callable[[], Desktop] = Desktop, start=_Lookout) -> None:
        self._may_look, self._last_read = may_look, last_read
        self._desktop, self._start = desktop, start
        self._running: dict[str, _Lookout] = {}

    def look(self, watch_id: str, title: str, state: dict) -> str:
        """Cómo acabó ("still", "moving", "gone"), o "" mientras no haya nada. La huella se guarda en ``state``."""
        if not self._may_look():
            self._stop(watch_id)
            return ""
        lookout = self._running.get(watch_id)
        if lookout is not None and blocked_apps():
            desktop = self._desktop()
            if any(blocked(desktop.info(h)) for h in lookout.handles):
                self._stop(watch_id)
                return "gone"
        if lookout is not None and lookout.broken:
            log.warning("the reader of a watched window ended by itself; starting another")
            self._stop(watch_id)
            lookout = None
        if lookout is None:
            desktop = self._desktop()
            with screen._RealPixels():
                handle = desktop.find(title, unique=False)
                if not handle or own(desktop.info(handle)) or blocked(desktop.info(handle)):
                    return "gone"
                handles = [handle, *(h for h in desktop.family(handle) if not blocked(desktop.info(h)))]
            self._running[watch_id] = self._start(handles, state.get("base") or self._last_read(handle))
            return ""
        if lookout.base:
            state["base"] = lookout.base        # si se para (la pausa, otra versión de la app), se sigue desde aquí
        end = lookout.end
        if end:
            self._stop(watch_id)
        return end

    def _stop(self, watch_id: str) -> None:
        lookout = self._running.pop(watch_id, None)
        if lookout is not None:
            lookout.close()

    def keep(self, wanted: set[str]) -> None:
        """Para los lectores de los encargos que ya no están."""
        for watch_id in [item for item in self._running if item not in wanted]:
            self._stop(watch_id)
