"""Qué hay en el portapapeles, para el dueño: Ctrl+V solo dice «pegar», y lo que se pega puede ser cualquier cosa.

Solo va a la ventana de permiso del PC. A Muse no se le da, ni se apunta en Actividad.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes

MAX_SHOWN = 300
_TEXT, _FILES, _BITMAP, _DIB, _DIBV5 = 13, 15, 2, 8, 17
_PASTES = ({"ctrl", "v"}, {"ctrl", "shift", "v"}, {"ctrl", "alt", "v"}, {"shift", "insert"})
_SAME = {"control": "ctrl"}


def pastes(keys) -> bool:
    """Si esas teclas pegan lo que haya en el portapapeles."""
    return {_SAME.get(key, key) for key in keys} in _PASTES


def _api():
    user32, kernel32, shell32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32"), ctypes.WinDLL("shell32")
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.GetClipboardData.argtypes, user32.GetClipboardData.restype = [wintypes.UINT], ctypes.c_void_p
    user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
    kernel32.GlobalLock.argtypes, kernel32.GlobalLock.restype = [ctypes.c_void_p], ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalSize.argtypes, kernel32.GlobalSize.restype = [ctypes.c_void_p], ctypes.c_size_t
    shell32.DragQueryFileW.argtypes = [ctypes.c_void_p, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
    return user32, kernel32, shell32


def sequence() -> int:
    """Un número que cambia cada vez que cambia el portapapeles."""
    try:
        return int(ctypes.WinDLL("user32").GetClipboardSequenceNumber())
    except (AttributeError, OSError):
        return 0


def peek() -> tuple[str, str]:
    """Qué se pegaría: la clase (``text``, ``files``, ``image``, ``empty``, ``private``, ``other``, ``unknown``)
    y, si es texto o archivos, cómo empieza."""
    try:
        user32, kernel32, shell32 = _api()
        if not user32.OpenClipboard(None):
            return "unknown", ""
    except (AttributeError, OSError):
        return "unknown", ""
    try:
        # Los gestores de contraseñas marcan así lo que copian: se dice que es privado, no qué es.
        mark = user32.RegisterClipboardFormatW("ExcludeClipboardContentFromMonitorProcessing")
        if mark and user32.IsClipboardFormatAvailable(mark):
            return "private", ""
        if user32.IsClipboardFormatAvailable(_TEXT):
            data = user32.GetClipboardData(_TEXT)
            spot = kernel32.GlobalLock(data) if data else None
            if not spot:
                return "unknown", ""
            try:
                size = kernel32.GlobalSize(data) // 2
                text = ctypes.wstring_at(spot, size).split("\0", 1)[0]
            finally:
                kernel32.GlobalUnlock(data)
            return "text", text if len(text) <= MAX_SHOWN else f"{text[:MAX_SHOWN]}… ({len(text)})"
        if user32.IsClipboardFormatAvailable(_FILES):
            data = user32.GetClipboardData(_FILES)
            count = shell32.DragQueryFileW(data, 0xFFFFFFFF, None, 0) if data else 0
            names = []
            for index in range(min(count, 5)):
                room = ctypes.create_unicode_buffer(1024)
                shell32.DragQueryFileW(data, index, room, 1024)
                names.append(room.value)
            return "files", ", ".join(names) + (f"… ({count})" if count > 5 else "")
        if any(user32.IsClipboardFormatAvailable(kind) for kind in (_BITMAP, _DIB, _DIBV5)):
            return "image", ""
        return ("other", "") if user32.CountClipboardFormats() else ("empty", "")
    finally:
        user32.CloseClipboard()
