"""Offline characterization tests for gama_cache_clear.cache_clear
and the harness wrapper g._cache_clear."""
import os as _real_os
import shutil as _real_shutil
import sqlite3
import time as _real_time
import types

import pytest

import gama_cache_clear as gcc
import gama_harness as g


def _mk_db(path, rows=3):
    c = sqlite3.connect(str(path))
    c.execute("CREATE TABLE sc (k TEXT, v TEXT)")
    for i in range(rows):
        c.execute("INSERT INTO sc VALUES (?, ?)", ("k%d" % i, "v" * 500))
    c.commit()
    c.close()


def _ns(dbp, logs=None, **over):
    logs = [] if logs is None else logs
    d = dict(
        _semcache_state=lambda: (None, dbp, 0, 0.0, 0),
        log=lambda m: logs.append(m),
        os=_real_os,
        shutil=_real_shutil,
        time=types.SimpleNamespace(strftime=lambda f: "20260101_000000"),
    )
    d.update(over)
    return types.SimpleNamespace(**d), logs


@pytest.mark.parametrize("args", [None, {}, "", {"confirm": False}, {"confirm": "true"},
                                  {"confirm": 1}])
def test_confirm_required(args, tmp_path):
    db = tmp_path / "c.db"
    _mk_db(db)
    h, logs = _ns(str(db))
    r = gcc.cache_clear(h, args)
    assert r["ok"] is False and r["confirm_required"] is True
    assert "confirm=true" in r["err"]
    assert logs == []
    assert list(tmp_path.iterdir()) == [db]


def test_string_args_nonempty_raises(tmp_path):
    h, _ = _ns(str(tmp_path / "x.db"))
    with pytest.raises(AttributeError):
        gcc.cache_clear(h, "confirm")


def test_state_raises():
    def boom():
        raise RuntimeError("x" * 500)
    h, _ = _ns(None, _semcache_state=boom)
    r = gcc.cache_clear(h, {"confirm": True})
    assert r["ok"] is False and r["err"].startswith("cache_clear: xxx")
    assert len(r["err"]) == len("cache_clear: ") + 200


def test_state_missing_attr():
    h = types.SimpleNamespace()
    with pytest.raises(AttributeError):
        gcc.cache_clear(h, {"confirm": True})


@pytest.mark.parametrize("dbp", [None, ""])
def test_no_dbp(dbp):
    h, _ = _ns(dbp)
    r = gcc.cache_clear(h, {"confirm": True})
    assert r == {"ok": True, "cleared": False, "removed": 0, "db": dbp, "note": "DB ne postoji"}


def test_db_nonexistent(tmp_path):
    p = str(tmp_path / "nope.db")
    h, logs = _ns(p)
    r = gcc.cache_clear(h, {"confirm": True})
    assert r["cleared"] is False and r["db"] == p and r["removed"] == 0
    assert logs == [] and list(tmp_path.iterdir()) == []


def test_success_stats_and_backup(tmp_path):
    db = tmp_path / "c.db"
    _mk_db(db, rows=4)
    before = _real_os.path.getsize(db)
    h, logs = _ns(str(db))
    r = gcc.cache_clear(h, {"confirm": True})
    bak = "%s.bak_20260101_000000" % db
    assert r["ok"] is True and r["cleared"] is True and r["removed"] == 4
    assert r["db"] == str(db) and r["backup"] == bak
    assert r["size_before"] == before
    assert r["size_after"] == _real_os.path.getsize(db)
    assert r["size_after"] <= before
    assert set(r) == {"ok", "cleared", "removed", "db", "backup", "size_before", "size_after"}
    assert _real_os.path.getsize(bak) == before
    c = sqlite3.connect(str(db))
    assert c.execute("SELECT COUNT(*) FROM sc").fetchone()[0] == 0
    c.close()
    cb = sqlite3.connect(bak)
    assert cb.execute("SELECT COUNT(*) FROM sc").fetchone()[0] == 4
    cb.close()
    assert logs == ["CACHE_CLEAR_V1: removed=4 backup=%s" % bak]


