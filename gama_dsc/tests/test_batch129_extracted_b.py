"""Batch 129 group B: extracted helper functions (fakes/temp only)."""
import contextvars
import importlib
import inspect
import json
import os
import queue
import re
import sys
import threading
import types

import pytest

H = None


def _harness():
    global H
    if H is None:
        try:
            import gama_harness as m
            H = m
        except BaseException as e:  # pragma: no cover
            pytest.skip("gama_harness import failed: %r" % (e,))
    return H


SPECS = [
    ("_fleet_warm", "gama_core.integrations.fleet_warm", "_fleet_warm_core", ()),
    ("_agents_pending_approvals", "gama_core.runtime.agents_pending_approvals", "_agents_pending_approvals_core", ()),
    ("_lsp_live", "gama_core.tools.lsp_live", "_lsp_live_core", ({"a": 1},)),
    ("_maybe_sql_refusal_fix", "gama_core.validation.maybe_sql_refusal_fix", "_maybe_sql_refusal_fix_core", ("t", {})),
    ("_sql_evidence", "gama_core.validation.sql_evidence", "_sql_evidence_core", ("d", "q", 1, 2)),
    ("_ref_value_from", "gama_core.memory.ref_value_from", "_ref_value_from_core", ("x",)),
    ("_prior_task_exists", "gama_core.sessions.prior_task_exists", "_prior_task_exists_core", ("s",)),
    ("_sister_remote_map", "gama_core.integrations.sister_remote_map", "_sister_remote_map_core", ()),
    ("_artifact_note", "gama_core.text.artifact_note", "_artifact_note_core", ("/p",)),
    ("_cur_sid_any", "gama_core.runtime.cur_sid_any", "_cur_sid_any_core", ()),
    ("_looks_bench_sid", "gama_core.runtime.looks_bench_sid", "_looks_bench_sid_core", ("s",)),
    ("_update_apply_async", "gama_core.runtime.update_apply_async", "_update_apply_async_core", ()),
    ("_rewind_load", "gama_core.storage.rewind_load", "_rewind_load_core", ("s",)),
    ("_compact_heur_summary", "gama_core.runtime.compact_heur_summary", "_compact_heur_summary_core", (["a"],)),
    ("_tail_worker", "gama_core.runtime.tail_worker", "_tail_worker_core", ()),
]


def _fake(**kw):
    return types.SimpleNamespace(**kw)


# ---------- wrapper forwarding / signatures ----------
@pytest.mark.parametrize("name,mod,core,args", SPECS)
def test_core_signature_and_module(name, mod, core, args):
    m = importlib.import_module(mod)
    fn = getattr(m, name)
    params = list(inspect.signature(fn).parameters)
    assert params[0] == "harness"
    assert len(params) >= 1 + len(args)


@pytest.mark.parametrize("name,mod,core,args", SPECS)
def test_wrapper_forwards_harness_module(name, mod, core, args, monkeypatch):
    h = _harness()
    if getattr(getattr(h, name), "__name__", "") in ("<lambda>", "_pub_none"):
        pytest.skip("%s gated under external profile" % name)
    rec = {}

    def spy(harness, *a, **k):
        rec["h"] = harness
        rec["a"] = a
        rec["k"] = k
        return "SENT"
    monkeypatch.setattr(h, core, spy)
    assert getattr(h, name)(*args) == "SENT"
    assert rec["h"] is sys.modules[h.__name__]
    assert rec["a"] == args or len(rec["k"]) > 0


def test_wrapper_defaults_preserved():
    h = _harness()
    assert inspect.signature(h._artifact_note).parameters["tool"].default == ""
    assert inspect.signature(h._looks_bench_sid).parameters["title"].default == ""
    assert inspect.signature(h._artifact_note).parameters["path"].default is inspect.Parameter.empty


