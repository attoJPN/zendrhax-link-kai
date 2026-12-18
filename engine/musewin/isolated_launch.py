"""Lanza un programa aislado: con el nivel de integridad Bajo de Windows, una barrera propia y sin portapapeles.

Lo usa el motor para los comandos de Muse cuando el dueño enciende el modo aislado (``isolation``):

    python -I isolated_launch.py <programa> <argumentos...>

- El programa nace con una copia del token del dueño bajada al nivel Bajo: Windows no le deja leer lo que lleve la
  marca de «cerrado», ni escribir fuera de lo que lleve la de «abierto». Sus hijos heredan el nivel, y ninguno
  puede subírselo ni quitar las marcas.
- Su token es además «restringido»: Windows comprueba cada acceso dos veces, la segunda contra una lista con los
  mismos grupos del dueño más uno que solo existe aquí (``BARRIER``). Una carpeta que niegue todo a ``BARRIER``
  queda cerrada para lo que lanza Muse y para nadie más: ni el dueño ni los procesos de nivel Bajo de otras apps
  llevan ese grupo. Así se cierran las carpetas de las apps excluidas sin que dejen de funcionar. El precio: a
  un token restringido Windows no le presta su TLS (schannel), así que ``curl.exe`` y las descargas de PowerShell
  y de .NET fallan; git (con OpenSSL), node, npm y Python siguen.
- Va dentro de un trabajo (job) que le prohíbe leer el portapapeles y tocar las ventanas de otros programas. Del
  trabajo no se sale.
- Si algo de esto falla, el programa no se ejecuta: se sale con 125 y el motivo por la salida de errores.

Solo usa la biblioteca estándar: se ejecuta con ``-I`` y no carga nada del motor.
"""

from __future__ import annotations

import ctypes
import subprocess
import sys
from ctypes import byref, wintypes

LOW = "S-1-16-4096"
# El grupo que solo llevan los programas aislados: el SID de servicio de «ZendrhaxLinkIsolated», que no existe.
BARRIER = "S-1-5-80-425295839-828553144-1094770117-2686978323-1959376250"
RESTRICT = True                 # las pruebas lo apagan para hacer de «otro proceso de nivel Bajo»
UI_LIMITS = 0x1 | 0x2           # JOB_OBJECT_UILIMIT_HANDLES | JOB_OBJECT_UILIMIT_READCLIPBOARD
FAILED = 125

_MAXIMUM_ALLOWED = 0x02000000
_TOKEN_INTEGRITY_LEVEL = 25
_TOKEN_USER, _TOKEN_GROUPS = 1, 2
_SE_GROUP_DENY_ONLY = 0x10
_SE_GROUP_INTEGRITY = 0x20
_STARTF_USESTDHANDLES = 0x100
_FLAGS = 0x4 | 0x200 | 0x400 | 0x08000000   # suspendido, grupo propio, entorno Unicode, sin ventana
_JOB_UI = 4                                 # JobObjectBasicUIRestrictions


class _SidAndAttributes(ctypes.Structure):
    _fields_ = [("Sid", ctypes.c_void_p), ("Attributes", wintypes.DWORD)]


class _StartupInfo(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("reserved", wintypes.LPWSTR), ("desktop", wintypes.LPWSTR),
                ("title", wintypes.LPWSTR), ("x", wintypes.DWORD), ("y", wintypes.DWORD),
                ("width", wintypes.DWORD), ("height", wintypes.DWORD), ("columns", wintypes.DWORD),
                ("rows", wintypes.DWORD), ("fill", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("show", wintypes.WORD), ("reserved2", wintypes.WORD), ("reserved3", ctypes.c_void_p),
                ("stdin", wintypes.HANDLE), ("stdout", wintypes.HANDLE), ("stderr", wintypes.HANDLE)]


class _ProcessInfo(ctypes.Structure):
    _fields_ = [("process", wintypes.HANDLE), ("thread", wintypes.HANDLE),
                ("pid", wintypes.DWORD), ("tid", wintypes.DWORD)]


def _libraries():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.GetStdHandle.restype = wintypes.HANDLE
    kernel.GetStdHandle.argtypes = [wintypes.DWORD]
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel.ResumeThread.argtypes = [wintypes.HANDLE]
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel.ExitProcess.argtypes = [wintypes.UINT]
    advapi.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                           ctypes.POINTER(wintypes.DWORD)]
    advapi.CreateRestrictedToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                             wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p,
                                             ctypes.POINTER(wintypes.HANDLE)]
    advapi.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    advapi.DuplicateTokenEx.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                        ctypes.POINTER(wintypes.HANDLE)]
    advapi.ConvertStringSidToSidW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p)]
    advapi.GetLengthSid.argtypes = [ctypes.c_void_p]
    advapi.GetLengthSid.restype = wintypes.DWORD
    advapi.SetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    advapi.CreateProcessAsUserW.argtypes = [
        wintypes.HANDLE, wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, wintypes.BOOL,
        wintypes.DWORD, ctypes.c_void_p, wintypes.LPCWSTR, ctypes.POINTER(_StartupInfo), ctypes.POINTER(_ProcessInfo)]
    return kernel, advapi


