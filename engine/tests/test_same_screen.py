"""Un «sí» a pulsar o escribir sigue valiendo si Muse relee la ventana y no ha cambiado nada; si cambió, no."""

from __future__ import annotations

import dataclasses
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("MUSEGADGET_STATE_DIR", tempfile.mkdtemp(prefix="musewin-test-"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))     # también lanzadas desde la raíz del repo

import musewin  # noqa: F401  (pone el SDK en la ruta)
from musegadget.identity import Identity
from musewin import desktop_input as di, same_screen, screen_text
from musewin.approvals import Approver, exact_of
from musewin.chat_approval import ChatApprovals
from musewin.executor_win import WindowsExecutor
from musewin.permissions import ASK, Permissions
from musewin.service_win import WindowsService
from tests.test_engine import FakeAppLink, asking, chat_event, muse_event
from tests.test_other_ai import Desktop

AREA = {"x": 0, "y": 0, "width": 800, "height": 600}


def control(number: int, name: str, kind: str = "Button", left: int = 100, value: str = "", identity: str = ""):
    return screen_text.Element(number, kind, name, value, "", left, 300, 80, 30, identity or f"7.{name}")


BOX, SEND, YES, CLOCK = (control(1, "Mensaje", "Edit"), control(2, "Enviar", left=200), control(3, "Aceptar", left=300),
                         control(4, "10:59", "Text", left=400))


def reading(*controls, title: str = "Claude", handle: int = 7, pid: int = 70):
    return screen_text.Reading(handle, title, dict(AREA), tuple(controls), False, pid)


WRITE = {"steps": [{"do": "click", "element": 1}, {"do": "type", "text": "hola"}], "window": "Claude"}


class ApprovedTest(unittest.TestCase):
    def setUp(self) -> None:
        self.addCleanup(di.forget)

    def mark(self, params: dict, *controls, **window) -> str:
        di.remember_reading(reading(*(controls or (BOX, SEND, YES, CLOCK)), **window))
        order, screen = same_screen.approved(params)
        return exact_of("screen.input", {**order, "\0view": screen})

    def test_reading_again_keeps_it(self) -> None:
        for steps in (WRITE["steps"], [{"do": "click", "element": 2}], [{"do": "key", "keys": "enter"}],
                      [{"do": "click", "element": 3}], [{"do": "click", "name": "Enviar"}]):
            with self.subTest(steps=steps):
                self.assertEqual(self.mark({"steps": steps}), self.mark({"steps": steps}))
        # Otro reloj, y el mismo control con otro número.
        late = dataclasses.replace(CLOCK, name="11:00")
        self.assertEqual(self.mark(WRITE), self.mark(WRITE, BOX, SEND, YES, late))
        moved = {"steps": [{"do": "click", "element": 9}, WRITE["steps"][1]], "window": "Claude"}
        self.assertEqual(self.mark(WRITE), self.mark(moved, dataclasses.replace(BOX, number=9), SEND))
        # La página lo volvió a dibujar un poco más allá: sigue siendo el único que se llama así.
        again = dataclasses.replace(BOX, left=140, width=90, identity="7.otro", value="a medias")
        self.assertEqual(self.mark(WRITE), self.mark(WRITE, again, SEND, YES, CLOCK))

    def test_the_same_thing_said_another_way(self) -> None:
        press = self.mark({"steps": [{"do": "click", "element": 2}]})
        for params in ({"steps": [{"do": "click", "name": "Enviar"}]}, {"steps": [{"do": "click", "name": "enviar", "kind": "button"}]},
                       {"steps": [{"do": "invoke", "element": 2}]}, {"steps": [{"do": "click", "element": 2}], "window": "claude"},
                       {"steps": [{"do": "click", "element": 2}, {"do": "wait", "seconds": 1}], "reason": "otra", "nota": "x"}):
            with self.subTest(params=params):
                self.assertEqual(press, self.mark(params))
        for params in ({"steps": [{"do": "double_click", "element": 2}]}, {"steps": [{"do": "click", "element": 1}]},
                       {"steps": [{"do": "click", "element": 2}], "window": "Correo"},
                       {"steps": [{"do": "click", "element": 2}], "stop_if": ["Error"]},
                       {"steps": [{"do": "click", "element": 2}, {"do": "key", "keys": "enter"}]}):
            with self.subTest(params=params):
                self.assertNotEqual(press, self.mark(params))
        # Con dos iguales hay que saber cuál: el sitio cuenta.
        twin = dataclasses.replace(SEND, number=8, left=600, identity="7.gemelo")
        self.assertNotEqual(self.mark({"steps": [{"do": "click", "element": 2}]}, SEND, twin),
                            self.mark({"steps": [{"do": "click", "element": 8}]}, SEND, twin))

    def test_anything_else_asks_again(self) -> None:
        first = self.mark(WRITE)
        other = {**WRITE, "steps": [WRITE["steps"][0], {"do": "type", "text": "hola."}]}
        self.assertNotEqual(first, self.mark(other))
        for window in ({"title": "Otro chat"}, {"handle": 8}, {"pid": 71}):
            with self.subTest(window=window):
                self.assertNotEqual(first, self.mark(WRITE, **window))
        for change in ({"name": "Buscar"}, {"kind": "Button"}):
            with self.subTest(change=change):
                self.assertNotEqual(first, self.mark(WRITE, dataclasses.replace(BOX, **change), SEND, YES, CLOCK))
        # El número 1 es ahora otra cosa.
        self.assertNotEqual(first, self.mark(WRITE, dataclasses.replace(SEND, number=1), dataclasses.replace(BOX, number=2)))

    def test_what_does_not_speak_for_itself_needs_the_whole_window(self) -> None:
        nameless = control(5, "", left=500, identity="7.5")
        warning = control(4, "Se borrará todo", "Text", left=400)
        for steps in ([{"do": "key", "keys": "enter"}], [{"do": "type", "text": "hola"}, {"do": "click", "element": 2}],
                      [{"do": "click", "element": 3}], [{"do": "click", "name": "Aceptar"}], [{"do": "click", "element": 5}]):
            with self.subTest(steps=steps):
                before = self.mark({"steps": steps}, BOX, SEND, YES, CLOCK, nameless)
                self.assertEqual(before, self.mark({"steps": steps}, BOX, SEND, YES, CLOCK, nameless))
                self.assertNotEqual(before, self.mark({"steps": steps}, BOX, SEND, YES, warning, nameless))

    def test_coordinates_are_for_that_view_only(self) -> None:
        clock = iter(range(100, 200))
        with mock.patch.object(di.time, "monotonic", lambda: next(clock)):
            steps = {"steps": [{"do": "click", "x": 10, "y": 10}]}
            self.assertNotEqual(self.mark(steps), self.mark(steps))
            unknown = {"steps": [{"do": "click", "element": 77}]}
            self.assertNotEqual(self.mark(unknown), self.mark(unknown))
        di.forget()
        self.assertEqual(same_screen.approved(WRITE), (WRITE, None))
        self.assertIsNone(same_screen.approved({"steps": [{"do": "click", "name": "Enviar"}], "window": "Claude"})[1])

    def test_doing_something_else_in_between_spends_it(self) -> None:
        first = self.mark(WRITE)
        for name in same_screen.LOOKS:
            same_screen.moved(name)
        self.assertEqual(first, self.mark(WRITE))
        for name in ("screen.input", "screen.arrange", "system.run", "mcp.web.open", "algo.nuevo"):
            with self.subTest(name=name):
                before = self.mark(WRITE)
                same_screen.moved(name)
                self.assertNotEqual(before, self.mark(WRITE))


