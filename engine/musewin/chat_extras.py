"""Lo que Muse manda al chat y no es texto: imágenes, archivos, enlaces y botones de respuesta, para el chat rápido.

- **Botones.** Llegan dentro del mensaje (``widgets``), y en el texto queda una marca ``[[hatch_widget:…]]`` que aquí
  se quita. Pulsar uno manda su texto, como si el dueño lo escribiera en el globo: tampoco aprueba permisos.
- **Imágenes y archivos.** Llegan como ``delta.presentation`` con una dirección del espacio de Muse: un archivo en
  ``file``, y las que Muse crea, en una lista ``images``. Una imagen se baja
  con ``GET /fs/raw/workspace/…`` por la conexión cifrada de siempre y se queda en la memoria. De lo demás solo se dice
  el nombre.
- **Enlaces.** Solo llega la dirección. Este PC **no la visita por su cuenta**: alguien podría engañar a Muse para que
  metiera en ella datos del dueño, y visitarla ya sería mandarlos. La vista previa se pide cuando el dueño pulsa, y
  nunca a una dirección de su red ni de este PC.

En el registro no queda ninguna dirección ni ningún nombre.
"""

from __future__ import annotations

import base64
import http.client
import ipaddress
import logging
import re
import socket
import time
from html.parser import HTMLParser
from urllib.parse import quote, urljoin, urlsplit

from musegadget import tls
from musewin import muse_picture

log = logging.getLogger(__name__)

MAX_OPTIONS = 8
MAX_FILES = 8
MAX_OPTION_CHARS = 300
MAX_NAME_CHARS = 120
MAX_URL_CHARS = 2000
MAX_IMAGE_BYTES = 8 * 1024 * 1024
IMAGE_TIMEOUT_S = 60
MAX_PAGE_BYTES = 768 * 1024
MAX_PREVIEW_BYTES = 4 * 1024 * 1024
MAX_HOPS = 4
PREVIEW_S = 15.0
_IMAGES = ("image/jpeg", "image/png", "image/webp", "image/gif")
_MARK = re.compile(r"\[\[hatch_[a-z_]+:[^\[\]\n]{1,200}\]\]")
_HALF_MARK = re.compile(r"\[(?:\[(?:h[a-z_]{0,30}(?::[^\[\]\n]{0,200}\]?)?)?)?$")


