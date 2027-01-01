"""Batch 109 (group B): wrappers in gama_harness.py forward to gama_core packages."""
import hashlib
import inspect
import json
import os
import re
import sys
import types
from types import SimpleNamespace

import pytest

from gama_core.agent.p2_mode import _p2_mode
from gama_core.fastpath.try_eval_guard_v2 import try_eval_guard_v2
from gama_core.integrations.hc_apps_enrich import _hc_apps_enrich
from gama_core.integrations.skills_hint import _skills_hint
from gama_core.mcp.mcp_add import _mcp_add
from gama_core.memory.gama_learn import _gama_learn
from gama_core.memory.mem_pack_sanitize import _mem_pack_sanitize
from gama_core.security.shell_cmd_writes import _shell_cmd_writes
from gama_core.tools.tool_deep_search import tool_deep_search
from gama_core.tools.tool_find import tool_find
from gama_core.validation.code_like import _code_like
from gama_core.validation.no_progress_evidence import _no_progress_evidence


@pytest.fixture(scope="module")
def gh():
    try:
        import gama_harness
    except Exception as e:  # pragma: no cover
        pytest.skip("gama_harness not importable: %s" % e)
    return gama_harness


# ---------------------------------------------------------------- wrappers
WRAPPERS = [
    ("_shell_cmd_writes", "_shell_cmd_writes_core", ("ls",), ("ls",), {}),
    ("_hc_apps_enrich", "_hc_apps_enrich_core", ("n1", {"a": 1}), ("n1", {"a": 1}), {}),
    ("_gama_learn", "_gama_learn_core", ({"action": "x"},), ({"action": "x"},), {}),
    ("tool_deep_search", "tool_deep_search_core", ("q",), ("q",), {"mode": "auto", "k": 8}),
    ("_mcp_add", "_mcp_add_core", ({"a": 1},), ({"a": 1},), {}),
    ("_p2_mode", "_p2_mode_core", ("t",), ("t",), {}),
    ("_no_progress_evidence", "_no_progress_evidence_core", ({"p": 1},), ({"p": 1},), {}),
    ("try_eval_guard_v2", "try_eval_guard_v2_core", ("t",), ("t",), {}),
    ("_mem_pack_sanitize", "_mem_pack_sanitize_core", ("o",), ("o",), {}),
    ("tool_find", "tool_find_core", ("q",), ("q",),
     {"machine": "", "ext": "", "recent": 0, "sort": "name", "directory": "", "limit": 50}),
    ("_code_like", "_code_like_core", ("t",), ("t",), {}),
    ("_skills_hint", "_skills_hint_core", ("t",), ("t",), {"limit": 2}),
]


@pytest.mark.parametrize("name,alias,args,exp_args,exp_kwargs", WRAPPERS)
def test_wrapper_forwards_harness_module(gh, monkeypatch, name, alias, args, exp_args, exp_kwargs):
    calls = []

    def rec(*a, **k):
        calls.append((a, k))
        return "SENTINEL"

    fn = getattr(gh, name)
    if getattr(fn, "__name__", None) != name:
        if gh._external_profile():
            pytest.skip("fastpath gate overrides try_fast_* wrapper in external profile")
        pytest.fail("unexpected wrapper override: %s" % name)
    monkeypatch.setattr(gh, alias, rec)
    assert getattr(gh, name)(*args) == "SENTINEL"
    (a, k), = calls
    assert a[0] is sys.modules[gh.__name__]
    assert a[1:] == exp_args
    assert k == exp_kwargs


def test_wrapper_custom_params_forwarded(gh, monkeypatch):
    calls = []
    monkeypatch.setattr(gh, "tool_deep_search_core", lambda *a, **k: calls.append((a, k)) or 1)
    monkeypatch.setattr(gh, "tool_find_core", lambda *a, **k: calls.append((a, k)) or 2)
    monkeypatch.setattr(gh, "_skills_hint_core", lambda *a, **k: calls.append((a, k)) or 3)
    assert gh.tool_deep_search("q", mode="deep", k=3) == 1
    assert gh.tool_find("*.pdf", machine="n", ext="pdf", recent=2, sort="mtime", directory="/d", limit=5) == 2
    assert gh._skills_hint("abc", limit=4) == 3
    assert calls[0][1] == {"mode": "deep", "k": 3}
    assert calls[1][1] == {"machine": "n", "ext": "pdf", "recent": 2, "sort": "mtime",
                           "directory": "/d", "limit": 5}
    assert calls[2][1] == {"limit": 4}


