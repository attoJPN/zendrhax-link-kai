"""El nivel estricto del modo aislado: qué se le nombra al contenedor de Microsoft y, donde este Windows lo tiene,
un comando de verdad dentro de él, en carpetas temporales."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))     # también lanzadas desde la raíz del repo

from musewin import container, container_launch, folder_lock, isolation, sessions
from musewin import permissions as modes

_READ = "import sys; sys.stdout.write(open(sys.argv[1], encoding='utf-8').read())"
_WRITE = "import sys; open(sys.argv[1], 'w', encoding='utf-8').write('x')"
_NO_WINDOW = subprocess.CREATE_NO_WINDOW


class _Folders(unittest.TestCase):
    """Carpetas temporales con una cerrada, un proyecto, una app excluida y los datos de la app: nunca las de
    verdad de este PC."""

    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="zl-contenedor-"))
        # Lo último que se hace: antes se paran las terminales y se sueltan los candados (``addCleanup``).
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        names = ("datos", "cerrada", "proyecto", "lectura", "normal", "trabajo", "app-excluida")
        self.data, self.closed, self.project, self.reading, self.normal, self.work, self.app = (
            self.root / name for name in names)
        for folder in (self.data, self.closed, self.project, self.reading, self.normal, self.work, self.app / "perfil"):
            folder.mkdir(parents=True)
        (self.closed / "secreto.txt").write_text("SECRETO", encoding="utf-8")
        (self.reading / "leeme.txt").write_text("LECTURA", encoding="utf-8")
        (self.normal / "otro.txt").write_text("OTRO", encoding="utf-8")
        (self.app / "perfil" / "chats.db").write_text("CHATS", encoding="utf-8")
        (self.data / "permissions.json").write_text("AJUSTES", encoding="utf-8")
        self.saved = {isolation.KEY: isolation.ON, container.KEY: container.ON,
                      folder_lock.PREFIX + str(self.closed): folder_lock.SHUT}
        self.listed = [{"path": str(self.project), "access": "general"}, {"path": str(self.reading), "access": "read"}]
        for target, name, value in ((isolation, "work_folder", lambda: self.work),
                                    (isolation, "_app_folders", lambda saved: [str(self.app)]),
                                    (isolation, "current", lambda: dict(self.saved)),
                                    (container, "data", lambda: self.data),
                                    (container, "projects", lambda: list(self.listed)),
                                    (container, "_swept", True)):
            patched = mock.patch.object(target, name, value)
            patched.start()
            self.addCleanup(patched.stop)

    def available(self, ok: bool = True):
        patched = mock.patch.object(container, "_probed", {"ok": ok, "why": "" if ok else "windows"})
        patched.start()
        self.addCleanup(patched.stop)

    def policy(self, **changes) -> dict:
        return container.policy({**self.saved, **changes.pop("saved", {})}, changes.pop("listed", self.listed),
                                self.data, **changes)


class Policy(_Folders):
    def key(self, path: Path) -> str:
        return isolation._key(str(path))

    def test_the_switch_exists_and_starts_off(self) -> None:
        self.assertEqual((modes.ALLOW, modes.DENY), modes.MODES[container.KEY])
        self.assertEqual(modes.DENY, modes.DEFAULTS[container.KEY])
        self.assertIn(container.KEY, modes.PROTECTS)

    def test_it_only_counts_with_isolated_mode_on(self) -> None:
        self.available()
        self.assertTrue(container.active(self.saved))
        self.assertFalse(container.wanted({container.KEY: container.ON}))
        self.assertFalse(container.active({**self.saved, isolation.KEY: "deny"}))
        self.assertFalse(container.active({**self.saved, container.KEY: "deny"}))

    def test_writes_go_to_projects_the_work_folder_and_two_data_folders(self) -> None:
        made = self.policy()
        self.assertEqual({self.key(self.project), self.key(self.work), self.key(self.data / "sessions"),
                          self.key(self.data / "watches")}, set(made["readwrite"]))

    def test_a_read_only_project_is_only_read(self) -> None:
        made = self.policy()
        self.assertIn(self.key(self.reading), made["readonly"])
        self.assertNotIn(self.key(self.reading), made["readwrite"])

    def test_closed_folders_app_folders_and_the_app_data_are_denied(self) -> None:
        made = self.policy()
        self.assertEqual({self.key(self.closed), self.key(self.app), self.key(self.data)}, set(made["denied"]))

    def test_an_unlisted_folder_is_not_named_at_all(self) -> None:
        made = self.policy()
        for paths in made["readwrite"], made["readonly"], made["denied"]:
            self.assertNotIn(self.key(self.normal), paths)

    def test_nothing_is_granted_inside_a_closed_folder(self) -> None:
        """Una concesión gana a la negación de la carpeta que la contiene: no puede haber ninguna dentro."""
        inner, tool = self.closed / "proyecto", self.closed / "bin"
        inner.mkdir()
        tool.mkdir()
        listed = [*self.listed, {"path": str(inner), "access": "read"}, {"path": str(self.app / "perfil"), "access": "read"}]
        with mock.patch.dict(os.environ, {"PATH": os.pathsep.join([str(tool), str(self.app), str(self.normal)])}):
            made = self.policy(listed=listed)
        granted = made["readwrite"] + made["readonly"]
        self.assertFalse([path for path in granted
                          if isolation._inside(path, [str(self.closed), str(self.app)])])
        self.assertIn(self.key(self.normal), made["readonly"])       # la del PATH que no está cerrada, sí

    def test_only_two_folders_of_the_app_data_are_granted(self) -> None:
        made = self.policy()
        inside = [path for path in made["readwrite"] + made["readonly"] if isolation._inside(path, [str(self.data)])]
        self.assertEqual({self.key(self.data / "sessions"), self.key(self.data / "watches")}, set(inside))

    def test_the_engine_tools_can_be_read(self) -> None:
        made = self.policy()
        for folder in (os.path.dirname(sys.executable), str(Path(container.__file__).parent)):
            self.assertIn(isolation._key(folder), made["readonly"])

    def test_a_whole_drive_or_the_profile_is_never_granted(self) -> None:
        home = os.environ.get("USERPROFILE") or str(Path.home())
        with mock.patch.dict(os.environ, {"PATH": os.pathsep.join([home, os.path.splitdrive(home)[0] + "\\"])}):
            made = self.policy()
        self.assertNotIn(isolation._key(home), made["readonly"])
        self.assertFalse([path for path in made["readonly"] if len(path) <= 3])

    def test_localhost_is_only_for_mcp_servers(self) -> None:
        self.assertFalse(self.policy()["loopback"])
        self.assertTrue(self.policy(loopback=True)["loopback"])

    def test_without_the_container_the_old_isolated_launcher_is_used(self) -> None:
        self.available(False)
        self.assertEqual(isolation.wrap(["cmd.exe"]), container.wrap(["cmd.exe"]))
        self.assertNotIn("MUSEWIN_CONTAINED", container.environment({}))
        self.assertEqual({"strict": True, "strict_ok": False, "strict_why": "windows"}, container.status())

    def test_with_the_container_the_policy_travels_in_a_file_the_container_cannot_read(self) -> None:
        self.available()
        argv = container.wrap(["cmd.exe", "/c", "echo hola"], loopback=True)
        self.assertEqual([str(container.LAUNCHER), str(container.EXE)], argv[3:5])
        self.assertEqual(["cmd.exe", "/c", "echo hola"], argv[6:])
        policy_file = Path(argv[5])
        self.assertTrue(isolation._inside(str(policy_file), [str(self.data)]))
        self.assertTrue(json.loads(policy_file.read_text(encoding="utf-8"))["loopback"])
        env = container.environment({})
        self.assertEqual(("1", str(self.work / "gitconfig")), (env["MUSEWIN_CONTAINED"], env["GIT_CONFIG_GLOBAL"]))
        self.assertTrue((self.work / "gitconfig").is_file())

    def test_what_muse_is_told(self) -> None:
        self.available()
        told = container.topic(self.listed, self.saved)
        self.assertIn("Microsoft", told)
        self.assertIn(self.key(self.project), told)
        self.assertIn(self.key(self.reading), told)
        self.assertNotIn(self.key(self.data), told)
        self.available(False)
        self.assertEqual(isolation.topic(self.listed, self.saved), container.topic(self.listed, self.saved))

    def test_the_request_to_microsoft(self) -> None:
        made = container_launch.config({"readwrite": ["C:\\a"], "readonly": ["C:\\b"], "denied": ["C:\\c"]},
                                       ["cmd.exe", "/c", "echo a b"], "C:\\a", {"UNA": "1", "=C:": "C:\\x"})
        self.assertEqual('cmd.exe /c "echo a b"', made["process"]["commandLine"])
        self.assertIn("UNA=1", made["process"]["env"])
        self.assertFalse([entry for entry in made["process"]["env"] if entry.startswith("=")])
        self.assertTrue(any(entry.startswith("SYSTEMROOT=") for entry in made["process"]["env"]))
        self.assertEqual((["C:\\a"], ["C:\\b"], ["C:\\c"]), (made["filesystem"]["readwritePaths"],
                         made["filesystem"]["readonlyPaths"], made["filesystem"]["deniedPaths"]))
        self.assertEqual({"default": "deny", "hostLoopback": "deny"}, made["network"]["ingress"])
        self.assertEqual(("none", False), (made["ui"]["clipboard"], made["ui"]["injection"]))


class Terminals(_Folders):
    """Las terminales de ``muse-session`` cuando el comando que las pide va dentro de un contenedor."""

    def test_a_lock_says_who_is_alive(self) -> None:
        lock = self.root / "alive.lock"
        self.assertIsNone(sessions._lock_held(lock))
        holder = subprocess.Popen([sys.executable, "-I", "-c",
                                   "import sys; sys.path.insert(0, sys.argv[1]); import sessions; "
                                   "from pathlib import Path; print(sessions._hold(Path(sys.argv[2])) is not None, flush=True); "
                                   "sys.stdin.read()", str(Path(sessions.__file__).parent), str(lock)],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, creationflags=_NO_WINDOW)
        try:
            self.assertEqual("True", holder.stdout.readline().strip())
            self.assertTrue(sessions._lock_held(lock))
            self.assertTrue(sessions._host_alive(self.root, -1))        # por el candado, no por el proceso
        finally:
            holder.stdin.close()        # termina por las buenas: en un entorno virtual, matarlo dejaría a su hijo
            holder.wait(20)
            holder.stdout.close()
        self.assertFalse(sessions._lock_held(lock))
        self.assertFalse(sessions._host_alive(self.root, os.getpid()))

    def test_a_store_shell_is_swapped_for_the_one_windows_ships_only_inside_a_container(self) -> None:
        store = "C:\\Users\\x\\AppData\\Local\\Microsoft\\WindowsApps\\Microsoft.PowerShell_8wekyb3d8bbwe\\pwsh.exe"
        plain = "C:\\Program Files\\PowerShell\\7\\pwsh.exe"
        inside = {"MUSEWIN_CONTAINED": "1", "SystemRoot": "C:\\Windows"}
        self.assertEqual(store, sessions._shell({"shell": store}, {}))
        self.assertEqual(plain, sessions._shell({"shell": plain}, inside))
        self.assertEqual("C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe",
                         sessions._shell({"shell": store}, inside))
        self.assertEqual("powershell.exe", sessions._shell({}, {}))

    def test_inside_a_container_the_command_leaves_the_terminal_to_the_engine(self) -> None:
        root = self.data / "sessions"
        root.mkdir()
        with mock.patch.dict(os.environ, {"MUSEWIN_CONTAINED": "1"}), \
                mock.patch.object(sessions.subprocess, "Popen") as started, \
                mock.patch.object(sessions, "START_TIMEOUT_S", 0.3):
            with self.assertRaises(sessions.Problem):
                sessions._open(root, "uno", str(self.project), "s")
            started.assert_not_called()

    def test_the_engine_starts_only_what_a_contained_command_asked_for(self) -> None:
        self.available()
        root = self.data / "sessions"
        for name, meta in (("pedida", {"state": "starting", "contained": True}),
                           ("ajena", {"state": "starting", "contained": False}),
                           ("vieja", {"state": "closed", "contained": True})):
            (root / name).mkdir(parents=True)
            (root / name / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
        hosts = container.Hosts(lambda: root, lambda: {"env": {"A": "1"}})
        with mock.patch.object(container.subprocess, "Popen") as started:
            started.return_value.poll.return_value = None
            hosts.once()
            hosts.once()
        self.assertEqual(1, started.call_count)
        argv = started.call_args.args[0]
        self.assertEqual([str(container.SESSION_TOOL), "host", str(root / "pedida")], argv[-3:])
        self.assertEqual(str(container.LAUNCHER), argv[3])

    def test_the_engine_kills_a_terminal_when_asked(self) -> None:
        self.available()
        root = self.data / "sessions"
        (root / "una").mkdir(parents=True)
        (root / "una" / "meta.json").write_text(json.dumps({"state": "starting", "contained": True}), encoding="utf-8")
        hosts = container.Hosts(lambda: root, lambda: {})
        with mock.patch.object(container.subprocess, "Popen") as started, \
                mock.patch.object(container, "_kill_tree") as killed:
            started.return_value.poll.return_value = None
            started.return_value.pid = 4321
            hosts.once()
            (root / "una" / sessions.KILL).write_bytes(b"")
            hosts.once()
        killed.assert_called_once_with(4321)
        self.assertFalse((root / "una" / sessions.KILL).exists())


@unittest.skipUnless(container.probe()["ok"], "this Windows has no Microsoft container (MXC), or wxc-exec is missing")
class RealContainer(_Folders):
    """Con el contenedor de verdad. La marca de cerrado del modo aislado no se pone: aquí cierra la política."""

    def setUp(self) -> None:
        super().setUp()
        self.available()

    def run_in(self, argv: list, loopback: bool = False, **more) -> subprocess.CompletedProcess:
        return subprocess.run(container.wrap(argv, loopback), capture_output=True, text=True, timeout=120,
                              env=container.environment(dict(os.environ)), cwd=str(self.project),
                              creationflags=_NO_WINDOW, **{"stdin": subprocess.DEVNULL, **more})

    def python(self, code: str, path: Path) -> subprocess.CompletedProcess:
        return self.run_in([sys.executable, "-I", "-c", code, str(path)])

    def test_it_reads_and_writes_its_project(self) -> None:
        (self.project / "a.txt").write_text("PROYECTO", encoding="utf-8")
        self.assertEqual("PROYECTO", self.python(_READ, self.project / "a.txt").stdout)
        self.assertEqual(0, self.python(_WRITE, self.project / "nuevo.txt").returncode)
        self.assertTrue((self.project / "nuevo.txt").is_file())

    def test_a_read_only_project_cannot_be_written(self) -> None:
        self.assertEqual("LECTURA", self.python(_READ, self.reading / "leeme.txt").stdout)
        self.assertNotEqual(0, self.python(_WRITE, self.reading / "nuevo.txt").returncode)
        self.assertFalse((self.reading / "nuevo.txt").exists())

    def test_everything_else_is_refused(self) -> None:
        for path in (self.closed / "secreto.txt", self.normal / "otro.txt", self.app / "perfil" / "chats.db",
                     self.data / "permissions.json"):
            answer = self.python(_READ, path)
            self.assertNotEqual(0, answer.returncode, path)
            self.assertEqual("", answer.stdout, path)
        self.assertNotEqual(0, self.python(_WRITE, self.normal / "nuevo.txt").returncode)
        self.assertFalse((self.normal / "nuevo.txt").exists())

    def test_a_closed_folder_inside_a_project_stays_closed(self) -> None:
        inner = self.project / "privado"
        inner.mkdir()
        (inner / "nota.txt").write_text("PRIVADO", encoding="utf-8")
        self.saved[folder_lock.PREFIX + str(inner)] = folder_lock.SHUT
        answer = self.python(_READ, inner / "nota.txt")
        self.assertNotEqual(0, answer.returncode)
        self.assertNotIn("PRIVADO", answer.stdout)
        self.assertNotEqual(0, self.python(_WRITE, inner / "nuevo.txt").returncode)
        self.assertEqual(0, self.python(_WRITE, self.project / "fuera.txt").returncode)

    def test_other_ways_to_the_closed_folder_are_refused_too(self) -> None:
        secret = self.closed / "secreto.txt"
        link = self.project / "enlace.txt"
        for attempt in (["cmd.exe", "/c", "type", "\\\\?\\" + str(secret)],
                        ["cmd.exe", "/c", "mklink", "/h", str(link), str(secret), "&", "type", str(link)],
                        ["cmd.exe", "/c", "mklink", "/j", str(self.project / "union"), str(self.closed), "&", "type",
                         str(self.project / "union" / "secreto.txt")],
                        ["powershell.exe", "-NoProfile", "-Command", f"Get-Content -LiteralPath '{secret}'"]):
            answer = self.run_in(attempt)
            self.assertNotIn("SECRETO", answer.stdout + answer.stderr, attempt)

    def test_the_exit_code_and_the_input_come_through(self) -> None:
        self.assertEqual(7, self.run_in(["cmd.exe", "/c", "exit 7"]).returncode)
        echoed = self.run_in([sys.executable, "-I", "-c", "import sys; sys.stdout.write(sys.stdin.read().upper())"],
                             stdin=None, input="hola")
        self.assertEqual("HOLA", echoed.stdout)

    def test_the_environment_reaches_the_command(self) -> None:
        answer = subprocess.run(
            container.wrap([sys.executable, "-I", "-c",
                            "import os; print(os.environ.get('UNA_MIA'), os.environ.get('MUSEWIN_CONTAINED'))"]),
            capture_output=True, text=True, timeout=120, env=container.environment({**os.environ, "UNA_MIA": "mia"}),
            cwd=str(self.project), creationflags=_NO_WINDOW, stdin=subprocess.DEVNULL)
        self.assertEqual("mia 1", answer.stdout.strip())

    def test_the_policy_files_are_gone_when_the_command_ends(self) -> None:
        self.run_in(["cmd.exe", "/c", "echo hola"])
        self.assertEqual([], list((self.data / container.FOLDER).iterdir()))

    def test_what_a_command_leaves_running_dies_with_it(self) -> None:
        mark = self.project / "vivo.txt"
        code = ("import subprocess, sys; subprocess.Popen([sys.executable, '-I', '-c', "
                "'import sys, time; time.sleep(3); open(sys.argv[1], \"w\").write(\"x\")', sys.argv[1]], "
                "creationflags=0x8 | 0x200, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, "
                "stderr=subprocess.DEVNULL)")
        self.assertEqual(0, self.python(code, mark).returncode)
        time.sleep(5)
        self.assertFalse(mark.exists())

    def test_localhost_is_closed_to_a_command_and_open_to_an_mcp_server(self) -> None:
        import http.server

        class Hello(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                self.send_response(200)
                self.end_headers()

            def log_message(self, *args) -> None:
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Hello)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        get = ("import sys, urllib.request; "
               "print(urllib.request.urlopen(f'http://127.0.0.1:{sys.argv[1]}/', timeout=5).status)")
        port = str(server.server_address[1])
        self.assertNotEqual(0, self.run_in([sys.executable, "-I", "-c", get, port]).returncode)
        self.assertEqual("200", self.run_in([sys.executable, "-I", "-c", get, port], loopback=True).stdout.strip())

    def test_the_command_line_of_system_run_works_inside(self) -> None:
        """Lo mismo que lanza ``system.run``: el intérprete del dueño, el preludio y ``muse-session`` dentro."""
        from musewin import executor_win
        root = self.data / "sessions"
        env = {**os.environ, "MUSEWIN_PYTHON": sys.executable, "MUSEWIN_SESSION_TOOL": str(container.SESSION_TOOL),
               "MUSEWIN_SESSIONS_DIR": str(root), "MUSEWIN_WATCH_TOOL": str(executor_win.WATCH_TOOL),
               "MUSEWIN_WATCHES_DIR": str(self.data / "watches"), "MUSEWIN_WATCH": "off"}
        command = "muse-session list; muse-watch list; 'hecho-' + (Get-Location).Path"
        answer = subprocess.run(
            container.wrap(["powershell.exe", *executor_win._SHELL_FLAGS, executor_win._PRELUDE + command]),
            capture_output=True, text=True, timeout=120, env=container.environment(env), cwd=str(self.project),
            creationflags=_NO_WINDOW, stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace")
        self.assertEqual(0, answer.returncode, answer.stdout + answer.stderr)
        self.assertIn("hecho-" + str(self.project), answer.stdout)
        self.assertNotIn("denied", (answer.stdout + answer.stderr).lower())

    def test_system_run_and_its_terminals_through_the_engine(self) -> None:
        """``system.run`` del motor de principio a fin: el comando, una terminal que le sobrevive y su cierre."""
        from musewin import executor_win
        # Las marcas del modo aislado no se ponen en esta prueba: aquí cierra la política del contenedor.
        for target, name, value in ((executor_win, "sessions_dir", lambda: self.data / "sessions"),
                                    (executor_win, "watches_dir", lambda: self.data / "watches"),
                                    (isolation, "wait_ready", lambda *args: True)):
            patched = mock.patch.object(target, name, value)
            patched.start()
            self.addCleanup(patched.stop)
        executor = executor_win.WindowsExecutor()
        self.addCleanup(executor.hosts.stop)

        def run(command: str) -> dict:
            return executor.system_run({"command": command, "cwd": str(self.project), "timeout_ms": 60000}, None)

        secret = self.closed / "secreto.txt"
        first = run(f"'en-' + (Get-Location).Path; Get-Content -LiteralPath '{secret}'; "
                    "muse-session start una; muse-session send una \"'dentro-' + 'terminal'\"")
        text = json.dumps(first, ensure_ascii=False)
        self.assertIn("en-" + str(self.project).replace("\\", "\\\\"), text)
        self.assertIn("dentro-terminal", text)
        self.assertNotIn("SECRETO", text)
        second = json.dumps(run("muse-session send una \"'sigue-' + 'viva'\"; muse-session stop una"),
                            ensure_ascii=False)
        self.assertIn("sigue-viva", second)
        self.assertFalse((self.data / "sessions" / "una").exists())

    def test_a_terminal_asked_from_a_command_is_started_by_the_engine_and_survives_it(self) -> None:
        root = self.data / "sessions"
        env = {**os.environ, "MUSEWIN_SESSIONS_DIR": str(root), "MUSEWIN_SHELL": "powershell.exe",
               "MUSEWIN_ENGINE_PID": str(os.getpid())}
        hosts = container.Hosts(lambda: root, lambda: {"env": container.environment(env)})
        self.addCleanup(hosts.stop)
        hosts.ensure()

        def session(*words: str) -> subprocess.CompletedProcess:
            return subprocess.run(container.wrap([sys.executable, "-I", str(container.SESSION_TOOL), *words]),
                                  capture_output=True, text=True, timeout=120, env=container.environment(env),
                                  cwd=str(self.project), creationflags=_NO_WINDOW, stdin=subprocess.DEVNULL,
                                  encoding="utf-8")

        started = session("start", "uno", "-Cwd", str(self.project))
        self.assertEqual(0, started.returncode, started.stdout + started.stderr)
        sent = session("send", "uno", "'hola-' + 'sesion'; Get-Content -LiteralPath '%s'" % (self.closed / "secreto.txt"))
        self.assertIn("hola-sesion", sent.stdout)
        self.assertNotIn("SECRETO", sent.stdout + sent.stderr)
        self.assertIn("uno", session("list").stdout)
        stopped = session("stop", "uno")
        self.assertEqual(0, stopped.returncode, stopped.stdout + stopped.stderr)
        self.assertFalse((root / "uno").exists())


if __name__ == "__main__":
    unittest.main()
