"""Leer el texto de un documento (``file.doc``). Todo con documentos inventados, en carpetas temporales."""

from __future__ import annotations

import io
import os
import tempfile
import unittest
import zipfile
from pathlib import Path

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))     # también lanzadas desde la raíz del repo

os.environ.setdefault("MUSEGADGET_STATE_DIR", tempfile.mkdtemp(prefix="musewin-doc-state-"))

from musewin import doc_files, exclusions, folder_lock, own_files, vaults  # noqa: E402
from musewin import permissions as modes  # noqa: E402
from musewin.approvals import Approver, Decision, describe, presentation, rule_for, summary  # noqa: E402
from musewin import executor_win  # noqa: E402
from musewin.executor_win import WindowsExecutor  # noqa: E402
from musewin.permissions import Permissions  # noqa: E402

from tests.test_picture_files import Asker, locked, pdf  # noqa: E402

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
S = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
A = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
P = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
RELS = 'xmlns="http://schemas.openxmlformats.org/package/2006/relationships"'


def package(pieces: dict) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as made:
        for name, text in pieces.items():
            made.writestr(name, text if isinstance(text, bytes) else text.encode("utf-8"))
    return out.getvalue()


def para(text: str, style: str = "", item: bool = False) -> str:
    props = (f'<w:pStyle w:val="{style}"/>' if style else "") + ("<w:numPr/>" if item else "")
    return f"<w:p>{'<w:pPr>' + props + '</w:pPr>' if props else ''}<w:r><w:t>{text}</w:t></w:r></w:p>"


def docx(body: str, **more: str) -> bytes:
    return package({"word/document.xml": f"<w:document {W}><w:body>{body}</w:body></w:document>",
                    **{f"word/{name}.xml": text for name, text in more.items()}})


def a_word_file() -> bytes:
    table = ("<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Concepto</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>Importe</w:t></w:r></w:p></w:tc></w:tr>"
             "<w:tr><w:tc><w:p><w:r><w:t>Alquiler</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>950,00 €</w:t></w:r></w:p></w:tc></w:tr></w:tbl>")
    body = (para("Contrato de prueba", "Ttulo1") + para("Primera cláusula con acentos: añadir, según, pingüino.")
            + "<w:p><w:r><w:t>Dos</w:t></w:r><w:r><w:tab/><w:t>trozos</w:t><w:br/><w:t>y otra línea</w:t></w:r></w:p>"
            + para("un punto de la lista", item=True) + table
            + "<w:sdt><w:sdtContent>" + para("dentro de un control") + "</w:sdtContent></w:sdt>" + para("   "))
    notes = f'<w:footnotes {W}><w:footnote>{para("una nota al pie")}</w:footnote></w:footnotes>'
    return docx(body, footnotes=notes)


def cell(ref: str, value: str = "", kind: str = "", style: int = 0, formula: str = "") -> str:
    inner = (f"<f>{formula}</f>" if formula else "") + (f"<v>{value}</v>" if value != "" else "")
    return f'<c r="{ref}"{f" t=\"{kind}\"" if kind else ""}{f" s=\"{style}\"" if style else ""}>{inner}</c>'


def sheet(*rows: tuple) -> str:
    return (f"<worksheet {S}><sheetData>"
            + "".join(f'<row r="{number}">{"".join(cells)}</row>' for number, cells in rows) + "</sheetData></worksheet>")


