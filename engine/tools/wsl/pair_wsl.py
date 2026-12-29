"""Empareja con la app de Muse desde WSL usando el SDK oficial sin modificar.

Windows no puede emitir el anuncio Bluetooth que la app espera, así que el
emparejado (que solo se hace una vez) se hace aquí con BlueZ. Usa la misma
identidad y el mismo token que el motor de Windows y deja ``pairing.json``
en su carpeta de estado (el motor lo cifra en cuanto lo ve).

El token de Windows está cifrado y aquí no se puede leer: la app lo pasa en
``MUSEGADGET_SDK_TOKEN``. A mano, se pide por el teclado y no se guarda.

El SDK manda el token al móvil en cuanto la vinculación se confirma, y en el
modo de la comunidad la confirma cualquier aparato cercano que complete el
saludo. Aquí el móvil se identifica antes con el propio Bluetooth: la conexión
tiene que ir cifrada y autenticada (``secure-*``, LE Secure Connections), y
para eso los dos aparatos enseñan el mismo código de seis cifras. El dueño
lo compara con el de su móvil; el de otro aparato, o el de alguien en medio,
no coincide. Sin ese sí no hay vínculo, y sin vínculo el servicio no acepta
ni un byte. Un aparato que el dueño ya aceptó así otra vez conserva su clave:
entonces no hay código nuevo y se le pregunta antes de soltar el token.

El SDK de Linux da la vinculación por confirmada en el móvil, y así la app de
Muse apenas espera. Aquí se usa el otro modo del mismo protocolo, el de los
aparatos con botón (``confirm_press``): el móvil espera un minuto a que
alguien confirme en el aparato, y el botón es el sí del dueño en la app.
"""

from __future__ import annotations

import getpass
import logging
import os
import queue
import shutil
import sys
import threading
import time
from pathlib import Path

from musegadget import config
from musegadget import pair as pair_module
from musegadget import pairing as pairing_module
from musegadget.ble_setup import DISCONNECT_AFTER_ERROR_S, BluetoothUnavailable, SetupController
from musegadget.pair import PairOutcome, pair
from musegadget.pairing import PairingSession

# El Bluetooth corta un emparejado que lleva 30 s parado: se contesta antes, o se vuelve a intentar.
CODE_TIMEOUT_S = 27
CONFIRM_TIMEOUT_S = 57      # el móvil se rinde a los 60 s
PAIR_GRACE_S = 4            # lo que se le da al móvil para pedir él el código
CODE = "ZL-CODIGO"          # «ZL-CODIGO <n> <código>»: el asistente de Windows se lo enseña al dueño
ASK = "ZL-CONFIRMAR"        # «ZL-CONFIRMAR <n>»: un móvil aceptado con código en otra ocasión
AGENT_PATH = "/org/musegadget/agent0"
AGENT_IFACE = "org.bluez.Agent1"
BUSY = "org.bluez.Error.Busy"
BUSY_TRIES = 50             # de 200 ms
# Lo que el SDK deja abierto a cualquiera, aquí solo por una conexión autenticada con el código.
SECURE_FLAGS = {"read": ("secure-read",), "write": ("secure-write",), "notify": ("notify", "secure-notify"),
                "write-without-response": ("write-without-response",)}
log = logging.getLogger("pair_wsl")
_answers: "queue.Queue[str]" = queue.Queue()
_asking = threading.Lock()
_asked = 0


def _read_answers() -> None:
    for line in sys.stdin:
        _answers.put(line.strip().lower())
    _answers.put("")


def ask_owner(what: str, detail: str, timeout_s: float) -> bool | None:
    """Una pregunta numerada: un «sí» que llega tarde, para otra pregunta, no vale. ``None``: no contestó."""
    global _asked
    with _asking:
        _asked += 1
        number = _asked
        print(f"{what} {number} {detail}".rstrip(), flush=True)
        deadline = time.monotonic() + timeout_s
        while (left := deadline - time.monotonic()) > 0:
            try:
                answer = _answers.get(timeout=left).split()
            except queue.Empty:
                break
            if not answer:          # la app se fue
                return False
            if answer[1:] == [str(number)]:
                return {"si": True, "no": False}.get(answer[0])     # otra cosa: no contestó a tiempo
        return None


def _declined() -> None:
    print("Resultado: declined", flush=True)
    os._exit(4)


