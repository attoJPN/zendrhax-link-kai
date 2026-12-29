"""Acciones sobre controles ya leídos y seguimiento local del efecto de los pasos."""

from __future__ import annotations

import base64
import hashlib
import os
import time

from musewin import desktop_input as di, screen, screen_text

TASK_SECONDS = 180
TASK_STEPS = 10


def target(step: di.Step, window, desktop):
    view = di.current_view()
    if not view or not view.pid or not view.elements or step.element not in view.elements:
        raise di.InputError("Direct actions require a numbered control from a recent screen.read.")
    if time.monotonic() - view.taken > di.MAX_VIEW_AGE_S:
        raise di.InputError("Read the window again before using a direct action.")
    info = desktop.info(view.handle)
    di._guard(info, 1)
    if (not info.process or info.pid != view.pid or info.title != view.title
            or desktop.minimized(view.handle) or (window and desktop.find(window) != view.handle)):
        raise di.InputError("The target window changed. Use screen.read again.")
    mark = view.elements[step.element]
    if not mark.identity or "p" in mark.marks or "d" in mark.marks:
        raise di.InputError("This control cannot be operated directly.")
    return info, mark


def task_scope(params, desktop):
    steps = di.parse(params.get("steps"))
    task = params.get("task")
    if not task or steps[0].do not in di.DIRECT:
        return None
    if not isinstance(task, str) or not task.strip() or len(task) > 100 or not task.isprintable():
        raise di.InputError("task must be a short single-line description (up to 100 characters)")
    info, mark = target(steps[0], di.window_of(params), desktop)
    # El nombre de la tarea por sí solo nunca concede permiso. «Activar» (un botón: Enviar, Eliminar...)
    # no tiene vuelta atrás, y una casilla puede ser «Compartir con todos»: el permiso vale solo para ese mismo
    # control. Elegir, desplegar o contraer: para cualquier control de la ventana.
    return info, task, steps[0].do, mark.identity if steps[0].do in ("invoke", "toggle") else ""


def _owner_lets(still) -> None:
    """La pausa, o el permiso de ratón y teclado retirado desde que esto empezó: no se hace."""
    if di.halted():
        raise di.Stopped("the owner paused Zendrhax Link, so nothing was done")
    if still is not None and not still():
        raise di.Stopped("the owner no longer lets you use the mouse and keyboard the way they did when this began, "
                         "so nothing was done")


def run_direct(step, window, desktop, run, still=None):
    """``still``: deja de ser cierto si el dueño retiró el permiso con el que esto empezó. Se mira al empezar, tras
    preparar y justo antes de mandar la acción: es la misma regla que en ``desktop_input.perform``."""
    _owner_lets(still)
    info, mark = target(step, window, desktop)
    di._aim(info, 1)
    if desktop.escape_held():
        raise di.Stopped("the owner is holding Esc")
    with screen._RealPixels():      # el ratón del dueño no se mueve; el cursor de Muse sí va hasta el control
        left, top = desktop.origin(info.handle)
    spot = (left + mark.x, top + mark.y)
    di._tell(spot)
    signature = "\t".join((mark.identity, mark.kind, mark.name, mark.value, mark.marks.replace("f", "")))
    command = screen_text._command("-Handles", str(info.handle), "-TargetPid", str(info.pid), "-Act", step.do)
    _owner_lets(still)      # lo último antes de tocar el control
    data, _, code, late = run(command, os.environ.get("SystemRoot", r"C:\Windows"), 10,
                              stdin=base64.b64encode(signature.encode()) + b"\n")
    state = data.strip()
    if late or code or state not in (b"sent", b"changed", b"unsupported", b"cancelled"):
        raise di.InputError("Direct action outcome unknown. Inspect the window. Do not retry automatically.")
    if state == b"cancelled":
        raise di.Stopped("the owner cancelled")
    if state == b"unsupported":
        raise di.InputError("Control does not support this operation. No click was sent.")
    if state == b"changed":
        raise di.InputError("Control changed. Nothing sent. Read the window again.")
    di._tell(spot, press=True)
    return info, mark


def verify(step, mark, reading):
    # La llamada a Invoke no constituye prueba de que la tarea haya terminado.
    node = next((el for el in reading.elements if el.identity == mark.identity and
                 el.name == mark.name and el.kind == mark.kind), None)
    if node is None or step.do == "invoke":
        return "control_changed" if node is None else "sent_unconfirmed"
    flag = {"toggle": "c", "select": "s", "expand": "x", "collapse": "x"}[step.do]
    expected = "c" not in mark.marks if step.do == "toggle" else step.do != "collapse"
    return "verified" if (flag in node.marks) == expected else "state_not_confirmed"


def fingerprint():
    view = di.current_view()
    if not view:
        return None
    if view.image_digest:
        return view.handle, view.image_digest
    if not view.elements:
        return None
    # No conservar contenido de campos ni pulsaciones en el historial de intentos.
    return view.handle, hashlib.sha256(repr((view.pid, view.title, view.elements, view.text_digest)).encode()).digest()


class Progress:
    """Frena reintentos consecutivos de la misma petición si la lectura no cambia."""

    def __init__(self):
        self.key = None
        self.count = 0
        self.until = 0.0

    def check(self, steps, window):
        before = fingerprint()
        if not before or all(step.do in ("wait", "move") for step in steps):
            self.key = None
            return None
        key = hashlib.sha256(repr((before, window, steps)).encode()).digest()
        if self.key != key or time.monotonic() >= self.until:
            self.key, self.count = key, 0
        if self.count >= 3:
            raise di.InputError("Stopped a repeated action with no observed change. Do not retry. Ask the owner.")
        return before

    def record(self, before):
        after = fingerprint()
        if before and before == after:
            self.count += 1
            self.until = time.monotonic() + 45
            return "unchanged"
        self.key = None
        return "changed" if before and after else "unconfirmed"
