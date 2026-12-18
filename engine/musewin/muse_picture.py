"""La imagen del Muse del dueño, fija y en movimiento, para el cursor que la app dibuja mientras Muse usa el ratón.

Se pide como lo hacen los aparatos de Meta (``esp32/docs/avatar-sources.md`` de su SDK): ``GET
/api/gadget/identity`` por la misma conexión cifrada de siempre, y luego el archivo que dice esa respuesta.
Si hay animaciones (en reposo, trabajando, despertando, creando algo…), se bajan después, y
sin ellas se queda la imagen fija.
No se escribe nada en el chat ni se gasta un turno de Muse.

- Solo se aceptan direcciones de ``/api/gadget/identity/avatar?``, y con límites de tamaño.
- La imagen se queda en la memoria del PC: no se guarda en disco ni se le manda a nadie. En el registro
  queda su peso, nunca la dirección.
- Es un adorno: cualquier fallo se apunta y el cursor sale sin imagen. Nunca corta la conexión.

El SDK de Linux no trae una petición que devuelva bytes del servicio ``gadget``, así que se usa la pieza de
abajo (``_fetch``) con su misma conexión. Si el SDK cambia por dentro, falla aquí y en ningún otro sitio.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
from dataclasses import dataclass

from musegadget.noise import Header

log = logging.getLogger(__name__)

IDENTITY_PATH = "/api/gadget/identity"
FILE_PREFIX = "/api/gadget/identity/avatar?"
MAX_IDENTITY_BYTES = 8 * 1024
MAX_PICTURE_BYTES = 2 * 1024 * 1024
MAX_CLIP_BYTES = 8 * 1024 * 1024
LOOKS = ("dark", "light")       # la de fondo oscuro, que es como se ve en la app de Muse; si no hay, la clara
# Las de ``video_variants``, por orden de lo que más falta hace. Son las que conocen los aparatos de Meta.
CLIPS = ("idle", "working", "waking", "making_something", "waiting_for_subagents", "milestone_level_up", "connecting")
# La de las llamadas va aparte en la respuesta (``call_idle_videos``); a la app le llega con este nombre.
CALL_CLIP = "call_idle"
MAX_URL = 511
WANTED_PX = 192             # en el cursor ocupa unos 50 puntos; al doble o al triple en pantallas densas
MAX_SOURCE_PX = 2048
TIMEOUT_S = 20
CLIP_TIMEOUT_S = 90
LOOK_EVERY_S = 60 * 60      # el dueño puede cambiarle la cara a su Muse
PENDING_TRIES = 3           # 202: Muse aún está preparando esa copia


@dataclass(frozen=True)
class Source:
    path: str
    revision: str
    clips: tuple[tuple[str, str], ...] = ()


class Refused(ConnectionError):
    def __init__(self, status: int) -> None:
        super().__init__(f"HTTP {status}")
        self.status = status


def _good_url(url: object) -> bool:
    return (isinstance(url, str) and len(FILE_PREFIX) < len(url) <= MAX_URL and url.startswith(FILE_PREFIX)
            and all("!" <= char <= "~" and char not in '"\\#' for char in url))


def _copy(listed: object) -> str:
    """Qué copia pedir: la más pequeña que llegue a ``WANTED_PX``. PNG si la hay, que Windows siempre sabe abrir."""
    if not isinstance(listed, dict):
        return ""
    formats, sizes = listed.get("formats"), listed.get("sizes")
    if not isinstance(formats, list) or not isinstance(sizes, list):
        return ""
    kind = next((name for name in ("png", "webp") if name in formats), "")
    good = sorted(size for size in sizes if type(size) is int and 1 <= size <= MAX_SOURCE_PX)
    if not kind or not good:
        return ""
    return f"&size={next((size for size in good if size >= WANTED_PX), good[-1])}&format={kind}"


def parse(body: bytes) -> Source | None:
    """De dónde bajar la imagen. None si ese Muse no tiene; ``ValueError`` si la respuesta no se entiende."""
    if len(body) > MAX_IDENTITY_BYTES:
        raise ValueError("identity too large")
    reply = json.loads(body)
    result = reply.get("result") if isinstance(reply, dict) and reply.get("ok") is True else None
    if not isinstance(result, dict):
        raise ValueError("identity not understood")
    avatar = result.get("avatar")
    image = avatar.get("image") if isinstance(avatar, dict) else None
    if image is None:
        return None
    url = next((image[name] for name in LOOKS if _good_url(image.get(name))), "") \
        if isinstance(image, dict) else ""
    if not url:
        raise ValueError("no usable picture address")
    asked = url + _copy(avatar.get("still_renditions"))
    updated = result.get("updated_ms")
    listed = avatar.get("video_variants")
    listed = listed if isinstance(listed, dict) else {}
    clips = []
    for name in CLIPS:
        looks = listed.get(name)
        found = next((looks[look] for look in LOOKS if _good_url(looks.get(look))), "") \
            if isinstance(looks, dict) else ""
        if found:
            clips.append((name, found))
    calls = avatar.get("call_idle_videos")
    found = next((calls[look] for look in LOOKS if _good_url(calls.get(look))), "") if isinstance(calls, dict) else ""
    if found:
        clips.append((CALL_CLIP, found))
    return Source(asked if len(asked) <= MAX_URL else url, str(updated) if type(updated) in (int, float) else "",
                  tuple(clips))


class _Reply:
    """Junta la respuesta a una petición, con sus bytes tal cual (los del SDK solo entregan texto)."""

    def __init__(self, limit: int) -> None:
        self.done = asyncio.get_running_loop().create_future()
        self.status, self.headers, self.body, self._limit = 0, [], bytearray(), limit

    def fail(self, error: Exception) -> None:
        if not self.done.done():
            self.done.set_exception(error)

    def on_frame(self, frame) -> None:
        if self.done.done():
            return
        if frame.kind == "response" and not self.status:
            self.status, self.headers, data = frame.value.status, list(frame.value.headers), frame.value.body
        elif frame.kind == "body_chunk" and self.status:
            data = frame.value.data
        else:
            self.fail(ConnectionError("the reply was cut short"))
            return
        if len(self.body) + len(data) > self._limit:
            self.fail(ValueError("the reply is too large"))
            return
        self.body += data
        if frame.value.end_body:
            self.done.set_result(None)

    def wait_s(self) -> float:
        """Lo que pide esperar un 202."""
        told = next((head.value for head in self.headers if head.key.lower() == "retry-after"), "")
        return min(60.0, max(2.0, float(told))) if told.isdecimal() else 5.0


async def _fetch(session, path: str, limit: int, timeout: float = TIMEOUT_S, service: str = "gadget") -> _Reply:
    reply, stream = _Reply(limit), None

    def encrypt():
        nonlocal stream
        sent = session._transport.encrypt_http_request("GET", path, b"", service=service,
                                                       headers=session._http_headers())
        stream = sent.stream_id
        session._requests[stream] = reply
        return sent

    ended = False
    try:
        await session._send_encrypted(encrypt)
        await asyncio.wait_for(reply.done, timeout)
        ended = True
    finally:
        if stream is not None:
            session._requests.pop(stream, None)
            if not ended:
                try:
                    await asyncio.wait_for(session._send_encrypted(lambda: session._transport.encrypt_reset(
                        stream, service=service, reason="request ended")), 1)
                except Exception:
                    log.debug("muse picture: the request could not be cancelled")
        if reply.done.done() and not reply.done.cancelled():
            reply.done.exception()
    return reply


class MusePicture:
    """La imagen de este Muse. Vive lo que el motor: si se corta la conexión no se vuelve a bajar."""

    def __init__(self) -> None:
        self._of, self._source = "", None

    async def follow(self, session, vm_id: str, tell) -> None:
        """Mientras dure la conexión: la pide, se la cuenta a la app y mira de vez en cuando si cambió."""
        try:
            await session.registered.wait()
            if self._of != vm_id:       # otro Muse: la cara de antes ya no vale
                if self._source is not None:
                    tell({"event": "muse_picture", "image": ""})
                self._of, self._source = vm_id, None
            while True:
                try:
                    await self._look(session, tell)
                except asyncio.CancelledError:
                    raise
                except Refused as exc:
                    log.info("muse picture: refused, %s", exc)
                    if exc.status in (401, 403, 404):
                        return          # ese Muse, o esta vinculación, no la da: no se insiste
                except Exception as exc:
                    log.info("muse picture: not available now: %s", type(exc).__name__)
                await asyncio.sleep(LOOK_EVERY_S)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("muse picture: stopped")

    async def _look(self, session, tell) -> None:
        identity = await _fetch(session, IDENTITY_PATH, MAX_IDENTITY_BYTES)
        if identity.status != 200:
            raise Refused(identity.status)
        source = parse(bytes(identity.body))
        if source is None:
            log.info("muse picture: this Muse has none")
            if self._source is not None:
                tell({"event": "muse_picture", "image": ""})
            self._source = None
            return
        if source == self._source and source.revision:
            return
        picture = await self._file(session, source.path, MAX_PICTURE_BYTES)
        tell({"event": "muse_picture", "image": base64.b64encode(picture).decode("ascii")})
        self._source = source
        log.info("muse picture: %d bytes; the app is told", len(picture))
        if not source.clips:
            log.info("muse picture: this Muse has no animation")
        for name, path in source.clips:
            try:
                clip = await self._file(session, path, MAX_CLIP_BYTES, timeout=CLIP_TIMEOUT_S)
            except Exception as exc:        # sin ella queda la imagen fija
                log.info("muse picture: no %s animation: %s", name, exc if isinstance(exc, Refused) else type(exc).__name__)
                continue
            tell({"event": "muse_clip", "name": name, "video": base64.b64encode(clip).decode("ascii")})
            log.info("muse picture: %s animation of %d bytes; the app is told", name, len(clip))

    @staticmethod
    async def _file(session, path: str, limit: int, timeout: float = TIMEOUT_S) -> bytes:
        for _ in range(PENDING_TRIES):
            reply = await _fetch(session, path, limit, timeout)
            if reply.status != 202:
                break
            await asyncio.sleep(reply.wait_s())
        if reply.status != 200 or not reply.body:
            raise Refused(reply.status)
        return bytes(reply.body)
