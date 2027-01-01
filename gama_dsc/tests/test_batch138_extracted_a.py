"""Batch 138 group A: wrapper forwarding (static AST) and package behavior with fakes.

No network, DB, mail or destructive operations; temp dirs / fakes only.
"""
import ast
import contextvars
import inspect
import json
import os
import re
import sys
import threading
import types
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_TREE = ast.parse((ROOT / "gama_harness.py").read_text(encoding="utf-8"))
NODEF = inspect.Parameter.empty

SPEC = {
    "_active_resp_close": ("gama_core.runtime.active_resp_close", [("sid", NODEF)]),
    "_active_sid_for_token": ("gama_core.security.active_sid_for_token", [("token", NODEF)]),
    "_af_argv": ("gama_core.runtime.af_argv", [("cmd", NODEF)]),
    "_agent_mode_set": ("gama_core.sessions.agent_mode_set", [("sid", NODEF), ("mode", NODEF)]),
    "_bare_continuation_text": ("gama_core.text.bare_continuation_text", [("text", NODEF)]),
    "_core_needs_tools": ("gama_core.agent.core_needs_tools", [("text", NODEF), ("say", "")]),
    "_ct_write_manifest": ("gama_core.storage.ct_write_manifest", [("cid", NODEF), ("man", NODEF)]),
    "_cur_sid_now": ("gama_core.runtime.cur_sid_now", []),
    "_dev_npx_has": ("gama_core.tools.dev_npx_has", [("mod", NODEF)]),
    "_hc_conn": ("gama_core.integrations.hc_conn", [("host", NODEF), ("port", NODEF), ("timeout", NODEF)]),
    "_journal_add": ("gama_core.storage.journal_add", [("path", NODEF), ("before", NODEF), ("after", NODEF)]),
    "_looks_raw_answer": ("gama_core.text.looks_raw_answer", [("s", NODEF)]),
    "_lsp_guard": ("gama_core.tools.lsp_guard", [("p", NODEF)]),
    "_lsp_mgr": ("gama_core.tools.lsp_mgr", []),
    "_lsp_rel": ("gama_core.tools.lsp_rel", [("p", NODEF)]),
    "_lsp_rn_module": ("gama_core.tools.lsp_rn_module", []),
    "_mail_draft_polish": ("gama_core.integrations.mail_draft_polish", [("body", NODEF)]),
    "_mm_vision_fallback_from_body": ("gama_core.llm.mm_vision_fallback_from_body",
                                      [("items", NODEF), ("prompt", NODEF), ("text", NODEF)]),
    "_model_actual_set": ("gama_core.runtime.model_actual_set", [("model", NODEF)]),
    "_model_fallback_default": ("gama_core.llm.model_fallback_default", []),
    "_model_override_get": ("gama_core.llm.model_override_get", []),
    "_no_progress_jaccard": ("gama_core.validation.no_progress_jaccard", [("a", NODEF), ("b", NODEF)]),
    "_nt_proc_state": ("gama_core.runtime.nt_proc_state", [("rec", NODEF)]),
    "_otel_end": ("gama_core.runtime.otel_end", [("cm", NODEF), ("sp", NODEF), ("attributes", None), ("exc", None)]),
    "_p2_deferred_core_names": ("gama_core.agent.p2_deferred_core_names", []),
    "_p2_route_on": ("gama_core.agent.p2_route_on", [("mode", NODEF)]),
    "_plan_guard_wanted": ("gama_core.agent.plan_guard_wanted", [("txt", NODEF)]),
    "_plan_read": ("gama_core.agent.plan_read", [("pid", NODEF)]),
    "_plugin_resolve_cmd": ("gama_core.plugins.plugin_resolve_cmd", [("pdir", NODEF), ("cmd", NODEF)]),
    "_product_desktop": ("gama_core.runtime.product_desktop", []),
}
NAMES = sorted(SPEC)


def _core(name):
    return getattr(import_module(SPEC[name][0]), name)


def _wrapper(name):
    for n in HARNESS_TREE.body:
        if isinstance(n, ast.FunctionDef) and n.name == name:
            return n
    raise AssertionError("wrapper missing: " + name)


