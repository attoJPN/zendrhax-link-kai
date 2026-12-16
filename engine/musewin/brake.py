"""El freno: lo que no tiene vuelta atrás se pregunta siempre.

Con «Ejecutar comandos» en «sin preguntar», Muse ejecuta lo que escribe sin que nadie lo
vea antes. Casi todo se puede deshacer; lo de este módulo, no: borrar carpetas enteras,
formatear un disco, tocar el arranque, borrar claves del registro, desinstalar, borrar una
cuenta, vaciar la Papelera, descartar trabajo o reescribir historial en git. Eso se le
pregunta al dueño aunque el permiso diga que no se pregunta, y un «permitir siempre» no
lo cubre. El dueño puede apagarlo (``SWITCH``); viene encendido.

Borrar dentro de un proyecto del dueño (página Proyectos) o de la carpeta temporal no
frena: es el trabajo normal (``node_modules``, ``build``). Borrar el proyecto entero, sí.

**Es un freno, no un muro.** Solo lee el texto del comando. Un script que borra por
dentro, un programa propio o un comando escondido en una variable pasan sin que esto los
vea. Sirve contra el error, que es lo corriente, no contra quien quiera saltárselo.
"""

from __future__ import annotations

import os
import re
import tempfile

from musewin import local_paths

SWITCH = "system.brake"
COMMANDS = ("system.run", "system.admin")

# Los motivos. El texto que ve el dueño está en ``approvals`` (uno por motivo).
DELETE = "delete"
DISK = "disk"
REGISTRY = "registry"
UNINSTALL = "uninstall"
ACCOUNT = "account"
BIN = "bin"
GIT = "git"
AUTOSTART = "autostart"     # un archivo que Windows o PowerShell ejecutarán solos más tarde

_WRITES = ("file.write", "file.edit", "file.create")


def autostart(name: str, params: dict) -> bool:
    """Si un cambio de archivo cae donde se ejecuta solo: la carpeta Inicio (al entrar en Windows) o un perfil de
    PowerShell (al abrir PowerShell). Con solo el permiso de archivos sería ejecutar sin pasar por los comandos."""
    path = params.get("path") if name in _WRITES and isinstance(params, dict) else None
    if not isinstance(path, str) or not path.strip():
        return False
    from . import own_files
    starts = [os.path.join(os.environ.get(var, ""), *rest) for var, rest in (
        ("APPDATA", ("Microsoft", "Windows", "Start Menu", "Programs", "Startup")),
        ("PROGRAMDATA", ("Microsoft", "Windows", "Start Menu", "Programs", "StartUp"))) if os.environ.get(var)]
    try:
        forms = {own_files._plain(path), own_files._plain(own_files.canonical(path))}
    except (OSError, ValueError):
        return True
    for form in forms:
        parts = [part.rstrip(". ") or part for part in form.split("\\")]
        clean = "\\".join(parts)
        if any(clean == own_files._plain(start) or clean.startswith(own_files._plain(start) + "\\") for start in starts):
            return True
        name_part = parts[-1].split(":")[0]
        if name_part.endswith("profile.ps1") and len(parts) > 1 and parts[-2] in ("windowspowershell", "powershell"):
            return True
    return False

# Lo que es grave se escriba donde se escriba. Va por orden: el primero que casa da el motivo.
_ALWAYS = (
    (DISK, re.compile(r"""(?ix)
        \b(format-volume|clear-disk|remove-partition|initialize-disk|reset-physicaldisk|remove-virtualdisk)\b
        | \b(diskpart|bcdedit|bootrec|bcdboot)(\.exe)?\b
        | (?<![-\w])format(\.com)?\s+[a-z]:(\s|$)
        | \bcipher(\.exe)?\s+/w
        | \bvssadmin(\.exe)?\s+delete\b | \bwbadmin(\.exe)?\s+delete\b
        | \bdisable-computerrestore\b | \breagentc(\.exe)?\s+/disable\b
        """)),
    (REGISTRY, re.compile(r"""(?ix)
        \breg(\.exe)?\s+delete\b(?![^|;&\n]*\s/v\s)
        """)),
    (UNINSTALL, re.compile(r"""(?ix)
        \b(winget|choco|scoop)(\.exe)?\s+(uninstall|remove)\b
        | \bmsiexec(\.exe)?\b[^|;&\n]*\s/(x|uninstall)\b
        | \b(uninstall-package|remove-appxpackage|remove-appxprovisionedpackage)\b
        | \b(remove-windowscapability|disable-windowsoptionalfeature)\b
        | \bdism(\.exe)?\b[^|;&\n]*/(disable-feature|remove-package|remove-capability)\b
        | \bwmic(\.exe)?\b[^|;&\n]*\buninstall\b
        """)),
    (ACCOUNT, re.compile(r"""(?ix)
        \bremove-localuser\b
        | \bnet1?(\.exe)?\s+user\b[^|;&\n]*\s/del(ete)?\b
        """)),
    (BIN, re.compile(r"""(?ix)
        \bclear-recyclebin\b | \$recycle\.bin
        """)),
    (GIT, re.compile(r"""(?ix)
        \bgit(\.exe)?\b[^|;&\n]*\s(
            reset\b[^|;&\n]*\s--hard\b
            | clean\b[^|;&\n]*\s(-[a-z]*f|--force)
            | push\b[^|;&\n]*\s(--force|-f\b|--mirror|\+\S)
        )
        """)),
    # Borrados que no son un comando de borrar: no se sabe leer su destino, así que preguntan.
    (DELETE, re.compile(r"""(?ix)
        \bdirectory\]?::delete\s*\( | \.delete\(\s*\$true\s*\)
        | \brmtree\b | \bremove-item\b[^|;&\n]*\$_
        | \brobocopy(\.exe)?\b[^|;&\n]*\s/(mir|purge)\b
        """)),
)

