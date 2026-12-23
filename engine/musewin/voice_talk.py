"""La llamada de voz con Muse: el dueño habla por el micrófono del PC y oye a Muse por los altavoces.

**Quién la abre.** Solo el dueño, desde la app (``call_start`` en ``app_link.py``). Muse no tiene ningún comando que
la empiece, la alargue ni le devuelva la voz a un micrófono silenciado.

**Por dónde va.** Por una conexión aparte que NO registra el dispositivo (como el ``voice-call`` del SDK). Los comandos
de Muse siguen llegando por la conexión de siempre, con los permisos y las preguntas de siempre: la llamada solo lleva
la voz.

**Con vídeo.** Si la app lo pide (la mascota está a la vista) y está la biblioteca Opus, se hace la videollamada del
SDK: lo mismo, más el vídeo de la figura de Muse hablando, que baja y se le pasa a la app trozo a trozo. De aquí no
sube ninguna imagen: ni cámara ni pantalla. El sonido y el vídeo van entonces directos al servidor de medios de Muse
(SRTP), no por la conexión de siempre. Si la videollamada no arranca, se sigue con la de voz.

**Solo actuar.** La misma llamada, callada (``quiet``): la voz de Muse no se reproduce, así que el micrófono queda
abierto todo el rato sin que Muse se oiga a sí mismo, y el dueño puede hablarle mientras trabaja. Sin vídeo. Aguanta
``QUIET_IDLE_S`` sin que nadie hable, porque entre un encargo y otro pasa más tiempo que en una conversación. Lo que
Muse diga sigue saliendo escrito en el chat. Mientras dura no se le puede devolver la voz: con altavoces se oiría a
sí mismo.

**Cuándo acaba.** Al colgar, al cerrar la app, al desvincular, tras ``IDLE_S`` sin que nadie hable o a los ``MAX_S``.

**Qué se guarda.** Nada: ni el sonido ni lo que se dice. En el registro quedan solo cuentas y el motivo del final. Lo
que el dueño dice aparece en su chat de Muse como cualquier mensaje (lo escribe Muse, no esta app).
"""

from __future__ import annotations

import asyncio
import base64
import logging
import os
import queue
import threading
import time
from pathlib import Path
from typing import Callable

log = logging.getLogger(__name__)

IDLE_S = 60.0               # sin que nadie hable: una llamada olvidada no deja el micrófono abierto
QUIET_IDLE_S = 10 * 60.0    # lo mismo en «solo actuar», donde se habla a ratos
MAX_S = 30 * 60.0
SPEAKING_TAIL_S = 0.6       # tras el último trozo de voz de Muse
TICK_S = 0.2
CLOSE_S = 3.0
STOP_S = 15.0               # colgar avisa a Muse; no se espera más
OPUS_DIR = Path(__file__).with_name("bin")     # ahí deja ``tools/get_opus.py`` la biblioteca, con su huella comprobada
VIDEO_ROOM = 60             # trozos de vídeo esperando a la app (unos 2,4 s); con más, se tiran
LOUD = 300                  # el sonido de Muse trae ruido flojo entre respuestas: solo lo más fuerte es voz
NEW_REPLY_S = 1.5           # tras ese silencio, lo siguiente que diga cuenta como otra respuesta

CONNECTING, LISTENING, SPEAKING, WORKING, ENDED = "connecting", "listening", "speaking", "working", "ended"
# Por qué no pudo ser, para que la app lo diga con sus palabras.
UNPAIRED, OFFLINE, MICROPHONE, NO_AUDIO, FAILED = "unpaired", "offline", "microphone", "no_audio", "failed"
PAUSED = "paused"       # el dueño tiene a Muse en pausa: ni se empieza una llamada ni sigue la que había


