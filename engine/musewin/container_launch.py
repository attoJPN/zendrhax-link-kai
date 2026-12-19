"""Lanza un programa dentro de un contenedor de Microsoft (Microsoft Execution Containers, MXC).

Lo usa el motor para los comandos de Muse cuando el dueño enciende el nivel estricto del modo aislado
(``container``):

    python -I -S container_launch.py <wxc-exec.exe> <política.json> <programa> <argumentos...>

- ``wxc-exec.exe`` es el ejecutor de Microsoft (``tools/get_mxc.py``). Crea el contenedor con una pieza del propio
  Windows 11 (BaseContainer), sin administrador y con la cuenta del dueño.
- La política la escribe el motor para este lanzamiento: las carpetas donde el programa puede escribir, las que
  solo puede leer y las que tiene negadas, y si llega a los programas del PC por ``localhost``. Lo que no esté ahí,
  Windows se lo niega; solo se leen sin nombrarlas las carpetas de Windows y de Archivos de programa.
- Aquí se le añaden el comando, la carpeta de trabajo y el entorno de este proceso, que el contenedor no hereda
  solo. Eso va a un archivo junto a la política (el entorno puede llevar claves), en una carpeta que el contenedor
  tiene negada, y se borra al terminar.
- Internet queda abierto; la red de casa y ``localhost`` no, salvo que la política lo pida. El portapapeles y
  teclear por el dueño quedan negados. La pantalla queda abierta: sin ella no arrancan git, node ni PowerShell.
- Lo que el programa deje en marcha muere con él: el contenedor se cierra al acabar.
- Si algo de esto falla, el programa no se ejecuta: se sale con 125 y el motivo por la salida de errores.

Solo usa la biblioteca estándar: se ejecuta con ``-I`` y no carga nada del motor.
"""

from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys

FAILED = 125
VERSION = "1.0.0"       # el contrato estable de MXC


def config(policy: dict, argv: list[str], cwd: str, env: dict) -> dict:
    """Lo que se le pide a MXC: la política del motor más este comando, su carpeta y su entorno."""
    listed = {name: value for name, value in env.items() if name and not name.startswith("=")}
    listed.setdefault("SYSTEMROOT", "C:\\Windows")          # MXC no arranca sin estas dos
    listed.setdefault("LOCALAPPDATA", os.path.join(os.path.expanduser("~"), "AppData", "Local"))
    return {
        "version": VERSION,
        "containment": "processcontainer",
        "process": {"commandLine": subprocess.list2cmdline(argv), "cwd": cwd, "timeout": 0,
                    "env": [f"{name}={value}" for name, value in listed.items()]},
        "filesystem": {"readwritePaths": list(policy.get("readwrite") or []),
                       "readonlyPaths": list(policy.get("readonly") or []),
                       "deniedPaths": list(policy.get("denied") or [])},
        "network": {"egress": {"default": "allow"},
                    "ingress": {"default": "deny", "hostLoopback": "allow" if policy.get("loopback") else "deny"}},
        # Con la pantalla cortada no arrancan git, node ni PowerShell (0xC0000142).
        "ui": {"disable": False, "clipboard": "none", "injection": False},
        "processContainer": {"capabilities": ["internetClient"]},
    }


def _give_up(why: str) -> int:
    sys.stderr.write(f"isolated mode: the command was not run ({why})\n")
    sys.stderr.flush()
    return FAILED


def _stream(number: int):
    """La entrada o la salida de este proceso, para dársela tal cual al programa."""
    try:
        os.fstat(number)
    except OSError:
        return subprocess.DEVNULL
    return number


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        return _give_up("no command given")
    runner, policy_file, command = argv[0], argv[1], argv[2:]
    request = policy_file + ".run"
    try:
        try:
            with open(policy_file, encoding="utf-8") as file:
                policy = json.load(file)
            if not isinstance(policy, dict):
                raise ValueError("not a policy")
        except (OSError, ValueError) as exc:
            return _give_up(f"the container policy could not be read: {type(exc).__name__}")
        try:
            with open(request, "w", encoding="utf-8") as file:
                json.dump(config(policy, command, os.getcwd(), dict(os.environ)), file)
            child = subprocess.Popen([runner, request], stdin=_stream(0), stdout=_stream(1), stderr=_stream(2))
        except OSError as exc:
            return _give_up(f"the Microsoft container could not be started: {type(exc).__name__}")
        try:
            code = child.wait()
        except BaseException:
            child.kill()
            raise
    finally:
        for path in (request, policy_file):
            try:
                os.unlink(path)
            except OSError:
                pass
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except (OSError, ValueError, AttributeError):
            pass
    ctypes.WinDLL("kernel32").ExitProcess(code & 0xFFFFFFFF)     # el código entero, también los de Windows
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
