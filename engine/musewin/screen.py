"""Una foto de la pantalla, o de una sola ventana, en PNG.

Es lo que hay detrás de ``screen.capture``: Muse no ve el PC, así que pide una
imagen y el motor se la manda. Usa la API de Windows con ``ctypes`` y arma el
PNG con ``zlib``: no añade dependencias.

- La imagen se reduce hasta que su lado largo cabe en ``MAX_EDGE`` y el archivo
  en lo que Muse acepta (2 MiB); se devuelve la escala para poder traducir un
  punto de la imagen a un punto de la pantalla.
- Una ventana se pide por una parte de su título y se copia con
  ``PrintWindow``, que la saca entera aunque tenga otra encima.
- El aviso de Windows (UAC) y la pantalla de bloqueo no salen: Windows los
  dibuja en un escritorio aparte.
"""

from __future__ import annotations

import ctypes
import math
import struct
import zlib
from ctypes import wintypes
from dataclasses import dataclass
from typing import Callable

MAX_EDGE = 1920
MAX_BYTES = 2 * 1024 * 1024 - 8192      # el límite de Muse, con margen
MAX_LISTED_WINDOWS = 30
_SRCCOPY, _CAPTUREBLT, _HALFTONE = 0x00CC0020, 0x40000000, 4
_PER_MONITOR_AWARE_V2 = -4


class CaptureError(Exception):
    """No se pudo hacer la foto; el mensaje se le cuenta a Muse."""


class Minimized(CaptureError):
    """La ventana está minimizada. Muse puede restaurarla él mismo: no hace falta pedírselo al dueño."""

    HOW = ('Bring it up yourself: screen.input with that `window` and the steps '
           '[{"do": "wait", "seconds": 0.5}] restores it; then try again.')


@dataclass(frozen=True)
class Capture:
    png: bytes
    width: int
    height: int
    what: str               # qué se fotografió, para el dueño y para Muse
    area: dict              # x, y, width, height en la pantalla, en píxeles reales
    scale: float            # píxeles de la imagen por cada píxel de pantalla
    handle: int = 0         # la ventana fotografiada; 0 si fue la pantalla


class _Rect(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", _Rect), ("rcWork", _Rect),
                ("dwFlags", wintypes.DWORD)]


class _BitmapInfoHeader(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
        ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


_MonitorProc = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
                                  ctypes.POINTER(_Rect), ctypes.c_void_p)
_WindowProc = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)


def _api():
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    handle = ctypes.c_void_p
    user32.GetDC.restype = handle
    user32.GetDC.argtypes = [handle]
    user32.ReleaseDC.argtypes = [handle, handle]
    user32.EnumDisplayMonitors.argtypes = [handle, handle, _MonitorProc, handle]
    user32.GetMonitorInfoW.argtypes = [handle, ctypes.POINTER(_MonitorInfo)]
    user32.EnumWindows.argtypes = [_WindowProc, handle]
    user32.IsWindowVisible.argtypes = [handle]
    user32.IsIconic.argtypes = [handle]
    user32.GetWindowTextLengthW.argtypes = [handle]
    user32.GetWindowTextW.argtypes = [handle, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowRect.argtypes = [handle, ctypes.POINTER(_Rect)]
    user32.GetWindowLongW.argtypes = [handle, ctypes.c_int]
    user32.PrintWindow.argtypes = [handle, handle, wintypes.UINT]
    gdi32.CreateCompatibleDC.restype = handle
    gdi32.CreateCompatibleDC.argtypes = [handle]
    gdi32.CreateCompatibleBitmap.restype = handle
    gdi32.CreateCompatibleBitmap.argtypes = [handle, ctypes.c_int, ctypes.c_int]
    gdi32.SelectObject.restype = handle
    gdi32.SelectObject.argtypes = [handle, handle]
    gdi32.DeleteObject.argtypes = [handle]
    gdi32.DeleteDC.argtypes = [handle]
    gdi32.SetStretchBltMode.argtypes = [handle, ctypes.c_int]
    gdi32.SetBrushOrgEx.argtypes = [handle, ctypes.c_int, ctypes.c_int, handle]
    gdi32.StretchBlt.argtypes = [handle, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                 handle, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                 wintypes.DWORD]
    gdi32.GetDIBits.argtypes = [handle, handle, wintypes.UINT, wintypes.UINT, handle,
                                ctypes.POINTER(_BitmapInfoHeader), wintypes.UINT]
    return user32, gdi32


class _RealPixels:
    """Mientras dura, este hilo ve la pantalla en píxeles reales, sin el escalado de Windows."""

    def __enter__(self):
        self._user32 = ctypes.WinDLL("user32")
        self._old = None
        try:
            set_context = self._user32.SetThreadDpiAwarenessContext
            set_context.restype = ctypes.c_void_p
            set_context.argtypes = [ctypes.c_void_p]
            self._old = set_context(ctypes.c_void_p(_PER_MONITOR_AWARE_V2))
        except AttributeError:      # Windows anterior a la versión 1607
            pass
        return self

    def __exit__(self, *_):
        if self._old:
            self._user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(self._old))


