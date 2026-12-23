"""window_pick: 画面写真のウィンドウ限定 (一覧の保護除外、解決、フォールバック禁止)。

Windows API には触れない純粋ロジックのテスト。ネットワークも使わない。
"""

from __future__ import annotations

import sys as _sys
import unittest
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

from musewin import window_pick
from musewin.window_pick import WindowEntry, WindowProblem


def entry(title, process="game.exe", handle=1, **kw):
    return WindowEntry(title=title, process=process, handle=handle, **kw)


class ListedTest(unittest.TestCase):
    def test_excludes_blocked_own_and_untitled(self):
        entries = [
            entry("Game"),
            entry("Vault", "keepass.exe", 2, blocked=True),
            entry("Zendrhax Link", "zendrhaxlink.exe", 3, own=True),
            entry("  ", "x.exe", 4),
            entry("Editor", "code.exe", 5),
        ]
        self.assertEqual(window_pick.listed(entries),
                         [{"title": "Game", "process": "game.exe"},
                          {"title": "Editor", "process": "code.exe"}])

    def test_excludes_elevated(self):
        # 管理者権限のウィンドウは PrintWindow が通らず撮れないので候補に出さない。
        entries = [entry("Task Manager", "taskmgr.exe", 2, elevated=True), entry("Game")]
        self.assertEqual(window_pick.listed(entries),
                         [{"title": "Game", "process": "game.exe"}])

    def test_dedupes_same_title_and_process_keeping_order(self):
        entries = [entry("Game", handle=1), entry("Game", handle=2),
                   entry("Game", "other.exe", 3)]
        self.assertEqual([w["process"] for w in window_pick.listed(entries)],
                         ["game.exe", "other.exe"])


class ResolveTest(unittest.TestCase):
    def test_exact_title_and_process(self):
        entries = [entry("Game - Stage 1", handle=7), entry("Game", "other.exe", 8)]
        self.assertEqual(window_pick.resolve(entries, "Game - Stage 1", "game.exe").handle, 7)

    def test_substring_does_not_match(self):
        # 部分一致で別のウィンドウを撮らない (プライバシー)。
        with self.assertRaises(WindowProblem) as caught:
            window_pick.resolve([entry("Game - Stage 1")], "Game", "game.exe")
        self.assertEqual(caught.exception.problem, window_pick.GONE)

    def test_gone_when_closed_or_process_differs(self):
        for title, process in (("Game", "other.exe"), ("Closed", "game.exe"), ("", "game.exe")):
            with self.assertRaises(WindowProblem) as caught:
                window_pick.resolve([entry("Game")], title, process)
            self.assertEqual(caught.exception.problem, window_pick.GONE)

    def test_ambiguous_same_title_and_process(self):
        entries = [entry("Game", handle=1), entry("Game", handle=2)]
        with self.assertRaises(WindowProblem) as caught:
            window_pick.resolve(entries, "Game", "game.exe")
        self.assertEqual(caught.exception.problem, window_pick.AMBIGUOUS)

    def test_blocked_or_own_is_blocked_not_gone(self):
        for kw in ({"blocked": True}, {"own": True}):
            with self.assertRaises(WindowProblem) as caught:
                window_pick.resolve([entry("Game", **kw)], "Game", "game.exe")
            self.assertEqual(caught.exception.problem, window_pick.BLOCKED)

    def test_elevated_is_elevated_not_generic(self):
        with self.assertRaises(WindowProblem) as caught:
            window_pick.resolve([entry("Admin", "powershell.exe", elevated=True)],
                                "Admin", "powershell.exe")
        self.assertEqual(caught.exception.problem, window_pick.ELEVATED)

    def test_non_elevated_twin_wins_over_elevated(self):
        entries = [entry("Shell", "powershell.exe", 1, elevated=True),
                   entry("Shell", "powershell.exe", 2)]
        self.assertEqual(window_pick.resolve(entries, "Shell", "powershell.exe").handle, 2)

    def test_empty_process_matches_by_title_only(self):
        self.assertEqual(window_pick.resolve([entry("Game")], "Game", "").handle, 1)


class ParseChoiceTest(unittest.TestCase):
    def test_none_means_whole_screen(self):
        self.assertIsNone(window_pick.parse_choice(None))

    def test_dict_choice(self):
        self.assertEqual(window_pick.parse_choice({"title": " Game ", "process": "GAME.EXE"}),
                         ("Game", "game.exe"))
        self.assertEqual(window_pick.parse_choice({"title": "Game"}), ("Game", ""))

    def test_broken_choice_is_not_whole_screen(self):
        # 読めない指定で全体を撮らない。
        for bad in ("Game", 42, {}, {"title": ""}, {"title": None}, {"process": "game.exe"}):
            with self.assertRaises(WindowProblem) as caught:
                window_pick.parse_choice(bad)
            self.assertEqual(caught.exception.problem, window_pick.GONE)


if __name__ == "__main__":
    unittest.main()
