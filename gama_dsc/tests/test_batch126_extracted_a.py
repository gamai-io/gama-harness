"""Batch 126 group A: wrapper forwarding (static AST) and package behavior with fakes.

No network, DB, mail or destructive operations; temp dirs / fakes only.
"""
import ast
import inspect
import os
import re
import threading
import time
import types
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_TREE = ast.parse((ROOT / "gama_harness.py").read_text(encoding="utf-8"))
NODEF = inspect.Parameter.empty

SPEC = {
    "_open_url": ("gama_core.web.open_url", [("node", NODEF), ("brow", NODEF), ("url", NODEF)]),
    "_stop_flagged": ("gama_core.runtime.stop_flagged", [("sid", NODEF)]),
    "_files_workspace_root": ("gama_core.tools.files_workspace_root", []),
    "_context_window": ("gama_core.runtime.context_window", [("model", None)]),
    "_chat_deadline_disarm": ("gama_core.runtime.chat_deadline_disarm", [("sid", NODEF), ("nonce", NODEF)]),
    "_ui_phase": ("gama_core.runtime.ui_phase", [("phase", NODEF), ("sid", None)]),
    "_auto_resume_wanted": ("gama_core.runtime.auto_resume_wanted", [("sid", NODEF), ("text", NODEF)]),
    "_pre_budget_left": ("gama_core.runtime.pre_budget_left", [("sid", "")]),
    "_tool_lat_add": ("gama_core.runtime.tool_lat_add", [("name", NODEF), ("sec", NODEF), ("ok", True), ("timeout", False)]),
    "abort_active_oc": ("gama_core.runtime.abort_active_oc", [("sid", None)]),
    "_nt6_dt": ("gama_core.integrations.nt6_dt", [("s", NODEF)]),
    "_nt_cell_val": ("gama_core.tools.nt_cell_val", [("v", NODEF)]),
    "_bak_dir_for": ("gama_core.storage.bak_dir_for", [("ts", NODEF)]),
    "_brain_hdr": ("gama_core.memory.brain_hdr", []),
    "_ext_prefixes_for": ("gama_core.tools.ext_prefixes_for", [("text", NODEF)]),
}


def _core(name):
    return getattr(import_module(SPEC[name][0]), name)


def _wrapper(name):
    for n in HARNESS_TREE.body:
        if isinstance(n, ast.FunctionDef) and n.name == name:
            return n
    raise AssertionError("wrapper missing: " + name)


def _ns(**kw):
    return types.SimpleNamespace(**kw)


# ---------- wrappers / signatures ----------

@pytest.mark.parametrize("name", list(SPEC))
def test_wrapper_signature_defaults_and_forwarding(name):
    fn = _wrapper(name)
    params = SPEC[name][1]
    a = fn.args
    names = [x.arg for x in a.args]
    assert names == [p for p, _ in params]
    defaults = [None] * (len(names) - len(a.defaults)) + list(a.defaults)
    for (pn, pd), d in zip(params, defaults):
        if pd is NODEF:
            assert d is None
        else:
            assert ast.literal_eval(d) == pd
    rets = [x for x in ast.walk(fn) if isinstance(x, ast.Return)]
    assert len(rets) == 1 and isinstance(rets[0].value, ast.Call)
    call = rets[0].value
    assert ast.unparse(call.func) == name + "_core"
    assert ast.unparse(call.args[0]) == "sys.modules[__name__]"


@pytest.mark.parametrize("name", list(SPEC))
def test_core_signature_harness_first(name):
    sig = inspect.signature(_core(name))
    ps = list(sig.parameters.values())
    assert ps[0].name == "harness"
    got = [(p.name, p.default) for p in ps[1:]]
    assert got == SPEC[name][1]


@pytest.mark.parametrize("name", list(SPEC))
def test_wrapper_imports_core_module(name):
    mod = SPEC[name][0]
    found = any(isinstance(n, ast.ImportFrom) and n.module == mod for n in ast.walk(HARNESS_TREE))
    assert found