def _monitors(user32) -> list[dict]:
    found: list[dict] = []

    def visit(monitor, _dc, _rect, _data) -> int:
        info = _MonitorInfo()
        info.cbSize = ctypes.sizeof(info)
        if user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            area = info.rcMonitor
            found.append({"x": area.left, "y": area.top, "width": area.right - area.left,
                          "height": area.bottom - area.top, "primary": bool(info.dwFlags & 1)})
        return 1

    user32.EnumDisplayMonitors(None, None, _MonitorProc(visit), None)
    found.sort(key=lambda m: (not m["primary"], m["x"], m["y"]))     # la principal es la 1
    return found


OWN_WINDOW = ("that is the Muse app's own window, where the owner decides what you may do; you cannot take "
              "a picture of it or act on it. `device.help` says what the app has")


def _windows(user32) -> list[tuple[int, str]]:
    """Las ventanas que el dueño tiene a la vista, de delante hacia atrás."""
    dwm = None
    try:
        dwm = ctypes.WinDLL("dwmapi")
        dwm.DwmGetWindowAttribute.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    except OSError:
        pass
    found: list[tuple[int, str]] = []

    def visit(window, _data) -> int:
        if not user32.IsWindowVisible(window):
            return 1
        length = user32.GetWindowTextLengthW(window)
        if length <= 0 or user32.GetWindowLongW(window, -20) & 0x80:   # sin título, o de herramientas
            return 1
        if dwm is not None:
            cloaked = wintypes.DWORD(0)     # las apps "ocultas" de Windows siguen contando como visibles
            dwm.DwmGetWindowAttribute(window, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
            if cloaked.value:
                return 1
        text = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(window, text, length + 1)
        if text.value != "Program Manager":
            found.append((window, text.value))
        return 1

    user32.EnumWindows(_WindowProc(visit), None)
    return found


def window_titles() -> list[str]:
    user32, _ = _api()
    return [title for _, title in _windows(user32)][:MAX_LISTED_WINDOWS]


def _pixels(user32, gdi32, source, sx: int, sy: int, sw: int, sh: int,
            width: int, height: int, flags: int) -> bytes:
    """Copia un rectángulo de ``source`` reducido a ``width`` x ``height``. Devuelve BGRA."""
    screen = user32.GetDC(None)
    memory = gdi32.CreateCompatibleDC(screen)
    bitmap = gdi32.CreateCompatibleBitmap(screen, width, height)
    try:
        previous = gdi32.SelectObject(memory, bitmap)
        gdi32.SetStretchBltMode(memory, _HALFTONE)
        gdi32.SetBrushOrgEx(memory, 0, 0, None)
        copied = gdi32.StretchBlt(memory, 0, 0, width, height, source or screen, sx, sy, sw, sh, flags)
        gdi32.SelectObject(memory, previous)
        if not copied:
            raise CaptureError("Windows did not let the screen be copied")
        header = _BitmapInfoHeader()
        header.biSize = ctypes.sizeof(header)
        header.biWidth, header.biHeight = width, -height        # de arriba abajo
        header.biPlanes, header.biBitCount = 1, 32
        data = ctypes.create_string_buffer(width * height * 4)
        if gdi32.GetDIBits(memory, bitmap, 0, height, data, ctypes.byref(header), 0) != height:
            raise CaptureError("Windows did not return the picture")
        return data.raw
    finally:
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(memory)
        user32.ReleaseDC(None, screen)


def encode_png(bgra: bytes, width: int, height: int) -> bytes:
    rgb = bytearray(width * height * 3)
    rgb[0::3], rgb[1::3], rgb[2::3] = bgra[2::4], bgra[1::4], bgra[0::4]
    stride = width * 3
    rows = bytearray((stride + 1) * height)     # cada fila lleva delante su filtro: 0, ninguno
    for y in range(height):
        start = y * (stride + 1) + 1
        rows[start:start + stride] = rgb[y * stride:(y + 1) * stride]

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(rows), 6))
            + chunk(b"IEND", b""))


