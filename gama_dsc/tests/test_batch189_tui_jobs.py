"""Batch 189 offline tests: TUI jobs/process activity overlay + HTTP helpers."""
import os
import queue
import sys
import types

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import gama_tui as tui


def _resp(data=None, ok=True, status=200, err=None):
    r = {"ok": ok, "status": status}
    if data is not None:
        r["data"] = data
    if err is not None:
        r["err"] = err
    return r


# ---------------- pure helpers ----------------
def test_normalize_activity_rows_merges_status_and_jobs():
    status = _resp({"ok": True,
                    "jobs": [{"id": "j1", "state": "running", "preview": "run job"}],
                    "subagents": [{"id": "s1", "status": "running", "role": "explore",
                                   "description": "look around"}],
                    "processes": [{"pid": 99, "cmd": "sleep 10", "sid": "sid1", "age_s": 5}]})
    jobs = _resp({"ok": True, "jobs": [
        {"job_id": "j1", "state": "queued", "sid": "sid1"},
        {"job_id": "j2", "state": "queued", "preview": "bg job"}]})
    rows = tui.normalize_activity_rows(status, jobs)
    assert [r["kind"] for r in rows] == ["sub", "proc", "job", "job"]
    assert [r["id"] for r in rows] == ["s1", "99", "j1", "j2"]
    assert rows[0]["summary"] == "look around"
    assert rows[1]["pid"] == 99 and rows[1]["status"] == "running"
    assert rows[2]["status"] == "queued" and rows[2]["preview"] == "run job"
    assert rows[3]["status"] == "queued"
    assert all(r["text"].startswith(r["kind"][:4].ljust(4)) for r in rows)


def test_normalize_activity_rows_bad_and_empty():
    assert tui.normalize_activity_rows(None, None) == []
    assert tui.normalize_activity_rows({}, {}) == []
    assert tui.normalize_activity_rows({"data": {}}, {"jobs": [{"bad": "no-id"}]}) == []
    rows = tui.normalize_activity_rows({"jobs": [{"job_id": "x", "state": "done"}]})
    assert len(rows) == 1 and rows[0]["kind"] == "job" and rows[0]["id"] == "x"


def test_activity_items_wrapper_and_bad_inputs():
    status = _resp({"ok": True, "processes": [{"pid": 7, "cmd": "p", "sid": "s"}]})
    items = tui.activity_items(status, {"jobs": [{"job_id": "j1", "state": "queued"}]})
    assert [i["kind"] for i in items] == ["proc", "job"]
    assert items[0]["preview"] == "p" and items[0]["state"] == "running"
    assert items[0]["raw"]["kind"] == "proc"
    assert tui.activity_items(None, None) == []
    assert tui.activity_items({"data": {}}, {"jobs": [{"bad": "no-id"}]}) == []


def test_format_activity_rows_styles_and_scrub():
    secret = "sk-proj-" + "A" * 32
    rows = tui.normalize_activity_rows({
        "subagents": [{"id": "s1", "status": "failed", "description": "bad " + secret}],
        "processes": [{"pid": 7, "cmd": "sleep", "status": "running"}],
        "jobs": [{"id": "j1", "state": "done", "preview": "ok"}],
    })
    lines = tui.format_activity_rows(rows)
    assert len(lines) == 3 and secret not in "\n".join(lines)
    assert tui.activity_row_styles(rows) == ["del", "proc", "add"]
    text, styles = tui.activity_view(rows)
    assert text == lines and styles == ["del", "proc", "add"]
    assert tui.format_activity_row(None) == ""
    assert tui.format_activity_rows(None) == []


def test_activity_counts_and_title():
    items = [
        {"kind": "job", "id": "j1", "state": "running", "preview": "p1"},
        {"kind": "sub", "id": "s1", "state": "done", "preview": "p2"},
        {"kind": "proc", "id": "7", "state": "running", "preview": "p3"},
    ]
    assert tui.activity_counts(items) == {"job": 1, "sub": 1, "proc": 1, "agent": 0}
    title = tui.activity_title(items, 2)
    assert "jobs 1 sub 1 proc 1" in title and "3/3" in title