# ---------- _open_url ----------

def _open_h(resp=None, exc=None):
    calls, emitted = [], []

    def hc(node, cmd, timeout=None):
        calls.append((node, cmd, timeout))
        if exc:
            raise exc
        return resp

    return _ns(emit_gama=emitted.append, fleet_hc=hc), calls, emitted


def test_open_url_windows_ok():
    h, calls, em = _open_h({"ok": True})
    r = _core("_open_url")(h, "workstation", "edge", "http://x")
    assert r["ok"] and r["fastpath"] == "open_url" and r["steps"] == 1
    assert calls[0][1] == 'shell Start-Process msedge "http://x"' and calls[0][2] == 90
    assert "✓" in r["say"] and em
    assert r["trajectory"][0]["tool"] == "hc:workstation"


def test_open_url_linux_unknown_browser():
    h, calls, _ = _open_h({"ok": True})
    r = _core("_open_url")(h, "remote1", "weird", "http://y")
    assert calls[0][1] == 'shell xdg-open "http://y"'
    assert r["ok"]


def test_open_url_fail_and_exception():
    h, _, _ = _open_h({"ok": False, "err": "boom"})
    r = _core("_open_url")(h, "kuca", "chrome", "u")
    assert not r["ok"] and "boom" in r["say"]
    h, _, _ = _open_h(exc=RuntimeError("net"))
    r = _core("_open_url")(h, "kuca", "chrome", "u")
    assert not r["ok"] and "net" in r["say"]


def test_open_url_emit_failure_ignored():
    def bad(_):
        raise RuntimeError
    h = _ns(emit_gama=bad, fleet_hc=lambda *a, **k: {"ok": True})
    assert _core("_open_url")(h, "server", "brave", "u")["ok"]


def test_open_url_bad_harness():
    with pytest.raises(AttributeError):
        _core("_open_url")(_ns(), "n", "b", "u")
    with pytest.raises(AttributeError):
        _core("_open_url")(_ns(emit_gama=print), "n", "b", "u")


# ---------- _stop_flagged ----------

def _stop_h(flag=False, ttl=10, files=(None, None), ages=None):
    ages = ages or {}
    return _ns(_stop_age=lambda p: ages.get(p), _stop_file=lambda s: files[0],
               _stop_file_legacy=lambda s: files[1], _stop_flag_get=lambda s: flag,
               _stop_ttl=lambda: ttl)


def test_stop_flagged_memory_flag():
    assert _core("_stop_flagged")(_stop_h(flag=True), "s") is True


def test_stop_flagged_empty_sid_false():
    assert _core("_stop_flagged")(_stop_h(), "  ") is False
    assert _core("_stop_flagged")(_stop_h(), None) is False


def test_stop_flagged_file_fresh_stale_legacy():
    f = _core("_stop_flagged")
    assert f(_stop_h(files=("a", None), ages={"a": 5}), "s") is True
    assert f(_stop_h(files=("a", None), ages={"a": 50}), "s") is False
    assert f(_stop_h(files=("a", "b"), ages={"b": 1}), "s") is True
    assert f(_stop_h(ttl=0, files=("a", None), ages={"a": 9999}), "s") is True
    assert f(_stop_h(files=("a", None), ages={"a": 10}), "s") is True  # boundary


def test_stop_flagged_errors_swallowed_and_missing_attr():
    def boom():
        raise RuntimeError
    h = _stop_h()
    h._stop_ttl = boom
    assert _core("_stop_flagged")(h, "s") is False
    with pytest.raises(AttributeError):
        _core("_stop_flagged")(_ns(), "s")


# ---------- _files_workspace_root ----------

def _fw_h(tmp_path):
    wd = tmp_path / "wd"
    wd.mkdir(exist_ok=True)
    return _ns(WORKDIR=str(wd), os=os), wd


