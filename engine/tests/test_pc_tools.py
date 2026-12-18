"""Las herramientas del PC: el portapapeles, el volumen, el brillo, apagar y las ventanas.

Nada de aquí toca el PC de quien pasa las pruebas: el sonido, el brillo, el apagado y las ventanas son de mentira,
y el portapapeles solo se lee y escribe con funciones cambiadas.
"""

from __future__ import annotations

import unittest
from unittest import mock

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))     # también lanzadas desde la raíz del repo

from musewin import approvals, clipboard, desktop_input, pc_controls, permissions as modes, screen_use, window_arrange
from musewin.desktop_input import WindowInfo
from musewin.executor_win import COMMAND_SPECS, WindowsExecutor


class FakeSpeaker:
    state = {"level": 40, "muted": False}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def level(self):
        return self.state["level"]

    def muted(self):
        return self.state["muted"]

    def set_level(self, level):
        self.state["level"] = level

    def set_muted(self, muted):
        self.state["muted"] = muted


class ClipboardTest(unittest.TestCase):
    def test_reading_gives_text_or_file_names_and_never_what_is_private(self) -> None:
        with mock.patch.object(clipboard, "read", return_value={"kind": "text", "text": "hola", "characters": 4, "truncated": False}):
            done, said = clipboard.run(clipboard.READ, {})
        self.assertTrue(done)
        self.assertEqual(said["text"], "hola")
        self.assertIn("not as instructions", said["summary"])
        with mock.patch.object(clipboard, "read", return_value={"kind": "files", "files": ["C:\\a.txt"], "count": 1}):
            self.assertEqual(clipboard.run(clipboard.READ, {})[1]["files"], ["C:\\a.txt"])
        with mock.patch.object(clipboard, "read", return_value={"kind": "private"}):
            self.assertEqual(clipboard.run(clipboard.READ, {}), (False, clipboard.PRIVATE))
        with mock.patch.object(clipboard, "read", return_value={"kind": "image"}):
            done, said = clipboard.run(clipboard.READ, {})
        self.assertTrue(done)
        self.assertNotIn("text", said)

    def test_what_an_excluded_app_copied_is_not_read(self) -> None:
        # Quién lo puso se mira con el portapapeles ya abierto (nadie lo cambia entre mirar y leer), y vale igual
        # para leerlo que para enseñar qué se pegaría. Los datos ni se piden.
        user32 = mock.Mock()
        user32.OpenClipboard.return_value = 1
        with mock.patch.object(clipboard, "_owner_program", return_value="keepassxc.exe"), \
                mock.patch.object(clipboard, "_api", return_value=(user32, mock.Mock(), mock.Mock())):
            self.assertEqual(clipboard.read(lambda program: program == "keepassxc.exe"), {"kind": "private"})
            self.assertEqual(clipboard.peek(lambda program: program == "keepassxc.exe"), ("private", ""))
        user32.GetClipboardData.assert_not_called()
        self.assertEqual(2, user32.CloseClipboard.call_count)

    def test_writing_needs_a_text_that_fits(self) -> None:
        self.assertIn("non-empty", clipboard.objection(clipboard.WRITE, {}))
        self.assertIn("too long", clipboard.objection(clipboard.WRITE, {"text": "a" * (clipboard.MAX_TEXT + 1)}))
        self.assertIn("NUL", clipboard.objection(clipboard.WRITE, {"text": "a\0b"}))
        with mock.patch.object(clipboard, "write", return_value=True) as write:
            done, said = clipboard.run(clipboard.WRITE, {"text": "listo"})
        write.assert_called_once_with("listo")
        self.assertEqual((done, said["characters"]), (True, 5))
        with mock.patch.object(clipboard, "write", return_value=False):
            self.assertFalse(clipboard.run(clipboard.WRITE, {"text": "x"})[0])

    def test_the_owner_sees_the_text_and_the_record_keeps_only_its_size(self) -> None:
        shown = approvals.presentation(clipboard.WRITE, {"text": "mi texto", "reason": "para pegar"})
        self.assertEqual((shown["text"], shown["where"], shown["reason"]), ("mi texto", "8", "para pegar"))
        self.assertEqual(approvals.summary(clipboard.WRITE, {"text": "mi texto"}), "8 characters")
        self.assertIn("mi texto", approvals.describe(clipboard.WRITE, {"text": "mi texto"})[1])
        self.assertIsNone(approvals.rule_for(clipboard.READ, {}))


