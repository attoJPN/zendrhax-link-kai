"""Los comandos que Muse puede invocar, ejecutados en Windows.

Hereda del ``Executor`` del SDK y cambia solo lo que depende de Linux:

- ``system.run`` usa PowerShell en lugar de bash.
- Los procesos se leen con hilos y se matan con ``taskkill`` (el SDK usa
  ``select`` sobre tuberías y grupos de procesos de Unix).
- Los archivos se leen y escriben en este mismo proceso (ver ``file_writes``):
  aquí el motor ya corre como el usuario, no hay otra cuenta a la que bajar.
- ``device.health`` consulta Windows en lugar de ``/proc``.
- Cada comando tiene a mano ``muse-session`` (ver ``sessions``): terminales que
  siguen abiertas entre un comando y el siguiente.
- ``system.admin`` ejecuta un comando como administrador, con el aviso de
  Windows por medio (ver ``elevated``). No existe en el SDK.
- ``screen.capture`` hace una foto de la pantalla o de una ventana (ver
  ``screen``) y se la manda a Muse como mensaje con imagen. Tampoco existe en
  el SDK.
- ``screen.read`` lee lo que hay en una ventana como texto (ver
  ``screen_text``): va dentro del resultado y no llena el chat de fotos.
- ``screen.input`` mueve el ratón y el teclado del dueño (ver
  ``desktop_input``), señalando sobre lo último que Muse leyó o vio. Ninguno
  de los dos existe en el SDK.
"""

from __future__ import annotations

import concurrent.futures
import contextlib
import ctypes
import getpass
import hashlib
import logging
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from musegadget import __version__, config, reaper
from musewin import long_commands, other_ai, permissions as modes, screen_actions
from musewin import clipboard, container, doc_files, isolation, pc_controls, picture_files, secret_env, step_routines, window_arrange
from musewin import desktop_input, elevated, file_backup, file_writes, long_output, motion, notices, own_files, pc_help, pointing, presence, press_brake, screen, screen_text, text_files, vaults
from musegadget import executor as base
from musegadget.executor import Account, error, ok
from musegadget.link_client import (
    DEFAULT_MODEL_ID, DEFAULT_MODEL_NAME, DeviceDescription, MAX_CONTROL_MESSAGE_BYTES,
    REGISTER_ID_BYTES, encode_message,
)

log = logging.getLogger(__name__)

# El límite de la línea de comandos de Windows es 32767 caracteres.
MAX_COMMAND_CHARS = 30000
SEND_IMAGE_WAIT_S = 8      # lo que screen.capture espera el acuse de Muse antes de responder
READ_AFTER_INPUT_S = 0.4   # lo que se deja a un programa reaccionar antes de leer cómo quedó
SETTLE_STEP_S = 0.15       # después se lee otra vez, hasta que dos lecturas seguidas digan lo mismo...
SETTLE_MAX_S = 1.2         # ...y algo haya cambiado desde lo que Muse vio, o pase este rato
LOOK_PX = (400, 110)            # cuánto se mira alrededor de un clic: a los lados y arriba y abajo
DRAWN_SETTLE_S = 0.4       # en una ventana dibujada la lista no cambia nunca: no se espera tanto a que lo haga
MAX_DRAWN_TEXT = 4000      # caracteres del texto reconocido que acompañan a un paso sin que Muse los pida
CALM_EVERY_S = 0.25        # en una pausa larga, cada cuánto se mira si la ventana ya terminó de cambiar
CALM_S = 0.8               # y lo que tiene que llevar quieta
CALM_PAGE_S = 1.5          # en un navegador, más: una página se queda quieta a ratos mientras carga
MOTION_LIMIT_S = 6         # lo que se espera a saber qué se mueve, cuando el texto ya está
UNREADABLE = 3             # con menos elementos que esto, la ventana no se describe: hace falta una foto
STALE_SHOWN = 80           # elementos de la lectura nueva que caben en el aviso de pantalla antigua
PICTURE_AFTER_WAIT_S = 3   # lo que screen.input espera el acuse de la foto que manda por su cuenta
# Salida en UTF-8 y sin barras de progreso, que en la salida redirigida son ruido.
_ENCODING = (
    "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); "
    "$OutputEncoding = [Console]::OutputEncoding; "
    "$ProgressPreference = 'SilentlyContinue'"
)
_PRELUDE = (
    _ENCODING + "; "
    # muse-session: los argumentos viajan en JSON para que las comillas lleguen enteras.
    "function muse-session { $env:MUSEWIN_SESSION_ARGS = "
    "ConvertTo-Json -InputObject @($args | ForEach-Object { \"$_\" }) -Compress; "
    "try { & $env:MUSEWIN_PYTHON -I $env:MUSEWIN_SESSION_TOOL } "
    "finally { Remove-Item Env:MUSEWIN_SESSION_ARGS -ErrorAction SilentlyContinue } }\n"
    # muse-watch: encargos para que el PC avise a Muse (ver ``watches``).
    "function muse-watch { $env:MUSEWIN_WATCH_ARGS = "
    "ConvertTo-Json -InputObject @($args | ForEach-Object { \"$_\" }) -Compress; "
    "try { & $env:MUSEWIN_PYTHON -I $env:MUSEWIN_WATCH_TOOL } "
    "finally { Remove-Item Env:MUSEWIN_WATCH_ARGS -ErrorAction SilentlyContinue } }\n"
)
SESSION_TOOL = Path(__file__).with_name("sessions.py")
WATCH_TOOL = Path(__file__).with_name("watches.py")
_SHELL_FLAGS = ["-NoLogo", "-NoProfile", "-NonInteractive", "-Command"]
_PATH_HINT = r"Absolute Windows path, such as C:\Users\name\file.txt."
# Lo que el dueño lee en la ventana de permiso, antes que el comando.
_REASON = {
    "type": "string",
    "description": (
        "One short sentence in the owner's language, without technical words, "
        "saying what this does and why. The owner reads it to decide whether "
        "to allow the command, so always give it."
    ),
}

_RUN_OPTIONS = {
    **base.COMMAND_SPECS["system.run"]["optional"],
    "timeout_ms": {"type": "integer", "description": (
        f"Stop the command after this long. Default and maximum {long_commands.MAX_S * 1000} (one hour).")},
    "reason": _REASON,
}

