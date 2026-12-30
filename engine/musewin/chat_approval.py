"""Aprobar desde el chat, sin tener que estar en el PC.

Con "Responder a los permisos desde el chat" encendido, lo que necesita
permiso no abre la ventana de la app: quien pregunta es Muse, en el chat, con
sus palabras y al momento, esté el dueño donde esté (el chat también está en
la app del PC). Con el interruptor apagado, la ventana de siempre.

1. El PC no ejecuta el comando y se lo devuelve a Muse enseguida, diciéndole
   que le pida permiso al dueño en el chat.
2. Muse se lo pide. El dueño responde «sí» o «no».
3. El PC lee esa respuesta él mismo, del chat; no se fía de lo que Muse diga
   que respondió el dueño.
4. Muse repite el comando, exactamente el mismo, y el PC lo deja pasar una
   vez, o lo niega.

El PC no escribe nada en el chat. Lo que manda un aparato aparece como si lo
hubiera escrito el dueño, y el servidor de Muse no lo entrega hasta que Muse
acaba su turno (probado el 2026-12-10): una pregunta del PC llegaba tarde y
no se entendía.

Una respuesta solo cuenta si:

- es un mensaje del dueño enviado desde la app de Muse (lleva el identificador
  de esa app). Lo que manda este PC, u otro aparato conectado con el SDK, no
  cuenta: Muse puede hacer que un aparato escriba en el chat;
- lo último que Muse dijo en ese chat antes de ella es la pregunta, con su referencia. Cada petición lleva una
  (``ZL-47K9M``), nueva cada vez, que el PC le da a Muse en la negativa. Es la misma regla en el chat principal y en
  los laterales, espere una petición o varias: si Muse cambió de tema después de preguntar, un «sí» responde a ese
  otro tema, lo pendiente se olvida y Muse tiene que volver a pedirlo. Hasta la 0.1.142 el principal no pedía
  referencia, y un lateral solo miraba lo último que dijo Muse si esperaban varias: un «sí» a otra pregunta aprobaba
  lo que esperaba;
- es su primer mensaje después de esa pregunta. Si escribe otra cosa, lo pendiente también se olvida;
- si cita un mensaje, o viene de pulsar un botón, es de justo esa pregunta. Citar cualquier otro, o pulsar el «Sí» de
  una pregunta vieja, no aprueba nada, se conozca aquí o no (lo anterior a la petición no se conoce): responde a aquello;
- el mensaje entero es «sí» o «no» (o yes, permitir, allow, denegar, deny). Si es escribir un archivo
  que no cabe entero en el chat (``write_view``), el «sí» tiene que ser «sí, sin verlo entero».

Lo que esto no ve: si Muse junta en un mismo mensaje el permiso y otra pregunta, el PC no sabe a cuál responde el
«sí». Se le pide que no lo haga; es una instrucción, no una garantía. Con dos referencias en un mensaje, ninguna vale.

Los chats laterales son conversaciones en paralelo: el servicio escucha los que se han movido hace poco mientras algo
espera (``take_side``). El primer chat donde Muse escribe la referencia es el de la pregunta (``place``), y solo allí
se contesta. La forma de esos eventos se vio con un Muse de verdad el 2026-12-21.

Lo que se oye en directo y lo que no. Muse corta la escucha de vez en cuando, y en ese hueco pudo decir otra cosa: al
volver a escuchar (``listening_again``) ya no se sabe qué fue lo último. En el principal lo dice entonces el historial
(``_read_history``), con la misma regla. En un lateral no hay historial que leer: el «sí» no cuenta y se vuelve a pedir.

En el chat rápido de la app el dueño escribe desde este PC, y eso nunca cuenta como
respuesta. Mientras lo usa (``owner_at_app``) está delante de la app: los permisos salen en
la ventana de siempre, con el comando exacto, hasta que escriba desde otro sitio.

Una respuesta, una petición. Mientras no se sabe en qué chat preguntó Muse por algo (o fue en el principal),
cualquier otra cosa que pida se rechaza sin guardarla (``BUSY_CHAT``) y tendrá que pedirla después, con su propia
pregunta. En cuanto la referencia la ata a un chat lateral ya no tapa a las demás: solo se contesta allí.
Y vale para lo que se pidió, entero: la huella incluye todos los parámetros
(``approvals.exact_of``), también el contenido de un archivo que en el permiso
se ve recortado. Lo pendiente y los «sí» sin usar se olvidan en cuanto el dueño
apaga el interruptor, cambia un permiso o pausa a Muse (``forget``).

Qué se aprueba: el dueño lee lo que Muse le cuenta, no el comando. El «sí»
vale para lo que el PC tenía pendiente, exacto, pero el PC no puede comprobar
que Muse lo haya descrito bien. Por eso viene apagado, no vale para actuar
como administrador, nunca guarda un "permitir siempre" y lo que se ejecutó
queda en Actividad. También se apoya en que el servidor de Muse dice de verdad
quién escribió cada mensaje, que desde aquí no es comprobable.

En el registro queda qué pasó y cuándo, nunca el texto de ningún mensaje.
"""

