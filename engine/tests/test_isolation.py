"""El modo aislado, probado de verdad con Windows en carpetas temporales: las marcas y un comando aislado."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from musewin import exclusions, folder_lock, isolated_launch, isolation, vaults

_READ = "import sys; sys.stdout.write(open(sys.argv[1], encoding='utf-8').read())"
_WRITE = "import sys; open(sys.argv[1], 'w', encoding='utf-8').write('x')"


class IsolatedMode(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="zl-aislado-"))
        self.data, self.closed, self.project, self.normal = (self.root / name for name in
                                                             ("datos", "cerrada", "proyecto", "normal"))
        for folder in (self.data, self.closed / "dentro", self.project, self.normal):
            folder.mkdir(parents=True)
        (self.closed / "secreto.txt").write_text("SECRETO", encoding="utf-8")
        (self.closed / "dentro" / "hondo.txt").write_text("HONDO", encoding="utf-8")
        (self.data / "permissions.json").write_text("AJUSTES", encoding="utf-8")
        self.saved = {isolation.KEY: isolation.ON, folder_lock.PREFIX + str(self.closed): folder_lock.SHUT}
        self.projects = [{"path": str(self.project), "access": "general"}]
        if isolation.set_label(self.normal, isolation.PLAIN):
            self.skipTest("this drive does not take Windows integrity labels")
        isolation.set_label(self.normal, "S:")
        # Lo temporal de los comandos aislados, en la prueba, dentro de su carpeta (de verdad va a LocalLow).
        self.work = self.root / "trabajo"
        self.work.mkdir()
        isolation.set_label(self.work, isolation.OPEN)
        patched = mock.patch.object(isolation, "work_folder", lambda: self.work)
        patched.start()
        self.addCleanup(patched.stop)
        # Las apps excluidas de la prueba: nunca las de verdad de este PC.
        self.app = self.root / "app-excluida"
        (self.app / "perfil").mkdir(parents=True)
        (self.app / "perfil" / "chats.db").write_text("CHATS", encoding="utf-8")
        self.apps: list[str] = [str(self.app)]
        self.real_app_folders = isolation._app_folders
        apps = mock.patch.object(isolation, "_app_folders", lambda saved: list(self.apps))
        apps.start()
        self.addCleanup(apps.stop)

    def tearDown(self) -> None:
        isolation.clear(self.data)
        shutil.rmtree(self.root, ignore_errors=True)

    def sync(self, saved: dict | None = None, projects: list | None = None) -> dict:
        return isolation.sync(self.saved if saved is None else saved,
                              self.projects if projects is None else projects, self.data)

    def other_low(self, path: Path) -> subprocess.CompletedProcess:
        """Lee ``path`` desde un proceso de nivel Bajo sin la barrera: como los procesos propios de otra app."""
        launch = ("import sys; sys.path.insert(0, sys.argv[1]); import isolated_launch as launcher; "
                  "launcher.RESTRICT = False; launcher.main(sys.argv[2:])")
        return subprocess.run([sys.executable, "-I", "-S", "-c", launch, str(Path(isolated_launch.__file__).parent),
                               sys.executable, "-I", "-c", _READ, str(path)], capture_output=True, text=True,
                              timeout=120, creationflags=subprocess.CREATE_NO_WINDOW)

    def low(self, code: str, path: Path) -> subprocess.CompletedProcess:
        """Ejecuta ``code`` en un Python aislado, como un comando de Muse."""
        return subprocess.run(isolation.wrap([sys.executable, "-I", "-c", code, str(path)]), capture_output=True,
                              text=True, timeout=120, env=isolation.environment(dict(os.environ)),
                              creationflags=subprocess.CREATE_NO_WINDOW)

    # --- qué se marca ---

    def test_nothing_is_marked_while_it_is_off(self) -> None:
        self.assertEqual({}, isolation.plan({**self.saved, isolation.KEY: "deny"}, self.projects, self.data))

    def test_plan_closes_what_the_owner_closed_and_opens_their_projects(self) -> None:
        wanted = isolation.plan(self.saved, self.projects, self.data)
        key = isolation._key
        self.assertEqual("closed", wanted[key(str(self.closed))])
        self.assertEqual("open", wanted[key(str(self.project))])
        self.assertEqual("closed", wanted[key(str(self.data))])
        self.assertEqual("open", wanted[key(str(self.data / "sessions"))])
        self.assertEqual("plain", wanted[key(str(self.data / "WebView2"))])

    def test_a_read_only_or_closed_project_is_not_opened(self) -> None:
        projects = [{"path": str(self.project), "access": "read"}, {"path": str(self.normal), "access": "closed"}]
        wanted = isolation.plan(self.saved, projects, self.data)
        self.assertNotIn(isolation._key(str(self.project)), wanted)
        self.assertEqual("closed", wanted[isolation._key(str(self.normal))])

    def test_a_project_inside_a_closed_folder_stays_closed(self) -> None:
        inner = [{"path": str(self.closed / "dentro"), "access": "free"}]
        self.assertNotIn(isolation._key(str(self.closed / "dentro")), isolation.plan(self.saved, inner, self.data))

    def test_the_personal_folders_are_closed_with_their_switch(self) -> None:
        with mock.patch.object(folder_lock, "personal", lambda: [str(self.normal)]):
            wanted = isolation.plan({**self.saved, folder_lock.PERSONAL: folder_lock.ON}, [], self.data)
        self.assertEqual("closed", wanted[isolation._key(str(self.normal))])

    def test_writing_outside_the_open_folders_is_noticed(self) -> None:
        self.assertFalse(isolation.outside(str(self.project / "a" / "b.txt"), self.projects, self.saved))
        self.assertTrue(isolation.outside(str(self.normal / "b.txt"), self.projects, self.saved))
        self.assertTrue(isolation.outside(str(self.closed / "b.txt"), self.projects, self.saved))

    def test_only_the_own_part_of_a_label_is_kept_to_restore_it(self) -> None:
        self.assertEqual("S:(ML;OICI;NW;;;LW)", isolation._own("S:AI(ML;OICI;NW;;;LW)"))
        self.assertEqual("", isolation._own("S:AI(ML;OICIID;NWNRNX;;;ME)"))
        self.assertEqual("", isolation._own(""))

    # --- con Windows de verdad ---

    def test_an_isolated_command_cannot_read_a_closed_folder(self) -> None:
        state = self.sync()
        self.assertIn(isolation._key(str(self.closed)), state["closed"])
        self.assertEqual([], state["failed"])
        for path in (self.closed / "secreto.txt", self.closed / "dentro" / "hondo.txt", self.data / "permissions.json"):
            answer = self.low(_READ, path)
            self.assertNotEqual(0, answer.returncode, path)
            self.assertNotIn("SECRETO", answer.stdout + answer.stderr)
            self.assertNotIn("AJUSTES", answer.stdout)
        self.assertEqual("SECRETO", (self.closed / "secreto.txt").read_text(encoding="utf-8"))    # el dueño, sí

    def test_an_isolated_command_reads_the_rest_and_writes_only_where_opened(self) -> None:
        (self.normal / "nota.txt").write_text("NORMAL", encoding="utf-8")
        self.sync()
        self.assertEqual("NORMAL", self.low(_READ, self.normal / "nota.txt").stdout)
        self.assertEqual(0, self.low(_WRITE, self.project / "nuevo.txt").returncode)
        self.assertTrue((self.project / "nuevo.txt").is_file())
        self.assertNotEqual(0, self.low(_WRITE, self.normal / "nuevo.txt").returncode)
        self.assertFalse((self.normal / "nuevo.txt").exists())
        self.assertNotEqual(0, self.low(_WRITE, self.closed / "nuevo.txt").returncode)
        temporary = self.low("import os, sys, tempfile; f = tempfile.NamedTemporaryFile(delete=False); f.close(); "
                             "sys.stdout.write(f.name)", self.normal)
        self.assertEqual(0, temporary.returncode, temporary.stderr)
        self.assertTrue(isolation._inside(temporary.stdout, [str(self.work)]))

    def test_an_isolated_command_cannot_remove_the_mark(self) -> None:
        self.sync()
        answer = subprocess.run(isolation.wrap(["icacls", str(self.closed), "/setintegritylevel", "(OI)(CI)low"]),
                                capture_output=True, text=True, timeout=120, creationflags=subprocess.CREATE_NO_WINDOW)
        self.assertNotEqual(0, answer.returncode)
        self.assertTrue(isolation.sealed(self.closed / "secreto.txt"))

    def test_a_file_moved_in_later_gets_the_mark(self) -> None:
        self.sync()
        moved = self.normal / "movido.txt"
        moved.write_text("MOVIDO", encoding="utf-8")
        target = self.closed / "movido.txt"
        os.rename(moved, target)
        deadline = time.monotonic() + 10
        while not isolation.sealed(target) and time.monotonic() < deadline:
            time.sleep(0.1)
        self.assertTrue(isolation.sealed(target))
        self.assertNotIn("MOVIDO", self.low(_READ, target).stdout)

    def test_a_folder_moved_in_while_the_engine_was_off_is_marked_at_the_next_pass(self) -> None:
        self.sync()
        isolation._watch([], set(), self.data)      # el motor, apagado: nadie vigila
        (self.normal / "caja").mkdir()
        (self.normal / "caja" / "x.txt").write_text("CAJA", encoding="utf-8")
        os.rename(self.normal / "caja", self.closed / "caja")
        self.assertFalse(isolation.sealed(self.closed / "caja" / "x.txt"))
        self.sync()         # con el motor en marcha no se repasa otra vez: recorrer la carpeta entera es caro
        self.assertFalse(isolation.sealed(self.closed / "caja" / "x.txt"))
        isolation._passed.clear()       # el motor arranca de nuevo
        self.sync()
        self.assertTrue(isolation.sealed(self.closed / "caja" / "x.txt"))

    def test_turning_it_off_takes_every_mark_away(self) -> None:
        self.sync()
        state = self.sync({**self.saved, isolation.KEY: "deny"})
        self.assertFalse(state["on"])
        self.assertEqual("", isolation.label(self.closed))
        self.assertEqual("", isolation.label(self.closed / "secreto.txt"))
        self.assertEqual("", isolation.label(self.project))
        self.assertFalse((self.data / isolation.STATE_FILE).exists())
        self.assertEqual("SECRETO", self.low(_READ, self.closed / "secreto.txt").stdout)

    def test_reopening_a_folder_takes_its_mark_away(self) -> None:
        self.sync()
        self.sync({isolation.KEY: isolation.ON})
        self.assertEqual("", isolation.label(self.closed / "secreto.txt"))
        self.assertTrue(isolation.sealed(self.data / "permissions.json"))

    def test_a_label_the_folder_already_had_comes_back(self) -> None:
        self.assertEqual(0, isolation.set_label(self.closed, isolation.OPEN))
        self.sync()
        self.assertTrue(isolation.sealed(self.closed))
        isolation.clear(self.data)
        self.assertIn(";LW)", isolation.label(self.closed) or "")

    # --- la barrera de las apps excluidas ---

    def test_the_folders_of_excluded_apps_get_the_barrier_not_the_mark(self) -> None:
        wanted = isolation.plan(self.saved, self.projects, self.data)
        self.assertEqual("barred", wanted[isolation._key(str(self.app))])
        self.apps = [str(self.closed), str(self.project)]       # lo que ya lleva otra marca del dueño se queda con ella
        wanted = isolation.plan(self.saved, self.projects, self.data)
        self.assertEqual("closed", wanted[isolation._key(str(self.closed))])
        self.assertEqual("open", wanted[isolation._key(str(self.project))])

    def test_which_folders_are_those(self) -> None:
        with mock.patch.object(exclusions, "folders", lambda names: (Path("C:/a/whatsapp"),) if names else ()), \
                mock.patch.object(vaults, "folders", lambda: [Path("C:/a/Bitwarden")]):
            found = self.real_app_folders({"block.whatsapp.exe": "deny", "block.otra.exe": "allow"})
            self.assertEqual([str(Path("C:/a/whatsapp")), str(Path("C:/a/Bitwarden"))], found)
            self.assertEqual([], self.real_app_folders({vaults.SWITCH: "deny"}))    # sin apps y con el bloqueo quitado

    def test_an_isolated_command_cannot_read_an_excluded_apps_folder_and_the_app_still_can(self) -> None:
        state = self.sync()
        self.assertEqual([isolation._key(str(self.app))], state["barred"])
        secret = self.app / "perfil" / "chats.db"
        self.assertTrue(isolation.barred(secret))
        self.assertFalse(isolation.sealed(secret))              # sin la marca que dejaría fuera a la propia app
        denied = self.low(_READ, secret)
        self.assertNotEqual(0, denied.returncode)
        self.assertNotIn("CHATS", denied.stdout)
        self.assertEqual("CHATS", secret.read_text(encoding="utf-8"))       # el dueño
        self.assertEqual("CHATS", self.other_low(secret).stdout)            # los procesos de nivel Bajo de la app

    def test_an_isolated_command_cannot_remove_the_barrier(self) -> None:
        self.sync()
        secret = self.app / "perfil" / "chats.db"
        for attempt in (["icacls", str(secret), "/reset"], ["icacls", str(self.app), "/inheritance:r"],
                        ["takeown", "/f", str(secret)]):
            subprocess.run(isolation.wrap(attempt), capture_output=True, timeout=120,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        self.assertTrue(isolation.barred(secret))
        self.assertNotEqual(0, self.low(_READ, secret).returncode)

    def test_a_file_with_permissions_of_its_own_gets_the_barrier_too(self) -> None:
        own = self.app / "perfil" / "propio.db"
        own.write_text("PROPIO", encoding="utf-8")
        user = os.environ.get("USERDOMAIN", "") + "\\" + os.environ["USERNAME"]
        subprocess.run(["icacls", str(own), "/inheritance:r", "/grant", f"{user}:F"], capture_output=True, check=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
        self.sync()
        self.assertTrue(isolation.barred(own))
        self.assertNotEqual(0, self.low(_READ, own).returncode)
        self.sync({**self.saved, isolation.KEY: "deny"})
        self.assertFalse(isolation.barred(own))
        self.assertEqual("PROPIO", own.read_text(encoding="utf-8"))

    def test_the_barrier_goes_when_the_app_is_no_longer_excluded_or_the_mode_is_off(self) -> None:
        self.sync()
        secret = self.app / "perfil" / "chats.db"
        self.apps = []
        self.assertEqual([], self.sync()["barred"])
        self.assertFalse(isolation.barred(secret))
        self.assertEqual("CHATS", self.low(_READ, secret).stdout)
        self.apps = [str(self.app)]
        self.sync()
        self.assertTrue(isolation.barred(secret))
        isolation.clear(self.data)
        self.assertFalse(isolation.barred(secret))

    def test_a_folder_windows_does_not_let_change_is_not_an_error(self) -> None:
        self.apps = [os.environ.get("SystemRoot", r"C:\Windows") + r"\System32\drivers"]
        state = self.sync()
        self.assertEqual([], state["barred"])
        self.assertEqual([], state["failed"])

    def test_git_is_told_to_use_its_own_tls(self) -> None:
        env = isolation.environment({"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "a.b", "GIT_CONFIG_VALUE_0": "c"})
        self.assertEqual(("2", "a.b", "http.sslBackend", "openssl"),
                         (env["GIT_CONFIG_COUNT"], env["GIT_CONFIG_KEY_0"], env["GIT_CONFIG_KEY_1"],
                          env["GIT_CONFIG_VALUE_1"]))
        self.assertEqual("1", isolation.environment({})["GIT_CONFIG_COUNT"])

    def test_the_exit_code_and_the_output_come_through(self) -> None:
        answer = self.low("import sys; print('hola'); sys.stderr.write('aviso'); sys.exit(7)", self.normal)
        self.assertEqual((7, "hola", "aviso"), (answer.returncode, answer.stdout.strip(), answer.stderr.strip()))

    def test_muse_is_told_where_it_can_write(self) -> None:
        self.assertIn(isolation._key(str(self.project)), isolation.topic(self.projects, self.saved))

    def test_the_guide_for_muse_starts_with_it_while_it_is_on(self) -> None:
        from musewin import pc_help
        told = pc_help.answer({}, pc_help.State(isolated=isolation.topic(self.projects, self.saved)))
        self.assertIn("Isolated mode is ON", told["payload"]["text"])
        self.assertNotIn("Isolated mode", pc_help.answer({}, pc_help.State())["payload"]["text"])

    def test_administrator_commands_are_refused_while_it_is_on(self) -> None:
        from musewin.service_win import WindowsService
        with mock.patch.object(isolation, "current", lambda: self.saved):
            self.assertEqual(isolation.ADMIN_REFUSAL, WindowsService._shut("system.admin", {"command": "whoami"}, None))
            self.assertIsNone(WindowsService._shut("system.run", {"command": "whoami"}, None))
        with mock.patch.object(isolation, "current", lambda: {}):
            self.assertIsNone(WindowsService._shut("system.admin", {"command": "whoami"}, None))


if __name__ == "__main__":
    unittest.main()
