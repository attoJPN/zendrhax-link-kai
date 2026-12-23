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

class SwitchCommandTest(unittest.TestCase):
    """La orden hablada de cambiar de chat: solo frases enteras y sin ambigüedad."""

    CHATS = [{"id": "a1", "title": "Steam Game Buddy"},
             {"id": "b2", "title": "株式投資"},
             {"id": "c3", "title": "株式メモ"}]

    def test_japanese_phrases(self) -> None:
        say = chat_shapes.switch_command
        self.assertEqual(say("Steam Game Buddyに切り替えて", self.CHATS), "a1")
        self.assertEqual(say("Steam Game Buddyチャットに切り替えてください。", self.CHATS), "a1")
        self.assertEqual(say("株式投資に切り替えて", self.CHATS), "b2")
        self.assertEqual(say("メインチャットに切り替えて", self.CHATS), "")
        self.assertEqual(say("メインに切り替えて", self.CHATS), "")

    def test_english_and_spanish_phrases(self) -> None:
        say = chat_shapes.switch_command
        self.assertEqual(say("switch to Steam Game Buddy", self.CHATS), "a1")
        self.assertEqual(say("Switch to the main chat.", self.CHATS), "")
        self.assertEqual(say("cambia al chat principal", self.CHATS), "")

    def test_ambiguous_or_unknown_does_nothing(self) -> None:
        say = chat_shapes.switch_command
        self.assertIsNone(say("株式に切り替えて", self.CHATS))       # dos posibles
        self.assertIsNone(say("存在しないに切り替えて", self.CHATS))
        self.assertIsNone(say("切り替えて", self.CHATS))

    def test_conversation_does_not_trigger(self) -> None:
        say = chat_shapes.switch_command
        self.assertIsNone(say("今日は株式投資に切り替えてほしい", self.CHATS))
        self.assertIsNone(say("株式投資の話をしよう", self.CHATS))
        self.assertIsNone(say(None, self.CHATS))


class AliasDictionaryTest(unittest.TestCase):
    CHATS = [{"id": "a1", "title": "Steam Game Buddy"},
             {"id": "b2", "title": "株式投資"},
             {"id": "c3", "title": "株式投資の自動売買シミュレーション"}]
    ALIASES = {"Steam Game Buddy": ["ゲームバディ"],
               "株式投資": ["株"],
               "株式投資の自動売買シミュレーション": ["株", "自動売買"]}

    def test_alias_matches(self) -> None:
        say = chat_shapes.switch_command
        self.assertEqual(say("ゲームバディに切り替えて", self.CHATS, self.ALIASES), "a1")
        self.assertEqual(say("自動売買に切り替えて", self.CHATS, self.ALIASES), "c3")

    def test_ambiguous_alias_does_nothing(self) -> None:
        self.assertIsNone(chat_shapes.switch_command("株に切り替えて", self.CHATS, self.ALIASES))

    def test_broken_alias_file_is_empty(self) -> None:
        self.assertEqual(chat_shapes.load_aliases("/nonexistent/chat-aliases.json"), {})
        self.assertEqual(chat_shapes.load_aliases(None), {})


