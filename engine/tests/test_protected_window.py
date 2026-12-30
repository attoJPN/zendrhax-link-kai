"""Una ventana que no se deja capturar, de verdad: a Muse le llega el motivo y no una foto en negro."""

from __future__ import annotations

import concurrent.futures
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("MUSEGADGET_STATE_DIR", tempfile.mkdtemp(prefix="musewin-protected-"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import musewin  # noqa: E402,F401
from musewin import desktop_input, screen  # noqa: E402
from musewin.desktop_input import WindowInfo  # noqa: E402
from musewin.executor_win import WindowsExecutor  # noqa: E402

TITLE = "Ventana que no se deja capturar"
FORM = r"""
Add-Type -WarningAction SilentlyContinue -ReferencedAssemblies System.Windows.Forms, System.Drawing -TypeDefinition @'
using System; using System.Runtime.InteropServices; using System.Windows.Forms;
public class Quiet : Form {
    protected override bool ShowWithoutActivation { get { return true; } }
    [DllImport("user32.dll")] public static extern bool SetWindowDisplayAffinity(IntPtr window, uint affinity);
}
'@
$f = New-Object Quiet
$f.Text = 'TITLE'; $f.StartPosition = 'Manual'; $f.ShowInTaskbar = $false; $f.FormBorderStyle = 'None'
$f.Location = New-Object Drawing.Point 80, 460; $f.ClientSize = New-Object Drawing.Size 300, 120
$f.BackColor = [Drawing.Color]::Orange
$f.Add_Shown({ [void][Quiet]::SetWindowDisplayAffinity($f.Handle, 0x11)
    [Console]::Out.WriteLine($f.Handle.ToInt64()); [Console]::Out.Flush() })
$t = New-Object Windows.Forms.Timer; $t.Interval = 60000; $t.Add_Tick({ $f.Close() }); $t.Start()   # nunca se queda abierta
[Windows.Forms.Application]::Run($f)
""".replace("TITLE", TITLE)


@unittest.skipUnless(sys.platform == "win32", "solo Windows")
class ProtectedWindowTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls) -> None:
        from test_window_reader import close_form, open_form
        form, cls.handle = open_form(FORM)
        cls.addClassCleanup(close_form, form)
        if not screen.protected(cls.handle):
            raise unittest.SkipTest("este Windows no deja proteger la ventana")

    def setUp(self) -> None:
        self.sent: list = []
        self.executor = WindowsExecutor()
        self.executor.send_image = self._send
        self.executor.may_read_screen = self.executor.may_send_screen = lambda: True
        self.addCleanup(desktop_input.forget)

    def _send(self, *picture):
        self.sent.append(picture)
        done = concurrent.futures.Future()
        done.set_result({})
        return done

    def test_no_black_picture_is_sent(self) -> None:
        answer = self.executor.run("screen.capture", {"window": TITLE})
        self.assertFalse(answer["ok"])
        self.assertIn("out of every capture", answer["error"])
        self.assertEqual(self.sent, [])

    def test_reading_it_says_why_there_is_nothing(self) -> None:
        plain = self.executor.run("screen.read", {"window": TITLE})
        self.assertIn("out of every capture", plain["payload"]["note"])
        seen = self.executor.run("screen.read", {"window": TITLE, "ocr": True, "motion": True})
        self.assertIn("out of every capture", seen["payload"]["ocr_error"])
        self.assertIn("out of every capture", seen["payload"]["motion"])

    def test_after_the_steps_the_whole_screen_is_not_sent_instead(self) -> None:
        self.assertIsNone(self.executor._picture_after(TITLE, {}))
        self.assertEqual(self.sent, [])

    def test_muse_is_told_that_its_steps_cannot_be_checked(self) -> None:
        read = self.executor._read_window
        self.executor._read_window = lambda window: read(TITLE)         # la que queda delante tras los pasos
        with mock.patch.object(desktop_input, "perform", lambda *args, **more: {"done": 1}):
            answer = self.executor.run("screen.input", {"window": TITLE, "steps": [{"do": "wait", "seconds": 0.1}]})
        self.assertIn("cannot be checked", answer["payload"]["note"], answer)
        self.assertEqual(self.sent, [])

    def test_a_picture_of_the_screen_says_what_is_missing(self) -> None:
        desktop = desktop_input.Desktop()
        desktop.foreground = lambda: desktop.info(self.handle)
        self.executor._desktop = lambda: desktop
        self.executor._capture = lambda monitor, window: screen.Capture(
            image=b"png", width=4, height=3, scale=1.0, what="the screen", area={"x": 0, "y": 0, "width": 4, "height": 3})
        self.assertIn("is not in it", self.executor.run("screen.capture", {})["payload"]["note"])
        desktop.foreground = lambda: WindowInfo(0, 0, "", "")
        self.assertNotIn("is not in it", self.executor.run("screen.capture", {})["payload"]["note"])


if __name__ == "__main__":
    unittest.main()
