"""Las rutinas de pasos: qué pasos valen, cómo se lanzan y que ninguna da un permiso que Muse no tuviera."""

from __future__ import annotations

import asyncio
import io
import json
import os
import sys
import tempfile
import threading
import time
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
from musewin import notices, service_win, watches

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
        self.assertEqual(listed["payload"]["routines"], [{"name": "Mañana", "alone": False, "steps": [OPEN]}])     # la que no vale no se ofrece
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

    def launched(self) -> tuple[dict, dict]:
        """La lanza Muse y la lanza el PC solo: hasta dónde llegó cada vez, y lo que ``self.ran`` acumula."""
        result = self.service.run_command("routine.run", {"name": "Mañana"})
        self.app.routines[0]["alone"] = True
        self.assertTrue(self.perms.set("routine.run", "allow"))
        return result, self.service.run_alone("Mañana")

    def test_turning_routines_off_stops_the_one_that_is_running(self) -> None:
        for back_on in (False, True):               # volver a encenderlas no resucita la que ya se cortó
            with self.subTest(back_on=back_on):
                self.setUp()
                self.assertTrue(self.perms.set("system.run", "allow"))

                def first_then_off(params, timeout_ms):
                    self.ran.append(params["command"])
                    self.perms.set("routine.run", "deny")
                    if back_on:
                        self.perms.set("routine.run", "allow")
                    return ok({})
                self.executor.system_run = first_then_off
                result, how = self.launched()
                self.assertEqual(self.ran, ["Start-Process notepad"] * 2)       # solo el primer paso, las dos veces
                payload = result["payload"]
                self.assertEqual((payload["completed"], payload["stopped_at"], payload["steps_done"], payload["of"]),
                                 (False, 2, 1, 2))
                self.assertEqual(payload["error"], step_routines.WITHDRAWN)
                self.assertIn("do not do the remaining steps by hand", payload["next"])
                self.assertEqual((how["completed"], how["at"], how["error"]), (False, 2, step_routines.WITHDRAWN))
                noted = [line for line in self.lines() if line["command"] == "routine.run"]
                self.assertEqual([line["ok"] for line in noted], [False, False])
                self.assertTrue(all("(1 done)" in line["error"] for line in noted), noted)

    def test_a_step_allowed_after_routines_were_turned_off_does_not_run(self) -> None:
        def ask(request):
            self.perms.set("routine.run", "deny")       # las apaga con la pregunta del paso en pantalla
            return Decision.ALLOW
        self.service.approver = Approver(ask, None, self.perms)
        result, how = self.launched()
        self.assertEqual(self.ran, [])
        self.assertEqual((result["payload"]["stopped_at"], result["payload"]["steps_done"]), (1, 0))
        self.assertEqual((result["payload"]["error"], how["error"]), (step_routines.WITHDRAWN,) * 2)
        self.assertIn("do not do the remaining steps by hand", result["payload"]["next"])

    def test_turning_routines_off_after_the_last_step_changes_nothing(self) -> None:
        self.assertTrue(self.perms.set("system.run", "allow"))

        def last_then_off(params, timeout_ms):
            self.ran.append(params["command"])
            if len(self.ran) == 2:
                self.perms.set("routine.run", "deny")
            return ok({})
        self.executor.system_run = last_then_off
        self.assertTrue(self.service.run_command("routine.run", {"name": "Mañana"})["payload"]["completed"])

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


