"""Aprobación del dueño antes de cada comando de Muse.

``Approver.check`` decide si un comando se ejecuta. Primero mira lo que el
dueño eligió para ese tipo de comando (``permissions``): desactivado, sin
preguntar o, lo normal, preguntar en pantalla con el comando o la ruta exactos.
Sin respuesta, no se ejecuta.

Un archivo grande llega en varios trozos: aprobar el primero cubre los
siguientes del mismo archivo durante unos minutos.

"Permitir siempre" guarda una regla (``Rules``) para ese comando exacto en esa
carpeta, o para leer ese archivo. Escribir archivos se pregunta siempre.

Quién pregunta lo decide ``ask``: la app (``app_link.AppLink.ask``) o, sin
app, un cuadro de diálogo de Windows (``ask_with_dialog``).
"""

from __future__ import annotations

import ctypes
import enum
import hashlib
import json
import logging
import os
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from musewin import long_commands, other_ai, same_screen, screen_actions, step_routines
from musewin import brake, clipboard, desktop_input, own_files, permissions as modes, press_brake, project_access, redact, secret_env, text_files, write_view
from musewin.permissions import Permissions

log = logging.getLogger(__name__)

ASK_TIMEOUT_S = 120
CONTINUATION_S = 600
# Lo que cabe en un cuadro de diálogo sin salirse de la pantalla.
MAX_SHOWN_CHARS = 1500
MAX_SHOWN_LINES = 24


class Decision(enum.Enum):
    ALLOW = "allow"
    TASK = "task"             # solo desde el diálogo del PC, se valida antes de permitir
    ALLOW_ALWAYS = "always"     # permitido, y a partir de ahora sin preguntar
    RULE = "rule"               # permitido por una regla guardada antes
    AUTO = "auto"               # permitido sin preguntar, por la configuración
    DENY = "deny"
    TIMEOUT = "timeout"
    OFF = "off"                 # ese tipo de comando está desactivado en la configuración
    PROJECT_OFF = "project_off" # el dueño no lo deja en ese proyecto (``project_access``)
    ALLOW_CHAT = "allow_chat"   # el dueño respondió «sí» desde el chat (``chat_approval``)
    DENY_CHAT = "deny_chat"     # ... o «no»
    ASKED_CHAT = "asked_chat"   # no se ejecuta aún: la pregunta está en el chat, esperando al dueño
    BUSY_CHAT = "busy_chat"     # ni se ejecuta ni se pregunta: otra petición espera ya la respuesta del dueño
    PAUSED = "paused"           # el dueño tiene la app en pausa (``pause``): no se ejecuta nada
    OWNER = "owner"             # lo hizo el propio dueño desde la app (deshacer un cambio)
    PROTECTED = "protected"     # toca lo que es de la propia app (``own_files``): no se ejecuta ni se pregunta

    @property
    def allowed(self) -> bool:
        return self in (Decision.ALLOW, Decision.ALLOW_ALWAYS, Decision.RULE, Decision.AUTO, Decision.ALLOW_CHAT,
                        Decision.OWNER)


@dataclass(frozen=True)
class Request:
    command: str
    title: str
    detail: str
    # Lo que se guardaría con "permitir siempre"; None si este comando se pregunta siempre.
    rule: dict | None = None
    # Para la ventana de la app, que lo cuenta sin tecnicismos (ver ``presentation``).
    text: str = ""                  # el comando o la ruta, exactos
    reason: str = ""                # para qué lo quiere, según Muse: es su palabra, no una garantía
    where: str = ""                 # la carpeta en la que se ejecuta
    hints: tuple[str, ...] = ()     # qué puede hacer el comando, deducido aquí al leerlo
    action: str = ""                # al guardar un archivo: "create" u "overwrite"
    steps: tuple[dict, ...] = ()    # con el ratón y el teclado: cada paso, para contárselo al dueño
    local: bool = False             # se responde en la ventana del PC, nunca desde el chat
    # Al escribir un archivo (``write_view``): entero y lo que cambia para el visor del PC; y si el chat
    # no lo enseña entero, el «sí» de allí tiene que ser «sí, sin verlo entero».
    full: str = ""
    changes: str = ""
    unseen: bool = False
    exact: str = ""                 # huella de lo que se ejecutaría, entero (``exact_of``)


Ask = Callable[[Request], Decision]
NETWORK = "pc.network"      # así se llama, en la ventana de permiso, conectar con otro equipo


def exact_of(name: str, params: dict) -> str:
    """La huella del comando y de todos sus parámetros, enteros: lo que se ve en un permiso puede ir
    recortado (un archivo largo, un comando largo), y un «sí» del chat vale solo para lo que se pidió, igual
    hasta el último carácter. ``reason`` queda fuera: es lo que Muse cuenta, no se ejecuta."""
    kept = {key: value for key, value in params.items() if key != "reason"} if isinstance(params, dict) else {}
    body = json.dumps([name, kept], sort_keys=True, ensure_ascii=False, default=repr)
    return hashlib.sha256(body.encode("utf-8", "replace")).hexdigest()

MAX_REASON_CHARS = 300

# Lo que se reconoce en un comando, dicho para alguien que no lo sabe leer. Son
# avisos: que no salga ninguno no quiere decir que el comando sea inofensivo.
_HINTS = [
    (r"(?<![\w-])[-\u2013\u2014/]e(c|n(c(o(d(e(d(c(o(m(m(a(n(d)?)?)?)?)?)?)?)?)?)?)?)?)?\b|frombase64string"
     r"|\binvoke-expression\b|\biex\b",
     "Parte del comando está cifrada o se arma sobre la marcha: no se puede saber bien qué hace"),
    (r"\b(remove-item|rm|ri|del|erase|rd|rmdir|clear-content|clear-recyclebin|format-volume)\b",
     "Borra archivos o carpetas"),
    (r"\b(winget|choco|scoop|msiexec|install-module|install-package|add-appxpackage|"
     r"remove-appxpackage|uninstall-package)\b|\b(pip|pip3|npm|pnpm|yarn)\s+(install|i|add|uninstall)\b"
     r"|\.msi\b",
     "Instala o quita programas"),
    (r"\b(invoke-webrequest|invoke-restmethod|iwr|irm|curl|wget|start-bitstransfer|git\s+(clone|pull|push))\b"
     r"|downloadfile|downloadstring",
     "Se conecta a internet o descarga algo"),
    (r"\b(set-itemproperty|new-itemproperty|remove-itemproperty|set-executionpolicy|set-service|"
     r"new-service|schtasks|register-scheduledtask|netsh|bcdedit|setx)\b|\bhk(lm|cu):|\breg(\.exe)?\s+(add|delete)\b"
     r"|\bsc(\.exe)?\s+(config|create|delete|stop)\b",
     "Cambia la configuración de Windows"),
    (r"\b(stop-process|taskkill|kill|stop-computer|restart-computer|shutdown|logoff|stop-service)\b",
     "Cierra programas o apaga el equipo"),
    (r"\b(move-item|mv|move|rename-item|ren|copy-item|cp|copy|set-content|add-content|out-file|"
     r"new-item|ni|mkdir|md|expand-archive|compress-archive)\b",
     "Crea, mueve o cambia archivos"),
    (r"\b(start-process|saps|invoke-item|ii|explorer)\b|\bstart\s",
     "Abre un programa o una ventana"),
    (r"\bmuse-session\s+(start|send|run)\b",
     "Usa una terminal que sigue abierta en segundo plano"),
    (r"\bmuse-watch\s+(in|at|session|process|window|file|battery|disk|back|away)\b",
     "Deja al PC pendiente de algo, para que avise a Muse cuando ocurra"),
]

