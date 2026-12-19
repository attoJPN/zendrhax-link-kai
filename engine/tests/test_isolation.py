"""El modo aislado, probado de verdad con Windows en carpetas temporales: las marcas y un comando aislado."""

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
        # Una carpeta que el dueño cerró es más estricta y se queda; un proyecto abierto no gana a una exclusión.
        self.apps = [str(self.closed), str(self.project)]
        wanted = isolation.plan(self.saved, self.projects, self.data)
        self.assertEqual("closed", wanted[isolation._key(str(self.closed))])
        self.assertEqual("barred", wanted[isolation._key(str(self.project))])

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

    # --- un proyecto y una exclusión en la misma carpeta ---

    def test_a_folder_reached_by_another_name_is_the_same_folder(self) -> None:
        # Un enlace a la carpeta hace de «otro nombre», como el nombre corto de Windows (RUNNER~1).
        link = self.root / "enlace"
        made = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(self.project)], capture_output=True)
        self.assertEqual(0, made.returncode, made.stderr)
        self.addCleanup(lambda: os.path.lexists(link) and os.rmdir(link))
        by_link = [{"path": str(link), "access": "free"}]
        self.assertFalse(isolation.outside(str(link / "a.txt"), self.projects, self.saved))
        self.assertFalse(isolation.outside(str(self.project / "a.txt"), by_link, self.saved))
        self.assertTrue(isolation.outside(str(self.normal / "a.txt"), by_link, self.saved))
        # Si la misma carpeta está dos veces, manda lo más estricto.
        both = [{"path": str(link), "access": "free"}, {"path": str(self.project), "access": "read"}]
        with mock.patch.object(isolation, "_zones", lambda saved, projects: {
                isolation._key(str(link)): "open", isolation._key(str(self.project)): "plain"}):
            self.assertTrue(isolation.outside(str(self.project / "a.txt"), both, self.saved))

    def test_an_exclusion_wins_over_a_project_in_the_same_folder_or_inside_it(self) -> None:
        inner = self.app / "perfil"
        for projects in ([{"path": str(self.app), "access": "free"}], [{"path": str(inner), "access": "edit"}]):
            with self.subTest(projects[0]["path"]):
                wanted = isolation.plan(self.saved, projects, self.data)
                self.assertEqual("barred", wanted[isolation._key(str(self.app))])
                self.assertNotIn("open", {kind for path, kind in wanted.items()
                                          if not isolation._inside(path, [str(self.data)])})
                self.assertEqual([], isolation.writable(projects, self.saved))
                self.assertTrue(isolation.outside(str(inner / "nuevo.txt"), projects, self.saved))
        state = self.sync(projects=[{"path": str(self.app), "access": "free"}])
        self.assertEqual([isolation._key(str(self.app))], state["barred"])
        self.assertEqual(1, self.low(_READ, self.app / "perfil" / "chats.db").returncode)
        self.assertEqual(1, self.low(_WRITE, self.app / "nuevo.txt").returncode)

    def test_an_excluded_app_inside_an_open_project_stays_closed_whatever_the_order(self) -> None:
        outer = {"path": str(self.root), "access": "free"}
        for projects in ([outer, self.projects[0]], [self.projects[0], outer]):
            wanted = isolation.plan(self.saved, projects, self.data)
            self.assertEqual(("open", "barred"), (wanted[isolation._key(str(self.root))],
                                                  wanted[isolation._key(str(self.app))]))
            self.assertTrue(isolation.outside(str(self.app / "perfil" / "x.txt"), projects, self.saved))
            self.assertFalse(isolation.outside(str(self.normal / "x.txt"), projects, self.saved))
        self.sync(projects=[outer])
        self.assertEqual(0, self.low(_WRITE, self.normal / "nuevo.txt").returncode)
        self.assertEqual(1, self.low(_READ, self.app / "perfil" / "chats.db").returncode)

    def test_a_read_only_project_inside_an_open_one_cannot_be_written(self) -> None:
        inner = self.project / "solo-lectura"
        inner.mkdir()
        (inner / "nota.txt").write_text("NOTA", encoding="utf-8")
        child = {"path": str(inner), "access": "read"}
        for projects in ([self.projects[0], child], [child, self.projects[0]]):
            wanted = isolation.plan(self.saved, projects, self.data)
            self.assertEqual(("open", "plain"), (wanted[isolation._key(str(self.project))],
                                                 wanted[isolation._key(str(inner))]))
            self.assertEqual([isolation._key(str(self.project))], isolation.writable(projects, self.saved))
            self.assertTrue(isolation.outside(str(inner / "nuevo.txt"), projects, self.saved))
            self.assertFalse(isolation.outside(str(self.project / "nuevo.txt"), projects, self.saved))
        self.sync(projects=[self.projects[0], child])
        self.assertEqual(0, self.low(_WRITE, self.project / "nuevo.txt").returncode)
        self.assertEqual(1, self.low(_WRITE, inner / "nuevo.txt").returncode)
        self.assertEqual("NOTA", self.low(_READ, inner / "nota.txt").stdout)
        self.assertFalse((inner / "nuevo.txt").exists())
        self.sync({})
        self.assertEqual("", isolation._own(isolation.label(inner)))

    def test_a_closed_project_that_is_too_wide_is_not_closed_by_windows_and_it_is_said(self) -> None:
        wide = [{"path": str(self.normal), "access": "closed"}]
        really = folder_lock.too_wide
        with mock.patch.object(folder_lock, "too_wide", lambda folder: Path(folder) == self.normal or really(folder)):
            self.assertNotIn(isolation._key(str(self.normal)), isolation.plan(self.saved, wide, self.data))
            state = self.sync(projects=wide)
            self.assertEqual([isolation._key(str(self.normal))], state["wide"])
            self.assertEqual("", isolation.label(self.normal))
            self.assertEqual([], isolation.wide({}, wide))          # con el modo apagado no hay nada que decir
        self.assertEqual("closed", isolation.plan(self.saved, wide, self.data)[isolation._key(str(self.normal))])

    # --- una carpeta donde el dueño solo tiene «Modificar», como las que crea fuera de su perfil (D:\) ---

    def modify_only(self, folder: Path) -> None:
        """Deja ``folder`` como una carpeta creada en otra unidad: de quien ejecuta la prueba, pero sin control
        total. Cambiar la marca pide WRITE_OWNER, que «Modificar» no trae."""
        me = subprocess.run(["whoami"], capture_output=True, text=True, check=True).stdout.strip()
        subprocess.run(["icacls", str(folder), "/inheritance:r", "/grant:r", f"{me}:(OI)(CI)(M)"],
                       capture_output=True, check=True)
        if isolation._put_label(str(folder), isolation.CLOSED) != 5:
            isolation._put_label(str(folder), "S:")
            self.skipTest("Windows lets this account change the mark here anyway")

    def test_a_folder_the_owner_may_only_modify_is_closed_too(self) -> None:
        self.modify_only(self.closed)
        rules = isolation._dacl_text(str(self.closed)), isolation._dacl_text(str(self.closed / "secreto.txt"))
        state = self.sync()
        self.assertEqual(([isolation._key(str(self.closed))], []),
                         ([path for path in state["closed"] if path == isolation._key(str(self.closed))],
                          state["failed"]))
        for path in (self.closed / "secreto.txt", self.closed / "dentro" / "hondo.txt"):
            self.assertTrue(isolation.sealed(path), path)
            self.assertNotIn("SECRETO", self.low(_READ, path).stdout)
        # Los permisos, como estaban: el derecho se dio solo para poner la marca.
        self.assertEqual(rules, (isolation._dacl_text(str(self.closed)),
                                 isolation._dacl_text(str(self.closed / "secreto.txt"))))
        isolation._passed.clear()               # otro arranque: ya está puesta y no se tocan los permisos
        with mock.patch.object(isolation, "_grant_label_right", side_effect=AssertionError("no hacía falta")):
            self.assertEqual([], self.sync()["failed"])
        self.sync({})                           # y se quita igual
        self.assertEqual(("", ""), (isolation.label(self.closed), isolation.label(self.closed / "secreto.txt")))
        self.assertEqual(rules[0], isolation._dacl_text(str(self.closed)))

    def test_a_project_the_owner_may_only_modify_is_opened_too(self) -> None:
        self.modify_only(self.project)
        self.assertEqual([], self.sync()["failed"])
        self.assertEqual(0, self.low(_WRITE, self.project / "nuevo.txt").returncode)

    def test_something_inside_that_is_not_the_owners_makes_the_folder_incomplete(self) -> None:
        self.modify_only(self.closed)
        alien = self.closed / "dentro" / "ajeno.txt"
        alien.write_text("AJENO", encoding="utf-8")
        # La regla «OWNER RIGHTS» quita al dueño sus derechos de dueño: como un archivo que creó otra cuenta.
        subprocess.run(["icacls", str(alien), "/grant", "*S-1-3-4:(RX)"], capture_output=True, check=True)
        state = self.sync()
        self.assertIn(isolation._key(str(self.closed)), state["failed"])
        self.assertNotIn(isolation._key(str(self.closed)), state["closed"])
        self.assertFalse(isolation.sealed(alien))
        self.assertTrue(isolation.sealed(self.closed / "secreto.txt"))      # lo que sí se pudo se queda puesto…
        self.assertIn(isolation._key(str(self.closed)), isolation._load(self.data)[0])      # …y apuntado
        alien.unlink()
        state = self.sync()
        self.assertEqual([], state["failed"])
        self.assertIn(isolation._key(str(self.closed)), state["closed"])

    def test_something_inside_a_folder_with_full_control_that_does_not_take_the_mark_is_noticed(self) -> None:
        # Sin tocar la carpeta: el dueño tiene control total, pero un archivo de dentro tiene permisos propios
        # que no dejan cambiarle la marca. Windows marca la carpeta, se salta el archivo y no da error.
        alien = self.closed / "dentro" / "ajeno.txt"
        alien.write_text("AJENO", encoding="utf-8")
        me = subprocess.run(["whoami"], capture_output=True, text=True, check=True).stdout.strip()
        subprocess.run(["icacls", str(alien), "/inheritance:r", "/grant:r", f"{me}:(M)", "*S-1-3-4:(RX)"],
                       capture_output=True, check=True)
        self.assertEqual(0, isolation._put_label(str(self.closed), isolation.CLOSED))      # Windows dice que sí…
        if isolation.sealed(alien):
            # Un administrador con todos sus privilegios (la máquina de pruebas de GitHub) sí puede marcarlo:
            # ahí no hay nada que se quede sin la marca, y el caso no se puede montar.
            isolation._put_label(str(self.closed), "S:")
            self.skipTest("this account can mark a file it has no right over (an elevated administrator)")
        isolation._put_label(str(self.closed), "S:")
        state = self.sync()
        self.assertIn(isolation._key(str(self.closed)), state["failed"])
        self.assertNotIn(isolation._key(str(self.closed)), state["closed"])
        self.assertIn(isolation._key(str(self.closed)), isolation._load(self.data)[0])
        alien.unlink()
        state = self.sync()
        self.assertEqual([], state["failed"])
        self.assertIn(isolation._key(str(self.closed)), state["closed"])

    def test_a_link_to_another_folder_inside_does_not_count(self) -> None:
        (self.normal / "nota.txt").write_text("NORMAL", encoding="utf-8")
        made = subprocess.run(["cmd", "/c", "mklink", "/J", str(self.closed / "enlace"), str(self.normal)],
                              capture_output=True)
        if made.returncode:
            self.skipTest("this drive does not take links between folders")
        self.addCleanup(lambda: subprocess.run(["cmd", "/c", "rmdir", str(self.closed / "enlace")],
                                               capture_output=True))
        state = self.sync()
        self.assertEqual([], state["failed"])
        self.assertIn(isolation._key(str(self.closed)), state["closed"])
        self.assertTrue(isolation.sealed(self.closed / "secreto.txt"))
        self.assertFalse(isolation.sealed(self.normal / "nota.txt"))        # a donde apunta no se le pone nada

    def test_a_folder_that_is_not_the_owners_is_reported(self) -> None:
        self.modify_only(self.closed)
        with mock.patch.object(isolation, "_grant_label_right", lambda path: 5):    # no es suya: Windows lo niega
            state = self.sync()
        self.assertIn(isolation._key(str(self.closed)), state["failed"])
        self.assertFalse(isolation.sealed(self.closed / "secreto.txt"))
        self.assertNotIn(isolation._key(str(self.closed)), isolation._load(self.data)[0])

    # --- cuando Windows o el disco no dejan ---

    def test_a_data_folder_windows_refuses_is_reported_not_counted_as_closed(self) -> None:
        with mock.patch.object(isolation, "_set_barrier", lambda path, mode=3: 5):
            state = self.sync()
        self.assertEqual([], state["barred"])
        self.assertEqual([isolation._key(str(self.app))], state["failed"])
        self.assertNotIn(isolation._key(str(self.app)), isolation._load(self.data)[0])
        state = self.sync()                                        # no se dio por hecha: ahora sí
        self.assertEqual(([isolation._key(str(self.app))], []), (state["barred"], state["failed"]))

    def test_one_thing_inside_that_refuses_makes_the_folder_incomplete(self) -> None:
        secret = self.app / "perfil" / "chats.db"
        subprocess.run(["icacls", str(secret), "/inheritance:d"], capture_output=True, check=True)
        really = isolation._set_barrier
        with mock.patch.object(isolation, "_set_barrier", lambda path, mode=3: 5 if os.path.normcase(path) == os.path.normcase(str(secret)) else really(path)):
            self.assertEqual(5, isolation.bar(self.app))
            isolation.unbar(self.app)
            state = self.sync()
            self.assertEqual(([], [isolation._key(str(self.app))]), (state["barred"], state["failed"]))
            self.assertTrue(isolation.barred(self.app))             # lo que sí se pudo se queda puesto…
            self.assertIn(isolation._key(str(self.app)), isolation._load(self.data)[0])     # …y apuntado
            self.assertEqual([isolation._key(str(self.app))], self.sync()["failed"])        # y no se da por bueno
        state = self.sync()
        self.assertEqual(([isolation._key(str(self.app))], []), (state["barred"], state["failed"]))
        self.assertTrue(isolation.barred(secret))
        self.sync({})
        self.assertFalse(isolation.barred(self.app) or isolation.barred(secret))

    def test_nothing_is_marked_if_the_list_cannot_be_saved_first(self) -> None:
        with mock.patch.object(isolation, "_save", lambda data, marks: False):
            state = self.sync()
        self.assertEqual(([], [], []), (state["closed"], state["open"], state["barred"]))
        self.assertIn(isolation._key(str(self.closed)), state["failed"])
        self.assertEqual("", isolation.label(self.closed))
        self.assertFalse(isolation.barred(self.app))
        self.assertFalse((self.data / isolation.STATE_FILE).exists())

    def test_a_mark_that_cannot_be_removed_stays_on_the_list_until_it_can(self) -> None:
        self.sync()
        closed, app = isolation._key(str(self.closed)), isolation._key(str(self.app))
        with mock.patch.object(isolation, "unbar", lambda path: 5), \
                mock.patch.object(isolation, "set_label", lambda path, sddl: 5):
            state = self.sync({})
            self.assertLessEqual({closed, app}, set(state["left"]))
            self.assertLessEqual({closed, app}, set(isolation._load(self.data)[0]))
            self.assertEqual(0, isolation.clear(self.data))         # al desinstalar tampoco se olvidan
            self.assertLessEqual({closed, app}, set(isolation._load(self.data)[0]))
        self.assertEqual([], self.sync({})["left"])
        self.assertEqual("", isolation.label(self.closed))
        self.assertFalse(isolation.barred(self.app))
        self.assertFalse((self.data / isolation.STATE_FILE).exists())

    def test_a_folder_on_a_drive_that_is_not_there_is_kept_for_later(self) -> None:
        (self.data / isolation.STATE_FILE).write_text(json.dumps({"marks": {
            "q:\\no-esta\\carpeta": {"kind": "closed", "before": ""},
            isolation._key(str(self.root / "borrada")): {"kind": "closed", "before": ""}}}), encoding="utf-8")
        with mock.patch.object(os.path, "isdir", lambda path, really=os.path.isdir: False if str(path).lower().startswith("q:") else really(path)):
            self.assertEqual(["q:\\no-esta\\carpeta"], self.sync({})["left"])
        self.assertEqual(["q:\\no-esta\\carpeta"], list(isolation._load(self.data)[0]))

    def test_a_damaged_list_is_rebuilt_from_what_the_folders_carry(self) -> None:
        self.sync()
        (self.data / isolation.STATE_FILE).write_text("{ esto no es json", encoding="utf-8")
        state = self.sync({**self.saved})
        self.assertEqual([isolation._key(str(self.closed))], state["closed"])
        self.assertTrue((self.data / "isolation.damaged").exists())
        (self.data / isolation.STATE_FILE).write_text("[]", encoding="utf-8")
        isolation._passed.clear()
        self.sync({folder_lock.PREFIX + str(self.closed): folder_lock.SHUT})      # apagado, y con la lista rota
        self.assertEqual("", isolation.label(self.closed))
        self.assertEqual("", isolation._own(isolation.label(self.project)))
        self.assertFalse(isolation.barred(self.app))

    def test_a_list_that_cannot_be_read_changes_nothing_and_nothing_is_launched(self) -> None:
        self.sync()
        really = Path.read_text

        def locked(path, *args, **kwargs):
            if path.name == isolation.STATE_FILE:
                raise PermissionError("en uso")
            return really(path, *args, **kwargs)

        isolation.asked()
        with mock.patch.object(Path, "read_text", locked), mock.patch.object(isolation, "current", lambda: self.saved):
            state = self.sync({})
            self.assertTrue(isolation.sealed(self.closed))
            self.assertEqual([str(self.data / isolation.STATE_FILE)], state["failed"])
            self.assertFalse(isolation.wait_ready(0.1))
            self.assertEqual(0, isolation.clear(self.data))
        self.assertTrue(isolation.sealed(self.closed))
        self.sync({})
        self.assertFalse(isolation.sealed(self.closed))

    # --- nada se lanza aislado antes de que las marcas estén ---

    def test_a_change_holds_isolated_launches_until_the_marks_are_gone_over(self) -> None:
        self.sync()
        with mock.patch.object(isolation, "current", lambda: self.saved):
            self.assertTrue(isolation.wait_ready(0.1))
            isolation.asked()
            self.assertFalse(isolation.ready())
            self.assertFalse(isolation.wait_ready(0.1))
            timer = threading.Timer(0.3, self.sync)
            timer.start()
            self.addCleanup(timer.join)
            self.assertTrue(isolation.wait_ready(20))
        isolation.asked()
        with mock.patch.object(isolation, "current", lambda: {}):   # con el modo apagado no hay nada que esperar
            self.assertTrue(isolation.wait_ready(0.1))
        self.sync()

    def test_a_pass_that_started_before_the_last_change_does_not_count(self) -> None:
        self.sync()
        late = {**self.saved, folder_lock.PREFIX + str(self.normal): folder_lock.SHUT}
        now = [self.saved]

        def read():
            isolation.asked()       # el dueño cambia algo mientras este repaso ya tiene su turno
            return now[0], self.projects

        isolation.settle(read, self.data)
        self.assertFalse(isolation.ready())
        now[0] = late
        state = isolation.settle(lambda: (now[0], self.projects), self.data)     # lee lo último, dentro de su turno
        self.assertTrue(isolation.ready())
        self.assertIn(isolation._key(str(self.normal)), state["closed"])

    def test_a_command_is_not_started_while_the_marks_are_pending(self) -> None:
        from musewin.executor_win import WindowsExecutor
        executor = WindowsExecutor()
        self.sync()
        isolation.asked()
        with mock.patch.object(isolation, "current", lambda: self.saved), \
                mock.patch.object(isolation, "READY_WAIT_S", 0.1), \
                mock.patch.object(isolation.wait_ready, "__defaults__", (0.1,)), \
                mock.patch.object(executor, "_run_child") as run:
            answer = executor.run("system.run", {"command": "echo hola"}, 5000)
            self.assertFalse(answer["ok"])
            self.assertIn("still closing", str(answer))
            run.assert_not_called()
        self.sync()

    def test_the_servers_are_relaunched_after_the_marks_not_before(self) -> None:
        service = (Path(isolation.__file__).with_name("service_win.py")).read_text(encoding="utf-8")
        work = service[service.index("def seal("):service.index("def on_op(")]
        self.assertLess(work.index("isolation.settle("), work.index("hub.refresh_soon(item[\"id\"])"))
        self.assertLess(work.index("isolation.asked()"), work.index("threading.Thread(target=work"))
        self.assertIn("if not isolation.wait_ready():\n            raise mcp_servers.McpError(isolation.refusal())", service)

    # --- un repaso terminado no basta: lo que tenía que cerrarse tiene que estar cerrado ---

    def refusing(self, folder: Path):
        """Windows no acepta la marca en esa carpeta (y solo en esa)."""
        really, bad = isolation.set_label, os.path.normcase(str(folder))
        return mock.patch.object(isolation, "set_label",
                                 lambda path, sddl: 5 if os.path.normcase(str(path)) == bad else really(path, sddl))

    def launching(self):
        return mock.patch.object(isolation, "current", lambda: self.saved)

    def test_a_closed_folder_that_was_not_closed_holds_every_launch(self) -> None:
        with self.refusing(self.closed), self.launching():
            state = self.sync()
            self.assertEqual([isolation._key(str(self.closed))], state["unsafe"])
            self.assertTrue(isolation.ready())                      # el repaso terminó…
            self.assertFalse(isolation.wait_ready(0.1))             # …pero no se lanza nada
            self.assertEqual(isolation.NOT_SAFE, isolation.refusal())
        with self.launching():
            state = self.sync()                                     # Windows ya deja: se cierra y se puede lanzar
            self.assertEqual([], state["unsafe"])
            self.assertTrue(isolation.wait_ready(0.1))
            self.assertEqual(isolation.NOT_READY, isolation.refusal())

    def test_a_project_that_could_not_be_opened_does_not_hold_anything(self) -> None:
        """Que los comandos no puedan escribir en un proyecto le quita a Muse, no le da: se avisa y se sigue."""
        with self.refusing(self.project), self.launching():
            state = self.sync()
            self.assertIn(isolation._key(str(self.project)), state["failed"])
            self.assertEqual([], state["unsafe"])
            self.assertTrue(isolation.wait_ready(0.1))

    def test_an_excluded_apps_data_that_was_not_barred_holds_every_launch(self) -> None:
        with mock.patch.object(isolation, "_set_barrier", lambda path, mode=3: 5), self.launching():
            state = self.sync()
            self.assertEqual([isolation._key(str(self.app))], state["unsafe"])
            self.assertFalse(isolation.wait_ready(0.1))

    def test_a_read_only_project_inside_an_open_one_that_was_not_marked_holds_every_launch(self) -> None:
        """Sin su marca heredaría el «se puede escribir» del proyecto de fuera: es tan obligatoria como cerrar."""
        inner = self.project / "solo-lectura"
        inner.mkdir()
        projects = [self.projects[0], {"path": str(inner), "access": "read"}]
        from musewin.executor_win import WindowsExecutor
        executor = WindowsExecutor()
        with self.refusing(inner), self.launching(), mock.patch.object(isolation.wait_ready, "__defaults__", (0.1,)), \
                mock.patch.object(executor, "_run_child") as run:
            state = self.sync(projects=projects)
            self.assertEqual([isolation._key(str(inner))], state["failed"])
            self.assertEqual([isolation._key(str(inner))], state["unsafe"])
            self.assertFalse(isolation.wait_ready(0.1))
            self.assertIn("read-only", isolation.refusal())
            self.assertFalse(executor.run("system.run", {"command": "echo hola"}, 5000)["ok"])
            run.assert_not_called()
        with self.launching():
            state = self.sync(projects=projects)        # Windows ya deja: queda de solo lectura y se puede lanzar
            self.assertEqual(([], []), (state["failed"], state["unsafe"]))
            self.assertTrue(isolation.wait_ready(0.1))
        self.sync({})

    def test_which_missing_marks_leave_muse_more_than_asked(self) -> None:
        wanted = {"c:\\cerrada": "closed", "c:\\app": "barred", "c:\\proyecto": "open",
                  "c:\\proyecto\\lectura": "plain", "c:\\datos": "closed", "c:\\datos\\notas": "plain",
                  "c:\\datos\\salida": "open", "c:\\proyectos": "plain"}
        must = {path for path in wanted if isolation._must(path, wanted)}
        self.assertEqual({"c:\\cerrada", "c:\\app", "c:\\datos", "c:\\proyecto\\lectura"}, must)

    def test_with_the_mode_off_nothing_is_held(self) -> None:
        with self.refusing(self.closed):
            self.sync()
        off = {**self.saved, isolation.KEY: "deny"}
        with mock.patch.object(isolation, "current", lambda: off):
            self.assertEqual([], self.sync(off)["unsafe"])
            self.assertTrue(isolation.wait_ready(0.1))

    def test_a_command_is_not_started_while_a_folder_is_not_closed(self) -> None:
        from musewin.executor_win import WindowsExecutor
        executor = WindowsExecutor()
        with self.refusing(self.closed), self.launching(), \
                mock.patch.object(isolation.wait_ready, "__defaults__", (0.1,)), \
                mock.patch.object(executor, "_run_child") as run:
            self.sync()
            answer = executor.run("system.run", {"command": "echo hola"}, 5000)
            self.assertFalse(answer["ok"])
            self.assertIn("could not close a folder", str(answer))
            run.assert_not_called()
        self.sync()

    def test_a_refused_launch_asks_for_one_more_pass_and_waits_for_it(self) -> None:
        """Lo que falló por un rato se arregla solo: se pide otro repaso, como mucho uno por minuto."""
        asked: list[int] = []

        def again() -> None:
            asked.append(1)
            isolation.asked()
            threading.Thread(target=self.sync, daemon=True).start()     # esta vez Windows deja

        with self.launching(), mock.patch.object(isolation, "retry", again), mock.patch.object(isolation, "_retried", 0.0):
            with self.refusing(self.closed):
                self.sync()
                with mock.patch.object(isolation, "retry", lambda: asked.append(0)):
                    self.assertFalse(isolation.wait_ready(0.1))     # pidió uno (y no sirvió: sigue rechazada)…
                    self.assertFalse(isolation.wait_ready(0.1))     # …y no pide otro hasta dentro de un minuto
                self.assertEqual([0], asked)
            del asked[:]
            with mock.patch.object(isolation, "_retried", 0.0):
                self.assertTrue(isolation.wait_ready(10))           # pide el repaso, lo espera y ya se puede
            self.assertEqual([1], asked)


if __name__ == "__main__":
    unittest.main()
