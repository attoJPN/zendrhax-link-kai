"""画面写真の対象ウィンドウ選択 (stream-companion、プライバシー配慮)。

オーナーが app の設定で対象ウィンドウを選んだら、画面写真はそのウィンドウ
だけを撮る。識別子はタイトル (完全一致) ＋プロセス名で、ハンドルは再起動で
変わるため使わない。選んだウィンドウが閉じていたり、同じタイトル＋プロセスの
ウィンドウが複数あったり、除外アプリ・パスワードマネージャ保護の対象に
なっていたら、画面全体にフォールバックせずエラーにする (勝手に全体を
撮らないため)。

ここは Windows API に触れない純粋ロジックだけを置く: 列挙と撮影は
``executor_win`` / ``screen`` が行い、保護判定 (blocked/own) も呼び出し側が
済ませて渡す。Linux でもテストできるようにするため。
"""

from __future__ import annotations

from dataclasses import dataclass

# screenshot_sent の problem 値。app 側はこれで文言を出し分ける。
GONE = "window_gone"                # 選んだウィンドウがもう無い
AMBIGUOUS = "window_ambiguous"      # 同じタイトル＋プロセスが複数ある
BLOCKED = "window_blocked"          # 除外アプリ・パスワードマネージャ等の保護対象
MINIMIZED = "window_minimized"      # 最小化されていて撮れない
ELEVATED = "window_elevated"        # 管理者権限で動いていて撮れない (UIPI)


class WindowProblem(Exception):
    """対象ウィンドウを撮れない理由。``problem`` は app に返す値そのもの。"""

    def __init__(self, problem: str):
        super().__init__(problem)
        self.problem = problem


@dataclass(frozen=True)
class WindowEntry:
    """一覧・照合に使うウィンドウ 1 件。``handle`` は撮影直前の解決でのみ使う。"""

    title: str
    process: str = ""               # プロセス名 (小文字、例 "game.exe")。不明なら空
    handle: int = 0
    blocked: bool = False           # 除外アプリ・パスワードマネージャ等の保護対象
    own: bool = False               # この app 自身のウィンドウ
    elevated: bool = False          # 管理者権限 (または判定不能): PrintWindow が通らない


def listed(entries: list[WindowEntry], limit: int = 60) -> list[dict]:
    """app の選択 UI に出す一覧。保護対象と自 app は出さない。

    同じタイトル＋プロセスが複数あっても 1 件にまとめる (選択肢としては同じで、
    撮影時に曖昧として弾く)。順序は列挙順 (前面から) を保つ。
    """
    seen: set[tuple[str, str]] = set()
    out: list[dict] = []
    for entry in entries:
        if entry.blocked or entry.own or entry.elevated or not entry.title.strip():
            continue
        key = (entry.title, entry.process.lower())
        if key in seen:
            continue
        seen.add(key)
        out.append({"title": entry.title, "process": entry.process.lower()})
        if len(out) >= limit:
            break
    return out


def resolve(entries: list[WindowEntry], title: object, process: object = "") -> WindowEntry:
    """選ばれたタイトル (完全一致) ＋プロセス名から撮影対象を 1 件に決める。

    決められない場合は ``WindowProblem``。画面全体へのフォールバックはしない。
    プロセス名が空の指定 (古い設定など) はタイトルだけで照合する。
    """
    wanted_title = title.strip() if isinstance(title, str) else ""
    wanted_process = process.strip().lower() if isinstance(process, str) else ""
    if not wanted_title:
        raise WindowProblem(GONE)
    matches = [entry for entry in entries
               if entry.title.strip().lower() == wanted_title.lower()
               and (not wanted_process or entry.process.lower() == wanted_process)]
    if not matches:
        raise WindowProblem(GONE)
    if any(entry.blocked or entry.own for entry in matches):
        raise WindowProblem(BLOCKED)
    if all(entry.elevated for entry in matches):
        # 保存済み対象が管理者権限で開き直された等。一覧には出ないが、
        # 撮影時に汎用エラーではなく理由を返す。全体には落とさない。
        raise WindowProblem(ELEVATED)
    matches = [entry for entry in matches if not entry.elevated]
    if len(matches) > 1:
        raise WindowProblem(AMBIGUOUS)
    return matches[0]


def parse_choice(window: object) -> tuple[str, str] | None:
    """app から来た ``window`` 指定を (タイトル, プロセス名) にする。

    ``None`` / 空は「画面全体」の明示指定として ``None`` を返す。形が壊れて
    いる指定は全体扱いにせず ``WindowProblem(GONE)`` (プライバシー上、
    読めない指定で全体を撮らない)。
    """
    if window is None:
        return None
    if not isinstance(window, dict):
        raise WindowProblem(GONE)
    title = window.get("title")
    if not isinstance(title, str) or not title.strip():
        raise WindowProblem(GONE)
    process = window.get("process")
    return title.strip(), process.strip().lower() if isinstance(process, str) else ""