def test_format_job_detail():
    r = _resp({"job_id": "j1", "state": "done", "sid": "s1",
               "err": "warn " + "sk-" + "B" * 30, "say": "hello\nworld"})
    lines = tui.format_job_detail(r)
    joined = "\n".join(lines)
    assert "job: j1" in joined and "status: done" in joined and "sid: s1" in joined
    assert "say: hello" in joined and "say: world" in joined
    assert "sk-" + "B" * 30 not in joined
    err = tui.format_job_detail({"ok": False, "status": 500, "err": "boom"})
    assert any("err: boom" in x for x in err)
    assert tui.format_job_detail(None) == ["(nema detalja)"]
    many = tui.format_job_detail(_resp({"say": "\n".join("x%d" % i for i in range(20))}), max_lines=4)
    assert len(many) <= 4


def test_format_process_detail_and_sub_agent_detail():
    lines = tui.format_process_detail(_resp({"pid": 7, "status": "exited", "rc": 0,
                                             "tail": "line1\nline2"}))
    assert "proc pid=7 status=exited rc=0" in lines[0]
    assert "line1" in lines and "line2" in lines
    err = tui.format_process_detail({"ok": False, "status": 403, "err": "denied"})
    assert any("err: denied" in x for x in err)
    assert tui.format_process_detail({"ok": True, "data": {"pid": 1}}) == ["proc pid=1", "(nema izlaza)"]
    assert tui.format_process_detail(None) == ["(nema izlaza)"]
    sub = tui.format_sub_detail({"id": "sub1", "status": "running", "role": "explore",
                                 "description": "look", "parent_sid": "p1"})
    joined = "\n".join(sub)
    assert "sub: sub1" in joined and "status: running" in joined and "task: look" in joined
    assert "parent_sid: p1" in joined
    agent = tui.format_agent_detail({"sid": "a1", "state": "working", "tool": "fs_read",
                                     "path": "a.py"})
    assert "agent: a1" in agent and "tool: fs_read" in "\n".join(agent)


# ---------------- HTTP helpers ----------------
def test_http_helpers_paths_and_bodies(monkeypatch):
    calls = []

    def fake_http(method, path, body=None, token="", base=None, timeout=60):
        calls.append((method, path, body, token, timeout))
        if path == "/jobs" and method == "GET":
            return _resp({"ok": True, "jobs": [{"job_id": "j1", "state": "running"}]})
        if path == "/subagents/status":
            return _resp({"ok": True, "active": [{"id": "s1", "status": "running"}],
                          "background": [{"id": "s2", "status": "queued"}], "running": 1})
        return _resp({})

    monkeypatch.setattr(tui, "_http", fake_http)
    tui.get_agents_status("tok", "http://127.0.0.1:1")
    tui.get_bg_jobs("tok", "http://127.0.0.1:1")
    lb = tui.list_bg_jobs("tok", "http://127.0.0.1:1")
    tui.get_bg_job("a b", "tok", "http://127.0.0.1:1")
    tui.cancel_bg_job("j/1", "tok", "http://127.0.0.1:1")
    tui.cancel_subagent_api("sub1", "tok", "http://127.0.0.1:1")
    tui.process_action_api("wait", pid=7, tail=20, timeout=12, token="tok",
                           base="http://127.0.0.1:1")
    sub = tui.get_subagents_status("tok", "http://127.0.0.1:1")
    assert calls[0][0:2] == ("GET", "/agents/status")
    assert calls[1][0:2] == ("GET", "/jobs")
    assert lb["ok"] is True and lb["count"] == 1 and lb["jobs"][0]["id"] == "j1"
    assert calls[3][0:2] == ("GET", "/jobs?id=a%20b")
    assert calls[4][0:3] == ("POST", "/job/j%2F1/cancel", {})
    assert calls[5][0:3] == ("POST", "/subagents/cancel", {"id": "sub1"})
    assert calls[6][0:2] == ("POST", "/process")
    assert calls[6][2] == {"action": "wait", "pid": 7, "tail": 20, "timeout": 12}
    assert sub["ok"] is True and sub["running"] == 1
    assert [x["id"] for x in sub["items"]] == ["s1", "s2"]


def test_list_bg_jobs_bad_response(monkeypatch):
    monkeypatch.setattr(tui, "_http", lambda *a, **k: None)
    r = tui.list_bg_jobs("t", "http://127.0.0.1:1")
    assert r["ok"] is False and r["jobs"] == [] and r["count"] == 0


