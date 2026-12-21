"""Otro Muse en el mismo PC: su vinculación vive en ``state-<id>``, dentro de la carpeta de la app.

La app decide qué carpeta de estado usa el motor (``MUSEGADGET_STATE_DIR``). Lo que se comprueba aquí es que, sea
cual sea, lo de TODOS los Muse sigue cerrado para Muse: su token y su vinculación, los del de siempre y los de otro.
"""

from __future__ import annotations

import os
import tempfile
import unittest
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))     # también lanzadas desde la raíz del repo
os.environ.setdefault("MUSEGADGET_STATE_DIR", str(Path(tempfile.mkdtemp(prefix="zl-accounts-")) / "state"))

from musewin import own_files  # noqa: E402
from musegadget import config  # noqa: E402


class OtherMuseTest(unittest.TestCase):
    def setUp(self):
        self.data = Path(tempfile.mkdtemp(prefix="zl-accounts-"))
        for folder in ("state", "state-ab12cd", "state-zz99zz", "WebView2", "WebView2-ab12cd"):
            (self.data / folder).mkdir()
            (self.data / folder / "sdk_token").write_text("x", encoding="utf-8")
        patch = mock.patch.dict(os.environ, {"MUSEGADGET_STATE_DIR": str(self.data / "state-ab12cd")})
        patch.start()
        self.addCleanup(patch.stop)

    def test_the_app_folder_is_still_the_whole_folder(self):
        self.assertEqual(config.state_dir(), self.data / "state-ab12cd")
        self.assertEqual(own_files.data_folder(), self.data)

    def test_every_muse_s_pairing_is_closed_to_file_commands(self):
        for folder in ("state", "state-ab12cd", "state-zz99zz", "WebView2", "WebView2-ab12cd"):
            path = str(self.data / folder / "sdk_token")
            for command in ("file.read", "file.text", "file.view", "file.doc", "file.write", "file.edit"):
                with self.subTest(folder=folder, command=command):
                    self.assertEqual(own_files.refusal(command, {"path": path}), own_files.REFUSAL)
        self.assertEqual(own_files.refusal("file.read", {"path": str(self.data / "muse-accounts.json")}), own_files.REFUSAL)
        self.assertEqual(own_files.refusal("file.write", {"path": str(self.data / "muse-accounts.json")}), own_files.REFUSAL)

    def test_a_search_does_not_go_in(self):
        self.assertIn(os.path.normcase(str(self.data)), own_files.shut())

    def test_a_command_that_names_them_is_held(self):
        for text in (f'type "{self.data}\\state\\sdk_token"', f'copy "{self.data}\\state-zz99zz" C:\\x',
                     "setx MUSEGADGET_STATE_DIR C:\\x", f'echo x > "{self.data}\\muse-accounts.json"'):
            with self.subTest(text=text[:20]):
                self.assertTrue(own_files.names("system.run", {"command": text}))


if __name__ == "__main__":
    unittest.main()
