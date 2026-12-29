"""Usar otras IA (Claude, Codex, ChatGPT, Ollama…): el dueño decide si Muse puede, con un permiso propio (``KIND``).

Lo que haga la otra IA lo deciden los permisos de ella, no los de esta app: puede tocar carpetas que a Muse se le
cerraron, o los archivos de la propia app. Por eso no va dentro de «ejecutar comandos» ni de «ratón y teclado»:

- **Bloqueado**: ni la lanza con un comando ni pulsa o escribe en su ventana.
- **Preguntar**: cada orden se le enseña al dueño, aunque los comandos o el ratón estén en «sin preguntar», y ningún
  «permitir siempre» ni el nivel de un proyecto lo cubre.
- **Sin preguntar**: vale lo que diga el permiso de comandos o el de ratón y teclado.

Leer su ventana no es usarla: eso va con el permiso de pantalla. Un editor que lleva una IA dentro (VS Code, Cursor)
y una IA en una página web tampoco cuentan; para que Muse no llegue a un programa está excluirlo (``exclusions``).

**En los comandos es un freno, no un muro.** Se lee el texto, y el de los scripts que nombra: un programa propio que
llame a una IA, o un nombre armado a trozos, pasan sin que esto los vea.
"""

from __future__ import annotations

import logging
import ntpath
import os
import re
import threading
from pathlib import Path
from typing import Callable

from musewin import brake, local_paths
from musewin.permissions import ALLOW, ASK, DENY

log = logging.getLogger(__name__)

KIND = "ai.use"
COMMANDS = ("system.run", "system.admin")

OFF = ("the owner does not let you use other AIs from this PC (Permissions, «Use other AIs»; in Spanish, Permisos, "
       "«Usar otras IA»; name it in the owner's language): neither starting one "
       "with a command nor clicking or typing in its window. Do not reach it another way (a script, a renamed copy, "
       "an MCP server); tell the owner in case they want to change it")

# Lo que se escribe en una terminal para usarla, y cómo se llama.
PROGRAMS = {
    "claude": "Claude", "codex": "Codex", "gemini": "Gemini", "opencode": "OpenCode", "aider": "Aider",
    "ollama": "Ollama", "copilot": "Copilot", "cursor-agent": "Cursor", "qwen": "Qwen", "crush": "Crush",
    "droid": "Droid", "auggie": "Auggie", "cline": "Cline", "kimi": "Kimi", "grok": "Grok", "goose": "Goose",
    "interpreter": "Open Interpreter", "openhands": "OpenHands", "kiro-cli": "Kiro", "amp": "Amp", "llm": "llm",
}
# Los paquetes que las llevan, para lo que las ejecuta sin instalarlas (npx, uvx…).
PACKAGES = {
    "@anthropic-ai/claude-code": "Claude", "@openai/codex": "Codex", "@google/gemini-cli": "Gemini",
    "opencode-ai": "OpenCode", "aider-chat": "Aider", "@github/copilot": "Copilot", "@qwen-code/qwen-code": "Qwen",
    "@charmland/crush": "Crush", "@sourcegraph/amp": "Amp", "open-interpreter": "Open Interpreter",
    "ollama/ollama": "Ollama",
}
# Sus programas de ventana, por el nombre del proceso.
WINDOWS = {
    "claude.exe": "Claude", "chatgpt.exe": "ChatGPT", "codex.exe": "Codex", "copilot.exe": "Copilot",
    "gemini.exe": "Gemini", "perplexity.exe": "Perplexity", "lm studio.exe": "LM Studio", "ollama app.exe": "Ollama",
    "jan.exe": "Jan", "msty.exe": "Msty", "opencode.exe": "OpenCode", "goose.exe": "Goose", "grok.exe": "Grok",
}

_NAMED = re.compile(r"(?i)\b(" + "|".join(map(re.escape, PROGRAMS)) + r")\b")
_LINKS = re.compile(r"(?i)^(claude|chatgpt|codex|ms-copilot|perplexity|lmstudio):")
_LINK_NAMES = {"claude": "Claude", "chatgpt": "ChatGPT", "codex": "Codex", "ms-copilot": "Copilot",
               "perplexity": "Perplexity", "lmstudio": "LM Studio"}
_STORE = re.compile(r"(?i)appsfolder\\[^\s\"']*(claude|chatgpt|codex|copilot|perplexity)")
_APIS = re.compile(r"(?i)\b(api\.anthropic\.com|api\.openai\.com|generativelanguage\.googleapis\.com"
                   r"|(?:localhost|127\.0\.0\.1|\[::1\]):11434)\b")
