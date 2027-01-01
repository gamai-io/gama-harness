"""Batch 135 group B: extracted functions -> gama_core packages (fake harness, no network/DB)."""
import ast
import importlib
import inspect
import json as _json
import os
import re
import threading
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_SRC = ROOT / "gama_harness.py"

SPECS = [
    ("_oc_session", "gama_core.runtime.oc_session"),
    ("_perm_target", "gama_core.security.perm_target"),
    ("_perm_write_fs", "gama_core.security.perm_write_fs"),
    ("_recall_filter_lines", "gama_core.memory.recall_filter_lines"),
    ("_set_cur_sid", "gama_core.runtime.set_cur_sid"),
    ("_nt6_ics_save", "gama_core.integrations.nt6_ics_save"),
    ("_nt4_json_save", "gama_core.tools.nt4_json_save"),
    ("_cron_parse", "gama_core.runtime.cron_parse"),
    ("_is_selfmod", "gama_core.security.is_selfmod"),
    ("_sc_p2_open_app", "gama_core.sessions.sc_p2_open_app"),
    ("_sc_try_memory_search", "gama_core.sessions.sc_try_memory_search"),
    ("_ui_tabs_get", "gama_core.runtime.ui_tabs_get"),
    ("_push_subs_set", "gama_core.integrations.push_subs_set"),
    ("_wt_disk_save", "gama_core.storage.wt_disk_save"),
    ("_query_token_allowed", "gama_core.security.query_token_allowed"),
]

_SRC = HARNESS_SRC.read_text(encoding="utf-8")
_TREE = ast.parse(_SRC)


def _wrapper_def(name):
    for n in _TREE.body:
        if isinstance(n, ast.FunctionDef) and n.name == name:
            return n
    return None


def _core(name, mod):
    return getattr(importlib.import_module(mod), name)


def C(name):
    return _core(name, dict(SPECS)[name])


def H(**kw):
    return types.SimpleNamespace(**kw)


# ---------- import / wrapper forwarding ----------

@pytest.mark.parametrize("name,mod", SPECS)
def test_package_function_importable_and_takes_harness(name, mod):
    assert list(inspect.signature(_core(name, mod)).parameters)[0] == "harness"


@pytest.mark.parametrize("name,mod", SPECS)
def test_harness_imports_core_alias(name, mod):
    assert "from %s import %s as %s_core" % (mod, name, name) in _SRC


@pytest.mark.parametrize("name,mod", SPECS)
def test_wrapper_forwards_harness_module(name, mod):
    node = _wrapper_def(name)
    assert node is not None
    seg = ast.get_source_segment(_SRC, node)
    marker = object()
    calls = []

    def rec(h, *a, **k):
        calls.append((h, a, k))
        return "RET"

    ns = {"__name__": "fakeh", "sys": types.SimpleNamespace(modules={"fakeh": marker}),
          name + "_core": rec}
    exec(compile(seg, "<wrapper>", "exec"), ns)
    wparams = list(inspect.signature(ns[name]).parameters.values())
    args = [1] * len([p for p in wparams if p.default is p.empty])
    assert ns[name](*args) == "RET"
    assert calls[0][0] is marker
    core_sig = inspect.signature(_core(name, mod))
    for p in wparams:
        assert p.name in core_sig.parameters
        if p.default is not p.empty:
            assert core_sig.parameters[p.name].default == p.default


def test_signature_defaults():
    assert inspect.signature(C("_nt4_json_save")).parameters["mode"].default is None
    assert inspect.signature(C("_sc_p2_open_app")).parameters["raw"].default is None
    assert inspect.signature(C("_query_token_allowed")).parameters["qtok"].default == ""


@pytest.mark.parametrize("name", [s[0] for s in SPECS])
def test_bad_harness_eager_attribute_error(name):
    fn = C(name)
    nreq = len([p for p in list(inspect.signature(fn).parameters.values())[1:]
                if p.default is p.empty])
    with pytest.raises(AttributeError):
        fn(H(), *([None] * nreq))


# ---------- _oc_session ----------

class FakeResp:
    def __init__(self, j):
        self._j = j

    def json(self):
        return self._j


def _oc_h(j, sess=None):
    calls = []

    def post(url, json=None, timeout=None):
        calls.append((url, json, timeout))
        return FakeResp(j)

    return H(_OC_BASE="http://x", _OC_LOCK=threading.Lock(), _OC_SESS={} if sess is None else sess,
             requests=H(post=post)), calls


