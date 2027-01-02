"""Batch 192 offline tests: custom slash command allowed-tools enforcement."""
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import gama_harness as g
from gama_core.text import slash_toolset as st


def _clean_tls():
    try:
        g._TOOLSPEC_TLS.raw = None
    except Exception:
        pass


@pytest.fixture(autouse=True)
def _reset_tls():
    _clean_tls()
    yield
    _clean_tls()


def test_combine_aliases_and_intersection():
    spec, unknown, applied = st.slash_combine_spec(g, None, ["Read", "Bash"])
    assert applied and unknown == [] and spec == ["fs_read", "run"]
    spec2, _u2, applied2 = st.slash_combine_spec(g, "Read, Write", ["Bash", "Read"])
    assert applied2 and spec2 == ["fs_read"]
    spec3, _u3, applied3 = st.slash_combine_spec(g, "Read", ["Bash"])
    assert applied3 and spec3 == []
    # caller spec None/empty and command empty -> no restriction
    assert st.slash_combine_spec(g, "Read", []) == ("Read", [], False)
    assert st.slash_combine_spec(g, None, None) == (None, [], False)


def test_unknown_and_star_fail_closed(monkeypatch):
    spec, unknown, applied = st.slash_combine_spec(g, None, ["no_such_tool_xyz"])
    assert applied and unknown and spec == ["no_such_tool_xyz"]
    spec2, _u2, applied2 = st.slash_combine_spec(g, None, ["*"])
    assert applied2 and spec2 == ["*"]
    # allowlist with unknown only must not allow real tools after _toolset_begin
    names, _unk = g._toolset_begin(spec)
    assert names and "no_such_tool_xyz" in names
    assert not g._toolset_allowed("fs_read")
    _clean_tls()


def test_apply_toolset_writes_narrowed_raw_spec():
    g._TOOLSPEC_TLS.raw = "Read, Bash, fs_grep"
    info = st.slash_apply_toolset(g, ["Read", "fs_write"])
    assert info["applied"] and info["allowed_tools"] == ["fs_read"]
    assert g._TOOLSPEC_TLS.raw == ["fs_read"]


def test_apply_cannot_widen_caller_raw():
    g._TOOLSPEC_TLS.raw = ["fs_read"]
    info = st.slash_apply_toolset(g, ["Read", "Bash", "fs_write"])
    assert info["allowed_tools"] == ["fs_read"]
    assert g._TOOLSPEC_TLS.raw == ["fs_read"]


def _write_cmd(proj, name, text):
    p = proj / ".gama" / "commands" / (name + ".md")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def _setup_dirs(tmp_path, monkeypatch):
    proj = tmp_path / "proj"
    home = tmp_path / "home"
    proj.mkdir()
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(g, "_cwd_effective", lambda: str(proj))
    monkeypatch.setattr(g, "WORKDIR", str(proj))
    return proj


def _wait_lock_free(sid, timeout=2.0):
    import time
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not g._sid_lock(sid).locked():
            return True
        time.sleep(0.02)
    return not g._sid_lock(sid).locked()


@pytest.fixture
def stream_server(tmp_path, monkeypatch):
    monkeypatch.setitem(g.CONFIG, "token", "tok")
    monkeypatch.setattr(g, "_sess_isolation_on", lambda: False)
    monkeypatch.setattr(g, "_sess_claim_new", lambda *a, **k: True)
    monkeypatch.setattr(g, "_sess_guard", lambda *a, **k: True)
    monkeypatch.setattr(g, "_structured_shortcircuit", lambda text: None)
    monkeypatch.setattr(g, "_daily_blocked", lambda: None)
    monkeypatch.setattr(g, "_llm_configured", lambda: True)
    monkeypatch.setattr(g, "_owner_mark", lambda *a, **k: None)
    monkeypatch.setattr(g, "_contract_compile", lambda text: {"limits": [], "required": [], "deliverables": []})
    monkeypatch.setattr(g, "_hist_user_begin", lambda *a, **k: None)
    monkeypatch.setattr(g, "_hist_record", lambda *a, **k: None)
    monkeypatch.setattr(g, "_sess_persist", lambda *a, **k: None)
    monkeypatch.setattr(g, "_conv_mem_add_turn", lambda *a, **k: None)
    monkeypatch.setattr(g, "_rewind_snapshot", lambda *a, **k: None)
    monkeypatch.setattr(g, "_sess_compact", lambda *a, **k: {})
    monkeypatch.setattr(g, "_superadmin", lambda *a, **k: False)
    monkeypatch.setattr(g, "_no_limit", lambda: False)
    monkeypatch.setattr(g, "_product_desktop", lambda: False)
    monkeypatch.setattr(g, "_token_admin_ok", lambda *a, **k: False)
    monkeypatch.setattr(g, "_owner_token_ok", lambda *a, **k: False)
    monkeypatch.setattr(g, "_owner_active", lambda *a, **k: False)
    monkeypatch.setattr(g, "PLAN_MODES_FILE", str(tmp_path / "_plan_modes.json"))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), g.HarnessHandler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        yield port
    finally:
        srv.shutdown()
        srv.server_close()
        th.join(timeout=3)


