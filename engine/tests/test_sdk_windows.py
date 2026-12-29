"""Lo que el motor sustituye del SDK del 28 de diciembre para que funcione en Windows: el bloqueo entre procesos, la
marca de una vinculación que Muse quitó, las claves cifradas al reemplazarlas y las escrituras por trozos."""

import asyncio
import base64
import contextlib
import hashlib
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

# Lejos de la carpeta de datos de verdad, también si este archivo se lanza solo.
os.environ.setdefault("MUSEGADGET_STATE_DIR", os.path.join(tempfile.mkdtemp(prefix="musewin-test-"), "state"))
os.makedirs(os.environ["MUSEGADGET_STATE_DIR"], exist_ok=True)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))     # también lanzadas desde la raíz del repo

from musewin import file_writes, secret_store, voice_talk  # noqa: E402
from musewin.executor_win import WindowsExecutor  # noqa: E402
from musewin.service_win import WindowsService  # noqa: E402

import fcntl  # noqa: E402  (el de ``_bootstrap``)
from musegadget import config, fileops, muse_api  # noqa: E402
from musegadget.executor import ADMITTED  # noqa: E402
from musegadget.identity import Identity  # noqa: E402
from musegadget.link_client import Outcome  # noqa: E402
from musegadget.service import Service  # noqa: E402
from musegadget.voice_call import input_latency, output_latency  # noqa: E402

PAIR = {"node_id": "gadget-0a1b2c", "access_token": "inventado-a1", "refresh_token": "inventado-r1",
        "access_token_saved_at": 1}


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


class StateCase(unittest.TestCase):
    def setUp(self) -> None:
        root = Path(tempfile.mkdtemp(prefix="musewin-sdk-"))
        self.addCleanup(shutil.rmtree, root, True)
        self.state = root / "state"         # la crea el SDK, que así la da por suya
        where = mock.patch.object(config, "state_dir", return_value=self.state)
        where.start()
        self.addCleanup(where.stop)
        self.addCleanup(secret_store._waiting.clear)
        self.addCleanup(secret_store._known.clear)

    def pair(self) -> dict:
        config.save_pairing(PAIR)
        return config.load_json(config.PAIRING_FILE)


class LockTest(StateCase):
    def setUp(self) -> None:
        super().setUp()
        self.state.mkdir()
        (self.state / config.OWNER_LOCK_FILE).touch()

    def test_a_held_lock_is_told_apart_from_a_failure(self) -> None:
        with config.owner_lock():
            for shared in (False, True):
                with self.assertRaises(BlockingIOError), config.owner_lock(blocking=False, shared=shared):
                    self.fail("no debía entrar")
            with self.assertRaises(BlockingIOError), config.owner_lock(timeout=0.1):
                self.fail("no debía entrar")
        with config.owner_lock(blocking=False):
            pass

    def test_readers_share_and_keep_writers_out(self) -> None:
        with config.owner_lock(shared=True), config.owner_lock(blocking=False, shared=True):
            with self.assertRaises(BlockingIOError), config.owner_lock(blocking=False):
                self.fail("no debía entrar")

    def test_another_thread_can_let_go_of_it(self) -> None:
        with config.owner_lock(shared=True) as fd:
            thread = threading.Thread(target=fcntl.flock, args=(fd, fcntl.LOCK_UN))
            thread.start()
            thread.join()
            with config.owner_lock(blocking=False):
                pass
            fcntl.flock(fd, fcntl.LOCK_UN)          # soltarlo dos veces no es un error, como en Linux

    def test_waiting_ends_when_it_is_released(self) -> None:
        entered = threading.Event()

        def wait() -> None:
            with config.owner_lock():
                entered.set()
        with config.owner_lock():
            thread = threading.Thread(target=wait)
            thread.start()
            self.assertFalse(entered.wait(0.2))
        self.assertTrue(entered.wait(5))
        thread.join()


