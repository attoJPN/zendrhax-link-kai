"""Mira si Meta cambió algo del SDK que usa la app, lo trae a ``vendor`` y avisa en una incidencia.

    python tools/sdk.py look                 # qué hay nuevo desde la copia de vendor/
    python tools/sdk.py apply                # trae lo último a vendor/ (o ``apply <commit>``)

Lo usa a diario ``.github/workflows/sdk.yml``, que además prueba la app con el SDK nuevo y llama a ``tell``. No
actualiza ni publica nada: eso lo decide el dueño después de probarlo con un Muse de verdad.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "vendor" / "muse-gadget-sdk"
SDK = "https://github.com/meta/muse-gadget-sdk"
OURS = ("linux", "protocols", "LICENSE")
BOT = "github-actions[bot]"
TITLE = "SDK de Meta: hay cambios en lo que usa la app"
MOST = 60           # cambios y archivos que caben en el aviso; el resto se cuenta
_COMMIT = re.compile(r"[0-9a-f]{40}")
_VENDORED = re.compile(r"^Commit: ([0-9a-f]{40}) \((\d{4}-\d\d-\d\d)\)", re.M)
_MARK = re.compile(r"<!-- sdk ([0-9a-f]{40}) (success|failure|unknown) -->")


def git(folder: Path, *args: str) -> bytes:
    # Sin conversiones: los archivos llegan como los publica Meta, también en Windows.
    command = ["git", "-c", "core.autocrlf=false", "-c", "core.quotepath=false", "-C", str(folder), *args]
    return subprocess.run(command, check=True, stdout=subprocess.PIPE).stdout


def clone(folder: Path, source: str) -> str:
    """El historial de Meta sin archivos (se bajan al pedirlos). Devuelve el último commit."""
    git(folder, "clone", "--quiet", "--bare", "--filter=blob:none", source, "sdk")
    return git(folder / "sdk", "rev-parse", "HEAD").decode().strip()


def plain(text: str) -> str:
    """Lo escribe otra gente: va en un bloque de texto, donde ni menciona a nadie ni enlaza, y no puede cerrarlo."""
    return "".join(char if char.isprintable() else " " for char in text.replace("`", "'"))[:140]


def look(source: str = SDK, base: str = "") -> dict:
    """Lo que cambió en las carpetas que usa la app desde ``base``, o desde la copia de ``vendor``."""
    vendored = _VENDORED.search((VENDOR / "VENDORED.txt").read_text(encoding="utf-8"))
    if vendored is None:
        raise SystemExit("VENDORED.txt does not say which commit the copy is from.")
    base = base or vendored[1]
    if not _COMMIT.fullmatch(base):
        raise SystemExit("The commit must be written in full (40 characters).")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        head = clone(Path(folder), source)
        repo = Path(folder) / "sdk"
        since = f"{base}..{head}"
        log = git(repo, "log", "--format=%H%x09%cs%x09%s", since, "--", *OURS).decode("utf-8", "replace")
        commits = [line.split("\t", 2) for line in log.splitlines()]
        files = git(repo, "diff", "--name-only", "--no-renames", base, head, "--", *OURS).decode("utf-8", "replace").splitlines()
    return {
        "base": base, "head": head, "latest": commits[0][0] if commits else "",
        "commits": [[sha[:7], date, plain(subject)] for sha, date, subject in commits[:MOST]], "commit_count": len(commits),
        "files": [plain(name) for name in files[:MOST]], "file_count": len(files),
    }


def apply(commit: str = "", source: str = SDK) -> str:
    """Cambia la copia de ``vendor`` por la de ese commit, entera: lo que Meta quitó también se quita."""
    if commit and not _COMMIT.fullmatch(commit):
        raise SystemExit("The commit must be written in full (40 characters).")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        commit = commit or clone(Path(folder), source)
        if not (Path(folder) / "sdk").exists():
            clone(Path(folder), source)
        repo, fresh = Path(folder) / "sdk", Path(folder) / "fresh"
        date = git(repo, "log", "-1", "--format=%cs", commit).decode().strip()
        with tarfile.open(fileobj=io.BytesIO(git(repo, "archive", "--format=tar", commit, "--", *OURS))) as packed:
            packed.extractall(fresh, filter="data")
        # Todo está ya aquí: solo entonces se toca la copia.
        for name in OURS:
            old = VENDOR / name
            shutil.rmtree(old) if old.is_dir() else old.unlink(missing_ok=True)
            shutil.move(fresh / name, old)
    note = VENDOR / "VENDORED.txt"
    text = note.read_bytes().decode("utf-8")
    note.write_bytes(_VENDORED.sub(f"Commit: {commit} ({date})", text).encode("utf-8"))
    return commit


def last_notice(issues: list[dict]) -> tuple[dict | None, str, str]:
    """El último aviso de este programa, con el commit del que hablaba y cómo salieron las pruebas."""
    for issue in sorted(issues, key=lambda issue: -issue["number"]):
        mark = _MARK.search(issue.get("body") or "")
        if mark and issue["user"]["login"] == BOT and "pull_request" not in issue:
            return issue, mark[1], mark[2]
    return None, "", ""


def next_step(report: dict, issues: list[dict]) -> str:
    """``test``: hay algo nuevo que probar y contar. ``close``: ya está al día. ``none``: nada que decir."""
    notice, told, result = last_notice(issues)
    is_open = notice is not None and notice["state"] == "open"
    if not report["latest"]:
        return "close" if is_open else "none"
    if told == report["latest"] and (result != "unknown" or not is_open):
        return "none"           # ya se dijo; si el dueño lo cerró, no se insiste hasta que haya algo más
    return "test"


def body(report: dict, result: str, run: str) -> str:
    result = result if result in ("success", "failure") else "unknown"
    said = {"success": "pasan todas.", "failure": "**algo falla.**",
            "unknown": "no llegaron a terminar; mañana se intenta otra vez."}[result]

    def listed(lines: list[str], count: int) -> str:
        more = [f"… y {count - len(lines)} más"] if count > len(lines) else []
        return "\n".join(["```text", *lines, *more, "```"])
    return "\n".join([
        f"<!-- sdk {report['latest']} {result} -->",
        "Aviso automático: Meta cambió algo del SDK que usa la app. Aquí no se ha actualizado nada.", "",
        f"**Pruebas del motor con el SDK nuevo:** {said} [Ver la ejecución]({run})", "",
        f"**Cambios ({report['commit_count']})**, [comparados en el repositorio de Meta]"
        f"({SDK}/compare/{report['base']}...{report['head']}):", "",
        listed(["  ".join(commit) for commit in report["commits"]], report["commit_count"]), "",
        f"**Archivos ({report['file_count']}):**", "", listed(report["files"], report["file_count"]), "",
        "**Antes de publicar una versión con esto:** revisar los cambios y probar con un Muse y un móvil de verdad. "
        "Las llamadas y la vinculación no se pueden probar en GitHub.", "",
        "Este aviso se pone al día solo y se cierra cuando la app lleva lo último.", "",
        "_Automatic notice: Meta's SDK changed in the parts this app uses. Nothing was updated._",
    ])


def gh(*args: str, sent: dict | None = None):
    command = ["gh", "api", *args, *(["--input", "-"] if sent is not None else [])]
    done = subprocess.run(command, check=True, stdout=subprocess.PIPE, encoding="utf-8",
                          input=None if sent is None else json.dumps(sent))
    return json.loads(done.stdout)


def notices(repository: str) -> list[dict]:
    return gh("--method", "GET", f"repos/{repository}/issues", "-f", "state=all", "-f", f"creator={BOT}",
              "-f", "per_page=100")


def tell(repository: str, report: dict, result: str, run: str) -> str:
    """Una sola incidencia: se crea, se pone al día (con un comentario, que es lo que avisa) o se cierra."""
    issues = notices(repository)
    step, (notice, told, _) = next_step(report, issues), last_notice(issues)
    if step == "none":
        return "nothing to say"
    if step == "test" and (notice is None or notice["state"] != "open"):
        return gh(f"repos/{repository}/issues", sent={"title": TITLE, "body": body(report, result, run)})["html_url"]
    where = f"repos/{repository}/issues/{notice['number']}"
    if step == "close":
        gh(f"{where}/comments", sent={"body": "La app ya lleva todo lo que Meta ha cambiado en lo que usa. Se cierra solo."})
        return gh("--method", "PATCH", where, sent={"state": "closed", "state_reason": "completed"})["html_url"]
    if told != report["latest"]:
        gh(f"{where}/comments", sent={"body": "Meta ha hecho más cambios; el aviso de arriba ya los incluye."})
    return gh("--method", "PATCH", where, sent={"body": body(report, result, run)})["html_url"]


def main() -> None:
    options = argparse.ArgumentParser(description="Checks Meta's SDK for changes in the parts this app uses.")
    options.add_argument("action", choices=("look", "apply", "tell"))
    options.add_argument("commit", nargs="?", default="", help="look: compare from here; apply: bring this one")
    chosen = options.parse_args()
    if chosen.action == "apply":
        print(f"vendor/muse-gadget-sdk: {apply(chosen.commit)}")
        return
    summary, repository = os.environ.get("GITHUB_STEP_SUMMARY"), os.environ.get("GITHUB_REPOSITORY", "")
    rehearsal = os.environ.get("SDK_REHEARSAL") == "true"
    if chosen.action == "look":
        report = look(base=chosen.commit)
        print(json.dumps(report, indent=1, ensure_ascii=False))
        if output := os.environ.get("GITHUB_OUTPUT"):
            step = ("test" if report["latest"] else "none") if rehearsal else next_step(report, notices(repository))
            with open(output, "a", encoding="utf-8") as page:
                page.write(f"step={step}\nhead={report['head']}\nreport={json.dumps(report)}\n")
        said = f"{report['commit_count']} cambios en lo que usa la app desde `{report['base'][:7]}`."
    else:
        report, run = json.loads(os.environ["SDK_REPORT"]), os.environ["SDK_RUN"]
        result = os.environ.get("SDK_RESULT", "")
        said = body(report, result, run) if rehearsal else tell(repository, report, result, run)
        print(said)
    if summary:
        with open(summary, "a", encoding="utf-8") as page:
            page.write(said + "\n")


if __name__ == "__main__":
    main()
