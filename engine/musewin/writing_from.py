"""Desde dónde le escribe el dueño a Muse: la app de este PC, la web en otro sitio o la app del móvil.

La app enseña el chat de Muse como una página web, y a Muse le llega como cualquier otro mensaje «de la web»: sin
esto no sabe que el dueño está en este PC, y pregunta o supone mal. Muse no deja que un aparato añada nada a un
mensaje del dueño, así que se deduce aquí y se le cuenta cuando usa el PC: en ``device.presence``, y en la
respuesta de lo primero que pida después de cada mensaje.

Se deduce, no se lee de la página: el mensaje viene marcado como de la web, la app tenía el chat delante en ese
momento, y alguien acababa de tocar el teclado o el ratón. Nunca se mira ni se guarda lo que dice el mensaje.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Callable

log = logging.getLogger(__name__)

WEB_APPS = frozenset({"hatch-web"})     # la marca de la web de Muse, que es la que lleva esta app
TYPING_S = 20.0         # quien acaba de mandar el mensaje tocó algo hace nada
JUST_CLOSED_S = 3.0     # mandar y cambiar de ventana enseguida: el mensaje tarda un poco en dar la vuelta
OLD_MS = 120_000        # lo que llega al conectar puede ser de antes: ya no se sabe qué había delante

HERE, WEB, OTHER = "this_pc", "web", "muse_app"
MEANS = {
    HERE: ("The owner typed their last message in the chat inside the Zendrhax Link app, on this PC: they are in "
           "front of it. \"Here\", \"this PC\", \"my screen\" mean this one."),
    WEB: "The owner's last message came from Muse's website in a browser, not from the app on this PC.",
    OTHER: ("The owner's last message came from another Muse app, most likely on their phone, not from this PC's app: "
            "they may not see what opens on this screen."),
}


class WritingFrom:
    def __init__(self, node_id: str, idle_s: Callable[[], float | None],
                 now: Callable[[], float] = time.monotonic,
                 wall_ms: Callable[[], int] = lambda: int(time.time() * 1000)) -> None:
        self._node_id, self._idle_s, self._now, self._wall_ms = node_id, idle_s, now, wall_ms
        self._lock = threading.Lock()
        self._open = False
        self._closed_at: float | None = None
        self._place = ""            # vacío: aún no se sabe
        self._seen_ms = 0
        self._told = True

    def chat_open(self, is_open: bool) -> None:
        """La app dice si el chat está a la vista y delante."""
        with self._lock:
            if self._open and not is_open:
                self._closed_at = self._now()
            self._open = is_open

    def take(self, event: object) -> None:
        """Cada evento del chat pasa por aquí; solo cuentan los mensajes del dueño."""
        from musewin.chat_approval import _main_chat_row
        row = _main_chat_row(event, "message.user", "user")
        if row is None:
            return
        inner = row.get("payload") if isinstance(row.get("payload"), dict) else {}
        metadata = inner.get("metadata") if isinstance(inner.get("metadata"), dict) else {}
        context = row.get("chat_context") if isinstance(row.get("chat_context"), dict) else inner.get("chat_context")
        app, at_ms = metadata.get("client_app_id"), row.get("occurred_at_ms")
        if (not isinstance(context, dict) or context.get("device") is not None or not isinstance(app, str) or not app
                or not isinstance(at_ms, int) or isinstance(at_ms, bool)
                or self._node_id in (context.get("device_id"), metadata.get("client_device_id"))):
            return                  # lo manda este PC, una llamada de voz u otro aparato
        idle = self._idle_s()
        with self._lock:
            if at_ms <= self._seen_ms:
                return
            self._seen_ms = at_ms
            if self._wall_ms() - at_ms > OLD_MS:
                return
            in_front = self._open or (self._closed_at is not None and self._now() - self._closed_at < JUST_CLOSED_S)
            if app.casefold() not in WEB_APPS:
                self._place = OTHER
            elif in_front and idle is not None and idle < TYPING_S:
                self._place = HERE
            else:
                self._place = WEB
            self._told = False
            log.info("the owner wrote from: %s", self._place)

    def wrote_here(self) -> None:
        """Lo mandó desde el chat rápido de la app: aquí no hay nada que deducir."""
        with self._lock:
            self._place, self._told = HERE, False
            log.info("the owner wrote from: %s (quick chat)", HERE)

    def place(self) -> str:
        with self._lock:
            return self._place

    def news(self) -> str:
        """Lo que hay que decirle a Muse con su siguiente respuesta; vacío si ya se le dijo para ese mensaje."""
        with self._lock:
            if self._told:
                return ""
            self._told = True
            return MEANS[self._place]