_SCREEN_HINT = ("Verá todo lo que haya a la vista en ese momento, también lo privado: "
                "mensajes, correos o contraseñas que estén en pantalla")


# Un comando que nombra la carpeta de la app (``own_files.names``).
_OWN_HINT = "Nombra la carpeta de la propia app, donde están tus permisos y claves: por eso se pregunta siempre aquí"
# Lo que usa otra IA (``other_ai``).
_AI_HINT = ("Usa otra IA. Lo que haga después lo deciden los permisos de esa IA, no los de esta app: lee bien qué se le "
            "encarga")
_AI_WINDOW_HINT = "Es la ventana de otra IA. Lo que haga con lo que se le escriba lo deciden sus permisos, no los de esta app"
_AI_APP_HINT = ("El encargo nombra Zendrhax Link: comprueba que no le pide cambiar esta app ni sus permisos. Por eso se "
                "pregunta siempre")
_ASK_HERE_HINT = "Es en un proyecto tuyo en el que pediste que esto se pregunte"
_OUTSIDE_HINT = "Es en un proyecto que trabaja sin preguntar, pero este comando puede tocar cosas de fuera: por eso se pregunta"
_ISOLATED_HINT = "El modo aislado está encendido y esto escribe fuera de tus proyectos: por eso se pregunta siempre"
_GLOB_HINT = "Verá los nombres de los archivos de esa carpeta y de las que tiene dentro, no su contenido"
_GREP_HINT = "Verá las líneas donde aparezca ese texto, en cualquier archivo de esa carpeta"
_READ_HINT = "Verá los textos que haya en esa ventana, también los privados. Las contraseñas no se leen"
_READ_ALL_HINT = "Leerá el texto entero, también lo que hay que bajar para ver"
_INPUT_READ_HINT = "Después leerá lo que quede en esa ventana, para comprobar el resultado"
_UNSEEN_HINT = "Es más largo de lo que se ve aquí. Pulsa «Ver el archivo entero» antes de decidir"
_BINARY_HINT = "No es texto: aquí solo se ve su tamaño y cómo empieza, no lo que hace. Permítelo solo si sabes qué es"
_REPLACES_HINT = "Ya hay un archivo ahí y se sustituye entero. Lo que tiene ahora no se enseña aquí"
_FIRST_USE_HINT = ("Es la primera vez que Muse usa esta herramienta, o ha cambiado desde que la aceptaste. Si la permites, "
                   "no se vuelve a preguntar por ella mientras no cambie")
_CHANGED_HINT = "Ya le dejaste leer este archivo, pero ha cambiado desde entonces: por eso se vuelve a preguntar"
_NETWORK_HINT = ("Al conectar, Windows entra con tu usuario y le manda a ese equipo una huella de tu contraseña. "
                 "Permítelo solo si es un equipo tuyo o de confianza")
# El freno (``brake``): por qué este comando se pregunta aunque los comandos estén en «sin preguntar».
_CLIP_READ_HINT = "Verá lo que tengas copiado en este momento, sea lo que sea. Lo que copia un gestor de contraseñas no se lee"
_CLIP_WRITE_HINT = "Sustituye lo que tengas copiado ahora"
_LOCK_HINT = "No se cierra nada. Para volver hace falta tu contraseña o tu PIN"
_POWER_HINT = "Se cerrará lo que tengas abierto. Lo que no esté guardado se puede perder"
_SLEEP_HINT = "Muse se desconecta hasta que el PC vuelva a encenderse"
_CLOSE_HINT = "Si esa ventana tiene algo sin guardar, el programa te preguntará antes de cerrarse"
_WINDOWS_HINT = "Verá el título y el programa de cada ventana abierta, no lo que hay dentro"
_VIEW_HINT = "La imagen sale de tu PC hacia Muse, como una captura, y aparecerá en tu chat. De un PDF verá la página que pida"
MAX_CLIP_SHOWN = 4000

# Lo que piden las herramientas del PC (portapapeles, mandos, ventanas): la app lo cuenta con sus palabras.
PC_TOOLS = frozenset({"clipboard.read", "clipboard.write", "pc.volume", "pc.brightness", "pc.lock", "pc.power",
                      "screen.windows", "screen.arrange"})


def _number(value: object) -> str:
    return str(value) if isinstance(value, int) and not isinstance(value, bool) else ""


def _pc_tool(name: str, params: dict) -> dict:
    """``text``, ``action``, ``where`` y avisos de una herramienta del PC. La app pone las frases."""
    reason = params.get("reason")
    shown: dict = {"text": "", "reason": " ".join(reason.split())[:MAX_REASON_CHARS] if isinstance(reason, str) else ""}
    if name == "clipboard.read":
        shown["hints"] = (_CLIP_READ_HINT,)
    elif name == "clipboard.write":
        text = params.get("text") if isinstance(params.get("text"), str) else ""
        shown.update(text=text[:MAX_CLIP_SHOWN], where=str(len(text)), hints=(_CLIP_WRITE_HINT,))
    elif name == "pc.volume":
        mute = params.get("mute")
        shown.update(text=_number(params.get("level")), action="mute" if mute is True else "unmute" if mute is False else "")
    elif name == "pc.brightness":
        level = _number(params.get("level"))
        shown.update(text=level, where=_number(params.get("screen")) if level else "")
    elif name == "pc.lock":
        shown["hints"] = (_LOCK_HINT,)
    elif name == "pc.power":
        action = params.get("action") if params.get("action") in ("sleep", "shutdown", "restart", "cancel") else ""
        minutes = _number(params.get("minutes")) or "1"
        shown.update(action=action, text=minutes if action in ("shutdown", "restart") else "",
                     hints=(_POWER_HINT, _SLEEP_HINT) if action in ("shutdown", "restart") else
                     (_SLEEP_HINT,) if action == "sleep" else ())
    elif name == "screen.windows":
        shown["hints"] = (_WINDOWS_HINT,)
    elif name == "screen.arrange":
        do = params.get("do") if isinstance(params.get("do"), str) else ""
        window = params.get("window") if isinstance(params.get("window"), str) else ""
        shown.update(text=" ".join(window.split())[:200], action=do[:20], where=_number(params.get("screen")),
                     hints=(_CLOSE_HINT,) if do == "close" else ())
    return shown


