"""El freno de los botones: lo que borra, envía o compra se pregunta antes de pulsarlo.

``brake`` lee comandos; esto lee lo que pone en el botón que Muse va a pulsar, en un programa, una página o
un juego. Si el ratón y el teclado están en «sin preguntar», ese clic se le pregunta al dueño igual. Tiene su
propio interruptor (``SWITCH``), encendido de fábrica.

El nombre sale de la última lectura o, si Muse señala por píxeles, de mirar qué hay debajo justo antes de
pulsar: el control que haya o, si está dibujado, el texto reconocido en ese sitio.

**Es un freno, no un muro.** Solo entiende texto en español o inglés: un icono de papelera sin nombre, otro
idioma, un atajo de teclado o un Intro que envía un mensaje pasan sin que esto los vea.
"""

from __future__ import annotations

import re
import time
import unicodedata
from difflib import SequenceMatcher

SWITCH = "screen.brake"

# Los motivos. El texto que ve el dueño está en ``approvals`` (uno por motivo).
ERASE, SEND, BUY = "press_erase", "press_send", "press_buy"

HOLD_S = 600.0          # lo que se recuerda qué ponía en un punto, mientras el dueño contesta
NEAR_PX = 12            # señalar otra vez el mismo botón
MAX_LABEL = 60          # más largo no es el nombre de un botón: es un texto que lo menciona
MAX_WORDS = 8
MAX_LONG, MAX_LONG_WORDS = 160, 26      # un botón de verdad puede llevar dentro también su explicación
ROW_HEIGHTS = 18        # en una fila ancha de un menú dibujado se pulsa lejos del texto: hasta tantas veces su altura

# Lo que se pulsa para que pase algo. Una casilla, una pestaña o una fila de una lista no lo son.
BUTTONS = frozenset({"Button", "SplitButton", "MenuItem"})
PRESSED = frozenset({"Button", "SplitButton", "Hyperlink", "MenuItem", "Text", "Image", "Custom", "Group"})
# Con uno de estos debajo ya se sabe qué se pulsa: no hace falta reconocer texto.
CERTAIN = frozenset({"Button", "SplitButton", "Hyperlink", "MenuItem", "CheckBox", "RadioButton", "TabItem", "ListItem",
                     "TreeItem", "DataItem", "Edit", "ComboBox", "Slider", "Spinner", "ScrollBar", "Thumb", "Text"})

# Se compara en minúsculas y sin tildes, y siempre desde el principio: «Cómo borrar un archivo» no es un botón de borrar.
_BEFORE = re.compile(
    r"(?:(?:si|yes|ok|okay|vale|confirm(?:ar?|o)?|aceptar|accept|agree|guardar|save|quiero|permanently|definitivamente"
    r"|forzar|force|y|and|to|i want to)\b[\s,.:;!/&-]*)*")
_HARMLESS = re.compile(
    r"(?:borrar|eliminar|delete|clear|reset|restablecer)\s+(?:(?:el|la|los|las|the|all|todos los)\s+)?"
    r"(?:filtros?|busqueda|formato|seleccion|zoom|vista|filters?|search|formatting|selection|view)\b"
    r"|send (?:to back|backwards?)\b|enviar (?:al fondo|atras|hacia atras)\b")