def _give_up(step: str) -> None:
    sys.stderr.write(f"isolated mode: the command was not run ({step} failed, Windows error "
                     f"{ctypes.get_last_error()})\n")
    sys.stderr.flush()
    sys.exit(FAILED)


def _token_part(advapi, token, kind: int):
    need = wintypes.DWORD()
    advapi.GetTokenInformation(token, kind, None, 0, byref(need))
    data = ctypes.create_string_buffer(need.value)
    advapi.GetTokenInformation(token, kind, data, need, byref(need)) or _give_up("reading the token")
    return data


def barred_token(advapi, own) -> wintypes.HANDLE:
    """El token del dueño, restringido a sus mismos grupos más ``BARRIER``.

    Como la lista lleva todo lo que el token ya tenía, lo único que cambia es lo que niegue algo a ``BARRIER``."""
    user, groups = _token_part(advapi, own, _TOKEN_USER), _token_part(advapi, own, _TOKEN_GROUPS)
    sids = [ctypes.cast(user, ctypes.POINTER(_SidAndAttributes))[0].Sid]
    count = ctypes.cast(groups, ctypes.POINTER(wintypes.DWORD))[0]
    listed = ctypes.cast(ctypes.addressof(groups) + ctypes.sizeof(ctypes.c_void_p), ctypes.POINTER(_SidAndAttributes))
    for index in range(count):
        if not listed[index].Attributes & (_SE_GROUP_DENY_ONLY | _SE_GROUP_INTEGRITY):
            sids.append(listed[index].Sid)
    barrier = ctypes.c_void_p()
    advapi.ConvertStringSidToSidW(BARRIER, byref(barrier)) or _give_up("naming the barrier")
    sids.append(barrier.value)
    checked = (_SidAndAttributes * len(sids))(*[_SidAndAttributes(sid, 0) for sid in sids])
    made = wintypes.HANDLE()
    advapi.CreateRestrictedToken(own, 0, 0, None, 0, None, len(sids), checked, byref(made)) \
        or _give_up("restricting the token")
    return made


def low_token(kernel, advapi) -> wintypes.HANDLE:
    """Una copia del token de este proceso, con la barrera y bajada al nivel Bajo."""
    own, low, sid = wintypes.HANDLE(), wintypes.HANDLE(), ctypes.c_void_p()
    advapi.OpenProcessToken(kernel.GetCurrentProcess(), _MAXIMUM_ALLOWED, byref(own)) or _give_up("opening the token")
    source = barred_token(advapi, own) if RESTRICT else own
    advapi.DuplicateTokenEx(source, _MAXIMUM_ALLOWED, None, 2, 1, byref(low)) or _give_up("copying the token")
    advapi.ConvertStringSidToSidW(LOW, byref(sid)) or _give_up("naming the level")
    label = _SidAndAttributes(sid, _SE_GROUP_INTEGRITY)
    size = ctypes.sizeof(label) + advapi.GetLengthSid(sid)
    advapi.SetTokenInformation(low, _TOKEN_INTEGRITY_LEVEL, byref(label), size) or _give_up("lowering the level")
    return low


def main(argv: list[str]) -> int:
    if not argv:
        sys.stderr.write("isolated mode: no command given\n")
        return FAILED
    kernel, advapi = _libraries()
    token = low_token(kernel, advapi)
    job = kernel.CreateJobObjectW(None, None) or _give_up("creating the job")
    limits = wintypes.DWORD(UI_LIMITS)
    kernel.SetInformationJobObject(job, _JOB_UI, byref(limits), ctypes.sizeof(limits)) or _give_up("limiting the job")
    start = _StartupInfo()
    start.cb = ctypes.sizeof(start)
    start.flags = _STARTF_USESTDHANDLES
    start.stdin, start.stdout, start.stderr = (kernel.GetStdHandle(n & 0xFFFFFFFF) for n in (-10, -11, -12))
    made = _ProcessInfo()
    line = ctypes.create_unicode_buffer(subprocess.list2cmdline(argv))
    advapi.CreateProcessAsUserW(token, None, line, None, None, True, _FLAGS, None, None,
                                byref(start), byref(made)) or _give_up("starting the program")
    if not kernel.AssignProcessToJobObject(job, made.process):
        error = ctypes.get_last_error()
        kernel.TerminateProcess(made.process, FAILED)       # aún no ha ejecutado nada: nació suspendido
        ctypes.set_last_error(error)
        _give_up("putting it in the job")
    kernel.ResumeThread(made.thread)
    kernel.WaitForSingleObject(made.process, 0xFFFFFFFF)
    code = wintypes.DWORD()
    kernel.GetExitCodeProcess(made.process, byref(code))
    sys.stdout.flush()
    sys.stderr.flush()
    kernel.ExitProcess(code.value)      # el código entero, también los de Windows (0xC000013A…)
    return code.value


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