def test_wrapper_default_forwarded(monkeypatch):
    h = _harness()
    seen = {}
    monkeypatch.setattr(h, "_artifact_note_core", lambda hh, p, tool=None: seen.update(t=tool))
    h._artifact_note("/x")
    assert seen["t"] == ""
    monkeypatch.setattr(h, "_looks_bench_sid_core", lambda hh, s, title=None: seen.update(ti=title))
    h._looks_bench_sid("a")
    assert seen["ti"] == ""


from gama_core.integrations.fleet_warm import _fleet_warm
from gama_core.runtime.agents_pending_approvals import _agents_pending_approvals
from gama_core.tools.lsp_live import _lsp_live
from gama_core.validation.maybe_sql_refusal_fix import _maybe_sql_refusal_fix
from gama_core.validation.sql_evidence import _sql_evidence
from gama_core.memory.ref_value_from import _ref_value_from
from gama_core.sessions.prior_task_exists import _prior_task_exists
from gama_core.integrations.sister_remote_map import _sister_remote_map
from gama_core.text.artifact_note import _artifact_note
from gama_core.runtime.cur_sid_any import _cur_sid_any
from gama_core.runtime.looks_bench_sid import _looks_bench_sid
from gama_core.runtime.update_apply_async import _update_apply_async
from gama_core.storage.rewind_load import _rewind_load
from gama_core.runtime.compact_heur_summary import _compact_heur_summary
from gama_core.runtime.tail_worker import _tail_worker


class _T:
    def __init__(self):
        self.t = 0.0

    def time(self):
        self.t += 1.0
        return self.t


def _raise(exc=RuntimeError):
    raise exc()


# ---------- _fleet_warm ----------
def test_fleet_warm_success_and_log():
    logs = []
    h = _fake(_fleet_grid_data=lambda: {"online": 3, "total": 5}, log=lambda *a: logs.append(a), time=_T())
    assert _fleet_warm(h) == {"online": 3, "total": 5}
    assert "online=3/5" in logs[0][0]


def test_fleet_warm_error_returns_none_logs_error():
    logs = []

    def boom():
        raise RuntimeError("x" * 500)
    h = _fake(_fleet_grid_data=boom, log=lambda *a: logs.append(a), time=_T())
    assert _fleet_warm(h) is None
    assert logs[0][1] == "error" and len(logs[0][0]) < 200


def test_fleet_warm_log_failure_swallowed():
    def badlog(*a):
        raise ValueError
    h = _fake(_fleet_grid_data=lambda: None, log=badlog, time=_T())
    assert _fleet_warm(h) is None
    h2 = _fake(_fleet_grid_data=lambda: _raise(KeyError), log=badlog, time=_T())
    assert _fleet_warm(h2) is None


def test_fleet_warm_bad_harness():
    with pytest.raises(AttributeError):
        _fleet_warm(_fake(log=print, time=_T()))


# ---------- pending approvals ----------
def test_pending_approvals_counts():
    items = {
        "a": {"sid": "s1", "expires": 200},
        "b": {"sid": "s1", "expires": 200},
        "c": {"expires": 200},
        "d": {"sid": "s2", "expires": 200, "used": True},
        "e": {"sid": "s2", "expires": 200, "approved": 1},
        "f": {"sid": "s3", "expires": 100},  # boundary: expires == int(now)
        "g": "notdict",
        "h": {"sid": "s4"},
    }
    h = _fake(_approvals_read=lambda: {"items": items}, time=types.SimpleNamespace(time=lambda: 100.9))
    assert _agents_pending_approvals(h) == {"s1": 2, "default": 1}


def test_pending_approvals_errors_and_empty():
    t = types.SimpleNamespace(time=lambda: 1)
    assert _agents_pending_approvals(_fake(_approvals_read=lambda: _raise(OSError), time=t)) == {}
    assert _agents_pending_approvals(_fake(_approvals_read=lambda: {}, time=t)) == {}
    assert _agents_pending_approvals(_fake(_approvals_read=lambda: {"items": None}, time=t)) == {}
    with pytest.raises(AttributeError):
        _agents_pending_approvals(_fake(time=t))