def _H(**kw):
    return types.SimpleNamespace(**kw)


# ---------------- wrapper / signature ----------------

@pytest.mark.parametrize("name", NAMES)
def test_wrapper_forwards_harness_module(name):
    fn = _wrapper(name)
    rets = [n for n in ast.walk(fn) if isinstance(n, ast.Return)]
    assert len(rets) == 1
    call = rets[0].value
    assert isinstance(call, ast.Call)
    assert call.func.id == name + "_core"
    assert ast.unparse(call.args[0]) == "sys.modules[__name__]"
    fwd = [ast.unparse(a) for a in call.args[1:]] + [k.arg for k in call.keywords]
    assert fwd == [a.arg for a in fn.args.args]


@pytest.mark.parametrize("name", NAMES)
def test_wrapper_preserves_defaults(name):
    fn = _wrapper(name)
    exp = [d for _, d in SPEC[name][1] if d is not NODEF]
    got = [ast.literal_eval(d) for d in fn.args.defaults]
    assert got == exp
    assert [a.arg for a in fn.args.args] == [p for p, _ in SPEC[name][1]]


@pytest.mark.parametrize("name", NAMES)
def test_wrapper_imports_core_from_package(name):
    mod = SPEC[name][0]
    found = [n for n in HARNESS_TREE.body if isinstance(n, ast.ImportFrom) and n.module == mod]
    assert found
    al = found[0].names[0]
    assert al.name == name and al.asname == name + "_core"


@pytest.mark.parametrize("name", NAMES)
def test_package_signature_and_defaults(name):
    params = list(inspect.signature(_core(name)).parameters.values())
    assert params[0].name == "harness"
    got = [(p.name, p.default) for p in params[1:]]
    assert got == SPEC[name][1]


# ---------------- behavior ----------------

def test_active_resp_close():
    closed = []
    r = types.SimpleNamespace(close=lambda: closed.append(1))
    h = _H(_ACTIVE_HTTP_LOCK=threading.Lock(), _ACTIVE_HTTP_RESP={"s1": r})
    _core("_active_resp_close")(h, "s1")
    assert closed == [1] and h._ACTIVE_HTTP_RESP == {}
    _core("_active_resp_close")(h, "missing")
    h._ACTIVE_HTTP_RESP["x"] = types.SimpleNamespace(close=lambda: 1 / 0)
    _core("_active_resp_close")(h, "x")
    assert "x" not in h._ACTIVE_HTTP_RESP
    with pytest.raises(AttributeError):
        _core("_active_resp_close")(_H(), "s")


def test_active_sid_for_token():
    h = _H(_STOP_SID_CLIENT={"a": "k1", "b": "k2", "c": "k1"},
           _STOP_SID_CLIENT_LOCK=threading.Lock(),
           _stop_client_key=lambda t: t or "")
    f = _core("_active_sid_for_token")
    assert f(h, "k1") == "c"
    assert f(h, "k2") == "b"
    assert f(h, "zz") == ""
    assert f(h, "") == ""
    with pytest.raises(AttributeError):
        f(_H(), "k")


def _af_h():
    return _H(_NT_CMD_ALLOW={"ls", "git"}, _NT_DESTR=re.compile(r"rm\s+-rf"),
              _NT_SHELL_META=["|", ";", "&", ">", "`", "$("], os=os)


def test_af_argv():
    f = _core("_af_argv")
    h = _af_h()
    assert f(h, "ls -la /tmp") == ["ls", "-la", "/tmp"]
    assert f(h, "/usr/bin/git status") == ["/usr/bin/git", "status"]
    assert f(h, "ls | wc") is None
    assert f(h, "curl x") is None
    assert f(h, "") is None
    assert f(h, "ls 'unterminated") is None
    h2 = _af_h()
    h2._NT_DESTR = re.compile(r"ls")
    assert f(h2, "ls") is None
    with pytest.raises(AttributeError):
        f(_H(), "ls")


