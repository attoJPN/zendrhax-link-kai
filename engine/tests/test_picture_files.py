"""Enseñarle a Muse una imagen del disco (``file.view``). Todo con imágenes y un PDF inventados, en carpetas temporales."""

from __future__ import annotations

import concurrent.futures
import os
import re
import struct
import tempfile
import unittest
from pathlib import Path

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))     # también lanzadas desde la raíz del repo

os.environ.setdefault("MUSEGADGET_STATE_DIR", tempfile.mkdtemp(prefix="musewin-view-state-"))

from musewin import exclusions, folder_lock, own_files, picture_files, screen, vaults  # noqa: E402
from musewin import permissions as modes  # noqa: E402
from musewin.approvals import Approver, Decision, describe, presentation, rule_for, summary  # noqa: E402
from musewin import executor_win  # noqa: E402
from musewin.executor_win import WindowsExecutor  # noqa: E402
from musewin.permissions import Permissions  # noqa: E402

MAKER = b"CamaraInventada"


def png(width: int, height: int, colour=(40, 90, 200), noise: bool = False) -> bytes:
    pixels = os.urandom(width * height * 4) if noise else bytes((*colour[::-1], 255)) * (width * height)
    return screen.encode_png(pixels, width, height)


def turned_photo(width: int, height: int) -> bytes:
    """Un JPEG tumbado que dice «gírame» (orientación 6) y que lleva dentro con qué cámara se hizo."""
    plain = screen.encode_jpeg(bytes((30, 160, 220, 255)) * (width * height), width, height)
    maker = MAKER + b"\x00"
    entries = (struct.pack("<HHII", 0x010F, 2, len(maker), 8 + 2 + 2 * 12 + 4)
               + struct.pack("<HHIHH", 0x0112, 3, 1, 6, 0))
    tiff = b"II*\x00" + struct.pack("<I", 8) + struct.pack("<H", 2) + entries + struct.pack("<I", 0) + maker
    body = b"Exif\x00\x00" + tiff
    return plain[:2] + b"\xff\xe1" + struct.pack(">H", len(body) + 2) + body + plain[2:]


def pdf(*pages: str) -> bytes:
    objects: list = [b"<< /Type /Catalog /Pages 2 0 R >>", None, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for text in pages:
        stream = f"BT /F1 28 Tf 72 700 Td ({text}) Tj ET".encode()
        objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
        objects.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                       b"/Resources << /Font << /F1 3 0 R >> >> /Contents %d 0 R >>" % len(objects))
        kids.append(len(objects))
    objects[1] = b"<< /Type /Pages /Kids [" + b" ".join(b"%d 0 R" % kid for kid in kids) + b"] /Count %d >>" % len(kids)
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    table = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, table)
    return bytes(out)


def locked(plain: bytes) -> bytes:
    """El mismo PDF diciendo que va cifrado con una contraseña que no es la vacía."""
    objects = plain[:plain.index(b"xref")]
    number = objects.count(b" obj\n") + 1
    objects += b"%d 0 obj\n<< /Filter /Standard /V 1 /R 2 /O <%s> /U <%s> /P -44 >>\nendobj\n" % (number, b"ab" * 32, b"cd" * 32)
    offsets = [found.start() for found in re.finditer(rb"\d+ 0 obj\n", objects)]
    out = bytearray(objects) + b"xref\n0 %d\n0000000000 65535 f \n" % (number + 1)
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += (b"trailer\n<< /Size %d /Root 1 0 R /Encrypt %d 0 R /ID [<%s> <%s>] >>\nstartxref\n%d\n%%%%EOF\n"
            % (number + 1, number, b"01" * 16, b"01" * 16, len(objects)))
    return bytes(out)


def jpeg_size(image: bytes) -> tuple[int, int]:
    at = 2
    while at < len(image):
        marker, length = image[at + 1], struct.unpack(">H", image[at + 2:at + 4])[0]
        if 0xC0 <= marker <= 0xC3:
            height, width = struct.unpack(">HH", image[at + 5:at + 9])
            return width, height
        at += 2 + length
    raise AssertionError("not a JPEG with a size")