def test_time_strftime_used(tmp_path):
    db = tmp_path / "c.db"
    _mk_db(db)
    seen = []
    t = types.SimpleNamespace(strftime=lambda f: seen.append(f) or "T")
    h, _ = _ns(str(db), time=t)
    r = gcc.cache_clear(h, {"confirm": True})
    assert seen == ["%Y%m%d_%H%M%S"] and r["backup"].endswith(".bak_T")


def test_real_time_backup_format(tmp_path):
    db = tmp_path / "c.db"
    _mk_db(db)
    h, _ = _ns(str(db), time=_real_time)
    r = gcc.cache_clear(h, {"confirm": True})
    suffix = r["backup"].rsplit(".bak_", 1)[1]
    assert len(suffix) == 15 and suffix[8] == "_"


def test_backup_error(tmp_path):
    db = tmp_path / "c.db"
    _mk_db(db)

    def bad_copy(a, b):
        raise OSError("disk full " + "y" * 400)
    sh = types.SimpleNamespace(copy2=bad_copy)
    h, logs = _ns(str(db), shutil=sh)
    r = gcc.cache_clear(h, {"confirm": True})
    assert r["ok"] is False and r["err"].startswith("cache_clear backup: disk full")
    assert len(r["err"]) == len("cache_clear backup: ") + 200
    c = sqlite3.connect(str(db))
    assert c.execute("SELECT COUNT(*) FROM sc").fetchone()[0] == 3
    c.close()
    assert logs == []


def test_getsize_errors_give_zero(tmp_path):
    db = tmp_path / "c.db"
    _mk_db(db)

    def bad_size(p):
        raise OSError("no")

    class FOS:
        path = types.SimpleNamespace(exists=_real_os.path.exists, getsize=bad_size)
    h, _ = _ns(str(db), os=FOS)
    r = gcc.cache_clear(h, {"confirm": True})
    assert r["ok"] and r["size_before"] == 0 and r["size_after"] == 0 and r["removed"] == 3


def test_no_sc_table_returns_error_with_backup(tmp_path):
    db = tmp_path / "c.db"
    c = sqlite3.connect(str(db))
    c.execute("CREATE TABLE other (a)")
    c.commit()
    c.close()
    h, logs = _ns(str(db))
    r = gcc.cache_clear(h, {"confirm": True})
    assert r["ok"] is False and r["err"].startswith("cache_clear:")
    assert r["backup"].endswith(".bak_20260101_000000")
    assert _real_os.path.exists(r["backup"])
    assert logs == []


def test_not_a_sqlite_file(tmp_path):
    db = tmp_path / "c.db"
    db.write_bytes(b"not a database" * 100)
    h, _ = _ns(str(db))
    r = gcc.cache_clear(h, {"confirm": True})
    assert r["ok"] is False and "backup" in r


def test_log_failure_swallowed(tmp_path):
    db = tmp_path / "c.db"
    _mk_db(db, rows=2)

    def badlog(m):
        raise RuntimeError("log")
    h, _ = _ns(str(db), log=badlog)
    r = gcc.cache_clear(h, {"confirm": True})
    assert r["ok"] and r["cleared"] and r["removed"] == 2


def test_empty_table(tmp_path):
    db = tmp_path / "c.db"
    _mk_db(db, rows=0)
    h, logs = _ns(str(db))
    r = gcc.cache_clear(h, {"confirm": True})
    assert r["removed"] == 0 and r["cleared"] is True
    assert "removed=0" in logs[0]


def test_wrapper_default_none(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_cache_clear_core",
                        lambda h, args=None: calls.append((h, args)) or {"ok": "w"})
    assert g._cache_clear() == {"ok": "w"}
    assert calls[0][1] is None and calls[0][0] is g.sys.modules[g.__name__]


def test_wrapper_forwards_args_keyword(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_cache_clear_core",
                        lambda h, **kw: calls.append(kw) or None)
    assert g._cache_clear({"confirm": True}) is None
    assert g._cache_clear(args={"a": 1}) is None
    assert calls == [{"args": {"confirm": True}}, {"args": {"a": 1}}]


def test_wrapper_unconfirmed_real():
    r = g._cache_clear({})
    assert r["ok"] is False and r["confirm_required"] is True