class AloneTest(ServiceTest):
    """Una rutina que el PC lanza solo, por un aviso de muse-watch: solo las que el dueño marcó, y sin saltarse nada."""

    def mark(self, alone: bool = True) -> None:
        self.app.routines[0]["alone"] = alone

    def test_one_the_owner_did_not_mark_never_runs_by_itself(self) -> None:
        self.assertTrue(self.perms.set("system.run", "allow"))
        for flag in (None, False, "yes", 1):            # solo un true de verdad vale
            if flag is not None:
                self.app.routines[0]["alone"] = flag
            how = self.service.run_alone("Mañana")
            self.assertEqual((how["ran"], how["why"]), (False, "not_allowed"), flag)
        self.assertEqual(self.ran, [])
        self.assertIn("has not marked", how["error"])
        self.assertEqual({(line["command"], line["ok"]) for line in self.lines()}, {("routine.run", False)})
        # Y Muse la sigue pudiendo lanzar él, como siempre.
        self.assertTrue(self.service.run_command("routine.run", {"name": "Mañana"})["payload"]["completed"])

    def test_a_marked_one_runs_and_what_it_returned_is_kept_for_muse(self) -> None:
        self.assertTrue(self.perms.set("system.run", "allow"))
        self.mark()
        how = self.service.run_alone("  mañana ")
        self.assertEqual(how, {"ran": True, "completed": True, "of": 2})
        self.assertEqual(self.ran, ["Start-Process notepad", "echo dos"])
        noted = [line for line in self.lines() if line["command"] == "routine.run"]
        self.assertEqual((noted[0]["summary"], noted[0]["ok"]), ("mañana · alone", True))      # como la pidió el encargo
        # Muse pide lo que devolvió, sin que corra otra vez.
        kept = self.service.run_command("routine.run", {"name": "Mañana", "last": True})
        self.assertEqual(kept["payload"]["steps"][-1]["result"], {"stdout": "hecho"})
        self.assertEqual(len(self.ran), 2)
        self.assertFalse(self.service.run_command("routine.run", {"name": "Otra", "last": True})["ok"])
        with mock.patch.object(step_routines, "KEEP_ALONE_S", 0.0):
            self.assertIn("has not run that routine by itself", self.service.run_command(
                "routine.run", {"name": "Mañana", "last": True})["error"])
        self.assertEqual(len(self.ran), 2)

    def test_alone_gives_no_permission_either(self) -> None:
        self.mark()
        how = self.service.run_alone("Mañana")          # «Ejecutar comandos» en preguntar, y nadie dice que sí
        self.assertEqual((how["ran"], how["completed"], how["at"]), (True, False, 1))
        self.assertEqual((self.asked, self.ran), (["system.run"], []))
        self.assertTrue(self.perms.set("system.run", "deny"))
        self.assertEqual(self.service.run_alone("Mañana")["at"], 1)
        self.assertEqual(self.ran, [])

    def test_the_switch_the_pause_and_the_hourly_cap_hold(self) -> None:
        self.assertTrue(self.perms.set("system.run", "allow"))
        self.mark()
        self.assertTrue(self.perms.set("routine.run", "deny"))
        self.assertEqual(self.service.run_alone("Mañana")["why"], "off")
        self.assertTrue(self.perms.set("routine.run", "allow"))
        self.brake.set(True)
        self.assertEqual(self.service.run_alone("Mañana")["ran"], False)
        self.brake.set(False)
        self.assertEqual((self.ran, self.app.got), ([], []))        # a la app ni se le preguntó
        for _ in range(step_routines.MAX_ALONE_PER_HOUR):
            self.assertTrue(self.service.run_alone("Mañana")["completed"])
        self.assertEqual(self.service.run_alone("Mañana")["why"], "limit")
        self.assertEqual(len(self.ran), 2 * step_routines.MAX_ALONE_PER_HOUR)

    def test_one_routine_at_a_time_alone_too(self) -> None:
        self.mark()
        self.assertTrue(self.service._routine_lock.acquire(blocking=False))
        try:
            self.assertEqual(self.service.run_alone("Mañana")["why"], "busy")
        finally:
            self.service._routine_lock.release()

    def test_muse_sees_which_ones_may_run_alone(self) -> None:
        self.app.routines.append({"name": "Tarde", "alone": True, "steps": [OPEN]})
        listed = self.service.run_command("routine.list", {})["payload"]["routines"]
        self.assertEqual([(one["name"], one["alone"]) for one in listed], [("Mañana", False), ("Tarde", True)])


