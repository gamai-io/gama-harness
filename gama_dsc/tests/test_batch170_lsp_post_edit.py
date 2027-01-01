"""Batch 170: offline tests for gama_core.validation.lsp_post_edit + lsp manager tweaks.
No real LSP process: gama_lsp_manager is replaced by a fake module in sys.modules."""
import inspect
import json
import os
import sys
import types

import pytest

import gama_lsp_manager as real_lm
from gama_core.validation import lsp_post_edit as lpe


# ------------------------------------------------------------------ helpers
def _diag(line=1, msg="boom", sev="error", code="E1", col=2, source="pyright"):
    return {"severity": sev, "message": msg, "source": source, "code": code,
            "line": line, "col": col}


class FakeLM(types.ModuleType):
    def __init__(self, result=None, lang="python", exc=None):
        super().__init__("gama_lsp_manager")
        self.result = result
        self.lang = lang
        self.exc = exc
        self.calls = []

    def language_of(self, path):
        return self.lang

    def diagnostics(self, file, timeout=None, **kw):
        self.calls.append((file, timeout))
        if self.exc:
            raise self.exc
        return self.result


def _ok(items, server="pyright", **extra):
    d = {"ok": True, "server": server, "lang": "python", "count": len(items),
         "errors": sum(1 for i in items if i["severity"] == "error"), "diagnostics": items}
    d.update(extra)
    return d


@pytest.fixture
def env(monkeypatch):
    monkeypatch.delenv("GAMA_AUTO_DIAG", raising=False)
    monkeypatch.delenv("GAMA_AUTO_DIAG_LSP", raising=False)
    logs = []
    h = types.SimpleNamespace(_AUTO_DIAG_TOOLS=("fs_edit", "fs_write"), os=os, json=json,
                              log=lambda m, lvl="info": logs.append((lvl, m)))
    h.logs = logs
    return h


def install(monkeypatch, lm):
    monkeypatch.setitem(sys.modules, "gama_lsp_manager", lm)
    return lm


def pyfile(tmp_path, name="a.py", text="x = 1\n"):
    p = tmp_path / name
    p.write_text(text)
    return str(p)


def run(h, args, res=None, name="fs_edit", **kw):
    res = {"ok": True} if res is None else res
    out = lpe.post_edit_diagnostics(h, name, args, res, **kw)
    return res if out is None else out


# ------------------------------------------------------------------ (1) gates
def test_disabled_auto_diag(env, monkeypatch, tmp_path):
    lm = install(monkeypatch, FakeLM(_ok([_diag()])))
    monkeypatch.setenv("GAMA_AUTO_DIAG", "0")
    r = run(env, {"path": pyfile(tmp_path)})
    assert "diag" not in r and not lm.calls


def test_disabled_lsp_off(env, monkeypatch, tmp_path):
    lm = install(monkeypatch, FakeLM(_ok([_diag()])))
    monkeypatch.setenv("GAMA_AUTO_DIAG_LSP", "off")
    r = run(env, {"path": pyfile(tmp_path)})
    assert "diag" not in r and not lm.calls


def test_non_ok_result_untouched(env, monkeypatch, tmp_path):
    lm = install(monkeypatch, FakeLM(_ok([_diag()])))
    for res in ({"ok": False, "error": "x"}, {"error": "x"}):
        r = run(env, {"path": pyfile(tmp_path)}, res=dict(res))
        assert "diag" not in r
    assert not lm.calls


def test_tool_not_listed(env, monkeypatch, tmp_path):
    lm = install(monkeypatch, FakeLM(_ok([_diag()])))
    r = run(env, {"path": pyfile(tmp_path)}, name="fs_read")
    assert "diag" not in r and not lm.calls


def test_harness_missing_tools(monkeypatch, tmp_path):
    lm = install(monkeypatch, FakeLM(_ok([_diag()])))
    h = types.SimpleNamespace(os=os, json=json, log=lambda *a, **k: None)
    r = run(h, {"path": pyfile(tmp_path)})
    assert "diag" not in r and not lm.calls


