"""Avisa a la app de cuándo Muse está usando la pantalla, para que la rodee con un borde de color.

Cuenta los comandos de pantalla en marcha (puede haber varios a la vez) y avisa solo del primero que
empieza y del último que acaba. Lo que dura el borde después lo decide la app.

Solo ve los comandos de pantalla (``screen.*``). Un comando que por dentro haga fotos o mueva el ratón
(``system.run`` con un script) no enciende el borde. ``screen.point`` tampoco: ya dibuja su propia marca.
"""

from __future__ import annotations

import logging
import threading
from contextlib import contextmanager
from typing import Callable

log = logging.getLogger(__name__)

COMMANDS = ("screen.capture", "screen.read", "screen.input", "screen.arrange")


class ScreenUse:
    def __init__(self, tell: Callable[[dict], None] | None) -> None:
        self._tell = tell
        self._lock = threading.Lock()
        self._running = 0

    def _change(self, by: int) -> None:
        with self._lock:        # el aviso va dentro: si no, un «acaba» podría adelantar a un «empieza»
            before, self._running = self._running, self._running + by
            if self._tell is None or (before > 0) == (self._running > 0):
                return
            try:
                self._tell({"event": "screen_use", "active": self._running > 0})
            except Exception:   # es un aviso: si falla, el comando sigue
                log.exception("screen use: the app could not be told")

    @contextmanager
    def during(self, command: str):
        if command not in COMMANDS:
            yield
            return
        self._change(1)
        try:
            yield
        finally:
            self._change(-1)
