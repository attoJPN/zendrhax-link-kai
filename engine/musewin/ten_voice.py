"""stream-companion 用グルーコード: quiet 通話中に返答テキストをローカル TTS で読み上げる。

**何をするか.** quiet 通話 (``voice_talk`` の「solo actuar」) では公式音声が再生されない。
その間、チャットに流れる返答テキスト差分を文単位に切り、登録された TTS で合成して
この PC で再生する。これで「公式音声を捨てて、自分の声 (irodori) で話す」が成立する。
TTS が未登録なら、トグルや ``MUSEWIN_TEN_VOICE`` が ON でもインスタンスを作らず、
一切合成・送信しない (勝手な既定の送信先は無い)。

**既定 OFF.** 有効化は2経路で、どちらか ON なら有効 (OR):

- 環境変数 ``MUSEWIN_TEN_VOICE=1`` (``from_env`` がインスタンスを返す。従来通り)
- app の設定トグル (``ten_voice_set`` op。``service_win`` が ``create`` で
  インスタンスを作り直すので、エンジン再起動なしで切り替わる)

環境変数が ON の間は app トグルを OFF にしても止まらない。その矛盾を隠さない
ため、エンジンは ``ten_voice`` イベントで ``env`` フラグも app に伝え、app は
「環境変数で有効化されている」旨を設定画面に表示する。止めるには環境変数を
外してエンジンを再起動する。

利用 TTS は app の設定画面で登録する (``TtsConfig``)。プロバイダは3種:

- ``minimax``: MiniMax 互換 ``POST /v1/t2a_v2`` (公式 / 互換サーバー)
- ``openai``: OpenAI 互換 ``POST {base}/audio/speech`` (irodori-cpu serve 含む。
  任意の ``instructions`` で Style を指定できる)
- ``voicevox``: VOICEVOX 互換 ``POST /audio_query`` → ``POST /synthesis``
  (VOICEVOX / AivisSpeech)

未設定 (app 設定に登録なし、かつ環境変数の明示指定もなし) では読み上げは
動作しない。プリセットは Irodori / VOICEVOX / AivisSpeech / OpenAI / MiniMax
公式のパブリックな方式だけを用意し、互換サーバーは URL 手入力で登録する。

環境変数 ``MUSEWIN_TTS_PROVIDER`` / ``MUSEWIN_TTS_URL`` が明示指定されていれば
登録済み扱いで動作し、``MUSEWIN_TTS_MODEL`` / ``MUSEWIN_TTS_VOICE_ID`` /
``MUSEWIN_TTS_API_KEY`` / ``MUSEWIN_TTS_SPEED`` / ``MUSEWIN_TTS_INSTRUCTIONS`` も
含め、その項目だけ app 設定より優先する。優先している項目は
エンジンが app に伝え、設定画面に表示される (表示と実挙動を矛盾させない)。
API キーはログに出さない。設定の永続化 (DPAPI 暗号化) は ``service_win`` 側。

**ローカルサービスの起動.** 登録 URL がループバックの場合だけ、app 設定の
起動コマンド (``tts_launch_command``) でサービスを起動できる
(``TtsServiceLauncher``)。既に応答していれば二重起動せず、その既存サービスは
停止対象にしない。止めるのは自分が起動したプロセスツリーだけ。コマンドは
app の op 経由でしか設定・実行できず、Muse 側ツールには出さない。

**再生.** 応答が WAV (PCM) なら ``sounddevice`` で再生する。MP3 の場合は
Windows の
winmm MCI で一時ファイルから再生する (MP3 デコーダが requirements に無いため)。
どちらも ``clear()`` で即座に止められる。

**バージイン.** ``clear()`` が未再生キューを破棄し、再生中も止める。
``service_win`` 側で「オーナーが通話で話した」イベント (``owner_said`` の
``spoken``) と通話終了・一時停止に接続してある。

**失敗しても通話は止めない.** TTS の HTTP 失敗・再生失敗はログのみで、
その文を飛ばして次へ進む。

ログには文字数だけ残し、読み上げた内容は残さない (既存モジュールの慣習に合わせる)。
"""

from __future__ import annotations

import io
import ipaddress
import json
import logging
import os
import queue
import re
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

log = logging.getLogger(__name__)

DEFAULT_MODEL = "speech-2.8-hd"
TTS_TIMEOUT_S = 30.0
PROVIDERS = ("minimax", "openai", "voicevox")
DEFAULT_URLS = {"minimax": "https://api.minimax.io", "openai": "https://api.openai.com/v1",
                "voicevox": "http://127.0.0.1:50021"}
DEFAULT_MODELS = {"minimax": DEFAULT_MODEL, "openai": "tts-1", "voicevox": ""}
# app のプリセットと同じ既定値 (入力補助。自由編集できる)。
PRESETS = {
    "voicevox": {"provider": "voicevox", "url": "http://127.0.0.1:50021", "model": "", "voice": "3", "speed": 1.0},
    "aivis": {"provider": "voicevox", "url": "http://127.0.0.1:10101", "model": "", "voice": "", "speed": 1.0},
    "openai": {"provider": "openai", "url": "https://api.openai.com/v1", "model": "tts-1",
               "voice": "alloy", "speed": 1.0},
    "minimax": {"provider": "minimax", "url": "https://api.minimax.io", "model": DEFAULT_MODEL,
                "voice": "", "speed": 1.0},
    # irodori-cpu serve (OpenAI speech API 互換)。voice は --add-voice の登録名。
    # launch_command は編集前提のテンプレートで、<…> が残ったままでは起動しない。
    "irodori": {"provider": "openai", "url": "http://127.0.0.1:8080/v1", "model": "irodori-tts-v5-pdd4",
                "voice": "muse", "speed": 1.0,
                "launch_command": 'wsl.exe -- bash -lc "exec $HOME/.local/bin/irodori-cpu serve '
                                  'irodori-tts-v5-pdd4 --add-voice muse=<voiceファイルのパス>"'},
}
OPENAI_VOICES = ("alloy", "ash", "ballad", "coral", "echo", "fable", "nova", "onyx",
                 "sage", "shimmer", "verse")