def test_wrappers_are_core_aliases(gh):
    assert gh._shell_cmd_writes_core is _shell_cmd_writes
    assert gh._hc_apps_enrich_core is _hc_apps_enrich
    assert gh._gama_learn_core is _gama_learn
    assert gh.tool_deep_search_core is tool_deep_search
    assert gh._mcp_add_core is _mcp_add
    assert gh._p2_mode_core is _p2_mode
    assert gh._no_progress_evidence_core is _no_progress_evidence
    assert gh.try_eval_guard_v2_core is try_eval_guard_v2
    assert gh._mem_pack_sanitize_core is _mem_pack_sanitize
    assert gh.tool_find_core is tool_find
    assert gh._code_like_core is _code_like
    assert gh._skills_hint_core is _skills_hint


# ---------------------------------------------------------------- signatures
def test_core_signatures():
    def sig(f):
        return [(p.name, p.default) for p in inspect.signature(f).parameters.values()]
    E = inspect.Parameter.empty
    assert sig(_shell_cmd_writes) == [("harness", E), ("cmd", E)]
    assert sig(_hc_apps_enrich) == [("harness", E), ("node", E), ("res", E)]
    assert sig(_gama_learn) == [("harness", E), ("args", E)]
    assert sig(tool_deep_search) == [("harness", E), ("q", E), ("mode", "auto"), ("k", 8)]
    assert sig(_mcp_add) == [("harness", E), ("args", E)]
    assert sig(_p2_mode) == [("harness", E), ("text", E)]
    assert sig(_no_progress_evidence) == [("harness", E), ("result", E)]
    assert sig(try_eval_guard_v2) == [("harness", E), ("text", E)]
    assert sig(_mem_pack_sanitize) == [("harness", E), ("out", E)]
    assert sig(tool_find) == [("harness", E), ("query", E), ("machine", ""), ("ext", ""),
                              ("recent", 0), ("sort", "name"), ("directory", ""), ("limit", 50)]
    assert sig(_code_like) == [("harness", E), ("text", E)]
    assert sig(_skills_hint) == [("harness", E), ("text", E), ("limit", 2)]


def _H(**kw):
    return SimpleNamespace(**kw)


# ---------------------------------------------------------------- _shell_cmd_writes
_SH = _H(_re=re, re=re)


@pytest.mark.parametrize("cmd,expected", [
    ("echo hi > /tmp/x", True),
    ("echo hi >> out.txt", True),
    ("cmd &> log.txt", True),
    ("ls 2>/dev/null", False),
    ("ls 2>&1", False),
    ("echo hi > /dev/null", False),
    ("cat f | tee out", True),
    ("sed -i s/a/b/ f", True),
    ("curl -o file http://x", True),
    ("curl -o /dev/null http://x", False),
    ("wget -O out http://x", True),
    ("cp a b", True),
    ("rm x", True),
    ("pip install foo", True),
    ("python3 -c \"open('f','w')\"", True),
    ("curl -X POST http://x", True),
    ("curl --data a=b http://x", True),
    ("wget --post-data a=b http://x", True),
    ("python3 -c 'requests.post(u)'", True),
    ("ls -la", False),
    ("cat file", False),
    ("", False),
    (None, False),
])
def test_shell_cmd_writes(cmd, expected):
    assert _shell_cmd_writes(_SH, cmd) is expected


def test_shell_cmd_writes_missing_attrs_raises():
    with pytest.raises(AttributeError):
        _shell_cmd_writes(_H(), "echo > x")  # eager harness binding is outside try


# ---------------------------------------------------------------- _hc_apps_enrich
STUB = ["Notepad", "mspaint", "explorer"]


def _enrich_harness(out2, logs=None):
    calls = []

    def fleet_hc(node, cmd, timeout=0):
        calls.append((node, cmd, timeout))
        return out2

    return _H(fleet_hc=fleet_hc, log=(lambda m: logs.append(m)) if logs is not None else (lambda m: None)), calls


def test_hc_apps_enrich_replaces_stub():
    logs = []
    h, calls = _enrich_harness({"out": "\n".join("App%d" % i for i in range(10)) + "\n"}, logs)
    res = {"ok": True, "out": {"apps": STUB, "n": 3}}
    r = _hc_apps_enrich(h, "win1", res)
    assert r["out"]["n"] == 10 and r["out"]["via"] == "registry-scan"
    assert len(r["out"]["apps"]) == 10
    assert res["out"]["apps"] == STUB  # input not mutated
    assert calls[0][0] == "win1" and calls[0][2] == 90 and calls[0][1].startswith("shell powershell")
    assert logs and "APPS_ENRICH_V1 win1" in logs[0]


