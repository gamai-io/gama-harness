"""Batch 144 group A: wrapper forwarding (static AST) and package behavior with fakes.

No network, DB, mail or destructive operations; temp dirs / fakes only.
"""
import ast
import contextvars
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
HARNESS_SRC = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
HARNESS_TREE = ast.parse(HARNESS_SRC)
NODEF = inspect.Parameter.empty

SPEC = {
    "_model_fallback_state": ("gama_core.llm.model_fallback_state", []),
    "_model_override_set": ("gama_core.llm.model_override_set", [("model", NODEF)]),
    "_model_state": ("gama_core.llm.model_state", []),
    "_no_progress_env_float": ("gama_core.validation.no_progress_env_float", [("name", NODEF), ("default", NODEF)]),
    "_no_progress_env_int": ("gama_core.validation.no_progress_env_int", [("name", NODEF), ("default", NODEF)]),
    "_nt3_code_name_denied": ("gama_core.tools.nt3_code_name_denied", [("name", NODEF)]),
    "_nt6_ics_events": ("gama_core.tools.nt6_ics_events", []),
    "_pdf_num": ("gama_core.media.pdf_num", [("x", NODEF)]),
    "_perf_begin": ("gama_core.runtime.perf_begin", [("sid", "")]),
    "_pgid_register": ("gama_core.runtime.pgid_register", [("pid", NODEF), ("sid", "")]),
    "_ponuda_info_req": ("gama_core.business.ponuda_info_req", [("t", NODEF)]),
    "_profile_machine_requested": ("gama_core.security.profile_machine_requested", [("text", NODEF)]),
    "_profile_norm": ("gama_core.security.profile_norm", [("v", NODEF)]),
    "_query_terms": ("gama_core.text.query_terms", [("q", NODEF)]),
    "_read_has": ("gama_core.validation.read_has", [("sid", NODEF), ("path", NODEF)]),
    "_reg_bbox": ("gama_core.media.reg_bbox", [("t", NODEF)]),
    "_relevant": ("gama_core.text.relevant", [("it", NODEF), ("terms", NODEF)]),
    "_repeat_bypass": ("gama_core.validation.repeat_bypass", [("text", NODEF)]),
    "_review_answer_guard": ("gama_core.validation.review_answer_guard", [("_o", NODEF), ("block", NODEF)]),
    "_review_under_root": ("gama_core.validation.review_under_root", [("p", NODEF)]),
    "_rewind_apply": ("gama_core.storage.rewind_apply", [("sid", NODEF), ("n", 1), ("turn_index", None), ("restore_files", True), ("truncate_history", True)]),
    "_rf_norm_err": ("gama_core.validation.rf_norm_err", [("line", NODEF)]),
    "_rf_take_bad": ("gama_core.validation.rf_take_bad", [("sid", NODEF)]),
    "_rg2_timeout": ("gama_core.tools.rg2_timeout", []),
    "_rid_get": ("gama_core.runtime.rid_get", [("sid", NODEF)]),
    "_running_add": ("gama_core.runtime.running_add", [("sid", NODEF)]),
}
NAMES = sorted(SPEC)

TOP = {n.name: n for n in HARNESS_TREE.body if isinstance(n, ast.FunctionDef)}


def _core(name):
    return getattr(import_module(SPEC[name][0]), name)


def H(**kw):
    return types.SimpleNamespace(**kw)


# ---------------------------------------------------------------- structure
def test_spec_covers_26():
    assert len(SPEC) == 26


@pytest.mark.parametrize("name", NAMES)
def test_package_signature_and_defaults(name):
    _mod, params = SPEC[name]
    sig = list(inspect.signature(_core(name)).parameters.values())
    assert sig[0].name == "harness"
    assert [(p.name, p.default) for p in sig[1:]] == params


@pytest.mark.parametrize("name", NAMES)
def test_wrapper_signature_matches(name):
    a = TOP[name].args
    assert [x.arg for x in a.args] == [p for p, _ in SPEC[name][1]]
    defaults = [ast.literal_eval(d) for d in a.defaults]
    assert defaults == [d for _, d in SPEC[name][1] if d is not NODEF]


