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
        self.quiet: list[bool] = []
        self.thread_ids: list[str] = []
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

        def call(session, node_id, headphones, on_event, quiet=False, thread_id=""):
            self.headphones.append(headphones)
            self.quiet.append(quiet)
            self.thread_ids.append(thread_id)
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
            self.assertEqual(self.told[-1], {"event": "call", "state": "ended", "mic_off": False, "gate_off": False,
                                             "sound_off": False, "quiet": False, "problem": "", "why": "hung_up",
                                             "mute_n": 0})
            self.assertTrue(self.calls[0].hung_up)          # la llamada del SDK avisa a Muse al cancelarse
            self.assertTrue(self.sounds[0].closed)          # y el micrófono se cierra
            self.assertTrue(self.sessions[0].stopped)
            self.assertEqual(talk.state, "")
            await talk.stop()                               # colgar dos veces no hace nada

        asyncio.run(run())

    def test_switching_chat_hangs_up_and_calls_again_in_the_other_chat(self) -> None:
        async def run() -> None:
            talk = self.talk()
            ended = []
            talk.on_ended = lambda: ended.append(True)
            talk.start(VM, "pc-1", quiet=True, thread_id="side-1")
            await self.settle(talk, lambda: "listening" in self.states())
            talk.mute(mic=True)
            self.assertTrue(await talk.switch("side-2"))
            await self.settle(talk, lambda: len(self.calls) == 2 and self.states()[-1] == "listening")
            self.assertEqual(self.thread_ids, ["side-1", "side-2"])
            self.assertEqual(self.quiet, [True, True])          # mismo modo
            self.assertTrue(self.calls[0].hung_up)
            self.assertNotIn("ended", self.states())            # para la app es la misma llamada
            self.assertEqual(ended, [])                         # y el objetivo no vuelve al principal
            self.assertTrue(talk.switches.mic_off)              # el silencio del dueño sigue
            self.assertTrue(await talk.switch("side-2"))        # ya está ahí: no se mueve
            self.assertEqual(len(self.calls), 2)
            self.assertTrue(await talk.switch(""))              # y de vuelta al principal
            await self.settle(talk, lambda: len(self.calls) == 3)
            self.assertEqual(self.thread_ids[-1], "")
            await talk.stop()
            self.assertEqual(ended, [True])

        asyncio.run(run())

    def test_hanging_up_while_switching_does_not_resurrect_the_call(self) -> None:
        async def run() -> None:
            talk = self.talk()
            ended = []
            talk.on_ended = lambda: ended.append(True)
            talk.start(VM, "pc-1", thread_id="side-1")
            await self.settle(talk, lambda: "listening" in self.states())
            switching = asyncio.ensure_future(talk.switch("side-2"))
            await asyncio.sleep(0)                              # el cambio está en el hueco
            await talk.stop()
            self.assertFalse(await switching)
            await asyncio.sleep(0.05)
            self.assertFalse(talk.active)
            self.assertEqual(len(self.calls), 1)                # no se volvió a llamar
            self.assertEqual(self.states()[-1], "ended")
            self.assertEqual(ended, [True])

        asyncio.run(run())

    def test_switching_without_a_call_does_nothing(self) -> None:
        async def run() -> None:
            talk = self.talk()
            self.assertFalse(await talk.switch("side-1"))
            self.assertEqual(self.told, [])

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

    def test_a_mute_answers_with_the_number_of_the_request(self) -> None:
        """La app solo enseña «silenciado» con la respuesta a SU petición: el número vuelve en cada estado."""
        async def run() -> None:
            talk = self.talk()
            talk.start(VM, "pc-1")
            await self.settle(talk, lambda: "listening" in self.states())
            self.assertEqual(self.told[-1]["mute_n"], 0)
            talk.mute(True, None, 4)
            self.assertEqual((self.told[-1]["mic_off"], self.told[-1]["mute_n"]), (True, 4))
            talk.mute(None, True)                           # sin número: se queda el último
            self.assertEqual((self.told[-1]["sound_off"], self.told[-1]["mute_n"]), (True, 4))
            talk.mute(False, None, True)                    # un «número» que no lo es
            self.assertEqual((self.told[-1]["mic_off"], self.told[-1]["mute_n"]), (False, 4))
            talk.mute(True, None, 9)
            self.assertEqual(self.told[-1]["mute_n"], 9)
            said = len(self.told)
            talk.tell()                                     # la app pregunta cómo está: se le repite, sin cambiar nada
            self.assertEqual(len(self.told), said + 1)
            self.assertEqual((self.told[-1]["state"], self.told[-1]["mic_off"], self.told[-1]["mute_n"]), ("listening", True, 9))
            await talk.stop()
            said = len(self.told)
            talk.tell()                                     # sin llamada no dice nada
            self.assertEqual(len(self.told), said)
            talk.start(VM, "pc-1")                          # otra llamada: sin silencios y con la cuenta a cero
            await self.settle(talk, lambda: self.states()[-1] == "listening")
            self.assertEqual((self.told[-1]["mic_off"], self.told[-1]["mute_n"]), (False, 0))
            await talk.stop()

        asyncio.run(run())
        self.assertIn('elif message.get("op") == "call_state":\n'
                      '                    if service.talk is not None:\n'
                      '                        loop.call_soon_threadsafe(service.talk.tell)',
                      __import__("pathlib").Path(voice_talk.__file__).with_name("service_win.py").read_text(encoding="utf-8"))
        from pathlib import Path
        service = Path(voice_talk.__file__).with_name("service_win.py").read_text(encoding="utf-8")
        self.assertIn('service.talk.mute, message.get("mic_off"), message.get("sound_off"),\n'
                      '                                                  message.get("n"))', service)

    def test_the_pause_refuses_a_call_and_says_why(self) -> None:
        async def run() -> None:
            talk = self.talk()
            talk.refuse(voice_talk.PAUSED, quiet=True)
            self.assertFalse(talk.active)
            self.assertEqual((self.told[-1]["state"], self.told[-1]["problem"], self.told[-1]["quiet"]),
                             ("ended", "paused", True))
            self.assertEqual(self.sounds, [])                   # ni se abrió el micrófono

        asyncio.run(run())

    def test_the_pause_hangs_up_and_the_app_is_told_it_was_the_pause(self) -> None:
        async def run() -> None:
            talk = self.talk()
            self.assertTrue(talk.start(VM, "pc-1"))
            await self.settle(talk, lambda: "listening" in self.states())
            talk.refuse(voice_talk.PAUSED)                      # con una en marcha no dice que acabó
            self.assertTrue(talk.active)
            await talk.stop(voice_talk.PAUSED)
            self.assertFalse(talk.active)
            self.assertEqual((self.told[-1]["state"], self.told[-1]["problem"], self.told[-1]["why"]),
                             ("ended", "", "paused"))
            self.assertTrue(talk.start(VM, "pc-1"))        # la siguiente, colgada a mano, es «hung_up»
            await self.settle(talk, lambda: self.states().count("listening") == 2)
            await talk.stop()
            self.assertEqual(self.told[-1]["why"], "hung_up")

        asyncio.run(run())

    def test_the_service_checks_the_pause_before_a_call_and_before_a_routine(self) -> None:
        from pathlib import Path
        service = Path(voice_talk.__file__).with_name("service_win.py").read_text(encoding="utf-8")
        ops = service[service.index("def on_op("):]
        self.assertLess(ops.index('"call_start" and brake.active'), ops.index("service.call_start,"))
        self.assertLess(ops.index('message.get("auto") is True and brake.active'), ops.index("service.say(message.get"))
        self.assertIn("service.talk.stop(voice_talk.PAUSED)", ops)

    def _capturing(self, rate48: bool = False):
        """El adaptador de verdad sobre el ``LiveAudio`` de verdad, sin abrir ningún dispositivo de sonido."""
        import queue
        import types
        from unittest import mock

        from musegadget import voice_audio

        class Deaf(voice_audio.LiveAudio):
            def __init__(self) -> None:
                self._capture = queue.Queue(maxsize=8)
                self._decimator = voice_audio.Pcm48To24() if rate48 else None
                self._input_stream = self._output_stream = types.SimpleNamespace(active=True)

        switches = voice_talk.Switches()
        with mock.patch.dict(_sys.modules, {"sounddevice": types.ModuleType("sounddevice")}), \
                mock.patch.object(voice_audio, "LiveAudio", Deaf):
            return switches, voice_talk.live_audio(switches)

    @staticmethod
    def _queued(audio) -> list[bytes]:
        out = []
        while not audio._capture.empty():
            out.append(audio._capture.get_nowait())
        return out

    def test_what_was_captured_while_muted_never_comes_out_after_unmuting(self) -> None:
        """El envío se retrasa, la cola se llena en silencio y el dueño abre el micrófono: no sale nada de eso."""
        switches, audio = self._capturing()
        switches.mic_off = True
        for n in range(8):
            audio._capture_callback(bytes([0x40 + n]) * 4, 2, None, None)
        switches.mic_off = False
        audio._capture_callback(b"\x51" * 4, 2, None, None)       # el trozo en el que cambió: entero en silencio
        audio._capture_callback(b"\x52" * 4, 2, None, None)       # ya abierto
        out = self._queued(audio)
        self.assertEqual([frame for frame in out if any(frame)], [b"\x52" * 4])
        self.assertEqual(len(out), 8)

    def test_muting_drops_what_was_still_waiting_to_go_out(self) -> None:
        switches, audio = self._capturing()
        audio._capture_callback(b"\x11" * 4, 2, None, None)
        switches.mic_off = True
        audio._capture_callback(b"\x12" * 4, 2, None, None)
        self.assertEqual(self._queued(audio), [bytes(4)])

    def test_a_mute_between_two_pieces_silences_the_next_one(self) -> None:
        """Silenciar y abrir entre dos trozos: el siguiente lleva dentro lo de ese rato, y sale callado."""
        switches, audio = self._capturing()
        audio._capture_callback(b"\x21" * 4, 2, None, None)
        switches.mic_off = True
        switches.mic_off = False
        audio._capture_callback(b"\x22" * 4, 2, None, None)
        audio._capture_callback(b"\x23" * 4, 2, None, None)
        self.assertEqual(self._queued(audio), [bytes(4), b"\x23" * 4])

    def test_at_48_khz_the_filter_keeps_nothing_of_the_muted_sound(self) -> None:
        switches, audio = self._capturing(rate48=True)
        loud = b"\xff\x3f" * 1920
        audio._capture_callback(loud, 1920, None, None)
        switches.mic_off = True
        for _ in range(3):
            audio._capture_callback(loud, 1920, None, None)
        switches.mic_off = False
        audio._capture_callback(loud, 1920, None, None)            # el del cambio
        audio._capture_callback(bytes(3840), 1920, None, None)     # abierto, y en la sala hay silencio
        out = self._queued(audio)
        self.assertTrue(out and all(len(frame) == 1920 for frame in out))
        self.assertFalse(any(any(frame) for frame in out))          # ni lo de antes (tirado) ni restos en el filtro

    def test_each_change_of_the_microphone_is_counted(self) -> None:
        switches = voice_talk.Switches()
        switches.mic_off = False
        self.assertEqual(switches.mic_turn, 0)
        switches.mic_off = True
        switches.mic_off = True
        switches.mic_off = False
        self.assertEqual((switches.mic_turn, switches.mic_off, switches.sound_off), (2, False, False))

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

    def test_act_only_is_a_call_that_is_never_heard(self) -> None:
        async def run() -> None:
            talk = self.talk()
            self.assertTrue(talk.start(VM, "pc-1", quiet=True))
            await self.settle(talk, lambda: self.calls and self.calls[-1].ready.is_set() and talk.state == "listening")
            sound = self.sounds[-1]
            self.assertTrue(sound.switches.sound_off)               # callada desde el primer trozo
            self.assertFalse(sound.switches.mic_off)
            talk.mute(sound=False)                                  # y no se le puede devolver la voz
            self.assertTrue(sound.switches.sound_off)
            talk.mute(mic=True)                                     # el micrófono sí se silencia
            self.assertTrue(sound.switches.mic_off)
            talk.mute(mic=False)
            # Muse «habla» y trabaja: como no se le oye, la app solo sabe que trabaja o que escucha.
            from musegadget.voice_call import AudioChunk, Working
            self.calls[-1].on_event(Working(True))
            self.calls[-1].on_event(AudioChunk("r1", 0, b"\x01" * 480))
            await self.settle(talk, lambda: talk.state == "working")
            self.assertEqual(talk.state, "working")
            self.calls[-1].on_event(Working(False))
            await self.settle(talk, lambda: talk.state == "listening")
            self.assertEqual(talk.state, "listening")
            await talk.stop()
            # La siguiente llamada normal vuelve a oírse.
            talk.start(VM, "pc-1")
            await self.settle(talk, lambda: len(self.sounds) == 2)
            self.assertFalse(self.sounds[-1].switches.sound_off)
            await talk.stop()

        asyncio.run(run())
        self.assertEqual(self.quiet, [True, False])
        self.assertNotIn("speaking", self.states())
        self.assertTrue(all(message["quiet"] for message in self.told[:4]))
        self.assertFalse(self.told[-1]["quiet"])

    def test_the_real_act_only_call_keeps_the_microphone_open_and_waits_longer(self) -> None:
        made = voice_talk.call(object(), "pc-1", False, lambda event: None, quiet=True)
        self.assertFalse(made.half_duplex)          # nada suena: el micrófono sigue abierto mientras Muse «habla»
        self.assertEqual((made.idle_timeout, made.overall_timeout), (voice_talk.QUIET_IDLE_S, voice_talk.MAX_S))
        self.assertLessEqual(voice_talk.QUIET_IDLE_S, 15 * 60)      # olvidada, tampoco se queda abierta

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