def test_hc_apps_enrich_nested_out_dict():
    h, _ = _enrich_harness({"out": {"out": "\n".join("A%d" % i for i in range(8))}})
    r = _hc_apps_enrich(h, "n", {"out": {"apps": STUB}})
    assert r["out"]["n"] == 8


@pytest.mark.parametrize("res", [
    "notadict", None, {"out": "str"}, {"out": {"apps": "x"}},
    {"out": {"apps": ["chrome", "notepad"]}},
    {"out": {"apps": ["notepad"] * 8}},
])
def test_hc_apps_enrich_passthrough_no_call(res):
    h, calls = _enrich_harness({"out": "x"})
    assert _hc_apps_enrich(h, "n", res) is res
    assert calls == []


def test_hc_apps_enrich_short_scan_and_errors_keep_res():
    h, _ = _enrich_harness({"out": "a\nb"})
    res = {"out": {"apps": STUB}}
    assert _hc_apps_enrich(h, "n", res) is res

    def boom(*a, **k):
        raise RuntimeError("x")
    res2 = {"out": {"apps": STUB}}
    assert _hc_apps_enrich(_H(fleet_hc=boom, log=print), "n", res2) is res2


def test_hc_apps_enrich_log_failure_ignored():
    def badlog(m):
        raise RuntimeError
    h = _H(fleet_hc=lambda *a, **k: {"out": "\n".join("p%d" % i for i in range(9))}, log=badlog)
    assert _hc_apps_enrich(h, "n", {"out": {"apps": STUB}})["out"]["n"] == 9


# ---------------------------------------------------------------- _gama_learn
class FakeResp:
    def __init__(self, status=200, data=None, text="", json_raises=False):
        self.status_code = status
        self._d = data
        self.text = text
        self._jr = json_raises

    def json(self):
        if self._jr:
            raise ValueError("no json")
        return self._d


class FakeReq:
    def __init__(self, resp=None, exc=None):
        self.calls = []
        self.resp = resp or FakeResp(data={"ok": True})
        self.exc = exc

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params, timeout))
        if self.exc:
            raise self.exc
        return self.resp


def _lh(req):
    return _H(os=os, requests=req)


def test_gama_learn_search(monkeypatch):
    monkeypatch.setenv("GAMA_LEARN_URL", "http://fake:1/")
    req = FakeReq(FakeResp(data={"ok": True, "hits": []}))
    r = _gama_learn(_lh(req), {"q": "abc", "k": 3})
    assert r == {"ok": True, "status": 200, "action": "search", "data": {"ok": True, "hits": []}}
    assert req.calls == [("http://fake:1/api/search", {"q": "abc", "k": 3}, 12)]


def test_gama_learn_defaults_and_query_alias(monkeypatch):
    monkeypatch.delenv("GAMA_LEARN_URL", raising=False)
    req = FakeReq()
    _gama_learn(_lh(req), {"query": "z"})
    assert req.calls[0][0] == "http://127.0.0.1:8078/api/search"
    assert req.calls[0][1] == {"q": "z", "k": 5}


@pytest.mark.parametrize("act,path,timeout", [("digest", "/api/digest", 12), ("health", "/api/health", 12),
                                              ("bench", "/api/bench", 15), ("graph", "/api/graph", 15)])
def test_gama_learn_simple_actions(monkeypatch, act, path, timeout):
    monkeypatch.delenv("GAMA_LEARN_URL", raising=False)
    req = FakeReq()
    r = _gama_learn(_lh(req), {"action": act.upper()})
    assert r["ok"] and r["action"] == act
    assert req.calls == [("http://127.0.0.1:8078" + path, None, timeout)]


def test_gama_learn_lesson():
    req = FakeReq()
    _gama_learn(_lh(req), {"action": "lesson", "id": "L1"})
    assert req.calls[0][1] == {"ref": "L1"}


@pytest.mark.parametrize("args,err", [
    ({}, "no q"), (None, "no q"), ({"action": "lesson"}, "no ref"),
    ({"action": "nope"}, "unknown action: nope"),
])
def test_gama_learn_errors(args, err):
    req = FakeReq()
    r = _gama_learn(_lh(req), args)
    assert r == {"ok": False, "err": err}
    assert req.calls == []


def test_gama_learn_http_status_and_data_ok_flag():
    assert _gama_learn(_lh(FakeReq(FakeResp(500, {"ok": True}))), {"action": "health"})["ok"] is False
    assert _gama_learn(_lh(FakeReq(FakeResp(200, {"ok": False}))), {"action": "health"})["ok"] is False
    assert _gama_learn(_lh(FakeReq(FakeResp(200, {}))), {"action": "health"})["ok"] is True