_RISKS = (
    (ERASE, re.compile(
        r"(?:borra(?:r|lo|la)?|elimina(?:r|lo|la)?|suprimir|vaciar|descartar|desinstalar|formatear|sobrescribir|resetear"
        r"|restablecer|reiniciar (?:la |el |todo|partida|juego|progreso|nivel)\w*"
        r"|quitar todo|(?:empezar|comenzar|volver a empezar|iniciar) (?:todo )?(?:de|desde) (?:cero|nuevo)|volver a empezar"
        r"|nueva partida|partida nueva|cerrar (?:la |mi )?cuenta|dar(?:me|se)? de baja"
        r"|factory reset|delete|erase|discard|uninstall|overwrite|wipe|reset|format (?:disk|drive)|empty (?:the )?(?:trash|bin|recycle)"
        r"|clear (?:all|everything|history|data|browsing|storage)|remove (?:all|everything|account|permanently)"
        r"|start (?:over|again|from scratch)|restart (?:game|level|progress)|new game|(?:close|deactivate) (?:my |your )?account"
        r"|replace the files?)\b")),
    (BUY, re.compile(
        r"(?:comprar?|pagar|adquirir|donar|transferir|(?:realizar|hacer|tramitar|finalizar) (?:el |la |mi )?(?:pedido|pago|compra)"
        r"|buy|purchase|pay|donate|transfer|check ?out|place (?:your |my |the )?order|complete (?:your |my |the )?(?:order|purchase)"
        r"|start (?:your |my )?(?:free )?trial|iniciar (?:la )?prueba)\b")),
    (SEND, re.compile(
        r"(?:envia(?:r|lo|la)?|mandar|publicar?|postear|twittear|tuitear"
        r"|send|submit|publish|tweet|post(?= now| comment| reply| it| to |$)|go live)\b")),
)
# «Confirmar pedido», «Confirm purchase»: el verbo no dice nada, lo dice lo que va detrás.
_CONFIRMS = re.compile(r"(?:confirm(?:ar?)?|aceptar|accept) (?:(?:el|la|mi|tu|su|your|my|the) )?"
                       r"(?:(compra|pago|pedido|purchase|payment|order)|(envio|publicacion)|(borrado|eliminacion|deletion))\b")
# «Aceptar», «Sí», «OK»: lo que hacen lo dice el aviso que tienen encima.
_YES = re.compile(r"(?:si|yes|ok|okay|vale|aceptar|accept|confirm(?:ar?)?|continuar|continue|seguir|proceed|de acuerdo)"
                  r"(?: (?:y )?(?:continuar|continue|todo|anyway|de todos modos|estoy seguro|i'?m sure))?")
_WARNS = re.compile(
    r"se (?:borrara|eliminara|perdera|vaciara|sobrescribira)n?\b|(?:quedara|sera)n? (?:borrad|eliminad)\w+"
    r"|no se (?:puede|podra) (?:deshacer|recuperar)|perderas\b|vas a (?:borrar|eliminar|perder)"
    r"|\bpara siempre\b|\bforever\b|permanente(?:mente)?\b|\bpermanently\b|definitivamente"
    r"|\b(?:empezar|comenzar) (?:con|de nuevo|otra)\b[^?.]{0,60}\?|\bstart (?:with a new|again)\b[^?.]{0,60}\?"
    r"|seguro (?:de |que )?(?:que )?(?:quieres|deseas|desea) (?:borrar|eliminar|empezar|reiniciar|descartar|salir sin guardar)"
    r"|\b(?:borrar|eliminar|descartar|vaciar|empezar de cero|reiniciar)\b[^?.]{0,80}\?|empiezas de cero"
    r"|(?:can ?not|can'?t) be (?:undone|recovered)|will be (?:permanently )?(?:deleted|erased|lost|removed|overwritten)"
    r"|you will lose|you are about to (?:delete|erase)"
    r"|sure (?:that )?you want to (?:delete|erase|discard|reset|start|restart|remove)"
    r"|\b(?:delete|erase|discard|start over|reset)\b[^?.]{0,60}\?")


def plain(text: str) -> str:
    """En minúsculas, sin tildes, sin atajos (``&Borrar``) ni iconos delante."""
    bare = "".join(c for c in unicodedata.normalize("NFD", (text or "").replace("&", "").lower())
                   if not unicodedata.combining(c))
    return re.sub(r"^[^a-z0-9¿]+", "", " ".join(bare.split()))


# Las palabras que se buscan en un texto reconocido, que puede salir partido o con una letra rara («Ace ptar»,
# «&mpezar»). Solo las que deciden algo: lo demás se deja como se leyó.
_SPELLED = tuple(sorted((
    "aceptar", "continuar", "confirmar", "accept", "continue", "confirm", "borrar", "eliminar", "descartar", "vaciar",
    "desinstalar", "empezar de nuevo", "empezar de cero", "volver a empezar", "nueva partida", "reiniciar partida",
    "reiniciar juego", "restablecer", "formatear", "comprar", "pagar", "finalizar compra", "realizar pedido", "enviar",
    "publicar", "delete", "erase", "discard", "uninstall", "overwrite", "reset", "start over", "new game", "restart game",
    "clear all", "purchase", "checkout", "place order", "donate", "submit", "publish"), key=len, reverse=True))


