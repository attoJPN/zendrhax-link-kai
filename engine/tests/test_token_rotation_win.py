"""La renovación de claves del SDK de Meta, en Windows.

El SDK apunta cada renovación antes de pedirla, guarda las claves nuevas en cuanto llegan y asegura cada guardado
vaciando la carpeta a disco. Aquí se comprueba lo que el motor sustituye para que eso funcione en Windows: el vaciado
de la carpeta, las claves cifradas y el apunte, que no se borra mientras las claves nuevas no estén en el disco.
Las claves son inventadas y nada sale a la red.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

# Lejos de la carpeta de datos de verdad, también si este archivo se lanza solo.
os.environ.setdefault("MUSEGADGET_STATE_DIR", os.path.join(tempfile.mkdtemp(prefix="musewin-test-"), "state"))
os.makedirs(os.environ["MUSEGADGET_STATE_DIR"], exist_ok=True)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))     # también lanzadas desde la raíz del repo

from musewin import _bootstrap, secret_store  # noqa: E402
from musewin.executor_win import WindowsExecutor  # noqa: E402
from musewin.service_win import WindowsService  # noqa: E402

from musegadget import config, muse_api  # noqa: E402
from musegadget import service as sdk_service  # noqa: E402
from musegadget.identity import Identity  # noqa: E402
from musegadget.service import Rotation, rotate_tokens  # noqa: E402

OLD = {"node_id": "aabbccddeeff", "access_token": "inventado-a1", "refresh_token": "inventado-r1",
       "access_token_saved_at": 1}
NEW = {"access_token": "inventado-a2", "refresh_token": "inventado-r2"}


class FolderFlushTest(unittest.TestCase):
    """El SDK abre la carpeta con ``os.open`` para vaciarla; en Windows eso falla siempre."""

    def setUp(self) -> None:
        self.state = Path(tempfile.mkdtemp(prefix="musewin-flush-"))
        self.addCleanup(shutil.rmtree, self.state, True)

    def test_the_sdk_flush_is_replaced(self) -> None:
        self.assertIs(config._sync_dir, _bootstrap._sync_dir_windows)

    def test_a_save_ends_well(self) -> None:
        config.save_json("cualquiera.json", {"a": 1}, self.state)
        self.assertEqual(config.load_json("cualquiera.json", self.state), {"a": 1})
        self.assertEqual([path.name for path in self.state.iterdir()], ["cualquiera.json"])     # sin restos

    def test_a_folder_windows_will_not_open_is_not_an_error(self) -> None:
        _bootstrap._sync_dir_windows(self.state / "no-existe")
        _bootstrap._sync_dir_windows(self.state)


class RotationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.state = Path(tempfile.mkdtemp(prefix="musewin-rotation-"))
        self.addCleanup(shutil.rmtree, self.state, True)
        where = mock.patch.object(config, "state_dir", return_value=self.state)
        where.start()
        self.addCleanup(where.stop)
        self.addCleanup(secret_store._waiting.clear)
        config.save_json(config.PAIRING_FILE, OLD)
        self.note = self.state / config.ROTATION_FILE

    def rotate(self, *answers) -> Rotation:
        with mock.patch.object(muse_api, "refresh_device_token", side_effect=list(answers)) as asked:
            outcome, _ = rotate_tokens(config.load_json(config.PAIRING_FILE), OLD["node_id"], "https://ejemplo.test",
                                       None)
        self.assertEqual(asked.call_count, 1)       # una renovación, una sola petición
        return outcome

    def on_disk(self) -> str:
        return "".join(path.read_text(encoding="utf-8") for path in self.state.iterdir() if path.is_file())

    def test_new_keys_are_saved_encrypted_and_the_note_goes(self) -> None:
        self.assertIs(self.rotate((NEW, 200)), Rotation.SAVED)
        saved = config.load_json(config.PAIRING_FILE)
        self.assertEqual((saved["access_token"], saved["refresh_token"]), ("inventado-a2", "inventado-r2"))
        self.assertEqual(secret_store.state(config, self.state), secret_store.ENCRYPTED)
        self.assertNotIn("inventado", self.on_disk())
        self.assertFalse(self.note.exists())

    def test_no_answer_keeps_the_old_keys_and_a_note_without_them(self) -> None:
        self.assertIs(self.rotate((None, muse_api.NO_ANSWER)), Rotation.UNANSWERED)
        self.assertEqual(config.load_json(config.PAIRING_FILE), OLD)
        self.assertTrue(config.rotation_journaled(OLD))
        self.assertEqual(sorted(json.loads(self.note.read_text(encoding="utf-8"))),
                         ["refresh_token_hash", "started_at"])
        self.assertNotIn("inventado", self.on_disk())

    def test_a_request_that_never_went_leaves_no_note(self) -> None:
        self.assertIs(self.rotate((None, None)), Rotation.NOT_USED)
        self.assertFalse(self.note.exists())
        self.assertEqual(config.load_json(config.PAIRING_FILE), OLD)

    def test_refused_after_a_cut_is_told_apart_and_leaves_no_keys(self) -> None:
        self.assertIs(self.rotate((None, muse_api.NO_ANSWER)), Rotation.UNANSWERED)
        self.assertIs(self.rotate((None, 401)), Rotation.REFUSED_AFTER_CUT)
        self.assertTrue(config.reject(OLD, hold=True))
        self.assertFalse(secret_store.has_pairing(config))
        self.assertEqual(sorted(config.held_pairing()), ["held_at", "node_id"])
        self.assertNotIn("inventado", self.on_disk())
        self.assertFalse(self.note.exists())

    def test_refused_with_no_cut_before_is_a_plain_refusal(self) -> None:
        self.assertIs(self.rotate((None, 401)), Rotation.REFUSED)

    def test_the_note_stays_while_the_new_keys_are_only_in_memory(self) -> None:
        before = (self.state / config.PAIRING_FILE).read_bytes()
        with mock.patch.object(secret_store, "protect", side_effect=OSError(5, "no")):
            self.assertIs(self.rotate((NEW, 200)), Rotation.SAVED)      # el servicio sigue con las nuevas
            self.assertEqual(config.load_json(config.PAIRING_FILE)["refresh_token"], "inventado-r2")
            self.assertEqual((self.state / config.PAIRING_FILE).read_bytes(), before)       # en el disco, las de antes
            self.assertTrue(config.rotation_journaled(OLD))     # un cierre ahora no pasaría sin dejar rastro
        saved = config.load_json(config.PAIRING_FILE)       # Windows ya puede: se guardan
        self.assertEqual(saved["refresh_token"], "inventado-r2")
        self.assertEqual(secret_store.state(config, self.state), secret_store.ENCRYPTED)
        self.assertFalse(config.rotation_journaled(saved))      # el apunte que queda no nombra las claves de ahora
        self.assertNotIn("inventado", self.on_disk())

    def test_a_pairing_replaced_meanwhile_is_not_overwritten(self) -> None:
        other = {**OLD, "refresh_token": "inventado-r9"}

        def answer(*_):
            config.save_json(config.PAIRING_FILE, other)
            return NEW, 200

        with mock.patch.object(muse_api, "refresh_device_token", side_effect=answer):
            outcome, _ = rotate_tokens(OLD, OLD["node_id"], "https://ejemplo.test", None)
        self.assertIs(outcome, Rotation.REPLACED)
        self.assertEqual(config.load_json(config.PAIRING_FILE), other)


class StopDuringRotationTest(unittest.TestCase):
    """La app cierra el motor en cada actualización. Si pilla una renovación en marcha, las claves nuevas se guardan."""

    def setUp(self) -> None:
        self.state = Path(tempfile.mkdtemp(prefix="musewin-rotation-stop-"))
        self.addCleanup(shutil.rmtree, self.state, True)
        where = mock.patch.object(config, "state_dir", return_value=self.state)
        where.start()
        self.addCleanup(where.stop)
        self.addCleanup(secret_store._waiting.clear)
        config.save_json(config.PAIRING_FILE, OLD)
        self.answer = threading.Event()     # cuándo contesta Meta
        self.addCleanup(self.let_it_end)    # antes de soltar la carpeta de prueba: ninguna renovación la sobrevive
        self.asked = 0

    def let_it_end(self) -> None:
        self.answer.set()
        for thread in threading.enumerate():
            if thread.name == "musegadget-token-rotation":
                thread.join(10)
                self.assertFalse(thread.is_alive())

    def refresh(self, *_):
        self.asked += 1
        self.answer.wait(10)
        return NEW, 200

    def run_it(self, during) -> object:
        async def main():
            service = WindowsService(identity=Identity("02:00:00:00:00:01"), executor=WindowsExecutor(),
                                     display_name="PC")
            renewing = asyncio.ensure_future(service._maybe_refresh(config.load_json(config.PAIRING_FILE), force=True))
            while not self.asked:
                await asyncio.sleep(0.01)
            return await during(service, renewing)

        with mock.patch.object(muse_api, "refresh_device_token", side_effect=self.refresh):
            return asyncio.run(main())

    def saved_refresh_token(self) -> str:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and config.load_json(config.PAIRING_FILE)["refresh_token"] != "inventado-r2":
            time.sleep(0.02)
        return config.load_json(config.PAIRING_FILE)["refresh_token"]

    def test_a_stop_waits_for_the_answer_and_the_new_keys_are_saved(self) -> None:
        async def during(service, renewing):
            service.stop()
            await asyncio.sleep(0.1)
            self.assertFalse(renewing.done())       # espera a la renovación, no la deja a medias
            self.answer.set()
            return await renewing

        rotated = self.run_it(during)
        self.assertEqual(rotated["refresh_token"], "inventado-r2")
        self.assertEqual(self.saved_refresh_token(), "inventado-r2")
        self.assertFalse((self.state / config.ROTATION_FILE).exists())
        self.assertEqual(self.asked, 1)

    def test_a_cancelled_service_still_saves_the_keys_that_arrive(self) -> None:
        async def during(service, renewing):
            renewing.cancel()
            await asyncio.sleep(0.05)
            self.answer.set()
            with self.assertRaises(asyncio.CancelledError):
                await renewing

        self.run_it(during)
        self.assertEqual(self.saved_refresh_token(), "inventado-r2")
        self.assertEqual(secret_store.state(config, self.state), secret_store.ENCRYPTED)

    def test_a_stop_never_waits_past_its_bound_and_the_note_stays(self) -> None:
        async def during(service, renewing):
            service.stop()
            started = time.monotonic()
            result = await renewing
            return result, time.monotonic() - started

        with mock.patch.object(sdk_service, "ROTATION_STOP_WAIT_S", 0.2):
            result, took = self.run_it(during)
        self.assertIsNone(result)
        self.assertLess(took, 3)
        self.assertEqual(config.load_json(config.PAIRING_FILE), OLD)       # entera, la de antes
        self.assertTrue(config.rotation_journaled(OLD))     # y queda apuntado que esa clave pudo usarse

    def test_a_renewal_with_no_answer_is_not_sent_again_at_once(self) -> None:
        async def main():
            service = WindowsService(identity=Identity("02:00:00:00:00:01"), executor=WindowsExecutor(),
                                     display_name="PC")
            first = await service._maybe_refresh(config.load_json(config.PAIRING_FILE), force=True)
            second = await service._maybe_refresh(config.load_json(config.PAIRING_FILE), force=True)
            return first, second

        with mock.patch.object(muse_api, "refresh_device_token", return_value=(None, muse_api.NO_ANSWER)) as asked:
            self.assertEqual(asyncio.run(main()), (None, None))
        self.assertEqual(asked.call_count, 1)       # otra petición ahora gastaría la última que Meta acepta
        self.assertEqual(config.load_json(config.PAIRING_FILE), OLD)


if __name__ == "__main__":
    unittest.main()