def test_files_root_env_precedence(tmp_path, monkeypatch):
    h, _ = _fw_h(tmp_path)
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    monkeypatch.setenv("GAMA_WORKDIR", str(a))
    monkeypatch.setenv("GAMA_PROJECT_DIR", str(b))
    assert _core("_files_workspace_root")(h) == os.path.realpath(str(a))
    monkeypatch.setenv("GAMA_WORKDIR", str(tmp_path / "missing"))
    assert _core("_files_workspace_root")(h) == os.path.realpath(str(b))


def test_files_root_cwd_outside_workdir(tmp_path, monkeypatch):
    h, _ = _fw_h(tmp_path)
    monkeypatch.delenv("GAMA_WORKDIR", raising=False)
    monkeypatch.delenv("GAMA_PROJECT_DIR", raising=False)
    other = tmp_path / "other"
    other.mkdir()
    monkeypatch.chdir(other)
    assert _core("_files_workspace_root")(h) == os.path.realpath(str(other))


def test_files_root_cwd_inside_workdir_uses_home(tmp_path, monkeypatch):
    h, wd = _fw_h(tmp_path)
    monkeypatch.delenv("GAMA_WORKDIR", raising=False)
    monkeypatch.delenv("GAMA_PROJECT_DIR", raising=False)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(wd)
    assert _core("_files_workspace_root")(h) == os.path.realpath(str(home))


def test_files_root_bad_harness():
    with pytest.raises(AttributeError):
        _core("_files_workspace_root")(_ns())


# ---------- _context_window ----------

def _cw_h(limits=None, default=32000):
    return _ns(CONTEXT_LIMITS=limits if limits is not None else {"gpt": 8000, "gpt-4": 128000},
               _CONTEXT_DEFAULT=default, os=os)


def test_context_window_largest_substring(monkeypatch):
    monkeypatch.delenv("GAMA_CONTEXT_DEFAULT", raising=False)
    f = _core("_context_window")
    assert f(_cw_h(), "OpenAI/GPT-4o") == 128000
    assert f(_cw_h(), "gpt-3") == 8000


def test_context_window_default_and_floor(monkeypatch):
    monkeypatch.delenv("GAMA_CONTEXT_DEFAULT", raising=False)
    f = _core("_context_window")
    assert f(_cw_h(), None) == 32000
    assert f(_cw_h(default=10), "zzz") == 2000
    monkeypatch.setenv("GAMA_CONTEXT_DEFAULT", "64000")
    assert f(_cw_h(), "zzz") == 64000
    assert f(_cw_h(), "deepinfra/x") == 64000
    assert f(_cw_h(), "gpt-4") == 128000
    monkeypatch.setenv("GAMA_CONTEXT_DEFAULT", "junk")
    assert f(_cw_h(), "zzz") == 32000


def test_context_window_bad_harness():
    with pytest.raises(AttributeError):
        _core("_context_window")(_ns(CONTEXT_LIMITS={}), "m")


# ---------- _chat_deadline_disarm ----------

class _Timer:
    def __init__(self):
        self.cancelled = False

    def cancel(self):
        self.cancelled = True


def _dl_h(entry=None):
    h = _ns(_CHAT_DL={}, _CHAT_DL_LOCK=threading.Lock(), _STOP_FLAGS={}, _STOP_FLAGS_LOCK=threading.Lock())
    if entry:
        h._CHAT_DL["s"] = entry
    return h


def test_deadline_disarm_match_cancels_and_clears_flag():
    t = _Timer()
    h = _dl_h(("n1", t, True))
    h._STOP_FLAGS["s"] = 1
    _core("_chat_deadline_disarm")(h, "s", "n1")
    assert t.cancelled and "s" not in h._CHAT_DL and "s" not in h._STOP_FLAGS


def test_deadline_disarm_not_fired_keeps_flag():
    t = _Timer()
    h = _dl_h(("n1", t, False))
    h._STOP_FLAGS["s"] = 1
    _core("_chat_deadline_disarm")(h, "s", "n1")
    assert h._STOP_FLAGS == {"s": 1} and t.cancelled