class RemovedPairingTest(StateCase):
    def test_a_removed_pairing_is_nobodys_even_with_the_file_unchanged(self) -> None:
        saved = self.pair()
        owner = config.pairing_owner(saved)
        self.assertTrue(config.pairing_is(owner))
        self.assertTrue(config.mark_rejected(saved))        # quitada, y el borrado aún no ha podido
        self.assertFalse(config.pairing_is(owner))
        self.assertEqual(config.pairing_state(), (config.REJECTED, saved))
        self.assertFalse(secret_store.has_pairing(config))      # la app tiene que decir que hay que vincular
        self.assertNotIn("inventado", (self.state / config.REJECTED_FILE).read_text(encoding="utf-8"))

    def _removed_by_muse(self, *, erased: bool = True) -> list[bool]:
        """El bucle de verdad del SDK, con una sesión en la que Muse quita el PC. Lo que se le dice a la app."""
        self.pair()
        service = WindowsService(identity=Identity("AA:BB:CC:DD:EE:FF"), executor=mock.Mock(spec=[]), display_name="PC")
        told: list[bool] = []
        service.on_unpaired = lambda: told.append(secret_store.has_pairing(config))
        naps = []

        async def nap(_service, seconds: float) -> None:
            naps.append(seconds)
            await asyncio.sleep(0.05)       # el borrado va en otro hilo
            if len(naps) == 6:
                service.stop()

        async def refresh(pairing: dict, force: bool = False) -> dict:
            return pairing

        async def session(vm: dict, pairing: dict):
            return Outcome.UNPAIRED, 1.0
        with contextlib.ExitStack() as patches:
            if not erased:                  # otro programa tiene cogido el archivo: solo queda la marca
                patches.enter_context(mock.patch.object(Path, "unlink", side_effect=PermissionError("en uso")))
            patches.enter_context(mock.patch.object(Service, "_sleep", nap))
            patches.enter_context(mock.patch.object(muse_api, "fetch_vms_with_status",
                                                    return_value=([{"vm_id": "vm-1"}], 200)))
            patches.enter_context(mock.patch.object(service, "_maybe_refresh", refresh))
            patches.enter_context(mock.patch.object(service, "_session", session))
            asyncio.run(asyncio.wait_for(service._keep_connected(), 20))
        return told

    def test_the_app_is_told_once_when_muse_removes_this_pc(self) -> None:
        self.assertEqual(self._removed_by_muse(), [False])

    def test_the_app_is_told_even_if_the_keys_cannot_be_erased_yet(self) -> None:
        self.assertEqual(self._removed_by_muse(erased=False), [False])

    def test_the_app_hears_of_the_removal_at_once(self) -> None:
        """Mientras otro hilo la borra se mira cada poco, y no a los 30 segundos."""
        saved = self.pair()
        service = WindowsService(identity=Identity("AA:BB:CC:DD:EE:FF"), executor=mock.Mock(spec=[]), display_name="PC")
        naps, told_after = [], []
        service.on_unpaired = lambda: told_after.append(sum(naps))

        async def nap(_service, seconds: float) -> None:
            naps.append(seconds)
            if len(naps) == 2:
                config.reject(saved)
        service._rejected = saved
        with mock.patch.object(Service, "_sleep", nap):
            asyncio.run(service._sleep(30))
        self.assertEqual(told_after, [1.0])
        self.assertEqual(sum(naps), 30)         # y luego se espera lo de siempre

    def test_a_removal_that_never_finishes_is_not_watched_forever(self) -> None:
        self.pair()
        service = WindowsService(identity=Identity("AA:BB:CC:DD:EE:FF"), executor=mock.Mock(spec=[]), display_name="PC")
        naps = []

        async def nap(_service, seconds: float) -> None:
            naps.append(seconds)
        service._rejected = {"otra": "x"}
        with mock.patch.object(Service, "_sleep", nap):
            asyncio.run(service._sleep(30))
        self.assertEqual((len(naps), sum(naps)), (21, 30))

    def test_a_pc_that_is_still_paired_says_nothing_and_each_removal_is_told(self) -> None:
        service = WindowsService(identity=Identity("AA:BB:CC:DD:EE:FF"), executor=mock.Mock(spec=[]), display_name="PC")
        told = []
        service.on_unpaired = lambda: told.append(1)
        for times in (0, 1):
            self.pair()
            service._tell_if_unpaired()
            self.assertEqual(len(told), times)      # vinculado: nada que decir
            config.forget_owner()
            service._tell_if_unpaired()
            service._tell_if_unpaired()             # sigue sin vincular: no se repite
            self.assertEqual(len(told), times + 1)
    def test_the_mark_of_an_earlier_pairing_does_not_touch_the_new_one(self) -> None:
        config.mark_rejected(self.pair())
        config.save_pairing({**PAIR, "refresh_token": "inventado-r2"})
        self.assertTrue((self.state / config.REJECTED_FILE).exists())
        self.assertTrue(config.pairing_is(config.pairing_owner(config.load_json(config.PAIRING_FILE))))
        self.assertTrue(secret_store.has_pairing(config))

    def test_a_removal_leaves_nothing(self) -> None:
        saved = self.pair()
        self.assertTrue(config.reject(saved))
        self.assertEqual(config.pairing_state(), (config.GONE, None))
        self.assertFalse((self.state / config.REJECTED_FILE).exists())

    def test_pairing_again_compares_with_what_is_really_saved(self) -> None:
        saved = self.pair()
        self.assertEqual(secret_store.state(config, self.state), secret_store.ENCRYPTED)
        config.save_pairing({**PAIR, "refresh_token": "inventado-r2"}, replacing=saved)     # cifrada, y es esa
        now = config.load_json(config.PAIRING_FILE)
        self.assertEqual(now["refresh_token"], "inventado-r2")
        with self.assertRaises(config.PairedMeanwhile):     # ya no es la que había al empezar
            config.save_pairing({**PAIR, "refresh_token": "inventado-r3"}, replacing=saved)
        self.assertEqual(config.load_json(config.PAIRING_FILE), now)

    def test_keys_this_account_cannot_open_do_not_block_pairing(self) -> None:
        self.pair()
        path = self.state / config.PAIRING_FILE
        path.write_text(json.dumps({secret_store.FIELD: b64(b"de otro PC")}), encoding="utf-8")
        self.assertEqual(config.pairing_state(), (config.INVALID, None))
        self.assertFalse(secret_store.has_pairing(config))
        config.save_pairing(PAIR, replacing=None)
        self.assertTrue(secret_store.has_pairing(config))

    def test_a_file_that_cannot_be_read_now_is_not_replaced(self) -> None:
        saved = self.pair()
        secret_store._known.clear()
        with mock.patch.object(Path, "read_text", side_effect=PermissionError("en uso")), \
                mock.patch.object(secret_store, "_WAIT_S", 0):
            self.assertEqual(config.pairing_state()[0], config.UNCLEAR)
            self.assertTrue(secret_store.has_pairing(config))
            with self.assertRaises(config.PairedMeanwhile):
                config.save_pairing(PAIR, replacing=saved)
        self.assertEqual(config.load_json(config.PAIRING_FILE), saved)


