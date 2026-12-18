"""Pone la biblioteca Opus que la videollamada necesita en ``engine/musewin/bin/opus.dll``.

El SDK de Muse la pide para el sonido de la videollamada y en Windows no viene con el sistema. Se saca del paquete
``discord.py`` de PyPI, que la trae compilada (Opus es de Xiph.Org, licencia BSD; ver THIRD-PARTY-NOTICES.md), y se
comprueba dos veces: la huella del paquete y la del archivo. No se instala nada de ese paquete: solo se copia ese
archivo. Sin él la app funciona igual, con la llamada solo de voz.

    python tools/get_opus.py           # la pone si falta o no es la esperada
    python tools/get_opus.py --check   # solo dice si está bien (sale con 1 si no)
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

PACKAGE = "discord.py==2.7.1"
WHEEL = "discord_py-2.7.1-py3-none-any.whl"
WHEEL_SHA256 = "849dca2c63b171146f3a7f3f8acc04248098e9e6203412ce3cf2745f284f7439"
MEMBER = "discord/bin/libopus-0.x64.dll"
SHA256 = "c84da836e8d92421ac305842cfe5a724898ed09d340d46b129e210bdc9448131"     # libopus 1.3.1, 64 bits
TARGET = Path(__file__).resolve().parents[1] / "engine" / "musewin" / "bin" / "opus.dll"


def good(path: Path = TARGET) -> bool:
    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == SHA256


def fetch() -> None:
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run([sys.executable, "-I", "-m", "pip", "download", PACKAGE, "--no-deps", "--only-binary", ":all:",
                        "--disable-pip-version-check", "--quiet", "--dest", folder], check=True)
        wheel = Path(folder) / WHEEL
        if hashlib.sha256(wheel.read_bytes()).hexdigest() != WHEEL_SHA256:
            raise SystemExit("The package is not the expected one: nothing was copied.")
        with zipfile.ZipFile(wheel) as package:
            library = package.read(MEMBER)
    if hashlib.sha256(library).hexdigest() != SHA256:
        raise SystemExit("The library is not the expected one: nothing was copied.")
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_bytes(library)


def main() -> int:
    if "--check" in sys.argv[1:]:
        print("Opus: " + ("ok" if good() else "missing or not the expected file"))
        return 0 if good() else 1
    if not good():
        fetch()
    print(f"Opus: ok ({TARGET})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