def reread(text: str) -> str:
    """Un texto reconocido, con la palabra que importa bien escrita si se ve cuál es. Si no, tal cual."""
    bare = "".join(c for c in unicodedata.normalize("NFD", (text or "").lower()) if not unicodedata.combining(c))
    words = bare.lstrip("¿¡\"'([ ").split()
    # Un icono delante del texto se reconoce a veces como una letra o un símbolo suelto.
    for start in range(2 if len(words) > 1 and len(words[0]) <= 2 else 1):
        rest = " ".join(words[start:])
        cells = [(c if c.isalpha() else "o" if c in "06" else None, i) for i, c in enumerate(rest) if c != " "]
        for phrase in _SPELLED:
            wanted = phrase.replace(" ", "")
            if len(cells) < len(wanted):
                continue
            pairs = list(zip(cells, wanted))
            odd = sum(1 for (c, _), w in pairs if c is None)
            end = pairs[-1][0][1] + 1
            if (odd <= len(wanted) // 6 and all(c is None or c == w for (c, _), w in pairs)
                    and not rest[end:end + 1].isalnum()):
                # Bien leído, se deja como está: es lo que se le enseña al dueño.
                fine = plain(text).startswith(phrase)
                return text if fine else (phrase + " " + rest[end:].strip()).strip().capitalize()
    return text


def reason(label: str, around: str = "", button: bool = False) -> str | None:
    """Por qué hay que preguntar antes de pulsar algo que se llama así; None si no hace falta.

    ``around`` es lo que se lee alrededor: solo cuenta si el botón dice «Aceptar» o algo igual de neutro.
    ``button``: se sabe que es un botón, así que un nombre largo no es un texto cualquiera que lo menciona.
    """
    name = plain(label)
    if not name or len(name) > (MAX_LONG if button else MAX_LABEL) or len(name.split()) > (
            MAX_LONG_WORDS if button else MAX_WORDS):
        return None
    confirms = _CONFIRMS.match(name)
    if confirms:
        return BUY if confirms[1] else SEND if confirms[2] else ERASE
    verb = name[_BEFORE.match(name).end():]
    if _HARMLESS.match(verb):
        return None
    for why, words in _RISKS:
        if words.match(verb):
            return why
    return ERASE if neutral(label) and _WARNS.search(plain(around)) else None


_MESSAGE = re.compile(r"(?:envia(?:r|lo)?|mandar|send|submit)(?: (?:el |un |tu |a |the |your )?(?:mensaje|message|prompt|chat))?"
                      r"(?: ?\(?(?:enter|intro|return|ctrl ?\+ ?enter|ctrl ?\+ ?intro)\)?)?")


def message(label: str) -> bool:
    """El botón de mandar lo escrito en un chat. «Enviar correo», «Publicar» o «Compartir» no lo son."""
    return _MESSAGE.fullmatch(plain(label).rstrip(" .!>")) is not None


def neutral(label: str) -> bool:
    return _YES.fullmatch(plain(label).rstrip(" .!>")) is not None


def named(seen) -> tuple[str, bool]:
    """Cómo se llama lo que hay bajo un punto (de dentro afuera) y si con eso ya se sabe qué se pulsa."""
    first = ""
    for element in list(seen or [])[:4]:
        if element.kind in ("Window", "Document", "Pane", "TitleBar"):
            break
        if not element.name:
            if element.kind in CERTAIN and element.kind not in ("Text", "Button", "Hyperlink", "MenuItem"):
                return first, True          # una casilla o un campo sin nombre: no es un botón dibujado
            continue
        if element.kind in PRESSED and reason(element.name, button=element.kind in BUTTONS):
            return element.name, True
        first = first or (element.name if element.kind in PRESSED else "")
        if element.kind in CERTAIN and element.kind != "Text":
            return first, True
    # Un texto o un dibujo sueltos no dicen qué se pulsa: en una fila con título y explicación es solo una parte.
    return first, False


