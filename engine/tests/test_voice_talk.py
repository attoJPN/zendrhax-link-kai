"""La llamada de voz: quién la abre, qué se le cuenta a la app, los silencios y cómo acaba. Con sonido y Muse de
mentira: ninguna prueba abre el micrófono ni llama a nadie."""

from __future__ import annotations

import asyncio
import json
import unittest

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))     # también lanzadas desde la raíz del repo

from musewin import chat_approval, muse_picture, voice_talk
from musewin.quick_chat import OwnerLines
from musewin.voice_talk import Talk


class Working:
    def __init__(self, working: bool) -> None:
        self.working = working


class AudioChunk:
    pcm = b"\0\0"


class ResponseDone:
    pass


class Sound:
    """Micrófono y altavoces de mentira."""

    def __init__(self, switches, fail: Exception | None = None) -> None:
        self.switches, self.closed, self.queued_bytes, self.fail = switches, False, 0, fail

    async def frames(self):
        while True:
            yield b"\1\1"
            await asyncio.sleep(0.01)

    def write(self, pcm: bytes) -> int:
        return 0

    def close(self) -> None:
        self.closed = True


class Session:
    def __init__(self, ready: bool = True) -> None:
        self.ready, self.stopped = ready, False

    async def run(self, stop: asyncio.Event):
        await stop.wait()
        self.stopped = True

    async def wait_transport_ready(self, timeout: float) -> None:
        if not self.ready:
            raise ConnectionError("no transport")


class Call:
    """Una llamada de mentira: contesta, y acaba cuando se le dice o cuando la cancelan."""

    def __init__(self, on_event, ends: str | Exception | None = None, answers: bool = True) -> None:
        self.on_event, self.ends, self.answers = on_event, ends, answers
        self.ready = asyncio.Event()
        self.go = asyncio.Event()
        self.hung_up = False

    async def run(self, source, output, *, realtime_input: bool) -> str:
        try:
            if self.answers:
                self.ready.set()
            if self.ends is None:
                await self.go.wait()
            await asyncio.sleep(0)
            if isinstance(self.ends, Exception):
                raise self.ends
            return self.ends or "remote_end"
        except asyncio.CancelledError:
            self.hung_up = True
            raise


VM = {"vm_id": "vm1", "vm_auth_token": "t"}
PAIRING = {"access_token": "a"}