def _shrunk(grab, sw: int, sh: int) -> tuple[bytes, int, int, float]:
    """Llama a ``grab(ancho, alto)`` con tamaños cada vez menores hasta que el PNG cabe."""
    scale = min(1.0, MAX_EDGE / max(sw, sh))
    for _ in range(6):
        width, height = max(1, round(sw * scale)), max(1, round(sh * scale))
        png = encode_png(grab(width, height), width, height)
        if len(png) <= MAX_BYTES:
            return png, width, height, scale
        scale *= 0.75
    raise CaptureError("the picture is too large to send even after shrinking it")


def cloaked(window) -> bool:
    """Si Windows la tiene escondida aunque cuente como visible (otro escritorio, una app suspendida)."""
    value = wintypes.DWORD(0)
    try:
        ctypes.WinDLL("dwmapi").DwmGetWindowAttribute(ctypes.c_void_p(window), 14, ctypes.byref(value), 4)
    except (AttributeError, OSError):
        return False
    return bool(value.value)


def frame(user32, window) -> tuple[int, int, int, int]:
    """Lo que ocupa de verdad, sin los bordes invisibles que Windows le suma."""
    rect = _Rect()
    try:
        failed = ctypes.WinDLL("dwmapi").DwmGetWindowAttribute(ctypes.c_void_p(window), 9, ctypes.byref(rect),
                                                               ctypes.sizeof(rect))
    except (AttributeError, OSError):
        failed = True
    if failed:
        user32.GetWindowRect(window, ctypes.byref(rect))
    return rect.left, rect.top, rect.right, rect.bottom


def minus(area: tuple[int, int, int, int], cover: tuple[int, int, int, int]) -> list[tuple[int, int, int, int]]:
    """Lo que queda a la vista de ``area`` con ``cover`` encima."""
    left, top, right, bottom = area
    x1, y1, x2, y2 = max(left, cover[0]), max(top, cover[1]), min(right, cover[2]), min(bottom, cover[3])
    if x1 >= x2 or y1 >= y2:
        return [area]
    pieces = [(left, top, right, y1), (left, y2, right, bottom), (left, y1, x1, y2), (x2, y1, right, y2)]
    return [piece for piece in pieces if piece[0] < piece[2] and piece[1] < piece[3]]


def blacked(bgra: bytes, width: int, height: int, area: dict, hidden: list[tuple[int, int, int, int]]) -> bytes:
    """La foto con esos trozos de pantalla en negro."""
    if not hidden:
        return bgra
    data = bytearray(bgra)
    across, down = width / area["width"], height / area["height"]
    for left, top, right, bottom in hidden:
        x1 = max(0, math.floor((left - area["x"]) * across) - 1)
        x2 = min(width, math.ceil((right - area["x"]) * across) + 1)
        y1 = max(0, math.floor((top - area["y"]) * down) - 1)
        y2 = min(height, math.ceil((bottom - area["y"]) * down) + 1)
        if x1 >= x2:
            continue
        row = bytes((0, 0, 0, 255)) * (x2 - x1)
        for y in range(y1, y2):
            at = (y * width + x1) * 4
            data[at:at + len(row)] = row
    return bytes(data)