_API_NAMES = (("anthropic", "Claude"), ("openai", "OpenAI"), ("google", "Gemini"), ("11434", "Ollama"))

_ASKS_NOTHING = frozenset({"--version", "-v", "version", "--help", "-h", "help"})
_JUST_LOOKS = {"ollama": ("list", "ls", "ps", "show", "stop")}
_NEEDS = {"goose": ("session", "run", "web")}      # «goose» es también una herramienta de bases de datos

_BEFORE = frozenset({"call", "sudo", "gsudo", "nohup", "env", "time", "return", "try", "do", "then", "else", "&"})
_SHELLS = frozenset({"cmd", "powershell", "pwsh", "wsl", "bash", "sh", "zsh", "iex", "invoke-expression"})
_STARTERS = frozenset({"start", "start-process", "saps", "ii", "invoke-item", "explorer", "runas", "start-job"})
_WITH_VALUE = frozenset({"-executionpolicy", "-ep", "-ex", "-exec", "-windowstyle", "-w", "-version", "-outputformat",
                         "-inputformat", "-d", "--distribution", "-u", "--user", "--cd"})
_STARTS_SHELL = re.compile(r"(^|[\s\\/])(cmd|powershell|pwsh|wsl|bash)(\.exe)?(\s|$)")
_RUNNERS = {"npx": (), "bunx": (), "pnpx": (), "uvx": (), "npm": ("exec", "x"), "pnpm": ("dlx", "exec"),
            "yarn": ("dlx", "exec"), "bun": ("x", "run"), "uv": ("run",), "pipx": ("run",), "docker": ("run", "exec"),
            "podman": ("run", "exec")}
_INTERPRETERS = frozenset({"python", "python3", "py", "node", "deno"})
_CLIENTS = frozenset({"curl", "wget", "iwr", "irm", "invoke-webrequest", "invoke-restmethod"})
_WITHIN = {"gh": ("copilot",), "code": ("chat",), "code-insiders": ("chat",), "cursor": ("agent",)}
_WITHIN_NAMES = {"gh": "Copilot", "code": "Copilot", "code-insiders": "Copilot", "cursor": "Cursor"}
_SCRIPT = re.compile(r"(?i)\.(ps1|bat|cmd|sh)$")
_MAX_SCRIPT = 64 * 1024
_DEPTH = 3

Words = "list[tuple[str, bool]]"


def mode() -> str:
    """Lo que el dueño deja ahora. Lo pone el servicio."""
    return ASK


# --- En los comandos ---------------------------------------------------------------------------------------------

def _stem(word: str) -> str:
    base = ntpath.basename(word.replace("/", "\\")).lower().rstrip(". ")
    return re.sub(r"\.(exe|cmd|bat|ps1)$", "", base)


def _package(word: str) -> str:
    low = word.lower().replace("\\", "/")
    for package, name in PACKAGES.items():
        if re.search(rf"(^|/){re.escape(package)}(@|:|/|$)", low):
            return name
    return ""


def _program(words: Words) -> str:
    """Si la primera palabra es una de ellas y no se le pide solo la versión o la ayuda."""
    base = _stem(words[0][0])
    name = PROGRAMS.get(base, "")
    if not name:        # o uno de ventana, por su archivo
        return WINDOWS.get(ntpath.basename(words[0][0].replace("/", "\\")).lower(), "")
    rest = [word.lower() for word, _ in words[1:] if not brake._REDIRECT.match(word)]
    if rest and all(word in _ASKS_NOTHING for word in rest):
        return ""
    if rest and rest[0] in _JUST_LOOKS.get(base, ()):
        return ""
    if base in _NEEDS and (not rest or rest[0] not in _NEEDS[base]):
        return ""
    return name


def _opened(word: str) -> str:
    """Lo que se abre como un enlace o como una app de la Store."""
    link = _LINKS.match(word)
    if link:
        return _LINK_NAMES[link.group(1).lower()]
    store = _STORE.search(word)
    return _LINK_NAMES.get(store.group(1).lower(), "Copilot") if store else ""