class AliasAppendTest(unittest.TestCase):
    """辞書への自動追記: 既存の別名は守り、壊れたファイルは上書きしない。"""

    def setUp(self) -> None:
        import json
        self.json = json
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.user = Path(self.dir.name) / "chat-aliases.json"
        self.seed = Path(self.dir.name) / "chat-aliases.example.json"
        self.seed.write_text(json.dumps({
            "Steam Game Buddy": {"id": "a1", "aliases": ["ゲームバディ"]},
            "株式投資": {"id": "b2", "aliases": ["株"]},
        }, ensure_ascii=False), encoding="utf-8")

    def read_user(self) -> dict:
        return self.json.loads(self.user.read_text(encoding="utf-8"))

    def test_seed_from_example_then_append_missing(self) -> None:
        changed = chat_shapes.append_alias_chats(self.user, self.seed, [
            {"id": "a1", "title": "Steam Game Buddy"},
            {"id": "z9", "title": "Music Chat"},
            {"id": "y8", "title": "新しいチャット"},
            {"id": "", "title": "idなし"},
            {"id": "x7", "title": ""},
        ])
        self.assertEqual(changed, 2)
        raw = self.read_user()
        self.assertEqual(raw["Steam Game Buddy"]["aliases"], ["ゲームバディ"])  # 略称は守る
        self.assertEqual(raw["株式投資"]["aliases"], ["株"])                    # シードから複製
        self.assertEqual(raw["Music Chat"], {"id": "z9", "aliases": ["ミュージック チャット"]})
        self.assertEqual(raw["新しいチャット"], {"id": "y8", "aliases": []})
        # 二度目は変更なしで内容も安定する
        before = self.user.read_text(encoding="utf-8")
        self.assertEqual(chat_shapes.append_alias_chats(
            self.user, self.seed, [{"id": "z9", "title": "Music Chat"}]), 0)
        self.assertEqual(self.user.read_text(encoding="utf-8"), before)

    def test_preserve_existing_and_fill_missing_id(self) -> None:
        self.user.write_text(self.json.dumps({
            "株式投資": {"aliases": ["株", "かぶ"]},
            "生成AI": ["生成エーアイ"],
            "別id": {"id": "other", "aliases": ["べつ"]},
        }, ensure_ascii=False), encoding="utf-8")
        changed = chat_shapes.append_alias_chats(self.user, self.seed, [
            {"id": "b2", "title": "株式投資"},
            {"id": "g1", "title": "生成AI"},
            {"id": "n1", "title": "別id"},
        ])
        self.assertEqual(changed, 2)
        raw = self.read_user()
        self.assertEqual(raw["株式投資"], {"aliases": ["株", "かぶ"], "id": "b2"})
        self.assertEqual(raw["生成AI"], {"id": "g1", "aliases": ["生成エーアイ"]})
        self.assertEqual(raw["別id"]["id"], "other")     # 別 id の項目は触らない
        self.assertNotIn("Steam Game Buddy", raw)        # ユーザー辞書がある時はシードで埋めない

    def test_broken_user_file_is_not_clobbered(self) -> None:
        self.user.write_text("{壊れた", encoding="utf-8")
        self.assertIsNone(chat_shapes.append_alias_chats(
            self.user, self.seed, [{"id": "z9", "title": "Music Chat"}]))
        self.assertEqual(self.user.read_text(encoding="utf-8"), "{壊れた")

    def test_hidden_is_skipped_everywhere(self) -> None:
        self.user.write_text(self.json.dumps({
            "内緒": {"id": "h1", "aliases": ["ないしょ"], "hidden": True},
            "株式投資": {"id": "b2", "aliases": ["株"]},
        }, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(chat_shapes.load_aliases(self.user), {"株式投資": ["株"]})
        self.assertEqual(chat_shapes.load_alias_chats(self.user),
                         [{"id": "b2", "title": "株式投資"}])
        ids, titles = chat_shapes.hidden_alias_keys(self.user, self.seed)
        self.assertEqual((ids, titles), ({"h1"}, {"内緒"}))
        # hidden な id/タイトルは自動追記で戻らない (別タイトルでも id で止まる)
        changed = chat_shapes.append_alias_chats(self.user, self.seed, [
            {"id": "h1", "title": "内緒"},
            {"id": "h1", "title": "改名後"},
            {"id": "h2", "title": "内緒"},
        ])
        self.assertEqual(changed, 0)
        self.assertEqual(set(self.read_user()), {"内緒", "株式投資"})


class ChatHiddenToggleTest(unittest.TestCase):
    """設定画面チェックリスト: hidden 含む全一覧と、別名を守る付け外し。"""

    def setUp(self) -> None:
        import json
        self.json = json
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.user = Path(self.dir.name) / "chat-aliases.json"
        self.seed = Path(self.dir.name) / "chat-aliases.example.json"
        self.seed.write_text(json.dumps({
            "Steam Game Buddy": {"id": "a1", "aliases": ["ゲームバディ"]},
            "内緒": {"id": "h1", "aliases": ["ないしょ"], "hidden": True},
        }, ensure_ascii=False), encoding="utf-8")

    def read_user(self) -> dict:
        return self.json.loads(self.user.read_text(encoding="utf-8"))

    def test_all_chats_include_hidden_and_listing(self) -> None:
        chats = chat_shapes.all_alias_chats(self.user, self.seed, [
            {"id": "a1", "title": "Steam Game Buddy"},
            {"id": "z9", "title": "Music Chat"},
        ])
        self.assertEqual(chats, [
            {"id": "a1", "title": "Steam Game Buddy", "hidden": False},
            {"id": "h1", "title": "内緒", "hidden": True},
            {"id": "z9", "title": "Music Chat", "hidden": False},
        ])

    def test_toggle_preserves_aliases_and_unhide(self) -> None:
        # ユーザー辞書が無ければシードから作ってから変更する
        self.assertTrue(chat_shapes.set_chat_hidden(
            self.user, self.seed, "a1", "Steam Game Buddy", True))
        raw = self.read_user()
        self.assertEqual(raw["Steam Game Buddy"],
                         {"id": "a1", "aliases": ["ゲームバディ"], "hidden": True})
        self.assertEqual(raw["内緒"]["hidden"], True)   # 他項目はそのまま
        # 外すと hidden キー自体が消え、別名は残る
        self.assertTrue(chat_shapes.set_chat_hidden(
            self.user, self.seed, "h1", "内緒", False))
        self.assertEqual(self.read_user()["内緒"],
                         {"id": "h1", "aliases": ["ないしょ"]})
        # メニュー側の一覧にも戻る
        self.assertIn({"id": "h1", "title": "内緒"},
                      chat_shapes.load_alias_chats(self.user))

    def test_toggle_creates_missing_entry(self) -> None:
        self.assertTrue(chat_shapes.set_chat_hidden(
            self.user, self.seed, "z9", "Music Chat", True))
        self.assertEqual(self.read_user()["Music Chat"],
                         {"id": "z9", "aliases": ["ミュージック チャット"],
                          "hidden": True})

    def test_broken_user_file_refused(self) -> None:
        self.user.write_text("{壊れた", encoding="utf-8")
        self.assertFalse(chat_shapes.set_chat_hidden(
            self.user, self.seed, "a1", "Steam Game Buddy", True))
        self.assertEqual(self.user.read_text(encoding="utf-8"), "{壊れた")
        # bool でない hidden や空の id/title も拒否
        self.assertFalse(chat_shapes.set_chat_hidden(
            self.user, self.seed, "a1", "Steam Game Buddy", "yes"))
        self.assertFalse(chat_shapes.set_chat_hidden(
            self.user, self.seed, "", "Steam Game Buddy", True))

    def test_all_hidden_does_not_fall_back_to_seed(self) -> None:
        # 全項目を隠すと一覧・別名は空。その空を「辞書が無い」と誤認して
        # シードへ戻すと、隠した全チャットがメニューに復活してしまう。
        self.user.write_text(self.json.dumps({
            "Steam Game Buddy": {"id": "a1", "aliases": ["ゲームバディ"],
                                 "hidden": True},
            "内緒": {"id": "h1", "aliases": ["ないしょ"], "hidden": True},
        }, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(chat_shapes.alias_chats(self.user, self.seed), [])
        self.assertEqual(chat_shapes.aliases_for(self.user, self.seed), {})

    def test_missing_user_file_uses_seed(self) -> None:
        self.assertEqual(chat_shapes.alias_chats(self.user, self.seed),
                         [{"id": "a1", "title": "Steam Game Buddy"}])
        self.assertEqual(chat_shapes.aliases_for(self.user, self.seed),
                         {"Steam Game Buddy": ["ゲームバディ"]})

    def test_seed_hidden_can_be_unhidden_from_settings(self) -> None:
        # シードで事前非表示の項目も、設定で表示に戻せば出る
        # (ユーザー辞書に項目ができたらそちらが優先)。
        self.assertTrue(chat_shapes.set_chat_hidden(
            self.user, self.seed, "h1", "内緒", False))
        ids, titles = chat_shapes.hidden_alias_keys(self.user, self.seed)
        self.assertEqual((ids, titles), (set(), set()))
        self.assertIn({"id": "h1", "title": "内緒"},
                      chat_shapes.alias_chats(self.user, self.seed))
