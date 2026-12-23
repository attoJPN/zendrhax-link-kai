"""El chat rápido de la app (el globo junto a la mascota) y lo que Muse está haciendo, para animar la mascota.

**Enviar.** Lo que el dueño escribe en el globo sale por la conexión de este PC (``send_chat`` del SDK) y acaba en su
chat de siempre. Muse sabe así que se escribió desde aquí. Como es un mensaje de un aparato, un «sí» escrito ahí no
aprueba nada (``chat_approval``): mientras el dueño escribe desde el globo, los permisos se preguntan en la ventana.

**Recibir.** ``LiveReplies`` saca de los eventos del chat lo que Muse va escribiendo en el chat principal, y lo que
manda además del texto (``chat_extras``). Durante una llamada en un chat lateral elegido en Configuración, el
objetivo pasa a ser ese chat (``set_target``): el globo y la lectura en voz alta siguen esa conversación, y al
colgar vuelve el principal.

**Lo que el dueño escribe en otro sitio.** ``OwnerLines`` saca lo que escribió en el chat completo, en la web o en
el móvil, para que el globo enseñe la conversación entera y no solo media.

**Qué hace.** ``Doing`` lee ``agent.status``, igual que los aparatos de Meta (``muse_presence_from_code``, en
``esp32/components/muse/muse_state.h``): su ``activity_code`` dice qué animación toca, y ``activity_text`` es la
frase del servidor, ya en el idioma del dueño.

En el registro queda el código de lo que hace y cuántos caracteres se mandaron, nunca lo que se dice.
"""

from __future__ import annotations

import base64
import binascii
import logging
import re
import time
from typing import Callable

from musegadget.link_client import check_image
from musegadget.muse_turn import Reply, _bare_message_id, _update_reply
from musewin import chat_extras

log = logging.getLogger(__name__)

MAX_SAY_CHARS = 4000
MAX_TEXT_CHARS = 20_000         # lo que cabe en el globo; lo demás se lee en el chat completo
MAX_LABEL_CHARS = 80
TELL_EVERY_S = 0.15             # mientras escribe, la app no necesita cada letra
ANSWER_WAIT_S = 10 * 60
IDLE = "online"
_CODE = re.compile(r"[a-z][a-z0-9_]{0,39}")
_REPLIES = frozenset({"delta.message_start", "delta.text_append", "delta.message_done", "message.assistant"})


def _main_chat(event: dict, role: str) -> dict | None:
    """Lo que trae un evento del chat principal; None si es de un hilo aparte o de otro."""
    payload = event.get("payload")
    if not isinstance(payload, dict) or payload.get("is_thread") or payload.get("role") not in (None, role):
        return None
    return payload if payload.get("transcript_surface") in (None, "main_chat") else None


def _target_chat(event: dict, role: str, target: str) -> dict | None:
    """Lo que trae un evento del chat objetivo: el principal si ``target`` va vacío, o ese chat lateral.

    Los eventos de un chat lateral llegan con ``is_thread`` y su ``session_id``;
    la superficie se ha visto como ``main_chat`` también allí (``chat_approval``),
    así que se aceptan las dos conocidas y ninguna otra.
    """
    if not target:
        return _main_chat(event, role)
    payload = event.get("payload")
    if not isinstance(payload, dict) or payload.get("is_thread") is not True \
            or payload.get("session_id") != target or payload.get("role") not in (None, role):
        return None
    return payload if payload.get("transcript_surface") in (None, "main_chat", "side_chat") else None


class Doing:
    """Qué está haciendo Muse: un aviso a la app cada vez que cambia."""

    def __init__(self, tell: Callable[[dict], None] | None) -> None:
        self._tell = tell
        self._now = (IDLE, "")
        self._guessed = False       # lo último es una suposición: el servidor aún no ha dicho nada

    @property
    def working(self) -> bool:
        return self._now[0] != IDLE

    def take(self, event: dict, replayed: bool = False) -> None:
        name = event.get("event")
        if name == "agent.status":
            payload = event.get("payload")
            if not isinstance(payload, dict) or payload.get("is_thread"):
                return
            code, text = payload.get("activity_code"), payload.get("activity_text")
            if not isinstance(code, str) or not code:       # los servidores de antes solo dicen ``status``
                code, text = payload.get("status"), ""
                code = IDLE if code in ("completed", "failed") else code
            if isinstance(code, str) and _CODE.fullmatch(code):
                self._guessed = False
                self._set(IDLE if code == "idle" else code, text if isinstance(text, str) else "")
        elif name == "message.user" and not replayed:
            if self._now[0] == IDLE and _main_chat(event, "user") is not None:
                self._guessed = True
                self._set("working", "")
        elif name == "delta.message_done" and self._guessed and _main_chat(event, "assistant") is not None:
            self.rest()

    def rest(self) -> None:
        """Sin conexión, o ya ha contestado: en reposo."""
        self._guessed = False
        self._set(IDLE, "")

    def _set(self, code: str, text: str) -> None:
        now = (code, " ".join(text.split())[:MAX_LABEL_CHARS] if code != IDLE else "")
        if now == self._now:
            return
        if code != self._now[0]:
            log.info("muse doing: %s", code)
        self._now = now
        if self._tell is not None:
            self._tell({"event": "muse_doing", "code": now[0], "text": now[1]})


