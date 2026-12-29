"""Prueba de la vinculación con código, en un Linux y sin Bluetooth: un BlueZ de mentira en un D-Bus propio.

    dbus-run-session -- python3 engine/tests/linux_pairing_check.py

No toca el adaptador ni el BlueZ de verdad, y no necesita permisos. No prueba que el móvil enseñe el código:
eso solo se ve con un móvil.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "vendor/muse-gadget-sdk/linux/src"), str(ROOT / "engine/tools/wsl"), str(ROOT / "engine/tests")]
A, B = "/org/bluez/hci0/dev_AA", "/org/bluez/hci0/dev_BB"


def device_side() -> None:
    """El lado de la app: el servidor del SDK con los cambios de ``pair_wsl``."""
    import pair_wsl
    from musegadget import ble_server
    os.environ[pair_wsl.AGAIN] = "-"        # como con un móvil ya conocido: el código, antes que nada
    pair_wsl.CODE_TIMEOUT_S, pair_wsl.PAIR_GRACE_S = 3, 1
    threading.Thread(target=pair_wsl._read_answers, daemon=True).start()
    pair_wsl.secure_server()
    server = ble_server.BleServer("Muse", lambda data: print("WRITE", data.decode(), flush=True), lambda: None)
    server.open()
    server.run()


def first_phone(bus, seen, check, until, later, signal) -> None:
    """El programa entero con un móvil nuevo: el código durante la espera, y volver a empezar si la conexión se cae."""
    import dbus
    import test_pair_wsl
    from musegadget import ble_setup, identity
    seen.update(app=None, agent=None, paired=[], bonds=True)
    folder = tempfile.TemporaryDirectory()
    windows, linux = Path(folder.name, "windows"), Path(folder.name, "linux")
    windows.mkdir()
    env = {**os.environ, "MUSEGADGET_STATE_DIR": str(linux), "MUSEGADGET_SDK_TOKEN": test_pair_wsl.TOKEN,
           "PYTHONPATH": str(ROOT / "vendor/muse-gadget-sdk/linux/src"), "PYTHONUNBUFFERED": "1"}
    subprocess.run([sys.executable, "-c", "from musegadget import identity; identity.load_or_create()"],
                   env={**env, "MUSEGADGET_STATE_DIR": str(windows)}, check=True)
    child = subprocess.Popen([sys.executable, str(ROOT / "engine/tools/wsl/pair_wsl.py"), str(windows)], env=env,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    lines: list[str] = []
    threading.Thread(target=lambda: [lines.append(line.strip()) for line in child.stdout], daemon=True).start()
    assembler, heard = ble_setup.ChunkAssembler(), []

    def on_value(interface, changed, invalidated) -> None:
        if "Value" in changed and (message := assembler.feed(bytes(changed["Value"]))) is not None:
            heard.append(json.loads(message))
    bus.add_signal_receiver(on_value, dbus_interface="org.freedesktop.DBus.Properties", signal_name="PropertiesChanged",
                            arg0="org.bluez.GattCharacteristic1")

    class Link:
        """El móvil de ``test_pair_wsl``, pero escribiendo por D-Bus en el servicio de verdad."""
        def handle_message(self, raw: bytes, wait_s: float = 5) -> None:
            before = len(heard)
            char = dbus.Interface(bus.get_object(seen["app"], "/org/musegadget/app0/service0/char0", introspect=False),
                                  "org.bluez.GattCharacteristic1")
            for packet in ble_setup.encode_chunks(raw, 256):
                options = dbus.Dictionary({"device": dbus.ObjectPath(A), "mtu": dbus.UInt16(256)}, signature="sv")
                result = later(lambda packet=packet, options=options, **how: char.WriteValue(
                    dbus.Array(packet, signature="y"), options, **how))
                until(lambda: result)
            if raw.find(b"pairing_encrypted") < 0:
                until(lambda: len(heard) > before, wait_s)

    def flags() -> list[set]:
        app = dbus.Interface(bus.get_object(seen["app"], "/org/musegadget/app0", introspect=False),
                             "org.freedesktop.DBus.ObjectManager")
        found: dict = {}
        result = later(lambda reply_handler, error_handler, timeout: app.GetManagedObjects(
            reply_handler=lambda value: (found.update(value), reply_handler()), error_handler=error_handler, timeout=timeout))
        until(lambda: result)
        return [{str(flag) for flag in found[path]["org.bluez.GattCharacteristic1"]["Flags"]} for path in sorted(found)
                if "org.bluez.GattCharacteristic1" in found[path]]

    def subscribe() -> None:
        char = dbus.Interface(bus.get_object(seen["app"], "/org/musegadget/app0/service0/char1", introspect=False),
                              "org.bluez.GattCharacteristic1")
        result = later(lambda **how: char.StartNotify(**how))
        until(lambda: result)

    from types import SimpleNamespace
    phone = test_pair_wsl.Phone(Link(), SimpleNamespace(heard=heard))
    try:
        check("sin móviles conocidos, el programa se abre", until(lambda: seen["app"] and seen["agent"], 20))
        check("y el saludo no exige el código", flags() == [{"write", "write-without-response"}, {"read", "notify"}])
        subscribe()
        phone.connect()
        check("el saludo no saca ningún código", not seen["paired"] and not any("ZL-" in line for line in lines))
        phone.finish()
        check("con el móvil esperando, sale el código", until(lambda: "ZL-CODIGO 1 123456" in lines))
        check("antes solo se le dijo que esperara", [m.get("status") for m in phone.read()] == ["confirm_required"])
        heard_before = len(heard)
        Link().handle_message(b'{"action": "get_device_info"}', wait_s=1)
        check("mientras se compara no se oye nada", len(heard) == heard_before)
        child.stdin.write("si 1\n")
        child.stdin.flush()
        check("con el sí, recibe el token", until(lambda: phone.read()[-1].get("sdk_token") == test_pair_wsl.TOKEN))

        pid, was = child.pid, seen["app"]
        signal(A, Connected=False)
        check("si se cae antes de acabar, vuelve a empezar solo", until(lambda: seen["app"] != was, 20)
              and child.poll() is None and child.pid == pid)
        check("y entonces exige el código desde el principio",
              flags() == [{"secure-write", "write-without-response"}, {"secure-read", "notify", "secure-notify"}])
        check("la ventana no se anuncia dos veces", sum("Configuración abierta" in line for line in lines) == 1)
        subscribe()
        phone.connect()
        phone.finish()
        check("el móvil ya aceptado entra sin otra pregunta",
              until(lambda: phone.read() and phone.read()[-1].get("sdk_token") == test_pair_wsl.TOKEN)
              and sum(line.startswith("ZL-") for line in lines) == 1)
        if any("Traceback" in line for line in lines):
            check("sin errores", False)
        child.terminate()
        child.wait(15)
        check("al cerrar dice cómo acabó", until(lambda: "Resultado: window_closed" in lines))

        seen.update(app=None, agent=None, known=True)
        child = subprocess.Popen(child.args, env=env, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
        check("con un móvil ya vinculado en ese Linux, el código va siempre antes",
              until(lambda: seen["app"] and seen["agent"], 20) and flags()[0] == {"secure-write", "write-without-response"})
        child.terminate()
        child.wait(15)
    finally:
        if child.poll() is None:
            child.kill()
        if os.environ.get("VERBOSE"):
            print("\n".join(lines))
        folder.cleanup()


def main() -> int:
    import dbus
    import dbus.mainloop.glib
    import dbus.service
    from gi.repository import GLib
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    os.environ["DBUS_SYSTEM_BUS_ADDRESS"] = os.environ["DBUS_SESSION_BUS_ADDRESS"]
    bus = dbus.SystemBus()
    name = dbus.service.BusName("org.bluez", bus)
    props = {"Alias": "PC", "Pairable": dbus.Boolean(False), "Powered": True}
    seen = {"agent": None, "app": None, "paired": [], "busy": 0}

    class Busy(dbus.DBusException):
        _dbus_error_name = "org.bluez.Error.Busy"

    class Root(dbus.service.Object):
        @dbus.service.method("org.freedesktop.DBus.ObjectManager", out_signature="a{oa{sa{sv}}}")
        def GetManagedObjects(self):
            found = {dbus.ObjectPath("/org/bluez/hci0"): {"org.bluez.Adapter1": {"Alias": "PC"}}}
            if seen.get("known"):
                found[dbus.ObjectPath(B)] = {"org.bluez.Device1": {"Paired": dbus.Boolean(True)}}
            return found

    class Manager(dbus.service.Object):
        @dbus.service.method("org.bluez.AgentManager1", in_signature="os", sender_keyword="sender")
        def RegisterAgent(self, path, capability, sender=None):
            seen["agent"] = (sender, str(path), str(capability))

        @dbus.service.method("org.bluez.AgentManager1", in_signature="o")
        def RequestDefaultAgent(self, path):
            seen["default"] = True

    class Adapter(dbus.service.Object):
        @dbus.service.method("org.freedesktop.DBus.Properties", in_signature="ss", out_signature="v")
        def Get(self, interface, key):
            return props[key]

        @dbus.service.method("org.freedesktop.DBus.Properties", in_signature="ssv")
        def Set(self, interface, key, value):
            if key == "Pairable" and value and seen["busy"] < 4:     # como BlueZ, aún con el cambio anterior
                seen["busy"] += 1
                raise Busy("")
            props[str(key)] = value

        @dbus.service.method("org.bluez.GattManager1", in_signature="oa{sv}", sender_keyword="sender")
        def RegisterApplication(self, path, options, sender=None):
            seen["app"] = sender

        @dbus.service.method("org.bluez.GattManager1", in_signature="o")
        def UnregisterApplication(self, path):
            pass

        @dbus.service.method("org.bluez.LEAdvertisingManager1", in_signature="oa{sv}")
        def RegisterAdvertisement(self, path, options):
            pass

        @dbus.service.method("org.bluez.LEAdvertisingManager1", in_signature="o")
        def UnregisterAdvertisement(self, path):
            pass

    class Device(dbus.service.Object):
        @dbus.service.method("org.bluez.Device1", async_callbacks=("done", "failed"))
        def Pair(self, done, failed):
            seen["paired"].append(self._object_path)
            if not seen.get("bonds"):
                return done()
            sender, path, _ = seen["agent"]

            def bonded():
                self.PropertiesChanged("org.bluez.Device1", {"Paired": dbus.Boolean(True)}, [])
                done()
            dbus.Interface(bus.get_object(sender, path, introspect=False), "org.bluez.Agent1").RequestConfirmation(
                self._object_path, dbus.UInt32(123456), reply_handler=bonded, error_handler=failed, timeout=40)

        @dbus.service.signal("org.freedesktop.DBus.Properties", signature="sa{sv}as")
        def PropertiesChanged(self, interface, changed, invalidated):
            pass

    objects = [Root(bus, "/"), Manager(bus, "/org/bluez"), Adapter(bus, "/org/bluez/hci0")]
    devices = {path: Device(bus, path) for path in (A, B)}
    loop = GLib.MainLoop()
    threading.Thread(target=loop.run, daemon=True).start()

    child = subprocess.Popen([sys.executable, __file__, "device"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    lines: list[str] = []
    threading.Thread(target=lambda: [lines.append(line.strip()) for line in child.stdout], daemon=True).start()
    failed = []

    def check(what: str, ok: bool) -> None:
        print("OK " if ok else "MAL", what)
        if not ok:
            failed.append(what)

    def until(test, seconds: float = 5) -> bool:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if test():
                return True
            time.sleep(0.02)
        return bool(test())

    def later(call) -> dict:
        """Llama al agente sin bloquear: la respuesta llega cuando el dueño contesta."""
        result: dict = {}

        def start():
            call(reply_handler=lambda *a: result.update(ok=True),
                 error_handler=lambda e: result.update(ok=False, error=e.get_dbus_name()), timeout=20)
            return False
        GLib.idle_add(start)
        return result

    def say(text: str) -> None:
        child.stdin.write(text + "\n")
        child.stdin.flush()

    def signal(path: str, **changed) -> None:
        GLib.idle_add(lambda: devices[path].PropertiesChanged(
            "org.bluez.Device1", {key: dbus.Boolean(value) for key, value in changed.items()}, []) and False)

    try:
        check("hay agente del código y es el de por defecto", until(lambda: seen["agent"] and seen.get("default")))
        check("DisplayYesNo", seen["agent"][2] == "DisplayYesNo")
        check("se puede crear vínculo, aunque el adaptador esté ocupado al principio",
              until(lambda: props["Pairable"]) and seen["busy"] == 4)
        sender, path, _ = seen["agent"]
        agent = dbus.Interface(bus.get_object(sender, path, introspect=False), "org.bluez.Agent1")
        app = dbus.Interface(bus.get_object(sender, "/org/musegadget/app0", introspect=False),
                             "org.freedesktop.DBus.ObjectManager")
        found: dict = {}
        GLib.idle_add(lambda: app.GetManagedObjects(reply_handler=lambda value: found.update(value),
                                                    error_handler=print) and False)
        until(lambda: found)
        flags = {str(path)[-1]: {str(flag) for flag in ifaces["org.bluez.GattCharacteristic1"]["Flags"]}
                 for path, ifaces in found.items() if "org.bluez.GattCharacteristic1" in ifaces}
        check("escribir exige la conexión autenticada", flags["0"] == {"secure-write", "write-without-response"})
        check("leer y recibir también", flags["1"] == {"secure-read", "notify", "secure-notify"})

        for method, args in (("RequestAuthorization", (A,)), ("RequestPinCode", (A,)), ("RequestPasskey", (A,)),
                             ("AuthorizeService", (A, "x")), ("DisplayPinCode", (A, "1"))):
            result = later(lambda method=method, args=args, **how: getattr(agent, method)(*args, **how))
            until(lambda: result)
            check(f"{method} se rechaza", result.get("error") == "org.bluez.Error.Rejected")

        signal(A, Connected=True)
        time.sleep(0.4)
        check("al conectar se deja que el código lo pida el móvil", A not in seen["paired"])
        check("si no lo pide, lo pide el PC", until(lambda: seen["paired"] == [A]))
        signal(A, Connected=False)
        signal(A, Connected=True)
        check("la segunda vez lo pide el PC al momento", until(lambda: seen["paired"] == [A, A], 0.7))

        late = later(lambda **how: agent.RequestConfirmation(A, dbus.UInt32(42), **how))
        check("el código sale con seis cifras", until(lambda: "ZL-CODIGO 1 000042" in lines))
        other = later(lambda **how: agent.RequestConfirmation(B, dbus.UInt32(7), **how))
        until(lambda: other)
        check("otro aparato a la vez se rechaza", other.get("ok") is False)
        until(lambda: late, 6)
        check("sin respuesta no hay vínculo", late.get("ok") is False and child.poll() is None)
        say("si 1")             # llega tarde: no puede valer para la siguiente
        good = later(lambda **how: agent.RequestConfirmation(A, dbus.UInt32(123456), **how))
        until(lambda: "ZL-CODIGO 2 123456" in lines)
        time.sleep(0.3)
        check("un sí atrasado no vale para otro código", not good)
        say("si 2")
        check("con el sí del dueño, sí", until(lambda: good.get("ok") is True))
        signal(A, Paired=True)
        time.sleep(0.3)
        again = later(lambda **how: agent.RequestConfirmation(B, dbus.UInt32(7), **how))
        until(lambda: again)
        check("hecho el vínculo, no entra otro", again.get("ok") is False)

        write = dbus.Interface(bus.get_object(sender, "/org/musegadget/app0/service0/char0", introspect=False),
                               "org.bluez.GattCharacteristic1")
        for device, text in ((B, "malo"), (None, "nadie"), (A, "bueno")):
            options = {"device": dbus.ObjectPath(device)} if device else {}
            result = later(lambda options=options, text=text, **how: write.WriteValue(
                dbus.Array(text.encode(), signature="y"), dbus.Dictionary(options, signature="sv"), **how))
            until(lambda: result)
        check("solo se oye al aparato aceptado", until(lambda: "WRITE bueno" in lines)
              and "WRITE malo" not in lines and "WRITE nadie" not in lines)
        child.terminate()
        child.wait(10)
        check("al cerrar, el adaptador queda como estaba", not props["Pairable"])
        first_phone(bus, seen, check, until, later, signal)
    finally:
        child.kill()
    del objects, name
    return 1 if failed else 0


if __name__ == "__main__":
    if sys.argv[1:] == ["device"]:
        device_side()
    else:
        code = main()
        sys.stdout.flush()
        os._exit(code)
