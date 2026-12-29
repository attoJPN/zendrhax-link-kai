"""El aviso de cambios en el SDK de Meta (``tools/sdk.py``), con un repositorio de mentira y sin red."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("sdk_notice", ROOT / "tools" / "sdk.py")
sdk = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sdk)
OLD, NEW, RUN = "a" * 40, "b" * 40, "https://example.invalid/run"


def report(latest: str = NEW, **more) -> dict:
    return {"base": OLD, "head": NEW, "latest": latest, "commits": [["bbbbbbb", "2026-12-29", "linux: x"]],
            "commit_count": 1, "files": ["linux/x.py"], "file_count": 1, **more}


def issue(number: int, told: str, result: str = "success", state: str = "open", who: str = sdk.BOT) -> dict:
    return {"number": number, "state": state, "user": {"login": who}, "body": f"<!-- sdk {told} {result} -->\nhola"}


class CopyTest(unittest.TestCase):
    """Mirar y traer, con un Meta de mentira en una carpeta temporal."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.meta, self.vendor = Path(folder.name, "meta"), Path(folder.name, "vendor")
        self.meta.mkdir()
        self.git("init", "--quiet", "--initial-branch=main")
        self.git("config", "uploadpack.allowFilter", "true")
        self.first = self.commit("primero", {"linux/a.py": "uno\n", "linux/viejo.py": "x\n", "protocols/README.md": "p\n",
                                             "LICENSE": "l\n", "esp32/main.c": "c\n"})
        self.vendor.mkdir()
        (self.vendor / "VENDORED.txt").write_bytes(f"Origen: x\r\nCommit: {self.first} (2026-01-01)\r\nNo editar\r\n".encode())
        patch = mock.patch.object(sdk, "VENDOR", self.vendor)
        patch.start()
        self.addCleanup(patch.stop)
        self.source = self.meta.as_uri()

    def git(self, *args: str) -> str:
        env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
               **{f"GIT_{who}_{what}": value for who in ("AUTHOR", "COMMITTER")
                  for what, value in (("NAME", "x"), ("EMAIL", "x@example.invalid"), ("DATE", "2026-12-29T12:00:00Z"))}}
        return subprocess.run(["git", "-C", str(self.meta), *args], check=True, capture_output=True, env=env,
                              encoding="utf-8").stdout.strip()

    def commit(self, subject: str, files: dict[str, str | None]) -> str:
        for name, text in files.items():
            path = self.meta / name
            if text is None:
                path.unlink()
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text.encode())
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", subject)
        return self.git("rev-parse", "HEAD")

    def test_only_what_the_app_uses_counts(self) -> None:
        self.assertEqual(sdk.look(self.source)["latest"], "")
        self.commit("esp32: nada nuestro", {"esp32/main.c": "otra\n"})
        self.assertEqual((sdk.look(self.source)["latest"], sdk.look(self.source)["commit_count"]), ("", 0))
        ours = self.commit("linux: `algo` para @alguien (#12)", {"linux/a.py": "dos\n"})
        head = self.commit("esp32: más", {"esp32/main.c": "otra más\n"})
        seen = sdk.look(self.source)
        self.assertEqual((seen["base"], seen["head"], seen["latest"]), (self.first, head, ours))
        self.assertEqual(seen["commits"], [[ours[:7], "2026-12-29", "linux: 'algo' para @alguien (#12)"]])
        self.assertEqual(seen["files"], ["linux/a.py"])
        self.assertEqual(sdk.look(self.source, base=ours)["latest"], "")

    def test_the_copy_ends_up_exactly_as_meta_has_it(self) -> None:
        sdk.apply(self.first, self.source)
        self.assertTrue((self.vendor / "linux" / "viejo.py").exists())
        head = self.commit("linux: quita uno", {"linux/a.py": "dos\nlineas\n", "linux/viejo.py": None})
        self.assertEqual(sdk.apply(source=self.source), head)
        self.assertEqual((self.vendor / "linux" / "a.py").read_bytes(), b"dos\nlineas\n")
        self.assertEqual(sorted(path.name for path in self.vendor.iterdir()), ["LICENSE", "VENDORED.txt", "linux", "protocols"])
        self.assertFalse((self.vendor / "linux" / "viejo.py").exists())
        self.assertEqual((self.vendor / "VENDORED.txt").read_bytes().decode(),
                         f"Origen: x\r\nCommit: {head} (2026-12-29)\r\nNo editar\r\n")
        self.assertEqual(sdk.look(self.source)["latest"], "")

    def test_a_commit_that_is_not_there_leaves_the_copy_alone(self) -> None:
        sdk.apply(self.first, self.source)
        before = (self.vendor / "VENDORED.txt").read_bytes()
        with self.assertRaises(subprocess.CalledProcessError):
            sdk.apply("c" * 40, self.source)
        for odd in ("main", "--output=x", "abc"):
            with self.assertRaises(SystemExit):
                sdk.apply(odd, self.source)
            with self.assertRaises(SystemExit):
                sdk.look(self.source, base=odd)
        self.assertEqual((self.vendor / "VENDORED.txt").read_bytes(), before)
        self.assertEqual((self.vendor / "linux" / "a.py").read_bytes(), b"uno\n")

    def test_the_real_copy_says_where_it_comes_from(self) -> None:
        text = (ROOT / "vendor" / "muse-gadget-sdk" / "VENDORED.txt").read_text(encoding="utf-8")
        self.assertIsNotNone(sdk._VENDORED.search(text))


