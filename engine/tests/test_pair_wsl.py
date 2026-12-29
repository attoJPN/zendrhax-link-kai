"""El paso del «sí» al vincular: un móvil de mentira habla con el servicio del SDK como lo usa ``pair_wsl``.

Sin Bluetooth ni Linux: el lado de BlueZ está en ``linux_pairing_check.py``.
"""

from __future__ import annotations

import hashlib
import json
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ENGINE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ENGINE), str(ENGINE / "tools" / "wsl")]

import musewin  # noqa: E402,F401  (pone el SDK en la ruta)
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402
from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa: E402
from musegadget import ble_setup  # noqa: E402
from musegadget import pair as pair_module  # noqa: E402
from musegadget import pairing  # noqa: E402

import pair_wsl  # noqa: E402

TOKEN = "mgst_" + "b" * 42 + "A"
PHONE, OTHER = "/org/bluez/hci0/dev_AA", "/org/bluez/hci0/dev_BB"


class Phone:
    """Lo que hace la app de Muse con un aparato que pide confirmar en él."""

    def __init__(self, controller: ble_setup.SetupController, transport: "Transport") -> None:
        self.controller, self.transport = controller, transport

    def say(self, message: dict) -> None:
        self.controller.handle_message(json.dumps(message).encode())

    def connect(self) -> dict:
        self.say({"action": "get_device_info"})
        info = self.transport.heard[-1]
        key, nonce = ec.generate_private_key(ec.SECP256R1()), b"n" * 16
        public = pairing.b64url_encode(key.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))
        self.say({"action": "pairing_client_hello", "version": 5, "pairing_auth": info["pairing_auth"],
                  "pairing_policy": info["pairing_policy"], "mobile_pub": public,
                  "mobile_nonce": pairing.b64url_encode(nonce)})
        ready = self.transport.heard[-1]
        transcript = pairing.build_transcript(
            community=True, auth_epoch=0, policy=info["pairing_policy"], device_id=ready["device_id"],
            node_id=ready["node_id"], mac=ready["mac"], firmware_version=ready["firmware_version"], mobile_pub=public,
            device_pub=ready["device_pub"], mobile_nonce=pairing.b64url_encode(nonce), device_nonce=ready["device_nonce"])
        digest = hashlib.sha256(transcript.encode()).digest()
        assert pairing.b64url_encode(digest) == ready["transcript_hash"]
        self.transcript = transcript
        peer = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), pairing.b64url_decode(ready["device_pub"]))
        tx, rx, session = pairing.derive_session_keys(
            key.exchange(ec.ECDH(), peer), nonce, pairing.b64url_decode(ready["device_nonce"]), digest)
        self.tx, self.rx, self.session, self.sent = AESGCM(tx), AESGCM(rx), pairing.b64url_encode(session), 0
        return info

    def send(self, message: dict) -> None:
        sealed = self.tx.encrypt(pairing.record_nonce(0, self.sent), json.dumps(message, separators=(",", ":")).encode(),
                                 pairing.record_aad(self.session, 0, self.sent))
        self.say({"action": "pairing_encrypted", "session_id": self.session, "counter": str(self.sent),
                  "ciphertext": pairing.b64url_encode(sealed[:-16]), "tag": pairing.b64url_encode(sealed[-16:])})
        self.sent += 1

    def finish(self) -> None:
        self.send({"action": "pairing_client_finished"})

    def read(self) -> list[dict]:
        """Lo que puede leer de lo que llegó cifrado en esta sesión."""
        out = []
        for message in self.transport.heard:
            if message.get("session_id") != self.session or "ciphertext" not in message:
                continue
            number = int(message["counter"])
            out.append(json.loads(self.rx.decrypt(
                pairing.record_nonce(1, number), pairing.b64url_decode(message["ciphertext"])
                + pairing.b64url_decode(message["tag"]), pairing.record_aad(self.session, 1, number))))
        return out


class Transport:
    def __init__(self) -> None:
        self.heard: list[dict] = []
        self.cut: list[float] = []
        self._assembler = ble_setup.ChunkAssembler()

    def send_packets(self, packets: list[bytes]) -> None:
        for packet in packets:
            message = self._assembler.feed(packet)
            if message is not None:
                self.heard.append(json.loads(message))

    def mtu(self) -> int:
        return 256

    def disconnect(self, delay: float) -> None:
        self.cut.append(delay)


class Declined(BaseException):
    pass


class OwnerConfirmsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.who, self.questions, self.answer = PHONE, [], True
        self.while_asking = lambda: None
        for patch in (
            mock.patch.object(pairing, "POLICY_APP", pairing.POLICY_APP),       # que vuelvan a su sitio al acabar
            mock.patch.object(pair_module, "PairingSession", pair_module.PairingSession),
            mock.patch.object(pair_module, "SetupController", pair_module.SetupController),
            mock.patch.object(pair_wsl, "gate", pair_wsl.Gate()),
            mock.patch.object(pair_wsl, "_server", SimpleNamespace(device=lambda: self.who)),
            mock.patch.object(pair_wsl, "ask_owner", self.ask),
            mock.patch.object(pair_wsl, "_declined", self.declined),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        pair_wsl.confirm_on_this_pc()
        self.transport = Transport()
        self.session = pair_module.PairingSession(node_id="gadget-1", device_id="d", mac="02:00:00:00:00:01",
                                                  firmware_version="1", sdk_token=TOKEN)
        self.provisioned: list = []
        self.controller = pair_module.SetupController(
            pairing=self.session, identity=SimpleNamespace(setup_node_id="gadget-1"), version="1",
            transport=self.transport, network=SimpleNamespace(cached_online=lambda: True, is_online=lambda: True),
            provision=lambda credentials, commit: self.provisioned.append(credentials))
        self.phone = Phone(self.controller, self.transport)

    def ask(self, what: str, detail: str, timeout_s: float) -> bool | None:
        self.questions.append((what, timeout_s, [message.get("status") for message in self.phone.read()]))
        self.while_asking()
        return self.answer

    def declined(self) -> None:
        raise Declined()

    def statuses(self) -> list[str]:
        return [message["status"] for message in self.phone.read()]

    def assert_no_token(self) -> None:
        self.assertNotIn(TOKEN, json.dumps(self.phone.read()))

    def test_the_phone_is_told_to_wait_before_the_owner_is_asked(self) -> None:
        info = self.phone.connect()
        self.assertEqual(info["pairing_policy"], "confirm_press")
        self.assertIn("confirm_timeout_seconds=60", self.phone.transcript)
        self.phone.finish()
        self.assertEqual([(what, said) for what, _, said in self.questions], [(pair_wsl.ASK, ["confirm_required"])])
        self.assertLess(self.questions[0][1], 60)       # antes de que el móvil se rinda
        self.assertEqual(self.statuses(), ["confirm_required", "pairing_confirmed"])
        self.assertEqual(self.phone.read()[-1]["sdk_token"], TOKEN)

    def test_a_phone_accepted_with_its_code_is_not_asked_about_again(self) -> None:
        pair_wsl.gate.device = PHONE
        self.phone.connect()
        self.phone.finish()
        self.assertEqual(self.questions, [])
        self.assertEqual(self.statuses(), ["confirm_required", "pairing_confirmed"])

    def test_without_an_answer_the_token_stays_and_the_phone_can_try_again(self) -> None:
        self.answer = None
        self.phone.connect()
        self.phone.finish()
        self.assertEqual(self.statuses(), ["confirm_required", "pairing_confirm_timeout"])
        self.assert_no_token()
        self.assertEqual(len(self.transport.cut), 1)
        self.assertFalse(self.session.confirmed)
        # Lo que mandara mientras tanto ya no vale: la sesión se cerró.
        self.phone.send({"action": "provision_v2", "access_token": "a", "refresh_token": "r"})
        self.assertEqual(self.provisioned, [])
        self.answer = True
        self.phone.connect()
        self.phone.finish()
        self.assertEqual(self.phone.read()[-1]["sdk_token"], TOKEN)
        self.assertEqual(len(self.questions), 2)

    def test_a_no_ends_it(self) -> None:
        self.answer = False
        self.phone.connect()
        with self.assertRaises(Declined):
            self.phone.finish()
        self.assert_no_token()

    def test_a_yes_after_the_phone_gave_up_counts_for_its_next_try(self) -> None:
        def gives_up() -> None:
            self.who = None
            self.controller.on_disconnect()
        self.while_asking = gives_up
        self.phone.connect()
        self.phone.finish()
        self.assertEqual(self.statuses(), ["confirm_required"])
        self.assert_no_token()
        self.who = PHONE
        self.phone.connect()
        self.phone.finish()
        self.assertEqual(len(self.questions), 1)
        self.assertEqual(self.phone.read()[-1]["sdk_token"], TOKEN)

    def test_a_late_no_answer_does_not_cut_a_newer_try(self) -> None:
        self.answer = None
        self.while_asking = self.controller.on_disconnect
        self.phone.connect()
        self.phone.finish()
        self.assertEqual(self.transport.cut, [])

    def test_the_yes_is_only_for_the_phone_it_was_about(self) -> None:
        def another_comes() -> None:
            self.who = OTHER
        self.while_asking = another_comes
        self.phone.connect()
        self.phone.finish()
        self.assert_no_token()
        self.assertFalse(pair_wsl.gate.accepted(OTHER))
        with self.assertRaises(Declined):
            self.phone.connect()
            self.phone.finish()
        self.assert_no_token()

    def test_the_session_never_gives_the_token_without_the_yes(self) -> None:
        """Aunque el paso de la pregunta se saltara."""
        self.phone.connect()
        with mock.patch.object(pair_wsl._AskedController, "send_status", ble_setup.SetupController.send_status):
            self.phone.finish()
        self.assertEqual(self.questions, [])
        self.assert_no_token()


class CodeWhileThePhoneWaitsTest(OwnerConfirmsTest):
    """El primer intento con un móvil nuevo: el código se compara durante la espera."""

    def setUp(self) -> None:
        super().setUp()
        pair_wsl.gate.open = True
        self.restarts, self.codes = 0, []
        self.phone_does = self.bonds
        for patch in (mock.patch.object(pair_wsl, "_server", self), mock.patch.object(pair_wsl, "SETTLE_S", 0.05),
                      mock.patch.object(pair_wsl, "CONFIRM_TIMEOUT_S", 0.5)):
            patch.start()
            self.addCleanup(patch.stop)

    # Lo que ``pair_wsl`` usa del servidor de Bluetooth.
    def device(self) -> str | None:
        return self.who

    def start_over(self) -> None:
        pair_wsl.gate.end()
        self.restarts += 1

    def ask_code(self, device: str) -> None:
        self.codes.append((device, self.statuses()))
        self.phone_does()

    def ask(self, what: str, detail: str, timeout_s: float) -> bool | None:
        self.questions.append((what, detail))
        self.while_asking()
        return self.answer

    def bonds(self) -> None:
        if pair_wsl.gate.compare(PHONE, 123456):
            pair_wsl.gate.bonded(PHONE)
        else:
            pair_wsl.gate.failed()

    def assert_starts_over(self, *, kept: str | None = None) -> None:
        self.assert_no_token()
        self.assertEqual(self.provisioned, [])
        self.assertGreaterEqual(self.restarts, 1)
        self.assertEqual(pair_wsl.gate.kept(), kept)

    def inject(self, message: dict) -> None:
        """Lo que otro mete en la conexión, aún sin cifrar, con las claves de esa sesión."""
        with mock.patch.object(self.controller, "handle_message", lambda raw: self.controller._inbox.put(raw)):
            self.phone.send(message)

    def run_queued(self) -> None:
        while not self.controller._inbox.empty():
            message = self.controller._inbox.get()
            if message is not None:
                self.controller.handle_message(message)

    def test_the_phone_is_told_to_wait_before_the_owner_is_asked(self) -> None:
        self.phone.connect()
        self.assertEqual(self.codes, [])        # el saludo no pide nada
        self.phone.finish()
        self.assertEqual(self.codes, [(PHONE, ["confirm_required"])])
        self.assertEqual(self.questions, [(pair_wsl.CODE, "123456")])
        self.assertEqual(self.statuses(), ["confirm_required", "pairing_confirmed"])
        self.assertEqual(self.phone.read()[-1]["sdk_token"], TOKEN)
        self.assertFalse(pair_wsl.gate.waiting)
        self.assertEqual(self.restarts, 0)

    def test_a_phone_accepted_with_its_code_is_not_asked_about_again(self) -> None:
        """Si el código lo pidió antes el móvil, vale; pero hace falta el vínculo, no solo el sí."""
        self.bonds()
        self.phone_does = lambda: None
        self.phone.connect()
        self.phone.finish()
        self.assertEqual(len(self.questions), 1)
        self.assertEqual(self.phone.read()[-1]["sdk_token"], TOKEN)

    def test_a_yes_without_the_bond_is_not_enough(self) -> None:
        self.phone_does = lambda: pair_wsl.gate.compare(PHONE, 123456)
        self.phone.connect()
        self.phone.finish()
        self.assertEqual(self.statuses(), ["confirm_required", "pairing_confirm_timeout"])
        self.assert_starts_over()

    def test_without_an_answer_the_token_stays_and_the_phone_can_try_again(self) -> None:
        self.answer = None
        self.phone.connect()
        self.phone.finish()
        self.assertEqual(self.statuses(), ["confirm_required", "pairing_confirm_timeout"])
        self.assertEqual(len(self.transport.cut), 1)
        self.assert_starts_over()

    def test_a_no_ends_it(self) -> None:
        self.answer = False
        self.phone.connect()
        with self.assertRaises(Declined):
            self.phone.finish()
        self.assert_no_token()

    def test_a_phone_that_never_shows_a_code_starts_over_the_old_way(self) -> None:
        self.phone_does = lambda: None
        self.phone.connect()
        self.phone.finish()
        self.assertEqual(self.questions, [])
        self.assert_starts_over()

    def test_what_arrived_before_the_code_never_counts(self) -> None:
        """Quien se cuele en la conexión sin cifrar no puede dejar puesta su cuenta para después del sí."""
        self.phone_does = lambda: (self.inject({"action": "provision_v2", "access_token": "a", "refresh_token": "r",
                                                "token_type": "device", "ssid": "", "password": ""}), self.bonds())
        done = threading.Event()
        self.controller._on_complete = done.set
        self.phone.connect()
        self.phone.finish()
        self.assertEqual(self.statuses()[-1], "pairing_confirmed")
        self.run_queued()
        self.assertFalse(done.wait(0.3))
        self.assertEqual(self.provisioned, [])
        # La del móvil, ya con el código aceptado, sí.
        self.phone.sent -= 1
        self.phone.send({"action": "provision_v2", "access_token": "a", "refresh_token": "r", "token_type": "device",
                         "ssid": "", "password": ""})
        self.assertTrue(done.wait(3))
        self.assertEqual(len(self.provisioned), 1)

    def test_closing_is_not_forgotten_with_the_queue(self) -> None:
        self.phone_does = lambda: (self.controller.stop(), self.bonds())
        self.phone.connect()
        self.phone.finish()
        self.assertIsNone(self.controller._inbox.get_nowait())

    def test_a_yes_after_the_phone_gave_up_counts_for_its_next_try(self) -> None:
        """Vinculado, pero se fue antes de recibir nada: al volver a empezar no se pregunta otra vez."""
        def leaves() -> None:
            self.bonds()
            self.controller.on_disconnect()
            self.start_over()
        self.phone_does = leaves
        self.phone.connect()
        self.phone.finish()
        self.assert_starts_over(kept=PHONE)

    def test_coming_back_on_another_connection_gets_nothing(self) -> None:
        """La segunda conexión podría no ser del móvil: la dirección se copia y aquí nada exige su clave."""
        self.test_a_yes_after_the_phone_gave_up_counts_for_its_next_try()
        self.phone_does = lambda: pair_wsl.gate.bonded(PHONE)
        self.phone.connect()
        self.phone.finish()
        self.assert_no_token()

    def test_the_yes_is_only_for_the_phone_it_was_about(self) -> None:
        def another_comes() -> None:
            self.bonds()
            self.who = OTHER
        self.phone_does = another_comes
        self.phone.connect()
        self.phone.finish()
        self.assert_starts_over(kept=PHONE)
        self.assertFalse(pair_wsl.gate.accepted(OTHER))

    def test_once_the_try_is_over_neither_a_code_nor_a_bond_counts(self) -> None:
        pair_wsl.gate.end()
        self.assertFalse(pair_wsl.gate.compare(PHONE, 123456))
        self.assertEqual(self.questions, [])
        pair_wsl.gate.device = PHONE
        pair_wsl.gate.bonded(PHONE)
        self.assertIsNone(pair_wsl.gate.kept())

    def test_a_late_no_answer_does_not_cut_a_newer_try(self) -> None:
        self.answer = None
        self.while_asking = self.controller.on_disconnect
        self.phone.connect()
        self.phone.finish()
        self.assertEqual(self.transport.cut, [])

    def test_a_phone_kept_from_the_first_try_is_not_asked_again(self) -> None:
        gate = pair_wsl.Gate()
        gate.keep(PHONE)
        self.assertTrue(gate.confirm(PHONE))
        self.assertFalse(gate.confirm(OTHER))
        self.assertFalse(gate.compare(OTHER, 1))
        self.assertEqual(self.questions, [])


class AnswersTest(unittest.TestCase):
    def ask(self, *lines: str, timeout_s: float = 0.3) -> bool | None:
        while not pair_wsl._answers.empty():
            pair_wsl._answers.get()
        with mock.patch.object(pair_wsl, "_asked", 0), mock.patch("builtins.print"):
            for line in lines:
                threading.Timer(0.02, pair_wsl._answers.put, (line,)).start()
            return pair_wsl.ask_owner(pair_wsl.ASK, "", timeout_s)

    def test_only_a_clear_answer_to_this_question_counts(self) -> None:
        self.assertIs(self.ask("si 1"), True)
        self.assertIs(self.ask("no 1"), False)
        self.assertIsNone(self.ask("tarde 1"))
        self.assertIsNone(self.ask("si 7"))
        self.assertIsNone(self.ask())
        self.assertIs(self.ask(""), False)          # la app se fue


if __name__ == "__main__":
    unittest.main()
