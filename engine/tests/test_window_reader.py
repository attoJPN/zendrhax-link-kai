"""El lector de ventanas de verdad contra una ventana de verdad.

Abre un formulario clásico de Windows con cosas que se conocen de antemano, sin
quitarle el foco a nadie, y comprueba lo que ``data/read_window.ps1`` cuenta de él.
Las demás pruebas usan una lectura escrita a mano: por eso nadie vio que el script
perdía lo seleccionado y los campos de contraseña.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from musewin import desktop_input, screen, screen_text  # noqa: E402

SECRET = "clave-que-no-debe-salir"
FORM = r"""
Add-Type -WarningAction SilentlyContinue -ReferencedAssemblies System.Windows.Forms, System.Drawing -TypeDefinition @'
using System.Windows.Forms;
public class Quiet : Form { protected override bool ShowWithoutActivation { get { return true; } } }
'@
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$f = New-Object Quiet
$f.Text = 'Formulario de prueba'; $f.StartPosition = 'Manual'; $f.ShowInTaskbar = $false
$f.Location = New-Object Drawing.Point 80, 80; $f.ClientSize = New-Object Drawing.Size 420, 300
function Add($kind, $text, $x, $y) {
    $c = New-Object "System.Windows.Forms.$kind"; $c.Text = $text; $c.Left = $x; $c.Top = $y; $c.Width = 120; $f.Controls.Add($c); $c
}
$save = Add Button 'Guardar' 10 10
$result = Add Label 'Pendiente' 10 225
$save.Add_Click({$result.Text = 'Guardado'})
$tree = New-Object Windows.Forms.TreeView
$tree.SetBounds(155,135,230,130)
$node = $tree.Nodes.Add('Opciones')
[void]$node.Nodes.Add('Formato')
$f.Controls.Add($tree)
(Add Button 'Apagado' 150 10).Enabled = $false
(Add CheckBox 'Marcada' 10 50).Checked = $true
[void](Add CheckBox 'Sin marcar' 150 50)
[void](Add TextBox 'texto normal' 10 90)
$p = Add TextBox 'SECRET' 150 90; $p.UseSystemPasswordChar = $true
$l = New-Object Windows.Forms.ListBox; $l.Left = 10; $l.Top = 130; $l.Width = 120; $l.Height = 80
[void]$l.Items.AddRange(@('uno', 'dos', 'tres')); $l.SelectedIndex = 1; $f.Controls.Add($l)
[void](Add Button 'Fuera de la ventana' 10 900)
$f.Add_Shown({ [Console]::Out.WriteLine($f.Handle.ToInt64()); [Console]::Out.Flush() })
$t = New-Object Windows.Forms.Timer; $t.Interval = 60000; $t.Add_Tick({ $f.Close() }); $t.Start()   # nunca se queda abierta
[Windows.Forms.Application]::Run($f)
""".replace("SECRET", SECRET)

# Una ventana que se hace esperar en cada pregunta, como en un PC muy cargado: tarda segundos en darse entera.
BUSY_FORM = r"""
Add-Type -WarningAction SilentlyContinue -ReferencedAssemblies System.Windows.Forms, System.Drawing -TypeDefinition @'
using System.Windows.Forms;
public class Quiet : Form { protected override bool ShowWithoutActivation { get { return true; } } }
'@
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$f = New-Object Quiet
$f.Text = 'Formulario ocupado'; $f.StartPosition = 'Manual'; $f.ShowInTaskbar = $false
$f.Location = New-Object Drawing.Point 520, 80; $f.ClientSize = New-Object Drawing.Size 400, 80
$b = New-Object Windows.Forms.Button; $b.Text = 'Lento'; $b.Left = 10; $b.Top = 10; $b.Width = 120; $f.Controls.Add($b)
$l = New-Object Windows.Forms.Label; $l.Text = 'Lo que un programa lento tenía escrito dentro.'; $l.Left = 10; $l.Top = 45; $l.Width = 380
$f.Controls.Add($l)
$work = New-Object Windows.Forms.Timer; $work.Interval = 10; $work.Add_Tick({ [Threading.Thread]::Sleep(20) })
$f.Add_Shown({ $work.Start(); [Console]::Out.WriteLine($f.Handle.ToInt64()); [Console]::Out.Flush() })
$t = New-Object Windows.Forms.Timer; $t.Interval = 60000; $t.Add_Tick({ $f.Close() }); $t.Start()   # nunca se queda abierta
[Windows.Forms.Application]::Run($f)
"""


def open_form(source: str) -> tuple[subprocess.Popen, int]:
    shell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    form = subprocess.Popen([str(shell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", "-"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    form.stdin.write(("& {" + source + "}\n\n").encode("utf-8"))
    form.stdin.close()
    handle = form.stdout.readline().strip()
    if not handle:
        close_form(form)
        raise AssertionError("el formulario de prueba no se abrió")
    return form, int(handle)


def close_form(form: subprocess.Popen) -> None:
    form.kill()
    form.wait(10)
    form.stdout.close()


@unittest.skipUnless(sys.platform == "win32", "solo Windows")
class SlowWindowTest(unittest.TestCase):
    """Lo que un programa tardó en dar no se tira por haber tardado: llegaba «recortado» y vacío."""

    LIMIT_MS = 800          # la ventana tarda más que esto en darse entera; recorrerla, mucho menos

    @classmethod
    def setUpClass(cls) -> None:
        form, cls.handle = open_form(BUSY_FORM)
        cls.addClassCleanup(close_form, form)

    def answer(self, *more: str) -> str:
        done = subprocess.run(screen_text._command("-Handles", str(self.handle), "-MaxMs", str(self.LIMIT_MS), *more),
                              capture_output=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.decode("utf-8")

    def test_the_elements_are_kept(self) -> None:
        output = self.answer()
        elements, cut = screen_text.parse(output)
        self.assertIn(("Button", "Lento"), [(element.kind, element.name) for element in elements], output)
        self.assertFalse(cut, output)

    def test_the_text_of_the_page_is_kept(self) -> None:
        output = self.answer("-Page")
        self.assertIn("Lo que un programa lento ten", output)
        self.assertIn("#\twhole\tnow", output)


@unittest.skipUnless(sys.platform == "win32", "solo Windows")
class WindowReaderTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls) -> None:
        cls.form, cls.handle = open_form(FORM)
        cls.addClassCleanup(close_form, cls.form)
        cls.output = screen_text._run_script([cls.handle])
        cls.elements, cls.cut = screen_text.parse(cls.output)

    def one(self, kind: str, name: str) -> screen_text.Element:
        found = [element for element in self.elements if (element.kind, element.name) == (kind, name)]
        self.assertEqual(len(found), 1, f"{kind} {name!r}: {self.output}")
        return found[0]

    def test_direct_toggle_without_requesting_focus_or_pointer_input(self) -> None:
        from musewin.executor_win import WindowsExecutor
        executor = WindowsExecutor()
        executor.may_read_screen = lambda: True
        self.addCleanup(desktop_input.forget)
        reading = screen_text.read(self.handle)
        box = next(el for el in reading.elements if el.name == "Sin marcar")
        desktop_input.remember_reading(reading)
        request = {"steps": [{"do": "toggle", "element": box.number}]}
        self.assertIsNone(executor.objection("screen.input", request))
        # El proveedor Win32 puede activar su propia ventana al recibir Toggle.
        # Exigimos que el motor no la active y que informe del cambio si lo observa.
        desktop = desktop_input.Desktop()
        observed = []
        def foreground():
            info = desktop_input.Desktop.foreground(desktop)
            observed.append(info.handle)
            return info
        desktop.foreground = foreground
        desktop.activate = lambda *_: self.fail("direct action requested focus")
        desktop.move = lambda *_: self.fail("direct action moved the pointer")
        desktop.button = lambda *_: self.fail("direct action clicked")
        executor._desktop = lambda: desktop
        result = executor.run("screen.input", request)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["payload"]["verification"], "verified", result)
        self.assertGreaterEqual(len(observed), 2)
        if observed[0] != self.handle:
            self.assertEqual(result["payload"]["focus"] == "target_came_forward", observed[-1] == self.handle)
        self.assertIn("c", next(el for el in screen_text.read(self.handle).elements if el.name == box.name).marks)

    def test_invoke_and_select_with_real_controls(self) -> None:
        from musewin.executor_win import WindowsExecutor
        executor = WindowsExecutor()
        executor.may_read_screen = lambda: True
        self.addCleanup(desktop_input.forget)
        for action, name in [("invoke", "Guardar"), ("select", "tres")]:
            reading = screen_text.read(self.handle)
            control = next(el for el in reading.elements if el.name == name)
            desktop_input.remember_reading(reading)
            result = executor.run("screen.input", {"steps": [{"do": action, "element": control.number}]})
            self.assertTrue(result["ok"], result)
            if action == "invoke":
                self.assertIn("Guardado", result["payload"]["screen"])
            else:
                self.assertEqual("verified", result["payload"]["verification"], result)

    def test_tree_expands_and_collapses(self) -> None:
        from musewin.executor_win import WindowsExecutor
        executor = WindowsExecutor()
        executor.may_read_screen = lambda: True
        self.addCleanup(desktop_input.forget)
        for action in ("expand", "collapse"):
            reading = screen_text.read(self.handle)
            control = next(el for el in reading.elements if el.name == "Opciones")
            desktop_input.remember_reading(reading)
            result = executor.run("screen.input", {"steps": [{"do": action, "element": control.number}]})
            self.assertTrue(result["ok"], result)
            self.assertEqual("verified", result["payload"]["verification"], result)
            self.assertEqual(action == "expand", "Formato" in result["payload"]["screen"])

    def test_local_ocr_in_memory(self) -> None:
        # Imagen sintética, sin abrir ni capturar ventanas del usuario.
        command = screen_text._command()
        command[-2:] = ["-Command", """
