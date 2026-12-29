"""Pone el Python que va dentro del instalador en ``engine/.python/<versión>``.

Es el paquete oficial de python.org para Windows de 64 bits, fijado por su versión y su huella. No instala nada en el
PC ni toca el Python que ya haya: solo descomprime una carpeta, que git no guarda. De él sale ``engine/.venv``, así
que las pruebas corren con el mismo Python que se reparte (``installer/build.ps1`` lo comprueba).

    python tools/get_python.py           # lo pone si falta y dice dónde está
    python tools/get_python.py --check   # solo dice si está (sale con 1 si no)
    python tools/get_python.py --version # solo dice qué versión es

Para subir de versión: cambiar ``engine/.python-version`` y ``SHA256`` (python.org la da en
``https://www.python.org/ftp/python/<versión>/windows-<versión>.json``), y volver a crear ``engine/.venv``.
"""

from __future__ import annotations

import hashlib
import io
import os
import shutil
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[1] / "engine"
VERSION = (ENGINE / ".python-version").read_text(encoding="ascii").strip()
SHA256 = "3cc72b5a42e613a1927f9fcf8c595760164fb488ec86db37bda4d6c6f0e75d6e"     # python-3.14.11-amd64.zip
PACKAGE = f"https://www.python.org/ftp/python/{VERSION}/python-{VERSION}-amd64.zip"
MAX_PACKAGE = 120 * 1024 * 1024
FOLDER = ENGINE / ".python"
TARGET = FOLDER / VERSION


def good() -> bool:
    return (TARGET / "python.exe").is_file()


def fetch() -> None:
    with urllib.request.urlopen(PACKAGE, timeout=300) as answer:
        package = answer.read(MAX_PACKAGE + 1)
    if len(package) > MAX_PACKAGE or hashlib.sha256(package).hexdigest() != SHA256:
        raise SystemExit("The Python package is not the expected one: nothing was copied.")
    FOLDER.mkdir(parents=True, exist_ok=True)
    # Se descomprime aparte y se pone de una vez: un corte a medias no deja un Python incompleto en su sitio.
    # Carpeta corriente, no ``mkdtemp``: aquella nace con permisos solo para este usuario, y el contenedor de
    # Microsoft y el modo aislado tienen que poder leer este Python.
    partial = FOLDER / f"partial-{os.getpid()}"
    partial.mkdir()
    try:
        with zipfile.ZipFile(io.BytesIO(package)) as files:
            files.extractall(partial)
        if not (partial / "python.exe").is_file():
            raise SystemExit("The Python package does not have what was expected: nothing was copied.")
        for wait in (0.5, 1, 2, 4, 8, 16, None):        # el antivirus mira lo recién escrito y no deja moverlo aún
            try:
                partial.rename(TARGET)
                break
            except PermissionError:
                if wait is None:
                    raise
                time.sleep(wait)
    finally:
        shutil.rmtree(partial, ignore_errors=True)


def main() -> int:
    if "--version" in sys.argv[1:]:
        print(VERSION)
        return 0
    if "--check" in sys.argv[1:]:
        print(f"Python {VERSION}: " + ("ok" if good() else "missing"))
        return 0 if good() else 1
    if not good():
        fetch()
    print(TARGET)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