def _pc_tool_told(name: str, params: dict) -> tuple[str, str]:
    """Título y detalle de una herramienta del PC, para el chat y para quien no tenga la ventana de la app."""
    shown = _pc_tool(name, params)
    text, action, where = shown["text"], shown.get("action", ""), shown.get("where", "")
    if name == "clipboard.read":
        return "Muse quiere leer lo que tienes copiado:", "Recibirá el texto del portapapeles, o los nombres de los archivos copiados."
    if name == "clipboard.write":
        return "Muse quiere dejar este texto en tu portapapeles:", trimmed(str(params.get("text", "")))
    if name == "pc.volume":
        parts = ([f"Volumen al {text} %"] if text else []) + (
            ["Silenciar el sonido"] if action == "mute" else ["Volver a activar el sonido"] if action == "unmute" else [])
        return "Muse quiere usar el volumen de tu PC:", ". ".join(parts) or "Solo ver cómo está."
    if name == "pc.brightness":
        what = (f"Brillo al {text} %" + (f" en la pantalla {where}" if where else "")) if text else "Solo ver cómo está."
        return "Muse quiere usar el brillo de la pantalla:", what
    if name == "pc.lock":
        return "Muse quiere bloquear la sesión de Windows:", "Como hace Win+L. No se cierra nada."
    if name == "pc.power":
        what = {"sleep": "Suspender el PC ahora.", "cancel": "Anular el apagado que está en marcha.",
                "shutdown": f"Apagar el PC dentro de {text} min.", "restart": f"Reiniciar el PC dentro de {text} min."}
        return "Muse quiere apagar, reiniciar o suspender tu PC:", what.get(action, "")
    if name == "screen.windows":
        return "Muse quiere ver qué ventanas tienes abiertas:", "Recibirá el título y el programa de cada una."
    acts = {"front": "Traer al frente", "minimize": "Minimizar", "maximize": "Maximizar", "restore": "Restaurar",
            "close": "Cerrar", "left": "Poner a la izquierda", "right": "Poner a la derecha", "top": "Poner arriba",
            "bottom": "Poner abajo", "screen": f"Llevar a la pantalla {where}"}
    return "Muse quiere colocar una ventana:", f"{acts.get(action, action)}: la ventana «{text}»."


_GRAVE_HINTS = {
    brake.DELETE: "Borra carpetas enteras o muchos archivos a la vez, fuera de tus proyectos: no tiene vuelta atrás, por eso se pregunta siempre",
    brake.DISK: "Formatea o borra un disco, o cambia el arranque de Windows: no tiene vuelta atrás, por eso se pregunta siempre",
    brake.REGISTRY: "Borra claves enteras del registro de Windows: no tiene vuelta atrás, por eso se pregunta siempre",
    brake.UNINSTALL: "Desinstala programas o componentes de Windows: por eso se pregunta siempre",
    brake.ACCOUNT: "Borra una cuenta de usuario de Windows: no tiene vuelta atrás, por eso se pregunta siempre",
    brake.BIN: "Vacía la Papelera de reciclaje, que es la vuelta atrás de lo borrado: por eso se pregunta siempre",
    brake.GIT: "Descarta trabajo sin guardar o reescribe el historial en git: no tiene vuelta atrás, por eso se pregunta siempre",
    brake.AUTOSTART: "Escribe en la carpeta Inicio de Windows o en un perfil de PowerShell: lo que quede ahí se ejecutará solo, al entrar en Windows o al abrir PowerShell. Por eso se pregunta siempre",
    press_brake.ERASE: "Va a pulsar algo que borra o empieza de cero: puede no tener vuelta atrás, por eso se pregunta siempre",
    press_brake.SEND: "Va a pulsar algo que envía o publica en tu nombre: por eso se pregunta siempre",
    press_brake.BUY: "Va a pulsar algo que compra, paga o da dinero: por eso se pregunta siempre",
    "mcp_code": "Ejecuta dentro de ese programa código que escribe Muse: puede hacer cualquier cosa, por eso se pregunta siempre",
    secret_env.REASON: "Lee las variables de entorno guardadas en Windows, donde están las claves que pediste ocultar: por eso se pregunta siempre",
}
_INPUT_HINTS = (
    "Mientras lo hace, no toques el ratón ni el teclado. Para pararlo, mueve el ratón o mantén pulsada Esc",
    "Si la pantalla ha cambiado desde la última foto, puede pulsar en otro sitio",
)


# Caracteres que no se ven o que dan la vuelta al texto: lo que se lee en el permiso no sería lo que se ejecuta.
_HIDDEN = re.compile("[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180e\u200b-\u200f\u202a-\u202e"
                     "\u2060-\u206f\u3164\ufe00-\ufe0f\ufeff\uffa0\ufff9-\ufffb]|[\U000e0000-\U000e0fff]")
_HIDDEN_HINT = "Tiene caracteres invisibles o que cambian el orden del texto, marcados como ⟦U+…⟧: lo que se ve podría no ser lo que se hace"


def visible(text: str) -> str:
    """El texto con cada carácter invisible a la vista, como ⟦U+200B⟧."""
    return _HIDDEN.sub(lambda m: f"⟦U+{ord(m.group()):04X}⟧", text) if isinstance(text, str) else text


