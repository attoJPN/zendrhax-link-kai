"""Permisos distintos para cada proyecto: qué puede hacer Muse dentro de esa carpeta.

El dueño elige en la página Proyectos uno de estos niveles para cada carpeta:

- ``general``: lo mismo que en el resto del PC (lo que viene puesto).
- ``ask``: todo se pregunta.
- ``edit``: leer y cambiar archivos sin preguntar; los comandos se preguntan.
- ``free``: leer, cambiar archivos y ejecutar comandos sin preguntar.
- ``read``: leer sin preguntar; ni cambiar archivos ni ejecutar comandos.
- ``closed``: nada.

Cómo se decide:

- **Restringir** es generoso al reconocer la carpeta: vale cualquier forma de llegar a ella, y en un
  comando basta con que la nombre.
- **Abrir** es al revés: solo si la ruta real está dentro. Un comando solo se libra de la pregunta si se
  ejecuta en la carpeta y no se ve en su texto nada de fuera (``stays_inside``). En la duda vale el
  permiso general.
- Si un proyecto está dentro de otro, manda el más interior que tenga un nivel puesto.
- Lo que un nivel manda preguntar se pregunta siempre: los «permitir siempre» de antes no valen ahí
  (``Verdict.asks``).
- Nada de esto abre ``system.admin``, ni quita el freno (``brake``), ni la pausa, ni la protección de los
  archivos de la app (``own_files``).

Lo que esto no es: un muro. Con los archivos (``file.*``) la ruta se comprueba de verdad; de un comando
solo se lee el texto, y un script del proyecto puede hacer por dentro lo que quiera.
"""

from __future__ import annotations

import fnmatch
import os
import re
from dataclasses import dataclass
from pathlib import Path

from musewin import brake, local_paths, own_files, text_files
from musewin.permissions import ALLOW, ASK, DENY, SAME_AS

GENERAL = "general"
LEVELS: dict[str, dict[str, str]] = {
    GENERAL: {},
    "ask": {"file.read": ASK, "file.write": ASK, "system.run": ASK},
    "edit": {"file.read": ALLOW, "file.write": ALLOW, "system.run": ASK},
    "free": {"file.read": ALLOW, "file.write": ALLOW, "system.run": ALLOW},
    "read": {"file.read": ALLOW, "file.write": DENY, "system.run": DENY},
    "closed": {"file.read": DENY, "file.write": DENY, "system.run": DENY},
}
OPENING = tuple(level for level, kinds in LEVELS.items() if ALLOW in kinds.values())
COMMANDS = ("system.run", "system.admin")

_ORDER = (DENY, ASK, ALLOW)

# Lo que se le cuenta a Muse de cada nivel.
TOLD = {
    "ask": "the owner approves each thing you do in this folder",
    "edit": "you may read and change files here without asking; the owner approves each command",
    "free": "you may read and change files and run commands here without asking, as long as the command runs in "
            "this folder (`cwd`) and touches nothing outside it",
    "read": "read only: you may read files here, but not change them or run commands",
    "closed": "closed: the owner does not let you read, change or run anything here",
}


@dataclass(frozen=True)
class Verdict:
    mode: str
    project: str = ""       # el nombre del proyecto que cambió la decisión; vacío si vale el permiso general
    outside: bool = False   # se ejecuta en un proyecto «sin preguntar», pero toca (o puede tocar) algo de fuera
    asks: bool = False      # el nivel del proyecto manda preguntarlo: ningún «permitir siempre» lo cubre
    isolated: bool = False  # con el modo aislado, se escribe fuera de las carpetas abiertas a Muse: se pregunta


def _stricter(one: str, other: str) -> str:
    return min(one, other, key=_ORDER.index)


def _plain(path: str) -> str:
    return os.path.normcase(local_paths.real(path)).rstrip("\\")