def test_agent_mode_set():
    f = _core("_agent_mode_set")
    h = _H(_AGENT_MODES={}, _AGENT_MODES_LOCK=threading.Lock(),
           time=types.SimpleNamespace(time=lambda: 42.0))
    f(h, "s", " Plan ")
    assert h._AGENT_MODES["s"] == ("plan", 42.0)
    f(h, "s", "accept_edits")
    assert h._AGENT_MODES["s"][0] == "acceptedits"
    f(h, "s", "bogus")
    assert h._AGENT_MODES["s"][0] == "acceptedits"
    f(h, None, "auto")
    assert h._AGENT_MODES[""][0] == "auto"
    f(h, "n", None)
    assert "n" not in h._AGENT_MODES
    with pytest.raises(AttributeError):
        f(_H(), "s", "plan")


@pytest.mark.parametrize("txt,exp", [
    ("nastavi", True), ("  Continue. ", True), ("dovrši", True), ("gdje si stao?", True),
    ("nastavi od koraka 3 molim", True), ("nastavi kakav je to odgovor", False),
    ("", False), (None, False), ("hello", False),
])
def test_bare_continuation_text(txt, exp):
    assert _core("_bare_continuation_text")(_H(_re=re), txt) is exp


def test_bare_continuation_bad_re_returns_false():
    bad = types.SimpleNamespace(match=lambda *a: 1 / 0)
    assert _core("_bare_continuation_text")(_H(_re=bad), "nastavi") is False
    with pytest.raises(AttributeError):
        _core("_bare_continuation_text")(_H(), "nastavi")


def test_core_needs_tools():
    f = _core("_core_needs_tools")
    h = _H(_CORE_CLAIM_RE=re.compile(r"napravio sam"), _CORE_NEED_RE=re.compile(r"\bpokreni\b"), _re=re)
    assert f(h, "pokreni test") is True
    assert f(h, "hi", "napravio sam to") is True
    assert f(h, "otvori a.py") is True
    assert f(h, "see /tmp/x") is True
    assert f(h, "C:\\x") is True
    assert f(h, "hello") is False
    assert f(h, None) is False
    with pytest.raises(AttributeError):
        f(_H(), "x")


def test_ct_write_manifest(tmp_path):
    h = _H(_ct_base=lambda: str(tmp_path), json=json, os=os)
    f = _core("_ct_write_manifest")
    f(h, "c1", {"a": "č", "n": 1})
    p = tmp_path / "c1" / "manifest.json"
    assert json.loads(p.read_text(encoding="utf-8")) == {"a": "č", "n": 1}
    assert not (tmp_path / "c1" / "manifest.json.tmp").exists()
    f(h, "c2", {"x": object()})  # swallowed
    f(h, "c1", {"b": 2})
    assert json.loads(p.read_text(encoding="utf-8")) == {"b": 2}
    with pytest.raises(AttributeError):
        f(_H(), "c", {})


def test_cur_sid_now():
    f = _core("_cur_sid_now")
    cv = contextvars.ContextVar("v", default=None)
    assert f(_H(_CUR_SID=types.SimpleNamespace(v="abc"), _CUR_SID_V=cv)) == "abc"
    h = _H(_CUR_SID=types.SimpleNamespace(v=None), _CUR_SID_V=cv)
    assert f(h) is None
    cv.set("ctx")
    assert f(h) == "ctx"
    assert f(_H(_CUR_SID=object(), _CUR_SID_V=cv)) == "ctx"
    assert f(_H(_CUR_SID=object(), _CUR_SID_V=object())) is None
    with pytest.raises(AttributeError):
        f(_H())


def test_dev_npx_has():
    f = _core("_dev_npx_has")
    calls = []

    def run(argv, wd, to):
        calls.append((argv, wd, to))
        return {"rc": 0, "out": "1.0"}
    h = _H(WORKDIR="/w", _DEV_NPX={}, _dev_missing=lambda o: "missing" in o, _nt_run=run)
    assert f(h, "tsc") is True
    assert f(h, "tsc") is True
    assert calls == [(["npx", "--no-install", "tsc", "--version"], "/w", 25)]
    h._nt_run = lambda *a: {"rc": 0, "out": "missing pkg"}
    assert f(h, "x") is False
    h._nt_run = lambda *a: {"rc": 1, "out": ""}
    assert f(h, "y") is False
    h._nt_run = lambda *a: 1 / 0
    assert f(h, "z") is False and h._DEV_NPX["z"] is False
    with pytest.raises(AttributeError):
        f(_H(), "m")


