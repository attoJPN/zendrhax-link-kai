"""El «sí» solo aprueba lo último que Muse preguntó en ese chat: todas las combinaciones, no solo las que fallaron.

La revisión de la 0.1.142 encontró que un «sí» a otra pregunta (un resumen más largo) aprobaba el volumen que seguía
esperando. Aquí se generan todas las conversaciones cortas posibles y se compara lo que decide el motor con ``Model``,
la regla escrita aparte y de la forma más simple: un «sí» vale para una petición si lo último que Muse dijo en ese chat
trae su referencia y ninguna otra, y si cita un mensaje o pulsa un botón, es de ese.
"""

from __future__ import annotations

import itertools
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))     # también lanzadas desde la raíz del repo
os.environ.setdefault("MUSEGADGET_STATE_DIR", str(Path(tempfile.mkdtemp(prefix="zl-consent-")) / "state"))

import musewin  # noqa: E402,F401
from musewin import chat_approval  # noqa: E402
from musewin.approvals import Decision, Request  # noqa: E402
from musewin.chat_approval import ChatApprovals  # noqa: E402
from test_chat_side import NODE, OTHER, SIDE, FakeAppLink, owner, said, tap  # noqa: E402

MAIN = ""
START = 1_000_000
VOLUME = Request("pc.volume", "Muse quiere cambiar el volumen:", "40")
COMMAND = Request("system.run", "Muse quiere ejecutar este comando en tu PC:", "Get-Date", text="Get-Date")
DEPTH = int(os.environ.get("ZL_CONSENT_DEPTH", "3"))      # más hondo, a mano: 4 tarda bastante más
SAYS = {"volume": (0,), "command": (1,), "both": (0, 1), "topic": ()}
OWNER = {"yes": "sí", "no": "no", "else": "hazlo corto"}
NOT_YET = (Decision.ASKED_CHAT, Decision.BUSY_CHAT)
# Qué cita el dueño: nada, lo último que dijo Muse, lo penúltimo, algo de antes de la petición, algo suyo o algo ilegible.
QUOTES = ("last", "before last", "older", "own", "broken")
TAPS = ("tap last", "tap before last", "tap older", "tap broken")         # y de qué mensaje es el botón que pulsa


class Model:
    """La regla, sin nada más: qué se decide para cada petición."""

    def __init__(self, count: int) -> None:
        self.place: list[str | None] = [None] * count
        self.state = ["waiting"] * count
        self.last: dict[str, tuple] = {}
        self.given: list[set] = [set() for _ in range(count)]       # cada respuesta dada justo a esa pregunta

    def muse(self, chat: str, asks: tuple) -> None:
        self.last[chat] = asks
        for one in asks:
            if one < len(self.state) and self.state[one] == "waiting" and self.place[one] is None:
                self.place[one] = chat

    def owner(self, chat: str, what: str, quote: str = "") -> None:
        for one, state in enumerate(self.state):
            counts = self.last.get(chat) == (one,) and what != "else" and quote in ("", "last", "tap last")
            if counts:
                self.given[one].add(what)
            if state == "waiting" and self.place[one] == chat:
                self.state[one] = what if counts else "gone"


class Talk:
    """Una conversación con el motor: lo mismo que ``Model``, pero con los eventos de Muse."""

    def __init__(self, references: list[str], chat: ChatApprovals) -> None:
        self.references, self.chat, self.at, self.rows = references, chat, START, []
        self.muse: dict[str, list[str]] = {}

    def quoted(self, where: str, quote: str) -> dict:
        """Lo que lleva el mensaje del dueño según lo que cita, con las dos formas de nombrar un mensaje de Muse."""
        before, tapped, quote = self.muse.get(where, []), quote.startswith("tap "), quote.removeprefix("tap ")
        found = {"": "", "last": before[-1] if before else "m-none", "before last": before[-2] if len(before) > 1 else "m-none",
                 "older": "m1", "own": f"u{self.at - 100}", "broken": ["m1"]}[quote]
        if isinstance(found, str) and found.startswith("m") and self.at % 200:
            found = "assistant-msg-" + found
        if tapped:
            return {"reply_to_message_id": "", "origin": tap(found) if isinstance(found, str) else {"kind": "otra cosa"}}
        return {"reply_to_message_id": found}

    def step(self, where: str, what: str, live: bool = True, history: bool = False, quote: str = "") -> None:
        self.at += 100
        text = " ".join(["¿Seguimos?", *(self.references[one] for one in SAYS.get(what, ()) if one < len(self.references))])
        events = ([owner(OWNER[what], self.at, chat=where, **self.quoted(where, quote))] if what in OWNER
                  else said(text, chat=where, message=f"m{self.at}", started=self.at))
        for event in events if live else ():
            if where:
                self.chat.take_side(where, event)
            else:
                self.chat.take(event)
        if what not in OWNER:
            self.muse.setdefault(where, []).append(f"m{self.at}")
        if history and not where:
            self.rows.append(events[0] if what in OWNER else row(text, self.at, f"assistant-msg-m{self.at}"))