def test_oc_session_creates_and_caches():
    h, calls = _oc_h({"id": "abc"})
    assert C("_oc_session")(h, "s1") == "abc"
    assert h._OC_SESS == {"s1": "abc"}
    assert calls == [("http://x/session", {"title": "gamacode s1"}, 30)]
    assert C("_oc_session")(h, "s1") == "abc"
    assert len(calls) == 1


def test_oc_session_default_sid_and_cached():
    h, calls = _oc_h({"id": "z"}, sess={"default": "cached"})
    assert C("_oc_session")(h, None) == "cached"
    assert calls == []


def test_oc_session_missing_id_raises():
    h, _ = _oc_h({"err": "no"})
    with pytest.raises(RuntimeError, match="oc session"):
        C("_oc_session")(h, "s")
    assert h._OC_SESS == {}


def test_oc_session_none_json():
    h, _ = _oc_h(None)
    with pytest.raises(RuntimeError):
        C("_oc_session")(h, "s")


# ---------- _perm_target ----------

def test_perm_target():
    h = H(_PERM_TOOL_FIELDS={"bash": ("command", "cmd"), "write": ("path",)})
    f = C("_perm_target")
    assert f(h, "Bash", {"command": "ls"}) == "ls"
    assert f(h, "bash", {"command": "  ", "cmd": "pwd"}) == "pwd"
    assert f(h, "write", {"path": 5}) == ""
    assert f(h, "unknown", {"path": "x"}) == ""
    assert f(h, None, {}) == ""
    assert f(h, "bash", None) == ""
    assert f(h, "bash", "notdict") == ""


# ---------- _perm_write_fs ----------

def test_perm_write_fs_ok(tmp_path):
    p = tmp_path / "sub" / "perm.json"
    h = H(_PERM_FILE=str(p), _fs_ok=lambda p_, create=False: True, json=_json, os=os)
    assert C("_perm_write_fs")(h, {"b": 1, "a": "č"}) == (True, "")
    assert _json.loads(p.read_text(encoding="utf-8")) == {"a": "č", "b": 1}
    assert [x.name for x in p.parent.iterdir()] == ["perm.json"]


def test_perm_write_fs_denied(tmp_path):
    p = tmp_path / "perm.json"
    h = H(_PERM_FILE=str(p), _fs_ok=lambda *a, **k: False, json=_json, os=os)
    ok, msg = C("_perm_write_fs")(h, {})
    assert ok is False and msg.startswith("FS_ROOTS:")
    assert not p.exists()


def test_perm_write_fs_error(tmp_path):
    p = tmp_path / "perm.json"
    h = H(_PERM_FILE=str(p), _fs_ok=lambda *a, **k: True, json=_json, os=os)
    ok, msg = C("_perm_write_fs")(h, {"x": object()})
    assert ok is False and msg.startswith("upis:")


# ---------- _recall_filter_lines ----------

def _rf_h(toks):
    return H(_folda=lambda s: s, _recall_tokens=lambda q: toks)


def test_recall_filter_lines():
    f = C("_recall_filter_lines")
    blob = "budzet je 5\nnista\nBUDZETNI plan\nkupac x"
    assert f(_rf_h(["budzet"]), "q", blob) == "budzet je 5\nBUDZETNI plan"
    assert f(_rf_h(["kupac"]), "q", blob) == "kupac x"


def test_recall_filter_lines_empty_and_limit():
    f = C("_recall_filter_lines")
    assert f(_rf_h([]), "q", "a") == ""
    assert f(_rf_h(["a"]), "q", "") == ""
    blob = "\n".join("abc%d" % i for i in range(10))
    assert f(_rf_h(["abc"]), "q", blob).splitlines() == ["abc0", "abc1", "abc2", "abc3"]


def test_recall_filter_lines_exception_swallowed():
    def boom(q):
        raise ValueError
    assert C("_recall_filter_lines")(H(_folda=lambda s: s, _recall_tokens=boom), "q", "x") == ""


# ---------- _set_cur_sid ----------

def _sid_h(**over):
    class V:
        def __init__(self):
            self.vals = []

        def set(self, v):
            self.vals.append(v)
    d = dict(_CUR_SID=H(v=None), _CUR_SID_V=V(), _STREAMED_FLAG=H(on=True), reset=[])
    d["_streamed_sid_reset"] = lambda s: d["reset"].append(s)
    d.update(over)
    return H(**d)


