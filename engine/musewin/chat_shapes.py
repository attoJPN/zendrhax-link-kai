"""Qué forma tienen los eventos del chat, sin lo que dicen.

El motor solo lee el chat principal. Para que un «sí» cuente también en un chat
lateral hay que saber cómo llegan sus mensajes, y eso solo se ve con un Muse de
verdad. Este módulo lo apunta en el registro con dos reglas:

- nunca un texto, un título ni un identificador: solo los nombres de los campos,
  si un valor está o no, y los valores que son de una lista corta (el papel, la
  superficie), y aun esos solo si tienen pinta de palabra clave;
- un chat lateral se nombra «#1», «#2»… por orden de aparición, nunca por su
  identificador.

``SideChats`` recuerda qué chats laterales se han movido hace poco: son los que
el servicio escucha mientras una petición espera la respuesta del dueño
(``WindowsService._follow_side``), para leerla allí (``chat_approval.take_side``).

Para elegir en Configuración en qué chat habla la llamada de voz, ``SideChats``
también guarda el título y si está archivado, tal como llegan en
``sessions.updated``. Eso solo va a la app del dueño (``listing``): al registro
sigue sin llegar ningún título ni identificador.
"""

from __future__ import annotations

import collections
import json
import logging
import os
import re
import time
import unicodedata
from pathlib import Path
from typing import Callable

log = logging.getLogger(__name__)

KNOWN_S = 6 * 3600      # un chat lateral del que no se sabe nada desde hace más no es donde se está hablando
MAX_CHATS = 30
MAX_FIELDS = 30

_WORD = re.compile(r"[A-Za-z0-9_.-]{1,40}")


def word(value: object) -> str:
    """Un valor de lista corta, o «?»: nada que pueda ser una frase llega al registro."""
    if value is None:
        return "-"
    if isinstance(value, bool):
        return str(value)
    return value if isinstance(value, str) and _WORD.fullmatch(value) else "?"


def names(value: object) -> list[str]:
    """Los nombres de los campos de un objeto, recortados; lista vacía si no es un objeto."""
    if not isinstance(value, dict):
        return []
    return sorted(key[:30] if _WORD.fullmatch(key[:30]) else "?" for key in value if isinstance(key, str))[:MAX_FIELDS]


def row_of(event: object) -> dict:
    payload = event.get("payload") if isinstance(event, dict) else None
    return payload if isinstance(payload, dict) else {}


def is_side(event: object) -> bool:
    """Un evento que no es del chat principal."""
    row = row_of(event)
    return bool(row.get("is_thread")) or row.get("transcript_surface") not in (None, "main_chat")


def chat_id(event: object) -> str:
    value = row_of(event).get("session_id")
    return value if isinstance(value, str) and value else ""


def shape(event: object) -> str:
    """Una línea que describe un evento sin nada de lo que dice."""
    row = row_of(event)
    inner = row.get("payload")
    context = row.get("chat_context") if isinstance(row.get("chat_context"), dict) else (
        inner.get("chat_context") if isinstance(inner, dict) else None)
    metadata = inner.get("metadata") if isinstance(inner, dict) else None
    if not isinstance(metadata, dict):
        metadata = row.get("metadata")
    at_ms = row.get("occurred_at_ms")
    parts = [
        "thread=" + word(row.get("is_thread")),
        "surface=" + word(row.get("transcript_surface")),
        "role=" + word(row.get("role")),
        "time=" + ("yes" if isinstance(at_ms, int) and not isinstance(at_ms, bool) else "no"),
        "chat_id=" + ("yes" if chat_id(event) else "no"),
        "fields=" + ",".join(names(row)),
    ]
    if isinstance(inner, dict):
        parts.append("inner=" + ",".join(names(inner)))
    if isinstance(context, dict):
        parts.append("context=" + ",".join(names(context)))
        parts.append("kind=" + word(context.get("event_kind")))
        parts.append("device_id=" + ("yes" if isinstance(context.get("device_id"), str) and context["device_id"] else "no"))
        parts.append("device=" + ("-" if context.get("device") is None else "set"))
    if isinstance(metadata, dict):
        parts.append("meta=" + ",".join(names(metadata)))
        parts.append("app=" + word(metadata.get("client_app_id")))
    return " ".join(parts)


