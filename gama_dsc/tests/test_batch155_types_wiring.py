"""Batch 155 contracts: wiring_types, handler_paths, prompt_wiring, requests_keepalive."""

import ast
import contextvars
import os
import py_compile
import subprocess
import sys
import textwrap
import types
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MODULE_FILES = (
    "gama_core/runtime/wiring_types.py",
    "gama_core/web/handler_paths.py",
    "gama_core/runtime/prompt_wiring.py",
    "gama_core/runtime/requests_keepalive.py",
)


def test_compile_modules_and_harness():
    for rel in MODULE_FILES + ("gama_harness.py",):
        py_compile.compile(str(ROOT / rel), doraise=True)


def test_new_modules_do_not_import_harness_top_level():
    for rel in MODULE_FILES:
        tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Import):
                assert all(a.name != "gama_harness" for a in node.names), rel
            if isinstance(node, ast.ImportFrom):
                assert node.module != "gama_harness", rel


# ---------------- wiring_types ----------------
@pytest.fixture
def wt():
    return import_module("gama_core.runtime.wiring_types")


def test_null_lock(wt):
    lk = wt._NullLockV1()
    with lk as x:
        assert x is lk
    assert lk.__exit__(None, None, None) is False
    with pytest.raises(ValueError):
        with lk:
            raise ValueError("propagates")


def test_hook_response_json_and_status(wt):
    r = wt._HookHTTPResponse(201, {"A": "b"}, {"k": 1})
    assert r.status_code == 201 and r.headers == {"A": "b"}
    assert r.json() == {"k": 1}
    assert r.encoding == "utf-8"
    assert r.content == r.text.encode("utf-8")
    r.raise_for_status()
    d = wt._HookHTTPResponse()
    assert d.status_code == 200 and d.text == "" and d.json() == {}
    s = wt._HookHTTPResponse(200, None, '{"x": [1]}')
    assert s.json() == {"x": [1]}
    bad = wt._HookHTTPResponse(500, None, "not json")
    with pytest.raises(ValueError):
        bad.json()
    with pytest.raises(RuntimeError):
        bad.raise_for_status()
    assert wt._HookHTTPResponse(0).status_code == 200


def test_hook_response_iter_lines_context(wt):
    r = wt._HookHTTPResponse(200, None, "a\nb")
    assert list(r.iter_lines()) == [b"a", b"b"]
    assert list(r.iter_lines(decode_unicode=True)) == ["a", "b"]
    assert r.close() is None
    with r as x:
        assert x is r
    assert r.__exit__() is False


def test_edit_journal(wt):
    j = wt._EditJournal()
    assert j.items == []
    with j.lock:
        with j.lock:  # reentrant
            j.items.append(1)
    assert j.items == [1]
    assert wt._EditJournal().items == []


def test_last_file_proxy(wt):
    state = {"sid": "s1", "notes": []}
    h = types.SimpleNamespace(
        _cur_sid_now=lambda: state["sid"],
        _artifact_note=lambda v: state["notes"].append(v),
    )
    p = wt._LastFileProxy(h)
    assert p[0] is None and p.get(0, "d") == "d"
    p[0] = "f1"
    assert p[0] == "f1" and p.get(0) == "f1"
    assert state["notes"] == ["f1"]
    state["sid"] = "s2"
    assert p[0] is None
    p[0] = "f2"
    state["sid"] = "s1"
    assert p[0] == "f1"
    state["sid"] = ""
    assert p[0] == "f2"  # global fallback = last set


def test_last_file_proxy_note_errors_swallowed(wt):
    def boom(v):
        raise RuntimeError("x")

    h = types.SimpleNamespace(_cur_sid_now=lambda: "s", _artifact_note=boom)
    p = wt._LastFileProxy(h)
    p[0] = "v"
    assert p[0] == "v"


