"""Las credenciales se guardan cifradas con Windows (DPAPI).

El SDK guarda en texto claro el token SDK (``sdk_token``) y las claves del
emparejado (``pairing.json``): en Linux los protege ser de root. Aquí se guardan
cifrados para la cuenta de Windows del dueño, sustituyendo las funciones de
``musegadget.config`` por las que pasan, sin tocar ``vendor/``.

Para qué sirve y para qué no: quien copie esos archivos, abra el disco desde
otro sistema o use otra cuenta de este PC no puede leerlos. Un programa que
corra con la cuenta del dueño sí puede pedirle a Windows que los descifre.

Lo que hubiera en claro (de versiones anteriores, o recién traído del Linux de
vinculación) se sigue leyendo, y ``seal`` lo cifra. Si no puede descifrar (otra
cuenta, otro PC), cuenta como que no están.

Si Windows no puede cifrar, **nada nuevo se escribe en claro**: el token no se
guarda y se dice; no se empieza a vincular; y unas claves renovadas se quedan en
la memoria, que es donde el servicio las usa, y se reintenta cada vez que las
lee. Si el motor se cierra antes de poder guardarlas, puede hacer falta vincular
otra vez. Lo único que puede seguir en claro es lo que ya lo estaba de antes:
borrarlo desvincularía el PC, así que se avisa en Diagnóstico (``state``) y se
sigue intentando.

Que otro programa tenga cogido un archivo (un antivirus, una copia de seguridad)
no es que el archivo no exista: se espera un momento y, si sigue así, se dice que
no se sabe y se vuelve a mirar. Nunca se da por cifrado lo que no se pudo leer.
"""

from __future__ import annotations

import base64
import contextlib
import ctypes
import json
import logging
import os
import threading
import time
from ctypes import wintypes
from pathlib import Path

log = logging.getLogger(__name__)

PREFIX = "dpapi:"
FIELD = "dpapi"
_ENTROPY = b"Zendrhax Link"     # no es un secreto: solo separa lo de esta app de lo de otras
_NO_UI = 0x1

# Cómo están guardadas (``state``).
NONE, ENCRYPTED, PLAIN, WAITING, UNREADABLE = "none", "encrypted", "plain", "waiting", "unreadable"
# Cómo quedaron las que trae la vinculación (``take_in``).
DONE, DELETED, PENDING = "done", "deleted", "pending"
RETRY_WAITS = (2, 5, 10, 30, 60, 300)       # segundos entre un intento y el siguiente; el último se repite
_TRIES, _WAIT_S = 10, 0.1                   # lo que se espera a que otro programa suelte un archivo

# Claves renovadas que no se pudieron guardar, por archivo: (lo que son, cómo estaba el archivo entonces).
_waiting: dict[str, tuple[dict, tuple]] = {}
# Lo último que se leyó o guardó bien, igual: sirve si el archivo no se deja leer y no ha cambiado.
_known: dict[str, tuple[dict, tuple]] = {}
_lock = threading.RLock()


class _Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]


def _blob(data: bytes) -> _Blob:
    return _Blob(len(data), ctypes.cast(ctypes.create_string_buffer(data, len(data)), ctypes.POINTER(ctypes.c_char)))


def _crypt(function: str, data: bytes) -> bytes:
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    call = getattr(crypt32, function)
    call.argtypes = [ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.POINTER(_Blob), ctypes.c_void_p,
                     ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_Blob)]
    call.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes, kernel32.LocalFree.restype = [ctypes.c_void_p], ctypes.c_void_p
    source, entropy, out = _blob(data), _blob(_ENTROPY), _Blob()
    if not call(ctypes.byref(source), None, ctypes.byref(entropy), None, None, _NO_UI, ctypes.byref(out)):
        raise OSError(ctypes.get_last_error(), f"{function} failed")
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        kernel32.LocalFree(out.data)


def protect(text: str) -> str:
    """El texto cifrado para esta cuenta de Windows. ``OSError`` si Windows no puede."""
    return base64.b64encode(_crypt("CryptProtectData", text.encode("utf-8"))).decode("ascii")


def unprotect(sealed: str) -> str:
    """Lo contrario. ``OSError`` si no es de esta cuenta o está dañado."""
    try:
        return _crypt("CryptUnprotectData", base64.b64decode(sealed, validate=True)).decode("utf-8")
    except ValueError as exc:       # base64 o UTF-8 que no lo son
        raise OSError("not something this app sealed") from exc


def works() -> bool:
    """Si Windows puede cifrar y descifrar ahora mismo para esta cuenta."""
    try:
        return unprotect(protect("prueba")) == "prueba"
    except OSError:
        return False