def _post_stream(port, body):
    req = urllib.request.Request(
        "http://127.0.0.1:%d/chat_stream" % port,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Token": "tok"},
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.status, r.read().decode("utf-8", "replace")


def test_chat_stream_expands_custom_slash_and_narrows_tools(stream_server, tmp_path, monkeypatch):
    proj = _setup_dirs(tmp_path, monkeypatch)
    _write_cmd(proj, "deploy",
               "---\ndescription: Deploy\nmodel: deepseek-flash\nallowed-tools: Read fs_grep\n---\nDeploy $1 now\n")
    seen = {}

    def fake_bounded(text, sid, max_steps, model, timeout=None):
        seen["text"] = text
        seen["model"] = model
        seen["raw"] = getattr(g._TOOLSPEC_TLS, "raw", None)
        seen["allow_read"] = g._toolset_allowed("Read")
        seen["allow_run"] = g._toolset_allowed("run")
        return {"ok": True, "say": "ok", "steps": 1, "trajectory": [], "engine": "fake"}

    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)
    sid = "test-slash-stream-1"
    status, raw = _post_stream(stream_server, {"text": "/deploy api", "sid": sid,
                                               "max_steps": 2, "timeout": 15})
    assert status == 200 and "done" in raw
    assert seen["text"] == "Deploy api now"
    assert seen["model"] == "deepseek-flash"
    assert set(seen["raw"]) == {"fs_read", "fs_grep"}
    assert seen["allow_read"] is True and seen["allow_run"] is False
    assert _wait_lock_free(sid)


def test_chat_stream_slash_intersects_caller_tools(stream_server, tmp_path, monkeypatch):
    proj = _setup_dirs(tmp_path, monkeypatch)
    _write_cmd(proj, "review",
               "---\ndescription: Review\nallowed-tools: Read, Bash, fs_write\n---\nReview $1\n")
    seen = {}

    def fake_bounded(text, sid, max_steps, model, timeout=None):
        seen["text"] = text
        seen["raw"] = getattr(g._TOOLSPEC_TLS, "raw", None)
        return {"ok": True, "say": "ok", "steps": 1, "trajectory": [], "engine": "fake"}

    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)
    status, raw = _post_stream(stream_server, {"text": "/review src", "sid": "test-slash-stream-2",
                                               "tools": ["Read", "Bash"], "max_steps": 2, "timeout": 15})
    assert status == 200 and "done" in raw
    assert seen["text"] == "Review src"
    assert set(seen["raw"]) == {"fs_read", "run"}


def test_chat_stream_builtin_slash_unchanged(stream_server, tmp_path, monkeypatch):
    proj = _setup_dirs(tmp_path, monkeypatch)
    _write_cmd(proj, "deploy", "---\ndescription: D\nallowed-tools: Read\n---\nDeploy\n")
    seen = {}

    def fake_bounded(text, sid, max_steps, model, timeout=None):
        seen["text"] = text
        seen["raw"] = getattr(g._TOOLSPEC_TLS, "raw", None)
        return {"ok": True, "say": "ok", "steps": 1, "trajectory": [], "engine": "fake"}

    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)
    # /help is builtin; it is handled before agent or passed through with no custom restriction
    status, raw = _post_stream(stream_server, {"text": "/help", "sid": "test-slash-stream-3",
                                               "max_steps": 2, "timeout": 15})
    assert status == 200
    if "text" in seen:
        assert seen["raw"] is None


