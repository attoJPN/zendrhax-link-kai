"""Pasos que esperan a que algo aparezca y pasos que señalan por el nombre, con un escritorio de mentira."""

from __future__ import annotations

import dataclasses
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))     # también lanzadas desde la raíz del repo

from musewin import desktop_input, press_brake, screen_text
from musewin.executor_win import WindowsExecutor
from tests.test_engine import FakeDesktop

AREA = {"x": 300, "y": 200, "width": 800, "height": 600}


def element(number: int, name: str, kind: str = "Button", marks: str = "", left: int = 400, top: int = 300):
    return screen_text.Element(number, kind, name, "", marks, left, top, 80, 30, f"7.{number}")


def reading(*elements, handle: int = 7):
    return screen_text.Reading(handle, FakeDesktop.NOTEPAD.title, dict(AREA), tuple(elements), False, 70)


class FlowTest(unittest.TestCase):
    def setUp(self) -> None:
        self.desktop = FakeDesktop()
        self.executor = WindowsExecutor()
        self.executor._desktop = lambda: self.desktop
        self.allowed = [True]
        self.executor.may_read_screen = lambda: self.allowed[0]
        self.looks: list = []            # lo que se va viendo en la ventana, lectura a lectura; la última se repite
        self.asked: list = []
        self.executor._read_window = self.read
        self.show(element(1, "Abrir"))
        desktop_input.remember_reading(reading(element(1, "Abrir")))
        self.addCleanup(desktop_input.forget)
        patch = mock.patch.object(desktop_input, "POLL_S", 0.001)
        patch.start()
        self.addCleanup(patch.stop)

    def show(self, *elements) -> None:
        self.looks.append(reading(*elements))

    def read(self, window):
        self.asked.append(window)
        if len(self.looks) > 1:
            return self.looks.pop(0)
        # Lo que hay bajo el ratón es lo que se acaba de leer: nada cambió entre mirar y pulsar.
        return self.looks[0]

    def run_steps(self, *steps: dict, **params) -> dict:
        self.desktop.seen = False
        with mock.patch.object(desktop_input, "_still_there", self.still_there):
            return self.executor.run("screen.input", {"steps": list(steps), **params})

    def still_there(self, view, number, point, eye, index):
        self.checked = (view.elements[number].name, point)
        return True

    def clicks(self) -> list:
        return [did for did in self.desktop.did if did[0] in ("move", "left", "right")]

    # --- esperar

    def test_it_waits_until_the_control_is_there_and_then_clicks_it_by_name(self) -> None:
        self.desktop.pace = 0.05
        self.looks = [reading(element(1, "Abrir")), reading(element(1, "Abrir")),
                      reading(element(1, "Abrir"), element(2, "Guardar", left=500, top=400))]
        result = self.run_steps({"do": "wait_for", "name": "guardar", "seconds": 20}, {"do": "click", "name": "Guardar"})
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["payload"]["checks"][0], "appeared")
        self.assertEqual(self.clicks(), [("move", 540, 415), ("left", True), ("left", False)])
        self.assertEqual(self.checked, ("Guardar", (540, 415)))
        self.assertIn("Guardar", result["payload"]["screen"])

    def test_it_stops_and_shows_the_window_when_it_never_appears(self) -> None:
        self.looks = [reading(element(1, "Abrir"), element(2, "Editar"), element(3, "Ver"))]
        result = self.run_steps({"do": "key", "keys": "ctrl+s"}, {"do": "wait_for", "name": "Guardar", "seconds": 5},
                                {"do": "click", "name": "Guardar"})
        self.assertFalse(result["ok"])
        self.assertIn("nothing named 'Guardar'", result["error"])
        self.assertIn("The 1 step(s) before it were done", result["error"])
        self.assertIn("Abrir", result["error"])              # la ventana, leída de nuevo
        self.assertEqual(self.clicks(), [])

    def test_a_disabled_control_is_not_there_yet(self) -> None:
        self.looks = [reading(element(1, "Siguiente", marks="d"))]
        self.assertIn("nothing named 'Siguiente'", self.run_steps(
            {"do": "wait_for", "name": "Siguiente", "seconds": 1})["error"])
        self.assertIn("nothing named 'Siguiente' is in the window now", self.run_steps(
            {"do": "click", "name": "Siguiente"})["error"])
        self.assertEqual(self.clicks(), [])

    def test_it_waits_until_something_is_gone(self) -> None:
        self.desktop.pace = 0.05
        self.looks = [reading(element(1, "Instalando...", "Text")), reading(element(1, "Instalando...", "Text")),
                      reading(element(1, "Finalizar"))]
        result = self.run_steps({"do": "wait_for", "gone": "Instalando...", "seconds": 20})
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["payload"]["checks"], ["gone"])
        self.looks = [reading(element(1, "Instalando...", "Text"))]
        self.desktop.pace = 0
        self.assertIn("is still there after 3 s", self.run_steps({"do": "wait_for", "gone": "Instalando...", "seconds": 3})["error"])

    def test_a_window_that_cannot_be_read_is_not_taken_as_gone(self) -> None:
        def unreadable(window):
            raise screen_text.ReadError("no")
        self.executor._read_window = unreadable
        result = self.run_steps({"do": "wait_for", "gone": "Instalando...", "seconds": 1})
        self.assertFalse(result["ok"])
        self.assertIn("could not be read", result["error"])

    # --- desplazar hasta encontrar un texto

    def wheels(self) -> list:
        return [did for did in self.desktop.did if did[0] == "wheel"]

    def test_it_scrolls_a_list_until_a_text_shows_up(self) -> None:
        chat = element(1, "Mensajes", "List", left=400, top=300)
        self.looks = [reading(chat, element(2, "hoy: nada nuevo", "Text")),      # para dar con la lista
                      reading(chat, element(2, "hoy: nada nuevo", "Text")),
                      reading(chat, element(2, "ayer: hola", "Text")),
                      reading(chat, element(2, "lunes: alguien dijo Zendrhax Link aquí", "Text"))]
        result = self.run_steps({"do": "scroll", "name": "Mensajes", "amount": -5, "until": "zendrhax  link"})
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["payload"]["checks"], ["found"])
        self.assertEqual(self.wheels(), [("wheel", -5), ("wheel", -5)])      # dos veces, y a la tercera lectura ya estaba
        self.assertEqual(self.clicks(), [("move", 440, 315)])               # el ratón, sobre la lista; ningún clic

    def test_it_scrolls_nothing_when_the_text_is_already_there(self) -> None:
        self.looks = [reading(element(1, "Mensajes", "List"), element(2, "Zendrhax Link ya está", "Text"))]
        result = self.run_steps({"do": "scroll", "name": "Mensajes", "amount": 5, "until": "Zendrhax"})
        self.assertTrue(result["ok"], result)
        self.assertEqual(self.wheels(), [])

    def test_it_stops_at_the_end_of_the_list(self) -> None:
        chat = element(1, "Mensajes", "List")
        self.looks = [reading(chat, element(2, "uno", "Text")), reading(chat, element(2, "uno", "Text")),
                      reading(chat, element(2, "dos", "Text")), reading(chat, element(2, "dos", "Text"))]
        result = self.run_steps({"do": "scroll", "name": "Mensajes", "amount": 5, "until": "Zendrhax", "times": 10})
        self.assertFalse(result["ok"])
        self.assertIn("the window stopped changing", result["error"])
        self.assertEqual(len(self.wheels()), 2)                             # no sigue dando vueltas en el final

    def test_it_gives_up_after_the_times_it_was_given(self) -> None:
        chat = element(1, "Mensajes", "List")
        self.looks = [reading(chat)] + [reading(chat, element(2, f"mensaje {n}", "Text")) for n in range(20)]
        result = self.run_steps({"do": "scroll", "name": "Mensajes", "amount": 5, "until": "Zendrhax", "times": 3},
                                {"do": "click", "name": "Mensajes"})
        self.assertFalse(result["ok"])
        self.assertIn("after scrolling 3 time(s)", result["error"])
        self.assertEqual(len(self.wheels()), 3)
        self.assertEqual([did for did in self.desktop.did if did[0] == "left"], [])     # lo de después no se hace

    def test_a_stop_name_that_scrolls_into_view_stops_it(self) -> None:
        chat = element(1, "Mensajes", "List")
        self.looks = [reading(chat), reading(chat), reading(chat, element(2, "Error de conexión", "Text"))]
        result = self.run_steps({"do": "scroll", "name": "Mensajes", "amount": 5, "until": "Zendrhax"},
                                stop_if=["Error de conexión"])
        self.assertFalse(result["ok"])
        self.assertIn("you said to", result["error"])
        self.assertEqual(len(self.wheels()), 1)

    def test_until_needs_a_named_scroll_and_a_sane_count(self) -> None:
        for step, said in (
                ({"do": "click", "name": "Mensajes", "until": "x"}, "go with scroll and `name`"),
                ({"do": "scroll", "name": "Mensajes", "amount": 5, "until": "x", "times": 99}, "1 to 15"),
                ({"do": "scroll", "name": "Mensajes", "amount": 5, "until": "x", "times": True}, "1 to 15"),
                ({"do": "scroll", "name": "Mensajes", "amount": 5, "until": ""}, "name must be"),
                ({"do": "scroll", "name": "Mensajes", "amount": 5, "times": 3}, "go with scroll and `name`")):
            with self.assertRaises(desktop_input.InputError) as caught:
                desktop_input.parse([step])
            self.assertIn(said, str(caught.exception), step)
        parsed = desktop_input.parse([{"do": "scroll", "name": "Mensajes", "amount": -3, "until": " hola   mundo "}])
        self.assertEqual((parsed[0].until, parsed[0].times), ("hola mundo", desktop_input.SEEK_ROUNDS))

    def test_the_owner_taking_the_mouse_stops_the_scrolling(self) -> None:
        chat = element(1, "Mensajes", "List")
        self.looks = [reading(chat)] + [reading(chat, element(2, f"mensaje {n}", "Text")) for n in range(20)]
        wheel = self.desktop.wheel

        def wheel_and_grab(notches):
            wheel(notches)
            if len(self.wheels()) == 2:
                self.desktop.position = (5, 5)       # el dueño coge el ratón
        self.desktop.wheel = wheel_and_grab
        result = self.run_steps({"do": "scroll", "name": "Mensajes", "amount": 5, "until": "Zendrhax", "times": 10})
        self.assertFalse(result["ok"])
        self.assertIn("moved the mouse", result["error"])
        self.assertEqual(len(self.wheels()), 2)

    # --- señalar por el nombre

    def test_two_controls_with_that_name_are_not_guessed(self) -> None:
        self.looks = [reading(element(1, "Eliminar"), element(2, "Eliminar", left=600))]
        result = self.run_steps({"do": "right_click", "name": "Eliminar"})
        self.assertIn("2 controls are named 'Eliminar'", result["error"])
        self.assertEqual(self.clicks(), [])

    def test_a_control_that_takes_a_moment_to_show_up_is_waited_for(self) -> None:
        self.desktop.pace = 0.2             # el menú que abrió el clic anterior aún no está: se mira un momento más
        self.looks = [reading(element(1, "Archivo")), reading(element(1, "Archivo")),
                      reading(element(1, "Archivo"), element(2, "Guardar", "MenuItem", left=500, top=400))]
        result = self.run_steps({"do": "click", "name": "Guardar"})
        self.assertTrue(result["ok"], result)
        self.assertEqual(self.clicks()[0], ("move", 540, 415))

    def test_a_click_followed_by_another_step_that_looks_does_not_wait_blindly(self) -> None:
        self.desktop.pause = 0.2
        self.looks = [reading(element(1, "Uno"), element(2, "Dos", left=600))]
        slept: list[float] = []
        with mock.patch.object(desktop_input.time, "sleep", slept.append):
            result = self.run_steps({"do": "click", "name": "Uno"}, {"do": "click", "name": "Dos"})
        self.assertTrue(result["ok"], result)
        # El primer clic, seguido de otro por nombre: posarse, pulsar y soltar, sin la pausa para que el programa reaccione.
        self.assertEqual([round(pause, 3) for pause in slept[:3]], [0.02, 0.04, 0.02])
        self.assertIn(0.2, slept[3:])                       # el último sí deja reaccionar al programa

    def test_kind_tells_two_controls_with_the_same_name_apart(self) -> None:
        self.looks = [reading(element(1, "Buscar", "Edit"), element(2, "Buscar", "Button", left=600))]
        result = self.run_steps({"do": "click", "name": "Buscar", "kind": "button"})
        self.assertTrue(result["ok"], result)
        self.assertEqual(self.clicks()[0], ("move", 640, 315))

    def test_the_dialog_in_front_is_the_one_that_is_read(self) -> None:
        self.desktop.owners[9] = 7              # un «Guardar como…» de la misma ventana
        self.desktop.front = self.desktop.under = dataclasses.replace(FakeDesktop.NOTEPAD, handle=9)
        self.desktop.exists = lambda handle: handle in (7, 9)
        self.looks = [reading(element(1, "Guardar"), handle=9)]
        result = self.run_steps({"do": "click", "name": "Guardar"})
        self.assertTrue(result["ok"], result)
        self.assertEqual(self.asked[0], 9)

    def test_a_click_by_name_never_lands_on_another_program(self) -> None:
        self.looks = [reading(element(1, "Guardar"))]
        self.desktop.under = dataclasses.replace(FakeDesktop.NOTEPAD, handle=30, pid=99, title="Otra cosa")
        result = self.run_steps({"do": "click", "name": "Guardar"})
        self.assertIn("covers that spot", result["error"])
        self.assertEqual([did for did in self.desktop.did if did[0] == "left"], [])

    def test_numbers_and_pixels_are_refused_after_the_window_is_looked_at_again(self) -> None:
        for later in ({"do": "click", "element": 1}, {"do": "click", "x": 5, "y": 5}):
            result = self.run_steps({"do": "wait_for", "name": "Abrir", "seconds": 1}, later)
            self.assertIn("point with `name` from there on", result["error"])
        self.assertEqual(self.desktop.did, [])

    def test_typing_and_keys_go_on_after_waiting(self) -> None:
        result = self.run_steps({"do": "wait_for", "name": "Abrir", "seconds": 1}, {"do": "type", "text": "a"},
                                {"do": "key", "keys": "enter"})
        self.assertTrue(result["ok"], result)
        self.assertIn(("char", "a"), self.desktop.did)

    # --- parar

    def test_stop_if_stops_before_touching_anything(self) -> None:
        self.looks = [reading(element(1, "Guardar"), element(2, "Error al guardar", "Text"))]
        result = self.run_steps({"do": "click", "name": "Guardar"}, stop_if=["Error al guardar"])
        self.assertFalse(result["ok"])
        self.assertIn("you said to stop", result["error"])
        self.assertEqual(self.clicks(), [])

    def test_stop_if_also_ends_a_wait(self) -> None:
        self.desktop.pace = 0.05
        self.looks = [reading(element(1, "Abrir")), reading(element(1, "Reintentar"))]
        result = self.run_steps({"do": "wait_for", "name": "Finalizar", "seconds": 20}, stop_if="Reintentar")
        self.assertIn("'Reintentar' is in the window", result["error"])

    def test_stop_if_needs_steps_that_look(self) -> None:
        result = self.run_steps({"do": "key", "keys": "enter"}, stop_if=["Error"])
        self.assertIn("stop_if only applies", result["error"])
        self.assertIn("up to 5", self.run_steps({"do": "wait_for", "name": "a", "seconds": 1}, stop_if=list("abcdef"))["error"])

    def test_the_owner_moving_the_mouse_ends_a_wait(self) -> None:
        self.desktop.pace = 0.05
        def moved(window):
            self.desktop.position = (900, 900)
            return reading(element(1, "Abrir"))
        self.executor._read_window = moved
        result = self.run_steps({"do": "wait_for", "name": "Finalizar", "seconds": 20})
        self.assertIn("moved the mouse", result["error"])

    def test_without_permission_to_see_the_screen_nothing_is_looked_at(self) -> None:
        self.allowed[0] = False
        result = self.run_steps({"do": "wait_for", "name": "Abrir", "seconds": 1})
        self.assertFalse(result["ok"])
        self.assertIn("does not let you see the screen", result["error"])
        self.assertEqual(self.asked, [])

    def test_permission_withdrawn_while_waiting_stops_and_returns_nothing_read(self) -> None:
        self.desktop.pace = 0.05
        def withdrawn(window):
            self.allowed[0] = False
            return reading(element(1, "Secreto"))
        self.executor._read_window = withdrawn
        result = self.run_steps({"do": "wait_for", "name": "Finalizar", "seconds": 20})
        self.assertFalse(result["ok"])
        self.assertIn("no longer lets you see the screen", result["error"])
        self.assertNotIn("Secreto", result["error"])

    def test_a_blocked_app_in_front_ends_it(self) -> None:
        with mock.patch.object(desktop_input, "blocked_apps", return_value={"notepad.exe"}):
            result = self.run_steps({"do": "wait_for", "name": "Abrir", "seconds": 1})
        self.assertFalse(result["ok"])
        self.assertIn("blocked", result["error"])
        self.assertEqual(self.desktop.did, [])
        self.assertEqual(self.asked, [])

    # --- lo que ve el dueño y el freno

    def test_the_owner_reads_what_will_be_waited_for_and_pressed(self) -> None:
        plan = desktop_input.plan({"window": "notas", "stop_if": ["Error"], "steps": [
            {"do": "wait_for", "name": "Guardar", "seconds": 10}, {"do": "click", "name": "Guardar"},
            {"do": "wait_for", "gone": "Guardando", "seconds": 5}]}, self.desktop)
        self.assertEqual([(line["do"], line.get("where")) for line in plan], [
            ("focus", "notas"), ("stop_if", "Error"), ("wait_for", "Guardar"), ("click", "Guardar"),
            ("wait_gone", "Guardando")])

    def test_a_name_that_deletes_is_asked_about_before_permission(self) -> None:
        steps = desktop_input.parse([{"do": "wait_for", "name": "Eliminar todo", "seconds": 5},
                                     {"do": "click", "name": "Eliminar todo"}])
        found = press_brake.of_steps(steps, None)
        self.assertIsNone(found[0])
        self.assertEqual(found[1][1], "Eliminar todo")
        self.assertIsNone(press_brake.of_steps(desktop_input.parse([{"do": "click", "name": "Abrir"}]), None)[0])

    def test_an_ok_next_to_a_warning_is_held_when_it_is_found(self) -> None:
        self.executor.may_hold = lambda: True
        self.executor._texts_at = lambda point, whole=True: []
        ok_button = element(1, "Aceptar")
        self.looks = [reading(ok_button, element(2, "Se eliminarán todos los archivos de forma permanente", "Text", top=250))]
        self.desktop.seen = [ok_button]
        with mock.patch.object(desktop_input, "_still_there", self.still_there):
            result = self.executor.run("screen.input", {"steps": [{"do": "click", "name": "Aceptar"}]})
        self.assertFalse(result["ok"], result)
        self.assertIn("the owner of this PC is asked before that", result["error"])
        self.assertEqual([did for did in self.desktop.did if did[0] == "left"], [])

    def test_muse_is_told_how_to_use_it(self) -> None:
        spec = self.executor.specs(node_id="n", display_name="PC")["screen.input"]
        self.assertIn("wait_for", spec["required"]["steps"]["description"])
        self.assertIn("stop_if", spec["optional"])
        self.assertGreaterEqual(spec["timeout_ms"], 60000)


if __name__ == "__main__":
    unittest.main()