def _script(word: str, cwd: str, depth: int) -> str:
    """Un script que el comando ejecuta: se lee qué lanza, si está en este PC y no es enorme."""
    if not _SCRIPT.search(word) or depth <= 0:
        return ""
    path = brake._resolve(word, cwd, str(Path.home()))
    try:
        if path is None or not local_paths.on_this_pc(path) or not local_paths.stays_local(path):
            return ""
        with open(path, "rb") as file:
            raw = file.read(_MAX_SCRIPT)
    except (OSError, ValueError):
        return ""
    text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", "replace")
    # Los comentarios no se ejecutan: lo que cuentan no es usar nada.
    text = re.sub(r"(?im)^\s*(#|rem\s|::).*$", "", re.sub(r"(?s)<#.*?#>", "", text)).replace("@echo off", "")
    return _find(text, os.path.dirname(path), depth - 1)


def _in_session(words: Words) -> tuple[str, str, str]:
    """De una orden de ``muse-session``: qué hace, en qué terminal y con qué texto."""
    plain = [word for word, _ in words]
    verb = plain[1].lower() if len(plain) > 1 else ""
    named = next((plain[at + 1] for at, word in enumerate(plain[:-1]) if word.lower() == "-name"), "")
    first = plain[2] if len(plain) > 2 and not plain[2].startswith("-") else ""
    if verb == "run":
        return verb, named.lower(), first
    return verb, (named or first).lower(), plain[3] if verb == "send" and len(plain) > 3 else ""


def _statement(words: Words, cwd: str, depth: int) -> str:
    while words and (words[0][0].lower() in _BEFORE or words[0][0] == "="
                     or (not words[0][1] and re.match(r"^\$[\w:]+$|^\w+=\S*$", words[0][0]) and len(words) > 1)):
        words = words[1:]
    if not words:
        return ""
    if glued := re.match(r"^\$[\w:]+=(.+)$", words[0][0]):       # $r=claude -p …
        words = [(glued.group(1), False), *words[1:]]
    head, rest = _stem(words[0][0]), words[1:]
    if found := _program(words) or _script(words[0][0], cwd, depth):
        return found
    low = [word.lower() for word, _ in rest]
    if head == "muse-session":
        verb, session, text = _in_session(words)
        if verb in ("send", "keys") and session in _sessions:
            return _sessions[session]
        return _find(text, cwd, depth - 1) if text and depth > 0 else ""
    if head in _SHELLS:
        for word, _quoted in rest:
            if depth > 0 and re.search(r"\s", word) and (found := _find(word, cwd, depth - 1)):
                return found        # powershell -Command "claude -p …"
        at = 0                      # powershell -NoProfile -Command npx …, wsl -d Ubuntu -- claude: lo que sigue a las opciones
        while at < len(low) and re.match(r"^(-|/[a-z]$)", low[at]):
            at += 2 if low[at] in _WITH_VALUE else 1
        return _statement(rest[at:], cwd, depth - 1) if at < len(low) and depth > 0 else ""
    if head in _STARTERS:
        for at, (word, _quoted) in enumerate(rest):
            folder = re.search(r"[\\/]", word) and not re.search(r"(?i)\.(exe|cmd|bat|ps1)$", word)
            if found := _opened(word) or _script(word, cwd, depth) or ("" if folder else _program(rest[at:])):
                return found
            if depth > 0 and re.search(r"\s", word) and _STARTS_SHELL.search(" ".join(low[:at])):
                if found := _find(re.sub(r"^\s*([-/]\S+\s+)+", "", word), cwd, depth - 1):
                    return found    # Start-Process powershell -ArgumentList "-Command claude …"
        return ""
    if head in _RUNNERS and (not _RUNNERS[head] or any(word in _RUNNERS[head] for word in low[:3])):
        for at, (word, _quoted) in enumerate(rest):
            plain = "" if re.search(r"[\\/]", word) else re.sub(r"(?<=.)@.*$", "", word)
            if found := _package(word) or (_program([(plain, False), *rest[at + 1:]]) if plain else ""):
                return found
        return ""
    if head in _INTERPRETERS:
        if "-m" in low[:-1]:
            module = low[low.index("-m") + 1].replace("_", "-")
            return PROGRAMS.get(module) or PACKAGES.get(module, "")
        return next((found for word, _ in rest[:3] if (found := _package(word))), "")
    if low and low[0] in _WITHIN.get(head, ()):
        return _WITHIN_NAMES[head]
    if head in _CLIENTS:
        api = _APIS.search(" ".join(low))
        return next((name for mark, name in _API_NAMES if mark in api.group(1)), "") if api else ""
    return _opened(words[0][0])


def _find(command: str, cwd: str, depth: int = _DEPTH) -> str:
    text = re.sub(r"`\r?\n", " ", command).replace("`", "")
    for words in brake._statements(text):
        if found := _statement(words, cwd, depth):
            return found
    return ""