def session_shape(event: object) -> str:
    """Lo que trae un aviso de que un chat lateral ha cambiado: el tipo de cambio y los nombres de sus campos."""
    row = row_of(event)
    return "change=%s fields=%s session=%s" % (word(row.get("change")), ",".join(names(row)), ",".join(names(row.get("session"))))


class SideChats:
    """Los chats laterales de los que se ha sabido algo, por orden de aparición.

    Del contenido no guarda nada. El título y el archivado sí, para la lista de
    Configuración (``listing``), y nunca salen hacia el registro.
    """

    def __init__(self, now: Callable[[], float] = time.monotonic) -> None:
        self._now = now
        # id -> (número para el registro, cuándo se supo, título, archivado)
        self._seen: collections.OrderedDict[str, tuple[int, float, str, bool]] = collections.OrderedDict()
        self._count = 0
        self._shapes: set[tuple[str, str]] = set()
        self.version = 0        # sube cuando la lista para la app cambia

    def take(self, event: object) -> str | None:
        """Cada evento del chat principal pasa por aquí. Devuelve una línea para el registro la primera vez que se
        ve un evento de una clase nueva que habla de un chat lateral; None para todo lo demás."""
        if not isinstance(event, dict):
            return None
        name = str(event.get("event"))[:60]
        if name == "sessions.updated":
            alias = self._note_session(event)
            line = session_shape(event)
            return self._once(name, line, "a side chat changed (%s): %s" % (alias, line))
        if not is_side(event):
            return None
        alias = self._note(chat_id(event))
        line = shape(event)
        return self._once(name, line, "a %r event of a side chat (%s) came with the main chat: %s" % (name, alias, line))

    def _once(self, name: str, line: str, told: str) -> str | None:
        key = (name, line)
        if key in self._shapes or len(self._shapes) >= 60:
            return None
        self._shapes.add(key)
        return told

    def _note(self, found: str, title: str = "", archived: bool | None = None) -> str:
        if not found:
            return "#?"
        before = self._seen.get(found)
        number = before[0] if before else self._count + 1
        if before is None:
            self._count = number
        kept_title = title or (before[2] if before else "")
        kept_archived = archived if archived is not None else (before[3] if before else False)
        self._seen[found] = (number, self._now(), kept_title, kept_archived)
        self._seen.move_to_end(found)
        while len(self._seen) > MAX_CHATS:
            self._seen.popitem(last=False)
        if before is None or before[2:] != (kept_title, kept_archived):
            self.version += 1
        return "#%d" % number

    def _note_session(self, event: dict) -> str:
        """Un ``sessions.updated``: el chat lateral, con su título, para la lista de la app.

        El principal no entra en la lista. El título se recorta y se deja en una
        línea; solo va a la app del dueño, nunca al registro.
        """
        row = row_of(event)
        session = row.get("session") if isinstance(row.get("session"), dict) else {}
        if session.get("is_primary") or session.get("is_thread") is False:
            return "#?"
        found = chat_id(event) or (session.get("session_id") if isinstance(session.get("session_id"), str) else "")
        title = session.get("title")
        title = " ".join(title.split())[:120] if isinstance(title, str) else ""
        archived = session.get("archived")
        return self._note(found, title, archived if isinstance(archived, bool) else None)

    def recent(self, most: int) -> list[tuple[str, str]]:
        """Los chats laterales de los que se supo algo hace poco, el último primero: (identificador, nombre para el
        registro)."""
        found = [(chat, "#%d" % number) for chat, (number, at, _title, _archived)
                 in reversed(self._seen.items()) if self._now() - at <= KNOWN_S]
        return found[:max(0, most)]

    def latest(self) -> tuple[str, str] | None:
        """El chat lateral del que se supo algo más recientemente."""
        return next(iter(self.recent(1)), None)

    def save(self, path) -> None:
        """一覧を保存: 再起動直後でもメニューに出るように (id/タイトル/アーカイブのみ)。"""
        try:
            rows = [{"id": chat, "title": title, "archived": archived}
                    for chat, (_n, _at, title, archived) in self._seen.items()]
            path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    def load(self, path) -> None:
        try:
            rows = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if isinstance(rows, list):
            for row in rows:
                if isinstance(row, dict) and isinstance(row.get("id"), str) and row["id"]:
                    title = row.get("title")
                    self._note(row["id"], title if isinstance(title, str) else "",
                               row.get("archived") if isinstance(row.get("archived"), bool) else None)

    def listing(self) -> list[dict]:
        """Para la app del dueño: los chats laterales conocidos, el último que se movió primero.

        Sin archivar y con título si se conoce. A diferencia de ``recent``, no
        caduca a las pocas horas: elegir el chat de la llamada no debe depender
        de que se haya movido hoy. Solo va a la app, nunca al registro.
        """
        return [{"id": chat, "title": title}
                for chat, (_number, _at, title, archived) in reversed(self._seen.items())
                if not archived]


