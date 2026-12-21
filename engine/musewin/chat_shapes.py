"""Qué forma tienen los eventos del chat, sin lo que dicen.

El motor solo lee el chat principal. Para que un «sí» cuente también en un chat
lateral hay que saber cómo llegan sus mensajes, y eso solo se ve con un Muse de
verdad. Este módulo lo apunta en el registro con dos reglas:

- nunca un texto, un título ni un identificador: solo los nombres de los campos,
  si un valor está o no, y los valores que son de una lista corta (el papel, la
  superficie), y aun esos solo si tienen pinta de palabra clave;
- un chat lateral se nombra «#1», «#2»… por orden de aparición, nunca por su
  identificador.

``peek`` escucha un chat lateral un rato cuando una petición se queda esperando
la respuesta del dueño, que es justo cuando Muse pregunta allí y el dueño
contesta. No cambia qué se aprueba: lo que lee se cuenta y se tira.
"""

from __future__ import annotations

import asyncio
import collections
import logging
import re
import time
from typing import Callable

log = logging.getLogger(__name__)

PEEK_S = 150.0          # lo que se escucha un chat lateral: da para la pregunta de Muse y la respuesta del dueño
PEEK_EVENTS = 600
REPLAY_S = 3.0          # lo que llega nada más suscribirse es repetido, no nuevo
KNOWN_S = 30 * 60       # un chat lateral del que no se sabe nada desde hace más no es donde se está hablando
MAX_CHATS = 12
MAX_FIELDS = 30

_WORD = re.compile(r"[A-Za-z0-9_.-]{1,40}")


def word(value: object) -> str:
    """Un valor de lista corta, o «?»: nada que pueda ser una frase llega al registro."""
    if value is None:
        return "-"
    if isinstance(value, bool):
        return str(value)
    return value if isinstance(value, str) and _WORD.fullmatch(value) else "?"


def names(value: object) -> list[str]:
    """Los nombres de los campos de un objeto, recortados; lista vacía si no es un objeto."""
    if not isinstance(value, dict):
        return []
    return sorted(key[:30] if _WORD.fullmatch(key[:30]) else "?" for key in value if isinstance(key, str))[:MAX_FIELDS]


def row_of(event: object) -> dict:
    payload = event.get("payload") if isinstance(event, dict) else None
    return payload if isinstance(payload, dict) else {}


def is_side(event: object) -> bool:
    """Un evento que no es del chat principal."""
    row = row_of(event)
    return bool(row.get("is_thread")) or row.get("transcript_surface") not in (None, "main_chat")


def chat_id(event: object) -> str:
    value = row_of(event).get("session_id")
    return value if isinstance(value, str) and value else ""


def as_main(event: dict) -> dict:
    """El mismo evento, como si fuera del chat principal: para probar con él las reglas de siempre."""
    return {**event, "payload": {**row_of(event), "is_thread": False, "transcript_surface": "main_chat"}}


def shape(event: object) -> str:
    """Una línea que describe un evento sin nada de lo que dice."""
    row = row_of(event)
    inner = row.get("payload")
    context = row.get("chat_context") if isinstance(row.get("chat_context"), dict) else (
        inner.get("chat_context") if isinstance(inner, dict) else None)
    metadata = inner.get("metadata") if isinstance(inner, dict) else None
    if not isinstance(metadata, dict):
        metadata = row.get("metadata")
    at_ms = row.get("occurred_at_ms")
    parts = [
        "thread=" + word(row.get("is_thread")),
        "surface=" + word(row.get("transcript_surface")),
        "role=" + word(row.get("role")),
        "time=" + ("yes" if isinstance(at_ms, int) and not isinstance(at_ms, bool) else "no"),
        "chat_id=" + ("yes" if chat_id(event) else "no"),
        "fields=" + ",".join(names(row)),
    ]
    if isinstance(inner, dict):
        parts.append("inner=" + ",".join(names(inner)))
    if isinstance(context, dict):
        parts.append("context=" + ",".join(names(context)))
        parts.append("kind=" + word(context.get("event_kind")))
        parts.append("device_id=" + ("yes" if isinstance(context.get("device_id"), str) and context["device_id"] else "no"))
        parts.append("device=" + ("-" if context.get("device") is None else "set"))
    if isinstance(metadata, dict):
        parts.append("meta=" + ",".join(names(metadata)))
        parts.append("app=" + word(metadata.get("client_app_id")))
    return " ".join(parts)


def session_shape(event: object) -> str:
    """Lo que trae un aviso de que un chat lateral ha cambiado: el tipo de cambio y los nombres de sus campos."""
    row = row_of(event)
    return "change=%s fields=%s session=%s" % (word(row.get("change")), ",".join(names(row)), ",".join(names(row.get("session"))))


