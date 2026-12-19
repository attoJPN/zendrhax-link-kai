"""El dueño retira el permiso de ratón y teclado mientras unos pasos ya aceptados esperan: no se hace nada más."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))     # también lanzadas desde la raíz del repo

from musewin import desktop_input, screen_text
from musewin.executor_win import WindowsExecutor
from musewin.permissions import Permissions
from tests import test_screen_flow as flow        # el módulo, no la clase: así sus pruebas no corren dos veces
from tests.test_screen_flow import element, reading


class WithdrawnWhileWaiting(flow.FlowTest):
    """Con el ejecutor de verdad y un escritorio de mentira: ninguna tecla ni clic llega al PC."""

    def setUp(self) -> None:
        super().setUp()
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.permissions = Permissions(Path(self.folder.name) / "permissions.json")
        self.permissions.set("screen.input", "allow")
        self.executor.control_turn = lambda: self.permissions.tightened("screen.input")
        self.desktop.pace = 0.05

    def waiting(self, *then: dict, to: str = "deny", back: str | None = None) -> dict:
        """Espera a «Guardar»; mientras se mira la ventana, el dueño cambia el permiso (y quizá lo devuelve)."""
        def changed(window):
            self.permissions.set("screen.input", to)
            if back:
                self.permissions.set("screen.input", back)
            return reading(element(1, "Guardar"))
        self.executor._read_window = changed
        return self.run_steps({"do": "wait_for", "name": "Guardar", "seconds": 5}, *then)

    def assert_stopped(self, result: dict) -> None:
        self.assertFalse(result["ok"], result)
        self.assertIn("no longer lets you use the mouse and keyboard", result["error"])
        self.assertIn("ask the owner", result["error"])
        self.assertEqual([did for did in self.desktop.did if did[0] != "activate"], [])

    def test_blocking_stops_the_click_that_came_next(self) -> None:
        self.assert_stopped(self.waiting({"do": "click", "name": "Guardar"}))
        self.assertEqual(self.permissions.mode("screen.input"), "deny")

    def test_blocking_stops_the_text_that_came_next(self) -> None:
        self.assert_stopped(self.waiting({"do": "type", "text": "hola"}))

    def test_blocking_stops_the_keys_that_came_next(self) -> None:
        self.assert_stopped(self.waiting({"do": "key", "keys": "enter"}))

    def test_going_back_to_asking_stops_it_too(self) -> None:
        self.assert_stopped(self.waiting({"do": "click", "name": "Guardar"}, to="ask"))

    def test_withdrawing_and_giving_it_back_does_not_revive_what_was_running(self) -> None:
        self.assert_stopped(self.waiting({"do": "click", "name": "Guardar"}, back="allow"))
        self.assertEqual(self.permissions.mode("screen.input"), "allow")

    def test_it_says_how_far_it_got(self) -> None:
        result = self.waiting({"do": "click", "name": "Guardar"})
        self.assertIn("before step 2 of 2", result["error"])

    def test_another_permission_changing_does_not_stop_it(self) -> None:
        def other(window):
            self.permissions.set("pc.clipboard", "deny")
            return reading(element(1, "Guardar"))
        self.executor._read_window = other
        result = self.run_steps({"do": "wait_for", "name": "Guardar", "seconds": 5}, {"do": "click", "name": "Guardar"})
        self.assertTrue(result["ok"], result)

    def test_a_new_order_after_giving_it_back_runs(self) -> None:
        self.waiting({"do": "click", "name": "Guardar"}, back="allow")
        self.desktop.did.clear()
        self.executor._read_window = lambda window: reading(element(1, "Guardar"))
        result = self.run_steps({"do": "wait_for", "name": "Guardar", "seconds": 5}, {"do": "click", "name": "Guardar"})
        self.assertTrue(result["ok"], result)
        self.assertIn(("left", True), self.desktop.did)


class WithdrawnBeforeADirectAction(unittest.TestCase):
    """Marcar una casilla, pulsar un botón o elegir, por accesibilidad: si el permiso se retira mientras se
    prepara, la acción no llega al control. El lanzador es de mentira: no se toca ninguna ventana."""

    def setUp(self) -> None:
        self.desktop = flow.FakeDesktop()
        self.executor = WindowsExecutor()
        self.executor._desktop = lambda: self.desktop
        self.executor.may_read_screen = lambda: True
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.permissions = Permissions(Path(self.folder.name) / "permissions.json")
        self.permissions.set("screen.input", "allow")
        self.executor.control_turn = lambda: self.permissions.tightened("screen.input")
        self.sent = mock.Mock(return_value=(b"sent", b"", 0, False))
        self.executor._run_child = self.sent
        self.addCleanup(desktop_input.forget)

    def act(self, do: str, kind: str, during=None) -> dict:
        control = screen_text.Element(1, kind, "Exportar", "", "", 310, 220, 40, 30, "42.1")
        window = screen_text.Reading(7, self.desktop.NOTEPAD.title, {"x": 300, "y": 200, "width": 800, "height": 600},
                                     (control,), False, 70)
        self.executor._read_window = lambda name: window
        desktop_input.remember_reading(window)
        if during is not None:
            where = self.desktop.origin

            def origin(handle):         # lo último que se prepara antes de mandar la acción
                during()
                return where(handle)
            self.desktop.origin = origin
        with mock.patch.object(screen_text, "read", return_value=window):
            return self.executor.run("screen.input", {"steps": [{"do": do, "element": 1}], "task": "Opciones"})

    KINDS = (("toggle", "CheckBox"), ("invoke", "Button"), ("select", "ListItem"))

    def test_with_the_permission_as_it_was_the_action_is_sent(self) -> None:
        for do, kind in self.KINDS:
            self.sent.reset_mock()
            self.assertTrue(self.act(do, kind)["ok"], do)
            self.sent.assert_called_once()

    def test_blocking_while_it_is_prepared_sends_nothing(self) -> None:
        for do, kind in self.KINDS:
            self.permissions.set("screen.input", "allow")
            result = self.act(do, kind, during=lambda: self.permissions.set("screen.input", "deny"))
            self.assertFalse(result["ok"], do)
            self.assertIn("no longer lets you use the mouse and keyboard", result["error"])
            self.sent.assert_not_called()
            self.assertEqual([], self.desktop.did)

    def test_blocking_and_allowing_again_does_not_revive_it(self) -> None:
        def both() -> None:
            self.permissions.set("screen.input", "deny")
            self.permissions.set("screen.input", "allow")
        self.assertFalse(self.act("toggle", "CheckBox", during=both)["ok"])
        self.sent.assert_not_called()
        self.assertEqual(self.permissions.mode("screen.input"), "allow")

    def test_going_back_to_asking_stops_it_too(self) -> None:
        self.assertFalse(self.act("invoke", "Button", during=lambda: self.permissions.set("screen.input", "ask"))["ok"])
        self.sent.assert_not_called()

    def test_the_pause_stops_it_too(self) -> None:
        paused = [False]
        with mock.patch.object(desktop_input, "halted", lambda: paused[0]):
            result = self.act("toggle", "CheckBox", during=lambda: paused.__setitem__(0, True))
        self.assertFalse(result["ok"])
        self.assertIn("paused", result["error"])
        self.sent.assert_not_called()

    def test_another_permission_changing_does_not_stop_it(self) -> None:
        self.assertTrue(self.act("toggle", "CheckBox", during=lambda: self.permissions.set("system.run", "deny"))["ok"])
        self.sent.assert_called_once()


class Tightened(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.permissions = Permissions(Path(self.folder.name) / "permissions.json")

    def test_only_what_leaves_muse_less_counts(self) -> None:
        count = lambda: self.permissions.tightened("screen.input")     # noqa: E731
        self.assertEqual(count(), 0)
        self.permissions.set("screen.input", "allow")       # de preguntar a permitir: amplía
        self.assertEqual(count(), 0)
        self.permissions.set("screen.input", "ask")
        self.permissions.set("screen.input", "ask")         # lo mismo otra vez no es un cambio
        self.assertEqual(count(), 1)
        self.permissions.set("screen.input", "deny")
        self.assertEqual(count(), 2)
        self.permissions.set("screen.input", "allow")
        self.assertEqual(count(), 2)

    def test_a_profile_counts_as_well(self) -> None:
        self.permissions.set("screen.input", "allow")
        self.assertTrue(self.permissions.set_many({"screen.input": "deny", "system.run": "allow"}))
        self.assertEqual((self.permissions.tightened("screen.input"), self.permissions.tightened("system.run")), (1, 0))

    def test_a_restriction_the_disk_refused_counts_too(self) -> None:
        from unittest import mock
        self.permissions.set("screen.input", "allow")
        with mock.patch.object(Permissions, "_save", side_effect=OSError("disco")):
            self.assertFalse(self.permissions.set("screen.input", "deny"))
        self.assertEqual((self.permissions.mode("screen.input"), self.permissions.tightened("screen.input")), ("deny", 1))


if __name__ == "__main__":
    unittest.main()
