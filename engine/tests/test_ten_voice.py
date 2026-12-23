"""ten_voice: 文分割、キュー破棄 (バージイン)、TTS失敗時の継続、登録設定
(プロバイダ3種の合成・検証・キー非露出)。ネットワークは使わない (urllib をモック)。"""

from __future__ import annotations

import ast
import io
import json
import threading
import time
import unittest
import urllib.error
from unittest import mock

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))     # también lanzadas desde la raíz del repo

from musewin import ten_voice as tv
from musewin.ten_voice import (ReplySpeaker, SentenceSplitter, TenVoice, TtsConfig, TtsConfigError,
                               clean_for_speech, create, effective_config, env_enabled, failure_kind,
                               from_env, list_voices, make_synth, parse_config, wanted)


def wait_until(predicate, timeout_s: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


class SplitterTest(unittest.TestCase):
    def test_splits_on_sentence_ends_and_newlines(self):
        splitter = SentenceSplitter()
        self.assertEqual(splitter.feed("こんにちは。元気？"), ["こんにちは。", "元気？"])
        self.assertEqual(splitter.feed("うん\n次だよ"), ["うん"])
        self.assertEqual(splitter.flush(), ["次だよ"])

    def test_waits_for_incomplete_sentence(self):
        splitter = SentenceSplitter()
        self.assertEqual(splitter.feed("まだ途中"), [])
        self.assertEqual(splitter.feed("だよ。"), ["まだ途中だよ。"])

    def test_closing_bracket_stays_with_sentence(self):
        splitter = SentenceSplitter()
        self.assertEqual(splitter.feed("「行くよ。」と言った。"), ["「行くよ。」", "と言った。"])

    def test_long_sentence_splits_at_soft_break(self):
        splitter = SentenceSplitter(max_chars=20)
        out = splitter.feed("あ" * 15 + "、" + "い" * 15 + "。")
        self.assertEqual(out, ["あ" * 15 + "、", "い" * 15 + "。"])

    def test_very_long_sentence_is_hard_split(self):
        splitter = SentenceSplitter(max_chars=10)
        out = splitter.feed("あ" * 25)
        self.assertTrue(all(len(s) <= 10 for s in out))
        self.assertEqual("".join(out) + "".join(splitter.flush()), "あ" * 25)

    def test_clean_for_speech(self):
        text = "**大事**だよ。[リンク](https://example.com) と `code`。\n```\nprint(1)\n```"
        cleaned = clean_for_speech(text)
        self.assertIn("大事だよ。", cleaned)
        self.assertIn("リンク", cleaned)
        self.assertNotIn("example.com", cleaned)
        self.assertNotIn("print", cleaned)


class TenVoiceTest(unittest.TestCase):
    def make(self, synth, play):
        voice = TenVoice(synth, play)
        self.addCleanup(voice.close)
        return voice

    def test_sentences_synthesized_and_played_in_order(self):
        played = []
        voice = self.make(lambda text: text.encode(), lambda audio, stop: played.append(audio.decode()))
        voice.feed("一文目。二文目！")
        self.assertTrue(wait_until(lambda: played == ["一文目。", "二文目！"]))

    def test_flush_reads_the_rest(self):
        played = []
        voice = self.make(lambda text: text.encode(), lambda audio, stop: played.append(audio.decode()))
        voice.feed("句点なしの最後")
        voice.flush()
        self.assertTrue(wait_until(lambda: played == ["句点なしの最後"]))

    def test_clear_drops_queued_and_stops_current(self):
        started, stopped = threading.Event(), threading.Event()
        played = []

        def play(audio, stop):
            played.append(audio.decode())
            started.set()
            if stop.wait(5):
                stopped.set()

        voice = self.make(lambda text: text.encode(), play)
        voice.feed("一文目。二文目。三文目。")
        self.assertTrue(started.wait(5))
        voice.clear()
        self.assertTrue(stopped.wait(5))                       # 再生中も止まる
        time.sleep(0.2)
        self.assertEqual(played, ["一文目。"])                  # 未再生は破棄される
        voice.feed("新しい文。")                                # clear 後はまた読める
        self.assertTrue(wait_until(lambda: played[-1] == "新しい文。"))

    def test_tts_failure_skips_sentence_and_continues(self):
        played = []

        def synth(text):
            if "失敗" in text:
                raise OSError("tts is down")
            return text.encode()

        voice = self.make(synth, lambda audio, stop: played.append(audio.decode()))
        voice.feed("失敗する文。次の文。")
        self.assertTrue(wait_until(lambda: played == ["次の文。"]))

    def test_playback_failure_continues(self):
        played = []

        def play(audio, stop):
            if audio.decode() == "一文目。":
                raise RuntimeError("no speakers")
            played.append(audio.decode())

        voice = self.make(lambda text: text.encode(), play)
        voice.feed("一文目。二文目。")
        self.assertTrue(wait_until(lambda: played == ["二文目。"]))


class ReplySpeakerTest(unittest.TestCase):
    def test_only_the_new_suffix_is_read(self):
        played = []
        voice = TenVoice(lambda text: text.encode(), lambda audio, stop: played.append(audio.decode()))
        self.addCleanup(voice.close)
        speaker = ReplySpeaker(voice)
        speaker.take({"id": "m1", "text": "こんにちは。", "done": False})
        speaker.take({"id": "m1", "text": "こんにちは。元気だよ。", "done": False})
        speaker.take({"id": "m1", "text": "こんにちは。元気だよ。", "done": True})
        self.assertTrue(wait_until(lambda: played == ["こんにちは。", "元気だよ。"]))

    def test_shrunk_text_is_given_up(self):
        played = []
        voice = TenVoice(lambda text: text.encode(), lambda audio, stop: played.append(audio.decode()))
        self.addCleanup(voice.close)
        speaker = ReplySpeaker(voice)
        speaker.take({"id": "m1", "text": "長い返答だよ。", "done": False})
        speaker.take({"id": "m1", "text": "短い", "done": False})
        speaker.take({"id": "m1", "text": "短いけど続き。", "done": True})
        self.assertTrue(wait_until(lambda: played == ["長い返答だよ。"]))
        time.sleep(0.2)
        self.assertEqual(played, ["長い返答だよ。"])


class FromEnvTest(unittest.TestCase):
    def test_off_by_default(self):
        self.assertIsNone(from_env({}))
        self.assertIsNone(from_env({"MUSEWIN_TEN_VOICE": "0"}))

    def test_ten_voice_env_alone_does_not_create(self):
        # 未登録では MUSEWIN_TEN_VOICE=1 単独で勝手な送信先を作らない。
        self.assertIsNone(from_env({"MUSEWIN_TEN_VOICE": "1"}))
        self.assertIsNone(create(env={}))
        self.assertIsNone(create(env={"MUSEWIN_TTS_SPEED": "1.5"}))   # 送信先が決まらない

    def test_on_with_registered_config(self):
        config = parse_config({"provider": "openai", "url": "http://127.0.0.1:8080/v1",
                               "model": "irodori-tts-v5-pdd4", "voice": "muse"})
        voice = from_env({"MUSEWIN_TEN_VOICE": "1"}, config)
        self.assertIsNotNone(voice)
        voice.close()

    def test_on_with_env_provider_or_url(self):
        for env in ({"MUSEWIN_TEN_VOICE": "1", "MUSEWIN_TTS_PROVIDER": "voicevox",
                     "MUSEWIN_TTS_VOICE_ID": "3"},
                    {"MUSEWIN_TEN_VOICE": "1",
                     "MUSEWIN_TTS_URL": "https://tts.example.com"}):
            voice = from_env(env)
            self.assertIsNotNone(voice, env)
            voice.close()

    def test_env_enabled(self):
        self.assertFalse(env_enabled({}))
        self.assertFalse(env_enabled({"MUSEWIN_TEN_VOICE": "0"}))
        self.assertFalse(env_enabled({"MUSEWIN_TEN_VOICE": ""}))
        for value in ("1", "true", "yes"):
            self.assertTrue(env_enabled({"MUSEWIN_TEN_VOICE": value}))

    def test_create_ignores_the_switch_but_needs_registration(self):
        # app トグル用: スイッチの判断は呼び出し側。ただし未登録では作らない。
        config = parse_config({"provider": "voicevox", "url": "http://127.0.0.1:50021",
                               "voice": "3"})
        voice = create(config, env={})
        self.assertIsNotNone(voice)
        voice.close()
        self.assertIsNone(create(None, env={}))


class WantedTest(unittest.TestCase):
    """ten_voice_set の有効条件: app トグルと環境変数の OR (既定は両方 OFF)。"""

    def test_or_table(self):
        self.assertFalse(wanted(False, False))      # 既定 OFF
        self.assertTrue(wanted(True, False))        # app トグルで有効化
        self.assertTrue(wanted(False, True))        # 環境変数は従来通り有効 (明示 OFF でも止まらない)
        self.assertTrue(wanted(True, True))


class FakeResponse:
    def __init__(self, body: bytes):
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self._body


def recording_urlopen(responses):
    """urlopen の代わり: リクエストを記録し、responses を順に返す (例外なら投げる)。"""
    requests = []
    queue = list(responses)

    def fake(request, timeout=None):
        requests.append(request)
        outcome = queue.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return FakeResponse(outcome)

    return requests, fake


class ProviderSynthTest(unittest.TestCase):
    def test_openai_speech_with_and_without_v1(self):
        for base in ("https://api.openai.com/v1", "https://api.openai.com", "http://127.0.0.1:8080/v1/"):
            requests, fake = recording_urlopen([b"mp3-bytes"])
            synth = tv.openai_synth(base, "tts-1", "alloy", "sk-test", 1.25)
            with mock.patch.object(tv.urllib.request, "urlopen", fake):
                self.assertEqual(synth("こんにちは"), b"mp3-bytes")
            request = requests[0]
            self.assertTrue(request.full_url.endswith("/v1/audio/speech"), request.full_url)
            payload = json.loads(request.data)
            self.assertEqual(payload, {"model": "tts-1", "input": "こんにちは", "voice": "alloy",
                                       "response_format": "mp3", "speed": 1.25})
            self.assertEqual(request.headers.get("Authorization"), "Bearer sk-test")

    def test_openai_instructions_only_when_set(self):
        # irodori-cpu serve の Style / gpt-4o-mini-tts の instructions 両対応。
        requests, fake = recording_urlopen([b"mp3"])
        synth = tv.openai_synth("http://127.0.0.1:8080/v1", "irodori-tts-v5-pdd4", "muse", "",
                                1.0, instructions="明るく元気に")
        with mock.patch.object(tv.urllib.request, "urlopen", fake):
            synth("やっほー")
        self.assertEqual(json.loads(requests[0].data)["instructions"], "明るく元気に")
        self.assertNotIn("Authorization", requests[0].headers)      # キー無しローカルはヘッダ無し

    def test_voicevox_query_then_synthesis(self):
        query = json.dumps({"accent_phrases": [], "speedScale": 1.0}).encode()
        requests, fake = recording_urlopen([query, b"RIFFwav"])
        synth = tv.voicevox_synth("http://127.0.0.1:50021", "3", 1.5)
        with mock.patch.object(tv.urllib.request, "urlopen", fake):
            self.assertEqual(synth("ずんだもんなのだ"), b"RIFFwav")
        self.assertIn("/audio_query?", requests[0].full_url)
        self.assertIn("speaker=3", requests[0].full_url)
        self.assertEqual(requests[0].method, "POST")
        self.assertIn("/synthesis?speaker=3", requests[1].full_url)
        self.assertEqual(json.loads(requests[1].data)["speedScale"], 1.5)

    def test_minimax_v1_normalization_and_no_key_header(self):
        body = json.dumps({"data": {"audio": b"mp3".hex()},
                           "base_resp": {"status_code": 0}}).encode()
        requests, fake = recording_urlopen([body, body])
        for base in ("https://tts.example.com", "https://api.minimax.io/v1"):
            synth = tv.minimax_synth(base, "speech-2.8-hd", "", "")
            with mock.patch.object(tv.urllib.request, "urlopen", fake):
                self.assertEqual(synth("hello"), b"mp3")
        self.assertEqual(requests[0].full_url, "https://tts.example.com/v1/t2a_v2")
        self.assertEqual(requests[1].full_url, "https://api.minimax.io/v1/t2a_v2")
        self.assertNotIn("Authorization", requests[0].headers)   # キー無しはヘッダ無し

    def test_failure_kinds(self):
        http401 = urllib.error.HTTPError("http://x", 401, "no", {}, io.BytesIO())
        _requests, fake = recording_urlopen([http401])
        synth = tv.openai_synth("https://api.openai.com/v1", "tts-1", "alloy", "bad")
        with mock.patch.object(tv.urllib.request, "urlopen", fake):
            with self.assertRaises(tv.TtsError) as caught:
                synth("hi")
        self.assertEqual(caught.exception.kind, "auth")
        _requests, fake = recording_urlopen([urllib.error.URLError("refused")])
        with mock.patch.object(tv.urllib.request, "urlopen", fake):
            with self.assertRaises(tv.TtsError) as caught:
                synth("hi")
        self.assertEqual(caught.exception.kind, "unreachable")
        self.assertEqual(failure_kind(ValueError("x")), "bad_response")

    def test_list_voices(self):
        self.assertIn({"id": "alloy", "name": "alloy"},
                      list_voices(TtsConfig(provider="openai", url="https://api.openai.com/v1")))
        # OpenAI 互換サーバー (irodori-cpu serve) は GET /v1/models の
        # data[].voices から登録声名を集める (重複除去、"none" も有効)。
        models = json.dumps({"object": "list", "data": [
            {"id": "irodori-tts-v5-pdd4", "voices": ["none", "ten"]},
            {"id": "other", "voices": ["ten", "muse"]}]}).encode()
        requests, fake = recording_urlopen([models])
        with mock.patch.object(tv.urllib.request, "urlopen", fake):
            voices = list_voices(TtsConfig(provider="openai", url="http://127.0.0.1:8080/v1"))
        self.assertEqual(voices, [{"id": "none", "name": "none"},
                                  {"id": "ten", "name": "ten"},
                                  {"id": "muse", "name": "muse"}])
        self.assertEqual(requests[0].full_url, "http://127.0.0.1:8080/v1/models")
        self.assertEqual(requests[0].method, "GET")
        # 取得失敗・形式不正・voices 空は voices_unavailable (手入力に任せる)。
        failures = [urllib.error.URLError("refused"),
                    json.dumps({"data": [{"id": "m"}]}).encode(),
                    json.dumps({"data": []}).encode(),
                    b"not json"]
        for failure in failures:
            _requests, fake = recording_urlopen([failure])
            with mock.patch.object(tv.urllib.request, "urlopen", fake):
                with self.assertRaises(TtsConfigError) as caught:
                    list_voices(TtsConfig(provider="openai", url="https://tts.example.com"))
            self.assertEqual(caught.exception.problem, "voices_unavailable")
        speakers = json.dumps([{"name": "ずんだもん", "styles": [{"name": "ノーマル", "id": 3},
                                                                {"name": "あまあま", "id": 1}]}]).encode()
        _requests, fake = recording_urlopen([speakers])
        with mock.patch.object(tv.urllib.request, "urlopen", fake):
            voices = list_voices(TtsConfig(provider="voicevox", url="http://127.0.0.1:10101", voice=""))
        self.assertEqual(voices, [{"id": "3", "name": "ずんだもん / ノーマル"},
                                  {"id": "1", "name": "ずんだもん / あまあま"}])
        body = json.dumps({"system_voice": [{"voice_id": "female-shaonv", "voice_name": "少女"}],
                           "voice_cloning": [{"voice_id": "clone1"}]}).encode()
        _requests, fake = recording_urlopen([body])
        with mock.patch.object(tv.urllib.request, "urlopen", fake):
            voices = list_voices(TtsConfig(provider="minimax", url="https://api.minimax.io",
                                           api_key="sk-test"))
        self.assertEqual(voices, [{"id": "female-shaonv", "name": "少女"},
                                  {"id": "clone1", "name": "clone1"}])


class ParseConfigTest(unittest.TestCase):
    def test_unconfigured_has_no_default_destination(self):
        with self.assertRaises(TtsConfigError) as caught:
            parse_config({})
        self.assertEqual(caught.exception.problem, "unconfigured")
        self.assertFalse(TtsConfig().configured)
        self.assertFalse(TtsConfig().public()["configured"])
        self.assertFalse(TtsConfig().public()["registered"])
        # provider 明示ならその方式の公式/既定URL、url 明示なら minimax 互換。
        self.assertEqual(parse_config({"provider": "minimax"}).url, "https://api.minimax.io")
        self.assertEqual(parse_config({"url": "https://tts.example.com"}).provider, "minimax")
        # app 保存・テスト用は URL 必須 (空欄で既定送信先へ送らない)。
        with self.assertRaises(TtsConfigError) as caught:
            parse_config({"provider": "minimax"}, require_url=True)
        self.assertEqual(caught.exception.problem, "url")

    def test_presets_are_public_only(self):
        self.assertEqual(set(tv.PRESETS),
                         {"irodori", "voicevox", "aivis", "openai", "minimax"})

    def test_irodori_preset(self):
        config = parse_config(dict(tv.PRESETS["irodori"], instructions="関西弁で"))
        self.assertEqual((config.provider, config.url, config.model, config.voice),
                         ("openai", "http://127.0.0.1:8080/v1", "irodori-tts-v5-pdd4", "muse"))
        self.assertEqual(tv.PRESETS["irodori"]["launch_command"],
                         'wsl.exe -- bash -lc "exec $HOME/.local/bin/irodori-cpu serve '
                         'irodori-tts-v5-pdd4 --add-voice muse=<voiceファイルのパス>"')
        self.assertEqual(config.instructions, "関西弁で")
        # instructions は openai 互換以外では捨てる
        self.assertEqual(parse_config({"provider": "minimax", "instructions": "x"}).instructions, "")

    def test_validation(self):
        cases = [
            ({"provider": "bogus"}, "provider"),
            ({"url": "ftp://example.com"}, "url"),
            ({"url": "https://user:pass@example.com"}, "url"),       # キー埋め込み禁止
            ({"url": "https://example.com/?key=1"}, "url"),
            ({"provider": "voicevox", "voice": "abc"}, "voice"),
            ({"provider": "voicevox", "voice": ""}, "voice"),
            ({"url": "https://tts.example.com", "speed": 10}, "speed"),
            ({"url": "https://tts.example.com", "speed": "fast"}, "speed"),
            ({"url": "https://tts.example.com", "api_key": 123}, "key"),
        ]
        for raw, problem in cases:
            with self.assertRaises(TtsConfigError) as caught:
                parse_config(raw)
            self.assertEqual(caught.exception.problem, problem, raw)

    def test_key_keep_clear_and_voicevox_keeps_saved_key(self):
        kept = parse_config({"provider": "openai", "api_key": ""}, keep_key="sk-old")
        self.assertEqual(kept.api_key, "sk-old")                     # 空欄 = 既存維持
        cleared = parse_config({"provider": "openai", "clear_key": True}, keep_key="sk-old")
        self.assertEqual(cleared.api_key, "")
        replaced = parse_config({"provider": "openai", "api_key": " sk-new "}, keep_key="sk-old")
        self.assertEqual(replaced.api_key, "sk-new")
        # voicevox はキーを使わないが、切替で保存済みキーを消さない
        voicevox = parse_config({"provider": "voicevox", "voice": "3", "api_key": "sk-x"},
                                keep_key="sk-old")
        self.assertEqual(voicevox.api_key, "sk-old")

    def test_public_never_exposes_key(self):
        config = parse_config({"provider": "openai", "url": "http://example.com/v1",
                               "api_key": "sk-secret"})
        public = config.public(["url"])
        self.assertNotIn("api_key", public)
        self.assertNotIn("sk-secret", json.dumps(public))
        self.assertNotIn("sk-secret", repr(config))
        self.assertTrue(public["key_set"])
        self.assertTrue(public["external"])
        self.assertTrue(public["insecure"])                         # 外部 http は警告対象
        local = parse_config({"provider": "voicevox", "url": "http://127.0.0.1:50021",
                              "voice": "3"}).public()
        self.assertTrue(local["configured"])
        self.assertTrue(local["registered"])
        self.assertFalse(local["external"])
        self.assertFalse(local["insecure"])
        self.assertFalse(local["key_set"])


class EffectiveConfigTest(unittest.TestCase):
    def test_env_overrides_per_field(self):
        base = parse_config({"provider": "openai", "url": "https://api.openai.com/v1",
                             "api_key": "sk-saved"})
        effective, applied = effective_config(base, {"MUSEWIN_TTS_URL": "http://127.0.0.1:8080/v1",
                                                     "MUSEWIN_TTS_VOICE_ID": "muse"})
        self.assertEqual(effective.url, "http://127.0.0.1:8080/v1")
        self.assertEqual(effective.voice, "muse")
        self.assertEqual(effective.api_key, "sk-saved")              # 指定なし項目は登録値のまま
        self.assertEqual(applied, ["url", "voice"])

    def test_invalid_env_override_ignored(self):
        base = parse_config({"provider": "minimax", "url": "https://api.minimax.io"})
        effective, applied = effective_config(base, {"MUSEWIN_TTS_URL": "ftp://bad",
                                                     "MUSEWIN_TTS_SPEED": "1.5"})
        self.assertEqual(effective.url, "https://api.minimax.io")
        self.assertEqual(effective.speed, 1.5)
        self.assertEqual(applied, ["speed"])

    def test_unconfigured_effective_config(self):
        self.assertEqual(effective_config(None, {}), (None, []))
        self.assertEqual(effective_config(None, {"MUSEWIN_TEN_VOICE": "1"}), (None, []))
        self.assertEqual(effective_config(None, {"MUSEWIN_TTS_SPEED": "1.5"}), (None, []))
        effective, applied = effective_config(
            None, {"MUSEWIN_TTS_URL": "https://tts.example.com", "MUSEWIN_TTS_SPEED": "1.5"})
        self.assertEqual((effective.provider, effective.url, effective.speed),
                         ("minimax", "https://tts.example.com", 1.5))
        self.assertEqual(applied, ["url", "speed"])
        effective, applied = effective_config(
            None, {"MUSEWIN_TTS_PROVIDER": "voicevox", "MUSEWIN_TTS_VOICE_ID": "3"})
        self.assertEqual((effective.provider, effective.url, effective.voice),
                         ("voicevox", "http://127.0.0.1:50021", "3"))
        self.assertEqual(applied, ["provider", "voice"])

    def test_make_synth_dispatch(self):
        for provider in tv.PROVIDERS:
            config = parse_config({"provider": provider, "voice": "3" if provider == "voicevox" else ""})
            self.assertTrue(callable(make_synth(config)))


class FakeProc:
    def __init__(self, returncode=None):
        self.pid = 4242
        self.returncode = returncode

    def poll(self):
        return self.returncode


class TtsServiceLauncherTest(unittest.TestCase):
    """ローカルサービスの起動: 二重起動しない、外部URLで起動しない、
    停止は自起動のみ、プレースホルダ検出、自動起動条件。"""

    def make(self, probe_results, proc=None, wait_s=0.2):
        self.spawned = []
        self.killed = []
        self.probed = []
        results = list(probe_results)
        calls = {"count": 0}

        def probe(url):
            self.probed.append(url)
            index = min(calls["count"], len(results) - 1)
            calls["count"] += 1
            return results[index]

        def spawn(command, log_path):
            self.spawned.append(command)
            return proc if proc is not None else FakeProc()

        launcher = tv.TtsServiceLauncher(
            _Path("tts-service.log"), probe=probe, spawn=spawn,
            kill=lambda p: self.killed.append(p), wait_s=wait_s, poll_s=0.01)
        return launcher

    def test_loopback_and_placeholder_detection(self):
        for url in ("http://127.0.0.1:8080/v1", "http://localhost:50021",
                    "http://[::1]:10101", "http://127.0.0.2:8080"):
            self.assertTrue(tv.is_loopback_url(url), url)
        for url in ("https://api.openai.com/v1", "http://192.168.1.10:8080",
                    "http://example.com", ""):
            self.assertFalse(tv.is_loopback_url(url), url)
        template = tv.PRESETS["irodori"]["launch_command"]
        self.assertIn("$HOME/.local/bin/irodori-cpu serve irodori-tts-v5-pdd4", template)
        self.assertTrue(tv.launch_placeholder(template))
        self.assertFalse(tv.launch_placeholder(template.replace("<voiceファイルのパス>",
                                                                 "~/ai/muse.voice.gguf")))
        self.assertFalse(tv.launch_placeholder(""))

    def test_auto_launch_condition(self):
        self.assertTrue(tv.should_auto_launch(True, True))
        self.assertFalse(tv.should_auto_launch(True, False))     # 既定OFF
        self.assertFalse(tv.should_auto_launch(False, True))
        self.assertFalse(tv.should_auto_launch(False, False))

    def test_already_responding_is_not_started_twice_nor_stopped(self):
        launcher = self.make([True])
        status = launcher.ensure("wsl.exe -- irodori-cpu serve x", "http://127.0.0.1:8080/v1")
        self.assertEqual((status["state"], status["owned"]), ("ready", False))
        self.assertEqual(self.spawned, [])                      # 二重起動しない
        launcher.stop()
        self.assertEqual(self.killed, [])                       # 既存サービスは止めない

    def test_external_url_never_starts(self):
        launcher = self.make([True])
        status = launcher.ensure("anything", "https://api.openai.com/v1")
        self.assertEqual((status["state"], status["problem"]), ("stopped", "external_url"))
        self.assertEqual(self.spawned, [])
        self.assertEqual(self.probed, [])                       # 外部へ接続もしない
        self.assertTrue(launcher.ensure_for_use("anything", "https://api.openai.com/v1", True))
        self.assertEqual(self.spawned, [])

    def test_placeholder_and_missing_command_do_not_start(self):
        launcher = self.make([False])
        status = launcher.ensure(tv.PRESETS["irodori"]["launch_command"],
                                 "http://127.0.0.1:8080/v1")
        self.assertEqual((status["state"], status["problem"]), ("stopped", "placeholder"))
        status = launcher.ensure("  ", "http://127.0.0.1:8080/v1")
        self.assertEqual(status["problem"], "no_command")
        self.assertEqual(self.spawned, [])

    def test_starts_and_waits_until_responding(self):
        launcher = self.make([False, False, True])
        status = launcher.ensure("wsl.exe -- irodori-cpu serve x", "http://127.0.0.1:8080/v1")
        self.assertEqual((status["state"], status["owned"]), ("ready", True))
        self.assertEqual(len(self.spawned), 1)
        # もう一度 ensure しても二重起動しない
        launcher2_status = launcher.ensure("wsl.exe -- irodori-cpu serve x",
                                           "http://127.0.0.1:8080/v1")
        self.assertEqual(launcher2_status["state"], "ready")
        self.assertEqual(len(self.spawned), 1)

    def test_exited_process_reports_code_and_log(self):
        launcher = self.make([False], proc=FakeProc(returncode=3))
        status = launcher.ensure("bad-command", "http://127.0.0.1:8080/v1")
        self.assertEqual((status["state"], status["problem"], status["exit_code"]),
                         ("exited", "exited", 3))
        self.assertTrue(status["log_path"].endswith("tts-service.log"))

    def test_timeout_keeps_starting_and_stop_kills_only_own(self):
        proc = FakeProc()
        launcher = self.make([False], proc=proc, wait_s=0.05)
        status = launcher.ensure("slow-service", "http://127.0.0.1:8080/v1")
        self.assertEqual((status["state"], status["problem"]), ("starting", "timeout"))
        self.assertTrue(status["owned"])
        status = launcher.stop()
        self.assertEqual(status["state"], "stopped")
        self.assertEqual(self.killed, [proc])                   # 自起動のみ止める
        launcher.stop()
        self.assertEqual(self.killed, [proc])                   # 二度目は触らない

    def test_ensure_for_use_auto_and_manual(self):
        # 自動起動OFF・未起動: 起動しない
        launcher = self.make([False])
        self.assertFalse(launcher.ensure_for_use("svc", "http://127.0.0.1:8080/v1", auto=False))
        self.assertEqual(self.spawned, [])
        # 自動起動ON: 起動して応答待ち
        launcher = self.make([False, False, True])
        self.assertTrue(launcher.ensure_for_use("svc", "http://127.0.0.1:8080/v1", auto=True))
        self.assertEqual(len(self.spawned), 1)
        # 手動起動済み (応答待ち中) は自動起動OFFでも待つ。二重起動はしない
        responding = {"value": False}
        spawned = []
        launcher = tv.TtsServiceLauncher(
            _Path("tts-service.log"), probe=lambda url: responding["value"],
            spawn=lambda command, log_path: spawned.append(command) or FakeProc(),
            kill=lambda p: None, wait_s=0.05, poll_s=0.01)
        status = launcher.ensure("svc", "http://127.0.0.1:8080/v1")
        self.assertEqual((status["state"], status["problem"]), ("starting", "timeout"))
        responding["value"] = True
        self.assertTrue(launcher.ensure_for_use("svc", "http://127.0.0.1:8080/v1", auto=False))
        self.assertEqual(len(spawned), 1)

    def test_log_file_is_truncated(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            path = _Path(directory) / "tts-service.log"
            path.write_bytes(b"x" * 5000)
            tv._prepare_log_file(path, limit=1000)
            self.assertLessEqual(path.stat().st_size, 500)


class ServiceWinWiringTest(unittest.TestCase):
    def test_dataclass_field_does_not_shadow_ten_voice_module(self):
        # WindowsService.ten_voice フィールドが同名モジュールを隠すと、後続の
        # field(default_factory=ten_voice.env_enabled) が Field を掴んで起動時に落ちる
        # (2026-12-20 実機)。service_win は Windows 依存でここでは import できないため AST で見る。
        source = (_Path(__file__).resolve().parents[1] / "musewin" / "service_win.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported = {alias.asname or alias.name
                    for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
                    for alias in node.names}
        service = next(node for node in tree.body
                       if isinstance(node, ast.ClassDef) and node.name == "WindowsService")
        fields = {node.target.id for node in service.body
                  if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)}
        self.assertIn("ten_voice", fields)
        self.assertNotIn("ten_voice", imported)

    def test_launch_command_only_via_app_ops(self):
        # 起動コマンドは app op 経由のみ。Muse 側ツール定義には出さない。
        root = _Path(__file__).resolve().parents[1] / "musewin"
        service = (root / "service_win.py").read_text(encoding="utf-8")
        for op in ("tts_service_start", "tts_service_stop", "tts_service_state"):
            self.assertIn(f'message.get("op") == "{op}"', service)
        for name in ("executor_win.py", "pc_tools.py", "screen.py"):
            path = root / name
            if path.exists():
                self.assertNotIn("tts_service_start", path.read_text(encoding="utf-8"), name)
        # エンジン終了時に自起動分だけ止め、読み上げ前に応答待ちを挟む
        self.assertIn("service.close_tts_service()", service)
        self.assertIn("before_synth=self._wait_tts_service_for_speech", service)
        self.assertIn("tts_launch_command", service)
        self.assertIn("tts_launch_auto", service)

    def test_tts_key_only_saved_sealed_and_never_returned(self):
        source = (_Path(__file__).resolve().parents[1] / "musewin" / "service_win.py").read_text(encoding="utf-8")
        self.assertIn("secret_store.protect(api_key)", source)
        self.assertIn("api_key_sealed", source)
        # 平文キーをファイルや応答に書く形が無いこと
        self.assertNotIn('"api_key": config.api_key', source)
        self.assertNotIn('"api_key": self._tts_config.api_key', source)


    def test_call_end_lets_read_aloud_finish_but_pause_cuts_it(self):
        # 通話終了で読み上げを切らない: _call_ended は flush (一時停止中だけ clear)、
        # call_stop op でも clear しない。次通話開始の clear は残す。
        source = (_Path(__file__).resolve().parents[1] / "musewin" / "service_win.py").read_text(encoding="utf-8")
        ended = source.split("def _call_ended", 1)[1].split("\n    def ", 1)[0]
        self.assertIn("self.ten_voice.flush()", ended)
        self.assertIn("self.pause.active", ended)
        stop = source.split('message.get("op") == "call_stop"', 1)[1].split("elif", 1)[0]
        self.assertNotIn("clear()", stop)
        start = source.split("def call_start", 1)[1].split("\n    async def ", 1)[0]
        self.assertIn("self.ten_voice.clear()", start)


class MicGateTest(unittest.TestCase):
    def test_on_playing_notifies_around_playback(self):
        events = []
        voice = TenVoice(lambda text: b"audio",
                                   play=lambda audio, stop: events.append("play"),
                                   on_playing=lambda playing: events.append(playing))
        try:
            voice.feed("こんにちは。")
            deadline = time.time() + 5
            while events != [True, "play", False] and time.time() < deadline:
                time.sleep(0.01)
            self.assertEqual(events, [True, "play", False])
        finally:
            voice.close()

    def test_gate_only_in_quiet_speaker_call(self):
        # voice_talk は Windows 前提の import を持たない範囲で読めること
        from musewin import voice_talk
        told = []
        talk = voice_talk.Talk(told.append)
        talk.quiet, talk.headphones = True, False
        talk._task = object()  # active 判定用 (done() を持たないので差し替える)
        talk.__class__ = type("T", (voice_talk.Talk,), {"active": property(lambda self: True)})
        talk.gate(True)
        self.assertTrue(talk.switches.capture_off)
        self.assertFalse(talk.switches.mic_off)  # 本人のミュートとは別
        # app のアイコン表示用に gate_off が状態イベントへ出る
        self.assertEqual([event.get("gate_off") for event in told], [True])
        talk.gate(False)
        self.assertEqual([event.get("gate_off") for event in told], [True, False])
        talk.headphones = True
        talk.gate(True)
        self.assertFalse(talk.switches.capture_off)
        talk.headphones, talk.quiet = False, False
        talk.gate(True)
        self.assertFalse(talk.switches.capture_off)

    def test_mic_gate_setting_defaults_on_and_releases_when_off(self):
        # service_win は Windows 依存で import できないため AST/ソースで見る。
        source = (_Path(__file__).resolve().parents[1] / "musewin" / "service_win.py").read_text(encoding="utf-8")
        self.assertIn("_mic_gate: bool = field(default=True", source)
        self.assertIn("self._mic_gate = on is not False", source)
        self.assertIn("if not self._mic_gate:", source)
        self.assertIn('message.get("op") == "mic_gate_set"', source)
        # OFF にした瞬間にゲートを開ける (set_mic_gate 内の gate(False))
        body = source.split("def set_mic_gate", 1)[1].split("\n    def ", 1)[0]
        self.assertIn("self.talk.gate(False)", body)


if __name__ == "__main__":
    unittest.main()