class SideChats:
    """Los chats laterales de los que se ha sabido algo, por orden de aparición. No guarda nada de lo que dicen."""

    def __init__(self, now: Callable[[], float] = time.monotonic) -> None:
        self._now = now
        self._seen: collections.OrderedDict[str, tuple[int, float]] = collections.OrderedDict()
        self._count = 0
        self._shapes: set[tuple[str, str]] = set()

    def take(self, event: object) -> str | None:
        """Cada evento del chat principal pasa por aquí. Devuelve una línea para el registro la primera vez que se
        ve un evento de una clase nueva que habla de un chat lateral; None para todo lo demás."""
        if not isinstance(event, dict):
            return None
        name = str(event.get("event"))[:60]
        if name == "sessions.updated":
            alias = self._note(chat_id(event))
            line = session_shape(event)
            return self._once(name, line, "a side chat changed (%s): %s" % (alias, line))
        if not is_side(event):
            return None
        alias = self._note(chat_id(event))
        line = shape(event)
        return self._once(name, line, "a %r event of a side chat (%s) came with the main chat: %s" % (name, alias, line))

    def _once(self, name: str, line: str, told: str) -> str | None:
        key = (name, line)
        if key in self._shapes or len(self._shapes) >= 60:
            return None
        self._shapes.add(key)
        return told

    def _note(self, found: str) -> str:
        if not found:
            return "#?"
        number = self._seen[found][0] if found in self._seen else self._count + 1
        if found not in self._seen:
            self._count = number
        self._seen[found] = (number, self._now())
        self._seen.move_to_end(found)
        while len(self._seen) > MAX_CHATS:
            self._seen.popitem(last=False)
        return "#%d" % number

    def latest(self) -> tuple[str, str] | None:
        """El chat lateral del que se supo algo más recientemente: (identificador, nombre para el registro)."""
        for found in reversed(self._seen):
            number, at = self._seen[found]
            if self._now() - at <= KNOWN_S:
                return found, "#%d" % number
            break
        return None


async def peek(session, found: str, alias: str, node_id: str, *, seconds: float = PEEK_S, limit: int = PEEK_EVENTS,
               now: Callable[[], float] = time.monotonic) -> dict:
    """Escucha un chat lateral un rato y apunta la forma de lo que llega. Devuelve las cuentas, para las pruebas."""
    from musewin import chat_approval

    counts: collections.Counter[str] = collections.Counter()
    shapes: set[tuple[str, str]] = set()
    told = {"events": 0, "replayed": 0, "owner": 0, "pc": 0, "other_user": 0, "muse_timed": 0, "main": 0}
    started = now()
    log.info("side chat %s: listening for up to %d s", alias, seconds)

    async def listen() -> None:
        async for event in session.subscribe_chat(found):
            lasted = now() - started
            if told["events"] >= limit:
                break
            told["events"] += 1
            replayed = lasted < REPLAY_S
            told["replayed"] += replayed
            name = str(event.get("event"))[:60] if isinstance(event, dict) else "?"
            counts[name] += 1
            if not isinstance(event, dict):
                continue
            if not is_side(event):
                told["main"] += 1
            same = chat_id(event) == found
            line = shape(event)
            if (name, line) not in shapes and len(shapes) < 60:
                shapes.add((name, line))
                log.info("side chat %s: first %r event%s, same chat=%s: %s", alias, name,
                         " (replayed)" if replayed else "", same, line)
            # Lo que las reglas de siempre harían con él si fuera del chat principal: quién lo escribió, y si trae hora.
            row = row_of(event)
            if name == "message.user" and row.get("role") == "user":
                message = chat_approval.read(as_main(event), node_id, quiet=True)
                who = "other_user" if message is None else message.source
                told[who] += 1
                log.info("side chat %s: a user message%s; by the usual rules it is from: %s", alias,
                         " (replayed)" if replayed else "", {"owner": "the owner", "pc": "this PC"}.get(who, "nobody"))
            elif chat_approval.muse_spoke_at(as_main(event)) is not None:
                told["muse_timed"] += 1
                log.info("side chat %s: a Muse message with its time%s", alias, " (replayed)" if replayed else "")

    try:
        await asyncio.wait_for(listen(), seconds)       # sin eventos también se acaba
    except asyncio.TimeoutError:
        pass
    except Exception as exc:
        log.info("side chat %s: could not listen: %s%s", alias, type(exc).__name__,
                 " %s" % exc.status if isinstance(getattr(exc, "status", None), int) else "")
    log.info("side chat %s: heard %d events in %d s (%d replayed, %d not of a side chat); user messages: %d the owner's, "
             "%d this PC's, %d nobody's; Muse messages with time: %d; kinds: %s", alias, told["events"], now() - started,
             told["replayed"], told["main"], told["owner"], told["pc"], told["other_user"], told["muse_timed"],
             ", ".join("%s x%d" % (word(name), count) for name, count in sorted(counts.items())[:30]))
    return {**told, "kinds": dict(counts)}
