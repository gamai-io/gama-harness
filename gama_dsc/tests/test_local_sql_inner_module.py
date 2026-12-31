"""Offline characterization tests for gama_local_sql_inner and its harness wrapper."""
import os
import threading
import types

import pytest

import gama_local_sql_inner as mod


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn
        self.description = conn.description
        self.executed = []

    def execute(self, sql):
        self.executed.append(sql)
        self.conn.executed.append(sql)
        if self.conn.fail_on and self.conn.fail_on in sql:
            raise self.conn.fail
        if sql == "SELECT 1":
            self.description = None

    def fetchall(self):
        if self.conn.fail_fetch:
            raise self.conn.fail_fetch
        return list(self.conn.rows)


class FakeConnection:
    def __init__(self, rows=(), description=None, fail_on=None, fail=None,
                 fail_fetch=None):
        self.rows = rows
        self.description = description
        self.fail_on = fail_on
        self.fail = fail or RuntimeError("execute failed")
        self.fail_fetch = fail_fetch
        self.executed = []
        self.closed = False
        self.cursors = []

    def cursor(self):
        cur = FakeCursor(self)
        self.cursors.append(cur)
        return cur

    def close(self):
        self.closed = True


class FakeOS:
    def __init__(self, values=None):
        self.environ = dict(values or {})


class Harness:
    def __init__(self, *, password="pw", guard=None, conn=None, schema_hint="schema hint"):
        self._SQL_CONN = {"conn": conn, "lock": threading.Lock()}
        self._SQL_SCHEMA_HINT = schema_hint
        self._sql_guard = guard or (lambda q: (True, ""))
        self.u8_calls = []
        self.logs = []
        self._u8 = lambda value: self.u8_calls.append(value) or "u8:" + str(value)
        self.log = self.logs.append
        self.os = FakeOS({"GAMA_SQL_PASSWORD": password})


@pytest.fixture
def pymssql(monkeypatch):
    state = types.SimpleNamespace(connection=None, kwargs=None, error=None)

    def connect(**kwargs):
        state.kwargs = kwargs
        if state.error:
            raise state.error
        return state.connection

    monkeypatch.setitem(__import__("sys").modules, "pymssql", types.SimpleNamespace(connect=connect))
    return state


def test_missing_password_returns_none_without_guard_or_db_activity(monkeypatch):
    calls = []
    h = Harness(password="", guard=lambda q: calls.append(q) or (True, ""))
    assert mod.local_sql_inner(h, None) is None
    assert calls == []
    assert h._SQL_CONN["conn"] is None


@pytest.mark.parametrize("q, db, expected_q, expected_db", [
    (None, None, "", "appdb"),
    ("  ", "", "", "appdb"),
    ("  SELECT č  ", " APPDB3 ", "SELECT č", "appdb3"),
    ("SELECT 1", "not-a-db", "SELECT 1", "appdb"),
])
def test_query_and_database_normalization(q, db, expected_q, expected_db, pymssql):
    conn = FakeConnection(rows=[(1,)], description=[("value",)])
    pymssql.connection = conn
    seen = []
    h = Harness(guard=lambda value: seen.append(value) or (True, ""))

    result = mod.local_sql_inner(h, q, db)

    assert result["ok"] is True
    assert seen == [expected_q]
    assert pymssql.kwargs["database"] == expected_db
    assert conn.executed[-1] == expected_q


def test_guard_denial_is_returned_without_connecting(pymssql):
    h = Harness(guard=lambda q: (False, "write is forbidden"))
    result = mod.local_sql_inner(h, "DELETE FROM t")
    assert result == {"ok": False, "err": "SQL odbijen: write is forbidden", "via": "local_sql"}
    assert pymssql.kwargs is None


def test_guard_exception_escapes_before_sql_try_block(pymssql):
    h = Harness(guard=lambda q: (_ for _ in ()).throw(ValueError("guard boom")))
    with pytest.raises(ValueError, match="guard boom"):
        mod.local_sql_inner(h, "SELECT 1")
    assert pymssql.kwargs is None


def test_existing_connection_is_reused_and_database_switch_uses_sql(pymssql):
    conn = FakeConnection(rows=[(7, "x")], description=[("n",), ("name",)])
    h = Harness(conn=conn)
    h._SQL_CONN["db"] = "appdb"

    result = mod.local_sql_inner(h, "SELECT n, name FROM t", db="appdb2")

    assert result == {
        "ok": True,
        "rows": [["u8:7", "u8:x"]],
        "columns": ["n", "name"],
        "truncated": False,
        "n_total": 1,
        "via": "local_sql",
    }
    assert conn.executed == ["SELECT 1", "USE [appdb2]", "SELECT n, name FROM t"]
    assert pymssql.kwargs is None
    assert h.u8_calls == [7, "x"]
    assert h._SQL_CONN["db"] == "appdb2"


