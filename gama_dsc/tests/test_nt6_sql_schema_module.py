"""Offline characterization tests for gama_nt6_sql_schema and its wrapper."""
import re
import types

import pytest

import gama_nt6_sql_schema as m
import gama_harness as g


def _ns(result=None, error=None):
    calls = []

    def _local_sql(q, db):
        calls.append((q, db))
        if error:
            raise error
        return result

    return types.SimpleNamespace(_local_sql=_local_sql, _re=re), calls


def test_default_db_and_table_list_success():
    ns, calls = _ns({"ok": True, "rows": [("dbo", "A", "3"), ["x", "B", None], ("s", "C")]})
    r = m.nt6_sql_schema(ns, {})
    assert r == {"ok": True, "db": "appdb", "count": 3, "tables": [
        {"schema": "dbo", "table": "A", "columns": 3},
        {"schema": "x", "table": "B", "columns": None},
        {"schema": "s", "table": "C", "columns": None}]}
    assert calls[0][1] == "appdb"
    assert "SELECT TOP 40" in calls[0][0]


@pytest.mark.parametrize("args", [{"db": ""}, {"db": None}, {"db": "   "}])
def test_blank_db_defaults(args):
    ns, calls = _ns({"ok": True, "rows": []})
    r = m.nt6_sql_schema(ns, args)
    assert r == {"ok": True, "db": "appdb", "count": 0, "tables": []}
    assert calls[0][1] == "appdb"


@pytest.mark.parametrize("db", ["a-b", "a b", "x;drop", "a.b", "č"])
def test_invalid_db(db):
    ns, calls = _ns({"ok": True})
    assert m.nt6_sql_schema(ns, {"db": db}) == {"ok": False, "err": "invalid db"}
    assert calls == []


def test_custom_db_stripped():
    ns, calls = _ns({"ok": True, "rows": None})
    r = m.nt6_sql_schema(ns, {"db": " my_db1 "})
    assert r["db"] == "my_db1" and r["tables"] == []
    assert calls[0][1] == "my_db1"


@pytest.mark.parametrize("tbl", ["a;b", "a-b", "a'b", "a(b)", "a\nb"])
def test_invalid_table(tbl):
    ns, calls = _ns({"ok": True})
    assert m.nt6_sql_schema(ns, {"table": tbl}) == {"ok": False, "err": "invalid table"}
    assert calls == []


def test_table_columns_success():
    rows = [("id", "int", "NO", None, 10, 0, "1"), ["name", "varchar", "yes", 50, None, None, 2], ("x",)]
    ns, calls = _ns({"ok": True, "rows": rows})
    r = m.nt6_sql_schema(ns, {"table": " My Tbl.x@#$ ", "db": "d"})
    assert r["ok"] and r["db"] == "d" and r["table"] == "My Tbl.x@#$" and r["count"] == 3
    c = r["columns"]
    assert c[0] == {"name": "id", "type": "int", "nullable": False, "max_len": None,
                    "precision": 10, "scale": 0, "position": 1}
    assert c[1]["nullable"] is True and c[1]["max_len"] == 50 and c[1]["position"] == 2
    assert c[2] == {"name": "x", "type": None, "nullable": False, "max_len": None,
                    "precision": None, "scale": None, "position": None}
    assert "TABLE_NAME = 'My Tbl.x@#$'" in calls[0][0]
    assert calls[0][1] == "d"


def test_table_no_columns():
    ns, _ = _ns({"ok": True, "rows": []})
    assert m.nt6_sql_schema(ns, {"table": "T"}) == {
        "ok": False, "err": "table does not exist or has no columns: T", "db": "appdb"}


def test_table_none_rows():
    ns, _ = _ns({"ok": True})
    assert m.nt6_sql_schema(ns, {"table": "T"})["ok"] is False


@pytest.mark.parametrize("args", [{"table": "T"}, {}])
def test_local_sql_none(args):
    ns, _ = _ns(None)
    assert m.nt6_sql_schema(ns, args) == {"ok": False, "err": "SQL nedostupan (local_sql vratio None)"}


@pytest.mark.parametrize("args", [{"table": "T"}, {}])
def test_local_sql_failure_truncates(args):
    ns, _ = _ns({"ok": False, "err": "e" * 500, "via": "pyodbc"})
    r = m.nt6_sql_schema(ns, args)
    assert r == {"ok": False, "err": "e" * 200, "via": "pyodbc"}


@pytest.mark.parametrize("res", [{"ok": False}, {"ok": False, "err": ""}, {}])
def test_local_sql_failure_default_msg(res):
    ns, _ = _ns(res)
    r = m.nt6_sql_schema(ns, {})
    assert r == {"ok": False, "err": "SQL greska", "via": None}


def test_local_sql_exception_propagates():
    ns, _ = _ns(error=RuntimeError("boom"))
    with pytest.raises(RuntimeError):
        m.nt6_sql_schema(ns, {})


def test_non_dict_result_types():
    for bad in ([], "x", 5):
        ns, _ = _ns(bad)
        assert m.nt6_sql_schema(ns, {})["ok"] is False


def test_ignored_filter_and_include_samples():
    ns, calls = _ns({"ok": True, "rows": []})
    a = m.nt6_sql_schema(ns, {"filter": "x", "include_samples": True})
    b = m.nt6_sql_schema(ns, {})
    assert a == b and calls[0] == calls[1]


def test_empty_string_columns_give_none_position():
    ns, _ = _ns({"ok": True, "rows": [("a", "b", "YES", "", "", "", "")]})
    c = m.nt6_sql_schema(ns, {"table": "T"})["columns"][0]
    assert c["position"] is None and c["nullable"] is True


def test_table_non_string_coerced():
    ns, calls = _ns({"ok": True, "rows": [("a", "b", "NO", 1, 2, 3, 4)]})
    r = m.nt6_sql_schema(ns, {"table": 123})
    assert r["table"] == "123" and "'123'" in calls[0][0]


@pytest.mark.parametrize("args", [None, "text", ""])
def test_non_dict_args_raise(args):
    ns, _ = _ns({"ok": True, "rows": []})
    with pytest.raises(AttributeError):
        m.nt6_sql_schema(ns, args)


def test_wrapper_forwards(monkeypatch):
    seen = {}

    def fake(harness, args):
        seen["h"] = harness
        seen["a"] = args
        return {"ok": "fwd"}

    monkeypatch.setattr(g, "_nt6_sql_schema_core", fake)
    a = {"table": "T"}
    assert g._nt6_sql_schema(a) == {"ok": "fwd"}
    assert seen["a"] is a and seen["h"].__name__ == g.__name__


def test_wrapper_live_with_stubbed_sql(monkeypatch):
    monkeypatch.setattr(g, "_local_sql", lambda q, db: {"ok": True, "rows": [("dbo", "T", 2)]})
    r = g._nt6_sql_schema({})
    assert r["tables"] == [{"schema": "dbo", "table": "T", "columns": 2}]