def test_path_missing_oversize_unknown_lang(env, monkeypatch, tmp_path):
    lm = install(monkeypatch, FakeLM(_ok([_diag()])))
    assert "diag" not in run(env, {"path": str(tmp_path / "nope.py")})
    assert "diag" not in run(env, {})
    big = tmp_path / "big.py"
    big.write_text("#" * (6 * 1024 * 1024))
    assert "diag" not in run(env, {"path": str(big)})
    assert not lm.calls
    lm.lang = None
    assert "diag" not in run(env, {"path": pyfile(tmp_path, "u.xyz")})


# ------------------------------------------------------------------ (2) append
def test_errors_appended_with_fields_and_summary(env, monkeypatch, tmp_path):
    p = pyfile(tmp_path)
    install(monkeypatch, FakeLM(_ok([_diag(3, "bad name", code="reportUndefinedVariable")])))
    r = run(env, {"path": p})
    d = r["diag"]
    assert d["ok"] is False
    e = d["errors"][-1]
    for k in ("severity", "line", "col", "file", "source", "message", "code"):
        assert k in e
    assert e["severity"] == "error" and e["line"] == 3 and e["message"] == "bad name"
    assert e["code"] == "reportUndefinedVariable" and e["source"] == "pyright"
    assert "lsp" in d["hint"].lower()
    s = d["lsp"]
    for k in ("server", "lang", "errors", "errors_total", "warnings", "degraded", "timeout_s"):
        assert k in s
    assert s["server"] == "pyright" and s["errors"] == 1 and s["degraded"] is False


def test_cap_ten_new_errors(env, monkeypatch, tmp_path):
    items = [_diag(i + 1, "m%d" % i) for i in range(15)]
    install(monkeypatch, FakeLM(_ok(items)))
    r = run(env, {"path": pyfile(tmp_path)})
    assert len(r["diag"]["errors"]) == 10
    assert r["diag"]["lsp"]["errors_total"] == 15


def test_dedupe_existing_error(env, monkeypatch, tmp_path):
    p = pyfile(tmp_path)
    install(monkeypatch, FakeLM(_ok([_diag(4, "same")])))
    existing = {"severity": "error", "line": 4, "file": p, "source": "pyright",
                "message": "same", "code": "E1", "col": 2}
    r = run(env, {"path": p}, res={"ok": True, "diag": {"ok": False, "errors": [dict(existing)]}})
    assert len(r["diag"]["errors"]) == 1


def test_compile_same_line_suppresses_lsp(env, monkeypatch, tmp_path):
    p = pyfile(tmp_path)
    install(monkeypatch, FakeLM(_ok([_diag(2, "invalid syntax (lsp)"), _diag(7, "other")])))
    pre = {"ok": False, "errors": [{"severity": "error", "line": 2, "file": p,
                                    "source": "py_compile", "message": "SyntaxError: invalid syntax"}]}
    r = run(env, {"path": p}, res={"ok": True, "diag": pre})
    lines = [e["line"] for e in r["diag"]["errors"]]
    assert lines.count(2) == 1
    assert 7 in lines


def test_warning_only_keeps_ok(env, monkeypatch, tmp_path):
    install(monkeypatch, FakeLM(_ok([_diag(1, "w", sev="warning"), _diag(2, "w2", sev="warning")])))
    r = run(env, {"path": pyfile(tmp_path)})
    d = r.get("diag") or {}
    assert d.get("ok", True) is not False
    assert not d.get("errors")
    if "lsp" in d:
        assert d["lsp"]["warnings"] == 2


def test_existing_custom_diag_preserved(env, monkeypatch, tmp_path):
    install(monkeypatch, FakeLM(_ok([_diag(5, "lsp err")])))
    r = run(env, {"path": pyfile(tmp_path)},
            res={"ok": True, "n": 1, "diag": {"ok": True, "errors": [], "custom": "keep"}})
    assert r["n"] == 1 and r["diag"]["custom"] == "keep"
    assert r["diag"]["ok"] is False and len(r["diag"]["errors"]) == 1


# ------------------------------------------------------------------ (3) paths
@pytest.mark.parametrize("key", ["path", "file"])
def test_single_path_keys(env, monkeypatch, tmp_path, key):
    p = pyfile(tmp_path)
    lm = install(monkeypatch, FakeLM(_ok([_diag()])))
    r = run(env, {key: p})
    assert [c[0] for c in lm.calls] == [p]
    assert len(r["diag"]["errors"]) == 1


