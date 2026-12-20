"""Rutinas de pasos: varias órdenes seguidas, sin que Muse piense entre una y otra.

Una rutina de pasos es una lista corta de órdenes de las que Muse ya puede mandar (un comando, unos clics por
nombre, leer una ventana), guardada con un nombre. Muse la lanza con ``routine.run`` y el PC las ejecuta una
detrás de otra; Muse recibe al final cómo fue cada una y el resultado de la última.

Lo que una rutina NO da:

- Ningún permiso nuevo. Cada paso pasa por el mismo camino que si Muse lo mandara suelto en ese momento
  (``WindowsService._run_command``): la pausa, los permisos, las preguntas al dueño, el freno, las apps
  excluidas y las carpetas cerradas valen igual. Una rutina solo ahorra las vueltas de Muse.
- Nada que Muse pueda guardar por su cuenta. Las rutinas son del dueño y viven en la app, con su sello.
  ``routine.save`` solo PROPONE: la app enseña cada paso al dueño y es él quien la guarda, en la ventana del
  PC. Aquí no se escribe ningún archivo.
- Nada a ciegas. Los pasos de pantalla van por el nombre de lo que se pulsa y con la ventana dicha: los
  píxeles y los números de una lectura de ayer no valen hoy. Al primer paso que falla, se para.

En el registro queda el nombre de la rutina y cuántos pasos tiene, nunca lo que escriben.
"""

from __future__ import annotations

import json
import logging
import threading
import time

from musegadget.executor import error, ok

from musewin import desktop_input

log = logging.getLogger(__name__)

LIST, RUN, SAVE = "routine.list", "routine.run", "routine.save"
COMMANDS = (LIST, RUN, SAVE)
KIND = RUN                  # el interruptor del dueño: con él apagado, ni se lanzan ni se proponen
MAX_STEPS = 12
MAX_NAME_CHARS = 60         # como el nombre de cualquier rutina en la app
MAX_STEPS_BYTES = 8000      # todos los pasos de una rutina, escritos
MAX_RUN_S = 240.0           # lo más que dura una rutina entera
APP_WAIT_S = 10.0           # lo que tarda la app en decir qué rutinas hay
SAVE_WAIT_S = 120.0         # lo que tiene el dueño para leer una propuesta y contestar
# Lo que puede ir en una rutina. Fuera queda lo que el dueño contesta siempre en persona (administrador,
# apagar), lo que cambia archivos, las terminales, los servidores MCP y otra rutina.
STEP_COMMANDS = ("system.run", "screen.input", "screen.read", "screen.windows", "screen.arrange",
                 "clipboard.write", "pc.volume", "pc.brightness")
OFF = ("not run: the owner has turned step routines off on this PC (Permissions). Do the steps one by one, "
       "or ask them to turn it on.")
NO_APP = "not run: the Zendrhax Link app is not answering, and the owner's routines live there. Try again in a moment."

_STEPS_HELP = (
    "Each step is {\"command\": ..., \"params\": {...}}, with the same params that command takes on its own. "
    f"Up to {MAX_STEPS} steps. Commands allowed: {', '.join(STEP_COMMANDS)}. A screen.input step must name its "
    "`window` and point by `name` (click, double_click, right_click, move, scroll), plus type, key, wait and "
    "wait_for: no pixels and no element numbers, which belong to one reading and are wrong tomorrow. Start a "
    "program with a system.run step and follow it with a screen.input step that begins with wait_for.")