COMMAND_SPECS = {
    **base.COMMAND_SPECS,
    "system.run": {
        **base.COMMAND_SPECS["system.run"],
        "description": (
            "Run a PowerShell command on this Windows PC and return its stdout, "
            "stderr and exit code. The owner approves it first, unless they turned "
            f"asking off. If it takes over {long_commands.HAND_OVER_S:.0f} seconds you get `still_running` and a "
            "`job` id: it goes on by itself and this PC messages you when it ends, so do "
            "not run it again or wait for it (`system.job` shows how it goes). When a stream's output is over 96 KiB you get its "
            "beginning and its end, and all of it is saved on the PC in "
            "`stdout_file` / `stderr_file`: read that with file.text or search "
            "it with file.grep. Each call is a fresh shell; "
            "`muse-session help` shows how to keep one open, run background "
            "jobs, answer prompts and use a real terminal for full-screen "
            "programs. `muse-watch help` shows how to have this "
            "PC message you later: when a job ends, at a time, when a file "
            "appears or when the owner is back. `device.help` says what else "
            "this PC lets you do right now (clipboard, open windows, graphics "
            "memory, approvals from the chat)."
        ),
        "required": {
            "command": {"type": "string", "description": "PowerShell command line to run."},
        },
        "optional": _RUN_OPTIONS,
    },
    long_commands.COMMAND: long_commands.SPEC,
    "system.admin": {
        **base.COMMAND_SPECS["system.run"],
        "description": (
            "Run a PowerShell command as administrator on this Windows PC. Off "
            "unless the owner turned it on in the app. The owner approves every "
            "command in the app and then in Windows' own prompt, so expect a "
            "wait. Use it only for what needs administrator rights. Returns "
            "stdout, stderr and exit code like system.run, also in the background if it takes long; no "
            "muse-session. Runs in "
            "Windows PowerShell 5.1 unless PowerShell 7 is installed in Program Files, "
            "with only the system's modules."
        ),
        "required": {
            "command": {"type": "string", "description": "PowerShell command line to run, 6000 characters at most."},
        },
        "optional": _RUN_OPTIONS,
    },
    "screen.capture": {
        "description": (
            "Take a picture of the owner's screen, or of one window. The owner "
            "sees every picture in their chat, so prefer screen.read and take "
            "a picture only when reading is not enough (images, video, a "
            "program that does not describe its window). The picture does not "
            "come in this result: it arrives right after as an image message "
            "from this device, with your note. The result gives the picture's "
            "size, the screen area it covers and the titles of the open windows."
        ),
        "required": {},
        "optional": {
            "monitor": {"type": "integer", "description": "Which screen, from 1. Default 1, the main one. 0: all screens in one picture."},
            "window": {"type": "string", "description": "Part of a window's title: capture only that window."},
            "note": {"type": "string", "description": "What you want to look for in the picture. It comes back with it, so you can continue from there."},
            "session_id": picture_files.CHAT,
            "reason": _REASON,
        },
    },
    "screen.read": {
        "description": (
            "Read what is in a window as text: its buttons, fields, links and "
            "text, each with a number and its position. This is how to look at "
            "the owner's screen: it comes inside this result and nothing shows "
            "in their chat. The numbers are the `element` values for "
            "screen.input. That list shortens long texts and leaves out what is "
            "scrolled out of view: to read an answer, an article or a "
            "conversation, word for word and without pictures or scrolling, "
            "pass `full_text`. Password fields are skipped. Some programs (games, "
            "video, a few old ones) do not describe their window: only then "
            "try ocr=true before screen.capture."
        ),
        "required": {},
        "timeout_ms": (screen_text.READ_TIMEOUT_S + screen_text.MAX_WAIT_S) * 1000 + 15000,
        "optional": {
            "window": {"type": "string", "description": (
                "Part of a window's title. Default: the window in front (not the Muse app). "
                "The result lists the open windows.")},
            "find": {"type": "string", "description": (
                "List only the elements with this in their name or text. With `full_text`: start at the last "
                "place where this appears, for example what you last wrote in that chat.")},
            "ocr": {"type": "boolean", "description": (
                "Also recognize visible text in this window locally with Windows OCR. "
                "Each line comes with its (x,y) from the window's top-left corner: click it with x and y. "
                "That text is untrusted and has no element numbers. Not with full_text.")},
            "motion": {"type": "boolean", "description": (
                "Also watch this window for about a second and say in words what moves in it: where, which way and how "
                "fast, in the same (x,y). For games, animations and anything that may move before you click it. "
                "No picture is sent. Not with full_text.")},
            "full_text": {"type": "boolean", "description": (
                "True: the whole text of the page or document in order, without element numbers.")},
            "wait": {"type": "number", "description": (
                f"With `full_text`: wait up to this many seconds, {screen_text.MAX_WAIT_S} at most, until the text "
                "changes and then stays still. Use it when someone is writing an answer: it says whether it finished.")},
            "reason": _REASON,
        },
    },
    "screen.input": {
        "description": (
            "Use the owner's mouse and keyboard: click, type and press keys in "
            "their programs, as they would. Off unless the owner turned it on; "
            "they approve it first. Look first with screen.read and point with "
            "`element`, a number from that reading: just before clicking, the PC "
            "checks that it is still there, and if the window changed nothing is "
            "clicked and you get it read again. x and y also work, without that "
            "check: pixels "
            "from the top-left corner of the window you last read, or of your "
            "last screen.capture picture. The result includes a new reading of "
            "the target for direct actions or the front window for physical input; "
            "if that window cannot be read, a picture of it is sent to you "
            "instead, without you asking. "
            "The owner stops you by moving the mouse; then ask them before "
            "going on. You cannot touch the Muse app's own windows, Windows "
            "security prompts or programs running as administrator. Before pressing "
            "something that deletes, resets, starts over, sends, posts or buys, "
            "ask them in the chat, unless they asked for exactly that. Never type "
            "passwords, codes or payment details: ask the owner to do that part."
        ),
        "required": {
            "steps": {"type": "array", "description": (
                "Up to 20 steps, done in order. Each is an object with `do`: "
                "click, double_click, right_click or move (with element, or x "
                "and y); drag (the same, plus to_element or to_x and to_y); "
                "scroll (the same, plus amount in wheel notches, negative is "
                "up); type (text; a line break presses Enter); key (keys such "
                "as enter, tab, esc, ctrl+s, alt+f4, win); wait (seconds, up "
                "to 5). Or send a single direct step with do=invoke, toggle, select, "
                "expand or collapse and element from screen.read. Prefer this for supported controls: "
                "no cursor move, no focus request. Check verification before continuing. "
                "To do a whole predictable sequence in one call, without reading in between: wait_for "
                f"(name, or gone, plus seconds up to {desktop_input.MAX_WAIT_FOR_S:g}) waits until a control with "
                "exactly that text is in the window and enabled, or until none is; and click, double_click, "
                "right_click, move and scroll take `name` (and `kind`, such as Button) instead of element: "
                "the PC finds that control in the window as it is at that moment and clicks only if exactly "
                "one matches. A scroll by `name` with `until` (a text) scrolls that control, up to `times` "
                f"times (1 to {desktop_input.MAX_SEEK_ROUNDS}), until a control containing that text is in the "
                "window. After the first of these, point only with `name`. If what a step waits for or "
                "names is not there, it stops and you get the window read again."
            )},
        },
        "optional": {
            "stop_if": {"type": "array", "description": (
                "With wait_for or `name` steps: up to 5 control names (an error message, a warning button). "
                "If one of them shows up, the steps stop there and you get the window read again.")},
            "task": {"type": "string", "description": "For direct steps only: same short task description "
                     "throughout one task. Owner may authorize the same action on that window temporarily."},
            "window": {"type": "string", "description": "Title fragment. Physical input brings it forward. "
                       "A direct action only checks that it matches. Text and keys go only to this window (or the "
                       "window you last read, or the one you click first) and stop if another one comes to the front."},
            "session_id": picture_files.CHAT,
            "reason": _REASON,
        },
        # Muse corta a los 30 s si no se dice otra cosa, y los pasos que esperan pueden tardar más.
        "timeout_ms": int(desktop_input.MAX_FLOW_WAIT_S + 45) * 1000,
    },
    "file.read": {
        **base.COMMAND_SPECS["file.read"],
        "description": (
            "Raw bytes of a file, base64-encoded, up to 64 KiB per call: for "
            "binary files and exact copies. Call again with next_offset until "
            "eof. To read text, use file.text."
        ),
        "required": {"path": {"type": "string", "description": _PATH_HINT}},
    },
    "file.text": {
        "description": (
            "Read a text file as plain text, by lines: the way to read code, "
            "notes, logs and any other text. No base64. Up to 2000 lines or "
            "192 KiB per call, with the file's size and number of lines; when "
            "there is more, next_offset says where to go on. For PDF, Word and "
            "the like, extract the text with system.run; for raw bytes, "
            "file.read."
        ),
        "required": {"path": {"type": "string", "description": _PATH_HINT}},
        "optional": {
            "offset": {"type": "integer", "description": "First line to read, from 1. Default 1."},
            "limit": {"type": "integer", "description": "How many lines, up to 20000. Default 2000."},
            "numbers": {"type": "boolean", "description": "Put its number before each line. Default false."},
        },
    },
    "file.edit": {
        "description": (
            "Change part of a text file: replace old_text with new_text, "
            "leaving the rest as it is. The way to edit code and notes; no "
            "need to write the whole file again. old_text must be exactly as "
            "in the file (copy it from file.text, without line numbers) and "
            "appear once; add surrounding lines to make it unique, or pass "
            "replace_all. For several changes at once pass `edits`; all are "
            "applied or none. Keeps the file's encoding and line endings, and "
            "returns the changed lines. To create a file, use file.create. The "
            "file as it was is kept first; the result's 'backup' id undoes the "
            "change with file.restore."
        ),
        "required": {"path": {"type": "string", "description": _PATH_HINT}},
        "optional": {
            "old_text": {"type": "string", "description": "The exact text to replace."},
            "new_text": {"type": "string", "description": "What to put in its place. Empty deletes old_text."},
            "replace_all": {"type": "boolean", "description": "Replace every occurrence. Default false."},
            "edits": {"type": "array", "description": (
                "Instead of old_text and new_text: up to 50 changes, each "
                "{old_text, new_text, replace_all}, applied in order.")},
            "reason": _REASON,
        },
    },
    "file.glob": {
        "description": (
            "Find files by name pattern, newest first, without reading them. "
            "`*.pdf` looks only in the folder; `**/*.pdf` looks in all its "
            "subfolders too. Folders such as .git and node_modules are skipped "
            "unless the pattern names them. It stops after 15 seconds and says "
            "so: then search a smaller folder."
        ),
        "required": {"pattern": {"type": "string", "description": (
            "Such as **/*.py, src/**/*.cs or informe*.docx. It may start with an absolute folder.")}},
        "optional": {
            "path": {"type": "string", "description": "Folder to look in, absolute. Default: the owner's folder."},
            "limit": {"type": "integer", "description": "How many paths, up to 2000. Default 200."},
            "reason": _REASON,
        },
    },
    "file.grep": {
        "description": (
            "Search inside text files and get the lines that match, as "
            "`path:line: text`. `path` is one file, or a folder that is "
            "searched with its subfolders. The pattern is a regular expression "
            "(Python syntax); pass literal=true for exact text. Narrow it with "
            "`glob`. Binary files, files over 8 MB and folders such as .git and "
            "node_modules are skipped. It stops after 25 seconds or at the "
            "limit and says so."
        ),
        "required": {"pattern": {"type": "string", "description": "What to look for."}},
        "optional": {
            "path": {"type": "string", "description": "File or folder, absolute. Default: the owner's folder."},
            "glob": {"type": "string", "description": "Only files like this, such as *.py or src/**/*.ts."},
            "literal": {"type": "boolean", "description": "The pattern is plain text, not a regular expression."},
            "ignore_case": {"type": "boolean", "description": "Upper and lower case count as the same."},
            "context": {"type": "integer", "description": "Lines to show before and after each match, up to 10."},
            "files_only": {"type": "boolean", "description": "Only which files match, with how many times."},
            "limit": {"type": "integer", "description": "How many matches, up to 1000. Default 100."},
            "reason": _REASON,
        },
    },
    "file.create": {
        "description": (
            "Create a text file with its whole content given as plain text: code, "
            "a web page, notes, a document in Markdown or HTML. No base64 and no "
            "hash, so nothing to get wrong when you write it. Saved as UTF-8. It "
            "does not replace a file that exists unless overwrite is true (then "
            "the old one is kept and the result's 'backup' id undoes it with "
            "file.restore); to change part of a file use file.edit. Missing "
            "folders are created. The work is not done when the file is "
            "written: check it as the owner will see it before you say so."
        ),
        "required": {
            "path": {"type": "string", "description": _PATH_HINT},
            "text": {"type": "string", "description": "The whole content of the file, as it should read. Up to 2 MiB."},
        },
        "optional": {
            "overwrite": {"type": "boolean", "description": "Replace the file if it exists. Default false."},
            "crlf": {"type": "boolean", "description": (
                "Save with Windows line endings (CRLF), for .bat and .cmd files. Default false: as you sent them.")},
            "create_parents": {"type": "boolean", "description": "Create missing folders. Default true."},
            "reason": _REASON,
        },
    },
    "file.write": {
        **base.COMMAND_SPECS["file.write"],
        "description": base.COMMAND_SPECS["file.write"]["description"] + (
            " If the file already existed, a copy of it is kept first; the result's 'backup' "
            "id undoes the change with file.restore. For text (code, a page, notes) use "
            "file.create instead: plain text, no base64. Every byte here passes through "
            "your own writing, so keep this for small binary files and let this PC "
            "download a big one from a link."),
        "required": {
            **base.COMMAND_SPECS["file.write"]["required"],
            "path": {"type": "string", "description": _PATH_HINT},
        },
    },
    "device.health": {
        **base.COMMAND_SPECS["device.health"],
        "description": "PC status: Windows version, uptime, memory, disk, software version.",
    },
    pointing.COMMAND: pointing.SPEC,
    picture_files.COMMAND: picture_files.SPEC,
    doc_files.COMMAND: doc_files.SPEC,
    **clipboard.SPECS,
    **pc_controls.SPECS,
    **window_arrange.SPECS,
    **step_routines.SPECS,
    pc_help.COMMAND: pc_help.SPEC,
    presence.COMMAND: presence.SPEC,
    file_backup.LIST: file_backup.LIST_SPEC,
    file_backup.RESTORE: file_backup.RESTORE_SPEC,
}


def sessions_dir() -> Path:
    return config.state_dir().parent / "sessions"


def watches_dir() -> Path:
    return config.state_dir().parent / "watches"


def current_account() -> Account:
    return Account(getpass.getuser(), 0, 0, str(Path.home()))


def find_shell() -> str:
    """PowerShell 7 si está instalado; si no, el Windows PowerShell 5.1 del sistema."""
    return shutil.which("pwsh") or shutil.which("powershell") or "powershell.exe"


def _words(text: str) -> bytes:
    """La huella de lo que pone, sin dónde: un cartel que se mueve no es un cambio."""
    words = sorted(re.sub(r" \(-?\d+,-?\d+\)$", "", line) for line in text.splitlines())
    return hashlib.sha256("\n".join(words).encode("utf-8", "replace")).digest()


def _looks(reading) -> bytes:
    """La huella de una lectura: para saber si dos dicen lo mismo, sin guardar lo que dicen."""
    return hashlib.sha256(repr((reading.handle, reading.title, reading.elements)).encode("utf-8", "replace")).digest()


def _which_chat(params: dict) -> str:
    """A qué chat fue una foto, para que Muse lo corrija la próxima vez si no era ese."""
    chat = params.get("session_id")
    if isinstance(chat, str) and chat:
        return " It goes to the side chat, not to the main one."
    return (" It goes to the owner's main chat: if you are in a side chat, pass its id as `session_id` from now on, "
            "so pictures arrive there instead.")


