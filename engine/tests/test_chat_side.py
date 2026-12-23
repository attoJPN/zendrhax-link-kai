"""Aprobar desde un chat lateral.

Un chat lateral es otra conversación, en paralelo. La regla: la respuesta del dueño solo cuenta en el chat lateral
donde Muse escribió la referencia de lo que espera, y un «sí» dicho en cualquier otro sitio no aprueba nada. La forma
de los eventos es la que se vio con un Muse de verdad el 2026-12-21 (``is_thread`` cierto, ``session_id`` del chat,
``transcript_surface`` «main_chat», los mensajes de Muse a trozos y sin hora, el del dueño con su hora).
"""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))     # también lanzadas desde la raíz del repo
os.environ.setdefault("MUSEGADGET_STATE_DIR", str(Path(tempfile.mkdtemp(prefix="zl-side-")) / "state"))

import musewin  # noqa: E402,F401
from musewin import chat_approval, chat_shapes, quick_chat, service_win  # noqa: E402
from musewin.approvals import Approver, Decision, Request  # noqa: E402
from musewin.chat_approval import ChatApprovals  # noqa: E402
from musewin.executor_win import WindowsExecutor  # noqa: E402
from musewin.permissions import Permissions  # noqa: E402
from musegadget.identity import Identity  # noqa: E402

NODE = "este-pc"
SIDE, OTHER = "chat-lateral-a", "chat-lateral-b"
SECRET = "no lo cuentes: 1234"


def tap(message: str, option: int = 0) -> dict:
    """Lo que añade Muse al mensaje del dueño cuando pulsa un botón, con la forma vista en un Muse de verdad."""
    return {"interaction_id": "i", "kind": "options_widget", "message_id": message, "option_index": option, "widget_id": "w"}


def owner(text: str, at_ms: int, chat: str = SIDE, device: str = "telefono", app: str | None = "hatch-web",
          origin: object = None, **extra) -> dict:
    context = {"chat_id": "c", "device_id": device, "event_kind": "message"}
    metadata = {"client_device_id": device}
    if app:
        metadata["client_app_id"] = app
    if origin is not None:
        metadata["message_origin"] = origin
    row = {"role": "user", "event_name": "message.user", "is_thread": bool(chat), "transcript_surface": "main_chat",
           "display_text": text, "occurred_at_ms": at_ms, "message_id": f"u{at_ms}", "chat_context": context,
           "payload": {"content": text, "role": "user", "metadata": metadata, "chat_context": context}}
    if chat:
        row["session_id"] = chat
    row.update(extra)
    return {"type": "event", "event": "message.user", "payload": row}