# ---------- lsp_live ----------
@pytest.fixture
def fake_ll(monkeypatch):
    m = types.ModuleType("gama_lsp_live")
    m.diagnostics = lambda p: {"op": "diag", "p": p}
    m.symbols = lambda p: {"op": "sym", "p": p}
    m.references = lambda p, s: {"op": "ref", "p": p, "s": s}
    m.hover = lambda p, l: {"op": "hover", "p": p, "l": l}
    monkeypatch.setitem(sys.modules, "gama_lsp_live", m)
    return m


def test_lsp_live_actions(fake_ll):
    assert _lsp_live(None, None) == {"op": "diag", "p": ""}
    assert _lsp_live(None, {"action": "DIAG", "path": "a"}) == {"op": "diag", "p": "a"}
    assert _lsp_live(None, {"action": "symbols", "path": "a"})["op"] == "sym"
    assert _lsp_live(None, {"action": "refs", "path": "a", "symbol": "f"}) == {"op": "ref", "p": "a", "s": "f"}
    assert _lsp_live(None, {"action": "references", "path": "a"})["s"] == ""
    assert _lsp_live(None, {"action": "hover", "path": "a"})["l"] == 1
    assert _lsp_live(None, {"action": "hover", "line": "7"})["l"] == 7


def test_lsp_live_errors(fake_ll):
    r = _lsp_live(None, {"action": "zzz"})
    assert r["ok"] is False and "unknown action: zzz" in r["err"]
    r = _lsp_live(None, {"action": "hover", "line": "abc"})
    assert r["ok"] is False and r["err"].startswith("lsp_live:")