@pytest.mark.parametrize("name", NAMES)
def test_wrapper_forwards_harness_module(name):
    _mod, params = SPEC[name]
    fn = TOP[name]
    assert len(fn.body) == 1 and isinstance(fn.body[0], ast.Return)
    call = fn.body[0].value
    assert isinstance(call, ast.Call)
    assert isinstance(call.func, ast.Name) and call.func.id == name + "_core"
    assert ast.unparse(call.args[0]) == "sys.modules[__name__]"
    rest = [ast.unparse(a) for a in call.args[1:]]
    kw = {k.arg: ast.unparse(k.value) for k in call.keywords}
    pnames = [p for p, _ in params]
    for i, r in enumerate(rest):
        assert r == pnames[i]
    for k, v in kw.items():
        assert k == v and k in pnames
    assert len(rest) + len(kw) == len(pnames)


@pytest.mark.parametrize("name", NAMES)
def test_wrapper_import_alias(name):
    mod = SPEC[name][0]
    found = any(
        isinstance(n, ast.ImportFrom) and n.module == mod
        and any(al.name == name and al.asname == name + "_core" for al in n.names)
        for n in ast.walk(HARNESS_TREE)
    )
    assert found


# ---------------------------------------------------------------- llm
def test_model_fallback_state():
    v = contextvars.ContextVar("v", default=None)
    h = H(_MODEL_FALLBACK_V=v)
    f = _core("_model_fallback_state")
    assert f(h) is None
    d = {"a": 1}
    v.set(d)
    r = f(h)
    assert r == d and r is not d
    v.set("notdict")
    assert f(h) is None


def test_model_fallback_state_bad_var_and_missing():
    f = _core("_model_fallback_state")
    assert f(H(_MODEL_FALLBACK_V=object())) is None
    with pytest.raises(AttributeError):
        f(H())


def test_model_override_set():
    v = contextvars.ContextVar("v", default="x")
    h = H(_CUR_MODEL_V=v)
    f = _core("_model_override_set")
    f(h, "  gpt  ")
    assert v.get() == "gpt"
    f(h, "   ")
    assert v.get() is None
    f(h, "a")
    f(h, None)
    assert v.get() is None
    f(h, 5)
    assert v.get() == "5"
    f(H(_CUR_MODEL_V=object()), "m")  # swallowed
    with pytest.raises(AttributeError):
        f(H(), "m")


def test_model_state():
    st = {"actual": "m", "ts": 1.0, "calls": 2}
    h = H(_MODEL_STATE=st, _MODEL_STATE_LOCK=threading.Lock())
    f = _core("_model_state")
    r = f(h)
    assert r == st and r is not st
    assert f(H(_MODEL_STATE=st, _MODEL_STATE_LOCK=object())) == {"actual": "", "ts": 0.0, "calls": 0}
    with pytest.raises(AttributeError):
        f(H(_MODEL_STATE=st))


# ---------------------------------------------------------------- env parsers
def test_env_float(monkeypatch):
    h = H(os=os)
    f = _core("_no_progress_env_float")
    monkeypatch.delenv("B144_F", raising=False)
    assert f(h, "B144_F", 0.5) == 0.5
    monkeypatch.setenv("B144_F", " 0.25 ")
    assert f(h, "B144_F", 0.5) == 0.25
    monkeypatch.setenv("B144_F", "1")
    assert f(h, "B144_F", 0.5) == 1.0
    for bad in ("0", "-0.1", "1.01", "abc", "nan"):
        monkeypatch.setenv("B144_F", bad)
        assert f(h, "B144_F", 0.5) == 0.5
    with pytest.raises(AttributeError):
        f(H(), "x", 1)


def test_env_int(monkeypatch):
    h = H(os=os)
    f = _core("_no_progress_env_int")
    monkeypatch.delenv("B144_I", raising=False)
    assert f(h, "B144_I", 7) == 7
    monkeypatch.setenv("B144_I", " 2 ")
    assert f(h, "B144_I", 7) == 2
    monkeypatch.setenv("B144_I", "50")
    assert f(h, "B144_I", 7) == 50
    for bad in ("1", "0", "-3", "x", "2.5"):
        monkeypatch.setenv("B144_I", bad)
        assert f(h, "B144_I", 7) == 7
    with pytest.raises(AttributeError):
        f(H(), "x", 1)


