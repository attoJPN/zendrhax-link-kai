"""通話先サイドチャット選択: SideChats のタイトル一覧、LiveReplies/OwnerLines の
対象切替、voice_talk の thread_id 受け渡し。

musegadget 本体は cryptography 等を要求してこの環境では import できないため、
quick_chat / chat_approval が使う最小限だけをスタブで置き換える。
"""

from __future__ import annotations

import os
import sys
import tempfile
import types
import unittest
from dataclasses import dataclass
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))     # también lanzadas desde la raíz del repo
os.environ.setdefault("MUSEGADGET_STATE_DIR", str(Path(tempfile.mkdtemp(prefix="zl-target-")) / "state"))


def _stub_musegadget() -> None:
    if "musegadget.link_client" in sys.modules:
        return
    package = types.ModuleType("musegadget")
    package.__path__ = []
    link_client = types.ModuleType("musegadget.link_client")
    link_client.check_image = lambda picture, kind: None
    muse_turn = types.ModuleType("musegadget.muse_turn")

    @dataclass
    class Reply:
        message_id: str
        text: str = ""
        streamed: str = ""
        done: bool = False
        bound: bool = False

    def bare(message_id):
        return message_id if isinstance(message_id, str) and message_id else None

    def update(reply, name, payload):
        text, done = reply.text, reply.done
        if name == "delta.text_append" and isinstance(payload.get("text"), str) and not done:
            text += payload["text"]
        if name in ("delta.message_done", "message.assistant"):
            if isinstance(payload.get("display_text"), str):
                text = payload["display_text"]
            done = True
        return Reply(reply.message_id, text, text, done, reply.bound)

    muse_turn.Reply, muse_turn._bare_message_id, muse_turn._update_reply = Reply, bare, update
    muse_turn._final_text = lambda payload, message_id: payload.get("display_text")
    noise = types.ModuleType("musegadget.noise")
    noise.Header = lambda name, value: (name, value)
    tls = types.ModuleType("musegadget.tls")
    tls.distrusted_name = lambda der: None
    # musewin._bootstrap (Windows) は musegadget.config/tls を import し、
    # secret_store.install が config の読み書き関数を差し替える。単独実行でも
    # 落ちないよう、差し替え対象だけを持つ config スタブを用意する。
    config = types.ModuleType("musegadget.config")
    config.sdk_token = lambda directory=None: None
    config.load_json = lambda name, directory=None: None
    config.save_json = lambda name, data, directory=None: None
    config.pairing_is = lambda owner: False
    config.end_rotation = lambda directory=None: None
    config._sync_dir = lambda directory: None
    config.SDK_TOKEN_ENV = "MUSEGADGET_SDK_TOKEN"
    config.SDK_TOKEN_FILE = "sdk-token"
    config.PAIRING_FILE = "pairing.json"
    config._NEXT_PAIRING_FILE = "pairing-next.json"
    config.state_dir = lambda: Path(tempfile.mkdtemp(prefix="zl-target-state-"))
    config.pairing_owner = lambda data: None
    import re
    config._SDK_TOKEN = re.compile(r".*")
    voice_call = types.ModuleType("musegadget.voice_call")
    video_call = types.ModuleType("musegadget.video_call")

    class FakeCall:
        made: list = []

        def __init__(self, session, **kwargs):
            self.kwargs = kwargs
            FakeCall.made.append(kwargs)

    voice_call.VoiceCall = FakeCall
    video_call.VideoCall = FakeCall
    for name, module in (("musegadget", package), ("musegadget.link_client", link_client),
                         ("musegadget.muse_turn", muse_turn), ("musegadget.tls", tls),
                         ("musegadget.voice_call", voice_call), ("musegadget.video_call", video_call),
                         ("musegadget.noise", noise), ("musegadget.config", config)):
        sys.modules.setdefault(name, module)


_stub_musegadget()


def _stub_windows_chain() -> None:
    """chat_approval は approvals 経由で Windows 専用モジュールへ繋がるため、
    ここで使う read() に不要な部分だけをスタブし、実コードを読めるようにする。"""
    import enum
    approvals = types.ModuleType("musewin.approvals")

    class Decision(enum.Enum):
        ALLOW_CHAT = "allow_chat"
        DENY_CHAT = "deny_chat"
        ASKED_CHAT = "asked_chat"
        BUSY_CHAT = "busy_chat"

    approvals.Decision = Decision
    approvals.Request = object
    sys.modules.setdefault("musewin.approvals", approvals)


_stub_windows_chain()

from musewin import chat_shapes, voice_talk  # noqa: E402
from musewin.quick_chat import LiveReplies, OwnerLines  # noqa: E402

SIDE = "side-chat-1"
OTHER = "side-chat-2"


def session_event(chat=SIDE, title="Steam Game Buddy", **session):
    row = {"session_id": chat, "title": title, "is_thread": True, "archived": False}
    row.update(session)
    return {"event": "sessions.updated",
            "payload": {"change": "activity", "session_id": chat, "session": row}}


def delta(text, chat=None, message_id="r1", surface=None):
    payload = {"message_id": message_id, "text": text, "role": "assistant"}
    if chat:
        payload.update(is_thread=True, session_id=chat,
                       transcript_surface=surface or "main_chat")
    return {"event": "delta.text_append", "payload": payload}


