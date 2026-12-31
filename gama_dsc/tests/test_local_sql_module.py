"""Offline characterization tests for gama_local_sql and the harness wrapper."""
import os
import threading
import types

import pytest

import gama_local_sql as m


class FakeTime:
    def __init__(self):
        self.now = 1000.0
        self.sleeps = []

    def time(self):
        return self.now

    def sleep(self, s):
        self.sleeps.append(s)
        self.now += s


class Env:
    def __init__(self, inner=None, transient=None, conn=None):
        self.logs = []
        self.evidence = []
        self.inner_calls = []
        self.time = FakeTime()
        self.conn = conn if conn is not None else {}
        self._inner = inner or (lambda q, db: {"ok": True, "rows": [(1,)], "via": "local_sql"})
        self._transient = transient or (lambda r: False)

    def ns(self):
        def inner(q, db="appdb"):
            self.inner_calls.append((q, db))
            return self._inner(q, db)

        def evidence(db, q, n, ms):
            self.evidence.append((db, q, n, ms))

        return types.SimpleNamespace(
            _SQL_CONN=self.conn, _local_sql_inner=inner, _sql_evidence=evidence,
            _sql_transient=self._transient, log=self.logs.append, os=os, time=self.time,
        )


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for k in ("GAMA_SQL_TIMEOUT_S", "GAMA_SQL_RETRIES", "GAMA_SQL_RETRY_SLEEP"):
        monkeypatch.delenv(k, raising=False)


def test_success_returns_inner_result_and_records_evidence():
    e = Env(inner=lambda q, db: {"ok": True, "rows": [(1,), (2,)], "via": "local_sql"})
    r = m.local_sql(e.ns(), "SELECT 1")
    assert r == {"ok": True, "rows": [(1,), (2,)], "via": "local_sql"}
    assert e.inner_calls == [("SELECT 1", "appdb")]
    assert e.evidence == [("appdb", "SELECT 1", 2, 0)]
    assert e.logs == []


def test_db_forwarded_and_evidence_ms():
    e = Env()

    def inner(q, db):
        e.time.now += 1.5
        return {"ok": True, "rows": []}
    e._inner = inner
    m.local_sql(e.ns(), "q", db="other")
    assert e.inner_calls == [("q", "other")]
    assert e.evidence == [("other", "q", 0, 1500)]


def test_rows_none_no_evidence():
    e = Env(inner=lambda q, db: {"ok": True, "rows": None})
    assert m.local_sql(e.ns(), "q") == {"ok": True, "rows": None}
    assert e.evidence == []


def test_not_ok_no_evidence_and_returned():
    r0 = {"ok": False, "err": "SQL odbijen: x", "via": "local_sql"}
    e = Env(inner=lambda q, db: r0)
    assert m.local_sql(e.ns(), "DROP") is r0
    assert e.evidence == []


def test_validation_rejection_passthrough_no_retry():
    e = Env(inner=lambda q, db: {"ok": False, "err": "SQL odbijen: write", "via": "local_sql"})
    r = m.local_sql(e.ns(), "DELETE FROM t")
    assert r["err"] == "SQL odbijen: write"
    assert len(e.inner_calls) == 1
    assert e.time.sleeps == []


def test_inner_exception_becomes_err_truncated_80():
    def boom(q, db):
        raise RuntimeError("x" * 200)
    e = Env(inner=boom)
    r = m.local_sql(e.ns(), "q")
    assert r == {"ok": False, "err": "x" * 80}
    assert e.evidence == []


def test_evidence_exception_swallowed():
    e = Env()
    ns = e.ns()

    def bad(*a):
        raise ValueError("no")
    ns._sql_evidence = bad
    assert m.local_sql(ns, "q")["ok"] is True


def test_env_timeout_invalid_falls_back_and_works(monkeypatch):
    monkeypatch.setenv("GAMA_SQL_TIMEOUT_S", "abc")
    e = Env()
    assert m.local_sql(e.ns(), "q")["ok"] is True


def test_env_empty_values_use_defaults(monkeypatch):
    monkeypatch.setenv("GAMA_SQL_TIMEOUT_S", "")
    monkeypatch.setenv("GAMA_SQL_RETRIES", "")
    monkeypatch.setenv("GAMA_SQL_RETRY_SLEEP", "")
    e = Env(transient=lambda r: True, inner=lambda q, db: {"ok": False, "err": "t"})
    m.local_sql(e.ns(), "q")
    assert len(e.inner_calls) == 2
    assert e.time.sleeps == [0.3]


def test_env_invalid_retries_and_sleep_defaults(monkeypatch):
    monkeypatch.setenv("GAMA_SQL_RETRIES", "zz")
    monkeypatch.setenv("GAMA_SQL_RETRY_SLEEP", "zz")
    e = Env(transient=lambda r: True, inner=lambda q, db: {"ok": False, "err": "t"})
    m.local_sql(e.ns(), "q")
    assert len(e.inner_calls) == 2
    assert e.time.sleeps == [0.3]


def test_negative_retries_clamped_to_zero(monkeypatch):
    monkeypatch.setenv("GAMA_SQL_RETRIES", "-5")
    e = Env(transient=lambda r: True, inner=lambda q, db: {"ok": False, "err": "t"})
    r = m.local_sql(e.ns(), "q")
    assert len(e.inner_calls) == 1
    assert r == {"ok": False, "err": "t"}
    assert e.logs == [] and e.time.sleeps == []


