"""Las claves del dueño en variables de entorno, fuera de lo que lanza Muse cuando él lo pide."""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))     # también lanzadas desde la raíz del repo

from musewin import approvals, elevated, mcp_servers, pc_help, permissions, secret_env
from musewin.approvals import Approver, Decision, Rules
from musewin.executor_win import WindowsExecutor
from musewin.permissions import Permissions

KEYS = ["OPENAI_API_KEY", "GITHUB_TOKEN", "AWS_SECRET_ACCESS_KEY", "DB_PASSWORD", "NPM_AUTH", "GH_PAT", "MyApiKey",
        "GithubToken", "DB_PWD", "SENTRY_DSN", "GOOGLE_APPLICATION_CREDENTIALS", "SSH_KEY_PATH", "PGPASSWORD", "ssh-key"]
PLAIN = ["PATH", "PATHEXT", "GIT_CONFIG_KEY_0", "GIT_CONFIG_KEY_12", "SSH_AUTH_SOCK", "PWD", "OLDPWD",
         "PROCESSOR_IDENTIFIER", "GIT_AUTHOR_NAME", "KEYBOARD", "MONKEY", "USERNAME", "APPDATA", "PSModulePath",
         "ComSpec", "TEMP", "SESSIONNAME", "PUBLIC", "HOMEPATH", "PASSAGE", "COMPASS", "SystemRoot"]
SHAPED = ["sk-" + "a1" * 12, "ghp_" + "A1" * 15, "github_pat_" + "a_1" * 10, "xoxb-" + "1a" * 8,
          "AKIA" + "A1" * 8, "postgres://ana:clave@servidor/db", "https://u:p@ejemplo.test/x"]
UNSHAPED = ["C:\\Users\\ana", "https://ejemplo.test/a?b=c", "1", "", "sk-corto", "mailto:ana@ejemplo.test"]


def switched(on: bool):
    return mock.patch.object(secret_env, "on", lambda: on)