# --- Cambiar de chat hablando -------------------------------------------------
#
# Durante una llamada, el dueño puede decir «<título>に切り替えて» (o «switch to
# <title>», «cambia al chat <título>») y la llamada se mueve a ese chat. Solo
# frases enteras y fijas: lo que se dice en la conversación normal no debe
# dispararlo. El título se busca entre los chats laterales conocidos
# (``SideChats.listing``); si no hay ninguno o hay varios posibles, no se hace
# nada. Devuelve el identificador, "" para el chat principal, o None si la
# frase no es esa orden o no se sabe a qué chat.

# English title words as Japanese speakers say them: "Steam Game Buddy" is
# heard as スチームゲームバディ, which no spelling match will catch.
_KANA_READINGS = {
    "steam": "スチーム", "game": "ゲーム", "buddy": "バディ", "chat": "チャット",
    "main": "メイン", "side": "サイド", "mod": "モッド", "news": "ニュース",
    "home": "ホーム", "work": "ワーク", "music": "ミュージック", "video": "ビデオ",
    "photo": "フォト", "book": "ブック", "code": "コード", "data": "データ",
    "test": "テスト", "project": "プロジェクト", "design": "デザイン",
    "stock": "ストック", "market": "マーケット", "travel": "トラベル",
    "food": "フード", "health": "ヘルス", "study": "スタディ", "school": "スクール",
    "family": "ファミリー", "friend": "フレンド", "party": "パーティー",
    "club": "クラブ", "team": "チーム", "room": "ルーム", "live": "ライブ",
    "play": "プレイ", "story": "ストーリー", "world": "ワールド", "life": "ライフ",
    "love": "ラブ", "happy": "ハッピー", "super": "スーパー", "mini": "ミニ",
    "pro": "プロ", "max": "マックス", "plus": "プラス", "free": "フリー",
    "open": "オープン", "smart": "スマート", "digital": "デジタル",
    "online": "オンライン", "app": "アプリ", "web": "ウェブ", "ai": "エーアイ",
    "pc": "ピーシー", "tv": "テレビ", "radio": "ラジオ", "camera": "カメラ",
    "phone": "フォン", "watch": "ウォッチ", "star": "スター", "moon": "ムーン",
    "sun": "サン", "sky": "スカイ", "sea": "シー", "king": "キング",
    "queen": "クイーン", "dragon": "ドラゴン", "magic": "マジック",
    "battle": "バトル", "quest": "クエスト", "hero": "ヒーロー",
    "monster": "モンスター", "card": "カード", "dice": "ダイス",
    "puzzle": "パズル", "race": "レース", "sport": "スポーツ",
    "sports": "スポーツ", "anime": "アニメ", "manga": "マンガ",
}


def _kana_title(title: str) -> str:
    """Title with known English words replaced by their katakana reading."""
    words = re.findall(r"[A-Za-z]+|[^A-Za-z]+", title)
    return "".join(_KANA_READINGS.get(word.casefold(), word) for word in words)


_MAIN_NAMES = frozenset({"メイン", "メインチャット", "main", "mainchat", "principal", "chatprincipal"})