def test_set_cur_sid():
    h = _sid_h()
    C("_set_cur_sid")(h, 42)
    assert h._CUR_SID.v == "42"
    assert h._CUR_SID_V.vals == ["42"]
    assert h._STREAMED_FLAG.on is False
    assert h.reset == [42]


def test_set_cur_sid_errors_swallowed():
    class Bad:
        def set(self, v):
            raise RuntimeError

    def bad_reset(s):
        raise RuntimeError
    h = _sid_h(_CUR_SID_V=Bad(), _streamed_sid_reset=bad_reset)
    C("_set_cur_sid")(h, "s")
    assert h._CUR_SID.v == "s"
    assert h._STREAMED_FLAG.on is False


# ---------- _nt6_ics_save ----------

def test_nt6_ics_save():
    got = []
    h = H(_NT6_CAL="/cal.ics", _nt6_write_text=lambda p, t: got.append((p, t)) or "W")
    evs = [{"UID": "u1", "DTSTAMP": "S", "DTSTART": "A", "DTEND": "B", "SUMMARY": "Sastanak",
            "DESCRIPTION": "opis"}, {"SUMMARY": "bare"}]
    assert C("_nt6_ics_save")(h, evs) == "W"
    p, t = got[0]
    assert p == "/cal.ics"
    assert t.startswith("BEGIN:VCALENDAR\r\nVERSION:2.0\r\n") and t.endswith("END:VCALENDAR\r\n")
    assert t.count("BEGIN:VEVENT") == 2
    assert "DESCRIPTION:opis" in t
    assert t.count("DESCRIPTION:") == 1
    assert "UID:\r\n" in t


def test_nt6_ics_save_empty():
    got = []
    h = H(_NT6_CAL="c", _nt6_write_text=lambda p, t: got.append(t))
    C("_nt6_ics_save")(h, [])
    assert "VEVENT" not in got[0]


# ---------- _nt4_json_save ----------

def test_nt4_json_save(tmp_path):
    p = tmp_path / "d.json"
    h = H(json=_json, os=os)
    assert C("_nt4_json_save")(h, str(p), {"k": "č"}, mode=0o600) is True
    assert _json.loads(p.read_text(encoding="utf-8")) == {"k": "č"}
    assert (p.stat().st_mode & 0o777) == 0o600
    assert not (tmp_path / "d.json.tmp").exists()


def test_nt4_json_save_failures(tmp_path):
    h = H(json=_json, os=os)
    assert C("_nt4_json_save")(h, str(tmp_path / "nodir" / "x.json"), {}) is False
    assert C("_nt4_json_save")(h, str(tmp_path / "y.json"), {"o": object()}) is False
    assert C("_nt4_json_save")(h, None, {}) is False


def test_nt4_json_save_chmod_error_ignored(tmp_path):
    class O:
        replace = staticmethod(os.replace)

        @staticmethod
        def chmod(*a):
            raise OSError
    assert C("_nt4_json_save")(H(json=_json, os=O), str(tmp_path / "z.json"), [1], mode=0o644) is True


# ---------- _cron_parse ----------

def _cf(s, lo, hi):
    if s == "BAD":
        return None
    return {lo}


def test_cron_parse():
    h = H(_cron_field=_cf)
    r = C("_cron_parse")(h, "0 1 * * *")
    assert set(r) == {"mi", "ho", "dm", "mo", "dw", "dm_any", "dw_any"}
    assert r["dm_any"] is True and r["dw_any"] is True
    assert r["mi"] == {0} and r["dm"] == {1} and r["mo"] == {1} and r["dw"] == {0}
    r = C("_cron_parse")(h, "0 1 5 * 2")
    assert r["dm_any"] is False and r["dw_any"] is False


@pytest.mark.parametrize("expr", ["", None, "* * * *", "* * * * * *", "BAD * * * *", "* * * * BAD"])
def test_cron_parse_invalid(expr):
    assert C("_cron_parse")(H(_cron_field=_cf), expr) is None


def test_cron_parse_field_ranges():
    seen = []
    h = H(_cron_field=lambda s, lo, hi: seen.append((lo, hi)) or {lo})
    C("_cron_parse")(h, "* * * * *")
    assert seen == [(0, 59), (0, 23), (1, 31), (1, 12), (0, 6)]


# ---------- _is_selfmod ----------