# ---------------- App fixture ----------------
class _FakeScr:
    def __init__(self):
        self.calls = []

    def getmaxyx(self):
        return (24, 100)

    def erase(self):
        pass

    def addnstr(self, *a, **k):
        pass

    def refresh(self):
        pass

    def move(self, *a, **k):
        pass


@pytest.fixture
def app(monkeypatch, tmp_path):
    import curses
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    a = tui.App.__new__(tui.App)
    a.curses = curses
    a.token = "tok-189"
    a.base = "http://127.0.0.1:1"
    a.sid = "sid-189"
    a.lines = []
    a.blocks = []
    a.stream_text = ""
    a.input = ""
    a.cursor = 0
    a.scroll = 0
    a.status = "ok"
    a.model = "mm"
    a.theme = tui.DEFAULT_THEME
    a.permission_mode = ""
    a.ctx_pct = a.cost = a.elapsed_s = None
    a.approvals_count = 0
    a.keybinds = tui._clean_keybinds(None)
    a.help_open = a.sessions_open = a.palette_open = False
    a.diff_open = a.diag_open = a.jobs_open = False
    a.busy = False
    a.turn_state = None
    a.agent_mode = "build"
    a.history = []
    a.attachments = []
    a.lang = "bs"
    a.config = tui.default_config()
    a._cfg_path = str(tmp_path / "cfg.json")
    a.jobs_items = []
    a.jobs_idx = 0
    a.jobs_scroll = 0
    a.jobs_detail = []
    a.jobs_detail_id = ""
    a.jobs_error = ""
    a.jobs_msg = ""
    a.jobs_loading = False
    a._dirty = False
    added = []
    monkeypatch.setattr(a, "add", lambda s, *x, **k: added.append(str(s)), raising=False)
    a.added = added
    for n in ("_persist_sid", "update_statusline"):
        monkeypatch.setattr(a, n, lambda *x, **k: None, raising=False)
    return a


STATUS = _resp({"ok": True, "processes": [{"pid": 99, "cmd": "sleep 10", "sid": "sid-189"}],
                "subagents": [{"id": "s1", "status": "running", "description": "explore"}]})
JOBLIST = {"ok": True, "jobs": [{"job_id": "j1", "state": "running", "sid": "sid-189"},
                                {"job_id": "j2", "state": "queued", "preview": "queued"}]}


def _items():
    return [
        {"kind": "job", "id": "j1", "status": "running", "state": "running", "preview": "job one", "sid": "sid-189"},
        {"kind": "sub", "id": "s1", "status": "running", "state": "running", "preview": "sub", "sid": "sid-189"},
        {"kind": "proc", "id": "99", "pid": 99, "status": "running", "state": "running", "preview": "sleep", "sid": "sid-189"},
    ]


def test_refresh_jobs_and_errors(app, monkeypatch):
    monkeypatch.setattr(tui, "get_agents_status", lambda *a, **k: STATUS)
    monkeypatch.setattr(tui, "list_bg_jobs", lambda *a, **k: dict(JOBLIST))
    rows = app.refresh_jobs()
    assert [r["id"] for r in rows] == ["s1", "99", "j1", "j2"]
    assert app.jobs_error == "" and app.jobs_loading is False
    monkeypatch.setattr(tui, "get_agents_status", lambda *a, **k: {"ok": False, "err": "down"})
    monkeypatch.setattr(tui, "list_bg_jobs", lambda *a, **k: {"ok": False, "err": "down2"})
    monkeypatch.setattr(tui, "get_bg_jobs", lambda *a, **k: {"ok": False, "err": "down3"})
    app.jobs_idx = 9
    assert app.refresh_jobs() == []
    assert "down" in app.jobs_error and app.jobs_idx == 0 and "greska" in app.jobs_msg


