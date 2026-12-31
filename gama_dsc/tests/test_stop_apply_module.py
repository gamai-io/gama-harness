"""Offline characterization tests for gama_stop_apply.stop_apply and harness wrapper g.stop_apply."""
import os
import threading
import time as _time
import types

import gama_harness as g
import gama_stop_apply as gsa


def _ns(tmp_path, **kw):
    log = []
    stop_dir = tmp_path / "stops"
    stop_dir.mkdir(exist_ok=True)

    def _rec(name, ret=None):
        def f(*a, **k):
            log.append((name, a, k))
            return ret
        return f

    def _stop_file(sid):
        log.append(("_stop_file", (sid,), {}))
        return str(stop_dir / ("STOP_%s" % sid))

    def _stop_client_file(tok):
        log.append(("_stop_client_file", (tok,), {}))
        return str(stop_dir / ("CLIENT_%s" % tok)) if tok else ""

    ns = types.SimpleNamespace(
        STOP_PATH=str(tmp_path / "STOP_GLOBAL"),
        _ACTIVE_SUBS=kw.pop("subs", {}),
        _ACTIVE_SUBS_LOCK=threading.Lock(),
        _OC_ACTIVE_SID=kw.pop("oc_sid", [""]),
        _STOP_SID_CLIENT=kw.pop("sid_client", {}),
        _STOP_SID_CLIENT_LOCK=threading.Lock(),
        _cancel_sid_io=kw.pop("cancel", _rec("cancel")),
        _emit_stop_event=_rec("emit"),
        _sid_lock_reset=_rec("lock_reset"),
        _stop_client_file=kw.pop("client_file", _stop_client_file),
        _stop_client_key=kw.pop("client_key", lambda tok: "key:" + tok),
        _stop_file=kw.pop("stop_file", _stop_file),
        _stop_flag_set=kw.pop("flag", _rec("flag")),
        _task_state_save=kw.pop("task_save", _rec("task_save")),
        abort_active_oc=kw.pop("abort", _rec("abort", True)),
        os=os,
        time=_time,
    )
    assert not kw
    return ns, log, stop_dir


def _names(log):
    return [e[0] for e in log]


def test_sid_scope(tmp_path):
    ns, log, d = _ns(tmp_path)
    r = gsa.stop_apply(ns, sid="  s1 ", scope="global")
    assert r == {"ok": True, "scope": "sid", "sid": "s1", "stopped": True,
                 "aborted": False, "file": "STOP_s1"}
    assert (d / "STOP_s1").read_text().isdigit()
    assert ("task_save", ("s1", "", "stopped"), {}) in log
    assert ("flag", ("s1",), {}) in log
    assert ("lock_reset", ("s1",), {}) in log
    assert ("cancel", ("s1",), {}) in log
    assert log[-1] == ("emit", ("s1",), {})
    assert not any(n == "abort" for n in _names(log))


def test_sid_active_oc_abort(tmp_path):
    ns, log, _ = _ns(tmp_path, oc_sid=["s1"])
    r = gsa.stop_apply(ns, sid="s1")
    assert r["aborted"] is True
    assert ("abort", ("s1",), {}) in log


def test_sid_other_active_no_abort(tmp_path):
    ns, log, _ = _ns(tmp_path, oc_sid=["other"])
    assert gsa.stop_apply(ns, sid="s1")["aborted"] is False
    assert "abort" not in _names(log)


def test_global_scope(tmp_path):
    ns, log, _ = _ns(tmp_path)
    r = gsa.stop_apply(ns, scope=" GLOBAL ")
    assert r == {"ok": True, "scope": "global", "sid": "", "stopped": True,
                 "aborted": True, "file": "STOP_GLOBAL"}
    assert (tmp_path / "STOP_GLOBAL").read_text().isdigit()
    assert ("abort", (), {}) in log
    assert ("emit", ("",), {}) in log
    assert "task_save" not in _names(log) and "flag" not in _names(log)


def test_empty_args_error(tmp_path):
    ns, log, _ = _ns(tmp_path)
    r = gsa.stop_apply(ns)
    assert r["ok"] is False and r["stopped"] is False and r["aborted"] is False
    assert r["scope"] == "" and r["sid"] == ""
    assert "obavezan" in r["err"]
    assert "emit" not in _names(log)


def test_client_scope_no_active(tmp_path):
    ns, log, d = _ns(tmp_path)
    r = gsa.stop_apply(ns, token="tk")
    assert r == {"ok": True, "scope": "client", "sid": "", "stopped": True,
                 "aborted": False, "file": "CLIENT_tk"}
    assert (d / "CLIENT_tk").exists()
    assert "abort" not in _names(log)


def test_client_scope_abort_matching_key(tmp_path):
    ns, log, _ = _ns(tmp_path, oc_sid=["a"], sid_client={"a": "key:tk"})
    r = gsa.stop_apply(ns, token="tk", body={"x": 1})
    assert r["aborted"] is True and r["scope"] == "client"
    assert ("abort", ("",), {}) in log


def test_client_scope_key_mismatch(tmp_path):
    ns, log, _ = _ns(tmp_path, oc_sid=["a"], sid_client={"a": "key:zzz"})
    assert gsa.stop_apply(ns, token="tk")["aborted"] is False
    assert "abort" not in _names(log)


def test_token_none_and_nonstring(tmp_path):
    ns, _, _ = _ns(tmp_path)
    assert gsa.stop_apply(ns, token=None)["ok"] is False
    r = gsa.stop_apply(ns, token=123)
    assert r["ok"] is True and r["file"] == "CLIENT_123"