def really_inside(path: str, folder: str) -> bool:
    """La ruta de verdad, con los enlaces resueltos, es la carpeta o está dentro. Para dar permiso."""
    try:
        if local_paths.on_this_pc(folder):
            # En un proyecto de este PC, algo que lleve a otro equipo no está dentro: y ni se sigue para mirarlo.
            spot = path[4:] if path.startswith("\\\\?\\") else path
            spot = os.path.abspath(spot)
            if not local_paths.on_this_pc(spot) or not local_paths.stays_local(spot):
                return False
        real, base = _plain(path), _plain(folder)
    except (OSError, ValueError):
        return False
    return len(base) > 2 and (real == base or real.startswith(base + "\\"))


def too_wide(folder: str, home: str | None = None) -> bool:
    """Una carpeta en la que no se deja trabajar sin preguntar: contiene mucho más que un proyecto."""
    try:
        base = _plain(folder)
    except (OSError, ValueError):
        return True
    if len(base) <= 2 or re.fullmatch(r"\\\\[^\\]+(\\[^\\]+)?", base):      # una unidad o un recurso de red entero
        return True
    holds = [home or str(Path.home()), str(own_files.data_folder()), os.environ.get("SystemRoot") or "C:\\Windows"]
    if any(really_inside(place, folder) for place in holds):
        return True
    system = [os.environ.get(name) for name in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData")]
    return any(place and (really_inside(folder, place) or really_inside(place, folder)) for place in system)


# --- Si un comando se queda dentro de la carpeta ---

# Lo que puede esconder adónde va el comando, o lleva a otro sitio: con esto vale el permiso general.
_UNCLEAR = re.compile(r"""(?ix)
    (?<![\w.])\.\.(?![\w.])                                 # la carpeta de arriba
    | (?<!\w)~                                              # la carpeta del usuario
    | %[^%\s]+%                                             # %VARIABLE%
    | \$\{ | \$\((?!\$?_)
    | \$(?!_\b|true\b|false\b|null\b|lastexitcode\b|\?|env:\w+\s*=[^=])   # cualquier variable cuyo valor no se ve
    | \$env:(path|psmodulepath|comspec|home|userprofile|appdata|localappdata)\b
    | \]::                                                  # .NET directo
    | (?<![\w.-])(iex|icm|invoke-expression|invoke-command|add-type|new-object)\b
    | \bfrombase64string\b | \s-e(nc?|ncodedcommand)?\s+[a-z0-9+/=]{12}
    | (^|[\s"'=(,;])(\\\\|//)                               # otro equipo de la red
    | \b(registry::|hkey_|hk(lm|cu|cr|u|cc):)
    | (?<![\w$])(env|function|alias|variable|cert|wsman):
    | \s--global\b | \s--location[=\s]+global\b | \s--system\b | \s-g(\s|$)
    | `
    """)

# Programas que actúan sobre el PC entero, sobre otro equipo, o que abren otro intérprete.
_WHOLE_PC = frozenset("""
    shutdown restart-computer stop-computer logoff stop-process spps taskkill kill reg regedit regsvr32 setx schtasks
    sc net net1 netsh new-service set-service stop-service start-service restart-service remove-service
    register-scheduledtask unregister-scheduledtask set-scheduledtask start-scheduledtask winget choco scoop msiexec
    install-module install-package install-script uninstall-module uninstall-package set-executionpolicy
    new-netfirewallrule set-netfirewallrule remove-netfirewallrule add-mppreference set-mppreference start-process saps
    start runas sudo gsudo wmic invoke-cimmethod invoke-wmimethod set-ciminstance cmdkey certutil bitsadmin
    set-clipboard scb get-clipboard gcb ssh scp sftp ftp cmd powershell pwsh wsl bash sh rundll32 mshta wscript cscript
    icacls takeown attrib mklink subst diskpart format bcdedit usbipd set-acl new-psdrive mount
    explorer control
    """.split())
_LAUNCHERS = ("call",)
_SHELLS = ("cmd", "powershell", "pwsh", "wsl", "bash", "reg", "schtasks")
_DRIVE = re.compile(r"(?i)(?<![a-z0-9_])([a-z]):(?!:)")
_SWITCH = re.compile(r"^/(\w{1,2}|\w+[:=][^\\/\s]\S*)$")
_ROOTED = re.compile(r"""(?:^|[=,:"'(])[\\/]""")
_OPTION = re.compile(r"(?i)^[-/][a-z]:(?![\\/])")        # «-p:Configuration=Release» no es la unidad P
_URL = re.compile(r"(?i)\bhttps?://\S*")
_MAX_WORDS = 1500


def stays_inside(command: str, cwd: str, folder: str) -> bool:
    """Si en el texto del comando no se ve nada que salga de ``folder``. En la duda, no."""
    if not isinstance(command, str) or not really_inside(cwd, folder) or _UNCLEAR.search(command) \
            or _computed(command):
        return False
    try:
        statements = brake._statements(command)
    except Exception:
        return False
    for words in statements:
        names = [os.path.basename(word.replace("/", "\\")).lower() for word, _quoted in words]
        first = next((name for name in names if name not in _LAUNCHERS), "")
        stem = re.sub(r"\.(exe|com|cmd|bat)$", "", first)
        if stem in _WHOLE_PC or stem.startswith("muse-"):
            return False
        if any(re.sub(r"\.(exe|com)$", "", name) in _SHELLS for name in names):
            return False
        # «a,enlace\\b»: en PowerShell la coma hace una lista y cada trozo es una ruta aparte.
        if not all(_word_inside(piece, quoted, cwd, folder)
                   for word, quoted in words for piece in (word.split(",") if "," in word else [word]) if piece):
            return False
        cwd = _moved(words, cwd)
    return True


def _computed(command: str) -> bool:
    """Si PowerShell calcularía algo fuera de las comillas: ``(…)``, ``[…]``, ``{…}``, una tubería ``|``, un
    comentario ``#`` o una comilla sin cerrar.

    Con eso una ruta se puede construir sin que se vea (``(Split-Path (pwd))``, ``(gi .).Parent``,
    ``[char]46``, ``gi . | % Parent``): el texto ya no dice adónde va, así que vale el permiso general."""
    quote = ""
    i = 0
    while i < len(command):
        char = command[i]
        if quote:
            if char == "`" and quote == '"':
                i += 2
                continue
            if char == quote:
                if i + 1 < len(command) and command[i + 1] == quote:    # '' o "" dentro: una comilla escrita
                    i += 2
                    continue
                quote = ""
        elif char in "'\"":
            quote = char
        elif char == "`":
            i += 2
            continue
        elif char in "()[]{}|#":
            # «#» empieza un comentario: lo que va detrás (una comilla suelta, «don't») cambiaría cómo se lee
            # el resto del texto aquí y en PowerShell. Con él, vale el permiso general.
            return True
        i += 1
    return bool(quote)          # una comilla sin cerrar: no se sabe dónde acaba el texto


def _moved(words: list[tuple[str, bool]], cwd: str) -> str:
    """La carpeta en la que queda el comando tras esta instrucción (``cd sub``)."""
    if words[0][0].lower() in brake._MOVES:
        target = next((word for word, _quoted in words[1:] if not word.startswith("-")), None)
        if target and "\x00" not in target:
            return os.path.normpath(os.path.join(cwd, target))
    return cwd


def _word_inside(word: str, quoted: bool, cwd: str, folder: str) -> bool:
    word = _URL.sub("", word)
    if "\x00" in word:
        return False
    if _OPTION.match(word):
        word = word[3:]
    drives = list(_DRIVE.finditer(word))
    for found in drives:
        rest = word[found.start():]
        if not re.match(r"(?i)[a-z]:[\\/]", rest):      # «D:» o «D:archivo»: otra unidad, sin ruta que mirar
            return False
        # Entre comillas puede haber espacios: con la ruta al principio es una sola; si no, se mira cada trozo.
        target = rest if quoted and found.start() == 0 else re.split(r"""[\s"',;]""", rest)[0]
        if not really_inside(re.split(r"[*?]", target)[0], folder) or not _wildcards_inside(target, folder):
            return False
    if drives or _SWITCH.match(word):
        return True
    if _ROOTED.search(word):
        return False                                    # «\\Windows»: cuelga de la unidad
    if word.startswith("-"):
        # Una opción con su valor pegado («--config=..\\x», «-I..\\inc», «-o:salida»): el valor es una ruta.
        glued = re.match(r"^--?[\w-]+?[=:](.*)$", word) if "=" in word or ":" in word else None
        value = glued.group(1) if glued else (word[2:] if re.match(r"^-[A-Za-z]", word) else "")
        if not value:
            return True
        if ".." in re.split(r"[\\/]", value) or value.startswith(".."):
            return False
        word = value
    # Relativa: dentro, salvo que pase por un enlace que lleve fuera.
    part = re.split(r'[*?\[:<>|"]', word)[0]
    if len(part) > 1000:        # texto largo; si lleva barras o comodines, puede ser una ruta que no se miraría
        return not re.search(r"[\\/*?\[]", word)
    return really_inside(os.path.join(cwd, part), folder) and _wildcards_inside(os.path.join(cwd, word), folder)


_MAX_MATCHES = 500
_MAX_SEEN = 5000


def _wildcards_inside(path: str, folder: str) -> bool:
    """Con comodines (``enl*\\b.txt``), lo que encajan de verdad: uno puede ser un junction que lleva fuera.

    Trozo a trozo, y cada carpeta se comprueba antes de abrirla: una que lleve a otro equipo ni se toca. Con
    demasiado que mirar, se pregunta."""
    if not re.search(r"[*?\[]", path):
        return True
    pieces = re.split(r"[\\/]+", path)
    first = next(index for index, piece in enumerate(pieces) if re.search(r"[*?\[]", piece))
    if ".." in pieces[first:]:
        return False            # «x*\\..\\..\\fuera»: Windows lo deshace sobre el texto, encaje algo o no
    spots, seen = ["\\".join(pieces[:first]) + "\\"], 0
    for piece in pieces[first:]:
        if not piece:
            continue
        if not re.search(r"[*?\[]", piece):
            spots = [os.path.join(spot, piece) for spot in spots]
        else:
            found = []
            for spot in spots:
                if not really_inside(spot, folder):
                    return False
                try:
                    with os.scandir(spot) as entries:
                        for entry in entries:
                            seen += 1
                            if seen > _MAX_SEEN or len(found) > _MAX_MATCHES:
                                return False
                            if fnmatch.fnmatch(entry.name, piece):
                                found.append(os.path.join(spot, entry.name))
                except (FileNotFoundError, NotADirectoryError):
                    continue
                except (OSError, ValueError, re.error):
                    return False
            spots = found
        if not all(really_inside(spot, folder) for spot in spots):
            return False
    return True


# --- Qué proyectos toca una petición ---

def _of(path: str, projects: list[dict]) -> dict | None:
    """El proyecto más interior que contiene ``path`` y tiene un nivel puesto."""
    holding = [item for item in projects if own_files.within(path, Path(item["path"]))]
    return max(holding, key=lambda item: len(_plain(item["path"])), default=None)


def _places(command: str, cwd: str) -> set[str]:
    """Las rutas que se ven en un comando, leídas desde ``cwd``. Para restringir: mejor de más que de menos."""
    found: set[str] = set()
    try:
        statements = brake._statements(command)
    except Exception:
        statements = [[(word, False) for word in command.split()]]
    count = 0
    for statement in statements:
        for word, _quoted in statement:
            for part in {word, *word.split()}:
                count += 1
                if count > _MAX_WORDS:
                    return found
                for drive in _DRIVE.finditer(part):
                    found.add(os.path.normpath(part[drive.start():].replace("/", "\\")))
                if part and len(part) < 260 and not re.search(r'[<>|?*"\x00:]', part) and not part.startswith("-"):
                    found.add(os.path.normpath(os.path.join(cwd, part)))
        cwd = _moved(statement, cwd)
    return found


def _mentioned(command: str, cwd: str, projects: list[dict]) -> list[dict]:
    """Los proyectos que un comando nombra o a los que llega desde donde se ejecuta."""
    bases = []
    for item in projects:
        written = os.path.normcase(os.path.normpath(item["path"])).rstrip("\\")
        bases.append((item, {written, _plain(item["path"])}))
    found = []
    for place in _places(command, cwd):
        try:
            shown = {os.path.normcase(place), _plain(place)}
        except (OSError, ValueError):
            continue
        holding = [(len(base), item) for item, roots in bases for base in roots for path in shown
                   if path == base or path.startswith(base + "\\")]
        if holding:
            found.append(max(holding, key=lambda pair: pair[0])[1])
    # Y tal como esté escrita la carpeta, aunque el comando no se deje partir en palabras.
    text = os.path.normcase(command).replace("\\\\", "\\")
    named = [(item, base) for item, roots in bases for base in roots
             if re.search(re.escape(base.replace("\\\\", "\\")) + r"(?![\w-])", text)]
    found += [item for item, base in named
              if not any(other.startswith(base + "\\") for _inner, other in named)]
    return found


def judge(name: str, params: dict, general: str, items: list[dict], home: str) -> Verdict:
    """El permiso que vale para esta petición, con el general y los niveles de los proyectos."""
    projects = [item for item in items if LEVELS.get(item.get("access"))]
    kind = "system.run" if name in COMMANDS else SAME_AS.get(name, name)
    if not projects or kind not in ("file.read", "file.write", "system.run"):
        return Verdict(general)
    if name in COMMANDS:
        return _judge_command(name, params, general, projects, home)
    path = text_files.where(name, params) if name in ("file.glob", "file.grep") else params.get("path")
    if not isinstance(path, str) or not path.strip():
        return Verdict(general)
    verdict = Verdict(general)
    item = _of(path, projects)
    if item is not None:
        wanted = LEVELS[item["access"]][kind]
        if _stricter(wanted, general) == wanted or (really_inside(path, item["path"]) and not too_wide(item["path"], home)):
            verdict = Verdict(wanted, item["name"], asks=wanted == ASK)
    if name in ("file.glob", "file.grep"):
        # Buscar desde más arriba: en los cerrados no se entra (``text_files.closed``); los demás cuentan.
        for inner in projects:
            wanted = LEVELS[inner["access"]][kind]
            if (wanted == ASK and verdict.mode != DENY and inner is not item and own_files.within(inner["path"], Path(path))):
                verdict = Verdict(ASK, inner["name"], asks=True)
    return verdict


def _judge_command(name: str, params: dict, general: str, projects: list[dict], home: str) -> Verdict:
    command = params.get("command") if isinstance(params.get("command"), str) else ""
    cwd = params.get("cwd")
    if isinstance(cwd, str) and cwd and not os.path.isabs(cwd):
        return Verdict(DENY, None)      # no se ejecuta (executor_win.objection): que tampoco cuente como de un proyecto
    cwd = cwd if isinstance(cwd, str) and cwd else home
    verdict, outside = Verdict(general), False
    here = _of(cwd, projects)
    if here is not None and name == "system.run" and LEVELS[here["access"]]["system.run"] == ALLOW and general != ALLOW:
        if not too_wide(here["path"], home) and stays_inside(command, cwd, here["path"]):
            verdict = Verdict(ALLOW, here["name"])
        else:
            outside = True
    for item in [here, *_mentioned(command, cwd, projects)]:
        if item is None:
            continue
        wanted = LEVELS[item["access"]]["system.run"]
        if _stricter(wanted, verdict.mode) == wanted and (wanted != verdict.mode or wanted == ASK and not verdict.asks):
            verdict = Verdict(wanted, item["name"], asks=wanted == ASK)
    return Verdict(verdict.mode, verdict.project, outside and not verdict.project, verdict.asks)


def closed_folders(items: list[dict]) -> tuple[str, ...]:
    """Las carpetas de los proyectos cerrados, para que una búsqueda hecha desde más arriba no entre."""
    shut = [item["path"] for item in items if LEVELS.get(item.get("access"), {}).get("file.read") == DENY]
    return tuple({place for path in shut for place in (os.path.normcase(os.path.normpath(path)), _plain(path))})