def test_hc_conn():
    f = _core("_hc_conn")
    made = []

    class S:
        def __init__(self):
            self.opts = []

        def setsockopt(self, *a):
            self.opts.append(a)

    def cc(addr, timeout=None):
        made.append((addr, timeout))
        return S()
    sock = types.SimpleNamespace(create_connection=cc, IPPROTO_TCP=6, TCP_NODELAY=1)
    h = _H(_HC_POOL={}, socket=sock)
    s = f(h, "h", 80, 30)
    assert made == [(("h", 80), 6)]
    assert s.opts == [(6, 1, 1)]
    assert f(h, "h", 80, 30) is s and len(made) == 1
    f(h, "h", 81, 2)
    assert made[-1][1] == 2

    class S2:
        def setsockopt(self, *a):
            raise OSError
    sock.create_connection = lambda a, timeout=None: S2()
    assert isinstance(f(h, "q", 1, 1), S2)

    def boom(a, timeout=None):
        raise OSError("no")
    sock.create_connection = boom
    with pytest.raises(OSError):
        f(h, "bad", 1, 1)
    with pytest.raises(AttributeError):
        f(_H(), "h", 1, 1)


def _journal_h(n=0, persist=None, sid="S"):
    cv = contextvars.ContextVar("j", default=sid)
    j = types.SimpleNamespace(lock=threading.Lock(), items=[{"path": "o"}] * n)
    return _H(_CUR_SID_V=cv, _EDIT_JOURNAL=j, _undo_persist_add=persist or (lambda *a: None),
              time=types.SimpleNamespace(time=lambda: 7.0))


def test_journal_add():
    f = _core("_journal_add")
    seen = []
    h = _journal_h(persist=lambda *a: seen.append(a))
    f(h, "/p", "b", "a")
    assert h._EDIT_JOURNAL.items == [{"path": "/p", "before": "b", "after": "a", "ts": 7.0, "sid": "S"}]
    assert seen == [("S", "/p", "b", "a")]
    h = _journal_h(n=80)
    f(h, "/new", "b", "a")
    assert len(h._EDIT_JOURNAL.items) == 80
    assert h._EDIT_JOURNAL.items[-1]["path"] == "/new"
    f(_journal_h(persist=lambda *a: 1 / 0), "/p", 1, 2)  # swallowed
    with pytest.raises(AttributeError):
        f(_H(), "p", 1, 2)


def test_looks_raw_answer():
    f = _core("_looks_raw_answer")
    h = _H(_MOTOR_RAW_RE=re.compile(r"^RAW:"))
    assert f(h, "") is False
    assert f(h, None) is False
    assert f(h, "x" * 701) is False
    assert f(h, "a\nb") is True
    assert f(h, "Ovo je. Tekst.\nvise") is False
    assert f(h, "RAW: x") is True
    assert f(h, "a\tb") is True
    assert f(h, "plain sentence") is False
    with pytest.raises(AttributeError):
        f(_H(), "x")


def test_lsp_guard(tmp_path):
    f = _core("_lsp_guard")
    fp = tmp_path / "a.py"
    fp.write_text("x")
    h = _H(_LSP_DENY=["/proc", "/sys"], _lsp_abs=lambda p: os.path.abspath(p) if p else "", os=os)
    assert f(h, str(fp)) == (str(fp), "")
    assert f(h, "") == (None, "nema putanje")
    assert f(h, "/proc") == (None, "zabranjen root: /proc")
    assert f(h, "/sys/x") == (None, "zabranjen root: /sys")
    a, e = f(h, str(tmp_path / "nope"))
    assert a is None and e.startswith("ne postoji: ")
    assert f(h, "/procfoo")[1].startswith("ne postoji")
    with pytest.raises(AttributeError):
        f(_H(), "p")


