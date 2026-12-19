"""Pone el ejecutor de contenedores de Microsoft en ``engine/musewin/bin/wxc-exec.exe``.

Lo usa el nivel estricto del modo aislado (``engine/musewin/container.py``): los comandos de Muse dentro de un
contenedor de Microsoft (Microsoft Execution Containers, MXC). Es de Microsoft, licencia MIT, firmado por Microsoft
(ver THIRD-PARTY-NOTICES.md). Se saca del paquete ``@microsoft/mxc-sdk`` del registro de npm y se comprueba dos
veces: la huella del paquete y la del archivo. No se instala nada de ese paquete: solo se copia ese archivo. Sin él
la app funciona igual, con el modo aislado de siempre.

    python tools/get_mxc.py           # lo pone si falta o no es el esperado
    python tools/get_mxc.py --check   # solo dice si está bien (sale con 1 si no)
"""

from __future__ import annotations

import hashlib
import io
import sys
import tarfile
import urllib.request
from pathlib import Path

VERSION = "1.2.0"
PACKAGE = f"https://registry.npmjs.org/@microsoft/mxc-sdk/-/mxc-sdk-{VERSION}.tgz"
PACKAGE_SHA256 = "558cf66934a8f0c7f20f5dfd22821ce0f1f65dba0de169cba88defb77135e40d"
MEMBER = "package/bin/x64/wxc-exec.exe"
SHA256 = "9c2b91cee2a44e11b0b34a625effdbdfc241352385f720f2b309309289425f81"     # wxc-exec 1.2.0, 64 bits
MAX_PACKAGE = 80 * 1024 * 1024
TARGET = Path(__file__).resolve().parents[1] / "engine" / "musewin" / "bin" / "wxc-exec.exe"


def good(path: Path = TARGET) -> bool:
    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == SHA256


def fetch() -> None:
    with urllib.request.urlopen(PACKAGE, timeout=120) as answer:
        package = answer.read(MAX_PACKAGE + 1)
    if len(package) > MAX_PACKAGE or hashlib.sha256(package).hexdigest() != PACKAGE_SHA256:
        raise SystemExit("The package is not the expected one: nothing was copied.")
    with tarfile.open(fileobj=io.BytesIO(package), mode="r:gz") as files:
        member = files.extractfile(MEMBER)
        program = member.read() if member is not None else b""
    if hashlib.sha256(program).hexdigest() != SHA256:
        raise SystemExit("The program is not the expected one: nothing was copied.")
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_bytes(program)


def main() -> int:
    if "--check" in sys.argv[1:]:
        print("MXC: " + ("ok" if good() else "missing or not the expected file"))
        return 0 if good() else 1
    if not good():
        fetch()
    print(f"MXC: ok ({TARGET})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
