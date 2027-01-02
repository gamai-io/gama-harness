"""Batch 174 offline tests: TUI structured rendering (tool cards, reasoning, diff, diagnostics, statusline).

Headless only: no curses init, no network. Renderer helper names are resolved
against gama_tui via candidate aliases; if absent the dependent test is
skipped explicitly (reducer-only tests always run).
"""
import pytest

import gama_tui as tui

SECRET = "tok-SECRET-174"

DIFF = "--- a/src/foo.py\n+++ b/src/foo.py\n@@ -1,2 +1,3 @@\n line\n-old\n+new\n+more\n"


def _find(obj, *names):
    for n in names:
        f = getattr(obj, n, None)
        if callable(f):
            return f
    pytest.skip("renderer API not present: %s" % "/".join(names))


def _lines(x):
    if isinstance(x, str):
        return x.splitlines()
    return [str(i) for i in (x or [])]


def _turn():
    st = tui.new_turn_state()
    evs = [
        {"type": "reason", "text": "thinking about it\nsecond thought"},
        {"type": "tool", "id": "t1", "name": "read_file", "preview": '{"path": "src/foo.py"}'},
        {"type": "tool_result", "id": "t1", "name": "read_file", "ok": True, "ms": 42, "text": "content"},
        {"type": "tool", "id": "t2", "name": "run_cmd", "preview": "pytest -q"},
        {"type": "tool_result", "id": "t2", "name": "run_cmd", "ok": False, "ms": 1500, "text": "boom"},
        {"type": "tool", "id": "t3", "name": "grep", "preview": "needle"},
        {"type": "diff", "path": "src/foo.py", "diff": DIFF},
        {"type": "diag", "file": "src/foo.py", "line": 7, "severity": "error",
         "message": "undefined name x"},
        {"type": "delta", "text": "hello "},
        {"type": "delta", "text": "world"},
        {"type": "step_receipt", "step": 1, "usage": {"total_tokens": 10},
         "cost_usd": 0.0123, "ctx_pct": 37},
        {"type": "done", "say": "final answer"},
    ]
    for e in evs:
        tui.reduce_turn_event(st, e)
    return st


class FakeScr:
    def __init__(self, h=24, w=100):
        self.h, self.w = h, w
        self.calls = []

    def getmaxyx(self):
        return (self.h, self.w)

    def erase(self):
        self.calls.append(("erase",))

    def addnstr(self, y, x, s, n, attr=0):
        self.calls.append(("addnstr", y, x, str(s)[:n]))

    def move(self, y, x):
        self.calls.append(("move", y, x))

    def refresh(self):
        self.calls.append(("refresh",))

    def bkgd(self, *a):
        pass

    def text(self):
        return "\n".join(c[3] for c in self.calls if c[0] == "addnstr")


def _app():
    import curses
    a = tui.App.__new__(tui.App)
    a.curses = curses
    return a


def _full_app():
    a = _app()
    a.lines, a.stream_text, a.input, a.cursor, a.scroll = [], "", "", 0, 0
    a.status, a.sid, a.model, a.theme = "ok", "sid-0123456789", "mm", tui.DEFAULT_THEME
    a.permission_mode = ""
    a.ctx_pct = a.cost = a.elapsed_s = None
    a.approvals_count = 0
    a.keybinds = tui._clean_keybinds(None)
    a.help_open = a.sessions_open = a.palette_open = False
    a.busy = False
    a.turn_state = None
    return a


# ---- reducer state feeding the renderers -------------------------------

def test_reducer_sequence_state():
    st = _turn()
    assert st["tools"]["t1"]["status"] == "done" and st["tools"]["t1"]["ms"] == 42
    assert st["tools"]["t2"]["status"] == "error"
    assert st["tools"]["t3"]["status"] == "running"
    assert st["diff_stats"]["add"] >= 2 and st["diff_stats"]["del"] >= 1
    assert st["diagnostics"] and st["done"] and st["text"] == "final answer"


# ---- tool cards ---------------------------------------------------------

def test_tool_cards_lines():
    f = _find(tui, "format_tool_cards", "tool_card_lines", "render_tool_cards", "tool_cards")
    out = "\n".join(_lines(f(_turn())))
    assert "✓" in out and "✕" in out
    assert "read_file" in out and "run_cmd" in out and "grep" in out
    assert "42" in out
    assert "src/foo.py" in out or "pytest" in out
    assert SECRET not in out


def test_tool_cards_empty_and_garbage():
    f = _find(tui, "format_tool_cards", "tool_card_lines", "render_tool_cards", "tool_cards")
    _lines(f(tui.new_turn_state()))
    for bad in (None, {}, {"tools": None}, {"tools": {"x": "notdict"}}):
        _lines(f(bad))


# ---- reasoning ----------------------------------------------------------

def test_reasoning_collapsed_and_expanded():
    f = _find(tui, "format_reasoning", "reasoning_lines", "render_reasoning")
    st = _turn()
    st["reasoning_expanded"] = False
    collapsed = _lines(f(st))
    st["reasoning_expanded"] = True
    expanded = _lines(f(st))
    assert collapsed
    assert "second thought" not in "\n".join(collapsed)
    assert "second thought" in "\n".join(expanded)