_DELETERS = ("remove-item", "ri", "rm", "del", "erase", "rmdir", "rd")
_CMD_ONLY = ("del", "erase", "rmdir", "rd")
# Lo que puede ir delante de un comando sin dejar de ser ese comando.
_LAUNCHERS = ("cmd", "cmd.exe", "call", "start", "sudo", "gsudo", "powershell", "powershell.exe", "pwsh", "pwsh.exe")
_OTHER_SHELLS = ("wsl", "wsl.exe", "bash", "bash.exe", "sh", "sh.exe")
_MOVES = ("cd", "chdir", "set-location", "sl", "pushd", "push-location")
_UNMOVES = ("popd", "pop-location")
# Parámetros de Remove-Item que llevan un valor que no es lo que se borra.
_WITH_VALUE = ("-include", "-exclude", "-filter", "-erroraction", "-ea", "-warningaction", "-wa",
               "-errorvariable", "-ev", "-stream", "-credential")
_PATH_NAMES = ("-path", "-literalpath", "-lp", "-pspath")
_RECURSE = re.compile(r"^-r(e(c(u(r(se?)?)?)?)?)?(:\$?true)?$", re.I)
_UNIX_RECURSE = re.compile(r"^-(?=[a-z]{1,3}$)[a-z]*r[a-z]*$", re.I)     # -r, -rf, -fr
_REDIRECT = re.compile(r"^[\d*]?>")
_EVERYTHING = ("*", "*.*")
_REGISTRY_PATH = re.compile(r"^(registry::|hk[a-z]{2}:|hkey_)", re.I)
_HARMLESS_DRIVES = re.compile(r"^(env|function|alias|variable):", re.I)
_WILD = re.compile(r"[*?\[]")
_ENV = re.compile(r"\$\{?env:([a-z_][a-z0-9_()]*)\}?|%([a-z_][a-z0-9_()]*)%", re.I)
_HOME = re.compile(r"^(~|\$home|\$\{home\})(?=[\\/]|$)", re.I)
_UNREAD = re.compile(r"[$`()%<>]")
_DEPTH = 3


def _statements(command: str) -> list[list[tuple[str, bool]]]:
    """El comando en instrucciones, y cada una en palabras; cada palabra dice si iba entre comillas."""
    out: list[list[tuple[str, bool]]] = [[]]
    word, quoted, quote = "", False, ""
    command = re.sub(r"\$\{(env:[^}]*|home)\}", r"$\1", command, flags=re.I)

    def end_word() -> None:
        nonlocal word, quoted
        if word or quoted:
            out[-1].append((word, quoted))
        word, quoted = "", False

    for char in command:
        if quote:
            if char == quote:
                quote = ""
            else:
                word += char
        elif char in "'\"":
            quote, quoted = char, True
        elif char.isspace() and char not in "\r\n":
            end_word()
        elif char in ";|&\r\n(){}":
            end_word()
            if out[-1]:
                out.append([])
        else:
            word += char
    end_word()
    return [statement for statement in out if statement]


def _expand(text: str, home: str) -> str | None:
    """La ruta con ``~``, ``$HOME`` y las variables de entorno puestas; None si queda algo sin leer."""
    text = _HOME.sub(lambda _match: home, text)

    def env(match: re.Match) -> str:
        value = os.environ.get(match.group(1) or match.group(2))
        return value if value else match.group(0)

    text = _ENV.sub(env, text)
    return None if _UNREAD.search(text) else text


def _resolve(text: str, cwd: str | None, home: str) -> str | None:
    text = _expand(text, home)
    if text is None or "\x00" in text:
        return None
    text = text.replace("/", "\\")
    if not os.path.isabs(text):
        if cwd is None or re.match(r"^[a-z]:", text, re.I):     # «C:carpeta»: relativa a otra unidad
            return None
        text = os.path.join(cwd, text)
    return os.path.normpath(text)