def test_deadline_disarm_nonce_mismatch_or_empty():
    t = _Timer()
    h = _dl_h(("n1", t, True))
    _core("_chat_deadline_disarm")(h, "s", "other")
    assert not t.cancelled and "s" in h._CHAT_DL
    _core("_chat_deadline_disarm")(h, "s", "")
    assert "s" in h._CHAT_DL


def test_deadline_disarm_cancel_error_swallowed():
    class Bad:
        def cancel(self):
            raise RuntimeError
    h = _dl_h(("n", Bad(), False))
    _core("_chat_deadline_disarm")(h, "s", "n")
    assert "s" not in h._CHAT_DL


def test_deadline_disarm_bad_harness():
    with pytest.raises(AttributeError):
        _core("_chat_deadline_disarm")(_ns(), "s", "n")


# ---------- _ui_phase ----------

def _ui_h(state=None):
    st = state if state is not None else {}
    events, tracked = [], []
    h = _ns(_UI_EVT_LOCK=threading.Lock(), _live_track_phase=lambda s, p: tracked.append((s, p)),
            _ui_state=lambda sid: (sid, st), emit_event=events.append, time=time)
    return h, st, events, tracked


def test_ui_phase_emits_and_normalizes():
    h, st, ev, tr = _ui_h()
    _core("_ui_phase")(h, " Thinking ", "s1")
    assert st["phase"] == "thinking" and ev[0]["phase"] == "thinking" and ev[0]["sid"] == "s1"
    assert tr == [("s1", "thinking")] and ev[0]["type"] == "phase"


def test_ui_phase_no_sid_key_when_empty():
    h, _, ev, _ = _ui_h()
    _core("_ui_phase")(h, "x", None)
    assert "sid" not in ev[0]


def test_ui_phase_dedupe_empty_and_terminal():
    h, st, ev, _ = _ui_h()
    f = _core("_ui_phase")
    f(h, "", "s")
    f(h, None, "s")
    assert ev == []
    f(h, "work", "s")
    f(h, "work", "s")
    assert len(ev) == 1
    f(h, "done", "s")
    # once done, any phase except "answering" is ignored (including done itself)
    f(h, "done", "s")
    assert len(ev) == 2
    f(h, "work", "s")
    assert len(ev) == 2 and st["phase"] == "done"
    f(h, "answering", "s")
    assert st["phase"] == "answering"


def test_ui_phase_errors_swallowed_and_bad_harness():
    h, _, _, _ = _ui_h()
    h.emit_event = lambda d: (_ for _ in ()).throw(RuntimeError())
    _core("_ui_phase")(h, "x", "s")
    with pytest.raises(AttributeError):
        _core("_ui_phase")(_ns(), "x")


# ---------- _auto_resume_wanted ----------

def _ar_h(ck=None, desktop=False, cue=r"nastavi|resume"):
    return _ns(_AUTO_RESUME_CUE=re.compile(cue, re.I), _ck_load=lambda sid: ck,
               _product_desktop=lambda: desktop, os=os, time=time)


def test_auto_resume_match(monkeypatch):
    monkeypatch.delenv("GAMA_AUTO_RESUME_S", raising=False)
    ck = {"ts": time.time() - 10}
    assert _core("_auto_resume_wanted")(_ar_h(ck), "s", "nastavi") is ck


def test_auto_resume_negatives(monkeypatch):
    monkeypatch.delenv("GAMA_AUTO_RESUME_S", raising=False)
    f = _core("_auto_resume_wanted")
    ck = {"ts": time.time()}
    assert f(_ar_h(ck, desktop=True), "s", "nastavi") is None
    assert f(_ar_h(None), "s", "nastavi") is None
    assert f(_ar_h(ck), "s", "nesto drugo") is None
    assert f(_ar_h(ck), "s", "nastavi " + "x" * 300) is None
    assert f(_ar_h({"ts": time.time() - 1000}), "s", "nastavi") is None
    assert f(_ar_h({"x": 1}), "s", "nastavi") is None  # ts missing -> ancient


