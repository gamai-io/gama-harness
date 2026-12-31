"""Offline characterization tests for gama_nt5_sql_write.nt5_sql_write and the harness wrapper."""
import builtins
import hashlib
import io
import json
import os as _real_os
import re
import sys
import types

import pytest

sys.path.insert(0, _real_os.path.dirname(_real_os.path.dirname(_real_os.path.dirname(_real_os.path.abspath(__file__)))))

from gama_nt5_sql_write import nt5_sql_write  # noqa: E402

GOOD_UPD = "UPDATE dbo.Items SET a=1 WHERE id=5"
GOOD_INS = "INSERT INTO dbo.Items (a) VALUES (1)"
LOG_PATH = "/var/log/gama/sql_write.log"


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn
        self.rowcount = conn.rowcount

    def execute(self, sql):
        self.conn.executed.append(sql)
        if self.conn.fail_on and self.conn.fail_on in sql:
            raise RuntimeError("boom " + sql)

    def fetchone(self):
        return self.conn.fetch


class FakeConn:
    def __init__(self, rowcount=3, fetch=None, fail_on=None):
        self.rowcount = rowcount
        self.fetch = fetch
        self.fail_on = fail_on
        self.executed = []
        self.closed = False

    def cursor(self):
        return FakeCursor(self)

    def execute(self, sql):
        self.executed.append(("conn", sql))

    def close(self):
        self.closed = True


class FakeBridge:
    def __init__(self, raises=False):
        self.cleared = 0
        self.raises = raises

    def cache_clear(self):
        self.cleared += 1
        if self.raises:
            raise RuntimeError("x")


def make_harness(env=None, no_limit=False, bridge=None, makedirs_ok=False):
    if env is None:
        env = dict(GAMA_SQL_WRITE_ALLOW="1", GAMA_SQL_PASSWORD="pw")
    calls = dict(makedirs=[])

    def makedirs(p, exist_ok=False):
        calls["makedirs"].append((p, exist_ok))
        if not makedirs_ok:
            raise OSError("no")

    fake_os = types.SimpleNamespace(environ=env, makedirs=makedirs)
    ticks = iter([100.0, 100.25, 100.5, 100.75])
    fake_time = types.SimpleNamespace(
        time=lambda: next(ticks), strftime=lambda f: "2026-01-01T00:00:00")
    h = types.SimpleNamespace(
        _SQL_WRITE_BAD=["drop", "delete", "exec"],
        _mcp_bridge=bridge or FakeBridge(),
        _no_limit=lambda: no_limit,
        _re=re, json=json, os=fake_os, time=fake_time)
    h.calls = calls
    return h


@pytest.fixture
def pym(monkeypatch):
    holder = types.SimpleNamespace(conn=FakeConn(), connect_kwargs=None, raise_connect=False)

    def connect(**kw):
        holder.connect_kwargs = kw
        if holder.raise_connect:
            raise RuntimeError("cannot connect")
        return holder.conn

    monkeypatch.setitem(sys.modules, "pymssql", types.SimpleNamespace(connect=connect))
    return holder


@pytest.fixture
def logbuf(monkeypatch):
    buf = io.StringIO()
    buf.close = lambda: None
    real_open = builtins.open
    opened = []

    def fake_open(path, *a, **k):
        if path == LOG_PATH:
            opened.append((path, a, k))
            return buf
        return real_open(path, *a, **k)

    monkeypatch.setattr(builtins, "open", fake_open)
    buf.opened = opened
    return buf


def A(q=GOOD_UPD, **kw):
    d = dict(query=q, confirm=True, reason="because")
    d.update(kw)
    return d


def test_gate_env_off():
    r = nt5_sql_write(make_harness(env={}), A())
    assert r["ok"] is False and r["gated"] is True and "GAMA_SQL_WRITE_ALLOW" in r["err"]
    h = make_harness(env=dict(GAMA_SQL_WRITE_ALLOW="0"))
    assert nt5_sql_write(h, A())["gated"] is True


def test_confirm_required_and_no_limit(pym):
    r = nt5_sql_write(make_harness(), dict(query=GOOD_UPD, reason="r"))
    assert r == dict(ok=False, gated=True, err="confirm=true is required")
    h = make_harness(no_limit=True)
    assert nt5_sql_write(h, dict(query=GOOD_UPD, reason="r"))["ok"] is True


def test_reason_required():
    r = nt5_sql_write(make_harness(), dict(query=GOOD_UPD, confirm=True, reason="  "))
    assert r["gated"] is True and "reason" in r["err"]


def test_no_query():
    r = nt5_sql_write(make_harness(), dict(query=None, confirm=True, reason="r"))
    assert r == dict(ok=False, err="no query")


def test_non_dict_args_raises():
    with pytest.raises(AttributeError):
        nt5_sql_write(make_harness(), "not a dict")
    with pytest.raises(AttributeError):
        nt5_sql_write(make_harness(), None)


@pytest.mark.parametrize("q,frag", [
    ("INSERT INTO t VALUES (1); DELETE FROM t", "exactly one statement"),
    ("SELECT 1", "only INSERT INTO and UPDATE"),
    ("DELETE FROM t", "only INSERT INTO and UPDATE"),
    ("UPDATE t SET a=1", "without WHERE"),
    ("UPDATE t SET a=1 WHERE 1 = 1", "WHERE 1=1"),
    ("INSERT INTO t SELECT * FROM x WHERE 1=1", "WHERE 1=1"),
    ("UPDATE t SET a=1 WHERE id=1 and exec", "forbidden token in query: exec"),
    ("UPDATE t SET a=1 WHERE drop=1", "forbidden token in query: drop"),
    ("UPDATE t SET a=1 WHERE id=1 and xp_cmdshell", "xp_/sp_"),
    ("UPDATE t SET a=1 WHERE id=1 and sp_who", "xp_/sp_"),
    ("UPDATE t SET a=1 WHERE id=1 -- c", "komentari"),
    ("UPDATE t SET a=1 /* c */ WHERE id=1", "komentari"),
])
def test_forbidden_patterns(q, frag, pym):
    r = nt5_sql_write(make_harness(), A(q))
    assert r["ok"] is False and frag in r["err"]
    assert pym.connect_kwargs is None