class Asker:
    def __init__(self, answer: Decision = Decision.ALLOW) -> None:
        self.answer = answer
        self.requests: list = []

    def __call__(self, request) -> Decision:
        self.requests.append(request)
        return self.answer


class ViewTest(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(tempfile.mkdtemp(prefix="musewin-view-")).resolve()
        self.executor = WindowsExecutor()
        self.sent: list = []
        self.executor.send_image = self.send

    def send(self, image: bytes, mime: str, message: str, chat):
        self.sent.append((image, mime, message, chat))
        done: concurrent.futures.Future = concurrent.futures.Future()
        done.set_result({"ok": True})
        return done

    def file(self, name: str, data: bytes) -> str:
        path = self.folder / name
        path.write_bytes(data)
        return str(path)

    def view(self, path: str, **params) -> dict:
        return self.executor.run("file.view", {"path": path, **params})

    def test_a_picture_goes_to_muse_as_an_image_and_not_in_the_result(self) -> None:
        path = self.file("grafico de ventas.png", png(640, 400))
        with self.assertLogs("musewin", "INFO") as logs:
            result = self.view(path, note="dime el total")
        self.assertTrue(result["ok"], result)
        told = result["payload"]
        self.assertEqual((told["width"], told["height"], told["pages"], told["sent"]), (640, 400, 1, True))
        self.assertNotIn("image", told)
        (image, mime, message, chat), = self.sent
        self.assertEqual((mime, chat), ("image/jpeg", None))
        self.assertEqual(jpeg_size(image), (640, 400))
        self.assertIn("grafico de ventas.png", message)
        self.assertIn("dime el total", message)
        self.assertIn("file.view", message)
        # El registro lleva medidas, no de qué archivo se trata ni lo que Muse quería mirar.
        logged = "\n".join(logs.output)
        self.assertIn("640x400", logged)
        for private in ("grafico", str(self.folder), "dime el total"):
            self.assertNotIn(private, logged)

    def test_a_big_photo_is_made_small_enough_for_muse(self) -> None:
        result = self.view(self.file("ruido.png", png(2600, 2300, noise=True)))
        self.assertTrue(result["ok"], result)
        image = self.sent[0][0]
        self.assertLessEqual(len(image), 2 * 1024 * 1024)
        self.assertLessEqual(max(jpeg_size(image)), picture_files.MAX_SIDE)
        self.assertEqual((result["payload"]["full_width"], result["payload"]["full_height"]), (2600, 2300))
        self.assertIn("area", result["payload"]["note"])

    def test_a_photo_is_turned_upright_and_loses_what_it_carried_inside(self) -> None:
        photo = turned_photo(800, 400)
        self.assertIn(MAKER, photo)
        result = self.view(self.file("foto.jpg", photo))
        self.assertTrue(result["ok"], result)
        image = self.sent[0][0]
        self.assertEqual(jpeg_size(image), (400, 800))
        self.assertNotIn(MAKER, image)
        self.assertNotIn(b"Exif", image)

    def test_a_part_of_the_picture_is_enlarged(self) -> None:
        path = self.file("tira.png", png(600, 5000))
        whole = self.view(path)["payload"]
        part = self.view(path, area={"top": 0, "bottom": 10})["payload"]
        self.assertEqual((whole["width"], whole["height"]), (240, 2000))
        self.assertEqual((part["width"], part["height"]), (600, 500))
        self.assertNotIn("part", self.sent[0][2].lower())
        self.assertIn("part", self.sent[1][2].lower())

    def test_a_pdf_is_shown_page_by_page(self) -> None:
        path = self.file("factura.pdf", pdf("Factura 2026-001", "Condiciones"))
        first = self.view(path)
        self.assertTrue(first["ok"], first)
        self.assertEqual((first["payload"]["page"], first["payload"]["pages"]), (1, 2))
        self.assertIn("page 1 of 2", first["payload"]["note"])
        self.assertEqual(max(jpeg_size(self.sent[0][0])), picture_files.MAX_SIDE)
        second = self.view(path, page=2, session_id="lateral")
        self.assertEqual(second["payload"]["page"], 2)
        self.assertEqual(self.sent[1][3], "lateral")
        third = self.view(path, page=3)
        self.assertFalse(third["ok"])
        self.assertIn("has 2 pages", third["error"])
        self.assertEqual(len(self.sent), 2)

    def test_what_is_not_a_picture_is_said_and_nothing_is_sent(self) -> None:
        cases = {
            self.file("nota.txt", b"esto no es una imagen"): "not a picture",
            self.file("roto.pdf", b"%PDF-1.4\nroto"): "could not be opened",
            self.file("con clave.pdf", locked(pdf("secreto"))): "password",
            self.file("vacio.png", b""): "empty",
            str(self.folder): "folder",
            str(self.folder / "no-esta.png"): "no file",
        }
        for path, said in cases.items():
            with self.subTest(said):
                result = self.view(path)
                self.assertFalse(result["ok"])
                self.assertIn(said, result["error"])
        self.assertEqual(self.sent, [])

    def test_a_bad_request_is_answered_without_asking_the_owner(self) -> None:
        good = str(self.folder / "a.png")
        for params, said in (({"path": "a.png"}, "absolute"), ({"path": good, "page": 0}, "page"),
                             ({"path": good, "page": True}, "page"), ({"path": good, "area": {"top": 50, "bottom": 50}}, "empty"),
                             ({"path": good, "area": {"arriba": 1}}, "left, top"), ({"path": good, "area": {"left": 120}}, "0 to 100"),
                             ({"path": good, "note": 3}, "note")):
            with self.subTest(params):
                self.assertIn(said, self.executor.objection("file.view", params))
        self.assertIsNone(self.executor.objection("file.view", {"path": good, "page": 2, "area": {"left": 10, "right": 60}}))
        self.assertIn("file.view", executor_win.COMMAND_SPECS)

    def test_without_a_connection_nothing_is_read(self) -> None:
        self.executor.send_image = None
        result = self.view(str(self.folder / "no-esta.png"))
        self.assertIn("not connected", result["error"])

    def test_a_file_swapped_while_it_was_drawn_is_not_sent(self) -> None:
        asked: list = []
        self.executor.still_accepted = lambda name, params: asked.append(name) or False
        result = self.view(self.file("a.png", png(64, 64)))
        self.assertEqual(result["error"], picture_files.CHANGED)
        self.assertEqual((asked, self.sent), (["file.view"], []))

    def test_a_script_that_answers_nonsense_sends_nothing(self) -> None:
        for out, code in ((b"hola", 0), (b'{"width":1}', 0), (b"", 9)):
            with self.subTest(out):
                with self.assertRaises(picture_files.Problem):
                    picture_files.draw(b"\x89PNG....", 1, None, lambda argv, data, wait: (out, b"", code, False))
        with self.assertRaises(picture_files.Problem) as late:
            picture_files.draw(b"\x89PNG....", 1, None, lambda argv, data, wait: (b"", b"", -1, True))
        self.assertIn("too long", str(late.exception))

    def test_the_script_gets_the_bytes_and_never_the_path(self) -> None:
        path = self.file("a.png", png(32, 32))
        seen: list = []
        real = self.executor._run_child

        def spy(argv, cwd, timeout_s, stdin=None, **more):
            seen.append((argv, stdin))
            return real(argv, cwd, timeout_s, stdin=stdin, **more)

        self.executor._run_child = spy
        self.assertTrue(self.view(path)["ok"])
        (argv, stdin), = seen
        self.assertEqual(stdin, Path(path).read_bytes())
        self.assertFalse([part for part in argv if "a.png" in str(part) or str(self.folder) in str(part)])


class ViewPermissionTest(unittest.TestCase):
    """Mirar una imagen es leer un archivo: mismo permiso, mismas puertas cerradas."""

    def setUp(self) -> None:
        self.folder = Path(tempfile.mkdtemp(prefix="musewin-view-ask-")).resolve()
        self.path = str(self.folder / "informe.pdf")
        Path(self.path).write_bytes(pdf("uno", "dos"))

    def test_it_goes_with_the_permission_to_read_files(self) -> None:
        self.assertEqual(modes.SAME_AS["file.view"], "file.read")
        permissions = Permissions(self.folder / "permissions.json")
        asker = Asker(Decision.DENY)
        approver = Approver(asker, None, permissions)
        self.assertIs(approver.check("file.view", {"path": self.path}), Decision.DENY)
        request, = asker.requests
        self.assertEqual((request.command, request.text), ("file.view", self.path))
        self.assertEqual(len(request.hints), 1)
        permissions.set("file.read", "deny")
        self.assertIs(approver.check("file.view", {"path": self.path}), Decision.OFF)
        permissions.set("file.read", "allow")
        self.assertIs(approver.check("file.view", {"path": self.path}), Decision.AUTO)
        self.assertEqual(len(asker.requests), 1)

    def test_every_closed_door_for_reading_is_closed_for_looking(self) -> None:
        for module in (exclusions, folder_lock, own_files, vaults):
            self.assertIn(picture_files.COMMAND, module.READS, module.__name__)
        secret = self.folder / "Privado"
        secret.mkdir()
        saved = {folder_lock.PREFIX + os.path.normcase(str(secret)): folder_lock.SHUT}
        folder_lock._cache.clear()
        self.addCleanup(folder_lock._cache.clear)
        self.assertEqual(folder_lock.refusal("file.view", {"path": str(secret / "foto.png")}, None, saved), folder_lock.REFUSAL)
        self.assertIsNone(folder_lock.refusal("file.view", {"path": self.path}, None, saved))
        self.assertEqual(vaults.refusal("file.view", {"path": r"C:\Users\x\Documents\claves.kdbx"}), vaults.REFUSAL)

    def test_other_pages_of_an_accepted_file_are_not_asked_again_unless_it_changes(self) -> None:
        asker = Asker()
        approver = Approver(asker)
        self.assertIs(approver.check("file.view", {"path": self.path}), Decision.ALLOW)
        self.assertIs(approver.check("file.view", {"path": self.path, "page": 2}), Decision.ALLOW)
        self.assertIs(approver.check("file.view", {"path": self.path, "area": {"top": 0, "bottom": 30}}), Decision.ALLOW)
        self.assertEqual(len(asker.requests), 1)
        self.assertTrue(approver.read_still_good("file.view", {"path": self.path, "area": {"top": 0, "bottom": 30}}))
        # Leer su texto es otra cosa: se pregunta aparte.
        self.assertIs(approver.check("file.text", {"path": self.path, "offset": 10}), Decision.ALLOW)
        self.assertEqual(len(asker.requests), 2)
        # Otro archivo puesto en su sitio no es el que aceptó.
        Path(self.path).write_bytes(pdf("otro", "distinto", "y mas largo"))
        self.assertIs(approver.check("file.view", {"path": self.path, "page": 2}), Decision.ALLOW)
        self.assertEqual(len(asker.requests), 3)
        approver.check("file.view", {"path": self.path, "page": 3})
        Path(self.path).write_bytes(pdf("cambiado mientras se dibujaba"))
        self.assertFalse(approver.read_still_good("file.view", {"path": self.path, "page": 3}))

    def test_what_the_owner_reads_about_it(self) -> None:
        title, detail = describe("file.view", {"path": self.path})
        self.assertEqual((title, detail), ("Muse quiere ver esta imagen o este documento de tu PC:", self.path))
        self.assertEqual(presentation("file.view", {"path": self.path})["text"], self.path)
        self.assertEqual(summary("file.view", {"path": self.path, "page": 4}), f"{self.path} @4")
        self.assertEqual(summary("file.view", {"path": self.path}), f"{self.path} @1")
        # «No volver a preguntar» por un archivo vale para leerlo de cualquier forma.
        self.assertEqual(rule_for("file.view", {"path": self.path}), rule_for("file.text", {"path": self.path}))


if __name__ == "__main__":
    unittest.main()