def row(text: str, at_ms: int, message: str) -> dict:
    return {"event": "message.assistant", "payload": {
        "role": "assistant", "event_name": "message.assistant", "is_thread": False, "transcript_surface": "main_chat",
        "visibility": "public", "display_text": text, "occurred_at_ms": at_ms, "message_id": message}}


class Case(unittest.TestCase):
    def start(self, tie: str | None = None) -> Talk:
        """Con ``tie``, dos peticiones: la primera, ya preguntada en ese chat lateral, deja sitio a la segunda."""
        self.link = FakeAppLink()
        self.chat = ChatApprovals(self.link, lambda: True, NODE, now=lambda: 5000.0, wall_ms=lambda: START, retry_wait_s=0)
        self.chat.recent = lambda: []
        self.assertIs(self.chat.ask(VOLUME), Decision.ASKED_CHAT)
        talk = Talk([self.chat.reference()], self.chat)
        if tie is not None:
            talk.step(tie, "volume")
            self.assertIs(self.chat.ask(COMMAND), Decision.ASKED_CHAT)
            talk.references.append(self.chat.reference())
        return talk

    def check(self, talk: Talk, model: Model, steps: tuple, exact: bool = True) -> None:
        """Lo que recibe Muse al repetir cada orden. ``exact`` falso: con un corte el motor puede no enterarse de una
        respuesta, pero la que dé tiene que haberla escrito el dueño justo después de esa pregunta."""
        answers = {"yes": Decision.ALLOW_CHAT, "no": Decision.DENY_CHAT}
        for request, state, given in zip((VOLUME, COMMAND), model.state, model.given):
            told = self.chat.ask(request)
            if told in NOT_YET:
                self.assertTrue(state not in answers or not exact, (steps, state, told))
            else:
                self.assertIn(told, [answers[state]] if exact and state in answers else
                              [] if exact else [answers[one] for one in given], (steps, state))
                self.assertIn(self.chat.ask(request), NOT_YET, (steps, "vale una vez"))
        self.assertEqual(self.link.window, [])