def test_open_close_selection_scroll(app, monkeypatch):
    monkeypatch.setattr(tui, "get_agents_status", lambda *a, **k: STATUS)
    monkeypatch.setattr(tui, "list_bg_jobs", lambda *a, **k: dict(JOBLIST))
    app.diff_open = True
    app.diag_open = True
    app.jobs_detail = ["old"]
    app.jobs_scroll = 9
    assert app.open_jobs() is True
    assert app.jobs_open and not app.diff_open and not app.diag_open
    assert app.jobs_detail == [] and app.jobs_scroll == 0 and app.jobs_detail_id == ""
    assert len(app.jobs_items) == 4
    app.jobs_idx = 0
    app.move_jobs(1)
    assert app.jobs_selected()["id"] == "99"
    app.move_jobs(99)
    assert app.jobs_idx == 3
    app.move_jobs(-99)
    assert app.jobs_idx == 0
    app.jobs_detail = ["a", "b", "c"]
    app.scroll_jobs(1)
    assert app.jobs_scroll == 1
    app.scroll_jobs(99)
    assert app.jobs_scroll == 2
    app.scroll_jobs(-99)
    assert app.jobs_scroll == 0
    app.close_jobs()
    assert app.jobs_open is False and app.jobs_detail == [] and app.jobs_idx == 0
    app.jobs_items = []
    assert app.jobs_selected() is None


def test_open_jobs_empty_and_error_messages(app, monkeypatch):
    monkeypatch.setattr(tui, "get_agents_status", lambda *a, **k: _resp({"ok": True}))
    monkeypatch.setattr(tui, "list_bg_jobs", lambda *a, **k: {"ok": True, "jobs": []})
    app.open_jobs()
    assert any("nema aktivnosti" in s for s in app.added)
    app.added.clear()
    monkeypatch.setattr(tui, "get_agents_status", lambda *a, **k: {"ok": False, "err": "down"})
    monkeypatch.setattr(tui, "list_bg_jobs", lambda *a, **k: {"ok": False, "err": "down2"})
    monkeypatch.setattr(tui, "get_bg_jobs", lambda *a, **k: {"ok": False, "err": "down3"})
    app.open_jobs()
    assert app.jobs_items == [] and app.jobs_error
    assert any("greska" in s for s in app.added)


def test_show_job_detail_job_proc_sub(app, monkeypatch):
    app.jobs_items = _items()
    monkeypatch.setattr(tui, "get_bg_job", lambda jid, *a, **k: _resp({"job_id": jid, "state": "done", "say": "got it"}))
    app.jobs_idx = 0
    assert app.show_job_detail() is True
    assert app.jobs_detail_id == "j1" and any("say: got it" in x for x in app.jobs_detail)
    calls = []
    monkeypatch.setattr(tui, "process_action_api", lambda action, **k: calls.append((action, k)) or _resp({"pid": 99, "tail": "outline"}))
    app.jobs_idx = 2
    assert app.show_job_detail() is True
    assert calls[-1][0] == "output" and calls[-1][1]["pid"] == 99 and calls[-1][1]["tail"] == 200
    assert calls[-1][1].get("sid") == "sid-189"
    assert any("outline" in x for x in app.jobs_detail)
    monkeypatch.setattr(tui, "get_subagents_status", lambda *a, **k: {"ok": True, "items": [
        {"id": "s1", "status": "running", "role": "explore", "description": "work"}]})
    app.jobs_idx = 1
    assert app.show_job_detail() is True
    joined = "\n".join(app.jobs_detail)
    assert "sub: s1" in joined and "task: work" in joined and app.jobs_detail_id == "s1"
    app.jobs_items = []
    assert app.show_job_detail() is False


def test_cancel_selected_job_dispatch(app, monkeypatch):
    app.jobs_open = False
    app.jobs_items = _items() + [{"kind": "agent", "id": "a1"}]
    calls = []
    monkeypatch.setattr(tui, "cancel_bg_job", lambda jid, *a, **k: calls.append(("job", jid)) or {"ok": True})
    monkeypatch.setattr(tui, "cancel_subagent_api", lambda sid, *a, **k: calls.append(("sub", sid)) or {"ok": True})
    monkeypatch.setattr(tui, "process_action_api", lambda action, **k: calls.append(("proc", action, k.get("pid"))) or {"ok": True})
    for idx, expected in ((0, ("job", "j1")), (1, ("sub", "s1")), (2, ("proc", "kill", 99))):
        app.jobs_idx = idx
        assert app.cancel_selected_job() is True
        assert calls[-1] == expected
    app.jobs_idx = 3
    app.added.clear()
    assert app.cancel_selected_job() is False
    assert any("agent nema cancel" in s for s in app.added)
    app.jobs_items = []
    assert app.cancel_selected_job() is False