def launches(command: object, cwd: object = None) -> str:
    """Qué otra IA usa un comando, por su nombre; vacío si ninguna que se sepa ver."""
    if not isinstance(command, str) or not command.strip():
        return ""
    here = cwd if isinstance(cwd, str) and os.path.isabs(cwd) else str(Path.home())
    found = _find(command, here)
    if not found and re.search(r"(?i)\.lnk\b|(?<![\w-])(start|start-process|saps|ii|invoke-item|explorer)(\.exe)?\s", command):
        from musewin import shortcuts
        inside = shortcuts.inside(command, cwd).lower()     # un acceso directo con otro nombre abre lo mismo
        found = next((name for exe, name in WINDOWS.items() if exe in inside), "") if inside else ""
    return found


def argv(words: object) -> str:
    """Lo mismo de un programa con sus argumentos ya separados (un servidor MCP)."""
    if not isinstance(words, (list, tuple)) or not words:
        return ""
    return _statement([(str(word), True) for word in words], str(Path.home()), 1)


# --- En las terminales que siguen abiertas -------------------------------------------------------------------------

# Las terminales de ``muse-session`` en las que se dejó lanzar una: lo que se escriba después le llega a ella.
_sessions: dict[str, str] = {}


def note(name: str, params: dict) -> None:
    """Tras permitir un comando: en qué terminal quedó una IA. Con otra nueva o al cerrarla, deja de contar."""
    command = params.get("command") if name in COMMANDS and isinstance(params, dict) else None
    if not isinstance(command, str) or "muse-session" not in command.lower():
        return
    for words in brake._statements(command.replace("`", "")):
        if _stem(words[0][0]) != "muse-session":
            continue
        verb, session, text = _in_session(words)
        if verb == "stop" and any(word.lower() == "-all" for word, _ in words):
            _sessions.clear()
        elif verb in ("stop", "start"):
            _sessions.pop(session, None)
        elif verb in ("send", "run") and session and (found := launches(text, params.get("cwd"))):
            _sessions[session] = found


def forget() -> None:
    _sessions.clear()
    clear()


# --- En las ventanas -----------------------------------------------------------------------------------------------

def window(process: object) -> str:
    """El nombre de la IA cuya ventana es, o vacío."""
    return WINDOWS.get(process.lower(), "") if isinstance(process, str) else ""


# Si el dueño ya vio que lo que se hace ahora, en este hilo, va a una de ellas.
_turn = threading.local()


def asked(yes: bool) -> None:
    _turn.asked = yes


def was_asked() -> bool:
    return getattr(_turn, "asked", False)


def refused() -> bool:
    """Si lo último que se miró en este hilo no se hace porque el dueño no deja usar otras IA."""
    return getattr(_turn, "refused", False)


def clear() -> None:
    """Empieza a decidirse otra petición."""
    _turn.asked = _turn.refused = False


def withdrawn() -> bool:
    """Tras esperar el «sí»: si el dueño, mientras, lo bloqueó."""
    _turn.refused = mode() == DENY
    return _turn.refused


# --- El permiso ----------------------------------------------------------------------------------------------------

def used(name: str, params: dict, window_of: Callable[[dict], str] | None = None,
         server: Callable[[str], object] | None = None) -> str:
    """Qué otra IA usaría esta petición de Muse, o vacío."""
    if not isinstance(params, dict):
        return ""
    if name in COMMANDS:
        return launches(params.get("command"), params.get("cwd"))
    if name == "screen.input":
        return window_of(params) if window_of is not None else ""
    if name.startswith("mcp."):
        inside = next((found for key in ("command", "cmd", "script")
                       if (found := launches(params.get(key), params.get("cwd")))), "")
        return inside or (argv(server(name)) if server is not None else "")
    return ""


def verdict(name: str, params: dict, window_of: Callable[[dict], str] | None = None,
            server: Callable[[str], object] | None = None) -> str | None:
    """``DENY`` si el dueño no lo deja, ``ASK`` si hay que preguntárselo, o None si no usa otra IA o se deja."""
    now = mode()
    clear()
    try:
        found = "" if now == ALLOW else used(name, params, window_of, server)
    except Exception:       # algo que no se sabe leer: si nombra una, cuenta; si no, no se estorba a lo demás
        log.exception("other AIs: a request could not be read")
        found = "?" if _NAMED.search(str(params)) else ""
    if not found:
        return None
    _turn.asked, _turn.refused = now == ASK, now == DENY
    return now
