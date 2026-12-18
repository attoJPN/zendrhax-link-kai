"""La llamada de voz con Muse: el dueño habla por el micrófono del PC y oye a Muse por los altavoces.

**Quién la abre.** Solo el dueño, desde la app (``call_start`` en ``app_link.py``). Muse no tiene ningún comando que
la empiece, la alargue ni le devuelva la voz a un micrófono silenciado.

**Por dónde va.** Por una conexión aparte que NO registra el dispositivo (como el ``voice-call`` del SDK). Los comandos
de Muse siguen llegando por la conexión de siempre, con los permisos y las preguntas de siempre: la llamada solo lleva
la voz.

**Cuándo acaba.** Al colgar, al cerrar la app, al desvincular, tras ``IDLE_S`` sin que nadie hable o a los ``MAX_S``.

**Qué se guarda.** Nada: ni el sonido ni lo que se dice. En el registro quedan solo cuentas y el motivo del final. Lo
que el dueño dice aparece en su chat de Muse como cualquier mensaje (lo escribe Muse, no esta app).
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Callable

log = logging.getLogger(__name__)

IDLE_S = 60.0               # sin que nadie hable: una llamada olvidada no deja el micrófono abierto
MAX_S = 30 * 60.0
SPEAKING_TAIL_S = 0.6       # tras el último trozo de voz de Muse
TICK_S = 0.2
CLOSE_S = 3.0
STOP_S = 15.0               # colgar avisa a Muse; no se espera más

CONNECTING, LISTENING, SPEAKING, WORKING, ENDED = "connecting", "listening", "speaking", "working", "ended"
# Por qué no pudo ser, para que la app lo diga con sus palabras.
UNPAIRED, OFFLINE, MICROPHONE, NO_AUDIO, FAILED = "unpaired", "offline", "microphone", "no_audio", "failed"


class Failed(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass
class Switches:
    """Lo que el dueño silencia durante la llamada. Los lee el hilo del sonido en cada trozo."""

    mic_off: bool = False
    sound_off: bool = False


def live_audio(switches: Switches):
    """El micrófono y los altavoces del PC (``LiveAudio`` del SDK), con los dos silencios del dueño.

    Silenciado, el micrófono manda silencio de verdad, no lo que capta: la llamada sigue viva y Muse no oye nada.
    """
    try:
        import sounddevice  # noqa: F401
    except (ImportError, OSError) as exc:      # sin el paquete o sin su biblioteca de sonido
        raise Failed(NO_AUDIO) from exc
    from musegadget.voice_audio import LiveAudio

    class Audio(LiveAudio):
        async def frames(self):
            async for frame in super().frames():
                yield bytes(len(frame)) if switches.mic_off else frame

        def write(self, pcm: bytes) -> int:
            return super().write(bytes(len(pcm)) if switches.sound_off else pcm)

    try:
        return Audio()
    except Failed:
        raise
    except Exception as exc:        # sin micrófono, sin permiso de Windows, o uno que no da 24 ni 48 kHz
        log.warning("voice call: the microphone or the speakers could not be opened: %s", type(exc).__name__)
        raise Failed(MICROPHONE) from exc


def connect(vm: dict, pairing: dict, node_id: str):
    """La conexión de la llamada: sin registrar el dispositivo y sin atender ningún comando."""
    from musegadget import __version__, config, muse_api, server_hosts
    from musegadget.link_client import DeviceDescription, LinkSession

    owner = config.pairing_owner(pairing)
    return LinkSession(
        noise_host=server_hosts.noise_host(pairing.get("noise_host")), vm_id=muse_api.vm_session_id(vm),
        vm_auth_token=vm["vm_auth_token"], app_id="hatch-web", register_device=False,
        device=DeviceDescription(node_id, "Muse voice", __version__, {}),
        run_command=lambda *unused: {"ok": False, "error": "unsupported command"},
        # El sonido solo sale mientras la vinculación siga siendo la guardada.
        owner_guard=lambda: config.pairing_is(owner),
    )


async def fresh_vm(vm: dict, pairing: dict) -> dict:
    """La dirección y la llave de ese Muse, recién pedidas; si no se pueden pedir, las que ya usa la conexión."""
    from musegadget import muse_api

    try:
        vms, status = await asyncio.wait_for(asyncio.to_thread(
            muse_api.fetch_vms_with_status, pairing["access_token"], muse_api.api_root(pairing.get("api_url_v2", "")),
        ), muse_api.FETCH_TIMEOUT_S)
    except (OSError, asyncio.TimeoutError) as exc:
        log.info("voice call: the Muse could not be looked up again (%s); using what the connection has", type(exc).__name__)
        return vm
    wanted = muse_api.vm_session_id(vm)
    found = [one for one in vms if muse_api.vm_session_id(one) == wanted] if status == 200 else []
    return found[0] if len(found) == 1 else vm


def call(session, node_id: str, headphones: bool, on_event):
    from musegadget.voice_call import VoiceCall

    # Con altavoces el micrófono se cierra mientras Muse habla (si no, se oiría a sí mismo). Con auriculares no.
    return VoiceCall(session, device_id=node_id, half_duplex=not headphones, idle_timeout=IDLE_S,
                     overall_timeout=MAX_S, on_event=on_event)


class Talk:
    """Una llamada a la vez. Todo corre en el bucle del motor; ``mute`` vale desde cualquier hilo."""

    def __init__(self, tell: Callable[[dict], None], *, audio=live_audio, connect=connect, fresh=fresh_vm,
                 call=call, pairing=None, clock=time.monotonic) -> None:
        self._tell, self._audio, self._connect, self._fresh, self._call = tell, audio, connect, fresh, call
        self._pairing, self._clock = pairing, clock
        self.switches = Switches()
        self.state = ""
        self._task: asyncio.Task | None = None
        self._working = False
        self._heard_at = float("-inf")
        self._chunks = self._replies = 0

    @property
    def active(self) -> bool:
        return self._task is not None and not self._task.done()

    def start(self, vm: dict | None, node_id: str, headphones: bool = False) -> bool:
        """Empieza la llamada. False si ya hay una. Sin conexión con Muse, acaba enseguida diciendo por qué."""
        if self.active:
            return False
        self.switches.mic_off = self.switches.sound_off = False
        self._working, self._heard_at, self._chunks, self._replies = False, float("-inf"), 0, 0
        self._task = asyncio.ensure_future(self._run(vm, node_id, headphones))
        return True

    async def stop(self) -> None:
        task = self._task
        if task is None or task.done():
            return
        task.cancel()
        try:
            await asyncio.wait_for(asyncio.shield(task), STOP_S)
        except asyncio.TimeoutError:
            log.warning("voice call: hanging up is taking too long")
        except (asyncio.CancelledError, Exception):
            pass

    def mute(self, mic: object = None, sound: object = None) -> None:
        if isinstance(mic, bool):
            self.switches.mic_off = mic
        if isinstance(sound, bool):
            self.switches.sound_off = sound
        if self.active:
            self._say(self.state)

    def _say(self, state: str, problem: str = "", why: str = "") -> None:
        self.state = "" if state == ENDED else state
        self._tell({"event": "call", "state": state, "mic_off": self.switches.mic_off,
                    "sound_off": self.switches.sound_off, "problem": problem, "why": why})

    def _on_event(self, event) -> None:
        kind = type(event).__name__
        if kind == "Working":
            self._working = bool(getattr(event, "working", False))
        elif kind == "AudioChunk":
            self._heard_at = self._clock()
            self._chunks += 1
        elif kind == "ResponseDone":
            self._replies += 1

    def _now(self, audio) -> str:
        try:
            playing = audio.queued_bytes > 0
        except Exception:
            playing = False
        if playing or self._clock() - self._heard_at < SPEAKING_TAIL_S:
            return SPEAKING
        return WORKING if self._working else LISTENING

    async def _follow(self, talking, audio) -> None:
        await talking.ready.wait()
        log.info("voice call: Muse answered")
        while True:
            state = self._now(audio)
            if state != self.state:
                self._say(state)
            await asyncio.sleep(TICK_S)

    async def _run(self, vm: dict | None, node_id: str, headphones: bool) -> None:
        problem, why = "", ""
        audio = connection = None
        stop = asyncio.Event()
        started = self._clock()
        try:
            self._say(CONNECTING)
            pairing = self._pairing() if self._pairing is not None else _saved_pairing()
            if not pairing or not pairing.get("access_token"):
                raise Failed(UNPAIRED)
            if not vm:
                raise Failed(OFFLINE)
            session = self._connect(await self._fresh(vm, pairing), pairing, node_id)
            connection = asyncio.ensure_future(session.run(stop))
            from musegadget.voice_call import TRANSPORT_READY_TIMEOUT_S
            await session.wait_transport_ready(TRANSPORT_READY_TIMEOUT_S)
            audio = self._audio(self.switches)
            talking = self._call(session, node_id, headphones, self._on_event)
            follower = asyncio.ensure_future(self._follow(talking, audio))
            try:
                why = await talking.run(audio.frames(), audio, realtime_input=True)
            finally:
                follower.cancel()
        except asyncio.CancelledError:
            why = "hung_up"
        except Failed as failed:
            problem = failed.code
        except OSError as exc:
            # El micrófono o los altavoces se fueron a media llamada (un cable, otro programa), o no hay red.
            problem = OFFLINE if isinstance(exc, (ConnectionError, TimeoutError)) else MICROPHONE
            log.warning("voice call: it stopped: %s", type(exc).__name__)
        except asyncio.TimeoutError:
            problem = OFFLINE
        except Exception as exc:
            problem = FAILED
            log.warning("voice call: it failed: %s", type(exc).__name__)
        finally:
            if audio is not None:
                try:
                    audio.close()
                except Exception as exc:
                    log.warning("voice call: the sound could not be closed: %s", type(exc).__name__)
            stop.set()
            if connection is not None:
                try:
                    await asyncio.wait_for(connection, CLOSE_S)
                except BaseException:
                    connection.cancel()
                    await asyncio.gather(connection, return_exceptions=True)
            log.info("voice call: over after %d s (%s); Muse replied %d times, %d pieces of sound",
                     self._clock() - started, problem or why or "?", self._replies, self._chunks)
            self._say(ENDED, problem, why)


def _saved_pairing():
    from musegadget import config

    return config.load_json(config.PAIRING_FILE)