def test_lsp_mgr_cached_and_failure(monkeypatch):
    f = _core("_lsp_mgr")
    sentinel = object()
    assert f(_H(_LSP_MGR_MOD=[sentinel], log=lambda *a: None)) is sentinel
    logs = []
    monkeypatch.setitem(sys.modules, "gama_lsp_manager", None)
    h = _H(_LSP_MGR_MOD=[None], log=lambda *a: logs.append(a))
    assert f(h) is False
    assert h._LSP_MGR_MOD[0] is False
    assert logs and logs[0][1] == "error" and "lsp_manager import greska" in logs[0][0]
    assert f(h) is not None and len(logs) == 1
    fake = types.ModuleType("gama_lsp_manager")
    monkeypatch.setitem(sys.modules, "gama_lsp_manager", fake)
    assert f(_H(_LSP_MGR_MOD=[None], log=lambda *a: None)) is fake
    with pytest.raises(AttributeError):
        f(_H())


def test_lsp_rn_module_cached_and_failure(monkeypatch):
    f = _core("_lsp_rn_module")
    sentinel = object()
    assert f(_H(_LSP_RN_MOD=[sentinel], log=lambda *a: None)) is sentinel
    logs = []
    monkeypatch.setitem(sys.modules, "gama_lsp_rename", None)
    h = _H(_LSP_RN_MOD=[None], log=lambda *a: logs.append(a))
    assert f(h) is False and h._LSP_RN_MOD[0] is False
    assert "lsp_rename import greska" in logs[0][0]
    fake = types.ModuleType("gama_lsp_rename")
    monkeypatch.setitem(sys.modules, "gama_lsp_rename", fake)
    assert f(_H(_LSP_RN_MOD=[None], log=lambda *a: None)) is fake
    with pytest.raises(AttributeError):
        f(_H())


def test_lsp_rel():
    f = _core("_lsp_rel")
    h = _H(_LSP_PROJ="/proj", _lsp_abs=lambda p: p, os=os)
    assert f(h, "/proj") == "."
    assert f(h, "/proj/a/b.py") == os.path.join("a", "b.py")
    assert f(h, "/projx/a") == "/projx/a"
    assert f(h, "/other/a") == "/other/a"
    assert f(h, "") == ""
    with pytest.raises(AttributeError):
        f(_H(), "p")


def test_mail_draft_polish():
    f = _core("_mail_draft_polish")
    h = _H(_re=re)
    assert f(h, "Poštovani,\n\nšaljem vam.") == "Poštovani,\n\nŠaljem vam."
    assert f(h, "a\n\n\n\nb") == "a\n\nb"
    assert f(h, "Srdačan pozdrav,  the company") == "Best regards"
    assert f(h, None) == ""
    assert f(h, "  x  ") == "x"
    bad = types.SimpleNamespace(sub=lambda *a, **k: 1 / 0)
    assert f(_H(_re=bad), " y ") == "y"
    with pytest.raises(AttributeError):
        f(_H(), "x")


def test_mm_vision_fallback_from_body():
    f = _core("_mm_vision_fallback_from_body")
    logs = []
    calls = []

    def fb(items, prompt, text):
        calls.append((items, prompt, text))
        return text + " [opis]", ["ocr"]
    h = _H(_mm_vision_fallback=fb, log=lambda *a: logs.append(a))
    assert f(h, [], "p", "t") == ("t", [])
    assert f(h, None, "p", "t") == ("t", [])
    assert calls == [] and logs == []
    assert f(h, [1], "p", "t") == ("t [opis]", ["ocr"])
    assert calls == [([1], "p", "t")] and "MULTIMODAL_FALLBACK_V1" in logs[0][0]
    h2 = _H(_mm_vision_fallback=lambda i, p, t: (t, []), log=lambda *a: logs.append(a))
    n = len(logs)
    assert f(h2, [1], "p", "t") == ("t", []) and len(logs) == n
    with pytest.raises(AttributeError):
        f(_H(), [1], "p", "t")


def test_model_actual_set():
    f = _core("_model_actual_set")
    h = _H(_MODEL_STATE={}, _MODEL_STATE_LOCK=threading.Lock(), time=types.SimpleNamespace(time=lambda: 5.0))
    f(h, "  m1 ")
    assert h._MODEL_STATE == {"actual": "m1", "ts": 5.0, "calls": 1}
    f(h, "m2")
    assert h._MODEL_STATE["actual"] == "m2" and h._MODEL_STATE["calls"] == 2
    f(h, "")
    f(h, None)
    assert h._MODEL_STATE["calls"] == 2
    with pytest.raises(AttributeError):
        f(_H(), "m")


