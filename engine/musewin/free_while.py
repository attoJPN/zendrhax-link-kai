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
# Cada cuánto se mira si ya se acabó. Con el PC suspendido el temporizador se para y el reloj de los permisos no: con
# una sola espera larga, al despertar la app se quedaría enseñando abierto lo que ya no lo está.
CHECK_S = 30.0


class FreeWhile:
    def __init__(self, permissions, send: Callable[[dict], None], forget: Callable[[str], None],
                 paused: Callable[[], bool], timer=threading.Timer) -> None:
        self._permissions = permissions
        self._send = send
        self._forget = forget
        self._paused = paused
        self._timer_of = timer
        self._timer = None
        self._turn = 0              # qué temporizador vale: uno viejo que llegue a sonar no hace nada
        self._lock = threading.Lock()

    def snapshot(self) -> dict:
        """Lo que la app enseña: cuántos segundos quedan y qué deja sin preguntar. ``left`` 0 si no hay nada.

        Va lo que queda y no la hora: la hora se repite o salta con el cambio de horario, y el dueño puede cambiarla.
        """
        return {"event": "free", "left": self._permissions.free_left(), "kinds": self._permissions.free_kinds()}

    def take(self, message: dict) -> None:
        """La orden de la app: ``minutes`` de los que ofrece abre el rato; cualquier otra cosa lo cierra."""
        minutes = message.get("minutes")
        wanted = isinstance(minutes, int) and not isinstance(minutes, bool) and minutes in MINUTES
        if wanted and not self._paused() and self._permissions.free_for(minutes * 60):
            log.info("permissions: the owner stops asking for %d minute(s): %d kind(s) set to ask",
                     minutes, len(self._permissions.free_kinds()))
            self._watch()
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
            self._turn += 1
        if timer is not None:
            timer.cancel()

    def _watch(self) -> None:
        self._unwatch()
        self._again(self._turn)

    def _again(self, turn: int) -> None:
        timer = self._timer_of(min(self._permissions.free_left(), CHECK_S) + 0.5, lambda: self._look(turn))
        timer.daemon = True
        with self._lock:
            if turn != self._turn:
                return
            self._timer = timer
        timer.start()

    def _look(self, turn: int) -> None:
        with self._lock:
            if turn != self._turn:      # el dueño lo cerró, o abrió otro rato, entretanto
                return
        if self._permissions.free_left():
            self._again(turn)
            return
        log.info("permissions: asking again (the time is up)")
        self._forget("the time without asking is up")
        self._send(self.snapshot())
