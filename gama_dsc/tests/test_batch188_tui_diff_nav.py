"""Batch 188 offline tests: TUI multi-file diff navigation (sections/filter/title, App nav, keys, /diff)."""
import os
import queue
import sys
import types

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import gama_tui as tui

TWO = [
    "diff --git a/a.py b/a.py",
    "--- a/a.py",
    "+++ b/a.py",
    "@@ -1,2 +1,3 @@",
    " ctx",
    "+n1",
    "+n2",
    "-o1",
    "diff --git a/dir/b.txt b/dir/b.txt",
    "--- a/dir/b.txt",
    "+++ b/dir/b.txt",
    "@@ -1 +1 @@",
    "-x",
    "+y",
]


# ---------------- pure helpers ----------------
def test_sections_two_files_paths_counts_bounds():
    secs = tui.diff_file_sections(TWO)
    assert [s["path"] for s in secs] == ["a.py", "dir/b.txt"]
    assert (secs[0]["start"], secs[0]["end"]) == (0, 8)
    assert (secs[1]["start"], secs[1]["end"]) == (8, 14)
    assert (secs[0]["add"], secs[0]["del"]) == (2, 1)
    assert (secs[1]["add"], secs[1]["del"]) == (1, 1)


def test_sections_accepts_tuple_rows_and_empty():
    rows = [(t, None) for t in TWO]
    assert [s["path"] for s in tui.diff_file_sections(rows)] == ["a.py", "dir/b.txt"]
    for empty in (None, [], ()):
        assert tui.diff_file_sections(empty) == []


def test_sections_fallback_pairs_without_git_header():
    rows = ["--- a/x.py", "+++ b/x.py", "+a", "+b", "--- a/y.py", "+++ b/y.py", "-c"]
    secs = tui.diff_file_sections(rows)
    assert [s["path"] for s in secs] == ["x.py", "y.py"]
    assert (secs[0]["start"], secs[0]["end"], secs[0]["add"], secs[0]["del"]) == (0, 4, 2, 0)
    assert (secs[1]["start"], secs[1]["end"], secs[1]["add"], secs[1]["del"]) == (4, 7, 0, 1)


def test_sections_no_boundaries_returns_empty_and_filter_returns_all():
    rows = ["just text", "+added", "-removed"]
    assert tui.diff_file_sections(rows) == []
    out = tui.filter_diff_view(rows, 5)
    assert [t for t, _s in out] == rows
    assert [s for _t, s in out] == ["text", "add", "del"]


def test_sections_quoted_and_unquoted_paths_with_spaces():
    quoted = [
        'diff --git "a/my file.txt" "b/my file.txt"',
        '--- "a/my file.txt"',
        '+++ "b/my file.txt"',
        "@@ -1 +1 @@",
        "-a",
        "+b",
        'diff --git "a/caf\\303\\251.txt" "b/caf\\303\\251.txt"',
        '--- "a/caf\\303\\251.txt"',
        '+++ "b/caf\\303\\251.txt"',
        "-x",
        "+y",
    ]
    secs = tui.diff_file_sections(quoted)
    assert [s["path"] for s in secs] == ["my file.txt", "café.txt"]
    assert len(secs) == 2
    plain = [
        "diff --git a/my file.txt b/my file.txt",
        "--- a/my file.txt",
        "+++ b/my file.txt",
        "+x",
    ]
    assert [s["path"] for s in tui.diff_file_sections(plain)] == ["my file.txt"]


def test_filter_diff_view_selects_and_clamps():
    f0 = tui.filter_diff_view(TWO, 0)
    f1 = tui.filter_diff_view(TWO, 1)
    assert len(f0) == 8 and len(f1) == 6
    assert f0[0][0] == "diff --git a/a.py b/a.py"
    assert f1[0][0] == "diff --git a/dir/b.txt b/dir/b.txt"
    assert tui.filter_diff_view(TWO, 99) == f1
    assert tui.filter_diff_view(TWO, -4) == f0
    assert tui.filter_diff_view(TWO, "junk") == f0
    assert tui.filter_diff_view(TWO, None) == f0
    assert tui.filter_diff_view(None, 0) == []


def test_diff_title():
    secs = tui.diff_file_sections(TWO)
    assert tui.diff_title(secs, 0) == "Diff pregled: 1/2 a.py (+2 -1)"
    assert tui.diff_title(secs, 1) == "Diff pregled: 2/2 dir/b.txt (+1 -1)"
    assert tui.diff_title(secs, 50) == tui.diff_title(secs, 1)
    assert tui.diff_title(secs, "x") == tui.diff_title(secs, 0)
    assert tui.diff_title([], 0) == "Diff pregled"
    assert tui.diff_title(None, 3) == "Diff pregled"


