"""Qué forma tienen los eventos del chat, sin lo que dicen.

El motor solo lee el chat principal. Para que un «sí» cuente también en un chat
lateral hay que saber cómo llegan sus mensajes, y eso solo se ve con un Muse de
verdad. Este módulo lo apunta en el registro con dos reglas:

- nunca un texto, un título ni un identificador: solo los nombres de los campos,
  si un valor está o no, y los valores que son de una lista corta (el papel, la
  superficie), y aun esos solo si tienen pinta de palabra clave;
- un chat lateral se nombra «#1», «#2»… por orden de aparición, nunca por su
  identificador.

``SideChats`` recuerda qué chats laterales se han movido hace poco: son los que
el servicio escucha mientras una petición espera la respuesta del dueño
(``WindowsService._follow_side``), para leerla allí (``chat_approval.take_side``).
"""

from __future__ import annotations

import collections
import logging
import re
import time
from typing import Callable

log = logging.getLogger(__name__)

KNOWN_S = 6 * 3600      # un chat lateral del que no se sabe nada desde hace más no es donde se está hablando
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

    def recent(self, most: int) -> list[tuple[str, str]]:
        """Los chats laterales de los que se supo algo hace poco, el último primero: (identificador, nombre para el
        registro)."""
        found = [(chat, "#%d" % number) for chat, (number, at) in reversed(self._seen.items())
                 if self._now() - at <= KNOWN_S]
        return found[:max(0, most)]

    def latest(self) -> tuple[str, str] | None:
        """El chat lateral del que se supo algo más recientemente."""
        return next(iter(self.recent(1)), None)