def test_wait_selected_job_dispatch(app, monkeypatch):
    app.jobs_items = _items()
    seq = [_resp({"state": "running"}), _resp({"state": "done", "say": "finished"})]
    monkeypatch.setattr(tui.time, "sleep", lambda *_: None)
    monkeypatch.setattr(tui, "get_bg_job", lambda *a, **k: seq.pop(0) if seq else _resp({"state": "done"}))
    app.jobs_idx = 0
    assert app.wait_selected_job(timeout=5) is True
    assert any("status: done" in x for x in app.jobs_detail)
    calls = []
    monkeypatch.setattr(tui, "process_action_api", lambda action, **k: calls.append((action, k)) or _resp({"pid": 99, "tail": "done"}))
    app.jobs_idx = 2
    assert app.wait_selected_job(timeout=3) is True
    assert calls[-1][0] == "wait" and calls[-1][1]["pid"] == 99 and calls[-1][1]["timeout"] == 3
    app.jobs_items = []
    assert app.wait_selected_job() is False


def test_handle_jobs_command_list_nav_show_logs(app, monkeypatch):
    opened = []
    monkeypatch.setattr(app, "open_jobs", lambda: opened.append(True) or True)
    for arg in ("", "list", "open"):
        assert app.handle_jobs_command(arg) is True
    assert len(opened) == 3
    app.jobs_open = True
    app.jobs_items = _items()
    calls = []
    monkeypatch.setattr(app, "refresh_jobs", lambda: calls.append("refresh"))
    assert app.handle_jobs_command("refresh") is True and calls[-1] == "refresh"
    app.jobs_idx = 0
    app.handle_jobs_command("next")
    assert app.jobs_idx == 1
    app.handle_jobs_command("prev")
    assert app.jobs_idx == 0
    app.handle_jobs_command("last")
    assert app.jobs_idx == 2
    app.handle_jobs_command("first")
    assert app.jobs_idx == 0
    monkeypatch.setattr(tui, "get_bg_job", lambda jid, *a, **k: _resp({"job_id": jid, "state": "done", "say": "d"}))
    app.added.clear()
    assert app.handle_jobs_command("show jx") is True
    assert any("say: d" in s for s in app.added)
    p_calls = []
    monkeypatch.setattr(tui, "process_action_api", lambda action, **k: p_calls.append((action, k)) or _resp({"pid": 77, "tail": "T"}))
    app.added.clear()
    app.handle_jobs_command("logs 77")
    assert p_calls[-1][0] == "output" and any("T" in s for s in app.added)
    assert p_calls[-1][1]["pid"] == "77" and p_calls[-1][1]["timeout"] == 10
    app.added.clear()
    app.handle_jobs_command("kill 77")
    assert p_calls[-1][0] == "kill" and p_calls[-1][1]["pid"] == 77
    app.added.clear()
    app.handle_jobs_command("kill nope")
    assert any("kill <pid>" in s for s in app.added)
    app.added.clear()
    app.handle_jobs_command("bogus")
    assert any("koristi: /jobs" in s for s in app.added)


def test_handle_jobs_command_cancel_and_wait(app, monkeypatch):
    app.jobs_items = _items()
    calls = []
    monkeypatch.setattr(tui, "cancel_bg_job", lambda jid, *a, **k: calls.append(("job", jid)) or {"ok": True})
    monkeypatch.setattr(tui, "cancel_subagent_api", lambda sid, *a, **k: calls.append(("sub", sid)) or {"ok": True})
    monkeypatch.setattr(tui, "process_action_api", lambda action, **k: calls.append(("proc", action, k.get("pid"))) or {"ok": True})
    monkeypatch.setattr(app, "refresh_jobs", lambda: app.jobs_items)
    app.handle_jobs_command("cancel j1")
    assert calls[-1] == ("job", "j1")
    app.handle_jobs_command("cancel s1")
    assert calls[-1] == ("sub", "s1")
    app.handle_jobs_command("cancel 999")
    assert calls[-1] == ("proc", "kill", 999)
    app.added.clear()
    monkeypatch.setattr(app, "jobs_cancel_selected", lambda: calls.append("cancel_selected") or True)
    app.handle_jobs_command("cancel")
    assert calls[-1] == "cancel_selected"
    app.added.clear()
    monkeypatch.setattr(app, "jobs_wait_selected", lambda secs=10: calls.append(("wait_selected", secs)) or True)
    app.handle_jobs_command("wait 99 4")
    assert calls[-1][0] == "wait_selected"
    app.jobs_items = []
    app.handle_jobs_command("wait 77 5")
    assert calls[-1] == ("proc", "wait", 77)
    monkeypatch.setattr(tui, "get_bg_job", lambda *a, **k: _resp({"state": "done"}))
    app.added.clear()
    app.handle_jobs_command("wait jobid 2")
    assert any("status: done" in s for s in app.added)