def test_model_fallback_default(monkeypatch):
    f = _core("_model_fallback_default")
    cv = contextvars.ContextVar("fb", default=None)
    h = _H(_REQ_FALLBACK_MODEL_V=cv, os=os)
    monkeypatch.delenv("GAMA_FALLBACK_MODEL", raising=False)
    assert f(h) == "deepseek/deepseek-flash"
    monkeypatch.setenv("GAMA_FALLBACK_MODEL", " x/y ")
    assert f(h) == "x/y"
    monkeypatch.setenv("GAMA_FALLBACK_MODEL", "")
    assert f(h) == "deepseek/deepseek-flash"
    cv.set(" req/model ")
    assert f(h) == "req/model"
    with pytest.raises(AttributeError):
        f(_H())


def test_model_override_get():
    f = _core("_model_override_get")
    sid = contextvars.ContextVar("sid", default="")
    mdl = contextvars.ContextVar("mdl", default=None)
    h = _H(_CUR_MODEL_V=mdl, _CUR_SID_V=sid, _SID_MODEL_LOCK=threading.Lock(), _SID_MODEL_OVERRIDE={"s": "om"})
    assert f(h) is None
    mdl.set("cm")
    assert f(h) == "cm"
    sid.set("s")
    assert f(h) == "om"
    sid.set("other")
    assert f(h) == "cm"
    h._SID_MODEL_LOCK = None
    sid.set("s")
    assert f(h) is None
    with pytest.raises(AttributeError):
        f(_H())


def test_no_progress_jaccard():
    f = _core("_no_progress_jaccard")
    assert f(None, set(), set()) == 1.0
    assert f(None, {"a"}, {"a"}) == 1.0
    assert f(None, {"a", "b"}, {"b", "c"}) == pytest.approx(1 / 3)
    assert f(None, {"a"}, {"b"}) == 0.0
    assert f(None, {"a"}, set()) == 0.0
    assert f(None, [1], [1]) == 0.0
    assert f(None, None, {"a"}) == 0.0


def test_nt_proc_state():
    f = _core("_nt_proc_state")

    def P(rc):
        return types.SimpleNamespace(poll=lambda: rc)
    assert f(None, {}) == "running"
    assert f(None, {"status": "done"}) == "done"
    assert f(None, {"proc": P(None)}) == "running"
    assert f(None, {"proc": P(0)}) == "exited"
    assert f(None, {"proc": P(2)}) == "failed"
    assert f(None, {"proc": P(0), "status": "stopped"}) == "stopped"
    assert f(None, {"proc": types.SimpleNamespace(poll=lambda: 1 / 0)}) == "running"
    with pytest.raises(AttributeError):
        f(None, None)


def test_otel_end():
    f = _core("_otel_end")
    ev = []

    class CM:
        def __exit__(self, *a):
            ev.append(a)

    class Bad:
        def __exit__(self, *a):
            raise RuntimeError
    sp = {"attributes": {"a": 1}}
    f(None, CM(), sp, {"b": 2})
    assert sp["attributes"] == {"a": 1, "b": 2}
    assert ev[-1] == (None, None, None)
    e = ValueError("x")
    f(None, CM(), sp, None, exc=e)
    assert ev[-1][0] is ValueError and ev[-1][1] is e
    f(None, None, sp, {"c": 3})
    assert sp["attributes"]["c"] == 3
    f(None, None, "notdict", {"c": 3})
    f(None, None, {"attributes": "s"}, {"c": 3})
    f(None, Bad(), sp)


def test_p2_deferred_core_names(monkeypatch):
    f = _core("_p2_deferred_core_names")
    base = ["a", "b"]
    h = _H(_P2_DEFERRED_CORE=base, os=os)
    monkeypatch.delenv("GAMA_P2_DEFERRED_CORE", raising=False)
    r = f(h)
    assert r == ["a", "b"] and r is not base
    monkeypatch.setenv("GAMA_P2_DEFERRED_CORE", " x , y,x,, z ")
    assert f(h) == ["x", "y", "z"]
    monkeypatch.setenv("GAMA_P2_DEFERRED_CORE", " , ,")
    assert f(h) == ["a", "b"]
    with pytest.raises(AttributeError):
        f(_H())


