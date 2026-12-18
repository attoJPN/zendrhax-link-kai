"""Las carpetas que el dueño le cierra a Muse (``folder_lock``). Todo ocurre en carpetas temporales."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))     # también lanzadas desde la raíz del repo

from musewin import folder_lock, permissions as modes, text_files
from musewin.permissions import Permissions


class FolderLockTest(unittest.TestCase):
    def setUp(self) -> None:
        self.home = Path(tempfile.mkdtemp()).resolve()
        self.secret = self.home / "Privado"
        (self.secret / "dentro").mkdir(parents=True)
        (self.secret / "nota.txt").write_text("secreto", encoding="utf-8")
        (self.home / "libre.txt").write_text("libre", encoding="utf-8")
        self.saved = {folder_lock.PREFIX + os.path.normcase(str(self.secret)): folder_lock.SHUT}
        folder_lock._cache.clear()
        patch = mock.patch.object(folder_lock, "_essential", return_value=[str(self.home / "app")])
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(folder_lock._cache.clear)

    def refused(self, command: str, params: dict, saved: dict | None = None) -> bool:
        return folder_lock.refusal(command, params, text_files.where, self.saved if saved is None else saved) is not None

    def test_nothing_is_closed_until_the_owner_closes_it(self) -> None:
        self.assertFalse(folder_lock.active({}))
        self.assertIsNone(folder_lock.refusal("file.text", {"path": str(self.secret / "nota.txt")}, None, {}))
        self.assertEqual(folder_lock.shut({}), ())
        self.assertEqual((modes.DEFAULTS[folder_lock.PERSONAL], modes.DEFAULTS[folder_lock.SYSTEM]), (modes.DENY, modes.DENY))

    def test_files_inside_are_refused_however_the_path_is_written(self) -> None:
        inside = str(self.secret / "dentro" / "x.txt")
        for command in ("file.text", "file.read", "file.write", "file.edit", "file.create", "file.restore"):
            self.assertTrue(self.refused(command, {"path": inside}), command)
        self.assertTrue(self.refused("file.text", {"path": str(self.secret).upper() + "\\NOTA.TXT"}))
        self.assertTrue(self.refused("file.text", {"path": str(self.secret).replace("\\", "/") + "/nota.txt"}))
        self.assertTrue(self.refused("file.text", {"path": "\\\\?\\" + str(self.secret / "nota.txt")}))
        self.assertTrue(self.refused("file.text", {"path": str(self.home / "otra" / ".." / "Privado" / "nota.txt")}))
        self.assertTrue(self.refused("file.grep", {"pattern": "x", "path": str(self.secret)}))
        self.assertFalse(self.refused("file.text", {"path": str(self.home / "libre.txt")}))
        self.assertFalse(self.refused("file.text", {"path": str(self.home / "Privado2" / "a.txt")}))

    def test_a_link_into_the_folder_is_refused_too(self) -> None:
        link = self.home / "atajo"
        try:
            os.symlink(self.secret, link, target_is_directory=True)
        except OSError:
            self.skipTest("este PC no deja crear enlaces sin ser administrador")
        self.assertTrue(self.refused("file.text", {"path": str(link / "nota.txt")}))

    def test_a_search_from_above_does_not_go_in(self) -> None:
        self.assertIn(os.path.normcase(str(self.secret)), folder_lock.shut(self.saved))

    def test_commands_that_name_it_are_refused(self) -> None:
        spot = str(self.secret)
        for command in (f'Get-Content "{spot}\\nota.txt"', f"type {spot.upper()}\\nota.txt", "dir " + spot.replace("\\", "/"),
                        "python -c \"open(r'%s\\nota.txt')\"" % spot, "cat " + spot.replace("\\", "\\\\") + "\\\\nota.txt",
                        f"cmd /c ty^pe {spot}\\nota.txt", f"Get-Con`tent {spot}"):
            self.assertTrue(self.refused("system.run", {"command": command}), command)
        self.assertTrue(self.refused("system.run", {"command": "dir", "cwd": spot}))
        self.assertTrue(self.refused("system.run", {"command": "dir", "cwd": spot + "\\dentro"}))
        self.assertTrue(self.refused("system.admin", {"command": f"icacls {spot}"}))
        self.assertTrue(self.refused("system.run", {"command": "cd Privado; dir", "cwd": str(self.home)}))
        self.assertTrue(self.refused("system.run", {"command": "type .\\privado\\nota.txt", "cwd": str(self.home)}))
        self.assertFalse(self.refused("system.run", {"command": "type libre.txt", "cwd": str(self.home)}))
        self.assertFalse(self.refused("system.run", {"command": "echo privadosiempre", "cwd": str(self.home)}))
        self.assertFalse(self.refused("system.run", {"command": "git status", "cwd": str(self.home / "proyecto")}))

    def test_a_variable_does_not_hide_the_folder(self) -> None:
        with mock.patch.dict(os.environ, {"USERPROFILE": str(self.home), "MICARPETA": str(self.secret)}):
            for command in ("dir %USERPROFILE%\\Privado", "dir $env:USERPROFILE\\Privado", "dir ${env:USERPROFILE}/Privado",
                            "dir $HOME\\Privado", "dir ~\\Privado", "dir %MICARPETA%", "ls $env:MICARPETA"):
                self.assertTrue(self.refused("system.run", {"command": command, "cwd": "C:\\"}), command)

    def test_mcp_and_typed_text_that_name_it_are_refused(self) -> None:
        spot = str(self.secret)
        self.assertTrue(self.refused("mcp.blender.open", {"file": spot + "\\escena.blend"}))
        self.assertTrue(self.refused("screen.input", {"steps": [{"do": "type", "text": spot + "\\nota.txt"}]}))
        self.assertFalse(self.refused("mcp.blender.open", {"file": str(self.home / "escena.blend")}))
        self.assertFalse(self.refused("screen.input", {"steps": [{"do": "click", "x": 1, "y": 2}]}))

    def test_personal_and_system_folders_are_switches(self) -> None:
        with mock.patch.object(folder_lock, "personal", return_value=[str(self.home / "Documents")]), \
                mock.patch.object(folder_lock, "system", return_value=[str(self.home / "Windows")]), \
                mock.patch.dict(os.environ, {"USERPROFILE": str(self.home)}):
            personal, system = {folder_lock.PERSONAL: folder_lock.ON}, {folder_lock.SYSTEM: folder_lock.ON}
            doc, win = {"path": str(self.home / "Documents" / "a.txt")}, {"path": str(self.home / "Windows" / "a.dll")}
            self.assertTrue(self.refused("file.text", doc, personal))
            self.assertFalse(self.refused("file.text", win, personal))
            self.assertTrue(self.refused("file.write", win, system))
            self.assertFalse(self.refused("file.text", doc, system))
            self.assertTrue(self.refused("system.run", {"command": "[Environment]::GetFolderPath('MyDocuments')"}, personal))
            self.assertTrue(self.refused("system.run", {"command": "dir Documents"}, personal))
            self.assertFalse(self.refused("system.run", {"command": "ipconfig /all"}, {**personal, **system}))

    def test_the_real_personal_folders_are_found(self) -> None:
        found = [os.path.basename(folder).lower() for folder in folder_lock.personal()]
        self.assertTrue(found)
        self.assertTrue(all(os.path.isabs(folder) for folder in folder_lock.personal()))
        self.assertIn(os.path.normcase(os.environ.get("SystemRoot", "C:\\Windows")),
                      [os.path.normcase(folder) for folder in folder_lock.system()])

    def test_a_folder_the_app_needs_cannot_be_closed(self) -> None:
        (self.home / "app").mkdir()
        self.assertTrue(folder_lock.too_wide(str(self.home)))          # lleva dentro lo que la app necesita
        self.assertTrue(folder_lock.too_wide("C:\\"))
        self.assertTrue(folder_lock.too_wide("relativa\\carpeta"))
        self.assertFalse(folder_lock.too_wide(str(self.secret)))
        wide = {folder_lock.PREFIX + os.path.normcase(str(self.home)): folder_lock.SHUT}
        self.assertFalse(self.refused("file.text", {"path": str(self.home / "libre.txt")}, wide))

    def test_the_explorer_showing_it_is_a_blocked_window(self) -> None:
        self.assertTrue(folder_lock.explorer_title("Privado - Explorador de archivos", self.saved))
        self.assertTrue(folder_lock.explorer_title(str(self.secret) + "\\dentro", self.saved))
        self.assertFalse(folder_lock.explorer_title("Descargas - Explorador de archivos", self.saved))
        self.assertFalse(folder_lock.explorer_title("Privado", {}))

    def test_the_owner_s_choice_is_saved_with_the_permissions(self) -> None:
        store = Permissions(self.home / "permissions.json")
        key = folder_lock.PREFIX + os.path.normcase(str(self.secret))
        self.assertTrue(store.set(key, modes.DENY))
        self.assertTrue(store.set(folder_lock.PERSONAL, modes.ALLOW))
        again = Permissions(self.home / "permissions.json").as_dict()
        self.assertEqual((again[key], again[folder_lock.PERSONAL]), (modes.DENY, modes.ALLOW))
        self.assertEqual(folder_lock.chosen(again), [os.path.normcase(str(self.secret))])
        self.assertTrue(store.set(key, modes.ALLOW))                  # quitarla la borra
        self.assertNotIn(key, store.as_dict())
        for bad in ("folder.c:", "folder.relativa\\x", "folder.C:\\Mayus\\x", "folder.c:\\a\\b*", "folder.c:\\a\\..\\b" * 60):
            self.assertFalse(store.set(bad, modes.DENY), bad)


if __name__ == "__main__":
    unittest.main()