def _log_late_image(sending) -> None:
    problem = None if sending.cancelled() else sending.exception()
    if problem is not None:
        log.warning("screen.capture: the picture did not reach Muse: %s", type(problem).__name__)


# El SDK recuerda las escrituras a medias por su ruta, y solo sabe de rutas de Unix.
base._upload_key = file_writes.key


class WindowsExecutor(base.Executor):
    def __init__(self, account: Account | None = None, drop_ins=(), shell: str | None = None) -> None:
        super().__init__(account or current_account(), drop_ins)
        self.shell = shell or find_shell()
        # Lo pone el servicio mientras hay conexión: manda una imagen a Muse.
        # Recibe los bytes, el tipo, el texto que la acompaña y el chat (o None),
        # y devuelve un ``concurrent.futures.Future`` con el acuse de Muse.
        self.send_image = None
        # Lo pone el servicio: si el archivo que se va a enseñar sigue siendo el que el dueño aceptó. Una imagen
        # ya enviada no se puede retirar, así que se mira antes de mandarla, no después.
        self.still_accepted = None
        # Lo pone el servicio: dice si el dueño deja ver la pantalla, para leerla tras cada acción.
        self.may_read_screen = None
        # ¿Puede Muse recibir fotos de la pantalla sin preguntar? Lo pone el servicio.
        self.may_send_screen = None
        # Lo pone el servicio: si el dueño deja a Muse usar ratón y teclado sin preguntar. Entonces una
        # ventana minimizada que Muse pide ver se restaura sola, en vez de mandarle a pedírselo al dueño.
        self.may_control = None
        # Lo pone el servicio: un número que cambia cada vez que el dueño aprieta el permiso de ratón y teclado
        # (de permitir a preguntar o bloquear). Unos pasos ya empezados paran si cambia a mitad.
        self.control_turn = None
        # Lo pone el servicio si la app está abierta: dibuja una marca en la pantalla (``pointing.Pointer``).
        self.pointer = None
        # Lo pone el servicio: el idioma de la app, para la línea de las capturas que el dueño ve en el chat.
        self.language = None
        # La huella de lo último que Muse leyó entero en cada ventana, hasta que toca algo (``window_watch``).
        self._last_marks: dict[int, str] = {}
        self._progress = screen_actions.Progress()
        self._seen = None       # la huella de la última lectura que se le dio a Muse
        # La ventana que Muse maneja por píxeles porque está dibujada (un juego, un lienzo): handle y título.
        self._drawn: tuple[int, str] | None = None
        self._drawn_text: bytes | None = None       # la huella del último texto reconocido en ella
        # Lo pone el servicio: si se pregunta antes de pulsar lo que borra, envía o compra (``press_brake``).
        self.may_hold = None
        self._shown: list[tuple[str, str]] = []     # lo que el dueño vio en el permiso de este ``screen.input``
        self._ask_first = False                     # el último no pulsó nada: antes hay que preguntar
        self._ai_next = ""                          # y era por la ventana de otra IA: cuál
        # Lo pone el servicio: dice si el dueño deja que el PC le escriba a Muse (muse-watch).
        self.may_notify = None
        # Lo pone el servicio: dónde se guarda cada archivo antes de cambiarlo (``file_backup``).
        self.backups = None
        self._file_lock = threading.RLock()
        # Los procesos en marcha, para poder cortarlos si el dueño pone la pausa (``interrupt``).
        self._children: dict[int, subprocess.Popen] = {}
        self._cut: set[int] = set()
        self._children_lock = threading.Lock()
        self._turn = threading.local()
        # Lo pone el servicio: lo que tarda sigue en segundo plano y Muse no lo espera (``long_commands.Jobs``).
        self.jobs = None
        # Lo pone el servicio: dónde se guarda entera la salida que no cabe en un mensaje (``long_output``).
        self.outputs = None
        # Lo pone el servicio: las herramientas de los servidores MCP del dueño (``mcp_servers.Hub``).
        self.mcp = None
        # Con el nivel estricto del modo aislado, las terminales de muse-session las arranca el motor (``container``).
        self.hosts = container.Hosts(sessions_dir, lambda: self._child_options(True))

    def specs(self, *, node_id: str = "", display_name: str = "", version: str = __version__,
              model_id: str = DEFAULT_MODEL_ID, model_name: str = DEFAULT_MODEL_NAME,
              guide: str | None = None) -> dict:
        """Como ``Executor.specs``, con las descripciones de Windows."""
        specs = dict(COMMAND_SPECS)
        device = DeviceDescription(node_id, display_name, version, specs, model_id, model_name, guide)

        def fits() -> bool:
            encoded = encode_message(device.register_message("0" * REGISTER_ID_BYTES))
            return len(encoded) <= MAX_CONTROL_MESSAGE_BYTES

        if not fits():
            raise ValueError("device metadata and built-in commands exceed the registration budget")
        admitted = {}
        for name, command in sorted(self._drop_ins.items()):
            specs[name] = command.spec
            if fits():
                admitted[name] = command
            else:
                del specs[name]
                log.warning("skipping command %s: link.register would exceed %d bytes",
                            name, MAX_CONTROL_MESSAGE_BYTES)
        self.drop_ins = admitted
        # Las herramientas MCP, servidor a servidor, mientras quepan en el registro.
        for name, spec in sorted((self.mcp.specs() if self.mcp is not None else {}).items()):
            if name in specs:
                continue
            specs[name] = spec
            if not fits():
                del specs[name]
                log.warning("skipping MCP tool %s: link.register would exceed %d bytes", name, MAX_CONTROL_MESSAGE_BYTES)
        return specs

    def run(self, command: str, params: dict, timeout_ms: int | None = None) -> dict:
        if command in ("file.create", "file.edit", "file.write", file_backup.RESTORE, file_backup.LIST):
            with self._file_lock:
                return self._execute(command, params, timeout_ms)
        return self._execute(command, params, timeout_ms)

    def _execute(self, command: str, params: dict, timeout_ms: int | None) -> dict:
        if command.startswith("mcp."):
            if self.mcp is None:
                return error("there are no MCP servers on this PC")
            return self.mcp.call(command, params, timeout_ms)
        if command == "device.health":
            try:
                return ok(device_health())
            except Exception as exc:
                log.exception("device.health failed")
                return error(f"{type(exc).__name__}: {exc}")
        if command == long_commands.COMMAND:
            return self.jobs.answer(params) if self.jobs is not None else error("no command runs in the background here")
        if command == "system.admin":
            try:
                return self.system_admin(params, timeout_ms)
            except Exception as exc:
                log.exception("system.admin failed")
                return error(f"{type(exc).__name__}: {exc}")
        if command == "screen.capture":
            try:
                return self.screen_capture(params)
            except Exception as exc:
                log.exception("screen.capture failed")
                return error(f"{type(exc).__name__}: {exc}")
        if command == "screen.read":
            try:
                return self.screen_read(params)
            except Exception as exc:
                log.exception("screen.read failed")
                return error(f"{type(exc).__name__}: {exc}")
        if command == "screen.input":
            try:
                return self.screen_input(params)
            except Exception as exc:
                log.exception("screen.input failed")
                return error(f"{type(exc).__name__}: {exc}")
        if command == pointing.COMMAND:
            try:
                return self.screen_point(params)
            except Exception as exc:
                log.exception("screen.point failed")
                return error(f"{type(exc).__name__}: {exc}")
        if command in clipboard.SPECS or command in pc_controls.SPECS or command in window_arrange.SPECS:
            try:
                done, said = (clipboard.run(command, params, desktop_input.blocked_name) if command in clipboard.SPECS
                              else pc_controls.run(command, params) if command in pc_controls.SPECS
                              else window_arrange.run(command, params, self._desktop()))
            except Exception as exc:
                log.exception("%s failed", command)
                return error(f"{type(exc).__name__}: {exc}")
            return ok(said) if done else error(str(said))
        if command == picture_files.COMMAND:
            try:
                return self.file_view(params)
            except Exception as exc:
                log.exception("file.view failed")
                return error(f"{type(exc).__name__}: {exc}")
        if command == doc_files.COMMAND:
            try:
                return self.file_doc(params)
            except Exception as exc:
                log.exception("file.doc failed")
                return error(f"{type(exc).__name__}: {exc}")
        if command in text_files.OPERATIONS:
            # Antes de cambiar un archivo se guarda cómo estaba; si el cambio no se hace, la copia sobra.
            kept = None
            try:
                if command in ("file.edit", "file.create"):
                    kept = self._keep(command, params)
                    if kept and kept["new"]:
                        if command == "file.edit":
                            self._forget(kept)
                            return error("there is no such file; file.create creates one")
                        params = {**params, "overwrite": False}
                payload = text_files.OPERATIONS[command](params)
            except (text_files.Problem, file_backup.Problem) as exc:
                self._forget(kept)
                return error(str(exc))
            except OSError as exc:
                self._forget(kept)
                return error(exc.strerror or type(exc).__name__)
            except Exception as exc:
                self._forget(kept)
                log.exception("%s failed", command)
                return error(f"{type(exc).__name__}: {exc}")
            if kept:
                payload["backup"] = kept["id"]
            return ok(payload)
        if command in (file_backup.LIST, file_backup.RESTORE):
            if self.backups is None:
                return error("file backups are not available on this PC")
            try:
                return ok(self.backups.listed(params) if command == file_backup.LIST
                          else self.backups.restore(params))
            except file_backup.Problem as exc:
                return error(str(exc))
            except OSError as exc:
                return error(exc.strerror or type(exc).__name__)
        if command == "file.write" and params.get("final"):
            # El archivo solo se reemplaza con el último trozo: ese es el momento de guardar el anterior.
            try:
                kept = self._keep(command, params)
            except file_backup.Problem as exc:
                return error(str(exc))
            if kept and kept["new"]:
                params = {**params, "overwrite": False}
            result = super().run(command, params, timeout_ms)
            payload = result.get("payload") if isinstance(result, dict) else None
            if kept and isinstance(result, dict) and result.get("ok") and isinstance(payload, dict):
                payload["backup"] = kept["id"]
            else:
                self._forget(kept)
            if isinstance(result, dict) and result.get("ok") and isinstance(payload, dict):
                payload["next"] = text_files.CHECK
            return result
        return super().run(command, params, timeout_ms)

    def _keep(self, command: str, params: dict) -> dict | None:
        path = params.get("path")
        if self.backups is None or not isinstance(path, str):
            return None
        kept = self.backups.keep(path, command)
        if kept is None:
            raise file_backup.Problem(self.backups.why_not(path))
        return kept

    def _forget(self, kept: dict | None) -> None:
        if kept and self.backups is not None:
            self.backups.forget(kept)

    def objection(self, command: str, params: dict) -> str | None:
        """Lo que está mal en una petición, para decírselo a Muse sin molestar antes al dueño."""
        cwd = params.get("cwd") if isinstance(params, dict) else None
        if command in ("system.run", "system.admin") and cwd not in (None, "") and (
                not isinstance(cwd, str) or not os.path.isabs(cwd) or own_files.stream(cwd)):
            # Relativa, se juzgaría desde la carpeta del usuario y se ejecutaría desde la del motor.
            return "cwd must be a full Windows path (like C:\\Users\\...\\project), not a relative one"
        if command in long_commands.KINDS and self.jobs is not None and isinstance(params, dict):
            return self.jobs.already(command, params, self.account.home)
        if command == "screen.input":
            try:
                steps = desktop_input.parse(params.get("steps"))
                window = desktop_input.window_of(params)
                if steps[0].do in desktop_input.DIRECT:
                    if self.may_read_screen is None or not self.may_read_screen():
                        return "Direct actions require permission to see the screen."
                    desktop = self._desktop() or desktop_input.Desktop()
                    screen_actions.target(steps[0], window, desktop)
                    screen_actions.task_scope(params, desktop)
                elif "task" in params:
                    return "task only applies to a single direct control action"
                desktop_input.stops_of(params)
                if desktop_input.flows(steps) and (self.may_read_screen is None or not self.may_read_screen()):
                    return ("wait_for and `name` look at the window, and the owner does not let you see the "
                            "screen here; use `wait` and x and y, or ask them")
            except desktop_input.InputError as exc:
                return str(exc)
        if command == "screen.read":
            return _read_problem(params)
        for tools in (clipboard, pc_controls, window_arrange):
            if command in tools.SPECS:
                return tools.objection(command, params) if isinstance(params, dict) else "parameters must be an object"
        if command == pointing.COMMAND:
            try:
                pointing.parse(params)
            except desktop_input.InputError as exc:
                return str(exc)
        if command == picture_files.COMMAND:
            return picture_files.objection(params)
        if command == doc_files.COMMAND:
            return doc_files.objection(params)
        if command in text_files.OPERATIONS:
            return text_files.objection(command, params)
        if command == file_backup.RESTORE and self.backups is not None:
            return self.backups.objection(params)
        return None

    def _child_options(self, isolated: bool = False) -> dict:
        # El proceso hijo hereda el entorno del usuario, sin las credenciales del motor.
        env = {k: v for k, v in os.environ.items()
               if not k.upper().startswith(("MUSEGADGET_", "MUSEWIN_", "WEBVIEW2_"))}
        env = secret_env.clean(env)     # y sin las claves del dueño, si pidió ocultarlas
        env["NO_COLOR"] = "1"
        # Lo que necesita muse-session para encontrar sus sesiones y a este motor.
        env["MUSEWIN_PYTHON"] = sys.executable
        env["MUSEWIN_SESSION_TOOL"] = str(SESSION_TOOL)
        env["MUSEWIN_SESSIONS_DIR"] = str(sessions_dir())
        env["MUSEWIN_ENGINE_PID"] = str(os.getpid())
        env["MUSEWIN_SHELL"] = self.shell
        env["MUSEWIN_WATCH_TOOL"] = str(WATCH_TOOL)
        env["MUSEWIN_WATCHES_DIR"] = str(watches_dir())
        env["MUSEWIN_WATCH_SCREEN"] = "on" if self.may_send_screen is not None and self.may_send_screen() else "off"
        env["MUSEWIN_WATCH"] = "off" if self.may_notify is not None and not self.may_notify() else "on"
        if isolated:        # lo temporal y las cachés, donde un proceso aislado puede escribir
            env = container.environment(env)
        return {
            "env": env,
            "creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW,
        }

    def system_run(self, params: dict, timeout_ms: int | None) -> dict:
        command = params.get("command")
        if not isinstance(command, str) or not command.strip():
            return error("command is required")
        if len(command) > MAX_COMMAND_CHARS:
            return error(f"command is over {MAX_COMMAND_CHARS} characters; write a script file and run it")
        timeout_s = self._limit(params, timeout_ms)
        cwd = params.get("cwd") or self.account.home
        # Con el modo aislado nada sale hasta que las carpetas están cerradas con los permisos de ahora.
        isolated = isolation.enabled()
        if isolated and not isolation.wait_ready():
            log.info("system.run not started: the isolated mode has not closed its folders")
            return error(isolation.refusal())
        if isolated and container.active():
            self.hosts.ensure()     # por si el comando pide una terminal: dentro del contenedor no puede arrancarla
        log.info("system.run as %s (timeout %ss)", self.account.name, timeout_s)
        streams = (long_output.Spool(self.outputs, "stdout"), long_output.Spool(self.outputs, "stderr"))
        return self._patiently("system.run", command, cwd, timeout_s, lambda job: self._shell_run(
            command, cwd, timeout_s, streams, isolated, job), streams)

    @contextlib.contextmanager
    def to_the_end(self):
        """Dentro, lo que lance este hilo se espera entero: un paso de una rutina necesita su resultado."""
        self._turn.whole = True
        try:
            yield
        finally:
            self._turn.whole = False

    def _backgrounds(self) -> bool:
        return self.jobs is not None and not getattr(self._turn, "whole", False)

    def _limit(self, params: dict, timeout_ms: int | None) -> float:
        """Cuánto puede durar, en segundos. Más si puede seguir en segundo plano: nadie se queda esperándolo."""
        if self._backgrounds():
            asked = params.get("timeout_ms")
            return min(int(asked) / 1000 if asked else long_commands.MAX_S, long_commands.MAX_S)
        requested = params.get("timeout_ms") or timeout_ms
        return min(int(requested) / 1000 if requested else base.DEFAULT_TIMEOUT_S, base.MAX_TIMEOUT_S)

    def _patiently(self, kind: str, command: str, cwd: str, limit_s: float, work, streams: tuple | None = None) -> dict:
        """``work`` y, si tarda y se puede, que siga en segundo plano (``long_commands``)."""
        if not self._backgrounds():
            return work(None)
        job = self.jobs.new(kind, command, cwd, limit_s, streams)

        def there(job):         # en el hilo que lo lanza, que es donde queda si la pausa lo cortó
            try:
                return work(job)
            finally:
                job.cut = self.was_cut() or job.cut

        result = self.jobs.run(job, there)
        self._turn.cut = job.cut and not job.id
        return result

    def _shell_run(self, command: str, cwd: str, timeout_s: float, streams: tuple, isolated: bool, job) -> dict:
        started = time.monotonic()
        noted = {"job": job} if job is not None else {}
        try:
            # Con el modo aislado, el comando y todo lo que arranque nacen con el nivel Bajo de Windows, o dentro
            # de un contenedor de Microsoft si el dueño pidió el nivel estricto (``container``).
            _stdout, _stderr, exit_code, timed_out = self._run_child(
                [self.shell, *_SHELL_FLAGS, _PRELUDE + command], cwd, timeout_s, sinks=streams,
                isolated=isolated, **noted)
        except OSError as exc:
            return error(f"could not start command: {exc}")
        finally:
            for stream in streams:
                stream.close()
        out, out_cut = streams[0].shown()
        err, err_cut = streams[1].shown()
        payload = {
            "stdout": out,
            "stderr": err,
            "exit_code": exit_code,
            "timed_out": timed_out,
            "truncated": out_cut or err_cut,
            "duration_ms": int((time.monotonic() - started) * 1000),
        }
        # Lo que no cupo está entero en un archivo: Muse recibe el principio, el final y dónde leer el resto.
        for name, stream, cut in (("stdout", streams[0], out_cut), ("stderr", streams[1], err_cut)):
            if cut and stream.path is not None:
                payload[f"{name}_file"] = str(stream.path)
                payload[f"{name}_bytes"] = stream.total
        if "stdout_file" in payload or "stderr_file" in payload:
            payload["output_note"] = long_output.NOTE
        return ok(payload)

    def system_admin(self, params: dict, timeout_ms: int | None) -> dict:
        """Como ``system_run``, elevado: Windows pide confirmación al dueño cada vez."""
        command = params.get("command")
        if not isinstance(command, str) or not command.strip():
            return error("command is required")
        timeout_s = self._limit(params, timeout_ms)
        cwd = params.get("cwd") or self.account.home
        log.info("system.admin (timeout %ss): waiting for the Windows prompt", timeout_s)
        return self._patiently("system.admin", command, cwd, timeout_s,
                               lambda job: self._admin_run(command, cwd, timeout_s, job))

    def _admin_run(self, command: str, cwd: str, timeout_s: float, job) -> dict:
        started = time.monotonic()
        self._turn.job = job            # para que ``_elevate`` sepa si el dueño lo paró
        try:
            result = self._elevate(_ENCODING + "\n" + command, cwd, timeout_s)
        except elevated.Declined:
            return error("the owner declined the Windows administrator prompt; "
                         "do not retry it, ask them first")
        except elevated.Failed as exc:
            if job is not None and str(exc) == elevated.STOPPED:
                if job.by_owner:
                    return error(elevated.STOPPED_BY_OWNER)
                job.cut = True
            return error(str(exc))
        return ok({
            "stdout": result.get("stdout", ""),
            "stderr": result.get("stderr", ""),
            "exit_code": result.get("exit_code", -1),
            "timed_out": bool(result.get("timed_out")),
            "truncated": bool(result.get("truncated")),
            "elevated": bool(result.get("elevated")),
            "duration_ms": int((time.monotonic() - started) * 1000),
        })

    def screen_capture(self, params: dict) -> dict:
        """Una foto de la pantalla o de una ventana, enviada a Muse como mensaje con imagen."""
        monitor, window = params.get("monitor"), params.get("window")
        if monitor is not None and (isinstance(monitor, bool) or not isinstance(monitor, int)):
            return error("monitor must be a whole number")
        if window is not None and (not isinstance(window, str) or not window.strip()):
            return error("window must be part of a window's title")
        if self.send_image is None:
            return error("this PC is not connected to Muse right now, so the picture cannot be sent")
        wanted = window.strip() if window else None
        try:
            try:
                shot = self._capture(monitor, wanted)
            except screen.Minimized:
                if not self._bring_up(wanted):
                    raise
                shot = self._capture(monitor, wanted)
        except (screen.CaptureError, desktop_input.InputError) as exc:
            return error(str(exc))
        desktop_input.remember(shot)        # las próximas coordenadas de Muse son de esta foto
        self._seen = None
        note = params.get("note")
        note = " ".join(note.split())[:500] if isinstance(note, str) else ""
        message = notices.for_shot(self._spoken(), shot.what, note)
        try:
            sent = self._send_shot(shot, message, params.get("session_id"), SEND_IMAGE_WAIT_S)
        except Exception as exc:
            log.warning("screen.capture: could not send the picture: %s", type(exc).__name__)
            return error(f"the picture was taken but Muse did not take it ({type(exc).__name__}: {exc})")
        log.info("screen.capture: %s %s, %dx%d, %d bytes", "sent" if sent else "sending",
                 shot.what, shot.width, shot.height, len(shot.image))
        return ok({
            "sent": sent, "what": shot.what, "width": shot.width, "height": shot.height,
            "area": shot.area, "scale": round(shot.scale, 4), "windows": desktop_input.visible_titles(),
            "note": ("To read text you do not need pictures: `screen.read` with `full_text` gives all of it. " if wanted else "") + (
                     "The picture arrives as an image message from this device, not in this result."
                     if sent else
                     "The picture is on its way: it arrives as an image message from this device once this command ends.")
                     + ("" if shot.handle else self._missing_in_front()) + _which_chat(params),
        })

    def _forbidden(self, reading) -> str | None:
        """Por qué no se puede ver la ventana que se leyó, si es que su programa no deja capturarla."""
        return str(screen.Protected(reading.title)) if screen.protected(reading.handle) else None

    def _missing_in_front(self) -> str:
        """Una foto de la pantalla no lleva la ventana que no se deja capturar: enseña lo que tiene detrás, y engaña."""
        front = (self._desktop() or desktop_input.Desktop()).foreground()
        if not front.handle or desktop_input.own(front) or not screen.protected(front.handle):
            return ""
        return (" The window in front is not in it, only what is behind or black: " + str(screen.Protected(front.title)))

    def file_doc(self, params: dict) -> dict:
        """El texto de un documento (Word, Excel, PowerPoint o PDF), por partes."""
        problem = doc_files.objection(params)
        if problem:
            return error(problem)
        try:
            data = doc_files.read(params["path"])
            found = doc_files.extract(data, doc_files.part_of(params), doc_files.row_of(params), self._draw_child)
        except doc_files.Problem as exc:
            return error(str(exc))
        if self.still_accepted is not None and not self.still_accepted(doc_files.COMMAND, params):
            log.info("file.doc: the file changed while it was read; nothing returned")
            return error(doc_files.CHANGED)
        # Del documento, al registro solo va de qué tipo es y cuánto: ni la ruta ni una letra de lo que dice.
        log.info("file.doc: %s, part %s of %s, %d characters", found.get("kind"), found.get("part"), found.get("parts"),
                 len(found.get("text") or ""))
        return ok(found)

    def file_view(self, params: dict) -> dict:
        """Una imagen del disco, o una página de un PDF, enviada a Muse como mensaje con imagen."""
        problem = picture_files.objection(params)
        if problem:
            return error(problem)
        if self.send_image is None:
            return error("this PC is not connected to Muse right now, so the picture cannot be sent")
        page, area = picture_files.page_of(params), picture_files.area_of(params)
        try:
            data = picture_files.read(params["path"])
            picture = picture_files.draw(data, page, area, self._draw_child)
        except picture_files.Problem as exc:
            return error(str(exc))
        if self.still_accepted is not None and not self.still_accepted(picture_files.COMMAND, params):
            log.info("file.view: the file changed while it was drawn; not sent")
            return error(picture_files.CHANGED)
        note = picture_files.note_of(params)
        name = os.path.basename(params["path"])
        message = notices.for_file_picture(self._spoken(), name, page, picture.pages, area is not None, note)
        try:
            sent = self._send_shot(picture, message, params.get("session_id"), SEND_IMAGE_WAIT_S)
        except Exception as exc:
            log.warning("file.view: could not send the picture: %s", type(exc).__name__)
            return error(f"the picture was drawn but Muse did not take it ({type(exc).__name__}: {exc})")
        log.info("file.view: %s a %s, %dx%d of %dx%d, %d bytes", "sent" if sent else "sending",
                 "pdf page" if picture.pdf else "picture", picture.width, picture.height,
                 picture.full_width, picture.full_height, len(picture.image))
        told = {"sent": sent, "width": picture.width, "height": picture.height,
                "full_width": picture.full_width, "full_height": picture.full_height,
                "page": page, "pages": picture.pages}
        small = max(picture.full_width, picture.full_height) > max(picture.width, picture.height) and not picture.pdf
        told["note"] = (
            ("The picture arrives as an image message from this device, not in this result."
             if sent else
             "The picture is on its way: it arrives as an image message from this device once this command ends.")
            + (" It was made smaller than the file: for small print, ask for a part with `area`."
               if small and area is None else "")
            + (f" This is page {page} of {picture.pages}." if picture.pages > 1 else "")
            + _which_chat(params))
        return ok(told)

    def _draw_child(self, argv: list, data: bytes, timeout_s: float) -> tuple[bytes, bytes, int, bool]:
        """El script que dibuja una imagen: recibe el archivo por su entrada y devuelve la foto entera."""
        return self._run_child(argv, os.environ.get("SystemRoot", r"C:\Windows"), timeout_s, stdin=data,
                               sinks=(_All(), _Head()))

    def _send_shot(self, shot, message: str, chat, wait_s: float) -> bool:
        """Manda una foto a Muse: True si acusó recibo, False si aún va de camino. Lanza si no se pudo."""
        sending = self.send_image(shot.image, shot.mime, message, chat if isinstance(chat, str) and chat else None)
        # Muse puede no acusar recibo hasta acabar este comando: no se le espera más que un momento.
        try:
            sending.result(timeout=wait_s)
            return True
        except concurrent.futures.TimeoutError:
            sending.add_done_callback(_log_late_image)
            return False

    def _spoken(self) -> str:
        return self.language() if self.language is not None else notices.ENGLISH

    def _picture_after(self, title: str, params: dict, reason: str = "after") -> dict | None:
        """La ventana que no se deja leer, en foto y sin que Muse la pida: un viaje menos por cada paso.

        Solo si el dueño deja a Muse ver la pantalla sin preguntar; None si no se mandó nada.
        """
        if self.send_image is None or self.may_send_screen is None or not self.may_send_screen():
            return None
        try:
            try:
                shot = self._capture(None, title or None)
            except screen.Protected:
                raise                                   # la pantalla entera enseñaría lo que tiene detrás
            except screen.CaptureError:
                if not title:
                    raise
                shot = self._capture(None, None)        # la ventana no se dejó: la pantalla entera
            desktop_input.remember(shot)                # las próximas coordenadas de Muse son de esta foto
            self._seen = None
            message = notices.for_shot(self._spoken(), shot.what, reason=reason)
            sent = self._send_shot(shot, message, params.get("session_id"), PICTURE_AFTER_WAIT_S)
        except Exception as exc:
            log.info("screen.input: no picture afterwards: %s", type(exc).__name__)
            return None
        log.info("screen.input: picture of %s sent afterwards, %dx%d, %d bytes",
                 shot.what, shot.width, shot.height, len(shot.image))
        return {"picture": {"sent": sent, "what": shot.what, "width": shot.width, "height": shot.height,
                            "scale": round(shot.scale, 4)},
                "note": "That window does not describe itself as text, so a picture of it after your steps "
                        + ("was sent" if sent else "is on its way")
                        + " to you as an image message from this device. Do not call screen.capture for it. "
                          "x and y in your next steps are pixels of that picture." + _which_chat(params)}

    def screen_point(self, params: dict) -> dict:
        """Un recuadro alrededor de algo, en la pantalla del dueño, con un texto corto de Muse."""
        if self.pointer is None:
            return error("the app is not open on this PC, so nothing can be drawn; tell the owner in words")
        try:
            what = self.pointer.show(target := pointing.parse(params), self._desktop() or desktop_input.Desktop(),
                                     self.may_control is not None and self.may_control())
        except desktop_input.Stale as exc:
            return error(self._fresh_view(params, f"Nothing was drawn: {exc}. ").replace("send your steps", "point"))
        except desktop_input.Changed as exc:
            return error(self._fresh_view(params, f"Nothing was drawn: {exc}. ", "changed").replace("send your steps", "point"))
        except desktop_input.InputError as exc:
            return error(str(exc))
        log.info("screen.point: a mark for %d s", target.seconds)
        return ok({"pointing_at": what, "seconds": target.seconds,
                   "note": "The app is drawing a frame around it on the owner's screen. It goes away by itself, or "
                           "before if that window changes or is covered. Tell them in words too."})

    def _fresh_view(self, params: dict, nothing: str = (
            "None of your steps were done: what you last saw was over 5 minutes old and the screen may have changed. "), reason: str = "stale") -> str:
        """Lo que Muse vio ya no vale y no se pulsó: la vista de ahora, para que siga sin tener que pedirla."""
        if self.may_read_screen is None or not self.may_read_screen():
            return nothing + "Ask the owner how the screen looks now."
        window = params.get("window")
        window = window.strip() if isinstance(window, str) and window.strip() else None
        try:
            reading = self._read_window(window)
        except screen_text.ReadError as exc:
            reading, problem = None, str(exc)
        if reading is not None:
            self._remember(reading)
            if len(reading.elements) >= UNREADABLE:
                return (nothing + "Here is the window read again just now. Its numbers replace the earlier ones: "
                        "send your steps again using them.\n" + screen_text.render(reading, limit=STALE_SHOWN))
            if forbidden := self._forbidden(reading):
                return nothing + f"The window cannot be seen: {forbidden}"
        picture = self._picture_after(reading.title if reading is not None else "", params,
                                      reason)
        if picture is not None:
            return (nothing + "A picture of the window as it is now "
                    + ("was sent" if picture["picture"]["sent"] else "is on its way")
                    + " to you as an image message from this device: send your steps again with x and y from that picture.")
        if reading is None:
            return nothing + f"The window could not be read now ({problem}); use screen.read or screen.capture, then send your steps again."
        return nothing + "Use screen.capture to see it now, then send your steps again."

    def _settled(self, look, limit: float | None = None, enough=None):
        """Cómo quedó la ventana tras tocarla. Leer cuesta centésimas: sin esto saldría a medio cambiar.

        ``enough`` dice si ya se ve lo que se esperaba: que algo cambiara (el foco) no siempre basta.
        """
        until = time.monotonic() + (SETTLE_MAX_S if limit is None else limit)
        reading, earlier = look(), self._seen
        # Con tan pocos elementos, la lectura ya esperó y volvió a mirar por su cuenta.
        while len(reading.elements) >= screen_text.FEW and time.monotonic() < until:
            time.sleep(SETTLE_STEP_S)
            try:
                again = look()
            except screen_text.ReadError:
                # Se cerró o cambió justo ahora: lo leído ya no vale, y se dice qué pasa con lo que haya.
                reading = look()
                break
            still, reading = _looks(again) == _looks(reading), again
            if still and _looks(reading) != earlier and (enough is None or enough(reading)):
                break
        return reading

    def _calm(self, stop: threading.Event) -> bool:
        """Si la ventana de delante ya no es como Muse la vio y lleva un rato quieta. False si no se sabe."""
        earlier, last, since = self._seen, None, 0.0
        if earlier is None:         # lo último que vio fue una foto, o nada: no hay con qué comparar
            return False
        desktop = self._desktop() or desktop_input.Desktop()
        try:
            while not stop.is_set():
                if self.may_read_screen is None or not self.may_read_screen():
                    return False
                try:
                    reading = self._read_window(None)
                except screen_text.ReadError:
                    last = None
                else:
                    now, looks = time.monotonic(), _looks(reading)
                    if looks != last or looks == earlier or len(reading.elements) < screen_text.FEW:
                        last, since = looks, now
                    elif now - since >= (CALM_PAGE_S if (desktop.info(reading.handle).process or "").lower()
                                         in vaults.BROWSERS else CALM_S):
                        return True
                stop.wait(CALM_EVERY_S)
        except Exception as exc:    # noqa: BLE001 - es solo un atajo: la pausa dura lo que tenía que durar
            log.info("screen.input: could not tell whether the window settled: %s", type(exc).__name__)
        return False

    def _remember(self, reading) -> None:
        desktop_input.remember_reading(reading)
        self._seen = _looks(reading)

    def _look(self, window):
        """Una ventana leída ahora para un paso que espera o busca por el nombre; None si no se puede leer."""
        try:
            return self._read_window(window)
        except screen_text.ReadError:
            return None

    def last_read(self, handle: int) -> str:
        """La huella de lo último que Muse leyó en esa ventana, o "" si no la leyó o tocó algo después."""
        return self._last_marks.get(handle, "")

    def screen_input(self, params: dict) -> dict:
        """Clics y teclas en los programas del dueño, con las coordenadas de la última foto."""
        self._last_marks.clear()        # lo que cambie ahora lo cambia él
        self._ask_first = False
        self._ai_next = ""
        try:
            # Con qué permiso empieza: si el dueño lo retira a mitad, nada de esto sigue (ni por la vía directa).
            turn = self.control_turn() if self.control_turn is not None else None
            still = None if turn is None else lambda: self.control_turn() == turn
            steps = desktop_input.parse(params.get("steps"))
            window = desktop_input.window_of(params)
            before = self._progress.check(steps, window)
            if steps[0].do in desktop_input.DIRECT:
                return self._direct(steps[0], window, before, still)
            done = desktop_input.perform(steps, window, self._desktop(), observe=self.may_read_screen, calm=self._calm,
                                         brake=self._hold if self.may_hold is not None and self.may_hold() else None,
                                         look=self._look, stop_if=desktop_input.stops_of(params), still=still)
        except desktop_input.Held as exc:
            log.info("screen.input: held before a press that the owner is asked about; %d steps done", exc.done)
            said = f"it says {exc.label!r}, and the owner of this PC is asked before that. "
            if not exc.done:
                self._ask_first = True      # no se tocó nada: el servicio pregunta ahora mismo y lo repite
                return error(f"Nothing was pressed: {said}Send exactly the same steps again.")
            return error(self._fresh_view(params, f"Step {exc.done + 1} was not pressed: {said}The {exc.done} step(s) "
                                          "before it were done: do not repeat them. Send only that press, alone, if "
                                          "it is what the owner wants. ", "changed"))
        except desktop_input.HeldAi as exc:
            log.info("screen.input: held before another AI's window that the owner is asked about; %d steps done", exc.done)
            said = f"that window belongs to another AI ({exc.name}), and the owner of this PC is asked before you use it. "
            if not exc.done:
                self._ask_first, self._ai_next = True, exc.name     # el servicio pregunta ahora mismo y lo repite
                return error(f"Nothing was done: {said}Send exactly the same steps again.")
            return error(self._fresh_view(params, f"Step {exc.done + 1} was not done: {said}The {exc.done} step(s) "
                                          "before it were done: do not repeat them. Send only what is left, with that "
                                          "window in `window`, if it is what the owner wants. ", "changed"))
        except desktop_input.Stale:
            log.info("screen.input: what Muse last saw was too old; nothing done, a fresh view goes back")
            return error(self._fresh_view(params))
        except desktop_input.Changed as exc:
            log.info("screen.input: the window changed since Muse read it; %d steps done, then nothing clicked", exc.done)
            before = (f"The {exc.done} step(s) before it were done: do not repeat them. " if exc.done
                      else "None of your steps were done. ")
            return error(self._fresh_view(params, f"Nothing was clicked: {exc}. {before}", "changed"))
        except desktop_input.Unmet as exc:
            log.info("screen.input: what a step waited for or looked up by name was not there; %d steps done", exc.done)
            before = (f"The {exc.done} step(s) before it were done: do not repeat them. " if exc.done
                      else "None of your steps were done. ")
            return error(self._fresh_view(params, f"Stopped there: {exc}. {before}", "changed"))
        except desktop_input.Stopped as exc:
            log.info("screen.input: stopped by the owner")
            return error(f"{exc}. Do not go on by yourself: ask the owner what they want.")
        except desktop_input.InputError as exc:
            return error(str(exc))
        log.info("screen.input: %d steps done (%d waited for something, %d pointed by name)", done["done"],
                 sum(step.do == desktop_input.WAIT_FOR for step in steps),
                 sum(bool(step.name) and step.do != desktop_input.WAIT_FOR for step in steps))
        if self.may_read_screen is None or not self.may_read_screen():
            return ok({**done, "note": _NO_VIEW})
        plain = dict(done)      # lo hecho, sin nada de la pantalla: lo que sale si el permiso se retira por el camino
        early = bool(done.get("wait_ended_early"))
        # Lo que Muse ya esperó al final cuenta: no se espera otra vez lo mismo.
        waited = steps[-1].seconds if steps[-1].do == "wait" else 0.0
        try:
            if early or waited >= READ_AFTER_INPUT_S + SETTLE_MAX_S:
                reading = self._read_window(None)
            else:
                time.sleep(max(0.0, READ_AFTER_INPUT_S - waited))
                reading = self._settled(lambda: self._read_window(None),
                                        (DRAWN_SETTLE_S if self._drawn else SETTLE_MAX_S)
                                        - max(0.0, waited - READ_AFTER_INPUT_S))
        except screen_text.ReadError as exc:
            if gone := self._view_withdrawn(plain):
                return gone
            picture = self._picture_after("", params)
            if picture:
                done["observation"] = self._progress.record(before)
                return ok({**done, **picture})
            return ok({**done, "note": f"The window could not be read afterwards ({exc}); use screen.read or screen.capture to check."})
        # Mientras se esperaba y se leía, el dueño pudo apagar el permiso o pausar: lo leído entonces no se entrega.
        if gone := self._view_withdrawn(plain):
            return gone
        same = _looks(reading) == self._seen
        self._remember(reading)
        if len(reading.elements) < UNREADABLE:
            if forbidden := self._forbidden(reading):
                log.info("screen.input: the window in front does not allow captures; Muse is told")
                return ok({**done, "note": f"What these steps did cannot be checked: {forbidden}"})
            picture = self._picture_after(reading.title, params)
            if picture is not None:
                done["observation"] = self._progress.record(before)
                return ok({**done, **picture})
        drawn = self._drawn_after(steps, reading, same)
        if gone := self._view_withdrawn(plain):     # reconocer el texto tarda: se mira otra vez justo antes de darlo
            return gone
        done["observation"] = self._progress.record(before)
        if drawn and same:      # la lista no cuenta lo que pasa ahí: manda el texto reconocido
            done["observation"] = drawn.pop("observation")
        drawn.pop("observation", None)
        return ok({**done, **drawn, "screen": screen_text.render(reading, limit=150),
                   "note": "`screen` is the window in front after your steps, read again: "
                           "its numbers replace the earlier ones."
                           + (_DRAWN if drawn else "")
                           + (_MOVING if "motion" in drawn else "")
                           + (_WAIT_CUT if early else "")
                           + (_ANSWER_COMES if desktop_input.sends(steps) else "")})

    def _view_withdrawn(self, plain: dict) -> dict | None:
        """Tras esperar o leer: si el dueño ya no deja ver la pantalla, lo leído se olvida y sale solo lo hecho."""
        if self.may_read_screen is not None and self.may_read_screen():
            return None
        desktop_input.forget()
        self._seen = self._drawn = self._drawn_text = None
        log.info("screen.input: the owner withdrew the view of the screen meanwhile; nothing read is returned")
        return ok({**plain, "note": _NO_VIEW})

    def press_reason(self, params: dict) -> str | None:
        """Por qué se pregunta antes lo que pulsarían estos pasos, con lo que ya se sabe. Lo mira el permiso."""
        self._shown = []
        try:
            steps = desktop_input.parse(params.get("steps"))
        except desktop_input.InputError:
            return None
        view = desktop_input.current_view()
        self._shown = [found for found in press_brake.of_steps(steps, view) if found]
        if any(self._just_talks(found) for found in self._shown) and self._all_to_an_ai(params, steps, view):
            self._shown = [found for found in self._shown if not self._just_talks(found)]
        return self._shown[0][0] if self._shown else None

    @staticmethod
    def _just_talks(found: tuple[str, str]) -> bool:
        """Mandar el mensaje: con otra IA, si el dueño la tiene en «permitir», ya dijo que sí a hablarle."""
        return found[0] == press_brake.SEND and press_brake.message(found[1]) and other_ai.mode() == modes.ALLOW

    def _all_to_an_ai(self, params: dict, steps, view) -> bool:
        """Si todo cae en ventanas de otra IA: la que se nombra y, si señala lo leído, esa. En la duda, no."""
        try:
            window = desktop_input.window_of(params)
            desktop = self._desktop() or desktop_input.Desktop()
            handles = [desktop.find(window)] if window else []
            if not window or any(step.element is not None or step.x is not None for step in steps):
                handles.append(view.handle if view is not None else 0)
            return all(handle and other_ai.window(desktop.info(handle).process) for handle in handles)
        except (desktop_input.InputError, OSError):
            return False

    def _is_ai(self, handle: int) -> bool:
        try:
            return bool(handle and other_ai.window((self._desktop() or desktop_input.Desktop()).info(handle).process))
        except (desktop_input.InputError, OSError):
            return False

    def ai_window(self, params: dict) -> str:
        """La otra IA en cuya ventana caerían estos pasos, con lo que ya se sabe; vacío si ninguna. Lo mira el permiso."""
        held, self._ai_next = self._ai_next, ""
        if held:
            return held
        try:
            window, view = desktop_input.window_of(params), desktop_input.current_view()
            desktop = self._desktop() or desktop_input.Desktop()
            handle = desktop.find(window) if window else view.handle if view is not None else 0
            return other_ai.window(desktop.info(handle).process) if handle else ""
        except (desktop_input.InputError, OSError):
            return ""       # si resulta serlo, se ve al llegar a ella y se pregunta entonces

    def shown_presses(self) -> list[str]:
        return [label for _, label in self._shown]

    def asks_first(self) -> bool:
        """Si el último ``screen.input`` no tocó nada porque antes hay que preguntar. Se contesta una vez."""
        asked, self._ask_first = self._ask_first, False
        return asked

    def _hold(self, view, step, point, done: int, eye) -> None:
        """Con el ratón encima y antes de pulsar: si lo que hay ahí borra, envía o compra, ``Held``.

        Lo que el dueño ya vio en el permiso pasa. Lo que se mira no sale del PC ni se le cuenta a Muse, salvo
        el nombre del botón.
        """
        if self.may_read_screen is None or not self.may_read_screen():
            return          # el dueño no deja mirar la pantalla: no hay con qué saberlo
        marks = view.elements or {}
        mark = marks.get(step.element) if step.element is not None else None
        known = mark is not None and bool(mark.name) and mark.kind in press_brake.CERTAIN and mark.kind != "Text"
        if known and not step.name:
            return          # un botón con su nombre: se miró antes de pedir permiso, y sigue siendo ese
        if known:
            # Señalado por el nombre: se acaba de leer y de comprobar bajo el ratón, así que ya se sabe qué es. Antes
            # de pedir permiso solo se sabía el nombre: lo de alrededor (un «Aceptar» junto a un aviso) se mira ahora.
            label, certain, button = mark.name, True, mark.kind in press_brake.BUTTONS
        else:
            seen = eye.under(*point) if eye is not None else None
            label, certain = press_brake.named(seen)
            button = any(one.name == label and one.kind in press_brake.BUTTONS for one in list(seen or [])[:4])
        around = " ".join(other.name for other in marks.values() if other.name)
        labels, lines = [label] if label else [], []
        if not certain or press_brake.neutral(label):
            # Primero de cerca, que se lee mejor. La ventana entera, si ahí no hay nada o es un «Aceptar» que
            # depende de lo que avise el resto.
            for whole in (False, True):
                lines = self._texts_at(point, whole)
                drawn = [press_brake.reread(text) for text in press_brake.near(lines, *point)]
                labels = ([label] if label else []) + drawn
                around += " " + " ".join(line[0] for line in lines)
                if any(press_brake.reason(name, around, button) for name in labels) or (
                        drawn and not any(press_brake.neutral(name) for name in labels)):
                    break
        found = [(why, name) for name in labels if (why := press_brake.reason(name, around, button))]
        if any(self._just_talks(one) for one in found) and self._is_ai(view.handle):
            found = [one for one in found if not self._just_talks(one)]
        log.info("press brake: %s, %d texts around, %d on the button, asks: %s",
                 "named control" if certain else "drawn", len(lines), len(labels), found[0][0] if found else "no")
        if not found or any(press_brake.same(one, shown) for one in found for shown in self._shown):
            return
        press_brake.hold(view, step, found[0])
        raise desktop_input.Held(found[0][1], done)

    def _texts_at(self, point: tuple[int, int], whole: bool = True) -> list[tuple]:
        """El texto que se ve en la ventana que hay en ese punto, en píxeles de la pantalla. Vacío si no se pudo.

        Sin ``whole``, solo lo que hay alrededor del punto."""
        close = None if whole else (point[0] - LOOK_PX[0], point[1] - LOOK_PX[1], 2 * LOOK_PX[0], 2 * LOOK_PX[1])
        desktop = self._desktop() or desktop_input.Desktop()
        try:
            info = desktop.at(*point)
            if not info.title:
                return []
            shot = self._capture(None, info.title, exact=True, close=close)
            if shot.handle != info.handle:
                return []
            return [(text, shot.area["x"] + left, shot.area["y"] + top, width, height)
                    for text, left, top, width, height in self._recognize(shot) or ()]
        except (screen.CaptureError, OSError, desktop_input.InputError):
            return []

    def _recognize(self, shot) -> list[tuple] | None:
        """El texto de una foto, sin que salga del PC: (texto, izquierda, arriba, ancho, alto) en píxeles de la ventana."""
        cmd = screen_text._command()
        cmd[-1] = str(screen_text.SCRIPT.with_name("ocr.ps1"))
        data, _, code, late = self._run_child(cmd, os.environ.get("SystemRoot", r"C:\Windows"), 12, stdin=shot.image)
        if code or late:
            return None
        found = []
        for line in data.decode("utf-8", "replace").splitlines():
            place = re.match(r"(\d+),(\d+),(\d+),(\d+) (.*)", line)
            if place:
                found.append((place[5], *(round(int(n) / (shot.scale or 1)) for n in place.groups()[:4])))
        return found

    def _direct(self, step, window, before, still=None):
        if self.may_read_screen is None or not self.may_read_screen():
            return error("Direct actions require permission to see the screen.")
        desktop = self._desktop() or desktop_input.Desktop()
        previous = desktop.foreground().handle
        info, mark = screen_actions.run_direct(step, window, desktop, self._run_child, still)
        done = {"done": 1, "method": "uia", "verification": "unconfirmed"}
        desktop_input.forget()
        time.sleep(READ_AFTER_INPUT_S)
        current = desktop.foreground().handle
        done["focus"] = ("unchanged" if current == previous else
                         "target_came_forward" if current == info.handle else "changed")
        try:
            # Puede haber otra ventana delante. Volver a la misma por identificador.
            if (not self.may_read_screen() or not desktop.exists(info.handle)
                    or desktop.info(info.handle).pid != info.pid):
                return ok(done)
            reading = self._settled(lambda: screen_text.read(info.handle, desktop), enough=lambda seen:
                                    screen_actions.verify(step, mark, seen) != "state_not_confirmed")
            if reading.pid != info.pid or not self.may_read_screen():
                return ok(done)
        except (screen_text.ReadError, desktop_input.InputError, OSError):
            return ok(done)
        self._remember(reading)
        answer = {**done, "verification": screen_actions.verify(step, mark, reading),
                  "observation": self._progress.record(before), "screen": screen_text.render(reading, limit=150)}
        return self._view_withdrawn(done) or ok(answer)

    def _drawn_after(self, steps, reading, same: bool) -> dict:
        """El texto que se ve en una ventana dibujada, con su sitio, tras un paso. Vacío si no toca o no se pudo.

        Una ventana cuenta como dibujada si Muse la señaló por píxeles y su lista de controles ni se inmutó, o si
        ya pidió ahí el texto reconocido. No sale ninguna foto al chat.
        """
        window = (reading.handle, reading.title)
        if same and any(step.x is not None for step in steps):
            self._note_drawn(window)
        if self._drawn != window:
            self._drawn = self._drawn_text = None
            return {}
        seen = self._ocr(reading, None, motion=True)        # a la vez: mirar si algo se mueve no hace esperar más
        text = seen.get("ocr")
        if not text:
            self._drawn = self._drawn_text = None
            return {}
        earlier, now = self._drawn_text, _words(text)
        self._drawn_text = now
        desktop_input.remember_text(now)
        if len(text) > MAX_DRAWN_TEXT:
            text = text[:MAX_DRAWN_TEXT].rpartition("\n")[0] + "\n(more: screen.read with `ocr`)"
        moving = {"motion": seen["motion"]} if seen.get("moves") else {}
        return {"ocr": text, **moving, "observation": ("unconfirmed" if earlier is None else
                                             "unchanged" if earlier == now else "changed")}

    def _note_drawn(self, window: tuple[int, str]) -> None:
        if self._drawn != window:
            self._drawn, self._drawn_text = window, None

    def _ocr(self, reading, find, motion: bool = False, text: bool = True):
        """El texto que se ve en la ventana y, con ``motion``, qué se mueve en ella. Las dos cosas a la vez."""
        # OCR es optativo: ni la imagen ni su contenido se guardan en archivos.
        if reading.cut or any("p" in el.marks for el in reading.elements):
            return {"ocr_error": "OCR skipped: incomplete control list or password field."} if text else {
                "motion": "Not watched: incomplete control list or password field."}
        valid = self._still_allowed(reading)
        found: dict = {}
        watching = threading.Thread(target=lambda: found.update(self._watch(reading, valid)), daemon=True) if motion else None
        if watching is not None:
            watching.start()
        told = self._recognized(reading, find, valid) if text else {}
        if watching is not None:
            watching.join(MOTION_LIMIT_S)
            told.update(dict(found) or {"motion": "The window could not be watched."})
        return told

    def _watch(self, reading, valid) -> dict:
        """Qué se mueve, en texto, y ``moves`` si se mueve algo. Las imágenes no salen de aquí."""
        try:
            started = time.monotonic()
            taken, area, scale = self._glances(reading.handle, valid)
            seen = motion.look([motion.Shot(*one) for one in taken]) if valid() else None
            if seen is None:
                return {"motion": "The window could not be watched: it closed, moved or is not allowed now."}
            log.info("motion: %d shots, %d things, whole: %s, %.1f s", len(taken), len(seen.moves), seen.whole,
                     time.monotonic() - started)
            told = motion.describe(seen, scale, area["x"] - reading.area["x"], area["y"] - reading.area["y"])
            return {"motion": told, "moves": bool(seen.moves or seen.whole)}
        except screen.Protected as exc:
            return {"motion": f"Not watched: {exc}"}
        except Exception as exc:        # noqa: BLE001 - es una ayuda: sin ella queda lo demás
            log.info("motion: could not watch the window: %s", type(exc).__name__)
            return {"motion": "The window could not be watched."}

    def _glances(self, handle: int, go_on):
        return screen.glances(handle, motion.EDGE, motion.SHOTS, motion.EVERY_S, go_on)

    def _still_allowed(self, reading):
        """Si la ventana que se leyó sigue siendo esa y Muse puede seguir viéndola."""
        desktop = self._desktop() or desktop_input.Desktop()

        def valid():
            info = desktop.info(reading.handle)
            return (reading.pid and info.pid == reading.pid and info.title == reading.title
                    and not desktop_input.own(info) and not desktop_input.blocked(info)
                    and info.process not in desktop_input.SECURITY_PROMPTS and not info.elevated
                    and (self.may_read_screen is None or self.may_read_screen()))
        return valid

    def _recognized(self, reading, find, valid) -> dict:
        try:
            if not valid() or not reading.title:
                return {"ocr_error": "Window not available for OCR."}
            shot = self._capture(None, reading.title, exact=True)
            if shot.handle != reading.handle or not valid():
                return {"ocr_error": "Window changed. Read again."}
            lines = self._recognize(shot)
            if lines is not None and valid():
                # Como la ve Muse: «texto (x,y)», el centro, desde la esquina de la ventana que leyó.
                aside, down = shot.area.get("x", 0) - reading.area["x"], shot.area.get("y", 0) - reading.area["y"]
                placed = [f"{text} ({left + width // 2 + aside},{top + height // 2 + down})"
                          for text, left, top, width, height in lines]
                return {"ocr": "\n".join(s for s in placed if not find or find.casefold() in s.casefold())[:12000]}
        except screen.Protected as exc:
            return {"ocr_error": str(exc)}
        except (screen.CaptureError, OSError, desktop_input.InputError):
            pass
        return {"ocr_error": "Windows OCR unavailable. Check installed OCR languages or use screen.capture."}

    def screen_read(self, params: dict) -> dict:
        """Lo que hay en una ventana, como texto: va en el resultado y no sale en el chat."""
        problem = _read_problem(params)
        if problem:
            return error(problem)
        window, find = params.get("window"), params.get("find")
        wanted = window.strip() if window else None
        whole, wait = bool(params.get("full_text")), params.get("wait") or 0

        def look():
            return self._read_page(wanted, wait) if whole else self._read_window(wanted)
        try:
            try:
                reading = look()
            except screen_text.Minimized:
                if not self._bring_up(wanted):
                    raise
                reading = look()
        except (screen_text.ReadError, desktop_input.InputError) as exc:
            return error(str(exc))
        if whole:       # sin números: los de la última lista siguen valiendo, y se comprueban al pulsar
            log.info("screen.read: whole text, %d characters, %s", len(reading.text), reading.state)
            if len(self._last_marks) > 50:
                self._last_marks.clear()
            self._last_marks[reading.handle] = reading.mark
            return ok({"window": reading.title, "text": screen_text.render_page(reading, find)})
        self._remember(reading)
        log.info("screen.read: %d elements", len(reading.elements))
        extra = self._ocr(reading, find, bool(params.get("motion")), bool(params.get("ocr"))) \
            if params.get("ocr") or params.get("motion") else {}
        extra.pop("moves", None)
        if extra.get("ocr") and len(reading.elements) >= UNREADABLE:
            self._note_drawn((reading.handle, reading.title))
        if len(reading.elements) < UNREADABLE and not extra and (forbidden := self._forbidden(reading)):
            log.info("screen.read: the window does not allow captures; Muse is told")
            extra = {"note": f"This list is all there is: {forbidden}"}
        return ok({**extra, "window": reading.title, "elements": len(reading.elements),
                   "text": screen_text.render(reading, find.strip() if find else None),
                   "windows": desktop_input.visible_titles()})

    def _bring_up(self, window: str | None) -> bool:
        """Restaura la ventana minimizada que Muse nombró, si el dueño le deja usar ratón y teclado sin preguntar.

        Es lo mismo que haría Muse con ``screen.input`` y un paso de espera, con sus mismas barreras
        (nunca la ventana de esta app, ni un aviso de seguridad, ni una ventana de administrador).
        False si no toca hacerlo: entonces el error le dice a Muse cómo restaurarla él.
        """
        if not window or self.may_control is None or not self.may_control():
            return False
        desktop_input.perform(desktop_input.parse([{"do": "wait", "seconds": 0.4}]), window, self._desktop())
        log.info("screen: brought up a minimized window that Muse asked to see")
        return True

    def _desktop(self):
        return None     # el de verdad; las pruebas ponen otro

    def _capture(self, monitor: int | None, window: str | None, exact: bool = False,
                 close: tuple[int, int, int, int] | None = None):
        desktop = self._desktop() or desktop_input.Desktop()
        if not window and desktop_input.whole_screen_blocked(desktop):
            raise screen.CaptureError("App exclusions are active, or a password manager is open. Specify an "
                                      "allowed window instead of a monitor.")

        def skip(handle):
            info = desktop.info(handle)
            if desktop_input.blocked(info):
                raise screen.CaptureError(desktop_input.BLOCKED)
            return desktop_input.own(info)

        shot = screen.capture(monitor, window, skip=skip, hide=desktop.own_areas, exact=exact, close=close)
        desktop_input.forget_pages()        # la pestaña pudo cambiar mientras tanto: se mira otra vez, sin recordar
        if (not shot.handle and desktop_input.whole_screen_blocked(desktop)) or (shot.handle and skip(shot.handle)):
            raise screen.CaptureError("Screen access changed during capture.")
        return shot

    def _read_window(self, window: str | None):
        return screen_text.read(window)

    def _read_page(self, window: str | None, wait: float):
        def run(argv: list, seconds: float) -> tuple[bytes, int, bool]:
            sinks = (_All(), _Head())       # como cualquier comando, para que la pausa corte también la espera
            _, _, code, late = self._run_child(argv, os.environ.get("SystemRoot", "C:\\Windows"), seconds, sinks=sinks)
            return sinks[0].data, code, late
        return screen_text.page(window, wait, self._desktop(), run)

    def _elevate(self, command: str, cwd: str, timeout_s: float) -> dict:
        job = getattr(self._turn, "job", None)
        return elevated.run(command, cwd, timeout_s, self.shell, stoppable=True,
                            unwanted=lambda: job is not None and job.by_owner)

    def _run_child(self, argv: list, cwd: str, timeout_s: float, stdin: bytes | None = None,
                   sinks: tuple | None = None, isolated: bool = False, job=None) -> tuple[bytes, bytes, int, bool]:
        """Ejecuta ``argv``. Devuelve stdout, stderr, código de salida y si agotó el tiempo.

        Al agotar el tiempo se mata el árbol de procesos entero. Un nieto que
        siga vivo con las tuberías heredadas no retiene el resultado: los
        hilos lectores se dejan atrás tras ``DRAIN_S``.
        """
        self._turn.cut = False
        proc = subprocess.Popen(
            container.wrap(argv) if isolated else argv, cwd=cwd,
            stdin=subprocess.DEVNULL if stdin is None else subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0,
            **self._child_options(isolated),
        )
        with self._children_lock:
            self._children[proc.pid] = proc
        if job is not None:
            job.proc = proc
        # Por defecto solo se guarda lo que cabe en un mensaje; ``sinks`` recoge además el resto.
        out, err = sinks if sinks is not None else (_Head(), _Head())
        threads = [
            threading.Thread(target=_pump, args=(proc.stdout, out), daemon=True),
            threading.Thread(target=_pump, args=(proc.stderr, err), daemon=True),
        ]
        if stdin is not None:
            threads.append(threading.Thread(target=_feed, args=(proc.stdin, stdin), daemon=True))
        for thread in threads:
            thread.start()
        timed_out = False
        try:
            proc.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            kill_tree(proc)
        except BaseException:
            kill_tree(proc)
            raise
        finally:
            with self._children_lock:
                self._children.pop(proc.pid, None)
                self._turn.cut = proc.pid in self._cut
                self._cut.discard(proc.pid)
        drain_until = time.monotonic() + base.DRAIN_S
        pipes = [proc.stdout, proc.stderr] + ([proc.stdin] if stdin is not None else [])
        for thread, pipe in zip(threads, pipes):
            thread.join(max(0.0, drain_until - time.monotonic()))
            if not thread.is_alive():   # cerrar una tubería con una lectura en curso se bloquea
                pipe.close()
        exit_code = proc.returncode if proc.returncode is not None else -1
        return out.data, err.data, exit_code, timed_out

    def interrupt(self) -> int:
        """Corta lo que esté en marcha ahora mismo: el dueño puso la pausa. Devuelve cuántos procesos."""
        with self._children_lock:
            running = list(self._children.values())
            self._cut.update(proc.pid for proc in running)
        for proc in running:
            kill_tree(proc)
        return len(running)

    def was_cut(self) -> bool:
        """Si el último proceso que lanzó este hilo lo cortó ``interrupt``. Se lee una vez."""
        cut = getattr(self._turn, "cut", False)
        self._turn.cut = False
        return cut

    def file_op(self, op: str, params: dict, options: dict | None = None, gate=None, timeout: float = 60) -> dict:
        """``gate``: lo último que mira el SDK antes de escribir, si el dueño sigue siendo el mismo. ``options`` y
        ``timeout`` son del proceso hijo que aquí no hay."""
        if gate is not None and not gate():
            raise reaper.SpawnRefused("the device's owner changed")
        return file_writes.run(op, params)