# ---------------------------------------------------------------- tools
def test_nt3_denied():
    h = H(_NT3_CODE_ALLOW={"read", "both"}, _NT3_CODE_BROAD_DENY={"rm", "both", "send"})
    f = _core("_nt3_code_name_denied")
    assert f(h, "rm") is True
    assert f(h, " send ") is True
    assert f(h, "both") is False
    assert f(h, "read") is False
    assert f(h, "") is False
    assert f(h, None) is False
    assert f(h, "unknown") is False
    with pytest.raises(AttributeError):
        f(H(_NT3_CODE_ALLOW=set()), "x")


def test_nt6_ics_events(tmp_path):
    p = tmp_path / "c.ics"
    p.write_text("DATA", encoding="utf-8")
    seen = []
    h = H(_NT6_CAL=str(p), _nt6_ics_parse=lambda t: seen.append(t) or [{"e": 1}])
    f = _core("_nt6_ics_events")
    assert f(h) == [{"e": 1}]
    assert seen == ["DATA"]
    assert f(H(_NT6_CAL=str(tmp_path / "missing.ics"), _nt6_ics_parse=lambda t: [1])) == []
    assert f(H(_NT6_CAL=str(p), _nt6_ics_parse=lambda t: 1 / 0)) == []
    with pytest.raises(AttributeError):
        f(H(_NT6_CAL=str(p)))


def test_rg2_timeout(monkeypatch):
    h = H(os=os)
    f = _core("_rg2_timeout")
    k = "GAMA_REVIEW_PIPELINE_TIMEOUT"
    monkeypatch.delenv(k, raising=False)
    assert f(h) == 120
    for val, exp in (("5", 10), ("10", 10), ("200", 200), ("999", 300), ("abc", 120), ("", 120), ("-4", 10)):
        monkeypatch.setenv(k, val)
        assert f(h) == exp
    with pytest.raises(AttributeError):
        f(H())


# ---------------------------------------------------------------- media
def test_pdf_num():
    f = _core("_pdf_num")
    assert f(None, 1234567.891) == "1.234.567,89"
    assert f(None, 0) == "0,00"
    assert f(None, "12.5") == "12,50"
    assert f(None, -1000) == "-1.000,00"
    assert f(None, "abc") == "abc"
    assert f(None, None) == "None"


def test_reg_bbox():
    f = _core("_reg_bbox")
    assert f(None, '{"a":1}') is True
    assert f(None, "  [1,2]") is True
    assert f(None, "has BBox here") is True
    assert f(None, 'x "x": 1 "y": 2') is True
    assert f(None, '"x": 1 only') is False
    assert f(None, "plain") is False
    assert f(None, None) is False
    assert f(None, "") is False


# ---------------------------------------------------------------- runtime
def test_perf_begin():
    tls = threading.local()
    h = H(_PERF_TLS=tls, time=types.SimpleNamespace(time=lambda: 42.0))
    f = _core("_perf_begin")
    f(h)
    assert tls.t0 == 42.0 and tls.sid == ""
    f(h, sid="abc")
    assert tls.sid == "abc"
    f(h, None)
    assert tls.sid == ""
    with pytest.raises(AttributeError):
        f(H(_PERF_TLS=tls))
    f(H(_PERF_TLS=object(), time=time))  # swallowed


def test_pgid_register():
    d = {}
    h = H(_ACTIVE_PGIDS=d, _ACTIVE_PGIDS_LOCK=threading.Lock())
    f = _core("_pgid_register")
    f(h, 10)
    f(h, "11", sid="s")
    f(h, 12, "s")
    f(h, "bad", "s")  # swallowed
    assert d == {"": {10}, "s": {11, 12}}
    with pytest.raises(AttributeError):
        f(H(_ACTIVE_PGIDS=d), 1)


def test_rid_get():
    h = H(_RID_BY_SID={"s": "r1", "x" * 80: "long"}, _RID_LOCK=threading.Lock())
    f = _core("_rid_get")
    assert f(h, "s") == "r1"
    assert f(h, "none") == ""
    assert f(h, None) == ""
    assert f(h, "x" * 200) == "long"
    assert f(H(_RID_BY_SID={}, _RID_LOCK=object()), "s") == ""
    with pytest.raises(AttributeError):
        f(H(_RID_BY_SID={}), "s")