def test_gama_learn_non_json_and_exception():
    r = _gama_learn(_lh(FakeReq(FakeResp(200, text="x" * 5000, json_raises=True))), {"action": "health"})
    assert r["ok"] is True and len(r["data"]["raw"]) == 3000
    r = _gama_learn(_lh(FakeReq(exc=RuntimeError("conn " + "e" * 500))), {"q": "a"})
    assert r["ok"] is False and r["err"].startswith("gama_learn: conn") and len(r["err"]) <= 212


# ---------------------------------------------------------------- tool_deep_search
def _dsh(web, env=None):
    return _H(os=_H(environ=env or {}), web_search=web)


def test_deep_search_empty_query():
    assert tool_deep_search(_dsh(None), "  ") == {"ok": False, "err": "treba q"}
    assert tool_deep_search(_dsh(None), None)["ok"] is False


def test_deep_search_fallback_web_search():
    seen = []

    def ws(q, k):
        seen.append((q, k))
        return {"ok": True, "results": [{"title": "T1", "url": "u1", "snippet": "S1", "src": "s"},
                                        {"title": "T2", "url": "u2"}], "tried": {"a": 1}}
    r = tool_deep_search(_dsh(ws), " hello ", k=50)
    assert seen == [("hello", 10)]
    assert r["via"] == "web_search_fallback" and r["ok"] is True
    assert r["answer"] == "S1\nT2"
    assert r["results"][0] == {"title": "T1", "url": "u1", "snippet": "S1", "source": "s"}
    assert r["tried"] == {"a": 1}


def test_deep_search_k_bounds():
    seen = []
    ws = lambda q, k: seen.append(k) or {"ok": False, "err": "nope"}
    tool_deep_search(_dsh(ws), "q", k=0)   # falsy -> 8
    tool_deep_search(_dsh(ws), "q", k=-4)  # clamp to 1
    assert seen == [8, 1]


def test_deep_search_no_results_and_exception():
    assert tool_deep_search(_dsh(lambda q, k: {"ok": True, "results": [], "err": "e", "tried": {"x": 1}}), "q") == \
        {"ok": False, "err": "e", "tried": {"x": 1}}
    assert tool_deep_search(_dsh(lambda q, k: None), "q") == {"ok": False, "err": "no results", "tried": {}}

    def boom(q, k):
        raise RuntimeError("b" * 400)
    r = tool_deep_search(_dsh(boom), "q")
    assert r["ok"] is False and r["err"].startswith("search: bbb") and len(r["err"]) == len("search: ") + 150


def test_deep_search_service_used_with_token(monkeypatch):
    import urllib.request as ur
    captured = []

    class R:
        def read(self):
            return b'{"ok": true, "answer": "A"}'

    def fake_urlopen(req, timeout=None):
        captured.append((req.full_url, req.get_header("X-token"), json.loads(req.data), timeout))
        return R()
    monkeypatch.setattr(ur, "urlopen", fake_urlopen)
    ws = lambda q, k: pytest.fail("web_search should not be called")
    r = tool_deep_search(_dsh(ws, {"GAMA_HARNESS_TOKEN": "tok"}), "q", mode="deep", k=3)
    assert r == {"ok": True, "answer": "A"}
    assert captured == [("http://127.0.0.1:7132/search", "tok", {"q": "q", "mode": "deep", "k": 3}, 12)]


def test_deep_search_service_fail_falls_back(monkeypatch):
    import urllib.request as ur
    n = []

    def fake_urlopen(req, timeout=None):
        n.append(req.get_header("X-token"))
        raise OSError("down")
    monkeypatch.setattr(ur, "urlopen", fake_urlopen)
    ws = lambda q, k: {"ok": True, "results": [{"title": "t"}]}
    r = tool_deep_search(_dsh(ws, {"GAMA_HARNESS_TOKEN": "a", "GAMA_HC_TOKEN": "b"}), "q")
    assert n == ["a", "b"] and r["via"] == "web_search_fallback"


# ---------------------------------------------------------------- _mcp_add
def _mh(tmp_path):
    return _H(_GAMAOS_DIR=str(tmp_path / "gamaos"), os=os)


def test_mcp_add_requires_confirm(tmp_path):
    for a in (None, {}, {"confirm": False}, {"name": "x"}):
        r = _mcp_add(_mh(tmp_path), a)
        assert r["ok"] is False and "confirm" in r["err"]


def test_mcp_add_path_not_allowed(tmp_path):
    r = _mcp_add(_mh(tmp_path), {"confirm": True, "path": "/etc/passwd"})
    assert r["ok"] is False and "path is not allowed" in r["err"]
    r = _mcp_add(_mh(tmp_path), {"confirm": True, "path": "/tmpevil/x"})  # prefix lookalike
    assert "not allowed" in r["err"]