class LiveReplies:
    """Lo que Muse escribe en el chat principal, según lo va escribiendo.

    Al suscribirse, Muse puede repetir lo último que dijo. De esos primeros segundos solo pasa lo que ya se estaba
    enseñando, o lo nuevo si el dueño acaba de preguntar algo desde el globo."""

    def __init__(self, now: Callable[[], float] = time.monotonic) -> None:
        self._now = now
        self.target = ""        # el chat lateral de la llamada en curso; vacío es el principal
        self._writing: dict[str, Reply] = {}
        self._told_at: dict[str, float] = {}
        self._over: dict[str, None] = {}
        self._asked_at: float | None = None
        self._offered: dict[str, tuple[list[str], bool]] = {}       # los botones de un mensaje, que llegan antes del final
        self._shown: dict[str, tuple] = {}
        self._just_shown = False        # se enseñó algo desde el último mensaje acabado

    def expect(self) -> None:
        self._asked_at = self._now()

    def set_target(self, chat: str) -> None:
        """El chat que se sigue: el lateral de la llamada, o el principal con ``""`` al colgar.

        Lo que Muse estuviera escribiendo en el otro chat no se mezcla: se
        olvida lo a medias, pero no lo ya enseñado (no se repite al volver).
        """
        if chat != self.target:
            self.target = chat
            self._writing.clear()
            self._just_shown = False

    def _just_asked(self) -> bool:
        return self._asked_at is not None and self._now() - self._asked_at < ANSWER_WAIT_S

    def show(self, event: dict, replayed: bool = False) -> list[tuple[dict, str]]:
        """Imágenes, archivos o un enlace: qué decirle a la app de cada uno, y de dónde bajarlo si es una imagen."""
        payload = _target_chat(event, "assistant", self.target) if event.get("event") == "delta.presentation" else None
        fresh = []
        for told, where in chat_extras.shown(payload) if payload is not None else []:
            looks = (told["kind"], told["name"], told["url"], where)
            if self._shown.get(told["id"]) == looks or (
                    replayed and told["id"] not in self._shown and not self._just_asked()):
                continue
            self._shown[told["id"]] = looks
            self._just_shown = True
            fresh.append((told, where))
        while len(self._shown) > 256:
            del self._shown[next(iter(self._shown))]
        return fresh

    def take(self, event: dict, replayed: bool = False) -> dict | None:
        name = event.get("event")
        payload = _target_chat(event, "assistant", self.target) if name in _REPLIES else None
        if payload is None:
            return None
        message_id = _bare_message_id(payload.get("message_id") or event.get("message_id") or payload.get("id"))
        if message_id is None or len(message_id) > 512 or message_id in self._over:
            return None
        try:
            reply = _update_reply(self._writing.pop(message_id, Reply(message_id)), name, payload)
        except ValueError:
            return None
        text = chat_extras.clean(reply.text, reply.done)
        if payload.get("widgets"):
            self._offered[message_id] = chat_extras.options(payload["widgets"])
            while len(self._offered) > 32:
                del self._offered[next(iter(self._offered))]
        offered, more = self._offered.get(message_id, ([], False))
        # Lo que el mensaje adjunta suele ser lo mismo que ya se enseñó aparte: entonces no falta nada por ver.
        more = more or bool(isinstance(payload.get("resources"), list) and payload["resources"] and not self._just_shown)
        if reply.done:
            self._just_shown = False
            self._offered.pop(message_id, None)
            self._over[message_id] = None
            while len(self._over) > 512:
                del self._over[next(iter(self._over))]
        else:
            self._writing[message_id] = reply
            while len(self._writing) > 32:
                del self._writing[next(iter(self._writing))]
        if replayed and message_id not in self._told_at and not self._just_asked():
            return None
        last = self._told_at.get(message_id)
        if not text and not (reply.done and (more or offered)):
            return None
        if not reply.done and last is not None and self._now() - last < TELL_EVERY_S:
            return None
        self._told_at[message_id] = self._now()
        while len(self._told_at) > 64:
            del self._told_at[next(iter(self._told_at))]
        return {"event": "muse_says", "id": message_id, "text": text[:MAX_TEXT_CHARS], "done": reply.done,
                "more": more or len(text) > MAX_TEXT_CHARS, "options": offered if reply.done else []}