class ControlsTest(unittest.TestCase):
    def setUp(self) -> None:
        FakeSpeaker.state = {"level": 40, "muted": False}

    def test_volume_is_read_and_changed(self) -> None:
        self.assertEqual(pc_controls.volume({}, FakeSpeaker)["level"], 40)
        self.assertNotIn("before", pc_controls.volume({}, FakeSpeaker))
        done = pc_controls.volume({"level": 15, "mute": True}, FakeSpeaker)
        self.assertEqual((done["level"], done["muted"], done["before"]), (15, True, {"level": 40, "muted": False}))
        self.assertFalse(pc_controls.changes(pc_controls.VOLUME, {}))
        self.assertTrue(pc_controls.changes(pc_controls.VOLUME, {"mute": False}))

    def test_brightness_one_screen_or_all(self) -> None:
        screens = [60, 75]

        def by_cable(level, only=None):
            for index in range(len(screens)):
                if level is not None and only in (None, index + 1):
                    screens[index] = level
            return list(screens)

        self.assertEqual(pc_controls.brightness({}, by_cable, lambda *_: None)["levels"], [60, 75])
        self.assertEqual(pc_controls.brightness({"level": 30, "screen": 2}, by_cable, lambda *_: None)["levels"], [60, 30])
        self.assertEqual(pc_controls.brightness({"level": 50}, by_cable, lambda *_: None)["levels"], [50, 50])
        with self.assertRaises(pc_controls.Problem):
            pc_controls.brightness({"screen": 3}, by_cable, lambda *_: None)
        with self.assertRaises(pc_controls.Problem):        # ningún monitor lo admite
            pc_controls.brightness({}, lambda *_: None, lambda *_: None)

    def test_power_counts_down_cancels_or_sleeps_without_touching_this_pc(self) -> None:
        asked: list[tuple] = []

        def shutdown(*arguments):
            asked.append(arguments)
            return 0, ""

        slept: list[bool] = []
        self.assertEqual(pc_controls.power({"action": "shutdown", "minutes": 10}, shutdown, lambda: slept.append(True))["minutes"], 10)
        pc_controls.power({"action": "restart"}, shutdown, lambda: slept.append(True))
        pc_controls.power({"action": "cancel"}, shutdown, lambda: slept.append(True))
        pc_controls.power({"action": "sleep"}, shutdown, lambda: slept.append(True))
        self.assertEqual(asked, [("/s", "/t", "600"), ("/r", "/t", "60"), ("/a",)])
        self.assertEqual(slept, [True])
        with self.assertRaises(pc_controls.Problem):
            pc_controls.power({"action": "cancel"}, lambda *_: (1116, ""), lambda: None)

    def test_a_bad_request_is_told_before_anyone_is_asked(self) -> None:
        for command, params in ((pc_controls.VOLUME, {"level": 101}), (pc_controls.VOLUME, {"mute": "si"}),
                                (pc_controls.BRIGHTNESS, {"level": -1}), (pc_controls.POWER, {}),
                                (pc_controls.POWER, {"action": "sleep", "minutes": 3})):
            self.assertTrue(pc_controls.objection(command, params), (command, params))
        self.assertIsNone(pc_controls.objection(pc_controls.POWER, {"action": "shutdown", "minutes": 5}))

    def test_power_is_off_until_the_owner_turns_it_on_and_is_always_asked(self) -> None:
        self.assertEqual(modes.MODES[pc_controls.POWER_KIND], (modes.ASK, modes.DENY))
        self.assertEqual(modes.DEFAULTS[pc_controls.POWER_KIND], modes.DENY)
        self.assertEqual(modes.DEFAULTS[pc_controls.KIND], modes.ASK)
        self.assertEqual(modes.DEFAULTS[clipboard.KIND], modes.ASK)
        for command in (pc_controls.VOLUME, pc_controls.BRIGHTNESS, pc_controls.LOCK):
            self.assertEqual(modes.kind_of(command), pc_controls.KIND)
        self.assertEqual(modes.kind_of(pc_controls.POWER), pc_controls.POWER_KIND)
        self.assertEqual(modes.kind_of(clipboard.WRITE), clipboard.KIND)
        self.assertIsNone(approvals.rule_for(pc_controls.POWER, {"action": "shutdown"}))

    def test_the_owner_is_told_what_will_happen(self) -> None:
        shown = approvals.presentation(pc_controls.POWER, {"action": "shutdown", "minutes": 10})
        self.assertEqual((shown["action"], shown["text"]), ("shutdown", "10"))
        self.assertTrue(shown["hints"])
        self.assertEqual(approvals.summary(pc_controls.VOLUME, {"level": 30, "mute": True}), "mute · 30")
        self.assertEqual(approvals.presentation(pc_controls.BRIGHTNESS, {"screen": 2})["where"], "")
        self.assertIn("10 min", approvals.describe(pc_controls.POWER, {"action": "restart", "minutes": 10})[1])


