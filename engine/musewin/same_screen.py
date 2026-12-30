"""Qué se aprueba con un «sí» a ``screen.input``: lo que se va a hacer, no cómo lo escribió Muse.

El dueño contesta en el chat y Muse repite la orden, casi nunca con las mismas letras: vuelve a leer la ventana y a los
controles les tocan otros números, o señala por el nombre lo que antes señaló con un número. Hasta la 0.1.159 el «sí» iba
atado al texto de la orden, y cada una de esas diferencias gastaba uno y se volvía a preguntar lo mismo (visto con un Muse
de verdad el 2026-12-30). Ahora la orden se reduce a su sentido (``approved``) y esa es su huella:

- cada paso, a lo que hace y sobre qué control, por su nombre y su tipo si en la ventana no hay otro igual; si lo hay, o si
  el nombre no dice qué hace («Aceptar», un dibujo), por todo lo que se sabe de él, sitio incluido;
- la ventana, que es la misma si lo es su título, se nombre o no en la orden;
- y lo que cambia lo que pasa: el texto, las teclas, lo que se espera, en qué orden. Las pausas no cuentan.

Entre medias Muse no puede haber hecho nada más en el PC, solo mirar (``moved``): así un «sí» para un chat no acaba en otro
al que Muse se cambió.

Cuando lo que se pulsa no dice por sí solo qué hace, tiene que ser igual la ventana entera, control a control: una tecla o un
texto sin haber pulsado antes dónde, un «Aceptar» o algo sin nombre. Con coordenadas de una foto no hay controles que
comparar: vale para esa foto y ninguna otra.
"""

from __future__ import annotations

import threading

from musewin import desktop_input, press_brake

# Lo que solo mira. Todo lo demás, también las herramientas de los servidores MCP, pudo cambiar lo que hay en la pantalla.
LOOKS = frozenset({"screen.read", "screen.windows", "screen.capture", "device.help", "device.health", "device.presence",
                   "file.read", "file.text", "file.glob", "file.grep", "file.view", "file.doc", "routine.list"})

_lock = threading.Lock()
_moves = 0


def moved(name: str) -> None:
    """Se ha ejecutado eso: si no es de solo mirar, lo que se leyó antes ya no cuenta como lo de ahora."""
    global _moves
    if name not in LOOKS:
        with _lock:
            _moves += 1


def _speaks(name: str, kind: str) -> bool:
    """Con el nombre basta para saber qué se pulsa."""
    return bool(name.strip()) and kind in press_brake.CERTAIN and not press_brake.neutral(name)


def _control(mark: desktop_input.Mark) -> tuple[list, bool]:
    """Un control, y si con eso basta para saber cuál es y qué hace."""
    if mark.only and _speaks(mark.name, mark.kind):
        return ["named", mark.kind.casefold(), " ".join(mark.name.split()).casefold()], True
    return ["this", list(mark)], False


def _targets(step: desktop_input.Step, view: desktop_input.View | None) -> tuple[list, bool] | None:
    """Los controles que señala un paso. None si nombra un número que no está en lo último que leyó Muse."""
    marks = view.elements if view is not None and view.elements else {}
    if step.element is not None or step.to_element is not None:
        found = [marks.get(number) for number in (step.element, step.to_element) if number is not None]
        if None in found:
            return None
        told = [_control(mark) for mark in found]
        return [control for control, _ in told], all(clear for _, clear in told)
    if not step.name:
        return [], True
    named = [mark for mark in marks.values() if desktop_input._same(mark.name, step.name) and "d" not in mark.marks
             and step.kind.casefold() in ("", mark.kind.casefold())]
    if len(named) == 1:
        control, clear = _control(named[0])
        return [control], clear
    # No está en lo último leído, o hay varios: vale lo que Muse escribió, que es lo que se buscará.
    return [["named", step.kind.casefold(), " ".join(step.name.split()).casefold()]], _speaks(step.name, step.kind or "Button")


def _window(params: dict, view: desktop_input.View | None) -> object:
    """La ventana a la que va: la que Muse leyó, la nombre o no, o la que nombra."""
    told = params.get("window")
    if not isinstance(told, str) or not told.strip():
        return ""
    return "" if view is not None and view.handle and told.strip().casefold() in view.title.casefold() else told.strip().casefold()


def approved(params: dict) -> tuple[dict, object]:
    """La orden, por su sentido, y la pantalla para las que vale el «sí» (para la huella: ``approvals.exact_of``)."""
    view = desktop_input.current_view()
    only_this = [view.handle, view.taken] if view is not None else None
    try:
        steps = desktop_input.parse(params.get("steps"))
    except desktop_input.InputError:
        return params, only_this
    if any(step.x is not None or step.to_x is not None for step in steps):
        return params, only_this
    meant, whole, placed = [], False, False
    for step in steps:
        if step.do == "wait":
            continue
        found = _targets(step, view)
        if found is None:
            return params, only_this
        controls, clear = found
        if step.do != desktop_input.WAIT_FOR:
            whole = whole or not (clear and (controls or placed))   # sin control, va a donde esté el cursor
            placed = placed or bool(controls)
        meant.append(["click" if step.do == "invoke" else step.do, controls, step.text, list(step.keys), step.amount,
                      step.seconds if step.do == desktop_input.WAIT_FOR else 0, step.gone, step.until, step.times])
    order = {"steps": meant, "window": _window(params, view), "stop_if": params.get("stop_if"), "task": params.get("task")}
    if view is None:
        return order, None
    everything = ([sorted(list(mark) for mark in (view.elements or {}).values()), view.text_digest.hex()]
                  if whole and view.elements else only_this if whole else None)
    with _lock:
        moves = _moves
    return order, [view.handle, view.pid, view.title, moves, everything]