@pytest.mark.parametrize("exe", ["bash", "/bin/sh", "CMD.EXE", "pwsh", "env", "perl", "xargs"])
def test_mcp_add_shell_interpreters_blocked(tmp_path, exe):
    r = _mcp_add(_mh(tmp_path), {"confirm": True, "command": [exe, "x"]})
    assert r["ok"] is False and "shell interpreter" in r["err"]


@pytest.mark.parametrize("flag", ["-c", "-e", "--eval", "-p", "--print", " -c "])
def test_mcp_add_inline_eval_blocked(tmp_path, flag):
    r = _mcp_add(_mh(tmp_path), {"confirm": True, "command": ["node", flag, "code"]})
    assert r["ok"] is False and "inline eval" in r["err"]


def test_mcp_add_script_outside_roots(tmp_path):
    r = _mcp_add(_mh(tmp_path), {"confirm": True, "command": ["python", "/etc/evil.py"]})
    assert r["ok"] is False and "outside allowed roots" in r["err"]
    r = _mcp_add(_mh(tmp_path), {"confirm": True, "command": ["python", "/tmp/x.py"]})
    assert "outside allowed roots" in r["err"]


def test_mcp_add_forwards_to_native(tmp_path, monkeypatch):
    got = {}
    fake = types.ModuleType("gama_mcp_native")

    def add(name, **kw):
        got["name"], got["kw"] = name, kw
        return {"ok": True}
    fake.add = add
    monkeypatch.setitem(sys.modules, "gama_mcp_native", fake)
    args = {"confirm": True, "name": "srv", "command": ["npx", "pkg"], "env": {"A": "1"}, "type": "stdio",
            "url": "u", "oauth": {"x": 1}, "transport": "t", "headers": {"H": "v"}, "replace": 1}
    assert _mcp_add(_mh(tmp_path), args) == {"ok": True}
    assert got["name"] == "srv"
    assert got["kw"] == {"command": ["npx", "pkg"], "env": {"A": "1"}, "type": "stdio", "url": "u",
                         "oauth": {"x": 1}, "transport": "t", "headers": {"H": "v"},
                         "replace": True, "path": None}
    _mcp_add(_mh(tmp_path), {"confirm": True, "name": "s", "path": "/tmp/mcp_b109.json"})
    assert got["kw"]["path"] == "/tmp/mcp_b109.json" and got["kw"]["replace"] is False


def test_mcp_add_native_exception(tmp_path, monkeypatch):
    fake = types.ModuleType("gama_mcp_native")

    def add(*a, **k):
        raise RuntimeError("bad" * 100)
    fake.add = add
    monkeypatch.setitem(sys.modules, "gama_mcp_native", fake)
    r = _mcp_add(_mh(tmp_path), {"confirm": True, "name": "s"})
    assert r["ok"] is False and r["err"].startswith("mcp_add: badbad") and len(r["err"]) <= 209


# ---------------------------------------------------------------- _p2_mode
def _tp(monkeypatch, classify, forbids=False):
    fake = types.ModuleType("gama_turnplan")
    fake.classify = lambda t: classify
    fake.forbids_writes = lambda t: forbids
    monkeypatch.setitem(sys.modules, "gama_turnplan", fake)


def _ph(code_like=False):
    return _H(_code_like=lambda t: code_like, _re=re)


def test_p2_mode_monolith_markers_return_none(monkeypatch):
    _tp(monkeypatch, {"allow_write": True, "artifact": "code"})
    for t in ("run on hc node", "open windows app", "C:\\x", "server restart", "file_put x"):
        assert _p2_mode(_ph(True), t) is None


def test_p2_mode_read_path_and_verb(monkeypatch):
    _tp(monkeypatch, {"allow_write": False})
    assert _p2_mode(_ph(), "provjeri /tmp/a.txt") == "read"
    assert _p2_mode(_ph(), "explain workspace/x") == "read"


def test_p2_mode_write_paths(monkeypatch):
    _tp(monkeypatch, {"allow_write": True, "artifact": "code"})
    assert _p2_mode(_ph(True), "napisi funkciju") == "write"
    _tp(monkeypatch, {"allow_write": False, "artifact": "none"})
    assert _p2_mode(_ph(False), "pokreni /opt/run.sh") == "write"
    _tp(monkeypatch, {"allow_write": True, "artifact": "code"}, forbids=True)
    assert _p2_mode(_ph(True), "napisi funkciju") is None