class ConsentTest(Case):
    def every(self, moves: list, depth: int = DEPTH):
        for length in range(1, depth + 1):
            yield from itertools.product(moves, repeat=length)

    def test_one_request_in_any_chat_live_from_history_and_both(self) -> None:
        moves = ["volume", "topic", "yes", "no", "else"]
        for where, live, history in ((SIDE, True, False), (MAIN, True, False), (MAIN, False, True), (MAIN, True, True)):
            with self.subTest(where=where or "main", live=live, history=history):
                for steps in self.every(moves, DEPTH + 1):
                    talk, model = self.start(), Model(1)
                    for what in steps:
                        talk.step(where, what, live, history)
                        model.owner(where, what) if what in OWNER else model.muse(where, SAYS[what])
                    self.chat.recent = lambda talk=talk: list(reversed(talk.rows))
                    self.check(talk, model, steps)

    def test_an_answer_that_quotes_counts_only_if_it_quotes_that_question(self) -> None:
        # Hasta el 2026-12-22 una cita a algo que el PC no conocía (de antes de la petición) no se tenía en cuenta.
        moves = [("volume", ""), ("topic", ""), ("yes", ""), *(("yes", quote) for quote in QUOTES + TAPS), ("no", "older")]
        for where, live, history in ((SIDE, True, False), (MAIN, True, False), (MAIN, False, True), (MAIN, True, True)):
            with self.subTest(where=where or "main", live=live, history=history):
                for steps in self.every(moves):
                    talk, model = self.start(), Model(1)
                    for what, quote in steps:
                        talk.step(where, what, live, history, quote)
                        model.owner(where, what, quote) if what in OWNER else model.muse(where, SAYS[what])
                    self.chat.recent = lambda talk=talk: list(reversed(talk.rows))
                    self.check(talk, model, steps)

    def test_one_request_talked_about_in_several_chats(self) -> None:
        moves = [(where, what) for where in (MAIN, SIDE, OTHER) for what in ("volume", "topic", "yes", "no")]
        for steps in self.every(moves):
            talk, model = self.start(), Model(1)
            for where, what in steps:
                talk.step(where, what)
                model.owner(where, what) if what in OWNER else model.muse(where, SAYS[what])
            self.check(talk, model, steps)

    def test_two_requests_in_the_same_or_different_chats(self) -> None:
        moves = [(where, what) for where in (SIDE, MAIN) for what in ("volume", "command", "both", "topic", "yes", "no")]
        moves += [(OTHER, "command"), (OTHER, "topic"), (OTHER, "yes")]
        for steps in self.every(moves):
            talk, model = self.start(tie=SIDE), Model(2)
            model.muse(SIDE, (0,))
            for where, what in steps:
                talk.step(where, what)
                model.owner(where, what) if what in OWNER else model.muse(where, SAYS[what])
            self.check(talk, model, steps)

    def test_after_a_cut_nothing_is_approved_by_guessing(self) -> None:
        # Muse corta la escucha y vuelve: en el hueco se perdió algo. En el principal lo cuenta el historial.
        self.with_cuts([("volume", ""), ("topic", ""), ("yes", ""), ("no", "")], DEPTH + 1)

    def test_after_a_cut_an_answer_that_quotes_something_else_does_not_count(self) -> None:
        self.with_cuts([("volume", ""), ("topic", ""), ("yes", "last"), ("yes", "before last"), ("yes", "older"),
                        ("yes", "tap last"), ("yes", "tap older")], DEPTH)

    def with_cuts(self, moves: list, depth: int) -> None:
        for where in (MAIN, SIDE):
            for steps in self.every(moves, depth):
                for first in range(len(steps)):
                    for last in range(first, len(steps) + 1):
                        talk, model = self.start(), Model(1)
                        for turn, (what, quote) in enumerate(steps):
                            if turn == last:
                                self.chat.listening_again(where)
                            talk.step(where, what, live=not first <= turn < last, history=True, quote=quote)
                            model.owner(where, what, quote) if what in OWNER else model.muse(where, SAYS[what])
                        self.chat.recent = lambda talk=talk: list(talk.rows)
                        self.check(talk, model, (where, steps, first, last), exact=False)


