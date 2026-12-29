"""Pasa todas las pruebas del motor, repartidas en varios procesos, y dice cuáles se saltaron y por qué.

    engine/.venv/Scripts/python.exe -X utf8 tools/run_tests.py              # todas
    engine/.venv/Scripts/python.exe -X utf8 tools/run_tests.py --jobs 4
    engine/.venv/Scripts/python.exe -X utf8 tools/run_tests.py test_container test_isolation

Son las mismas que ``python -m unittest discover -s engine/tests``: se cuentan antes de empezar y, si al final no han
corrido todas, falla. Una prueba saltada no es una prueba pasada, así que se enseña con su motivo; en GitHub el
resumen por archivo queda en la página de la ejecución (``GITHUB_STEP_SUMMARY``).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "engine" / "tests"
BIG = 30            # un archivo con más pruebas que estas se reparte por clases
TIMEOUT = 1200


def cases(suite) -> list:
    found = []
    for item in suite:
        found += cases(item) if isinstance(item, unittest.TestSuite) else [item]
    return found


def groups(only: list[str]) -> tuple[list[list[str]], int]:
    """Lo que corre cada proceso (nombres para unittest) y cuántas pruebas son en total."""
    everything = cases(unittest.TestLoader().discover(str(TESTS)))
    broken = [case for case in everything if type(case).__name__ == "_FailedTest"]
    if broken:
        raise SystemExit("A test file does not load: " + ", ".join(case.id() for case in broken))
    files: dict[str, Counter] = {}
    for case in everything:
        module = type(case).__module__
        if not only or module in only:
            files.setdefault(module, Counter())[type(case).__qualname__] += 1
    made = []
    for module, classes in files.items():
        if sum(classes.values()) <= BIG:
            made.append((sum(classes.values()), [module]))
            continue
        names, count = [], 0
        for name, many in classes.items():
            names.append(f"{module}.{name}")
            count += many
            if count >= BIG:
                made.append((count, names))
                names, count = [], 0
        if names:
            made.append((count, names))
    made.sort(key=lambda group: -group[0])          # las grandes primero, para no acabar esperando a una sola
    return [names for _, names in made], sum(count for count, _ in made)


class Result(unittest.TextTestResult):
    def __init__(self, *args, **more) -> None:
        super().__init__(*args, **more)
        self.ran: Counter = Counter()

    def startTest(self, test) -> None:
        super().startTest(test)
        self.ran[type(test).__module__] += 1


def worker(names: list[str], report: str) -> int:
    suite = unittest.TestLoader().loadTestsFromNames(names)
    classes = Counter(f"{type(case).__module__}.{type(case).__qualname__}" for case in cases(suite))
    result = unittest.TextTestRunner(resultclass=Result, verbosity=1).run(suite)
    skipped = []
    for case, why in result.skipped:
        if isinstance(case, unittest.TestCase):
            skipped.append([type(case).__module__, str(case), why])
            continue
        # La clase entera se saltó al prepararse: ninguna de sus pruebas llegó a empezar, y cuentan todas.
        whole = str(case).partition("(")[2].rstrip(")")
        module = whole.partition(".")[0]
        result.ran[module] += classes[whole]
        skipped += [[module, whole, why]] * classes[whole]
    Path(report).write_text(json.dumps({
        "ran": dict(result.ran),
        "bad": [str(case) for case, _ in result.failures + result.errors] + [str(case) for case in result.unexpectedSuccesses],
        "skipped": skipped,
    }), encoding="utf-8")
    return 0 if result.wasSuccessful() else 1


def launch(names: list[str]) -> dict:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        report = Path(folder) / "report.json"
        command = [sys.executable, "-X", "utf8", "-W", "error::SyntaxWarning", str(Path(__file__).resolve()),
                   "--worker", str(report), *names]
        try:
            done = subprocess.run(command, cwd=TESTS, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=TIMEOUT, stdin=subprocess.DEVNULL)
            output, code = done.stdout + done.stderr, done.returncode
        except subprocess.TimeoutExpired as late:
            output, code = f"{late.stdout or ''}{late.stderr or ''}\nStopped after {TIMEOUT} s.", 1
        try:
            told = json.loads(report.read_text(encoding="utf-8"))
        except (OSError, ValueError):       # el proceso se cayó sin llegar a contarlo
            told = {"ran": {}, "bad": [f"{' '.join(names)} (the process ended with {code})"], "skipped": []}
    if code and not told["bad"]:
        told["bad"] = [f"{' '.join(names)} (the process ended with {code})"]
    return {**told, "output": output}


def main() -> int:
    if len(sys.argv) > 2 and sys.argv[1] == "--worker":
        sys.path.insert(0, str(TESTS))
        return worker(sys.argv[3:], sys.argv[2])
    options = argparse.ArgumentParser(description="Runs the engine tests and says which were skipped, and why.")
    options.add_argument("only", nargs="*", help="test files (test_container ...); all of them if none is given")
    options.add_argument("--jobs", type=int, default=min(6, os.cpu_count() or 2))
    chosen = options.parse_args()
    made, total = groups([name.removesuffix(".py") for name in chosen.only])
    if not total:
        raise SystemExit("There are no tests with that name.")
    with ThreadPoolExecutor(max(1, chosen.jobs)) as pool:
        results = list(pool.map(launch, made))
    ran, skipped, bad = Counter(), [], []
    for result in results:
        ran.update(result["ran"])
        skipped += result["skipped"]
        bad += result["bad"]
        if result["bad"]:
            print(result["output"])
    left_out = Counter(module for module, _, _ in skipped)
    lines = [f"Python {sys.version.split()[0]}: {sum(ran.values())} of {total} tests, {len(bad)} failed, {len(skipped)} skipped", ""]
    lines += ["| File | Tests | Skipped |", "|---|---:|---:|"]
    lines += [f"| {module} | {ran[module]} | {left_out[module]} |" for module in sorted(ran)]
    if skipped:
        lines += ["", "Skipped:", ""]
        lines += [f"- {many} in `{module}`: {why}" for (module, why), many
                  in sorted(Counter((module, why) for module, _, why in skipped).items())]
    if bad:
        lines += ["", "Failed:", ""] + [f"- {name}" for name in bad]
    print("\n".join(lines))
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as page:
            page.write("## Engine tests\n\n" + "\n".join(lines) + "\n")
    return 1 if bad or sum(ran.values()) != total else 0


if __name__ == "__main__":
    raise SystemExit(main())