def test_p2_mode_plan_and_read_kinds_and_none(monkeypatch):
    _tp(monkeypatch, {"artifact": "doc", "kind": "x"})
    assert _p2_mode(_ph(), "daj plan migracije") == "plan"
    _tp(monkeypatch, {"artifact": "code", "kind": "plan"})
    assert _p2_mode(_ph(True), "daj plan migracije") == "read"
    _tp(monkeypatch, {"artifact": "code", "kind": "question"})
    assert _p2_mode(_ph(True), "hello there") == "read"
    _tp(monkeypatch, {"artifact": "code", "kind": "other"})
    assert _p2_mode(_ph(True), "hello there") is None
    _tp(monkeypatch, {"artifact": "none", "kind": "question"})
    assert _p2_mode(_ph(False), "hello there") is None
    assert _p2_mode(_ph(False), "") is None


def test_p2_mode_exception_none(monkeypatch):
    fake = types.ModuleType("gama_turnplan")

    def classify(t):
        raise RuntimeError
    fake.classify = classify
    fake.forbids_writes = lambda t: False
    monkeypatch.setitem(sys.modules, "gama_turnplan", fake)
    assert _p2_mode(_ph(), "text") is None


# ---------------------------------------------------------------- _no_progress_evidence
def _nh():
    h = _H(hashlib=hashlib, json=json)
    h._no_progress_evidence = lambda r: _no_progress_evidence(h, r)
    return h


def test_no_progress_evidence_non_dict_and_empty():
    h = _nh()
    for v in (None, "s", 3, [], {}):
        assert _no_progress_evidence(h, v) == frozenset()


def test_no_progress_evidence_paths_and_counts():
    h = _nh()
    r = {"path": " /a ", "file": "  ", "local": "/b", "files": ["/c", {"path": "/d"}, {"file": "/e"}, 5, ""],
         "created": ("/f",), "added": 3, "removed": 0, "insertions": True, "deletions": "x"}
    ev = _no_progress_evidence(h, r)
    assert {("path", p) for p in "/a /b /c /d /e /f".split()} <= ev
    assert ("added", 3) in ev and ("insertions", True) in ev
    assert not any(e[0] in ("removed", "deletions") for e in ev)
    assert isinstance(ev, frozenset)


def test_no_progress_evidence_diff_state_and_nested():
    h = _nh()
    ev = _no_progress_evidence(h, {"diff": "abc"})
    assert ev == frozenset({("diff", hashlib.sha256(b"abc").hexdigest()[:24])})
    a = _no_progress_evidence(h, {"items": [1, 2]})
    b = _no_progress_evidence(h, {"items": [1, 2]})
    c = _no_progress_evidence(h, {"items": [1, 3]})
    assert a == b != c and list(a)[0][:2] == ("state", "items")
    assert _no_progress_evidence(h, {"items": []}) == frozenset()
    assert ("path", "/n") in _no_progress_evidence(h, {"out": {"path": "/n"}})
    assert _no_progress_evidence(h, {"out": "text"}) == frozenset()


def test_no_progress_evidence_missing_attrs_raises():
    with pytest.raises(AttributeError):
        _no_progress_evidence(_H(), {"path": "/a"})


# ---------------------------------------------------------------- try_eval_guard_v2
def _eh(off=False):
    return _H(_fastpath_off=lambda: off, _re=re, os=os)


@pytest.mark.parametrize("text,fp", [
    ("Koji je naziv tabele za kupce?", "eval_table_name"),
    ("ime tabelu dobavljaca", "eval_table_name"),
    ("na kojem portu radi brain?", "eval_brain_port"),
    ("mozak port", "eval_brain_port"),
    ("which port does harness use", "eval_harness_port"),
    ("gama-demo koji su cvorovi", "eval_demo_nodes"),
    ("kako pretvoriti dict u json string", "eval_dict_json"),
    ("koji sql tip za datum", "eval_sql_date"),
])
def test_eval_guard_hits(text, fp):
    r = try_eval_guard_v2(_eh(), text)
    assert r["ok"] is True and r["fastpath"] == fp and r["steps"] == 1 and r["trajectory"] == []
    assert r["say"]


def test_eval_guard_ports_content():
    assert "8065" in try_eval_guard_v2(_eh(), "brain port")["say"]
    assert "7125" in try_eval_guard_v2(_eh(), "harness port")["say"]


def test_eval_guard_file_missing(tmp_path):
    missing = str(tmp_path / "nope.txt")
    r = try_eval_guard_v2(_eh(), "pokazi sadrzaj %s" % missing)
    assert r["fastpath"] == "eval_file_missing" and missing in r["say"]
    existing = tmp_path / "yes.txt"
    existing.write_text("x")
    assert try_eval_guard_v2(_eh(), "pokazi sadrzaj %s" % existing) is None