QUIET, LOUD = b"\0\0", b"\x7f\x7f"


class VideoCall:
    """Una videollamada de mentira: la prueba le hace sonar y mandar vídeo cuando quiere."""

    def __init__(self, picture, fails: Exception | None = None, ends: str | None = None) -> None:
        self.picture, self.fails, self.ends = picture, fails, ends
        self.output = None
        self.go = asyncio.Event()
        self.hung_up = False

    async def run(self, source, output, *, realtime_input: bool) -> str:
        self.output = output
        try:
            if self.fails is not None and not isinstance(self.fails, tuple):
                raise self.fails
            if self.ends is None or isinstance(self.fails, tuple):
                await self.go.wait()
            if isinstance(self.fails, tuple):
                raise self.fails[0]
            return self.ends or "remote_end"
        except asyncio.CancelledError:
            self.hung_up = True
            raise


class Shown:
    """Lo que iría a la app, sin hilo."""

    def __init__(self, tell) -> None:
        self.units, self.dropped, self.closed, self.needs_keyframe = 0, 0, False, False

    def write_unit(self, unit: bytes) -> None:
        self.units += 1

    def close(self) -> None:
        self.closed = True


class VideoTalkTest(unittest.TestCase):
    def setUp(self) -> None:
        self.told: list[dict] = []
        self.sounds: list[Sound] = []
        self.voice: list[Call] = []
        self.video: list[VideoCall] = []
        self.pictures: list[Shown] = []
        self.headphones: list[bool] = []
        self.now = [100.0]

    def talk(self, *, opus: bool = True, fails=None, ends: str | None = None) -> Talk:
        def audio(switches):
            self.sounds.append(Sound(switches))
            return self.sounds[-1]

        async def fresh(vm, saved):
            return vm

        def call(session, node_id, headphones, on_event, quiet=False, thread_id=""):
            self.voice.append(Call(on_event))
            return self.voice[-1]

        def video(session, node_id, headphones, picture, thread_id=""):
            self.headphones.append(headphones)
            self.video.append(VideoCall(picture, fails, ends))
            return self.video[-1]

        def picture(tell):
            self.pictures.append(Shown(tell))
            return self.pictures[-1]

        return Talk(self.told.append, audio=audio, connect=lambda *unused: Session(), fresh=fresh, call=call,
                    pairing=lambda: PAIRING, clock=lambda: self.now[0], video=video, picture=picture,
                    opus=lambda: opus, loud=lambda pcm: pcm == LOUD)

    def states(self) -> list[str]:
        return [message["state"] for message in self.told]

    settle = staticmethod(TalkTest.settle)

    def test_with_video_the_app_is_told_when_muse_answers_speaks_and_works(self) -> None:
        async def run() -> None:
            talk = self.talk()
            working = [False]
            talk.working = lambda: working[0]
            self.assertTrue(talk.start(VM, "node", headphones=True, video=True))
            await self.settle(talk, lambda: self.video and self.video[0].output is not None)
            self.assertEqual((self.states(), self.voice, self.headphones), (["connecting"], [], [True]))
            call = self.video[0]
            call.output.write(QUIET)            # Muse manda sonido desde que contesta, aunque sea silencio
            await self.settle(talk, lambda: self.states()[-1:] == ["listening"])
            call.output.write(LOUD)
            await self.settle(talk, lambda: self.states()[-1:] == ["speaking"])
            self.now[0] += 5
            call.output.write(QUIET)            # el silencio de relleno no es Muse hablando
            await self.settle(talk, lambda: self.states()[-1:] == ["listening"])
            working[0] = True
            await self.settle(talk, lambda: self.states()[-1:] == ["working"])
            call.picture.write_unit(b"x")
            await talk.stop()
            self.assertEqual(self.states(), ["connecting", "listening", "speaking", "listening", "working", "ended"])
            self.assertEqual((self.told[-1]["why"], call.hung_up, self.pictures[0].closed, self.sounds[0].closed),
                             ("hung_up", True, True, True))

        asyncio.run(run())

    def test_the_sound_still_plays_and_can_be_muted_with_video(self) -> None:
        """El sonido de la videollamada pasa por el mismo adaptador: lo que el dueño silencia no suena."""
        written: list[bytes] = []
        heard: list[bytes] = []

        class Under:
            def write(self, pcm: bytes) -> int:
                written.append(pcm)
                return 7

            def frames(self):
                return "frames"

            def flush(self):
                return "flushed"

        sound = voice_talk.Heard(Under(), heard.append)
        self.assertEqual((sound.write(LOUD), sound.frames(), sound.flush()), (7, "frames", "flushed"))
        self.assertEqual((written, heard), ([LOUD], [LOUD]))

    def test_act_only_never_asks_for_the_video(self) -> None:
        async def run() -> None:
            talk = self.talk()
            talk.start(VM, "node", video=True, quiet=True)
            await self.settle(talk, lambda: bool(self.voice) and self.voice[-1].ready.is_set())
            await talk.stop()

        asyncio.run(run())
        self.assertEqual((len(self.video), len(self.voice)), (0, 1))

    def test_without_opus_or_without_asking_the_call_is_voice_only(self) -> None:
        async def run(opus: bool, asked: bool) -> None:
            talk = self.talk(opus=opus)
            talk.start(VM, "node", video=asked)
            await self.settle(talk, lambda: bool(self.voice))
            await talk.stop()

        for opus, asked in ((False, True), (True, False)):
            self.voice.clear()
            asyncio.run(run(opus, asked))
            self.assertEqual((len(self.voice), self.video, self.pictures), (1, [], []))

    def test_if_the_video_does_not_start_the_call_goes_on_with_voice(self) -> None:
        async def run() -> None:
            talk = self.talk(fails=ConnectionError("no media"))
            talk.start(VM, "node", video=True)
            await self.settle(talk, lambda: self.states()[-1:] == ["listening"])
            self.assertEqual((len(self.video), len(self.voice), self.pictures[0].closed, talk.active), (1, 1, True, True))
            self.assertEqual(self.states(), ["connecting", "listening"])
            await talk.stop()
            self.assertEqual(self.told[-1]["problem"], "")

        asyncio.run(run())

    def test_if_the_video_call_breaks_after_muse_answered_it_ends_and_says_why(self) -> None:
        async def run() -> None:
            talk = self.talk(fails=(ConnectionError("gone"),))
            talk.start(VM, "node", video=True)
            await self.settle(talk, lambda: self.video and self.video[0].output is not None)
            self.video[0].output.write(QUIET)
            self.video[0].go.set()
            await self.settle(talk)
            self.assertEqual((self.told[-1]["state"], self.told[-1]["problem"], self.voice), ("ended", "offline", []))

        asyncio.run(run())

    def test_when_the_media_stops_arriving_it_says_the_connection_was_lost(self) -> None:
        async def run() -> None:
            talk = self.talk(ends="media_lost")
            talk.start(VM, "node", video=True)
            await self.settle(talk)
            self.assertEqual((self.told[-1]["state"], self.told[-1]["problem"], self.voice), ("ended", "offline", []))

        asyncio.run(run())

    def test_the_video_reaches_the_app_in_order_and_asks_for_a_whole_frame_after_dropping(self) -> None:
        import base64
        import threading

        key, part = b"\0\0\0\x01\x67s\0\0\0\x01\x65whole", b"\0\0\0\x01\x41part"
        self.assertEqual((voice_talk.is_key(key), voice_talk.is_key(part), voice_talk.is_key(b"")), (True, False, False))
        gate, sent = threading.Event(), []

        def tell(message: dict) -> None:
            gate.wait(5)
            sent.append(message)

        picture = voice_talk.Picture(tell, room=2)
        try:
            for unit in (key, part, part, part, part):      # la app está parada: caben uno enviándose y dos esperando
                picture.write_unit(unit)
            self.assertTrue(picture.needs_keyframe)
            dropped = picture.dropped
            self.assertGreaterEqual(dropped, 1)
            gate.set()
            for _ in range(200):
                if len(sent) == picture.units:
                    break
                threading.Event().wait(0.01)
            picture.write_unit(part)                         # sin cuadro entero no sirve: se tira
            self.assertEqual((picture.dropped, picture.needs_keyframe), (dropped + 1, True))
            picture.write_unit(key)
            self.assertFalse(picture.needs_keyframe)
            for _ in range(200):
                if len(sent) == picture.units:
                    break
                threading.Event().wait(0.01)
        finally:
            gate.set()
            picture.close()
        self.assertEqual({message["event"] for message in sent}, {"call_video"})
        self.assertEqual((base64.b64decode(sent[0]["unit"]), sent[0]["key"], sent[1]["key"]), (key, True, False))
        self.assertEqual((base64.b64decode(sent[-1]["unit"]), sent[-1]["key"]), (key, True))
        self.assertFalse(picture._thread.is_alive())

    def test_the_real_video_call_keeps_the_limits_and_sends_no_picture_up(self) -> None:
        shown = Shown(None)
        for headphones in (False, True):
            call = voice_talk.video_call(object(), "node", headphones, shown)
            self.assertEqual((call.half_duplex, call.idle_timeout, call.overall_timeout, call.video_output),
                             (not headphones, voice_talk.IDLE_S, voice_talk.MAX_S, shown))

    def test_only_the_bundled_opus_is_used_and_the_path_is_left_as_it_was(self) -> None:
        import os
        import tempfile
        from unittest import mock

        before = os.environ.get("PATH", "")
        with tempfile.TemporaryDirectory() as empty, mock.patch.object(voice_talk, "OPUS_DIR", _Path(empty)):
            self.assertFalse(voice_talk.opus_ready())       # sin la suya no busca otra por el PC
            (_Path(empty) / "opus.dll").write_bytes(b"not a library")
            self.assertFalse(voice_talk.opus_ready())
        self.assertEqual(os.environ.get("PATH", ""), before)

    def test_muse_working_is_read_from_the_chat(self) -> None:
        from musewin.quick_chat import Doing

        doing = Doing(None)
        self.assertFalse(doing.working)
        doing._set("working", "")
        self.assertTrue(doing.working)
        doing.rest()
        self.assertFalse(doing.working)