@pytest.mark.parametrize("key", ["paths", "files", "edits"])
def test_list_keys_multiple_files(env, monkeypatch, tmp_path, key):
    a, b = pyfile(tmp_path, "a.py"), pyfile(tmp_path, "b.py")
    lm = install(monkeypatch, FakeLM(_ok([_diag()])))
    items = [{"path": a}, {"file": b}] if key == "edits" else [a, {"path": b}]
    r = run(env, {key: items})
    assert sorted(c[0] for c in lm.calls) == sorted([a, b])
    assert len(r["diag"]["errors"]) >= 1


# ------------------------------------------------------------------ (4) degraded / never raises
def test_degraded_fallback_no_duplicate(env, monkeypatch, tmp_path):
    p = pyfile(tmp_path)
    fb = {"ok": True, "fallback": "py_syntax", "degraded": True, "server": None, "lang": "python",
          "diagnostics": []}
    install(monkeypatch, FakeLM(fb))
    pre = {"ok": False, "errors": [{"severity": "error", "line": 1, "file": p,
                                    "source": "py_compile", "message": "SyntaxError: x"}]}
    r = run(env, {"path": p}, res={"ok": True, "diag": pre})
    assert len(r["diag"]["errors"]) == 1
    assert r["diag"]["lsp"]["degraded"] is True


def test_lm_not_ok_degraded_logs_warn(env, monkeypatch, tmp_path):
    install(monkeypatch, FakeLM({"ok": False, "error": "no server"}))
    r = run(env, {"path": pyfile(tmp_path)})
    d = r.get("diag") or {}
    assert d.get("lsp", {}).get("degraded") is True
    assert not d.get("errors")
    assert any(lvl == "warn" for lvl, _ in env.logs)


@pytest.mark.parametrize("bad", [None, "junk", 5, [], {"ok": True, "diagnostics": "nope"},
                                 {"ok": True, "diagnostics": [None, 3, {"line": "x"}]}])
def test_junk_never_raises(env, monkeypatch, tmp_path, bad):
    install(monkeypatch, FakeLM(bad))
    r = run(env, {"path": pyfile(tmp_path)})
    assert isinstance(r, dict) and r["ok"] is True


def test_lm_raises_never_raises(env, monkeypatch, tmp_path):
    install(monkeypatch, FakeLM(exc=RuntimeError("kaput")))
    r = run(env, {"path": pyfile(tmp_path)})
    assert r["ok"] is True
    assert (r.get("diag") or {}).get("lsp", {"degraded": True})["degraded"] is True


def test_timeout_passed(env, monkeypatch, tmp_path):
    lm = install(monkeypatch, FakeLM(_ok([])))
    run(env, {"path": pyfile(tmp_path)}, timeout=1.5)
    assert lm.calls and lm.calls[0][1] == 1.5


# ------------------------------------------------------------------ (5) lsp manager
class FakeRpc:
    instances = []

    def __init__(self, name, argv, cwd, env):
        self.name = name
        self.notes = []
        self.reqs = []
        self.closed = False
        self._diag = {}
        self._diag_evt = {}
        FakeRpc.instances.append(self)

    def request(self, method, params, timeout=None):
        self.reqs.append((method, timeout))
        return {"capabilities": {}}

    def notify(self, method, params):
        self.notes.append((method, params))


def _session(monkeypatch):
    sess = real_lm.Session.__new__(real_lm.Session)
    sess.spec = {"name": "pyright", "lang_id": "python"}
    sess.root = "/tmp"
    sess.docs, sess.hashes, sess.caps = {}, {}, {}
    sess.rpc = FakeRpc("pyright", [], "/tmp", {})
    monkeypatch.setattr(real_lm.Session, "_wait_push", lambda self, *a, **k: [], raising=True)
    return sess


def test_session_diagnostics_sends_didsave(monkeypatch, tmp_path):
    sess = _session(monkeypatch)
    p = str(tmp_path / "a.py")
    sess.diagnostics(p, "x = 1\n", 0.1)
    names = [n for n, _ in sess.rpc.notes]
    assert "textDocument/didOpen" in names and "textDocument/didSave" in names
    params = dict(sess.rpc.notes)["textDocument/didSave"]
    assert params["textDocument"]["uri"] == real_lm._uri(p)
    assert params.get("text") == "x = 1\n"