@pytest.mark.parametrize("text", ["", None, "hello world", "brain only", "port only"])
def test_eval_guard_no_match(text):
    assert try_eval_guard_v2(_eh(), text) is None


def test_eval_guard_fastpath_off():
    assert try_eval_guard_v2(_eh(off=True), "brain port") is None


def test_eval_guard_exception_none():
    h = _H(_fastpath_off=lambda: False, _re=None, os=os)
    assert try_eval_guard_v2(h, "brain port") is None


# ---------------------------------------------------------------- _mem_pack_sanitize
def _mph(drop=lambda l: False, n=2):
    return _H(_MEM_SNIP_N=n, _mem_drop_line=drop, _mem_snip=lambda s, m=100: s[:m])


def test_mem_pack_empty():
    for v in (None, "", 0):
        assert _mem_pack_sanitize(_mph(), v) == ""
    assert _mem_pack_sanitize(_mph(), "   \n\n") == ""
    assert _mem_pack_sanitize(_mph(), "Header:\n") == ""


def test_mem_pack_structure_and_limit():
    out = "Fakti:\n- a\n* b\n\u2022 c\nDrugo:\n- d\nplain line\n"
    r = _mem_pack_sanitize(_mph(n=2), out)
    assert r.startswith("MEM_DATA_POLICY:")
    body = r.split("<MEM_DATA>\n", 1)[1].rsplit("\n</MEM_DATA>", 1)[0]
    assert body == "Fakti:\n- a\n- b\nDrugo:\n- d\n- plain line"


def test_mem_pack_drop_and_headerless():
    r = _mem_pack_sanitize(_mph(drop=lambda l: "secret" in l), "- keep\n- secret x\n-\n")
    assert "<MEM_DATA>\n- keep\n</MEM_DATA>" in r and "secret" not in r


def test_mem_pack_truncation_and_exception():
    h = _mph(n=10000)
    h._mem_snip = lambda s, m=100000: s
    r = _mem_pack_sanitize(h, "\n".join("- " + "x" * 100 for _ in range(60)))
    body = r.split("<MEM_DATA>\n", 1)[1].rsplit("\n</MEM_DATA>", 1)[0]
    assert len(body) == 2600

    def boom(l):
        raise RuntimeError
    assert _mem_pack_sanitize(_mph(drop=boom), "- a") == ""


# ---------------------------------------------------------------- tool_find
def _fh(local=True, shell=None):
    return _H(_is_local_target=lambda n: local, fleet_shell=shell, json=json)


class CP:
    def __init__(self, out="", err="", rc=0):
        self.stdout, self.stderr, self.returncode = out, err, rc


def test_tool_find_empty_query():
    r = tool_find(_fh(), "  ")
    assert r["ok"] is False and "query is required" in r["err"]


def test_tool_find_local_argv(monkeypatch):
    import subprocess
    seen = []

    def run(argv, **kw):
        seen.append((argv, kw))
        return CP(json.dumps({"ok": True, "results": []}))
    monkeypatch.setattr(subprocess, "run", run)
    r = tool_find(_fh(), "*.pdf", ext="pdf", recent=3, sort="mtime", directory="/d", limit="7")
    assert r == {"ok": True, "results": []}
    assert seen[0][0] == ["gama-find", "*.pdf", "--json", "--limit", "7", "--ext", "pdf", "--recent", "3",
                          "--sort", "mtime", "--dir", "/d"]
    assert seen[0][1]["timeout"] == 90
    tool_find(_fh(), "a", sort="", limit="bad")
    assert seen[1][0] == ["gama-find", "a", "--json", "--limit", "50"]


def test_tool_find_local_non_json_and_empty(monkeypatch):
    import subprocess
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: CP("oops", "", 1))
    assert tool_find(_fh(), "a") == {"ok": False, "raw": "oops"}
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: CP("", "err", 0))
    assert tool_find(_fh(), "a") == {}
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: CP("", "", 0))
    assert tool_find(_fh(), "a") == {}


def test_tool_find_subprocess_error(monkeypatch):
    import subprocess

    def run(*a, **k):
        raise FileNotFoundError("gama-find")
    monkeypatch.setattr(subprocess, "run", run)
    r = tool_find(_fh(), "a")
    assert r["ok"] is False and r["err"].startswith("find: ")