class Failed(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class Switches:
    """Lo que el dueño silencia durante la llamada. Los lee el hilo del sonido en cada trozo.

    ``mic_turn`` cuenta cada cambio del micrófono: quien capta sabe así que hubo un silencio entre dos trozos aunque
    al mirar ya esté abierto otra vez.
    """

    def __init__(self) -> None:
        self._mic_off = False
        self.sound_off = False
        self.mic_turn = 0
        # Puerta automática (lectura en voz alta por altavoces): silencia la captura
        # sin tocar el silencio del dueño; la app lo enseña con el micrófono tachado.
        self._gate_off = False

    @property
    def mic_off(self) -> bool:
        return self._mic_off

    @mic_off.setter
    def mic_off(self, off: bool) -> None:
        if bool(off) != self._mic_off:
            self._mic_off = bool(off)
            self.mic_turn += 1

    @property
    def gate_off(self) -> bool:
        return self._gate_off

    @gate_off.setter
    def gate_off(self, off: bool) -> None:
        if bool(off) != self._gate_off:
            self._gate_off = bool(off)
            self.mic_turn += 1

    @property
    def capture_off(self) -> bool:
        return self._mic_off or self._gate_off


def live_audio(switches: Switches):
    """El micrófono y los altavoces del PC (``LiveAudio`` del SDK), con los dos silencios del dueño.

    Silenciado, el micrófono manda silencio de verdad, no lo que capta: la llamada sigue viva y Muse no oye nada.
    El silencio se pone AL CAPTAR, no al enviar: lo captado con el micrófono silenciado no llega ni a la cola de
    ``LiveAudio`` (320 ms), así que no puede salir después, cuando el dueño lo abre, por mucho que el envío se
    retrase. Un trozo en el que el interruptor cambió se silencia entero, y al silenciar se tira lo que esperaba en
    la cola y lo que el filtro de 48 kHz llevaba dentro.
    """
    try:
        import sounddevice  # noqa: F401
    except (ImportError, OSError) as exc:      # sin el paquete o sin su biblioteca de sonido
        raise Failed(NO_AUDIO) from exc
    from musegadget.voice_audio import LiveAudio

    class Audio(LiveAudio):
        _mic_seen = None        # el ``mic_turn`` del último trozo captado
        _mic_shut = False       # el último trozo se silenció

        def _capture_callback(self, indata, frames, timing, status) -> None:
            turn, self._mic_seen = self._mic_seen, switches.mic_turn
            if switches.capture_off or (turn is not None and turn != switches.mic_turn):
                if not self._mic_shut:
                    self._mic_shut = True
                    self._clear(self._capture)      # lo de antes que aún no salió, fuera: ya no se quiere mandar
                    if self._decimator is not None:
                        self._decimator = type(self._decimator)()
                indata = bytes(len(bytes(indata)))
            else:
                self._mic_shut = False
            super()._capture_callback(indata, frames, timing, status)

        async def frames(self):
            async for frame in super().frames():
                yield bytes(len(frame)) if switches.capture_off else frame

        def write(self, pcm: bytes) -> int:
            return super().write(bytes(len(pcm)) if switches.sound_off else pcm)

    try:
        return Audio()
    except Failed:
        raise
    except Exception as exc:        # sin micrófono, sin permiso de Windows, o uno que no da 24 ni 48 kHz
        log.warning("voice call: the microphone or the speakers could not be opened: %s", type(exc).__name__)
        raise Failed(MICROPHONE) from exc


def opus_ready() -> bool:
    """La biblioteca Opus que pide la videollamada del SDK, la de ``bin/opus.dll`` y ninguna otra del PC.

    El SDK la busca por el PATH: se le pone delante esa carpeta solo mientras la carga.
    """
    if not (OPUS_DIR / "opus.dll").is_file():
        return False
    before = os.environ.get("PATH", "")
    os.environ["PATH"] = str(OPUS_DIR) + os.pathsep + before
    try:
        from musegadget.rtc import opus

        opus.ensure_available()
        return True
    except Exception as exc:
        log.warning("voice call: the Opus library could not be loaded: %s", type(exc).__name__)
        return False
    finally:
        os.environ["PATH"] = before


def is_key(unit: bytes) -> bool:
    """Si ese trozo de vídeo trae un cuadro entero, de los que se pueden ver sin los anteriores."""
    at = unit.find(b"\x00\x00\x01")
    while 0 <= at < len(unit) - 3:
        if unit[at + 3] & 0x1F == 5:
            return True
        at = unit.find(b"\x00\x00\x01", at + 3)
    return False


class Picture:
    """El vídeo de Muse camino de la app, trozo a trozo (H.264), sin guardarlo en ningún sitio.

    ``write_unit`` no espera nunca: lo llama el bucle del motor con cada trozo que llega. Los manda otro hilo. Si la
    app no da abasto se tiran trozos, y con ``needs_keyframe`` el SDK le pide a Muse un cuadro entero para seguir.
    """

    def __init__(self, tell: Callable[[dict], None], room: int = VIDEO_ROOM) -> None:
        self._tell = tell
        self._waiting: queue.Queue = queue.Queue(maxsize=room)
        self.needs_keyframe = False
        self.units = self.dropped = 0
        self._thread = threading.Thread(target=self._run, name="musewin-call-video", daemon=True)
        self._thread.start()

    def write_unit(self, unit: bytes) -> None:
        key = is_key(unit)
        if self.needs_keyframe and not key:
            self.dropped += 1       # sin el cuadro entero no se vería bien
            return
        try:
            self._waiting.put_nowait((bytes(unit), key))
        except queue.Full:
            self.dropped += 1
            self.needs_keyframe = True
            return
        self.needs_keyframe = False
        self.units += 1

    def _run(self) -> None:
        while True:
            item = self._waiting.get()
            if item is None:
                return
            self._tell({"event": "call_video", "key": item[1], "unit": base64.b64encode(item[0]).decode("ascii")})

    def close(self) -> None:
        while True:                 # lo que quedara ya no se va a ver
            try:
                self._waiting.get_nowait()
            except queue.Empty:
                break
        self._waiting.put(None)
        self._thread.join(2)


class Heard:
    """El sonido de la llamada, avisando de cada trozo que Muse manda: la videollamada no cuenta de otro modo cuándo
    ha contestado ni cuándo habla."""

    def __init__(self, audio, heard: Callable[[bytes], None]) -> None:
        self._audio, self._heard = audio, heard

    def frames(self):
        return self._audio.frames()

    def write(self, pcm: bytes) -> int:
        self._heard(pcm)
        return self._audio.write(pcm)

    def flush(self):
        return self._audio.flush()


def loud(pcm: bytes) -> bool:
    from musegadget.voice_call import pcm_rms

    return pcm_rms(pcm) > LOUD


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


def call(session, node_id: str, headphones: bool, on_event, quiet: bool = False, thread_id: str = ""):
    from musegadget.voice_call import VoiceCall

    # Con altavoces el micrófono se cierra mientras Muse habla (si no, se oiría a sí mismo). Con auriculares no, y en
    # «solo actuar» tampoco: ahí su voz no suena. ``thread_id`` es el chat lateral elegido; vacío, el principal.
    return VoiceCall(session, device_id=node_id, thread_id=thread_id or None,
                     half_duplex=not (headphones or quiet),
                     idle_timeout=QUIET_IDLE_S if quiet else IDLE_S, overall_timeout=MAX_S, on_event=on_event)


def video_call(session, node_id: str, headphones: bool, picture, thread_id: str = ""):
    from musegadget.video_call import VideoCall

    # La videollamada del SDK también acepta el chat lateral (``thread_id``).
    return VideoCall(session, device_id=node_id, video_output=picture, thread_id=thread_id or None,
                     half_duplex=not headphones, idle_timeout=IDLE_S, overall_timeout=MAX_S)


class Talk:
    """Una llamada a la vez. Todo corre en el bucle del motor; ``mute`` vale desde cualquier hilo."""

    def __init__(self, tell: Callable[[dict], None], *, audio=live_audio, connect=connect, fresh=fresh_vm,
                 call=call, pairing=None, clock=time.monotonic, video=video_call, picture=Picture, opus=opus_ready,
                 loud=loud) -> None:
        self._tell, self._audio, self._connect, self._fresh, self._call = tell, audio, connect, fresh, call
        self._pairing, self._clock = pairing, clock
        self._video, self._picture, self._opus, self._loud = video, picture, opus, loud
        # Si Muse está trabajando, según su chat (``quick_chat.Doing``): la videollamada no lo dice ella misma.
        self.working: Callable[[], bool] = lambda: False
        self._live = self._answered = False
        self._pictures = 0
        self.switches = Switches()
        self.quiet = False
        self.headphones = False          # «solo actuar»: la voz de Muse no suena en toda la llamada
        self.thread_id = ""              # el chat lateral de la llamada en curso; vacío es el principal
        self.on_ended: Callable[[], None] | None = None   # avisar al servicio al colgar (volver al chat principal)
        self.state = ""
        self._task: asyncio.Task | None = None
        self._stop_why = "hung_up"
        # Para cambiar de chat a mitad de llamada (``switch``): con qué se abrió
        # esta, y si se está en el hueco entre colgar y volver a llamar.
        self._vm: dict | None = None
        self._node_id = ""
        self._video_wanted = False
        self._switching = False
        self._switch_cancelled = False   # el dueño colgó en ese hueco: no se vuelve a llamar
        self._mute_n = 0        # la última petición de silencio atendida, con el número que le puso la app
        self._working = False
        self._heard_at = float("-inf")
        self._chunks = self._replies = 0

    @property
    def active(self) -> bool:
        return self._task is not None and not self._task.done()

    def start(self, vm: dict | None, node_id: str, headphones: bool = False, video: bool = False,
              quiet: bool = False, thread_id: str = "") -> bool:
        """Empieza la llamada. False si ya hay una. Sin conexión con Muse, acaba enseguida diciendo por qué.

        ``video``: la app quiere ver a Muse hablar. Sin la biblioteca Opus, o si no arranca, la llamada es de voz.
        ``quiet``: «solo actuar». Callada de principio a fin y sin vídeo.
        ``thread_id``: el chat lateral elegido en Configuración; vacío es el principal.
        """
        if self.active or self._switching:
            return False
        self._begin(vm, node_id, headphones, video, quiet, thread_id)
        return True

    def _begin(self, vm: dict | None, node_id: str, headphones: bool, video: bool, quiet: bool,
               thread_id: str, keep_mutes: bool = False) -> None:
        """Abre la llamada (la primera, o la de después de cambiar de chat). Con
        ``keep_mutes`` los silencios del dueño siguen como estaban: cambiar de
        chat no abre un micrófono que él había silenciado."""
        self.quiet = quiet
        self.thread_id = thread_id
        self.headphones = headphones
        self._vm, self._node_id, self._video_wanted = vm, node_id, video
        self._stop_why = "hung_up"
        if not keep_mutes:
            self.switches.mic_off, self.switches.sound_off = False, quiet
            self._mute_n = 0        # la app también numera sus peticiones desde cero en cada llamada
        self.switches.gate_off = False
        video = video and not quiet
        self._working, self._heard_at, self._chunks, self._replies = False, float("-inf"), 0, 0
        self._live = self._answered = False
        self._pictures = 0
        self._task = asyncio.ensure_future(self._run(vm, node_id, headphones, video))

    async def switch(self, thread_id: str) -> bool:
        """Cambia de chat a mitad de llamada. El SDK fija el chat al empezar y no
        hay forma de moverlo: se cuelga y se vuelve a llamar enseguida al otro
        chat, con el mismo modo (silencioso, auriculares, vídeo) y los mismos
        silencios. Para la app es la misma llamada: no se le dice que acabó, solo
        que está conectando otra vez.

        False si no había llamada, si ya se estaba cambiando, si el dueño colgó
        en el hueco (entonces sí se le dice que acabó y no se vuelve a llamar) o
        si colgar tardó demasiado."""
        if not self.active or self._switching:
            return False
        if thread_id == self.thread_id:
            return True
        self._switching = True
        self._switch_cancelled = False
        self._say(CONNECTING)
        task = self._task
        self._stop_why = "switching"
        task.cancel()
        try:
            await asyncio.wait_for(asyncio.shield(task), STOP_S)
        except asyncio.TimeoutError:
            log.warning("voice call: hanging up to switch chats is taking too long")
            self._switching = False
            return False
        except (asyncio.CancelledError, Exception):
            pass
        if self._switch_cancelled:
            self._switching = False
            self._say(ENDED, "", "hung_up")
            return False
        self._begin(self._vm, self._node_id, self.headphones, self._video_wanted, self.quiet,
                    thread_id, keep_mutes=True)
        self._switching = False
        log.info("voice call: switched to %s chat", "a side" if thread_id else "the main")
        return True

    def refuse(self, problem: str, quiet: bool = False) -> None:
        """No se empieza: se le dice a la app por qué (la pausa), como una llamada que acaba sin haber empezado."""
        if self.active:
            return
        self.quiet = quiet
        self._say(ENDED, problem)

    async def stop(self, why: str = "hung_up") -> None:
        """Cuelga. ``why``: quién lo pidió, para que la app lo cuente (``paused``: la pausa del dueño).
        Si se está cambiando de chat, colgar cancela el cambio: la llamada no resucita."""
        if self._switching:
            self._switch_cancelled = True
        task = self._task
        if task is None or task.done():
            return
        self._stop_why = why
        task.cancel()
        try:
            await asyncio.wait_for(asyncio.shield(task), STOP_S)
        except asyncio.TimeoutError:
            log.warning("voice call: hanging up is taking too long")
        except (asyncio.CancelledError, Exception):
            pass

    def mute(self, mic: object = None, sound: object = None, number: object = None) -> None:
        """``number``: el de la petición de la app. Vuelve en cada estado (``mute_n``): así la app sabe que esta, y no
        una anterior, es la que se atendió, y no enseña «silenciado» antes de que lo esté."""
        if isinstance(number, int) and not isinstance(number, bool):
            self._mute_n = number
        if isinstance(mic, bool):
            self.switches.mic_off = mic
        if isinstance(sound, bool):
            self.switches.sound_off = sound or (self.quiet and self.active)
        if self.active:
            self._say(self.state)

    def gate(self, off: bool) -> None:
        """Puerta automática de captura (lectura en voz alta por altavoces en «solo actuar»).

        No es el silencio del dueño: no cambia ``mic_off``, pero la app sí lo ve
        (``gate_off`` en el estado) para enseñar el micrófono tachado mientras dura.
        Vale desde cualquier hilo. Sin llamada no hace nada que importe: al empezar
        la siguiente se abre.
        """
        before = self.switches.gate_off
        self.switches.gate_off = bool(off) and self.active and self.quiet and not self.headphones
        if self.switches.gate_off != before:
            log.info("mic gate: %s (active=%s quiet=%s headphones=%s)",
                     "closed" if self.switches.gate_off else "open",
                     self.active, self.quiet, self.headphones)
        if self.switches.gate_off != before and self.active:
            self._say(self.state)

    def set_headphones(self, on: bool) -> None:
        """設定変更を通話中にも反映する (ゲート判定用。公式音声の半二重は開始時固定)。

        通話開始後に「ヘッドホンを使用」を付け外ししても、読み上げ中の
        自動ミュートは現在の設定で判定する。ON にしたら閉じていたゲートは開ける。
        """
        on = bool(on)
        if on != self.headphones:
            self.headphones = on
            log.info("voice call: headphones setting now %s", "on" if on else "off")
            if on:
                self.gate(False)

    def tell(self) -> None:
        """La app pregunta cómo está la llamada (un silencio que pidió y no vio confirmado): se le repite el estado."""
        if self.active:
            self._say(self.state)

    def _say(self, state: str, problem: str = "", why: str = "") -> None:
        if state == ENDED and self._switching:
            return      # no acabó: se está cambiando de chat (``switch`` lo cuenta como conectar)
        self.state = "" if state == ENDED else state
        self._tell({"event": "call", "state": state, "mic_off": self.switches.mic_off,
                    "gate_off": self.switches.gate_off,
                    "sound_off": self.switches.sound_off, "quiet": self.quiet, "problem": problem, "why": why,
                    "mute_n": self._mute_n})
        if state == ENDED and self.on_ended is not None:
            try:
                self.on_ended()
            except Exception as exc:
                log.warning("voice call: the ended hook failed: %s", type(exc).__name__)

    def _on_event(self, event) -> None:
        kind = type(event).__name__
        if kind == "Working":
            self._working = bool(getattr(event, "working", False))
        elif kind == "AudioChunk":
            self._heard_at = self._clock()
            self._chunks += 1
        elif kind == "ResponseDone":
            self._replies += 1

    def _heard(self, pcm: bytes) -> None:
        """Un trozo de sonido de Muse en una videollamada: llega siempre, también en silencio."""
        self._answered = True
        if self._loud(pcm):
            now = self._clock()
            if now - self._heard_at > NEW_REPLY_S:
                self._replies += 1
            self._heard_at = now
            self._chunks += 1

    def _now(self, audio) -> str:
        playing = working = False
        try:
            if self._live:              # ahí siempre hay sonido en cola, aunque sea silencio
                working = bool(self.working())
            else:
                playing, working = audio.queued_bytes > 0, self._working
        except Exception:
            pass
        if not self.quiet and (playing or self._clock() - self._heard_at < SPEAKING_TAIL_S):
            return SPEAKING         # en «solo actuar» no se le oye: o escucha o trabaja
        return WORKING if working else LISTENING

    async def _with_video(self, session, node_id: str, headphones: bool, audio) -> str | None:
        """La videollamada. Devuelve por qué acabó, o None si no llegó a empezar: entonces se sigue solo con voz."""
        picture = self._picture(self._tell)
        sound = Heard(audio, self._heard)
        self._live = True
        follower = asyncio.ensure_future(self._follow(None, audio, picture))
        try:
            talking = self._video(session, node_id, headphones, picture, self.thread_id)
            return await talking.run(sound.frames(), sound, realtime_input=True)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if self._answered:
                raise
            log.warning("voice call: the video did not start (%s); going on with voice only", type(exc).__name__)
            return None
        finally:
            follower.cancel()
            self._live = False
            self._pictures += picture.units
            if picture.dropped:
                log.info("voice call: %d pieces of video were dropped", picture.dropped)
            picture.close()

    async def _follow(self, talking, audio, picture=None) -> None:
        if talking is not None:
            await talking.ready.wait()
        else:
            while not (self._answered or picture.units):
                await asyncio.sleep(TICK_S)
        log.info("voice call: Muse answered%s", "" if talking is not None else ", with video")
        while True:
            state = self._now(audio)
            if state != self.state:
                self._say(state)
            await asyncio.sleep(TICK_S)

    async def _run(self, vm: dict | None, node_id: str, headphones: bool, video: bool = False) -> None:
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
            ended = await self._with_video(session, node_id, headphones, audio) if video and self._opus() else None
            if ended is None:
                talking = self._call(session, node_id, headphones, self._on_event, self.quiet, self.thread_id)
                follower = asyncio.ensure_future(self._follow(talking, audio))
                try:
                    ended = await talking.run(audio.frames(), audio, realtime_input=True)
                finally:
                    follower.cancel()
            if ended == "media_lost":      # el sonido y el vídeo dejaron de llegar: la red
                raise Failed(OFFLINE)
            why = ended
        except asyncio.CancelledError:
            why = self._stop_why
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
            log.info("voice call: over after %d s (%s); Muse replied %d times, %d pieces of sound, %d of video%s",
                     self._clock() - started, problem or why or "?", self._replies, self._chunks, self._pictures,
                     "; act-only, never played" if self.quiet else "")
            self._say(ENDED, problem, why)


def _saved_pairing():
    from musegadget import config

    return config.load_json(config.PAIRING_FILE)