class NoticeTest(unittest.TestCase):
    def test_when_there_is_something_to_say(self) -> None:
        for why, latest, issues, step in (
            ("al día y sin aviso", "", [], "none"),
            ("al día, con el aviso abierto", "", [issue(1, NEW)], "close"),
            ("al día, con el aviso ya cerrado", "", [issue(1, NEW, state="closed")], "none"),
            ("nuevo", NEW, [], "test"),
            ("ya dicho", NEW, [issue(1, NEW)], "none"),
            ("ya dicho, y falla", NEW, [issue(1, NEW, "failure")], "none"),
            ("dicho, pero sin probar", NEW, [issue(1, NEW, "unknown")], "test"),
            ("el dueño lo cerró", NEW, [issue(1, NEW, state="closed")], "none"),
            ("el dueño lo cerró sin probar", NEW, [issue(1, NEW, "unknown", "closed")], "none"),
            ("hay más desde el abierto", NEW, [issue(1, OLD)], "test"),
            ("hay más desde el cerrado", NEW, [issue(1, OLD, state="closed")], "test"),
            ("manda el último aviso", NEW, [issue(1, OLD, state="closed"), issue(2, NEW)], "none"),
            ("lo escribió otra persona", NEW, [issue(1, NEW, who="otra")], "test"),
        ):
            with self.subTest(why):
                self.assertEqual(sdk.next_step(report(latest), issues), step)

    def test_what_meta_writes_cannot_call_anyone_or_leave_its_block(self) -> None:
        subject = sdk.plain("``` fuera\n@alguien #12\u202e <!-- sdk " + "x" * 300)
        self.assertNotIn("`", subject)
        self.assertNotIn("\n", subject)
        self.assertNotIn("\u202e", subject)
        text = sdk.body(report(commits=[["bbbbbbb", "2026-12-29", subject]]), "success", RUN)
        self.assertEqual(text.count("```"), 4)
        self.assertEqual(sdk._MARK.search(text).groups(), (NEW, "success"))

    def test_the_result_is_told_as_it_was(self) -> None:
        for result, told, mark in (("success", "pasan todas", "success"), ("failure", "algo falla", "failure"),
                                   ("", "no llegaron a terminar", "unknown"), ("skipped", "no llegaron", "unknown")):
            text = sdk.body(report(), result, RUN)
            self.assertIn(told, text)
            self.assertEqual(sdk._MARK.search(text)[2], mark)
        self.assertIn("… y 9 más", sdk.body(report(commit_count=10), "success", RUN))

    def tell(self, latest: str, issues: list[dict], result: str = "success") -> list[tuple]:
        calls = []

        def gh(*args, sent=None):
            calls.append((args, sent))
            return issues if sent is None else {"html_url": "url"}
        with mock.patch.object(sdk, "gh", gh):
            sdk.tell("o/r", report(latest), result, RUN)
        return calls[1:]            # la primera solo lee

    def test_one_issue_is_opened_kept_up_to_date_and_closed(self) -> None:
        (args, sent), = self.tell(NEW, [])
        self.assertEqual((args, sent["title"]), (("repos/o/r/issues",), sdk.TITLE))
        comment, edit = self.tell(NEW, [issue(7, OLD)])
        self.assertEqual(comment[0], ("repos/o/r/issues/7/comments",))
        self.assertEqual(edit[0], ("--method", "PATCH", "repos/o/r/issues/7"))
        self.assertEqual(list(edit[1]), ["body"])
        (args, sent), = self.tell(NEW, [issue(7, NEW, "unknown")])       # el mismo cambio, ya probado: sin otro aviso
        self.assertEqual((args[1], list(sent)), ("PATCH", ["body"]))
        self.assertEqual(self.tell("", [issue(7, NEW)])[-1][1]["state"], "closed")
        self.assertEqual(self.tell(NEW, [issue(7, NEW)]), [])

    def test_a_rehearsal_writes_no_issue(self) -> None:
        env = {"SDK_REHEARSAL": "true", "SDK_REPORT": json.dumps(report()), "SDK_RUN": RUN, "SDK_RESULT": "failure"}
        with mock.patch.dict(os.environ, env), mock.patch.object(sdk, "gh", side_effect=AssertionError), \
                mock.patch("sys.argv", ["sdk.py", "tell"]), mock.patch("builtins.print") as said:
            os.environ.pop("GITHUB_STEP_SUMMARY", None)
            sdk.main()
        self.assertIn("algo falla", said.call_args[0][0])


if __name__ == "__main__":
    unittest.main()