SPECS = {
    LIST: {
        "description": (
            "The owner's step routines on this PC: for each, its name and its steps. A step routine is a short "
            "list of commands this PC runs back to back, with no round trip to you in between. Call it when "
            "the owner asks for something they do often, or names a routine, before doing it step by step."),
        "required": {},
        "optional": {},
    },
    RUN: {
        "description": (
            "Runs one of the owner's step routines, by `name` (routine.list has them). This PC runs its steps "
            "in order and you get, in one answer, how each went and the last step's result (end a routine "
            "with screen.read to get what is on the window). It stops at the first step that fails and says "
            "which: then look at the screen and go on by hand, do not just run it again. A routine gives no "
            "extra permission: each step is allowed, asked or refused exactly as if you had sent it alone."),
        "required": {"name": {"type": "string", "description": "The routine's name, as routine.list gives it."}},
        "optional": {},
        # Muse corta a los 30 s si no se dice otra cosa.
        "timeout_ms": int(MAX_RUN_S + 45) * 1000,
    },
    SAVE: {
        "description": (
            "Proposes a step routine for the owner to keep. You cannot save one yourself: a window on the PC "
            "shows the owner every step and only they save it, so call it when they ask you to keep a routine, "
            "and only with steps you have just done successfully. " + _STEPS_HELP + " A name the owner already "
            "uses for a step routine replaces it, if they accept. You get `saved` true or false."),
        "required": {
            "name": {"type": "string", "description": f"Short name, up to {MAX_NAME_CHARS} characters, in the "
                     "owner's language: how they will ask for it."},
            "steps": {"type": "array", "description": _STEPS_HELP},
        },
        "optional": {},
        "timeout_ms": int(SAVE_WAIT_S + 30) * 1000,
    },
}


class Wrong(Exception):
    """Lo que no vale de una rutina, dicho para Muse."""


class Desk:
    """El mostrador de la app: el motor pregunta y espera a que conteste. Las rutinas son suyas."""

    def __init__(self, send) -> None:
        self._send = send
        self._lock = threading.Lock()
        self._next = 0
        self._waiting: dict[int, tuple[threading.Event, list[dict]]] = {}

    def ask(self, message: dict, timeout: float) -> dict | None:
        """Lo que contesta la app, o None si no contesta a tiempo."""
        with self._lock:
            self._next += 1
            number = self._next
            answered, slot = threading.Event(), []
            self._waiting[number] = (answered, slot)
        try:
            self._send({**message, "id": number})
            return slot[0] if answered.wait(timeout) and slot else None
        finally:
            with self._lock:
                self._waiting.pop(number, None)

    def take(self, message: dict) -> None:
        """Una respuesta de la app (``routines`` o ``routine_answer``). La de una pregunta que ya no espera, se tira."""
        number = message.get("id")
        with self._lock:
            waiting = self._waiting.get(number) if isinstance(number, int) and not isinstance(number, bool) else None
        if waiting is not None:
            answered, slot = waiting
            slot.append(message)
            answered.set()


def name_of(params: object) -> str:
    name = params.get("name") if isinstance(params, dict) else None
    if not isinstance(name, str) or not name.strip():
        raise Wrong("name is required: the routine's name")
    name = " ".join(name.split())
    if len(name) > MAX_NAME_CHARS:
        raise Wrong(f"name is over {MAX_NAME_CHARS} characters")
    return name


def _same(one: str, other: str) -> bool:
    return " ".join(one.split()).casefold() == " ".join(other.split()).casefold()


