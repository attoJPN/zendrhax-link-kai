"""La salida larga de un comando, completa.

Un mensaje a Muse no puede pasar de 96 KiB por flujo, y antes lo que no cabía
se perdía: de una compilación llegaba el principio y no el final, que es
donde está el error. Ahora, cuando la salida no cabe:

- se guarda entera en un archivo de la carpeta de datos, y
- a Muse le llega el principio, el final y la ruta de ese archivo, que puede
  leer por líneas (``file.text``) o registrar (``file.grep``) sin que se le
  pregunte al dueño: es la salida de un comando que ya se le dejó ejecutar.

Los archivos se borran a los 7 días y, si entre todos pasan de 500 MB, se
borran los más antiguos. De una salida de más de 200 MB solo se guardan los
primeros 200 MB.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from datetime import datetime
from pathlib import Path

log = logging.getLogger(__name__)

MAX_SHOWN_BYTES = 96 * 1024         # lo que cabe en el mensaje, por flujo (el límite del SDK)
HEAD_BYTES = 16 * 1024              # de una salida que no cabe se enseña este principio…
TAIL_BYTES = 64 * 1024              # …y este final, que es donde suele estar el error
MAX_SAVED_BYTES = 200 * 1024 ** 2
KEEP_DAYS = 7
MAX_TOTAL_BYTES = 500 * 1024 ** 2
PRUNE_EVERY_S = 3600.0

NOTE = ("The output did not fit in one message: you got its beginning and its end. All of it is in the "
        "file named here, on the PC: read it by lines with file.text (offset, limit) or search it with "
        "file.grep. The owner is not asked for those files. They are kept 7 days.")


class Outputs:
    """La carpeta donde se guardan las salidas que no caben."""

    def __init__(self, folder: Path, clock=time.time) -> None:
        self.folder = Path(folder)
        self._clock = clock
        self._lock = threading.Lock()
        self._pruned_at = 0.0
        self._active: set[Path] = set()
        self._used: int | None = None

    def new_path(self, stream: str) -> Path:
        """Un archivo nuevo para un flujo (``stdout`` o ``stderr``)."""
        with self._lock:
            now = self._clock()
            self.folder.mkdir(parents=True, exist_ok=True)
            self._prune(now)
            stamp = datetime.fromtimestamp(now).strftime("%Y-%m-%d %H-%M-%S")
            while (path := self.folder / f"{stamp} {os.urandom(2).hex()} {stream}.txt").exists():
                pass
            return path

    def open_stream(self, stream: str):
        path = self.new_path(stream)
        with self._lock:
            file = open(path, "xb", buffering=0)
            self._active.add(path)
            return path, file

    def write(self, file, data: bytes) -> int:
        # Se contabiliza cada bloque, también si stdout y stderr se escriben a la vez.
        with self._lock:
            if self._used is None or self._used + len(data) > MAX_TOTAL_BYTES:
                self._prune(self._clock(), reserve=len(data))
            if self._used is None or self._used + len(data) > MAX_TOTAL_BYTES:
                raise OSError("output storage quota reached")
            written = file.write(data)
            self._used += written
            return written

    def finished(self, path: Path) -> None:
        with self._lock:
            self._active.discard(path)

    def holds(self, path: object) -> bool:
        """Si ``path`` es uno de estos archivos, de verdad dentro de la carpeta (no un enlace a otro sitio)."""
        if not isinstance(path, str) or not os.path.isabs(path):
            return False
        try:
            real = os.path.normcase(os.path.realpath(path))
            folder = os.path.normcase(os.path.realpath(self.folder))
            return os.path.isfile(real) and os.path.dirname(real) == folder
        except OSError:
            return False

    def _prune(self, now: float, reserve: int = 0) -> None:
        if not reserve and now - self._pruned_at < PRUNE_EVERY_S and self._used is not None:
            return
        self._pruned_at = now
        try:
            files = sorted(((p.stat(), p) for p in self.folder.iterdir()
                            if p.is_file() and not p.is_symlink()), key=lambda pair: pair[0].st_mtime)
            total = sum(info.st_size for info, _ in files)
            for info, path in files:
                if path in self._active:
                    continue
                if now - info.st_mtime > KEEP_DAYS * 86400 or total + reserve > MAX_TOTAL_BYTES:
                    try:
                        path.unlink()
                        total -= info.st_size
                    except OSError:
                        continue
            self._used = total
        except OSError:
            self._used = None


class Spool:
    """Recoge un flujo: el principio y el final en memoria y, en cuanto no cabe, todo en un archivo."""

    def __init__(self, outputs: Outputs | None, stream: str) -> None:
        self._outputs = outputs
        self._stream = stream
        self._lock = threading.Lock()
        self._file = None
        self._closed = False
        self._spilled = False
        self.head = bytearray()
        self.tail = bytearray()
        self.total = 0
        self.saved = 0
        self.path: Path | None = None

    @property
    def data(self) -> bytes:
        return bytes(self.head)

    def add(self, chunk: bytes) -> None:
        with self._lock:
            if self._closed:            # un nieto que sigue escribiendo cuando el comando ya terminó
                return
            self.total += len(chunk)
            room = MAX_SHOWN_BYTES - len(self.head)
            if room > 0:
                self.head.extend(chunk[:room])
            if self.total <= MAX_SHOWN_BYTES:
                return
            rest = chunk
            if not self._spilled:       # acaba de dejar de caber: lo que había pasa al archivo
                self._spilled = True
                rest = chunk[max(room, 0):]
                self.tail.extend(self.head)
                self._open()
                self._write(bytes(self.head))
            self.tail.extend(rest)
            if len(self.tail) > 2 * TAIL_BYTES:
                del self.tail[:-TAIL_BYTES]
            self._write(rest)

    def _open(self) -> None:
        if self._outputs is None:
            return
        try:
            self.path, self._file = self._outputs.open_stream(self._stream)
        except OSError as exc:
            log.warning("the whole output could not be kept: %s", exc.strerror or type(exc).__name__)
            self.path, self._file = None, None

    def _write(self, data: bytes) -> None:
        if self._file is None:
            return
        data = data[:max(0, MAX_SAVED_BYTES - self.saved)]
        try:
            written = self._outputs.write(self._file, data)
            self.saved += written
            if written != len(data):
                raise OSError("incomplete output write")
        except OSError as exc:
            log.warning("the whole output could not be kept: %s", exc.strerror or type(exc).__name__)
            self._close_file()

    def _close_file(self) -> None:
        if self._file is not None:
            try:
                self._file.close()
            except OSError:
                pass
            self._outputs.finished(self.path)
            self._file = None

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._close_file()

    def peek(self, limit: int) -> tuple[str, int]:
        """Lo último que ha llegado, sin cerrar nada, y cuántos bytes van en total."""
        with self._lock:
            kept = self.tail if self._spilled else self.head
            last, total = bytes(kept[-limit:]), self.total
        if total > limit and b"\n" in last[:-1]:        # empieza a mitad de una línea
            last = last[last.index(b"\n") + 1:]
        return last.decode("utf-8", errors="replace"), total

    def shown(self) -> tuple[str, bool]:
        """El texto que cabe en el mensaje y si se dejó algo fuera. Llamar después de ``close``."""
        if self.total <= MAX_SHOWN_BYTES:
            text = bytes(self.head).decode("utf-8", errors="replace")
            if len(json.dumps(text)) - 2 <= MAX_SHOWN_BYTES:
                return text, False
            # Cabe en bytes pero no en el mensaje (texto no latino, que JSON escribe más largo):
            # se guarda entero ahora, que aún está en memoria.
            if self._outputs is not None and self.path is None:
                self._open()
                self._write(bytes(self.head))
                self._close_file()
        head = bytes(self.head[:HEAD_BYTES])
        if b"\n" in head:
            head = head[:head.rindex(b"\n") + 1]
        rest = self.tail if self._spilled else self.head[len(head):]
        tail = bytes(rest[-TAIL_BYTES:])
        if len(rest) > TAIL_BYTES and b"\n" in tail[:-1]:    # empieza a mitad de una línea
            tail = tail[tail.index(b"\n") + 1:]
        first, last = head.decode("utf-8", errors="replace"), tail.decode("utf-8", errors="replace")
        while True:
            left_out = max(0, self.total - len(first.encode("utf-8", errors="replace"))
                           - len(last.encode("utf-8", errors="replace")))
            where = (f"all {self.total} bytes are in {self.path}" if self.path and self.saved >= self.total
                     else f"the first {self.saved} of {self.total} bytes are in {self.path}" if self.path
                     else f"{self.total} bytes in all; the rest was not kept")
            text = f"{first}\n\n[... about {left_out} bytes left out here; {where} ...]\n\n{last}"
            if len(json.dumps(text)) - 2 <= MAX_SHOWN_BYTES or (not first and len(last) < 64):
                return text, True
            if len(first) > 1024:       # primero se recorta el principio; el final importa más
                first = first[:len(first) // 2]
                first = first[:first.rindex("\n") + 1] if "\n" in first else ""
            elif first:
                first = ""
            else:
                last = last[len(last) // 4:]
                last = last[last.index("\n") + 1:] if "\n" in last[:-1] else last
