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

Con un móvil nuevo, el código sale durante esa espera: el saludo va por una
conexión todavía abierta y, antes de soltar el token o de aceptar una cuenta, se
compara el código y se tira todo lo que llegó sin él. Eso se intenta una vez y
solo si este Linux no tiene ningún vínculo; si no sale bien, el programa vuelve a
empezar exigiendo el código desde el primer mensaje.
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
SETTLE_S = 0.3              # con el código ya aceptado, lo que pudiera quedar en camino de antes
AGAIN = "ZL_AGAIN"          # al volver a empezar: el móvil ya aceptado, o "-"
UNTIL = "ZL_UNTIL"          # y hasta cuándo sigue abierta la misma ventana
ASKED = "ZL_ASKED"
LEAST_WINDOW_S = 120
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
        # El primer intento con un móvil nuevo: el saludo llega sin cifrar y el código se compara después.
        self.open = False
        self.over = False           # ese intento se acabó: ya no vale nada de lo suyo
        self.waiting = False        # mientras se compara el código no se oye nada
        self._settled = threading.Event()

    def comparing(self) -> bool:
        return self._busy

    def bonded(self, device: str) -> None:
        """El vínculo con ese aparato quedó hecho: ya no se acepta otro."""
        with self._lock:
            self._bonded = self._bonded or (device == self.device and not self.over)
            if self._bonded:
                self._settled.set()

    def failed(self) -> None:
        """No hubo vínculo: que no se espere más."""
        self._settled.set()

    def end(self) -> None:
        """El móvil del primer intento se fue. Aunque vuelva, lo hará por otra conexión, que puede no estar cifrada."""
        with self._lock:
            self.over = True
        self._settled.set()

    def bond(self, device: str, timeout_s: float) -> bool:
        """Espera a que ese aparato quede vinculado, en esta misma conexión y con el código que aceptó el dueño."""
        self._settled.wait(timeout_s)
        return self.accepted(device)

    def compare(self, device: str, code: int) -> bool:
        with self._lock:
            if self._busy or self._bonded or self.over:     # aceptado pero sin vínculo (el móvil dijo que no): se puede repetir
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
        if device is None or device != self.device:
            return False
        return not self.open or (self._bonded and not self.over)

    def kept(self) -> str | None:
        return self.device if self._bonded else None

    def keep(self, device: str) -> None:
        """El que ya se aceptó con su código antes de volver a empezar."""
        self.device, self._bonded = device, True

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
            yes = self._code_now() if gate.open else gate.confirm(_server.device() if _server is not None else None)
            if yes is False:
                _declined()
            if yes is None:
                super().send_status("pairing_confirm_timeout", generation)
                if self._pairing.is_current(generation):        # si no, ya hay otro intento
                    self._pairing.reset()
                    self._transport.disconnect(DISCONNECT_AFTER_ERROR_S)
                if gate.open:
                    _server.start_over()
                return
        super().send_status(status, generation)

    def _code_now(self) -> bool | None:
        """El móvil está esperando: ahora se compara el código. Lo que llegó antes de él no cuenta: pudo mandarlo otro."""
        device = _server.device()
        gate.waiting = True
        if device is None:
            return None
        _server.ask_code(device)
        if not gate.bond(device, CONFIRM_TIMEOUT_S):
            return None
        time.sleep(SETTLE_S)
        self._forget_queued()
        gate.waiting = False
        return True if gate.accepted(_server.device()) else None

    def _forget_queued(self) -> None:
        self._assembler.reset()
        stopping = False
        while True:
            try:
                stopping = self._inbox.get_nowait() is None or stopping
            except queue.Empty:
                break
        if stopping:
            self._inbox.put(None)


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
            super().__init__(bus, service, index, uuid, flags if gate.open else secured, on_write)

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
            gate.open = AGAIN not in os.environ and not self._knows_a_phone()
            log.info("the code is compared %s", "while the phone waits" if gate.open else "before anything else")
            GLib.idle_add(self._open_pairing)       # con el bucle en marcha, después de que el SDK lo cierre
            super().run()

        def _knows_a_phone(self) -> bool:
            """Con un vínculo ya hecho, otro aparato podría hacerse pasar por ese sin cifrar: entonces no se abre."""
            try:
                known = dbus.Interface(self._bus.get_object(ble_server.BLUEZ_SERVICE, "/"),
                                       "org.freedesktop.DBus.ObjectManager").GetManagedObjects()
            except dbus.DBusException as err:
                log.warning("the bonds could not be read: %s", err.get_dbus_name())
                return True
            devices = [found[ble_server.DEVICE_IFACE] for found in known.values() if ble_server.DEVICE_IFACE in found]
            return any(device.get("Paired") or device.get("Bonded") for device in devices)

        def ask_code(self, path: str) -> None:
            """Desde cualquier hilo: que BlueZ pida ya el código a ese móvil."""
            def failed(err) -> None:
                log.info("pairing request: %s", err.get_dbus_name())
                if err.get_dbus_name() != "org.bluez.Error.InProgress":     # si no, lo ha pedido también el móvil
                    gate.failed()

            def ask() -> bool:
                device = dbus.Interface(self._bus.get_object(ble_server.BLUEZ_SERVICE, path), ble_server.DEVICE_IFACE)
                device.Pair(timeout=60, reply_handler=lambda: gate.bonded(path), error_handler=failed)
                return False
            GLib.idle_add(ask)

        def start_over(self) -> None:
            """El primer intento no salió: se vuelve a empezar como siempre, tras dar tiempo a que el móvil lo lea."""
            gate.end()
            GLib.timeout_add(1000, lambda: self.stop() and False)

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
            if gate.waiting or gate.over:
                log.warning("a write before the code was accepted was ignored")
                return
            super()._handle_write(value, options)

        def _handle_device_change(self, interface, changed, invalidated, path=None):
            # Cualquier cambio de conexión, no solo «se fue»: BlueZ junta los que van muy seguidos.
            ended = (gate.open and not gate.over and "Connected" in changed
                     and (gate.waiting or gate.device is not None) and str(path) in (self.device(), gate.device))
            if ended:
                gate.end()
            super()._handle_device_change(interface, changed, invalidated, path=path)
            if ended:
                self.start_over()
                return
            if changed.get("Paired"):
                gate.bonded(str(path))
            if changed.get("Connected") and not gate.open:
                # Lo normal es que el código lo pida el móvil, al encontrar el servicio cerrado: así Android guarda lo
                # que iba a escribir y sigue solo. Si no lo pide, o ya falló una vez, lo pide el PC.
                self._attempts += 1
                attempt, wait_s = self._attempts, PAIR_GRACE_S if self._attempts == 1 else 0
                GLib.timeout_add(int(wait_s * 1000), lambda: self._ask_code(str(path), attempt))
            elif "Connected" in changed and not gate.open:
                self._attempts += 1         # el que esperaba ya no está

        def _ask_code(self, path: str, attempt: int) -> bool:
            if attempt == self._attempts and not gate.comparing():
                device = dbus.Interface(self._bus.get_object(ble_server.BLUEZ_SERVICE, path), ble_server.DEVICE_IFACE)
                device.Pair(timeout=60, reply_handler=lambda: log.info("the phone is bonded"),
                            error_handler=lambda err: log.info("pairing request: %s", err.get_dbus_name()))
            return False

    ble_server.Characteristic = SecureCharacteristic
    ble_server.BleServer = SecureServer


