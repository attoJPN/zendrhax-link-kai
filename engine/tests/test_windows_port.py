"""Comprueba las sustituciones para Windows sin Bluetooth, móvil ni red.

Se ejecuta con ``python -m unittest discover -s engine/tests`` desde la raíz.
"""

from __future__ import annotations

import json
import os
import re
import ssl
import sys
import tempfile
import unittest
from pathlib import Path

# Como en un PC de verdad: la carpeta de datos de la app es una carpeta propia y el estado va dentro.
STATE = os.path.join(tempfile.mkdtemp(prefix="musewin-test-"), "state")
os.makedirs(STATE)
os.environ["MUSEGADGET_STATE_DIR"] = STATE
os.environ.pop("MUSEGADGET_SDK_TOKEN", None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import musewin  # noqa: E402,F401
from musewin import bt_name  # noqa: E402

import fcntl  # noqa: E402  (la sustitución)
from musegadget import config, identity, tls  # noqa: E402
from musegadget.ble_framing import ChunkAssembler  # noqa: E402
from musegadget.ble_setup import SetupController  # noqa: E402
from musegadget.pairing import PairingSession  # noqa: E402


class FakeTransport:
    def __init__(self) -> None:
        self.packets: list[bytes] = []

    def send_packets(self, packets: list[bytes]) -> None:
        self.packets += packets

    def mtu(self) -> int:
        return 23

    def disconnect(self, delay: float) -> None:
        pass


class FakeNetwork:
    @staticmethod
    def cached_online() -> bool:
        return True

    @staticmethod
    def is_online() -> bool:
        return True

    @staticmethod
    def current_connection_entry() -> dict:
        return {"ssid": "test", "rssi": -40, "secure": False}


class WindowsPort(unittest.TestCase):
    def test_file_lock_excludes_a_second_holder_until_closed(self):
        path = Path(STATE) / "lock-test"
        first = os.open(path, os.O_RDWR | os.O_CREAT)
        second = os.open(path, os.O_RDWR | os.O_CREAT)
        try:
            fcntl.flock(first, fcntl.LOCK_EX)
            with self.assertRaises(OSError):
                fcntl.flock(second, fcntl.LOCK_EX | fcntl.LOCK_NB)
            os.close(first)
            first = None
            fcntl.flock(second, fcntl.LOCK_EX | fcntl.LOCK_NB)
        finally:
            if first is not None:
                os.close(first)
            os.close(second)

    def test_trust_store_is_read_and_checked(self):
        found = tls.check_trust_store()
        self.assertIsInstance(found, list)
        self.assertIsInstance(tls.client_context(), ssl.SSLContext)

    def test_identity_and_pairing_files_live_in_the_state_dir(self):
        ident = identity.load_or_create()
        self.assertRegex(ident.ble_name, r"^MuseGadget[0-9A-F]{6}$")
        self.assertEqual(identity.load_or_create().mac, ident.mac)
        self.assertTrue((Path(STATE) / config.IDENTITY_FILE).is_file())

        record = {"access_token": "a", "refresh_token": "r", "node_id": ident.setup_node_id}
        config.save_pairing(record)
        saved = config.load_json(config.PAIRING_FILE)
        self.assertTrue(saved.pop("pairing_id"))        # el SDK le pone nombre a cada vinculación
        self.assertEqual(saved, record)
        self.assertRegex(record["node_id"], r"^gadget-[0-9a-f]{6}$")
        self.assertTrue(config.forget_owner())
        self.assertIsNone(config.load_json(config.PAIRING_FILE))
        self.assertEqual(identity.load_or_create().mac, ident.mac)

    def test_setup_answers_device_info_over_a_transport(self):
        ident = identity.load_or_create()
        pairing = PairingSession(
            node_id=ident.setup_node_id, device_id=ident.device_id, mac=ident.mac,
            firmware_version="0.1.0", sdk_token=None,
        )
        transport = FakeTransport()
        controller = SetupController(
            pairing=pairing, identity=ident, version="0.1.0", transport=transport,
            network=FakeNetwork(), provision=lambda credentials, commit: None,
        )
        controller.handle_message(b'{"action":"get_device_info"}')

        assembler = ChunkAssembler()
        message = None
        for packet in transport.packets:
            message = assembler.feed(packet)
        info = json.loads(message)
        self.assertEqual(info["type"], "device_info")
        self.assertEqual(info["model"], "hatch_link")
        self.assertTrue(ident.ble_name.lower().endswith(info["node_id"][-6:]))

    def test_advertised_name_is_readable(self):
        self.assertIsInstance(bt_name.advertised_name(), str)
        for instance_id in bt_name.adapter_instance_ids():
            self.assertTrue(re.match(r"^[A-Z]+\\", instance_id.upper()))


if __name__ == "__main__":
    unittest.main()