def checked(raw: object) -> list[dict]:
    """Los pasos de una rutina, comprobados: al proponerla y otra vez al lanzarla. ``Wrong`` dice qué no vale."""
    if not isinstance(raw, list) or not raw:
        raise Wrong("steps is required: a list such as "
                    '[{"command": "system.run", "params": {"command": "Start-Process notepad"}}]')
    if len(raw) > MAX_STEPS:
        raise Wrong(f"at most {MAX_STEPS} steps in a routine")
    steps = []
    for index, item in enumerate(raw, 1):
        if not isinstance(item, dict) or set(item) - {"command", "params"}:
            raise Wrong(f"step {index}: a step is an object with command and params, nothing else")
        command, params = item.get("command"), item.get("params", {})
        if command not in STEP_COMMANDS:
            raise Wrong(f"step {index}: command must be one of {', '.join(STEP_COMMANDS)}")
        if not isinstance(params, dict) or any(not isinstance(key, str) for key in params):
            raise Wrong(f"step {index}: params must be an object")
        if "task" in params or "timeout_ms" in params:
            raise Wrong(f"step {index}: `task` and `timeout_ms` do not go in a routine")
        if command == "system.run":
            if not isinstance(params.get("command"), str) or not params["command"].strip():
                raise Wrong(f"step {index}: system.run needs its command")
        elif command == "screen.input":
            _checked_input(params, index)
        steps.append({"command": command, "params": params})
    try:
        written = json.dumps(steps, ensure_ascii=False)
    except (TypeError, ValueError):
        raise Wrong("steps must be plain JSON") from None
    if len(written.encode("utf-8")) > MAX_STEPS_BYTES:
        raise Wrong(f"the steps are over {MAX_STEPS_BYTES} bytes written out; make the routine shorter")
    return json.loads(written)      # una copia: lo que se ejecute no cambia aunque cambie lo que llegó


def _checked_input(params: dict, index: int) -> None:
    """Un paso de pantalla de una rutina: con su ventana, y todo lo que señala, por su nombre."""
    try:
        window = desktop_input.window_of(params)
        parsed = desktop_input.parse(params.get("steps"))
        desktop_input.stops_of(params)
    except desktop_input.InputError as exc:
        raise Wrong(f"step {index} (screen.input): {exc}") from None
    if window is None:
        raise Wrong(f"step {index} (screen.input): `window` is required in a routine, so nothing is typed into "
                    "whatever happens to be in front")
    for step in parsed:
        if step.do in desktop_input.DIRECT or step.do == "drag" or (
                step.do in desktop_input.POINTER_STEPS and not step.name):
            raise Wrong(f"step {index} (screen.input): in a routine, point by `name`; pixels, element numbers, "
                        "drags and direct actions belong to one reading of the window")


def told(steps: list[dict]) -> list[dict]:
    """Los pasos de una rutina tal como se le cuentan a Muse: enteros, son los que el dueño guardó."""
    return [{"command": step["command"], "params": step["params"]} for step in steps]


def _saved(desk: Desk | None) -> list[dict] | None:
    """Las rutinas de pasos del dueño, pedidas a la app. None si la app no contesta."""
    if desk is None:
        return None
    answer = desk.ask({"event": "routines_wanted"}, APP_WAIT_S)
    found = answer.get("routines") if isinstance(answer, dict) else None
    if not isinstance(found, list):
        return None
    return [one for one in found if isinstance(one, dict) and isinstance(one.get("name"), str)]


def listing(desk: Desk | None) -> dict:
    saved = _saved(desk)
    if saved is None:
        return error(NO_APP)
    routines = []
    for one in saved:
        try:
            routines.append({"name": one["name"], "steps": told(checked(one.get("steps")))})
        except Wrong:
            continue        # una que no vale no se ofrece: tampoco se lanzaría
    return ok({"routines": routines, "note": (
        "Run one with routine.run and its name. Each step is still allowed, asked or refused as if you sent it alone."
        if routines else
        "The owner has no step routines yet. When they ask you to keep one, do the steps once and propose it "
        "with routine.save.")})