class TalkTest(unittest.TestCase):
    def setUp(self) -> None:
        self.told: list[dict] = []
        self.sounds: list[Sound] = []
        self.calls: list[Call] = []
        self.sessions: list[Session] = []
        self.headphones: list[bool] = []
        self.now = [100.0]

    def talk(self, *, ends=None, sound_fails: Exception | None = None, ready: bool = True, pairing=PAIRING,
             answers: bool = True) -> Talk:
        def audio(switches):
            if sound_fails is not None:
                raise sound_fails
            self.sounds.append(Sound(switches))
            return self.sounds[-1]

        def connect(vm, saved, node_id):
            self.sessions.append(Session(ready))
            return self.sessions[-1]

        async def fresh(vm, saved):
            return vm

        def call(session, node_id, headphones, on_event):
            self.headphones.append(headphones)
            self.calls.append(Call(on_event, ends, answers))
            return self.calls[-1]

        return Talk(self.told.append, audio=audio, connect=connect, fresh=fresh, call=call, pairing=lambda: pairing,
                    clock=lambda: self.now[0])

    def states(self) -> list[str]:
        return [message["state"] for message in self.told]

    @staticmethod
    async def settle(talk: Talk, until=lambda: False, tries: int = 200) -> None:
        for _ in range(tries):
            if until() or not talk.active:
                return
            await asyncio.sleep(0.01)

    def test_a_call_connects_listens_and_ends_when_the_owner_hangs_up(self) -> None:
        async def run() -> None:
            talk = self.talk()
            self.assertTrue(talk.start(VM, "pc-1"))
            self.assertFalse(talk.start(VM, "pc-1"))        # una a la vez
            await self.settle(talk, lambda: "listening" in self.states())
            self.assertEqual(self.states(), ["connecting", "listening"])
            self.assertTrue(talk.active)
            await talk.stop()
            self.assertFalse(talk.active)
            self.assertEqual(self.told[-1], {"event": "call", "state": "ended", "mic_off": False, "sound_off": False,
                                             "problem": "", "why": "hung_up"})
            self.assertTrue(self.calls[0].hung_up)          # la llamada del SDK avisa a Muse al cancelarse
            self.assertTrue(self.sounds[0].closed)          # y el micrófono se cierra
            self.assertTrue(self.sessions[0].stopped)
            self.assertEqual(talk.state, "")
            await talk.stop()                               # colgar dos veces no hace nada

        asyncio.run(run())

    def test_the_app_is_told_when_muse_speaks_or_works(self) -> None:
        async def run() -> None:
            talk = self.talk()
            talk.start(VM, "pc-1")
            await self.settle(talk, lambda: "listening" in self.states())
            call, sound = self.calls[0], self.sounds[0]
            call.on_event(Working(True))
            await self.settle(talk, lambda: self.states()[-1] == "working")
            call.on_event(AudioChunk())                     # habla mientras trabaja: se dice que habla
            await self.settle(talk, lambda: self.states()[-1] == "speaking")
            self.now[0] += 5
            sound.queued_bytes = 960                        # aún suena lo que quedaba en la cola
            await asyncio.sleep(0.3)
            self.assertEqual(self.states()[-1], "speaking")
            sound.queued_bytes = 0
            await self.settle(talk, lambda: self.states()[-1] == "working")
            call.on_event(Working(False))
            await self.settle(talk, lambda: self.states()[-1] == "listening")
            self.assertEqual(self.states(), ["connecting", "listening", "working", "speaking", "working", "listening"])
            await talk.stop()

        asyncio.run(run())

    def test_muting_reaches_the_sound_and_the_app_and_a_new_call_starts_unmuted(self) -> None:
        async def run() -> None:
            talk = self.talk()
            talk.mute(mic=True)                             # sin llamada: no se cuenta nada
            self.assertEqual(self.told, [])
            talk.start(VM, "pc-1")
            await self.settle(talk, lambda: "listening" in self.states())
            self.assertFalse(self.sounds[0].switches.mic_off)       # cada llamada empieza con voz
            talk.mute(mic=True)
            self.assertTrue(self.sounds[0].switches.mic_off)
            self.assertEqual((self.told[-1]["state"], self.told[-1]["mic_off"], self.told[-1]["sound_off"]),
                             ("listening", True, False))
            talk.mute(sound=True, mic="no")                 # lo que no es sí o no, se ignora
            self.assertEqual((talk.switches.mic_off, talk.switches.sound_off), (True, True))
            talk.mute(mic=False)
            self.assertEqual((talk.switches.mic_off, talk.switches.sound_off), (False, True))
            await talk.stop()

        asyncio.run(run())

    def test_a_muted_microphone_sends_silence_and_muted_speakers_play_silence(self) -> None:
        """Con el adaptador de verdad, sobre un ``LiveAudio`` de mentira: silenciado no sale lo que capta."""
        import types
        from unittest import mock

        from musegadget import voice_audio

        written: list[bytes] = []

        class Fake:
            def __init__(self) -> None:
                pass

            async def frames(self):
                for _ in range(2):
                    yield b"\x05\x06\x07\x08"

            def write(self, pcm: bytes) -> int:
                written.append(pcm)
                return len(pcm)

        async def run() -> None:
            switches = voice_talk.Switches()
            with mock.patch.dict(_sys.modules, {"sounddevice": types.ModuleType("sounddevice")}), \
                    mock.patch.object(voice_audio, "LiveAudio", Fake):
                audio = voice_talk.live_audio(switches)
            self.assertEqual([frame async for frame in audio.frames()], [b"\x05\x06\x07\x08"] * 2)
            switches.mic_off = True
            self.assertEqual([frame async for frame in audio.frames()], [b"\0\0\0\0"] * 2)
            audio.write(b"\x01\x02")
            switches.sound_off = True
            audio.write(b"\x01\x02")
            self.assertEqual(written, [b"\x01\x02", b"\0\0"])

        asyncio.run(run())

    def test_without_the_sound_package_it_says_so(self) -> None:
        from unittest import mock

        with mock.patch.dict(_sys.modules, {"sounddevice": None}):
            with self.assertRaises(voice_talk.Failed) as failed:
                voice_talk.live_audio(voice_talk.Switches())
        self.assertEqual(failed.exception.code, voice_talk.NO_AUDIO)

    def ended(self, **how) -> dict:
        self.told.clear()

        async def run() -> None:
            talk = self.talk(**{key: value for key, value in how.items() if key != "vm"})
            talk.start(how.get("vm", VM), "pc-1")
            await self.settle(talk)
            self.assertFalse(talk.active)

        asyncio.run(run())
        self.assertEqual(self.told[-1]["state"], "ended")
        self.assertEqual(self.states().count("ended"), 1)
        return self.told[-1]

    def test_how_it_ends_and_why_it_could_not_start(self) -> None:
        self.assertEqual((self.ended(ends="idle_timeout")["why"], self.told[-1]["problem"]), ("idle_timeout", ""))
        self.assertTrue(self.sounds[-1].closed)
        self.assertEqual(self.ended(ends=ConnectionError("voice session failed"))["problem"], "offline")
        self.assertEqual(self.ended(ends=OSError("audio device stopped"))["problem"], "microphone")
        self.assertEqual(self.ended(ends=ValueError("raro"))["problem"], "failed")
        self.assertTrue(all(sound.closed for sound in self.sounds))
        before = len(self.sounds)
        self.assertEqual(self.ended(sound_fails=voice_talk.Failed(voice_talk.MICROPHONE))["problem"], "microphone")
        self.assertEqual(self.ended(ready=False)["problem"], "offline")
        self.assertEqual(self.ended(pairing=None)["problem"], "unpaired")
        self.assertEqual(self.ended(pairing={})["problem"], "unpaired")
        self.assertEqual(self.ended(vm=None)["problem"], "offline")       # sin conexión con Muse
        self.assertEqual(len(self.sounds), before)          # ninguna de esas llegó a abrir el micrófono
        self.assertTrue(all(session.stopped for session in self.sessions))

    def test_headphones_let_the_owner_interrupt(self) -> None:
        async def run() -> None:
            for count, headphones in enumerate((False, True), 1):
                talk = self.talk()
                talk.start(VM, "pc-1", headphones)
                await self.settle(talk, lambda: len(self.calls) == count and self.calls[-1].ready.is_set())
                await talk.stop()

        asyncio.run(run())
        self.assertEqual(self.headphones, [False, True])

    def test_the_real_call_is_half_duplex_unless_headphones_and_has_its_limits(self) -> None:
        async def run() -> None:
            session = object()
            for headphones in (False, True):
                made = voice_talk.call(session, "pc-1", headphones, lambda event: None)
                self.assertEqual(made.half_duplex, not headphones)
                self.assertEqual((made.idle_timeout, made.overall_timeout), (voice_talk.IDLE_S, voice_talk.MAX_S))
                self.assertEqual(made.device_id, "pc-1")

        asyncio.run(run())
        self.assertLessEqual(voice_talk.IDLE_S, 120)        # una llamada olvidada no deja el micrófono abierto

    def test_the_call_connection_registers_no_device_and_runs_no_command(self) -> None:
        from unittest import mock

        from musegadget import config, link_client

        made: dict = {}

        class Fake:
            def __init__(self, **options) -> None:
                made.update(options)

        with mock.patch.object(link_client, "LinkSession", Fake), \
                mock.patch.object(config, "pairing_owner", lambda pairing: "dueño"), \
                mock.patch.object(config, "pairing_is", lambda owner: owner == "dueño"):
            voice_talk.connect({"vm_id": "vm1", "vm_auth_token": "t"}, {"noise_host": None}, "pc-1")
            self.assertIs(made["register_device"], False)
            self.assertEqual(made["device"].commands, {})
            self.assertEqual(made["run_command"]("system.run", {"command": "dir"}), {"ok": False, "error": "unsupported command"})
            self.assertTrue(made["owner_guard"]())


