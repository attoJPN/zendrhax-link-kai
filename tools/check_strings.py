"""Comprueba que cada texto de la app tiene traducción al inglés.

Los textos se escriben en español (pantallas .xaml, llamadas a ``Loc.T`` y los
avisos que el motor manda a la ventana de permiso) y ``app/Strings.En.cs`` los
traduce. Uso: ``python tools/check_strings.py`` (``--list`` enseña las claves).
Sale con 1 si falta alguna traducción o sobra alguna clave.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"
ATTRIBUTES = ("Text", "Content", "Header", "Title", "Message", "Description", "AskHeader", "AskDescription",
              "PlaceholderText", "OnContent", "OffContent", "AutomationProperties.Name")
LITERAL = re.compile(r'"((?:[^"\\]|\\.)*)"')


def unescape(text: str) -> str:
    return re.sub(r"\\u([0-9A-Fa-f]{4})", lambda m: chr(int(m.group(1), 16)),
                  text).replace("\\n", "\n").replace('\\"', '"').replace("\\\\", "\\")


def xaml_keys() -> set[str]:
    keys = set()
    for path in APP.rglob("*.xaml"):
        if "bin" in path.parts or "obj" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        for name in ATTRIBUTES:
            for value in re.findall(rf'(?<![\w.:]){re.escape(name)}="([^"]*)"', text):
                if value and not value.startswith("{"):
                    keys.add(value.replace("&#xA;", "\n").replace("&amp;", "&").replace("&quot;", '"'))
    return keys


def code_keys() -> set[str]:
    keys = set()
    for path in APP.rglob("*.cs"):
        if "bin" in path.parts or "obj" in path.parts or path.name in ("Loc.cs", "Strings.En.cs", "Strings.Ja.cs"):
            continue
        text = path.read_text(encoding="utf-8")
        for start in (m.end() for m in re.finditer(r"Loc\.T\(", text)):
            depth, i, quoted = 1, start, False
            while i < len(text) and depth:       # hasta el paréntesis que cierra la llamada
                c = text[i]
                if quoted:
                    i += 1 if c == "\\" else 0
                    quoted = c != '"'
                elif c == '"':
                    quoted = True
                elif c in "()":
                    depth += 1 if c == "(" else -1
                i += 1
            call = text[start:i - 1]
            position = 0
            while (found := LITERAL.search(call, position)) is not None:
                key, position = unescape(found.group(1)), found.end()
                # "a" + "b" es un solo texto
                while (more := re.match(r'\s*\+\s*"((?:[^"\\]|\\.)*)"', call[position:])) is not None:
                    key += unescape(more.group(1))
                    position += more.end()
                keys.add(key)
    return keys


def engine_keys() -> set[str]:
    """Los avisos («Ten en cuenta») que el motor deduce y la app enseña tal cual."""
    tree = ast.parse((ROOT / "engine" / "musewin" / "approvals.py").read_text(encoding="utf-8"))
    keys = set()
    for node in tree.body:
        names = [getattr(target, "id", "") for target in getattr(node, "targets", [])]
        if "_HINTS" in names:
            keys.update(text for _pattern, text in ast.literal_eval(node.value))
        if "_SCREEN_HINT" in names:
            keys.add(ast.literal_eval(node.value))
        if "_GRAVE_HINTS" in names:
            keys.update(constant.value for constant in node.value.values)
        if "_INPUT_HINTS" in names:
            keys.update(ast.literal_eval(node.value))
        if {"_AI_HINT", "_AI_WINDOW_HINT", "_AI_APP_HINT", "_READ_HINT", "_READ_ALL_HINT", "_INPUT_READ_HINT", "_GLOB_HINT", "_GREP_HINT", "_OWN_HINT", "_ASK_HERE_HINT", "_OUTSIDE_HINT", "_ISOLATED_HINT", "_UNSEEN_HINT", "_HIDDEN_HINT",
            "_CLIP_READ_HINT", "_CLIP_WRITE_HINT", "_LOCK_HINT", "_POWER_HINT", "_SLEEP_HINT", "_CLOSE_HINT", "_WINDOWS_HINT", "_VIEW_HINT", "_BINARY_HINT", "_REPLACES_HINT", "_NETWORK_HINT", "_FIRST_USE_HINT", "_CHANGED_HINT"} & set(names):
            keys.add(ast.literal_eval(node.value))
    return keys


def translated(name: str = "Strings.En.cs") -> dict[str, str]:
    text = (APP / name).read_text(encoding="utf-8")
    pairs = re.findall(r'\[\s*((?:"(?:[^"\\]|\\.)*"\s*\+?\s*)+)\]\s*=\s*((?:"(?:[^"\\]|\\.)*"\s*\+?\s*)+),', text)
    join = lambda group: "".join(unescape(part) for part in LITERAL.findall(group))  # noqa: E731
    return {join(key): join(value) for key, value in pairs}


def main() -> int:
    wanted = {key for key in xaml_keys() | code_keys() | engine_keys() if re.search(r"[A-Za-zÁÉÍÓÚáéíóúñ]{2}", key)}
    wanted -= {"Muse", "English", "Español", "日本語", "General", "No"} - set(translated())
    if "--list" in sys.argv:
        for key in sorted(wanted):
            print(repr(key))
        return 0
    have = translated()
    missing, unused = sorted(wanted - set(have)), sorted(set(have) - wanted)
    for key in missing:
        print("FALTA:", repr(key))
    for key in unused:
        print("SOBRA:", repr(key))
    holes = [key for key, value in have.items()
             if sorted(re.findall(r"\{\d\}", key)) != sorted(re.findall(r"\{\d\}", value))]
    for key in holes:
        print("HUECOS DISTINTOS:", repr(key))
    print(f"{len(wanted)} textos, {len(missing)} sin traducir, {len(unused)} de sobra")
    # El japonés debe tener exactamente las mismas claves que el inglés.
    japanese = translated("Strings.Ja.cs")
    ja_missing, ja_unused = sorted(set(have) - set(japanese)), sorted(set(japanese) - set(have))
    for key in ja_missing:
        print("FALTA JA:", repr(key))
    for key in ja_unused:
        print("SOBRA JA:", repr(key))
    ja_holes = [key for key, value in japanese.items()
                if sorted(re.findall(r"\{\d\}", key)) != sorted(re.findall(r"\{\d\}", value))]
    for key in ja_holes:
        print("HUECOS DISTINTOS JA:", repr(key))
    print(f"ja: {len(japanese)} textos, {len(ja_missing)} sin traducir, {len(ja_unused)} de sobra")
    return 1 if missing or unused or holes or ja_missing or ja_unused or ja_holes else 0


if __name__ == "__main__":
    sys.exit(main())