def spoken(text, chat=None, message_id="u1", surface="main_chat"):
    context = {"device_id": "pc-1", "event_kind": "message", "device": "app-audio"}
    row = {"role": "user", "is_thread": bool(chat), "transcript_surface": surface,
           "display_text": text, "occurred_at_ms": 5000, "message_id": message_id,
           "chat_context": context,
           "payload": {"content": text, "role": "user", "metadata": {}, "chat_context": context}}
    if chat:
        row["session_id"] = chat
    return {"event": "message.user", "payload": row}


class SideChatsListingTest(unittest.TestCase):
    def test_titles_listed_recent_first_and_archived_hidden(self):
        chats = chat_shapes.SideChats()
        chats.take(session_event())
        chats.take(session_event(OTHER, "別のチャット"))
        self.assertEqual(chats.listing(),
                         [{"id": OTHER, "title": "別のチャット"},
                          {"id": SIDE, "title": "Steam Game Buddy"}])
        chats.take(session_event(archived=True))
        self.assertEqual([c["id"] for c in chats.listing()], [OTHER])

    def test_main_chat_and_titleless_side_chat(self):
        chats = chat_shapes.SideChats()
        chats.take(session_event("main-1", "メイン", is_primary=True, is_thread=False))
        self.assertEqual(chats.listing(), [])
        # イベントだけ先に来たサイドチャットはタイトル無しで載り、後からタイトルが付く
        chats.take({"event": "message.assistant",
                    "payload": {"is_thread": True, "session_id": SIDE, "role": "assistant"}})
        self.assertEqual(chats.listing(), [{"id": SIDE, "title": ""}])
        version = chats.version
        chats.take(session_event())
        self.assertEqual(chats.listing(), [{"id": SIDE, "title": "Steam Game Buddy"}])
        self.assertGreater(chats.version, version)

    def test_title_is_one_bounded_line_and_never_logged(self):
        chats = chat_shapes.SideChats()
        line = chats.take(session_event(title="  長い\nタイトル " + "x" * 200))
        title = chats.listing()[0]["title"]
        self.assertNotIn("\n", title)
        self.assertLessEqual(len(title), 120)
        self.assertNotIn("タイトル", line or "")


class LiveRepliesTargetTest(unittest.TestCase):
    def test_main_by_default_side_when_targeted(self):
        clock = [0.0]
        replies = LiveReplies(lambda: clock[0])
        self.assertEqual(replies.take(delta("メイン"))["text"], "メイン")
        self.assertIsNone(replies.take(delta("サイド", SIDE, "r2")))
        replies.set_target(SIDE)
        clock[0] = 1.0
        self.assertIsNone(replies.take(delta("メイン2", message_id="r3")))
        self.assertIsNone(replies.take(delta("他所", OTHER, "r4")))
        self.assertEqual(replies.take(delta("サイド", SIDE, "r2"))["text"], "サイド")
        clock[0] = 2.0
        self.assertEqual(replies.take(delta("続き", SIDE, "r2", surface="side_chat"))["text"],
                         "サイド続き")
        replies.set_target("")
        clock[0] = 3.0
        self.assertIsNone(replies.take(delta("サイド2", SIDE, "r5")))
        self.assertEqual(replies.take(delta("ただいま", message_id="r6"))["text"], "ただいま")


class OwnerLinesTargetTest(unittest.TestCase):
    def test_spoken_barge_in_follows_target(self):
        lines = OwnerLines("pc-1")
        self.assertTrue(lines.take(spoken("メインで話した"))["spoken"])
        self.assertIsNone(lines.take(spoken("サイドで話した", SIDE, "u2")))
        lines.set_target(SIDE)
        self.assertIsNone(lines.take(spoken("メインで話した2", message_id="u3")))
        self.assertIsNone(lines.take(spoken("他所で話した", OTHER, "u4")))
        got = lines.take(spoken("サイドで話した", SIDE, "u2", surface="side_chat"))
        self.assertEqual((got["text"], got["spoken"]), ("サイドで話した", True))
        lines.set_target("")
        self.assertTrue(lines.take(spoken("戻った", message_id="u5"))["spoken"])


class ThreadIdPlumbingTest(unittest.TestCase):
    def test_call_and_video_call_pass_thread_id(self):
        # 全テスト実行時は本物の musegadget が先に読み込まれている場合があるため、
        # スタブの有無に頼らず VoiceCall/VideoCall 自体を差し替えて記録する。
        made = []

        class RecordingCall:
            def __init__(self, session, **kwargs):
                made.append(kwargs)

        import importlib
        with mock.patch.object(importlib.import_module("musegadget.voice_call"), "VoiceCall", RecordingCall), \
                mock.patch.object(importlib.import_module("musegadget.video_call"), "VideoCall", RecordingCall):
            voice_talk.call(object(), "node", False, lambda event: None, quiet=True, thread_id=SIDE)
            voice_talk.video_call(object(), "node", False, object(), SIDE)
            voice_talk.call(object(), "node", False, lambda event: None)
        self.assertEqual([kwargs.get("thread_id") for kwargs in made], [SIDE, SIDE, None])

    def test_service_wiring(self):
        service = (Path(__file__).resolve().parents[1] / "musewin" / "service_win.py").read_text(encoding="utf-8")
        self.assertIn('message.get("thread_id")', service)
        self.assertIn("service.talk.on_ended = service._call_ended", service)
        self.assertIn("link.send(service.chats_state())", service)
        self.assertIn("subscribe_chat(chat)", service)


if __name__ == "__main__":
    unittest.main()