def test_no_prog_state(wt):
    s = wt._NoProgState()
    assert s.h is None and s.tool is None and s.reason == ""
    assert s.words == frozenset() and s.evidence == frozenset()
    assert s.sim_streak == 0
    assert set(wt._NoProgState.__slots__) == {"evidence", "h", "reason", "sim_streak", "tool", "words"}
    with pytest.raises(AttributeError):
        s.extra = 1
    s2 = wt._NoProgState("h", {"a"}, "t", {"e"}, "3", None)
    assert (s2.h, s2.tool, s2.sim_streak, s2.reason) == ("h", "t", 3, "")
    assert s2.words == {"a"} and s2.evidence == {"e"}


def test_effective_text_ctx(wt):
    c = wt._EffectiveTextCtx()
    assert c[0] == ""
    assert c[1] is None
    c[0] = "hello"
    assert c[0] == "hello"
    c[0] = None
    assert c[0] == ""
    c[1] = "ignored"
    assert c[0] == ""
    c[0] = "outer"
    ctx = contextvars.copy_context()
    ctx.run(lambda: c.__setitem__(0, "inner"))
    assert c[0] == "outer"
    assert ctx.run(lambda: c[0]) == "inner"


# ---------------- handler_paths ----------------
def test_handler_paths():
    hp = import_module("gama_core.web.handler_paths")
    assert isinstance(hp.GET_KNOWN, frozenset) and isinstance(hp.POST_KNOWN, frozenset)
    assert len(hp.GET_KNOWN) == 140 and len(hp.POST_KNOWN) == 90
    assert "/process" in hp.POST_KNOWN
    for p in ("/admin/system", "/steer", "/jobs", "/metrics/tools"):
        assert p in hp.GET_KNOWN
    assert all(isinstance(p, str) and p.startswith("/") for p in hp.GET_KNOWN | hp.POST_KNOWN)


# ---------------- prompt_wiring ----------------
def _fake_prompt_harness(external):
    return types.SimpleNamespace(
        os=os,
        _external_profile=lambda: external,
        PLAN_MODE_OFF_V1=" [PLAN]",
        _EXTRA_V1=" [EXTRA]",
        CODE_AGENT_V2=" [CODE]",
        TOOL_USAGE_MAP_V1=" [MAP]",
    )


def test_init_prompts_internal_vs_external(monkeypatch):
    monkeypatch.delenv("GAMA_EXTERNAL", raising=False)
    pw = import_module("gama_core.runtime.prompt_wiring")
    hi = _fake_prompt_harness(False)
    he = _fake_prompt_harness(True)
    pw.init_prompts(hi)
    pw.init_prompts(he)
    for h in (hi, he):
        assert h.SYSTEM_PROMPT.startswith("You are GAMACODE")
        assert "[PLAN]" in h.SYSTEM_PROMPT and "[EXTRA]" in h.SYSTEM_PROMPT
        assert "[CODE]" in h.CODE_PROFILE_PROMPT
        assert "[MAP]" in h.GENERAL_PROFILE_PROMPT
    assert hi._OWNER_OPENCODE_PARITY_V1 and hi._OWNER_OPENCODE_PARITY_V1 in hi.SYSTEM_PROMPT
    assert not hasattr(he, "_OWNER_OPENCODE_PARITY_V1")
    assert he.EXTERNAL is True
    assert hi.EXTERNAL is False
    assert len(hi.SYSTEM_PROMPT) > len(he.SYSTEM_PROMPT)
    assert he.SYSTEM_PROMPT == (
        "You are GAMACODE, a helpful local AI agent. Use the available tools carefully, "
        "verify results, protect user secrets, and answer in the user's language. [PLAN] [EXTRA]"
    )


def test_init_prompts_env_external(monkeypatch):
    pw = import_module("gama_core.runtime.prompt_wiring")
    monkeypatch.setenv("GAMA_EXTERNAL", "1")
    h = _fake_prompt_harness(False)
    pw.init_prompts(h)
    assert h.EXTERNAL is True
    monkeypatch.setenv("GAMA_EXTERNAL", "0")
    h2 = _fake_prompt_harness(False)
    pw.init_prompts(h2)
    assert h2.EXTERNAL is False


