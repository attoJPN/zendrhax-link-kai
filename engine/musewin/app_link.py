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
- ``{"event": "chats", "chats": [{"id", "title"}]}``: los chats laterales conocidos (se han movido desde que arrancó
  el motor), el último primero y sin archivar, para elegir el de la llamada en Configuración. Al arrancar y cuando
  cambia. Los títulos solo van a la app del dueño, nunca al registro.
- ``{"event": "muse_says", "id", "text", "done", "more"}``: lo que va escribiendo en el chat principal (o en el lateral
  de la llamada mientras dura), entero cada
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
- ``{"op": "call_start", "headphones": bool, "video": bool, "quiet": bool[, "thread_id": str]}``,
  ``{"op": "call_stop"}``, ``{"op": "call_mute", "mic_off": bool, "sound_off": bool}``: la llamada de voz. Solo de la
  app: Muse no tiene ningún comando que la abra. ``video``: la app quiere además el vídeo de Muse hablando
  (``call_video``); de aquí no sube ninguna imagen. ``quiet``: «solo actuar», la llamada callada y sin vídeo.
  ``thread_id``: el chat lateral elegido en Configuración (de la lista ``chats``); vacío o ausente es el principal.
  Durante la llamada, ``muse_says``/``owner_said`` y la lectura en voz alta siguen ese chat; al colgar vuelven al
  principal.
- ``{"op": "screenshot_send", "id", "text"[, "window": {"title", "process"}]}``: el dueño manda
  una foto de su pantalla al chat (stream-companion; no es el ``screen.capture`` de Muse, pero
  respeta las mismas exclusiones). Con ``window`` se fotografía solo esa ventana (título exacto
  y proceso, como la eligió en Configuración); si ya no está, hay varias iguales, está protegida
  o minimizada, ``problem`` es ``"window_gone"`` / ``"window_ambiguous"`` / ``"window_blocked"``
  / ``"window_minimized"`` / ``"window_elevated"`` y NO se fotografía la pantalla entera en su lugar. Sin ``window``,
  la pantalla principal entera. Se responde con
  ``{"event": "screenshot_sent", "id", "ok", "problem"}``; en pausa, ``problem`` es ``"paused"``
  y no se hace la foto.
- ``{"op": "list_windows", "id"}``: las ventanas visibles para elegir cuál fotografiar, sin las
  excluidas ni las de gestores de contraseñas ni las de la propia app. Se responde con
  ``{"event": "windows", "id", "ok", "problem", "windows": [{"title", "process"}]}``.
- ``{"op": "ten_voice_set", "on": bool}``: el interruptor de la app para leer en voz alta las
  respuestas escritas durante «Solo actuar» con el TTS registrado (stream-companion,
  ``ten_voice.py``). Vale si está encendido aquí o si lo está la variable
  ``MUSEWIN_TEN_VOICE`` (un «o»): con la variable puesta, apagarlo en la app no lo apaga.
  Sin servicio de voz registrado (ni en la app ni por ``MUSEWIN_TTS_PROVIDER`` /
  ``MUSEWIN_TTS_URL``) no se crea nada ni se envía nada, aunque esté encendido.
  Se responde, y al arrancar también se manda, ``{"event": "ten_voice", "on", "app", "env"}``
  con el estado real y de dónde viene, para que la app pueda decirlo en Configuración.
  La app lo guarda en sus ajustes y lo vuelve a mandar en cada ``hello``.
- ``{"op": "tts_config_set", "id", "provider", "url", "model", "voice", "speed",
  "instructions"?, "api_key"?, "clear_key"?, "launch_command"?, "launch_auto"?}``: registra el servicio de voz (``minimax`` / ``openai`` /
  ``voicevox``). Lo no secreto lo guarda la app en ``app-settings.json`` al recibir el sí;
  la clave API la guarda el motor cifrada con DPAPI en ``tts-config.json`` y nunca la
  devuelve: ``api_key`` vacío mantiene la guardada y ``clear_key`` la borra. La ``url``
  es obligatoria: sin registrar no hay destino por defecto. Se responde, y
  al arrancar también se manda, ``{"event": "tts_config", "id", "ok", "problem",
  "config": {"provider", "url", "model", "voice", "speed", "instructions", "configured",
  "registered", "key_set", "env_fields", "external", "insecure"}}``. Sin registrar, los
  campos van vacíos y ``configured`` / ``registered`` son falsos; ``configured`` también
  es verdadero si solo mandan las variables ``MUSEWIN_TTS_PROVIDER`` / ``MUSEWIN_TTS_URL``
  (entonces ``registered`` es falso y la app no lo guarda). ``env_fields`` son los campos
  que mandan las variables ``MUSEWIN_TTS_*`` sobre lo guardado. Si la lectura está
  encendida, se rehace al momento.
- ``{"op": "tts_test", "id", "text"?, ...config}`` y ``{"op": "tts_voices", "id", ...config}``:
  probar la voz (sintetiza y reproduce una frase corta) y listar las voces del servicio.
  Valen también con lo que se está escribiendo, sin guardar. Se responde
  ``{"event": "tts_test", "id", "ok", "problem"}`` /
  ``{"event": "tts_voices", "id", "ok", "problem", "voices": [{"id", "name"}]}``;
  ``problem`` es solo el tipo de fallo (``auth``, ``unreachable``…), sin datos.
- ``{"op": "tts_service_start", "id", ...config}``, ``{"op": "tts_service_stop", "id"}`` y
  ``{"op": "tts_service_state", "id"}``: arrancar, parar y consultar el servicio de voz
  local con el comando que el dueño escribió en Configuración (``launch_command`` /
  ``launch_auto``, guardados por la app en ``app-settings.json`` como
  ``tts_launch_command`` / ``tts_launch_auto``). Solo de la app: Muse no tiene ningún
  comando que lo configure ni lo ejecute. Solo se arranca si la ``url`` es de este PC
  (``127.0.0.1``, ``localhost``, ``::1``); si ya responde, no se arranca otro ni se para
  el que había: solo se para el árbol de procesos que arrancó el motor, y también al
  cerrar el motor. La salida va a ``tts-service.log`` en la carpeta de datos. Con
  ``launch_auto`` se arranca al encender la lectura, al guardar y al arrancar el motor
  si el interruptor guardado está encendido; antes de probar la voz, listar voces y
  leer en voz alta se espera a que responda (hasta 60 s). Se responde, y al arrancar
  también se manda, ``{"event": "tts_service", "id", "ok", "problem",
  "service": {"state", "owned", "exit_code", "problem", "log_path"}}`` con ``state``
  ``stopped`` / ``starting`` / ``ready`` / ``exited`` y ``problem`` solo el tipo
  (``external_url``, ``no_command``, ``placeholder``, ``spawn_failed``, ``timeout``,
  ``exited``), sin el comando.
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
