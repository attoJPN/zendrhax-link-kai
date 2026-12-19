"""Un cambio que el disco no deja guardar: lo que restringe rige esta sesión; lo que amplía no vale."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))     # también lanzadas desde la raíz del repo

from musewin import permissions
from musewin.permissions import ALLOW, ASK, DENY, Permissions


class FailedSaveTest(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "permissions.json"
        self.permissions = Permissions(self.path)

    def no_disk(self):
        return mock.patch.object(Permissions, "_save", side_effect=OSError("disco lleno"))

    def test_every_protection_is_listed_as_one(self) -> None:
        # Los que «allow» es la protección puesta. Uno nuevo que falte aquí se apagaría con un guardado fallido.
        self.assertEqual({"lock.personal", "lock.system", "lock.isolated", "lock.container", "system.vaults", "system.brake",
                          "screen.brake", "pause.terminals", "system.secrets"}, set(permissions.PROTECTS))
        for key in permissions.PROTECTS:
            self.assertEqual((ALLOW, DENY), permissions.MODES[key])

    def test_a_protection_is_not_turned_off_by_a_change_that_was_not_saved(self) -> None:
        for key in sorted(permissions.PROTECTS):
            with self.subTest(key):
                self.assertTrue(self.permissions.set(key, ALLOW))
                with self.no_disk():
                    self.assertFalse(self.permissions.set(key, DENY))
                self.assertEqual(ALLOW, self.permissions.as_dict()[key])
                self.permissions.verify()                   # el disco vuelve: no se guarda lo que no se aceptó
                self.assertEqual(ALLOW, Permissions(self.path).as_dict()[key])

    def test_a_protection_turned_on_holds_for_the_session_and_is_saved_when_the_disk_is_back(self) -> None:
        for key in sorted(permissions.PROTECTS):
            with self.subTest(key):
                self.assertTrue(self.permissions.set(key, DENY))
                with self.no_disk():
                    self.assertFalse(self.permissions.set(key, ALLOW))
                self.assertEqual(ALLOW, self.permissions.as_dict()[key])
                self.assertEqual(DENY, Permissions(self.path).as_dict()[key])
                self.permissions.verify()
                self.assertEqual(ALLOW, Permissions(self.path).as_dict()[key])

    def test_an_ordinary_permission_is_only_narrowed(self) -> None:
        self.assertTrue(self.permissions.set("file.read", ASK))
        with self.no_disk():
            self.assertFalse(self.permissions.set("file.read", ALLOW))
            self.assertEqual(ASK, self.permissions.as_dict()["file.read"])
            self.assertFalse(self.permissions.set("file.read", DENY))
        self.assertEqual(DENY, self.permissions.as_dict()["file.read"])

    def test_an_exclusion_holds_and_lifting_one_does_not(self) -> None:
        app, folder = "block.whatsapp.exe", "folder.c:\\datos\\privado"
        with self.no_disk():
            self.assertFalse(self.permissions.set(app, DENY))
            self.assertFalse(self.permissions.set(folder, DENY))
        self.assertEqual(DENY, self.permissions.as_dict()[app])
        self.assertEqual(DENY, self.permissions.as_dict()[folder])
        with self.no_disk():
            self.assertFalse(self.permissions.set(app, ALLOW))
            self.assertFalse(self.permissions.set(folder, ALLOW))
        self.assertEqual(DENY, self.permissions.as_dict()[app])
        self.assertEqual(DENY, self.permissions.as_dict()[folder])

    def test_a_profile_does_not_turn_a_protection_off_without_saving(self) -> None:
        self.assertTrue(self.permissions.set("system.brake", ALLOW))
        self.assertTrue(self.permissions.set("lock.isolated", DENY))
        with self.no_disk():
            self.assertFalse(self.permissions.set_many({"system.brake": DENY, "lock.isolated": ALLOW, "file.read": DENY}))
        now = self.permissions.as_dict()
        self.assertEqual((ALLOW, ALLOW, DENY), (now["system.brake"], now["lock.isolated"], now["file.read"]))


if __name__ == "__main__":
    unittest.main()
