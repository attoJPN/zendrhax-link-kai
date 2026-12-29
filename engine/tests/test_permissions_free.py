"""«Sin preguntar» durante un rato: abre solo lo que el dueño pregunta, vuelve solo y no se guarda."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))     # también lanzadas desde la raíz del repo

from musewin import executor_win, free_while, pc_help, permissions
from musewin.permissions import ALLOW, ASK, DENY, Permissions


class Clock:
    """El reloj, en manos de la prueba."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __enter__(self):
        self._patches = [mock.patch.object(permissions.time, "monotonic", lambda: self.now),
                         mock.patch.object(permissions.time, "time", lambda: 5_000_000.0 + self.now)]
        for patch in self._patches:
            patch.start()
        return self

    def __exit__(self, *_):
        for patch in self._patches:
            patch.stop()


class FreeForAWhileTest(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "permissions.json"
        self.permissions = Permissions(self.path)

    def test_what_asks_stops_asking_and_then_asks_again(self) -> None:
        with Clock() as clock:
            self.assertEqual(ASK, self.permissions.mode("system.run"))
            until = self.permissions.free_for(30 * 60)
            self.assertEqual(5_000_000.0 + 1000.0 + 1800, until)
            self.assertEqual(until, self.permissions.free_until())
            for command in ("system.run", "file.read", "file.text", "file.view", "file.write", "file.edit",
                            "screen.capture", "screen.read", "clipboard.read", "pc.volume"):
                self.assertEqual(ALLOW, self.permissions.mode(command), command)
            clock.now += 1799
            self.assertEqual(ALLOW, self.permissions.mode("system.run"))
            clock.now += 1
            self.assertEqual(ASK, self.permissions.mode("system.run"))
            self.assertEqual(0.0, self.permissions.free_until())
            self.assertEqual([], self.permissions.free_kinds())

    def test_what_is_off_stays_off_and_what_always_asks_still_asks(self) -> None:
        self.assertTrue(self.permissions.set("system.admin", ASK))
        self.assertTrue(self.permissions.set("pc.power", ASK))
        self.assertTrue(self.permissions.set("file.write", DENY))
        self.assertTrue(self.permissions.set("mcp.blender", ASK))
        with Clock():
            self.assertTrue(self.permissions.free_for(600))
            self.assertEqual(DENY, self.permissions.mode("screen.input"))       # de fábrica, apagado
            self.assertEqual(DENY, self.permissions.mode("screen.arrange"))
            self.assertEqual(DENY, self.permissions.mode("file.write"))
            self.assertEqual(DENY, self.permissions.mode("file.edit"))
            self.assertEqual(ASK, self.permissions.mode("system.admin"))        # se pregunta siempre
            self.assertEqual(ASK, self.permissions.mode("pc.power"))
            self.assertEqual(ASK, self.permissions.mode("mcp.blender.render"))  # cada servidor, su «sí»
            self.assertNotIn("screen.input", self.permissions.free_kinds())
            self.assertNotIn("file.write", self.permissions.free_kinds())
            self.assertIn("system.run", self.permissions.free_kinds())

    def test_no_protection_is_touched(self) -> None:
        self.assertTrue(self.permissions.set("lock.personal", ALLOW))
        with Clock():
            before = {key: self.permissions.mode(key) for key in permissions.PROTECTS}
            self.assertTrue(self.permissions.free_for(600))
            self.assertEqual(before, {key: self.permissions.mode(key) for key in permissions.PROTECTS})
            self.assertEqual(ALLOW, self.permissions.effective()["system.brake"])
        self.assertFalse(set(permissions.FREE_KINDS) & set(permissions.PROTECTS))
        for kind in permissions.FREE_KINDS:
            self.assertIn(ASK, permissions.MODES[kind])
            self.assertIn(ALLOW, permissions.MODES[kind])

    def test_it_is_never_written_to_disk_and_the_switches_show_what_was_saved(self) -> None:
        self.assertTrue(self.permissions.set("pc.controls", ASK))
        saved = self.path.read_text(encoding="utf-8")
        with Clock():
            self.assertTrue(self.permissions.free_for(600))
            self.assertEqual(ASK, self.permissions.as_dict()["system.run"])
            self.assertEqual(ALLOW, self.permissions.effective()["system.run"])
            self.assertFalse(self.permissions.verify())             # el archivo sigue siendo el del dueño
            self.assertTrue(self.permissions.set("pc.clipboard", ASK))  # guardar otra cosa no lo cuela
            self.assertEqual(ASK, json.loads(self.path.read_text(encoding="utf-8"))["system.run"])
        self.assertEqual(json.loads(saved)["system.run"], json.loads(self.path.read_text(encoding="utf-8"))["system.run"])
        # Otra sesión de la app: nada abierto.
        self.assertEqual(ASK, Permissions(self.path).mode("system.run"))
        self.assertEqual(0.0, Permissions(self.path).free_until())

    def test_the_owner_can_end_it_at_once(self) -> None:
        with Clock():
            self.assertTrue(self.permissions.free_for(3600))
            self.assertTrue(self.permissions.free_end())
            self.assertEqual(ASK, self.permissions.mode("file.read"))
            self.assertFalse(self.permissions.free_end())           # no había nada que cerrar

    def test_ending_counts_as_taking_the_permission_back(self) -> None:
        # Lo que empezó con el rato abierto compara este número al seguir (``tightened``): no continúa.
        with Clock() as clock:
            self.assertTrue(self.permissions.set("screen.input", ASK))
            before = self.permissions.tightened("screen.input")
            self.assertTrue(self.permissions.free_for(60))
            self.assertEqual(before, self.permissions.tightened("screen.input"))
            clock.now += 61
            self.assertEqual(before + 1, self.permissions.tightened("screen.input"))    # se acabó solo
            self.assertTrue(self.permissions.free_for(60))
            self.assertEqual(before + 1, self.permissions.tightened("screen.input"))    # abrir otra vez no lo resucita
            self.assertTrue(self.permissions.free_end())
            self.assertEqual(before + 2, self.permissions.tightened("screen.input"))
            # Lo que el dueño ya tenía «sin preguntar» no se le retira a nadie.
            self.assertTrue(self.permissions.set("file.read", ALLOW))
            mark = self.permissions.tightened("file.read")
            self.assertTrue(self.permissions.free_for(60))
            self.assertTrue(self.permissions.free_end())
            self.assertEqual(mark, self.permissions.tightened("file.read"))
            self.assertEqual(ALLOW, self.permissions.mode("file.read"))

    def test_only_a_sensible_length_opens_it(self) -> None:
        with Clock():
            for bad in (0, -5, 59, permissions.MAX_FREE_S + 1, "600", None, True, float("nan"), [600]):
                self.assertEqual(0.0, self.permissions.free_for(bad), repr(bad))
                self.assertEqual(ASK, self.permissions.mode("system.run"))
            self.assertTrue(self.permissions.free_for(permissions.MIN_FREE_S))
            self.assertTrue(self.permissions.free_for(permissions.MAX_FREE_S))

    def test_a_new_one_replaces_the_old_one(self) -> None:
        with Clock() as clock:
            self.assertTrue(self.permissions.free_for(3600))
            self.assertTrue(self.permissions.free_for(60))          # más corto: vale el último
            clock.now += 61
            self.assertEqual(ASK, self.permissions.mode("system.run"))

    def test_a_clock_change_does_not_stretch_it(self) -> None:
        # Cuenta el reloj que no salta: adelantar o atrasar la hora de Windows no lo alarga.
        with Clock() as clock:
            self.assertTrue(self.permissions.free_for(600))
            with mock.patch.object(permissions.time, "time", lambda: 0.0):     # alguien atrasó el reloj
                clock.now += 601
                self.assertEqual(ASK, self.permissions.mode("system.run"))

    def test_what_is_left_ignores_the_wall_clock_and_the_hour_follows_it(self) -> None:
        with Clock() as clock:
            self.assertTrue(self.permissions.free_for(1800))
            clock.now += 600
            self.assertEqual(1200.0, self.permissions.free_left())
            with mock.patch.object(permissions.time, "time", lambda: 9_000.0):      # cambió la hora de Windows
                self.assertEqual(1200.0, self.permissions.free_left())
                self.assertEqual(9_000.0 + 1200.0, self.permissions.free_until())
            clock.now += 1200
            self.assertEqual((0.0, 0.0), (self.permissions.free_left(), self.permissions.free_until()))

    def test_muse_is_told_it_is_temporary(self) -> None:
        with Clock():
            until = self.permissions.free_for(1800)
            said = pc_help.answer({}, pc_help.State(modes=self.permissions.effective(), free_until=until))
        text = json.dumps(said, ensure_ascii=False)
        self.assertIn("For a while the owner is not asking", text)
        self.assertIn("do not ask them to extend it", text)
        quiet = json.dumps(pc_help.answer({}, pc_help.State(modes=self.permissions.as_dict())), ensure_ascii=False)
        self.assertNotIn("For a while the owner is not asking", quiet)


class FakeTimer:
    made: list = []

    def __init__(self, seconds, call) -> None:
        self.seconds, self.call, self.cancelled, self.started = seconds, call, False, False
        FakeTimer.made.append(self)

    def start(self) -> None:
        self.started = True

    def cancel(self) -> None:
        self.cancelled = True


class OwnerOrderTest(unittest.TestCase):
    """Lo que hace el motor con la orden de la app, con el reloj y el temporizador en manos de la prueba."""

    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.permissions = Permissions(Path(self.folder.name) / "permissions.json")
        self.sent, self.forgotten, self.is_paused = [], [], False
        FakeTimer.made = []
        self.free = free_while.FreeWhile(self.permissions, self.sent.append, self.forgotten.append,
                                         lambda: self.is_paused, timer=FakeTimer)

    def test_the_app_is_told_until_when_and_what(self) -> None:
        with Clock():
            self.free.take({"op": "set_free", "minutes": 30})
            self.assertEqual("free", self.sent[-1]["event"])
            self.assertEqual(1800.0, self.sent[-1]["left"])
            self.assertNotIn("until", self.sent[-1])    # la hora se repite o salta con el cambio de horario
            self.assertIn("system.run", self.sent[-1]["kinds"])
            self.assertNotIn("screen.input", self.sent[-1]["kinds"])    # apagado de fábrica: sigue apagado
            self.assertTrue(FakeTimer.made[-1].started)
            self.assertEqual([], self.forgotten)        # abrir no retira nada a nadie

    def test_when_the_time_is_up_pending_yeses_are_forgotten_and_the_app_is_told(self) -> None:
        with Clock() as clock:
            self.free.take({"minutes": 15})
            clock.now += 15 * 60 + 1
            FakeTimer.made[-1].call()
            self.assertEqual(["the time without asking is up"], self.forgotten)
            self.assertEqual({"event": "free", "left": 0.0, "kinds": []}, self.sent[-1])
            self.assertEqual(ASK, self.permissions.mode("system.run"))

    def test_it_looks_often_so_a_suspended_pc_does_not_leave_it_open_on_screen(self) -> None:
        # Suspendido, el temporizador se para y el reloj no: al despertar tiene que enterarse enseguida.
        with Clock() as clock:
            self.free.take({"minutes": 60})
            self.assertLessEqual(FakeTimer.made[-1].seconds, 31)
            sent = len(self.sent)
            FakeTimer.made[-1].call()                   # aún queda: vuelve a mirar, sin decir nada
            self.assertEqual((2, sent), (len(FakeTimer.made), len(self.sent)))
            self.assertTrue(FakeTimer.made[-1].started)
            clock.now += 3 * 3600                       # tres horas suspendido
            FakeTimer.made[-1].call()
            self.assertEqual(0.0, self.sent[-1]["left"])
            self.assertEqual(["the time without asking is up"], self.forgotten)
            self.assertEqual(2, len(FakeTimer.made))    # cerrado: ya no mira más

    def test_a_timer_that_fires_after_the_owner_closed_it_says_nothing(self) -> None:
        with Clock() as clock:
            self.free.take({"minutes": 15})
            self.free.take({"minutes": 0})
            sent = len(self.sent)
            clock.now += 20 * 60
            FakeTimer.made[-1].call()
            self.assertEqual((1, sent), (len(self.forgotten), len(self.sent)))

    def test_an_old_timer_does_not_end_a_newer_while(self) -> None:
        with Clock() as clock:
            self.free.take({"minutes": 15})
            old = FakeTimer.made[-1]
            clock.now += 14 * 60
            self.free.take({"minutes": 60})
            self.assertTrue(old.cancelled)
            clock.now += 2 * 60
            sent = len(self.sent)
            old.call()                                  # aunque llegara a sonar
            self.assertEqual(sent, len(self.sent))
            self.assertEqual([], self.forgotten)
            self.assertEqual(ALLOW, self.permissions.mode("system.run"))

    def test_anything_but_an_offered_length_goes_back_to_asking(self) -> None:
        with Clock():
            for bad in (0, None, 7, 600, "30", True, 30.0, -15):
                self.free.take({"minutes": 30})
                self.assertEqual(ALLOW, self.permissions.mode("system.run"))
                self.free.take({"minutes": bad})
                self.assertEqual(ASK, self.permissions.mode("system.run"), repr(bad))
                self.assertEqual(0.0, self.sent[-1]["left"])
            self.assertEqual(8, len(self.forgotten))    # cada cierre olvida lo que iba a medias

    def test_pausing_ends_it_and_nothing_opens_while_paused(self) -> None:
        with Clock():
            self.free.take({"minutes": 30})
            self.is_paused = True
            self.free.paused()
            self.assertEqual(ASK, self.permissions.mode("system.run"))
            self.assertEqual(["the owner paused Muse"], self.forgotten)
            self.assertEqual(0.0, self.sent[-1]["left"])
            self.assertTrue(FakeTimer.made[-1].cancelled)
            self.free.take({"minutes": 30})             # en pausa no se abre
            self.assertEqual(ASK, self.permissions.mode("system.run"))
            self.assertEqual(0.0, self.sent[-1]["left"])
            sent = len(self.sent)
            self.free.paused()                          # sin nada abierto, la pausa no cuenta nada a la app
            self.assertEqual(sent, len(self.sent))

    def test_the_log_says_no_more_than_how_long(self) -> None:
        with Clock(), self.assertLogs("musewin.free_while", level="INFO") as logs:
            self.free.take({"minutes": 30})
            self.free.take({"minutes": 0})
        self.assertEqual(2, len(logs.output))
        self.assertIn("30 minute(s)", logs.output[0])

    def test_muse_has_no_command_for_it(self) -> None:
        # Abrirlo, alargarlo o cerrarlo es solo del dueño, desde la app.
        for name in executor_win.COMMAND_SPECS:
            self.assertNotIn("free", name)
        service = (Path(free_while.__file__).parent / "service_win.py").read_text(encoding="utf-8")
        self.assertEqual(1, service.count('"set_free"'))
        self.assertLess(service.index("def on_op("), service.index('"set_free"'))
        self.assertEqual(1, service.count("free.take("))
        for module in ("executor_win.py", "step_routines.py", "watches.py", "senses.py", "chat_approval.py", "profiles.py"):
            text = (Path(free_while.__file__).parent / module).read_text(encoding="utf-8")
            self.assertNotIn("free_for", text, module)
            self.assertNotIn("free_while", text, module)


if __name__ == "__main__":
    unittest.main()