_ENV_FIELDS = (("provider", "MUSEWIN_TTS_PROVIDER"), ("url", "MUSEWIN_TTS_URL"),
               ("model", "MUSEWIN_TTS_MODEL"), ("voice", "MUSEWIN_TTS_VOICE_ID"),
               ("speed", "MUSEWIN_TTS_SPEED"), ("api_key", "MUSEWIN_TTS_API_KEY"),
               ("instructions", "MUSEWIN_TTS_INSTRUCTIONS"))
MAX_SENTENCE_CHARS = 120        # これを超えたら読点などで切る (1セグメントの目安)
PREFETCH = 2                    # 再生中に先行合成しておく文の数

_SENTENCE_END = "。！？!?"
_CLOSERS = "」』）)】〕”’"
_SOFT_BREAK = "、，,；;：:"
_CODE_BLOCK = re.compile(r"```.*?```", re.S)
_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_URL = re.compile(r"https?://\S+")


def clean_for_speech(text: str) -> str:
    """読み上げ用に Markdown の飾りを落とす。コードブロックと URL は読まない。"""
    text = _CODE_BLOCK.sub(" ", text)
    text = _LINK.sub(r"\1", text)
    text = _URL.sub(" ", text)
    text = re.sub(r"[*_`#>]", "", text)
    return text



class TtsConfigError(ValueError):
    """設定が不正。``problem`` は app に返す種類だけ (値そのものは含めない)。"""

    def __init__(self, problem: str):
        super().__init__(problem)
        self.problem = problem


class TtsError(RuntimeError):
    """合成・声一覧の失敗。``kind`` は app に返す種類だけ (auth/http/unreachable/…)."""

    def __init__(self, kind: str):
        super().__init__(kind)
        self.kind = kind


@dataclass
class TtsConfig:
    """登録された利用 TTS。``api_key`` は repr にも ``public()`` にも出さない。

    既定値は未登録を表す空状態。``parse_config`` を通ったものだけが登録済みで、
    未登録は原則 ``None`` で表す (この空インスタンスは表示用の器)。
    """

    provider: str = ""
    url: str = ""
    model: str = ""
    voice: str = ""
    speed: float = 1.0
    api_key: str = field(default="", repr=False)
    instructions: str = ""      # openai 互換のみ: Style / instructions (任意)

    @property
    def configured(self) -> bool:
        return self.provider in PROVIDERS and bool(self.url)

    def public(self, env_fields: tuple | list = (), registered: bool | None = None,
               key_set: bool | None = None) -> dict:
        """app に渡してよい形。キー自体は含めず、設定済みかどうかだけ。

        ``configured`` は実効設定 (環境変数含む) があるか、``registered`` は
        app 設定に保存された登録があるか。未指定ならこの設定自体で判定する。
        """
        return {"provider": self.provider, "url": self.url, "model": self.model,
                "voice": self.voice, "speed": self.speed, "instructions": self.instructions,
                "configured": self.configured,
                "registered": self.configured if registered is None else registered,
                "key_set": bool(self.api_key) if key_set is None else key_set,
                "env_fields": list(env_fields), "external": is_external_url(self.url),
                "insecure": is_insecure_url(self.url)}


def is_external_url(url: str) -> bool:
    """この PC の外へ出る URL か (localhost / ループバック以外)。"""
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    if host in ("localhost", ""):
        return False
    try:
        return not ipaddress.ip_address(host).is_loopback
    except ValueError:
        return True


def is_insecure_url(url: str) -> bool:
    """外部へ http (平文) で送る URL か。テキストもキーも暗号化されない。"""
    return urllib.parse.urlsplit(url).scheme == "http" and is_external_url(url)


# --- ローカル TTS サービスの起動 (stream-companion) ---------------------------
# 起動コマンドはオーナーが app 設定に書いたものだけを実行する。Muse 側ツール
# 経由では設定も実行もできない (app op のみ。service_win 参照)。
LAUNCH_WAIT_S = 60.0            # 起動後に応答を待つ上限
LAUNCH_POLL_S = 0.5
LAUNCH_LOG_LIMIT_BYTES = 1_000_000
_PLACEHOLDER = re.compile(r"<[^<>\n]+>")


def is_loopback_url(url: str) -> bool:
    """起動コマンドを使ってよい URL か: localhost / ループバック IP のみ。"""
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def launch_placeholder(command: str) -> bool:
    """テンプレートの ``<…>`` が残っているか。残っていたら起動せずに知らせる。"""
    return bool(_PLACEHOLDER.search(command or ""))


def should_auto_launch(read_aloud_wanted: bool, launch_auto: bool) -> bool:
    """自動起動の条件: 読み上げが有効で、自動起動チェックが ON のときだけ。"""
    return bool(read_aloud_wanted and launch_auto)


def _probe_url(url: str, timeout_s: float = 1.0) -> bool:
    """登録 URL のホスト:ポートへ TCP 接続できるか (HTTP の中身は見ない)。"""
    parts = urllib.parse.urlsplit(url)
    host = parts.hostname or ""
    try:
        port = parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError:
        return False
    if not host:
        return False
    try:
        with socket.create_connection((host, port), timeout=timeout_s):
            return True
    except OSError:
        return False