class OwnerLines:
    """Lo que el dueño escribe en el chat principal desde otro sitio (el chat completo, la web, el móvil).

    Lo del propio globo no pasa por aquí: la app ya lo enseñó al mandarlo. Tampoco lo que manda el PC por su cuenta
    (avisos, capturas), ni lo que Muse repite al conectar.

    Lo que el dueño DICE en una llamada de voz desde este PC sí pasa: Muse lo escribe en el chat a nombre de este PC
    y con la marca de audio (``chat_context.device``), y sin esto el dueño no vería sus propias frases. Enseñarlas no
    las convierte en un «sí»: los permisos por chat solo valen escritos desde la app de Muse (``chat_approval``)."""

    def __init__(self, node_id: str) -> None:
        self._node_id = node_id
        self.target = ""        # como en ``LiveReplies``: el chat lateral de la llamada, o el principal
        self._seen: dict[str, None] = {}

    def set_target(self, chat: str) -> None:
        self.target = chat

    def take(self, event: dict, replayed: bool = False) -> dict | None:
        from musewin import chat_approval
        written = chat_approval.read(event, self._node_id, quiet=True, chat=self.target)
        spoken = written is not None and written.source == "pc" and _spoken(event)
        if written is None or not (written.source == "owner" or spoken) or not written.message_id \
                or written.message_id in self._seen:
            return None
        if spoken and not written.text.strip():
            return None             # aún sin transcribir: llegará otra vez con el texto
        self._seen[written.message_id] = None
        while len(self._seen) > 256:
            del self._seen[next(iter(self._seen))]
        text = written.text.strip()
        if replayed or not text:
            return None
        log.info("quick chat: the owner %s %d characters", "said, in a call," if spoken else "wrote somewhere else", len(text))
        return {"event": "owner_said", "id": written.message_id, "text": text[:MAX_TEXT_CHARS], "spoken": spoken}


VOICE_DEVICE = "app-audio"      # como marca Muse lo que llega hablado (``chat_context.device``)


def _spoken(event: dict) -> bool:
    row = event.get("payload") if isinstance(event, dict) else None
    inner = row.get("payload") if isinstance(row, dict) and isinstance(row.get("payload"), dict) else {}
    context = row.get("chat_context") if isinstance(row, dict) and isinstance(row.get("chat_context"), dict) \
        else inner.get("chat_context")
    return isinstance(context, dict) and context.get("device") == VOICE_DEVICE


async def send(session, text: object, image: object = None, chat: str = "") -> str:
    """Manda al chat lo que el dueño escribió en el globo, con una imagen (en base64) si puso una. Vacío si llegó;
    si no, por qué no. ``chat`` es el chat lateral destino (el de la llamada, o el que se
    mantiene tras colgar); vacío es el principal."""
    words = text.strip() if isinstance(text, str) else ""
    picture, kind = b"", ""
    if image:
        try:
            picture = base64.b64decode(image, validate=True) if isinstance(image, str) else b""
            kind = chat_extras.picture_kind(picture)
            check_image(picture, kind)
        except (ValueError, binascii.Error):
            return "image"
    if not words and not picture:
        return "empty"
    if len(words) > MAX_SAY_CHARS:
        return "long"
    if session is None or not session.registered.is_set():
        return "offline"
    try:
        reply = await (session.send_image(picture, kind, chat or None, message=words,
                                          filename="imagen." + kind.rpartition("/")[2])
                       if picture else session.send_chat(words, chat or None))
    except TimeoutError:
        log.warning("quick chat: no answer to a message; it may have arrived")
        return "unsure"
    except Exception as exc:
        log.warning("quick chat: a message could not be sent: %s", type(exc).__name__)
        return "failed"
    if not (isinstance(reply, dict) and reply.get("ok")):
        log.warning("quick chat: Muse refused a message: %s", reply.get("status") if isinstance(reply, dict) else "?")
        return "failed"
    log.info("quick chat: %d characters sent%s", len(words), f" with a picture of {len(picture)} bytes" if picture else "")
    return ""