def test_unknown_scope_falls_to_client(tmp_path):
    ns, _, _ = _ns(tmp_path)
    r = gsa.stop_apply(ns, scope="weird", token="t")
    assert r["scope"] == "client"


def test_write_error_returns_dict(tmp_path):
    bad = str(tmp_path / "nodir" / "x")
    ns, log, _ = _ns(tmp_path, stop_file=lambda sid: bad)
    r = gsa.stop_apply(ns, sid="s1")
    assert r["ok"] is False and r["scope"] == "sid" and r["sid"] == "s1"
    assert r["stopped"] is False and r["aborted"] is False
    assert 0 < len(r["err"]) <= 160
    assert "emit" not in _names(log)


def test_stop_file_raises_swallowed_in_outer(tmp_path):
    def boom(sid):
        raise RuntimeError("nope")
    ns, _, _ = _ns(tmp_path, stop_file=boom)
    r = gsa.stop_apply(ns, sid="s1")
    assert r["ok"] is False and r["err"] == "nope"


def test_client_file_raises(tmp_path):
    def boom(tok):
        raise ValueError("bad tok")
    ns, _, _ = _ns(tmp_path, client_file=boom)
    r = gsa.stop_apply(ns, token="t")
    assert r["ok"] is False and r["err"] == "bad tok" and r["scope"] == ""


def test_inner_errors_swallowed(tmp_path):
    def boom(*a, **k):
        raise RuntimeError("x")
    ns, log, _ = _ns(tmp_path, task_save=boom, cancel=boom)
    r = gsa.stop_apply(ns, sid="s1")
    assert r["ok"] is True and r["stopped"] is True
    assert ("emit", ("s1",), {}) in log
    assert ("lock_reset", ("s1",), {}) in log


def test_abort_error_swallowed(tmp_path):
    def boom(*a, **k):
        raise RuntimeError("x")
    ns, _, _ = _ns(tmp_path, abort=boom)
    r = gsa.stop_apply(ns, scope="global")
    assert r["ok"] is True and r["aborted"] is False


def test_oc_active_sid_none_ok(tmp_path):
    ns, _, _ = _ns(tmp_path, oc_sid=[None])
    assert gsa.stop_apply(ns, sid="s1")["aborted"] is False


def test_children_running_stopped(tmp_path):
    subs = {
        "a": {"sub_sid": "kid1", "status": "running", "parent_sid": "p"},
        "b": {"sub_sid": "kid2", "status": "done", "parent_sid": "p"},
        "c": {"sub_sid": "kid3", "status": "running", "parent_sid": "other"},
        "d": {"sub_sid": "", "status": "running", "parent_sid": "p"},
    }
    ns, log, d = _ns(tmp_path, subs=subs)
    r = gsa.stop_apply(ns, sid="p")
    assert r["ok"] is True
    assert ("flag", ("kid1",), {}) in log
    assert ("cancel", ("kid1",), {}) in log
    assert (d / "STOP_kid1").read_text().isdigit()
    for k in ("kid2", "kid3"):
        assert ("flag", (k,), {}) not in log
        assert not (d / ("STOP_" + k)).exists()
    assert sum(1 for e in log if e[0] == "flag") == 2  # p + kid1


def test_children_errors_swallowed(tmp_path):
    subs = {"a": {"sub_sid": "kid1", "status": "running", "parent_sid": "p"}}

    def boom(*a, **k):
        raise RuntimeError("x")
    ns, log, _ = _ns(tmp_path, subs=subs)

    calls = []

    def flag(s):
        calls.append(s)
        if s == "kid1":
            raise RuntimeError("x")
    ns._stop_flag_set = flag
    ns._cancel_sid_io = lambda s: boom() if s == "kid1" else None
    r = gsa.stop_apply(ns, sid="p")
    assert r["ok"] is True and calls == ["p", "kid1"]
    assert ("emit", ("p",), {}) in log


def test_children_subs_malformed_swallowed(tmp_path):
    ns, log, _ = _ns(tmp_path, subs={"a": "notadict"})
    r = gsa.stop_apply(ns, sid="p")
    assert r["ok"] is True
    assert ("emit", ("p",), {}) in log


def test_wrapper_defaults(monkeypatch):
    seen = []

    def fake(h, **kw):
        seen.append((h, kw))
        return {"ok": "w"}
    monkeypatch.setattr(g, "stop_apply_core", fake)
    assert g.stop_apply() == {"ok": "w"}
    h, kw = seen[0]
    assert h is g
    assert kw == {"sid": "", "scope": "", "token": "", "body": None}


def test_wrapper_positional_and_keyword(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "stop_apply_core", lambda h, **kw: seen.append(kw) or {})
    g.stop_apply("s", "global", "tk")
    g.stop_apply(sid="s2", scope="client", token="t2", body={"a": 1})
    assert seen[0] == {"sid": "s", "scope": "global", "token": "tk", "body": None}
    assert seen[1] == {"sid": "s2", "scope": "client", "token": "t2", "body": {"a": 1}}


def test_wrapper_harness_has_all_deps():
    for n in ("STOP_PATH", "_ACTIVE_SUBS", "_ACTIVE_SUBS_LOCK", "_OC_ACTIVE_SID",
              "_STOP_SID_CLIENT", "_STOP_SID_CLIENT_LOCK", "_cancel_sid_io",
              "_emit_stop_event", "_sid_lock_reset", "_stop_client_file",
              "_stop_client_key", "_stop_file", "_stop_flag_set",
              "_task_state_save", "abort_active_oc", "os", "time"):
        assert hasattr(g, n), n