def xlsx(sheets: dict, strings: tuple = (), hidden: tuple = (), from_1904: bool = False) -> bytes:
    names = list(sheets)
    book = (f"<workbook {S} {R}>{'<workbookPr date1904=\"1\"/>' if from_1904 else ''}<sheets>"
            + "".join(f'<sheet name="{name}" sheetId="{index}" r:id="rId{index}"{" state=\"hidden\"" if name in hidden else ""}/>'
                      for index, name in enumerate(names, 1)) + "</sheets></workbook>")
    rels = (f"<Relationships {RELS}>"
            + "".join(f'<Relationship Id="rId{index}" Type="x/worksheet" Target="worksheets/sheet{index}.xml"/>'
                      for index in range(1, len(names) + 1)) + "</Relationships>")
    styles = (f'<styleSheet {S}><numFmts count="2"><numFmt numFmtId="164" formatCode="dd/mm/yyyy hh:mm"/>'
              '<numFmt numFmtId="165" formatCode="#,##0.00 &quot;m&quot;"/></numFmts><cellXfs>'
              '<xf numFmtId="0"/><xf numFmtId="14"/><xf numFmtId="164"/><xf numFmtId="165"/><xf numFmtId="20"/></cellXfs></styleSheet>')
    shared = f"<sst {S}>" + "".join(f"<si><t>{text}</t></si>" for text in strings) + "</sst>"
    return package({"xl/workbook.xml": book, "xl/_rels/workbook.xml.rels": rels, "xl/styles.xml": styles,
                    "xl/sharedStrings.xml": shared,
                    **{f"xl/worksheets/sheet{index}.xml": sheets[name] for index, name in enumerate(names, 1)}})


def a_workbook() -> bytes:
    first = sheet(
        (1, (cell("A1", "0", "s"), cell("B1", "1", "s"), cell("C1", "2", "s"))),
        (2, (cell("A2", "3", "s"), cell("B2", "1234.5"), cell("C2", "46011", style=1))),
        (3, (cell("A3", "x", "inlineStr").replace("<v>x</v>", "<is><t>texto\ncon salto</t></is>"), cell("B3", "0.30000000000000004"),
             cell("C3", "46011.75", style=2))),
        (5, (cell("B5", "1235", formula="SUM(B2:B3)"), cell("D5", "1", "b"), cell("E5", "12.5", style=3), cell("F5", "0.5", style=4))),
        (6, (cell("A6", formula="HOY()"),)),
    )
    return xlsx({"Gastos": first, "Vacía": sheet(), "Oculta": sheet((1, (cell("A1", "7"),)))},
                strings=("Concepto", "Importe", "Fecha", "Alquiler"), hidden=("Oculta",))


def slide(*texts: str, table: bool = False) -> str:
    shapes = "".join(f"<p:sp><p:txBody><a:p><a:r><a:t>{text}</a:t></a:r></a:p></p:txBody></p:sp>" for text in texts)
    grid = ("<p:graphicFrame><a:graphic><a:graphicData><a:tbl><a:tr><a:tc><a:txBody><a:p><a:r><a:t>Q1</a:t></a:r></a:p></a:txBody></a:tc>"
            "<a:tc><a:txBody><a:p><a:r><a:t>120</a:t></a:r></a:p></a:txBody></a:tc></a:tr></a:tbl></a:graphicData></a:graphic></p:graphicFrame>"
            if table else "")
    return f"<p:sld {P} {A}><p:cSld><p:spTree>{shapes}{grid}</p:spTree></p:cSld></p:sld>"


def pptx(slides: list, notes: dict | None = None) -> bytes:
    deck = (f"<p:presentation {P} {R}><p:sldIdLst>"
            + "".join(f'<p:sldId id="{255 + index}" r:id="rId{index}"/>' for index in range(1, len(slides) + 1))
            + "</p:sldIdLst></p:presentation>")
    # En el zip van al revés: el orden lo manda la presentación, no el nombre de la pieza.
    rels = (f"<Relationships {RELS}>"
            + "".join(f'<Relationship Id="rId{index}" Type="x/slide" Target="slides/slide{len(slides) + 1 - index}.xml"/>'
                      for index in range(1, len(slides) + 1))
            + '<Relationship Id="rId99" Type="x/hyperlink" Target="https://example.invalid/" TargetMode="External"/></Relationships>')
    pieces = {"ppt/presentation.xml": deck, "ppt/_rels/presentation.xml.rels": rels}
    for index, text in enumerate(slides, 1):
        name = f"slide{len(slides) + 1 - index}"
        pieces[f"ppt/slides/{name}.xml"] = text
        if notes and index in notes:
            pieces[f"ppt/slides/_rels/{name}.xml.rels"] = (
                f'<Relationships {RELS}><Relationship Id="rId1" Type="x/notesSlide" Target="../notesSlides/n{index}.xml"/></Relationships>')
            pieces[f"ppt/notesSlides/n{index}.xml"] = slide(notes[index], str(index))
    return package(pieces)