from __future__ import annotations

import collections
import hashlib
import logging
import re
import secrets
import threading
import time
import unicodedata
from dataclasses import dataclass
from typing import Callable

from musegadget.muse_turn import _bare_message_id, _final_text
from musewin.approvals import Decision, Request

log = logging.getLogger(__name__)

QUESTION_S = 15 * 60    # lo que una petición espera la respuesta del dueño
GRANT_S = 10 * 60       # lo que vale un «sí» sin que Muse repita el comando
AT_APP_S = 10 * 60      # tras escribir en el chat rápido de la app, los permisos salen en su ventana este rato
RETRY_WAIT_S = 3.0      # Muse repite el comando nada más leer el «sí»: un momento para que llegue aquí también
UNSEEN_MS = 120_000     # sin haber visto nada del chat, lo anterior a esto no puede ser la pregunta de Muse
MAX_QUESTIONS = 8
# Lo que una petición que Muse aún no ha preguntado tapa el paso a otra: su pregunta puede estar llegando.
REPLACE_AFTER_S = 60.0
MAX_ANSWER_CHARS = 40
TYPED_NEAR_MS = 5_000   # un «sí» que llega mientras el PC teclea (o justo entonces) pudo teclearlo Muse: no cuenta
SIDE_TEXT_CHARS = 20_000    # de un mensaje de Muse, el final que se guarda mientras llega para buscar la referencia
SIDE_MESSAGES = 8           # los últimos mensajes de Muse que se siguen en cada chat
SIDE_CHATS = 4              # chats laterales de los que se guarda algo a la vez
MAIN = ""                   # el chat principal, entre los demás
UNREADABLE = "?"            # responde a algo, pero no se entiende a qué: no es la pregunta
_MUSE_SAYS = ("delta.message_start", "delta.text_append", "delta.message_done", "message.assistant")
_REFERENCE_DIGITS, _REFERENCE_LETTERS = "34679", "ACDEFHJKLMNPRTUVWXY"      # sin los que se confunden al leer
# Cualquier referencia, espere o no: en un mensaje con más de una no se sabe a cuál responde un «sí».
_ANY_REFERENCE = re.compile(rf"(?<![a-z0-9])zl[^a-z0-9]{{0,3}}([{_REFERENCE_DIGITS}]{{2}}[{_REFERENCE_DIGITS}{_REFERENCE_LETTERS}]{{2}}"
                            rf"[{_REFERENCE_LETTERS}])(?![a-z0-9])", re.IGNORECASE)
# Como administrador se responde en el PC: el aviso de Windows solo se acepta allí.
ADMIN = frozenset({"system.admin"})        # solo por el chat si el dueño lo encendió aparte

_YES = frozenset({"si", "yes", "permitir", "allow"})
_NO = frozenset({"no", "denegar", "deny"})
# Un archivo que el chat no enseña entero (``write_view``): el sí tiene que decir que no se vio entero.
_UNSEEN_YES = frozenset({"si sin verlo entero", "yes without seeing it all"})
_AROUND = " \t\r\n.!¡,;:\"'«»"


_NO_REFERENCE = "the owner answered, but Muse has not asked with the reference; the answer does not count"


def answer_in(text: object, unseen: bool = False) -> Decision | None:
    """«sí» o «no», si el mensaje entero es eso. Cualquier otra cosa es un mensaje para Muse.

    Con ``unseen`` (lo que se aprueba no se vio entero en el chat) solo vale «sí, sin verlo entero»."""
    if not isinstance(text, str) or len(text) > MAX_ANSWER_CHARS:
        return None
    plain = "".join(char for char in unicodedata.normalize("NFD", text.casefold())
                    if not unicodedata.combining(char)).strip(_AROUND)
    words = " ".join("".join(" " if char in _AROUND else char for char in plain).split())
    if words in _UNSEEN_YES:
        return Decision.ALLOW_CHAT
    if plain in _YES:
        return None if unseen else Decision.ALLOW_CHAT
    return Decision.DENY_CHAT if plain in _NO else None


def new_reference() -> str:
    """Lo que Muse pone en su pregunta para que el PC la reconozca: «ZL-47K9M». No es un secreto
    (Muse la conoce): distingue esta petición de cualquier otra cosa que se diga en cualquier chat."""
    both = _REFERENCE_DIGITS + _REFERENCE_LETTERS
    return "ZL-" + secrets.choice(_REFERENCE_DIGITS) + secrets.choice(_REFERENCE_DIGITS) + "".join(
        secrets.choice(both) for _ in range(2)) + secrets.choice(_REFERENCE_LETTERS)


