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
- es su primer mensaje después de que Muse hablara tras la negativa, según la
  hora del servidor. Si el dueño escribe otra cosa, lo pendiente se olvida y
  Muse tendrá que volver a pedirlo: un «sí» posterior responde a otra cosa;
- el mensaje entero es «sí» o «no» (o yes, permitir, allow, denegar, deny). Si es escribir un archivo
  que no cabe entero en el chat (``write_view``), el «sí» tiene que ser «sí, sin verlo entero».

Los chats laterales. Todo lo anterior es para el chat principal. En un chat lateral no vale «el siguiente
mensaje después de que Muse hablara»: son conversaciones en paralelo, y un «sí» dicho en una no puede aprobar lo
que se pidió en otra. Allí la pregunta se reconoce por una referencia (``ZL-47K9M``) que el PC le da a Muse en la
negativa, nueva cada vez: el servicio escucha los chats laterales con movimiento reciente mientras algo espera
(``take_side``), y solo en el que Muse escribe esa referencia cuenta la respuesta, que es el siguiente mensaje del
dueño en ese mismo chat, con las mismas reglas (escrito en la app de Muse, entero «sí» o «no»). Sin la referencia,
un chat lateral no cuenta para nada. La forma de esos eventos se vio con un Muse de verdad el 2026-12-21.
Y al revés: en cuanto la referencia aparece en un chat lateral, lo que se diga en el principal ya no la decide ni la
borra, llegue en directo o del historial. Si el principal la había contestado antes y ese «sí» sigue sin usar, se
deshace: respondía a otra cosa.

En el chat rápido de la app el dueño escribe desde este PC, y eso nunca cuenta como
respuesta. Mientras lo usa (``owner_at_app``) está delante de la app: los permisos salen en
la ventana de siempre, con el comando exacto, hasta que escriba desde otro sitio.

Una respuesta, una petición. Mientras no se sabe en qué chat preguntó Muse por algo (o fue en el principal),
cualquier otra cosa que pida se rechaza sin guardarla (``BUSY_CHAT``) y tendrá que pedirla después, con su propia
pregunta. En cuanto la referencia la ata a un chat lateral ya no tapa a las demás: solo se contesta allí. Si llegó a
esperar junto a otra (``crowded``), un «sí» en ese chat lateral solo cuenta si lo último que Muse dijo allí es esa
pregunta, con su referencia; si no, pudo responder a la otra, y lo que esperaba en ese chat se olvida.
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
import secrets
import threading
import time
import unicodedata
from dataclasses import dataclass
from typing import Callable

from musewin.approvals import Decision, Request

log = logging.getLogger(__name__)

QUESTION_S = 15 * 60    # lo que una petición espera la respuesta del dueño
GRANT_S = 10 * 60       # lo que vale un «sí» sin que Muse repita el comando
AT_APP_S = 10 * 60      # tras escribir en el chat rápido de la app, los permisos salen en su ventana este rato
RETRY_WAIT_S = 3.0      # Muse repite el comando nada más leer el «sí»: un momento para que llegue aquí también
UNSEEN_MS = 120_000     # sin haber visto nada del chat, lo anterior a esto no puede ser la pregunta de Muse
MAX_QUESTIONS = 8
# Lo que una petición que Muse aún no ha preguntado tapa el paso a otra. Los mensajes de Muse llegan en directo sin
# hora: si preguntó por la primera, puede que aún no conste, y su pregunta (y el «sí» del dueño) contaría para la
# segunda. Pasado esto, el historial del chat ya la tiene.
REPLACE_AFTER_S = 60.0
MAX_ANSWER_CHARS = 40
TYPED_NEAR_MS = 5_000   # un «sí» que llega mientras el PC teclea (o justo entonces) pudo teclearlo Muse: no cuenta
SIDE_TEXT_CHARS = 20_000    # de un mensaje de Muse en un chat lateral, el final que se guarda para buscar la referencia
SIDE_MESSAGES = 8           # mensajes de Muse a medio llegar que se siguen en cada chat lateral
SIDE_CHATS = 4              # chats laterales de los que se guarda algo a la vez
_REFERENCE_DIGITS, _REFERENCE_LETTERS = "34679", "ACDEFHJKLMNPRTUVWXY"      # sin los que se confunden al leer
# Como administrador se responde en el PC: el aviso de Windows solo se acepta allí.
ADMIN = frozenset({"system.admin"})        # solo por el chat si el dueño lo encendió aparte