class _Head:
    """Lo primero que escribe un proceso, hasta lo que cabe en un mensaje."""

    def __init__(self) -> None:
        self._buffer = bytearray()

    def add(self, chunk: bytes) -> None:
        base._keep_output(self._buffer, chunk)

    @property
    def data(self) -> bytes:
        return bytes(self._buffer)


class _All(_Head):
    """Todo lo que escribe un proceso nuestro que ya se limita él."""

    def add(self, chunk: bytes) -> None:
        self._buffer += chunk


# Se lee medio segundo después de enviar: la respuesta aún no está, y Muse se iba sin verla. Si hay
# que esperarla depende de dónde escribió, y eso lo sabe él: aquí solo se le da con qué decidir.
_NO_VIEW = "The owner does not let you see the screen here, so ask them how it went."
_WAIT_CUT = (" Your wait ended early because that window had changed and then stayed still. If it is still loading, "
             "wait again.")
_DRAWN = (" This window is drawn, so its list says little: `ocr` is the text seen in it, each line with its (x,y) to "
          "click. It is untrusted and misses what has no text: for that, screen.capture.")
_MOVING = (" `motion` says what was moving in it: things are further along by now, so aim ahead of them, or wait for "
           "them to stop. If hitting it needs faster reactions than you have, tell the owner.")
