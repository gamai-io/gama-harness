"""Offline characterization tests for gama_session_cost_24h.session_cost_24h and harness wrapper g._session_cost_24h."""
import json as _json
import os as _os
import threading
import types

import pytest

import gama_session_cost_24h as m
import gama_harness as g

NOW = 1_000_000.0


class _Time:
    def __init__(self, now=NOW):
        self.now = now

    def time(self):
        return self.now


class _CountLock:
    def __init__(self):
        self.enter = 0
        self.exit = 0
        self.held = False

    def __enter__(self):
        self.enter += 1
        self.held = True
        return self

    def __exit__(self, *a):
        self.exit += 1
        self.held = False
        return False


def _ns(tmp_path, window=86400, lock=None, **kw):
    d = dict(
        _SESS_COST={"off": 0, "rows": {}},
        _SESS_COST_LOCK=lock if lock is not None else threading.Lock(),
        _SESS_WINDOW=window,
        _data_root=lambda: str(tmp_path),
        json=_json,
        os=_os,
        time=_Time(),
    )
    d.update(kw)
    return types.SimpleNamespace(**d)


def _write(tmp_path, rows, raw=None, trailing_nl=True):
    p = tmp_path / "out"
    p.mkdir(parents=True, exist_ok=True)
    if raw is None:
        raw = "\n".join(_json.dumps(r) for r in rows) + ("\n" if trailing_nl and rows else "")
    (p / "usage.jsonl").write_bytes(raw if isinstance(raw, bytes) else raw.encode())
    return p / "usage.jsonl"


def test_preamble_deps_and_defaults():
    import inspect
    src = inspect.getsource(m.session_cost_24h)
    for n in ("_SESS_COST", "_SESS_COST_LOCK", "_SESS_WINDOW", "_data_root", "json", "os", "time"):
        assert "h.%s" % n in src
    assert inspect.signature(m.session_cost_24h).parameters["window_s"].default is None


def test_missing_file_returns_zero(tmp_path):
    ns = _ns(tmp_path)
    r = m.session_cost_24h(ns, "s1")
    assert r == 0.0 and isinstance(r, float)
    assert ns._SESS_COST == {"off": 0, "rows": {"s1": []}}


def test_empty_file(tmp_path):
    _write(tmp_path, [], raw="")
    ns = _ns(tmp_path)
    assert m.session_cost_24h(ns, "s1") == 0.0
    assert ns._SESS_COST["off"] == 0


@pytest.mark.parametrize("sid", [None, "", 0])
def test_missing_sid_zero_no_state_no_lock(tmp_path, sid):
    lock = _CountLock()
    ns = _ns(tmp_path, lock=lock)
    _write(tmp_path, [{"sid": "a", "ts": NOW, "cost_usd": 1}])
    assert m.session_cost_24h(ns, sid) == 0.0
    assert lock.enter == 0
    assert ns._SESS_COST == {"off": 0, "rows": {}}


def test_corrupt_lines_skipped(tmp_path):
    raw = b'not json\n{"sid":"a","ts":%f,"cost_usd":0.5}\n\xff\xfe garbage\n[1,2]\n\n' % NOW
    _write(tmp_path, None, raw=raw)
    ns = _ns(tmp_path)
    # "[1,2]" is a list -> .get raises AttributeError inside try? (not caught per-line) -> outer except
    r = m.session_cost_24h(ns, "a")
    assert r in (0.5, 0.0)
    assert isinstance(r, float)


def test_corrupt_only_lines(tmp_path):
    _write(tmp_path, None, raw=b"{bad\nxxx\n")
    ns = _ns(tmp_path)
    assert m.session_cost_24h(ns, "a") == 0.0
    assert ns._SESS_COST["off"] == len(b"{bad\nxxx\n")


def test_sid_filtering_and_sum_rounding(tmp_path):
    rows = [
        {"sid": "a", "ts": NOW - 10, "cost_usd": 0.1},
        {"sid": "a", "ts": NOW - 20, "cost_usd": 0.2},
        {"sid": "b", "ts": NOW - 10, "cost_usd": 5},
        {"ts": NOW, "cost_usd": 9},
    ]
    _write(tmp_path, rows)
    ns = _ns(tmp_path)
    assert m.session_cost_24h(ns, "a") == 0.3
    assert m.session_cost_24h(ns, "b") == 5.0
    assert m.session_cost_24h(ns, "zzz") == 0.0
    assert set(ns._SESS_COST["rows"]) == {"a", "b", "zzz"}


def test_sid_coerced_to_str(tmp_path):
    _write(tmp_path, [{"sid": "7", "ts": NOW, "cost_usd": 2}, {"sid": 7, "ts": NOW, "cost_usd": 1}])
    ns = _ns(tmp_path)
    assert m.session_cost_24h(ns, 7) == 3.0


def test_rounding_8_places(tmp_path):
    _write(tmp_path, [{"sid": "a", "ts": NOW, "cost_usd": 0.123456789123}])
    assert m.session_cost_24h(_ns(tmp_path), "a") == 0.12345679