class DetailTest(Case):
    """Lo que no cabe en las combinaciones: a medias, sin texto, con botones, citando y al filo de la hora."""

    def start_in(self, where: str) -> tuple[Talk, str]:
        talk = self.start()
        return talk, talk.references[0]

    def feed(self, where: str, events: list) -> None:
        for event in events:
            self.chat.take_side(where, event) if where else self.chat.take(event)

    def both(self):
        for where in (MAIN, SIDE):
            yield where, self.start_in(where)[1]

    def test_the_case_from_the_review(self) -> None:
        for where, reference in self.both():
            for answer in ("sí", "no"):
                self.feed(where, said("Quiero subir el volumen. ¿Me dejas? " + reference, chat=where, started=START + 100))
                self.feed(where, said("¿Quieres un resumen más largo?", chat=where, message="m2", started=START + 200))
                self.feed(where, [owner(answer, START + 300, chat=where)])
                self.assertFalse(self.chat.waiting())                               # olvidada
                self.assertIs(self.chat.ask(VOLUME), Decision.ASKED_CHAT)           # con otra referencia
                self.assertNotEqual(self.chat.reference(), reference)
                reference = self.start_in(where)[1]

    def test_muse_never_asked_and_the_yes_was_for_something_else(self) -> None:
        for where, _ in self.both():
            self.feed(where, said("¿Quieres un resumen más largo?", chat=where, started=START + 100))
            self.feed(where, [owner("sí", START + 200, chat=where)])
            self.chat.recent = lambda: [row("¿Quieres un resumen más largo?", START + 100, "m1"),
                                        owner("sí", START + 200, chat="")]
            self.assertIs(self.chat.ask(VOLUME), Decision.ASKED_CHAT)

    def test_a_message_half_written_already_changes_the_subject(self) -> None:
        for pieces, expected in ((1, Decision.ALLOW_CHAT), (2, Decision.ASKED_CHAT)):      # solo empezado; ya con texto
            for where, reference in self.both():
                self.feed(where, said("¿Me dejas? " + reference, chat=where, started=START + 100))
                self.feed(where, said("Otra cosa: ¿sigo?", chat=where, message="m2", started=START + 200)[:pieces])
                self.feed(where, [owner("sí", START + 300, chat=where)])
                self.assertIs(self.chat.ask(VOLUME), expected)

    def test_a_message_that_comes_whole_at_the_end_or_only_with_buttons_counts_as_said(self) -> None:
        for extra in ({"display_text": "¿Lo alargo?"}, {"transcript": "¿Lo alargo?"}, {"content": "¿Lo alargo?"},
                      {"widgets": [{"kind": "option", "data": {"options": ["Sí", "No"]}}]}):
            for where, reference in self.both():
                self.feed(where, said("¿Me dejas? " + reference, chat=where, started=START + 100))
                start, *_, done = said("x", chat=where, message="m2", started=START + 200)
                done["payload"].update(extra)
                self.feed(where, [start, done, owner("sí", START + 300, chat=where)])
                self.assertIs(self.chat.ask(VOLUME), Decision.ASKED_CHAT, extra)

    def test_a_message_with_nothing_in_it_does_not_change_the_subject(self) -> None:
        for where, reference in self.both():
            self.feed(where, said("¿Me dejas? " + reference, chat=where, started=START + 100))
            start, *_, done = said("x", chat=where, message="m2", started=START + 200)
            self.feed(where, [start, done, owner("sí", START + 300, chat=where)])
            self.assertIs(self.chat.ask(VOLUME), Decision.ALLOW_CHAT)
        # Y en el historial, una fila vacía o que el chat no enseña, tampoco.
        reference = self.start_in(MAIN)[1]
        hidden = row("para mí: " + reference, START + 250, "m3")
        hidden["payload"]["visibility"] = "internal"
        self.chat.recent = lambda: [row("¿Me dejas? " + reference, START + 100, "m1"), row("", START + 200, "m2"), hidden,
                                    owner("sí", START + 300, chat="")]
        self.assertIs(self.chat.ask(VOLUME), Decision.ALLOW_CHAT)

    def test_a_question_only_in_a_hidden_row_is_not_a_question(self) -> None:
        reference = self.start_in(MAIN)[1]
        hidden = row("para mí: " + reference, START + 250, "m3")
        hidden["payload"]["visibility"] = "internal"
        self.chat.recent = lambda: [row("¿Lo alargo?", START + 200, "m2"), hidden, owner("sí", START + 300, chat="")]
        self.assertIs(self.chat.ask(VOLUME), Decision.ASKED_CHAT)

    def test_an_answer_that_quotes_another_message_is_for_that_message(self) -> None:
        for where, reference in self.both():
            for quoted, expected in (("m2", Decision.ALLOW_CHAT), ("assistant-msg-m2", Decision.ALLOW_CHAT),
                                     ("m1", Decision.ASKED_CHAT), ("assistant-msg-m1", Decision.ASKED_CHAT)):
                reference = self.start_in(where)[1]
                self.feed(where, said("¿Quieres un resumen más largo?", chat=where, started=START + 100))
                self.feed(where, said("¿Me dejas? " + reference, chat=where, message="m2", started=START + 200))
                self.feed(where, [owner("sí", START + 300, chat=where, reply_to_message_id=quoted)])
                self.assertIs(self.chat.ask(VOLUME), expected, quoted)

    def test_quoting_a_message_from_before_the_request_or_no_longer_followed(self) -> None:
        # Lo que encontró la segunda revisión del 2026-12-22, con el resumen preguntado de verdad antes de la petición.
        for where, _ in self.both():
            self.chat.forget("prueba")
            self.feed(where, said("¿Quieres un resumen más largo?", chat=where, message="old", started=START + 50))
            self.assertIs(self.chat.ask(VOLUME), Decision.ASKED_CHAT)
            self.feed(where, said("¿Me dejas? " + self.chat.reference(), chat=where, message="q1", started=START + 100))
            self.feed(where, [owner("sí", START + 200, chat=where, reply_to_message_id="old")])
            self.assertFalse(self.chat.waiting())
            self.assertIs(self.chat.ask(VOLUME), Decision.ASKED_CHAT)
            # Y uno que se siguió mientras esperaba, pero ya salió de los últimos.
            reference, last = self.chat.reference(), chat_approval.SIDE_MESSAGES + 3
            for turn in range(last + 1):
                text = "¿Me dejas? " + reference if turn == last else "¿Lo alargo?"
                self.feed(where, said(text, chat=where, message=f"n{turn}", started=START + 300 + turn))
            self.feed(where, [owner("sí", START + 400, chat=where, reply_to_message_id="n0")])
            self.assertIs(self.chat.ask(VOLUME), Decision.ASKED_CHAT)
            # Citando la pregunta, o sin citar, vale una vez.
            for number, quoted in enumerate(("last", "")):
                at = START + 500 + 100 * number
                self.feed(where, said("¿Me dejas? " + self.chat.reference(), chat=where, message=f"ok{number}", started=at))
                self.feed(where, [owner("sí", at + 50, chat=where, reply_to_message_id=quoted and f"ok{number}")])
                self.assertIs(self.chat.ask(VOLUME), Decision.ALLOW_CHAT)
                self.assertIs(self.chat.ask(VOLUME), Decision.ASKED_CHAT)

    def test_after_a_cut_a_quote_heard_live_counts_even_if_the_history_does_not_tell_it(self) -> None:
        reference = self.start_in(MAIN)[1]
        self.feed(MAIN, said("¿Me dejas? " + reference, chat=MAIN, started=START + 100))
        self.chat.listening_again()
        self.feed(MAIN, [owner("sí", START + 200, chat=MAIN, reply_to_message_id="old")])
        self.chat.recent = lambda: [row("¿Me dejas? " + reference, START + 100, "m1"), owner("sí", START + 200, chat=MAIN)]
        self.assertIs(self.chat.ask(VOLUME), Decision.ASKED_CHAT)

    def test_the_option_of_an_old_question_does_not_answer_the_new_one(self) -> None:
        # Visto con un Muse de verdad (2026-12-22): el «Sí» de una pregunta vieja llegaba como un «sí» escrito.
        for where, _ in self.both():
            self.chat.forget("prueba")
            self.feed(where, said("¿Volumen al 20? ZL-36KTD", chat=where, message="old", started=START + 50))
            for turn, (tapped, expected) in enumerate((("old", Decision.ASKED_CHAT), ("assistant-msg-old", Decision.ASKED_CHAT),
                                                       ("q2", Decision.ALLOW_CHAT), ("assistant-msg-q3", Decision.ALLOW_CHAT))):
                at = START + 100 + 100 * turn
                self.chat.forget("prueba")
                self.assertIs(self.chat.ask(VOLUME), Decision.ASKED_CHAT)
                self.feed(where, said("¿Me dejas? " + self.chat.reference(), chat=where, message=f"q{turn}", started=at))
                self.feed(where, [owner("Sí", at + 50, chat=where, reply_to_message_id="", origin=tap(tapped))])
                self.assertIs(self.chat.ask(VOLUME), expected, tapped)

    def test_the_option_and_the_quote_must_both_be_of_the_question(self) -> None:
        for quoted, tapped, expected in (("m1", "m1", Decision.ALLOW_CHAT), ("old", "m1", Decision.ASKED_CHAT),
                                         ("m1", "old", Decision.ASKED_CHAT)):
            for where, reference in self.both():
                self.feed(where, said("¿Me dejas? " + reference, chat=where, started=START + 100))
                self.feed(where, [owner("Sí", START + 200, chat=where, reply_to_message_id=quoted, origin=tap(tapped))])
                self.assertIs(self.chat.ask(VOLUME), expected, (quoted, tapped))

    def test_an_option_that_does_not_say_whose_it_is_does_not_count(self) -> None:
        for odd in ({}, {"kind": "options_widget"}, tap(""), {**tap("m1"), "message_id": 7}, "m1", ["m1"], False, 0):
            for where, reference in self.both():
                self.feed(where, said("¿Me dejas? " + reference, chat=where, started=START + 100))
                self.feed(where, [owner("Sí", START + 200, chat=where, origin=odd)])
                self.assertIs(self.chat.ask(VOLUME), Decision.ASKED_CHAT, odd)

    def test_a_quote_that_cannot_be_read_is_not_the_question(self) -> None:
        for odd in ("assistant-msg-", " ", "?", 0, False, 7, ["m1"], {"message_id": "m1"}):
            for where, reference in self.both():
                self.feed(where, said("¿Me dejas? " + reference, chat=where, started=START + 100))
                self.feed(where, [owner("sí", START + 200, chat=where, reply_to_message_id=odd)])
                self.assertIs(self.chat.ask(VOLUME), Decision.ASKED_CHAT, odd)
        for nothing in ("", None):
            for where, reference in self.both():
                self.feed(where, said("¿Me dejas? " + reference, chat=where, started=START + 100))
                self.feed(where, [owner("sí", START + 200, chat=where, reply_to_message_id=nothing)])
                self.assertIs(self.chat.ask(VOLUME), Decision.ALLOW_CHAT, nothing)

    def test_a_yes_sent_before_muse_asked_again_is_not_for_the_new_question(self) -> None:
        for where, reference in self.both():
            self.feed(where, said("¿Me dejas? " + reference, chat=where, started=START + 100))
            self.feed(where, said("¿Lo alargo?", chat=where, message="m2", started=START + 200))
            self.feed(where, said("Repito: " + reference, chat=where, message="m3", started=START + 400))
            self.feed(where, [owner("sí", START + 300, chat=where)])                # llega tarde: era para el resumen
            self.assertIs(self.chat.ask(VOLUME), Decision.ASKED_CHAT)

    def test_a_reference_that_no_longer_waits_makes_the_message_ambiguous(self) -> None:
        for where, reference in self.both():
            self.chat.forget("prueba")
            self.assertIs(self.chat.ask(VOLUME), Decision.ASKED_CHAT)
            self.feed(where, said(f"¿Las dos? {reference} {self.chat.reference()}", chat=where, started=START + 100))
            self.feed(where, [owner("sí", START + 200, chat=where)])
            self.assertIs(self.chat.ask(VOLUME), Decision.ASKED_CHAT)

    def test_the_history_and_what_was_heard_must_not_disagree(self) -> None:
        # Tras un corte se oyó otra pregunta que el historial aún no trae: no se aprueba con lo que él cuenta.
        reference = self.start_in(MAIN)[1]
        self.chat.listening_again()
        self.feed(MAIN, said("¿Lo alargo?", chat=MAIN, message="m2", started=START + 200))
        self.chat.recent = lambda: [row("¿Me dejas? " + reference, START + 100, "m1"), owner("sí", START + 300, chat="")]
        self.assertIs(self.chat.ask(VOLUME), Decision.ASKED_CHAT)

    def test_a_history_without_text_uses_what_was_heard_of_the_same_message(self) -> None:
        reference = self.start_in(MAIN)[1]
        self.feed(MAIN, said("¿Me dejas? " + reference, chat=MAIN, started=START + 100))
        blank = row("", START + 100, "assistant-msg-m1")
        del blank["payload"]["display_text"]
        self.chat.recent = lambda: [blank, owner("sí", START + 300, chat="")]
        self.assertIs(self.chat.ask(VOLUME), Decision.ALLOW_CHAT)

    def test_pausing_or_switching_off_drops_it_in_any_chat(self) -> None:
        for where, reference in self.both():
            self.feed(where, said("¿Me dejas? " + reference, chat=where, started=START + 100))
            self.feed(where, [owner("sí", START + 200, chat=where)])
            self.chat.forget("the owner paused Muse")
            self.assertIs(self.chat.ask(VOLUME), Decision.ASKED_CHAT)

    def test_nothing_of_what_was_said_reaches_the_log(self) -> None:
        for where, reference in self.both():
            with self.assertLogs("musewin.chat_approval", "INFO") as logs:
                self.feed(where, said("un secreto " + reference, chat=where, started=START + 100))
                self.feed(where, said("otro secreto", chat=where, message="m2", started=START + 200))
                self.feed(where, [owner("sí", START + 300, chat=where)])
            written = "\n".join(logs.output)
            self.assertIn("not that question alone", written)
            for hidden in ("secreto", reference, SIDE):
                self.assertNotIn(hidden, written)



if __name__ == "__main__":
    unittest.main()