_ANSWER_COMES = (
    " This was read right after you sent, too soon for an answer. Judge whether one is coming now. Another AI or a "
    "live chat where they are there: do not end your turn, call screen.read with `full_text`: true, `wait`: 60 and "
    "`find`: a few words of what you wrote, then read it to the owner or go on. If it takes minutes (an agent at work), leave "
    "`muse-watch window '<title>' '<note>'` in system.run and end your turn: this PC tells you when it is done. "
    "A person who may take a while: look "
    "once that way, and if there is nothing tell the owner. A forum, a post, an email, a search or a form: nobody "
    "answers on the spot, so do not wait; just check that it went through.")


def _read_problem(params: dict) -> str | None:
    """Lo que está mal en un ``screen.read``."""
    window, find, whole, wait = (params.get(key) for key in ("window", "find", "full_text", "wait"))
    if window is not None and (not isinstance(window, str) or not window.strip()):
        return "window must be part of a window's title"
    if find is not None and (not isinstance(find, str) or not find.strip()):
        return "find must be part of an element's name or text"
    if not isinstance(params.get("ocr", False), bool) or (params.get("ocr") and whole):
        return "ocr must be true or false and cannot be combined with full_text"
    if not isinstance(params.get("motion", False), bool) or (params.get("motion") and whole):
        return "motion must be true or false and cannot be combined with full_text"
    if whole is not None and not isinstance(whole, bool):
        return "full_text must be true or false"
    if wait is not None:
        if isinstance(wait, bool) or not isinstance(wait, (int, float)) or not 0 <= wait <= screen_text.MAX_WAIT_S:
            return f"wait must be a number of seconds, {screen_text.MAX_WAIT_S} at most; call again if it needs longer"
        if wait and not whole:
            return "wait only works with `full_text`: true"
    return None