def test_p2_route_on(monkeypatch):
    f = _core("_p2_route_on")
    ext = [False]
    h = _H(_external_profile=lambda: ext[0], os=os)
    monkeypatch.delenv("GAMA_AGENT_LOOP", raising=False)
    assert f(h, "write") is True
    assert f(h, "read") is False
    assert f(h, "plan") is False
    ext[0] = True
    assert f(h, "write") is False
    for v in ("0", "off", "False", "no", "none"):
        monkeypatch.setenv("GAMA_AGENT_LOOP", v)
        assert f(h, "write") is False
    for v in ("1", "ON", "yes", "true"):
        monkeypatch.setenv("GAMA_AGENT_LOOP", v)
        assert f(h, "read") is True
        assert f(h, "") is False
        assert f(h, None) is False
    with pytest.raises(AttributeError):
        f(_H(), "write")


def test_plan_guard_wanted():
    f = _core("_plan_guard_wanted")
    h = _H(_PLAN_BODY_RE=re.compile(r"\bkorak", re.I), _PLAN_INTENT_RE=re.compile(r"\bplan\b", re.I), _re=re)
    assert f(h, "napravi plan: korak 1") is True
    assert f(h, "napravi plan bez detalja") is False
    assert f(h, "Kako bi bio korak 1") is True
    assert f(h, "kako bi bilo") is False
    assert f(h, "korak bez namjere") is False
    assert f(h, "") is False and f(h, "   ") is False and f(h, None) is False
    assert f(h, "plan korak " + "x" * 1200) is False
    assert f(h, "plan korak " + "x" * 1000) is True
    with pytest.raises(AttributeError):
        f(_H(), "plan")


def test_plan_read(tmp_path):
    f = _core("_plan_read")
    (tmp_path / "p1.md").write_text("sadržaj", encoding="utf-8")
    h = _H(_plan_id_ok=lambda pid: pid == "p1", _plan_path=lambda pid: str(tmp_path / (pid + ".md")), os=os)
    assert f(h, "p1") == "sadržaj"
    assert f(h, "bad") is None
    h._plan_id_ok = lambda pid: True
    assert f(h, "missing") is None
    h._plan_path = lambda pid: str(tmp_path)
    assert f(h, "p1") is None
    with pytest.raises(AttributeError):
        f(_H(), "p1")


def test_plugin_resolve_cmd():
    f = _core("_plugin_resolve_cmd")
    h = _H(os=os, sys=sys)
    assert f(h, "/pd", ["python", "run.py", "--x", "/abs/y.sh", "node", "a.sh"]) == [
        sys.executable, os.path.join("/pd", "run.py"), "--x", "/abs/y.sh", "node", os.path.join("/pd", "a.sh")]
    assert f(h, "/pd", ["py"])[0] == sys.executable
    assert f(h, "/pd", ["x", "python"]) == ["x", "python"]
    assert f(h, "/pd", ["script.py"]) == [os.path.join("/pd", "script.py")]
    assert f(h, "/pd", []) == []
    with pytest.raises(AttributeError):
        f(_H(), "/pd", [])


def test_product_desktop(monkeypatch):
    f = _core("_product_desktop")
    h = _H(_external_profile=lambda: True, os=os)
    monkeypatch.delenv("GAMA_PRODUCT_STRICT", raising=False)
    assert f(h) is True
    h._external_profile = lambda: False
    assert f(h) is False
    h._external_profile = lambda: True
    for v in ("1", "true", "ON", "yes"):
        monkeypatch.setenv("GAMA_PRODUCT_STRICT", v)
        assert f(h) is False
    monkeypatch.setenv("GAMA_PRODUCT_STRICT", "0")
    assert f(h) is True
    h._external_profile = lambda: 1 / 0
    assert f(h) is False
    with pytest.raises(AttributeError):
        f(_H())