def test_success_none_description_returns_empty_shape(pymssql):
    conn = FakeConnection(rows=[("ignored",)], description=None)
    pymssql.connection = conn
    h = Harness()
    result = mod.local_sql_inner(h, "SELECT 1")
    assert result == {
        "ok": True, "rows": [], "columns": [], "truncated": False,
        "n_total": 0, "via": "local_sql",
    }
    assert h.u8_calls == []


def test_rows_are_capped_and_non_none_values_use_u8(pymssql):
    conn = FakeConnection(rows=[(i, None) for i in range(501)], description=[("n",), ("empty",)])
    pymssql.connection = conn
    h = Harness()
    result = mod.local_sql_inner(h, "SELECT n, empty")
    assert result["ok"] is True
    assert result["n_total"] == 501
    assert result["truncated"] is True
    assert len(result["rows"]) == 500
    assert result["rows"][0] == ["u8:0", None]
    assert result["rows"][-1] == ["u8:499", None]
    assert h.u8_calls == list(range(500))


def test_connect_uses_environment_and_timeout_options(pymssql):
    conn = FakeConnection(rows=[], description=[])
    pymssql.connection = conn
    h = Harness()
    h.os.environ.update({
        "GAMA_SQL_TS_HOST": "sql.example",
        "GAMA_SQL_USER": "reader",
        "GAMA_SQL_LOGIN_TIMEOUT": "4",
        "GAMA_SQL_QUERY_TIMEOUT": "9",
    })
    result = mod.local_sql_inner(h, "SELECT 1", db="appdb4")
    assert result["ok"] is True
    assert pymssql.kwargs == {
        "server": "sql.example", "port": 1433, "user": "reader", "password": "pw",
        "database": "appdb4", "login_timeout": 4, "timeout": 9,
        "tds_version": "7.0", "charset": "utf8",
    }


@pytest.mark.parametrize("error_text, has_hint", [
    ("Invalid column name 'x'", True),
    ("Invalid object name 't'", True),
    ("Ambiguous column name 'x'", True),
    ("SQL error 207", True),
    ("SQL error 208", True),
    ("server timeout", False),
])
def test_sql_errors_have_schema_hint_only_for_schema_failures(error_text, has_hint, pymssql):
    pymssql.error = RuntimeError(error_text)
    h = Harness(schema_hint="inspect schema")
    result = mod.local_sql_inner(h, "SELECT bad")
    assert result["ok"] is False
    assert result["err"] == "SQL error:" + error_text
    assert result["via"] == "local_sql"
    assert result.get("hint") == ("inspect schema" if has_hint else None)
    assert h._SQL_CONN["conn"] is None
    assert (h.logs == [] if has_hint else h.logs == ["LOCAL_SQL_V1 greska: %s" % error_text])


def test_connection_and_cursor_failures_clear_connection_and_log(pymssql):
    conn = FakeConnection(rows=[], description=[("x",)], fail_on="SELECT bad",
                          fail=RuntimeError("cursor exploded"))
    h = Harness(conn=conn)
    result = mod.local_sql_inner(h, "SELECT bad")
    assert result == {"ok": False, "err": "SQL error:cursor exploded", "via": "local_sql"}
    assert h._SQL_CONN["conn"] is None
    assert h.logs == ["LOCAL_SQL_V1 greska: cursor exploded"]


def test_broken_connection_is_discarded_before_connect(pymssql):
    old = FakeConnection()
    new = FakeConnection(rows=[(1,)], description=[("x",)])
    pymssql.connection = new
    h = Harness(conn=old)
    h._SQL_CONN["broken"] = True
    result = mod.local_sql_inner(h, "SELECT 1")
    assert result["ok"] is True
    assert old.closed is False
    assert h._SQL_CONN["conn"] is new
    assert h._SQL_CONN["broken"] is False


def test_harness_wrapper_defaults_and_forwards_keyword_db(monkeypatch):
    import gama_harness as h

    calls = []
    monkeypatch.setattr(
        h, "_local_sql_inner_core",
        lambda harness, q, db="appdb": calls.append((harness, q, db)) or "R",
    )
    assert h._local_sql_inner("SELECT 1") == "R"
    assert h._local_sql_inner("SELECT 2", db="appdb3") == "R"
    assert h._local_sql_inner("SELECT 3", "appdb4") == "R"
    assert calls == [(h, "SELECT 1", "appdb"), (h, "SELECT 2", "appdb3"),
                     (h, "SELECT 3", "appdb4")]