# ---------------- requests_keepalive ----------------
def _restore_requests(monkeypatch):
    requests = pytest.importorskip("requests")
    monkeypatch.setattr(requests, "get", requests.get)
    monkeypatch.setattr(requests, "post", requests.post)
    return requests


def test_keepalive_disabled(monkeypatch):
    requests = _restore_requests(monkeypatch)
    rk = import_module("gama_core.runtime.requests_keepalive")
    g, p = requests.get, requests.post
    monkeypatch.setenv("GAMA_KEEPALIVE", "0")
    h = types.SimpleNamespace(os=os)
    rk.init_requests_keepalive(h)
    assert h.requests is requests
    assert requests.get is g and requests.post is p


def test_keepalive_enabled(monkeypatch):
    requests = _restore_requests(monkeypatch)
    rk = import_module("gama_core.runtime.requests_keepalive")
    g, p = requests.get, requests.post
    monkeypatch.setenv("GAMA_KEEPALIVE", "1")
    h = types.SimpleNamespace(os=os)
    rk.init_requests_keepalive(h)
    assert h.requests is requests
    assert requests.get is not g and requests.post is not p
    calls = []

    class FakeSession:
        def mount(self, *a, **k):
            pass

        def get(self, *a, **k):
            calls.append(("get", a, k))
            return "G"

        def post(self, *a, **k):
            calls.append(("post", a, k))
            return "P"

    monkeypatch.setattr(requests, "Session", FakeSession)
    assert requests.get("u", timeout=1) == "G"
    assert requests.post("u", json={}) == "P"
    assert [c[0] for c in calls] == ["get", "post"]


# ---------------- real harness ----------------
def test_real_harness_subprocess(tmp_path):
    code = textwrap.dedent("""
        import sys
        sys.path.insert(0, %r)
        import gama_harness as h
        assert len(h.HarnessHandler.GET_KNOWN) == 140
        assert len(h.HarnessHandler.POST_KNOWN) == 90
        assert "/process" in h.HarnessHandler.POST_KNOWN
        assert isinstance(h.HarnessHandler.GET_KNOWN, frozenset)
        assert hasattr(h, "requests")
        assert h.SYSTEM_PROMPT and h.CODE_PROFILE_PROMPT and h.GENERAL_PROFILE_PROMPT
        assert isinstance(h.EXTERNAL, bool)
        if not h._external_profile():
            assert h._OWNER_OPENCODE_PARITY_V1 in h.SYSTEM_PROMPT
        else:
            assert not hasattr(h, "_OWNER_OPENCODE_PARITY_V1")
        from gama_core.runtime import wiring_types as wt
        assert h._NullLockV1 is wt._NullLockV1
        assert h._HookHTTPResponse is wt._HookHTTPResponse
        assert h._EditJournal is wt._EditJournal
        assert h._LastFileProxy is wt._LastFileProxy
        assert h._NoProgState is wt._NoProgState
        assert h._EffectiveTextCtx is wt._EffectiveTextCtx
        assert isinstance(h._NULL_LOCK, wt._NullLockV1)
        assert isinstance(h._EDIT_JOURNAL, wt._EditJournal)
        assert isinstance(h._LAST_FILE, wt._LastFileProxy)
        assert isinstance(h._EFFECTIVE_TEXT, wt._EffectiveTextCtx)
        print("OK")
    """) % str(ROOT)
    env = dict(os.environ, GAMA_DATA_DIR=str(tmp_path), GAMA_LSP_WARMUP="0")
    r = subprocess.run([sys.executable, "-c", code], cwd=str(tmp_path), env=env,
                       capture_output=True, text=True, timeout=180)
    assert r.returncode == 0 and "OK" in r.stdout, r.stdout[-800:] + r.stderr[-1500:]