_YES = frozenset({"si", "yes", "permitir", "allow"})
_NO = frozenset({"no", "denegar", "deny"})
# Un archivo que el chat no enseña entero (``write_view``): el sí tiene que decir que no se vio entero.
_UNSEEN_YES = frozenset({"si sin verlo entero", "yes without seeing it all"})
_AROUND = " \t\r\n.!¡,;:\"'«»"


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
    """Lo que Muse pone en su pregunta para que el PC la reconozca en un chat lateral: «ZL-47K9M». No es un secreto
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
    reply_to: str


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
    found = ChatMessage("pc", text, at_ms, message_id if isinstance(message_id, str) else "",
                        reply_to if isinstance(reply_to, str) else "")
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
    return ChatMessage("owner", found.text, at_ms, found.message_id, found.reply_to)


def muse_spoke_at(event: object) -> int | None:
    """La hora del servidor de un mensaje de Muse en el chat principal; None para todo lo demás."""
    row = _main_chat_row(event, "message.assistant", "assistant")
    at_ms = row.get("occurred_at_ms") if row is not None else None
    return at_ms if isinstance(at_ms, int) and not isinstance(at_ms, bool) else None


def key_of(request: Request) -> str:
    """Lo que identifica una petición: el «sí» vale para esta, exacta, y no para otra parecida."""
    exact = "\0".join((request.command, request.detail, request.text, request.where, request.action, request.exact))
    return hashlib.sha256(exact.encode("utf-8", "replace")).hexdigest()


class _Question:
    def __init__(self, command: str, now: float, mark_ms: int, unseen: bool = False) -> None:
        self.command, self.made_at = command, now
        self.unseen = unseen                    # el chat no lo enseñaba entero: «sí, sin verlo entero»
        self.mark_ms = mark_ms                  # hasta aquí, lo que hay en el chat es anterior a la negativa
        self.asked_ms: int | None = None        # cuándo habló Muse después, según el servidor
        self.decision: Decision | None = None
        self.decided_at = 0.0
        self.reference = new_reference()        # lo que Muse escribe en su pregunta si está en un chat lateral
        self.side = ""                          # el chat lateral donde la escribió; vacío: en ninguno
        self.side_ms: int | None = None         # cuándo empezó ese mensaje de Muse, si se supo
        self.in_main = False                    # la contestó un mensaje del chat principal
        self.side_message = ""                  # el mensaje de Muse que trae la referencia, el último
        self.crowded = False                    # ha esperado a la vez que otra: «sí» a cuál hay que saberlo seguro


class _Side:
    """Lo que se sigue de un chat lateral mientras algo espera: el final de los mensajes de Muse a medio llegar."""

    def __init__(self) -> None:
        self.texts: collections.OrderedDict[str, str] = collections.OrderedDict()
        self.started: collections.OrderedDict[str, int] = collections.OrderedDict()
        self.last = ""                          # el último mensaje de Muse con texto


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
        self._sides: collections.OrderedDict[str, _Side] = collections.OrderedDict()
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
        """Cada evento del chat pasa por aquí. Nunca lanza."""
        try:
            if not self._still_allowed():
                return
            row = event.get("payload") if isinstance(event, dict) else None
            at_ms = row.get("occurred_at_ms") if isinstance(row, dict) else None
            spoke, message = muse_spoke_at(event), read(event, self._node_id)
            answered: list[_Question] = []
            decision = None
            typed = False
            with self._lock:
                if message is not None and message.source == "owner" and (
                        self._last_ms is None or message.at_ms > self._last_ms):
                    self._at_app = None         # escribe desde otro sitio: ya no está ante la app
                if isinstance(at_ms, int) and not isinstance(at_ms, bool):
                    self._last_ms = at_ms if self._last_ms is None else max(self._last_ms, at_ms)
                self._forget_old()
                # Lo que Muse preguntó en un chat lateral se contesta allí: el principal ni lo decide ni lo borra.
                waiting = [(key, question) for key, question in self._questions.items()
                           if question.decision is None and not question.side]
                if spoke is not None:
                    for _, question in waiting:
                        if spoke > question.mark_ms and (question.asked_ms is None or spoke < question.asked_ms):
                            if question.asked_ms is None:
                                log.info("chat approval: Muse has written in the chat since %s was held (%.0f s)",
                                         question.command, self._now() - question.made_at)
                            question.asked_ms = spoke
                    return
                if message is None or message.source != "owner":
                    return
                asked = [(key, question) for key, question in waiting
                         if question.asked_ms is not None and message.at_ms > question.asked_ms]
                if not asked:
                    return
                decision, typed, answered = self._settle(asked, message)
                for question in answered:
                    question.in_main = True
            self._tell(decision, typed, len(asked), answered, "the chat")
        except Exception:
            log.exception("chat approval: could not read a chat event")

    def _settle(self, asked: list, message: ChatMessage) -> tuple[Decision | None, bool, list]:
        """El dueño ha respondido a lo que esperaba (``asked``): se apunta su «sí» o «no», o se olvida. Con el cerrojo."""
        answered: list[_Question] = []
        typed = False
        decision = answer_in(message.text, unseen=any(question.unseen for _, question in asked))
        if len(asked) > 1:              # no debería haber más de una: ante la duda, ninguna
            decision = None
        if decision is Decision.ALLOW_CHAT and self._typed_near(message.at_ms):
            # Con el ratón y el teclado, Muse puede escribir en un chat abierto en el navegador:
            # un «sí» que coincide con eso no se puede dar por del dueño.
            decision, typed = None, True
        for key, question in asked:
            if decision is None:        # el dueño habla de otra cosa: un «sí» posterior no es para esto
                del self._questions[key]
            else:
                question.decision, question.decided_at = decision, self._now()
                answered.append(question)
        return decision, typed, answered

    @staticmethod
    def _tell(decision: Decision | None, typed: bool, asked: int, answered: list, where: str) -> None:
        if typed:
            log.warning("chat approval: a yes arrived while this PC was typing; not counted, "
                        "%d held request(s) dropped", asked)
        elif decision is None:
            log.info("chat approval: the owner wrote something else; %d held request(s) dropped", asked)
        else:
            log.info("chat approval: the owner answered in %s: %s for %s",
                     where, decision.value, ", ".join(question.command for question in answered))

    def reference(self) -> str:
        """La referencia de lo que ``ask`` acaba de dejar esperando en este hilo; vacía si no dejó nada."""
        return getattr(self._told, "reference", "")

    def answered_in(self) -> str:
        """El chat lateral donde el dueño contestó lo que ``ask`` acaba de devolver en este hilo; vacío si no fue en uno."""
        return getattr(self._told, "side", "")

    def tied(self) -> bool:
        """Si lo que ``ask`` acaba de dejar esperando en este hilo ya se preguntó en un chat lateral: solo vale allí."""
        return bool(getattr(self._told, "tied", False))

    def _crowd(self) -> None:
        """Con más de una esperando, cada «sí» tiene que decir a cuál responde. Con el cerrojo."""
        waiting = [question for question in self._questions.values() if question.decision is None]
        if len(waiting) > 1:
            for question in waiting:
                question.crowded = True

    def take_side(self, chat: str, event: object) -> None:
        """Un evento de un chat lateral que el servicio escucha mientras algo espera. Nunca lanza.

        Dos cosas cuentan: que Muse escriba allí la referencia de lo que espera (entonces ese es el chat de la
        pregunta) y, después, el siguiente mensaje del dueño en ese mismo chat."""
        try:
            if not self._still_allowed():
                return
            row = _side_chat_row(event, chat)
            if row is None:
                return
            name = event.get("event")
            if name in ("delta.message_start", "delta.text_append", "delta.message_done"):
                self._side_said(chat, name, row)
            elif name == "message.user":
                self._side_answer(chat, event)
        except Exception:
            log.exception("chat approval: could not read a side chat event")

    def _side_said(self, chat: str, name: str, row: dict) -> None:
        message_id = row.get("message_id")
        if not isinstance(message_id, str) or not message_id or len(message_id) > 512:
            return
        piece = row.get("text") if name == "delta.text_append" else None
        metadata = row.get("metadata") if name == "delta.message_start" else None
        started = metadata.get("started_at_ms") if isinstance(metadata, dict) else None
        found: list[_Question] = []
        with self._lock:
            self._forget_old()
            # También lo que el chat principal contestó y Muse no ha usado aún: si la pregunta era de aquí, no valía.
            waiting = [question for question in self._questions.values() if question.decision is None or question.in_main]
            if not waiting:
                self._sides.clear()             # nada espera: de los chats laterales no se guarda nada
                return
            side = self._sides.setdefault(chat, _Side())
            self._sides.move_to_end(chat)
            while len(self._sides) > SIDE_CHATS:
                self._sides.popitem(last=False)
            if isinstance(started, int) and not isinstance(started, bool):
                side.started[message_id] = started
            if isinstance(piece, str) and piece:
                side.texts[message_id] = (side.texts.get(message_id, "") + piece)[-SIDE_TEXT_CHARS:]
                side.texts.move_to_end(message_id)
                side.last = message_id
            for kept in (side.texts, side.started):
                while len(kept) > SIDE_MESSAGES:
                    kept.popitem(last=False)
            text = side.texts.get(message_id, "")
            for question in waiting:
                if question.side not in ("", chat) or not mentions(text, question.reference):
                    continue
                question.side_message = message_id
                if not question.side:
                    question.side, question.side_ms = chat, side.started.get(message_id)
                    if question.in_main:
                        question.decision, question.in_main = None, False
                        log.info("chat approval: the answer for %s came from the main chat; not counted", question.command)
                    found.append(question)
            self._crowd()
            if name == "delta.message_done":
                side.texts.pop(message_id, None)
        for question in found:
            log.info("chat approval: Muse asked for %s in a side chat (%.0f s after it was held)",
                     question.command, self._now() - question.made_at)

    def _side_answer(self, chat: str, event: object) -> None:
        message = read(event, self._node_id, chat=chat)
        if message is None or message.source != "owner":
            return
        with self._lock:
            self._forget_old()
            asked = [(key, question) for key, question in self._questions.items()
                     if question.decision is None and question.side == chat
                     and (question.side_ms is None or message.at_ms > question.side_ms)]
            if not asked:
                return
            count = len(asked)
            if any(question.crowded for _, question in asked):
                side = self._sides.get(chat)
                last = side.last if side is not None else ""
                named = [(key, question) for key, question in asked if last and question.side_message == last]
                for key, question in asked:
                    if (key, question) not in named:    # Muse habló de otra cosa después: el «sí» no es para esta
                        del self._questions[key]
                asked = named
            decision, typed, answered = self._settle(asked, message) if asked else (None, False, [])
        self._tell(decision, typed, count, answered, "a side chat")

    def ask(self, request: Request) -> Decision:
        self._told.reference = self._told.side = ""
        self._told.tied = False
        key = key_of(request)
        if request.local or not self._still_allowed() or (request.command in ADMIN and not self._admin()):
            with self._lock:
                self._questions.pop(key, None)          # un «sí» del chat no sobrevive a la ventana
            return self._link.ask(request)
        with self._lock:
            self._forget_old()
            # La que espera: esta misma si Muse la repite, u otra que tapa el paso a esta (sin chat lateral conocido).
            waiting = self._questions.get(key) or next(
                (question for question in self._questions.values() if question.decision is None and not question.side), None)
        if waiting is not None:
            self._catch_up(waiting)
        with self._lock:
            question = self._questions.get(key)
            if question is not None:
                if question.decision is None:
                    self._told.reference, self._told.tied = question.reference, bool(question.side)
                    return Decision.ASKED_CHAT          # sigue esperando al dueño
                del self._questions[key]                # la respuesta vale una vez
                self._told.side = question.side
                return question.decision
        if self.recent is None or self._in_front():
            return self._link.ask(request)              # sin conexión no se puede leer el chat
        if waiting is None:
            self._look_at_recent()                      # para que nada anterior a esto pase por la pregunta
        return self._hold(key, request)

    def _hold(self, key: str, request: Request) -> Decision:
        with self._lock:
            for other, question in list(self._questions.items()):
                if question.decision is not None or question.side:
                    continue                            # contestada, o atada a un chat lateral: solo se contesta allí
                if question.asked_ms is not None:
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
            self._crowd()
        log.info("chat approval: %s held; Muse has been told to ask the owner in the chat", request.command)
        return Decision.ASKED_CHAT

    def _catch_up(self, question: _Question) -> None:
        """Muse repite el comando: puede que el dueño ya respondiera y aquí aún no se sepa."""
        # Los mensajes de Muse llegan en directo sin hora (visto el 2026-12-10): mientras no conste
        # que Muse preguntó, esperar no sirve de nada y solo el historial lo dice.
        deadline = time.monotonic() + self._retry_wait_s
        while ((question.asked_ms is not None or question.side) and question.decision is None
               and time.monotonic() < deadline):
            time.sleep(0.1)
        if question.decision is None:
            self._look_at_recent()

    def _look_at_recent(self) -> None:
        """Pone al día lo que se sabe del chat con sus últimos mensajes, que sí traen hora."""
        recent = self.recent
        if recent is None:
            return
        try:
            events = recent()
        except Exception as exc:
            log.info("chat approval: could not look at the recent chat: %s", type(exc).__name__)
            return

        def when(event: object) -> int:
            row = event.get("payload") if isinstance(event, dict) else None
            at_ms = row.get("occurred_at_ms") if isinstance(row, dict) else None
            return at_ms if isinstance(at_ms, int) else 0

        for event in sorted(events if isinstance(events, list) else [], key=when):
            self.take(event)

    def _forget_old(self) -> None:
        now = self._now()
        for key, question in list(self._questions.items()):
            limit = (question.decided_at + GRANT_S) if question.decision is not None else (question.made_at + QUESTION_S)
            if now > limit:
                del self._questions[key]