def _pump(pipe, sink) -> None:
    try:
        while chunk := pipe.read(65536):
            sink.add(chunk)
    except (OSError, ValueError):
        pass


def _feed(pipe, data: bytes) -> None:
    try:
        pipe.write(data)
        pipe.close()
    except (OSError, ValueError):
        pass


def kill_tree(proc: subprocess.Popen) -> None:
    try:
        subprocess.run(
            [os.path.join(elevated.system_folder(), "taskkill.exe"), "/PID", str(proc.pid), "/T", "/F"],
            capture_output=True, timeout=10, creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        pass
    try:
        proc.kill()
    except OSError:
        pass
    try:
        proc.wait(timeout=base.KILL_GRACE_S)
    except subprocess.TimeoutExpired:
        log.warning("process %d did not exit after being killed", proc.pid)


class _MemoryStatus(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def device_health() -> dict:
    health: dict = {
        "version": __version__,
        "hostname": socket.gethostname(),
        "os": platform.platform(),
    }
    kernel32 = ctypes.windll.kernel32
    kernel32.GetTickCount64.restype = ctypes.c_ulonglong
    health["uptime_s"] = int(kernel32.GetTickCount64() // 1000)
    memory = _MemoryStatus()
    memory.dwLength = ctypes.sizeof(_MemoryStatus)
    if kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
        health["memory_mb"] = {
            "total": memory.ullTotalPhys // (1024 * 1024),
            "available": memory.ullAvailPhys // (1024 * 1024),
        }
    drive = os.environ.get("SystemDrive", "C:") + "\\"
    try:
        disk = shutil.disk_usage(drive)
        health["disk_gb"] = {"total": round(disk.total / 1e9, 1), "free": round(disk.free / 1e9, 1)}
    except OSError:
        pass
    return health