def test_reasoning_absent_safe():
    f = _find(tui, "format_reasoning", "reasoning_lines", "render_reasoning")
    _lines(f(tui.new_turn_state()))


# ---- diff ---------------------------------------------------------------

def test_diff_summary_and_viewer():
    summ = _find(tui, "format_diff_summary", "diff_summary_lines", "render_diff_summary")
    out = "\n".join(_lines(summ(_turn())))
    assert "src/foo.py" in out and "+" in out and "-" in out
    view = _find(tui, "format_diff_view", "diff_view_lines", "render_diff_view",
                 "diff_viewer_lines")
    vl = _lines(view(DIFF))
    assert "@@" in "\n".join(vl)
    assert any("+new" in x for x in vl) and any("-old" in x for x in vl)


def test_diff_viewer_safe_inputs():
    view = _find(tui, "format_diff_view", "diff_view_lines", "render_diff_view",
                 "diff_viewer_lines")
    for bad in ("", None, "not a diff at all"):
        _lines(view(bad))


# ---- diagnostics --------------------------------------------------------

def test_diag_panel_entries_and_empty():
    f = _find(tui, "format_diag_panel", "diag_panel_lines", "render_diag_panel",
              "format_diagnostics")
    out = "\n".join(_lines(f(_turn())))
    assert "src/foo.py" in out and "7" in out and "undefined name x" in out
    empty = "\n".join(_lines(f(tui.new_turn_state()))).lower()
    assert empty.strip()
    assert any(w in empty for w in ("no diag", "nema", "none", "0"))


# ---- statusline ---------------------------------------------------------

def test_statusline_ctx_cost_from_turn_state():
    st = _turn()
    assert st["ctx_pct"] == 37
    assert st["cost_usd"] == pytest.approx(0.0123)
    a = _full_app()
    a.turn_state = st
    for name in ("sync_turn_statusline", "_sync_statusline", "update_from_turn_state"):
        if callable(getattr(a, name, None)):
            getattr(a, name)()
            break
    else:
        a.update_statusline(ctx_pct=st["ctx_pct"], cost=st["cost_usd"])
    line = tui.render_statusline(a.status_state(), "concise")
    assert "37" in line and "0.01" in line


# ---- blocks / display_lines --------------------------------------------

def test_display_lines_plain_fallback_and_order():
    a = _app()
    a.lines = ["one", "two"]
    a.stream_text = "partial\nstream"
    assert a.display_lines() == ["one", "two", "partial", "stream"]
    a.stream_text = ""
    assert a.display_lines() == ["one", "two"]


def test_display_lines_with_turn_state_keeps_lines():
    a = _full_app()
    a.lines = ["a", "b", "c"]
    a.turn_state = _turn()
    dl = a.display_lines()
    assert dl[:3] == ["a", "b", "c"]
    assert a.lines == ["a", "b", "c"]


# ---- draw with fake stdscr ---------------------------------------------

def test_draw_fake_stdscr_header_and_status():
    a = _full_app()
    a.token = SECRET
    a.lines = ["hello"]
    a.input, a.cursor = "abc", 3
    a.ctx_pct, a.cost, a.elapsed_s = 12, 0.5, 3
    a.turn_state = _turn()
    s = FakeScr()
    a.draw(s)
    txt = s.text()
    assert "GAMA TUI" in txt and "hello" in txt and "12" in txt
    assert ("refresh",) in s.calls
    assert SECRET not in txt


def test_draw_tiny_screen_no_exception():
    a = _full_app()
    a.lines = ["x"] * 5
    a.draw(FakeScr(6, 20))


# ---- toggles on partial App --------------------------------------------

@pytest.mark.parametrize("names", [
    ("toggle_tools", "toggle_tool_cards"),
    ("toggle_reasoning", "toggle_reason"),
    ("toggle_diff", "toggle_diff_viewer"),
    ("toggle_diag", "toggle_diagnostics"),
])
def test_toggles_safe_on_partial_app(names):
    a = tui.App.__new__(tui.App)
    f = _find(a, *names)
    f()
    f()
    a.turn_state = tui.new_turn_state()
    f()


# ---- backwards compat ---------------------------------------------------

def test_backwards_compat_statusline():
    line = tui.render_statusline({"model": "m", "sid": "abcdefghij", "ctx_pct": 5, "cost": 0.1,
                                  "elapsed_s": 1, "approvals": 0, "fleet": "ok"}, "concise")
    assert "m" in line and "5" in line
    assert tui.truncate("abcdef", 3)


def test_assistant_render_scrubs_secrets():
    import gama_tui as tui
    st = tui.new_turn_state()
    st["say"] = "done token=supersecret123 api_key=sk-ABCDEFGH123456"
    txt = "\n".join(str(b.get("text")) for b in tui.render_turn_blocks(st))
    assert "supersecret123" not in txt and "sk-ABCDEFGH123456" not in txt