def test_running_add():
    s = set()
    h = H(_RUNNING_LOCK=threading.Lock(), _RUNNING_SIDS=s)
    f = _core("_running_add")
    assert f(h, "a") is None
    f(h, None)
    f(h, 5)
    assert s == {"a", "", "5"}
    assert f(H(_RUNNING_LOCK=object(), _RUNNING_SIDS=s), "z") is None
    assert "z" not in s
    with pytest.raises(AttributeError):
        f(H(_RUNNING_LOCK=threading.Lock()), "a")


# ---------------------------------------------------------------- business / security / text
@pytest.mark.parametrize("t,exp", [
    ("Koji je broj ponude?", True),
    ("zadnja ponuda", True),
    ("daj mi sve ponude", True),
    ("Prikazi zadnju ponudu", True),
    ("sadrzaj ponude", True),
    ("hello world", False),
    ("", False),
    (None, False),
])
def test_ponuda_info_req(t, exp):
    assert _core("_ponuda_info_req")(H(_re=re), t) is exp


def test_ponuda_info_req_errors():
    f = _core("_ponuda_info_req")
    assert f(H(_re=object()), "zadnja ponuda") is False
    with pytest.raises(AttributeError):
        f(H(), "x")


def test_profile_machine_requested():
    h = H(_PROF_MACHINE_RE=r"\b(swarm|dag|fleet)\b", _re=re)
    f = _core("_profile_machine_requested")
    assert f(h, "Use the SWARM now") is True
    assert f(h, "nothing") is False
    assert f(h, None) is False
    assert f(H(_PROF_MACHINE_RE="(", _re=re), "x") is False
    with pytest.raises(AttributeError):
        f(H(_re=re), "x")


def test_profile_norm():
    h = H(_PROFILE_VALID={"external", "machine"})
    f = _core("_profile_norm")
    assert f(h, " MACHINE ") == "machine"
    assert f(h, "external") == "external"
    assert f(h, "other") == ""
    assert f(h, None) == ""
    assert f(h, "") == ""

    class Bad:
        def __str__(self):
            raise ValueError

    assert f(h, Bad()) == ""
    with pytest.raises(AttributeError):
        f(H(), "x")


def test_query_terms():
    h = H(_re=re)
    f = _core("_query_terms")
    assert f(h, "The quick brown fox") == ["quick", "brown", "fox"]
    assert f(h, "šta je čačak") == ["čačak"]
    assert f(h, "ab cd") == []
    assert f(h, None) == []
    assert len(f(h, " ".join("word%d" % i for i in range(20)))) == 8
    assert f(H(_re=object()), "abc") == []
    with pytest.raises(AttributeError):
        f(H(), "x")


def test_relevant():
    f = _core("_relevant")
    it = {"title": "Python Docs", "url": "http://X.org", "snippet": None}
    assert f(None, it, []) is True
    assert f(None, it, None) is True
    assert f(None, it, ["python"]) is True
    assert f(None, it, ["x.org"]) is True
    assert f(None, it, ["tiktok"]) is False
    assert f(None, {}, ["a"]) is False


# ---------------------------------------------------------------- validation
def test_read_has(tmp_path):
    p = tmp_path / "f.txt"
    files = {"s": {os.path.abspath(str(p))}}
    h = H(_READ_FILES=files, _READ_FILES_LOCK=threading.Lock(), os=os)
    f = _core("_read_has")
    assert f(h, "s", p) is True
    assert f(h, "s", str(tmp_path / "other")) is False
    assert f(h, "t", p) is False
    assert f(h, None, p) is False
    assert f(H(_READ_FILES=files, _READ_FILES_LOCK=object(), os=os), "s", p) is False
    with pytest.raises(AttributeError):
        f(H(_READ_FILES=files, _READ_FILES_LOCK=threading.Lock()), "s", p)


