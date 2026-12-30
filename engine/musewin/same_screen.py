"""Para qué pantalla vale un «sí» a ``screen.input``.

El dueño contesta en el chat y Muse repite la orden. Entre medias, Muse a veces vuelve a leer la ventana. Hasta la
0.1.157 el «sí» iba atado a aquella lectura, y releer lo gastaba aunque no hubiera cambiado nada: se preguntaba dos
veces lo mismo (visto con un Muse de verdad el 2026-12-30). Ahora va atado a lo que se leyó. Sigue valiendo si:

- la orden es la misma, hasta el último carácter;
- la ventana es la misma y con el mismo título: otro chat u otra pestaña suelen cambiarlo;
- cada control que señala es el mismo, con su mismo nombre, valor, tamaño y sitio, aunque en la lectura nueva le haya
  tocado otro número;
- y entre medias Muse no hizo nada más en el PC, solo mirar (``moved``): así un «sí» para un chat no acaba en otro
  al que Muse se cambió.

Cuando lo que se pulsa no dice por sí solo qué hace, tiene que ser igual la ventana entera, control a control: una
tecla o un texto sin haber pulsado antes dónde, un «Aceptar» (depende del aviso que tenga al lado) o algo sin nombre.
Con coordenadas de una foto no hay controles que comparar: vale para esa foto y ninguna otra, como antes.
"""

from __future__ import annotations

import threading

from musewin import desktop_input, press_brake

# Lo que solo mira. Todo lo demás, también las herramientas de los servidores MCP, pudo cambiar lo que hay en la pantalla.
LOOKS = frozenset({"screen.read", "screen.windows", "screen.capture", "device.help", "device.health", "device.presence",
                   "file.read", "file.text", "file.glob", "file.grep", "file.view", "file.doc", "routine.list"})

_WAITS = ("wait", desktop_input.WAIT_FOR)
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


def _without_numbers(params: dict) -> dict:
    steps = [{key: value for key, value in step.items() if key not in ("element", "to_element")}
             if isinstance(step, dict) else step for step in params["steps"]]
    return {**params, "steps": steps}


def approved(params: dict) -> tuple[dict, object]:
    """La orden y la pantalla para las que vale el «sí», para la huella de la petición (``approvals.exact_of``)."""
    view = desktop_input.current_view()
    if view is None:
        return params, None
    only_this = [view.handle, view.taken]
    try:
        steps = desktop_input.parse(params.get("steps"))
    except desktop_input.InputError:
        return params, only_this
    if view.elements is None or any(step.x is not None or step.to_x is not None for step in steps):
        return params, only_this
    pointed, whole, placed = [], False, False
    for step in steps:
        numbers = [number for number in (step.element, step.to_element) if number is not None]
        marks = [view.elements.get(number) for number in numbers]
        if None in marks:
            return params, only_this
        pointed.append([list(mark) for mark in marks])
        if marks or (step.name and step.do not in _WAITS):
            named = [(mark.name, mark.kind) for mark in marks] or [(step.name, step.kind or "Button")]
            whole = whole or not all(_speaks(*one) for one in named)
            placed = True
        elif step.do not in _WAITS:
            whole = whole or not placed         # va a donde esté el cursor, que nadie ha puesto aquí
    everything = [sorted(list(mark) for mark in view.elements.values()), view.text_digest.hex()] if whole else None
    with _lock:
        moves = _moves
    return _without_numbers(params), [view.handle, view.pid, view.title, moves, pointed, everything]