def _letters(text: str) -> str:
    return "".join(char for char in text.casefold() if char.isascii() and char.isalnum())


def mentions(text: object, reference: str) -> bool:
    """Si un texto trae la referencia, se escriba con el guion, sin él, con espacios o en minúsculas."""
    wanted = _letters(reference)
    return isinstance(text, str) and len(wanted) >= 6 and wanted in _letters(text)


# Las apps de Muse cuyos mensajes cuentan como del dueño, cuando se conocen (``client_app_id``). Vacío:
# cualquiera que no sea un aparato del SDK. Las del SDK se rechazan siempre.
_OWNER_APPS: frozenset[str] = frozenset()
_GADGET_APPS = frozenset({"musegadget", "muse-gadget", "musewin", "zendrhax-link"})


def _main_chat_row(event: object, name: str, role: str) -> dict | None:
    if not isinstance(event, dict) or event.get("event") != name:
        return None
    row = event.get("payload")
    if not isinstance(row, dict) or row.get("role") != role or row.get("is_thread"):
        return None
    return row if row.get("transcript_surface") in (None, "main_chat") else None


def _side_chat_row(event: object, chat: str) -> dict | None:
    """La fila de un evento que es de ese chat lateral y de ningún otro sitio; None para todo lo demás."""
    row = event.get("payload") if isinstance(event, dict) else None
    if not chat or not isinstance(row, dict) or row.get("is_thread") is not True or row.get("session_id") != chat:
        return None
    return row if row.get("transcript_surface") in (None, "main_chat") else None     # así llegan (visto el 2026-12-21)


@dataclass(frozen=True)
class ChatMessage:
    source: str             # "pc": lo mandó este PC; "owner": el dueño, desde la app de Muse
    text: str
    at_ms: int
    message_id: str
    reply_to: str           # el mensaje que cita; vacío si no cita ninguno
    tapped: str = ""        # el mensaje de Muse cuyo botón pulsó; vacío si lo escribió

    def is_for_another(self, last: "_Said | None") -> bool:
        """Dice a qué mensaje responde, y no es ``last``."""
        return any(told and (last is None or _bare_message_id(told) != last.message_id) for told in (self.reply_to, self.tapped))


def _tapped(metadata: dict) -> str:
    """El mensaje del botón que se pulsó. Llega en ``message_origin`` (``kind`` ``options_widget``), con el texto del
    botón como si se hubiera escrito; en lo que se escribe ese campo no está (visto con un Muse de verdad)."""
    origin = metadata.get("message_origin")
    if origin is None:
        return ""
    found = origin.get("message_id") if isinstance(origin, dict) else None
    return found if isinstance(found, str) and found else UNREADABLE


def read(event: object, node_id: str, quiet: bool = False, chat: str = "") -> ChatMessage | None:
    """Un mensaje del chat principal que cuenta aquí; None para todo lo demás. ``quiet``: sin anotarlo (lo lee también
    el chat rápido, y una vez en el registro basta). Con ``chat``, lo mismo para ese chat lateral y solo para ese."""
    note = log.debug if quiet else log.info
    row = _main_chat_row(event, "message.user", "user")
    if chat:
        row = _side_chat_row(event, chat)
        if row is not None and (event.get("event") != "message.user" or row.get("role") != "user"):
            row = None
    if row is None:
        return None
    inner = row.get("payload") if isinstance(row.get("payload"), dict) else {}
    context = row.get("chat_context") if isinstance(row.get("chat_context"), dict) else inner.get("chat_context")
    if not isinstance(context, dict) or context.get("event_kind") not in (None, "message"):
        return None
    device, at_ms = context.get("device_id"), row.get("occurred_at_ms")
    if not isinstance(device, str) or not device or isinstance(at_ms, bool) or not isinstance(at_ms, int):
        return None
    text = inner.get("content") if isinstance(inner.get("content"), str) else row.get("display_text")
    if not isinstance(text, str):
        return None
    message_id, reply_to = row.get("message_id"), row.get("reply_to_message_id")
    # Sin cita llega vacío (visto con un Muse de verdad).
    found = ChatMessage("pc", text, at_ms, message_id if isinstance(message_id, str) else "",
                        reply_to if isinstance(reply_to, str) else "" if reply_to is None else UNREADABLE)
    if device == node_id:
        return found
    metadata = inner.get("metadata") if isinstance(inner.get("metadata"), dict) else {}
    app = metadata.get("client_app_id")
    # Sin la marca de la app de Muse no es el dueño escribiendo: es una llamada de voz u otro aparato.
    if not isinstance(app, str) or not app or context.get("device") is not None:
        return None
    # La marca de un aparato del SDK (la pone el servidor con lo que el aparato dice ser) no es la app.
    if app.casefold() in _GADGET_APPS or metadata.get("client_device_id") == node_id:
        note("chat approval: a message marked as app %r is not the Muse app; ignored", app[:40])
        return None
    if _OWNER_APPS and app not in _OWNER_APPS:
        note("chat approval: a message from app %r, which is not a known Muse app; ignored", app[:40])
        return None
    note("chat approval: message from app %r", app[:40])
    return ChatMessage("owner", found.text, at_ms, found.message_id, found.reply_to, _tapped(metadata))