class Gate:
    """Qué aparato aceptó el dueño comparando el código. Solo uno por vinculación."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._busy = False
        self._bonded = False
        self.device: str | None = None

    def comparing(self) -> bool:
        return self._busy

    def bonded(self, device: str) -> None:
        """El vínculo con ese aparato quedó hecho: ya no se acepta otro."""
        with self._lock:
            self._bonded = self._bonded or device == self.device

    def compare(self, device: str, code: int) -> bool:
        with self._lock:
            if self._busy or self._bonded:      # aceptado pero sin vínculo (el móvil dijo que no): se puede repetir
                return False
            self._busy = True
        try:
            yes = ask_owner(CODE, f"{code:06d}", CODE_TIMEOUT_S)
            if yes:
                self.device = device
        finally:
            self._busy = False
        if yes is False:
            _declined()
        return bool(yes)

    def accepted(self, device: str | None) -> bool:
        return device is not None and device == self.device

    def confirm(self, device: str | None) -> bool | None:
        """El sí del dueño para ese aparato; el que ya dio en esta ventana vale. ``None``: no contestó."""
        if self.accepted(device):
            return True
        if device is None or self.device is not None:       # se fue, o el dueño aceptó otro
            return False if device else None
        yes = ask_owner(ASK, "", CONFIRM_TIMEOUT_S)
        if yes:
            self.device = device        # si el móvil ya se había rendido, al volver no se pregunta otra vez
        return yes


gate = Gate()
_server = None


class _AskedSession(PairingSession):
    """La sesión del SDK, pero el token solo sale hacia el móvil que aceptó el dueño."""

    def encrypt_status(self, status: str, generation: int = 0) -> dict | None:
        if status == "pairing_confirmed" and self._sdk_token:
            if _server is None or not gate.accepted(_server.device()):
                return None
        return super().encrypt_status(status, generation)


class _AskedController(SetupController):
    """El del SDK, con el paso del botón: avisa al móvil de que espere y pregunta al dueño."""

    def send_status(self, status: str, generation: int = 0) -> None:
        if status == "pairing_confirmed":
            super().send_status("confirm_required", generation)
            yes = gate.confirm(_server.device() if _server is not None else None)
            if yes is False:
                _declined()
            if yes is None:
                super().send_status("pairing_confirm_timeout", generation)
                if self._pairing.is_current(generation):        # si no, ya hay otro intento
                    self._pairing.reset()
                    self._transport.disconnect(DISCONNECT_AFTER_ERROR_S)
                return
        super().send_status(status, generation)


def confirm_on_this_pc() -> None:
    """El modo ``confirm_press`` del protocolo, sin tocar los archivos del SDK, que trae el otro."""
    pairing_module.POLICY_APP = pairing_module.POLICY_BUTTON
    pair_module.PairingSession = _AskedSession
    pair_module.SetupController = _AskedController


def secure_server():
    """``BleServer`` del SDK, sin tocar su archivo: exige la conexión autenticada y pone el agente del código."""
    import dbus
    import dbus.service
    from gi.repository import GLib
    from musegadget import ble_server

    class Rejected(dbus.DBusException):
        _dbus_error_name = "org.bluez.Error.Rejected"

    class Agent(dbus.service.Object):
        """Solo vale comparar el código: cualquier otra forma de emparejar se rechaza."""

        @dbus.service.method(AGENT_IFACE, in_signature="ou", out_signature="", async_callbacks=("done", "failed"))
        def RequestConfirmation(self, device, passkey, done, failed):
            def work() -> None:
                yes = gate.compare(str(device), int(passkey))
                GLib.idle_add(lambda: (done() if yes else failed(Rejected("the owner did not accept")), False)[1])
            threading.Thread(target=work, name="compare-code", daemon=True).start()

        @dbus.service.method(AGENT_IFACE, in_signature="o", out_signature="")
        def RequestAuthorization(self, device):
            raise Rejected("a code is required")

        @dbus.service.method(AGENT_IFACE, in_signature="os", out_signature="")
        def AuthorizeService(self, device, uuid):
            raise Rejected("not offered here")

        @dbus.service.method(AGENT_IFACE, in_signature="o", out_signature="s")
        def RequestPinCode(self, device):
            raise Rejected("a code is required")

        @dbus.service.method(AGENT_IFACE, in_signature="o", out_signature="u")
        def RequestPasskey(self, device):
            raise Rejected("a code is required")

        @dbus.service.method(AGENT_IFACE, in_signature="ouq", out_signature="")
        def DisplayPasskey(self, device, passkey, entered):
            raise Rejected("a code is required")

        @dbus.service.method(AGENT_IFACE, in_signature="os", out_signature="")
        def DisplayPinCode(self, device, pincode):
            raise Rejected("a code is required")

        @dbus.service.method(AGENT_IFACE, in_signature="", out_signature="")
        def Cancel(self):
            pass

        @dbus.service.method(AGENT_IFACE, in_signature="", out_signature="")
        def Release(self):
            pass

    class SecureCharacteristic(ble_server.Characteristic):
        def __init__(self, bus, service, index, uuid, flags, on_write=None) -> None:
            secured = [name for flag in flags for name in SECURE_FLAGS[flag]]   # una nueva en el SDK: se para aquí
            super().__init__(bus, service, index, uuid, secured, on_write)

    class SecureServer(ble_server.BleServer):
        def __init__(self, *args, **kwargs) -> None:
            global _server
            super().__init__(*args, **kwargs)
            self.broken = False
            self._tries = 0
            self._attempts = 0
            _server = self

        def _fatal(self, what: str, err: Exception) -> None:
            self.broken = True          # no es que se acabara el tiempo
            super()._fatal(what, err)

        def device(self) -> str | None:
            with self._lock:
                return self._device_path

        def run(self) -> None:
            GLib.idle_add(self._open_pairing)       # con el bucle en marcha, después de que el SDK lo cierre
            super().run()

        def _open_pairing(self) -> bool:
            try:
                self._agent = Agent(self._bus, AGENT_PATH)
                manager = dbus.Interface(self._bus.get_object(ble_server.BLUEZ_SERVICE, "/org/bluez"),
                                         "org.bluez.AgentManager1")
                manager.RegisterAgent(AGENT_PATH, "DisplayYesNo")
                manager.RequestDefaultAgent(AGENT_PATH)
            except dbus.DBusException as err:
                self._fatal("the pairing code could not be set up", err)
                return False
            if self._allow_bonds():
                GLib.timeout_add(200, self._allow_bonds)
            return False

        def _allow_bonds(self) -> bool:
            """Permite crear vínculos. ``True``: BlueZ aún aplica el «no» que acaba de poner el SDK; se repite."""
            adapter = dbus.Interface(self._bus.get_object(ble_server.BLUEZ_SERVICE, self._adapter_path),
                                     ble_server.DBUS_PROP_IFACE)
            try:
                adapter.Set(ble_server.ADAPTER_IFACE, "Pairable", dbus.Boolean(True))
            except dbus.DBusException as err:
                self._tries += 1
                if err.get_dbus_name() == BUSY and self._tries < BUSY_TRIES:
                    return True
                self._fatal("pairing could not be turned on", err)
            return False

        def _handle_write(self, value: bytes, options: dict) -> None:
            writer = str(options.get("device", ""))
            if not writer or self.device() not in (None, writer) or gate.device not in (None, writer):
                log.warning("a write from another device was ignored")
                return
            super()._handle_write(value, options)

        def _handle_device_change(self, interface, changed, invalidated, path=None):
            super()._handle_device_change(interface, changed, invalidated, path=path)
            if changed.get("Paired"):
                gate.bonded(str(path))
            if changed.get("Connected"):
                # Lo normal es que el código lo pida el móvil, al encontrar el servicio cerrado: así Android guarda lo
                # que iba a escribir y sigue solo. Si no lo pide, o ya falló una vez, lo pide el PC.
                self._attempts += 1
                attempt, wait_s = self._attempts, PAIR_GRACE_S if self._attempts == 1 else 0
                GLib.timeout_add(int(wait_s * 1000), lambda: self._ask_code(str(path), attempt))
            elif "Connected" in changed:
                self._attempts += 1         # el que esperaba ya no está

        def _ask_code(self, path: str, attempt: int) -> bool:
            if attempt == self._attempts and not gate.comparing():
                device = dbus.Interface(self._bus.get_object(ble_server.BLUEZ_SERVICE, path), ble_server.DEVICE_IFACE)
                device.Pair(timeout=60, reply_handler=lambda: log.info("the phone is bonded"),
                            error_handler=lambda err: log.info("pairing request: %s", err.get_dbus_name()))
            return False

    ble_server.Characteristic = SecureCharacteristic
    ble_server.BleServer = SecureServer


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
    confirm_on_this_pc()
    secure_server()
    try:
        result = pair(on_open=on_open, force=force)
    except BluetoothUnavailable as err:
        print(f"{err}\nResultado: failed", flush=True)
        return 1
    broken = result.outcome is PairOutcome.WINDOW_CLOSED and _server is not None and _server.broken
    print(f"Resultado: {'failed' if broken else result.outcome.value}", flush=True)
    if result.outcome is not PairOutcome.PAIRED:
        return 1
    shutil.copyfile(state / config.PAIRING_FILE, windows_state / config.PAIRING_FILE)
    print(f"Emparejado copiado a {windows_state}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), "--force" in sys.argv[2:]))
