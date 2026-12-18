"""Las claves que el dueño guarda en variables de entorno, fuera de lo que lanza Muse.

Un comando hereda el entorno de la sesión del dueño, y hay quien guarda ahí claves
(``OPENAI_API_KEY``, ``GITHUB_TOKEN``, una dirección de base de datos con su contraseña).
Con el interruptor ``SWITCH`` encendido («allow», como ``system.brake``), lo que lanza la
app para Muse (comandos, terminales, avisos, servidores MCP de programa y comandos de
administrador) nace sin las variables que parecen una clave, por el nombre o por el valor.
Viene apagado: las herramientas del dueño que usen esas claves dejan de encontrarlas.

**Es un freno, no un muro.** Las variables que el dueño guardó en Windows están también en
el registro (``HKCU\\Environment``), y sin el modo aislado un programa puede leer el entorno
de otro. Un comando cuyo texto nombra ese sitio del registro se pregunta siempre (``asks``);
uno que lo esconda, pasa. Las claves que el dueño le puso a un servidor MCP en la app son
de ese servidor y se le dan.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping

SWITCH = "system.secrets"
REASON = "secrets"          # el motivo por el que un comando se pregunta siempre (``approvals``)
COMMANDS = ("system.run", "system.admin")

# Si el dueño lo tiene encendido. Lo pone el servicio; suelto, apagado.
on: Callable[[], bool] = lambda: False

# Por el nombre. Vale igual para Python y para el PowerShell elevado (.NET), sin distinguir mayúsculas:
# contiene una palabra de clave, o una de sus partes (separadas por _ . -) es KEY, PAT, AUTH, PASS, PWD o DSN.
# Fuera quedan las que se llaman así y no lo son.
NAME = (r"^(?!(?:GIT_CONFIG_KEY_\d+|SSH_AUTH_SOCK|OLDPWD|PWD)$)"
        r"(?:.*(?:SECRET|PASSWORD|PASSWD|PASSPHRASE|TOKEN|CREDENTIAL|APIKEY).*"
        r"|(?:.*[_.\-])?(?:KEYS?|PAT|AUTH|PASS|PWD|DSN)(?:[_.\-].*)?)$")
# Por el valor, con sus mayúsculas: las claves con forma conocida y las direcciones con usuario y contraseña.
VALUE = (r"^(?:sk-[A-Za-z0-9_\-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"
         r"|xox[abprs]-[A-Za-z0-9\-]{10,}|glpat-[A-Za-z0-9_\-]{16,}|AKIA[0-9A-Z]{16}|AIza[A-Za-z0-9_\-]{30,}"
         r"|eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.)"
         r"|[A-Za-z][A-Za-z0-9+.\-]*://[^/\s:@]+:[^/\s@]+@")
_NAME = re.compile(NAME, re.IGNORECASE)
_VALUE = re.compile(VALUE)

# Dónde guarda Windows las variables: quien lo nombra va a leerlas todas, también las ocultas.
_STORE = re.compile(
    r"(?:\b(?:hkcu|hklm|hku|hkey_current_user|hkey_local_machine|hkey_users)\b|registry::)[^\n|;&]{0,200}?\\environment\b"
    r"|\bwin32_environment\b|\benvironmentvariabletarget\b"
    r"|\bgetenvironmentvariables?\s*\([^)]*,",
    re.IGNORECASE)


def secret(name: str, value: object = "") -> bool:
    """Si esa variable parece una clave: por cómo se llama o por lo que lleva."""
    return bool(_NAME.match(name)) or (isinstance(value, str) and bool(_VALUE.search(value)))


def hidden(env: Mapping[str, str]) -> list[str]:
    """Los nombres de las que se ocultarían, ordenados."""
    return sorted(name for name, value in env.items() if secret(name, value))


def clean(env: Mapping[str, str]) -> dict[str, str]:
    """El entorno sin las que parecen una clave, si el dueño lo tiene encendido; si no, tal cual."""
    if not on():
        return dict(env)
    return {name: value for name, value in env.items() if not secret(name, value)}


def patterns() -> tuple[str, str] | None:
    """Las dos reglas para quien no puede llamar aquí (el PowerShell elevado), o None si está apagado."""
    return (NAME, VALUE) if on() else None


def asks(name: str, params: dict) -> bool:
    """Un comando cuyo texto nombra el sitio donde Windows guarda las variables. Solo lee el texto."""
    if name not in COMMANDS or not isinstance(params, dict):
        return False
    text = params.get("command")
    return isinstance(text, str) and bool(_STORE.search(text.replace("/", "\\")))


TOPIC = ("The owner hides from everything you launch (commands, terminals, MCP servers) the environment variables "
         "that look like a key: a name with KEY, TOKEN, SECRET, PASSWORD, CREDENTIAL, AUTH or PAT, or a value shaped "
         "like one. A tool that needs one will not find it. Do not look for those keys elsewhere (the registry, "
         "files, other programs): say which variable the tool needs and let the owner decide.")