_SWITCH_PATTERNS = (
    re.compile(r"^(.+?)(?:に|へ)(?:切り替えて|切り換えて)(?:ください)?$"),
    re.compile(r"^switch (?:chat )?to (?:the )?(.+?)(?: chat)?$"),
    re.compile(r"^(?:cambia|pasa) (?:al|a el) chat (.+)$"),
)


def _spoken_key(text: str) -> str:
    """Para comparar lo dicho con un título: sin espacios, signos ni mayúsculas."""
    folded = unicodedata.normalize("NFKC", text).casefold()
    return "".join(char for char in folded if char.isalnum())


def load_aliases(path: object) -> dict[str, list[str]]:
    """別名辞書 chat-aliases.json: {"<チャット名>": ["読み方", "別名", ...]}。

    Muse (AI) がタイトルから読み方・別名を生成して置くファイルで、判定自体は
    決定的な文字列照合のまま。無い・壊れている場合は空辞書 (別名なしで続行)。
    """
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, TypeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    aliases: dict[str, list[str]] = {}
    for title, names in raw.items():
        if isinstance(names, dict):     # {"id": ..., "aliases": [...]} 形式も可
            if names.get("hidden") is True:
                continue                # "hidden": true はメニューにも音声照合にも出さない
            names = names.get("aliases")
        if isinstance(title, str) and isinstance(names, list):
            clean = [name.strip()[:120] for name in names
                     if isinstance(name, str) and name.strip()]
            if clean:
                aliases[title] = clean[:32]
    return aliases


def load_alias_chats(path: object) -> list[dict]:
    """辞書に id 付きで書かれたチャット一覧: メニュー初期表示用。

    Muse がサイドチャット一覧 (タイトル+id) を書き出しておくと、エンジン
    起動直後でも切替メニューに出る。id 無し項目は一覧には出ない。
    """
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, TypeError):
        return []
    if not isinstance(raw, dict):
        return []
    chats = []
    for title, entry in raw.items():
        if isinstance(title, str) and isinstance(entry, dict) and entry.get("hidden") is not True:
            chat_id = entry.get("id")
            if isinstance(chat_id, str) and chat_id.strip():
                chats.append({"id": chat_id.strip(), "title": title})
    return chats


def _read_alias_raw(path: object) -> dict | None:
    """辞書ファイルの中身そのまま。無い・壊れている・dict でない場合は None。"""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, TypeError):
        return None
    return raw if isinstance(raw, dict) else None


def hidden_alias_keys(user_path: object, seed_path: object) -> tuple[set[str], set[str]]:
    """``"hidden": true`` 項目の (id集合, タイトル集合)。

    ユーザー辞書が読めればそちら、無ければ同梱シードを見る。hidden な
    チャットは切替メニュー・音声照合から外し、自動追記でも戻さない
    (出したくないチャットは辞書に ``{"id": ..., "hidden": true}`` と書く)。
    シード側の事前非表示登録は、ユーザー辞書にその項目が無い間だけ効く
    (設定で表示に戻すとユーザー辞書に項目ができ、そちらが優先される)。
    """
    user_raw = _read_alias_raw(user_path)
    seed_raw = _read_alias_raw(seed_path)
    ids: set[str] = set()
    titles: set[str] = set()

    def collect(raw: dict | None) -> None:
        for title, entry in (raw or {}).items():
            if isinstance(entry, dict) and entry.get("hidden") is True:
                if isinstance(title, str):
                    titles.add(title)
                chat_id = entry.get("id")
                if isinstance(chat_id, str) and chat_id.strip():
                    ids.add(chat_id.strip())

    collect(user_raw)
    if seed_raw:
        known_titles = set(user_raw or {})
        known_ids = {entry["id"].strip() for entry in (user_raw or {}).values()
                     if isinstance(entry, dict)
                     and isinstance(entry.get("id"), str) and entry["id"].strip()}
        collect({title: entry for title, entry in seed_raw.items()
                 if title not in known_titles
                 and not (isinstance(entry, dict)
                          and isinstance(entry.get("id"), str)
                          and entry["id"].strip() in known_ids)})
    return ids, titles