def test_auto_resume_env_age_and_bad_env(monkeypatch):
    f = _core("_auto_resume_wanted")
    ck = {"ts": time.time() - 1000}
    monkeypatch.setenv("GAMA_AUTO_RESUME_S", "5000")
    assert f(_ar_h(ck), "s", "resume") is ck
    monkeypatch.setenv("GAMA_AUTO_RESUME_S", "junk")
    assert f(_ar_h(ck), "s", "resume") is None


def test_auto_resume_bad_harness():
    with pytest.raises(AttributeError):
        _core("_auto_resume_wanted")(_ns(), "s", "t")


# ---------- _pre_budget_left ----------

def _pb_h(t0=None, kind=None):
    tls = threading.local()
    if t0 is not None:
        tls.t0 = t0
    return _ns(_PRE_TLS=tls, _intent_get=lambda sid: {"kind": kind} if kind else None, os=os, time=time)


def test_pre_budget_no_t0():
    assert _core("_pre_budget_left")(_pb_h()) == 99.0


def test_pre_budget_kinds(monkeypatch):
    for v in ("GAMA_PREAGENT_CHAT_S", "GAMA_PREAGENT_CODE_S", "GAMA_PREAGENT_BUDGET_S"):
        monkeypatch.delenv(v, raising=False)
    f = _core("_pre_budget_left")
    now = time.time()
    assert abs(f(_pb_h(now, "question"), "s") - 2) < 0.5
    assert abs(f(_pb_h(now, "code_fix"), "s") - 15) < 0.5
    assert abs(f(_pb_h(now, None), "s") - 15) < 0.5
    assert abs(f(_pb_h(now, "question"), "swe-1") - 120) < 0.5
    assert f(_pb_h(now - 100, "question"), "s") < 0
    monkeypatch.setenv("GAMA_PREAGENT_CHAT_S", "7")
    assert abs(f(_pb_h(now, "research"), "s") - 7) < 0.5


def test_pre_budget_error_and_bad_harness(monkeypatch):
    monkeypatch.setenv("GAMA_PREAGENT_BUDGET_S", "junk")
    assert _core("_pre_budget_left")(_pb_h(time.time()), "s") == 99.0
    with pytest.raises(AttributeError):
        _core("_pre_budget_left")(_ns())


# ---------- _tool_lat_add ----------

def _tl_h(slow=1.0):
    return _ns(_TOOL_LAT={}, _TOOL_LAT_LOCK=threading.Lock(), _TOOL_SLOW_EVENTS=[], _TOOL_SLOW_S=slow, time=time)


def test_tool_lat_accumulates():
    h = _tl_h()
    f = _core("_tool_lat_add")
    f(h, "t", 0.5)
    f(h, "t", 2.0, ok=False, timeout=True)
    e = h._TOOL_LAT["t"]
    assert e["n"] == 2 and e["sum"] == 2.5 and e["max"] == 2.0 and e["err"] == 1
    assert e["timeouts"] == 1 and e["slow"] == 1 and e["last"] == 2.0
    assert h._TOOL_SLOW_EVENTS[0]["ms"] == 2000 and h._TOOL_SLOW_EVENTS[0]["tool"] == "t"


def test_tool_lat_name_fallback_boundary_and_cap():
    h = _tl_h()
    f = _core("_tool_lat_add")
    f(h, None, 1.0)
    assert "?" in h._TOOL_LAT and h._TOOL_LAT["?"]["slow"] == 1
    for _ in range(30):
        f(h, "x", 5)
    assert len(h._TOOL_SLOW_EVENTS) == 20


def test_tool_lat_bad_sec_swallowed_and_bad_harness():
    h = _tl_h()
    _core("_tool_lat_add")(h, "t", "abc")
    with pytest.raises(AttributeError):
        _core("_tool_lat_add")(_ns(), "t", 1)


# ---------- abort_active_oc ----------

class _Req:
    def __init__(self, exc=None):
        self.posts, self.exc = [], exc

    def post(self, url, timeout=None):
        self.posts.append((url, timeout))
        if self.exc:
            raise self.exc


