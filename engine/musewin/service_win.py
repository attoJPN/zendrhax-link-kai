"""El servicio del SDK en Windows: sesión con Muse y comandos con aprobación.

``WindowsService`` hereda toda la conexión del SDK (reconexión, rotación de
tokens, registro del dispositivo) y cambia dos cosas: se describe como un PC
con Windows y pasa cada comando por ``Approver`` antes de ejecutarlo.

``run`` sustituye a ``musegadget.service.run_service``, que usa señales y un
socket de Unix. Con ``app=True`` el motor habla con la app de Windows que lo
lanzó (``app_link``): ella pregunta al usuario y muestra el estado.
"""

from __future__ import annotations

import asyncio
import collections
import contextlib
import ctypes
import functools
import hashlib
import json
import logging
import os
import platform
import re
import sys
import threading
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable

from musegadget import __version__, config, device_guide, identity as identity_module, tls
from musegadget.executor import error, ok
from musegadget.link_client import Outcome, acknowledgement
from musegadget.muse_turn import Reply, _bare_message_id, _update_reply
from musegadget.service import Service

from musewin import app_update, awake, caution, file_backup, first_setup, long_commands, long_output, mcp_servers, pc_help, presence, projects, writing_from
from musewin import other_ai
from musewin import approvals, container, exclusions, folder_lock, free_while, isolation, local_paths, screen_text, secret_env, vaults, write_view
from musewin.app_link import AppLink
from musewin.approvals import ActivityLog, Approver, Decision, Rules, ask_with_dialog
from musewin.chat_approval import ChatApprovals
from musewin import brake as irreversible, desktop_input, diagnosis, elevated, notices, own_files, pair_assistant, pause, profiles, senses
from musewin import chat_extras, chat_shapes, muse_picture, pointing, press_brake, quick_chat, project_access, same_screen, screen_use, secret_store, sessions, step_routines, text_files, voice_talk, watches, window_watch
from musewin.executor_win import WindowsExecutor, kill_tree, sessions_dir, watches_dir
from musewin import permissions as modes
from musewin.permissions import Permissions

log = logging.getLogger(__name__)

# Los ids que empiezan por "muse-" están reservados (protocols/DEVICE.md).
MODEL_ID = "windows-pc"
MODEL_NAME = "Windows PC"
GUIDE_FILE = Path(__file__).with_name("data") / "guide.md"

# Lo que se añade a la negativa cuando el permiso que hay que pedir en el chat es para system.admin.
_ADMIN_IN_CHAT = (" This one runs as administrator: say so in your question, in those words, and that it can "
                  "change anything on the PC.")

# Y cuando lo que hay que pedir es usar otra IA de este PC (``other_ai``).
_AI_IN_CHAT = (" This one uses another AI on the PC: say which one and exactly what you tell it to do, and that what it "
               "does then follows its own permissions, not this app's. " + other_ai.RULE)

# Con el ratón y el teclado en «sin preguntar», Muse podría teclear el «sí» en un chat abierto en el navegador.
_INPUT_WAITS = ("not run: a permission is waiting for the owner's answer in the chat, and until they answer "
                "(or it expires) this PC does not use the mouse or the keyboard for you. End your turn and wait "
                "for their answer")
_FILE_CHANGED = ("nothing returned: the file changed while this part was being read, so it is no longer the one the "
                 "owner accepted. Call it again to ask them")
PAIRING_BUSY_S = 5.0        # si la vinculación no se deja leer, cada cuánto se vuelve a mirar
REMOVED_LOOK_S, REMOVED_LOOKS = 0.5, 20
TAMPER_CHECK_S = 3.0        # cada cuánto se mira si los ajustes siguen como la app los guardó
TAMPER_QUIET_S = 600.0      # de un mismo archivo no se avisa más a menudo

# Una pregunta que caducó en el PC con las aprobaciones por chat apagadas: el dueño quizá no estaba
# delante y no sabe que puede contestar desde el móvil. Muse se lo cuenta; encenderlo es cosa del dueño.
_ANSWER_IN_CHAT = (" If they were away from the PC, tell them they can answer these requests from the chat, from "
                   "their phone too: in the app on the PC, Permissions (Permisos), the switch «Answer permission "
                   "requests from the chat» («Responder a los permisos desde el chat»). It is off now and only "
                   "they can turn it on, at the PC.")

_REFUSALS = {
    Decision.DENY: "the owner declined this command on the PC; do not retry it, ask them first",
    Decision.DENY_CHAT: "the owner answered no to this command from the chat; do not retry it, ask them first",
    Decision.ASKED_CHAT: "not run yet: this needs the owner's permission, and they answer in the chat. Ask them for "
                         "it now, in the chat, in their language and in plain words: say exactly what you want to "
                         "do on their PC and why, hide nothing it does, and ask them to answer just yes or no. If "
                         "your chat can show reply options the owner taps, offer exactly two, labelled only "
                         "\"Sí\" and \"No\" (\"Yes\" and \"No\" in English) with nothing added, so they answer "
                         "with one tap; otherwise they type it. Then "
                         "end your turn. The PC reads their answer in the chat itself, and only their very next "
                         "message counts, and only if it is that one word. After a yes, call this same command again with exactly the same "
                         "parameters, without reading the screen in between (for screen.input the yes is for the "
                         "screen you had read): the yes works once and only for what you were refused. Then go on "
                         "with the rest of the task in that same turn, without waiting for them to tell you to "
                         "continue, until it is done or something else needs their permission; then ask for that "
                         "one the same way. After a no, do not retry.",
    Decision.BUSY_CHAT: "not run, and not held for an answer: another request of yours, maybe from another chat, is "
                        "already waiting for the owner's yes or no, and the PC takes one at a time: one answer, one "
                        "command. If you did not ask it in this chat, tell the owner a question is waiting for them "
                        "in another chat. "
                        "Wait for the owner's next message. Then send this command again; if it needs permission, "
                        "ask for it on its own, after the other one is settled. Never ask for two things in one "
                        "question: a yes covers only one.",
    Decision.TIMEOUT: "the owner did not answer the approval request on the PC in time; ask them before you try again",
    Decision.OFF: "the owner has turned off this kind of action for Muse in the app on the PC "
                  "(Permisos); do not retry it, tell them in case they want to turn it on",
    Decision.PROJECT_OFF: "the owner does not let you do this in that project (the Projects page of the app; topic "
                          "`projects` of `device.help` says what each one allows). Do not retry it or reach that "
                          "folder another way; tell them in case they want to change it",
}


def windows_guide() -> str:
    return device_guide.check(GUIDE_FILE.read_text(encoding="utf-8"))


def activity_log_path() -> Path:
    return config.state_dir().parent / "activity.jsonl"


def rules_path() -> Path:
    return config.state_dir().parent / "always-allow.json"


CHAT_RETRY_S = 15           # si Muse no deja suscribirse al chat
CHAT_AGAIN_S = 2            # si la suscripción se corta sola: Muse cierra las que llevan un rato calladas
MID_TASK_S = 30.0           # tanto después de una orden de Muse, se entiende que sigue con la tarea
MAX_HOLD_S = 600.0          # lo más que se aplaza registrarse otra vez
HOLD_POLL_S = 1.0
CHAT_STEADY_S = 30          # una suscripción que dura menos no cuenta como que funcionó
MAX_NEWS_CHARS = 400
_REPLY_EVENTS = ("delta.message_start", "delta.text_append", "delta.message_done", "message.assistant")


class ChatNews:
    """De los eventos del chat, saca el texto de cada mensaje nuevo de Muse, una sola vez.

    Una respuesta llega a trozos (``delta.text_append``) y se da por terminada
    con ``delta.message_done`` o con la fila ``message.assistant``; el texto se
    arma igual que en el SDK (``muse_turn``), porque no siempre viene entero al final.

    Al suscribirse, Muse puede repetir lo último que ya dijo: lo que llega en
    los primeros segundos se da por visto y no se avisa.
    """

    QUIET_S = 3.0

    def __init__(self, now: Callable[[], float] = time.monotonic) -> None:
        self._now = now
        self._started = now()
        self._writing: dict[str, Reply] = {}        # respuestas a medias
        self._told: dict[str, None] = {}

    def take(self, event: dict) -> str | None:
        payload, name = event.get("payload"), event.get("event")
        if not isinstance(payload, dict) or name not in _REPLY_EVENTS:
            return None
        if payload.get("role") not in (None, "assistant"):
            return None
        # El mismo mensaje llega con dos nombres: el suyo, y en la fila ya guardada con «assistant-msg-» delante.
        message_id = _bare_message_id(payload.get("message_id") or event.get("message_id") or payload.get("id"))
        if message_id is None or len(message_id) > 512 or message_id in self._told:
            return None
        try:
            reply = _update_reply(self._writing.pop(message_id, Reply(message_id)), name, payload)
        except ValueError:      # una respuesta desmesurada: no es para un aviso
            return None
        text = " ".join(chat_extras.clean(reply.text, reply.done).split())
        if not reply.done or not text:
            self._writing[message_id] = reply
            while len(self._writing) > 32:
                del self._writing[next(iter(self._writing))]
            return None
        self._told[message_id] = None
        if len(self._told) > 512:
            del self._told[next(iter(self._told))]
        if self._now() - self._started < self.QUIET_S:
            return None
        return text if len(text) <= MAX_NEWS_CHARS else text[:MAX_NEWS_CHARS - 1] + "…"


def _writing_in_chat(name: str, params: dict, may_read: bool = False) -> str:
    """Al escribir un archivo, lo que Muse tiene que enseñar al dueño en el chat antes de pedirle el sí. Si Muse no
    puede leer archivos sin preguntar, solo lo que él mismo mandó: nada de las líneas que hay ahora."""
    seen = write_view.view(name, params, reveal=may_read)
    if seen is None or not seen.chat:
        return ""
    what = ("what you are sending (the lines around it are shown at the PC)" if seen.blind
            else "what changes in the file" if seen.changes else "what will be written")
    text = (f"\n\nBefore asking, show the owner {what}, exactly as below, in a code block:\n"
            f"```\n{seen.chat}\n```")
    if seen.binary:
        text += "\nIt is binary data, not text: tell the owner they only see its size and how it starts."
    if seen.replaces:
        text += ("\nThere is already a file there, and what it has now is NOT shown: tell the owner it would be "
                 "replaced and that they do not see what is lost (the PC keeps a backup if it can).")
    if seen.unseen:
        if not seen.replaces:
            text += "\nIt does not fit whole in the chat: tell them how much they see and how much they do not."
        text += (" A plain yes does NOT count for this one. To allow it without seeing it all they must answer "
                 "exactly «sí, sin verlo entero» («yes without seeing it all» in English); if they want to see "
                 "it all, they answer no and you ask again when they are at the PC, where it is shown whole. "
                 "Offer those two answers as the reply options, not «Sí»/«No».")
    return text



# Con lo que el dueño acaba de permitir desde el chat: su «sí» era para esto, y la tarea no acaba aquí.
_GO_ON = ("The owner's yes was for this command and is now used. If the task is not finished, go on with it now, in "
          "this same turn: do not stop to report or wait for them to tell you to continue. If the next step needs "
          "their permission, send it and ask for it as before.")
SIDE_WATCH = 3              # chats laterales que se escuchan a la vez mientras algo espera la respuesta del dueño
PICTURES = ("screen.capture", "file.view", "screen.input")     # lo que manda una foto al chat (la última, a veces)
SIDE_WATCH_S = 15 * 60.0    # lo mismo que espera una petición (``chat_approval.QUESTION_S``)
SIDE_POLL_S = 1.0
SIDE_RETRY_S = 2.0
SIDE_TRIES = 6
_WITH_REFERENCE = (" In whatever chat you are, the main one or a side chat, end that question with this reference, "
                   "exactly as written: {reference}. The PC finds your question only by it, and the owner's yes "
                   "counts only if your last message in that chat before it is that question with its reference. So "
                   "ask nothing else in that message, write nothing after it, and keep any other question for after "
                   "their answer. If they write anything other than yes or no, this request is forgotten and its "
                   "reference stops working: do what they say, and if this is still wanted, call this same command "
                   "again before asking. Whenever you ask again, call it first and use the reference it gives you.")
# Muse preguntó sin la referencia y el dueño ya contestó: con el texto de siempre volvía a preguntar igual, sin ella.
_UNHEARD = ("not run: the owner already answered, but their answer could not count, because your question did not have "
            "the reference {reference} in its text. That was your mistake, not theirs: do not call this again yet. "
            "Tell them so in a few words and ask once more, and this time make {reference} the last thing in the text "
            "of that message (not only in the reply options). ")
_ASKED_ELSEWHERE = {
    "": "",
    "main": (" You already asked the owner for this exact command in the main chat, and only their answer there "
             "counts. If you are in a side chat, do not ask again here: tell them to answer in the main chat."),
    "side": (" You already asked the owner for this exact command in a side chat, and only their answer there "
             "counts. If that is not this chat, do not ask again here: tell them to answer there.")}