def near(lines, x: float, y: float) -> list[str]:
    """Los textos reconocidos del botón que hay en ese punto, el más cercano primero.

    ``lines``: (texto, izquierda, arriba, ancho, alto). Con el más cercano van los que tiene pegados encima y
    debajo con el mismo margen: en una fila de menú, el título y su explicación son un solo botón.
    """
    best, gap = None, None
    for wide in (False, True):      # primero lo que está al lado; si no hay nada, lo que haya en la misma fila
        for line in lines:
            _, left, top, width, height = line
            across = max(left - x, 0, x - left - width)
            down = max(top - y, 0, y - top - height)
            # Un botón dibujado es más grande que su texto, más a los lados que por arriba.
            if across <= (ROW_HEIGHTS * height if wide else max(2.5 * height, 24)) and down <= max(1.2 * height, 12):
                away = across + 2 * down
                if gap is None or away < gap:
                    best, gap = line, away
        if best is not None:
            break
    if best is None:
        return []
    block, grown = [best], True
    while grown:
        grown = False
        for line in lines:
            if line not in block and any(_stacked(line, other) for other in block):
                block.append(line)
                grown = True
    return [line[0] for line in block]


def _stacked(one, other) -> bool:
    """Si dos líneas son el mismo bloque: una justo debajo de la otra y alineadas a la izquierda."""
    (_, left, top, _, height), (_, left2, top2, _, height2) = one, other
    tall = max(height, height2)
    space = max(top, top2) - (top + height if top < top2 else top2 + height2)
    return abs(left - left2) <= max(0.5 * tall, 4) and -0.5 * tall <= space <= 0.8 * tall


def same(one: tuple[str, str], other: tuple[str, str]) -> bool:
    """Si es el mismo botón: reconocido dos veces, el texto puede salir con una letra cambiada."""
    a, b = plain(one[1]), plain(other[1])
    return one[0] == other[0] and (a == b or SequenceMatcher(None, a, b).ratio() >= 0.8)


_held: list[tuple[int, float, float, tuple[str, str], float]] = []      # ventana, x, y, (motivo, nombre), cuándo


def _spot(view, step) -> tuple[float, float] | None:
    """Dónde apunta un paso, en píxeles de la ventana."""
    if step.element is not None:
        mark = (view.elements or {}).get(step.element)
        return (mark.x, mark.y) if mark else None
    return None if step.x is None else (step.x / (view.scale or 1), step.y / (view.scale or 1))


def hold(view, step, found: tuple[str, str]) -> None:
    """Se miró justo antes de pulsar y era de los que se preguntan: se recuerda para cuando se pida otra vez."""
    spot = _spot(view, step)
    if spot is not None:
        now = time.monotonic()
        _held[:] = [item for item in _held if now - item[4] < HOLD_S][-20:]
        _held.append((view.handle, *spot, found, now))


def forget() -> None:
    _held.clear()


def of_steps(steps, view) -> list[tuple[str, str] | None]:
    """Por cada paso, el motivo y el nombre de lo que pulsaría, si se sabe antes de tocar nada."""
    marks = (view.elements or {}) if view is not None else {}
    around = " ".join(mark.name for mark in marks.values() if mark.name)
    found: list[tuple[str, str] | None] = []
    pressed = False
    for step in steps:
        hit = None
        if step.do in ("click", "double_click") and getattr(step, "name", ""):
            # Señala por el nombre, que aún no se ha visto: se juzga el nombre, y al pulsar se mira lo de alrededor.
            why = reason(step.name, "", not step.kind or step.kind in BUTTONS) if (
                not step.kind or step.kind in PRESSED) else None
            hit = (why, step.name) if why else None
        elif step.do in ("click", "double_click", "invoke") and view is not None:
            mark = marks.get(step.element) if step.element is not None else None
            why = reason(mark.name, around, mark.kind in BUTTONS) if mark and mark.kind in PRESSED else None
            hit = (why, mark.name) if why else _remembered(view, step)
        elif step.do == "key":
            if step.keys[-1:] in (("delete",), ("del",)) and "shift" in step.keys:
                hit = (ERASE, "Shift+Delete")
            elif step.keys in (("enter",), ("return",), ("space",)) and not pressed:
                mark = next((m for m in marks.values() if "f" in m.marks and m.kind in PRESSED), None)
                why = reason(mark.name, around, mark.kind in BUTTONS) if mark else None
                hit = (why, mark.name) if why else None
        pressed = pressed or step.do not in ("wait", "move")
        found.append(hit)
    return found


def _remembered(view, step) -> tuple[str, str] | None:
    spot, now = _spot(view, step), time.monotonic()
    if spot is None:
        return None
    for handle, x, y, found, when in reversed(_held):
        if (handle == view.handle and now - when < HOLD_S and abs(x - spot[0]) <= NEAR_PX and abs(y - spot[1]) <= NEAR_PX):
            return found
    return None
