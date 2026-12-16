"""Que el adaptador prestado lo use este Linux, aunque haya otros encendidos.

Todos los Linux de WSL comparten núcleo: al aparecer el adaptador, el servicio de Bluetooth de cada uno
intenta quedárselo y gana el más rápido. Cada servicio necesita una dirección L2CAP fija del adaptador (ATT,
PSM 31) y, si está ocupada, lo deja. Aquí se ocupa mientras el adaptador aparece, los demás desisten, y al
soltarla arranca el de este Linux. No se toca nada de los otros.
"""

from __future__ import annotations

import fcntl
import socket
import struct
import subprocess
import sys
import time

ATT_PSM = 31
HCIGETDEVINFO = 0x800448D3


def address() -> str:
    """La dirección de hci0, o "" si aún no la tiene."""
    info = bytearray(struct.pack("=H", 0) + bytes(254))
    with socket.socket(socket.AF_BLUETOOTH, socket.SOCK_RAW, socket.BTPROTO_HCI) as sock:
        try:
            fcntl.ioctl(sock.fileno(), HCIGETDEVINFO, info)
        except OSError:
            return ""
    found = ":".join(f"{byte:02X}" for byte in reversed(info[10:16]))
    return "" if found == "00:00:00:00:00:00" else found


def hold(where: str, seconds: float) -> socket.socket | None:
    end = time.monotonic() + seconds
    while True:
        sock = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_SEQPACKET, socket.BTPROTO_L2CAP)
        try:
            sock.bind((where, ATT_PSM))
            return sock
        except OSError:
            sock.close()
            if time.monotonic() > end:
                return None
            time.sleep(0.2)


def main() -> int:
    where = address()
    if not where:
        return 1
    subprocess.run(["rmmod", "btusb"], stderr=subprocess.DEVNULL, check=False)     # quien lo tuviera, lo suelta
    held = hold(where, 10)
    subprocess.run(["modprobe", "btusb"], check=False)
    if held is None:
        return 1
    end = time.monotonic() + 12
    while not address() and time.monotonic() < end:
        time.sleep(0.2)
    time.sleep(5)           # que los demás lo intenten y desistan
    held.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
