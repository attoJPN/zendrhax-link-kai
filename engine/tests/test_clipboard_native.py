"""El portapapeles con Windows de verdad, sin tocar el del dueño: en una estación de ventanas aparte."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))     # también lanzadas desde la raíz del repo

from musewin import clipboard

HERE = Path(__file__).parent


class NativeClipboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        ran = subprocess.run([sys.executable, "-X", "utf8", str(HERE / "clipboard_station.py"), str(HERE.parent)],
                             capture_output=True, text=True, encoding="utf-8", timeout=60,
                             creationflags=subprocess.CREATE_NO_WINDOW)
        if ran.returncode:
            raise AssertionError(ran.stderr[-2000:])
        cls.seen = json.loads(ran.stdout.strip().splitlines()[-1])
        if "skip" in cls.seen:
            raise unittest.SkipTest(cls.seen["skip"])

    def test_a_text_is_written_and_read_back(self) -> None:
        self.assertEqual(["empty", "empty"], self.seen["empty"])
        self.assertTrue(self.seen["wrote"])
        self.assertEqual({"kind": "text", "text": "hola ñ", "characters": 6, "truncated": False}, self.seen["read"])
        self.assertEqual(["text", "hola ñ"], self.seen["peek"])
        self.assertEqual((True, "segundo"), (self.seen["again"], self.seen["read_again"]))     # y reemplaza lo que había

    def test_every_private_mark_hides_it_from_the_read_and_from_the_preview_alike(self) -> None:
        self.assertEqual(6, len(self.seen["marks"]))
        for name, size, private, read, preview in self.seen["marks"]:
            with self.subTest(name, size=size):
                self.assertEqual(("private", "private") if private else ("text", "text"), (read, preview))

    def test_what_a_blocked_program_copied_is_private_in_both(self) -> None:
        knows, read, preview, other = self.seen["owner"]
        self.assertTrue(knows)
        self.assertEqual(("private", "private", "text"), (read, preview, other))

    def test_the_windows_calls_are_typed_once_for_everyone(self) -> None:
        import ctypes
        _user32, kernel32, _shell32 = clipboard._api()
        self.assertIs(kernel32.GlobalLock.restype, ctypes.c_void_p)
        source = Path(clipboard.__file__).read_text(encoding="utf-8")
        # Una sola puerta a Windows: una instancia nueva devolvería los punteros cortados a 32 bits.
        self.assertEqual(1, source.count('ctypes.WinDLL("kernel32")'))
        self.assertNotIn("OpenClipboard(None)", source[source.index("def write("):source.index("def objection(")])


if __name__ == "__main__":
    unittest.main()