class WriteTest(StateCase):
    def setUp(self) -> None:
        super().setUp()
        self.folder = Path(tempfile.mkdtemp(prefix="musewin-write-"))
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.file = self.folder / "nota.txt"
        self.executor = WindowsExecutor()
        self.addCleanup(self.executor.close)
        wait = mock.patch.object(file_writes, "_WAIT_S", 0.01)
        wait.start()
        self.addCleanup(wait.stop)

    def write(self, data: bytes, offset: int = 0, path=None, **more) -> dict:
        return self.executor.run("file.write", {"path": str(path or self.file), "data_b64": b64(data),
                                                "offset": offset, **more})

    def names(self) -> list[str]:
        self.executor._drops.join()
        return sorted(path.name for path in self.folder.iterdir())

    def test_every_byte_arrives_as_sent(self) -> None:
        data = bytes(range(256)) * 300 + b"\r\n\n\x1a"
        half = 60000
        self.assertEqual(self.write(data[:half])["payload"],
                         {"path": str(self.file), "received": half, "complete": False})
        self.assertFalse(self.file.exists())
        done = self.write(data[half:], half, final=True, sha256=hashlib.sha256(data).hexdigest())
        self.assertEqual(done["payload"]["sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(self.file.read_bytes(), data)
        self.assertEqual(self.names(), ["nota.txt"])

    def test_nothing_of_the_bookkeeping_reaches_muse(self) -> None:
        for result in (self.write(b"a"), self.write(b"b", 5), self.write(b"b", 1, final=True),
                       self.write(b"c", final=True), self.write(b"c", 9)):
            self.assertFalse([key for key in {**result, **result.get("payload", {})} if key.startswith("_")], result)

    def test_the_same_path_written_differently_is_the_same_write(self) -> None:
        self.write(b"ho")
        other = str(self.file).upper().replace("\\", "/")
        self.assertTrue(self.write(b"la", 2, other, final=True)["ok"])
        self.assertEqual(self.file.read_bytes(), b"hola")

    def test_a_wrong_offset_or_bad_data_does_not_end_the_write(self) -> None:
        self.write(b"ho")
        self.assertIn("expected offset 2, got 1", self.write(b"x", 1)["error"])
        self.assertFalse(self.executor.run("file.write", {"path": str(self.file), "data_b64": "%%", "offset": 2})["ok"])
        self.assertTrue(self.write(b"la", 2, final=True)["ok"])
        self.assertEqual(self.file.read_bytes(), b"hola")

    def test_a_bad_hash_keeps_the_old_file_and_leaves_no_rest(self) -> None:
        self.file.write_bytes(b"antes")
        self.assertIn("sha256 mismatch", self.write(b"nuevo", final=True, sha256="0" * 64)["error"])
        self.assertEqual((self.file.read_bytes(), self.names()), (b"antes", ["nota.txt"]))
        self.assertIn(fileops.NO_WRITE, self.write(b"x", 5)["error"])

    def test_without_overwrite_an_existing_file_stays(self) -> None:
        self.file.write_bytes(b"antes")
        self.assertIn("file exists", self.write(b"nuevo", final=True, overwrite=False)["error"])
        self.assertEqual((self.file.read_bytes(), self.names()), (b"antes", ["nota.txt"]))
        new = self.folder / "otra.txt"
        self.assertTrue(self.write(b"nuevo", path=new, final=True, overwrite=False)["ok"])
        self.assertEqual(self.names(), ["nota.txt", "otra.txt"])

    def test_a_file_in_use_can_be_sent_again(self) -> None:
        self.file.write_bytes(b"antes")
        self.write(b"nu")
        with self.file.open("rb"):          # Python no comparte el borrado: Windows no deja reemplazarlo
            refused = self.write(b"evo", 2, final=True)
        self.assertIn("another program is using the file", refused["error"])
        self.assertEqual(self.file.read_bytes(), b"antes")
        self.assertTrue(self.write(b"evo", 2, final=True)["ok"])        # el mismo trozo, sin empezar de nuevo
        self.assertEqual((self.file.read_bytes(), self.names()), (b"nuevo", ["nota.txt"]))

    def test_a_read_only_file_is_refused_for_good(self) -> None:
        self.file.write_bytes(b"antes")
        self.file.chmod(0o444)
        self.addCleanup(self.file.chmod, 0o666)
        self.assertFalse(self.write(b"nuevo", final=True)["ok"])
        self.assertEqual((self.file.read_bytes(), self.names()), (b"antes", ["nota.txt"]))

    def test_a_swapped_or_linked_file_ends_the_write(self) -> None:
        for change in ("swap", "link"):
            with self.subTest(change):
                self.write(b"ho")
                partial = next(self.folder.glob(".musegadget-*"))
                if change == "swap":
                    partial.rename(self.folder / "aparte")
                    partial.write_bytes(b"xx")
                else:
                    os.link(partial, self.folder / "aparte")
                self.assertEqual(self.write(b"la", 2, final=True)["error"], fileops.NO_WRITE)
                self.assertFalse(self.file.exists())
                self.executor._drops.join()
                for path in self.folder.iterdir():
                    path.unlink()

    def test_starting_again_drops_the_earlier_one(self) -> None:
        self.write(b"vieja")
        self.write(b"nu")
        self.assertEqual(len(self.names()), 1)
        self.write(b"eva", 2, final=True)
        self.assertEqual((self.file.read_bytes(), self.names()), (b"nueva", ["nota.txt"]))

    def test_a_write_of_the_last_owner_goes_nowhere(self) -> None:
        before = self.executor.generation
        self.write(b"ho")
        self.executor.release()             # otro dueño
        self.assertEqual(self.names(), [])
        token = ADMITTED.set(before)        # un comando que aún venía de antes
        try:
            self.assertIn("owner changed", self.write(b"hola", final=True)["error"])
        finally:
            ADMITTED.reset(token)
        self.assertEqual(self.names(), [])
        self.assertTrue(self.write(b"hola", final=True)["ok"])

    def test_the_gate_is_asked_right_before_writing(self) -> None:
        token = ADMITTED.set(self.executor.generation)
        self.executor.owner_check = lambda admitted: self.executor.release() or True
        try:
            self.assertFalse(self.write(b"hola", final=True)["ok"])
        finally:
            ADMITTED.reset(token)
        self.assertEqual(self.names(), [])

    def test_the_service_checks_the_owner_with_the_real_lock(self) -> None:
        saved = self.pair()
        identity = Identity("AA:BB:CC:DD:EE:FF")
        service = WindowsService(identity=identity, executor=self.executor, display_name="PC")
        service._pairing_seen = saved
        now = self.executor.generation
        self.assertTrue(service._owner_current(now))
        with config.owner_lock():               # se está guardando algo: ahora no, pero no se pierde nada
            self.assertFalse(service._owner_current(now))
        self.assertEqual(self.executor.generation, now)
        config.forget_owner()
        self.assertFalse(service._owner_current(now))
        self.assertNotEqual(self.executor.generation, now)


class CallLatencyTest(unittest.TestCase):
    def test_the_video_call_hears_how_long_the_device_takes(self) -> None:
        heard = voice_talk.Heard(mock.Mock(output_latency=0.2, input_latency=0.1), lambda pcm: None)
        self.assertEqual((output_latency(heard), input_latency(heard)), (0.2, 0.1))
        self.assertEqual(output_latency(voice_talk.Heard(object(), lambda pcm: None)), 0.0)


if __name__ == "__main__":
    unittest.main()