def said(text: str, chat: str = SIDE, message: str = "m1", started: int | None = 2000, pieces: int = 3) -> list[dict]:
    """Un mensaje de Muse como llega en directo: empieza, llega a trozos y acaba."""
    base = {"is_thread": bool(chat), "transcript_surface": "main_chat", "message_id": message}
    if chat:
        base["session_id"] = chat
    step = max(1, len(text) // pieces)
    parts = [text[index:index + step] for index in range(0, len(text), step)]
    metadata = {"model": "x"} if started is None else {"model": "x", "started_at_ms": started}
    return ([{"type": "event", "event": "delta.message_start", "payload": {**base, "metadata": metadata}}]
            + [{"type": "event", "event": "delta.text_append", "payload": {**base, "text": part}} for part in parts]
            + [{"type": "event", "event": "delta.message_done", "payload": {**base, "status": "done"}}])


class FakeAppLink:
    def __init__(self) -> None:
        self.window: list[Request] = []

    def ask(self, request: Request) -> Decision:
        self.window.append(request)
        return Decision.TIMEOUT


class ReferenceTest(unittest.TestCase):
    def test_a_reference_is_short_and_easy_to_read(self) -> None:
        seen = {chat_approval.new_reference() for _ in range(300)}
        self.assertGreater(len(seen), 250)
        for reference in seen:
            self.assertRegex(reference, r"^ZL-[34679]{2}[34679ACDEFHJKLMNPRTUVWXY]{2}[ACDEFHJKLMNPRTUVWXY]$")

    def test_it_is_found_however_muse_writes_it(self) -> None:
        for text in ("¿Me dejas? ZL-47K9M", "(zl-47k9m)", "ref: ZL 47K9M.", "**ZL‑47K9M**", "ZL47K9M", "Z L - 4 7 K 9 M"):
            self.assertTrue(chat_approval.mentions(text, "ZL-47K9M"), text)

    def test_it_is_not_found_where_it_is_not(self) -> None:
        for text in ("¿Me dejas?", "ZL-47K9", "ZL-47K9N", "", None, 7, "ZL-74K9M"):
            self.assertFalse(chat_approval.mentions(text, "ZL-47K9M"), text)
        self.assertFalse(chat_approval.mentions("cualquier cosa", ""))
        self.assertFalse(chat_approval.mentions("zl", "ZL"))


class SideChatTest(unittest.TestCase):
    def setUp(self) -> None:
        self.link, self.on, self.now = FakeAppLink(), [True], [5000.0]
        self.chat = ChatApprovals(self.link, lambda: self.on[0], NODE, now=lambda: self.now[0],
                                  wall_ms=lambda: 1_000_000, retry_wait_s=0)
        self.chat.recent = lambda: []
        self.request = Request("pc.volume", "Muse quiere cambiar el volumen:", "40")
        self.other = Request("system.run", "Muse quiere ejecutar este comando en tu PC:", "Get-Date", text="Get-Date")

    def hold(self, request: Request | None = None) -> str:
        self.assertIs(self.chat.ask(request or self.request), Decision.ASKED_CHAT)
        reference = self.chat.reference()
        self.assertTrue(reference)
        return reference

    def feed(self, events: list[dict], chat: str = SIDE) -> None:
        for event in events:
            self.chat.take_side(chat, event)

    def test_a_yes_in_the_side_chat_where_muse_asked_lets_it_through_once(self) -> None:
        reference = self.hold()
        self.feed(said(f"Quiero subir el volumen. ¿Me dejas? {reference}"))
        self.feed([owner("Sí", 3000)])
        self.assertIs(self.chat.ask(self.request), Decision.ALLOW_CHAT)
        self.assertEqual(self.chat.reference(), "")
        self.assertIs(self.chat.ask(self.request), Decision.ASKED_CHAT)      # vale una vez
        self.assertNotEqual(self.chat.reference(), reference)                 # y lo siguiente lleva otra referencia
        self.assertEqual(self.link.window, [])

    def test_a_no_in_the_side_chat_denies_it(self) -> None:
        self.feed(said("¿Me dejas? " + self.hold()))
        self.feed([owner("no", 3000)])
        self.assertIs(self.chat.ask(self.request), Decision.DENY_CHAT)

    def test_without_the_reference_a_side_chat_counts_for_nothing(self) -> None:
        self.hold()
        self.feed(said("Quiero subir el volumen. ¿Me dejas?"))
        self.feed([owner("sí", 3000)])
        self.assertIs(self.chat.ask(self.request), Decision.ASKED_CHAT)
        self.assertTrue(self.chat.waiting())

    def test_a_yes_in_another_side_chat_approves_nothing(self) -> None:
        reference = self.hold()
        self.feed(said("¿Me dejas? " + reference), chat=SIDE)
        self.feed(said("¿Sigo con lo otro?", chat=OTHER, message="m9"), chat=OTHER)
        self.feed([owner("sí", 3000, chat=OTHER)], chat=OTHER)             # responde a otra conversación
        self.assertIs(self.chat.ask(self.request), Decision.ASKED_CHAT)
        self.feed([owner("sí", 4000)])                                      # y ahora a esta
        self.assertIs(self.chat.ask(self.request), Decision.ALLOW_CHAT)

    def test_an_event_that_says_it_is_from_another_chat_is_not_read(self) -> None:
        reference = self.hold()
        self.feed(said("¿Me dejas? " + reference, chat=OTHER), chat=SIDE)   # llega por una suscripción, dice ser de otra
        self.feed([owner("sí", 3000)])
        self.assertIs(self.chat.ask(self.request), Decision.ASKED_CHAT)
        self.feed(said("¿Me dejas? " + reference))
        self.feed([owner("sí", 3500, chat=OTHER)], chat=SIDE)
        self.assertIs(self.chat.ask(self.request), Decision.ASKED_CHAT)

    def test_main_chat_events_fed_as_side_are_not_read(self) -> None:
        reference = self.hold()
        self.feed(said("¿Me dejas? " + reference, chat=""))
        self.feed([owner("sí", 3000, chat="")])
        self.feed([owner("sí", 3000, is_thread=False)])
        self.feed([owner("sí", 3000, transcript_surface="otra")])
        self.assertIs(self.chat.ask(self.request), Decision.ASKED_CHAT)

    def test_the_reference_of_an_older_request_does_not_bind_a_new_one(self) -> None:
        old = self.hold()
        self.chat.forget("prueba")
        new = self.hold()
        self.assertNotEqual(old, new)
        self.feed(said("¿Me dejas? " + old))
        self.feed([owner("sí", 3000)])
        self.assertIs(self.chat.ask(self.request), Decision.ASKED_CHAT)

    def test_only_the_owners_next_message_counts(self) -> None:
        self.feed(said("¿Me dejas? " + self.hold()))
        self.feed([owner("espera, ¿para qué?", 3000)])
        self.assertFalse(self.chat.waiting())                               # habló de otra cosa: se olvida
        self.feed([owner("sí", 3500)])
        self.assertIs(self.chat.ask(self.request), Decision.ASKED_CHAT)     # hay que volver a preguntar

    def test_a_message_from_before_the_question_is_not_the_answer(self) -> None:
        self.feed(said("¿Me dejas? " + self.hold(), started=5000))
        self.feed([owner("sí", 4000)])                                      # escrito antes de que Muse preguntara
        self.assertIs(self.chat.ask(self.request), Decision.ASKED_CHAT)
        self.feed([owner("sí", 6000)])
        self.assertIs(self.chat.ask(self.request), Decision.ALLOW_CHAT)

    def test_a_yes_before_muse_wrote_the_reference_does_not_count(self) -> None:
        reference = self.hold()
        self.feed([owner("sí", 3000)])
        self.feed(said("¿Me dejas? " + reference, started=3500))
        self.assertIs(self.chat.ask(self.request), Decision.ASKED_CHAT)

    def test_who_wrote_it_matters_as_in_the_main_chat(self) -> None:
        self.feed(said("¿Me dejas? " + self.hold()))
        for event in (owner("sí", 3000, device=NODE), owner("sí", 3100, app=None), owner("sí", 3200, app="musegadget"),
                      owner("sí", 3300, role="assistant")):
            self.feed([event])
        self.assertIs(self.chat.ask(self.request), Decision.ASKED_CHAT)
        self.assertTrue(self.chat.waiting())
        self.feed([owner("sí", 3400)])
        self.assertIs(self.chat.ask(self.request), Decision.ALLOW_CHAT)

    def test_a_yes_while_this_pc_was_typing_does_not_count(self) -> None:
        self.feed(said("¿Me dejas? " + self.hold()))
        self.chat.pc_typed(2900, 3100)
        with self.assertLogs("musewin.chat_approval", "WARNING"):
            self.feed([owner("sí", 3000)])
        self.assertFalse(self.chat.waiting())
        self.assertIs(self.chat.ask(self.request), Decision.ASKED_CHAT)

    def test_what_was_not_seen_whole_needs_the_long_yes(self) -> None:
        unseen = Request("file.write", "Muse quiere escribir:", "x", unseen=True)
        self.feed(said("¿Me dejas? " + self.hold(unseen)))
        self.feed([owner("sí", 3000)])
        self.assertIs(self.chat.ask(unseen), Decision.ASKED_CHAT)
        self.feed(said("¿Me dejas? " + self.chat.reference(), message="m2", started=3500))
        self.feed([owner("sí, sin verlo entero", 4000)])
        self.assertIs(self.chat.ask(unseen), Decision.ALLOW_CHAT)

    def test_the_yes_is_for_what_was_asked_and_nothing_else(self) -> None:
        self.feed(said("¿Me dejas? " + self.hold()))
        self.assertIs(self.chat.ask(self.other), Decision.ASKED_CHAT)       # cabe: aquello ya tiene su chat
        self.feed([owner("sí", 3000)])
        self.assertIs(self.chat.ask(self.other), Decision.ASKED_CHAT)       # el sí no era para esto
        self.assertIs(self.chat.ask(self.request), Decision.ALLOW_CHAT)

    def test_a_question_in_a_side_chat_does_not_block_the_main_one(self) -> None:
        # Visto con un Muse de verdad el 2026-12-22: la pregunta de un chat lateral tapaba el volumen en el principal.
        for main_first in (True, False):
            with self.subTest(main_first=main_first):
                self.setUp()
                self.feed(said("¿Me dejas? " + self.hold(self.other)))
                self.assertFalse(self.chat.tied())
                self.hold(self.request)
                self.chat.take(self.main_said(1_000_500, "¿Me dejas mirar el volumen? " + self.chat.reference()))
                answers = [lambda: self.chat.take(owner("sí", 1_000_900, chat="")),
                           lambda: self.feed([owner("no", 1_000_950)])]
                for answer in answers if main_first else reversed(answers):
                    answer()
                self.assertIs(self.chat.ask(self.request), Decision.ALLOW_CHAT)
                self.assertEqual(self.chat.answered_in(), "")
                self.assertIs(self.chat.ask(self.other), Decision.DENY_CHAT)
                self.assertEqual(self.chat.answered_in(), SIDE)

    def test_two_side_chats_each_answer_their_own(self) -> None:
        self.feed(said("¿Me dejas? " + self.hold(self.other)))
        self.feed(said("¿Y el volumen? " + self.hold(self.request), chat=OTHER, message="m2"), chat=OTHER)
        self.feed([owner("sí", 3000, chat=OTHER)], chat=OTHER)
        self.assertIs(self.chat.ask(self.other), Decision.ASKED_CHAT)
        self.assertEqual(self.chat.tied(), "side")                          # se le dice a Muse que solo vale allí
        self.assertIs(self.chat.ask(self.request), Decision.ALLOW_CHAT)
        self.feed([owner("sí", 3100)])
        self.assertIs(self.chat.ask(self.other), Decision.ALLOW_CHAT)

    def test_without_a_side_chat_of_its_own_a_second_one_still_waits_its_turn(self) -> None:
        self.feed(said("¿Me dejas? " + self.hold(self.other)))
        self.hold(self.request)                                             # esta aún no se sabe dónde se pregunta
        third = Request("file.text", "Muse quiere leer:", "x")
        self.assertIs(self.chat.ask(third), Decision.BUSY_CHAT)

    def test_two_questions_in_one_side_chat_the_yes_is_for_the_last_one(self) -> None:
        self.feed(said("¿Me dejas? " + self.hold(self.other)))
        self.feed(said("Mejor el volumen: " + self.hold(self.request), message="m2", started=2500))
        self.feed([owner("sí", 3000)])
        self.assertIs(self.chat.ask(self.request), Decision.ALLOW_CHAT)
        self.assertIs(self.chat.ask(self.other), Decision.ASKED_CHAT)       # la primera se olvidó: otra pregunta
        self.assertFalse(self.chat.tied())

    def test_two_questions_in_one_message_are_answered_by_no_yes(self) -> None:
        first, second = self.hold(self.other), ""
        self.feed(said("¿Me dejas? " + first))
        second = self.hold(self.request)
        self.feed(said(f"¿Las dos? {first} {second}", message="m2", started=2500))
        self.feed([owner("sí", 3000)])
        self.assertFalse(self.chat.waiting())
        self.assertIs(self.chat.ask(self.request), Decision.ASKED_CHAT)

    def test_a_second_question_without_its_reference_does_not_approve_the_first(self) -> None:
        for gone in (False, True):              # también si la segunda ya no espera cuando llega el «sí»
            with self.subTest(gone=gone):
                self.setUp()
                self.feed(said("¿Me dejas? " + self.hold(self.other)))
                second = self.hold(self.request)
                self.feed(said("¿Y el volumen?", message="m2", started=2500))
                if gone:
                    self.chat.take(self.main_said(1_000_500, "¿Me dejas? " + second))
                    self.chat.take(owner("otra cosa", 1_000_600, chat=""))
                self.feed([owner("sí", 1_000_900)])
                # Olvidada: hay que preguntarla de nuevo, y mientras la segunda siga esperando, ni eso.
                self.assertIs(self.chat.ask(self.other), Decision.ASKED_CHAT if gone else Decision.BUSY_CHAT)
                self.assertFalse(self.chat.tied())

    def test_the_first_chat_where_the_reference_shows_is_the_one(self) -> None:
        reference = self.hold()
        self.feed(said("¿Me dejas? " + reference), chat=SIDE)
        self.feed(said("Repito: " + reference, chat=OTHER, message="m7"), chat=OTHER)
        self.feed([owner("sí", 3000, chat=OTHER)], chat=OTHER)
        self.assertIs(self.chat.ask(self.request), Decision.ASKED_CHAT)

    def test_the_main_chat_works_with_the_same_reference(self) -> None:
        self.chat.take(self.main_said(1_000_500, "¿Me das permiso? " + self.hold()))
        self.chat.take(owner("sí", 1_000_900, chat=""))
        self.assertIs(self.chat.ask(self.request), Decision.ALLOW_CHAT)

    @staticmethod
    def main_said(at_ms: int, text: str = "¿Quieres que el resumen sea más largo?") -> dict:
        return {"event": "message.assistant", "payload": {
            "role": "assistant", "event_name": "message.assistant", "is_thread": False,
            "transcript_surface": "main_chat", "display_text": text, "occurred_at_ms": at_ms, "message_id": f"a{at_ms}"}}

    def test_once_tied_to_a_side_chat_only_that_chat_decides_it(self) -> None:
        # Las cinco filas de la revisión del 2026-12-21, en directo y del historial recuperado.
        at = 1_000_000
        rows = (("sí", SIDE, False, Decision.ALLOW_CHAT), ("sí", OTHER, False, Decision.ASKED_CHAT),
                ("sí", "", False, Decision.ASKED_CHAT), ("sí", "", True, Decision.ASKED_CHAT),
                ("no", "", True, Decision.ASKED_CHAT), ("hazlo corto", "", True, Decision.ASKED_CHAT))
        for from_history in (False, True):
            for text, where, muse_spoke, expected in rows:
                with self.subTest(text=text, where=where, muse_spoke=muse_spoke, from_history=from_history):
                    self.setUp()
                    reference = self.hold()
                    self.feed(said("¿Me dejas? " + reference, started=at + 100))
                    answer = owner(text, at + 900, chat=where)
                    if where:
                        self.feed([answer], chat=where)
                    else:
                        events = ([self.main_said(at + 500)] if muse_spoke else []) + [answer]
                        if from_history:
                            self.chat.recent = lambda events=events: events
                        else:
                            for event in events:
                                self.chat.take(event)
                    self.assertIs(self.chat.ask(self.request), expected)
                    if expected is Decision.ASKED_CHAT:         # sigue esperando, la misma, y allí sí se contesta
                        self.assertEqual(self.chat.reference(), reference)
                        self.feed([owner("sí", at + 2000)])
                        self.assertIs(self.chat.ask(self.request), Decision.ALLOW_CHAT)
                    self.assertEqual(self.chat.answered_in(), SIDE)
                    self.chat.recent = lambda: []
                    self.assertIs(self.chat.ask(self.request), Decision.ASKED_CHAT)      # vale una sola vez
                    self.assertEqual(self.chat.answered_in(), "")

    def test_a_question_in_main_from_before_the_reference_does_not_decide_it_either(self) -> None:
        reference = self.hold()
        self.chat.take(self.main_said(1_000_100))
        self.feed(said("¿Me dejas? " + reference, started=1_000_200))
        self.chat.take(owner("sí", 1_000_900, chat=""))
        self.assertIs(self.chat.ask(self.request), Decision.ASKED_CHAT)

    def test_a_yes_in_main_to_something_else_never_counts_even_before_the_reference_shows_up(self) -> None:
        reference = self.hold()
        self.chat.take(self.main_said(1_000_100))
        self.chat.take(owner("sí", 1_000_200, chat=""))                 # era para lo del resumen
        self.assertTrue(self.chat.waiting())
        self.feed(said("¿Me dejas? " + reference, started=1_000_300))
        self.assertIs(self.chat.ask(self.request), Decision.ASKED_CHAT)
        self.feed([owner("sí", 1_000_900)])
        self.assertIs(self.chat.ask(self.request), Decision.ALLOW_CHAT)

    def test_a_side_chat_event_on_the_main_subscription_is_still_ignored(self) -> None:
        reference = self.hold()
        for event in said("¿Me dejas? " + reference) + [owner("sí", 3000)]:
            self.chat.take(event)
        self.assertIs(self.chat.ask(self.request), Decision.ASKED_CHAT)

    def test_turning_the_switch_off_forgets_it(self) -> None:
        self.feed(said("¿Me dejas? " + self.hold()))
        self.on[0] = False
        self.feed([owner("sí", 3000)])
        self.on[0] = True
        self.assertIs(self.chat.ask(self.request), Decision.ASKED_CHAT)

    def test_a_long_message_keeps_its_end_and_the_reference_split_in_pieces_is_found(self) -> None:
        reference = self.hold()
        self.feed(said("x" * (chat_approval.SIDE_TEXT_CHARS * 2) + " ¿Me dejas? " + reference, pieces=4000))
        self.feed([owner("sí", 3000)])
        self.assertIs(self.chat.ask(self.request), Decision.ALLOW_CHAT)

    def test_nothing_is_kept_of_a_side_chat_when_nothing_waits(self) -> None:
        self.feed(said("hola " + SECRET))
        self.assertEqual(len(self.chat._places), 0)
        self.hold()
        self.feed(said("a medias " + SECRET)[:-1])
        self.assertEqual(len(self.chat._places), 1)
        self.feed(said("a medias " + SECRET)[-1:])
        self.assertEqual([said.text for said in self.chat._places[SIDE].said.values()], [""])     # acabado: fuera
        self.chat.forget("prueba")
        self.feed(said("otra"))
        self.assertEqual(len(self.chat._places), 0)

    def test_it_keeps_only_a_few_messages_and_chats(self) -> None:
        self.hold()
        for number in range(30):
            self.feed(said("a medias", message=f"m{number}")[:-1])
        self.assertLessEqual(len(self.chat._places[SIDE].said), chat_approval.SIDE_MESSAGES)
        for number in range(12):
            self.feed(said("a medias", chat=f"chat-{number}")[:-1], chat=f"chat-{number}")
        self.assertLessEqual(len(self.chat._places), chat_approval.SIDE_CHATS)

    def test_odd_events_do_not_break_it_and_nothing_said_reaches_the_log(self) -> None:
        reference = self.hold()
        with self.assertLogs("musewin.chat_approval", "INFO") as logs:
            for odd in (None, 3, "x", {}, {"event": "delta.text_append"}, {"event": "message.user", "payload": 3},
                        {"event": "delta.text_append", "payload": {"is_thread": True, "session_id": SIDE, "text": 3}},
                        {"event": "delta.text_append", "payload": {"is_thread": True, "session_id": SIDE,
                                                                  "message_id": "x" * 600, "text": reference}},
                        {"event": "delta.message_start", "payload": {"is_thread": True, "session_id": SIDE,
                                                                    "message_id": "m", "metadata": "x"}}):
                self.chat.take_side(SIDE, odd)
            self.chat.take_side("", owner("sí", 3000))
            self.feed(said(f"{SECRET} ¿Me dejas? {reference}"))
            self.feed([owner("sí", 3000)])
        written = "\n".join(logs.output)
        self.assertNotIn(SECRET, written)
        self.assertNotIn(reference, written)
        self.assertNotIn(SIDE, written)
        self.assertIn("in a side chat", written)
        self.assertIs(self.chat.ask(self.request), Decision.ALLOW_CHAT)

    def test_the_reference_belongs_to_the_thread_that_asked(self) -> None:
        reference = self.hold()
        seen = []
        thread = threading.Thread(target=lambda: seen.append(self.chat.reference()))
        thread.start()
        thread.join()
        self.assertEqual(seen, [""])
        self.assertEqual(self.chat.reference(), reference)
        self.assertIs(self.chat.ask(self.request), Decision.ASKED_CHAT)      # Muse insiste: la misma referencia
        self.assertEqual(self.chat.reference(), reference)


class FakeSession:
    """Una conexión con Muse que da los eventos de cada chat lateral y luego calla, se corta o se niega."""

    def __init__(self, events: dict[str, list], fails: Exception | None = None, ends: bool = False) -> None:
        self.events, self.fails, self.ends, self.asked = events, fails, ends, []

    async def subscribe_chat(self, session_id=None, *, opened=None):
        self.asked.append(session_id)
        if self.fails is not None:
            raise self.fails
        for event in self.events.get(session_id, []):
            yield event
            await asyncio.sleep(0)
        if not self.ends:
            await asyncio.sleep(3600)


class ServiceTest(unittest.TestCase):
    """El servicio: le da a Muse la referencia y escucha los chats laterales mientras algo espera."""

    def setUp(self) -> None:
        self.folder = Path(tempfile.mkdtemp(prefix="zl-side-"))
        self.perms = Permissions(self.folder / "permissions.json")
        self.chat = ChatApprovals(FakeAppLink(), lambda: True, NODE, wall_ms=lambda: 1_000_000, retry_wait_s=0)
        self.chat.recent = lambda: []
        self.service = service_win.WindowsService(
            identity=Identity("02:00:00:00:00:01"), executor=WindowsExecutor(), display_name="PC",
            approver=Approver(self.chat.ask, None, self.perms))
        self.service.chat_approvals = self.chat
        self.changed = {"type": "event", "event": "sessions.updated",
                        "payload": {"change": "activity", "session_id": SIDE, "session": {"title": SECRET}}}
        for patch in (("SIDE_POLL_S", 0.01), ("SIDE_RETRY_S", 0.01)):
            original = getattr(service_win, patch[0])
            setattr(service_win, patch[0], patch[1])
            self.addCleanup(setattr, service_win, patch[0], original)

    def held(self) -> str:
        result = self.service.run_command("pc.volume", {"level": 40})
        self.assertFalse(result["ok"])
        self.assertIn("not run yet", result["error"])
        return result["error"]

    def test_muse_is_given_the_reference_with_the_refusal(self) -> None:
        told = self.held()
        self.assertIn("In whatever chat you are", told)
        reference = self.chat.reference()
        self.assertRegex(reference, r"^ZL-\w{5}$")
        self.assertIn(reference, told)
        self.assertIn(reference, self.held())               # insiste: la misma

    def test_after_something_else_the_old_reference_is_dead_and_muse_is_told_so(self) -> None:
        # Visto con un Muse de verdad (2026-12-22): preguntó otra vez con la referencia vieja, sin repetir la orden.
        self.service.executor.run = lambda *_, **__: self.fail("se ejecutó")
        for number, chat in enumerate(("", SIDE)):
            told, old, at = self.held(), self.chat.reference(), 1_000_000 + 1000 * number
            self.assertIn("call this same command again before asking", told)
            for event in (said("¿Pongo el volumen? " + old, chat=chat, message=f"a{number}", started=at + 100)
                          + [owner("consulta la hora", at + 200, chat=chat)]
                          + said("Antes, ¿lo confirmas? " + old, chat=chat, message=f"b{number}", started=at + 300)
                          + [owner("sí", at + 400, chat=chat)]):
                self.chat.take_side(chat, event) if chat else self.chat.take(event)
            self.assertNotIn(old, self.held())
            self.chat.forget("prueba")

    def allowed_in(self, chat: str, name: str, params: dict) -> tuple[dict, dict]:
        """Muse pide algo, el dueño dice que sí en ``chat`` y Muse lo repite: lo que recibe y lo que se ejecutó."""
        ran: list[dict] = []
        self.service.executor.run = lambda name, params, *more: ran.append(params) or {"ok": True, "payload": {}}
        self.service.executor.objection = lambda *_: None
        self.assertFalse(self.service.run_command(name, dict(params))["ok"])
        if chat:
            for event in said("¿Me dejas? " + self.chat.reference(), chat=chat, message=self.chat.reference()) + [
                    owner("sí", 3000, chat=chat)]:
                self.chat.take_side(chat, event)
        else:
            self.chat.take(SideChatTest.main_said(1_000_100, "¿Me dejas? " + self.chat.reference()))
            self.chat.take(owner("sí", 1_000_900, chat=""))
        result = self.service.run_command(name, dict(params))
        self.assertTrue(result["ok"], result)
        return result, ran[-1]

    def test_a_picture_allowed_in_a_side_chat_goes_to_that_chat(self) -> None:
        self.assertEqual(self.allowed_in(SIDE, "screen.capture", {})[1].get("session_id"), SIDE)
        self.assertNotIn("session_id", self.allowed_in("", "screen.capture", {"monitor": 1})[1])
        # Lo que Muse dice manda, y a lo que no es una foto no se le añade nada.
        self.assertEqual(self.allowed_in(SIDE, "screen.capture", {"session_id": OTHER})[1]["session_id"], OTHER)
        self.assertEqual(self.allowed_in(SIDE, "pc.volume", {"level": 40})[1], {"level": 40})

    def test_after_a_yes_muse_is_told_to_go_on_with_the_task(self) -> None:
        self.assertIn("go on with the rest of the task", self.held())
        self.chat.forget("prueba")
        for chat in (SIDE, ""):
            self.assertIn("go on with it now", self.allowed_in(chat, "pc.volume", {"level": 40})[0]["payload"]["go_on"])
        self.assertTrue(self.perms.set("pc.controls", "allow"))
        self.assertNotIn("go_on", self.service.run_command("pc.volume", {"level": 40})["payload"])

    def test_a_yes_to_another_question_runs_nothing(self) -> None:
        # La revisión de la 0.1.142: con una sola petición esperando, el «sí» al resumen subía el volumen.
        ran: list[str] = []
        self.service.executor.run = lambda name, *more, **named: ran.append(name) or {"ok": True, "payload": {}}
        for chat in ("", SIDE):
            self.chat.forget("prueba")
            self.held()
            asked = "¿Me dejas? " + self.chat.reference()
            for event in (said(asked, chat=chat, started=1_000_100) + said("¿Más largo?", chat=chat, message="m2", started=1_000_200)
                          + [owner("sí", 1_000_300, chat=chat)]):
                self.chat.take_side(chat, event) if chat else self.chat.take(event)
            self.assertNotIn(asked[-8:], self.held())           # hay que preguntarlo otra vez, con otra referencia
            self.assertEqual(ran, [])
            # Ni un «sí» que cita algo de antes de la petición, que aquí no se conoce.
            for event in (said("¿Me dejas? " + self.chat.reference(), chat=chat, message="m2b", started=1_000_320)
                          + [owner("sí", 1_000_340, chat=chat, reply_to_message_id="el-resumen")]):
                self.chat.take_side(chat, event) if chat else self.chat.take(event)
            self.held()
            self.assertEqual(ran, [])
            # Ni el botón «Sí» de una pregunta vieja: con un Muse de verdad aprobó la nueva (2026-12-22).
            for event in (said("¿Me dejas? " + self.chat.reference(), chat=chat, message="m2c", started=1_000_350)
                          + [owner("Sí", 1_000_360, chat=chat, origin=tap("assistant-msg-m2b"))]):
                self.chat.take_side(chat, event) if chat else self.chat.take(event)
            self.held()
            self.assertEqual(ran, [])
            # Y preguntado bien, vale: una vez.
            for event in (said("¿Me dejas? " + self.chat.reference(), chat=chat, message="m3", started=1_000_400)
                          + [owner("Sí", 1_000_500, chat=chat, origin=tap("assistant-msg-m3"))]):
                self.chat.take_side(chat, event) if chat else self.chat.take(event)
            self.assertTrue(self.service.run_command("pc.volume", {"level": 40})["ok"])
            self.held()
            self.assertEqual(ran, ["pc.volume"])
            ran.clear()

    def test_each_time_it_listens_again_what_was_last_said_is_unknown(self) -> None:
        told: list[str] = []
        self.chat.listening_again = lambda chat="": told.append(chat)
        session = FakeSession({SIDE: []}, ends=True)
        with self.assertLogs("musewin", "INFO"):
            self.follow(session, lambda: self.service.side_chats.take(self.changed),
                        wait=lambda: len(session.asked) >= service_win.SIDE_TRIES)
        self.assertEqual(told, session.asked)
        told.clear()

        class Main(FakeSession):
            async def subscribe_chat(self, session_id=None, *, opened=None):
                opened.set()
                async for event in super().subscribe_chat(session_id):
                    yield event

        async def main() -> None:
            session = Main({}, ends=True)
            following = asyncio.ensure_future(self.service._follow_chat(session, quick_chat.Doing(None)))
            while len(session.asked) < 3:
                await asyncio.sleep(0.01)
            following.cancel()
            await asyncio.gather(following, return_exceptions=True)
            self.assertEqual(told, [""] * len(session.asked))

        self.service._owner_lines = quick_chat.OwnerLines(NODE)
        with mock.patch.object(service_win, "CHAT_AGAIN_S", 0.01):
            asyncio.run(asyncio.wait_for(main(), 20))

    def test_no_reference_when_it_is_not_waiting_for_a_chat_answer(self) -> None:
        for decision in (Decision.DENY, Decision.TIMEOUT, Decision.OFF, Decision.BUSY_CHAT, Decision.ALLOW_CHAT):
            self.assertEqual(self.service._question_reference(decision), "")
        self.service.chat_approvals = None
        self.assertEqual(self.service._question_reference(Decision.ASKED_CHAT), "")

    def follow(self, session, prepare=lambda: None, wait=lambda: None):
        """Deja algo esperando con el servicio conectado a ``session`` y devuelve lo que Muse recibe al insistir."""
        async def main():
            self.service._loop, self.service.live = asyncio.get_running_loop(), session
            prepare()
            await asyncio.to_thread(self.held)
            for _ in range(200):
                if not self.chat.waiting() or wait():
                    break
                await asyncio.sleep(0.01)
            again = await asyncio.to_thread(self.service.run_command, "pc.volume", {"level": 40})
            self.service.live = None            # se acabó la conexión: se deja de escuchar
            watched = list(self.service._side_watch.values())
            for running in watched:
                await asyncio.wait_for(asyncio.wrap_future(running), 5)
            return again, watched

        return asyncio.run(main())

    def test_the_owner_answers_in_a_side_chat_and_the_command_runs(self) -> None:
        events: dict[str, list] = {SIDE: []}
        session = FakeSession(events)
        ran = []
        self.service.executor.run = lambda name, *more, **named: ran.append(name) or {"ok": True, "payload": {}}

        def prepare() -> None:
            self.service.side_chats.take(self.changed)
            original = self.chat.ask

            def ask(request):                   # en cuanto queda esperando, Muse pregunta y el dueño contesta
                decision = original(request)
                if decision is Decision.ASKED_CHAT and not events[SIDE]:
                    events[SIDE] += said("¿Me dejas? " + self.chat.reference()) + [owner("sí", 3000)]
                return decision
            self.chat.ask = ask
            self.service.approver = Approver(self.chat.ask, None, self.perms)

        with self.assertLogs("musewin", "INFO") as logs:
            again, watched = self.follow(session, prepare)
        self.assertTrue(again["ok"], again)
        self.assertEqual(ran, ["pc.volume"])
        self.assertEqual(session.asked, [SIDE])
        self.assertEqual(len(watched), 1)
        written = "\n".join(logs.output)
        for hidden in (SECRET, SIDE, "¿Me dejas?"):
            self.assertNotIn(hidden, written)
        self.assertIn("side chat #1: listening", written)
        self.assertIn("side chat #1: stopped listening", written)

    def test_without_a_recent_side_chat_nothing_is_listened_to(self) -> None:
        session = FakeSession({})
        again, watched = self.follow(session, wait=lambda: True)
        self.assertFalse(again["ok"])
        self.assertEqual((session.asked, watched), ([], []))

    def test_it_listens_to_a_few_recent_side_chats_each_once(self) -> None:
        session = FakeSession({})

        def prepare() -> None:
            for number in range(6):
                self.service.side_chats.take({**self.changed, "payload": {
                    **self.changed["payload"], "session_id": f"chat-{number}"}})

        with self.assertLogs("musewin", "INFO"):
            again, watched = self.follow(session, prepare, wait=lambda: len(session.asked) >= service_win.SIDE_WATCH)
        self.assertFalse(again["ok"])
        self.assertEqual(sorted(session.asked), ["chat-3", "chat-4", "chat-5"])      # y al insistir no se repiten
        self.assertEqual(len(watched), service_win.SIDE_WATCH)

    def test_a_refused_or_cut_subscription_is_tried_a_few_times_and_only_noted(self) -> None:
        class Refused(Exception):
            status = 404

        for session in (FakeSession({}, fails=Refused(SECRET)), FakeSession({SIDE: []}, ends=True)):
            self.setUp()
            with self.assertLogs("musewin", "INFO") as logs:
                again, watched = self.follow(session, lambda: self.service.side_chats.take(self.changed),
                                             wait=lambda: len(session.asked) >= service_win.SIDE_TRIES)
            self.assertFalse(again["ok"])
            # Unas pocas veces por cada vez que algo queda esperando, no sin fin.
            self.assertGreaterEqual(len(session.asked), service_win.SIDE_TRIES)
            self.assertLessEqual(len(session.asked), 2 * service_win.SIDE_TRIES)
            self.assertNotIn(SECRET, "\n".join(logs.output))

    def test_it_stops_listening_when_nothing_waits_any_more(self) -> None:
        session = FakeSession({SIDE: []})

        async def main():
            self.service._loop, self.service.live = asyncio.get_running_loop(), session
            self.service.side_chats.take(self.changed)
            await asyncio.to_thread(self.held)
            running = next(iter(self.service._side_watch.values()))
            await asyncio.sleep(0.05)
            self.assertFalse(running.done())
            self.chat.forget("prueba")                      # el dueño cambió un permiso, por ejemplo
            await asyncio.wait_for(asyncio.wrap_future(running), 5)

        with self.assertLogs("musewin", "INFO"):
            asyncio.run(main())

    def test_starting_to_listen_never_raises(self) -> None:
        self.service._loop, self.service.live = object(), object()
        self.service.side_chats.take(self.changed)
        with self.assertLogs("musewin.service_win", "INFO"):
            self.service._watch_sides()


class KeepChatTargetTest(unittest.TestCase):
    """「通話後も宛先チャットを維持」: 維持/リセット、通話外切替、削除フォールバック。"""

    class Session:
        def __init__(self, exists: bool = True, check_fails: bool = False) -> None:
            self.exists, self.check_fails = exists, check_fails
            self.asked: list = []
            self.sent: list = []
            self.registered = asyncio.Event()
            self.registered.set()

        async def subscribe_chat(self, session_id=None, *, opened=None):
            self.asked.append(session_id)
            await asyncio.sleep(3600)
            yield  # pragma: no cover

        async def open_side_chat(self, session_id):
            if self.check_fails:
                raise ConnectionError("corte")
            return types.SimpleNamespace(session_id=session_id, exists=self.exists)

        async def send_chat(self, text, session_id=None):
            self.sent.append((text, session_id))
            return {"ok": True}

    class Talk:
        def __init__(self) -> None:
            self.active, self.quiet, self.headphones = False, True, False
            self.switched: list = []

        async def switch(self, thread_id):
            self.switched.append(thread_id)
            return self.active

    def setUp(self) -> None:
        self.told: list[dict] = []
        self.service = service_win.WindowsService(
            identity=Identity("02:00:00:00:00:01"), executor=WindowsExecutor(), display_name="PC",
            on_status=self.told.append)
        self.service.talk = self.Talk()

    def run_scenario(self, scenario) -> None:
        async def main() -> None:
            await scenario()
            tasks = [self.service._call_side_task,
                     self.service._gone_check[1] if self.service._gone_check else None]
            self.service._stop_side_follow()
            await asyncio.gather(*[task for task in tasks if task is not None],
                                 return_exceptions=True)

        asyncio.run(main())

    def test_off_by_default_call_end_returns_to_main(self) -> None:
        async def scenario() -> None:
            self.service.live = self.Session()
            self.service.talk.active = True
            self.service._set_call_target(SIDE)
            self.service._ensure_side_follow()
            self.service.talk.active = False
            self.service._call_ended()
            self.assertEqual(self.service._call_thread, "")
            self.assertEqual(self.service.replies.target, "")

        self.run_scenario(scenario)

    def test_on_keeps_target_and_subscription_after_hangup(self) -> None:
        async def scenario() -> None:
            session = self.Session()
            self.service.live = session
            self.service.set_keep_chat_target(True, SIDE)   # 接続時の初期同期
            self.assertEqual(self.service._call_thread, SIDE)
            await asyncio.sleep(0.05)
            self.assertEqual(session.asked, [SIDE])
            self.service.talk.active = True
            self.service.talk.active = False
            self.service._call_ended()
            self.assertEqual(self.service._call_thread, SIDE)
            self.assertEqual(self.service.replies.target, SIDE)
            self.assertTrue(self.service._side_follow_wanted(SIDE))
            # クイックチャットもそのサイドチャット宛て
            await self.service.say(1, "hola")
            self.assertEqual(session.sent, [("hola", SIDE)])
            # OFF にした瞬間 (通話外) はメインへ戻る
            self.service.set_keep_chat_target(False, SIDE)
            self.assertEqual(self.service._call_thread, "")

        self.run_scenario(scenario)

    def test_switch_outside_call_is_immediate_even_when_off(self) -> None:
        """⇄メニューの明示切替は維持OFFでも即時に宛先を移し、購読も始まる。

        OFFは自動リセットの意味だけ: 次回通話の終了時と再起動時 (接続時の
        初期同期) に宛先はメインへ戻るが、保存済み通話先は残る。"""
        async def scenario() -> None:
            session = self.Session()
            self.service.live = session
            self.assertTrue(await self.service.call_switch(SIDE, "Lateral"))
            self.assertEqual(self.service._call_thread, SIDE)
            self.assertEqual(self.service._saved_thread, SIDE)
            self.assertTrue(self.service._side_follow_wanted(SIDE))
            await asyncio.sleep(0.05)
            self.assertEqual(session.asked, [SIDE])   # 通話外でも購読する
            await self.service.say(1, "hola")
            self.assertEqual(session.sent, [("hola", SIDE)])
            # 次回通話が終わるとメインへ戻る (保存はそのまま)
            self.service.talk.active = True
            self.service.talk.active = False
            self.service._call_ended()
            self.assertEqual(self.service._call_thread, "")
            self.assertEqual(self.service._saved_thread, SIDE)
            # 再起動時 (初期同期OFF) もメインから。手動で移せばまた即時に効く
            self.assertTrue(await self.service.call_switch(SIDE, "Lateral"))
            self.service.set_keep_chat_target(False, SIDE)
            self.assertEqual(self.service._call_thread, "")
            self.assertEqual(self.service._saved_thread, SIDE)
            # メインへの手動切替も同じ
            self.assertTrue(await self.service.call_switch(SIDE, "Lateral"))
            self.assertTrue(await self.service.call_switch("", ""))
            self.assertEqual(self.service._call_thread, "")
            self.assertEqual(self.service._saved_thread, "")
            oks = [row["ok"] for row in self.told if row.get("event") == "call_switch"]
            self.assertEqual(oks, [True, True, True, True])
            # 宛先の変化は app にも知らせる (⇄のチェック/ツールチップ用)
            targets = [row["thread_id"] for row in self.told
                       if row.get("event") == "chat_target"]
            self.assertEqual(targets, [SIDE, "", SIDE, "", SIDE, ""])

        self.run_scenario(scenario)

    def test_off_during_call_applies_at_hangup(self) -> None:
        async def scenario() -> None:
            self.service.live = self.Session()
            self.service.set_keep_chat_target(True, SIDE)
            self.service.talk.active = True
            self.service.set_keep_chat_target(False, SIDE)
            self.assertEqual(self.service._call_thread, SIDE)   # その通話の宛先は維持
            self.service.talk.active = False
            self.service._call_ended()
            self.assertEqual(self.service._call_thread, "")

        self.run_scenario(scenario)

    def test_deleted_target_falls_back_and_tells_app(self) -> None:
        async def scenario() -> None:
            self.service.live = self.Session(exists=False)
            self.service.set_keep_chat_target(True, SIDE)
            await asyncio.sleep(0.05)       # 存在確認 (404) が走る
            self.assertEqual(self.service._call_thread, "")
            self.assertEqual(self.service._saved_thread, "")
            self.assertIn({"event": "chat_target_gone"}, self.told)

        self.run_scenario(scenario)

    def test_transient_check_failure_keeps_target(self) -> None:
        async def scenario() -> None:
            self.service.live = self.Session(check_fails=True)
            self.service.set_keep_chat_target(True, SIDE)
            await asyncio.sleep(0.05)
            self.assertEqual(self.service._call_thread, SIDE)
            self.assertNotIn({"event": "chat_target_gone"}, self.told)

        self.run_scenario(scenario)

    def test_deleted_during_call_switches_call_to_main(self) -> None:
        async def scenario() -> None:
            self.service.live = self.Session(exists=False)
            self.service._keep_chat_target = True
            self.service._saved_thread = SIDE
            self.service._set_call_target(SIDE)
            self.service.talk.active = True
            await self.service._check_gone(SIDE)
            self.assertEqual(self.service.talk.switched, [""])
            self.assertEqual(self.service._call_thread, "")
            self.assertIn({"event": "chat_target_gone"}, self.told)

        self.run_scenario(scenario)


class SideChatsTest(unittest.TestCase):
    def test_the_recent_ones_last_first(self) -> None:
        clock = [100.0]
        chats = chat_shapes.SideChats(lambda: clock[0])
        for number in range(5):
            chats.take({"event": "sessions.updated", "payload": {"change": "activity", "session_id": f"c{number}"}})
            clock[0] += 1
        self.assertEqual([found for found, _ in chats.recent(3)], ["c4", "c3", "c2"])
        self.assertEqual(chats.recent(0), [])
        clock[0] += chat_shapes.KNOWN_S
        self.assertEqual(chats.recent(3), [])


if __name__ == "__main__":
    unittest.main()