def alias_chats(user_path: object, seed_path: object) -> list[dict]:
    """メニュー初期表示用の一覧: ユーザー辞書が読めればそちらだけ。

    全項目 hidden で空になってもシードへ戻さない (``or`` で繋ぐと、
    最後の1件を隠した瞬間にシードの全チャットが復活してしまう)。
    ユーザー辞書が無い・壊れている時だけシードを見る。
    """
    if _read_alias_raw(user_path) is not None:
        return load_alias_chats(user_path)
    return load_alias_chats(seed_path)


def aliases_for(user_path: object, seed_path: object) -> dict[str, list[str]]:
    """音声照合用の別名: ユーザー辞書が読めればそちらだけ (理由は
    ``alias_chats`` と同じ)。無い・壊れている時だけシードを見る。"""
    if _read_alias_raw(user_path) is not None:
        return load_aliases(user_path)
    return load_aliases(seed_path)


_alias_broken_warned = False


def append_alias_chats(user_path: object, seed_path: object, chats: list[dict]) -> int | None:
    """知ったサイドチャットをユーザー辞書 chat-aliases.json へ自動追記する。

    ``chats`` は ``SideChats.listing()`` 形式 (非アーカイブ、id/title)。
    既存項目・別名は一切上書き/削除しない (Muse や手書きの略称を守る)。
    タイトルだけあって id が無い項目には id を補う。ユーザー辞書が無ければ
    同梱シードから作ってから追記する。壊れたユーザー辞書は上書きせず
    None を返す (警告は一度だけ、タイトル/id は記録しない)。
    戻り値は追加・更新した件数 (0 = 変更なし)。
    """
    global _alias_broken_warned
    user = Path(user_path)
    raw = _read_alias_raw(user)
    seeded = False
    if raw is None:
        if user.exists():
            if not _alias_broken_warned:
                _alias_broken_warned = True
                log.warning("chat-aliases.json is unreadable; leaving it untouched")
            return None
        raw = _read_alias_raw(seed_path) or {}
        raw = json.loads(json.dumps(raw))   # シードの複製 (元の dict を触らない)
        seeded = True
    known_ids = {entry["id"].strip() for entry in raw.values()
                 if isinstance(entry, dict) and isinstance(entry.get("id"), str)
                 and entry["id"].strip()}
    hidden_ids, hidden_titles = hidden_alias_keys(user, seed_path) if not seeded else (set(), set())
    if seeded:      # シード内の hidden も尊重する
        for title, entry in raw.items():
            if isinstance(entry, dict) and entry.get("hidden") is True:
                hidden_titles.add(title)
                if isinstance(entry.get("id"), str):
                    hidden_ids.add(entry["id"].strip())
    changed = 0
    for chat in chats:
        if not isinstance(chat, dict):
            continue
        chat_id = chat.get("id")
        title = chat.get("title")
        if not (isinstance(chat_id, str) and chat_id.strip()
                and isinstance(title, str) and title.strip()):
            continue
        chat_id, title = chat_id.strip(), title.strip()
        if chat_id in known_ids or chat_id in hidden_ids or title in hidden_titles:
            continue
        entry = raw.get(title)
        if isinstance(entry, dict):
            if entry.get("hidden") is True or entry.get("id"):
                continue                # 別 id が書いてある項目は触らない
            entry["id"] = chat_id
        elif isinstance(entry, list):
            raw[title] = {"id": chat_id, "aliases": entry}
        elif entry is None:
            kana = _kana_title(title)
            raw[title] = {"id": chat_id, "aliases": [kana] if kana != title else []}
        else:
            continue                    # 想定外の形の項目は触らない
        known_ids.add(chat_id)
        changed += 1
    if not changed and not seeded:
        return 0
    try:
        user.parent.mkdir(parents=True, exist_ok=True)
        tmp = user.with_name(user.name + ".tmp")
        tmp.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, user)
    except OSError:
        if not _alias_broken_warned:
            _alias_broken_warned = True
            log.warning("chat-aliases.json could not be written; continuing without it")
        return None
    return changed