def _inside(path: str, roots: list[str], or_equal: bool) -> bool:
    try:
        real = os.path.normcase(local_paths.real(path))
    except (OSError, ValueError):
        return False
    for root in roots:
        try:
            base = os.path.normcase(os.path.realpath(root)).rstrip("\\")
        except (OSError, ValueError):
            continue
        if len(base) < 4:       # una unidad entera no es un sitio seguro
            continue
        if real.startswith(base + "\\") or (or_equal and real == base):
            return True
    return False


def _delete(words: list[tuple[str, bool]], verb: str, cwd: str | None, home: str, safe: list[str]) -> str | None:
    """Si esta instrucción de borrar es de las que frenan; el motivo o None."""
    recurse, targets, skip, named = False, [], False, False
    for word, _quoted in words:
        low = word.lower()
        if _REDIRECT.match(word):
            break           # «> salida.txt»: lo que sigue no es lo que se borra
        if skip:
            skip = False
            continue
        if named:
            targets.append(word)
            named = False
            continue
        if low in _WITH_VALUE:
            skip = True
        elif low in _PATH_NAMES:
            named = True
        elif _RECURSE.match(low) or _UNIX_RECURSE.match(low):
            recurse = True
        elif verb in _CMD_ONLY and re.match(r"^/[a-z](:\S*)?$", low):
            recurse = recurse or low == "/s"
        elif low.startswith("-"):
            continue        # cualquier otro parámetro: -Force, -Confirm:$false, -WhatIf
        else:
            targets.append(word)
    targets = [part for target in targets for part in target.split(",") if part]
    if not targets:
        return DELETE       # borra lo que le llegue por la tubería: no se sabe qué es
    grave = None
    for target in targets:
        if _REGISTRY_PATH.match(target):
            return REGISTRY     # borrar ahí es borrar una clave entera
        if _HARMLESS_DRIVES.match(target):
            continue
        wild = _WILD.search(target) is not None
        if not recurse and not wild:
            continue        # un archivo, o una carpeta vacía: no es de lo que frena
        path = _resolve(target, cwd, home)
        if path is None:
            grave = DELETE
            continue
        if wild:
            parts = path.split("\\")
            first = next(index for index, part in enumerate(parts) if _WILD.search(part))
            everything = recurse and parts[first] in _EVERYTHING      # «carpeta\*» con todo dentro: la carpeta entera
            path = "\\".join(parts[:first]) or path
            if len(path) == 2:
                path += "\\"
            if not _inside(path, safe, or_equal=not everything):
                grave = DELETE
        elif not _inside(path, safe, or_equal=False):
            grave = DELETE
    return grave


def _read(command: str, cwd: str | None, home: str, safe: list[str], depth: int) -> str | None:
    for words in _statements(command):
        names = [word.lower() for word, _quoted in words]
        if names[0] in _MOVES:
            target = next((word for word, _quoted in words[1:] if not word.startswith("-")), None)
            cwd = _resolve(target, cwd, home) if target else cwd
            continue
        if names[0] in _UNMOVES:
            cwd = None
            continue
        start = 0
        while start < len(names) and (names[start] in _LAUNCHERS
                                      or (start > 0 and re.match(r"^[-/][a-z]+$", names[start]))):
            start += 1
        foreign = start < len(names) and names[start] in _OTHER_SHELLS
        if foreign:         # wsl -d Ubuntu rm -rf x: el comando va donde vaya
            start = next((index for index, word in enumerate(names) if word in _DELETERS), len(names))
        if start < len(names) and names[start] in _DELETERS:
            verb = "remove-item" if names[start] == "ri" else names[start]
            # En otro intérprete (WSL, bash) las rutas no son las de Windows: no se saben leer.
            reason = _delete(words[start + 1:], verb, None if foreign else cwd, home, [] if foreign else safe)
            if reason is not None:
                return reason
        if depth > 0:
            # cmd /c "rd /s /q x", powershell -Command "...", bash -c "rm -rf x": se lee lo de dentro.
            for word, quoted in words:
                if quoted and re.search(r"\s", word):
                    inner = _read(word, None if foreign else cwd, home, [] if foreign else safe, depth - 1)
                    if inner is not None:
                        return inner
    return None


def safe_roots(projects: list[str] | None = None) -> list[str]:
    """Donde borrar es trabajo normal: los proyectos del dueño y la carpeta temporal."""
    return [*(projects or []), tempfile.gettempdir()]


def reason(name: str, params: dict, home: str, safe: list[str]) -> str | None:
    """Por qué este comando no tiene vuelta atrás, o None si no es de los que frenan."""
    if name not in COMMANDS:
        return None
    command = params.get("command")
    if not isinstance(command, str) or not command.strip():
        return None
    for why, pattern in _ALWAYS:
        if pattern.search(command):
            return why
    cwd = params.get("cwd")
    cwd = os.path.normpath(cwd) if isinstance(cwd, str) and os.path.isabs(cwd) else home
    try:
        return _read(command, cwd, home, safe, _DEPTH)
    except Exception:       # un comando que no se sabe leer no debe tumbar la decisión: se pregunta
        return DELETE if re.search(r"(?i)\b(remove-item|rm|del|erase|rmdir|rd)\b", command) else None
