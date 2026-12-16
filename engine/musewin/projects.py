"""Los proyectos del dueño: dónde está cada cosa en este PC.

Un agente de código se abre dentro de una carpeta y ahí lo encuentra todo.
Muse llega al PC «desde fuera» y no sabe dónde está nada: el dueño tenía que
darle la ruta en el chat cada vez. Aquí el dueño apunta sus carpetas de
trabajo, con un nombre y una nota corta, y Muse las ve en ``device.help``.

- La lista la lleva el dueño desde la app (página «Proyectos»). Muse solo la
  lee: no puede añadir, cambiar ni quitar proyectos.
- No encierra a Muse. El dueño puede elegir para cada proyecto un nivel de permiso
  propio (``project_access``); sin elegir nada, valen los permisos de siempre.
- Como guarda permisos, el archivo va sellado (``own_files``): si cambia por fuera,
  se repone y se avisa.
- Si la carpeta es un repositorio git, se le dice la rama y si hay cambios sin
  confirmar, para que mire antes de editar.
- Las notas largas (cómo se compila, cómo se prueba) van en un archivo
  ``AGENTS.md`` dentro de la carpeta: Muse lo lee al empezar y apunta ahí lo
  que aprende, con el permiso de archivos de siempre. El dueño puede leerlo y
  corregirlo, y lo usan también otros agentes de código.
"""

from __future__ import annotations

import ctypes
import json
import logging
import os
import re
import threading
from pathlib import Path

from musewin import own_files, project_access

log = logging.getLogger(__name__)

MAX_PROJECTS = 40
MAX_NAME_CHARS = 60
MAX_NOTE_CHARS = 600
NOTES_FILES = ("AGENTS.md", "CLAUDE.md")    # el primero que exista; si no hay, Muse crea AGENTS.md

TOPIC = """\
Projects: the folders the owner works in, listed by them in the app (Projects page).

- When the owner names a project ("the web", "the invoice app"), find it in this list and work in
  that folder: do not ask them for the path. Pass it as `cwd` to `system.run` and `muse-session`.
- The list does not fence you in: you can still work anywhere your permissions allow.
- Each project can have its own permissions, shown below as `Allowed here`; without that line, the
  general ones apply. Where a project runs commands without asking, pass its folder as `cwd` and keep
  the command inside: naming anything outside, a variable, another shell, `muse-session` or something
  that acts on the whole PC makes the owner be asked as usual. What cannot be undone is still asked.
  Do not look for another way into a project that is closed or read only: tell the owner.
- Before you start in a project, read its notes file if it has one (shown below, `AGENTS.md`):
  how to build, how to test, what not to touch. When you learn something that will matter next
  time (the command that builds, where the tests are, a trap), add it there with `file.edit`, or
  create `AGENTS.md` in the project folder with `file.write`. Keep it short. The owner reads and
  corrects that file; it is better than your memory because it lives with the project.
- In a git repository, look at the state shown below before you edit: if there are uncommitted
  changes that are not yours, say so and do not mix yours into them without asking.
- Only the owner changes this list. If a project is missing, ask them to add it in the app.
"""