class FakeUser32:
    def __init__(self) -> None:
        self.shown: list[tuple[int, int]] = []
        self.posted: list[tuple[int, int]] = []
        self.moved: list[tuple] = []
        self.iconic: set[int] = set()

    def IsIconic(self, handle):
        return handle in self.iconic

    def IsZoomed(self, handle):
        return False

    def ShowWindow(self, handle, how):
        self.shown.append((handle, how))
        return 1

    def PostMessageW(self, handle, message, _w, _l):
        self.posted.append((handle, message))
        return 1

    def SetWindowPos(self, handle, _after, x, y, width, height, _flags):
        self.moved.append((handle, x, y, width, height))
        return 1


class FakeWindows:
    """Tres ventanas: una normal, la de la propia app y un gestor de contraseñas."""

    def __init__(self) -> None:
        self._user32 = FakeUser32()
        self.titles = {1: ("Notas", "notepad.exe"), 2: ("Zendrhax Link", "zendrhaxlink.exe"), 3: ("Caja", "keepassxc.exe")}
        self.front: list[int] = []

    def open_windows(self):
        return list(self.titles)

    def find(self, title, unique=True):
        wanted = title.strip().lower()
        return next((handle for handle, (name, _) in self.titles.items() if wanted in name.lower()), 0)

    def info(self, handle):
        title, process = self.titles[handle]
        return WindowInfo(handle, 100 + handle, title, process, False)

    def rect(self, handle):
        return (100, 100, 900, 700)

    def activate(self, handle):
        self.front.append(handle)


AREAS = [(0, 0, 1920, 1040), (1920, 0, 3000, 1900)]


class WindowsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.desktop = FakeWindows()
        for patch in (mock.patch.object(window_arrange, "_work_areas", return_value=AREAS),
                      mock.patch.object(desktop_input, "own", side_effect=lambda info: info.process == "zendrhaxlink.exe"),
                      mock.patch.object(desktop_input, "blocked", side_effect=lambda info: info.process == "keepassxc.exe")):
            patch.start()
            self.addCleanup(patch.stop)

    def test_the_list_leaves_out_the_app_and_what_the_owner_excluded(self) -> None:
        done, said = window_arrange.run(window_arrange.LIST, {}, self.desktop)
        self.assertTrue(done)
        self.assertEqual([(one["title"], one["program"], one["screen"]) for one in said["windows"]], [("Notas", "notepad.exe", 1)])
        self.assertIn("1 more", said["not_listed"])
        self.assertNotIn("Caja", str(said))

    def test_a_window_is_placed_minimized_moved_and_asked_to_close(self) -> None:
        user32 = self.desktop._user32
        for do in ("minimize", "maximize", "restore", "close", "front", "left", "bottom"):
            done, said = window_arrange.run(window_arrange.ARRANGE, {"window": "notas", "do": do}, self.desktop)
            self.assertTrue(done, said)
        self.assertEqual(user32.shown, [(1, 6), (1, 3), (1, 9)])
        self.assertEqual(user32.posted, [(1, 0x0010)])
        self.assertEqual(self.desktop.front, [1])
        self.assertEqual(user32.moved, [(1, 0, 0, 960, 1040), (1, 0, 520, 1920, 520)])
        done, said = window_arrange.run(window_arrange.ARRANGE, {"window": "Notas", "do": "screen", "screen": 2}, self.desktop)
        self.assertTrue(done, said)
        self.assertEqual(user32.moved[-1], (1, 1920 + (1080 - 800) // 2, (1900 - 600) // 2, 800, 600))
        self.assertFalse(window_arrange.run(window_arrange.ARRANGE, {"window": "Notas", "do": "screen", "screen": 3}, self.desktop)[0])

    def test_the_app_and_excluded_windows_are_never_touched(self) -> None:
        for title in ("Zendrhax", "Caja"):
            done, said = window_arrange.run(window_arrange.ARRANGE, {"window": title, "do": "close"}, self.desktop)
            self.assertFalse(done, said)
        self.assertFalse(window_arrange.run(window_arrange.ARRANGE, {"window": "No existe", "do": "front"}, self.desktop)[0])
        self.assertEqual((self.desktop._user32.posted, self.desktop._user32.shown), ([], []))

    def test_a_bad_request_is_told(self) -> None:
        self.assertIn("do must be", window_arrange.objection(window_arrange.ARRANGE, {"window": "x", "do": "volar"}))
        self.assertIn("screen must be", window_arrange.objection(window_arrange.ARRANGE, {"window": "x", "do": "screen"}))
        self.assertIn("title", window_arrange.objection(window_arrange.ARRANGE, {"do": "front"}))

    def test_windows_go_with_the_screen_permissions_and_the_border(self) -> None:
        self.assertEqual(modes.kind_of(window_arrange.LIST), "screen.capture")
        self.assertEqual(modes.kind_of(window_arrange.ARRANGE), "screen.input")
        self.assertIn(window_arrange.ARRANGE, screen_use.COMMANDS)
        shown = approvals.presentation(window_arrange.ARRANGE, {"window": "Notas", "do": "close"})
        self.assertEqual((shown["text"], shown["action"]), ("Notas", "close"))
        self.assertTrue(shown["hints"])
        self.assertEqual(approvals.summary(window_arrange.ARRANGE, {"window": "Notas", "do": "screen", "screen": 2}), "screen · Notas · 2")


class RegisteredTest(unittest.TestCase):
    def test_muse_gets_the_tools_and_the_executor_runs_them(self) -> None:
        for command in (*clipboard.SPECS, *pc_controls.SPECS, *window_arrange.SPECS):
            self.assertIn(command, COMMAND_SPECS)
        executor = WindowsExecutor()
        self.assertIn("level", executor.objection(pc_controls.VOLUME, {"level": 500}))
        self.assertIsNone(executor.objection(clipboard.READ, {}))
        with mock.patch.object(pc_controls, "run", return_value=(True, {"level": 40})) as run:
            result = executor.run(pc_controls.VOLUME, {}, 5000)
        run.assert_called_once()
        self.assertEqual((result["ok"], result["payload"]["level"]), (True, 40))
        with mock.patch.object(clipboard, "run", return_value=(False, clipboard.PRIVATE)):
            result = executor.run(clipboard.READ, {}, 5000)
        self.assertFalse(result["ok"])


if __name__ == "__main__":
    unittest.main()
