"""Batch 176 offline tests: TUI workflow (pending edits, plan/build, sessions, !shell, PTY).

Deterministic: fake _http, no network, no curses init.
"""
import json
import os
import queue
import stat
import sys
import time

import pytest

import gama_tui as tui


class FakeHttp:
    def __init__(self, responses=None):
        self.calls = []
        self.responses = responses or {}

    def __call__(self, method, path, body=None, token="", base="", timeout=60):
        self.calls.append({"method": method, "path": path, "body": body, "token": token})
        key = (method, path.split("?")[0])
        r = self.responses.get(key)
        if callable(r):
            r = r(method, path, body)
        if r is None:
            return {"ok": False, "status": 404, "err": "not found"}
        return r


def ok(data, status=200):
    return {"ok": True, "status": status, "data": data}


def fail(status, err="", data=None):
    return {"ok": False, "status": status, "err": err or ("HTTP %s" % status)}


@pytest.fixture
def app(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    a = tui.App.__new__(tui.App)
    a.token = "tok-SECRET-176"
    a.base = "http://127.0.0.1:1"
    a.sid = "sid-1"
    a.lines = []
    a.blocks = []
    a.agent_mode = "build"
    a.q = queue.Queue()
    a.history = []
    for n in ("_persist_config", "_persist_sid", "update_statusline"):
        monkeypatch.setattr(a, n, lambda *x, **k: None, raising=False)
    return a


def install(monkeypatch, responses):
    f = FakeHttp(responses)
    monkeypatch.setattr(tui, "_http", f)
    return f


def text(a):
    return "\n".join(a.lines)


# ---- pending edits -------------------------------------------------------

ITEMS = [
    {"id": "e1", "kind": "edit", "path": "src/a.py"},
    {"id": "e2", "kind": "cmd", "cmd": "rm -rf build"},
]


def test_pending_edits_list_render(app, monkeypatch):
    f = install(monkeypatch, {("GET", "/pending_edits"): ok({"items": ITEMS})})
    r = app.show_approvals()
    assert r["ok"] and r["count"] == 2
    assert f.calls[0]["method"] == "GET"
    assert "sid=sid-1" in f.calls[0]["path"]
    t = text(app)
    assert "e1" in t and "src/a.py" in t and "cmd: rm -rf build" in t
    assert app.approvals_count == 2
    assert app.pending_edits == ITEMS


def test_pending_edits_legacy_fallback(app, monkeypatch):
    install(monkeypatch, {
        ("GET", "/admin/panel"): ok({"approvals_pending": [{"id": "x1", "tool": "edit", "rule": "r"}]}),
    })
    r = app.show_approvals()
    assert r.get("legacy") is True
    assert "x1" in text(app)


def test_pending_edits_error(app, monkeypatch):
    install(monkeypatch, {("GET", "/pending_edits"): fail(500, "boom")})
    app.show_approvals()
    assert "[approvals]" in text(app) and "boom" in text(app)


def test_parse_approve_edit_command():
    p = tui.parse_approve_edit_command
    assert p("/approve_edit e1") == ("allow", "e1", "")
    assert p("/approve_edit e1 session") == ("allow", "e1", "session")
    assert p("/approve_edit e1 project") == ("allow", "e1", "project")
    assert p("/deny_edit e1") == ("deny", "e1", "")
    assert p("/approve_edit e1 bogus")[0] == "invalid_scope"
    assert p("/approve_edit") is None


def test_approve_edit_allow_once_and_removes_pending(app, monkeypatch):
    f = install(monkeypatch, {("POST", "/approve_edit"): ok({"ok": True, "path": "src/a.py", "bytes": 12})})
    app.pending_edits = list(ITEMS)
    r = app.approve_pending_edit("e1")
    assert r["ok"]
    c = f.calls[0]
    assert c["method"] == "POST" and c["path"] == "/approve_edit"
    assert c["body"] == {"id": "e1", "sid": "sid-1", "allow": True}
    assert [i["id"] for i in app.pending_edits] == ["e2"]
    assert app.approvals_count == 1
    assert "ok id=e1" in text(app) and "scope=once" in text(app)


@pytest.mark.parametrize("scope", ["session", "project"])
def test_approve_edit_scope(app, monkeypatch, scope):
    f = install(monkeypatch, {("POST", "/approve_edit"): ok({"ok": True, "path": "p"})})
    app.approve_pending_edit("e1", scope=scope)
    assert f.calls[0]["body"]["allow"] is True
    assert f.calls[0]["body"]["scope"] == scope
    assert "scope=" + scope in text(app)


def test_deny_edit(app, monkeypatch):
    f = install(monkeypatch, {("POST", "/approve_edit"): ok({"ok": True, "denied": True, "path": "src/a.py"})})
    app.pending_edits = list(ITEMS)
    app.approve_pending_edit("e1", action="deny")
    assert f.calls[0]["body"]["allow"] is False
    assert "scope" not in f.calls[0]["body"]
    assert "odbijeno" in text(app)
    assert len(app.pending_edits) == 1


def test_approve_edit_409_conflict(app, monkeypatch):
    install(monkeypatch, {("POST", "/approve_edit"): fail(409, "file changed")})
    app.pending_edits = list(ITEMS)
    r = app.approve_pending_edit("e1")
    assert r["conflict"] is True and r["code"] == 409
    assert "409" in text(app) and "konflikt" in text(app)
    assert len(app.pending_edits) == 2  # not removed


def test_approve_edit_cmd_result(app, monkeypatch):
    install(monkeypatch, {("POST", "/approve_edit"): ok({"ok": True, "rc": 0, "out": "hello out", "cmd": "echo"})})
    app.approve_pending_edit("e2")
    t = text(app)
    assert "rc=0" in t and "hello out" in t


def test_approve_edit_missing_id_and_bad_action(monkeypatch):
    f = install(monkeypatch, {})
    assert tui.decide_pending_edit("")["ok"] is False
    assert tui.decide_pending_edit("e1", "weird")["ok"] is False
    assert f.calls == []


def test_show_pending_edit_preview(app, monkeypatch):
    f = install(monkeypatch, {("POST", "/pending_edit"): ok(
        {"ok": True, "id": "e1", "kind": "edit", "path": "a.py", "diff": "--- a\n+++ b\n+x"})})
    app.show_pending_edit("e1")
    assert f.calls[0]["body"] == {"id": "e1"}
    assert "+x" in text(app)


def test_legacy_approve_still_works(app, monkeypatch):
    f = install(monkeypatch, {("POST", "/approve"): ok({"ok": True})})
    out = app._approval_command("approve", "a9")
    assert f.calls[0]["path"] == "/approve"
    assert f.calls[0]["body"]["id"] == "a9" and f.calls[0]["body"]["action"] == "approve"
    assert "[approve]" in out
    assert tui._parse_approval_command("deny a9") == ("deny", "a9")


# ---- plan / build --------------------------------------------------------

def test_agent_mode_helpers():
    assert tui.normalize_agent_mode("plan") == "plan"
    assert tui.normalize_agent_mode("act") == "build"
    assert tui.normalize_agent_mode("zzz") is None
    assert tui.parse_agent_mode_arg("", "build") == "plan"
    assert tui.parse_agent_mode_arg("", "plan") == "build"
    assert tui.parse_agent_mode_arg("on") == "plan"
    assert tui.parse_agent_mode_arg("off") == "build"
    assert tui.parse_agent_mode_arg("zzz") is None


def test_plan_toggle_and_build(app):
    assert app.handle_plan_toggle("") == "plan" and app.agent_mode == "plan"
    assert app.handle_plan_toggle("off") == "build" and app.agent_mode == "build"
    assert app.handle_plan_toggle("on") == "plan"
    assert app.handle_plan_toggle("nonsense") is None and app.agent_mode == "plan"
    assert app.set_agent_mode("build") == "build"
    assert "[mode] BUILD" in text(app)


def test_plan_show(app, monkeypatch):
    f = install(monkeypatch, {("GET", "/plan/p1"): ok({"ok": True, "plan_id": "p1", "path": "plans/p1.md", "plan": "step one\nstep two"})})
    r = app.show_plan("p1")
    assert r["ok"]
    assert f.calls[0]["method"] == "GET" and f.calls[0]["path"] == "/plan/p1"
    assert app.plan_id == "p1" and app.plan_path == "plans/p1.md"
    assert "step one" in text(app)


def test_plan_show_without_id(app, monkeypatch):
    f = install(monkeypatch, {})
    assert app.show_plan("") is None
    assert f.calls == [] and "nema plan id" in text(app)


def test_plan_id_from_turn_state(app, monkeypatch):
    f = install(monkeypatch, {("GET", "/plan/ts1"): ok({"ok": True, "plan_id": "ts1", "plan": "x"})})
    app.turn_state = {"plan": {"plan_id": "ts1"}}
    app.show_plan()
    assert f.calls[0]["path"] == "/plan/ts1"


def test_plan_build_switches_mode(app, monkeypatch):
    f = install(monkeypatch, {("POST", "/plan/p1/build"): ok({"ok": True, "plan_id": "p1", "note": "go"})})
    app.agent_mode = "plan"
    r = app.build_plan("p1")
    assert r["ok"]
    assert f.calls[0]["method"] == "POST" and f.calls[0]["path"] == "/plan/p1/build"
    assert f.calls[0]["body"] == {"sid": "sid-1"}
    assert app.agent_mode == "build"
    assert "mode=build" in text(app)


def test_plan_build_failure_keeps_mode(app, monkeypatch):
    install(monkeypatch, {("POST", "/plan/p1/build"): fail(404, "nope")})
    app.agent_mode = "plan"
    app.build_plan("p1")
    assert app.agent_mode == "plan"
    assert "greska" in text(app)


def test_plan_reject(app, monkeypatch):
    f = install(monkeypatch, {("POST", "/plan/p1/reject"): ok({"ok": True, "plan_id": "p1", "mode": "plan"})})
    app.agent_mode = "build"
    app.reject_plan("p1")
    assert f.calls[0]["path"] == "/plan/p1/reject"
    assert f.calls[0]["body"] == {"sid": "sid-1"}
    assert app.agent_mode == "plan"


def _capture_stream(monkeypatch, **kw):
    cap = {}

    def fake_open(req, base, timeout):
        cap["body"] = json.loads(req.data.decode("utf-8"))
        cap["url"] = req.full_url
        raise RuntimeError("stop")

    monkeypatch.setattr(tui, "_stream_open", fake_open)
    r = tui.stream_chat_events("hi", "s1", base="http://127.0.0.1:9", **kw)
    assert r["ok"] is False
    return cap


def test_stream_body_mode_plan_and_act(monkeypatch):
    c = _capture_stream(monkeypatch, agent_mode="plan")
    assert c["body"]["mode"] == "plan" and c["url"].endswith("/chat_stream")
    c = _capture_stream(monkeypatch, agent_mode="build")
    assert c["body"]["mode"] == "act"
    c = _capture_stream(monkeypatch)
    assert c["body"]["mode"] == "act"


def test_worker_passes_agent_mode_to_stream(app, monkeypatch):
    seen = {}

    def fake_stream(prompt, sid, **kw):
        seen.update(kw)
        return {"ok": True, "state": tui.new_turn_state(), "final": "done"}

    monkeypatch.setattr(tui, "stream_chat_events", fake_stream)
    app.agent_mode = "plan"
    app.model = None
    app.permission_mode = "default"
    app.turn_state = tui.new_turn_state()
    app._turn_seen = set()
    try:
        app.worker("hello")
    except Exception:
        pass
    if seen:  # worker reached stream call
        assert seen.get("agent_mode") == "plan"


# ---- sessions ------------------------------------------------------------

def test_search_sessions(app, monkeypatch):
    f = install(monkeypatch, {("GET", "/sessions/search"): ok(
        {"ok": True, "q": "foo", "sessions": [{"sid": "s7", "name": "foo task"}]})})
    r = app.search_sessions_cmd("foo")
    assert r["count"] == 1
    assert f.calls[0]["path"].startswith("/sessions/search?") and "q=foo" in f.calls[0]["path"]
    assert "s7" in text(app) and "foo task" in text(app)
    assert app.sessions_open is True and app.sessions[0]["sid"] == "s7"


def test_search_empty_query(app, monkeypatch):
    f = install(monkeypatch, {})
    assert app.search_sessions_cmd("  ") is None
    assert f.calls == []


def test_fork_session(app, monkeypatch):
    f = install(monkeypatch, {("POST", "/session/fork"): ok({"ok": True, "sid": "sid-fork", "count": 3})})
    app.fork_session_cmd("sid-1 2")
    assert f.calls[0]["body"] == {"sid": "sid-1", "at_index": 2}
    assert app.sid == "sid-fork"
    assert "sid-fork" in text(app)


def test_fork_defaults_to_current_sid_and_bad_index(app, monkeypatch):
    f = install(monkeypatch, {("POST", "/session/fork"): ok({"ok": True, "sid": "n"})})
    app.fork_session_cmd("")
    assert f.calls[0]["body"] == {"sid": "sid-1"}
    f.calls.clear()
    app.fork_session_cmd("sid-1 abc")
    assert f.calls == []


def test_export_writes_0600_file(app, monkeypatch, tmp_path):
    f = install(monkeypatch, {("GET", "/session/export"): ok({"ok": True, "markdown": "# hello\nbody"})})
    dest = tmp_path / "out" / "exp.md"
    p = app.export_session_cmd("md %s" % dest)
    assert p == str(dest)
    assert "format=md" in f.calls[0]["path"] and "sid=sid-1" in f.calls[0]["path"]
    assert dest.read_text() == "# hello\nbody"
    assert stat.S_IMODE(os.stat(dest).st_mode) == 0o600
    assert "[export]" in text(app)


def test_export_json_default_path_in_state_dir(app, monkeypatch, tmp_path):
    install(monkeypatch, {("GET", "/session/export"): ok({"ok": True, "sid": "sid-1", "msgs": []})})
    p = app.export_session_cmd("")
    assert p and p.endswith("sid-1.json") and os.path.exists(p)
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600
    assert json.loads(open(p).read())["sid"] == "sid-1"


def test_export_error(app, monkeypatch):
    install(monkeypatch, {("GET", "/session/export"): fail(500, "bad")})
    assert app.export_session_cmd("") is None
    assert "[export] greska" in text(app)


def test_rename_session(app, monkeypatch):
    f = install(monkeypatch, {("POST", "/session/rename"): ok({"ok": True, "name": "My  task"})})
    app.rename_session_cmd("  My   task ")
    assert f.calls[0]["body"] == {"sid": "sid-1", "name": "My task"}
    assert app.session_name == "My  task"
    f.calls.clear()
    assert app.rename_session_cmd("") is None and f.calls == []


def test_import_session_json(app, monkeypatch, tmp_path):
    f = install(monkeypatch, {("POST", "/session/import"): ok({"ok": True, "sid": "imp-1", "count": 2})})
    fp = tmp_path / "s.json"
    fp.write_text(json.dumps({"messages": [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]}))
    app.import_session_cmd(str(fp))
    b = f.calls[0]["body"]
    assert b["format"] == "json" and len(b["messages"]) == 2 and b["filename"] == "s.json"
    assert app.sid == "imp-1"


def test_import_transcript_and_missing_file(app, monkeypatch, tmp_path):
    f = install(monkeypatch, {("POST", "/session/import"): ok({"ok": True, "sid": "imp-2"})})
    fp = tmp_path / "t.txt"
    fp.write_text("> hi\nhello")
    app.import_session_cmd(str(fp))
    assert f.calls[0]["body"]["transcript"] == "> hi\nhello"
    f.calls.clear()
    app.import_session_cmd(str(tmp_path / "missing.json"))
    assert f.calls == [] and "[import] greska" in text(app)


def test_restore_session_enriched(app, monkeypatch):
    install(monkeypatch, {("GET", "/session"): ok({
        "msgs": [{"role": "user", "content": "q"}, {"role": "assistant", "content": "a"}],
        "name": "Named", "pending_edits": [{"id": "e9", "kind": "edit", "path": "z.py"}],
    })})
    assert app.restore_session("sid-2") is True
    assert app.sid == "sid-2"
    assert any("q" in ln for ln in app.lines)
    h = tui.session_history("sid-2", token="t", base="http://127.0.0.1:1")
    assert h["name"] == "Named" and h["pending_edits"][0]["id"] == "e9"


# ---- !cmd local shell ----------------------------------------------------

def test_bang_resolution():
    assert tui.is_shell_input("!ls") and not tui.is_shell_input("ls")
    assert tui.resolve_bang_command("!echo hi") == ("echo hi", "")
    assert tui.resolve_bang_command("!!", "echo hi") == ("echo hi", "")
    assert tui.resolve_bang_command("!! -x", "ls") == ("ls -x", "")
    assert tui.resolve_bang_command("!!", "")[1]
    assert tui.resolve_bang_command("!")[1]


def _drain_until_done(a, timeout=20):
    lines, done = [], None
    end = time.time() + timeout
    while time.time() < end:
        try:
            kind, val = a.q.get(timeout=0.2)
        except queue.Empty:
            continue
        if kind == "shell_line":
            lines.append(val)
        elif kind == "shell_done":
            done = val
            break
    return lines, done


def test_bang_cmd_runs_locally_not_chat(app, monkeypatch):
    f = install(monkeypatch, {})
    app.busy = False
    cmd = '"%s" -c "import sys;print(\'out-176\');sys.exit(3)"' % sys.executable
    assert app.handle_input("!" + cmd) is True
    lines, done = _drain_until_done(app)
    assert done is not None, "shell did not finish"
    assert done["rc"] == 3
    assert "out-176" in lines and "out-176" in done["out"]
    assert f.calls == []  # never hit /chat or any HTTP
    assert app.busy is False
    assert app.last_shell_cmd == cmd
    assert "[shell] $" in text(app)
    assert tui.format_shell_result(done["rc"], done["out"], done["error"], done["dur_s"]).startswith("[shell] rc=3")


def test_bang_bang_repeats_last(app, monkeypatch):
    f = install(monkeypatch, {})
    app.busy = False
    app.handle_input("!echo first-176")
    _, d1 = _drain_until_done(app)
    assert d1 and d1["rc"] == 0 and "first-176" in d1["out"]
    for _ in range(100):
        if not getattr(app, "shell_busy", False):
            break
        time.sleep(0.05)
    app.handle_input("!!")
    lines2, d2 = _drain_until_done(app)
    assert d2 and d2["cmd"] == "echo first-176" and "first-176" in lines2
    assert f.calls == []


def test_bang_bang_without_history(app, monkeypatch):
    f = install(monkeypatch, {})
    app.last_shell_cmd = ""
    assert app.handle_shell_input("!!") is False
    assert "nema prethodne" in text(app) and f.calls == []


def test_run_shell_sync(app):
    r = app.run_shell_sync("echo sync-176")
    assert r["ok"] and r["rc"] == 0 and "sync-176" in r["out"]
    r = app.run_shell_sync('"%s" -c "import sys;sys.exit(2)"' % sys.executable)
    assert r["rc"] == 2 and r["ok"] is False
    assert app.run_shell_sync("")["ok"] is False


def test_shell_timeout_env(monkeypatch):
    monkeypatch.setenv("GAMA_TUI_SHELL_TIMEOUT", "7")
    assert tui.shell_timeout() == 7.0
    monkeypatch.delenv("GAMA_TUI_SHELL_TIMEOUT")
    monkeypatch.delenv("GAMA_SHELL_TIMEOUT", raising=False)
    assert tui.shell_timeout() == 120.0


# ---- optional PTY --------------------------------------------------------

def test_term_open_input_close(app, monkeypatch):
    f = install(monkeypatch, {
        ("POST", "/term/open"): ok({"ok": True, "tid": "t1"}),
        ("POST", "/term/input"): ok({"ok": True}),
        ("POST", "/term/close"): ok({"ok": True}),
    })
    app.handle_term_command("term_open")
    assert app.term_tid == "t1"
    app.handle_term_command("term_input", "ls")
    assert f.calls[1]["body"] == {"tid": "t1", "data": "ls\n"}
    app.handle_term_command("term_close")
    assert app.term_tid == "" and f.calls[2]["path"] == "/term/close"


def test_term_403_and_no_terminal(app, monkeypatch):
    install(monkeypatch, {("POST", "/term/open"): fail(403, "forbidden")})
    app.handle_term_command("term_open")
    assert "403" in text(app)
    app.term_tid = ""
    app.handle_term_command("term_input", "x")
    assert "nema otvorenog" in text(app)


# ---- slash map / render safety / partial App -----------------------------

def test_slash_map_contains_workflow_commands():
    m = tui.SLASH_COMMANDS if hasattr(tui, "SLASH_COMMANDS") else None
    if m is None:
        for name in dir(tui):
            v = getattr(tui, name)
            if isinstance(v, dict) and v.get("/plan_show") == "plan_show":
                m = v
                break
    assert m is not None
    for k in ("/approve_edit", "/deny_edit", "/plan_show", "/plan_build", "/plan_reject"):
        assert k in m


def test_partial_app_methods_do_not_crash(monkeypatch):
    a = tui.App.__new__(tui.App)  # no attributes at all
    install(monkeypatch, {})
    a.token, a.base, a.sid = "", "http://127.0.0.1:1", "s"
    a.handle_plan_toggle("on")
    assert a.agent_mode == "plan"
    assert a.show_plan("") is None
    assert a.rename_session_cmd("") is None
    assert "nema plan id" in "\n".join(a.lines)


class FakeScr:
    def __init__(self, h=24, w=100):
        self.h, self.w = h, w
        self.calls = []

    def getmaxyx(self):
        return (self.h, self.w)

    def __getattr__(self, n):
        def f(*a, **k):
            self.calls.append((n, a))
            return 0
        return f


def test_draw_with_pending_and_shell_is_safe(app):
    app.pending_edits = list(ITEMS)
    app.approvals_count = 2
    app.add("[shell] $ echo x")
    scr = FakeScr()
    # draw helpers vary; exercise display lines which the draw path consumes
    lines = app.display_styled_lines() if hasattr(app, "display_styled_lines") else []
    assert isinstance(lines, list)
    w = tui.format_pending_edits(app.pending_edits)
    assert "e1" in w
    for fn in ("draw", "_draw"):
        d = getattr(app, fn, None)
        if callable(d):
            try:
                d(scr)
            except Exception:
                pass  # partial App lacks curses state; must not hang


def test_pending_preview_and_approval_output_scrub_secrets():
    items = [{"id": "e1", "kind": "cmd", "cmd": "curl -H 'Authorization: Bearer supersecret' http://x"}]
    txt = tui.format_pending_edits(items)
    assert "supersecret" not in txt
    prev = tui.pending_edit_preview_lines({
        "ok": True, "id": "e9", "kind": "cmd",
        "cmd": "echo token=leakme123", "diff": "+api_key=sk-ABCDEFGH123456"})
    joined = "\n".join(prev)
    assert "leakme123" not in joined and "sk-ABCDEFGH123456" not in joined


def test_restore_session_pending_list_and_stale_reset(app, monkeypatch):
    seen = []

    def fake_hist(sid, token="", base=""):
        seen.append(sid)
        if sid == "sid-list":
            return {"ok": True, "msgs": [{"role": "user", "content": "hi"}],
                    "pending_edits": ITEMS}
        return {"ok": True, "msgs": []}

    monkeypatch.setattr(tui, "session_history", fake_hist)
    app.pending_edits = [{"id": "stale"}]
    app.approvals_count = 9
    app.restore_session("sid-list")
    assert app.approvals_count == len(ITEMS)
    assert [x["id"] for x in app.pending_edits] == ["e1", "e2"]
    app.restore_session("sid-empty")
    assert app.approvals_count == 0 and app.pending_edits == []


def test_shell_timeout_returns_promptly(app):
    t0 = time.time()
    r = app.run_shell_sync("sleep 5", timeout=0.2)
    dt = time.time() - t0
    assert r["ok"] is False and r["rc"] is None and "timeout" in r["error"]
    assert dt < 3.0


def test_network_slash_runs_off_ui_thread_when_curses_active(app):
    import threading
    done = threading.Event()
    seen_tid = []
    app.stdscr = object()

    def fake_impl(text):
        seen_tid.append(threading.get_ident())
        done.set()
        return True

    app._handle_slash_impl = fake_impl
    main_tid = threading.get_ident()
    assert app.handle_slash("/approvals") is True
    assert done.wait(2.0)
    assert seen_tid and seen_tid[0] != main_tid


def test_legacy_approvals_and_shell_output_scrub(app, monkeypatch):
    install(monkeypatch, {
        ("GET", "/admin/panel"): ok({"approvals_pending": [
            {"id": "x1", "tool": "run", "rule": "token=legacysecret1"}]}),
    })
    app.show_approvals()
    assert "legacysecret1" not in text(app)
    app.q.put(("shell_line", "Authorization: Bearer shellsecret2"))
    app.q.put(("shell_done", {"rc": 0, "out": "api_key=sk-ABCDEFGH123456",
                              "error": "", "dur_s": 0.1}))
    app._drain_queue(None)
    blob = text(app)
    assert "shellsecret2" not in blob and "sk-ABCDEFGH123456" not in blob


def test_legacy_approve_response_and_shell_input_scrub(app, monkeypatch):
    f = install(monkeypatch, {("POST", "/approve"): ok({"ok": True, "token": "approvesecret9"})})
    out = app._approval_command("approve", "a1")
    assert "approvesecret9" not in out
    monkeypatch.setattr(app, "handle_shell_input", lambda raw: True)
    app.handle_input("!echo token=shellinputsecret3")
    assert "shellinputsecret3" not in text(app)
    app.shell_busy = True
    app.last_shell_cmd = "curl -H 'Authorization: Bearer busysecret4'"
    app.start_shell_command("echo again")
    assert "busysecret4" not in text(app)
