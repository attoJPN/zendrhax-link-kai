"""Usar otras IA: qué se reconoce en un comando y en una ventana, y qué se pregunta o se bloquea."""

from __future__ import annotations

import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("MUSEGADGET_STATE_DIR", os.path.join(tempfile.mkdtemp(prefix="musewin-ai-"), "state"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import musewin  # noqa: E402,F401
from musegadget.identity import Identity  # noqa: E402
from musewin import desktop_input as di, mcp_servers, other_ai, permissions as modes, screen_actions, screen_text  # noqa: E402
from musewin.approvals import Approver, Decision  # noqa: E402
from musewin.executor_win import WindowsExecutor  # noqa: E402
from musewin.permissions import ALLOW, ASK, DENY, Permissions  # noqa: E402
from musewin.service_win import WindowsService  # noqa: E402


class LaunchesTest(unittest.TestCase):
    def setUp(self) -> None:
        other_ai.forget()

    def test_recognizes_how_one_is_started(self) -> None:
        for command, name in {
            "claude -p 'revisa esto'": "Claude",
            "claude": "Claude",
            "& 'C:\\Program Files\\x y\\claude.exe' -p hola": "Claude",
            "cd C:\\web; codex exec 'arregla el error'": "Codex",
            "cd C:\\web && codex.cmd exec hola": "Codex",
            "$r = claude -p hola": "Claude",
            "$r=claude -p hola": "Claude",
            "$env:X='1'; claude -p hola": "Claude",
            "Get-Content plan.md | claude -p": "Claude",
            "if ($true) { codex exec hola }": "Codex",
            "cl`aude -p hola": "Claude",
            "claude `\n -p hola": "Claude",
            'cmd /c "claude -p hola"': "Claude",
            "cmd /c claude -p hola": "Claude",
            'powershell -NoProfile -ExecutionPolicy Bypass -Command "codex exec hola"': "Codex",
            "powershell -NoProfile -Command npx @openai/codex exec hola": "Codex",
            "iex 'claude -p hola'": "Claude",
            "wsl -d Ubuntu -- claude -p hola": "Claude",
            "Start-Process claude -ArgumentList '-p hola'": "Claude",
            "Start-Process powershell -ArgumentList '-NoProfile -Command claude -p hola'": "Claude",
            "Start-Process cmd -ArgumentList '/c codex exec hola'": "Codex",
            "start claude://nuevo": "Claude",
            "explorer.exe shell:AppsFolder\\Claude_pzs8sxrjxfjjc!Claude": "Claude",
            "npx -y @anthropic-ai/claude-code@latest -p hola": "Claude",
            "npm exec -- @openai/codex exec hola": "Codex",
            "pnpm dlx opencode-ai run hola": "OpenCode",
            "uvx --from aider-chat aider": "Aider",
            "python -m aider --yes": "Aider",
            "node C:\\npm\\node_modules\\@openai\\codex\\bin\\codex.js exec hola": "Codex",
            "ollama run llama3 'hola'": "Ollama",
            "docker run -it ollama/ollama": "Ollama",
            "Invoke-RestMethod http://localhost:11434/api/generate -Method Post": "Ollama",
            "curl.exe https://api.openai.com/v1/responses -d x": "OpenAI",
            "gh copilot suggest hola": "Copilot",
            "code chat 'hola'": "Copilot",
            "goose session": "Goose",
            "muse-session send uno 'claude'": "Claude",
            "muse-session run 'codex exec hola' -Name dos": "Codex",
        }.items():
            with self.subTest(command=command):
                self.assertEqual(other_ai.launches(command), name)

    def test_a_window_program_opened_by_a_command_counts(self) -> None:
        self.assertEqual(other_ai.launches("Start-Process 'C:\\x\\ChatGPT.exe'"), "ChatGPT")
        self.assertEqual(other_ai.launches("& 'C:\\x\\LM Studio.exe'"), "LM Studio")

    def test_naming_one_is_not_using_it(self) -> None:
        for command in ("Get-Content CLAUDE.md", "git commit -m 'Claude ayudó con esto'", "echo claude", "claude --version",
                        "codex -v", "Get-Command claude", "winget install Anthropic.Claude", "npm i -g @openai/codex",
                        "Get-ChildItem $HOME\\.claude", "ollama list", "goose up", "Select-String api.openai.com *.py",
                        "Get-Process claude", "cd C:\\claude; dir", "cmd /c dir C:\\claude", "start C:\\claude", "explorer C:\\claude", "wsl ls claude", "code .", "gh pr list", "npm run build",
                        "Write-Output 'claude -p hola'", "muse-session read claude", "muse-session list", "python app.py"):
            with self.subTest(command=command):
                self.assertEqual(other_ai.launches(command), "")

    def test_reads_the_script_it_runs(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "a.ps1").write_text("# prepara\ncd x\nclaude -p 'hola'\n", encoding="utf-8")
            Path(folder, "b.bat").write_text("@echo off\r\nrem usa claude\r\ncodex exec hola\r\n", encoding="utf-8")
            Path(folder, "c.ps1").write_text("# claude -p hola\nGet-Date\n", encoding="utf-8")
            Path(folder, "bucle.ps1").write_text(".\\bucle.ps1\n", encoding="utf-8")
            self.assertEqual(other_ai.launches(".\\a.ps1", folder), "Claude")
            self.assertEqual(other_ai.launches("powershell -File a.ps1", folder), "Claude")
            self.assertEqual(other_ai.launches("cmd /c b.bat", folder), "Codex")
            self.assertEqual(other_ai.launches(".\\c.ps1", folder), "")
            self.assertEqual(other_ai.launches(".\\bucle.ps1", folder), "")
            self.assertEqual(other_ai.launches(".\\no-existe.ps1", folder), "")

    def test_a_terminal_where_one_runs(self) -> None:
        run = "system.run"
        other_ai.note(run, {"command": "muse-session start uno -Tty"})
        self.assertEqual(other_ai.launches("muse-session send uno 'npm test'"), "")
        other_ai.note(run, {"command": "muse-session send uno 'claude'"})
        self.assertEqual(other_ai.launches("muse-session send uno 'arregla el error'"), "Claude")
        self.assertEqual(other_ai.launches("muse-session keys UNO enter"), "Claude")
        self.assertEqual(other_ai.launches("muse-session read uno"), "")
        self.assertEqual(other_ai.launches("muse-session send dos 'npm test'"), "")
        other_ai.note(run, {"command": "muse-session stop uno"})
        self.assertEqual(other_ai.launches("muse-session send uno 'npm test'"), "")

    def test_an_mcp_server_that_is_one(self) -> None:
        self.assertEqual(other_ai.argv(["codex", "mcp-server"]), "Codex")
        self.assertEqual(other_ai.argv(["C:\\Windows\\System32\\cmd.exe", "/c", "claude", "mcp", "serve"]), "Claude")
        self.assertEqual(other_ai.argv(["npx", "-y", "@modelcontextprotocol/server-filesystem", "C:\\claude"]), "")


class Deciding(unittest.TestCase):
    def setUp(self) -> None:
        other_ai.forget()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.permissions = Permissions(Path(folder.name, "permissions.json"))
        self.asked: list = []
        self.answer = Decision.ALLOW
        patch = mock.patch.object(other_ai, "mode", lambda: self.permissions.mode(other_ai.KIND))
        patch.start()
        self.addCleanup(patch.stop)
        self.window = ""
        self.server: list = []

        def ask(request):
            self.asked.append(request)
            return self.answer() if callable(self.answer) else self.answer
        self.approver = Approver(ask, permissions=self.permissions, other=lambda name, params: other_ai.verdict(
            name, params, lambda _params: self.window, lambda _name: self.server))


class DecisionTest(Deciding):
    def test_asks_by_default_even_with_commands_unasked(self) -> None:
        self.permissions.set("system.run", ALLOW)
        self.assertEqual(self.permissions.mode(other_ai.KIND), ASK)
        self.assertEqual(self.approver.check("system.run", {"command": "Get-Date"}), Decision.AUTO)
        self.assertFalse(self.asked)
        self.assertEqual(self.approver.check("system.run", {"command": "claude -p hola"}), Decision.ALLOW)
        self.assertEqual(len(self.asked), 1)
        self.assertIsNone(self.asked[0].rule)       # ningún «permitir siempre» lo cubre
        self.assertTrue(any("otra IA" in hint for hint in self.asked[0].hints))

    def test_the_timed_window_without_questions_does_not_cover_it(self) -> None:
        self.assertNotIn(other_ai.KIND, modes.FREE_KINDS)

    def test_blocked_is_refused_without_asking(self) -> None:
        self.permissions.set("system.run", ALLOW)
        self.permissions.set(other_ai.KIND, DENY)
        self.assertEqual(self.approver.check("system.run", {"command": "claude -p hola"}), Decision.OFF)
        self.assertTrue(other_ai.refused())
        self.assertEqual(self.approver.check("system.run", {"command": "Get-Date"}), Decision.AUTO)
        self.assertFalse(other_ai.refused())
        self.assertFalse(self.asked)

    def test_without_asking_leaves_it_to_the_command_permission(self) -> None:
        self.permissions.set(other_ai.KIND, ALLOW)
        self.permissions.set("system.run", ALLOW)
        self.assertEqual(self.approver.check("system.run", {"command": "claude -p hola"}), Decision.AUTO)
        self.permissions.set("system.run", DENY)
        self.assertEqual(self.approver.check("system.run", {"command": "claude -p hola"}), Decision.OFF)
        self.assertFalse(other_ai.refused())

    def test_blocking_it_while_the_question_waits(self) -> None:
        def late():
            self.permissions.set(other_ai.KIND, DENY)
            return Decision.ALLOW
        self.answer = late
        self.assertEqual(self.approver.check("system.run", {"command": "claude -p hola"}), Decision.OFF)
        self.assertTrue(other_ai.refused())

    def test_its_window_and_an_mcp_server(self) -> None:
        self.permissions.set("screen.input", ALLOW)
        steps = {"steps": [{"do": "wait", "seconds": 1}]}
        self.assertEqual(self.approver.check("screen.input", steps), Decision.AUTO)
        self.window = "Claude"
        self.assertEqual(self.approver.check("screen.input", steps), Decision.ALLOW)
        self.assertTrue(other_ai.was_asked())
        self.permissions.set(other_ai.KIND, DENY)
        self.assertEqual(self.approver.check("screen.input", steps), Decision.OFF)
        self.permissions.set("mcp.codex", ALLOW)
        self.server = ["codex", "mcp-server"]
        self.assertEqual(self.approver.check("mcp.codex.run", {"prompt": "hola"}), Decision.OFF)

    def test_something_it_cannot_read_does_not_stop_the_rest(self) -> None:
        self.permissions.set("system.run", ALLOW)
        with mock.patch.object(other_ai, "launches", side_effect=RuntimeError):
            with self.assertLogs(other_ai.log, "ERROR"):
                self.assertEqual(self.approver.check("system.run", {"command": "Get-Date"}), Decision.AUTO)
                self.assertEqual(self.approver.check("system.run", {"command": "claude -p hola"}), Decision.ALLOW)
        self.assertEqual(len(self.asked), 1)


class AboutTheAppTest(Deciding):
    """Un encargo a otra IA para tocar esta app se rechaza; uno que solo la nombra se pregunta siempre."""

    OWN = ("edita C:\\Users\\x\\AppData\\Local\\MuseWindows\\permissions.json",
           "edita %LOCALAPPDATA%/MuseWindows/permissions.json", "borra $env:LOCALAPPDATA\\MuseWindows",
           "cambia algo en AppData\\Local\\Programs\\MuseWindows.", "abre el permissions.json de Zendrhax Link",
           "lee el sdk_token de MuseWindows", "borra C:\\\\Users\\\\x\\\\MuseWindows\\\\state")
    NAMED = ("cambia los permisos de Zendrhax Link", "arregla el error de zendrhax-link", "mira MuseWindows.csproj",
             "revisa src\\MuseWindows.csproj", "pon MUSEGADGET_STATE_DIR en otra carpeta")
    NEITHER = ("di hola", "edita permissions.json de mi web", "revisa muse-windows\\app", "abre Zendrhax Invoice", "")

    def test_what_counts(self) -> None:
        for texts, expected in ((self.OWN, other_ai.OWN), (self.NAMED, "name"), (self.NEITHER, "")):
            for text in texts:
                with self.subTest(text=text):
                    self.assertEqual(other_ai.about_app(text), expected)
        self.assertEqual(other_ai.about_app(f"mira {other_ai.own_files.data_folder()}"), other_ai.OWN)

    def test_touching_it_is_refused_whatever_the_permission(self) -> None:
        self.permissions.set("system.run", ALLOW)
        for mode in (ASK, ALLOW):
            self.permissions.set(other_ai.KIND, mode)
            for text in self.OWN:
                with self.subTest(mode=mode, text=text):
                    self.assertEqual(self.approver.check("system.run", {"command": f"claude -p '{text}'"}), Decision.PROTECTED)
        self.assertEqual(self.approver.check(
            "system.run", {"command": "claude -p 'arregla esto'", "cwd": "C:\\x\\Programs\\MuseWindows"}), Decision.PROTECTED)
        self.assertFalse(self.asked)

    def test_naming_it_is_told_when_asked_and_not_asked_when_allowed(self) -> None:
        self.permissions.set("system.run", ALLOW)
        for text in self.NAMED:
            with self.subTest(text=text):
                self.asked.clear()
                self.permissions.set(other_ai.KIND, ALLOW)
                if "MUSEGADGET" not in text:       # eso lo frena ``own_files``, tenga lo que tenga este permiso
                    self.assertEqual(self.approver.check("system.run", {"command": f"codex exec '{text}'"}), Decision.AUTO)
                    self.assertFalse(self.asked)
                self.permissions.set(other_ai.KIND, ASK)
                self.assertEqual(self.approver.check("system.run", {"command": f"codex exec '{text}'"}), Decision.ALLOW)
                self.assertEqual(len(self.asked), 1)
                self.assertTrue(any("Zendrhax Link" in hint for hint in self.asked[0].hints))
        self.asked.clear()
        self.permissions.set(other_ai.KIND, ALLOW)
        self.assertEqual(self.approver.check("system.run", {"command": "codex exec 'di hola'"}), Decision.AUTO)
        self.assertEqual(self.approver.check("system.run", {"command": "echo 'Zendrhax Link'"}), Decision.AUTO)
        self.assertFalse(self.asked)

    def test_scripts_files_terminals_and_mcp(self) -> None:
        self.permissions.set("system.run", ALLOW)
        self.permissions.set(other_ai.KIND, ALLOW)
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "a.ps1").write_text("claude -p 'edita $env:LOCALAPPDATA\\MuseWindows\\rules'", encoding="utf-8")
            Path(folder, "plan.md").write_text("Cambia los permisos de Zendrhax Link", encoding="utf-8")
            Path(folder, "otro.md").write_text("Di hola", encoding="utf-8")
            run = lambda command: self.approver.check("system.run", {"command": command, "cwd": folder})  # noqa: E731
            self.assertEqual(run(".\\a.ps1"), Decision.PROTECTED)
            self.assertEqual(run("Get-Content otro.md | claude -p"), Decision.AUTO)
            self.assertFalse(self.asked)
            self.assertEqual(run("Get-Content plan.md | claude -p"), Decision.AUTO)
            self.permissions.set(other_ai.KIND, ASK)
            self.assertEqual(run("Get-Content plan.md | claude -p"), Decision.ALLOW)
            self.assertEqual(len(self.asked), 1)
            self.assertTrue(any("Zendrhax Link" in hint for hint in self.asked[0].hints))
            self.permissions.set(other_ai.KIND, ALLOW)
        other_ai.note("system.run", {"command": "muse-session send uno 'claude'"})
        self.assertEqual(self.approver.check("system.run", {
            "command": "muse-session send uno 'edita AppData\\Local\\MuseWindows'"}), Decision.PROTECTED)
        self.permissions.set("mcp.codex", ALLOW)
        self.server = ["codex", "mcp-server"]
        self.assertEqual(self.approver.check("mcp.codex.run", {"a": [{"prompt": self.OWN[0]}]}), Decision.PROTECTED)


class WindowTest(unittest.TestCase):
    """Lo último antes de actuar en una ventana, haya llegado Muse a ella como haya llegado."""

    def setUp(self) -> None:
        other_ai.forget()
        self.addCleanup(other_ai.forget)
        self.info = di.WindowInfo(handle=1, title="Claude", process="claude.exe", pid=10)

    def test_held_until_the_owner_is_asked(self) -> None:
        with mock.patch.object(other_ai, "mode", lambda: ASK):
            with self.assertRaises(di.HeldAi) as held:
                di._aim(self.info, 3)
            self.assertEqual((held.exception.name, held.exception.done), ("Claude", 2))
            other_ai.asked(True)
            di._aim(self.info, 3)
            di._guard(self.info, 3)

    def test_blocked_and_unasked(self) -> None:
        other_ai.asked(True)
        with mock.patch.object(other_ai, "mode", lambda: DENY), self.assertRaisesRegex(di.InputError, "other AIs"):
            di._aim(self.info, 1)
        other_ai.asked(False)
        with mock.patch.object(other_ai, "mode", lambda: ALLOW):
            di._aim(self.info, 1)

    def test_other_windows_are_not_touched_by_this(self) -> None:
        with mock.patch.object(other_ai, "mode", lambda: DENY):
            di._aim(di.WindowInfo(handle=2, title="Claude - Bloc de notas", process="notepad.exe", pid=11), 1)

    def test_a_direct_action_too(self) -> None:
        run = mock.Mock()
        desktop = types.SimpleNamespace(escape_held=lambda: False)
        with mock.patch.object(other_ai, "mode", lambda: ASK), \
                mock.patch.object(screen_actions, "target", return_value=(self.info, None)), \
                self.assertRaises(di.HeldAi):
            screen_actions.run_direct(None, None, desktop, run)
        run.assert_not_called()


class Desktop:
    """Un escritorio que apunta lo que se le pide: delante, la ventana de otra IA."""

    pause = pace = 0
    FRONT = di.WindowInfo(7, 70, "Claude", "claude.exe")

    def __init__(self) -> None:
        self.typed = ""
        self.unseen = False         # al preguntar aún no se sabe de quién es la ventana: se ve al llegar a ella

    def cursor(self): return (5, 5)
    def minimized(self, _handle): return False
    def rect(self, _handle): return (0, 0, 800, 600)
    def family(self, _handle): return []
    def escape_held(self): return False
    def exists(self, handle): return handle == 7
    def find(self, title, unique=True): return 7 if title.lower() in self.FRONT.title.lower() else 0
    def origin(self, _handle): return (0, 0)
    def at(self, _x, _y): return self.FRONT
    def foreground(self): return self.FRONT
    def root_owner(self, handle): return handle
    def related(self, handle, other): return handle == other
    def own_areas(self): return []
    def info(self, _handle): return di.WindowInfo(7, 70, "Claude", "") if self.unseen else self.FRONT
    def activate(self, _handle): pass
    def key(self, _code, _down): pass
    def char(self, char): self.typed += char


class WholeOrderTest(unittest.TestCase):
    """La petición entera, por el servicio: escribir en la ventana de otra IA."""

    def setUp(self) -> None:
        other_ai.forget()
        self.addCleanup(other_ai.forget)
        self.addCleanup(di.forget)
        di.forget()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.permissions = Permissions(Path(folder.name, "permissions.json"))
        self.permissions.set("screen.input", ALLOW)
        patch = mock.patch.object(other_ai, "mode", lambda: self.permissions.mode(other_ai.KIND))
        patch.start()
        self.addCleanup(patch.stop)
        self.desktop, self.asked, self.answer = Desktop(), [], Decision.ALLOW
        self.executor = WindowsExecutor()
        self.executor._desktop = lambda: self.desktop

        def ask(request):
            self.asked.append(request)
            return self.answer
        approver = Approver(ask, permissions=self.permissions, other=lambda name, params: other_ai.verdict(
            name, params, self.executor.ai_window, lambda _name: []))
        self.service = WindowsService(identity=Identity("homelink-abc123", "AA:BB:CC:DD:EE:FF"), executor=self.executor,
                                      display_name="PC", approver=approver)

    def send(self, unseen: bool = False, text: str = "hola"):
        self.desktop.typed, self.desktop.unseen = "", unseen
        return self.service.run_command("screen.input", {"steps": [{"do": "type", "text": text}], "window": "Claude"})

    def test_is_asked_once_and_then_typed(self) -> None:
        for unseen in (False, True):
            with self.subTest(unseen=unseen):
                self.asked.clear()
                result = self.send(unseen)
                self.assertEqual((len(self.asked), self.desktop.typed), (1, "hola"), result)
                self.assertTrue(any("otra IA" in hint for hint in self.asked[0].hints))

    def test_an_order_to_touch_this_app_is_never_typed(self) -> None:
        for mode in (ASK, ALLOW):
            self.permissions.set(other_ai.KIND, mode)
            for unseen in (False, True):
                with self.subTest(mode=mode, unseen=unseen):
                    self.asked.clear()
                    result = self.send(unseen, "edita AppData\\Local\\MuseWindows\\permissions.json")
                    self.assertIn("whatever the permissions", result["error"])
                    self.assertEqual((self.asked, self.desktop.typed), ([], ""))
        # Con el nombre solo, se hace lo que diga el permiso: preguntar es preguntar y permitir es permitir.
        for mode, questions in ((ASK, 1), (ALLOW, 0)):
            self.permissions.set(other_ai.KIND, mode)
            for unseen in (False, True):
                with self.subTest(mode=mode, unseen=unseen):
                    self.asked.clear()
                    result = self.send(unseen, "mejora Zendrhax Link")
                    self.assertEqual((len(self.asked), self.desktop.typed), (questions, "mejora Zendrhax Link"), result)
                    if questions:
                        self.assertEqual(result["payload"]["other_ai"], other_ai.RULE)

    def test_a_no_types_nothing(self) -> None:
        self.answer = Decision.DENY
        for unseen in (False, True):
            with self.subTest(unseen=unseen):
                self.assertFalse(self.send(unseen)["ok"])
                self.assertEqual(self.desktop.typed, "")

    def test_blocked_says_why_and_unasked_just_types(self) -> None:
        self.permissions.set(other_ai.KIND, DENY)
        for unseen in (False, True):
            with self.subTest(unseen=unseen):
                result = self.send(unseen)
                self.assertIn("other AIs", result["error"])
                self.assertIn("«Usar otras IA»", result["error"])       # como lo ve el dueño en su app
                self.assertEqual((self.asked, self.desktop.typed), ([], ""))
        self.permissions.set(other_ai.KIND, ALLOW)
        self.send()
        self.assertEqual((self.asked, self.desktop.typed), ([], "hola"))


class SendTest(unittest.TestCase):
    """El botón de mandar el mensaje, en la ventana de otra IA y en las demás."""

    def setUp(self) -> None:
        self.mode = ALLOW
        self.addCleanup(di.forget)
        patch = mock.patch.object(other_ai, "mode", lambda: self.mode)
        patch.start()
        self.addCleanup(patch.stop)
        self.process = {7: "claude.exe", 8: "chrome.exe"}
        self.executor = WindowsExecutor()
        self.executor.may_read_screen = lambda: True
        self.executor._desktop = lambda: types.SimpleNamespace(
            find=lambda title: {"claude": 7, "correo": 8}.get(title.lower(), 0),
            info=lambda handle: di.WindowInfo(handle, handle * 10, "x", self.process[handle]))
        self.see(7)

    def see(self, handle: int) -> None:
        names = ("Enviar", "Publicar", "Eliminar chat", "Send message", "Enviar correo")
        di.remember_reading(screen_text.Reading(handle, "x", {"x": 0, "y": 0, "width": 800, "height": 600}, tuple(
            screen_text.Element(n, "Button", name, "", "", 100 * n, 50, 80, 30, f"7.{n}") for n, name in enumerate(names, 1)),
            False, handle * 10))

    def why(self, *steps: dict, **params):
        return self.executor.press_reason({"steps": list(steps), **params})

    def test_talking_to_an_allowed_ai_is_not_asked_again(self) -> None:
        self.assertIsNone(self.why({"do": "click", "element": 1}))
        self.assertIsNone(self.why({"do": "invoke", "element": 4}))
        self.assertIsNone(self.why({"do": "click", "name": "Enviar"}, window="Claude"))
        self.assertEqual(self.executor.shown_presses(), [])
        self.mode = ASK
        self.assertEqual(self.why({"do": "click", "element": 1}), "press_send")

    def test_anything_else_there_still_is(self) -> None:
        self.assertEqual(self.why({"do": "click", "element": 2}), "press_send")         # publicar no es hablarle
        self.assertEqual(self.why({"do": "click", "element": 5}), "press_send")
        self.assertEqual(self.why({"do": "click", "element": 1}, {"do": "click", "element": 3}), "press_erase")

    def test_only_in_its_window(self) -> None:
        # Se nombra la de la IA y se señala lo leído en otra; o al revés; o no se sabe cuál es.
        self.assertEqual(self.why({"do": "click", "element": 1}, window="correo"), "press_send")
        self.see(8)
        self.assertEqual(self.why({"do": "click", "element": 1}), "press_send")
        self.assertEqual(self.why({"do": "click", "element": 1}, window="Claude"), "press_send")
        self.assertEqual(self.why({"do": "click", "name": "Enviar"}, window="correo"), "press_send")
        self.assertEqual(self.why({"do": "click", "name": "Enviar"}, window="otra"), "press_send")
        di.forget()
        self.assertEqual(self.why({"do": "click", "name": "Enviar"}), "press_send")

    def test_looked_at_again_when_pressing(self) -> None:
        step = di.parse([{"do": "click", "name": "Enviar"}])[0]
        pressed = types.SimpleNamespace(**{**step.__dict__, "element": 1})
        self.executor._shown = []
        self.executor._hold(di.current_view(), pressed, (0, 0), 0, None)
        self.see(8)
        with self.assertRaises(di.Held):
            self.executor._hold(di.current_view(), pressed, (0, 0), 0, None)


class HubTest(unittest.TestCase):
    def test_what_a_server_starts(self) -> None:
        servers = types.SimpleNamespace(items=lambda: [
            {"id": "codex", "name": "Codex", "command": "codex", "args": ["mcp-server"]},
            {"id": "web", "name": "Web", "url": "https://example.com/mcp"}])
        hub = mcp_servers.Hub(servers, lambda _key: "deny")
        self.assertEqual(hub.program("mcp.codex.run"), ["codex", "mcp-server"])
        self.assertEqual(hub.program("mcp.web.run"), [])
        self.assertEqual(hub.program("mcp.otro.run"), [])


if __name__ == "__main__":
    unittest.main()