def all_alias_chats(user_path: object, seed_path: object,
                    listing: list[dict]) -> list[dict]:
    """設定画面のチェックリスト用: hidden 含む全サイドチャットと表示状態。

    辞書 (ユーザー辞書が読めればそちら、無ければ同梱シード) の id 付き
    項目を先に、辞書に無い既知チャット (``listing``) を後に並べる。
    ``hidden`` は辞書の ``"hidden": true`` (タイトル一致でも効く)。
    id の無い辞書項目は切替対象にならないので出さない。
    """
    raw = _read_alias_raw(user_path)
    if raw is None:
        raw = _read_alias_raw(seed_path) or {}
    hidden_ids, hidden_titles = hidden_alias_keys(user_path, seed_path)
    chats: list[dict] = []
    seen: set[str] = set()
    for title, entry in raw.items():
        if not (isinstance(title, str) and isinstance(entry, dict)):
            continue
        chat_id = entry.get("id")
        if not (isinstance(chat_id, str) and chat_id.strip()):
            continue
        chat_id = chat_id.strip()
        if chat_id in seen:
            continue
        seen.add(chat_id)
        chats.append({"id": chat_id, "title": title,
                      "hidden": entry.get("hidden") is True
                      or chat_id in hidden_ids or title in hidden_titles})
    for chat in listing:
        if not isinstance(chat, dict):
            continue
        chat_id, title = chat.get("id"), chat.get("title")
        if not (isinstance(chat_id, str) and chat_id.strip()
                and isinstance(title, str) and title.strip()):
            continue
        chat_id, title = chat_id.strip(), title.strip()
        if chat_id in seen:
            continue
        seen.add(chat_id)
        chats.append({"id": chat_id, "title": title,
                      "hidden": chat_id in hidden_ids or title in hidden_titles})
    return chats


def set_chat_hidden(user_path: object, seed_path: object, chat_id: object,
                    title: object, hidden: object) -> bool:
    """設定画面のチェック切替: 辞書項目の ``hidden`` を付け外しする。

    項目が無ければ作る (別名はカタカナ読みだけ)。既存の別名・略称は守る。
    ユーザー辞書が無ければ同梱シードから作ってから変更する。壊れた
    ユーザー辞書は上書きせず False。``hidden`` が bool でない場合も False。
    """
    if not isinstance(hidden, bool):
        return False
    if not (isinstance(chat_id, str) and chat_id.strip()
            and isinstance(title, str) and title.strip()):
        return False
    chat_id, title = chat_id.strip(), title.strip()
    user = Path(user_path)
    raw = _read_alias_raw(user)
    if raw is None:
        if user.exists():
            return False                # 壊れた辞書は上書きしない
        raw = json.loads(json.dumps(_read_alias_raw(seed_path) or {}))
    # id 一致を優先し、無ければタイトル一致の項目を使う。
    key = next((name for name, entry in raw.items()
                if isinstance(entry, dict)
                and isinstance(entry.get("id"), str)
                and entry["id"].strip() == chat_id), None)
    if key is None:
        key = title if title in raw else None
    if key is None:
        kana = _kana_title(title)
        raw[title] = {"id": chat_id, "aliases": [kana] if kana != title else []}
        key = title
    entry = raw[key]
    if isinstance(entry, list):
        entry = {"id": chat_id, "aliases": entry}
        raw[key] = entry
    if not isinstance(entry, dict):
        return False                    # 想定外の形の項目は触らない
    if not entry.get("id"):
        entry["id"] = chat_id
    if hidden:
        entry["hidden"] = True
    else:
        entry.pop("hidden", None)
    try:
        user.parent.mkdir(parents=True, exist_ok=True)
        tmp = user.with_name(user.name + ".tmp")
        tmp.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8")
        os.replace(tmp, user)
    except OSError:
        return False
    return True


