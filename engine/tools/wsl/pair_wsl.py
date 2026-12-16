"""Empareja con la app de Muse desde WSL usando el SDK oficial sin modificar.

Windows no puede emitir el anuncio Bluetooth que la app espera, así que el
emparejado (que solo se hace una vez) se hace aquí con BlueZ. Usa la misma
identidad y el mismo token que el motor de Windows y deja ``pairing.json``
en su carpeta de estado (el motor lo cifra en cuanto lo ve).

El token de Windows está cifrado y aquí no se puede leer: la app lo pasa en
``MUSEGADGET_SDK_TOKEN``. A mano, se pide por el teclado y no se guarda.

El SDK manda el token al móvil en cuanto la vinculación se confirma, y en el
modo de la comunidad la confirma cualquier aparato cercano que complete el
saludo: no hay botón ni código. Aquí no sale sin el sí del dueño en el PC
(una línea ``si`` por la entrada estándar). La pregunta dice cuántos saludos
hubo: la app de Muse puede repetir el suyo, pero más de uno es una señal.
"""

from __future__ import annotations

import getpass
import logging
import os
import queue
import shutil
import sys
import threading
from pathlib import Path

from musegadget import config
from musegadget import pair as pair_module
from musegadget.pair import PairOutcome, pair
from musegadget.pairing import PairingSession

CONFIRM_TIMEOUT_S = 90
ASK = "ZL-CONFIRMAR"        # el asistente de Windows lo reconoce y pregunta al dueño
_answers: "queue.Queue[str]" = queue.Queue()


def _read_answers() -> None:
    for line in sys.stdin:
        _answers.put(line.strip().lower())
    _answers.put("")


class _AskedSession(PairingSession):
    """La sesión del SDK, pero el token solo sale con el sí del dueño."""

    hellos = 0

    def handle_hello(self, message: dict) -> dict:
        type(self).hellos += 1
        return super().handle_hello(message)

    def encrypt_status(self, status: str, generation: int = 0) -> dict | None:
        if status == "pairing_confirmed" and self._sdk_token:
            print(f"{ASK} {type(self).hellos}", flush=True)
            try:
                answer = _answers.get(timeout=CONFIRM_TIMEOUT_S)
            except queue.Empty:
                answer = ""
            if answer != "si":
                print("Resultado: declined", flush=True)
                os._exit(4)
        return super().encrypt_status(status, generation)


def main(windows_state: Path, force: bool) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s")
    state = config.state_dir()
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    (state / config.OWNED_MARK_FILE).touch(mode=0o600)
    needed = [config.IDENTITY_FILE]
    if not os.environ.get(config.SDK_TOKEN_ENV):
        token = windows_state / config.SDK_TOKEN_FILE
        if token.is_file() and token.read_text(encoding="utf-8").startswith("dpapi:"):
            if not sys.stdin.isatty():
                print("El token SDK está cifrado por Windows; pásalo en MUSEGADGET_SDK_TOKEN.")
                return 1
            os.environ[config.SDK_TOKEN_ENV] = getpass.getpass("Token SDK (no se verá al escribirlo): ").strip()
        else:
            needed.append(config.SDK_TOKEN_FILE)
    for name in needed:
        source = windows_state / name
        if not source.is_file():
            print(f"Falta {name} en {windows_state}; ejecuta antes el motor en Windows.")
            return 1
        shutil.copyfile(source, state / name)
        (state / name).chmod(0o600)

    def on_open(window) -> None:
        print(f"Configuración abierta {window.timeout_s // 60} minutos como {window.ble_name}. "
              "En la app de Muse: Ajustes > Dispositivos > Añadir dispositivo.", flush=True)

    threading.Thread(target=_read_answers, daemon=True).start()
    pair_module.PairingSession = _AskedSession
    result = pair(on_open=on_open, force=force)
    print(f"Resultado: {result.outcome.value}", flush=True)
    if result.outcome is not PairOutcome.PAIRED:
        return 1
    shutil.copyfile(state / config.PAIRING_FILE, windows_state / config.PAIRING_FILE)
    print(f"Emparejado copiado a {windows_state}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), "--force" in sys.argv[2:]))