class WatchRoutineTest(unittest.TestCase):
    """``muse-watch ... -Routine``: al ocurrir, el PC lanza la rutina una vez y se lo cuenta a Muse."""

    class Session:
        def __init__(self) -> None:
            self.registered = asyncio.Event()
            self.registered.set()
            self.said: list[str] = []
            self.broken = False

        async def send_chat(self, text: str, session_id: str | None = None) -> dict:
            if self.broken:
                raise ConnectionError("no")
            self.said.append(text)
            return {}

    def setUp(self) -> None:
        from tests.test_engine import FakeProbes
        self.folder = Path(tempfile.mkdtemp(prefix="zl-watchroutine-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(self.folder, ignore_errors=True))
        self.probes = FakeProbes()
        self.watcher = watches.Watcher(self.folder / "watches", self.probes, "MiPC")
        self.service = WindowsService(identity=Identity("02:00:00:00:00:02"), executor=WindowsExecutor())
        self.launched: list[str] = []
        self.how = {"ran": True, "completed": True, "of": 8}
        self.service.run_alone = lambda name: (self.launched.append(name), dict(self.how))[1]

    def add(self, *args: str) -> str:
        out = io.StringIO()
        watches.command(list(args), out, self.folder / "watches", self.probes)
        return out.getvalue()

    def loop(self, until, seconds: float = 0.15) -> None:
        async def main() -> None:
            task = asyncio.ensure_future(service_win.watch_pc(
                self.service, self.watcher, lambda: True, None, None, poll_s=0.01))
            end = time.monotonic() + 10
            while not until() and time.monotonic() < end:
                await asyncio.sleep(0.01)
            await asyncio.sleep(seconds)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        asyncio.run(main())

    def test_muse_asks_for_a_routine_with_the_watch(self) -> None:
        said = self.add("in", "1m", "di qué llegó", "-Routine", "  Ordenar   descargas ")
        saved = watches.load(self.folder / "watches")
        self.assertEqual((saved[0]["routine"], saved[0]["note"]), ("Ordenar descargas", "di qué llegó"))
        self.assertIn("runs the routine «Ordenar descargas» by itself", said)
        self.assertIn("only if the owner has marked it", said)
        self.assertEqual(self.watcher.listing()[0]["routine"], "Ordenar descargas")
        self.add("in", "2m", "sin rutina")
        self.assertEqual(self.watcher.listing()[1]["routine"], "")
        for bad in (["in", "1m", "x", "-Routine"], ["in", "1m", "x", "-Routine", "  "],
                    ["in", "1m", "x", "-Routine", "a" * 61]):
            with self.assertRaises(watches.Problem):
                self.add(*bad)
        self.assertEqual(len(watches.load(self.folder / "watches")), 2)

    def test_the_routine_runs_once_and_muse_is_told_how_it_went(self) -> None:
        self.add("in", "1m", "di qué llegó", "-Routine", "Ordenar descargas")
        self.add("in", "1m", "otro, sin rutina")
        self.probes.clock += 60
        session = self.Session()
        self.service.live = session
        self.loop(lambda: len(session.said) == 2)
        self.assertEqual(self.launched, ["Ordenar descargas"])              # solo el encargo que la pidió
        told = next(text for text in session.said if "Ordenar descargas" in text)
        self.assertIn("ran your routine “Ordenar descargas” by itself: 8 steps, complete.", told)
        self.assertIn("do not run it again", told)
        self.assertIn("last true", told)
        self.assertIn("Your note: di qué llegó.", told)
        self.assertTrue(told.rstrip().endswith("]") and told.count("[") == 1)   # un solo bloque para Muse
        self.assertEqual(self.watcher.listing(), [])

    def test_a_notice_that_goes_out_late_does_not_run_it_again(self) -> None:
        self.add("in", "1m", "x", "-Routine", "Ordenar descargas")
        self.probes.clock += 60
        session = self.Session()
        session.broken = True
        self.service.live = session
        self.loop(lambda: self.launched, 0.2)
        self.assertEqual((self.launched, session.said), (["Ordenar descargas"], []))
        self.assertEqual(watches.load(self.folder / "watches")[0]["notice"]["routine"], self.how)   # apuntado en disco
        session.broken = False
        self.loop(lambda: session.said)
        self.assertEqual((len(self.launched), len(session.said)), (1, 1))

    def test_muse_is_told_when_it_did_not_run_or_stopped(self) -> None:
        text = notices.compose("es", "MiPC", ["terminó la descarga"], ["Tú pediste este aviso (muse-watch w1)."])
        no = notices.with_routine("es", text, "Ordenar [x]", {"ran": False, "why": "not_allowed", "error": "the owner has not marked it"})
        self.assertIn("No lanzó la rutina «Ordenar (x)»: no está marcada para lanzarse sola.", no)
        self.assertIn("solo lo hace el dueño", no)
        stopped = notices.with_routine("en", notices.compose("en", "MiPC", ["x"], ["y"]), "Sort",
                                       {"ran": True, "completed": False, "at": 3, "of": 8, "error": "nothing named ]x[ " + "z" * 900})
        self.assertIn("stopped at step 3 of 8.", stopped)
        self.assertEqual((stopped.count("["), stopped.count("]")), (1, 1))      # lo de fuera no cierra ni abre el bloque
        self.assertLess(len(stopped), 900)
        self.assertEqual(notices.with_routine("es", "un texto cualquiera", "x", {"ran": False}), "un texto cualquiera")
        for why in ("off", "limit", "busy", "refused", "algo nuevo"):
            for lang in ("es", "en"):
                self.assertNotIn("{", notices.with_routine(lang, text, "x", {"ran": False, "why": why}))


if __name__ == "__main__":
    unittest.main()