def _sm_h(env):
    return H(_PROTECTED_FILES=("gama_harness.py",), os=H(environ=env))


def test_is_selfmod_default_off():
    assert C("_is_selfmod")(_sm_h({}), "rm gama_harness.py") is False


@pytest.mark.parametrize("v", ["0", "false", "OFF", "No"])
def test_is_selfmod_enabled_blocks(v):
    h = _sm_h({"GAMA_SELF_MODIFY": v})
    assert C("_is_selfmod")(h, "echo x > GAMA_harness.py") is True
    assert C("_is_selfmod")(h, "cat gama_harness.py") is False
    assert C("_is_selfmod")(h, "rm other.py") is False
    assert C("_is_selfmod")(h, "") is False
    assert C("_is_selfmod")(h, None) is False


# ---------- _sc_p2_open_app ----------

def _p2_h(resp=None, exc=None, calls=None):
    calls = calls if calls is not None else []

    def sc_call(tool, args):
        calls.append((tool, args))
        if exc:
            raise exc
        return resp
    return H(_APP_ALIAS={"kalkulator": "calc"}, _SC_P2_RE=re.compile(r"otvori (\w+)"),
             _sc_call=sc_call, _sc_node_pick=lambda t: "nodeb" if "nodeb" in t else None)


def test_p2_open_app_success_alias_and_node():
    calls = []
    r = C("_sc_p2_open_app")(_p2_h({"ok": True}, calls=calls), "otvori kalkulator nodeb")
    assert r == {"say": "Otvara se **kalkulator** na `nodeb`.", "app": "kalkulator", "node": "nodeb"}
    assert calls == [("hc", {"machine": "nodeb", "cmd": "run calc"})]


def test_p2_open_app_default_node_and_no_alias():
    calls = []
    r = C("_sc_p2_open_app")(_p2_h({}, calls=calls), "otvori notepad")
    assert r["node"] == "workstation"
    assert calls[0][1]["cmd"] == "run notepad"


def test_p2_open_app_negative():
    f = C("_sc_p2_open_app")
    assert f(_p2_h({"ok": True}), "nista") is None
    assert f(_p2_h({"ok": False}), "otvori x") is None
    assert f(_p2_h("str"), "otvori x") is None
    assert f(_p2_h(exc=RuntimeError("x")), "otvori x") is None


# ---------- _sc_try_memory_search ----------

def _ms_h(resp, calls=None):
    calls = calls if calls is not None else []

    def sc_call(tool, args):
        calls.append((tool, args))
        return resp
    return H(_re=re, _sc_call=sc_call, _sc_hit=lambda name, d: (name, d))


def test_memory_search_hit():
    calls = []
    r = C("_sc_try_memory_search")(_ms_h({"hits": [1, 2]}, calls), 'brain search: "ponuda gama"?')
    assert r == ("memory_search", {"say": "Našao sam 2 pogodaka u memoriji.", "query": "ponuda gama", "hits": [1, 2]})
    assert calls == [("memory_search", {"query": "ponuda gama", "k": 5})]


def test_memory_search_say_and_results_truncated():
    r = C("_sc_try_memory_search")(_ms_h({"results": list(range(9)), "say": "S"}), "pretraži memoriju - abc")
    assert r[1]["say"] == "S" and r[1]["hits"] == [0, 1, 2, 3, 4]


@pytest.mark.parametrize("text", ["", None, "hello", "brain search", "brain search: a", "brain search " + "x" * 301])
def test_memory_search_no_match(text):
    calls = []
    assert C("_sc_try_memory_search")(_ms_h({"hits": []}, calls), text) is None
    assert calls == []


def test_memory_search_failed_call():
    assert C("_sc_try_memory_search")(_ms_h({"ok": False}), "brain_search xy") is None
    assert C("_sc_try_memory_search")(_ms_h(None), "brain_search xy") is None


def test_memory_search_boundary_len():
    assert C("_sc_try_memory_search")(_ms_h({}), "brain search ab") is not None


# ---------- _ui_tabs_get ----------

def _ui_h(path, key=lambda t: str(t)):
    return H(_UI_TABS_FILE=str(path), _UI_TABS_LOCK=threading.Lock(), _ui_key=key, json=_json, os=os)


def test_ui_tabs_get_missing_file(tmp_path):
    assert C("_ui_tabs_get")(_ui_h(tmp_path / "n.json"), "t") == {"tabs": [], "active": ""}