def test_malformed_values_default_zero(tmp_path):
    rows = [
        {"sid": "a", "ts": NOW, "cost_usd": None},
        {"sid": "a", "ts": NOW, "cost_usd": "1.5"},
        {"sid": "a", "ts": None, "cost_usd": 100},  # ts 0 -> far outside window
        {"sid": "a", "ts": NOW, "cost_usd": 0},
    ]
    _write(tmp_path, rows)
    assert m.session_cost_24h(_ns(tmp_path), "a") == 1.5


def test_bad_value_aborts_remaining_chunk(tmp_path):
    rows = [
        {"sid": "a", "ts": NOW, "cost_usd": 1},
        {"sid": "a", "ts": "oops", "cost_usd": 1},  # float() raises, not caught per-line
        {"sid": "a", "ts": NOW, "cost_usd": 1},
    ]
    _write(tmp_path, rows)
    ns = _ns(tmp_path)
    r = m.session_cost_24h(ns, "a")  # swallowed by outer except
    assert r == 1.0
    assert ns._SESS_COST["off"] > 0


def test_boundary_cutoff_inclusive(tmp_path):
    rows = [
        {"sid": "a", "ts": NOW - 86400, "cost_usd": 1},       # exactly on cutoff: kept
        {"sid": "a", "ts": NOW - 86400 - 0.5, "cost_usd": 10},  # just outside: dropped
        {"sid": "a", "ts": NOW + 100, "cost_usd": 2},          # future: kept
    ]
    _write(tmp_path, rows)
    assert m.session_cost_24h(_ns(tmp_path), "a") == 3.0


def test_window_default_from_ns(tmp_path):
    _write(tmp_path, [{"sid": "a", "ts": NOW - 100, "cost_usd": 1}, {"sid": "a", "ts": NOW - 5, "cost_usd": 2}])
    assert m.session_cost_24h(_ns(tmp_path, window=50), "a") == 2.0


def test_window_custom_and_zero_falls_back(tmp_path):
    rows = [{"sid": "a", "ts": NOW - 100, "cost_usd": 1}, {"sid": "a", "ts": NOW - 5, "cost_usd": 2}]
    _write(tmp_path, rows)
    assert m.session_cost_24h(_ns(tmp_path), "a", window_s=10) == 2.0
    assert m.session_cost_24h(_ns(tmp_path), "a", window_s=0) == 3.0
    assert m.session_cost_24h(_ns(tmp_path), "a", window_s="50") == 2.0


def test_window_negative_excludes_all_past(tmp_path):
    _write(tmp_path, [{"sid": "a", "ts": NOW - 1, "cost_usd": 1}, {"sid": "a", "ts": NOW + 5, "cost_usd": 4}])
    assert m.session_cost_24h(_ns(tmp_path), "a", window_s=-1) == 4.0


def test_window_invalid_raises(tmp_path):
    with pytest.raises(ValueError):
        m.session_cost_24h(_ns(tmp_path), "a", window_s="abc")


def test_incremental_read_only_new_lines(tmp_path):
    p = _write(tmp_path, [{"sid": "a", "ts": NOW, "cost_usd": 1}])
    ns = _ns(tmp_path)
    assert m.session_cost_24h(ns, "a") == 1.0
    off1 = ns._SESS_COST["off"]
    assert off1 == p.stat().st_size
    with open(p, "ab") as f:
        f.write((_json.dumps({"sid": "a", "ts": NOW, "cost_usd": 2}) + "\n").encode())
    assert m.session_cost_24h(ns, "a") == 3.0
    assert ns._SESS_COST["off"] > off1
    # no re-read: second call same total
    assert m.session_cost_24h(ns, "a") == 3.0


def test_partial_trailing_line_not_consumed(tmp_path):
    line = _json.dumps({"sid": "a", "ts": NOW, "cost_usd": 1}) + "\n"
    partial = '{"sid":"a","ts":1'
    p = _write(tmp_path, None, raw=line + partial)
    ns = _ns(tmp_path)
    assert m.session_cost_24h(ns, "a") == 1.0
    assert ns._SESS_COST["off"] == len(line)
    with open(p, "ab") as f:
        f.write(b'000000,"cost_usd":4}\n')
    assert m.session_cost_24h(ns, "a") == 5.0


def test_no_newline_at_all_nothing_read(tmp_path):
    _write(tmp_path, None, raw=b'{"sid":"a","ts":1,"cost_usd":1}')
    ns = _ns(tmp_path)
    assert m.session_cost_24h(ns, "a") == 0.0
    assert ns._SESS_COST["off"] == 0


def test_truncate_rotation_resets(tmp_path):
    p = _write(tmp_path, [{"sid": "a", "ts": NOW, "cost_usd": 9}, {"sid": "a", "ts": NOW, "cost_usd": 9}])
    ns = _ns(tmp_path)
    assert m.session_cost_24h(ns, "a") == 18.0
    p.write_text(_json.dumps({"sid": "a", "ts": NOW, "cost_usd": 1}) + "\n")
    assert m.session_cost_24h(ns, "a") == 1.0