def _oc_h(active=None, by_sid=None, req=None):
    return _ns(_OC_ACTIVE=[active], _OC_ACTIVE_BY_SID=by_sid or {}, _OC_ACTIVE_LOCK=threading.Lock(),
               _OC_BASE="http://oc", requests=req or _Req())


def test_abort_oc_global_and_by_sid():
    r = _Req()
    h = _oc_h("abc", {"s1": "zzz"}, r)
    assert _core("abort_active_oc")(h) is True
    assert r.posts[0] == ("http://oc/session/abc/abort", 5)
    assert _core("abort_active_oc")(h, sid="s1") is True
    assert r.posts[1][0].endswith("/session/zzz/abort")


def test_abort_oc_negatives_and_post_error():
    r = _Req()
    h = _oc_h(None, {}, r)
    assert _core("abort_active_oc")(h) is False
    assert _core("abort_active_oc")(h, sid="nope") is False
    assert r.posts == []
    h2 = _oc_h("abc", req=_Req(RuntimeError("x")))
    assert _core("abort_active_oc")(h2) is True


def test_abort_oc_bad_harness():
    with pytest.raises(AttributeError):
        _core("abort_active_oc")(_ns())


# ---------- _nt6_dt ----------

def test_nt6_dt_formats():
    f = _core("_nt6_dt")
    d, s = f(None, "2025-03-04 10:30")
    assert s == "20250304T103000Z" and d.year == 2025
    assert f(None, "2025-03-04")[1] == "20250304T000000Z"
    assert f(None, "04.03.2025 10:30")[1] == "20250304T103000Z"
    assert f(None, "04.03.2025")[1] == "20250304T000000Z"
    assert f(None, "20250304T103000Z")[1] == "20250304T103000Z"


def test_nt6_dt_iso_tz_conversion():
    f = _core("_nt6_dt")
    assert f(None, "2025-03-04T10:00:00Z")[1] == "20250304T100000Z"
    d, s = f(None, "2025-03-04T10:00:00+02:00")
    assert s == "20250304T080000Z" and d.tzinfo is None


def test_nt6_dt_invalid():
    f = _core("_nt6_dt")
    assert f(None, "") == (None, None)
    assert f(None, None) == (None, None)
    assert f(None, "  ") == (None, None)
    assert f(None, "not a date") == (None, None)
    assert f(None, "2025-13-45") == (None, None)


# ---------- _nt_cell_val ----------

@pytest.mark.parametrize("inp,exp", [
    (5, 5), (1.5, 1.5), (True, True), (None, None),
    ("", ""), ("   ", ""),
    ("42", 42), ("-7", -7), (" 1 234 ", 1234),
    ("3.14", 3.14), (".5", 0.5), ("3,14", 3.14),
    ("1.234", 1234),
    ("1.234,56", 1234.56), ("1.234.567", 1234567),
    ("abc", "abc"), ("12abc", "12abc"), ("1,2,3", "1,2,3"),
])
def test_nt_cell_val(inp, exp):
    r = _core("_nt_cell_val")(_ns(_re=re), inp)
    assert r == exp and type(r) is type(exp)


def test_nt_cell_val_text_stripped_and_bad_harness():
    assert _core("_nt_cell_val")(_ns(_re=re), "  hello ") == "hello"
    with pytest.raises(AttributeError):
        _core("_nt_cell_val")(_ns(), "1")


# ---------- _bak_dir_for ----------

def _fake_os(tmp_path, fail_first=False, fail_all=False):
    real = os
    root = str(tmp_path)

    class FOS:
        path = types.SimpleNamespace(join=real.path.join)
        made = []
        W_OK = real.W_OK

        @staticmethod
        def getuid():
            return 4242

        @staticmethod
        def makedirs(p, exist_ok=False):
            FOS.made.append(p)
            if fail_all or (fail_first and p.startswith("/tmp/bak")):
                raise PermissionError(p)
            real.makedirs(root + p, exist_ok=exist_ok)

        @staticmethod
        def access(p, mode):
            return real.access(root + p, mode)
    return FOS