# ---------------- App fixture ----------------
@pytest.fixture
def app(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    a = tui.App.__new__(tui.App)
    a.token = "tok-188"
    a.base = "http://127.0.0.1:1"
    a.sid = "sid-188"
    a.lines = []
    a.blocks = []
    a.agent_mode = "build"
    a.q = queue.Queue()
    a.history = []
    a.attachments = []
    a.lang = "bs"
    a.config = tui.default_config()
    a._cfg_path = str(tmp_path / "cfg.json")
    a.diff_file_idx = 0
    a.diff_scroll = 0
    a.diff_open = False
    a.diag_open = False
    a.worktree_diff_lines = None
    a._dirty = False
    for n in ("_persist_sid", "update_statusline"):
        monkeypatch.setattr(a, n, lambda *x, **k: None, raising=False)
    added = []
    monkeypatch.setattr(a, "add", lambda s, *x, **k: added.append(str(s)), raising=False)
    a.added = added
    return a


@pytest.fixture
def two(app):
    app.open_worktree_diff(list(TWO))
    return app


CM = types.SimpleNamespace(KEY_UP=259, KEY_DOWN=258, KEY_PPAGE=339, KEY_NPAGE=338,
                           KEY_HOME=262, KEY_END=360)


# ---------------- App navigation ----------------
def test_app_sections_count_and_view_is_current_file_only(two):
    assert two.diff_open is True
    assert two.diff_file_count() == 2
    assert [s["path"] for s in two.diff_sections()] == ["a.py", "dir/b.txt"]
    assert len(two.diff_all_view()) == 14
    assert len(two.diff_view()) == 8
    two.diff_file_idx = 1
    view = two.diff_view()
    assert len(view) == 6 and view[0][0].startswith("diff --git a/dir/b.txt")


def test_single_file_worktree_diff_len_unchanged(app):
    lines = ["diff --git a/a.txt b/a.txt", "+two", "-one"]
    app.open_worktree_diff(lines)
    assert app.diff_file_count() == 1
    assert len(app.diff_view()) == 3
    app.move_diff_file(1)
    assert len(app.diff_view()) == 3


def test_move_next_prev_clamps_and_resets_scroll(two):
    two.diff_scroll = 4
    assert two.move_diff_file(1) == (1, 2, "dir/b.txt")
    assert two.diff_file_idx == 1 and two.diff_scroll == 0
    assert two.move_diff_file(1) == (1, 2, "dir/b.txt")  # clamped at end
    assert two.move_diff_file(-1) == (0, 2, "a.py")
    assert two.move_diff_file(-1) == (0, 2, "a.py")  # clamped at start
    assert two._dirty is True


def test_move_with_no_sections(app):
    app.open_worktree_diff(["plain", "+x"])
    assert app.diff_file_count() == 0
    assert app.move_diff_file(1) == (0, 0, "")
    assert app.diff_file_idx == 0 and app.diff_scroll == 0
    assert app.jump_diff_file("x") is None
    assert len(app.diff_view()) == 2


def test_jump_by_substring_index_and_keywords(two):
    assert two.jump_diff_file("B.TXT") == (1, 2, "dir/b.txt")
    assert two.diff_file_idx == 1
    assert two.jump_diff_file("a.py") == (0, 2, "a.py")
    assert two.jump_diff_file("1") == (1, 2, "dir/b.txt")
    assert two.jump_diff_file(0) == (0, 2, "a.py")
    assert two.jump_diff_file("99") == (1, 2, "dir/b.txt")  # clamped
    assert two.jump_diff_file("next") == (1, 2, "dir/b.txt")
    assert two.jump_diff_file("prev") == (0, 2, "a.py")
    before = two.diff_file_idx
    assert two.jump_diff_file("nomatch-zzz") is None
    assert two.jump_diff_file(None) is None
    assert two.diff_file_idx == before


def test_scroll_clamps_at_zero(two):
    assert two.scroll_diff(3) == 3
    assert two.scroll_diff(-1) == 2
    assert two.scroll_diff(-100) == 0
    assert two.diff_scroll == 0
    assert two.scroll_diff("junk") == 0


def test_open_and_close_reset_state(two):
    two.diff_file_idx = 1
    two.diff_scroll = 5
    two.open_worktree_diff(list(TWO))
    assert two.diff_file_idx == 0 and two.diff_scroll == 0
    two.close_diff()
    assert two.diff_open is False and two.worktree_diff_lines is None


# ---------------- key handling ----------------
def test_keys_n_p_and_brackets(two):
    assert two.handle_key("n", CM) is True
    assert two.diff_file_idx == 1
    two.handle_key("p", CM)
    assert two.diff_file_idx == 0
    two.handle_key("]", CM)
    assert two.diff_file_idx == 1
    two.handle_key("[", CM)
    assert two.diff_file_idx == 0


def test_keys_scroll_page_home_end(two):
    two.handle_key("j", CM)
    two.handle_key("j", CM)
    assert two.diff_scroll == 2
    two.handle_key("k", CM)
    assert two.diff_scroll == 1
    two.handle_key(CM.KEY_DOWN, CM)
    assert two.diff_scroll == 2
    two.handle_key(CM.KEY_UP, CM)
    assert two.diff_scroll == 1
    two.handle_key(CM.KEY_NPAGE, CM)
    assert two.diff_scroll == 11
    two.handle_key(CM.KEY_PPAGE, CM)
    assert two.diff_scroll == 1
    two.handle_key("G", CM)
    assert two.diff_scroll == len(two.diff_view()) - 1 == 7
    two.handle_key("g", CM)
    assert two.diff_scroll == 0
    two.handle_key(CM.KEY_END, CM)
    assert two.diff_scroll == 7
    two.handle_key(CM.KEY_HOME, CM)
    assert two.diff_scroll == 0


def test_key_nav_resets_scroll_and_G_uses_current_file(two):
    two.handle_key("j", CM)
    two.handle_key("n", CM)
    assert two.diff_scroll == 0
    two.handle_key("G", CM)
    assert two.diff_scroll == 5  # second file has 6 rows


def test_key_escape_and_q_close(two):
    assert two.handle_key("\x1b", CM) is True
    assert two.diff_open is False
    two.open_worktree_diff(list(TWO))
    two.handle_key("q", CM)
    assert two.diff_open is False and two.worktree_diff_lines is None


def test_keys_consumed_while_open_unknown_key(two):
    idx = two.diff_file_idx
    assert two.handle_key("z", CM) is True
    assert two.diff_open is True and two.diff_file_idx == idx


# ---------------- /diff subcommands ----------------
def test_diff_files_lists_all(two):
    assert two.handle_diff_command("files") is True
    assert len(two.added) == 2
    assert "1/2 a.py (+2 -1)" in two.added[0]
    assert "2/2 dir/b.txt (+1 -1)" in two.added[1]
    two.added.clear()
    two.handle_diff_command("list")
    assert len(two.added) == 2


def test_diff_files_empty(app):
    app.open_worktree_diff(["no sections", "+x"])
    assert app.handle_diff_command("files") is True
    assert any("nema datoteka" in s for s in app.added)


def test_diff_next_prev_open_overlay(two):
    two.diff_open = False
    assert two.handle_diff_command("next") is True
    assert two.diff_file_idx == 1 and two.diff_open is True
    two.diff_open = False
    two.handle_diff_command("prev")
    assert two.diff_file_idx == 0 and two.diff_open is True


def test_diff_file_by_name_index_and_missing(two):
    two.diff_open = False
    two.handle_diff_command("file b.txt")
    assert two.diff_file_idx == 1 and two.diff_open is True
    two.handle_diff_command("file 0")
    assert two.diff_file_idx == 0
    two.added.clear()
    two.handle_diff_command("file zzz-none")
    assert two.diff_file_idx == 0
    assert any("nema datoteke: zzz-none" in s for s in two.added)
    two.added.clear()
    two.handle_diff_command("file")
    assert any("koristi: /diff file" in s for s in two.added)


def test_diff_scroll_and_usage(two):
    two.diff_open = False
    two.handle_diff_command("scroll 4")
    assert two.diff_scroll == 4 and two.diff_open is True
    two.handle_diff_command("scroll -9")
    assert two.diff_scroll == 0
    two.added.clear()
    two.handle_diff_command("scroll abc")
    assert any("koristi: /diff scroll" in s for s in two.added)
    two.added.clear()
    two.handle_diff_command("bogus")
    assert any("koristi: /diff" in s for s in two.added)


def test_slash_diff_dispatches_to_command(two):
    assert two.handle_slash("/diff next") is True
    assert two.diff_file_idx == 1 and two.diff_open is True
    assert two.handle_slash("/diff files") is True
    assert len(two.added) == 2