_NETWORK_IN_CHAT = ("\n\nWhat needs the yes now is only connecting to another computer, \"{host}\": nothing was "
                    "opened there yet. Tell the owner its name, and that Windows signs in with their account and sends "
                    "it a fingerprint of their password just by connecting, so they should say yes only if they know "
                    "and trust it. The command itself may need its own permission after that.")


def _session_locked() -> bool:
    """Si Windows está en la pantalla de bloqueo (o en otro escritorio, como el del UAC)."""
    return presence.Reader().locked() is True

# Tras el aviso de que su servidor se reinicia (``service.notice`` 1012), durante este rato el corte se explica así.
RESTART_NOTICE_S = 300.0


def why_disconnected(outcome: object, notice_age: float) -> str:
    """Por qué no hay conexión, para que la app no lo haga parecer un fallo: ``restarting`` si el servidor de Muse
    avisó hace poco de que se reiniciaba; ``waking`` si no se le alcanza (dormido o arrancando); si no, nada."""
    if notice_age < RESTART_NOTICE_S and outcome in (Outcome.CLOSED, Outcome.UNREACHABLE):
        return "restarting"
    return "waking" if outcome is Outcome.UNREACHABLE else ""


@dataclass
class WindowsService(Service):
    model_id: str = MODEL_ID
    model_name: str = MODEL_NAME
    guide: str | None = field(default_factory=windows_guide)
    # Sin quien apruebe, nada se ejecuta.
    approver: Approver | None = None
    activity: ActivityLog | None = None
    # Recibe los cambios de estado de la conexión, para mostrarlos.
    on_status: Callable[[dict], None] | None = None
    # Se llama cuando este PC deja de estar vinculado sin que lo pida la app: Muse lo quitó, o el servidor lo rechazó.
    on_unpaired: Callable[[], None] | None = None
    _told_unpaired: bool = field(default=False, repr=False)
    # La conexión con Muse que está en uso, para lo que el PC le manda por su cuenta.
    live: object | None = None
    # Las preguntas de permiso que también se hacen en el chat (``chat_approval``), si la app está.
    chat_approvals: ChatApprovals | None = None
    # Los chats laterales que se han movido hace poco (``chat_shapes``) y los que se escuchan ahora, mientras algo
    # espera la respuesta del dueño: allí también puede darla (``chat_approval.take_side``).
    side_chats: chat_shapes.SideChats = field(default_factory=chat_shapes.SideChats, repr=False)
    _side_watch: dict = field(default_factory=dict, repr=False)
    _side_lock: object = field(default_factory=threading.Lock, repr=False)
    # Si ya se le dijo a Muse, en este arranque, que sin preguntas el único filtro es él.
    reminded: bool = False
    # Lo que la app cuenta de su versión, para ``device.help`` y el aviso de versión nueva.
    app_update: app_update.AppUpdate | None = None
    projects: projects.Projects | None = None
    presence_reader: presence.Reader = field(default_factory=presence.Reader)
    writing: writing_from.WritingFrom | None = None     # desde dónde escribe el dueño; sin app no se sabe
    awake: awake.Awake | None = None
    # Cuándo avisó el servidor de Muse de que se reiniciaba (``time.monotonic``), y por qué no hay conexión ahora.
    restart_notice_at: float = float("-inf")
    _owner_lines: object = None     # lo que el dueño escribe en otro sitio, para el chat rápido (``quick_chat.OwnerLines``)
    why: str = ""
    # El freno del dueño: en pausa no se ejecuta nada de lo que pida Muse.
    pause: pause.Pause | None = None
    # Avisa a la app de cuándo Muse usa la pantalla, para que lo marque con un borde.
    screen_use: screen_use.ScreenUse = field(default_factory=lambda: screen_use.ScreenUse(None))
    picture: muse_picture.MusePicture = field(default_factory=muse_picture.MusePicture)
    replies: quick_chat.LiveReplies = field(default_factory=quick_chat.LiveReplies)     # para el chat rápido de la app
    # La llamada de voz, que solo abre el dueño desde la app (``voice_talk``), y el Muse al que se llama.
    talk: voice_talk.Talk | None = None
    _vm: dict | None = field(default=None, repr=False)
    _bringing: set = field(default_factory=set, repr=False)     # imágenes del chat que se están bajando
    # Para volver a registrarse cuando cambian las herramientas MCP (``register_again``).
    _again: object = field(default=None, repr=False)
    _loop: object = field(default=None, repr=False)
    _told_mcp: dict | None = field(default=None, repr=False)    # las herramientas MCP que Muse ya tiene
    _running: int = field(default=0, repr=False)                # órdenes de Muse en marcha, y cuándo acabó la última
    _last_run: float | None = field(default=None, repr=False)
    _run_lock: object = field(default_factory=threading.Lock, repr=False)

    def tools_changed(self) -> None:
        """Cambiaron las herramientas MCP. Solo se corta la conexión si Muse no las tiene ya: al arrancar, un
        servidor que no responde hace terminar el repaso mucho después de que Muse se registrara con los demás."""
        if self._told_mcp is not None and self._mcp_specs() == self._told_mcp:
            log.info("the MCP tools are the ones Muse already has")
            return
        self.register_again()

    def _mcp_specs(self) -> dict:
        hub = getattr(self.executor, "mcp", None)
        return hub.specs() if hub is not None else {}

    def in_use(self) -> bool:
        """Muse está a media tarea en este PC: hay una orden en marcha o acaba de terminar otra."""
        with self._run_lock:
            return self._running > 0 or (self._last_run is not None
                                         and time.monotonic() - self._last_run < MID_TASK_S)

    def register_again(self) -> None:
        """Las herramientas MCP cambiaron: se cierra la sesión y se registra otra vez. Desde cualquier hilo."""
        loop, again = self._loop, self._again
        if loop is not None and again is not None:
            loop.call_soon_threadsafe(again.set)

    def describe(self):
        """Lo que se registra con Muse; sus comandos se recuerdan para ``device.help``."""
        told = self._mcp_specs()        # antes: si cambian entre medias, se vuelve a registrar
        description = super().describe()
        self._told_mcp = told
        self._commands = self._registered(description)
        return description

    @staticmethod
    def _registered(description) -> tuple[str, ...]:
        # Lo que de verdad se manda a Muse: los del motor y los que añade el SDK (``device.guide``, si hay guía).
        return tuple(sorted(description.register_params()["commands_v2"]))

    def commands(self) -> tuple[str, ...]:
        """Los comandos que Muse tiene en este PC: los registrados, o los que se registrarían."""
        known = getattr(self, "_commands", None)
        if known is None:
            try:
                known = self._registered(self.describe())
            except Exception:       # noqa: BLE001 - la ayuda contesta igual, sin la lista
                log.exception("could not list the commands")
                known = ()
        return known

    def run_command(self, name: str, params: dict, timeout_ms: int | None = None) -> dict:
        """Un comando de Muse. Mientras dura, el PC no se suspende por inactividad (``awake``)."""
        keeper = self.awake
        if keeper is not None:
            keeper.begin()
        with self._run_lock:
            self._running += 1
        try:
            return self._say_where(name, self._run_command(name, params, timeout_ms))
        finally:
            with self._run_lock:
                self._running -= 1
                self._last_run = time.monotonic()
            if keeper is not None:
                keeper.end()

    def _say_where(self, name: str, result: dict) -> dict:
        """Con lo primero que Muse pide tras cada mensaje del dueño, va desde dónde lo escribió."""
        payload = result.get("payload") if isinstance(result, dict) else None
        if self.writing is None or not isinstance(payload, dict) or (
                self.approver is not None and self.approver.modes().get(presence.COMMAND) == modes.DENY):
            return result
        where = self.writing.news()
        if where and name != presence.COMMAND:
            payload["owner_writes_from"] = where
        return result

    # Los números de los controles pertenecen a una sola lectura, incluso durante el diálogo.
    _screen_lock: object = field(default_factory=threading.Lock, repr=False)
    # Las rutinas de pasos del dueño viven en la app: se le piden por aquí (``step_routines.Desk``). Y de una en una.
    routines: object | None = None
    _routine_lock: object = field(default_factory=threading.Lock, repr=False)
    # Las rutinas que el PC lanzó solo: cuándo (para el tope por hora) y lo que devolvió la última.
    _alone_runs: collections.deque = field(default_factory=collections.deque, repr=False)
    _alone_kept: dict = field(default_factory=dict, repr=False)

    def _run_command(self, name: str, params: dict, timeout_ms: int | None = None,
                     withdrawn: Callable[[], bool] | None = None) -> dict:
        """``withdrawn``: en un paso de una rutina, si el dueño las apagó desde que esta empezó."""
        if not name.startswith("screen."):
            return self._checked_command(name, params, timeout_ms, withdrawn)
        if not self._screen_lock.acquire(blocking=False):
            return error("Another screen request is pending. Wait for its result.")
        try:
            return self._checked_command(name, params, timeout_ms, withdrawn)
        finally:
            self._screen_lock.release()

    def _checked_command(self, name: str, params: dict, timeout_ms: int | None = None,
                         withdrawn: Callable[[], bool] | None = None) -> dict:
        """Se pregunta primero y se anota siempre. Nunca lanza."""
        started = time.monotonic()
        if name == pc_help.COMMAND:     # solo lee los ajustes de la app: no hay nada que preguntar
            result = pc_help.answer(params, self._help_state())
            if self.activity is not None:
                self.activity.record(name, params, Decision.AUTO, result,
                                     int((time.monotonic() - started) * 1000))
            return result
        if self._paused(name):          # el dueño paró a Muse: ni se pregunta ni se mira nada más
            log.info("%s not run: paused", name)
            result = error(pause.REFUSAL)
            if self.activity is not None:
                self.activity.record(name, params, Decision.PAUSED, result,
                                     int((time.monotonic() - started) * 1000))
            return result
        if name.startswith("screen.") and _session_locked():
            # Con Windows bloqueado el dueño no ve lo que pasa: ni se lee ni se toca su escritorio, aunque la
            # pantalla esté en «sin preguntar».
            log.info("%s not run: the session is locked", name)
            result = error("not run: this PC's session is locked, so the owner cannot see what happens on its "
                           "screen. Screen commands wait until they unlock it; tell them in the chat.")
            if self.activity is not None:
                self.activity.record(name, params, Decision.OFF, result, int((time.monotonic() - started) * 1000))
            return result
        if name in step_routines.COMMANDS:
            return self._routine(name, params, started)
        if name == presence.COMMAND:    # si el dueño está delante: no lee datos ni cambia nada
            current = self.approver.modes() if self.approver is not None else dict(modes.DEFAULTS)
            if current.get(presence.COMMAND, modes.ALLOW) == modes.DENY:
                decision, result = Decision.OFF, error(_REFUSALS[Decision.OFF])
            else:
                decision = Decision.AUTO
                result = presence.answer(self.presence_reader, current.get(presence.DETAIL) == modes.ALLOW,
                                         self.writing.place() if self.writing is not None else "")
            if self.activity is not None:
                self.activity.record(name, params, decision, result, int((time.monotonic() - started) * 1000))
            return result
        if name == long_commands.COMMAND:   # cómo va, o parar, lo que ya se le dejó ejecutar: no se pregunta
            jobs = getattr(self.executor, "jobs", None)
            needs = jobs.kind(params) if jobs is not None else long_commands.KINDS[0]
            off = self.approver.off(needs) if self.approver is not None else None
            result = error(_REFUSALS[off]) if off else self.executor.run(name, params, timeout_ms)
            if self.activity is not None:
                self.activity.record(name, params if isinstance(params, dict) else {}, off or Decision.AUTO, result,
                                     int((time.monotonic() - started) * 1000))
            return result
        refused = self._network(name, params)
        if refused is not None:         # lleva a otro equipo, y el dueño no lo ha aceptado: no se toca nada más
            decision, result = refused
            if self.activity is not None:
                self.activity.record(name, params, decision, result, int((time.monotonic() - started) * 1000))
            return result
        if name == file_backup.LIST:    # solo enseña las copias de lo que el propio Muse cambió
            off = self.approver.off("file.read") if self.approver is not None else None
            # Con «Leer archivos» apagado, ni la lista; y nunca rutas de lo que el dueño cerró o protegió.
            result = error(_REFUSALS[off]) if off else self.executor.run(name, params, timeout_ms)
            if not off and result.get("ok") and isinstance(result.get("payload"), dict):
                shown = result["payload"].get("backups") or []
                kept = [entry for entry in shown if not self._hidden_path(entry.get("path"))]
                if len(kept) != len(shown):
                    result["payload"]["backups"] = kept
                    result["payload"]["hidden"] = len(shown) - len(kept)
            if self.activity is not None:
                self.activity.record(name, params, Decision.AUTO, result,
                                     int((time.monotonic() - started) * 1000))
            return result
        decision = Decision.DENY
        backups = getattr(self.executor, "backups", None)
        outputs = getattr(self.executor, "outputs", None)
        # Lo que es de la propia app no se lee ni se cambia, diga lo que diga el permiso (``own_files``).
        aimed = backups.resolved(params) if name == file_backup.RESTORE and backups is not None else params
        shut = self._shut(name, aimed, outputs)
        waits = (name == "screen.input" and self.chat_approvals is not None and self.approver is not None
                 and (self.approver.modes().get("screen.input") == modes.ALLOW or params.get("task"))
                 and self.chat_approvals.waiting()
                 # Un botón de los que se preguntan sí pasa: es quizá lo que el dueño acaba de contestar. No se pulsa
                 # nada sin su «sí», y mirarlo es lo que lee su respuesta.
                 and not (getattr(self.executor, "may_hold", None) is not None and self.executor.may_hold()
                          and self.executor.press_reason(params)))
        if shut or waits:
            log.info("%s not run: %s", name, ("a password manager" if shut == vaults.REFUSAL else "an excluded app"
                     if shut == exclusions.REFUSAL else "a folder the owner closed" if shut == folder_lock.REFUSAL
                     else "isolated mode is on" if shut == isolation.ADMIN_REFUSAL
                     else "it is the app's own folder") if shut else "a chat answer is awaited")
            result = error(shut or _INPUT_WAITS)
            if self.activity is not None:
                self.activity.record(name, params, Decision.PROTECTED if shut else Decision.ASKED_CHAT, result,
                                     int((time.monotonic() - started) * 1000))
            return result
        other_ai.clear()
        objection = getattr(self.executor, "objection", None)
        problem = objection(name, params) if objection is not None else None
        if problem:      # una petición mal hecha no llega a preguntarse ni se anota como negada
            log.info("%s not run: the request is not valid", name)
            if name == "screen.input" and isinstance(params, dict):
                # Para saber en qué se equivoca Muse con los pasos, sin anotar nada de lo que escribe o señala.
                log.info("screen.input: the steps were %s", desktop_input.shape(params.get("steps")))
            return error(problem)
        if name == file_backup.RESTORE and backups is not None:
            params = backups.resolved(params)   # el dueño ve qué archivo es, no un identificador
        try:
            if (outputs is not None and name in ("file.text", "file.grep", "file.read")
                    and outputs.holds(params.get("path"))):
                # La salida guardada de un comando que ya se le dejó ejecutar; si leer está apagado, nada.
                off = self.approver.off(name) if self.approver is not None else None
                decision = off or Decision.AUTO
            elif self.approver is not None:
                decision = self.approver.check(name, params)
            if self._paused(name):      # la pausa llegó mientras se preguntaba
                decision, result = Decision.PAUSED, error(pause.REFUSAL)
                log.info("%s not run: paused", name)
            elif decision.allowed and withdrawn is not None and withdrawn():
                # Era un paso de una rutina y, mientras se esperaba el «sí», el dueño apagó las rutinas.
                decision, result = Decision.OFF, error(step_routines.WITHDRAWN)
                log.info("%s not run: routines were turned off meanwhile", name)
            elif decision.allowed and (shut := self._shut(name, params, outputs)):
                # Mientras se esperaba el «sí», el dueño excluyó esa app o encendió el bloqueo de contraseñas.
                decision, result = Decision.PROTECTED, error(shut)
                log.info("%s not run: protected while its permission was awaited", name)
            elif decision.allowed:
                began_ms = int(time.time() * 1000)
                other_ai.note(name, params)     # en qué terminal deja una, para saber a quién escribe después
                # Un paso de una rutina espera su resultado; lo demás, si tarda, sigue en segundo plano.
                whole = getattr(self.executor, "to_the_end", None) if withdrawn is not None else None
                with self.screen_use.during(name), (whole() if whole is not None else contextlib.nullcontext()):
                    result = self.executor.run(name, self._to_its_chat(name, params, decision), timeout_ms)
                untouched = name == "screen.input" and self.approver is not None and self.executor.asks_first()
                if not untouched:
                    same_screen.moved(name)
                if untouched:
                    # Vio qué iba a pulsar y no lo pulsó: se pregunta ahora, y solo con un sí se hace.
                    decision = self.approver.check(name, params)
                    if self._paused(name):
                        decision, result = Decision.PAUSED, error(pause.REFUSAL)
                    elif not decision.allowed:
                        log.info("%s not run: %s", name, decision.value)
                        result = error(self._refused(decision) + self._question_reference(decision) + self._would_press(name)
                                       + self._answer_in_chat(decision))
                    elif withdrawn is not None and withdrawn():
                        decision, result = Decision.OFF, error(step_routines.WITHDRAWN)
                    elif shut := self._shut(name, params, outputs):
                        decision, result = Decision.PROTECTED, error(shut)
                    else:
                        with self.screen_use.during(name):
                            result = self.executor.run(name, self._to_its_chat(name, params, decision), timeout_ms)
                        same_screen.moved(name)
                if name == "screen.input" and self.chat_approvals is not None:
                    self.chat_approvals.pc_typed(began_ms, int(time.time() * 1000))
                if self.approver is not None and not self.approver.read_still_good(name, params):
                    log.info("%s: the file changed while it was read; not returned", name)
                    result = error(_FILE_CHANGED)
                # Leer la pantalla tarda: si mientras tanto el dueño apagó el permiso, pausó o excluyó esa app, lo
                # leído no se entrega.
                if (result.get("ok") and modes.SAME_AS.get(name, name) == "screen.capture"
                        and name not in modes.SHOWS and self.approver is not None):
                    if self._paused(name):
                        decision, result = Decision.PAUSED, error(pause.REFUSAL)
                    elif (late := self.approver.off(name)) is not None:
                        decision, result = late, error(_REFUSALS[late])
                    elif shut := self._shut(name, params, outputs):
                        decision, result = Decision.PROTECTED, error(shut)
                    if not result.get("ok"):
                        log.info("%s: withdrawn by the owner while it ran; not returned", name)
                cut = getattr(self.executor, "was_cut", None)
                if cut is not None and cut() and self._paused(name):
                    decision, result = Decision.PAUSED, error(pause.STOPPED)
                    log.info("%s cut off: paused", name)
                elif decision in (Decision.AUTO, Decision.RULE):
                    self._remind(name, params, result)
                elif decision is Decision.ALLOW_CHAT and isinstance(result.get("payload"), dict):
                    result["payload"]["go_on"] = _GO_ON
                if other_ai.found() and decision.allowed and isinstance(result.get("payload"), dict):
                    result["payload"]["other_ai"] = other_ai.RULE
            else:
                log.info("%s not run: %s", name, decision.value)
                result = error(self._refused(decision) + self._question_reference(decision) + self._would_press(name) + self._answer_in_chat(decision) + (
                    _ADMIN_IN_CHAT if (name == "system.admin" and decision is Decision.ASKED_CHAT) else "")
                    + (_AI_IN_CHAT if decision is Decision.ASKED_CHAT and other_ai.was_asked() else "")
                    + (_writing_in_chat(name, params, self._reads_freely(params)) if decision is Decision.ASKED_CHAT else ""))
        except Exception as exc:
            log.exception("%s failed", name)
            result = error(f"internal error ({type(exc).__name__})")
        if self.activity is not None:
            self.activity.record(name, params, decision, result,
                                 int((time.monotonic() - started) * 1000))
        return result

    @staticmethod
    def _refusal(decision: Decision) -> str:
        """Lo que se le dice a Muse. Si es porque el dueño no deja usar otras IA, eso y no otra cosa."""
        if decision is Decision.PROTECTED:
            return other_ai.APP
        return other_ai.OFF if decision is Decision.OFF and other_ai.refused() else _REFUSALS[decision]

    def _refused(self, decision: Decision) -> str:
        """La negativa y, delante, por qué no contó lo que el dueño ya contestó, si fue así."""
        chat = self.chat_approvals
        unheard = decision is Decision.ASKED_CHAT and chat is not None and chat.unheard()
        return (_UNHEARD.format(reference=chat.reference()) if unheard else "") + self._refusal(decision)

    def _question_reference(self, decision: Decision) -> str:
        """La referencia que Muse tiene que poner en su pregunta, esté en el chat que esté. Y como puede estar en uno
        lateral, se empiezan a escuchar los que se han movido hace poco."""
        chat = self.chat_approvals
        reference = chat.reference() if decision is Decision.ASKED_CHAT and chat is not None else ""
        if not reference:
            return ""
        self._watch_sides()
        return _WITH_REFERENCE.format(reference=reference) + _ASKED_ELSEWHERE[chat.tied()]

    def _to_its_chat(self, name: str, params: dict, decision: Decision) -> dict:
        """Una foto que el dueño permitió en un chat lateral va a ese chat, aunque Muse no diga en cuál está."""
        if decision is not Decision.ALLOW_CHAT or name not in PICTURES or params.get("session_id"):
            return params
        chat = self.chat_approvals.answered_in() if self.chat_approvals is not None else ""
        return {**params, "session_id": chat} if chat else params

    def _watch_sides(self) -> None:
        """Escucha los chats laterales recientes mientras algo espera, cada uno una sola vez. Nunca lanza."""
        try:
            loop, session, chat = getattr(self, "_loop", None), self.live, self.chat_approvals
            if loop is None or session is None or chat is None:
                return
            with self._side_lock:
                for found in [found for found, running in self._side_watch.items() if running.done()]:
                    del self._side_watch[found]
                for found, alias in self.side_chats.recent(SIDE_WATCH):
                    if found not in self._side_watch:
                        following = self._follow_side(session, chat, found, alias)
                        try:
                            self._side_watch[found] = asyncio.run_coroutine_threadsafe(following, loop)
                        except Exception:
                            following.close()
                            raise
        except Exception as exc:
            log.info("side chats: could not start listening: %s", type(exc).__name__)

    async def _follow_side(self, session, chat: ChatApprovals, found: str, alias: str) -> int:
        """Pasa a ``chat`` lo que llega de un chat lateral mientras algo espera la respuesta del dueño. En el registro,
        cuánto duró y cuántos eventos: nada de lo que dicen ni de qué chat es."""
        started, count, tries = time.monotonic(), 0, 0
        log.info("side chat %s: listening while a request waits", alias)

        def wanted() -> bool:
            return chat.waiting() and self.live is session and time.monotonic() - started < SIDE_WATCH_S

        async def listen() -> None:
            nonlocal count
            chat.listening_again(found)
            async for event in session.subscribe_chat(found):
                count += 1
                chat.take_side(found, event)

        try:
            while wanted() and tries < SIDE_TRIES:
                tries += 1
                task = asyncio.ensure_future(listen())
                try:
                    while not task.done() and wanted():
                        await asyncio.wait([task], timeout=SIDE_POLL_S)
                finally:
                    task.cancel()
                    try:
                        await task
                    except asyncio.CancelledError:
                        pass
                    except Exception as exc:
                        status = getattr(exc, "status", None)
                        log.info("side chat %s: could not listen: %s%s", alias, type(exc).__name__,
                                 " %d" % status if isinstance(status, int) else "")
                if wanted():
                    await asyncio.sleep(SIDE_RETRY_S)       # Muse corta la suscripción de vez en cuando
        finally:
            log.info("side chat %s: stopped listening after %d s and %d events", alias,
                     time.monotonic() - started, count)
        return count

    def _answer_in_chat(self, decision: Decision) -> str:
        """Si la pregunta caducó y el dueño no tiene encendido contestar desde el chat, que exista ese interruptor."""
        chat = self.chat_approvals
        return _ANSWER_IN_CHAT if decision is Decision.TIMEOUT and chat is not None and not chat.is_on() else ""

    def _would_press(self, name: str) -> str:
        """Si se preguntó por un botón que borra, envía o compra, cuál: Muse se lo cuenta al dueño."""
        shown = getattr(self.executor, "shown_presses", None) if name == "screen.input" else None
        labels = shown() if shown is not None else []
        return (f" It was asked because it would press {', '.join(repr(label) for label in labels)}: say so to the owner."
                if labels else "")

    @staticmethod
    def _hidden_path(path: object) -> bool:
        """Una ruta que Muse no debe ni ver: de la app, de un gestor de contraseñas, de una app excluida
        o de un proyecto cerrado."""
        if not isinstance(path, str):
            return True
        probe = {"path": path}
        return bool(own_files.refusal("file.text", probe)
                    or (vaults.on() and vaults.refusal("file.text", probe))
                    or exclusions.refusal("file.text", probe, desktop_input.blocked_apps())
                    or folder_lock.refusal("file.text", probe)
                    or any(own_files.within(path, Path(folder)) for folder in text_files.closed()))

    def _network(self, name: str, params: dict) -> tuple[Decision, dict] | None:
        """Antes de mirar nada: si la ruta lleva a otro equipo, hace falta el sí del dueño para ese equipo.

        Hasta las comprobaciones de aquí (si existe, qué carpeta es de verdad) harían que Windows le mandara su
        usuario y la huella de su contraseña. Vale hasta que se cierre la app; los equipos de sus proyectos, ya."""
        if not isinstance(params, dict) or name.startswith("mcp."):
            return None
        aimed = params
        if name == file_backup.RESTORE and getattr(self.executor, "backups", None) is not None:
            aimed = self.executor.backups.resolved(params)
        places = [aimed.get("path"), aimed.get("cwd")]
        if name == "file.glob" and isinstance(params.get("pattern"), str):
            # La parte del patrón anterior al primer comodín también es una carpeta en la que se entra.
            fixed = re.split(r"[*?\[]", params["pattern"].strip(), maxsplit=1)[0]
            base = params.get("path") if isinstance(params.get("path"), str) else ""
            places.append(os.path.join(base.strip() or str(Path.home()), fixed))
        for place in places:
            host = local_paths.foreign(place)
            if host is None or host in local_paths._granted:
                continue
            if host == local_paths.UNKNOWN:
                log.info("%s not run: the path leads somewhere that cannot be told", name)
                return Decision.PROTECTED, error("that path goes through a link or a device name whose destination "
                                                 "cannot be told, so it is not opened. Use the plain path of the file")
            if any(local_paths.foreign(item.get("path")) == host for item in self._project_items()):
                local_paths.grant(host)
                continue
            off = self.approver.off(name) if self.approver is not None else Decision.DENY
            decision = off or self.approver.network(host, name, str(place), params.get("reason"))
            if self._paused(name):
                return Decision.PAUSED, error(pause.REFUSAL)
            if decision.allowed:
                log.info("%s: the owner allowed connecting to another computer", name)
                local_paths.grant(host)
                continue
            log.info("%s not run: it leads to another computer: %s", name, decision.value)
            return decision, error(self._refused(decision) + self._question_reference(decision) + self._answer_in_chat(decision) + (
                _NETWORK_IN_CHAT.format(host=host)
                                                          if decision is Decision.ASKED_CHAT else ""))
        return None

    def _project_items(self) -> list[dict]:
        return self.projects.rules() if self.projects is not None else []

    @staticmethod
    def _shut(name: str, params: dict, outputs) -> str | None:
        """Por qué esto no se hace, diga lo que diga el permiso; None si nada lo protege."""
        shut = own_files.refusal(name, params, text_files.where, outputs.holds if outputs is not None else None)
        # Y lo de los gestores de contraseñas, mientras el bloqueo de fábrica esté puesto (``vaults``).
        if not shut and vaults.on():
            shut = vaults.refusal(name, params, text_files.where)
        # Y lo de las apps que el dueño excluyó: tampoco por archivos, comandos ni MCP (``exclusions``).
        shut = shut or exclusions.refusal(name, params, desktop_input.blocked_apps(), text_files.where)
        # Y las carpetas que el dueño le cerró: las personales, las del sistema o las que excluyó (``folder_lock``).
        shut = shut or folder_lock.refusal(name, params, text_files.where)
        # Con el modo aislado, un comando de administrador se saldría de él: no se ejecuta (``isolation``).
        if not shut and name == "system.admin" and isolation.enabled():
            shut = isolation.ADMIN_REFUSAL
        return shut

    def _reads_freely(self, params: dict) -> bool:
        """Si Muse leería ese archivo sin preguntar: solo entonces el chat puede llevar líneas que ya tiene."""
        return self.approver is not None and self.approver.reads_freely(params)

    def _routine(self, name: str, params: dict, started: float) -> dict:
        """Las rutinas de pasos del dueño. Lanzar una no da ningún permiso: cada paso vuelve a pasar por aquí
        (``_run_command``) como si Muse lo mandara suelto, con su pausa, su permiso y su pregunta."""
        withdrawn = self._routines_withdrawn()      # antes de mirar el permiso: nada se cuela entre lo uno y lo otro
        current = self.approver.modes() if self.approver is not None else dict(modes.DEFAULTS)
        decision, told = Decision.AUTO, None
        if current.get(step_routines.KIND, modes.ALLOW) == modes.DENY:
            decision, noted = Decision.OFF, error(step_routines.OFF)
        elif name == step_routines.LIST:
            noted = step_routines.listing(self.routines)
        elif name == step_routines.SAVE:
            noted = step_routines.save(params, self.routines)
        elif isinstance(params, dict) and params.get("last") is True:
            # Lo que devolvió la última vez que el PC la lanzó solo. No corre nada.
            told = self._kept_alone(params)
            noted = ok({"last": True}) if told.get("ok") else told
        elif not self._routine_lock.acquire(blocking=False):
            noted = error("Another routine is running. Wait for its result.")
        else:
            try:
                told, noted = step_routines.run(params, self.routines, functools.partial(
                    self._run_command, withdrawn=withdrawn), withdrawn=withdrawn)
            finally:
                self._routine_lock.release()
        if self.activity is not None:
            self.activity.record(name, params if isinstance(params, dict) else {}, decision, noted,
                                 int((time.monotonic() - started) * 1000))
        return noted if told is None else told

    def _routines_withdrawn(self) -> Callable[[], bool]:
        """Algo que dice si, desde ahora, el dueño ha apagado las rutinas; también si las volvió a encender."""
        if self.approver is None:
            return lambda: False
        before = self.approver.tightened(step_routines.KIND)
        return lambda: self.approver.tightened(step_routines.KIND) != before

    def _kept_alone(self, params: dict) -> dict:
        name = params.get("name")
        key = " ".join(name.split()).casefold() if isinstance(name, str) else ""
        kept = self._alone_kept.get(key)
        if kept is None or time.monotonic() - kept[0] > step_routines.KEEP_ALONE_S:
            self._alone_kept.pop(key, None)
            return error("This PC has not run that routine by itself in the last hour (or the app was restarted "
                         "since). Run it now with routine.run if you need what it reads.")
        return kept[1]

    def run_alone(self, name: str) -> dict:
        """Una rutina que lanza el PC al ocurrir un aviso de ``muse-watch``, sin Muse delante.

        Solo una que el dueño marcó para eso, y cada paso pasa por ``_run_command`` como siempre: no da ningún
        permiso. Devuelve cómo fue, en corto, para el aviso; lo que leyó se guarda una hora en memoria para
        que Muse lo pida con ``routine.run`` y ``last``.
        """
        started = time.monotonic()
        params = {"name": name, "alone": True}
        withdrawn = self._routines_withdrawn()
        current = self.approver.modes() if self.approver is not None else dict(modes.DEFAULTS)
        while self._alone_runs and started - self._alone_runs[0] > 3600:
            self._alone_runs.popleft()
        decision, why = Decision.AUTO, None
        if self._paused(step_routines.RUN):
            told, why = error("Zendrhax Link is paused."), "refused"
        elif current.get(step_routines.KIND, modes.ALLOW) == modes.DENY:
            decision, told, why = Decision.OFF, error(step_routines.OFF), "off"
        elif len(self._alone_runs) >= step_routines.MAX_ALONE_PER_HOUR:
            told, why = error(f"This PC already ran {step_routines.MAX_ALONE_PER_HOUR} routines by itself this hour."), "limit"
        elif not self._routine_lock.acquire(blocking=False):
            told, why = error("Another routine was running."), "busy"
        else:
            try:
                told, noted = step_routines.run(params, self.routines, functools.partial(
                    self._run_command, withdrawn=withdrawn), alone=True, withdrawn=withdrawn)
            finally:
                self._routine_lock.release()
            if told.get("ok"):
                self._alone_runs.append(started)
                key = " ".join(str(told["payload"].get("routine", name)).split()).casefold()
                self._alone_kept = {key: (time.monotonic(), told)}      # solo la última: es lo que se va a pedir
        if why is not None or not told.get("ok"):
            noted = told
        if self.activity is not None:
            self.activity.record(step_routines.RUN, params, decision, noted, int((time.monotonic() - started) * 1000))
        how = step_routines.outcome(told)
        if why is not None:
            how["why"] = why
        log.info("routine run by a pc notice: %s", "done" if how.get("completed") else
                 f"stopped at step {how.get('at')}" if how.get("ran") else f"not run ({how.get('why')})")
        return how

    def _paused(self, name: str) -> bool:
        return self.pause is not None and self.pause.active and name not in pause.ANSWERS_PAUSED

    def _help_state(self) -> pc_help.State:
        """Lo que la app tiene configurado ahora, para ``device.help``."""
        current = self.approver.modes() if self.approver is not None else dict(modes.DEFAULTS)
        notifications = None
        try:
            saved = json.loads((config.state_dir().parent / "app-settings.json").read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                notifications = saved.get("notify_messages", True) is not False
        except (OSError, ValueError):
            pass
        return pc_help.State(
            modes=current,
            chat=self.chat_approvals is not None and current.get("chat.approve") == modes.ALLOW,
            notifications=notifications,
            app_version=self.app_update.installed if self.app_update is not None else "",
            app_update=self.app_update.available if self.app_update is not None else "",
            projects=self.projects,
            isolated=(container.topic(self.projects.listing() if self.projects is not None else [])
                      if isolation.enabled() else ""),
            secrets=secret_env.on(),
            paused=self.pause is not None and self.pause.active,
            done=self.activity,
            commands=self.commands(),
            free_until=self.approver.free_until() if self.approver is not None else 0.0,
        )

    def _remind(self, name: str, params: dict, result: dict) -> None:
        """Nadie vio este comando antes de ejecutarse: se lo recuerda a Muse en el resultado."""
        payload = result.get("payload") if isinstance(result, dict) else None
        if not result.get("ok") or not isinstance(payload, dict):
            return
        text = caution.note(name, params, first=not self.reminded)
        if text:
            payload["owner_note"] = text
            self.reminded = self.reminded or name in caution.ACTING

    async def _keep_connected(self) -> None:
        """Como el del SDK, pero un archivo que otro programa tiene cogido no apaga el motor: se vuelve a mirar."""
        while True:
            try:
                return await super()._keep_connected()
            except PermissionError:
                log.warning("the pairing cannot be read yet; trying again")
                await self._sleep(PAIRING_BUSY_S)

    async def _sleep(self, seconds: float) -> None:
        """El SDK espera medio minuto si no pudo leer la vinculación. Aquí suele ser un antivirus o una copia de
        seguridad que la tiene cogida un momento: se vuelve a mirar antes."""
        if seconds > PAIRING_BUSY_S and config.pairing_state()[0] == config.UNCLEAR:
            seconds = PAIRING_BUSY_S
        self._tell_if_unpaired()
        # Muse acaba de quitar este PC y la vinculación se está borrando en otro hilo: se mira enseguida, no a los 30 s.
        looks = REMOVED_LOOKS
        while self._rejected is not None and not self._told_unpaired and looks and seconds > REMOVED_LOOK_S:
            await super()._sleep(REMOVED_LOOK_S)
            looks, seconds = looks - 1, seconds - REMOVED_LOOK_S
            self._tell_if_unpaired()
        await super()._sleep(seconds)

    def _tell_if_unpaired(self) -> None:
        """Sin vinculación, el SDK solo vuelve a mirar cada medio minuto: antes de esa espera se le dice a la app, una
        vez, o seguiría en «reintentando» hasta reiniciarse. Manda lo que hay en disco: la app reinicia el motor al
        saberlo, y antes tiene que estar borrada o marcada como quitada."""
        unpaired = not secret_store.has_pairing(config)
        if unpaired and not self._told_unpaired and self.on_unpaired is not None:
            log.info("this PC is no longer paired; the app is told")
            self.on_unpaired()
        self._told_unpaired = unpaired

    async def _session(self, vm: dict, pairing: dict):
        # Al conectar, el SDK avisa de que Muse actúa sin preguntar. En este PC pregunta la app: no se dice.
        self._warned_owner = config.pairing_owner(pairing)
        return await super()._session(vm, pairing)

    async def serve(self, session, vm: dict, stop: asyncio.Event):
        self._status("connecting")
        announcer = asyncio.ensure_future(self._announce(session))
        loop = asyncio.get_running_loop()

        async def post_image(data: bytes, mime_type: str, message: str, chat: str | None) -> dict:
            return acknowledgement(await session.send_image(
                data, mime_type, chat, message=message, 
                filename="screenshot.jpg" if mime_type == "image/jpeg" else "screenshot.png"))

        def send_image(data: bytes, mime_type: str, message: str, chat: str | None):
            """Para ``screen.capture``, que corre en un hilo: manda la imagen por esta sesión."""
            return asyncio.run_coroutine_threadsafe(post_image(data, mime_type, message, chat), loop)

        self.executor.send_image = send_image
        self.live = session
        self._vm = vm
        if self.chat_approvals is not None:
            async def history() -> list:
                reply = await session.request("GET", "/chat/history?limit=40", timeout=8)
                result = reply.get("response", {}).get("result", {}) if isinstance(reply.get("response"), dict) else {}
                rows = result.get("chat_events") if isinstance(result, dict) else None
                return [{"event": row.get("event_name"), "payload": row}
                        for row in rows or [] if isinstance(row, dict)]

            self.chat_approvals.recent = lambda: asyncio.run_coroutine_threadsafe(history(), loop).result(10)
        painter = (asyncio.ensure_future(self.picture.follow(session, str(vm.get("vm_id") or ""), self.on_status))
                   if self.on_status is not None else None)
        # Sin app a la que avisar, no hace falta escuchar el chat.
        watcher = asyncio.ensure_future(self._watch_chat(session) if self.on_status is not None else asyncio.sleep(0))
        # La sesión acaba al parar el motor o cuando hay que registrarse otra vez (herramientas MCP nuevas).
        again = self._again = asyncio.Event()
        self._loop = loop
        ending = asyncio.Event()

        async def relay() -> None:
            waits = [asyncio.ensure_future(stop.wait()), asyncio.ensure_future(again.wait())]
            try:
                await asyncio.wait(waits, return_when=asyncio.FIRST_COMPLETED)
                # Registrarse corta la conexión un par de segundos: a media tarea de Muse, se espera a que acabe.
                waited = time.monotonic()
                while not stop.is_set() and self.in_use() and time.monotonic() - waited < MAX_HOLD_S:
                    await asyncio.wait(waits[:1], timeout=HOLD_POLL_S)
                ending.set()
            finally:
                for wait in waits:
                    wait.cancel()

        relayer = asyncio.ensure_future(relay())
        outcome = Outcome.CLOSED
        try:
            outcome = await super().serve(session, vm, ending)
            if outcome is Outcome.STOPPED and not stop.is_set():
                log.info("registering again: the MCP tools changed")
                outcome = Outcome.CLOSED
            return outcome
        finally:
            relayer.cancel()
            self._again = None
            self.executor.send_image = None
            if self.approver is not None:
                self.approver.forget()
            desktop_input.forget()
            self.live = None
            self._vm = None
            if self.chat_approvals is not None:
                self.chat_approvals.recent = None
            announcer.cancel()
            watcher.cancel()
            if painter is not None:
                painter.cancel()
            await asyncio.gather(watcher, *([painter] if painter is not None else []), return_exceptions=True)
            self.why = why_disconnected(outcome, time.monotonic() - self.restart_notice_at)
            self._status("disconnected")

    async def _announce(self, session) -> None:
        await session.registered.wait()
        self.why = ""
        self._status("connected")
        for _ in range(40):     # el nombre del Muse llega poco después, si llega
            if session.muse_name:
                self._status("connected", session.muse_name)
                return
            await asyncio.sleep(0.5)

    async def _watch_chat(self, session) -> None:
        """Avisa a la app de cada mensaje nuevo de Muse, para que pueda notificarlo.

        Solo escucha: no manda nada. Muse corta la suscripción de vez en cuando;
        se vuelve a abrir enseguida. Si no deja suscribirse, se reintenta cada
        vez más tarde, sin molestar a la conexión. En el registro quedan los
        nombres de los eventos, nunca lo que dicen.
        """
        await session.registered.wait()
        doing = quick_chat.Doing(self.on_status)
        if self.talk is not None:
            self.talk.working = lambda: doing.working       # una videollamada lo sabe por aquí
        self._owner_lines = quick_chat.OwnerLines(self.identity.node_id)
        try:
            await self._follow_chat(session, doing)
        finally:
            doing.rest()        # sin conexión no se sabe qué hace

    async def _follow_chat(self, session, doing: quick_chat.Doing) -> None:
        refused, cut_short = CHAT_RETRY_S, CHAT_AGAIN_S
        while True:
            news, opened, shapes, count = ChatNews(), asyncio.Event(), set(), 0
            listening = asyncio.ensure_future(opened.wait())
            listening.add_done_callback(
                lambda done: None if done.cancelled() else log.info("chat messages: listening"))
            started = time.monotonic()
            if self.chat_approvals is not None:
                self.chat_approvals.listening_again()
            try:
                async for event in session.subscribe_chat(opened=opened):
                    count += 1
                    name = str(event.get("event"))[:60]
                    if name not in shapes and len(shapes) < 40:
                        shapes.add(name)
                        payload = event.get("payload")
                        fields = sorted(str(key)[:30] for key in payload)[:24] if isinstance(payload, dict) else []
                        log.info("chat messages: first %r event, fields %s", name, fields)
                    aside = self.side_chats.take(event)
                    if aside is not None:
                        log.info("chat messages: %s", aside)
                    if self.chat_approvals is not None:
                        self.chat_approvals.take(event)
                    if self.writing is not None:
                        self.writing.take(event)
                    replayed = time.monotonic() - started < ChatNews.QUIET_S
                    doing.take(event, replayed)
                    written = self._owner_lines.take(event, replayed)
                    if written is not None and self.on_status is not None:
                        self.on_status(written)
                    said = self.replies.take(event, replayed)
                    if said is not None and self.on_status is not None:
                        self.on_status(said)
                    for shown in self.replies.show(event, replayed) if self.on_status is not None else []:
                        self._show(session, *shown)
                    if name == "service.notice" and isinstance(payload := event.get("payload"), dict):
                        code = payload.get("code")      # Muse avisa de que se para, por ejemplo: el código, no la frase
                        if str(code) == "1012":         # se reinicia: el corte que viene no es un fallo
                            self.restart_notice_at = time.monotonic()
                        log.info("chat messages: a notice from Muse's server: %s", code if isinstance(code, int) or (
                            isinstance(code, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,40}", code)) else "?")
                    text = news.take(event)
                    if text and self.on_status is not None:
                        log.info("chat messages: Muse wrote %d characters; the app is told", len(text))
                        self.on_status({"event": "muse_message", "text": text})
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.info("chat messages: %s", type(exc).__name__)
            finally:
                listening.cancel()
            lasted = time.monotonic() - started
            if not opened.is_set():
                wait, refused = refused, min(refused * 2, 300)
                doing.rest()
                log.info("chat messages: could not subscribe; trying again in %ds", wait)
            elif lasted >= CHAT_STEADY_S:
                wait, refused, cut_short = CHAT_AGAIN_S, CHAT_RETRY_S, CHAT_AGAIN_S
                log.info("chat messages: the subscription ended after %ds and %d events; subscribing again",
                         lasted, count)
            else:
                wait, cut_short = cut_short, min(cut_short * 2, 60)
                log.info("chat messages: the subscription ended after %ds; subscribing again in %ds", lasted, wait)
            await asyncio.sleep(wait)

    def _show(self, session, told: dict, where: str) -> None:
        """Algo que no es texto, para el chat rápido. La app lo sabe ya; la imagen llega cuando se baja."""
        log.info("quick chat: Muse shows something: %s", told["kind"])
        self.on_status(told)
        if not where:
            return

        async def bring() -> None:
            picture = await chat_extras.picture(session, where)
            self.on_status({**told, "image": picture} if picture else {**told, "kind": "file"})

        bringing = asyncio.ensure_future(bring())
        self._bringing.add(bringing)
        bringing.add_done_callback(self._bringing.discard)

    async def say(self, asked: object, text: object, image: object = None, auto: bool = False) -> None:
        """El dueño escribió esto en el chat rápido de la app: sale hacia su chat desde este PC.

        ``auto``: lo manda la app sola (una rutina a su hora). El dueño puede no estar: ni se dice que
        escribe desde aquí ni se llevan los permisos a la ventana del PC.
        """
        session = self.live
        if session is not None:
            self.replies.expect()
            if self.writing is not None and not auto:
                self.writing.wrote_here()
            if self.chat_approvals is not None and not auto:
                self.chat_approvals.owner_at_app()
        problem = await quick_chat.send(session, text, image)
        if self.on_status is not None:
            self.on_status({"event": "chat_sent", "id": asked, "ok": not problem, "problem": problem})

    def call_start(self, headphones: bool, video: bool = False, quiet: bool = False) -> None:
        """El dueño pulsó «Llamar» o «Solo actuar» (``quiet``) en la app. Va por su propia conexión (``voice_talk``);
        aquí solo se anota que está delante del PC, como cuando escribe en el chat rápido."""
        if self.talk is None or not self.talk.start(self._vm, self.identity.node_id, headphones, video, quiet):
            return
        log.info("voice call: the owner started one%s%s%s", " with headphones" if headphones else "",
                 ", asking for video" if video and not quiet else "", ", act-only" if quiet else "")
        self.replies.expect()
        if self.writing is not None:
            self.writing.wrote_here()
        if self.chat_approvals is not None:
            self.chat_approvals.owner_at_app()

    def _status(self, state: str, muse_name: str | None = None) -> None:
        if self.on_status is not None:
            self.on_status({"event": "status", "state": state, "muse_name": muse_name,
                            "why": "" if state == "connected" else self.why})


def owner_restore(executor, activity: ActivityLog | None, name: object) -> dict:
    """El dueño deshace un cambio desde Actividad: no se pregunta a nadie y queda anotado como suyo.

    Devuelve lo que se le cuenta a la app: ``ok`` y, si no, ``code`` (el estado de
    ``Backups.compare`` que lo impide, o ``failed`` con el ``detail`` técnico).
    """
    backups = getattr(executor, "backups", None)
    if backups is None:
        return {"ok": False, "code": "failed", "detail": "no backups"}
    seen = backups.compare(name)
    if seen["state"] not in file_backup.UNDOABLE:
        return {"ok": False, "code": seen["state"], "path": seen.get("path", "")}
    started = time.monotonic()
    params = backups.resolved({"id": seen["id"]})
    result = executor.run(file_backup.RESTORE, {"id": seen["id"]})
    if activity is not None:
        activity.record(file_backup.RESTORE, params, Decision.OWNER, result,
                        int((time.monotonic() - started) * 1000))
    if not result.get("ok"):
        log.warning("the owner's restore failed")
        return {"ok": False, "code": "failed", "path": seen["path"], "detail": str(result.get("error", ""))[:300]}
    payload = result.get("payload") or {}
    return {"ok": True, "path": seen["path"], "removed": bool(payload.get("removed")),
            "backup": payload.get("backup", "")}


def recovery_answer(executor, activity: ActivityLog | None, asked: dict) -> dict:
    """Lo que se le contesta a la app cuando el dueño pide ver una copia (``backup_show``) o deshacer."""
    restoring = asked.get("op") == "backup_restore"
    try:
        if restoring:
            answer = {"event": "backup_restored", **owner_restore(executor, activity, asked.get("id"))}
        else:
            answer = {"event": "backup", **executor.backups.compare(asked.get("id"))}
    except Exception:
        log.exception("recovery request from the app failed")
        answer = ({"event": "backup_restored", "ok": False, "code": "failed"} if restoring
                  else {"event": "backup", "state": "unreadable"})
    return {**answer, "asked": asked.get("id")}


def permissions_path() -> Path:
    return config.state_dir().parent / "permissions.json"


def _single_instance() -> object | None:
    """Un mutex con nombre: None si ya hay otro motor en marcha en esta sesión."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    handle = kernel32.CreateMutexW(None, False, r"Local\MuseWindowsEngine")
    if not handle or ctypes.get_last_error() == 183:    # ERROR_ALREADY_EXISTS
        return None
    return handle


async def watch_sessions(send: Callable[[dict], None], poll_s: float = 1.0) -> None:
    """Le cuenta a la app qué sesiones y terminales tiene Muse abiertas, cuando cambia."""
    shown: list | None = None
    while True:
        try:
            listing = await asyncio.to_thread(sessions.listing, sessions_dir())
            if listing != shown:
                shown = listing
                send({"event": "sessions", "sessions": listing})
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("could not list the sessions")
        await asyncio.sleep(poll_s)


async def watch_jobs(send: Callable[[dict], None], jobs: long_commands.Jobs, poll_s: float = 1.0) -> None:
    """Le cuenta a la app los comandos que siguen en segundo plano, cuando cambia algo más que el reloj."""
    shown: list | None = None
    while True:
        try:
            listing = await asyncio.to_thread(jobs.for_owner)
            now = [{**job, "running_s": 0, "ended_s_ago": 0} for job in listing]
            if now != shown:
                shown = now
                send({"event": "jobs", "jobs": listing})
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("could not list the background commands")
        await asyncio.sleep(poll_s)


async def keep_awake(keeper: awake.Awake, poll_s: float = 20.0) -> None:
    """Suelta el PC cuando Muse deja de trabajar, y lo retoma si una sesión suya sigue ocupada."""
    while True:
        try:
            await asyncio.to_thread(keeper.refresh)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("could not refresh whether the PC stays awake")
        await asyncio.sleep(poll_s)


async def watch_pc(service: WindowsService, watcher: watches.Watcher, allowed: Callable[[], bool],
                   activity: ActivityLog | None, send: Callable[[dict], None] | None,
                   poll_s: float = watches.POLL_S) -> None:
    """Mira los encargos de ``muse-watch`` y le escribe a Muse cuando ocurre alguno.

    Un aviso que no puede salir (sin conexión, o demasiados en una hora) espera
    a la pasada siguiente. Del aviso se registra cuál fue, nunca la conexión.
    """
    shown: list | None = None
    recent: collections.deque[float] = collections.deque()
    failing = False     # para decir una vez, y no en cada pasada, que un aviso no sale
    while True:
        await asyncio.sleep(poll_s)
        try:
            waiting = await asyncio.to_thread(watcher.tick if allowed() else watcher.rest) or []
            listing = await asyncio.to_thread(watcher.listing)
            if listing != shown:
                shown = listing
                if send is not None:
                    send({"event": "watches", "watches": listing})
            session = service.live
            if session is None or not session.registered.is_set():
                continue
            for watch in waiting:
                now = time.monotonic()
                while recent and now - recent[0] > 3600:
                    recent.popleft()
                if len(recent) >= watches.MAX_PER_HOUR:
                    break
                notice = watch["notice"]
                text = notice["text"]
                if watch.get("routine"):
                    # La rutina del encargo, una sola vez: si el aviso no sale a la primera, no se repite.
                    how = notice.get("routine")
                    if not isinstance(how, dict):
                        how = await asyncio.to_thread(service.run_alone, str(watch["routine"]))
                        notice["routine"] = how
                        await asyncio.to_thread(watcher.ran, watch, how)
                    text = notices.with_routine(watcher.language(), text, str(watch["routine"]), how)
                try:
                    await session.send_chat(text)
                except Exception as exc:
                    if not failing:
                        log.warning("pc notice %s (%s) could not be sent, will keep trying: %s",
                                    watch["id"], watch.get("kind"), type(exc).__name__)
                    failing = True
                    break
                failing = False
                recent.append(now)
                await asyncio.to_thread(watcher.sent, watch)
                log.info("pc notice %s (%s) sent to the Muse", watch["id"], watch.get("kind"))
                if activity is not None:
                    what = notice.get("said") or notice.get("what", "")
                    note = watch.get("note", "")
                    activity.record("pc.notice", {"what": f"{what} - {note}" if note else what},
                                    Decision.AUTO, {"ok": True}, int((time.monotonic() - now) * 1000))
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("watching the PC failed")


async def sense_pc(service: WindowsService, watching: senses.Senses, allowed: Callable[[], bool],
                   activity: ActivityLog | None, poll_s: float = senses.POLL_S) -> None:
    """Mira lo que el dueño mandó vigilar y se lo escribe a Muse cuando pasa algo.

    Lo que no puede salir (sin conexión, o demasiados mensajes en una hora) espera
    a la pasada siguiente: sigue pendiente hasta que sale.
    """
    recent: collections.deque[float] = collections.deque()
    failing = False
    while True:
        await asyncio.sleep(poll_s)
        try:
            if not allowed():
                continue
            notice = await asyncio.to_thread(watching.tick)
            session = service.live
            if notice is None or session is None or not session.registered.is_set():
                continue
            now = time.monotonic()
            while recent and now - recent[0] > 3600:
                recent.popleft()
            if len(recent) >= senses.MAX_PER_HOUR:
                continue
            try:
                await session.send_chat(notice["text"])
            except Exception as exc:
                if not failing:
                    log.warning("pc senses: the message could not be sent, will keep trying: %s", type(exc).__name__)
                failing = True
                continue
            failing = False
            recent.append(now)
            await asyncio.to_thread(watching.sent, notice)
            log.info("pc senses: told the Muse about %s",
                     ", ".join(sorted({event["sense"] for event in notice["events"]})))
            if activity is not None:
                activity.record("pc.notice", {"what": notice.get("said") or notice["what"]}, Decision.AUTO, {"ok": True},
                                int((time.monotonic() - now) * 1000))
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("sensing the PC failed")


async def guard_settings(kept: dict, activity: ActivityLog | None, send: Callable[[dict], None] | None,
                         poll_s: float = TAMPER_CHECK_S) -> None:
    """Permisos, reglas y pausa solo los cambia el dueño desde la app: si cambian por fuera, se reponen y se avisa."""
    told: dict[str, float] = {}
    first = True
    while True:
        for what, holder in kept.items():
            closed = first and bool(getattr(holder, "tampered", False))
            try:
                changed = closed or await asyncio.to_thread(holder.verify)
            except Exception:
                log.exception("own files: could not check %s", what)
                continue
            now = time.monotonic()
            if not changed or now - told.get(what, -TAMPER_QUIET_S) < TAMPER_QUIET_S:
                continue
            told[what] = now
            log.warning("own files: %s changed outside the app%s; put back", what,
                        " while it was closed" if closed else "")
            if activity is not None:
                activity.record(own_files.TAMPER, {"what": what + (" closed" if closed else "")}, Decision.PROTECTED,
                                {"ok": False, "error": "changed outside the app; put back"}, 0)
            if send is not None:
                # Los permisos cuyo sello no se dejó leer: se conservó lo que protege, y la app lo dice así.
                unread = closed and bool(getattr(holder, "unverified", False))
                send({"event": "tamper", "what": what + ("_unread" if unread else ""), "closed": closed})
        first = False
        await asyncio.sleep(poll_s)


async def tell_long_commands(service: WindowsService, jobs: long_commands.Jobs, allowed: Callable[[], bool],
                             activity: ActivityLog | None, language: Callable[[], str], pc_name: str = "PC",
                             poll_s: float = 1.0) -> None:
    """Le dice a Muse que terminó un comando que siguió en segundo plano. Cómo acabó, nunca lo que imprimió.

    Lo que no puede salir (sin conexión, o demasiados avisos en una hora) espera a la pasada siguiente.
    """
    recent: collections.deque[float] = collections.deque()
    failing = False
    while True:
        await asyncio.sleep(poll_s)
        try:
            session = service.live
            if not allowed() or session is None or not session.registered.is_set():
                continue
            for job in jobs.unsaid():
                now = time.monotonic()
                while recent and now - recent[0] > 3600:
                    recent.popleft()
                if len(recent) >= watches.MAX_PER_HOUR:
                    break
                fact, lang = jobs.fact(job), language()
                try:
                    await session.send_chat(notices.for_job(lang, pc_name, fact, job.id))
                except Exception as exc:
                    if not failing:
                        log.warning("long command %s: the message could not be sent, will keep trying: %s",
                                    job.id, type(exc).__name__)
                    failing = True
                    break
                failing = False
                job.told = True
                recent.append(now)
                log.info("long command %s: told the Muse it ended", job.id)
                if activity is not None:
                    activity.record("pc.notice", {"what": notices.said(fact, lang)}, Decision.AUTO, {"ok": True},
                                    int((time.monotonic() - now) * 1000))
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("telling the Muse about a long command failed")


async def tell_update(service: WindowsService, update: app_update.AppUpdate, allowed: Callable[[], bool],
                      activity: ActivityLog | None, poll_s: float = 20.0) -> None:
    """Le dice a Muse, una vez por versión, que hay una versión nueva de la app.

    Sin conexión, el aviso espera a la pasada siguiente. Muse solo se lo cuenta al dueño.
    """
    failing = False
    while True:
        await asyncio.sleep(poll_s)
        try:
            notice = update.pending() if allowed() else None
            session = service.live
            if notice is None or session is None or not session.registered.is_set():
                continue
            started = time.monotonic()
            try:
                await session.send_chat(notice["text"])
            except Exception as exc:
                if not failing:
                    log.warning("app update: the message could not be sent, will keep trying: %s",
                                type(exc).__name__)
                failing = True
                continue
            failing = False
            await asyncio.to_thread(update.sent, notice)
            log.info("app update: told the Muse about %s", notice["version"])
            if activity is not None:
                activity.record("pc.notice", {"what": notice.get("said") or notice["what"]}, Decision.AUTO, {"ok": True},
                                int((time.monotonic() - started) * 1000))
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("telling the Muse about the app update failed")


def senses_path() -> Path:
    return config.state_dir().parent / "senses.json"


def run(app: bool = False) -> int:
    tls.client_context()
    mutex = _single_instance()
    if mutex is None:
        print("El motor ya está en marcha en este equipo.", file=sys.stderr)
        return 1
    try:
        secret_store.seal_until_sure(config)        # lo que quedara en claro de antes
        sdk_token = config.sdk_token()
    except ValueError as exc:
        log.warning("running without an SDK token: %s", exc)
        sdk_token = None
    executor = WindowsExecutor()
    executor.backups = file_backup.Backups(config.state_dir().parent / "backups")
    executor.outputs = long_output.Outputs(config.state_dir().parent / "output")
    identity = identity_module.load_or_create()
    link = AppLink() if app else None
    send = link.send if link else None
    if app:
        # Muse no toca ni lee las ventanas de la app: se reconocen por nombre y por este proceso (desktop_input.own).
        log.info("own windows: the app is process %s", os.environ.get(desktop_input.APP_PID_VAR) or "not given (by name only)")
    # Para la página «Diagnóstico»: cómo va la conexión, en contadores y sin un solo dato del dueño.
    journal = diagnosis.Journal()
    logging.getLogger().addHandler(journal)
    if link is not None:
        def send(message: dict, _to_app=link.send) -> None:
            if message.get("event") == "status":
                journal.note_status(message.get("state"))
            _to_app(message)
    rules = Rules(rules_path(), on_change=(lambda current: send({"event": "rules", "rules": current}))
                  if send else None)

    permissions = Permissions(permissions_path())
    # Conjuntos de permisos que el dueño aplica de una vez desde la app (profiles.py). Muse no puede.
    presets = profiles.Profiles(permissions_path().with_name("profiles.json"))
    # El freno del dueño: se guarda aparte de los permisos y sobrevive a los reinicios.
    brake = pause.Pause(config.state_dir().parent / "paused.json")
    desktop_input.halted = lambda: brake.active     # corta los pasos de pantalla que estén a medias
    if link is not None:        # por dónde va Muse, para el cursor que dibuja la app
        desktop_input.shown = lambda x, y, press: link.send({"event": "cursor", "x": x, "y": y, "press": press})
    mcp_servers.halted = lambda: brake.active       # y la espera de una herramienta MCP
    elevated.halted = lambda: brake.active          # y un comando de administrador, también esperando el aviso

    # Tras cada acción con el ratón o el teclado se lee cómo quedó la ventana, si el dueño deja ver la pantalla.
    vaults.on = lambda: permissions.mode(vaults.SWITCH) != modes.DENY
    # Las claves del dueño en su entorno, fuera de lo que lanza Muse si él lo pidió (también de lo elevado).
    secret_env.on = lambda: permissions.mode(secret_env.SWITCH) == modes.ALLOW
    elevated.hide = secret_env.patterns
    other_ai.mode = lambda: permissions.mode(other_ai.KIND)     # si Muse puede usar otras IA de este PC
    other_ai.forget()
    folder_lock.current = permissions.as_dict       # las carpetas que el dueño le cerró a Muse
    isolation.current = permissions.as_dict         # y si sus comandos van aislados
    def launch_server(argv: list, env: dict) -> tuple[list, dict]:
        """Con el modo aislado, el servidor nace aislado, y solo cuando las carpetas ya están cerradas. Con el
        nivel estricto va en un contenedor que sí llega a ``localhost``: así habla con el programa del dueño."""
        if other_ai.mode() == modes.DENY and other_ai.argv(argv):
            raise mcp_servers.McpError("this server is another AI, and the owner does not let you use other AIs from this PC")
        if not isolation.enabled():
            return argv, env
        if not isolation.wait_ready():
            raise mcp_servers.McpError(isolation.refusal())
        return container.wrap(argv, loopback=True), container.environment(env)

    mcp_servers.launch = launch_server
    desktop_input.vault_page = screen_text.vault_page       # las páginas de contraseñas de los navegadores
    desktop_input.forget_pages = screen_text.forget_pages
    desktop_input.blocked_apps = lambda: frozenset(
        key[len(modes.BLOCK_PREFIX):] for key, value in permissions.as_dict().items()
        if key.startswith(modes.BLOCK_PREFIX) and value == modes.DENY)
    executor.may_read_screen = lambda: permissions.mode("screen.capture") != "deny" and not brake.active
    executor.may_send_screen = lambda: permissions.mode("screen.capture") == "allow" and not brake.active
    executor.may_control = lambda: permissions.mode("screen.input") == "allow"
    executor.control_turn = lambda: permissions.tightened("screen.input")
    executor.may_hold = lambda: permissions.mode(press_brake.SWITCH) == "allow"
    if link is not None:
        executor.pointer = pointing.Pointer(link.send)      # la marca la dibuja la app
    # El PC solo le escribe a Muse por su cuenta si el dueño lo deja.
    may_notify = lambda: permissions.mode("pc.notice") != "deny" and not brake.active     # noqa: E731
    executor.may_notify = may_notify
    # Lo que tarda sigue solo, y al terminar se le dice a Muse en el chat (``tell_long_commands``).
    executor.jobs = long_commands.Jobs(kill_tree, may_notify)
    probes = watches.Probes(sessions_dir(), window_watch.Windows(
        lambda: permissions.mode("screen.capture") == "allow", executor.last_read))
    # Lo que el PC le escribe a Muse sale en el chat: la frase para el dueño va en el idioma de la app.
    spoken = lambda: notices.language(config.state_dir().parent)     # noqa: E731
    executor.language = spoken
    watcher = watches.Watcher(watches_dir(), probes, platform.node() or "PC", language=spoken)
    # Y lo que el dueño mandó vigilar siempre: Muse lo cuenta; solo actúa si el dueño lo encendió.
    watching = senses.Senses(senses_path(), lambda sense: permissions.mode("sense." + sense) == "allow",
                             pc_name=platform.node() or "PC",
                             may_act=lambda: permissions.mode("sense.act") == "allow", language=spoken)
    # Lo que la app cuente de su versión: Muse lo ve en la ayuda y avisa de una versión nueva.
    update = app_update.AppUpdate(config.state_dir().parent / "app-update.json", platform.node() or "PC",
                                  language=spoken)
    listed = projects.Projects(config.state_dir().parent / "projects.json")
    container.projects = listed.listing             # lo que un contenedor puede leer y escribir sale de ellos
    # Los servidores MCP que añade el dueño (mcp_servers.py): sus herramientas son comandos de Muse.
    mcp_list = mcp_servers.Servers(config.state_dir().parent / "mcp-servers.json")
    hub = mcp_servers.Hub(mcp_list, permissions.mode, __version__)
    executor.mcp = hub

    def mcp_info(name: str) -> tuple[str, str] | None:
        tool = hub.tool(name)
        if tool is None:
            return None
        where = hub.where(tool.server)      # que el dueño vea adónde va, no solo el nombre que le puso
        return (f"{tool.server_name} ({where})" if where else tool.server_name, tool.original)

    def mcp_mark(name: str) -> str:
        tool = hub.tool(name)
        return "" if tool is None else hashlib.sha256(
            f"{tool.mark()} {hub.where(tool.server)}".encode("utf-8", "replace")).hexdigest()[:12]

    approvals.mcp_info = mcp_info
    approvals.mcp_mark = mcp_mark
    found_mcp: list[dict] = []          # lo último que la app pidió importar o pegar, para añadir lo marcado
    # Mientras Muse trabaja, el PC no se suspende por inactividad; el dueño puede apagarlo.
    keeper = awake.Awake(
        lambda: permissions.mode("pc.awake") == "allow",
        lambda: any(item.get("busy") for item in sessions.listing(sessions_dir())),
        on_change=(lambda holding, reason: link.send({"event": "awake", "holding": holding, "reason": reason}))
        if link else None)
    # Un comando en segundo plano también es una orden de Muse en marcha: el PC no se suspende a la mitad.
    executor.jobs.on_begin, executor.jobs.on_end = keeper.begin, keeper.end
    # Con la app, el dueño puede responder a los permisos desde el chat cuando no está en el PC.
    chat = ChatApprovals(link, lambda: permissions.mode("chat.approve") == "allow", identity.node_id,
                         admin=lambda: permissions.mode("chat.approve.admin") == "allow") if link else None

    # El asistente de vinculación: lo maneja el dueño desde Conexión.
    pairing = None
    if link is not None:
        pairing = pair_assistant.Assistant(
            pair_assistant.Tools(executor.shell), config.state_dir().parent, config.state_dir(),
            has_token=lambda: first_setup.token_problem() is None,
            paired=lambda: secret_store.has_pairing(config),
            on_change=link.send,
            on_log=lambda lines: link.send({"event": "pairing_log", "lines": lines}),
            # «renewed»: aunque ya estuviera vinculado, la conexión abierta es de la vinculación anterior.
            on_paired=lambda: link.send({**first_setup.state(identity), "renewed": True}))

    doctor = diagnosis.Diagnosis(
        journal, token_problem=first_setup.token_problem, paused=lambda: brake.active,
        modes=permissions.as_dict, data_dir=config.state_dir().parent, pairing=pairing, version=__version__)

    def grave(name: str, params: dict) -> str | None:
        """El freno: lo que no tiene vuelta atrás se pregunta siempre, si el dueño no lo apagó."""
        if irreversible.autostart(name, params):    # esto se pregunta siempre, con el freno o sin él
            return irreversible.AUTOSTART
        if secret_env.on() and secret_env.asks(name, params):   # va a leerlas de donde Windows las guarda
            return secret_env.REASON
        if name == "screen.input":      # un botón que borra, envía o compra, con su propio interruptor
            return executor.press_reason(params) if executor.may_hold() else None
        if permissions.mode(irreversible.SWITCH) != "allow":
            return None
        if name.startswith(mcp_servers.PREFIX):     # una herramienta que ejecuta código que escribe Muse
            return mcp_servers.CODE if hub.runs_code(name) else None
        mine = [item["path"] for item in listed.listing() if not item["missing"]]
        return irreversible.reason(name, params, executor.account.home, irreversible.safe_roots(mine))

    def scope(name: str, params: dict, general: str) -> project_access.Verdict:
        """Lo que el dueño eligió para el proyecto en el que cae la petición."""
        verdict = project_access.judge(name, params, general, listed.rules(), executor.account.home)
        # Con el modo aislado, lo que Muse escriba fuera de las carpetas que tiene abiertas se pregunta siempre: un
        # archivo dejado donde Windows o el dueño lo ejecuten después saldría del aislamiento.
        if (verdict.mode != modes.DENY and modes.SAME_AS.get(name, name) == "file.write" and isolation.enabled()
                and isolation.outside(text_files.where(name, params), listed.listing())):
            return replace(verdict, mode=modes.ASK, asks=True, isolated=True)
        return verdict

    text_files.closed = lambda: project_access.closed_folders(listed.rules())

    async def main() -> None:
        history = ActivityLog(activity_log_path(),
                              on_record=(lambda entry: send({"event": "activity", "entry": entry})) if send else None)
        cleaned = history.scrub()       # lo guardado por versiones que aún no ocultaban nada
        if cleaned:
            log.info("activity: %d saved line(s) had something that looked like a secret; hidden", cleaned)
        approver = Approver(chat.ask if chat else ask_with_dialog, rules, permissions, grave=grave, scope=scope,
                            other=lambda name, params: other_ai.verdict(name, params, executor.ai_window, hub.program))
        executor.still_accepted = approver.read_still_good

        def forget(why: str) -> None:
            """Los permisos de ahora son otros: lo aceptado a medias con los de antes se vuelve a preguntar."""
            approver.forget()
            if chat is not None:
                chat.forget(why)
            desktop_input.forget()

        service = WindowsService(
            identity=identity,
            executor=executor,
            sdk_token=sdk_token,
            approver=approver,
            chat_approvals=chat,
            writing=writing_from.WritingFrom(identity.node_id, presence.Reader().idle_s) if link is not None else None,
            activity=history,
            on_status=send,
            on_unpaired=(lambda: link.send(first_setup.state(identity))) if link is not None else None,
            app_update=update,
            projects=listed,
            awake=keeper,
            pause=brake,
            screen_use=screen_use.ScreenUse(link.send if link is not None else None),
            routines=step_routines.Desk(link.send) if link is not None else None,
            talk=voice_talk.Talk(send) if send is not None else None,
        )
        hub.on_change = service.tools_changed
        log.info("commands run as %s with %s", executor.account.name, executor.shell)
        if link is not None:
            loop = asyncio.get_running_loop()

            def close_terminals() -> None:
                """En pausa y con el interruptor del dueño, se cierran las terminales que Muse dejó."""
                if not brake.active or permissions.mode(pause.TERMINALS) != "allow":
                    return

                def work() -> None:     # en un hilo: cerrar por las buenas puede tardar unos segundos
                    pause.close_terminals(brake, permissions.mode(pause.TERMINALS),
                                          lambda: sessions.stop_open(sessions_dir()))
                    link.send({"event": "sessions", "sessions": sessions.listing(sessions_dir())})

                threading.Thread(target=work, name="musewin-pause-terminals", daemon=True).start()

            def seal(switched: bool = False) -> None:
                """Deja las marcas de Windows como piden los permisos y los proyectos de ahora (``isolation``)."""
                def work() -> None:
                    saved = permissions.as_dict()
                    # Las terminales que ya estaban en marcha nacieron con las reglas de antes: se cierran.
                    if switched and isolation.enabled(saved):
                        sessions.stop_open(sessions_dir())
                        link.send({"event": "sessions", "sessions": sessions.listing(sessions_dir())})
                    if switched and saved.get(container.KEY) == container.ON:
                        container.probe(fresh=True)     # si este Windows tiene el contenedor, preguntado de nuevo
                    link.send({**isolation.status(saved), **container.status(saved), "busy": True})
                    try:
                        # Los permisos y los proyectos se leen ya dentro del turno: manda siempre lo último.
                        link.send({**isolation.settle(lambda: (permissions.as_dict(), listed.listing()),
                                                      own_files.data_folder()), **container.status()})
                    except Exception:
                        log.exception("isolation: the marks could not be gone over")
                        link.send({**isolation.status(), **container.status()})
                    if switched:
                        # Los servidores MCP se vuelven a lanzar con las marcas ya puestas (o ya quitadas).
                        for item in hub.servers.items():
                            if "url" not in item:
                                hub.refresh_soon(item["id"])

                isolation.retry = seal  # un lanzamiento rechazado por una carpeta sin cerrar pide otro repaso
                isolation.asked()       # desde ya, nada se lanza aislado hasta que este repaso termine
                threading.Thread(target=work, name="musewin-isolation", daemon=True).start()

            def hide_keys() -> None:
                """Lo que ya estaba en marcha nació con el entorno de antes: se cierra o se vuelve a lanzar."""
                log.info("secrets: %s; %d variables look like a key", "hidden" if secret_env.on() else "not hidden",
                         len(secret_env.hidden(os.environ)))

                def work() -> None:
                    if secret_env.on():     # una terminal abierta las seguiría teniendo
                        sessions.stop_open(sessions_dir())
                        link.send({"event": "sessions", "sessions": sessions.listing(sessions_dir())})
                    for item in hub.servers.items():
                        if "url" not in item:
                            hub.refresh_soon(item["id"])

                threading.Thread(target=work, name="musewin-secrets", daemon=True).start()

            free = free_while.FreeWhile(permissions, link.send, forget, lambda: brake.active)

            def on_op(message: dict) -> None:
                if message.get("op") == "forget_rule":
                    rules.remove(message.get("rule"))
                elif message.get("op") == "set_permission":
                    wanted = message.get("command")
                    # Una carpeta que lleve dentro lo que la app o Windows necesitan no se puede cerrar.
                    wide = (isinstance(wanted, str) and wanted.startswith(folder_lock.PREFIX)
                            and message.get("mode") == folder_lock.SHUT
                            and (folder_lock.too_wide(wanted[len(folder_lock.PREFIX):])
                                 or len(folder_lock.chosen()) >= folder_lock.MAX_FOLDERS))
                    before = permissions.as_dict().get(wanted) if isinstance(wanted, str) else None
                    saved = not wide and permissions.set(wanted, message.get("mode"))
                    # Una restricción que el disco no dejó guardar rige igual esta sesión: Windows la tiene que ver.
                    took = isinstance(wanted, str) and permissions.as_dict().get(wanted) != before
                    # lo que esperaba un «sí» se pidió con otros permisos
                    forget("the owner changed a permission")
                    link.send({"event": "permissions", "permissions": permissions.as_dict(),
                               "saved": saved, "request": message.get("request")})
                    link.send(presets.snapshot(permissions.as_dict()))
                    if str(message.get("command", "")).startswith(mcp_servers.PREFIX):
                        hub.refresh_soon()      # encendido se arranca, apagado se para; Muse se registra otra vez
                    if message.get("command") == "pc.awake":
                        keeper.refresh()        # apagarlo suelta el PC al momento
                    if message.get("command") == pause.TERMINALS:
                        close_terminals()       # encenderlo ya en pausa las cierra ahora
                    if took and (
                            wanted in (isolation.KEY, container.KEY, folder_lock.PERSONAL, vaults.SWITCH)
                            or wanted.startswith((folder_lock.PREFIX, modes.BLOCK_PREFIX))):
                        seal(switched=wanted in (isolation.KEY, container.KEY))
                    if took and wanted == secret_env.SWITCH:
                        hide_keys()
                elif message.get("op") == "set_profile":
                    chosen = presets.modes(message.get("profile"))
                    saved = chosen is not None and permissions.set_many(chosen)
                    forget("the owner changed the permissions profile")
                    if saved:
                        log.info("permissions: profile %s applied by the owner", message.get("profile"))
                    link.send({"event": "permissions", "permissions": permissions.as_dict(),
                               "saved": saved, "request": message.get("request")})
                    link.send(presets.snapshot(permissions.as_dict()))
                elif message.get("op") == "set_free":
                    # Solo lo manda la app, por un clic del dueño: Muse no tiene comando para esto.
                    free.take(message)
                elif message.get("op") == "save_profile":
                    saved = presets.save_mine(permissions.as_dict())
                    link.send(presets.snapshot(permissions.as_dict(), saved))
                elif message.get("op") == "set_pause":
                    saved = brake.set(message.get("paused") is True)
                    if brake.active and service.talk is not None:
                        # La pausa lo para todo: el micrófono no sigue abierto hacia Muse.
                        asyncio.run_coroutine_threadsafe(service.talk.stop(voice_talk.PAUSED), loop)
                    if brake.active:
                        free.paused()       # ni sigue abierto el «sin preguntar» de un rato
                        if executor.pointer is not None:
                            executor.pointer.clear()    # ni sigue señalando nada
                        cut = executor.interrupt()      # lo que estuviera a medias se corta ya
                        # y ningún «sí» pendiente sobrevive a la pausa
                        forget("the owner paused Muse")
                        link.deny_waiting()             # y nadie se queda esperando una respuesta
                        if cut:
                            log.info("pause: %d running command(s) cut off", cut)
                    link.send(brake.snapshot(saved))
                    close_terminals()
                elif message.get("op") in ("backup_show", "backup_restore"):
                    # Lo pide el dueño desde Actividad. En un hilo: comparar o copiar puede tardar.
                    threading.Thread(
                        target=lambda asked=message: link.send(recovery_answer(executor, service.activity, asked)),
                        name="musewin-recovery", daemon=True).start()
                elif message.get("op") in ("routines", "routine_answer"):
                    if service.routines is not None:
                        service.routines.take(message)
                elif message.get("op") == "cancel_watch":
                    watches.cancel(watches_dir(), message.get("id"))
                    link.send({"event": "watches", "watches": watcher.listing()})
                elif message.get("op") == "session_screen":
                    seen = sessions.view(sessions_dir(), message.get("name"))
                    link.send({"event": "session_screen", "name": message.get("name"), "gone": seen is None,
                               **(seen or {})})
                elif message.get("op") == "session_type":
                    # Lo escribe el dueño desde la app: va directo a la terminal y no se registra.
                    sessions.type_into(sessions_dir(), message.get("name"), message.get("text"),
                                       message.get("enter") is not False)
                elif message.get("op") == "session_stop":
                    sessions.stop(sessions_dir(), message.get("name"))
                    link.send({"event": "sessions", "sessions": sessions.listing(sessions_dir())})
                elif message.get("op") == "job_stop":
                    # Solo lo manda la app, por un clic del dueño. En un hilo: matar el árbol puede tardar.
                    def stop_job(asked=message.get("id")) -> None:
                        executor.jobs.stop_by_owner(asked)
                        link.send({"event": "jobs", "jobs": executor.jobs.for_owner()})

                    threading.Thread(target=stop_job, name="musewin-job-stop", daemon=True).start()
                elif message.get("op") == "set_token":
                    # Solo se responde si quedó guardado: el token no vuelve a salir de aquí.
                    problem = first_setup.save_token(message.get("token"))
                    link.send({"event": "token", "ok": problem is None, "problem": problem})
                    link.send(first_setup.state(identity))
                elif message.get("op") == "unpair":
                    if service.talk is not None:
                        asyncio.run_coroutine_threadsafe(service.talk.stop(), loop)
                    config.forget_owner()
                    link.send(first_setup.state(identity))
                elif message.get("op") == "setup_state":
                    # La vinculación se hace fuera de la app: aquí solo se vuelve a mirar.
                    link.send(first_setup.state(identity))
                elif message.get("op") == "pairing_state":
                    pairing.refresh()
                elif message.get("op") == "pairing_start":
                    # ``lend`` solo llega cuando el dueño aceptó quedarse sin Bluetooth unos minutos.
                    if not pairing.start(lend=message.get("lend") is True, force=message.get("force") is True):
                        link.send(pairing.snapshot())
                elif message.get("op") == "pairing_cancel":
                    pairing.cancel()
                elif message.get("op") == "pairing_confirm_phone":
                    # Solo de la app: Muse no tiene ningún comando que llegue aquí.
                    pairing.confirm_phone(message.get("yes") is True, str(message.get("code") or ""))
                elif message.get("op") == "pairing_return":
                    pairing.give_back()
                elif message.get("op") == "pairing_remove_linux":
                    pairing.remove_linux()
                elif message.get("op") == "pairing_unshare":
                    # Dejar de compartir el Bluetooth por USB/IP. Windows pide administrador al dueño.
                    if not pairing.stop_sharing():
                        link.send(pairing.snapshot())
                elif message.get("op") == "project_add":
                    # Lo añade el dueño desde la app; Muse solo lee la lista.
                    problem = listed.add(message.get("path"), message.get("name"), message.get("note"),
                                         message.get("access"))
                    forget("the owner changed the projects")
                    link.send({"event": "projects", "projects": listed.listing(), "problem": problem})
                    seal()
                elif message.get("op") == "project_update":
                    problem = listed.update(message.get("id"), message.get("name"), message.get("note"),
                                            message.get("access"))
                    # lo que esperaba un «sí» se pidió con otros permisos
                    forget("the owner changed the projects")
                    link.send({"event": "projects", "projects": listed.listing(), "problem": problem})
                    seal()
                elif message.get("op") == "project_remove":
                    listed.remove(message.get("id"))
                    forget("the owner changed the projects")
                    link.send({"event": "projects", "projects": listed.listing()})
                    seal()
                elif message.get("op") == "mcp_list":
                    link.send({"event": "mcp", "servers": hub.status()})
                elif message.get("op") in ("mcp_find", "mcp_parse"):
                    # Importar de otros programas, o un bloque pegado. Solo se leen; se añade lo que el dueño marque.
                    found_mcp[:] = (mcp_servers.known_configs() if message.get("op") == "mcp_find"
                                    else mcp_servers.parse_config(message.get("text")))
                    link.send({"event": "mcp_found", "asked": message.get("op"), "servers": [
                        {"index": n, "name": item["name"], "origin": item.get("origin", ""),
                         "where": item.get("url") or " ".join([item["command"], *item.get("args", [])]),
                         "keys": sorted([*item.get("env", {}), *item.get("headers", {})]),
                         "listed": any(s["name"].lower() == item["name"].lower() for s in mcp_list.items())}
                        for n, item in enumerate(found_mcp)]})
                elif message.get("op") == "mcp_add":
                    # Lo añade el dueño desde la app; entra apagado (sin interruptor guardado, ``deny``).
                    picks = message.get("picks") if isinstance(message.get("picks"), list) else []
                    chosen = [found_mcp[n] for n in picks if isinstance(n, int) and 0 <= n < len(found_mcp)]
                    if isinstance(message.get("server"), dict):
                        typed = dict(message["server"])
                        if isinstance(typed.get("args"), str):
                            typed["args"] = typed["args"].split()
                        chosen.append(typed)
                    added, problems = [], []
                    for item in chosen:
                        server_id, problem = mcp_list.add(item)
                        added += [server_id] if server_id else []
                        problems += [problem] if problem else []
                    link.send({"event": "mcp", "servers": hub.status(), "added": added, "problems": problems})
                elif message.get("op") == "mcp_remove":
                    if mcp_list.remove(message.get("id")):
                        permissions.drop(mcp_servers.PREFIX + str(message.get("id")))
                        forget("the owner removed an MCP server")
                        link.send({"event": "permissions", "permissions": permissions.as_dict()})
                        hub.refresh_soon()
                    link.send({"event": "mcp", "servers": hub.status()})
                elif message.get("op") == "mcp_test":
                    # Lo pide el botón «Probar». En un hilo: arrancar un servidor puede tardar.
                    threading.Thread(
                        target=lambda asked=message.get("id"): link.send(
                            {"event": "mcp_tools", "id": asked, **hub.test(str(asked))}),
                        name="musewin-mcp-test", daemon=True).start()
                elif message.get("op") == "diagnose":
                    # Lo pide el dueño desde Diagnóstico. En un hilo: mirar la red y WSL tarda unos segundos.
                    threading.Thread(target=lambda: link.send(doctor.run()),
                                     name="musewin-diagnosis", daemon=True).start()
                elif message.get("op") == "chat_open":
                    if service.writing is not None:
                        service.writing.chat_open(message.get("open") is True)
                elif message.get("op") == "chat_send" and message.get("auto") is True and brake.active:
                    # Una rutina a su hora, con Muse en pausa: no sale. Lo que el dueño escribe él sí.
                    link.send({"event": "chat_sent", "id": message.get("id"), "ok": False, "problem": "paused"})
                elif message.get("op") == "chat_send":
                    asyncio.run_coroutine_threadsafe(service.say(message.get("id"), message.get("text"), message.get("image"),
                                                                 message.get("auto") is True), loop)
                elif message.get("op") == "call_start" and brake.active:
                    # En pausa no se abre el micrófono hacia Muse: la app dice por qué.
                    if service.talk is not None:
                        loop.call_soon_threadsafe(service.talk.refuse, voice_talk.PAUSED, message.get("quiet") is True)
                elif message.get("op") == "call_start":
                    # Solo de la app: Muse no tiene ningún comando que llegue aquí.
                    loop.call_soon_threadsafe(service.call_start, message.get("headphones") is True,
                                              message.get("video") is True, message.get("quiet") is True)
                elif message.get("op") == "call_stop":
                    if service.talk is not None:
                        asyncio.run_coroutine_threadsafe(service.talk.stop(), loop)
                elif message.get("op") == "call_state":
                    if service.talk is not None:
                        loop.call_soon_threadsafe(service.talk.tell)
                elif message.get("op") == "call_mute":
                    if service.talk is not None:
                        loop.call_soon_threadsafe(service.talk.mute, message.get("mic_off"), message.get("sound_off"),
                                                  message.get("n"))
                elif message.get("op") == "link_preview":
                    # El dueño pulsó «Ver vista previa»: solo entonces se visita la página.
                    threading.Thread(
                        target=lambda asked=message.get("id"), url=chat_extras.link(message.get("url")): link.send(
                            {"event": "link_preview", "id": asked, **chat_extras.preview(url)}),
                        name="musewin-preview", daemon=True).start()
                elif message.get("op") == "app_version":
                    if update.set(message.get("installed"), message.get("available")):
                        log.info("the app is version %s; newer version published: %s",
                                 update.installed, update.available or "none known")
                elif message.get("op") == "stop":
                    loop.call_soon_threadsafe(service.stop)

            link.on_op = on_op
            link.on_closed = lambda: loop.call_soon_threadsafe(service.stop)
            link.send({
                "event": "hello", "version": __version__, "node_id": identity.node_id,
                "ble_name": identity.ble_name, "shell": executor.shell,
                "paired": secret_store.has_pairing(config),
            })
            link.send(first_setup.state(identity))
            link.send({"event": "permissions", "permissions": permissions.as_dict()})
            link.send(presets.snapshot(permissions.as_dict()))
            link.send(free.snapshot())
            link.send(brake.snapshot())
            link.send({"event": "rules", "rules": rules.list()})
            link.send({"event": "watches", "watches": watcher.listing()})
            link.send({"event": "projects", "projects": listed.listing()})
            seal()      # las marcas del modo aislado, repasadas al arrancar (o quitadas, si se apagó)
            hub.on_status = lambda servers: link.send({"event": "mcp", "servers": servers})
            link.send({"event": "mcp", "servers": hub.status()})
            link.send({"event": "awake", "holding": keeper.holding, "reason": keeper.reason})
            link.start()
            # Si el motor murió con el Bluetooth prestado a WSL, se devuelve antes de nada.
            if not pairing.recover():
                pairing.refresh()
        activity = service.activity
        kept = {"permissions": permissions, "rules": rules, "pause": brake, "projects": listed, "mcp": mcp_list}
        # Antes de registrarse, se da un rato a los servidores MCP encendidos para que digan sus herramientas.
        hub.refresh_soon()
        hub.keep_retrying()     # un programa que se abre después (Unity, Blender) entra solo
        await asyncio.to_thread(hub.wait_ready, 15)
        tasks = [asyncio.ensure_future(guard_settings(kept, activity, send)),
                 asyncio.ensure_future(watch_pc(service, watcher, may_notify, activity, send)),
                 asyncio.ensure_future(sense_pc(service, watching, may_notify, activity)),
                 asyncio.ensure_future(tell_long_commands(service, executor.jobs, may_notify, activity, spoken,
                                                          platform.node() or "PC")),
                 asyncio.ensure_future(tell_update(service, update, may_notify, activity)),
                 asyncio.ensure_future(keep_awake(keeper))]
        if send is not None:
            tasks.append(asyncio.ensure_future(watch_sessions(send)))
            tasks.append(asyncio.ensure_future(watch_jobs(send, executor.jobs)))
        try:
            await service.run()
        finally:
            if service.talk is not None:
                await service.talk.stop()       # al cerrar la app se cuelga: el micrófono no se queda abierto
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            keeper.close()      # al cerrar el motor, el PC vuelve a suspenderse como siempre
            await asyncio.to_thread(hub.close)      # y los servidores MCP que arrancó se cierran
            if pairing is not None:
                # Si la app se cierra a media vinculación, el Bluetooth vuelve a Windows antes de salir.
                pairing.cancel(closing=True)
                await asyncio.to_thread(pairing.wait, None)

    # Las sesiones de muse-session viven lo que vive el motor: ni heredadas ni huérfanas.
    sessions.stop_all(sessions_dir())
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    finally:
        executor.interrupt()        # un comando en segundo plano no se queda sin nadie que lo siga
        sessions.stop_all(sessions_dir())
    return 0