def _prepare_log_file(path: Path, limit: int = LAUNCH_LOG_LIMIT_BYTES) -> None:
    """起動サービスのログ。肥大したら末尾だけ残して切り捨てる。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        if path.stat().st_size > limit:
            tail = path.read_bytes()[-limit // 2:]
            path.write_bytes(tail)
    except FileNotFoundError:
        pass


def _default_spawn(command: str, log_path: Path) -> subprocess.Popen:
    """起動コマンドを cmd.exe /c 経由で、窓なし・別プロセスグループで起動する。

    stdout/stderr はデータフォルダの tts-service.log へ。コマンド文字列自体は
    ログに出さない (パス等を含みうるため)。
    """
    _prepare_log_file(log_path)
    log_file = open(log_path, "ab")
    try:
        return subprocess.Popen(
            f"cmd.exe /c {command}",
            stdin=subprocess.DEVNULL, stdout=log_file, stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
    finally:
        log_file.close()        # 子が継承済み。親側のハンドルは閉じてよい


def _default_kill(proc: subprocess.Popen) -> None:
    """自分が起動したプロセスツリーだけを taskkill /T /F で止める
    (container._kill_tree / executor_win._kill_tree と同じパターン)。"""
    taskkill = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                            "System32", "taskkill.exe")
    try:
        subprocess.run([taskkill, "/PID", str(proc.pid), "/T", "/F"],
                       capture_output=True, timeout=10,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired):
        pass
    try:
        proc.kill()
    except OSError:
        pass
    try:
        proc.wait(timeout=5)
    except Exception:
        pass


class TtsServiceLauncher:
    """ローカル TTS サービスの起動・応答待ち・停止。

    状態は ``stopped`` (未起動) / ``starting`` (起動待ち) / ``ready``
    (応答あり) / ``exited`` (終了、``exit_code`` 付き)。``problem`` は
    ``external_url`` / ``no_command`` / ``placeholder`` / ``spawn_failed`` /
    ``timeout`` / ``exited`` の種類だけを返し、コマンドやパスは含めない
    (ログ場所 ``log_path`` は app 表示用に返す)。

    既に応答しているサービスは二重起動せず、停止対象にもしない
    (``owned`` が偽)。止めるのは自分が起動したプロセスツリーだけ。
    ``probe`` / ``spawn`` / ``kill`` は差し替え可能 (テスト用)。
    """

    def __init__(self, log_path: Path, probe: Callable[[str], bool] | None = None,
                 spawn: Callable[[str, Path], object] | None = None,
                 kill: Callable[[object], None] | None = None,
                 on_change: Callable[[dict], None] | None = None,
                 wait_s: float = LAUNCH_WAIT_S, poll_s: float = LAUNCH_POLL_S) -> None:
        self._log_path = Path(log_path)
        self._probe = probe or _probe_url
        self._spawn = spawn or _default_spawn
        self._kill = kill or _default_kill
        self.on_change = on_change
        self._wait_s = wait_s
        self._poll_s = poll_s
        self._lock = threading.Lock()
        self._ensure_lock = threading.Lock()    # ensure 同士を直列化 (二重起動防止)
        self._proc: object | None = None        # 自分が起動したプロセスだけ
        self._stop_requested = False            # 停止ボタンで止めた分は exited にしない
        self._state = "stopped"
        self._problem = ""
        self._exit_code: int | None = None

    # -- 状態 ---------------------------------------------------------------

    def _owned_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def status(self) -> dict:
        with self._lock:
            if self._proc is not None and self._proc.poll() is not None \
                    and self._state in ("starting", "ready"):
                self._state = "exited"
                self._exit_code = self._proc.returncode
                if not self._problem:
                    self._problem = "exited"
            return {"state": self._state, "owned": self._owned_running(),
                    "exit_code": self._exit_code, "problem": self._problem,
                    "log_path": str(self._log_path)}

    def snapshot(self, url: str) -> dict:
        """表示用: ループバック URL なら応答を確認して状態を最新にする。

        外部 URL へは接続しない (起動対象外のため)。
        """
        if url and is_loopback_url(url):
            if self._probe(url):
                self._set("ready", "")
            elif self._owned_running():
                self._set("starting", self._problem if self._problem == "timeout" else "")
            elif self._state == "ready":
                self._set("stopped", "")
        return self.status()

    def _set(self, state: str, problem: str, exit_code: int | None = None) -> dict:
        with self._lock:
            changed = (state, problem, exit_code) != (self._state, self._problem, self._exit_code)
            self._state, self._problem = state, problem
            if exit_code is not None:
                self._exit_code = exit_code
            elif state in ("starting", "ready"):
                self._exit_code = None
        status = self.status()
        if changed and self.on_change is not None:
            try:
                self.on_change(status)
            except Exception:
                log.warning("tts service: status callback failed")
        return status

    # -- 起動・停止 -----------------------------------------------------------

    def ensure(self, command: str, url: str) -> dict:
        """応答するまで待つ (最大 ``wait_s`` 秒)。必要なら起動する。

        外部 URL では何も起動せず ``external_url`` を返す。既に応答していれば
        起動しない。失敗しても例外は出さず、状態と ``problem`` で返す。
        """
        with self._ensure_lock:
            return self._ensure_locked(command, url)

    def ensure_async(self, command: str, url: str) -> None:
        """応答待ちを別スレッドで行う (トグル・保存・エンジン起動時用)。"""
        threading.Thread(target=self.ensure, args=(command, url),
                         name="musewin-tts-service", daemon=True).start()

    def _ensure_locked(self, command: str, url: str) -> dict:
        if not is_loopback_url(url):
            # 外部 URL では起動しない。自分が起動したものが動いていれば状態は残す。
            if self._owned_running():
                return self._set(self._state, "external_url")
            return self._set("stopped", "external_url")
        if self._probe(url):
            if not self._owned_running():
                with self._lock:
                    self._proc = None       # 既存サービス: 停止対象にしない
            return self._set("ready", "")
        if not self._owned_running():
            problem = self._validate(command)
            if problem:
                return self._set("stopped", problem)
            try:
                proc = self._spawn(command.strip(), self._log_path)
            except Exception as exc:
                log.warning("tts service: could not start (%s)", type(exc).__name__)
                return self._set("stopped", "spawn_failed")
            with self._lock:
                self._proc = proc
                self._stop_requested = False
            log.info("tts service: started the local voice service")
            self._set("starting", "")
        return self._wait_ready(url)

    @staticmethod
    def _validate(command: str) -> str:
        if not (command or "").strip():
            return "no_command"
        if launch_placeholder(command):
            return "placeholder"
        return ""

    def _wait_ready(self, url: str) -> dict:
        deadline = time.monotonic() + self._wait_s
        proc = self._proc       # 停止で self._proc が外れても終了を検知できるよう掴む
        while True:
            if self._probe(url):
                return self._set("ready", "")
            if proc is not None and proc.poll() is not None:
                if self._stop_requested:
                    return self._set("stopped", "")
                log.warning("tts service: exited with code %s before answering",
                            proc.returncode)
                return self._set("exited", "exited", exit_code=proc.returncode)
            if time.monotonic() >= deadline:
                log.warning("tts service: no answer within %.0f seconds", self._wait_s)
                return self._set("starting", "timeout")
            time.sleep(self._poll_s)

    def ensure_for_use(self, command: str, url: str, auto: bool) -> bool:
        """テスト再生・声一覧・読み上げ開始前の応答待ち。

        自動起動 ON、または手動起動済み (自分が起動したものが動いている)
        場合だけ起動・待ちを行う。外部 URL は起動対象外なので素通しする。
        戻り値は応答しているかどうか。失敗しても通話は止めない前提で、
        呼び出し側は状態表示だけして先へ進んでよい。
        """
        if not is_loopback_url(url):
            return True
        if self._probe(url):
            if not self._owned_running():
                with self._lock:
                    self._proc = None
            self._set("ready", "")
            return True
        if auto or self._owned_running():
            return self.ensure(command, url)["state"] == "ready"
        return False

    def stop(self) -> dict:
        """自分が起動したプロセスツリーだけ止める。既存サービスには触らない。"""
        with self._lock:
            proc = self._proc if self._owned_running() else None
            self._proc = None
            self._stop_requested = proc is not None
        if proc is None:
            return self.status()
        self._kill(proc)
        log.info("tts service: stopped the local voice service it started")
        return self._set("stopped", "")

    def close(self) -> None:
        """エンジン終了時: 自分が起動したものだけ止める。"""
        self.stop()


def _checked_url(value: object, provider: str) -> str:
    if value is None or (isinstance(value, str) and not value.strip()):
        return DEFAULT_URLS[provider]
    if not isinstance(value, str) or len(value) > 500:
        raise TtsConfigError("url")
    parts = urllib.parse.urlsplit(value.strip())
    try:
        port = parts.port
    except ValueError:
        raise TtsConfigError("url") from None
    if (parts.scheme not in ("http", "https") or not parts.hostname
            or parts.username or parts.password or parts.query or parts.fragment):
        raise TtsConfigError("url")
    netloc = parts.hostname if port is None else f"{parts.hostname}:{port}"
    if ":" in parts.hostname:       # IPv6
        netloc = f"[{parts.hostname}]" + (f":{port}" if port is not None else "")
    return f"{parts.scheme}://{netloc}{parts.path.rstrip('/')}"


def _checked_text(value: object, problem: str, default: str, limit: int = 200) -> str:
    if value is None:
        return default
    if not isinstance(value, str) or len(value) > limit:
        raise TtsConfigError(problem)
    return value.strip() or default


def parse_config(raw: object, keep_key: str = "", require_url: bool = False) -> TtsConfig:
    """明示された設定を検証して ``TtsConfig`` にする。不正なら ``TtsConfigError``。

    provider も url も無ければ未登録 (``unconfigured``) で、勝手な既定の送信先は
    作らない。provider だけ明示された場合はそのプロバイダの既定 URL、url だけ
    明示された場合は minimax 互換として扱う。``require_url`` は app の保存・
    テスト・声一覧用で、URL 空欄のまま既定送信先へ送ることを防ぐ。
    ``api_key`` が空なら ``keep_key`` (保存済み) を維持し、``clear_key`` が真なら消す。
    voicevox はキーを使わないが、プロバイダ切替で保存済みキーを消さないよう保持する
    (合成では使われない)。
    """
    if not isinstance(raw, dict):
        raise TtsConfigError("config")
    provider = raw.get("provider") or ""
    url_given = isinstance(raw.get("url"), str) and bool(raw["url"].strip())
    if not provider and not url_given:
        raise TtsConfigError("unconfigured")
    if provider and provider not in PROVIDERS:
        raise TtsConfigError("provider")
    provider = provider or "minimax"
    if require_url and not url_given:
        raise TtsConfigError("url")
    url = _checked_url(raw.get("url"), provider)
    model = _checked_text(raw.get("model"), "model", DEFAULT_MODELS[provider])
    voice = _checked_text(raw.get("voice"), "voice", "alloy" if provider == "openai" else "")
    if provider == "voicevox":
        try:
            speaker = int(voice)
        except ValueError:
            raise TtsConfigError("voice") from None
        if speaker < 0:
            raise TtsConfigError("voice")
        voice = str(speaker)
    speed_raw = raw.get("speed", 1.0)
    if isinstance(speed_raw, bool):
        raise TtsConfigError("speed")
    try:
        speed = float(str(speed_raw).replace(",", ".")) if isinstance(speed_raw, str) else float(speed_raw)
    except (TypeError, ValueError):
        raise TtsConfigError("speed") from None
    if not 0.25 <= speed <= 4.0:
        raise TtsConfigError("speed")
    if raw.get("clear_key") is True:
        api_key = ""
    elif provider == "voicevox" or raw.get("api_key") is None or raw.get("api_key") == "":
        api_key = keep_key
    elif isinstance(raw.get("api_key"), str) and len(raw["api_key"]) <= 1000:
        api_key = raw["api_key"].strip() or keep_key
    else:
        raise TtsConfigError("key")
    instructions = _checked_text(raw.get("instructions"), "instructions", "", limit=1000) \
        if provider == "openai" else ""
    return TtsConfig(provider=provider, url=url, model=model, voice=voice, speed=speed,
                     api_key=api_key, instructions=instructions)


def _env_given(env: dict | None) -> dict:
    env = os.environ if env is None else env
    return {name: env[var] for name, var in _ENV_FIELDS
            if isinstance(env.get(var), str) and env[var].strip()}


def env_config(env: dict | None = None, keep_key: str = "") -> tuple[TtsConfig | None, list[str]]:
    """環境変数だけで登録された設定。provider か url の明示指定が無ければ未登録。

    model / voice / speed / api_key / instructions だけでは送信先が決まらないので
    登録扱いにしない。不正な項目はその項目だけ無視する (ログには項目名だけ)。
    """
    given = _env_given(env)
    if not ({"provider", "url"} & given.keys()):
        return None, []
    try:
        return parse_config(given, keep_key=keep_key), \
            [name for name, _ in _ENV_FIELDS if name in given]
    except TtsConfigError:
        pass        # どれか不正: 項目ごとに試して、正しいものだけ効かせる
    current: TtsConfig | None = None
    pending: dict = {}
    applied: list[str] = []
    for name, _var in _ENV_FIELDS:
        if name not in given:
            continue
        if current is None:
            # voicevox は provider だけでは話者番号が無くて確定しないので、
            # 後続項目と合わせて再試行できるよう溜める。
            candidate = {**pending, name: given[name]}
            if not ({"provider", "url"} & candidate.keys()):
                pending = candidate
                continue
            try:
                current = parse_config(candidate, keep_key=keep_key)
            except TtsConfigError:
                pending = candidate
                continue
            applied.extend(key for key in candidate if key in given)
            pending = {}
            continue
        raw = {"provider": current.provider, "url": current.url, "model": current.model,
               "voice": current.voice, "speed": current.speed, "api_key": current.api_key,
               "instructions": current.instructions}
        try:
            current = parse_config({**raw, name: given[name]}, keep_key=keep_key)
        except TtsConfigError:
            log.warning("ten voice: ignoring invalid %s environment override", name)
        else:
            applied.append(name)
    if current is None:
        for name in pending:
            log.warning("ten voice: ignoring invalid %s environment override", name)
        return None, []
    return current, [name for name, _ in _ENV_FIELDS if name in applied]


def effective_config(base: TtsConfig | None,
                     env: dict | None = None) -> tuple[TtsConfig | None, list[str]]:
    """登録設定に環境変数 ``MUSEWIN_TTS_*`` の明示指定を重ねた実効設定。

    登録が無ければ、環境変数の provider/url 明示指定がある場合だけ実効設定が
    生まれる。どちらも無ければ ``(None, [])`` = 未登録で、TTS は動作しない。
    不正な環境変数はその項目だけ無視する (ログには項目名だけ。値は出さない)。
    """
    if base is None or not base.configured:
        return env_config(env, keep_key=base.api_key if base else "")
    given = _env_given(env)
    if not given:
        return base, []
    raw = {"provider": base.provider, "url": base.url, "model": base.model,
           "voice": base.voice, "speed": base.speed, "api_key": base.api_key,
           "instructions": base.instructions}
    try:
        return parse_config({**raw, **given}, keep_key=base.api_key), \
            [name for name, _ in _ENV_FIELDS if name in given]
    except TtsConfigError:
        pass        # どれか不正: 項目ごとに試して、正しいものだけ効かせる
    current, applied = base, []
    for name, _var in _ENV_FIELDS:
        if name not in given:
            continue
        candidate = {"provider": current.provider, "url": current.url, "model": current.model,
                     "voice": current.voice, "speed": current.speed, "api_key": current.api_key,
                     "instructions": current.instructions, name: given[name]}
        try:
            current = parse_config(candidate, keep_key=current.api_key)
        except TtsConfigError:
            log.warning("ten voice: ignoring invalid %s environment override", name)
        else:
            applied.append(name)
    return current, applied


def failure_kind(exc: BaseException) -> str:
    """失敗の種類だけを app に返すための分類。詳細 (URL・キー・本文) は含めない。"""
    if isinstance(exc, TtsError):
        return exc.kind
    if isinstance(exc, urllib.error.HTTPError):
        return "auth" if exc.code in (401, 403) else "http"
    if isinstance(exc, (urllib.error.URLError, TimeoutError, OSError)):
        return "unreachable"
    if isinstance(exc, (ValueError, KeyError, TypeError)):
        return "bad_response"
    return "failed"


def _http(url: str, *, payload: dict | None = None, headers: dict | None = None,
          method: str | None = None, timeout_s: float = TTS_TIMEOUT_S) -> bytes:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8") if payload is not None else None,
        headers={"Content-Type": "application/json", **(headers or {})},
        method=method or ("POST" if payload is not None else "GET"),
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        raise TtsError("auth" if exc.code in (401, 403) else "http") from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise TtsError("unreachable") from None


def _http_json(url: str, **kwargs) -> object:
    try:
        return json.loads(_http(url, **kwargs).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise TtsError("bad_response") from None


def _v1_base(url: str) -> str:
    """末尾 ``/v1`` の有無を正規化する (minimax / openai 共通)。"""
    base = url.rstrip("/")
    return base if base.endswith("/v1") else base + "/v1"


class SentenceSplitter:
    """差分テキストを受け取り、文が確定するたびに返す。

    文末記号 (。！？!?) と改行で切る。閉じ括弧は文末にくっつける。
    長すぎる文は読点などの弱い区切りで切り、それでも長ければ強制的に切る。
    """

    def __init__(self, max_chars: int = MAX_SENTENCE_CHARS) -> None:
        self._max = max_chars
        self._buf = ""

    def feed(self, chunk: str) -> list[str]:
        self._buf += chunk
        out: list[str] = []
        while True:
            cut = self._cut_point()
            if cut is None:
                break
            sentence, self._buf = self._buf[:cut], self._buf[cut:]
            sentence = sentence.strip()
            if sentence:
                out.append(sentence)
        return out

    def flush(self) -> list[str]:
        rest, self._buf = self._buf.strip(), ""
        return [rest] if rest else []

    def reset(self) -> None:
        self._buf = ""

    def _cut_point(self) -> int | None:
        buf = self._buf
        for i, ch in enumerate(buf):
            if ch == "\n":
                return i + 1
            if ch in _SENTENCE_END:
                end = i + 1
                while end < len(buf) and buf[end] in _CLOSERS:
                    end += 1
                # 閉じ括弧がまだ来るかもしれない末尾は、次が来るまで確定しない。
                # ただし文末記号自体は確定しているので、バッファ末尾でも切ってよい
                # (括弧だけ次の文に残るが、読み上げでは無害)。
                return end
            if i + 1 >= self._max:
                # 長すぎる: 弱い区切りを探して、無ければここで強制的に切る。
                soft = max(buf.rfind(c, 0, i + 1) for c in _SOFT_BREAK)
                return soft + 1 if soft >= self._max // 3 else i + 1
        return None


def minimax_synth(url: str, model: str, voice_id: str, api_key: str,
                  speed: float = 1.0, timeout_s: float = TTS_TIMEOUT_S) -> Callable[[str], bytes]:
    """MiniMax t2a_v2 互換の合成関数を作る。戻り値は音声バイト列 (WAV か MP3)。

    ``POST /v1/t2a_v2`` に
    ``{text, voice_setting: {voice_id, speed, pitch, vol}, output_format: "hex"}`` を送り、
    ``{data: {audio: <hex>}, base_resp: {status_code: 0}}`` を受ける。
    キーが空なら認証ヘッダを付けない (キー不要の互換サーバー用)。
    """

    def synth(text: str) -> bytes:
        payload = {
            "model": model,
            "text": text,
            "stream": False,
            "voice_setting": {"voice_id": voice_id, "speed": speed, "pitch": 0, "vol": 1.0},
            "audio_setting": {"sample_rate": 24000, "bitrate": 128000, "format": "wav", "channel": 1},
            "output_format": "hex",
        }
        body = _http_json(_v1_base(url) + "/t2a_v2", payload=payload,
                          headers={"Authorization": f"Bearer {api_key}"} if api_key else {}, timeout_s=timeout_s)
        if not isinstance(body, dict):
            raise TtsError("bad_response")
        status = (body.get("base_resp") or {}).get("status_code")
        if status not in (0, None):
            raise TtsError("http")
        try:
            audio = bytes.fromhex((body.get("data") or {}).get("audio") or "")
        except ValueError:
            raise TtsError("bad_response") from None
        if not audio:
            raise TtsError("bad_response")
        return audio

    return synth


def openai_synth(url: str, model: str, voice: str, api_key: str,
                 speed: float = 1.0, instructions: str = "",
                 timeout_s: float = TTS_TIMEOUT_S) -> Callable[[str], bytes]:
    """OpenAI 互換 ``POST {base}/audio/speech`` の合成関数。base の末尾 ``/v1`` は正規化する。

    ``instructions`` が空でなければ含める (irodori-cpu serve の Style 指定と
    gpt-4o-mini-tts の instructions の両対応)。
    """

    def synth(text: str) -> bytes:
        payload = {"model": model, "input": text, "voice": voice,
                   "response_format": "mp3", "speed": speed}
        if instructions:
            payload["instructions"] = instructions
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        audio = _http(_v1_base(url) + "/audio/speech", payload=payload, headers=headers,
                      timeout_s=timeout_s)
        if not audio:
            raise TtsError("bad_response")
        return audio

    return synth


def voicevox_synth(url: str, speaker: str, speed: float = 1.0,
                   timeout_s: float = TTS_TIMEOUT_S) -> Callable[[str], bytes]:
    """VOICEVOX 互換 (VOICEVOX / AivisSpeech) の合成関数。戻り値は WAV。

    ``POST /audio_query?text=&speaker=`` でクエリを取り、``speedScale`` に速度を
    反映して ``POST /synthesis?speaker=`` に渡す。
    """
    base = url.rstrip("/")

    def synth(text: str) -> bytes:
        query = _http_json(
            f"{base}/audio_query?{urllib.parse.urlencode({'text': text, 'speaker': speaker})}",
            method="POST", timeout_s=timeout_s)
        if not isinstance(query, dict):
            raise TtsError("bad_response")
        query["speedScale"] = speed
        audio = _http(f"{base}/synthesis?{urllib.parse.urlencode({'speaker': speaker})}",
                      payload=query, headers={"Accept": "audio/wav"}, timeout_s=timeout_s)
        if not audio:
            raise TtsError("bad_response")
        return audio

    return synth


def make_synth(config: TtsConfig, timeout_s: float = TTS_TIMEOUT_S) -> Callable[[str], bytes]:
    """登録設定から合成関数を作る。未登録なら ``TtsConfigError``。"""
    if not config.configured:
        raise TtsConfigError("unconfigured")
    if config.provider == "openai":
        return openai_synth(config.url, config.model, config.voice, config.api_key,
                            config.speed, config.instructions, timeout_s)
    if config.provider == "voicevox":
        return voicevox_synth(config.url, config.voice, config.speed, timeout_s)
    return minimax_synth(config.url, config.model, config.voice, config.api_key,
                         config.speed, timeout_s)


def list_voices(config: TtsConfig, timeout_s: float = TTS_TIMEOUT_S) -> list[dict]:
    """選べる声の一覧 ``[{"id", "name"}]``。失敗は ``TtsError`` (種類だけ)。

    openai 公式 (api.openai.com) は既知ボイス一覧 (問い合わせしない)。
    それ以外の OpenAI 互換サーバーは ``GET /v1/models`` の ``data[].voices``
    から登録声名を集める (irodori-cpu serve 0.2.1 で実測: ``voices`` に
    ``"none"`` と登録名が入る)。取得失敗・形式不正・空なら
    ``voices_unavailable`` で、声名は手入力に任せる。
    voicevox は ``GET /speakers``、minimax は ``POST /v1/get_voice``。
    未登録なら ``TtsConfigError``。
    """
    if not config.configured:
        raise TtsConfigError("unconfigured")
    if config.provider == "openai":
        host = (urllib.parse.urlsplit(config.url).hostname or "").lower()
        if host == "api.openai.com":
            return [{"id": voice, "name": voice} for voice in OPENAI_VOICES]
        try:
            body = _http_json(_v1_base(config.url) + "/models",
                              headers={"Authorization": f"Bearer {config.api_key}"}
                              if config.api_key else {}, timeout_s=timeout_s)
        except TtsError:
            raise TtsConfigError("voices_unavailable") from None
        names: list[str] = []
        if isinstance(body, dict) and isinstance(body.get("data"), list):
            for model in body["data"]:
                if not isinstance(model, dict):
                    continue
                for name in model.get("voices") or []:
                    if isinstance(name, str) and name and name not in names:
                        names.append(name)
        if not names:
            raise TtsConfigError("voices_unavailable")
        return [{"id": name, "name": name} for name in names[:300]]
    voices: list[dict] = []
    if config.provider == "voicevox":
        speakers = _http_json(config.url.rstrip("/") + "/speakers", timeout_s=timeout_s)
        if not isinstance(speakers, list):
            raise TtsError("bad_response")
        for speaker in speakers:
            if not isinstance(speaker, dict):
                continue
            for style in speaker.get("styles") or []:
                if isinstance(style, dict) and isinstance(style.get("id"), int):
                    name = str(speaker.get("name") or "")
                    style_name = str(style.get("name") or "")
                    voices.append({"id": str(style["id"]),
                                   "name": f"{name} / {style_name}" if style_name else name})
    else:
        body = _http_json(_v1_base(config.url) + "/get_voice", payload={"voice_type": "all"},
                          headers={"Authorization": f"Bearer {config.api_key}"} if config.api_key else {},
                          timeout_s=timeout_s)
        if not isinstance(body, dict):
            raise TtsError("bad_response")
        for group in ("system_voice", "voice_cloning", "voice_generation"):
            for voice in body.get(group) or []:
                if isinstance(voice, dict) and voice.get("voice_id"):
                    voices.append({"id": str(voice["voice_id"]),
                                   "name": str(voice.get("voice_name") or voice["voice_id"])})
    seen: set[str] = set()
    unique = [voice for voice in voices if not (voice["id"] in seen or seen.add(voice["id"]))]
    return unique[:300]

def play_audio(audio: bytes, stop: threading.Event) -> None:
    """音声バイト列を再生する。``stop`` が立ったら途中で止める。

    WAV は sounddevice、MP3 は Windows の winmm MCI (一時ファイル経由)。
    """
    if audio[:4] == b"RIFF":
        _play_wav(audio, stop)
    else:
        _play_mp3_mci(audio, stop)


def _play_wav(audio: bytes, stop: threading.Event) -> None:
    import sounddevice

    with wave.open(io.BytesIO(audio), "rb") as wav:
        rate, channels, width = wav.getframerate(), wav.getnchannels(), wav.getsampwidth()
        frames = wav.readframes(wav.getnframes())
    dtype = {1: "uint8", 2: "int16", 4: "int32"}.get(width)
    if dtype is None:
        raise RuntimeError(f"unsupported wav sample width {width}")
    block = rate // 10 * channels * width      # 100ms ずつ書いて stop を見る
    with sounddevice.RawOutputStream(samplerate=rate, channels=channels, dtype=dtype) as stream:
        for at in range(0, len(frames), block):
            if stop.is_set():
                stream.abort()
                return
            stream.write(frames[at:at + block])


def _play_mp3_mci(audio: bytes, stop: threading.Event) -> None:
    """Windows 専用。MP3 デコーダが無いので winmm MCI に再生させる。"""
    import ctypes
    import tempfile

    winmm = ctypes.WinDLL("winmm")             # Windows 以外では AttributeError
    handle, path = tempfile.mkstemp(suffix=".mp3", prefix="musewin-tts-")
    alias = f"musewin_tts_{os.getpid()}_{threading.get_ident()}"
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(audio)

        def mci(command: str) -> str:
            buffer = ctypes.create_unicode_buffer(256)
            winmm.mciSendStringW(command, buffer, len(buffer), None)
            return buffer.value

        if mci(f'open "{path}" type mpegvideo alias {alias}') and \
                mci(f"status {alias} mode") == "":
            raise RuntimeError("mci could not open the mp3")
        mci(f"play {alias}")
        while not stop.is_set():
            if mci(f"status {alias} mode") != "playing":
                break
            time.sleep(0.05)
        mci(f"stop {alias}")
        mci(f"close {alias}")
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


class TenVoice:
    """文キュー → 先行合成 → 順次再生。スレッド安全。失敗はログのみで継続する。

    ``synth`` / ``play`` は差し替え可能 (テスト用)。``play(audio, stop)`` は
    ``stop`` が立ったら速やかに戻ること。
    """

    def __init__(self, synth: Callable[[str], bytes],
                 play: Callable[[bytes, threading.Event], None] = play_audio,
                 prefetch: int = PREFETCH,
                 before_synth: Callable[[], None] | None = None,
                 on_playing: Callable[[bool], None] | None = None) -> None:
        self._synth = synth
        self._play = play
        # 合成の直前に呼ばれる (ローカルサービスの自動起動・応答待ち用)。
        # 失敗しても合成は試みる。通話は止めない。
        self._before_synth = before_synth
        # 再生開始/終了の通知 (スピーカー読み上げ中のマイクゲート用)。失敗しても再生は続ける。
        self._on_playing = on_playing
        self._splitter = SentenceSplitter()
        self._lock = threading.Lock()
        self._generation = 0                    # clear() のたびに増える。古い世代は捨てる
        self._texts: queue.Queue = queue.Queue()
        self._audios: queue.Queue = queue.Queue(maxsize=max(1, prefetch))
        self._stop = threading.Event()          # 再生中の文を止める
        self._closed = False
        self._synth_thread = threading.Thread(target=self._synth_loop, name="musewin-ten-voice-synth", daemon=True)
        self._play_thread = threading.Thread(target=self._play_loop, name="musewin-ten-voice-play", daemon=True)
        self._synth_thread.start()
        self._play_thread.start()

    # -- 入力 -------------------------------------------------------------

    def feed(self, chunk: str) -> None:
        """返答テキストの差分を流し込む。確定した文から順に読み上げる。"""
        if not chunk or self._closed:
            return
        with self._lock:
            sentences = self._splitter.feed(clean_for_speech(chunk))
            generation = self._generation
        for sentence in sentences:
            self._texts.put((generation, sentence))

    def flush(self) -> None:
        """返答が終わった: 残りの断片も読み上げる。"""
        if self._closed:
            return
        with self._lock:
            sentences = self._splitter.flush()
            generation = self._generation
        for sentence in sentences:
            self._texts.put((generation, sentence))

    def clear(self) -> None:
        """バージイン: 未再生キューを破棄し、再生中・合成中の文も捨てる。"""
        with self._lock:
            self._generation += 1
            self._splitter.reset()
        self._stop.set()
        for waiting in (self._texts, self._audios):
            while True:
                try:
                    waiting.get_nowait()
                    waiting.task_done()
                except queue.Empty:
                    break

    def close(self) -> None:
        self._closed = True
        self.clear()
        self._texts.put(None)
        self._audios.put(None)

    # -- ワーカー -----------------------------------------------------------

    def _current(self, generation: int) -> bool:
        with self._lock:
            return generation == self._generation and not self._closed

    def _synth_loop(self) -> None:
        while True:
            item = self._texts.get()
            try:
                if item is None:
                    return
                generation, sentence = item
                if not self._current(generation):
                    continue
                if self._before_synth is not None:
                    try:
                        self._before_synth()
                    except Exception as exc:
                        log.warning("ten voice: before-synth hook failed: %s",
                                    type(exc).__name__)
                    if not self._current(generation):
                        continue
                try:
                    audio = self._synth(sentence)
                except Exception as exc:        # TTS が落ちていても通話は止めない
                    log.warning("ten voice: synthesis failed for %d characters: %s",
                                len(sentence), type(exc).__name__)
                    continue
                if not self._current(generation):
                    continue
                # 先行合成は PREFETCH 文まで。キューが満杯なら再生が進むまで待つが、
                # clear() されたら古い世代として捨てる。
                while self._current(generation):
                    try:
                        self._audios.put((generation, audio), timeout=0.1)
                        break
                    except queue.Full:
                        continue
            finally:
                self._texts.task_done()

    def _notify_playing(self, playing: bool) -> None:
        if self._on_playing is not None:
            try:
                self._on_playing(playing)
            except Exception as exc:
                log.warning("ten voice: on-playing hook failed: %s", type(exc).__name__)

    def _play_loop(self) -> None:
        while True:
            item = self._audios.get()
            try:
                if item is None:
                    return
                generation, audio = item
                if not self._current(generation):
                    continue
                self._stop.clear()
                self._notify_playing(True)
                try:
                    self._play(audio, self._stop)
                except Exception as exc:
                    log.warning("ten voice: playback failed: %s", type(exc).__name__)
                finally:
                    self._notify_playing(False)
            finally:
                self._audios.task_done()


class ReplySpeaker:
    """累積テキスト (``LiveReplies`` の ``muse_says``) を差分に直して ``TenVoice`` へ流す。

    ``said`` は ``{"id", "text", "done"}``。同じメッセージの続きだけを読み上げ、
    既に読んだ部分は繰り返さない。テキストが書き換わって前方一致しなくなったら
    そのメッセージは諦める (二重読み上げより無音を選ぶ)。
    """

    def __init__(self, voice: TenVoice) -> None:
        self._voice = voice
        self._spoken: dict[str, int] = {}       # message id -> 読んだ文字数
        self._given_up: set[str] = set()

    def take(self, said: dict) -> None:
        message_id, text, done = said.get("id"), said.get("text") or "", bool(said.get("done"))
        if not isinstance(message_id, str) or message_id in self._given_up:
            return
        already = self._spoken.get(message_id, 0)
        if len(text) < already:
            self._given_up.add(message_id)
            log.info("ten voice: reply text shrank; not reading the rest aloud")
            return
        chunk = text[already:]
        self._spoken[message_id] = len(text)
        if chunk:
            self._voice.feed(chunk)
        if done:
            self._voice.flush()
            self._spoken.pop(message_id, None)
        while len(self._spoken) > 32:
            self._spoken.pop(next(iter(self._spoken)))
        while len(self._given_up) > 64:
            self._given_up.pop()


def wanted(app_on: bool, env_on: bool) -> bool:
    """有効かどうか: app トグルと環境変数の OR。どちらか ON なら有効で、
    環境変数が ON の間は app 側の明示 OFF では止まらない (``service_win`` 参照)。"""
    return bool(app_on or env_on)


def env_enabled(env: dict | None = None) -> bool:
    """環境変数 ``MUSEWIN_TEN_VOICE`` が有効化を指示しているか。既定 OFF。"""
    env = os.environ if env is None else env
    return env.get("MUSEWIN_TEN_VOICE") in ("1", "true", "yes")


def create(config: TtsConfig | None = None, env: dict | None = None,
           before_synth: Callable[[], None] | None = None,
           on_playing: Callable[[bool], None] | None = None) -> TenVoice | None:
    """登録済み TTS がある場合だけ ``TenVoice`` を作る。未登録なら ``None``。

    設定は登録済み ``config`` に、環境変数 ``MUSEWIN_TTS_*`` の明示指定を
    項目ごとに優先して重ねる。登録も環境変数の provider/url 指定も無ければ、
    勝手な既定の送信先は作らず、一切合成・送信しない。
    ログにはプロバイダと送信先ホストだけ残す (キー・パスは出さない)。
    """
    effective, _applied = effective_config(config, env)
    if effective is None:
        log.info("ten voice: no TTS registered; read-aloud stays off")
        return None
    host = urllib.parse.urlsplit(effective.url).hostname or ""
    log.info("ten voice: on, provider=%s tts at %s", effective.provider, host)
    return TenVoice(make_synth(effective), before_synth=before_synth, on_playing=on_playing)


def from_env(env: dict | None = None, config: TtsConfig | None = None) -> TenVoice | None:
    """``MUSEWIN_TEN_VOICE=1`` かつ TTS 登録がある場合だけ作る。

    ``MUSEWIN_TEN_VOICE=1`` 単独では動作しない (送信先の既定は無い)。
    """
    return create(config, env) if env_enabled(env) else None