def _again(until: float) -> None:
    """El mismo programa desde el principio, en la misma ventana, exigiendo el código desde el primer mensaje.

    El móvil que el dueño ya aceptó y quedó vinculado no se pregunta otra vez: el servicio cerrado solo oye a quien
    tiene la clave de ese vínculo.
    """
    os.environ[AGAIN] = gate.kept() or "-"
    os.environ[UNTIL], os.environ[ASKED] = str(until), str(_asked)
    log.info("starting over: the code is asked first")
    sys.stdout.flush()
    os.execv(sys.executable, [sys.executable, *sys.argv])


def main(windows_state: Path, force: bool) -> int:
    global _asked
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

    again, _asked = os.environ.get(AGAIN), int(os.environ.get(ASKED, "0"))
    until = float(os.environ.get(UNTIL) or time.monotonic() + pair_module.SETUP_WINDOW_S)
    if again and again != "-":
        gate.keep(again)

    def on_open(window) -> None:
        if again:           # la app ya sabe que está abierta
            return
        print(f"Configuración abierta {window.timeout_s // 60} minutos como {window.ble_name}. "
              "En la app de Muse: Ajustes > Dispositivos > Añadir dispositivo.", flush=True)

    threading.Thread(target=_read_answers, daemon=True).start()
    confirm_on_this_pc()
    secure_server()
    try:
        left = max(LEAST_WINDOW_S, int(until - time.monotonic())) if again else pair_module.SETUP_WINDOW_S
        result = pair(on_open=on_open, force=force, timeout_s=left)
    except BluetoothUnavailable as err:
        print(f"{err}\nResultado: failed", flush=True)
        return 1
    if result.outcome is PairOutcome.WINDOW_CLOSED and gate.over and not _server.broken:
        _again(until)
    broken = result.outcome is PairOutcome.WINDOW_CLOSED and _server is not None and _server.broken
    print(f"Resultado: {'failed' if broken else result.outcome.value}", flush=True)
    if result.outcome is not PairOutcome.PAIRED:
        return 1
    shutil.copyfile(state / config.PAIRING_FILE, windows_state / config.PAIRING_FILE)
    print(f"Emparejado copiado a {windows_state}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), "--force" in sys.argv[2:]))