def test_ui_tabs_get_ok_and_truncate(tmp_path):
    p = tmp_path / "u.json"
    p.write_text(_json.dumps({"t": {"tabs": list(range(30)), "active": 3}}))
    r = C("_ui_tabs_get")(_ui_h(p), "t")
    assert len(r["tabs"]) == 20 and r["tabs"][0] == "0" and r["active"] == "3"


def test_ui_tabs_get_unknown_and_corrupt(tmp_path):
    p = tmp_path / "u.json"
    p.write_text(_json.dumps({"t": {"tabs": ["a"]}}))
    assert C("_ui_tabs_get")(_ui_h(p), "other") == {"tabs": [], "active": ""}
    assert C("_ui_tabs_get")(_ui_h(p), "t") == {"tabs": ["a"], "active": ""}
    p.write_text("{not json")
    assert C("_ui_tabs_get")(_ui_h(p), "t") == {"tabs": [], "active": ""}
    p.write_text("[1]")
    assert C("_ui_tabs_get")(_ui_h(p), "t") == {"tabs": [], "active": ""}


# ---------- _push_subs_set ----------

def test_push_subs_set(tmp_path):
    p = tmp_path / "subs.json"
    h = H(_PUSH_LOCK=threading.Lock(), _PUSH_SUBS_FILE=str(p), json=_json, os=os)
    assert C("_push_subs_set")(h, [{"e": i} for i in range(40)]) is True
    assert len(_json.loads(p.read_text())) == 30
    assert (p.stat().st_mode & 0o777) == 0o600
    assert C("_push_subs_set")(h, None) is True
    assert _json.loads(p.read_text()) == []


def test_push_subs_set_failure(tmp_path):
    h = H(_PUSH_LOCK=threading.Lock(), _PUSH_SUBS_FILE=str(tmp_path / "no" / "s.json"), json=_json, os=os)
    assert C("_push_subs_set")(h, [1]) is False
    h2 = H(_PUSH_LOCK=threading.Lock(), _PUSH_SUBS_FILE=str(tmp_path / "s.json"), json=_json, os=os)
    assert C("_push_subs_set")(h2, [object()]) is False


# ---------- _wt_disk_save ----------

def test_wt_disk_save(tmp_path):
    p = tmp_path / "wt.json"
    h = H(_SID_WORKTREE={"s": {"p": "č"}}, _wt_disk_path=lambda: str(p), json=_json, os=os)
    assert C("_wt_disk_save")(h) is True
    assert _json.loads(p.read_text(encoding="utf-8")) == {"s": {"p": "č"}}
    assert (p.stat().st_mode & 0o777) == 0o600


def test_wt_disk_save_failure(tmp_path):
    h = H(_SID_WORKTREE={}, _wt_disk_path=lambda: str(tmp_path / "x" / "wt.json"), json=_json, os=os)
    assert C("_wt_disk_save")(h) is False

    def boom():
        raise RuntimeError
    assert C("_wt_disk_save")(H(_SID_WORKTREE={}, _wt_disk_path=boom, json=_json, os=os)) is False


# ---------- _query_token_allowed ----------

def _qt_h(env, ok=True):
    return H(_token_admin_ok=lambda t: ok, os=H(environ=env))


def test_query_token_loopback():
    f = C("_query_token_allowed")
    assert f(_qt_h({}), True, "tok") is True
    assert f(_qt_h({}), True) is False
    assert f(_qt_h({}), True, None) is False


def test_query_token_non_loopback():
    f = C("_query_token_allowed")
    assert f(_qt_h({}), False, "tok") is False
    assert f(_qt_h({"GAMA_ALLOW_ADMIN_QTOKEN": "1"}, ok=True), False, "tok") is True
    assert f(_qt_h({"GAMA_ALLOW_ADMIN_QTOKEN": "YES"}, ok=False), False, "tok") is False
    assert f(_qt_h({"GAMA_ALLOW_ADMIN_QTOKEN": "0"}, ok=True), False, "tok") is False
    assert f(_qt_h({"GAMA_ALLOW_ADMIN_QTOKEN": "1"}), False, "") is False


def test_query_token_admin_check_raises():
    def boom(t):
        raise RuntimeError
    h = H(_token_admin_ok=boom, os=H(environ={"GAMA_ALLOW_ADMIN_QTOKEN": "1"}))
    assert C("_query_token_allowed")(h, False, "t") is False