def test_repeat_bypass():
    h = H(_REPEAT_BYPASS=re.compile(r"ponovo", re.I))
    f = _core("_repeat_bypass")
    assert f(h, "Uradi PONOVO") is True
    assert f(h, "ok") is False
    assert f(h, None) is False
    assert f(H(_REPEAT_BYPASS=object()), "x") is False
    with pytest.raises(AttributeError):
        f(H(), "x")


def test_review_answer_guard():
    h = H(_re=re)
    f = _core("_review_answer_guard")
    blk = "stavka nije provjereno"
    assert f(h, "PASS", blk) == ""
    assert f(h, "Sve je u redu", blk) == ""
    assert f(h, "nema problema", blk) == ""
    assert f(h, "Clean build", blk) == ""
    assert f(h, "nema gresaka", blk) == ""
    assert f(h, "PASS", "verified") == "PASS"
    assert f(h, "needs work", blk) == "needs work"
    assert f(h, "PASS", None) == "PASS"
    assert f(h, "compass", blk) == "compass"
    with pytest.raises(AttributeError):
        f(H(), "x", blk)


def test_review_under_root(tmp_path):
    root = os.path.realpath(str(tmp_path / "root"))
    os.makedirs(root)
    h = H(_REVIEW_ROOTS=[root], os=os)
    f = _core("_review_under_root")
    assert f(h, root) is True
    assert f(h, os.path.join(root, "a", "b.py")) is True
    assert f(h, root + "_evil/x") is False
    assert f(h, str(tmp_path)) is False
    assert f(h, os.path.join(root, "..", "x")) is False
    link = tmp_path / "lnk"
    os.symlink(str(tmp_path), str(link))
    assert f(h, str(link)) is False
    assert f(H(_REVIEW_ROOTS=[], os=os), root) is False
    assert f(h, None) is False  # realpath(None) raises -> False
    with pytest.raises(AttributeError):
        f(H(os=os), "x")


def test_rewind_apply_forwards_and_locks():
    calls = []
    locks = []

    class Ctx:
        def __init__(self, s):
            self.s = s

        def __enter__(self):
            locks.append(("enter", self.s))

        def __exit__(self, *a):
            locks.append(("exit", self.s))

    def unl(sid, n=1, turn_index=None, restore_files=True, truncate_history=True):
        calls.append((sid, n, turn_index, restore_files, truncate_history))
        return {"ok": True}

    h = H(_rewind_apply_unlocked=unl, _rewind_sid_lock=Ctx)
    f = _core("_rewind_apply")
    assert f(h, "s") == {"ok": True}
    assert f(h, "s2", n=3, turn_index=4, restore_files=False, truncate_history=False) == {"ok": True}
    assert f(h, None) == {"ok": True}
    assert calls == [("s", 1, None, True, True), ("s2", 3, 4, False, False), (None, 1, None, True, True)]
    assert locks[0] == ("enter", "s") and locks[1] == ("exit", "s")
    assert locks[-2] == ("enter", "default")
    with pytest.raises(AttributeError):
        f(H(_rewind_apply_unlocked=unl), "s")
    locks.clear()
    h2 = H(_rewind_apply_unlocked=lambda *a, **k: 1 / 0, _rewind_sid_lock=Ctx)
    with pytest.raises(ZeroDivisionError):
        f(h2, "e")
    assert locks[-1] == ("exit", "e")


def test_rf_norm_err():
    h = H(_re=re)
    f = _core("_rf_norm_err")
    assert f(h, "/a/b.py:12:3: E501 bad") == "E501 bad"
    assert f(h, "a.py:12: msg") == "msg"
    assert f(h, "  plain message  ") == "plain message"
    assert f(h, None) == ""
    assert len(f(h, "x" * 500)) == 180
    with pytest.raises(AttributeError):
        f(H(), "x")


def test_rf_take_bad():
    d = {"s": "bad text"}
    h = H(_RF_FINAL_BAD=d, _RF_FINAL_LOCK=threading.Lock())
    f = _core("_rf_take_bad")
    assert f(h, "s") == "bad text"
    assert f(h, "s") == ""
    assert "s" not in d
    assert f(h, None) == ""
    assert f(H(_RF_FINAL_BAD=d, _RF_FINAL_LOCK=object()), "s") == ""
    with pytest.raises(AttributeError):
        f(H(_RF_FINAL_BAD=d), "s")
