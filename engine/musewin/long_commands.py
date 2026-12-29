"""Los comandos que tardan: el PC los sigue él solo y avisa a Muse al terminar.

Muse deja de esperar la respuesta de una orden a los dos minutos, más o menos.
Un comando más largo terminaba bien, pero Muse ya no lo veía y lo lanzaba otra
vez: con una compilación solo se pierde tiempo; con algo que instala, publica o
borra, se hace dos veces. Y esperar mirando cada poco le gasta turnos.

Ahora, a los ``HAND_OVER_S`` segundos, ``system.run`` y ``system.admin``
contestan «sigue en marcha» con un identificador y el comando continúa en
segundo plano. Cuando termina, el PC se lo escribe a Muse en el chat
(``service_win.tell_long_commands``) sin lo que imprimió, que es texto de fuera
y en el chat pasaría por palabras del dueño: eso lo lee con ``system.job``, que
también dice cómo va mientras dura y lo para si Muse lo pide.

El dueño los ve en la app, en la página «En marcha» (``for_owner``), y puede parar
uno sin pausar a Muse (``stop_by_owner``): a Muse se le dice que fue él.

Todo vive en memoria y lo que vive el motor: al cerrar la app, el comando se
corta. La pausa del dueño lo corta igual que a los demás.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from musegadget.executor import error, ok

from musewin import notices

log = logging.getLogger(__name__)

COMMAND = "system.job"
KINDS = ("system.run", "system.admin")

HAND_OVER_S = 90.0          # Muse se fue a hacer otra cosa a los ~128 s: antes hay que haberle contestado
MARGIN_S = 15.0             # a un comando que de todas formas se corta poco después, se le espera
MAX_S = 3600                # lo que puede durar uno en segundo plano; más, en una terminal de muse-session
MAX_RUNNING = 8
KEEP_ENDED = 20             # los terminados que se recuerdan, con lo que devolvieron
KEEP_UNSENT_S = 24 * 3600
TAIL_CHARS = 4000           # lo último que escribió, mientras sigue en marcha
SHOWN_COMMAND_CHARS = 160
OWNER_COMMAND_CHARS = 4000  # al dueño se le enseña entero, salvo que sea enorme

RUNNING, FINISHED, STOPPED, PAUSED = "running", "finished", "stopped_by_you", "stopped_by_owner"

SPEC = {
    "description": (
        "How a command that was still running is going. When `system.run` or `system.admin` takes over "
        f"{HAND_OVER_S:.0f} seconds, it answers `still_running` with a `job` id, the PC keeps running it and "
        "messages you in the chat when it ends. With that id, this gives its state and the last thing it "
        "printed or, once it ended, everything it returned. Without id, it lists them. You do not need to "
        "keep checking. The owner is not asked."
    ),
    "required": {},
    "optional": {
        "id": {"type": "string", "description": "The `job` id."},
        "stop": {"type": "boolean", "description": "true stops that command and whatever it started."},
    },
}


@dataclass
class Job:
    kind: str
    command: str
    cwd: str
    limit_s: float
    started: float
    streams: tuple | None = None
    id: str = ""
    proc: object = None                 # lo pone quien lo lanza, para poder pararlo
    result: dict | None = None
    ended: float | None = None
    cut: bool = False                   # lo cortó la pausa del dueño
    stopped: bool = False               # lo paró Muse
    by_owner: bool = False              # lo paró el dueño desde la app, sin pausar a Muse
    told: bool = False                  # Muse ya sabe cómo acabó
    done: threading.Event = field(default_factory=threading.Event)

    def state(self) -> str:
        if not self.done.is_set():
            return RUNNING
        return PAUSED if self.cut or self.by_owner else STOPPED if self.stopped else FINISHED


def _same(command: str) -> str:
    return "\n".join(line.strip() for line in command.strip().splitlines())


def _folder(cwd: object) -> str:
    return os.path.normcase(os.path.normpath(str(cwd))) if cwd else ""


def _last(*texts: object) -> str:
    """El final de lo que escribió, lo normal y después los errores, en lo que cabe en la app."""
    return "\n".join(text.strip("\r\n") for text in texts if isinstance(text, str) and text.strip())[-TAIL_CHARS:]


class Jobs:
    """Los comandos que pasaron a segundo plano. Lo usa el ejecutor; el servicio manda los avisos."""

    def __init__(self, stop: Callable[[object], None], may_notify: Callable[[], bool] = lambda: True,
                 hand_over_s: float = HAND_OVER_S, clock: Callable[[], float] = time.monotonic) -> None:
        self._stop = stop
        self.may_notify = may_notify
        self.hand_over_s = hand_over_s
        self._clock = clock
        self._lock = threading.Lock()
        self._jobs: list[Job] = []
        # Mientras uno sigue en marcha, el PC no se suspende: los pone el servicio.
        self.on_begin: Callable[[], None] = lambda: None
        self.on_end: Callable[[], None] = lambda: None

    # ------------------------------------------------------------ lanzar y pasar a segundo plano

    def new(self, kind: str, command: str, cwd: str, limit_s: float, streams: tuple | None = None) -> Job:
        return Job(kind, command, cwd, limit_s, self._clock(), streams)

    def run(self, job: Job, work: Callable[[Job], dict]) -> dict:
        """Hace ``work`` y devuelve su resultado o, si tarda, que sigue en marcha."""
        threading.Thread(target=self._work, args=(job, work), name="long command", daemon=True).start()
        if job.limit_s <= self.hand_over_s + MARGIN_S:
            job.done.wait()
        elif not job.done.wait(self.hand_over_s) and not self._hand_over(job):
            job.done.wait()
        if not job.id:
            return job.result
        log.info("%s still running after %.0f s: it goes on in the background as %s",
                 job.kind, self._clock() - job.started, job.id)
        return ok(self._told_running(job))

    def _hand_over(self, job: Job) -> bool:
        with self._lock:
            if job.done.is_set() or sum(not other.done.is_set() for other in self._jobs) >= MAX_RUNNING:
                return False
            taken = {other.id for other in self._jobs}
            while not job.id or job.id in taken:    # al azar: tras reiniciar, un id viejo no nombra otro comando
                job.id = "j-" + os.urandom(3).hex()
            self._jobs.append(job)
            self.on_begin()
        return True

    def _work(self, job: Job, work: Callable[[Job], dict]) -> None:
        try:
            result = work(job)
        except Exception as exc:        # noqa: BLE001 - quien espera tiene que recibir algo
            log.exception("%s failed", job.kind)
            result = error(f"internal error ({type(exc).__name__})")
        with self._lock:
            job.result, job.ended = result, self._clock()
            job.streams = job.proc = None
            job.done.set()
            background = bool(job.id)
            if background:
                self._forget_old()
        if background:
            payload = result.get("payload") if result.get("ok") else None
            log.info("background command %s ended: %s, %.0f s, exit %s", job.id, job.state(),
                     job.ended - job.started, payload.get("exit_code") if isinstance(payload, dict) else "none")
            self.on_end()

    def _forget_old(self) -> None:
        ended = sorted((job for job in self._jobs if job.done.is_set()), key=lambda job: job.ended)
        for job in ended[:-KEEP_ENDED]:
            self._jobs.remove(job)

    def running(self) -> int:
        with self._lock:
            return sum(not job.done.is_set() for job in self._jobs)

    # ------------------------------------------------------------ no hacerlo dos veces

    def already(self, kind: str, params: dict, home: str = "") -> str | None:
        """Si ese mismo comando sigue en marcha en segundo plano, lo que se le dice a Muse en vez de repetirlo."""
        command = params.get("command")
        if not isinstance(command, str):
            return None
        wanted = (kind, _same(command), _folder(params.get("cwd") or home))
        with self._lock:
            for job in self._jobs:
                if not job.done.is_set() and (job.kind, _same(job.command), _folder(job.cwd)) == wanted:
                    return (f"not run again: this same command is already running on this PC as {job.id}, for "
                            f"{self._clock() - job.started:.0f} seconds. {self._what_now()} See how it goes with "
                            f"system.job and id {job.id}, or stop it there with stop true.")
        return None

    # ------------------------------------------------------------ lo que se le cuenta a Muse

    def _what_now(self) -> str:
        if self.may_notify():
            return ("This PC will message you in the chat when it ends, so do not wait or keep checking: end your "
                    "turn, or go on with something else.")
        return ("The owner has turned off messages from this PC to you, so it will not tell you when it ends: ask "
                "with system.job later.")

    def _told_running(self, job: Job) -> dict:
        waiting = (" It may be waiting for the owner at the Windows administrator prompt."
                   if job.kind == "system.admin" else "")
        return {"still_running": True, **self._running(job),
                "note": "Nothing went wrong: it takes long and it is still running. Do not run it again."
                        + waiting + " " + self._what_now()}

    def _running(self, job: Job) -> dict:
        streams = job.streams           # al terminar se sueltan, quizá ahora mismo
        shown = {"job": job.id, "state": RUNNING, "running_s": round(self._clock() - job.started),
                 "stops_at_s": round(job.limit_s)}
        for name, stream in zip(("stdout", "stderr"), streams or ()):
            text, total = stream.peek(TAIL_CHARS)
            shown[f"last_{name}"], shown[f"{name}_bytes"] = text, total
        return shown

    def answer(self, params: object) -> dict:
        """``system.job``."""
        if not isinstance(params, dict):
            return error("parameters must be an object")
        job_id, stop = params.get("id"), params.get("stop", False)
        if not isinstance(stop, bool):
            return error("stop must be true or false")
        if job_id is None:
            if stop:
                return error("say which one to stop: its id")
            return ok({"jobs": self.listing()})
        with self._lock:
            job = next((one for one in self._jobs if one.id == job_id), None)
        if job is None:
            return error("there is no command with that id on this PC now. They end when the app closes, and only the "
                         f"last {KEEP_ENDED} are kept: check whether its work was done before you run it again.")
        if stop and not job.done.is_set():
            if job.proc is None:
                return error("an administrator command cannot be stopped from here; the owner can stop it by pausing "
                             "you in the app" if job.kind == "system.admin" else "it cannot be stopped right now")
            job.stopped = True
            log.info("background command %s: stopped by the Muse", job.id)
            self._stop(job.proc)
            job.done.wait(10)
        if not job.done.is_set():
            return ok(self._running(job))
        job.told = True                 # ya lo sabe: el aviso del chat sobra
        if not job.result.get("ok"):
            return job.result
        answer = {**job.result["payload"], "job": job.id, "state": job.state(),
                  "ended_s_ago": round(self._clock() - job.ended)}
        if job.cut:
            answer["note"] = ("The owner paused you and that stopped it half way. Do not run it again unless they "
                              "ask for it.")
        elif job.by_owner:
            answer["note"] = "The owner stopped it from the app. Do not run it again unless they ask for it."
        return ok(answer)

    def listing(self) -> list[dict]:
        with self._lock:
            jobs = list(self._jobs)
        return [{"job": job.id, "state": job.state(),
                 "running_s": round((job.ended if job.ended is not None else self._clock()) - job.started),
                 "command": " ".join(job.command.split())[:SHOWN_COMMAND_CHARS]} for job in jobs]

    # ------------------------------------------------------------ lo que ve el dueño en la app

    def for_owner(self) -> list[dict]:
        """Los comandos en segundo plano para la app: el más reciente primero, con lo último que escribieron."""
        with self._lock:
            jobs = list(self._jobs)
        return [self._shown(job) for job in reversed(jobs)]

    def _shown(self, job: Job) -> dict:
        ended = job.done.is_set()
        shown = {"id": job.id, "kind": job.kind, "state": job.state(), "command": job.command[:OWNER_COMMAND_CHARS],
                 "cwd": str(job.cwd or ""), "stopping": job.by_owner and not ended,
                 "running_s": round((job.ended if ended else self._clock()) - job.started)}
        if not ended:
            shown["last"] = _last(*(stream.peek(TAIL_CHARS)[0] for stream in job.streams or ()))
            return shown
        shown["ended_s_ago"] = round(self._clock() - job.ended)
        payload = job.result.get("payload") if job.result.get("ok") else None
        if isinstance(payload, dict):
            shown["exit_code"], shown["timed_out"] = payload.get("exit_code"), bool(payload.get("timed_out"))
            shown["last"] = _last(payload.get("stdout"), payload.get("stderr"))
        else:
            shown["last"] = _last(job.result.get("error"))
        return shown

    def stop_by_owner(self, job_id: object) -> bool:
        """El dueño para uno desde la app. True si seguía en marcha y se le ha pedido parar."""
        with self._lock:
            job = next((one for one in self._jobs if one.id == job_id), None)
            if job is None or job.done.is_set():
                return False
            job.by_owner = True         # a uno de administrador se lo dice quien habla con él (``elevated``)
            proc = job.proc
        log.info("background command %s: stopped by the owner", job.id)
        if proc is not None:
            self._stop(proc)
        return True

    def kind(self, params: object) -> str:
        """Con qué permiso se lanzó ese comando: el mismo que hace falta para mirarlo."""
        wanted = params.get("id") if isinstance(params, dict) else None
        with self._lock:
            return next((job.kind for job in self._jobs if job.id == wanted), KINDS[0])

    # ------------------------------------------------------------ el aviso

    def unsaid(self) -> list[Job]:
        """Los que terminaron y Muse aún no lo sabe. Lo que cortó la pausa del dueño, o paró Muse, no se avisa."""
        now = self._clock()
        with self._lock:
            return [job for job in self._jobs if job.done.is_set() and not job.told and not job.cut
                    and not job.stopped and now - job.ended <= KEEP_UNSENT_S]

    @staticmethod
    def fact(job: Job) -> notices.Fact:
        payload = job.result.get("payload") if job.result.get("ok") else {}
        took = job.ended - job.started
        if job.by_owner:
            return notices.Fact(f"the owner stopped a long command from the app, after {took:.0f} seconds",
                                "job_stopped", took=took)
        if payload.get("timed_out"):
            return notices.Fact(f"a long command was stopped at its time limit, after {took:.0f} seconds",
                                "job_late", took=took)
        code = payload.get("exit_code")
        return notices.Fact(f"a long command ended after {took:.0f} seconds", "job_done", took=took,
                            result=f"exit code {code}" if isinstance(code, int) else "")
