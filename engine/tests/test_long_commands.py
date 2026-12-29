"""Un comando que tarda sigue en segundo plano, Muse no lo espera ni lo repite, y el PC le avisa al terminar."""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

# Una carpeta más adentro: la que la contiene es «la de la app», y un comando que la nombra se pregunta siempre.
os.environ.setdefault("MUSEGADGET_STATE_DIR", os.path.join(tempfile.mkdtemp(prefix="musewin-long-"), "state"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import musewin  # noqa: E402,F401
from musegadget.identity import Identity  # noqa: E402
from musewin import elevated, long_commands, long_output, notices, pause, permissions as modes, service_win, sessions  # noqa: E402
from musewin.approvals import ActivityLog, Approver, Decision  # noqa: E402
from musewin.executor_win import WindowsExecutor, kill_tree  # noqa: E402
from musewin.permissions import Permissions  # noqa: E402
from musewin.service_win import WindowsService  # noqa: E402


class Case(unittest.TestCase):
    """Comandos de verdad, con un segundo en vez de los noventa."""

    WAIT_S = 1.0

    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory(prefix="musewin-long-", ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.notify = True
        self.executor = WindowsExecutor()
        self.executor.outputs = long_output.Outputs(self.folder / "output")
        self.jobs = self.executor.jobs = long_commands.Jobs(kill_tree, lambda: self.notify, self.WAIT_S)
        self.addCleanup(self.executor.interrupt)
        self.kept_awake: list[str] = []
        self.jobs.on_begin = lambda: self.kept_awake.append("begin")
        self.jobs.on_end = lambda: self.kept_awake.append("end")

    def slow(self, name: str = "slow", then: str = "Write-Output 'fin'; exit 3") -> tuple[str, Path]:
        """Un comando que no acaba hasta que aparece un archivo. Apunta cada vez que corre."""
        gate, runs = self.folder / f"{name}.go", self.folder / f"{name}.runs"
        return (f"Add-Content -LiteralPath '{runs}' 'x'; Write-Output 'empieza'; "
                f"while (-not (Test-Path -LiteralPath '{gate}')) {{ Start-Sleep -Milliseconds 50 }}; {then}"), gate

    def runs(self, name: str = "slow") -> int:
        return len((self.folder / f"{name}.runs").read_text().split())

    def run_it(self, command: str, **params) -> dict:
        result = self.executor.run("system.run", {"command": command, **params})
        self.assertTrue(result["ok"], result)
        return result["payload"]

    def until(self, what, seconds: float = 20.0) -> None:
        end = time.monotonic() + seconds
        while not what():
            self.assertLess(time.monotonic(), end, "no llegó a tiempo")
            time.sleep(0.02)

    def started(self, name: str = "slow") -> dict:
        """Lanza uno lento y espera a que haya escrito algo: un PC cargado tarda en abrir PowerShell."""
        command, gate = self.slow(name)
        payload = self.run_it(command)
        self.until(lambda: "empieza" in self.job(payload["job"])["last_stdout"])
        return {**payload, "command": command, "gate": gate}

    def job(self, job_id: str, **params) -> dict:
        result = self.executor.run("system.job", {"id": job_id, **params})
        self.assertTrue(result["ok"], result)
        return result["payload"]

    def ended(self, job_id: str) -> None:
        self.until(lambda: any(one["job"] == job_id and one["state"] != "running" for one in self.jobs.listing()))


class BackgroundTest(Case):
    def test_a_quick_command_answers_as_always(self) -> None:
        self.jobs.hand_over_s = 60
        payload = self.run_it("Write-Output 'hola'; exit 4")
        self.assertEqual((payload["stdout"].strip(), payload["exit_code"], payload["timed_out"]), ("hola", 4, False))
        self.assertNotIn("still_running", payload)
        self.assertEqual((self.jobs.listing(), self.jobs.unsaid(), self.kept_awake), ([], [], []))

    def test_a_long_one_goes_on_and_its_result_is_there_later(self) -> None:
        long = self.started()
        self.assertTrue(long["still_running"])
        self.assertNotIn("exit_code", long)
        self.assertIn("Do not run it again", long["note"])
        self.assertIn("message you in the chat", long["note"])
        now = self.job(long["job"])
        self.assertEqual(now["state"], "running")
        self.assertEqual(self.jobs.unsaid(), [])
        long["gate"].touch()
        self.ended(long["job"])
        self.assertEqual([job.id for job in self.jobs.unsaid()], [long["job"]])
        after = self.job(long["job"])
        self.assertEqual((after["state"], after["exit_code"]), ("finished", 3))
        self.assertEqual(after["stdout"].split(), ["empieza", "fin"])
        self.assertEqual(self.jobs.unsaid(), [])        # ya lo leyó: el aviso sobra
        self.assertEqual(self.kept_awake, ["begin", "end"])
        self.assertEqual(self.runs(), 1)

    def test_the_same_command_is_not_run_twice(self) -> None:
        long = self.started()
        problem = self.executor.objection("system.run", {"command": "  " + long["command"] + "\n"})
        self.assertIn(long["job"], problem)
        self.assertIn("not run again", problem)
        elsewhere = {"command": long["command"], "cwd": str(self.folder)}
        self.assertIsNone(self.executor.objection("system.run", elsewhere))        # en otra carpeta es otra cosa
        self.assertIsNone(self.executor.objection("system.run", {"command": "Get-Date"}))
        long["gate"].touch()
        self.ended(long["job"])
        self.assertIsNone(self.executor.objection("system.run", {"command": long["command"]}))
        self.assertEqual(self.runs(), 1)

    def test_muse_can_stop_it(self) -> None:
        long = self.started()
        stopped = self.job(long["job"], stop=True)
        self.assertEqual(stopped["state"], "stopped_by_you")
        self.assertIn("empieza", stopped["stdout"])
        self.assertEqual(self.jobs.unsaid(), [])
        self.assertEqual(self.jobs.running(), 0)

    def test_the_owners_pause_cuts_it_and_nothing_is_said(self) -> None:
        long = self.started()
        self.assertEqual(self.executor.interrupt(), 1)
        self.ended(long["job"])
        after = self.job(long["job"])
        self.assertEqual(after["state"], "stopped_by_owner")
        self.assertIn("unless they ask", after["note"])
        self.assertEqual(self.jobs.unsaid(), [])

    def test_a_pause_in_the_first_seconds_is_still_noticed_by_the_service(self) -> None:
        self.jobs.hand_over_s = 60
        command, _gate = self.slow()
        cut = []

        def call() -> None:
            self.executor.run("system.run", {"command": command})
            cut.append(self.executor.was_cut())

        caller = threading.Thread(target=call)
        caller.start()
        self.until(lambda: (self.folder / "slow.runs").exists())
        self.executor.interrupt()
        caller.join(20)
        self.assertEqual(cut, [True])

    def test_its_own_time_limit_still_holds(self) -> None:
        self.jobs.hand_over_s = 0.3
        command, _gate = self.slow()
        with mock.patch.object(long_commands, "MARGIN_S", 0.1):
            long = self.run_it(command, timeout_ms=3000)
            self.ended(long["job"])
        self.assertIn("time limit", self.jobs.fact(self.jobs.unsaid()[0]))
        self.assertTrue(self.job(long["job"])["timed_out"])

    def test_one_that_would_be_cut_soon_is_waited_for(self) -> None:
        command, _gate = self.slow()
        payload = self.run_it(command, timeout_ms=2500)
        self.assertTrue(payload["timed_out"])
        self.assertNotIn("still_running", payload)

    def test_a_routine_step_waits_for_its_result(self) -> None:
        self.jobs.hand_over_s = 0.1
        with self.executor.to_the_end():
            payload = self.run_it("Start-Sleep -Milliseconds 700; Write-Output 'listo'")
        self.assertEqual(payload["stdout"].strip(), "listo")
        self.assertEqual(self.jobs.listing(), [])
        self.assertTrue(self.run_it("Start-Sleep -Milliseconds 1500")["still_running"])     # y después, como siempre

    def test_with_messages_off_nothing_is_promised(self) -> None:
        self.notify = False
        long = self.started()
        self.assertNotIn("will message you", long["note"])
        self.assertIn("turned off messages", long["note"])

    def test_a_long_output_is_kept_whole(self) -> None:
        command, gate = self.slow(then="1..30000 | ForEach-Object { \"linea $_\" }")
        long = self.run_it(command)
        gate.touch()
        self.ended(long["job"])
        after = self.job(long["job"])
        self.assertIn("linea 30000", after["stdout"])
        self.assertTrue(self.executor.outputs.holds(after["stdout_file"]))

    def test_bad_requests(self) -> None:
        for params in ({"id": "j-000000"}, {"stop": True}, {"id": "x", "stop": "yes"}, []):
            self.assertFalse(self.executor.run("system.job", params)["ok"], params)
        self.assertEqual(self.executor.run("system.job", {})["payload"], {"jobs": []})

    def test_an_administrator_command_too(self) -> None:
        go = threading.Event()
        self.addCleanup(go.set)

        def elevate(_command, _cwd, _limit):
            go.wait(20)
            return {"stdout": "hecho", "exit_code": 0, "elevated": True}

        with mock.patch.object(self.executor, "_elevate", elevate):
            long = self.executor.run("system.admin", {"command": "winget upgrade x"})["payload"]
            self.assertIn("administrator prompt", long["note"])
            self.assertIsNotNone(self.executor.objection("system.admin", {"command": "winget upgrade x"}))
            self.assertIsNone(self.executor.objection("system.run", {"command": "winget upgrade x"}))
            self.assertFalse(self.executor.run("system.job", {"id": long["job"], "stop": True})["ok"])
            go.set()
            self.ended(long["job"])
        self.assertEqual(self.job(long["job"])["stdout"], "hecho")

    def test_an_administrator_command_the_pause_stopped_is_not_announced(self) -> None:
        def elevate(_command, _cwd, _limit):
            time.sleep(1.5)
            raise elevated.Failed(elevated.STOPPED)

        with mock.patch.object(self.executor, "_elevate", elevate):
            long = self.executor.run("system.admin", {"command": "x"})["payload"]
            self.ended(long["job"])
        self.assertEqual(self.jobs.unsaid(), [])


class OwnerTest(Case):
    """Lo que el dueño ve en la app y su botón de parar."""

    def seen(self, job_id: str) -> dict:
        return next(one for one in self.jobs.for_owner() if one["id"] == job_id)

    def test_he_sees_how_it_goes_and_how_it_ended(self) -> None:
        long = self.started()
        now = self.seen(long["job"])
        self.assertEqual((now["state"], now["kind"], now["command"], now["stopping"]),
                         ("running", "system.run", long["command"], False))
        self.assertIn("empieza", now["last"])
        self.assertNotIn("exit_code", now)
        long["gate"].touch()
        self.ended(long["job"])
        after = self.seen(long["job"])
        self.assertEqual((after["state"], after["exit_code"], after["timed_out"]), ("finished", 3, False))
        self.assertEqual(after["last"].split(), ["empieza", "fin"])
        self.assertEqual([job.id for job in self.jobs.unsaid()], [long["job"]])     # mirarlo él no es que Muse lo sepa

    def test_he_stops_one_and_the_others_go_on(self) -> None:
        first, second = self.started("one"), self.started("two")
        with self.assertLogs("musewin", "INFO") as logged:
            self.assertTrue(self.jobs.stop_by_owner(first["job"]))
            self.ended(first["job"])
        self.assertNotIn("empieza", "".join(logged.output))
        self.assertEqual(self.seen(first["job"])["state"], "stopped_by_owner")
        self.assertEqual(self.seen(second["job"])["state"], "running")
        self.assertEqual([one["id"] for one in self.jobs.for_owner()], [second["job"], first["job"]])
        # Muse se entera de que fue él y de que no debe repetirlo.
        job, = self.jobs.unsaid()
        self.assertEqual(self.jobs.fact(job).key, "job_stopped")
        self.assertIn("unless they ask", self.job(first["job"])["note"])
        self.assertFalse(self.jobs.stop_by_owner(first["job"]))
        self.assertFalse(self.jobs.stop_by_owner("j-nada"))
        self.assertFalse(self.jobs.stop_by_owner(None))

    def test_he_stops_an_administrator_one(self) -> None:
        def run(_command, _cwd, _limit, _shell, *, stoppable, unwanted):
            end = time.monotonic() + 20
            while not unwanted() and time.monotonic() < end:
                time.sleep(0.02)
            raise elevated.Failed(elevated.STOPPED)

        with mock.patch.object(elevated, "run", run):
            long = self.executor.run("system.admin", {"command": "x"})["payload"]
            self.assertTrue(self.jobs.stop_by_owner(long["job"]))
            self.ended(long["job"])
        seen = self.seen(long["job"])
        self.assertEqual(seen["state"], "stopped_by_owner")
        self.assertIn("the owner stopped", seen["last"])
        self.assertEqual(len(self.jobs.unsaid()), 1)

    def test_the_app_is_told_only_when_something_changes(self) -> None:
        long = self.started()
        sent: list[dict] = []

        async def main() -> None:
            task = asyncio.ensure_future(service_win.watch_jobs(sent.append, self.jobs, poll_s=0.05))
            await asyncio.sleep(1.3)        # el reloj avanza, pero nada más
            still = len(sent)
            self.jobs.stop_by_owner(long["job"])
            end = time.monotonic() + 15
            while sent[-1]["jobs"][0]["state"] == "running" and time.monotonic() < end:
                await asyncio.sleep(0.05)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            self.assertEqual(still, 1)

        asyncio.run(main())
        self.assertEqual(sent[-1]["event"], "jobs")
        self.assertEqual(sent[-1]["jobs"][0]["state"], "stopped_by_owner")


class SessionWaitTest(unittest.TestCase):
    """Una terminal tampoco se espera mirando: lo largo lo avisa el PC."""

    def test_a_wait_ends_before_the_command_that_carries_it_goes_to_the_background(self) -> None:
        self.assertLess(sessions.MAX_WAIT_S, long_commands.HAND_OVER_S)
        self.assertEqual(sessions._seconds({"wait": "300"}, 15), sessions.MAX_WAIT_S)
        self.assertIn(f"{sessions.MAX_WAIT_S} at most", sessions.USAGE)

    def test_a_busy_one_says_how_to_be_told(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            state = sessions.State(Path(folder))
            state.name, state.kind = "web", "busy"
            self.assertIn("muse-watch session web", state.line())
            self.assertNotIn("-Wait", state.line())


class LimitsTest(unittest.TestCase):
    """Sin procesos: cuántos caben y cuántos se recuerdan."""

    def setUp(self) -> None:
        self.jobs = long_commands.Jobs(lambda _proc: None, hand_over_s=0.01)
        self.go = threading.Event()
        self.addCleanup(self.go.set)

    def run_one(self, name: str, wait: threading.Event | None = None) -> dict:
        wait = wait or self.go
        job = self.jobs.new("system.run", name, "C:\\", 3600)
        return self.jobs.run(job, lambda _job: (wait.wait(10), long_commands.ok({"exit_code": 0}))[1])

    def test_past_the_most_that_fit_it_waits(self) -> None:
        for number in range(long_commands.MAX_RUNNING):
            self.assertTrue(self.run_one(f"c{number}")["payload"]["still_running"])
        threading.Timer(0.3, self.go.set).start()
        self.assertEqual(self.run_one("one more")["payload"], {"exit_code": 0})

    def test_only_the_last_ended_ones_are_kept(self) -> None:
        for number in range(long_commands.KEEP_ENDED + 5):
            gate = threading.Event()
            self.run_one(f"c{number}", gate)
            gate.set()
            end = time.monotonic() + 10
            while self.jobs.running() and time.monotonic() < end:
                time.sleep(0.005)
        listed = [one["command"] for one in self.jobs.listing()]
        self.assertEqual(len(listed), long_commands.KEEP_ENDED)
        self.assertNotIn("c0", listed)

    def test_work_that_fails_still_answers(self) -> None:
        job = self.jobs.new("system.run", "x", "C:\\", 5)
        with self.assertLogs("musewin.long_commands", "ERROR"):
            result = self.jobs.run(job, lambda _job: 1 / 0)
        self.assertFalse(result["ok"])


class ServiceTest(Case):
    """Por el camino de verdad: permiso, Actividad y aviso en el chat."""

    class Session:
        def __init__(self) -> None:
            self.registered = asyncio.Event()
            self.registered.set()
            self.said: list[str] = []
            self.broken = False

        async def send_chat(self, text: str) -> dict:
            if self.broken:
                raise ConnectionError("no")
            self.said.append(text)
            return {}

    def setUp(self) -> None:
        super().setUp()
        self.permissions = Permissions(self.folder / "permissions.json")
        self.permissions.set("system.run", modes.ALLOW)
        self.entries: list[dict] = []
        self.activity = ActivityLog(self.folder / "activity.jsonl", on_record=self.entries.append)
        self.brake = pause.Pause(self.folder / "paused.json")
        self.asked: list = []
        self.service = WindowsService(
            identity=Identity("AA:BB:CC:DD:EE:FF"), executor=self.executor, activity=self.activity, pause=self.brake,
            approver=Approver(ask=lambda *a, **k: self.asked.append(a) or Decision.DENY, permissions=self.permissions))
        self.session = self.service.live = self.Session()

    def tell(self, until=None, seconds: float = 0.2) -> None:
        async def main() -> None:
            task = asyncio.ensure_future(service_win.tell_long_commands(
                self.service, self.jobs, lambda: self.notify, self.activity, lambda: "es", "MI-PC", poll_s=0.01))
            end = time.monotonic() + 10
            while until is not None and not until() and time.monotonic() < end:
                await asyncio.sleep(0.01)
            await asyncio.sleep(seconds)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        asyncio.run(main())

    def finished(self) -> dict:
        command, gate = self.slow()
        result = self.service.run_command("system.run", {"command": command})
        self.assertTrue(result["ok"], result)
        gate.touch()
        self.ended(result["payload"]["job"])
        return result["payload"]

    def test_muse_is_told_once_how_it_ended_and_not_what_it_printed(self) -> None:
        long = self.finished()
        with self.assertLogs("musewin", "INFO") as logged:
            self.tell(until=lambda: self.session.said)
        self.assertEqual(len(self.session.said), 1)
        said = self.session.said[0]
        self.assertIn("terminó un comando largo de Muse", said)
        self.assertIn("código de salida 3", said)
        self.assertIn(f"system.job e id {long['job']}", said)
        self.assertNotIn("empieza", said + "".join(logged.output))
        self.assertEqual(self.entries[-1]["command"], "pc.notice")
        self.assertEqual(self.service.run_command("system.job", {"id": long["job"]})["payload"]["exit_code"], 3)
        self.assertEqual((self.entries[-1]["command"], self.entries[-1]["summary"]), ("system.job", long["job"]))
        self.assertEqual(self.asked, [])

    def test_without_connection_the_message_waits(self) -> None:
        self.finished()
        self.session.broken = True
        self.tell()
        self.session.broken = False
        self.tell(until=lambda: self.session.said)
        self.assertEqual(len(self.session.said), 1)

    def test_with_messages_off_nothing_is_sent(self) -> None:
        self.notify = False
        self.finished()
        self.tell()
        self.assertEqual(self.session.said, [])

    def test_repeating_it_does_not_even_ask_the_owner(self) -> None:
        command, gate = self.slow()
        self.service.run_command("system.run", {"command": command})
        self.permissions.set("system.run", modes.ASK)
        again = self.service.run_command("system.run", {"command": command})
        self.assertFalse(again["ok"])
        self.assertIn("already running", again["error"])
        self.assertEqual(self.asked, [])
        gate.touch()

    def test_paused_or_with_commands_off_it_is_not_shown(self) -> None:
        long = self.finished()
        self.brake.set(True)
        self.assertFalse(self.service.run_command("system.job", {"id": long["job"]})["ok"])
        self.brake.set(False)
        self.permissions.set("system.run", modes.DENY)
        for params in ({"id": long["job"]}, {}):
            self.assertFalse(self.service.run_command("system.job", params)["ok"])


class WordsTest(unittest.TestCase):
    def test_the_message_reads_well_in_both_languages(self) -> None:
        done = notices.Fact("x", "job_done", took=145, result="exit code 0")
        spanish = notices.for_job("es", "MI-PC", done, "j-12ab34")
        self.assertTrue(spanish.startswith("Aviso de tu PC «MI-PC»: terminó un comando largo de Muse, tras 2 minutos "
                                           "(código de salida 0).\n[Para Muse"), spanish)
        english = notices.for_job("en", "MI-PC", notices.Fact("x", "job_late", took=3600), "j-12ab34")
        self.assertIn("was stopped at its time limit, after 60 minutes.", english)
        self.assertIn("Do not run it again", english)
        stopped = notices.for_job("es", "MI-PC", notices.Fact("x", "job_stopped", took=145), "j-12ab34")
        self.assertIn("el dueño paró desde la app un comando largo de Muse, tras 2 minutos", stopped)
        self.assertIn("salvo que el dueño te lo pida", stopped)


if __name__ == "__main__":
    unittest.main()