def clean(text: str, done: bool = True) -> str:
    """El texto sin las marcas de los botones; mientras se escribe, tampoco una a medias."""
    text = _MARK.sub("", text)
    if not done:
        text = _HALF_MARK.sub("", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def options(widgets: object) -> tuple[list[str], bool]:
    """Las respuestas que Muse ofrece como botones, y si el mensaje trae además algo que el globo no sabe enseñar."""
    found, more = [], False
    for widget in widgets if isinstance(widgets, list) else []:
        data = widget.get("data") if isinstance(widget, dict) and widget.get("kind") == "option" else None
        listed = data.get("options") if isinstance(data, dict) else None
        good = [one.strip() for one in listed if isinstance(one, str) and 0 < len(one.strip()) <= MAX_OPTION_CHARS] \
            if isinstance(listed, list) else []
        if not good:
            more = True
            continue
        state = widget.get("state")
        chosen = state.get("data") if isinstance(state, dict) else None
        if not (isinstance(chosen, dict) and chosen.get("selectedText")):        # ya contestado en otro sitio
            found += good
    return list(dict.fromkeys(found))[:MAX_OPTIONS], more


def _name(value: object) -> str:
    return "".join(char for char in " ".join(value.split()) if char.isprintable())[:MAX_NAME_CHARS] \
        if isinstance(value, str) else ""


def link(url: object) -> str:
    """Una dirección web que se puede enseñar y abrir, o ""."""
    if not isinstance(url, str) or len(url) > MAX_URL_CHARS or any(char <= " " or char == "\x7f" for char in url):
        return ""
    try:
        parts = urlsplit(url)
        return url if parts.scheme in ("http", "https") and parts.hostname and parts.username is None else ""
    except ValueError:
        return ""


def file_path(address: object) -> str:
    """De ``…://workspace/a/b.png`` a la ruta de ``/fs/raw/``, o "" si no es del espacio de Muse."""
    if not isinstance(address, str) or len(address) > 1000:
        return ""
    scheme, found, rest = address.partition("://workspace/")
    parts = rest.split("/")
    if not found or not scheme.isalnum() or any(part in ("", ".", "..") or "\\" in part or "\0" in part for part in parts):
        return ""
    return "/fs/raw/workspace/" + "/".join(quote(part, safe="") for part in parts)


def shown(payload: dict) -> list[tuple[dict, str]]:
    """Lo que enseña un ``delta.presentation``: lo que se le cuenta a la app, y de dónde bajar la imagen si lo es."""
    name, data = payload.get("id"), payload.get("data")
    if not isinstance(name, str) or not 0 < len(name) <= 200 or not isinstance(data, dict):
        return []
    told = {"event": "muse_shows", "id": name, "kind": "other", "name": "", "url": ""}
    if payload.get("kind") == "external_link":
        told.update(kind="link", url=link(data.get("url")))
        return [(told, "")] if told["url"] else []
    files = [data["file"]] if isinstance(data.get("file"), dict) else [
        one for group in ("images", "files", "videos") if isinstance(data.get(group), list)
        for one in data[group] if isinstance(one, dict)][:MAX_FILES]
    if not files:
        return [(told, "")]
    return [_file({**told, "id": name if turn == 0 else f"{name}#{turn}"}, file)
            for turn, file in enumerate(files) if file.get("missing") is not True]


def _file(told: dict, file: dict) -> tuple[dict, str]:
    size = file.get("byte_len")
    told.update(kind="file", name=_name(file.get("label")) or _name(str(file.get("path") or "").rsplit("/", 1)[-1]))
    where = file_path(file.get("path")) if file.get("mime") in _IMAGES else ""
    if where and (type(size) is not int or size <= MAX_IMAGE_BYTES):
        told["kind"] = "image"
        return told, where
    return told, ""


def picture_kind(data: bytes) -> str:
    """Qué imagen es por sus primeros bytes, no por lo que diga quien la manda. "" si no es ninguna de las que se abren."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return "image/webp" if data[:4] == b"RIFF" and data[8:12] == b"WEBP" else ""


async def picture(session, where: str) -> str:
    """La imagen, en base64. "" si no se pudo: entonces se ve en el chat completo."""
    try:
        reply = await muse_picture._fetch(session, where, MAX_IMAGE_BYTES, IMAGE_TIMEOUT_S, service="daemon")
    except Exception as exc:
        log.info("quick chat: a picture could not be brought: %s", type(exc).__name__)
        return ""
    body = bytes(reply.body)
    if reply.status != 200 or not picture_kind(body):
        log.info("quick chat: a picture could not be brought: HTTP %d, %d bytes", reply.status, len(body))
        return ""
    log.info("quick chat: a picture of %d bytes", len(body))
    return base64.b64encode(body).decode("ascii")


# -- La vista previa de un enlace, solo cuando el dueño la pide ----------------------------------------------------


class Refused(Exception):
    pass


def _address(host: str) -> str:
    """Una dirección pública de ese sitio. Si alguna de las suyas es de la red de casa o de este PC, no se va a ninguna."""
    found = [entry[4][0] for entry in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)]
    if not found:
        raise Refused("no address")
    for one in found:
        address = ipaddress.ip_address(one.partition("%")[0])
        address = getattr(address, "ipv4_mapped", None) or address
        if not address.is_global or address.is_multicast:
            raise Refused("not a public address")
    return found[0]


class _Pinned(http.client.HTTPSConnection):
    """Se conecta a la dirección que se comprobó, no a la que el nombre dé un momento después."""

    def __init__(self, host: str, address: str, timeout: float) -> None:
        super().__init__(host, 443, timeout=timeout, context=tls.client_context())
        self._to = address

    def connect(self) -> None:
        self.sock = socket.create_connection((self._to, 443), self.timeout)
        self.sock = self._context.wrap_socket(self.sock, server_hostname=self.host)


def _get(url: str, accept: str, limit: int, until: float, cut: bool = False) -> tuple[str, str, bytes]:
    """La dirección final, el tipo y el contenido. ``cut``: basta con el principio."""
    for _ in range(MAX_HOPS + 1):
        parts = urlsplit(url)
        left = until - time.monotonic()
        if not link(url) or parts.scheme != "https" or parts.port not in (None, 443) or left <= 0:
            raise Refused("address not allowed" if left > 0 else "too slow")
        host = parts.hostname.encode("idna").decode("ascii")
        connection = _Pinned(host, _address(host), min(8.0, left))
        try:
            path = quote(parts.path or "/", safe="/%:@!$&'()*+,;=~-._") + (
                "?" + quote(parts.query, safe="/%:@!$&'()*+,;=~-._?") if parts.query else "")
            connection.request("GET", path, headers={
                "User-Agent": "Mozilla/5.0 (compatible; LinkPreview/1.0)", "Accept": accept,
                "Accept-Encoding": "identity", "Connection": "close"})
            reply = connection.getresponse()
            if reply.status in (301, 302, 303, 307, 308):
                url = urljoin(url, reply.getheader("Location") or "")
                continue
            if reply.status != 200:
                raise Refused(f"HTTP {reply.status}")
            body = bytearray()
            while len(body) <= limit and (piece := reply.read1(65536)):
                body += piece
                if time.monotonic() > until:
                    raise Refused("too slow")
            if len(body) > limit and not cut:
                raise Refused("too large")
            return url, reply.getheader("Content-Type") or "", bytes(body[:limit])
        finally:
            connection.close()
    raise Refused("too many redirects")


class _Card(HTMLParser):
    """El título y la imagen con los que una página quiere que se la enseñe."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.meta: dict[str, str] = {}
        self.title, self._in_title = "", False

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag == "meta":
            told = dict(attrs)
            name = (told.get("property") or told.get("name") or "").lower()
            if name in ("og:title", "og:image", "og:image:secure_url", "twitter:title", "twitter:image") and told.get("content"):
                self.meta.setdefault(name, told["content"])
        self._in_title = tag == "title" and not self.title

    def handle_endtag(self, tag: str) -> None:
        self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data


def preview(url: str) -> dict:
    """Título e imagen de una página: ``{"title", "image", "problem"}``. Solo porque el dueño lo acaba de pedir."""
    until = time.monotonic() + PREVIEW_S
    try:
        final, kind, page = _get(url, "text/html,application/xhtml+xml", MAX_PAGE_BYTES, until, cut=True)
        if "html" not in kind.lower():
            raise Refused("not a page")
        charset = re.search(r"charset=[\"']?([\w-]{1,40})", kind) or re.search(rb"charset=[\"']?([\w-]{1,40})", page[:4096])
        told = charset[1] if charset else "utf-8"
        try:
            text = page.decode(told if isinstance(told, str) else told.decode("ascii"), "replace")
        except LookupError:
            text = page.decode("utf-8", "replace")
        card = _Card()
        card.feed(text)
    except Exception as exc:        # una página puede fallar de mil maneras, y ninguna importa
        log.info("link preview: not available: %s", exc if isinstance(exc, Refused) else type(exc).__name__)
        return {"title": "", "image": "", "problem": "failed"}
    title = _name(card.meta.get("og:title") or card.meta.get("twitter:title") or card.title)
    where = next((card.meta[name] for name in ("og:image:secure_url", "og:image", "twitter:image") if name in card.meta), "")
    image = b""
    if where:
        try:
            image = _get(urljoin(final, where.strip()), "image/png,image/jpeg,image/webp,image/gif", MAX_PREVIEW_BYTES, until)[2]
        except Exception as exc:
            log.info("link preview: no picture: %s", exc if isinstance(exc, Refused) else type(exc).__name__)
    image = image if picture_kind(image) else b""
    return {"title": title, "image": base64.b64encode(image).decode("ascii"), "problem": "" if title or image else "failed"}