def test_session_init_timeout_param(monkeypatch):
    assert "timeout" in inspect.signature(real_lm.Session.__init__).parameters
    FakeRpc.instances.clear()
    monkeypatch.setattr(real_lm, "Rpc", FakeRpc)
    real_lm.Session({"name": "pyright", "cmd": ["x"], "lang_id": "python"}, "/tmp", timeout=2.5)
    init = [t for m, t in FakeRpc.instances[-1].reqs if m == "initialize"]
    assert init == [2.5]


def test_diagnostics_passes_timeout_to_session(monkeypatch, tmp_path):
    p = pyfile(tmp_path)
    seen = {}

    class S:
        spec = {"name": "pyright"}
        root = str(tmp_path)

        def diagnostics(self, path, text, timeout=None):
            seen["timeout"] = timeout
            return []

    def fake_sf(*a, **k):
        seen["sf"] = (a, k)
        return S()

    monkeypatch.setattr(real_lm, "_session_for", fake_sf)
    out = real_lm.diagnostics(p, timeout=2.5)
    assert out["ok"] is True and seen["timeout"] == 2.5


def test_diagnostics_fallback_degraded(monkeypatch, tmp_path):
    p = pyfile(tmp_path, text="def f(:\n")

    def boom(*a, **k):
        raise real_lm.LspError("no server")

    monkeypatch.setattr(real_lm, "_session_for", boom)
    out = real_lm.diagnostics(p)
    assert out["ok"] is True and out["fallback"] == "py_syntax" and out["degraded"] is True
    assert out["diagnostics"] and out["diagnostics"][0]["severity"] == "error"


# ------------------------------------------------------------------ (6) exec_tool integration
@pytest.fixture
def exec_stubs(monkeypatch):
    mods = {n: types.ModuleType(n) for n in
            ("gama_toolfix", "gama_policy", "gama_turnplan", "gama_evidence", "gama_p0")}
    mods["gama_toolfix"].fix_call = lambda c: {"name": c["name"], "args": c["args"]}
    mods["gama_policy"].apply_policy = lambda m, c: {}
    mods["gama_turnplan"].WRITE_TOOLS = {"fs_write"}
    mods["gama_turnplan"].classify = lambda t, sid=None: {"allow_write": True, "kind": "x"}
    mods["gama_turnplan"].forbids_writes = lambda t: False
    mods["gama_evidence"].prep_tool = lambda sid, n, a: {}
    mods["gama_evidence"].finish_tool = lambda sid, ctx, n, a, r, ok: False
    mods["gama_p0"].write_allowed = lambda t, s: None
    for n, m in mods.items():
        monkeypatch.setitem(sys.modules, n, m)


def _integration_ns(tmp_py, with_tools=True):
    import pathlib as _pl
    _tdir = str(_pl.Path(__file__).resolve().parent)
    if _tdir not in sys.path:
        sys.path.insert(0, _tdir)
    import test_exec_tool_module as tm
    ns = tm._ns(os=os, final=lambda n, a: {"ok": True, "path": tmp_py})
    ns._HANDLER_NAMES = {"fs_edit"}
    if with_tools:
        ns._AUTO_DIAG_TOOLS = ("fs_edit",)
    return ns


def test_exec_tool_integration_adds_lsp_error(monkeypatch, tmp_path, exec_stubs):
    import gama_exec_tool as get
    p = pyfile(tmp_path)
    install(monkeypatch, FakeLM(_ok([_diag(9, "lsp says no")])))
    monkeypatch.delenv("GAMA_AUTO_DIAG", raising=False)
    monkeypatch.delenv("GAMA_AUTO_DIAG_LSP", raising=False)
    r = get.exec_tool(_integration_ns(p), "fs_edit", {"path": p})
    assert r["ok"] is True and r["path"] == p
    assert "lsp says no" in [e["message"] for e in r["diag"]["errors"]]


def test_exec_tool_without_auto_diag_tools_unchanged(monkeypatch, tmp_path, exec_stubs):
    import gama_exec_tool as get
    p = pyfile(tmp_path)
    install(monkeypatch, FakeLM(_ok([_diag(9, "lsp says no")])))
    r = get.exec_tool(_integration_ns(p, with_tools=False), "fs_edit", {"path": p})
    assert r["ok"] is True and "diag" not in r