class InTheChatTest(unittest.TestCase):
    """Lo que le pasó al dueño: sí, releer, y la misma orden."""

    def setUp(self) -> None:
        self.addCleanup(di.forget)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        permissions = Permissions(Path(folder.name, "permissions.json"))
        permissions.set("screen.input", ASK)
        self.desktop, self.executor = Desktop(), WindowsExecutor()
        self.executor._desktop = lambda: self.desktop
        self.executor.may_read_screen = lambda: False
        self.chat = ChatApprovals(FakeAppLink(), lambda: True, "homelink-abc123", retry_wait_s=0)
        self.chat.recent = lambda: []
        self.service = WindowsService(identity=Identity("homelink-abc123", "AA:BB:CC:DD:EE:FF"), executor=self.executor,
                                      display_name="PC", approver=Approver(self.chat.ask, permissions=permissions))
        self.service.chat_approvals = self.chat
        # Aquí se prueba para qué vale el «sí», no cómo se mueve el ratón.
        self.done: list = []
        patch = mock.patch.object(di, "perform", lambda steps, *_a, **_k: self.done.append(steps) or {"done": len(steps)})
        patch.start()
        self.addCleanup(patch.stop)

    def write(self) -> dict:
        return self.service.run_command("screen.input", WRITE)

    def yes(self, at_ms: int) -> None:
        self.assertIn("not run yet", self.write()["error"])
        self.chat.take(asking(self.chat, at_ms))
        self.chat.take(chat_event("sí", at_ms + 1000))

    def test_one_question_is_enough(self) -> None:
        di.remember_reading(reading(BOX, SEND, CLOCK))
        self.yes(4_000_000_000_000)
        di.remember_reading(reading(BOX, SEND, dataclasses.replace(CLOCK, name="11:00")))
        # Con otras letras, que es como lo repite: otro número y sin nombrar la ventana.
        di.remember_reading(reading(dataclasses.replace(BOX, number=9), SEND))
        self.assertTrue(self.service.run_command("screen.input", {
            "steps": [{"do": "click", "element": 9}, {"do": "type", "text": "hola"}], "reason": "otra vez"})["ok"])
        di.remember_reading(reading(BOX, SEND))
        self.assertEqual(len(self.done), 1)
        self.assertIn("not run yet", self.write()["error"])         # el «sí» valía una vez
        self.assertEqual(len(self.done), 1)

    def test_muse_is_told_when_a_yes_could_not_count(self) -> None:
        di.remember_reading(reading(BOX, SEND))
        first = self.write()["error"]
        self.chat.take(muse_event(4_000_000_000_000))           # pregunta sin la referencia
        self.chat.take(chat_event("sí", 4_000_000_001_000))
        again = self.write()["error"]
        self.assertNotIn("already answered", first)
        self.assertTrue(again.startswith("not run: the owner already answered"), again)
        self.assertIn(self.chat.reference() or next(iter(self.chat._questions.values())).reference, again)
        self.assertEqual(self.done, [])

    def test_another_chat_is_asked_again(self) -> None:
        di.remember_reading(reading(BOX, SEND))
        self.yes(4_000_000_000_000)
        di.remember_reading(reading(BOX, SEND, title="Otro chat - Claude"))
        self.assertIn("not run yet", self.write()["error"])
        self.assertEqual(self.done, [])


if __name__ == "__main__":
    unittest.main()
