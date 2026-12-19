"""Un sello que está y no se deja leer no es «sin sello»: el archivo no se da por bueno."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))     # también lanzadas desde la raíz del repo

from musewin import own_files, permissions
from musewin.permissions import ALLOW, ASK, BLOCK_PREFIX, DENY, FOLDER_PREFIX, Permissions


class SealStateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "permissions.json"
        fast = mock.patch.object(own_files, "_SEAL_WAIT_S", 0)
        fast.start()
        self.addCleanup(fast.stop)

    def denied(self, times: int = 99):
        """Leer el sello da «acceso denegado» esas veces; después, se deja."""
        really, left = Path.read_text, [times]

        def read(path, *args, **kwargs):
            if path.name.endswith(".seal") and left[0] > 0:
                left[0] -= 1
                raise PermissionError(13, "denegado")
            return really(path, *args, **kwargs)
        return mock.patch.object(Path, "read_text", read)

    def owners(self) -> dict:
        """Lo que el dueño tenía guardado y sellado: protecciones y permisos amplios."""
        saved = Permissions(self.path)
        for command, mode in (("system.run", ALLOW), ("screen.input", DENY), ("lock.isolated", ALLOW),
                              (FOLDER_PREFIX + "c:\\privado", DENY), (BLOCK_PREFIX + "banco.exe", DENY),
                              ("system.brake", DENY)):
            self.assertTrue(saved.set(command, mode), command)
        return saved.as_dict()

    def test_the_four_states(self) -> None:
        self.path.write_text("{}", encoding="utf-8")
        self.assertEqual(own_files.UNSEALED, own_files.seal_state(self.path))
        own_files.seal(self.path)
        self.assertEqual(own_files.SEALED, own_files.seal_state(self.path))
        self.path.write_text('{"system.run": "allow"}', encoding="utf-8")
        self.assertEqual(own_files.BROKEN, own_files.seal_state(self.path))
        own_files.seal(self.path)
        with self.denied():
            self.assertEqual(own_files.UNREADABLE, own_files.seal_state(self.path))
            self.assertTrue(own_files.broken(self.path))
        self.assertFalse(own_files.broken(self.path))

    def test_a_seal_that_is_busy_for_a_moment_is_read_at_the_next_try(self) -> None:
        self.path.write_text("{}", encoding="utf-8")
        own_files.seal(self.path)
        with self.denied(times=2):
            self.assertEqual(own_files.SEALED, own_files.seal_state(self.path))

    def test_a_seal_that_is_not_a_print_is_broken(self) -> None:
        self.path.write_text("{}", encoding="utf-8")
        self.path.with_name(self.path.name + ".seal").write_bytes(b"\xff\xfe\x00no")
        self.assertEqual(own_files.BROKEN, own_files.seal_state(self.path))

    def test_without_a_seal_an_older_version_is_trusted(self) -> None:
        self.path.write_text(json.dumps({"system.run": "allow"}), encoding="utf-8")
        loaded = Permissions(self.path)
        self.assertEqual((False, False, ALLOW), (loaded.tampered, loaded.unverified, loaded.mode("system.run")))

    def test_with_an_unreadable_seal_what_protects_is_kept_and_what_widens_is_not_believed(self) -> None:
        self.owners()
        with self.denied():
            loaded = Permissions(self.path)
        self.assertTrue(loaded.tampered and loaded.unverified)
        now = loaded.as_dict()
        self.assertEqual(permissions.DEFAULTS["system.run"], now["system.run"])     # lo amplio, a lo de fábrica
        self.assertEqual(ASK, loaded.mode("system.run"))
        self.assertEqual(DENY, now["screen.input"])                                 # lo que restringe, se queda
        self.assertEqual(ALLOW, now["lock.isolated"])                               # una protección encendida, también
        self.assertEqual(DENY, now[FOLDER_PREFIX + "c:\\privado"])
        self.assertEqual(DENY, now[BLOCK_PREFIX + "banco.exe"])
        self.assertEqual(permissions.DEFAULTS["system.brake"], now["system.brake"])     # apagar un freno amplía: no

    def test_someone_who_swaps_the_file_and_locks_the_seal_gains_nothing(self) -> None:
        self.owners()
        self.path.write_text(json.dumps({"system.run": "allow", "system.admin": "allow", "screen.input": "allow",
                                         "mcp.raro": "allow", "system.vaults": "deny"}), encoding="utf-8")
        with self.denied():
            loaded = Permissions(self.path)
        for command in ("system.run", "system.admin", "screen.input", "system.vaults"):
            self.assertEqual(permissions.DEFAULTS[command], loaded.as_dict()[command], command)
        self.assertNotIn("mcp.raro", loaded.as_dict())

    def test_a_changed_file_still_goes_back_to_the_defaults(self) -> None:
        self.owners()
        self.path.write_text(json.dumps({"system.run": "allow", "screen.input": "deny"}), encoding="utf-8")
        loaded = Permissions(self.path)
        self.assertEqual((True, False), (loaded.tampered, loaded.unverified))
        self.assertEqual(permissions.DEFAULTS, loaded.as_dict())

    def test_the_app_is_told_which_of_the_two_it_was(self) -> None:
        service = Path(own_files.__file__).with_name("service_win.py").read_text(encoding="utf-8")
        self.assertIn('what + ("_unread" if unread else "")', service)


if __name__ == "__main__":
    unittest.main()
