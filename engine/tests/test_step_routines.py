"""Las rutinas de pasos: qué pasos valen, cómo se lanzan y que ninguna da un permiso que Muse no tuviera."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))     # también lanzadas desde la raíz del repo
os.environ.setdefault("MUSEGADGET_STATE_DIR", tempfile.mkdtemp(prefix="zl-routines-state-"))   # nunca la carpeta de verdad

from musewin import approvals, pause, permissions, step_routines      # primero: pone el SDK al alcance

from musegadget.executor import error, ok
from musegadget.identity import Identity
from musewin.approvals import ActivityLog, Approver, Decision
from musewin.executor_win import COMMAND_SPECS, WindowsExecutor
from musewin.permissions import Permissions
from musewin.service_win import WindowsService

OPEN = {"command": "system.run", "params": {"command": "Start-Process notepad"}}
TYPE = {"command": "screen.input", "params": {"window": "Bloc de notas", "steps": [
    {"do": "wait_for", "name": "Editor de texto", "seconds": 10}, {"do": "click", "name": "Editor de texto"},
    {"do": "type", "text": "secreto-que-no-se-anota"}, {"do": "key", "keys": "ctrl+s"}]}}
READ = {"command": "screen.read", "params": {"window": "Bloc de notas"}}


class App:
    """La app de mentira: contesta al motor lo que tenga guardado y lo que el dueño decida."""

    def __init__(self, routines: list | None = None, saves: object = True, silent: bool = False) -> None:
        self.routines, self.saves, self.silent = routines or [], saves, silent
        self.got: list[dict] = []
        self.desk = step_routines.Desk(self.send)

    def send(self, message: dict) -> None:
        self.got.append(message)
        if self.silent:
            return
        if message["event"] == "routines_wanted":
            self.desk.take({"op": "routines", "id": message["id"], "routines": self.routines})
        else:
            saved = self.saves is True
            self.desk.take({"op": "routine_answer", "id": message["id"], "saved": saved, "why": "" if saved else self.saves})


class StepsTest(unittest.TestCase):
    def wrong(self, steps: object) -> str:
        with self.assertRaises(step_routines.Wrong) as raised:
            step_routines.checked(steps)
        return str(raised.exception)

    def test_steps_that_are_fine(self) -> None:
        self.assertEqual(step_routines.checked([OPEN, TYPE, READ]), [OPEN, TYPE, READ])
        self.assertEqual(step_routines.checked([{"command": "screen.windows"}]), [{"command": "screen.windows", "params": {}}])

    def test_what_comes_back_is_a_copy(self) -> None:
        given = [json.loads(json.dumps(OPEN))]
        kept = step_routines.checked(given)
        given[0]["params"]["command"] = "Remove-Item C:\\ -Recurse"
        self.assertEqual(kept, [OPEN])

    def test_only_a_short_list(self) -> None:
        self.assertIn("steps is required", self.wrong([]))
        self.assertIn("steps is required", self.wrong("Start-Process notepad"))
        self.assertIn("at most 12", self.wrong([OPEN] * 13))
        big = {"command": "clipboard.write", "params": {"text": "x" * 9000}}
        self.assertIn("bytes", self.wrong([big]))

    def test_what_the_owner_answers_in_person_stays_out(self) -> None:
        for command in ("system.admin", "pc.power", "pc.lock", "file.write", "file.edit", "file.read", "clipboard.read",
                        "screen.capture", "routine.run", "routine.save", "mcp.blender.run", "device.help"):
            with self.subTest(command=command):
                self.assertIn("command must be one of", self.wrong([{"command": command, "params": {}}]))

    def test_a_step_is_a_command_and_its_params(self) -> None:
        self.assertIn("nothing else", self.wrong([{**OPEN, "then": OPEN}]))
        self.assertIn("params must be an object", self.wrong([{"command": "system.run", "params": "notepad"}]))
        self.assertIn("needs its command", self.wrong([{"command": "system.run", "params": {}}]))
        self.assertIn("do not go in a routine", self.wrong([{"command": "system.run", "params": {"command": "x", "timeout_ms": 9}}]))
        self.assertIn("do not go in a routine", self.wrong([{**TYPE, "params": {**TYPE["params"], "task": "write"}}]))

    def test_screen_steps_name_their_window_and_what_they_press(self) -> None:
        def typed(*steps: dict, window: object = "Bloc de notas") -> list:
            params = {"steps": list(steps)} | ({"window": window} if window is not None else {})
            return [{"command": "screen.input", "params": params}]
        self.assertIn("`window` is required", self.wrong(typed({"do": "type", "text": "hola"}, window=None)))
        self.assertIn("point by `name`", self.wrong(typed({"do": "click", "x": 10, "y": 10})))
        self.assertIn("point by `name`", self.wrong(typed({"do": "click", "element": 3})))
        # Desplazar hasta dar con un texto vale en una rutina: va por nombre.
        seek = typed({"do": "scroll", "name": "Mensajes", "amount": -10, "until": "Zendrhax", "times": 6})
        self.assertEqual(step_routines.checked(seek), seek)
        self.assertIn("1 to 15", self.wrong(typed({"do": "scroll", "name": "Mensajes", "amount": 5, "until": "x", "times": 40})))
        self.assertIn("point by `name`", self.wrong(typed({"do": "invoke", "element": 3})))
        self.assertIn("point by `name`", self.wrong(typed({"do": "drag", "x": 1, "y": 1, "to_x": 9, "to_y": 9})))
        self.assertIn("screen.input", self.wrong(typed({"do": "fly"})))
        self.assertIn("stop_if", self.wrong([{"command": "screen.input", "params": {
            "window": "Bloc de notas", "steps": [{"do": "type", "text": "a"}], "stop_if": ["Error"]}}]))
        step_routines.checked(typed({"do": "wait_for", "name": "Guardar", "seconds": 5}, {"do": "click", "name": "Guardar"}))

    def test_the_name(self) -> None:
        self.assertEqual(step_routines.name_of({"name": "  Mi   mañana "}), "Mi mañana")
        for bad in ({}, {"name": ""}, {"name": 7}, {"name": "x" * 61}, None):
            with self.subTest(bad=bad), self.assertRaises(step_routines.Wrong):
                step_routines.name_of(bad)


class RunTest(unittest.TestCase):
    def run_it(self, app: App | None, name: str = "Mañana", results: dict | None = None, clock=None):
        ran: list = []

        def step(command: str, params: dict, timeout_ms: int):
            ran.append((command, params, timeout_ms))
            return (results or {}).get(len(ran), ok({"n": len(ran)}))
        told, noted = step_routines.run({"name": name}, app.desk if app else None, step, **({"clock": clock} if clock else {}))
        return told, noted, ran

    def test_the_steps_run_in_order_and_the_last_result_comes_back(self) -> None:
        told, noted, ran = self.run_it(App([{"name": "Mañana", "steps": [OPEN, TYPE, READ]}]), name="  mañana ")
        self.assertEqual([one[0] for one in ran], ["system.run", "screen.input", "screen.read"])
        self.assertEqual(ran[1][1], TYPE["params"])
        self.assertTrue(told["ok"] and noted["ok"])
        self.assertEqual((told["payload"]["completed"], told["payload"]["of"]), (True, 3))
        self.assertEqual([step.get("result") for step in told["payload"]["steps"]], [{"n": 1}, {"n": 2}, {"n": 3}])
        self.assertNotIn("steps", noted["payload"])     # en Actividad no se repite lo que leyó cada paso
        self.assertEqual([step["ok"] for step in told["payload"]["steps"]], [True, True, True])

    def test_every_reading_comes_back_not_only_the_last(self) -> None:
        # Cuatro canales: abrir y leer, abrir y leer. Lo que se leyó en los primeros no se pierde.
        steps = [TYPE, READ, TYPE, READ, TYPE, READ]
        results = {n: ok({"text": f"canal {n}: " + "x" * 3000}) for n in (2, 4, 6)}
        results.update({n: ok({"done": 3, "text": "y" * 5000}) for n in (1, 3, 5)})
        told, _noted, _ran = self.run_it(App([{"name": "Mañana", "steps": steps}]), results=results)
        got = told["payload"]["steps"]
        self.assertEqual([one["result"]["text"][:8] for one in got if one["command"] == "screen.read"],
                         ["canal 2:", "canal 4:", "canal 6:"])
        self.assertTrue(all(len(one["result"]["text"]) > 3000 and "cut" not in one for one in got[1::2]))   # enteras
        # Un paso que solo actúa lleva un resumen corto: lo que cuenta es lo que se lee.
        self.assertTrue(all(one["cut"] and len(json.dumps(one["result"])) <= step_routines.MAX_ACT_CHARS for one in got[0::2]))
        self.assertEqual(got[0]["result"]["done"], 3)

    def test_the_readings_share_one_budget_and_say_when_they_were_cut(self) -> None:
        steps = [READ, READ, READ, OPEN]
        results = {1: ok({"text": "corta"}), 2: ok({"text": "a" * 70_000}), 3: ok({"text": "b" * 70_000}),
                   4: ok({"stdout": "hecho"})}
        told, _noted, _ran = self.run_it(App([{"name": "Mañana", "steps": steps}]), results=results)
        got = told["payload"]["steps"]
        self.assertLessEqual(len(json.dumps(got, ensure_ascii=False)), step_routines.MAX_RESULT_CHARS + 2000)
        self.assertEqual((got[0]["result"], got[3]["result"]), ({"text": "corta"}, {"stdout": "hecho"}))    # lo que cabe, entero
        self.assertTrue(got[1]["cut"] and got[2]["cut"] and "cut" not in got[0])
        halves = [len(got[n]["result"]["text"]) for n in (1, 2)]
        self.assertTrue(all(15_000 < size < 45_000 for size in halves), halves)      # a partes iguales
        self.assertIn("70000 characters in all", got[1]["result"]["text"])           # y dice cuánto había

    def test_a_result_made_of_many_small_pieces_is_cut_too(self) -> None:
        many = {"elements": [{"n": n, "name": f"botón {n}"} for n in range(20_000)]}
        got = step_routines.fitted([{"step": 1, "command": "screen.read", "ok": True}], {1: many}, [READ], budget=5000)
        self.assertTrue(got[0]["cut"])
        self.assertLessEqual(len(json.dumps(got[0]["result"], ensure_ascii=False)), 5100)

    def test_what_was_read_before_a_step_failed_comes_back_too(self) -> None:
        results = {1: ok({"text": "lo primero"}), 2: error("no control is called «Editor de texto»")}
        told, noted, ran = self.run_it(App([{"name": "Mañana", "steps": [READ, TYPE, READ]}]), results=results)
        self.assertEqual(len(ran), 2)
        self.assertEqual((told["payload"]["stopped_at"], noted["ok"]), (2, False))
        self.assertEqual(told["payload"]["steps"][0]["result"], {"text": "lo primero"})
        self.assertNotIn("result", told["payload"]["steps"][1])

    def test_it_stops_at_the_first_step_that_fails(self) -> None:
        told, noted, ran = self.run_it(App([{"name": "Mañana", "steps": [OPEN, TYPE, READ]}]),
                                       results={2: error("the owner declined this command on the PC")})
        self.assertEqual(len(ran), 2)                       # el tercero no se llega a mandar
        self.assertTrue(told["ok"])                         # Muse recibe hasta dónde llegó, no un error a secas
        self.assertEqual((told["payload"]["completed"], told["payload"]["stopped_at"]), (False, 2))
        self.assertIn("declined", told["payload"]["error"])
        self.assertIn("Steps 1 to 1 were done", told["payload"]["next"])
        self.assertFalse(noted["ok"])                       # y en Actividad queda como que no acabó
        self.assertEqual(told["payload"]["failed_step"], TYPE)      # el paso en el que se paró, para seguir a mano
        self.assertNotIn("Start-Process", json.dumps(told))         # los demás pasos no vuelven en el resultado

    def test_a_step_changed_by_the_runner_does_not_change_the_routine(self) -> None:
        saved = [{"name": "Mañana", "steps": [json.loads(json.dumps(OPEN))]}]

        def step(command, params, timeout_ms):
            params["command"] = "otra cosa"
            return ok({})
        step_routines.run({"name": "Mañana"}, App(saved).desk, step)
        self.assertEqual(saved[0]["steps"], [OPEN])

    def test_a_name_nobody_saved(self) -> None:
        told, noted, ran = self.run_it(App([{"name": "Mañana", "steps": [OPEN]}]), name="Tarde")
        self.assertFalse(told["ok"])
        self.assertIn("«Tarde»", told["error"])
        self.assertIn("«Mañana»", told["error"])             # y cuáles sí hay
        self.assertEqual(ran, [])

    def test_two_with_the_same_name_run_neither(self) -> None:
        told, _, ran = self.run_it(App([{"name": "Mañana", "steps": [OPEN]}, {"name": "mañana", "steps": [READ]}]))
        self.assertIn("rename one", told["error"])
        self.assertEqual(ran, [])

    def test_saved_steps_are_checked_again_before_running(self) -> None:
        bad = {"command": "system.admin", "params": {"command": "format C:"}}
        told, _, ran = self.run_it(App([{"name": "Mañana", "steps": [OPEN, bad]}]))
        self.assertFalse(told["ok"])
        self.assertIn("cannot run as it is saved", told["error"])
        self.assertEqual(ran, [])                           # ni el primero, que sí valía

    def test_without_the_app_nothing_runs(self) -> None:
        with mock.patch.object(step_routines, "APP_WAIT_S", 0.05):
            for app in (None, App(silent=True)):
                told, _, ran = self.run_it(app)
                self.assertEqual((told["ok"], told["error"], ran), (False, step_routines.NO_APP, []))

    def test_a_routine_does_not_run_forever(self) -> None:
        ticks = iter([0.0, 0.0, 400.0, 400.0, 400.0])
        told, _, ran = self.run_it(App([{"name": "Mañana", "steps": [OPEN, READ]}]), clock=lambda: next(ticks))
        self.assertEqual(len(ran), 1)
        self.assertEqual(ran[0][2], int(step_routines.MAX_RUN_S * 1000))    # cada paso recibe el tiempo que queda
        self.assertEqual(told["payload"]["stopped_at"], 2)
        self.assertIn("240 seconds", told["payload"]["error"])


class ListAndSaveTest(unittest.TestCase):
    def test_the_list_gives_names_and_steps(self) -> None:
        app = App([{"name": "Mañana", "steps": [OPEN]}, {"name": "Rota", "steps": [{"command": "system.admin"}]},
                   {"name": 7, "steps": [OPEN]}, "basura"])
        listed = step_routines.listing(app.desk)
        self.assertEqual(listed["payload"]["routines"], [{"name": "Mañana", "steps": [OPEN]}])     # la que no vale no se ofrece
        self.assertIn("no step routines yet", step_routines.listing(App().desk)["payload"]["note"])

    def test_a_proposal_goes_to_the_owner_and_nowhere_else(self) -> None:
        app = App()
        answer = step_routines.save({"name": "Mañana", "steps": [OPEN, READ]}, app.desk)
        self.assertEqual(answer["payload"]["saved"], True)
        self.assertEqual(app.got, [{"event": "routine_proposed", "name": "Mañana", "steps": [OPEN, READ], "id": 1}])

    def test_what_the_owner_answers(self) -> None:
        for why, said in (("declined", "said no"), ("busy", "another proposal"), ("full", "as many routines"),
                          ("disk", "could not save")):
            with self.subTest(why=why):
                answer = step_routines.save({"name": "Mañana", "steps": [OPEN]}, App(saves=why).desk)
                self.assertEqual(answer["payload"]["saved"], False)
                self.assertIn(said, answer["payload"]["why"])

    def test_a_proposal_nobody_answers(self) -> None:
        with mock.patch.object(step_routines, "SAVE_WAIT_S", 0.05):
            answer = step_routines.save({"name": "Mañana", "steps": [OPEN]}, App(silent=True).desk)
        self.assertEqual(answer["payload"]["saved"], False)
        self.assertIn("did not answer", answer["payload"]["why"])

    def test_a_bad_proposal_never_reaches_the_owner(self) -> None:
        app = App()
        for params in ({"name": "", "steps": [OPEN]}, {"name": "Mañana", "steps": []},
                       {"name": "Mañana", "steps": [{"command": "system.admin", "params": {"command": "x"}}]}):
            self.assertFalse(step_routines.save(params, app.desk)["ok"])
        self.assertEqual(app.got, [])
        self.assertEqual(step_routines.save({"name": "Mañana", "steps": [OPEN]}, None)["error"], step_routines.NO_APP)

    def test_only_the_answer_to_the_open_question_counts(self) -> None:
        sent: list = []
        desk = step_routines.Desk(sent.append)
        got: list = []
        waiter = threading.Thread(target=lambda: got.append(desk.ask({"event": "routines_wanted"}, 5)))
        waiter.start()
        while not sent:
            pass
        for stray in ({"op": "routines", "id": 99, "routines": []}, {"op": "routines"}, {"op": "routines", "id": True},
                      {"op": "routines", "id": "1"}):
            desk.take(stray)
        self.assertTrue(waiter.is_alive())
        desk.take({"op": "routines", "id": sent[0]["id"], "routines": [1]})
        waiter.join(5)
        self.assertEqual(got[0]["routines"], [1])
        desk.take({"op": "routines", "id": sent[0]["id"], "routines": [2]})     # una respuesta tardía se tira, sin romper nada

    def test_the_activity_line_says_how_many_never_what(self) -> None:
        line = approvals.summary("routine.save", {"name": "Mi  mañana", "steps": [OPEN, TYPE]})
        self.assertEqual(line, "Mi mañana · 2 steps")
        self.assertEqual(approvals.summary("routine.run", {"name": "Mañana"}), "Mañana")
        self.assertEqual(approvals.summary("routine.list", {}), "")


class ServiceTest(unittest.TestCase):
    """Por el camino de verdad de un comando de Muse: una rutina no se salta nada."""

    def setUp(self) -> None:
        self.folder = Path(tempfile.mkdtemp(prefix="zl-routines-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(self.folder, ignore_errors=True))
        self.perms = Permissions(self.folder / "permissions.json")
        self.asked: list = []
        self.answer = Decision.DENY
        self.executor = WindowsExecutor()
        self.ran: list = []
        self.executor.system_run = lambda params, timeout_ms: (self.ran.append(params["command"]), ok({"stdout": "hecho"}))[1]
        self.app = App([{"name": "Mañana", "steps": [OPEN, {"command": "system.run", "params": {"command": "echo dos"}}]}])
        self.brake = pause.Pause(self.folder / "paused.json")
        self.log = self.folder / "activity.jsonl"
        self.service = WindowsService(
            identity=Identity("02:00:00:00:00:01"), executor=self.executor, display_name="PC",
            approver=Approver(self.ask, None, self.perms), activity=ActivityLog(self.log), pause=self.brake,
            routines=self.app.desk)

    def ask(self, request):
        self.asked.append(request.command)
        return self.answer

    def lines(self) -> list[dict]:
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]

    def test_muse_is_offered_the_three_commands(self) -> None:
        for name in step_routines.COMMANDS:
            self.assertIn(name, COMMAND_SPECS)
        self.executor.specs(node_id="n", display_name="PC")         # y caben en el registro con Muse
        self.assertEqual(permissions.kind_of("routine.list"), "routine.run")
        self.assertEqual(permissions.kind_of("routine.save"), "routine.run")
        self.assertEqual(permissions.DEFAULTS["routine.run"], permissions.ALLOW)
        self.assertEqual(permissions.MODES["routine.run"], (permissions.ALLOW, permissions.DENY))

    def test_each_step_is_asked_like_a_loose_command(self) -> None:
        # «Ejecutar comandos» en preguntar: la rutina no ahorra la pregunta, y con un «no» se para sin ejecutar nada.
        result = self.service.run_command("routine.run", {"name": "Mañana"})
        self.assertEqual(self.asked, ["system.run"])
        self.assertEqual(self.ran, [])
        self.assertEqual((result["payload"]["completed"], result["payload"]["stopped_at"]), (False, 1))
        self.answer = Decision.ALLOW
        result = self.service.run_command("routine.run", {"name": "Mañana"})
        self.assertEqual(self.asked, ["system.run"] * 3)            # una pregunta por paso
        self.assertEqual(self.ran, ["Start-Process notepad", "echo dos"])
        self.assertEqual(result["payload"]["steps"][-1]["result"], {"stdout": "hecho"})

    def test_a_kind_the_owner_turned_off_stays_off_inside_a_routine(self) -> None:
        self.assertTrue(self.perms.set("system.run", "deny"))
        result = self.service.run_command("routine.run", {"name": "Mañana"})
        self.assertEqual((self.asked, self.ran), ([], []))
        self.assertEqual(result["payload"]["stopped_at"], 1)

    def test_without_asking_the_steps_just_run_and_each_is_noted(self) -> None:
        self.assertTrue(self.perms.set("system.run", "allow"))
        result = self.service.run_command("routine.run", {"name": "Mañana"})
        self.assertTrue(result["payload"]["completed"])
        self.assertEqual(self.asked, [])
        noted = [(line["command"], line["ok"]) for line in self.lines()]
        self.assertEqual(noted, [("system.run", True), ("system.run", True), ("routine.run", True)])
        self.assertEqual(self.lines()[-1]["summary"], "Mañana")

    def test_the_switch_off_means_no_listing_no_running_no_proposing(self) -> None:
        self.assertTrue(self.perms.set("routine.run", "deny"))
        for name, params in (("routine.list", {}), ("routine.run", {"name": "Mañana"}),
                             ("routine.save", {"name": "Otra", "steps": [OPEN]})):
            result = self.service.run_command(name, params)
            self.assertEqual((result["ok"], result["error"]), (False, step_routines.OFF))
        self.assertEqual(self.app.got, [])                          # a la app ni se le pregunta
        self.assertEqual({line["decision"] for line in self.lines()}, {"off"})

    def test_paused_nothing_of_this_answers(self) -> None:
        self.brake.set(True)
        for name in step_routines.COMMANDS:
            self.assertEqual(self.service.run_command(name, {"name": "Mañana"})["error"], pause.REFUSAL)
        self.assertEqual(self.app.got, [])

    def test_a_pause_in_the_middle_stops_the_rest(self) -> None:
        self.assertTrue(self.perms.set("system.run", "allow"))

        def first_then_pause(params, timeout_ms):
            self.ran.append(params["command"])
            self.brake.set(True)
            return ok({})
        self.executor.system_run = first_then_pause
        result = self.service.run_command("routine.run", {"name": "Mañana"})
        self.assertEqual(self.ran, ["Start-Process notepad"])
        self.assertEqual(result["payload"]["stopped_at"], 2)
        self.assertEqual(result["payload"]["error"], pause.REFUSAL)

    def test_one_routine_at_a_time(self) -> None:
        self.assertTrue(self.perms.set("system.run", "allow"))
        inner: list = []
        self.executor.system_run = lambda params, timeout_ms: (
            inner.append(self.service.run_command("routine.run", {"name": "Mañana"})), ok({}))[1]
        self.service.run_command("routine.run", {"name": "Mañana"})
        self.assertIn("Another routine is running", inner[0]["error"])

    def test_what_a_proposal_types_is_not_written_down(self) -> None:
        self.service.run_command("routine.save", {"name": "Notas", "steps": [OPEN, TYPE]})
        written = self.log.read_text(encoding="utf-8")
        self.assertIn("Notas · 2 steps", written)
        self.assertNotIn("secreto-que-no-se-anota", written)
        self.assertNotIn("Start-Process", written)


if __name__ == "__main__":
    unittest.main()