def _clean(value: object, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(value.replace("\x00", " ").split())[:limit]


def _note(value: object) -> str:
    if not isinstance(value, str):
        return ""
    lines = [" ".join(line.split()) for line in value.replace("\x00", " ").splitlines()]
    return "\n".join(line for line in lines if line)[:MAX_NOTE_CHARS]


class Projects:
    """La lista, guardada en un archivo de la carpeta de datos."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._lock = threading.Lock()
        self._unsaved = False
        # Cambiado con la app cerrada: los niveles que abren algo se pierden; los que cierran se quedan.
        self.tampered = own_files.broken(self.path)
        self._items: list[dict] = self._on_disk()
        if self.tampered:
            log.warning("projects: the file is not the one this app saved; no project opens anything now")
            for item in self._items:
                if item["access"] in project_access.OPENING:
                    item["access"] = project_access.GENERAL
            self._save()
        else:
            own_files.seal(self.path)

    def _on_disk(self) -> list[dict]:
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = []
        items = []
        for item in saved if isinstance(saved, list) else []:
            if isinstance(item, dict) and isinstance(item.get("id"), str) and isinstance(item.get("path"), str):
                access = item.get("access")
                items.append({
                    "id": item["id"], "path": item["path"],
                    "name": _clean(item.get("name"), MAX_NAME_CHARS) or os.path.basename(item["path"]) or item["path"],
                    "note": _note(item.get("note")),
                    "access": access if isinstance(access, str) and access in project_access.LEVELS
                    else project_access.GENERAL,
                })
        return items[:MAX_PROJECTS]

    def _save(self) -> bool:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_name(self.path.name + ".tmp")
            temporary.write_text(json.dumps(self._items, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(temporary, self.path)
            own_files.seal(self.path)
            self._unsaved = False
        except OSError as exc:
            log.warning("the projects could not be saved: %s", exc.strerror or type(exc).__name__)
            self._unsaved = True
        return not self._unsaved

    def verify(self) -> bool:
        """True si el archivo ya no dice lo que la app guardó (alguien lo cambió por fuera): se repone."""
        with self._lock:
            changed = not self._unsaved and (self._on_disk() != self._items or own_files.broken(self.path))
            if changed or self._unsaved:
                self._save()
            return changed

    def rules(self) -> list[dict]:
        """Nombre, carpeta y nivel de cada proyecto, para decidir permisos (sin mirar el disco)."""
        with self._lock:
            return [{"name": item["name"], "path": item["path"], "access": item["access"]} for item in self._items]

    def listing(self) -> list[dict]:
        """Para la app: cada proyecto, y si su carpeta sigue ahí."""
        with self._lock:
            return [{**item, "missing": not os.path.isdir(item["path"])} for item in self._items]

    def add(self, path: object, name: object = None, note: object = None, access: object = None) -> str | None:
        """Añade una carpeta. Devuelve el motivo si no se pudo, en claro para el dueño."""
        if not isinstance(path, str) or not os.path.isabs(path) or "\x00" in path:
            return "not_a_folder"
        folder = os.path.normpath(path)
        if not os.path.isdir(folder):
            return "not_a_folder"
        level = access if isinstance(access, str) and access in project_access.LEVELS else project_access.GENERAL
        problem = None
        if level in project_access.OPENING and project_access.too_wide(folder):
            level, problem = project_access.GENERAL, "too_wide"     # se apunta igual, con los permisos de siempre
        with self._lock:
            if any(os.path.normcase(item["path"]) == os.path.normcase(folder) for item in self._items):
                return "already_listed"
            if len(self._items) >= MAX_PROJECTS:
                return "too_many"
            self._items.append({
                "id": os.urandom(4).hex(), "path": folder,
                "name": _clean(name, MAX_NAME_CHARS) or os.path.basename(folder) or folder,
                "note": _note(note),
                "access": level,
            })
            if not self._save() and level in project_access.OPENING:    # nada se abre sin quedar guardado
                self._items[-1]["access"] = project_access.GENERAL
                problem = "not_saved"
        return problem

    def update(self, project_id: object, name: object, note: object, access: object = None) -> str | None:
        """Cambia un proyecto. Sin ``access``, su permiso se queda como estaba. Devuelve el motivo si algo no se pudo."""
        with self._lock:
            item = next((item for item in self._items if item["id"] == project_id), None)
            if item is None:
                return "unknown"
            item["name"] = _clean(name, MAX_NAME_CHARS) or item["name"]
            item["note"] = _note(note)
            problem, before = None, item["access"]
            if isinstance(access, str) and access in project_access.LEVELS and access != before:
                if access in project_access.OPENING and project_access.too_wide(item["path"]):
                    problem = "too_wide"
                else:
                    item["access"] = access
            if not self._save():
                problem = "not_saved"
                if item["access"] in project_access.OPENING:    # nada se abre sin quedar guardado
                    item["access"] = before if before not in project_access.OPENING else project_access.GENERAL
            return problem

    def remove(self, project_id: object) -> bool:
        """Quita el proyecto de la lista. La carpeta no se toca."""
        with self._lock:
            kept = [item for item in self._items if item["id"] != project_id]
            if len(kept) == len(self._items):
                return False
            self._items = kept
            self._save()
        return True

    # --- lo que ve Muse ---

    def overview(self) -> str:
        """Una línea por proyecto para el resumen de ``device.help``. Vacío si no hay ninguno."""
        with self._lock:
            items = [dict(item) for item in self._items]
        if not items:
            return ""
        lines = ["The owner's projects on this PC (topic `projects` has their notes and git state):"]
        lines += [f"- {item['name']}: {item['path']}"
                  + (f" ({project_access.TOLD[item['access']]})" if item["access"] in project_access.TOLD else "")
                  for item in items]
        return "\n".join(lines)

    def topic(self) -> str:
        """El tema ``projects``: cómo usar la lista, y cada proyecto con su nota y su estado."""
        with self._lock:
            items = [dict(item) for item in self._items]
        if not items:
            return TOPIC + ("\nThe owner has not listed any project yet. Ask them where the work is, and "
                            "suggest adding it in the app (Projects page) so you need not ask again.")
        lines = [TOPIC, "The projects:"]
        for item in items:
            lines.append("")
            lines.append(f"## {item['name']}")
            lines.append(f"- Folder: {item['path']}")
            if item["access"] in project_access.TOLD:
                lines.append("- Allowed here: " + project_access.TOLD[item["access"]])
            if item["access"] == "closed":
                continue        # ni su archivo de notas ni su git
            if not os.path.isdir(item["path"]):
                lines.append("- The folder is not there right now (moved, renamed, or on a drive that is not connected).")
                continue
            if item["note"]:
                lines.append("- The owner's note: " + item["note"].replace("\n", " / "))
            notes = next((name for name in NOTES_FILES if os.path.isfile(os.path.join(item["path"], name))), None)
            lines.append(f"- Notes file: {os.path.join(item['path'], notes)} (read it before you start)" if notes else
                         "- Notes file: none yet (create AGENTS.md here when you learn something worth keeping)")
            lines.append("- Git: " + git_state(item["path"]))
        return "\n".join(lines)


def _git_dir(folder: str) -> str | None:
    """La carpeta ``.git`` del proyecto (o la de su worktree, si ``.git`` es un archivo ``gitdir:``)."""
    dot = os.path.join(folder, ".git")
    if not _stays_local(dot):
        return None             # .git es un enlace o junction que lleva a otro equipo: ni se mira
    if os.path.isdir(dot):
        return dot
    try:
        with open(dot, encoding="utf-8", errors="replace") as file:
            line = file.read(4096).strip()
    except OSError:
        return None
    if not line.startswith("gitdir:"):
        return None
    target = line[len("gitdir:"):].strip()
    target = target if os.path.isabs(target) else os.path.join(folder, target)
    # Solo en un disco de este PC: abrir \\equipo\carpeta haría que Windows mande tu usuario (y la huella de
    # tu contraseña, NTLM) a ese equipo, y el archivo .git lo puede escribir cualquiera que escriba en el proyecto.
    if not _on_this_pc(target) or not _stays_local(target):
        return None
    return target if os.path.isdir(target) else None


def _stays_local(path: str, depth: int = 0) -> bool:
    """Si ``path`` no pasa por un enlace o junction que lleve a otro equipo. Mira cada trozo sin seguirlo
    (``lstat``, ``readlink``): seguirlo ya mandaría tu usuario al otro equipo."""
    if depth > 8:
        return False
    current = os.path.abspath(path)
    parts = []
    while True:
        head, tail = os.path.split(current)
        if not tail:
            parts.append(head)
            break
        parts.append(tail)
        current = head
    walked = ""
    for part in reversed(parts):
        walked = os.path.join(walked, part) if walked else part
        try:
            info = os.lstat(walked)
        except OSError:
            return True         # no existe: nada que seguir (y quien lo use después no encontrará nada)
        if getattr(info, "st_file_attributes", 0) & 0x400:          # FILE_ATTRIBUTE_REPARSE_POINT
            try:
                target = os.readlink(walked)
            except OSError:
                return False    # un enlace que no se sabe adónde va
            if target.startswith("\\\\?\\") and not target.startswith("\\\\?\\UNC"):
                target = target[4:]
            if not _on_this_pc(target) or not _stays_local(target, depth + 1):
                return False
    return True


def _on_this_pc(path: str) -> bool:
    if not re.match(r"^[A-Za-z]:[\\/]", path) or path[2:].startswith(("\\\\", "//")):
        return False
    try:
        kind = ctypes.windll.kernel32.GetDriveTypeW(path[:3])
    except (AttributeError, OSError):
        return True
    return kind not in (4, 1)       # DRIVE_REMOTE, DRIVE_NO_ROOT_DIR


def git_state(folder: str) -> str:
    """La rama, leída del archivo ``HEAD``. Nunca lanza.

    No ejecuta git: ``git status`` en una carpeta donde Muse puede escribir ejecutaría lo que ponga en
    ``.git/config`` (``core.fsmonitor``, filtros), sin preguntar, aunque los comandos estén en Preguntar.
    Para ver los cambios, Muse ejecuta ``git status`` él mismo, con su permiso de comandos."""
    where = _git_dir(folder)
    if where is None:
        return "not a git repository"
    try:
        with open(os.path.join(where, "HEAD"), encoding="utf-8", errors="replace") as file:
            head = file.read(4096).strip()
    except OSError:
        return "could not be checked"
    if head.startswith("ref: refs/heads/"):
        branch = head[len("ref: refs/heads/"):]
    elif head.startswith("ref: "):
        branch = head[len("ref: "):]
    else:
        branch = "no branch (detached)"
    return f"branch {branch}; for uncommitted changes run `git status` yourself"
