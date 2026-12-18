"""El portapapeles de verdad, en una estación de ventanas propia: tiene su portapapeles, no el del dueño.

Lo lanza ``test_clipboard_native`` en otro proceso. Escribe en la salida un JSON con lo que vio."""
import ctypes
import json
import struct
import sys
from ctypes import wintypes

sys.path.insert(0, sys.argv[1])
user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.CreateWindowStationW.restype = wintypes.HANDLE
user32.CreateWindowStationW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
user32.SetProcessWindowStation.argtypes = [wintypes.HANDLE]
user32.CreateDesktopW.restype = wintypes.HANDLE
user32.CreateDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
                                  ctypes.c_void_p]
user32.SetThreadDesktop.argtypes = [wintypes.HANDLE]
station = user32.CreateWindowStationW(None, 0, 0x37F, None)
if not station or not user32.SetProcessWindowStation(station):
    print(json.dumps({"skip": "no window station"}))
    sys.exit(0)
desktop = user32.CreateDesktopW("zl-prueba", None, None, 0, 0x01FF, None)
if not desktop or not user32.SetThreadDesktop(desktop):
    print(json.dumps({"skip": "no desktop"}))
    sys.exit(0)

# Windows le pone nombre a la estación (la de los procesos sin escritorio de esta sesión). Si por lo que fuera
# siguiéramos en la del dueño (WinSta0), no se toca nada.
user32.GetProcessWindowStation.restype = wintypes.HANDLE
user32.GetUserObjectInformationW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                             ctypes.POINTER(wintypes.DWORD)]
name, needed = ctypes.create_unicode_buffer(256), wintypes.DWORD()
user32.GetUserObjectInformationW(user32.GetProcessWindowStation(), 2, name, ctypes.sizeof(name), ctypes.byref(needed))
if not name.value or name.value.lower() == "winsta0":
    print(json.dumps({"skip": "still on the owner's window station"}))
    sys.exit(0)

from musewin import clipboard  # noqa: E402  (después de cambiar de estación: nada toca el portapapeles del dueño)


def wipe() -> None:
    """Lo que dejara aquí una pasada anterior: esta estación dura mientras alguien de la sesión la use."""
    api = clipboard._api()[0]
    if api.OpenClipboard(None):
        api.EmptyClipboard()
        api.CloseClipboard()


wipe()


def put(text: str, marks: list, keep_owner: bool = False):
    """Pone un texto con marcas de privacidad, como haría otro programa."""
    api, kernel32, _ = clipboard._api()
    owner = api.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, wintypes.HWND(-3), None, None, None)
    assert api.OpenClipboard(owner) and api.EmptyClipboard()

    def block(raw: bytes):
        handle = kernel32.GlobalAlloc(2, len(raw))
        ctypes.memmove(kernel32.GlobalLock(handle), raw, len(raw))
        kernel32.GlobalUnlock(handle)
        return handle

    assert api.SetClipboardData(13, block((text + "\0").encode("utf-16-le")))
    for name, raw in marks:
        assert api.SetClipboardData(api.RegisterClipboardFormatW(name), block(raw)), name
    api.CloseClipboard()
    if not keep_owner:
        api.DestroyWindow(owner)


seen = {"empty": [clipboard.read()["kind"], clipboard.peek()[0]], "wrote": clipboard.write("hola ñ"),
        "read": clipboard.read(), "peek": list(clipboard.peek()), "again": clipboard.write("segundo")}
seen["read_again"] = clipboard.read().get("text")
seen["marks"] = []
for name, raw in (("ExcludeClipboardContentFromMonitorProcessing", b"\0"), ("Clipboard Viewer Ignore", b"\0"),
                  ("CanIncludeInClipboardHistory", struct.pack("<I", 0)),
                  ("CanUploadToCloudClipboard", struct.pack("<I", 0)),
                  ("CanIncludeInClipboardHistory", struct.pack("<I", 1)),
                  ("CanIncludeInClipboardHistory", b"\0")):         # más corta de lo debido: no se lee, es privada
    put("SECRETO", [(name, raw)])
    seen["marks"].append([name, len(raw), raw != struct.pack("<I", 1), clipboard.read()["kind"], clipboard.peek()[0]])
put("de un programa", [], keep_owner=True)
program = clipboard._owner_program()
seen["owner"] = [program.endswith(".exe"), clipboard.read(lambda name: name == program)["kind"],
                 clipboard.peek(lambda name: name == program)[0], clipboard.read(lambda name: False)["kind"]]
wipe()
print(json.dumps(seen))