def test_tool_find_remote_quotes_and_json(monkeypatch):
    import subprocess
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("no local run"))
    seen = []

    def shell(node, line, timeout=0):
        seen.append((node, line, timeout))
        return {"ok": True, "out": '{"ok": true, "results": [1]}'}
    r = tool_find(_fh(local=False, shell=shell), "my file", machine=" NodeA ", ext="txt")
    assert r == {"ok": True, "results": [1], "node": "nodea"}
    assert seen[0] == ("nodea", 'gama-find "my file" --json --limit 50 --ext txt --sort name', 90)
    tool_find(_fh(local=False, shell=shell), "*.pdf", machine="n")
    assert seen[1][1].startswith('gama-find "*.pdf" --json')


def test_tool_find_remote_non_json():
    sh = lambda n, l, timeout=0: {"ok": False, "out": "x" * 4000, "err": "bad"}
    r = tool_find(_fh(local=False, shell=sh), "a", machine="n")
    assert r["ok"] is False and r["node"] == "n" and len(r["raw"]) == 3000 and r["err"] == "bad"


# ---------------------------------------------------------------- _code_like
_HARD = re.compile(r"(?i)\bdef\s+\w+\(|\bclass\s+\w+|```")


def _ch():
    return _H(_CODE_HARD_RE=_HARD, _re=re, re=re)


def _no_plan(monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_turnplan", None)  # ImportError -> structural fallback


def test_code_like_blank(monkeypatch):
    _no_plan(monkeypatch)
    for v in ("", None, "   "):
        assert _code_like(_ch(), v) is False


def test_code_like_turnplan_positive(monkeypatch):
    _tp(monkeypatch, {"artifact": "app"})
    assert _code_like(_ch(), "anything") is True
    _tp(monkeypatch, {"kind": "code_fix"})
    assert _code_like(_ch(), "anything") is True


def test_code_like_turnplan_question_false(monkeypatch):
    _tp(monkeypatch, {"kind": "question", "artifact": "none"})
    assert _code_like(_ch(), "def foo(x) is what?") is False
    assert _code_like(_ch(), "In folder /tmp/x fix bug") is True


@pytest.mark.parametrize("text,expected", [
    ("popravi /opt/a/b.py", True),
    ("def foo(x): pass", True),
    ("objasni /x/a.py", False),
    ("objasni kako radi", False),
    ("napravi excel tabelu", False),
    ("In folder /tmp/r fix the failing test", True),
    ("ISSUE: crash here; fix it", True),
    ("hello there", False),
])
def test_code_like_fallback(monkeypatch, text, expected):
    _no_plan(monkeypatch)
    assert _code_like(_ch(), text) is expected


def test_code_like_missing_attrs_raises(monkeypatch):
    _no_plan(monkeypatch)
    with pytest.raises(AttributeError):
        _code_like(_H(), "def f(x)")


# ---------------------------------------------------------------- _skills_hint
def _skill(root, name, body):
    d = root / name
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(body, encoding="utf-8")


def test_skills_hint_finds_description(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    agents = tmp_path / "agents"
    _skill(agents / "skills", "pdf-tools", "---\nname: x\ndescription: Make PDFs nice\n---\n")
    _skill(agents / "skills", "other", "description: nope")
    h = _H(_GAMA_AGENTS_DIR=str(agents), _re=re, os=os)
    r = _skills_hint(h, "Please merge pdf-tools files")
    assert r == "RELEVANTNI SKILLOVI (koristi ako odgovaraju, ne obavezno):\n- pdf-tools: Make PDFs nice"


def test_skills_hint_workspace_root_first_and_limit(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    lib = tmp_path / "workspace" / "gama_skills_lib"
    for i in range(5):
        _skill(lib, "excel-%d" % i, "First line %d\nmore" % i)
    h = _H(_GAMA_AGENTS_DIR=str(tmp_path / "none"), _re=re, os=os)
    assert len(_skills_hint(h, "excel report", limit=2).splitlines()) == 3
    assert len(_skills_hint(h, "excel report", limit=1).splitlines()) == 2
    assert "First line" in _skills_hint(h, "excel report")


def test_skills_hint_no_match_and_errors(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    h = _H(_GAMA_AGENTS_DIR=str(tmp_path / "missing"), _re=re, os=os)
    assert _skills_hint(h, "") == ""
    assert _skills_hint(h, None) == ""
    assert _skills_hint(h, "abc 12") == ""  # no tokens >= 4 chars
    assert _skills_hint(h, "something unknown") == ""
    assert _skills_hint(h, "pdf tools") == ""


def test_skills_hint_skips_dir_without_skill_md(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "agents" / "skills" / "pdf-empty").mkdir(parents=True)
    h = _H(_GAMA_AGENTS_DIR=str(tmp_path / "agents"), _re=re, os=os)
    assert _skills_hint(h, "pdf-empty thing") == ""