Add-Type -AssemblyName System.Drawing
$image = New-Object Drawing.Bitmap 600,140
$g = [Drawing.Graphics]::FromImage($image)
$g.Clear([Drawing.Color]::White)
$font = New-Object Drawing.Font 'Arial',42
$g.DrawString('HELLO 1234', $font, [Drawing.Brushes]::Black, 20, 20)
$mem = New-Object IO.MemoryStream
$image.Save($mem, [Drawing.Imaging.ImageFormat]::Png)
[Console]::OpenStandardOutput().Write($mem.ToArray(), 0, $mem.Length)
"""]
        png = subprocess.check_output(command, timeout=12, creationflags=subprocess.CREATE_NO_WINDOW)
        script = screen_text._command()
        script[-1] = str(screen_text.SCRIPT.with_name("ocr.ps1"))
        proc = subprocess.run(script, input=png, capture_output=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
        if proc.returncode == 3:
            self.skipTest("Windows sin idiomas OCR instalados")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(b"1234", proc.stdout, proc.stdout)

    def test_a_classic_program_is_read(self) -> None:
        self.assertEqual(self.one("Button", "Guardar").marks.replace("f", ""), "")
        self.assertIn("texto normal", [element.value for element in self.elements if element.kind == "Edit"])
        self.assertFalse(self.cut)

    def test_the_state_of_each_thing_is_told(self) -> None:
        self.assertIn("d", self.one("Button", "Apagado").marks)
        self.assertIn("c", self.one("CheckBox", "Marcada").marks)
        self.assertNotIn("c", self.one("CheckBox", "Sin marcar").marks)
        self.assertIn("s", self.one("ListItem", "dos").marks)
        self.assertNotIn("s", self.one("ListItem", "uno").marks)

    def test_a_password_never_comes_out(self) -> None:
        self.assertNotIn(SECRET, self.output)
        secret = [element for element in self.elements if "p" in element.marks]
        self.assertEqual([(element.kind, element.name, element.value) for element in secret], [("Edit", "", "")])

    def test_what_cannot_be_seen_is_not_listed(self) -> None:
        self.assertNotIn("Fuera de la ventana", self.output)

    def test_what_is_under_a_point_is_the_element_that_was_read(self) -> None:
        desktop = desktop_input.Desktop()
        button, dos = self.one("Button", "Guardar"), self.one("ListItem", "dos")
        secret = next(element for element in self.elements if "p" in element.marks)
        eye = screen_text.Eye()
        self.addCleanup(eye.close)
        for wanted in (button, dos, secret):
            x, y = wanted.left + wanted.width // 2, wanted.top + wanted.height // 2
            with screen._RealPixels():
                if desktop.at(x, y).handle != self.handle:
                    self.skipTest("otra ventana tapa el formulario de prueba")
            seen = eye.under(x, y)
            self.assertIsNotNone(seen)
            self.assertTrue(wanted.identity)
            self.assertIn((wanted.kind, wanted.name, wanted.identity),
                          [(element.kind, element.name, element.identity) for element in seen])
            self.assertNotIn(SECRET, repr(seen))

    def test_the_reader_stays_open_and_says_the_same_as_a_new_one(self) -> None:
        helper = screen_text.Helper()
        self.addCleanup(helper.close)
        question = f"read,{screen_text.MAX_READ},{self.handle}"
        first = helper.ask(question, 15)
        process = helper._process
        done = subprocess.run(screen_text._command("-Handles", str(self.handle), "-MaxElements", "1500"),
                              capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        alone = screen_text.parse(done.stdout.decode("utf-8"))
        self.assertTrue(alone[0])
        self.assertEqual(screen_text.parse(first[0])[0], alone[0])      # también las posiciones
        self.assertNotIn(SECRET, first[0])
        self.assertEqual(helper.ask(question, 15), first)
        self.assertEqual(helper.ask("address,0", 8), ("?", "seen"))
        self.assertEqual(helper.ask("esto,no", 4)[1], "failed")         # una pregunta mala no lo rompe
        self.assertEqual(helper.ask(question, 15), first)
        self.assertIs(helper._process, process)

    def test_the_reader_comes_back_if_it_dies_and_leaves_if_nobody_asks(self) -> None:
        helper = screen_text.Helper(idle_s=1.0)
        self.addCleanup(helper.close)
        self.assertEqual(helper.ask("address,0", 8), ("?", "seen"))
        helper._process.kill()
        helper._process.wait(5)
        self.assertEqual(helper.ask("address,0", 8), ("?", "seen"))
        process = helper._process
        process.wait(10)                # se cierra solo
        with helper._turn:
            self.assertIsNone(helper._process)
        self.assertEqual(helper.ask("address,0", 8), ("?", "seen"))

    def test_the_reader_goes_away_with_the_engine(self) -> None:
        code = ("import sys; sys.path.insert(0, sys.argv[1]); from musewin import screen_text as s; "
                "s.helper.ask('address,0', 8); print(s.helper._process.pid, flush=True); import os; os._exit(1)")
        done = subprocess.run([sys.executable, "-c", code, str(Path(__file__).resolve().parents[1])],
                              capture_output=True, text=True, timeout=30)
        pid = int(done.stdout)
        for _ in range(50):
            listed = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True).stdout
            if str(pid).encode() not in listed:
                return
            time.sleep(0.1)
        self.fail("el ayudante sigue abierto sin el motor")

    def test_the_watcher_gives_up_instead_of_guessing(self) -> None:
        eye = screen_text.Eye()
        eye.close()
        eye.close()
        self.assertIsNone(eye.under(10, 10))

    def test_the_whole_text_never_carries_a_password(self) -> None:
        from musewin.executor_win import WindowsExecutor
        page = WindowsExecutor()._read_page("Formulario de prueba", 0)
        self.assertEqual((page.state, page.cut), ("now", False))
        self.assertIn("texto normal", page.text)
        self.assertIn("uno\ndos\ntres", page.text.replace("\r", ""))
        self.assertNotIn(SECRET, page.text)


if __name__ == "__main__":
    unittest.main()
