"""Conversación entre el motor y la app de Windows, que lo lanza como proceso hijo.

Una línea JSON por mensaje: el motor escribe eventos en su salida estándar y
lee respuestas de su entrada. El registro (``logging``) va por la salida de
errores, así que nada más escribe en la salida estándar.

Del motor a la app:

- ``{"event": "hello", ...}``: identidad y si está emparejado, al arrancar.
- ``{"event": "owner_said", "id": ..., "text": ..., "spoken": bool}``: el dueño escribió eso en el chat desde otro sitio, o lo dijo en una llamada (``spoken``)
- ``{"event": "status", "state": "connecting" | "connected" | "disconnected", "muse_name": ..., "why": "" | "restarting" | "waking"}``
- ``{"event": "ask", "id", "command", "title", "detail", "can_remember", "timeout_s",
  "text", "reason", "where", "hints", "action", "steps"}``
- ``{"event": "ask_closed", "id"}``: la pregunta ya no espera respuesta.
- ``{"event": "activity", "entry": {...}}``: un comando terminado.
- ``{"event": "rules", "rules": [...]}``: las reglas de "permitir siempre".
- ``{"event": "permissions", "permissions": {comando: "ask" | "allow" | "deny"}}``
- ``{"event": "pause", "paused": bool, "since": hora | "", "saved": bool}``: la pausa general
  (``pause.py``); al arrancar y cada vez que el dueño la cambia.
- ``{"event": "point", "id", "left", "top", "width", "height", "text", "seconds"}``: la marca que Muse
  pone en la pantalla (``pointing.py``); ``{"event": "point", "id", "off": true}`` la quita.
- ``{"event": "cursor", "x", "y", "press"}``: dónde va a actuar Muse, y cuándo pulsa (``desktop_input.shown``).
- ``{"event": "muse_picture", "image": base64 | ""}``: la imagen del Muse del dueño (``muse_picture.py``).
  ``{"event": "muse_clip", "name": "idle" | "working" | ..., "video": base64}``: después, sus animaciones en MP4
  (``muse_picture.CLIPS``), las que tenga.
- ``{"event": "muse_doing", "code", "text"}``: qué hace Muse ahora (``online`` en reposo) y cómo lo dice él.
- ``{"event": "muse_says", "id", "text", "done", "more"}``: lo que va escribiendo en el chat principal, entero cada
  vez; ``more`` si trae algo que el globo no enseña, y ``options``, las respuestas que ofrece como botones.
  ``{"event": "muse_shows", "id", "kind", "name", "url"[, "image"]}``: una imagen (llega dos veces, la segunda con
  ella), un archivo o un enlace. ``{"event": "link_preview", "id", "title", "image", "problem"}``: lo que se pidió con
  ``link_preview``. ``{"event": "chat_sent", "id", "ok", "problem"}``: si llegó lo que el dueño mandó con
  ``chat_send`` (``quick_chat.py``, ``chat_extras.py``).
- ``{"event": "call", "state": "connecting" | "listening" | "speaking" | "working" | "ended", "mic_off", "sound_off",
  "quiet", "problem", "why"}``: la llamada de voz que el dueño abrió con ``call_start`` (``voice_talk.py``).
  ``problem``: por qué no pudo ser (``unpaired``, ``offline``, ``microphone``, ``no_audio``, ``failed``); ``why``: por
  qué acabó. ``quiet``: es «solo actuar», donde la voz de Muse no suena y nunca se dice ``speaking``.
- ``{"event": "call_video", "key": bool, "unit": base64}``: un trozo del vídeo de Muse en una llamada con vídeo
  (H.264, en su orden; ``key``: trae un cuadro entero). No se guarda: la app lo dibuja en la mascota y lo tira.
- ``{"event": "backup", "asked": id, "state", "kind", "path", "time", "diff": [...], "more", "added",
  "removed", "size_before", "size_now"}``: una copia frente al archivo de ahora
  (``Backups.compare``). ``{"event": "backup_restored", "asked": id, "ok", "code", "path",
  "removed"}``: cómo acabó el deshacer del dueño.
- ``{"event": "setup", "has_token", "paired", "node_id", "ble_name", "advertised_name"[, "renewed"]}``:
  qué falta para que el PC esté listo; al arrancar y cuando cambia.
- ``{"event": "token", "ok", "problem"}``: resultado de guardar el token SDK.
- ``{"event": "pairing", "known", "steps": [{"id", "state"}], "busy", "stage", "ready", "problem",
  "phone_name", "adapter", "restart", "bluetooth", "linux", "paired", "just_paired"}``: cómo va el
  asistente de vinculación (``pair_assistant.py``). ``{"event": "pairing_log", "lines": [...]}``: su
  registro técnico.

De la app al motor:

- ``{"answer": id, "decision": "allow" | "always" | "deny"}``
- ``{"op": "forget_rule", "rule": {...}}``
- ``{"op": "set_permission", "command": ..., "mode": "ask" | "allow" | "deny"}``
- ``{"op": "set_pause", "paused": bool}``: pone o quita la pausa general.
- ``{"op": "backup_show", "id": ...}``: qué cambiaría al volver a esa copia; no cambia nada.
  ``{"op": "backup_restore", "id": ...}``: el dueño deshace ese cambio desde Actividad.
- ``{"op": "set_token", "token": ...}``: guarda el token SDK. Nunca se registra.
- ``{"op": "unpair"}``: olvida el emparejado de este PC.
- ``{"op": "setup_state"}``: pide otra vez el evento ``setup`` (tras vincular fuera de la app).
- ``{"op": "pairing_state"}``, ``{"op": "pairing_start", "lend": bool, "force": bool}``,
  ``{"op": "pairing_cancel"}``, ``{"op": "pairing_return"}``, ``{"op": "pairing_remove_linux"}``:
  el asistente de vinculación. ``lend`` es el sí del dueño a prestar el Bluetooth a WSL.
- ``{"op": "app_version", "installed": "0.1.22", "available": "0.1.23" | null}``: la versión
  de la app y la última publicada, si la app la conoce. El motor no busca versiones.
- ``{"op": "chat_open", "open": bool}``: el chat de Muse está a la vista y delante, o deja de estarlo
  (``writing_from.py``).
- ``{"op": "chat_send", "id", "text"[, "image"][, "auto"]}``: lo que el dueño escribió en el chat rápido, y una imagen
  en base64 si puso una. Nunca se registra. ``auto``: lo manda la app sola, una rutina a su hora; el dueño puede no estar.
- ``{"op": "link_preview", "id", "url"}``: el dueño quiere ver la vista previa de un enlace de Muse.
- ``{"op": "call_start", "headphones": bool, "video": bool, "quiet": bool}``, ``{"op": "call_stop"}``,
  ``{"op": "call_mute", "mic_off": bool, "sound_off": bool}``: la llamada de voz. Solo de la app: Muse no tiene ningún
  comando que la abra. ``video``: la app quiere además el vídeo de Muse hablando (``call_video``); de aquí no sube
  ninguna imagen. ``quiet``: «solo actuar», la llamada callada y sin vídeo.
- ``{"op": "stop"}``

Si la app se cierra, la entrada se acaba: las preguntas pendientes se dan por
denegadas y el motor se detiene.
"""

