"""«Sin preguntar» durante un rato: el dueño abre lo que normalmente pregunta, y vuelve solo.

Lo pide la app por un clic del dueño (``set_free``); Muse no tiene comando para abrirlo ni para alargarlo.
Aquí está lo que rodea al reloj de ``Permissions``: avisar a la app, olvidar los «sí» a medias cuando se
acaba y cortarlo si el dueño pausa a Muse.
"""

from __future__ import annotations

import logging
import threading
from typing import Callable

log = logging.getLogger(__name__)

# Los ratos que ofrece la app. Otro número no abre nada.
MINUTES = (15, 30, 60, 120)


class FreeWhile:
    def __init__(self, permissions, send: Callable[[dict], None], forget: Callable[[str], None],
                 paused: Callable[[], bool], timer=threading.Timer) -> None:
        self._permissions = permissions
        self._send = send
        self._forget = forget
        self._paused = paused
        self._timer_of = timer
        self._timer = None
        self._lock = threading.Lock()

    def snapshot(self) -> dict:
        """Lo que la app enseña: hasta qué hora (de reloj) y qué deja sin preguntar. ``until`` 0 si no hay nada."""
        return {"event": "free", "until": self._permissions.free_until(), "kinds": self._permissions.free_kinds()}

    def take(self, message: dict) -> None:
        """La orden de la app: ``minutes`` de los que ofrece abre el rato; cualquier otra cosa lo cierra."""
        minutes = message.get("minutes")
        wanted = isinstance(minutes, int) and not isinstance(minutes, bool) and minutes in MINUTES
        if wanted and not self._paused() and self._permissions.free_for(minutes * 60):
            log.info("permissions: the owner stops asking for %d minute(s): %d kind(s) set to ask",
                     minutes, len(self._permissions.free_kinds()))
            self._watch(minutes * 60)
        else:
            self.end("the owner went back to asking" if not wanted else "Muse is paused")
        self._send(self.snapshot())

    def end(self, why: str) -> bool:
        """Se vuelve a preguntar ya. True si había un rato abierto."""
        self._unwatch()
        if not self._permissions.free_end():
            return False
        log.info("permissions: asking again (%s)", why)
        self._forget(why)       # lo que esperaba un «sí», o iba a medias, se pidió con otros permisos
        return True

    def paused(self) -> None:
        """El dueño pausó a Muse: el rato no sobrevive a la pausa."""
        if self.end("the owner paused Muse"):
            self._send(self.snapshot())

    def _unwatch(self) -> None:
        with self._lock:
            timer, self._timer = self._timer, None
        if timer is not None:
            timer.cancel()

    def _watch(self, seconds: float) -> None:
        self._unwatch()
        timer = self._timer_of(seconds + 0.5, self._lapsed)
        timer.daemon = True
        with self._lock:
            self._timer = timer
        timer.start()

    def _lapsed(self) -> None:
        if self._permissions.free_until():      # el dueño abrió otro rato entretanto: ese sigue
            return
        log.info("permissions: asking again (the time is up)")
        self._forget("the time without asking is up")
        self._send(self.snapshot())