def _row_text(row: dict, message_id: str) -> str | None:
    """El texto de un mensaje de Muse ya acabado; None si el evento no lo dice."""
    text = _final_text(row, message_id)
    if text is None and isinstance(row.get("payload"), dict):       # la fila del historial lleva el mensaje dentro
        content = row["payload"].get("content")
        parts = [content] if isinstance(content, str) else [
            item["text"] for item in content if isinstance(item, dict) and isinstance(item.get("text"), str)
        ] if isinstance(content, list) else []
        text = "\n".join(parts) if parts else None
    return text


def _time(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def key_of(request: Request) -> str:
    """Lo que identifica una petición: el «sí» vale para esta, exacta, y no para otra parecida.

    En ``screen.input`` es lo que hace, no las letras de la orden: de eso ya es la huella (``same_screen.approved``)."""
    if request.command == "screen.input" and request.exact:
        return hashlib.sha256(f"{request.command}\0{request.exact}".encode()).hexdigest()
    exact = "\0".join((request.command, request.detail, request.text, request.where, request.action, request.exact))
    return hashlib.sha256(exact.encode("utf-8", "replace")).hexdigest()


class _Question:
    def __init__(self, command: str, now: float, mark_ms: int, unseen: bool = False) -> None:
        self.command, self.made_at = command, now
        self.unseen = unseen                    # el chat no lo enseñaba entero: «sí, sin verlo entero»
        self.mark_ms = mark_ms                  # hasta aquí, lo que hay en el chat es anterior a la negativa
        self.decision: Decision | None = None
        self.decided_at = 0.0
        self.reference = new_reference()        # lo que Muse escribe en su pregunta
        self.place: str | None = None           # el chat donde la escribió: MAIN o un lateral; None: en ninguno aún
        self.unheard = False                    # el dueño dijo «sí» o «no», pero Muse había preguntado sin la referencia


class _Said:
    """Un mensaje de Muse: qué referencias trae y cuándo empezó. El texto, solo mientras llega."""

    def __init__(self, message_id: str) -> None:
        self.message_id = message_id
        self.started: int | None = None         # según el servidor, si se supo
        self.text = ""
        self.spoke = False                      # trae texto o botones: el dueño pudo contestar a esto
        self.references: set[str] = set()       # las de lo que esperaba
        self.others = False                     # y alguna más, que ya no espera: no se sabe a cuál va un «sí»

    def read(self, text: str, waiting: list[_Question]) -> None:
        self.spoke = self.spoke or bool(text.strip())
        known = {_letters(question.reference) for question in waiting}
        self.references.update(question.reference for question in waiting if mentions(text, question.reference))
        self.others = self.others or any("zl" + _letters(found) not in known | {_letters(one) for one in self.references}
                                         for found in _ANY_REFERENCE.findall(text))

    def asks(self, question: _Question) -> bool:
        """Este mensaje pregunta por eso y por nada más."""
        return self.references == {question.reference} and not self.others


class _Place:
    """Lo que se sigue de un chat mientras algo espera: los últimos mensajes de Muse, en el orden en que empezaron a llegar."""

    def __init__(self) -> None:
        self.said: collections.OrderedDict[str, _Said] = collections.OrderedDict()

    def of(self, message_id: str, limit: int = SIDE_MESSAGES) -> _Said:
        said = self.said.setdefault(message_id, _Said(message_id))
        while len(self.said) > limit:
            self.said.popitem(last=False)
        return said

    def last(self, before_ms: int) -> _Said | None:
        """Lo último que Muse dijo antes de esa hora."""
        found = None
        for said in self.said.values():
            if not said.spoke or (said.started is not None and said.started >= before_ms):
                continue
            if found is None or said.started is None or found.started is None or said.started >= found.started:
                found = said
        return found


class ChatApprovals:
    """Hace de ``ask`` para ``Approver``: el chat si el dueño lo encendió, la ventana si no."""

    def __init__(self, link, enabled: Callable[[], bool], node_id: str,
                 now: Callable[[], float] = time.monotonic,
                 wall_ms: Callable[[], int] = lambda: int(time.time() * 1000),
                 retry_wait_s: float = RETRY_WAIT_S, admin: Callable[[], bool] = lambda: False) -> None:
        self._link, self._enabled, self._node_id, self._admin = link, enabled, node_id, admin
        self._now, self._wall_ms, self._retry_wait_s = now, wall_ms, retry_wait_s
        self._lock = threading.Lock()
        self._questions: dict[str, _Question] = {}
        self._last_ms: int | None = None        # la hora del servidor de lo último visto en el chat
        # Cuándo usó Muse el ratón y el teclado sin que nadie lo viera antes (``pc_typed``).
        self._typed: collections.deque[tuple[int, int]] = collections.deque(maxlen=16)
        # Los últimos mensajes del chat, con la forma de los eventos. None sin conexión: entonces
        # no se puede leer la respuesta y solo queda la ventana. Lo pone el servicio.
        self.recent: Callable[[], list] | None = None
        self._at_app: float | None = None       # cuándo escribió el dueño en el chat rápido de la app
        self._places: collections.OrderedDict[str, _Place] = collections.OrderedDict()
        self._told = threading.local()          # la referencia de lo que ``ask`` acaba de dejar esperando, por hilo

    def is_on(self) -> bool:
        """Si el dueño tiene encendido responder a los permisos desde el chat."""
        return bool(self._enabled())

    def owner_at_app(self) -> None:
        """El dueño acaba de escribir en el chat rápido: lo que esperaba su «sí» en el chat se preguntará en la ventana."""
        with self._lock:
            self._at_app = self._now()
            for key in [key for key, question in self._questions.items() if question.decision is None]:
                del self._questions[key]

    def _in_front(self) -> bool:
        return self._at_app is not None and self._now() - self._at_app < AT_APP_S

    def waiting(self) -> bool:
        """Hay un permiso esperando la respuesta del dueño en el chat."""
        with self._lock:
            self._forget_old()
            return any(question.decision is None for question in self._questions.values())

    def pc_typed(self, start_ms: int, end_ms: int) -> None:
        """Muse acaba de usar el ratón y el teclado de este PC, entre esas dos horas del reloj."""
        with self._lock:
            self._typed.append((start_ms, end_ms))

    def _typed_near(self, at_ms: int) -> bool:
        return any(start - TYPED_NEAR_MS <= at_ms <= end + TYPED_NEAR_MS for start, end in self._typed)

    def forget(self, why: str) -> int:
        """Olvida lo que espera respuesta y los «sí» sin usar: el dueño cambió algo y ya no valen."""
        with self._lock:
            dropped = len(self._questions)
            self._questions.clear()
        if dropped:
            log.info("chat approval: %d held request(s) and unused answer(s) dropped: %s", dropped, why)
        return dropped

    def _still_allowed(self) -> bool:
        """Con el interruptor apagado no queda nada pendiente; sin el de administrador, nada de administrador."""
        if not self._enabled():
            self.forget("answering from the chat is off")
            return False
        if not self._admin():
            with self._lock:
                for key in [key for key, question in self._questions.items() if question.command in ADMIN]:
                    del self._questions[key]
        return True

    def take(self, event: object) -> None:
        """Cada evento de la escucha del chat principal pasa por aquí. Nunca lanza."""
        try:
            if not self._still_allowed():
                return
            name = event.get("event") if isinstance(event, dict) else None
            row = event.get("payload") if isinstance(event, dict) else None
            message = read(event, self._node_id)
            with self._lock:
                self._note_time(row, message)
            if name in _MUSE_SAYS:
                if isinstance(row, dict) and not row.get("is_thread") and row.get("transcript_surface") in (None, "main_chat"):
                    self._heard(MAIN, name, row)
            elif message is not None and message.source == "owner":
                self._answered(MAIN, message)
        except Exception:
            log.exception("chat approval: could not read a chat event")

    def _note_time(self, row: object, message: ChatMessage | None) -> None:
        """La hora de lo último visto en el chat principal, y si el dueño ya escribe desde otro sitio. Con el cerrojo."""
        at_ms = _time(row.get("occurred_at_ms")) if isinstance(row, dict) else None
        if message is not None and message.source == "owner" and (self._last_ms is None or message.at_ms > self._last_ms):
            self._at_app = None         # ya no está ante la app
        if at_ms is not None:
            self._last_ms = at_ms if self._last_ms is None else max(self._last_ms, at_ms)

    def _judge(self, asked: list, last: _Said | None, message: ChatMessage) -> str:
        """El dueño ha escrito tras lo que esperaba en ese chat (``asked``): se apunta su respuesta a lo último que
        Muse preguntó (``last``), y lo demás que esperaba allí se olvida. Devuelve qué anotar. Con el cerrojo."""
        # Si cita o pulsa un botón, solo vale el de esa pregunta: de lo que se dijo antes de la petición no se sabe nada.
        elsewhere = message.is_for_another(last)
        named = [question for _, question in asked if last is not None and not elsewhere and last.asks(question)]
        decision, typed = None, False
        if named:
            decision = answer_in(message.text, unseen=named[0].unseen)
            if decision is Decision.ALLOW_CHAT and self._typed_near(message.at_ms):
                # Con el ratón y el teclado, Muse puede escribir en un chat abierto en el navegador:
                # un «sí» que coincide con eso no se puede dar por del dueño.
                decision, typed = None, True
        dropped = 0
        for key, question in asked:
            if question in named and decision is not None:
                question.decision, question.decided_at = decision, self._now()
            else:                       # se habla de otra cosa: un «sí» posterior no es para esto
                del self._questions[key]
                dropped += 1
        where = "a side chat" if asked[0][1].place else "the chat"
        if typed:
            log.warning("chat approval: a yes arrived while this PC was typing; not counted, "
                        "%d held request(s) dropped", dropped)
            return ""
        how = " by tapping its option" if message.tapped else ", quoting the question" if message.reply_to else ""
        told = f"the owner answered in {where}{how}: {decision.value} for {named[0].command}" if decision is not None else (
            f"the owner wrote something else in {where}" if named else
            f"the owner {'tapped an option of' if message.tapped else 'quoted'} a message in {where} that is not the question"
            if elsewhere else
            f"the owner wrote in {where}, but the last thing Muse said there was not that question alone, "
            f"with its reference")
        return told + (f"; {dropped} held request(s) dropped" if dropped else "")

    def reference(self) -> str:
        """La referencia de lo que ``ask`` acaba de dejar esperando en este hilo; vacía si no dejó nada."""
        return getattr(self._told, "reference", "")

    def unheard(self) -> bool:
        """Si a lo que ``ask`` acaba de dejar esperando en este hilo el dueño ya contestó, y no contó porque la pregunta
        de Muse no llevaba la referencia (visto con un Muse de verdad el 2026-12-30: tres veces la misma pregunta)."""
        return bool(getattr(self._told, "unheard", False))

    def _miss(self, message: ChatMessage) -> bool:
        """El dueño contestó algo que no se puede unir a ninguna pregunta: se apunta en las que Muse no ha hecho con su
        referencia. No aprueba nada; solo sirve para decirle a Muse por qué. Con el cerrojo."""
        found = [question for question in self._questions.values()
                 if question.decision is None and question.place is None and not question.unheard
                 and message.at_ms > question.mark_ms and answer_in(message.text, unseen=question.unseen) is not None]
        for question in found:
            question.unheard = True
        return bool(found)

    def answered_in(self) -> str:
        """El chat lateral donde el dueño contestó lo que ``ask`` acaba de devolver en este hilo; vacío si no fue en uno."""
        return getattr(self._told, "side", "")

    def tied(self) -> str:
        """Dónde se preguntó ya lo que ``ask`` acaba de dejar esperando en este hilo, que solo vale allí: ``main``,
        ``side``, o vacío si aún no se ha visto la pregunta."""
        return getattr(self._told, "tied", "")

    def listening_again(self, chat: str = "") -> None:
        """Se empieza a escuchar un chat (el principal, o ese lateral), quizá tras un corte: de lo que Muse dijera
        mientras tanto no se sabe nada, así que lo último que se le oyó ya no vale como lo último que dijo."""
        with self._lock:
            self._places.pop(chat, None)

    def take_side(self, chat: str, event: object) -> None:
        """Un evento de un chat lateral que el servicio escucha mientras algo espera. Nunca lanza."""
        try:
            if not self._still_allowed():
                return
            row = _side_chat_row(event, chat)
            if row is None:
                return
            name = event.get("event")
            if name in _MUSE_SAYS:
                self._heard(chat, name, row)
            elif name == "message.user":
                message = read(event, self._node_id, chat=chat)
                if message is not None and message.source == "owner":
                    self._answered(chat, message)
        except Exception:
            log.exception("chat approval: could not read a side chat event")

    def _heard(self, chat: str, name: str, row: dict) -> None:
        """Muse dice algo en un chat: si trae la referencia de lo que espera, esa es su pregunta."""
        message_id = _bare_message_id(row.get("message_id") or row.get("id"))
        if message_id is None or len(message_id) > 512 or row.get("role") not in (None, "assistant"):
            return
        metadata = row.get("metadata")
        started = _time(metadata.get("started_at_ms")) if isinstance(metadata, dict) else None
        started = _time(row.get("occurred_at_ms")) if started is None else started
        piece = row.get("text") if name == "delta.text_append" else None
        with self._lock:
            self._forget_old()
            waiting = [question for question in self._questions.values() if question.decision is None]
            if not waiting:
                self._places.clear()            # nada espera: de ningún chat se guarda nada
                return
            place = self._places.setdefault(chat, _Place())
            self._places.move_to_end(chat)
            for kept in [kept for kept in self._places if kept != MAIN][:-SIDE_CHATS]:
                del self._places[kept]
            said = place.of(message_id)
            if started is not None:
                said.started = started if said.started is None else min(said.started, started)
            if isinstance(piece, str) and piece:
                said.text = (said.text + piece)[-SIDE_TEXT_CHARS:]
                said.read(said.text, waiting)
            elif name in ("delta.message_done", "message.assistant"):
                said.read((_row_text(row, message_id) or "")[-SIDE_TEXT_CHARS:], waiting)      # quizá no llegó a trozos
            said.spoke = said.spoke or bool(row.get("widgets"))
            found = self._bind(chat, said, waiting)
            if name in ("delta.message_done", "message.assistant"):
                said.text = ""
        self._tell_bound(found)

    def _bind(self, chat: str, said: _Said, waiting: list[_Question]) -> list[_Question]:
        """El primer chat donde aparece la referencia es el de la pregunta. Con el cerrojo."""
        found = [question for question in waiting if question.place is None and question.reference in said.references]
        for question in found:
            question.place = chat
        return found

    def _tell_bound(self, found: list[_Question]) -> None:
        for question in found:
            log.info("chat approval: Muse asked for %s in %s (%.0f s after it was held)", question.command,
                     "a side chat" if question.place else "the main chat", self._now() - question.made_at)

    def _answered(self, chat: str, message: ChatMessage) -> None:
        """El dueño ha escrito en un chat, oído en directo."""
        with self._lock:
            self._forget_old()
            missed = self._miss(message)
            place = self._places.get(chat) or _Place()
            last = place.last(message.at_ms)
            asked = []
            for key, question in self._questions.items():
                if question.decision is not None or question.place != chat:
                    continue
                since = [said.started for said in place.said.values() if question.reference in said.references]
                if message.at_ms > (min(since) if since and None not in since else question.mark_ms):
                    asked.append((key, question))       # lo de antes de que Muse preguntara no es una respuesta
            told = ""                           # tras un corte, en el principal lo dice el historial
            if asked and not (last is None and chat == MAIN and not message.is_for_another(last)):
                told = self._judge(asked, last, message)
        if missed:
            log.info("chat approval: %s", _NO_REFERENCE)
        if told:
            log.info("chat approval: %s", told)

    def ask(self, request: Request) -> Decision:
        self._told.reference = self._told.side = ""
        self._told.tied, self._told.unheard = "", False
        key = key_of(request)
        if request.local or not self._still_allowed() or (request.command in ADMIN and not self._admin()):
            with self._lock:
                self._questions.pop(key, None)          # un «sí» del chat no sobrevive a la ventana
            return self._link.ask(request)
        with self._lock:
            self._forget_old()
            # La que espera: esta misma si Muse la repite, u otra que tapa el paso a esta (sin chat lateral conocido).
            waiting = self._questions.get(key) or next(
                (question for question in self._questions.values() if question.decision is None and not question.place), None)
        if waiting is not None:
            self._catch_up(waiting)
        with self._lock:
            question = self._questions.get(key)
            if question is not None:
                if question.decision is None:
                    self._told.reference = question.reference
                    self._told.unheard = question.unheard and question.place is None
                    self._told.tied = "" if question.place is None else "side" if question.place else "main"
                    return Decision.ASKED_CHAT          # sigue esperando al dueño
                del self._questions[key]                # la respuesta vale una vez
                self._told.side = question.place or ""
                return question.decision
        if self.recent is None or self._in_front():
            return self._link.ask(request)              # sin conexión no se puede leer el chat
        if waiting is None:
            self._look_at_recent()                      # para que nada anterior a esto pase por la pregunta
        return self._hold(key, request)

    def _hold(self, key: str, request: Request) -> Decision:
        with self._lock:
            for other, question in list(self._questions.items()):
                if question.decision is not None or question.place:
                    continue                            # contestada, o atada a un chat lateral: solo se contesta allí
                if question.place is not None:
                    # Muse ya preguntó aquello al dueño: su respuesta es para aquello y para nada más.
                    log.info("chat approval: %s not held; %s is already waiting for the owner's answer",
                             request.command, question.command)
                    return Decision.BUSY_CHAT
                if self._now() - question.made_at < REPLACE_AFTER_S:
                    log.info("chat approval: %s not held; %s was held %.0f s ago and may already be asked",
                             request.command, question.command, self._now() - question.made_at)
                    return Decision.BUSY_CHAT
                del self._questions[other]              # no lo preguntó: lo último que pide es esto
            while len(self._questions) >= MAX_QUESTIONS:
                del self._questions[next(iter(self._questions))]
            mark_ms = self._last_ms if self._last_ms is not None else self._wall_ms() - UNSEEN_MS
            self._questions[key] = _Question(request.command, self._now(), mark_ms, request.unseen)
            self._told.reference = self._questions[key].reference
        log.info("chat approval: %s held; Muse has been told to ask the owner in the chat", request.command)
        return Decision.ASKED_CHAT

    def _catch_up(self, question: _Question) -> None:
        """Muse repite el comando: puede que el dueño ya respondiera y aquí aún no se sepa."""
        deadline = time.monotonic() + self._retry_wait_s
        while question.place is not None and question.decision is None and time.monotonic() < deadline:
            time.sleep(0.1)
        if question.decision is None:
            self._look_at_recent()

    def _look_at_recent(self) -> None:
        """Pone al día lo que se sabe del chat principal con sus últimos mensajes, que traen su hora."""
        recent = self.recent
        if recent is None:
            return
        try:
            events = recent()
        except Exception as exc:
            log.info("chat approval: could not look at the recent chat: %s", type(exc).__name__)
            return
        if not self._still_allowed():
            return

        def when(event: object) -> int:
            row = event.get("payload") if isinstance(event, dict) else None
            return (_time(row.get("occurred_at_ms")) or 0) if isinstance(row, dict) else 0

        try:
            self._read_history(sorted(events if isinstance(events, list) else [], key=when))
        except Exception:
            log.exception("chat approval: could not read the recent chat")

    def _read_history(self, events: list) -> None:
        """La misma regla que en directo, sobre los mensajes del chat principal en el orden de su hora.

        Sirve cuando algo no se oyó (un corte) o llegó sin poder ordenarlo. Empieza de cero cada vez: solo cuenta lo
        que el dueño escribió después de la pregunta, y lo último que Muse dijo antes de eso."""
        place = _Place()
        for event in events:
            row, told, found, missed = _main_chat_row(event, "message.assistant", "assistant"), "", [], False
            message = read(event, self._node_id)
            with self._lock:
                self._forget_old()
                self._note_time(event.get("payload") if isinstance(event, dict) else None, message)
                waiting = [question for question in self._questions.values()
                           if question.decision is None and not question.place]
                live = self._places.get(MAIN) or _Place()
                if row is not None and row.get("visibility") in (None, "public"):
                    message_id, at_ms = _bare_message_id(row.get("message_id") or row.get("id")), _time(row.get("occurred_at_ms"))
                    if message_id is None or at_ms is None:
                        continue
                    said = place.of(message_id, limit=len(events))
                    said.started = at_ms if said.started is None else min(said.started, at_ms)
                    said.read((_row_text(row, message_id) or "")[-SIDE_TEXT_CHARS:], waiting)
                    said.spoke = said.spoke or bool(row.get("widgets"))
                    if message_id in live.said:         # lo que se oyó de ese mismo mensaje
                        heard = live.said[message_id]
                        said.started = said.started if heard.started is None else min(said.started, heard.started)
                        said.references |= heard.references
                        said.others, said.spoke = said.others or heard.others, said.spoke or heard.spoke
                    found = self._bind(MAIN, said, waiting)
                elif message is not None and message.source == "owner":
                    last, heard = place.last(message.at_ms), live.last(message.at_ms)
                    if heard is not None and heard.message_id not in place.said and heard.started is not None and (
                            last is None or heard.started >= last.started):
                        last = heard                    # se oyó, pero el historial aún no lo trae
                    seen = set().union(*(said.references for said in place.said.values()))
                    asked = [(key, question) for key, question in self._questions.items()
                             if question.decision is None and question.place == MAIN and question.reference in seen
                             and message.at_ms > question.mark_ms]
                    if asked:
                        told = self._judge(asked, last, message)
                    missed = self._miss(message)
            self._tell_bound(found)
            if missed:
                log.info("chat approval: %s (from the recent chat)", _NO_REFERENCE)
            if told:
                log.info("chat approval: %s (from the recent chat)", told)

    def _forget_old(self) -> None:
        now = self._now()
        for key, question in list(self._questions.items()):
            limit = (question.decided_at + GRANT_S) if question.decision is not None else (question.made_at + QUESTION_S)
            if now > limit:
                del self._questions[key]