def token_text(token: str) -> str:
    """Lo que se escribe en ``sdk_token``. ``OSError`` si no se puede cifrar: en claro no se escribe."""
    return PREFIX + protect(token) + "\n"


def _patiently(work):
    """Hace algo con un archivo; si otro programa lo tiene cogido, espera un momento antes de rendirse."""
    for _ in range(_TRIES - 1):
        try:
            return work()
        except PermissionError:
            time.sleep(_WAIT_S)
    return work()


def _stamp(path: Path) -> tuple:
    try:
        found = path.stat()
    except OSError:
        return ()
    return (found.st_mtime_ns, found.st_size)


def state(config, directory: Path | None = None) -> str:
    """``PLAIN`` si algo está guardado sin cifrar, ``WAITING`` si hay claves que solo están en la memoria,
    ``UNREADABLE`` si un archivo no se deja leer y no se sabe."""
    directory = directory or config.state_dir()
    with _lock:
        if str(directory / config.PAIRING_FILE) in _waiting:
            return WAITING
    found, unknown = [], False
    for name in (config.SDK_TOKEN_FILE, config.PAIRING_FILE):
        try:
            data = _patiently((directory / name).read_bytes)
        except FileNotFoundError:
            continue
        except OSError:
            unknown = True
            continue
        if name == config.SDK_TOKEN_FILE:
            text = data.strip()
            found.append(text.startswith(PREFIX.encode()) or not text)
            continue
        saved = _parsed(data)
        if saved is not None:       # dañado: no hay claves que leer
            found.append(not isinstance(saved, dict) or _is_sealed(saved))
    if not all(found):
        return PLAIN
    return UNREADABLE if unknown else ENCRYPTED if found else NONE