def switch_command(text: object, chats: list[dict],
                   aliases: dict[str, list[str]] | None = None) -> str | None:
    """La orden hablada de cambiar de chat, si ``text`` lo es entera."""
    if not isinstance(text, str):
        return None
    said = " ".join(unicodedata.normalize("NFKC", text).split()).strip("「」『』\"")
    said = said.rstrip("。.!！?？、,")
    # Muletillas y «サイドチャット» delante del título: «えーっとサイドチャット Steam
    # ゲームバディに切り替えて» es la misma orden.
    said = re.sub(r"^(?:えーっと|えっと|あの|ok|オーケー|はい|サイドチャット|side ?chat)[\s、,]*", "", said, flags=re.IGNORECASE)
    fragment = None
    for pattern in _SWITCH_PATTERNS:
        found = pattern.match(said.casefold() if pattern is not _SWITCH_PATTERNS[0] else said)
        if found:
            fragment = found.group(1).strip()
            break
    if not fragment:
        # 文中でも「<名前>…切り替えて」があれば拾う (前置き・言い回しの揺れ対策)。
        found = re.search(r"(.+?)(?:に|へ)?(?:切り替えて|切り換えて)(?!ほしい)", said)
        if found:
            fragment = found.group(1).strip()
        else:
            # English / Spanish, mid-sentence too: "hey, switch to Steam please",
            # "oye, cambia al chat de Steam".
            loose = re.search(
                r"(?:switch (?:chat )?to (?:the )?|(?:cambia|pasa) (?:al|a el) chat (?:de )?)(.+?)(?: chat)?(?: please| por favor)?$",
                said.casefold())
            if loose:
                fragment = loose.group(1).strip()
    if not fragment:
        return None
    # «<título>チャットに切り替えて» y «<título>に切り替えて» valen igual; el
    # título entero se prueba primero, por si él mismo acaba en «チャット».
    variants = [fragment]
    for suffix in ("のチャット", "チャット"):
        if fragment.endswith(suffix) and len(fragment) > len(suffix):
            variants.append(fragment[: -len(suffix)])
    keys = [_spoken_key(variant) for variant in variants]
    if any(key in _MAIN_NAMES or "メインチャット" in key or "mainchat" in key for key in keys):
        return ""
    titled = [(chat.get("id"), _spoken_key(chat.get("title") or ""))
              for chat in chats if isinstance(chat, dict) and isinstance(chat.get("id"), str) and chat.get("id")]
    titled += [(chat.get("id"), _spoken_key(_kana_title(chat.get("title") or "")))
               for chat in chats if isinstance(chat, dict) and isinstance(chat.get("id"), str) and chat.get("id")]
    # 別名辞書 (chat-aliases.json): タイトルキーで引いた読み方・別名も候補にする。
    if aliases:
        for chat in chats:
            if not isinstance(chat, dict) or not isinstance(chat.get("id"), str) or not chat.get("id"):
                continue
            for alias in aliases.get(chat.get("title") or "", []):
                titled.append((chat.get("id"), _spoken_key(alias)))
    for key in keys:
        exact = list(dict.fromkeys(chat_id for chat_id, title in titled if title and title == key))
        if len(exact) == 1:
            return exact[0]
        if len(exact) > 1:
            return None
    for key in keys:
        if len(key) < 2:
            continue
        near = list(dict.fromkeys(chat_id for chat_id, title in titled
                if title and (key in title or title in key)))
        if len(near) == 1:
            return near[0]
        if len(near) > 1:
            return None
    # Una palabra distintiva basta si es única: «Steam ゲームバディ» no es el
    # título «Steam Game Buddy», pero «steam» solo está en ese chat.
    words = {word for variant in variants
             for word in re.findall(r"[A-Za-z]{3,}|[ァ-ヶー]{2,}|[一-鿿]{2,}", variant.casefold())}
    if words:
        near = list(dict.fromkeys(chat_id for chat_id, title in titled
                if title and any(word in title for word in words)))
        if len(near) == 1:
            return near[0]
    # A known katakana reading inside what was said: スチームゲムバディ still
    # contains スチーム, which only one chat title reads as.
    heard = [reading for reading in _KANA_READINGS.values()
             if len(reading) >= 3 and any(reading in variant for variant in variants)]
    if heard:
        near = list(dict.fromkeys(chat_id for chat_id, title in titled
                if title and any(reading in title for reading in heard)))
        if len(near) == 1:
            return near[0]
    return None
