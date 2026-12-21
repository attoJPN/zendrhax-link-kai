"""Los gestores de contraseñas y autenticadores: bloqueados de fábrica, en todo lo que hace Muse.

El interruptor ``system.vaults`` (como ``system.brake``: «allow» es que el bloqueo está puesto) empieza
encendido. Mientras lo está:

1. Pantalla: sus ventanas no se leen, no se fotografían, no se tocan ni se señalan, y no salen en la
   lista de ventanas (``desktop_input.blocked``). Con una abierta, no hay fotos de la pantalla entera.
2. Archivos: los comandos ``file.*`` rechazan sus carpetas de datos, los archivos de bóveda (.kdbx,
   .1pux...) y donde los navegadores guardan las contraseñas («Login Data», logins.json, key4.db).
   Las búsquedas no entran ahí.
3. Comandos y servidores MCP: lo que los nombre (el programa, su carpeta, esos archivos, el Administrador
   de credenciales de Windows o el descifrado de DPAPI) no se ejecuta, ni preguntando.

Como ``own_files``, lo 3 solo lee el texto: es un freno, no un muro. Con los comandos en «sin
preguntar», un comando que esconda la ruta pasa. Lo dicen la app y la ayuda.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

SWITCH = "system.vaults"

REFUSAL = ("that belongs to a password manager or an authenticator (its window, its data or the passwords a "
           "browser keeps). This PC blocks those for Muse by default, whatever the other permissions say. "
           "Do not try another way: tell the owner, who can do it themselves")

# Los programas, por el nombre de su .exe en minúsculas.
APPS = frozenset({
    "1password.exe", "bitwarden.exe", "dashlane.exe", "enpass.exe", "icloudpasswords.exe",
    "keepass.exe", "keepassxc.exe", "keeperpasswordmanager.exe", "keeper password manager.exe",
    "lastpass.exe", "nordpass.exe", "proton pass.exe", "protonpass.exe",
    "authy desktop.exe", "authy.exe", "ente_auth.exe", "ente auth.exe", "enteauth.exe", "oktaverify.exe",
    "okta verify.exe", "proton authenticator.exe", "protonauthenticator.exe",
    "steam desktop authenticator.exe", "winauth.exe", "yubioath-desktop.exe", "yubico authenticator.exe",
    "authenticator.exe",
})
# Trozos de nombre que solo llevan esos programas (para otras versiones o ediciones).
_PARTS = ("1password", "bitwarden", "dashlane", "keepass", "lastpass", "nordpass", "protonpass", "proton pass",
          "icloudpasswords", "yubioath", "winauth", "oktaverify", "authy desktop")

# Sus carpetas de datos, dentro de %APPDATA%, %LOCALAPPDATA% y %LOCALAPPDATA%\Packages (las de la Store).
_FOLDERS = ("1Password", "Bitwarden", "Dashlane", "Enpass", "KeePass", "KeePassXC", "Keeper Password Manager",
            "KeeperPasswordManager", "LastPass", "NordPass", "Proton Pass", "Proton Authenticator",
            "Authy Desktop", "WinAuth", "Yubico", "io.ente.auth", "Ente Auth", "Okta Verify")
_PACKAGE_PARTS = ("1password", "bitwarden", "dashlane", "enpass", "keepass", "keeper", "lastpass", "nordpass",
                  "protonpass", "authy", "yubico", "okta")

# Los navegadores: sus gestores de contraseñas son una página. Se mira la dirección de la pestaña.
BROWSERS = frozenset({"msedge.exe", "chrome.exe", "firefox.exe", "brave.exe", "opera.exe", "opera_gx.exe",
                      "vivaldi.exe", "arc.exe", "chromium.exe", "librewolf.exe", "waterfox.exe", "floorp.exe",
                      "zen.exe", "iexplore.exe", "yandex.exe", "whale.exe"})
# Las páginas: las internas de cada navegador (empiezan por su esquema) y las webs de los gestores. Una
# sin esquema vale para esa web y sus subdominios; con «/», solo para esa parte de la web.
PAGES = ("edge://wallet", "edge://settings/passwords", "edge://settings/autofill", "edge://password-manager",
         "chrome://password-manager", "chrome://settings/passwords", "chrome://settings/autofill",
         "brave://password-manager", "brave://settings/passwords", "brave://settings/autofill",
         "opera://settings/passwords", "opera://settings/autofill", "opera://password-manager",
         "vivaldi://passwords", "vivaldi://settings/passwords", "about:logins", "about:preferences#privacy",
         "passwords.google.com", "vault.bitwarden.com", "vault.bitwarden.eu", "1password.com", "1password.eu",
         "1password.ca", "lastpass.com/vault", "app.keeper.io", "keepersecurity.com/vault", "app.nordpass.com",
         "pass.proton.me", "app.dashlane.com", "icloud.com/passwords")
# Si no se puede leer la dirección: títulos que dicen que es esa página.
TITLES = ("contraseñas", "passwords", "password manager", "gestor de contraseñas", "administrador de contraseñas",
          "wallet", "cartera", "logins", "inicios de sesión", "bitwarden", "1password", "lastpass", "nordpass",
          "proton pass", "dashlane", "keeper")


def page(address: str) -> bool:
    """Si la dirección de una pestaña es un gestor de contraseñas."""
    text = (address or "").strip().lower()
    if not text:
        return False
    if "://" not in text and not text.startswith("about:"):
        text = "https://" + text        # Chrome y Edge esconden el «https://»
    for mark in PAGES:
        if "://" in mark or mark.startswith("about:"):
            if text.startswith(mark):
                return True
            continue
        rest = text.split("://", 1)[1] if "://" in text else text
        host, _, path = rest.partition("/")
        host = host.split("@")[-1].split(":")[0].removeprefix("www.")
        want_host, _, want_path = mark.partition("/")
        if host == want_host or host.endswith("." + want_host):
            if not want_path or path.startswith(want_path):
                return True
    return False


def titled(title: str) -> bool:
    low = (title or "").lower()
    return any(word in low for word in TITLES)


# Archivos de bóveda, estén donde estén.
_EXTENSIONS = (".kdbx", ".kdb", ".1pif", ".1pux", ".opvault", ".agilekeychain", ".psafe3")
# Donde los navegadores guardan las contraseñas (Chrome, Edge, Brave, Opera, Vivaldi; Firefox).
_FILES = ("login data", "login data for account", "logins.json", "logins-backup.json", "key4.db", "key3.db",
          "signons.sqlite")
_JOURNALS = ("-journal", "-wal", "-shm")

# Lo que un comando no puede nombrar. Además de lo anterior: el Administrador de credenciales de Windows
# y el descifrado con DPAPI, que es como se sacan las contraseñas guardadas en el navegador.
_WORDS = ("vaultcmd", "cmdkey", "passwordvault", "get-storedcredential", "credentialmanager", "keymgr.dll",
          "cryptunprotectdata", "protecteddata]::unprotect", "unprotect(", "credenumerate", "credread",
          "dpapi", "mimikatz", "lazagne", "hack-browser-data")

def on() -> bool:
    """Si el bloqueo está puesto. El servicio lo ata al interruptor; sin él (las pruebas), puesto."""
    return True


READS = ("file.read", "file.text", "file.view", "file.doc", "file.glob", "file.grep")
WRITES = ("file.write", "file.edit", "file.create", "file.restore")
COMMANDS = ("system.run", "system.admin")


def is_app(process: str) -> bool:
    """Si un programa (el nombre de su .exe) es un gestor de contraseñas o un autenticador."""
    name = (process or "").strip().lower()
    if not name:
        return False
    return name in APPS or any(part in name for part in _PARTS)


def folders() -> list[Path]:
    """Las carpetas de datos de esos programas que hay en este PC."""
    found: list[Path] = []
    roots = [os.environ.get("APPDATA"), os.environ.get("LOCALAPPDATA")]
    for root in filter(None, roots):
        for name in _FOLDERS:
            spot = Path(root, name)
            if spot.is_dir():
                found.append(spot)
    packages = Path(os.environ.get("LOCALAPPDATA") or "", "Packages")
    try:
        for entry in packages.iterdir() if packages.is_dir() else ():
            if entry.is_dir() and any(part in entry.name.lower() for part in _PACKAGE_PARTS):
                found.append(entry)
    except OSError:
        pass
    return found


def secret_name(name: str) -> bool:
    """Un archivo que, por su nombre, es una bóveda o donde un navegador guarda contraseñas."""
    low = (name or "").strip().lower()
    for end in _JOURNALS:
        if low.endswith(end):
            low = low[: -len(end)]
    return low.endswith(_EXTENSIONS) or low in _FILES


def _secret_path(path: str) -> bool:
    from . import own_files
    # Tal como viene y tal como es de verdad: LOGIND~1 es «Login Data», USERDA~1 es «User Data».
    for form in (os.path.abspath(path), own_files.canonical(path)):
        parts = [part.rstrip(". ") or part for part in os.path.normcase(form).replace("/", "\\").split("\\")]
        if any(secret_name(part.split(":")[0].rstrip(". ")) for part in parts):
            return True
        # Un nombre corto que no se pudo alargar (el archivo aún no existe, o Windows no lo resolvió).
        if _SHORT.search(parts[-1].split(":")[0].rstrip(". ")) and any(_SHORT.search(part) for part in parts[:-1]):
            return True
        # «Local State» guarda la llave con la que el navegador cifra las contraseñas.
        if len(parts) >= 2 and parts[-1] == "local state" and parts[-2] == "user data":
            return True
    return False


def guarded(path: object) -> bool:
    """Si una ruta es de un gestor de contraseñas o de las contraseñas de un navegador."""
    if not isinstance(path, str) or not path.strip():
        return False
    from . import own_files     # aquí: own_files no depende de esto
    try:
        if _secret_path(path):
            return True
        return any(own_files.within(path, folder) for folder in folders())
    except (OSError, ValueError):
        return False


def shut() -> tuple[str, ...]:
    """Las carpetas en las que una búsqueda no entra, para comparar con ``os.path.normcase``."""
    from . import own_files
    return tuple({form for folder in folders() for form in (own_files._plain(str(folder)), own_files._real(str(folder)))})


def _marks() -> set[str]:
    marks = {name.removesuffix(".exe") for name in APPS if name != "authenticator.exe"} | set(_PARTS)
    marks |= {name.casefold() for name in _FOLDERS} | set(_FILES) | set(_EXTENSIONS) | set(_WORDS)
    marks |= {"user data\\local state", "user data/local state", "password-manager", "://wallet",
              "settings/passwords", "settings/autofill", "about:logins", "passwords.google.com",
              "vault.bitwarden", "pass.proton.me", "app.nordpass.com", "app.keeper.io", "app.dashlane.com"}
    return marks


# Los nombres cortos (8.3) de los archivos de contraseñas de los navegadores: «Login Data» es LOGIND~1.
_SHORT = re.compile(r"\b(logind|locals|userda|logins|cookie)~\d|\.kdb\b")


def _names(text: str) -> bool:
    low = text.casefold().replace("`", "")
    return any(mark in low for mark in _marks()) or _SHORT.search(low) is not None


def refusal(command: str, params: dict, where=None) -> str | None:
    """Por qué no se ejecuta algo que toca un gestor de contraseñas, o None."""
    if command in READS or command in WRITES:
        path = params.get("path")
        if command in ("file.glob", "file.grep") and where is not None:
            try:
                path = where(command, params) or path
            except Exception:
                pass
        pattern = params.get("pattern") if command == "file.glob" else params.get("glob")
        if guarded(path) or (isinstance(pattern, str) and _names(pattern)):
            return REFUSAL
        return None
    if command in COMMANDS:
        from . import shortcuts
        text = " ".join(str(params.get(key) or "") for key in ("command", "cwd"))
        return REFUSAL if _names(text) or _names(shortcuts.inside(params.get("command"), params.get("cwd"))) else None
    if command.startswith("mcp."):
        try:
            text = json.dumps(params, ensure_ascii=False)
        except (TypeError, ValueError):
            text = str(params)
        return REFUSAL if _names(text) else None
    return None