class RulesTest(unittest.TestCase):
    def test_a_name_that_says_key_is_a_secret_and_the_usual_ones_are_not(self) -> None:
        self.assertEqual(KEYS, [name for name in KEYS if secret_env.secret(name)])
        self.assertEqual([], [name for name in PLAIN if secret_env.secret(name)])

    def test_a_value_shaped_like_a_key_is_a_secret_whatever_its_name(self) -> None:
        self.assertEqual(SHAPED, [value for value in SHAPED if secret_env.secret("COSA", value)])
        self.assertEqual([], [value for value in UNSHAPED if secret_env.secret("COSA", value)])

    def test_off_nothing_is_removed_and_on_only_the_keys_are(self) -> None:
        env = {"PATH": "C:\\x", "DEMO_API_KEY": "k", "DATOS": "postgres://ana:clave@servidor/db", "TEMP": "C:\\t"}
        with switched(False):
            self.assertEqual(env, secret_env.clean(env))
            self.assertIsNone(secret_env.patterns())
        with switched(True):
            self.assertEqual({"PATH": "C:\\x", "TEMP": "C:\\t"}, secret_env.clean(env))
            self.assertEqual((secret_env.NAME, secret_env.VALUE), secret_env.patterns())
        self.assertEqual(["DATOS", "DEMO_API_KEY"], secret_env.hidden(env))

    def test_powershell_reads_the_two_rules_the_same_way(self) -> None:
        # El comando elevado las aplica en PowerShell (.NET): tiene que decir lo mismo que Python.
        names, values = KEYS + PLAIN, SHAPED + UNSHAPED
        quote = lambda text: "'" + text.replace("'", "''") + "'"    # noqa: E731
        script = (f"$n = {quote(secret_env.NAME)}; $v = {quote(secret_env.VALUE)}; "
                  f"(@({', '.join(map(quote, names))}) | ForEach-Object {{ [int]($_ -match $n) }}) -join ''; "
                  f"(@({', '.join(map(quote, values))}) | ForEach-Object {{ [int]($_ -cmatch $v) }}) -join ''")
        done = subprocess.run([elevated.windows_powershell(), "-NoProfile", "-NonInteractive", "-Command", script],
                              capture_output=True, text=True, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
        said = done.stdout.split()
        self.assertEqual("".join(str(int(secret_env.secret(name))) for name in names), said[0], done.stderr)
        self.assertEqual("".join(str(int(secret_env.secret("COSA", value))) for value in values), said[1])

    def test_a_command_that_names_where_windows_keeps_them_is_told_apart(self) -> None:
        reads = ["reg query HKCU\\Environment", "Get-ItemProperty HKCU:\\Environment", "gp 'HKCU:/Environment'",
                 "[Environment]::GetEnvironmentVariable('X', 'User')", "Get-CimInstance Win32_Environment",
                 "reg query \"HKLM\\SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Environment\"",
                 "[Environment]::GetEnvironmentVariables([EnvironmentVariableTarget]::User)",
                 "Get-Item Registry::HKEY_CURRENT_USER\\Environment"]
        plain = ["dir env:", "[Environment]::GetEnvironmentVariable('PATH')", "echo environment",
                 "reg query HKCU\\Software\\Cosa", "git status", "$env:PATH"]
        self.assertEqual(reads, [text for text in reads if secret_env.asks("system.run", {"command": text})])
        self.assertEqual([], [text for text in plain if secret_env.asks("system.admin", {"command": text})])
        self.assertFalse(secret_env.asks("file.read", {"command": reads[0]}))
        self.assertFalse(secret_env.asks("system.run", {"command": None}))


class SwitchTest(unittest.TestCase):
    def test_it_comes_off_and_only_goes_on_or_off(self) -> None:
        self.assertEqual(permissions.DENY, permissions.DEFAULTS[secret_env.SWITCH])
        self.assertEqual((permissions.ALLOW, permissions.DENY), permissions.MODES[secret_env.SWITCH])
        self.assertIn(secret_env.SWITCH, permissions.PROTECTS)

    def test_turning_it_off_does_not_count_if_it_could_not_be_saved(self) -> None:
        folder = Path(tempfile.mkdtemp(prefix="musewin-secrets-"))
        chosen = Permissions(folder / "permissions.json")
        self.assertTrue(chosen.set(secret_env.SWITCH, permissions.ALLOW))
        with mock.patch.object(Permissions, "_save", side_effect=OSError("disco lleno")):
            self.assertFalse(chosen.set(secret_env.SWITCH, permissions.DENY))
        self.assertEqual(permissions.ALLOW, chosen.mode(secret_env.SWITCH))

    def test_muse_is_told_and_only_while_it_is_on(self) -> None:
        self.assertIn(secret_env.TOPIC, pc_help.answer({}, pc_help.State(secrets=True))["payload"]["text"])
        self.assertNotIn(secret_env.TOPIC, pc_help.answer({}, pc_help.State())["payload"]["text"])

    def test_reading_the_stored_variables_is_always_asked(self) -> None:
        folder = Path(tempfile.mkdtemp(prefix="musewin-secrets-"))
        chosen = Permissions(folder / "permissions.json")
        chosen.set("system.run", permissions.ALLOW)
        asked = []
        approver = Approver(lambda request: asked.append(request) or Decision.ALLOW, Rules(folder / "rules.json"), chosen,
                            grave=lambda name, params: secret_env.REASON if secret_env.asks(name, params) else None)
        self.assertEqual(Decision.AUTO, approver.check("system.run", {"command": "git status"}))
        self.assertEqual(Decision.ALLOW, approver.check("system.run", {"command": "reg query HKCU\\Environment"}))
        self.assertEqual(Decision.ALLOW, approver.check("system.run", {"command": "reg query HKCU\\Environment"}))
        self.assertEqual(2, len(asked))                         # ni un «permitir siempre» lo cubre
        self.assertIsNone(asked[0].rule)
        self.assertIn(approvals._GRAVE_HINTS[secret_env.REASON], asked[0].hints)

    def test_the_service_asks_about_it_and_restarts_what_was_running(self) -> None:
        source = (Path(__file__).resolve().parents[1] / "musewin" / "service_win.py").read_text(encoding="utf-8")
        self.assertIn("secret_env.on = lambda: permissions.mode(secret_env.SWITCH) == modes.ALLOW", source)
        self.assertIn("elevated.hide = secret_env.patterns", source)
        self.assertIn("if secret_env.on() and secret_env.asks(name, params):", source)
        self.assertIn("if took and wanted == secret_env.SWITCH:\n                        hide_keys()", source)


class LaunchTest(unittest.TestCase):
    """Lo que de verdad recibe cada cosa que la app lanza para Muse."""

    def setUp(self) -> None:
        patcher = mock.patch.dict(os.environ, {"DEMO_API_KEY": "clave-de-prueba", "DEMO_PLAIN": "visible",
                                               "DEMO_DATOS": "postgres://ana:clave@servidor/db"})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.executor = WindowsExecutor()
        self.folder = Path(tempfile.mkdtemp(prefix="musewin-secrets-"))

    def test_a_command_is_born_without_them(self) -> None:
        with switched(False):
            self.assertEqual("clave-de-prueba", self.executor._child_options()["env"]["DEMO_API_KEY"])
        with switched(True):
            for isolated in (False, True):
                env = self.executor._child_options(isolated)["env"]
                self.assertNotIn("DEMO_API_KEY", env)
                self.assertNotIn("DEMO_DATOS", env)
                self.assertEqual("visible", env["DEMO_PLAIN"])
                self.assertIn("MUSEWIN_SESSION_TOOL", env)          # lo de la app, que se pone después, sigue
                self.assertTrue(env.get("PATH") or env.get("Path"))
            self.assertIn("GIT_CONFIG_KEY_0", env)                  # lo que el modo aislado le pone a git, también

    def test_a_real_command_does_not_see_them(self) -> None:
        show = "\"[$env:DEMO_API_KEY][$env:DEMO_DATOS][$env:DEMO_PLAIN]\""
        with switched(True):
            hidden = self.executor.system_run({"command": show, "cwd": str(self.folder)}, 60000)
        with switched(False):
            plain = self.executor.system_run({"command": show, "cwd": str(self.folder)}, 60000)
        self.assertIn("[][][visible]", hidden["payload"]["stdout"])
        self.assertIn("[clave-de-prueba]", plain["payload"]["stdout"])

    def test_an_mcp_server_keeps_the_keys_the_owner_gave_it_and_loses_the_rest(self) -> None:
        with switched(True):
            env = mcp_servers._environment({"SERVER_API_KEY": "la-suya"})
        self.assertEqual("la-suya", env["SERVER_API_KEY"])
        self.assertNotIn("DEMO_API_KEY", env)
        self.assertEqual("visible", env["DEMO_PLAIN"])
        with switched(False):
            self.assertEqual("clave-de-prueba", mcp_servers._environment({})["DEMO_API_KEY"])

    def test_an_administrator_command_does_not_see_them_either(self) -> None:
        # El mismo lanzamiento que en la app, sin elevar: en las pruebas nadie acepta el aviso de Windows.
        show = "\"[$env:DEMO_API_KEY][$env:DEMO_DATOS][$env:DEMO_PLAIN]\""
        with mock.patch.object(elevated, "hide", lambda: (secret_env.NAME, secret_env.VALUE)):
            hidden = elevated.run(show, str(self.folder), 60, elevated.windows_powershell(), verb="open")
        plain = elevated.run(show, str(self.folder), 60, elevated.windows_powershell(), verb="open")
        self.assertIn("[][][visible]", hidden["stdout"])
        self.assertIn("[clave-de-prueba]", plain["stdout"])


if __name__ == "__main__":
    unittest.main()