def test_transient_retry_then_success_logs_and_sleeps(monkeypatch):
    monkeypatch.setenv("GAMA_SQL_RETRIES", "2")
    monkeypatch.setenv("GAMA_SQL_RETRY_SLEEP", "0.5")
    results = [{"ok": False, "err": "conn lost"}, {"ok": False, "err": "conn lost"},
               {"ok": True, "rows": [(1,)]}]
    e = Env(inner=lambda q, db: results.pop(0),
            transient=lambda r: isinstance(r, dict) and not r.get("ok"))
    r = m.local_sql(e.ns(), "q")
    assert r == {"ok": True, "rows": [(1,)]}
    assert len(e.inner_calls) == 3
    assert e.time.sleeps == [0.5, 0.5]
    assert e.logs == ["SQL_RETRY_V1: pokusaj 2/3 (conn lost)", "SQL_RETRY_V1: pokusaj 3/3 (conn lost)"]
    assert len(e.evidence) == 1


def test_transient_exhausted_returns_last_and_evidence_skipped():
    last = {"ok": False, "err": "still bad"}
    e = Env(inner=lambda q, db: dict(last), transient=lambda r: True)
    r = m.local_sql(e.ns(), "q")
    assert r == last
    assert len(e.inner_calls) == 2
    assert e.logs == ["SQL_RETRY_V1: pokusaj 2/2 (still bad)"]
    assert e.evidence == []


def test_transient_exhausted_ok_result_records_evidence_after_loop():
    e = Env(inner=lambda q, db: {"ok": True, "rows": [(1,)]}, transient=lambda r: True)
    r = m.local_sql(e.ns(), "q")
    assert r["ok"] is True
    assert len(e.evidence) == 1
    assert e.evidence[0][:3] == ("appdb", "q", 1)
    assert abs(e.evidence[0][3] - 300) <= 1


def test_retry_log_none_err():
    e = Env(inner=lambda q, db: {"ok": False}, transient=lambda r: True)
    m.local_sql(e.ns(), "q")
    assert e.logs == ["SQL_RETRY_V1: pokusaj 2/2 (None)"]


def _hang_env(monkeypatch, conn):
    monkeypatch.setenv("GAMA_SQL_TIMEOUT_S", "0.05")
    monkeypatch.setenv("GAMA_SQL_RETRIES", "0")
    ev = threading.Event()
    e = Env(inner=lambda q, db: ev.wait(5) and {"ok": True}, conn=conn)
    return e, ev


def test_timeout_closes_connection_and_clears(monkeypatch):
    closed = []
    conn = types.SimpleNamespace(close=lambda: closed.append(1))
    state = {"lock": threading.Lock(), "conn": conn}
    e, ev = _hang_env(monkeypatch, state)
    try:
        r = m.local_sql(e.ns(), "q")
    finally:
        ev.set()
    assert r == {"ok": False, "err": "SQL timeout (server nedostupan)", "via": "local_sql"}
    assert closed == [1]
    assert state["conn"] is None
    assert "broken" not in state
    assert state["lock"].acquire(blocking=False)
    assert e.evidence == []


def test_timeout_close_exception_swallowed(monkeypatch):
    def bad():
        raise OSError("x")
    state = {"lock": threading.Lock(), "conn": types.SimpleNamespace(close=bad)}
    e, ev = _hang_env(monkeypatch, state)
    try:
        m.local_sql(e.ns(), "q")
    finally:
        ev.set()
    assert state["conn"] is None


def test_timeout_lock_held_marks_broken(monkeypatch):
    lk = threading.Lock()
    lk.acquire()
    state = {"lock": lk, "conn": object()}
    e, ev = _hang_env(monkeypatch, state)
    try:
        r = m.local_sql(e.ns(), "q")
    finally:
        ev.set()
    assert state["broken"] is True
    assert r["err"] == "SQL timeout (server nedostupan)"


def test_timeout_no_lock_marks_broken(monkeypatch):
    state = {}
    e, ev = _hang_env(monkeypatch, state)
    try:
        m.local_sql(e.ns(), "q")
    finally:
        ev.set()
    assert state == {"broken": True}


def test_timeout_lock_no_conn_untouched(monkeypatch):
    state = {"lock": threading.Lock(), "conn": None}
    e, ev = _hang_env(monkeypatch, state)
    try:
        m.local_sql(e.ns(), "q")
    finally:
        ev.set()
    assert state["conn"] is None and "broken" not in state


def test_timeout_transient_retries(monkeypatch):
    monkeypatch.setenv("GAMA_SQL_TIMEOUT_S", "0.05")
    monkeypatch.setenv("GAMA_SQL_RETRIES", "1")
    ev = threading.Event()
    e = Env(inner=lambda q, db: ev.wait(5) and {"ok": True},
            transient=lambda r: isinstance(r, dict) and "timeout" in r.get("err", ""))
    try:
        r = m.local_sql(e.ns(), "q")
    finally:
        ev.set()
    assert len(e.inner_calls) == 2
    assert r["via"] == "local_sql"
    assert e.logs == ["SQL_RETRY_V1: pokusaj 2/2 (SQL timeout (server nedostupan))"]


def test_transient_receives_result():
    seen = []
    e = Env(transient=lambda r: seen.append(r) or False)
    r = m.local_sql(e.ns(), "q")
    assert seen == [r]


def test_wrapper_forwards_default_and_keyword_db(monkeypatch):
    import gama_harness as h
    calls = []
    monkeypatch.setattr(h, "_local_sql_core",
                        lambda harness, q, db="appdb": calls.append((harness, q, db)) or "R")
    assert h._local_sql("SELECT 1") == "R"
    assert h._local_sql("SELECT 2", db="x") == "R"
    assert h._local_sql("SELECT 3", "y") == "R"
    assert calls == [(h, "SELECT 1", "appdb"), (h, "SELECT 2", "x"), (h, "SELECT 3", "y")]