class DocTest(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(tempfile.mkdtemp(prefix="musewin-doc-")).resolve()
        self.executor = WindowsExecutor()

    def file(self, name: str, data: bytes) -> str:
        path = self.folder / name
        path.write_bytes(data)
        return str(path)

    def doc(self, path: str, **params) -> dict:
        return self.executor.run("file.doc", {"path": path, **params})

    def text(self, name: str, data: bytes, **params) -> dict:
        result = self.doc(self.file(name, data), **params)
        self.assertTrue(result["ok"], result)
        return result["payload"]

    def problem(self, name: str, data: bytes, **params) -> str:
        result = self.doc(self.file(name, data), **params)
        self.assertFalse(result["ok"], result)
        return result["error"]

    def test_a_word_file_reads_as_its_text_in_order(self) -> None:
        got = self.text("contrato.docx", a_word_file())
        self.assertEqual(("word", 1, 1, 1), (got["kind"], got["part"], got["parts"], got["through"]))
        self.assertNotIn("next", got)
        self.assertEqual([
            "# Contrato de prueba",
            "Primera cláusula con acentos: añadir, según, pingüino.",
            "Dos\ttrozos", "y otra línea",
            "- un punto de la lista",
            "Concepto | Importe",
            "Alquiler | 950,00 €",
            "dentro de un control",
            "[Footnotes]", "una nota al pie",
        ], got["text"].split("\n"))

    def test_a_long_word_file_comes_in_parts_and_says_which_is_next(self) -> None:
        body = "".join(para(f"Párrafo {number} " + "palabra " * 120) for number in range(1, 201))
        first = self.text("largo.docx", docx(body))
        self.assertGreater(first["parts"], 3)
        self.assertLessEqual(len(first["text"]), doc_files.MAX_TEXT_CHARS)
        self.assertEqual({"part": first["through"] + 1}, first["next"])
        self.assertTrue(first["text"].startswith("Párrafo 1 "))
        seen, part = first["text"], first["next"]["part"]
        while True:
            more = self.text("largo.docx", docx(body), part=part)
            seen += "\n" + more["text"]
            if "next" not in more:
                break
            part = more["next"]["part"]
        for number in (1, 57, 133, 200):
            self.assertIn(f"Párrafo {number} palabra", seen)      # nada se pierde entre una parte y la siguiente
        self.assertEqual(200, seen.count("Párrafo "))
        self.assertIn("there is no part", self.problem("largo.docx", docx(body), part=first["parts"] + 1))

    def test_a_workbook_reads_one_sheet_at_a_time_with_dates_as_dates(self) -> None:
        got = self.text("gastos.xlsx", a_workbook())
        self.assertEqual(("excel", 1, 3, "Gastos"), (got["kind"], got["part"], got["parts"], got["sheet"]))
        self.assertEqual(["Gastos", "Vacía", "Oculta (hidden)"], got["sheets"])
        self.assertEqual({"part": 2}, got["next"])
        self.assertEqual([
            "row\tA\tB\tC\tD\tE\tF",
            "1\tConcepto\tImporte\tFecha",
            "2\tAlquiler\t1234.5\t2025-12-20",
            "3\ttexto con salto\t0.3\t2025-12-20 18:00:00",
            "5\t\t1235\t\tTRUE\t12.5\t12:00:00",       # la fila 4, vacía, no sale; una fórmula da su valor
            "6\t=HOY()",                                 # y si no lo tiene guardado, la fórmula
        ], got["text"].split("\n"))
        empty = self.text("gastos.xlsx", a_workbook(), part=2)
        self.assertEqual(("", "this sheet has no cells with anything in them"), (empty["text"], empty["note"]))
        self.assertEqual("row\tA\n1\t7", self.text("gastos.xlsx", a_workbook(), part=3)["text"])
        self.assertNotIn("next", self.text("gastos.xlsx", a_workbook(), part=3))
        said = self.problem("gastos.xlsx", a_workbook(), part=4)
        self.assertIn("there is no sheet 4", said)
        self.assertIn("Gastos, Vacía, Oculta (hidden)", said)

    def test_a_long_sheet_goes_on_from_the_row_it_says(self) -> None:
        rows = tuple((number, (cell(f"A{number}", str(number)), cell(f"B{number}", "0", "s"))) for number in range(1, 5001))
        book = xlsx({"Datos": sheet(*rows)}, strings=("fila",))
        first = self.text("datos.xlsx", book)
        self.assertEqual({"part": 1, "row": doc_files.MAX_ROWS_SHOWN + 1}, first["next"])
        self.assertEqual(doc_files.MAX_ROWS_SHOWN + 1, len(first["text"].split("\n")))
        second = self.text("datos.xlsx", book, **first["next"])
        self.assertTrue(second["text"].split("\n")[1].startswith(f"{doc_files.MAX_ROWS_SHOWN + 1}\t"))
        last = self.text("datos.xlsx", book, row=4999)
        self.assertEqual(["row\tA\tB", "4999\t4999\tfila", "5000\t5000\tfila"], last["text"].split("\n"))
        self.assertNotIn("next", last)
        self.assertEqual("this sheet has nothing from row 6000 on", self.text("datos.xlsx", book, row=6000)["note"])

    def test_a_very_wide_sheet_says_what_it_leaves_out(self) -> None:
        wide = sheet((1, tuple(cell(f"{doc_files._letters(column)}1", str(column)) for column in range(80))))
        got = self.text("ancha.xlsx", xlsx({"Ancha": wide}))
        self.assertEqual("columns after BH are not shown", got["cut"])
        self.assertEqual(doc_files.MAX_COLUMNS + 1, len(got["text"].split("\n")[1].split("\t")))
        self.assertEqual(("A", "Z", "AA", "BH", "XFD"), tuple(doc_files._letters(n) for n in (0, 25, 26, 59, 16383)))
        self.assertEqual((0, 27, 16383, -1), tuple(doc_files._column(ref) for ref in ("A1", "AB12", "XFD9", "ZZZZ1")))

    def test_dates_follow_the_way_excel_counts(self) -> None:
        self.assertEqual("1900-01-01", doc_files._date_text(1, False, False))
        self.assertEqual("1900-03-01", doc_files._date_text(61, False, False))
        self.assertEqual("2025-12-20", doc_files._date_text(46011, False, False))
        self.assertEqual("1904-01-02", doc_files._date_text(1, False, True))
        self.assertEqual("06:00:00", doc_files._date_text(0.25, True, False))
        self.assertIsNone(doc_files._date_text(9e12, False, False))
        for code, is_date in (("dd/mm/yyyy", True), ("mm:ss.0", True), ("[h]:mm", True), ("mmm-yy", True), ("General", False),
                              ('#,##0.00 "m"', False), ("0.00E+00", False), ('0 "días"', False), ("#,##0.00\\ [$€-1]", False)):
            self.assertEqual(is_date, doc_files._is_date_format(code), code)
        book = xlsx({"H": sheet((1, (cell("A1", "1", style=1),)))}, from_1904=True)
        self.assertEqual("row\tA\n1\t1904-01-02", self.text("mac.xlsx", book)["text"])

    def test_a_presentation_reads_slide_by_slide_in_its_own_order(self) -> None:
        deck = pptx([slide("Resultados del año", "Subtítulo"), slide("Ventas", table=True), slide()], notes={2: "decir la cifra despacio"})
        got = self.text("ventas.pptx", deck)
        self.assertEqual(("powerpoint", 1, 3, 3), (got["kind"], got["part"], got["parts"], got["through"]))
        self.assertEqual(
            "--- Slide 1 ---\nResultados del año\nSubtítulo\n\n"
            "--- Slide 2 ---\nVentas\nQ1 | 120\n[Notes]\ndecir la cifra despacio\n\n"
            "--- Slide 3 ---\n(no text on this slide)", got["text"])
        self.assertTrue(self.text("ventas.pptx", deck, part=3)["text"].startswith("--- Slide 3 ---"))
        self.assertIn("there is no slide 4", self.problem("ventas.pptx", deck, part=4))

    def test_a_pdf_is_read_with_windows_text_recognition(self) -> None:
        document = pdf("Factura 2026-001 Total 1234", "Segunda pagina condiciones", "tres", "cuatro", "cinco", "seis",
                       "Ultima pagina del informe")
        got = self.text("factura.pdf", document)
        self.assertEqual(("pdf", 1, 7, doc_files.PDF_PAGES), (got["kind"], got["part"], got["parts"], got["through"]))
        self.assertEqual({"part": doc_files.PDF_PAGES + 1}, got["next"])
        self.assertEqual(doc_files.OCR_NOTE, got["note"])
        self.assertIn("--- Page 1 ---", got["text"])
        self.assertIn("Factura", got["text"])
        self.assertIn("1234", got["text"])
        self.assertIn("--- Page 2 ---\nSegunda", got["text"])
        rest = self.text("factura.pdf", document, **got["next"])
        self.assertEqual((6, 7), (rest["part"], rest["through"]))
        self.assertNotIn("next", rest)
        # Una palabra suelta en una hoja en blanco puede salir mal leída: es reconocimiento óptico, y se avisa.
        self.assertIn("--- Page 7 ---", rest["text"])
        self.assertIn("Ultima pagina del informe", rest["text"])
        self.assertIn("there is no page 8: that PDF has 7 pages", self.problem("factura.pdf", document, part=8))

    def test_what_cannot_be_read_is_said(self) -> None:
        self.assertIn("password", self.problem("cerrado.pdf", locked(pdf("secreto"))))
        self.assertIn("could not be opened", self.problem("roto.pdf", b"%PDF-1.4\nesto no es un pdf"))
        self.assertIn("old Office file", self.problem("viejo.doc", doc_files._OLE + b"\x00" * 600))
        self.assertIn("file.text", self.problem("notas.txt", b"solo texto"))
        self.assertIn("damaged", self.problem("cortado.docx", a_word_file()[:400]))
        self.assertIn("not a Word, Excel or PowerPoint", self.problem("otro.zip", package({"hola.txt": "hola"})))
        self.assertIn("OpenDocument", self.problem("libre.odt", package({"mimetype": "x", "content.xml": "<a/>"})))
        self.assertIn("damaged", self.problem("malo.docx", package({"word/document.xml": "<w:document"})))
        self.assertEqual("that file is empty", self.problem("vacio.docx", b""))
        self.assertIn("folder", self.doc(str(self.folder))["error"])
        self.assertIn("no file", self.doc(str(self.folder / "no-existe.docx"))["error"])
        self.assertEqual("this document has no text in it", self.text("blanco.docx", docx(para("  ")))["note"])

    def test_a_document_made_to_hurt_is_not_read(self) -> None:
        bomb = ('<?xml version="1.0"?><!DOCTYPE w [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;">]>'
                f"<w:document {W}><w:body><w:p><w:r><w:t>&b;</w:t></w:r></w:p></w:body></w:document>")
        self.assertIn("in a way Office does not use", self.problem("entidades.docx", package({"word/document.xml": bomb})))
        wide = f"<w:document {W}><w:body>{para('hola')}</w:body></w:document>".encode("utf-16")
        self.assertIn("in a way Office does not use", self.problem("utf16.docx", package({"word/document.xml": wide})))
        # Una pieza que descomprimida no cabe: se dice, sin abrirla entera.
        huge = f"<w:document {W}><w:body>".encode() + b" " * (doc_files.MAX_PART_BYTES + 10) + b"</w:body></w:document>"
        self.assertIn("too big to read here", self.problem("bomba.docx", package({"word/document.xml": huge})))
        # Un enlace hacia fuera del documento, o hacia arriba, no se sigue.
        deck = pptx([slide("una")])
        outside = package({"ppt/presentation.xml": f'<p:presentation {P} {R}><p:sldIdLst><p:sldId id="1" r:id="rId1"/></p:sldIdLst></p:presentation>',
                           "ppt/_rels/presentation.xml.rels": f'<Relationships {RELS}><Relationship Id="rId1" Target="../../../secreto.xml"/></Relationships>'})
        self.assertEqual("this document has no text in it", self.text("fuera.pptx", outside)["note"])
        self.assertEqual(1, self.text("normal.pptx", deck)["parts"])

    def test_a_bad_request_is_answered_without_reading_anything(self) -> None:
        path = self.file("contrato.docx", a_word_file())
        for params, said in (({"part": 0}, "part must be"), ({"part": "2"}, "part must be"), ({"part": True}, "part must be"),
                             ({"row": -1}, "row must be"), ({"row": 2.5}, "row must be")):
            self.assertIn(said, self.executor.objection("file.doc", {"path": path, **params}), params)
        self.assertIn("absolute", self.executor.objection("file.doc", {"path": "contrato.docx"}))
        self.assertIn("absolute", self.executor.objection("file.doc", {}))
        self.assertIsNone(self.executor.objection("file.doc", {"path": path, "part": 2, "row": 10}))

    def test_a_file_swapped_while_it_was_read_is_not_returned(self) -> None:
        self.executor.still_accepted = lambda name, params: False
        result = self.doc(self.file("contrato.docx", a_word_file()))
        self.assertEqual((False, doc_files.CHANGED), (result["ok"], result["error"]))

    def test_the_pdf_script_gets_the_bytes_and_never_the_path(self) -> None:
        path, seen = self.file("factura.pdf", pdf("uno")), {}
        real = self.executor._run_child

        def spy(argv, cwd, timeout_s, stdin=None, **more):
            seen.update(argv=argv, stdin=stdin)
            return real(argv, cwd, timeout_s, stdin=stdin, **more)

        self.executor._run_child = spy
        self.assertTrue(self.doc(path)["ok"])
        self.assertNotIn(path, " ".join(seen["argv"]))
        self.assertNotIn("factura", " ".join(seen["argv"]))
        self.assertTrue(seen["stdin"].startswith(b"%PDF-"))

    def test_the_log_says_what_kind_and_how_much_never_what_or_where(self) -> None:
        path = self.file("contrato.docx", a_word_file())
        with self.assertLogs("musewin.executor_win", level="INFO") as logs:
            self.assertTrue(self.doc(path)["ok"])
        said = "\n".join(logs.output)
        self.assertIn("file.doc: word, part 1 of 1", said)
        for secret in ("contrato", "Alquiler", "cláusula", str(self.folder)):
            self.assertNotIn(secret, said)

    def test_a_script_that_answers_nonsense_gives_nothing(self) -> None:
        document = pdf("uno")
        for out, code, said in ((b"hola", 0, "could not read"), (b'{"pages": 1}', 0, "could not read"),
                                (b"", 6, "no text recognition"), (b"", 9, "code 9"), (b"", 3, "password")):
            with self.assertRaises(doc_files.Problem) as raised:
                doc_files.extract(document, 1, 1, lambda argv, data, seconds: (out, b"", code, False))
            self.assertIn(said, str(raised.exception))
        with self.assertRaises(doc_files.Problem) as raised:
            doc_files.extract(document, 1, 1, lambda argv, data, seconds: (b"", b"", 0, True))
        self.assertIn("too long", str(raised.exception))
        blank = b'{"pages": 2, "read": [{"page": 1, "text": ""}, {"page": 2, "text": "algo"}]}'
        got = doc_files.extract(document, 1, 1, lambda argv, data, seconds: (blank, b"", 0, False))
        self.assertIn("--- Page 1 ---\n(no text was recognised on this page", got["text"])
        self.assertIn("--- Page 2 ---\nalgo", got["text"])


class DocPermissionTest(unittest.TestCase):
    """Sacar el texto de un documento es leer un archivo: mismo permiso, mismas puertas cerradas."""

    def setUp(self) -> None:
        self.folder = Path(tempfile.mkdtemp(prefix="musewin-doc-ask-")).resolve()
        self.path = str(self.folder / "informe.docx")
        Path(self.path).write_bytes(a_word_file())

    def test_it_goes_with_the_permission_to_read_files(self) -> None:
        self.assertEqual(modes.SAME_AS["file.doc"], "file.read")
        self.assertIn("file.doc", executor_win.COMMAND_SPECS)
        permissions = Permissions(self.folder / "permissions.json")
        asker = Asker(Decision.DENY)
        approver = Approver(asker, None, permissions)
        self.assertIs(approver.check("file.doc", {"path": self.path}), Decision.DENY)
        request, = asker.requests
        self.assertEqual((request.command, request.text), ("file.doc", self.path))
        permissions.set("file.read", "deny")
        self.assertIs(approver.check("file.doc", {"path": self.path}), Decision.OFF)
        permissions.set("file.read", "allow")
        self.assertIs(approver.check("file.doc", {"path": self.path}), Decision.AUTO)
        self.assertEqual(len(asker.requests), 1)

    def test_every_closed_door_for_reading_is_closed_for_documents(self) -> None:
        for module in (exclusions, folder_lock, own_files, vaults):
            self.assertIn(doc_files.COMMAND, module.READS, module.__name__)
        secret = self.folder / "Privado"
        secret.mkdir()
        saved = {folder_lock.PREFIX + os.path.normcase(str(secret)): folder_lock.SHUT}
        folder_lock._cache.clear()
        self.addCleanup(folder_lock._cache.clear)
        self.assertEqual(folder_lock.refusal("file.doc", {"path": str(secret / "nominas.xlsx")}, None, saved), folder_lock.REFUSAL)
        self.assertIsNone(folder_lock.refusal("file.doc", {"path": self.path}, None, saved))
        self.assertEqual(vaults.refusal("file.doc", {"path": r"C:\Users\x\Documents\claves.kdbx"}), vaults.REFUSAL)

    def test_other_parts_of_an_accepted_document_are_not_asked_again_unless_it_changes(self) -> None:
        asker = Asker()
        approver = Approver(asker)
        self.assertIs(approver.check("file.doc", {"path": self.path}), Decision.ALLOW)
        self.assertIs(approver.check("file.doc", {"path": self.path, "part": 2}), Decision.ALLOW)
        self.assertIs(approver.check("file.doc", {"path": self.path, "part": 1, "row": 2001}), Decision.ALLOW)
        self.assertEqual(len(asker.requests), 1)
        self.assertTrue(approver.read_still_good("file.doc", {"path": self.path, "part": 2}))
        # Mirarlo como imagen es otra cosa: se pregunta aparte.
        self.assertIs(approver.check("file.view", {"path": self.path, "page": 2}), Decision.ALLOW)
        self.assertEqual(len(asker.requests), 2)
        # Otro archivo puesto en su sitio no es el que aceptó.
        Path(self.path).write_bytes(docx(para("otro documento, más largo que el anterior")))
        self.assertIs(approver.check("file.doc", {"path": self.path, "part": 2}), Decision.ALLOW)
        self.assertEqual(len(asker.requests), 3)

    def test_what_the_owner_reads_about_it(self) -> None:
        title, detail = describe("file.doc", {"path": self.path, "part": 3})
        self.assertEqual(("Muse quiere leer este archivo de tu PC:", self.path), (title, detail))
        self.assertEqual({"text": self.path, "action": ""}, presentation("file.doc", {"path": self.path}))
        self.assertEqual(f"{self.path} @3", summary("file.doc", {"path": self.path, "part": 3}))
        self.assertEqual(f"{self.path} @1", summary("file.doc", {"path": self.path}))
        self.assertEqual("file.read", rule_for("file.doc", {"path": self.path})["command"])


if __name__ == "__main__":
    unittest.main()