def install(config) -> None:
    """Sustituye en ``musegadget.config`` las lecturas y escrituras de credenciales."""
    plain_token, plain_load, plain_save = config.sdk_token, config.load_json, config.save_json
    plain_is, plain_end = config.pairing_is, config.end_rotation
    plain_state = config.pairing_state

    def sdk_token(directory: Path | None = None) -> str | None:
        if os.environ.get(config.SDK_TOKEN_ENV):
            return plain_token(directory)
        try:
            path = (directory or config.state_dir()) / config.SDK_TOKEN_FILE
            text = _patiently(path.read_bytes).decode("utf-8").strip()
        except (OSError, UnicodeDecodeError):
            return plain_token(directory)
        if not text.startswith(PREFIX):
            return plain_token(directory)
        try:
            token = unprotect(text[len(PREFIX):]).strip()
        except OSError:
            raise ValueError("the saved SDK token cannot be opened by this Windows account; enter it again") from None
        if not config._SDK_TOKEN.fullmatch(token):
            raise ValueError("the SDK token is not valid; copy it again from gadgets.muse.ai")
        return token

    def waiting(directory: Path | None) -> dict | None:
        """Las claves renovadas que siguen sin poder guardarse. Si el archivo cambió desde entonces, ya no valen."""
        path = (directory or config.state_dir()) / config.PAIRING_FILE
        with _lock:
            held = _waiting.get(str(path))
            if held is None:
                return None
            data, stamp = held
            if _stamp(path) != stamp:       # se vinculó otra vez o se desvinculó
                del _waiting[str(path)]
                return None
            try:
                plain_save(config.PAIRING_FILE, {FIELD: protect(json.dumps(data))}, directory)
            except OSError:
                return dict(data)
            del _waiting[str(path)]
            log.info("credentials: the renewed pairing is now saved, encrypted")
            return dict(data)

    def load_json(name: str, directory: Path | None = None) -> dict | None:
        if name != config.PAIRING_FILE:
            return plain_load(name, directory)
        held = waiting(directory)
        if held is not None:
            return held
        path = (directory or config.state_dir()) / name
        stamp = _stamp(path)
        try:
            saved = _patiently(lambda: plain_load(name, directory))
        except PermissionError:
            # Nadie lo ha cambiado desde la última vez: son las mismas claves. Si no, que se sepa que no se pudo leer.
            with _lock:
                data, seen = _known.get(str(path), ({}, ()))
            if stamp and seen == stamp == _stamp(path):
                return dict(data)
            raise
        if _is_sealed(saved):
            try:
                saved = json.loads(unprotect(saved[FIELD]))
            except (OSError, ValueError):
                log.warning("credentials: the saved pairing cannot be opened by this Windows account")
                return None
        if not isinstance(saved, dict):
            return None
        if stamp and stamp == _stamp(path):
            with _lock:
                _known[str(path)] = (dict(saved), stamp)
        return saved

    def pairing_is(owner: object) -> bool:
        """El SDK lo pregunta cada segundo, antes de cada envío y de cada comando. Si el archivo no ha cambiado desde
        que se leyó, sirve lo leído: abrirlo tanto haría que un antivirus que lo coja un momento cortara la conexión.
        Lo que sí se mira siempre es la marca de que Muse la quitó (``mark_rejected``): con ella, ya no es de nadie."""
        directory = config.state_dir()
        path = directory / config.PAIRING_FILE
        stamp = _stamp(path)
        with _lock:
            data, seen = _waiting.get(str(path)) or _known.get(str(path)) or ({}, ())
        if stamp and seen == stamp:
            mark = config._mark(directory)          # ``False``: no hay marca. ``None``: no se deja leer
            if mark is False or (mark is not None and mark != config.pairing_fingerprint(data)):
                return config.pairing_owner(data) == owner
        return plain_is(owner)

    def pairing_state(directory: Path | None = None) -> tuple:
        """Un archivo que esta cuenta de Windows no puede descifrar (otra cuenta, otro PC) es para el SDK un registro
        que «ahora no se pudo leer», y no dejaría vincular nunca más. No hay nada que esperar: cuenta como que no están."""
        found = plain_state(directory)
        if found != (config.UNCLEAR, None):
            return found
        try:
            saved = _parsed(read_pairing(config, directory or config.state_dir()) or b"")
        except OSError:
            return found
        if _is_sealed(saved):
            try:
                unprotect(saved[FIELD])
            except OSError:
                return config.INVALID, None
        return found

    def saved_record(directory: Path) -> dict | None:
        """Las claves guardadas, descifradas, para compararlas con las que se van a reemplazar: el SDK lee el archivo
        tal cual, y cifrado nunca coincide. Si no se sabe qué hay, no se reemplaza nada."""
        try:
            saved = load_json(config.PAIRING_FILE, directory)
            if saved is None:
                read_pairing(config, directory)
        except OSError:
            raise config.PairedMeanwhile() from None
        return saved

    def save_json(name: str, data: dict, directory: Path | None = None) -> None:
        if name == config._NEXT_PAIRING_FILE:
            # La vinculación nueva, antes de ocupar el sitio de la anterior: si Windows no puede cifrarla, no se escribe.
            plain_save(name, {FIELD: protect(json.dumps(data))}, directory)
            return
        if name != config.PAIRING_FILE:
            plain_save(name, data, directory)
            return
        path = (directory or config.state_dir()) / name
        with _lock:
            try:
                sealed = {FIELD: protect(json.dumps(data))}
                _patiently(lambda: plain_save(name, sealed, directory))
            except OSError as exc:      # no se puede cifrar, o no se puede escribir: sin ellas habría que vincular otra vez
                log.warning("credentials: the pairing could not be encrypted and saved (%s); kept in memory", exc.errno)
                _waiting[str(path)] = (dict(data), _stamp(path))
                return
            _waiting.pop(str(path), None)
            _known[str(path)] = (dict(data), _stamp(path))

    def end_rotation(directory: Path | None = None) -> None:
        """El SDK apunta cada renovación de claves antes de pedirla y borra el apunte cuando las nuevas están
        guardadas. Aquí «guardadas» puede ser solo en memoria (``save_json``): mientras no estén en el disco, el
        apunte se queda, porque un cierre ahora dejaría en el disco las claves de antes, ya usadas una vez."""
        if waiting(directory) is None:
            plain_end(directory)

    config.sdk_token, config.load_json, config.save_json = sdk_token, load_json, save_json
    config.pairing_is, config.end_rotation = pairing_is, end_rotation
    config.pairing_state, config._saved_record = pairing_state, saved_record


def has_pairing(config, directory: Path | None = None) -> bool:
    """Si hay una vinculación guardada. Un archivo que ahora mismo no se deja leer cuenta: existe. Una que Muse quitó
    y aún no se ha podido borrar, no."""
    found, saved = config.pairing_state(directory)
    return found in (config.VALID, config.UNCLEAR) or (found == config.INVALID and saved is not None)