def capture(monitor: int | None = None, window: str | None = None,
            skip: Callable[[int], bool] | None = None,
            hide: Callable[[], list[tuple[int, int, int, int]]] | None = None) -> Capture:
    """La pantalla principal, la número ``monitor`` (0: todas juntas) o la ventana cuyo título contiene ``window``.

    ``skip`` dice qué ventana no se fotografía por su nombre: la de la propia app. Si es la que toca, no se
    pasa a otra con un título parecido: se dice que no, igual que al leerla. ``hide`` dice qué trozos salen en
    negro en una foto de la pantalla: donde se ve la propia app.
    """
    user32, gdi32 = _api()
    with _RealPixels():
        if window:
            return _capture_window(user32, gdi32, window, skip)
        screens = _monitors(user32)
        if not screens:
            raise CaptureError("no screen found")
        if monitor == 0:
            left = min(s["x"] for s in screens)
            top = min(s["y"] for s in screens)
            area = {"x": left, "y": top,
                    "width": max(s["x"] + s["width"] for s in screens) - left,
                    "height": max(s["y"] + s["height"] for s in screens) - top}
            what = "all screens" if len(screens) > 1 else "the screen"
        else:
            index = monitor or 1
            if not 1 <= index <= len(screens):
                raise CaptureError(f"there is no screen {index}; this PC has {len(screens)}")
            chosen = screens[index - 1]
            area = {key: chosen[key] for key in ("x", "y", "width", "height")}
            what = "the screen" if len(screens) == 1 else f"screen {index}"

        def grab(width: int, height: int) -> bytes:
            before = hide() if hide is not None else []
            data = _pixels(user32, gdi32, None, area["x"], area["y"], area["width"], area["height"],
                           width, height, _SRCCOPY | _CAPTUREBLT)
            # Antes y después: la ventana pudo aparecer o moverse mientras se copiaba.
            return blacked(data, width, height, area, before + (hide() if hide is not None else []))

        png, width, height, scale = _shrunk(grab, area["width"], area["height"])
        return Capture(png, width, height, what, area, scale)


def _capture_window(user32, gdi32, wanted: str, skip: Callable[[int], bool] | None = None) -> Capture:
    matches = [(handle, title) for handle, title in _windows(user32) if wanted.lower() in title.lower()]
    if not matches:
        raise CaptureError(f"no open window has {wanted!r} in its title")
    if skip is not None and skip(matches[0][0]):     # la que se habría fotografiado es de la propia app
        raise CaptureError(OWN_WINDOW)
    handle, title = matches[0]
    if user32.IsIconic(handle):
        raise Minimized(f"the window {title!r} is minimized. {Minimized.HOW}")
    rect = _Rect()
    user32.GetWindowRect(handle, ctypes.byref(rect))
    area = {"x": rect.left, "y": rect.top, "width": rect.right - rect.left, "height": rect.bottom - rect.top}
    if area["width"] <= 0 or area["height"] <= 0:
        raise CaptureError(f"the window {title!r} has no visible area")
    # La ventana se dibuja entera en un lienzo propio, y de ahí se reduce.
    screen = user32.GetDC(None)
    canvas = gdi32.CreateCompatibleDC(screen)
    bitmap = gdi32.CreateCompatibleBitmap(screen, area["width"], area["height"])
    previous = gdi32.SelectObject(canvas, bitmap)
    try:
        if not user32.PrintWindow(handle, canvas, 2):       # PW_RENDERFULLCONTENT
            raise CaptureError(f"the window {title!r} could not be copied")

        def grab(width: int, height: int) -> bytes:
            return _pixels(user32, gdi32, canvas, 0, 0, area["width"], area["height"],
                           width, height, _SRCCOPY)

        png, width, height, scale = _shrunk(grab, area["width"], area["height"])
    finally:
        gdi32.SelectObject(canvas, previous)
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(canvas)
        user32.ReleaseDC(None, screen)
    return Capture(png, width, height, f"the window {title!r}", area, scale, int(handle))