from __future__ import annotations

import json
import logging
import uuid
import sys
import threading
from typing import BinaryIO, Callable

from musewin.approvals import ASK_TIMEOUT_S, Decision, Request

log = logging.getLogger(__name__)

_ANSWERS = {"allow": Decision.ALLOW, "always": Decision.ALLOW_ALWAYS, "task": Decision.TASK, "deny": Decision.DENY}


class AppLink:
    def __init__(self, reader: BinaryIO | None = None, writer: BinaryIO | None = None,
                 ask_timeout_s: float = ASK_TIMEOUT_S) -> None:
        self._reader = reader if reader is not None else sys.stdin.buffer
        self._writer = writer if writer is not None else sys.stdout.buffer
        self._ask_timeout_s = ask_timeout_s
        self._write_lock = threading.Lock()
        self._lock = threading.Lock()
        self._waiting: dict[str, tuple[threading.Event, list[Decision]]] = {}
        self._closed = False
        self.on_op: Callable[[dict], None] | None = None
        self.on_closed: Callable[[], None] | None = None

    def start(self) -> None:
        threading.Thread(target=self._read, name="musewin-app-link", daemon=True).start()

    def send(self, message: dict) -> None:
        """Nunca lanza: una app que ya no escucha no debe tumbar un comando en curso."""
        try:
            line = json.dumps(message).encode("ascii") + b"\n"
            with self._write_lock:
                self._writer.write(line)
                self._writer.flush()
        except (OSError, ValueError, TypeError) as exc:
            log.warning("could not reach the app: %s", type(exc).__name__)

    @property
    def ask_timeout_s(self) -> float:
        return self._ask_timeout_s

    def ask(self, request: Request) -> Decision:
        ask_id = self.begin(request)
        if ask_id is None:
            return Decision.DENY
        decision = self.result(ask_id, self._ask_timeout_s)
        self.end(ask_id, close=decision is None)
        return Decision.TIMEOUT if decision is None else decision

    def _fields(self, ask_id: str, request: Request) -> dict:
        return {
            "id": ask_id, "command": request.command, "title": request.title,
            "detail": request.detail, "can_remember": request.rule is not None,
            "text": request.text, "reason": request.reason, "where": request.where,
            "hints": list(request.hints), "action": request.action, "steps": list(request.steps),
            "full": request.full, "changes": request.changes,
            "timeout_s": int(self._ask_timeout_s),
        }

    def begin(self, request: Request) -> str | None:
        """Abre la pregunta en la app. None si la app ya no está."""
        with self._lock:
            if self._closed:
                return None
            ask_id = uuid.uuid4().hex
            answered, slot = threading.Event(), []
            self._waiting[ask_id] = (answered, slot)
        self.send({"event": "ask", **self._fields(ask_id, request)})
        return ask_id

    def result(self, ask_id: str, timeout: float) -> Decision | None:
        """La respuesta de la app; None si en ese tiempo no la hubo. Con la app cerrada, denegado."""
        with self._lock:
            waiting = self._waiting.get(ask_id)
        if waiting is None:
            return Decision.DENY
        answered, slot = waiting
        if not answered.wait(timeout):
            return None
        return slot[0] if slot else Decision.DENY

    def end(self, ask_id: str, close: bool = False) -> None:
        """La pregunta ya no espera. ``close`` cierra su ventana: se respondió por otro lado o se acabó el tiempo."""
        with self._lock:
            self._waiting.pop(ask_id, None)
        if close:
            self.send({"event": "ask_closed", "id": ask_id})

    def deny_waiting(self) -> None:
        """Cierra como denegadas las preguntas abiertas y sus ventanas: el dueño puso la pausa."""
        with self._lock:
            waiting = list(self._waiting.items())
        for ask_id, (answered, slot) in waiting:
            slot.append(Decision.DENY)
            answered.set()
            self.send({"event": "ask_closed", "id": ask_id})

    def _read(self) -> None:
        try:
            for raw in self._reader:
                try:
                    message = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(message, dict):
                    self._take(message)
        except (OSError, ValueError):
            pass
        finally:
            self._close()

    def _take(self, message: dict) -> None:
        if "answer" in message:
            with self._lock:
                waiting = self._waiting.get(str(message["answer"]))
            if waiting is not None:
                answered, slot = waiting
                # Lo que no sea una respuesta conocida es un no.
                slot.append(_ANSWERS.get(message.get("decision"), Decision.DENY))
                answered.set()
        elif self.on_op is not None:
            try:
                self.on_op(message)
            except Exception:
                log.exception("request from the app failed")

    def _close(self) -> None:
        with self._lock:
            self._closed = True
            waiting = list(self._waiting.values())
        for answered, _slot in waiting:
            answered.set()      # sin respuesta en la casilla: denegado
        if self.on_closed is not None:
            self.on_closed()