def take_in(config, directory: Path, before: bytes | None) -> str:
    """Las claves que acaba de traer la vinculación: cifradas, o borradas si Windows no puede cifrar. Nunca lanza.

    ``before`` es lo que había en el archivo antes de vincular (``read_pairing``): si sigue igual no hay
    nada nuevo, y lo que ya tuviera el dueño no se borra. ``PENDING`` es que no se pudo comprobar o cambiar
    el archivo (otro programa lo tiene cogido): no es un «sí», hay que volver a llamar.
    """
    try:
        seal(config, directory)
    except Exception as exc:        # noqa: BLE001 - pase lo que pase, se mira cómo quedaron
        log.warning("credentials: could not encrypt the new pairing (%s)", type(exc).__name__)
    try:
        now = read_pairing(config, directory)
    except OSError as exc:
        log.warning("credentials: could not check the new pairing yet (%s)", type(exc).__name__)
        return PENDING
    if now is None or now == before:
        return DONE
    saved = _parsed(now)
    if isinstance(saved, dict):
        if _is_sealed(saved):
            return DONE
        try:
            protect("prueba")
            return PENDING          # Windows cifra: lo que falla es escribir el archivo
        except OSError:
            pass
    log.warning("credentials: the new pairing could not be encrypted; it is deleted")
    try:
        (directory / config.PAIRING_FILE).unlink(missing_ok=True)
    except OSError as exc:
        log.error("credentials: the new pairing is not encrypted and could not be deleted yet: %s", type(exc).__name__)
        return PENDING
    return DELETED


def keep_trying(step, waits=RETRY_WAITS, sleep=time.sleep) -> threading.Thread:
    """Llama a ``step`` en segundo plano, cada vez más espaciado, hasta que devuelva algo que no sea ``PENDING``."""
    def work() -> None:
        turn = 0
        while True:
            sleep(waits[min(turn, len(waits) - 1)])
            turn += 1
            if step() != PENDING:
                return

    thread = threading.Thread(target=work, name="musewin-credentials", daemon=True)
    thread.start()
    return thread


def seal_until_sure(config, **how) -> threading.Thread | None:
    """Al arrancar: cifra lo que siga en claro y, si no se pudo o no se sabe, lo sigue intentando."""
    def step() -> str:
        seal(config)
        return PENDING if state(config) in (PLAIN, UNREADABLE) else DONE

    return keep_trying(step, **how) if step() == PENDING else None


def read_pairing(config, directory: Path) -> bytes | None:
    """Lo que hay en el archivo; ``None`` solo si no existe. ``OSError`` si existe y no se deja leer."""
    try:
        return _patiently((directory / config.PAIRING_FILE).read_bytes)
    except FileNotFoundError:
        return None


def _parsed(data: bytes) -> object:
    try:
        return json.loads(data)
    except ValueError:          # también si no es UTF-8
        return None


def _is_sealed(saved: object) -> bool:
    return isinstance(saved, dict) and isinstance(saved.get(FIELD), str)


def _replace(path: Path, text: str) -> None:
    partial = path.with_name(path.name + ".new")
    partial.write_text(text, encoding="utf-8")
    try:
        _patiently(lambda: os.replace(partial, path))
    except OSError:
        with contextlib.suppress(OSError):
            partial.unlink()
        raise


def _seal_token(config, directory: Path) -> bool:
    path = directory / config.SDK_TOKEN_FILE
    text = _patiently(path.read_bytes).decode("utf-8").strip()
    if not config._SDK_TOKEN.fullmatch(text):
        return False
    sealed = token_text(text)
    if unprotect(sealed[len(PREFIX):].strip()) != text:
        return False
    _replace(path, sealed)
    return True


def _seal_pairing(config, directory: Path) -> bool:
    path = directory / config.PAIRING_FILE
    with _lock:
        if str(path) in _waiting:       # hay unas más nuevas en la memoria: son esas las que se guardan
            config.load_json(config.PAIRING_FILE, directory)
            return _is_sealed(_parsed(_patiently(path.read_bytes)))
        saved = _parsed(_patiently(path.read_bytes))
        if not isinstance(saved, dict) or FIELD in saved:
            return False
        plain = json.dumps(saved)
        sealed = protect(plain)
        if unprotect(sealed) != plain:
            return False
        _replace(path, json.dumps({FIELD: sealed}, indent=2))
    return True


def seal(config, directory: Path | None = None) -> list[str]:
    """Cifra lo que siga en claro. Devuelve qué archivos cambió. Que no pueda con uno no le quita el turno al otro."""
    directory = directory or config.state_dir()
    done: list[str] = []
    if not directory.is_dir():
        return done
    try:
        with config.owner_lock(directory):      # el servicio guarda aquí las claves cuando rotan
            for name, work in ((config.SDK_TOKEN_FILE, _seal_token), (config.PAIRING_FILE, _seal_pairing)):
                try:
                    if work(config, directory):
                        done.append(name)
                except FileNotFoundError:
                    pass
                except (OSError, ValueError) as exc:
                    log.warning("credentials: could not encrypt %s: %s", name, type(exc).__name__)
    except OSError as exc:
        log.warning("credentials: could not encrypt what was saved: %s", type(exc).__name__)
    if done:
        log.info("credentials: now encrypted with Windows: %s", ", ".join(done))
    return done