def test_slash_apply_integrated_with_begin_and_allowed():
    g._TOOLSPEC_TLS.raw = "Read, Write, Bash, fs_grep"
    st.slash_apply_toolset(g, ["Read", "fs_grep"])
    names, unknown = g._toolset_begin(getattr(g._TOOLSPEC_TLS, "raw", None))
    assert names == {"fs_read", "fs_grep"} and unknown == []
    tok = g._TOOLSET_V.set(set(names))
    try:
        assert g._toolset_allowed("fs_read") and g._toolset_allowed("Read")
        assert not g._toolset_allowed("run") and not g._toolset_allowed("fs_write")
    finally:
        g._TOOLSET_V.reset(tok)
        _clean_tls()


def test_chat_expands_custom_slash_and_narrows_tools(stream_server, tmp_path, monkeypatch):
    proj = _setup_dirs(tmp_path, monkeypatch)
    _write_cmd(proj, "deploy",
               "---\ndescription: Deploy\nmodel: deepseek-flash\nallowed-tools: Read fs_grep\n---\nDeploy $1 now\n")
    seen = {}

    def fake_bounded(text, sid, max_steps, model, timeout=None):
        seen["text"] = text
        seen["model"] = model
        seen["raw"] = getattr(g._TOOLSPEC_TLS, "raw", None)
        seen["allow_read"] = g._toolset_allowed("Read")
        seen["allow_run"] = g._toolset_allowed("run")
        return {"ok": True, "say": "chat slash ok", "steps": 1, "trajectory": [], "engine": "fake"}

    for name in ("try_fast_prose", "try_fast_context_calc", "try_fast_multi_agent"):
        if hasattr(g, name):
            monkeypatch.setattr(g, name, lambda *a, **k: None)
    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)
    req = urllib.request.Request(
        "http://127.0.0.1:%d/chat" % stream_server,
        data=json.dumps({"text": "/deploy api", "sid": "test-slash-chat-1", "nofast": True,
                         "max_steps": 2, "timeout": 15}).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Token": "tok"},
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        out = json.loads(r.read().decode("utf-8"))
    assert r.status == 200
    assert seen.get("text") == "Deploy api now"
    assert seen["model"] == "deepseek-flash"
    assert set(seen["raw"]) == {"fs_read", "fs_grep"}
    assert seen["allow_read"] is True and seen["allow_run"] is False


def test_chat_slash_intersects_caller_x_gama_tools(stream_server, tmp_path, monkeypatch):
    proj = _setup_dirs(tmp_path, monkeypatch)
    _write_cmd(proj, "review",
               "---\ndescription: Review\nallowed-tools: Read, Bash, fs_write\n---\nReview $1\n")
    seen = {}

    def fake_bounded(text, sid, max_steps, model, timeout=None):
        seen["text"] = text
        seen["raw"] = getattr(g._TOOLSPEC_TLS, "raw", None)
        return {"ok": True, "say": "chat slash caller ok", "steps": 1, "trajectory": [], "engine": "fake"}

    for name in ("try_fast_prose", "try_fast_context_calc", "try_fast_multi_agent"):
        if hasattr(g, name):
            monkeypatch.setattr(g, name, lambda *a, **k: None)
    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)
    req = urllib.request.Request(
        "http://127.0.0.1:%d/chat" % stream_server,
        data=json.dumps({"text": "/review src", "sid": "test-slash-chat-2", "nofast": True,
                         "max_steps": 2, "timeout": 15}).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Token": "tok", "X-Gama-Tools": "Read,Bash"},
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        out = json.loads(r.read().decode("utf-8"))
    assert r.status == 200
    assert seen.get("text") == "Review src"
    assert set(seen["raw"]) == {"fs_read", "run"}


def test_chat_stream_slash_model_not_applied_when_session_guard_fails(stream_server, tmp_path, monkeypatch):
    proj = _setup_dirs(tmp_path, monkeypatch)
    _write_cmd(proj, "deploy",
               "---\ndescription: Deploy\nmodel: deepseek-flash\n---\nDeploy $1\n")
    monkeypatch.setattr(g, "_sess_claim_new", lambda *a, **k: False)
    called = []
    orig_set = g._slash_model_set
    monkeypatch.setattr(g, "_slash_model_set", lambda *a, **k: called.append(a) or orig_set(*a, **k))
    req = urllib.request.Request(
        "http://127.0.0.1:%d/chat_stream" % stream_server,
        data=json.dumps({"text": "/deploy api", "sid": "test-slash-guard-403"}).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Token": "tok"},
    )
    try:
        urllib.request.urlopen(req, timeout=15)
        raise AssertionError("expected 403")
    except urllib.error.HTTPError as e:
        assert e.code == 403
    assert called == []