def test_trailing_semicolon_stripped(pym):
    r = nt5_sql_write(make_harness(), A(GOOD_UPD + " ;"))
    assert r["ok"] is True
    assert pym.conn.executed[1] == GOOD_UPD


def test_missing_password(pym):
    h = make_harness(env=dict(GAMA_SQL_WRITE_ALLOW="1"))
    assert nt5_sql_write(h, A()) == dict(ok=False, err="GAMA_SQL_PASSWORD is missing")


def test_success_update(pym):
    pym.conn = FakeConn(rowcount=3)
    bridge = FakeBridge()
    h = make_harness(bridge=bridge)
    r = nt5_sql_write(h, A(db="otherdb"))
    assert r["ok"] is True and r["rows"] == 3 and r["op"] == "update"
    assert r["table"] == "dbo.Items" and r["db"] == "otherdb"
    assert r["ms"] == 250 and len(r["audit_id"]) == 12
    assert pym.conn.executed == ["BEGIN TRANSACTION", GOOD_UPD, "COMMIT"]
    assert pym.conn.closed is True
    kw = pym.connect_kwargs
    assert kw["autocommit"] is True and kw["database"] == "otherdb" and kw["password"] == "pw"
    assert kw["server"] == "127.0.0.1" and kw["user"] == "sa"
    assert bridge.cleared == 1
    assert h.calls["makedirs"] == [("/var/log/gama", True)]


def test_success_insert_default_db(pym):
    r = nt5_sql_write(make_harness(), A(GOOD_INS, db="  "))
    assert r["op"] == "insert" and r["db"] == "appdb" and r["table"] == "dbo.Items"


def test_rowcount_negative_uses_select(pym):
    pym.conn = FakeConn(rowcount=-1, fetch=(7,))
    assert nt5_sql_write(make_harness(), A())["rows"] == 7
    assert "SELECT @@ROWCOUNT" in pym.conn.executed
    pym.conn = FakeConn(rowcount=-1, fetch=None)
    assert nt5_sql_write(make_harness(), A())["rows"] == 0


def test_rowcount_bad_value(pym):
    pym.conn = FakeConn(rowcount="abc", fetch=(2,))
    assert nt5_sql_write(make_harness(), A())["rows"] == 2


def test_execute_error_rolls_back(pym):
    pym.conn = FakeConn(fail_on="UPDATE")
    bridge = FakeBridge()
    r = nt5_sql_write(make_harness(bridge=bridge), A())
    assert r["ok"] is False and r["rows"] == 0 and r["err"].startswith("sql_write: boom")
    assert ("conn", "IF @@TRANCOUNT > 0 ROLLBACK") in pym.conn.executed
    assert "COMMIT" not in pym.conn.executed
    assert pym.conn.closed is True
    assert bridge.cleared == 1
    assert "audit_id" in r and "ms" in r


def test_connect_exception(pym):
    pym.raise_connect = True
    r = nt5_sql_write(make_harness(), A())
    assert r["ok"] is False and "cannot connect" in r["err"]


def test_bridge_cache_clear_exception_swallowed(pym):
    assert nt5_sql_write(make_harness(bridge=FakeBridge(raises=True)), A())["ok"] is True


def test_audit_log_written(pym, logbuf):
    env = dict(GAMA_SQL_WRITE_ALLOW="1", GAMA_SQL_PASSWORD="pw", GAMA_AGENT="agentx")
    r = nt5_sql_write(make_harness(makedirs_ok=True, env=env), A(sid="S1", reason="why"))
    assert len(logbuf.opened) == 1 and logbuf.opened[0][1][0] == "a"
    rec = json.loads(logbuf.getvalue().strip())
    assert rec["audit_id"] == r["audit_id"] and rec["op"] == "update"
    assert rec["query_sha256"] == hashlib.sha256(GOOD_UPD.encode()).hexdigest()
    assert rec["sid"] == "S1" and rec["by"] == "agentx" and rec["reason"] == "why"
    assert rec["ok"] is True and rec["ts"] == "2026-01-01T00:00:00" and rec["ms"] == 250


def test_audit_by_user_and_default(pym, logbuf):
    nt5_sql_write(make_harness(makedirs_ok=True), A(user="bob"))
    assert json.loads(logbuf.getvalue())["by"] == "bob"
    logbuf.seek(0)
    logbuf.truncate()
    nt5_sql_write(make_harness(makedirs_ok=True), A())
    assert json.loads(logbuf.getvalue())["by"] == "harness"


def test_reason_truncated(pym, logbuf):
    nt5_sql_write(make_harness(makedirs_ok=True), A(reason="x" * 500))
    assert len(json.loads(logbuf.getvalue())["reason"]) == 300


def test_harness_wrapper_forwards(monkeypatch):
    gh = pytest.importorskip("gama_harness")
    seen = {}

    def fake_core(harness, args):
        seen["h"] = harness
        seen["a"] = args
        return dict(ok="fwd")

    monkeypatch.setattr(gh, "_nt5_sql_write_core", fake_core)
    args = dict(query="x")
    assert gh._nt5_sql_write(args) == dict(ok="fwd")
    assert seen["h"] is sys.modules[gh.__name__] and seen["a"] is args