class SpokenLinesTest(unittest.TestCase):
    """Lo que el dueño dice en la llamada sale en el chat rápido, y nunca vale como permiso."""

    @staticmethod
    def said(text: str, at_ms: int, message_id: str, device: str = "pc-1", mark: str | None = "app-audio") -> dict:
        context = {"chat_id": "c", "chat_kind": "direct", "device_id": device, "event_kind": "message",
                   "originating_channel": "main", "require_mention": False, "output_modality": "voice"}
        if mark:
            context["device"] = mark
        row = {"role": "user", "event_name": "message.user", "is_thread": False, "transcript_surface": "main_chat",
               "display_text": text, "occurred_at_ms": at_ms, "message_id": message_id, "reply_to_message_id": "",
               "chat_context": context,
               "payload": {"content": text, "role": "user", "metadata": {"client_device_id": device}, "chat_context": context}}
        return {"event": "message.user", "payload": row}

    def test_what_the_owner_says_in_a_call_shows_in_the_quick_chat(self) -> None:
        lines = OwnerLines("pc-1")
        self.assertIsNone(lines.take(self.said("", 1000, "a")))                 # aún sin transcribir
        self.assertEqual(lines.take(self.said(" qué ventanas hay ", 1000, "a")),
                         {"event": "owner_said", "id": "a", "text": "qué ventanas hay", "spoken": True})
        self.assertIsNone(lines.take(self.said("qué ventanas hay", 1000, "a")))        # una vez
        self.assertIsNone(lines.take(self.said("de antes", 2000, "b"), replayed=True))
        self.assertIsNone(lines.take(self.said("escrito en el globo", 3000, "c", mark=None)))   # la app ya lo enseñó
        self.assertIsNone(lines.take(self.said("otro aparato", 4000, "d", device="reloj-1")))

    def test_a_spoken_yes_is_not_the_owner_writing_from_the_muse_app(self) -> None:
        """Los permisos por chat solo valen de ``owner``; lo hablado llega como de este PC."""
        read = chat_approval.read(self.said("sí", 1000, "a"), "pc-1", quiet=True)
        self.assertEqual(read.source, "pc")
        self.assertIsNone(chat_approval.read(self.said("sí", 1000, "a", device="reloj-1"), "pc-1", quiet=True))


class CallClipsTest(unittest.TestCase):
    URL = "/api/gadget/identity/avatar?variant="

    def identity(self, **avatar) -> bytes:
        return json.dumps({"ok": True, "result": {"avatar": {"image": {"light": self.URL + "still"}, **avatar}}}).encode()

    def test_the_call_animations_are_asked_for_with_the_others(self) -> None:
        clips = dict(muse_picture.parse(self.identity(
            video_variants={"connecting": {"light": self.URL + "c"}, "idle": {"light": self.URL + "i"}},
            call_idle_videos={"dark": self.URL + "cd", "light": self.URL + "cl", "dark_display_crop": {"size": 0.5}})).clips)
        self.assertEqual(clips, {"idle": self.URL + "i", "connecting": self.URL + "c", "call_idle": self.URL + "cd"})
        only_light = dict(muse_picture.parse(self.identity(call_idle_videos={"light": self.URL + "cl"})).clips)
        self.assertEqual(only_light, {"call_idle": self.URL + "cl"})
        for odd in (None, [], "x", {"dark": "https://ejemplo.test/v.mp4"}, {"dark": 3}):
            self.assertEqual(muse_picture.parse(self.identity(call_idle_videos=odd)).clips, ())


if __name__ == "__main__":
    unittest.main()