def run(params: object, desk: Desk | None, run_step, clock=time.monotonic) -> tuple[dict, dict]:
    """Lanza una rutina. Devuelve lo que recibe Muse y lo que se anota (``ok`` es si llegó al final).

    ``run_step(command, params, timeout_ms)`` es el camino de siempre de un comando de Muse: pregunta, anota y
    nunca lanza.
    """
    try:
        name = name_of(params)
    except Wrong as exc:
        return (refused := error(str(exc))), refused
    saved = _saved(desk)
    if saved is None:
        return (refused := error(NO_APP)), refused
    found = [one for one in saved if _same(one["name"], name)]
    if len(found) != 1:
        names = ", ".join(f"«{one['name']}»" for one in saved) or "none"
        refused = error((f"no step routine is called «{name}»" if not found else
                         f"the owner has {len(found)} step routines called «{name}»: ask them to rename one")
                        + f". The owner's step routines: {names}.")
        return refused, refused
    try:
        steps = checked(found[0].get("steps"))
    except Wrong as exc:
        refused = error(f"the routine «{name}» cannot run as it is saved ({exc}). Tell the owner; do the steps by hand.")
        return refused, refused
    started, done, last = clock(), [], None
    for index, step in enumerate(steps, 1):
        left = MAX_RUN_S - (clock() - started)
        failure = None
        if left <= 0:
            failure = f"the routine has been running for over {MAX_RUN_S:g} seconds"
        else:
            last = run_step(step["command"], dict(step["params"]), int(left * 1000))
            if not (isinstance(last, dict) and last.get("ok")):
                failure = str(last.get("error", "it failed")) if isinstance(last, dict) else "it failed"
        if failure is not None:
            log.info("routine stopped at step %d of %d (%s)", index, len(steps), step["command"])
            done.append({"step": index, "command": step["command"], "ok": False})
            payload = {
                "routine": found[0]["name"], "completed": False, "stopped_at": index, "of": len(steps),
                "steps": done, "error": failure,
                # El paso en el que se paró, entero: para seguir a mano desde ahí sin volver a lanzarlo todo.
                "failed_step": {"command": step["command"], "params": step["params"]},
                "next": (f"Steps 1 to {index - 1} were done and are not undone. " if index > 1 else "Nothing was done. ")
                        + "Do not run the routine again blindly: read the window and go on by hand from this step, "
                          "or tell the owner what stopped it.",
            }
            return ok(payload), error(f"stopped at step {index} of {len(steps)}: {failure}")
        done.append({"step": index, "command": step["command"], "ok": True})
    log.info("routine done: %d steps in %.1f s", len(steps), clock() - started)
    payload = {"routine": found[0]["name"], "completed": True, "of": len(steps), "steps": done,
               "seconds": round(clock() - started, 1),
               "result": last.get("payload") if isinstance(last, dict) else None}
    return (answer := ok(payload)), answer


def save(params: object, desk: Desk | None) -> dict:
    """Propone una rutina al dueño. Quien la guarda es él, en la app; aquí no se escribe nada."""
    try:
        name = name_of(params)
        steps = checked(params.get("steps") if isinstance(params, dict) else None)
    except Wrong as exc:
        return error(str(exc))
    if desk is None:
        return error(NO_APP)
    log.info("routine proposed to the owner: %d steps", len(steps))
    answer = desk.ask({"event": "routine_proposed", "name": name, "steps": steps}, SAVE_WAIT_S)
    if not isinstance(answer, dict):
        return ok({"saved": False, "why": "The owner did not answer the window on the PC in time. Do not propose it "
                                           "again unless they ask."})
    if answer.get("saved") is True:
        return ok({"saved": True, "name": name, "steps": len(steps),
                   "note": "The owner saved it. Run it with routine.run."})
    why = {
        "declined": "The owner said no. Do not propose it again unless they ask.",
        "busy": "The owner is already looking at another proposal. Wait for them to answer it.",
        "full": "The owner already has as many routines as the app keeps. They would have to remove one.",
        "paused": "The app is paused.",
    }.get(answer.get("why"), "The app could not save it. Tell the owner.")
    return ok({"saved": False, "why": why})


def summary(name: str, params: object) -> str:
    """La línea del registro de actividad: el nombre y cuántos pasos, nunca lo que escriben."""
    title = params.get("name") if isinstance(params, dict) else None
    title = " ".join(title.split())[:MAX_NAME_CHARS] if isinstance(title, str) else ""
    steps = params.get("steps") if isinstance(params, dict) else None
    if name == SAVE:
        return f"{title} · {len(steps) if isinstance(steps, list) else 0} steps"
    return title