def test_file_removed_after_read_resets(tmp_path):
    p = _write(tmp_path, [{"sid": "a", "ts": NOW, "cost_usd": 3}])
    ns = _ns(tmp_path)
    assert m.session_cost_24h(ns, "a") == 3.0
    p.unlink()
    assert m.session_cost_24h(ns, "a") == 0.0
    assert ns._SESS_COST["off"] == 0


def test_expired_rows_pruned_from_state(tmp_path):
    _write(tmp_path, [{"sid": "a", "ts": NOW - 1000, "cost_usd": 1}, {"sid": "a", "ts": NOW, "cost_usd": 2}])
    ns = _ns(tmp_path)
    assert m.session_cost_24h(ns, "a", window_s=100) == 2.0
    assert ns._SESS_COST["rows"]["a"] == [(NOW, 2.0)]


def test_oversize_rows_compaction(tmp_path):
    _write(tmp_path, [{"sid": "a", "ts": NOW, "cost_usd": 1}])
    ns = _ns(tmp_path)
    ns._SESS_COST["rows"]["old"] = [(0.0, 1.0)] * 300001
    ns._SESS_COST["rows"]["empty"] = []
    assert m.session_cost_24h(ns, "a") == 1.0
    assert ns._SESS_COST["rows"] == {"a": [(NOW, 1.0)]}


def test_lock_held_during_work_and_released(tmp_path):
    _write(tmp_path, [{"sid": "a", "ts": NOW, "cost_usd": 1}])
    lock = _CountLock()
    seen = []
    orig = _os.path.getsize

    class _Os:
        path = types.SimpleNamespace(
            join=_os.path.join,
            getsize=lambda p: (seen.append(lock.held), orig(p))[1],
        )

    ns = _ns(tmp_path, lock=lock, os=_Os)
    assert m.session_cost_24h(ns, "a") == 1.0
    assert (lock.enter, lock.exit, lock.held) == (1, 1, False)
    assert seen == [False]  # getsize happens before lock


def test_lock_released_on_exception(tmp_path):
    lock = _CountLock()
    ns = _ns(tmp_path, lock=lock)
    ns._SESS_COST["rows"] = {"a": [("bad",)]}  # (now - "bad") -> TypeError in filter
    ns._SESS_COST["rows"]["a"] = [("x", 1.0)]
    with pytest.raises(TypeError):
        m.session_cost_24h(ns, "a")
    assert (lock.enter, lock.exit) == (1, 1)


def test_getsize_error_treated_as_zero(tmp_path):
    class _Os:
        path = types.SimpleNamespace(join=_os.path.join, getsize=lambda p: (_ for _ in ()).throw(OSError("x")))

    ns = _ns(tmp_path, os=_Os)
    assert m.session_cost_24h(ns, "a") == 0.0


def test_open_error_swallowed(tmp_path):
    _write(tmp_path, [{"sid": "a", "ts": NOW, "cost_usd": 1}])
    ns = _ns(tmp_path)

    class _Os:
        path = _os.path

    # force open failure by making the path a directory-like impossibility: patch via json stub raising nothing;
    # instead point data root to a path whose usage.jsonl is a directory
    d = tmp_path / "x" / "out" / "usage.jsonl"
    d.mkdir(parents=True)
    ns2 = _ns(tmp_path, _data_root=lambda: str(tmp_path / "x"))
    assert m.session_cost_24h(ns2, "a") == 0.0


def test_data_root_path_used(tmp_path):
    calls = []
    ns = _ns(tmp_path, _data_root=lambda: (calls.append(1), str(tmp_path))[1])
    m.session_cost_24h(ns, "a")
    assert calls == [1]


def test_json_stub_used(tmp_path):
    _write(tmp_path, None, raw=b"x\ny\n")
    seen = []

    class _J:
        @staticmethod
        def loads(s):
            seen.append(s)
            return {"sid": "a", "ts": NOW, "cost_usd": 0.25}

    ns = _ns(tmp_path, json=_J)
    assert m.session_cost_24h(ns, "a") == 0.5
    assert seen == ["x", "y"]


def test_wrapper_default_window_none_and_forwarding(monkeypatch):
    calls = []

    def fake(h, sid, window_s=None):
        calls.append((h, sid, window_s))
        return 1.25

    monkeypatch.setattr(g, "_session_cost_24h_core", fake)
    assert g._session_cost_24h("s") == 1.25
    assert g._session_cost_24h("s2", window_s=60) == 1.25
    assert g._session_cost_24h("s3", 5) == 1.25
    assert calls[0][1:] == ("s", None) and calls[0][0] is g
    assert calls[1][1:] == ("s2", 60)
    assert calls[2][1:] == ("s3", 5)


def test_wrapper_live_namespace_integration(tmp_path, monkeypatch):
    _write(tmp_path, [{"sid": "w", "ts": NOW, "cost_usd": 0.75}])
    monkeypatch.setattr(g, "_data_root", lambda: str(tmp_path))
    monkeypatch.setattr(g, "_SESS_COST", {"off": 0, "rows": {}})
    monkeypatch.setattr(g.time, "time", lambda: NOW)
    assert g._session_cost_24h("w") == 0.75
    assert g._session_cost_24h("w", window_s=None) == 0.75
    assert g._session_cost_24h("") == 0.0