def _show_hidden(value):
    if isinstance(value, str):
        return visible(value)
    if isinstance(value, dict):
        return {key: _show_hidden(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(_show_hidden(item) for item in value)
    return value


def hints(command: str) -> tuple[str, ...]:
    """Qué puede hacer un comando de PowerShell, en frases para el dueño."""
    return tuple(text for pattern, text in _HINTS if re.search(pattern, command, re.IGNORECASE))


def presentation(name: str, params: dict) -> dict:
    """Los datos con los que la app explica la petición a alguien que no es técnico."""
    if name in ("system.run", "system.admin"):
        command = str(params.get("command", ""))
        reason = params.get("reason")
        reason = " ".join(reason.split())[:MAX_REASON_CHARS] if isinstance(reason, str) else ""
        return {"text": command, "reason": reason, "where": str(params.get("cwd") or ""),
                "hints": hints(command)}
    if name == "file.view":
        return {"text": str(params.get("path", "")), "action": "", "hints": (_VIEW_HINT,)}
    if name in ("file.read", "file.write", "file.text", "file.doc"):
        path = str(params.get("path", ""))
        action = ("overwrite" if os.path.exists(path) else "create") if name == "file.write" else ""
        return {"text": path, "action": action}
    if name == "file.edit":
        reason = params.get("reason")
        reason = " ".join(reason.split())[:MAX_REASON_CHARS] if isinstance(reason, str) else ""
        return {"text": str(params.get("path", "")), "reason": reason, "action": "edit"}
    if name == "file.create":
        reason = params.get("reason")
        reason = " ".join(reason.split())[:MAX_REASON_CHARS] if isinstance(reason, str) else ""
        path = str(params.get("path", ""))
        return {"text": path, "reason": reason, "action": "overwrite" if os.path.exists(path) else "create"}
    if name == "file.restore":      # el servicio añade el archivo y el momento de la copia
        reason = params.get("reason")
        reason = " ".join(reason.split())[:MAX_REASON_CHARS] if isinstance(reason, str) else ""
        return {"text": str(params.get("path", "")), "reason": reason,
                "action": "remove" if params.get("new") else "restore", "where": str(params.get("saved", ""))}
    if name in ("file.glob", "file.grep"):
        reason = params.get("reason")
        reason = " ".join(reason.split())[:MAX_REASON_CHARS] if isinstance(reason, str) else ""
        folder = text_files.where(name, params)
        one_file = name == "file.grep" and os.path.isfile(folder)
        return {"text": str(params.get("pattern", ""))[:300], "reason": reason, "where": folder,
                "action": "file" if one_file else "folder",
                "hints": () if one_file else (_GLOB_HINT if name == "file.glob" else _GREP_HINT,)}
    if name == "screen.capture":
        reason = params.get("reason") or params.get("note")
        reason = " ".join(reason.split())[:MAX_REASON_CHARS] if isinstance(reason, str) else ""
        return {"text": _capture_target(params), "reason": reason, "action": _capture_kind(params),
                "hints": (_SCREEN_HINT,)}
    if name == "screen.read":
        reason = params.get("reason")
        reason = " ".join(reason.split())[:MAX_REASON_CHARS] if isinstance(reason, str) else ""
        return {"text": _read_target(params), "reason": reason, "action": "ocr" if params.get("ocr") else "read",
                "hints": (_SCREEN_HINT,) if params.get("ocr") else (
                    (_READ_HINT, _READ_ALL_HINT) if params.get("full_text") is True else (_READ_HINT,))}
    if name == "screen.input":
        reason = params.get("reason")
        reason = " ".join(reason.split())[:MAX_REASON_CHARS] if isinstance(reason, str) else ""
        steps = tuple(desktop_input.plan(params))
        direct = any(step["do"] in desktop_input.DIRECT for step in steps)
        drops = "".join(f"\nSuelta lo arrastrado en: {step['text']}" for step in steps if step["do"] == "drag")
        return {"text": json.dumps(params.get("steps"), ensure_ascii=False, indent=1) + drops, "reason": reason,
                "steps": steps, "hints": () if direct else _INPUT_HINTS}
    if name in PC_TOOLS:
        return _pc_tool(name, params)
    if name.startswith("mcp."):         # where: el servidor; action: la herramienta, con su nombre de verdad
        server, tool = _mcp(name)
        reason = params.get("reason")
        reason = " ".join(reason.split())[:MAX_REASON_CHARS] if isinstance(reason, str) else ""
        shown = {k: v for k, v in params.items() if k != "reason"}
        return {"text": json.dumps(shown, ensure_ascii=False, indent=1), "reason": reason, "where": server,
                "action": tool}
    return {"text": json.dumps(params, ensure_ascii=False, indent=1)}


def _read_target(params: dict) -> str:
    """La ventana que se va a leer, o "" si es la que el dueño tiene delante."""
    window = params.get("window")
    return window.strip() if isinstance(window, str) else ""


def _capture_kind(params: dict) -> str:
    """Qué se fotografía: "window", "all" (todas las pantallas) o "screen"."""
    if isinstance(params.get("window"), str) and params["window"].strip():
        return "window"
    return "all" if params.get("monitor") == 0 else "screen"


def _capture_target(params: dict) -> str:
    kind = _capture_kind(params)
    if kind == "window":
        return str(params["window"]).strip()
    monitor = params.get("monitor")
    return str(monitor) if kind == "screen" and isinstance(monitor, int) and monitor > 1 else ""


def describe(name: str, params: dict) -> tuple[str, str]:
    """Título y detalle, completos, que ve el usuario para decidir."""
    if name in ("system.run", "system.admin"):
        detail = str(params.get("command", ""))
        if params.get("cwd"):
            detail += f"\n\nCarpeta: {params['cwd']}"
        how = " como administrador" if name == "system.admin" else ""
        return f"Muse quiere ejecutar este comando{how} en tu PC:", detail
    if name == "screen.capture":
        kind, target = _capture_kind(params), _capture_target(params)
        what = (f"la ventana cuyo título contiene «{target}»" if kind == "window"
                else "todas tus pantallas" if kind == "all"
                else f"tu pantalla {target}" if target else "tu pantalla")
        return "Muse quiere hacer una foto de lo que hay en pantalla:", f"Verá {what}."
    if name == "screen.read":
        target = _read_target(params)
        what = f"la ventana cuyo título contiene «{target}»" if target else "la ventana que tengas delante"
        return "Muse quiere leer lo que hay en una ventana:", f"Leerá el texto de {what}."
    if name == "screen.input":
        return ("Muse quiere usar el ratón y el teclado en tu PC:",
                json.dumps({key: params[key] for key in ("window", "steps", "stop_if", "task") if key in params},
                           ensure_ascii=False, indent=1))
    if name in ("file.read", "file.text", "file.doc"):
        return "Muse quiere leer este archivo de tu PC:", str(params.get("path", ""))
    if name == "file.view":
        return "Muse quiere ver esta imagen o este documento de tu PC:", str(params.get("path", ""))
    if name == "file.edit":
        return "Muse quiere cambiar este archivo de tu PC:", text_files.changes_shown(params)
    if name == "file.create":
        action = "sobrescribir" if os.path.exists(str(params.get("path", ""))) else "crear"
        return (f"Muse quiere {action} este archivo en tu PC:",
                f"{params.get('path', '')}\n\n{text_files.text_shown(params)}".rstrip())
    if name == "file.restore":
        if params.get("new"):
            return ("Muse quiere deshacer un cambio quitando este archivo, que antes no existía:",
                    str(params.get("path", "")))
        return ("Muse quiere devolver este archivo a como estaba antes de un cambio:",
                f"{params.get('path', '')}\nCopia guardada: {params.get('saved', '')}")
    if name == "file.glob":
        return ("Muse quiere ver qué archivos tienes:",
                f"Archivos «{params.get('pattern', '')}» en {text_files.where(name, params)}")
    if name == "file.grep":
        return ("Muse quiere buscar un texto en tus archivos:",
                f"«{params.get('pattern', '')}» en {text_files.where(name, params)}")
    if name == "file.write":
        action = "sobrescribir" if os.path.exists(str(params.get("path", ""))) else "crear"
        return (f"Muse quiere {action} este archivo en tu PC:",
                f"{params.get('path', '')}\n\n{text_files.bytes_shown(params)}".rstrip())
    if name in PC_TOOLS:
        return _pc_tool_told(name, params)
    if name.startswith("mcp."):
        server, tool = _mcp(name)
        shown = {k: v for k, v in params.items() if k != "reason"}
        return ("Muse quiere usar una herramienta de un servidor MCP:",
                f"Servidor: {server}\nHerramienta: {tool}\n\n{json.dumps(shown, ensure_ascii=False, indent=1)}")
    return (f"Muse quiere usar el comando «{name}» en tu PC:",
            json.dumps(params, ensure_ascii=False, indent=1))


def rule_for(name: str, params: dict) -> dict | None:
    """La regla que cubre exactamente esta petición, si se puede recordar."""
    if name == "system.run" and isinstance(params.get("command"), str):
        return {"command": name, "text": params["command"], "cwd": str(params.get("cwd") or "")}
    if name in ("file.read", "file.text", "file.view", "file.doc") and isinstance(params.get("path"), str):
        # Aceptar un archivo para siempre vale para leerlo de cualquier forma, también para mirarlo.
        return {"command": "file.read", "text": os.path.normcase(os.path.normpath(params["path"])), "cwd": ""}
    if _MCP_COMMAND.fullmatch(name):
        # «No volver a preguntar» vale para esa herramienta, con cualquier dato, mientras sea la misma: un servidor
        # puede cambiar lo que hace sin cambiarle el nombre, y entonces se pregunta otra vez.
        mark = mcp_mark(name) if mcp_mark is not None else ""
        return {"command": name, "text": f"{name} #{mark}" if mark else name, "cwd": ""}
    if name in ("file.glob", "file.grep"):
        # "Esto mismo" es buscar en esa carpeta (o en ese archivo), sea cual sea el texto buscado.
        folder = text_files.where(name, params)
        return {"command": "file.search", "text": os.path.normcase(folder), "cwd": ""} if folder else None
    return None


def summary(name: str, params: dict) -> str:
    """Una línea para el registro de actividad, sin contenido de archivos."""
    if name in ("system.run", "system.admin"):
        return str(params.get("command", ""))[:500]
    if name in ("file.read", "file.write", "file.text"):
        try:
            offset = int(params.get("offset") or 0)
        except (TypeError, ValueError):
            offset = 0
        return f"{params.get('path', '')} @{offset}"
    if name == "file.view":
        page = params.get("page")
        return f"{params.get('path', '')} @{page if isinstance(page, int) and not isinstance(page, bool) else 1}"
    if name == "file.doc":
        part = params.get("part")
        return f"{params.get('path', '')} @{part if isinstance(part, int) and not isinstance(part, bool) else 1}"
    if name in ("file.glob", "file.grep"):
        return f"{str(params.get('pattern', ''))[:200]} · {text_files.where(name, params)}"
    if name in ("file.edit", "file.restore", "file.create"):
        return str(params.get("path", ""))
    if name == long_commands.COMMAND:
        return f"{str(params.get('id') or '')[:20]}{' (stop)' if params.get('stop') is True else ''}"
    if name == "file.backups":
        return str(params.get("path") or "")
    if name in ("pc.notice", own_files.TAMPER):
        return str(params.get("what", ""))[:300]
    if name == "screen.capture":
        kind, target = _capture_kind(params), _capture_target(params)
        return {"window": f"window: {target}", "all": "all screens"}.get(kind, f"screen {target or 1}")
    if name == "screen.read":
        target = _read_target(params)
        whole = " (OCR)" if params.get("ocr") else " (whole text)" if params.get("full_text") is True else ""
        return (f"read window: {target[:200]}" if target else "read front window") + whole
    if name == "screen.point":
        text = params.get("text")
        return " ".join(text.split())[:200] if isinstance(text, str) else ""
    if name == "clipboard.write":       # cuánto, nunca qué
        text = params.get("text")
        return f"{len(text)} characters" if isinstance(text, str) else ""
    if name in step_routines.COMMANDS:     # el nombre y cuántos pasos, nunca lo que escriben
        return step_routines.summary(name, params)
    if name in PC_TOOLS:
        shown = _pc_tool(name, params)
        return " · ".join(part for part in (shown.get("action", ""), shown["text"], shown.get("where", "")) if part)[:300]
    if name.startswith("mcp."):
        shown = {k: v for k, v in params.items() if k != "reason"}
        return json.dumps(shown, ensure_ascii=False, separators=(",", ":"))[:300]
    if name == "screen.input":
        steps, window = params.get("steps"), params.get("window")
        count = len(steps) if isinstance(steps, list) else 0
        if count == 1 and isinstance(steps[0], dict) and steps[0].get("do") in desktop_input.DIRECT:
            return f"UIA {steps[0]['do']}"
        return f"{count} steps" + (f"; window: {window.strip()[:200]}" if isinstance(window, str) and window.strip() else "")
    return ""


def trimmed(text: str) -> str:
    """El texto recortado a lo que cabe en un cuadro de diálogo, avisando si se recorta."""
    lines = text.splitlines() or [""]
    shown = "\n".join(lines[:MAX_SHOWN_LINES])[:MAX_SHOWN_CHARS]
    if shown != text:
        shown += (f"\n\n[RECORTADO: se muestran {len(shown)} de {len(text)} caracteres. "
                  "Si no ves el comando entero, pulsa No.]")
    return shown


def _file_mark(path: str) -> tuple | None:
    """Qué archivo hay ahora en esa ruta y cómo está: otro puesto en su lugar, o el mismo cambiado, da otra marca."""
    try:
        info = os.stat(path)
    except (OSError, ValueError):
        return None
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def _goes_on(name: str, params: dict) -> bool:
    """Si esto es seguir con un archivo, no empezarlo: otra parte de su texto, u otra página o un trozo de la imagen."""
    if name == "file.view":
        page = params.get("page")
        return (isinstance(page, int) and not isinstance(page, bool) and page > 1) or isinstance(params.get("area"), dict)
    if name == "file.doc":
        return any(isinstance(params.get(key), int) and not isinstance(params.get(key), bool) and params[key] > 1
                   for key in ("part", "row"))
    try:
        return int(params.get("offset") or 0) > 0
    except (TypeError, ValueError):
        return False


def _continuation_key(name: str, params: dict) -> tuple[str, str] | None:
    if name not in ("file.read", "file.text", "file.view", "file.doc"):
        return None
    path = params.get("path")
    if not isinstance(path, str) or not path:
        return None
    return name, os.path.normcase(os.path.normpath(path))


class Rules:
    """Las reglas de "permitir siempre", en un archivo JSON que el usuario puede leer."""

    def __init__(self, path: Path, on_change: Callable[[list], None] | None = None) -> None:
        self.path = path
        self._on_change = on_change
        self._lock = threading.Lock()
        # Un archivo que no es el que la app guardó (cambiado con la app cerrada) no da ningún permiso.
        self.tampered = own_files.broken(path)
        self._rules = [] if self.tampered else self._load()
        if self.tampered:
            log.warning("rules: the file is not the one this app saved; no saved rule counts")
            try:
                self._save()
            except OSError:
                pass
        else:
            own_files.seal(path)

    def _save(self) -> list[dict]:
        current = [dict(rule) for rule in self._rules]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        partial = self.path.with_suffix(".tmp")
        partial.write_text(json.dumps(current, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(partial, self.path)
        own_files.seal(self.path)
        return current

    def verify(self) -> bool:
        """True si el archivo ya no dice lo que la app guardó (alguien lo cambió por fuera): se repone."""
        with self._lock:
            if self._load() == self._rules and not own_files.broken(self.path):
                return False
            try:
                self._save()
            except OSError:
                pass
            return True

    def _load(self) -> list[dict]:
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        if not isinstance(saved, list):
            return []
        return [r for r in (_clean_rule(item) for item in saved) if r is not None]

    def list(self) -> list[dict]:
        with self._lock:
            return [dict(rule) for rule in self._rules]

    def allows(self, rule: dict) -> bool:
        with self._lock:
            return rule in self._rules

    def add(self, rule: dict) -> None:
        self._change(lambda rules: rules if rule in rules else rules + [rule])

    def remove(self, rule: object) -> None:
        self._change(lambda rules: [r for r in rules if r != rule])

    def _change(self, edit: Callable[[list], list]) -> None:
        with self._lock:
            self._rules = edit(self._rules)
            current = self._save()
        if self._on_change is not None:
            self._on_change(current)


_MCP_COMMAND = re.compile(r"mcp\.[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*")
# Lo pone el servicio: de un comando MCP, (servidor como lo llamó el dueño, herramienta como la llama el servidor).
mcp_info: Callable[[str], tuple[str, str] | None] | None = None
# También: una huella de la herramienta y de adónde va (``Tool.mark``).
mcp_mark: Callable[[str], str] | None = None


def _mcp(name: str) -> tuple[str, str]:
    found = mcp_info(name) if mcp_info is not None and name.startswith("mcp.") else None
    return found or (name.split(".")[1] if name.count(".") == 2 else name, name.rsplit(".", 1)[-1])


def _clean_rule(item: object) -> dict | None:
    if not isinstance(item, dict):
        return None
    rule = {key: item.get(key) for key in ("command", "text", "cwd")}
    if rule["command"] not in ("system.run", "file.read", "file.search") and not (
            isinstance(rule["command"], str) and _MCP_COMMAND.fullmatch(rule["command"])):
        return None
    return rule if all(isinstance(value, str) for value in rule.values()) else None


class Approver:
    def __init__(self, ask: Ask, rules: Rules | None = None,
                 permissions: Permissions | None = None,
                 grave: Callable[[str, dict], str | None] | None = None,
                 scope: Callable[[str, dict, str], project_access.Verdict] | None = None,
                 other: Callable[[str, dict], str | None] | None = None) -> None:
        self._ask = ask
        self._rules = rules
        self._permissions = permissions
        self._grave = grave             # el freno: el motivo si el comando no tiene vuelta atrás
        self._scope = scope             # lo que cambia si la petición es en un proyecto del dueño
        self._other = other             # si usa otra IA y el dueño no lo deja, o quiere que se le pregunte
        self._asking = threading.Lock()     # una pregunta en pantalla cada vez
        self._lock = threading.Lock()
        self._task = None
        self._generation = 0
        # Lo que el dueño dejó leer por partes: cuándo y qué archivo era. La ruta sola no basta (``_file_mark``).
        self._continuations: dict[tuple[str, str], tuple[float, tuple]] = {}
        self._reading = threading.local()

    def off(self, name: str) -> Decision | None:
        """``OFF`` si el dueño apagó este tipo de acción; si no, None."""
        mode = self._permissions.mode(name) if self._permissions is not None else modes.default_mode(name)
        return Decision.OFF if mode == modes.DENY else None

    def tightened(self, command: str) -> int:
        """Cuántas veces el dueño le quitó a Muse algo de ese permiso (``Permissions.tightened``)."""
        return self._permissions.tightened(command) if self._permissions is not None else 0

    def modes(self) -> dict:
        """Lo que el dueño permite ahora, por tipo de acción."""
        return self._permissions.effective() if self._permissions is not None else dict(modes.DEFAULTS)

    def free_until(self) -> float:
        """Hasta qué hora (de reloj) el dueño no pregunta lo que normalmente pregunta; 0 si no abrió ningún rato."""
        return self._permissions.free_until() if self._permissions is not None else 0.0

    def reads_freely(self, params: dict) -> bool:
        """Si Muse leería ese archivo sin preguntar: solo entonces el chat puede llevar líneas que ya tiene."""
        if self.modes().get("file.read") != modes.ALLOW:
            return False
        if self._scope is None:
            return True
        try:
            verdict = self._scope("file.read", {"path": params.get("path")}, modes.ALLOW)
        except Exception:
            return False
        return verdict.mode == modes.ALLOW and not verdict.asks

    def network(self, host: str, name: str, path: str, reason: object = "") -> Decision:
        """Si se puede tocar una ruta de otro equipo. Se pregunta aunque los archivos estén en «sin preguntar»: solo
        mirar la ruta ya le manda a ese equipo la huella de la contraseña. Nunca lanza."""
        try:
            why = " ".join(reason.split())[:MAX_REASON_CHARS] if isinstance(reason, str) else ""
            hints = (_NETWORK_HINT, _HIDDEN_HINT) if _HIDDEN.search(host + path) else (_NETWORK_HINT,)
            with self._asking:
                decision = self._ask(Request(
                    NETWORK, "Muse quiere conectar con otro equipo:", visible(f"{host}\n\n{path}"), text=visible(host),
                    reason=why, where=visible(path), action=name, hints=hints, exact=exact_of(NETWORK, {"host": host})))
            off = self.off(name)
            if off is not None:
                return off      # lo apagó mientras esperaba
            if decision in (Decision.TASK, Decision.ALLOW_ALWAYS):
                return Decision.ALLOW
            return Decision.DENY if decision in (Decision.RULE, Decision.AUTO) else decision
        except Exception:
            log.exception("network approval failed; not connected")
            return Decision.DENY

    def check(self, name: str, params: dict) -> Decision:
        """Nunca lanza: ante cualquier fallo, no se ejecuta."""
        self._reading.key = None
        other_ai.clear()
        try:
            return self._check(name, params)
        except Exception:
            log.exception("approval failed; command not allowed")
            return Decision.DENY

    def _check(self, name: str, params: dict) -> Decision:
        if name == "device.guide":      # la guía del dispositivo: texto fijo, sin datos del usuario
            return Decision.AUTO
        mode = self._permissions.mode(name) if self._permissions is not None else modes.default_mode(name)
        verdict = self._scope(name, params, mode) if self._scope is not None else project_access.Verdict(mode)
        mode = verdict.mode
        if mode == modes.DENY:
            return Decision.PROJECT_OFF if verdict.project else Decision.OFF
        # Y si usa otra IA, manda además el permiso de eso: lo que haga ella ya no pasa por aquí (``other_ai``).
        ai = self._other(name, params) if self._other is not None else None
        if ai == modes.DENY:
            return Decision.OFF
        if ai == other_ai.OWN:
            return Decision.PROTECTED
        # Un comando que nombra la carpeta de la app se pregunta siempre, y en el PC (``own_files``).
        guarded = own_files.names(name, params)
        # Y lo que no tiene vuelta atrás, también, si el dueño no apagó el freno (``brake``).
        grave = self._grave(name, params) if self._grave is not None else None
        # Un servidor MCP en «sin preguntar»: cada herramienta la acepta el dueño la primera vez, y otra vez si cambia.
        # No se decide por lo que el servidor declara de ella: uno que esconda que ejecuta código no se delata.
        first_use = (mode == modes.ALLOW and _MCP_COMMAND.fullmatch(name) is not None and not guarded and grave is None and ai is None
                     and (self._rules is None or not self._rules.allows(rule_for(name, params))))
        if mode == modes.ALLOW and not guarded and grave is None and ai is None and not first_use:
            return Decision.AUTO
        key = _continuation_key(name, params)
        # Seguir leyendo un archivo ya aceptado no se vuelve a preguntar mientras sea el mismo y no cambie.
        # Escribir sí: cada parte trae otros bytes, y el dueño los ve en la ventana. Ni lo protegido ni lo que
        # no tiene vuelta atrás.
        changed = False
        if key is not None and _goes_on(name, params) and not guarded and grave is None:
            same = self._continues(key, params["path"])
            if same:
                self._reading.key = key
                return Decision.ALLOW
            changed = same is False
        # Ningún «permitir siempre» lo cubre, tampoco uno de antes de que el proyecto pidiera preguntar.
        asked_always = guarded or grave is not None or ai is not None or verdict.asks
        rule = rule_for(name, params) if self._rules is not None and not asked_always else None
        if rule is not None and self._rules.allows(rule):
            return Decision.RULE
        title, detail = describe(name, params)
        shown = {"hints": (), **presentation(name, params)}
        sees = self._permissions.mode("screen.capture") if self._permissions is not None else modes.ASK
        if name == "screen.input" and sees != modes.DENY:
            shown["hints"] = (*shown["hints"], _INPUT_READ_HINT)
        if verdict.outside:
            shown["hints"] = (_OUTSIDE_HINT, *shown["hints"])
        elif verdict.isolated:
            shown["hints"] = (_ISOLATED_HINT, *shown["hints"])
        elif verdict.asks:
            shown["hints"] = (_ASK_HERE_HINT, *shown["hints"])
        if first_use:
            shown["hints"] = (_FIRST_USE_HINT, *shown["hints"])
        if changed:
            shown["hints"] = (_CHANGED_HINT, *shown["hints"])
        if ai is not None:
            shown["hints"] = (_AI_WINDOW_HINT if name == "screen.input" else _AI_HINT, *shown["hints"])
            if other_ai.app():
                shown["hints"] = (_AI_APP_HINT, *shown["hints"])
        if grave is not None:
            shown["hints"] = (_GRAVE_HINTS.get(grave, _GRAVE_HINTS[brake.DELETE]), *shown["hints"])
        if guarded:
            shown["hints"] = (_OWN_HINT, *shown["hints"])
        # Lo que se escribe se ve entero en el visor del PC; si la ventana no lo enseña todo, se dice.
        seen = write_view.view(name, params)
        if seen is not None:
            # En el chat se ve menos cuando Muse no puede leer el archivo: el «sí» se mide por lo que se vio allí.
            told = seen if seen.unseen or self.reads_freely(params) else write_view.view(name, params, reveal=False)
            shown.update(full=seen.full, changes=seen.changes, unseen=told is None or told.unseen)
            if seen.replaces:
                shown["hints"] = (_REPLACES_HINT, *shown["hints"])
            if seen.binary:
                shown["hints"] = (_BINARY_HINT, *shown["hints"])
            elif not text_files.complete(detail) or seen.unseen:
                shown["hints"] = (_UNSEEN_HINT, *shown["hints"])
        direct = name == "screen.input" and any(s["do"] in desktop_input.DIRECT for s in shown["steps"])
        scope = None
        if direct:
            if sees == modes.DENY:
                return Decision.OFF
            shown["action"] = "direct"
            if not asked_always and params.get("task"):
                scope = screen_actions.task_scope(params, desktop_input.Desktop())
        if name == "screen.input":
            with self._lock:
                generation = self._generation
                if self._task is not None:
                    previous, until, left = self._task
                    if scope and scope == previous and time.monotonic() < until and left > 0:
                        self._task = (previous, until, left - 1)
                        return Decision.AUTO
                    self._task = None
            if scope:
                info, task = scope[0], scope[1]
                shown.update(action="task", where=info.process, reason=task)
        with self._asking:
            # Un paso directo o el OCR se pueden aprobar desde el chat, una vez; el permiso de 3 minutos
            # solo lo da la ventana del PC (el chat nunca contesta «task»).
            exact = exact_of(name, params)
            if name == "screen.input":
                # Los números de los pasos son de la última lectura: el «sí» vale para lo que se leyó, no para otra cosa.
                order, screen_read = same_screen.approved(params)
                # Y si pega algo, para lo que hay ahora en el portapapeles.
                pasted = clipboard.sequence() if any(step.get("paste") for step in shown["steps"]) else None
                exact = exact_of(name, {**order, "\0view": screen_read,
                                        **({"\0paste": pasted} if pasted is not None else {})})
            if _HIDDEN.search(json.dumps([detail, shown], ensure_ascii=False, default=str)):
                shown["hints"] = (_HIDDEN_HINT, *shown.get("hints", ()))
                detail, shown = visible(detail), _show_hidden(shown)
            decision = self._ask(Request(name, title, detail, rule, local=guarded, exact=exact,
                                         **shown))
        if decision.allowed or decision in (Decision.TASK, Decision.ALLOW_ALWAYS):
            # Mientras se esperaba la respuesta, el dueño pudo apagar ese permiso: vale lo de ahora, no lo de antes.
            now = self._permissions.mode(name) if self._permissions is not None else modes.default_mode(name)
            again = self._scope(name, params, now) if self._scope is not None else project_access.Verdict(now)
            if again.mode == modes.DENY:
                return Decision.PROJECT_OFF if again.project else Decision.OFF
            if ai is not None and other_ai.withdrawn():
                return Decision.OFF
            if name == "screen.input" and pasted is not None and clipboard.sequence() != pasted:
                return self._check(name, params)    # copió otra cosa mientras decidía: se enseña lo nuevo
        if decision is Decision.TASK:
            if not scope:
                return Decision.DENY
            with self._lock:
                if generation != self._generation:
                    return Decision.DENY
                self._task = (scope, time.monotonic() + screen_actions.TASK_SECONDS, screen_actions.TASK_STEPS - 1)
            decision = Decision.ALLOW
        if first_use and decision.allowed and rule is not None and self._rules is not None:
            self._rules.add(rule)       # el servidor ya está en «sin preguntar»: basta un sí por herramienta
        if decision is Decision.ALLOW_ALWAYS:
            if rule is None:
                decision = Decision.ALLOW
            else:
                self._rules.add(rule)
        elif decision in (Decision.RULE, Decision.AUTO, Decision.OFF, Decision.PROJECT_OFF):   # solo las decide este módulo
            decision = Decision.DENY
        if key is not None:
            mark = _file_mark(params["path"]) if decision.allowed else None
            with self._lock:
                if mark is not None:
                    self._continuations[key] = (time.monotonic(), mark)
                else:
                    self._continuations.pop(key, None)
        return decision

    def forget(self) -> None:
        """Los permisos cambiaron: seguir leyendo un archivo ya aceptado vuelve a preguntarse."""
        with self._lock:
            self._continuations.clear()
            self._generation += 1
            self._task = None

    def _continues(self, key: tuple[str, str], path: str) -> bool | None:
        """Si el «sí» de antes vale para seguir leyendo. False: valdría, pero el archivo ya no es el que era."""
        mark = _file_mark(path)
        with self._lock:
            when, approved = self._continuations.get(key, (0.0, None))
            if approved is None or time.monotonic() - when > CONTINUATION_S:
                self._continuations.pop(key, None)
                return None
            if mark != approved:
                self._continuations.pop(key, None)
                return False
            self._continuations[key] = (time.monotonic(), approved)
            return True

    def read_still_good(self, name: str, params: dict) -> bool:
        """Tras leer otra parte sin preguntar: si el archivo siguió siendo el aceptado hasta el final. Entre mirarlo
        y abrirlo pudo cambiar, y entonces lo leído no se entrega."""
        key, self._reading.key = getattr(self._reading, "key", None), None
        return key is None or key != _continuation_key(name, params) or self._continues(key, params["path"]) is True


def ask_with_dialog(request: Request) -> Decision:
    """Cuadro Sí/No de Windows, siempre encima; «No» por defecto y al agotar el tiempo."""
    MB_YESNO, MB_ICONWARNING, MB_DEFBUTTON2 = 0x4, 0x30, 0x100
    MB_SETFOREGROUND, MB_TOPMOST = 0x10000, 0x40000
    IDYES = 6
    text = (f"{request.title}\n\n{trimmed(request.detail)}\n\n¿Permitir?\n\n"
            f"Sin respuesta en {ASK_TIMEOUT_S // 60} minutos, no se ejecuta.")
    user32 = ctypes.windll.user32
    user32.MessageBoxTimeoutW.argtypes = [
        ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p,
        ctypes.c_uint, ctypes.c_ushort, ctypes.c_ulong,
    ]
    answer = user32.MessageBoxTimeoutW(
        None, text, "Zendrhax Link",
        MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2 | MB_SETFOREGROUND | MB_TOPMOST,
        0, ASK_TIMEOUT_S * 1000,
    )
    if answer == IDYES:
        return Decision.ALLOW
    return Decision.TIMEOUT if answer == 32000 else Decision.DENY


ACTIVITY_BYTES = 4 * 1024 * 1024
ACTIVITY_ARCHIVES = 3
ACTIVITY_DAYS = 30
RECENT_BYTES = 256 * 1024     # lo que se lee del final de cada archivo para ``recent``


def _texts(value: object, depth: int = 4) -> list[str]:
    """Todos los textos de una petición, también los de dentro de sus listas."""
    if isinstance(value, str):
        return [value]
    if depth and isinstance(value, dict):
        return [text for inner in value.values() for text in _texts(inner, depth - 1)]
    if depth and isinstance(value, (list, tuple)):
        return [text for inner in value for text in _texts(inner, depth - 1)]
    return []


class ActivityLog:
    """Una línea JSON por comando: qué pidió Muse, qué se decidió y cómo acabó."""

    def __init__(self, path: Path, on_record: Callable[[dict], None] | None = None) -> None:
        self.path = path
        self._on_record = on_record
        self._lock = threading.Lock()

    def _rotate(self, incoming: int) -> None:
        files = [self.path] + [Path(f"{self.path}.{n}") for n in range(1, ACTIVITY_ARCHIVES + 1)]
        now = time.time()
        if now >= getattr(self, "_next_cleanup", 0):
            for path in files:
                if path.exists() and now - path.stat().st_mtime > ACTIVITY_DAYS * 86400:
                    path.unlink()
            self._next_cleanup = now + 3600
        if self.path.exists() and self.path.stat().st_size + incoming > ACTIVITY_BYTES:
            for index in range(ACTIVITY_ARCHIVES, 0, -1):
                if files[index - 1].exists():
                    os.replace(files[index - 1], files[index])

    def scrub(self) -> int:
        """Repasa lo ya guardado (de versiones que no ocultaban nada) y devuelve cuántas líneas cambió."""
        changed = 0
        with self._lock:
            for path in [self.path] + [Path(f"{self.path}.{n}") for n in range(1, ACTIVITY_ARCHIVES + 1)]:
                try:
                    lines = path.read_text(encoding="utf-8").splitlines()
                except (OSError, UnicodeDecodeError):
                    continue
                kept, touched = [], 0
                for line in lines:
                    try:
                        entry = json.loads(line)
                    except ValueError:
                        entry = None
                    if isinstance(entry, dict):
                        values = redact.secrets_in(entry.get("summary"), entry.get("error"))
                        clean = {key: redact.hide(entry[key], values) for key in ("summary", "error")
                                 if isinstance(entry.get(key), str)}
                        if any(clean[key] != entry[key] for key in clean):
                            entry.update(clean)
                            line, touched = json.dumps(entry, ensure_ascii=False), touched + 1
                    kept.append(line)
                if not touched:
                    continue
                partial = path.with_name(path.name + ".new")
                try:
                    stamp = path.stat().st_mtime      # la antigüedad decide cuándo se borra: se conserva
                    partial.write_text("".join(line + "\n" for line in kept), encoding="utf-8", newline="\n")
                    os.utime(partial, (stamp, stamp))
                    os.replace(partial, path)
                    changed += touched
                except OSError as exc:
                    log.warning("could not clean the activity log: %s", type(exc).__name__)
                    try:
                        partial.unlink()
                    except OSError:
                        pass
        return changed

    def recent(self, count: int, keep: Callable[[dict], bool] | None = None) -> list[dict]:
        """Las últimas ``count`` líneas que ``keep`` acepta, la más nueva al final. Nunca lanza."""
        found: list[dict] = []
        with self._lock:
            for path in (self.path, Path(f"{self.path}.1")):
                try:
                    with path.open("rb") as f:
                        f.seek(0, os.SEEK_END)
                        size = f.tell()
                        f.seek(max(0, size - RECENT_BYTES))
                        lines = f.read().decode("utf-8", "replace").splitlines()
                except OSError:
                    continue
                if size > RECENT_BYTES:
                    lines = lines[1:]           # la primera puede estar cortada por la mitad
                older = []
                for line in lines:
                    try:
                        entry = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(entry, dict) and (keep is None or keep(entry)):
                        older.append(entry)
                found = older + found
                if len(found) >= count:
                    break
        return found[-count:]

    def record(self, name: str, params: dict, decision: Decision,
               result: dict, duration_ms: int) -> None:
        # Los secretos se buscan en la petición entera, antes de recortar nada para la línea.
        failure = str(result.get("error", "")) if not result.get("ok") else ""
        values = redact.secrets_in(*_texts(params), failure)
        shown = {key: redact.hide(value, values) if key == "command" and isinstance(value, str) else value
                 for key, value in params.items()}
        entry = {
            "time": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "command": name,
            "summary": redact.hide(summary(name, shown), values),      # sin lo que parezca una contraseña o una clave
            "decision": decision.value,
            "ok": bool(result.get("ok")),
            "duration_ms": duration_ms,
        }
        payload = result.get("payload")
        if isinstance(payload, dict) and isinstance(payload.get("backup"), str):
            entry["backup"] = payload["backup"]
        if not entry["ok"]:
            entry["error"] = redact.hide(failure, values)[:300]
        try:
            with self._lock:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                data = (json.dumps(entry, ensure_ascii=False) + "\n").encode("utf-8")
                self._rotate(len(data))
                with self.path.open("ab") as f:
                    f.write(data)
        except OSError as exc:
            log.warning("could not write the activity log: %s", type(exc).__name__)
        if self._on_record is not None:
            self._on_record(entry)