def test_lsp_live_import_failure(monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_lsp_live", None)
    r = _lsp_live(None, {})
    assert r["ok"] is False and r["err"].startswith("lsp_live:")


def test_lsp_live_long_error_truncated(monkeypatch):
    m = types.ModuleType("gama_lsp_live")

    def d(p):
        raise RuntimeError("e" * 1000)
    m.diagnostics = d
    monkeypatch.setitem(sys.modules, "gama_lsp_live", m)
    assert len(_lsp_live(None, {})["err"]) <= 200 + len("lsp_live: ")


# ---------- sql refusal fix ----------
def _sqlh(signal=True):
    return _fake(_chat_sql_data_signal=lambda t: signal, _re=re)


def test_sql_refusal_fix_rewrites():
    out = {"say": "Ne znam odgovor", "ok": True}
    r = _maybe_sql_refusal_fix(_sqlh(), "q", out)
    assert r is out and r["ok"] is False and r["verified"] is False and r["err"] == "sql_not_executed"
    assert r["say"].startswith("Ne mogu iz baze")


def test_sql_refusal_fix_passthrough():
    o = {"say": "Ne znam", "evidence_sources": [1]}
    assert _maybe_sql_refusal_fix(_sqlh(), "q", o)["say"] == "Ne znam"
    o = {"say": "ima 5 redaka"}
    assert _maybe_sql_refusal_fix(_sqlh(), "q", o) == {"say": "ima 5 redaka"}
    o = {"say": "ne znam"}
    assert _maybe_sql_refusal_fix(_sqlh(False), "q", o) == {"say": "ne znam"}
    assert _maybe_sql_refusal_fix(_sqlh(), "q", "str") == "str"
    assert _maybe_sql_refusal_fix(_sqlh(), "q", None) is None
    assert _maybe_sql_refusal_fix(_sqlh(), "q", {"say": "neznam"}) == {"say": "neznam"}


def test_sql_refusal_fix_variants_and_errors():
    for s in ["nemam pristup bazi", "Ne mogu dati pouzdan odgovor", "nemam izvršen upit", "nemam izvrsen upit"]:
        assert _maybe_sql_refusal_fix(_sqlh(), "q", {"say": s})["err"] == "sql_not_executed"
    o = {"say": "ne znam"}
    h = _fake(_chat_sql_data_signal=lambda t: _raise(), _re=re)
    assert _maybe_sql_refusal_fix(h, "q", o) is o
    with pytest.raises(AttributeError):
        _maybe_sql_refusal_fix(_fake(_re=re), "q", {})


# ---------- sql evidence ----------
def test_sql_evidence_record_and_tls():
    tls = threading.local()
    tls.src = []
    h = _fake(_EVID_TLS=tls)
    r = _sql_evidence(h, None, None, None, None)
    assert r == {"type": "sql", "db": "appdb", "query": "", "rows": 0, "ms": 0}
    assert tls.src == [r]
    r2 = _sql_evidence(h, "db", "q" * 2000, "5", 3.7)
    assert len(r2["query"]) == 1000 and r2["rows"] == 5 and r2["ms"] == 3


def test_sql_evidence_cap_32_and_no_src():
    tls = threading.local()
    tls.src = []
    h = _fake(_EVID_TLS=tls)
    for i in range(40):
        _sql_evidence(h, "d", "q%d" % i, i, 0)
    assert len(tls.src) == 32 and tls.src[-1]["query"] == "q39" and tls.src[0]["query"] == "q8"
    assert _sql_evidence(_fake(_EVID_TLS=threading.local()), "d", "q", 1, 1)["rows"] == 1


def test_sql_evidence_bad_values_and_harness():
    h = _fake(_EVID_TLS=threading.local())
    with pytest.raises(ValueError):  # fallback path int() raises too
        _sql_evidence(h, "d", "q", "abc", 0)
    with pytest.raises(AttributeError):
        _sql_evidence(_fake(), "d", "q", 1, 1)


# ---------- ref value ----------
_RE = re.compile(r"(?i)\bref(?:erentni)?\s+(?:is\s+)?(\S+)")


def _refh(bad=("echo",)):
    return _fake(_REF_ASSIGN_RE=_RE, _REF_BAD_VALS=set(bad), _re=re)


def test_ref_value_from_basic():
    assert _ref_value_from(_refh(), "that it is ref TEST-9.") == "TEST-9"
    assert _ref_value_from(_refh(), "ref `AB12`,") == "AB12"


def test_ref_value_from_skips_bad_and_nodigit():
    assert _ref_value_from(_refh(), "ref echo ref nodigit") is None
    assert _ref_value_from(_refh(("echo1",)), "ref ECHO1 ref X2") == "X2"
    assert _ref_value_from(_refh(), "ref ... ref A1") == "A1"


def test_ref_value_from_empty_and_errors():
    assert _ref_value_from(_refh(), None) is None
    assert _ref_value_from(_refh(), "") is None
    bad = _fake(_REF_ASSIGN_RE=None, _REF_BAD_VALS=set(), _re=re)
    assert _ref_value_from(bad, "ref A1") is None
    with pytest.raises(AttributeError):
        _ref_value_from(_fake(_re=re), "x")


# ---------- prior task ----------
def _ptk(msgs, chat_only=lambda t: False, diag=lambda t: False):
    return _fake(_HAJDE_RE=re.compile(r"(?i)hajde"), _RESUME_RE=re.compile(r"(?i)nastavi"),
                 _chat_only=chat_only, _diag_phrase=diag, _sess_deque=lambda sid: msgs)


def test_prior_task_true_and_false():
    assert _prior_task_exists(_ptk([{"role": "user", "content": "napravi X"}]), "s") is True
    assert _prior_task_exists(_ptk([]), "s") is False
    msgs = [{"role": "assistant", "content": "napravi X"}, "junk", {"role": "user", "content": "  "},
            {"role": "user", "content": "nastavi"}, {"role": "user", "content": "hajde"},
            {"role": "user", "content": "diag"}, {"role": "user", "content": "hi"}]
    h = _ptk(msgs, chat_only=lambda t: t == "hi", diag=lambda t: t == "diag")
    assert _prior_task_exists(h, "s") is False


def test_prior_task_chat_only_exception_counts_as_task():
    assert _prior_task_exists(_ptk([{"role": "user", "content": "x"}], chat_only=lambda t: _raise()), "s") is True


def test_prior_task_deque_error_and_bad_harness():
    h = _ptk([])
    h._sess_deque = lambda sid: _raise(KeyError)
    assert _prior_task_exists(h, "s") is False
    with pytest.raises(AttributeError):
        _prior_task_exists(_fake(), "s")


# ---------- sister remote ----------
def _osh(val):
    env = {} if val is None else {"GAMA_SISTER_REMOTE": val}
    return _fake(os=_fake(environ=env))


def test_sister_remote_parsing():
    assert _sister_remote_map(_osh(None)) == {}
    assert _sister_remote_map(_osh("  ")) == {}
    r = _sister_remote_map(_osh("Claude=http://h:7125|TOK, codex = http://x:1 ,bad,=u|t,,n="))
    assert r["claude"] == ("http://h:7125", "TOK")
    assert r["codex"] == ("http://x:1", "")
    assert r[""] == ("u", "t") and r["n"] == ("", "")
    assert "bad" not in r


def test_sister_remote_token_with_pipe_and_errors():
    assert _sister_remote_map(_osh("a=u|t|x"))["a"] == ("u", "t|x")
    assert _sister_remote_map(_fake(os=_fake(environ=None))) == {}
    with pytest.raises(AttributeError):
        _sister_remote_map(_fake())


# ---------- artifact note ----------
def _arth(sid="s1", cap=2):
    return _fake(_SESS_ARTIFACTS={}, _SESS_ARTIFACTS_LOCK=threading.Lock(), _SESS_ARTIFACT_CAP=cap,
                 _cur_sid_now=lambda: sid, _sha256_file=lambda p: "sha:" + p[-3:],
                 os=os, time=types.SimpleNamespace(time=lambda: 42.0))


def test_artifact_note_records(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("hello")
    h = _arth()
    r = _artifact_note(h, str(f), "writer")
    assert r["size"] == 5 and r["tool"] == "writer" and r["ts"] == 42.0
    assert r["path"] == os.path.realpath(str(f)) and r["sha256"].startswith("sha:")
    assert h._SESS_ARTIFACTS["s1"] == [r]
    r2 = _artifact_note(h, str(f))
    assert r2["tool"] == "" and h._SESS_ARTIFACTS["s1"] == [r2]  # dedupe by path


def test_artifact_note_cap_no_sid_missing(tmp_path):
    h = _arth(cap=2)
    for n in "abc":
        p = tmp_path / n
        p.write_text(n)
        _artifact_note(h, str(p))
    assert [x["path"][-1] for x in h._SESS_ARTIFACTS["s1"]] == ["b", "c"]
    h2 = _arth(sid="")
    assert _artifact_note(h2, str(tmp_path / "a"))["size"] == 1
    assert h2._SESS_ARTIFACTS == {}
    assert _artifact_note(h, str(tmp_path / "nope")) is None
    assert _artifact_note(h, str(tmp_path)) is None  # directory


def test_artifact_note_bad_harness():
    with pytest.raises(AttributeError):
        _artifact_note(_fake(), "/x")


# ---------- cur sid ----------
def test_cur_sid_any_precedence():
    cv = contextvars.ContextVar("v129b", default="")
    tl = threading.local()
    h = _fake(_CUR_SID=tl, _CUR_SID_V=cv)
    assert _cur_sid_any(h) == ""
    tl.v = "thread"
    assert _cur_sid_any(h) == "thread"
    cv.set("ctx")
    assert _cur_sid_any(h) == "ctx"
    cv.set(123)
    assert _cur_sid_any(h) == "123"


def test_cur_sid_any_errors():
    class Bad:
        def get(self):
            raise RuntimeError
    tl = threading.local()
    tl.v = "t"
    assert _cur_sid_any(_fake(_CUR_SID=tl, _CUR_SID_V=Bad())) == "t"
    assert _cur_sid_any(_fake(_CUR_SID=None, _CUR_SID_V=Bad())) == ""
    with pytest.raises(AttributeError):
        _cur_sid_any(_fake(_CUR_SID=tl))


# ---------- bench sid ----------
@pytest.mark.parametrize("sid", ["pg-1", "SWE_x", "t12-a", "soak3-z", "ui-stream-q", "bench_1", "lspfast2-a", "avtest-1"])
def test_bench_sid_prefixes(sid):
    assert _looks_bench_sid(_fake(_re=re), sid) is True


@pytest.mark.parametrize("sid", ["", None, "pg", "pgx-1", "user-1", "abc-pg-1", "t-1", "real"])
def test_bench_sid_negative(sid):
    assert _looks_bench_sid(_fake(_re=re), sid) is False


def test_bench_sid_titles_and_errors():
    h = _fake(_re=re)
    assert _looks_bench_sid(h, "x", "/tmp/foo") is True
    assert _looks_bench_sid(h, "x", "U folderu /tmp/a") is True
    assert _looks_bench_sid(h, "x", "Hello /tmp/") is False
    assert _looks_bench_sid(h, "x", None) is False
    assert _looks_bench_sid(_fake(_re=_fake(match=lambda *a: 1 / 0)), "x") is False
    with pytest.raises(AttributeError):
        _looks_bench_sid(_fake(), "x")


# ---------- update apply ----------
class _FakeThread:
    started = []

    def __init__(self, target=None, name=None, daemon=None):
        self.target, self.name, self.daemon = target, name, daemon

    def start(self):
        _FakeThread.started.append(self)


def _upd(frozen=True, job=None, now=1000.0):
    _FakeThread.started = []
    return _fake(_UPDATE_JOB={} if job is None else job, _UPDATE_JOB_LOCK=threading.Lock(),
                 _update_worker=lambda: None, _version=lambda: "1.2.3",
                 sys=_fake(frozen=True) if frozen else _fake(),
                 threading=_fake(Thread=_FakeThread), time=_fake(time=lambda: now))


def test_update_not_frozen():
    r = _update_apply_async(_upd(frozen=False))
    assert r["ok"] is False and "pip install" in r["err"]
    assert _FakeThread.started == []


def test_update_starts_worker():
    h = _upd()
    r = _update_apply_async(h)
    assert r == {"ok": True, "started": True, "state": "checking", "msg": "Starting update...", "current": "1.2.3"}
    assert h._UPDATE_JOB["state"] == "checking" and h._UPDATE_JOB["from"] == "1.2.3" and h._UPDATE_JOB["percent"] == 1
    t = _FakeThread.started[0]
    assert t.name == "gamacode-update" and t.daemon is True and t.target is h._update_worker


def test_update_running_boundary():
    h = _upd(job={"state": "downloading", "ts": 500.0, "percent": 3})
    r = _update_apply_async(h)  # 500s < 600 -> running
    assert r["running"] is True and r["started"] is False and "ts" not in r and r["percent"] == 3
    assert _FakeThread.started == []
    assert _update_apply_async(_upd(job={"state": "downloading", "ts": 400.0}))["started"] is True  # 600s: stale
    assert _update_apply_async(_upd(job={"state": "done", "ts": 999.0}))["started"] is True


def test_update_error_and_bad_harness():
    h = _upd()
    h._version = lambda: 1 / 0
    r = _update_apply_async(h)
    assert r["ok"] is False and r["err"].startswith("update apply error")
    with pytest.raises(AttributeError):
        _update_apply_async(_fake())


# ---------- rewind load ----------
def test_rewind_load(tmp_path):
    p = tmp_path / "r.jsonl"
    p.write_text('{"a":1}\n\nnot json\n[1,2]\n{"b":2}\n', encoding="utf-8")
    h = _fake(_rewind_path=lambda sid: str(p), json=json)
    assert _rewind_load(h, "s") == [{"a": 1}, {"b": 2}]


def test_rewind_load_missing_and_bad(tmp_path):
    assert _rewind_load(_fake(_rewind_path=lambda sid: str(tmp_path / "none"), json=json), "s") == []
    assert _rewind_load(_fake(_rewind_path=lambda sid: 1 / 0, json=json), "s") == []
    p = tmp_path / "b"
    p.write_bytes(b'{"a":"\xff"}\n')
    assert _rewind_load(_fake(_rewind_path=lambda s: str(p), json=json), "s") == [{"a": "�"}]
    with pytest.raises(AttributeError):
        _rewind_load(_fake(json=json), "s")


# ---------- compact heur ----------
def test_compact_heur_full():
    blob = ["user: prvi cilj", "assistant: a1", "user: drugi /a/b/c.py", "assistant: zadnji", "system: dalje"]
    lines = _compact_heur_summary(_fake(_re=re), blob).split("\n")
    assert lines[0] == "Cilj: prvi cilj"
    assert lines[1] == "Stanje: zadnji"
    assert lines[2] == "Odluke: prvi cilj; drugi /a/b/c.py"
    assert lines[3] == "Datoteke: /a/b/c.py"
    assert lines[4] == "Sljedece: dalje"


def test_compact_heur_empty_and_truncation():
    out = _compact_heur_summary(_fake(_re=re), [])
    assert "Cilj: (nije naveden)" in out and "Stanje: (nema odgovora)" in out
    assert "Odluke: -" in out and "Datoteke: -" in out and "Sljedece: nastaviti po zadnjem zahtjevu" in out
    out = _compact_heur_summary(_fake(_re=re), ["user: " + "x" * 1000])
    assert len(out.split("\n")[0]) == len("Cilj: ") + 300
    blob = ["user: " + " ".join("/q/w/f%d.py" % i for i in range(30))]
    assert len(_compact_heur_summary(_fake(_re=re), blob).split("\n")[3].split(", ")) == 12


def test_compact_heur_errors():
    with pytest.raises(AttributeError):
        _compact_heur_summary(_fake(), ["user: a"])
    with pytest.raises(AttributeError):
        _compact_heur_summary(_fake(_re=re), [1])  # int has no startswith


# ---------- tail worker ----------
class _Stop(BaseException):
    pass


def test_tail_worker_processes_and_counts():
    q = queue.Queue()
    stats = {"done": 0, "err": 0}
    logs = []
    calls = []
    q.put(("s", "ok", lambda: calls.append(1)))
    q.put(("s2", "bad", lambda: 1 / 0))
    q.put(("s3", "stop", lambda: _raise(_Stop)))
    h = _fake(_TAIL_Q=q, _TAIL_STATS=stats, log=lambda *a: logs.append(a))
    with pytest.raises(_Stop):
        _tail_worker(h)
    assert calls == [1] and stats == {"done": 1, "err": 1}
    assert "TAIL_ASYNC err sid=s2 op=bad" in logs[0][0] and logs[0][1] == "warn"
    assert q.unfinished_tasks == 0


def test_tail_worker_log_failure_and_bad_harness():
    q = queue.Queue()
    stats = {"done": 0, "err": 0}
    q.put(("s", "bad", lambda: 1 / 0))
    q.put(("s", "stop", lambda: _raise(_Stop)))

    def badlog(*a):
        raise RuntimeError
    with pytest.raises(_Stop):
        _tail_worker(_fake(_TAIL_Q=q, _TAIL_STATS=stats, log=badlog))
    assert stats["err"] == 1
    with pytest.raises(AttributeError):
        _tail_worker(_fake(_TAIL_Q=q))