def test_slash_aliases_keys_and_draw(app, monkeypatch):
    for cmd in ("/jobs", "/poslovi", "/activity", "/aktivnost"):
        assert tui.parse_slash_command(cmd) == ("jobs", "")
    assert "jobs" in tui.App._NETWORK_SLASH_CMDS
    called = []
    monkeypatch.setattr(app, "handle_jobs_command", lambda arg="": called.append(arg) or True)
    assert app.handle_slash("/jobs refresh") is True and called == ["refresh"]

    app.jobs_open = True
    app.jobs_items = _items()
    app.jobs_idx = 0
    cm = types.SimpleNamespace(KEY_UP=259, KEY_DOWN=258, KEY_ENTER=343, KEY_PPAGE=339, KEY_NPAGE=338)
    actions = []
    monkeypatch.setattr(app, "refresh_jobs", lambda: actions.append("refresh"))
    monkeypatch.setattr(app, "jobs_show_detail", lambda: actions.append("detail"))
    monkeypatch.setattr(app, "jobs_cancel_selected", lambda: actions.append("cancel"))
    monkeypatch.setattr(app, "jobs_wait_selected", lambda secs=10: actions.append(("wait", secs)))
    assert app.handle_key("j", cm) is True and app.jobs_idx == 1
    assert app.handle_key("k", cm) is True and app.jobs_idx == 0
    app.handle_key("l", cm)
    app.handle_key("c", cm)
    app.handle_key("w", cm)
    app.handle_key("r", cm)
    assert actions == ["detail", "cancel", ("wait", 10), "refresh"]
    app.jobs_detail = ["d1", "d2"]
    app.handle_key("j", cm)
    assert app.jobs_scroll == 1
    app.handle_key("\x1b", cm)
    assert app.jobs_detail == [] and app.jobs_open is True
    app.handle_key("q", cm)
    assert app.jobs_open is False

    app.jobs_open = True
    app.jobs_detail = ["d1"]
    app.jobs_detail_id = "j1"
    app.jobs_idx = 0
    app._dirty = True
    calls = []
    monkeypatch.setattr(app, "_draw_overlay", lambda stdscr, title, rows, selected=-1, styles=None: calls.append((title, rows, selected)))
    app.draw(_FakeScr())
    assert calls and "Detalj: j1" in calls[-1][0] and calls[-1][1] == ["d1"]
    app.jobs_detail = []
    calls.clear()
    app.draw(_FakeScr())
    assert calls and "Poslovi / procesi" in calls[-1][0] and len(calls[-1][1]) == 3

    # curses UI must dispatch network jobs actions off the UI thread
    app.jobs_open = True
    app.jobs_detail = []
    app.stdscr = object()
    ran = []
    busy = []
    monkeypatch.setattr(app, "refresh_jobs",
                        lambda: busy.append(app._jobs_async_busy) or ran.append("refresh"))
    started = []

    class _FakeThread:
        def __init__(self, target=None, daemon=None, name=None):
            started.append(target)

        def start(self):
            pass

    monkeypatch.setattr(tui.threading, "Thread", _FakeThread)
    assert app.handle_key("r", cm) is True
    assert app._jobs_async_busy is True and len(started) == 1
    assert app.handle_key("r", cm) is True
    assert len(started) == 1 and "izvrsava" in app.jobs_msg
    started[0]()
    assert ran == ["refresh"] and busy == [True] and app._jobs_async_busy is False
    app.stdscr = None
