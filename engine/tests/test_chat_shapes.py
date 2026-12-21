"""Qué chats laterales se han movido y la forma de sus eventos, sin lo que dicen.

Lo que más importa aquí: que al registro no llegue ni una palabra de un mensaje, ni un título, ni un identificador.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))     # también lanzadas desde la raíz del repo
os.environ.setdefault("MUSEGADGET_STATE_DIR", str(Path(tempfile.mkdtemp(prefix="zl-shapes-")) / "state"))

from musewin import chat_shapes  # noqa: E402

NODE = "este-pc"
SECRETS = ("la clave es 1234", "Compras del lunes", "chat-lateral-6f1c2d4e", "telefono-del-dueno", "msg-778899")


def user_row(text: str = SECRETS[0], side: bool = True, device: str = SECRETS[3], app: str | None = "hatch-web",
             chat: str = SECRETS[2], **extra) -> dict:
    context = {"chat_id": "c", "device_id": device, "event_kind": "message"}
    metadata = {"client_device_id": device}
    if app:
        metadata["client_app_id"] = app
    row = {"role": "user", "event_name": "message.user", "is_thread": side,
           "transcript_surface": "side_chat" if side else "main_chat", "display_text": text, "occurred_at_ms": 5000,
           "message_id": SECRETS[4], "session_id": chat, "chat_context": context,
           "payload": {"content": text, "role": "user", "metadata": metadata, "chat_context": context}}
    row.update(extra)
    return {"type": "event", "event": "message.user", "payload": row}


def muse_row(side: bool = True, chat: str = SECRETS[2], timed: bool = True) -> dict:
    row = {"role": "assistant", "event_name": "message.assistant", "is_thread": side,
           "transcript_surface": "side_chat" if side else "main_chat", "display_text": SECRETS[0], "session_id": chat}
    if timed:
        row["occurred_at_ms"] = 6000
    return {"type": "event", "event": "message.assistant", "payload": row}


def changed(chat: str = SECRETS[2], change: object = "updated") -> dict:
    return {"type": "event", "event": "sessions.updated", "payload": {
        "change": change, "session_id": chat, "updated_at_ms": 7, "session": {"title": SECRETS[1], "id": chat}}}


class Clock:
    def __init__(self) -> None:
        self.at = 100.0

    def __call__(self) -> float:
        return self.at


class NothingLeaksTest(unittest.TestCase):
    def free_of_secrets(self, line: str) -> None:
        for secret in SECRETS:
            self.assertNotIn(secret, line)
            for part in secret.split():
                if len(part) > 3:
                    self.assertNotIn(part, line)

    def test_a_word_is_a_keyword_or_nothing(self) -> None:
        self.assertEqual(chat_shapes.word("side_chat"), "side_chat")
        self.assertEqual(chat_shapes.word(True), "True")
        self.assertEqual(chat_shapes.word(None), "-")
        for phrase in ("dos palabras", "x" * 41, "", 12, ["a"], {"a": 1}, "línea\nnueva", "con,coma"):
            self.assertEqual(chat_shapes.word(phrase), "?")

    def test_field_names_only_and_never_a_strange_key(self) -> None:
        self.assertEqual(chat_shapes.names({"b": SECRETS[0], "a": 1}), ["a", "b"])
        self.assertEqual(chat_shapes.names({SECRETS[0]: 1}), ["?"])
        self.assertEqual(chat_shapes.names("texto"), [])
        self.assertEqual(len(chat_shapes.names({f"k{n}": n for n in range(90)})), chat_shapes.MAX_FIELDS)

    def test_the_shape_of_a_message_says_nothing_of_what_it_says(self) -> None:
        line = chat_shapes.shape(user_row())
        self.free_of_secrets(line)
        for told in ("thread=True", "surface=side_chat", "role=user", "time=yes", "chat_id=yes", "app=hatch-web",
                     "device_id=yes", "kind=message", "display_text", "client_app_id"):
            self.assertIn(told, line)

    def test_a_phrase_where_a_keyword_was_expected_is_not_written(self) -> None:
        line = chat_shapes.shape(user_row(app=SECRETS[0], role=SECRETS[1], transcript_surface=SECRETS[0]))
        self.free_of_secrets(line)
        self.assertIn("app=?", line)
        self.assertIn("surface=?", line)

    def test_a_changed_side_chat_gives_no_title_and_no_id(self) -> None:
        line = chat_shapes.session_shape(changed(change=SECRETS[1]))
        self.free_of_secrets(line)
        self.assertIn("change=?", line)
        self.assertIn("session=id,title", line)
        self.assertIn("change=updated", chat_shapes.session_shape(changed()))

    def test_odd_events_do_not_break_it(self) -> None:
        for odd in (None, 7, "x", {}, {"payload": 3}, {"payload": {"payload": 3, "chat_context": 4}}):
            self.assertIsInstance(chat_shapes.shape(odd), str)
            self.assertIsInstance(chat_shapes.session_shape(odd), str)
            self.assertEqual(chat_shapes.chat_id(odd), "")


class SideChatsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = Clock()
        self.chats = chat_shapes.SideChats(self.clock)

    def test_the_main_chat_is_not_a_side_chat(self) -> None:
        self.assertIsNone(self.chats.take(user_row(side=False)))
        self.assertIsNone(self.chats.take(muse_row(side=False)))
        self.assertIsNone(self.chats.latest())
        for odd in (None, 3, {"event": "x"}, {"event": "x", "payload": "y"}):
            self.assertIsNone(self.chats.take(odd))

    def test_a_side_chat_is_named_by_order_never_by_its_id(self) -> None:
        first = self.chats.take(changed("uno-secreto"))
        second = self.chats.take(user_row(chat="dos-secreto"))
        self.assertIn("#1", first)
        self.assertIn("#2", second)
        for line in (first, second):
            self.assertNotIn("secreto", line)
            for secret in SECRETS:
                self.assertNotIn(secret, line)
        self.assertEqual(self.chats.latest(), ("dos-secreto", "#2"))
        self.chats.take(muse_row(chat="uno-secreto"))               # vuelve a moverse el primero
        self.assertEqual(self.chats.latest(), ("uno-secreto", "#1"))

    def test_each_shape_is_told_once(self) -> None:
        self.assertIsNotNone(self.chats.take(user_row()))
        self.assertIsNone(self.chats.take(user_row(text="otra cosa")))    # misma forma: no se repite
        self.assertIsNotNone(self.chats.take(user_row(app=None)))          # otra forma: sí

    def test_an_old_side_chat_is_not_where_the_talk_is(self) -> None:
        self.chats.take(changed())
        self.clock.at += chat_shapes.KNOWN_S + 1
        self.assertIsNone(self.chats.latest())

    def test_it_keeps_a_few(self) -> None:
        for number in range(chat_shapes.MAX_CHATS + 5):
            self.chats.take(changed(f"chat-{number}"))
        self.assertEqual(len(self.chats._seen), chat_shapes.MAX_CHATS)
        self.assertEqual(self.chats.latest()[0], f"chat-{chat_shapes.MAX_CHATS + 4}")

    def test_an_event_without_a_chat_id_is_told_without_a_number(self) -> None:
        self.assertIn("#?", self.chats.take(user_row(chat="")))
        self.assertIsNone(self.chats.latest())


if __name__ == "__main__":
    unittest.main()