def test_bak_dir_primary(tmp_path):
    FOS = _fake_os(tmp_path)
    r = _core("_bak_dir_for")(_ns(os=FOS), "123")
    assert r == "/tmp/bak/123" and FOS.made == ["/tmp/bak/123"]


def test_bak_dir_fallback_uid(tmp_path):
    FOS = _fake_os(tmp_path, fail_first=True)
    assert _core("_bak_dir_for")(_ns(os=FOS), 7) == "/tmp/gama_bak_4242/7"


def test_bak_dir_mkdtemp_fallback(tmp_path):
    FOS = _fake_os(tmp_path, fail_all=True)
    r = _core("_bak_dir_for")(_ns(os=FOS), "x")
    try:
        assert os.path.basename(r).startswith("gama_bak_") and os.path.isdir(r)
    finally:
        if r and os.path.isdir(r):
            os.rmdir(r)


def test_bak_dir_bad_harness():
    with pytest.raises(AttributeError):
        _core("_bak_dir_for")(_ns(), "1")


# ---------- _brain_hdr ----------

def test_brain_hdr_env(monkeypatch):
    monkeypatch.setenv("GAMA_BRAIN_TOKEN", "  tok ")
    assert _core("_brain_hdr")(_ns(os=os)) == {"X-GAMA-Brain-Token": "tok"}


def test_brain_hdr_empty_env_no_files(monkeypatch):
    monkeypatch.setenv("GAMA_BRAIN_TOKEN", "")
    if os.path.exists("/etc/memory.token") or os.path.exists("/etc/memory.env"):
        pytest.skip("host has /etc memory token files")
    assert _core("_brain_hdr")(_ns(os=os)) == {}


def test_brain_hdr_os_environ_error_swallowed():
    class E:
        @property
        def environ(self):
            raise RuntimeError
    assert _core("_brain_hdr")(_ns(os=E())) == {}


def test_brain_hdr_bad_harness():
    with pytest.raises(AttributeError):
        _core("_brain_hdr")(_ns())


# ---------- _ext_prefixes_for ----------

def _ep_h(names=("firecrawl", "serena")):
    return _ns(_EXT_SERVER_NAMES=names, _folda=lambda s: s)


def test_ext_prefixes_names_and_keywords():
    f = _core("_ext_prefixes_for")
    assert f(_ep_h(), "koristi serena") == ["serena"]
    assert f(_ep_h(), "pretrazi internet") == ["firecrawl", "tavily", "scrapling"]
    assert "serena" in f(_ep_h(), "debug python kod")
    assert f(_ep_h(), "sjeti se") == ["cognee", "graphify"]
    assert f(_ep_h(), "otvori playwright") == ["chrome", "playwright", "browser", "chrome-devtools"]
    assert f(_ep_h(), "dokumentacij") == ["context7"]
    assert f(_ep_h(), "listaj folder") == ["filesystem"]


def test_ext_prefixes_empty_and_case():
    f = _core("_ext_prefixes_for")
    assert f(_ep_h(), "") == [] and f(_ep_h(), None) == []
    assert f(_ep_h(), "hello") == []
    assert f(_ep_h(), "SERENA") == ["serena"]


def test_ext_prefixes_folda_applied_and_dedup():
    h = _ns(_EXT_SERVER_NAMES=("a", "a"), _folda=lambda s: s.replace("č", "c"))
    assert _core("_ext_prefixes_for")(h, "a čitaj") == ["a"]
    h2 = _ns(_EXT_SERVER_NAMES=(), _folda=lambda s: "internet")
    assert _core("_ext_prefixes_for")(h2, "zzz")[0] == "firecrawl"


def test_ext_prefixes_bad_harness():
    with pytest.raises(AttributeError):
        _core("_ext_prefixes_for")(_ns(), "x")
    with pytest.raises(AttributeError):
        _core("_ext_prefixes_for")(_ns(_EXT_SERVER_NAMES=()), "x")
