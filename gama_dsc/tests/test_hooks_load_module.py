"""Offline characterization tests for gama_hooks_load and its harness wrapper."""
import json as _json
import os as _os
import threading
import types

import pytest

import gama_hooks_load as m
import gama_harness as g


def _ns(tmp_path, files=None, safe=False, norm=None, cache=None, lock=None):
    """Fake harness namespace with all 9 deps."""
    logs = []
    files = list(files or [])
    calls = {"paths": 0, "norm": [], "safe": 0}

    def _paths():
        calls["paths"] += 1
        return files

    def _norm(raw, source=None):
        calls["norm"].append((raw, source))
        return raw

    def _safe():
        calls["safe"] += 1
        return safe

    ns = types.SimpleNamespace(
        HOOKS_FILE=str(tmp_path / "hooks.json"),
        _HOOKS_CACHE=cache if cache is not None else {},
        _HOOKS_LOCK=lock if lock is not None else threading.RLock(),
        _hooks_norm=norm or _norm,
        _hooks_paths=_paths,
        _safe_mode_on=_safe,
        json=_json,
        log=lambda msg, lvl="info": logs.append((msg, lvl)),
        os=_os,
    )
    ns.logs = logs
    ns.calls = calls
    return ns


def _write(p, obj):
    p.write_text(_json.dumps(obj), encoding="utf-8")
    return str(p)


def test_safe_mode_returns_empty_dict_without_touching_lock_or_paths(tmp_path):
    class BoomLock:
        def __enter__(self):
            raise AssertionError("lock used")

        def __exit__(self, *a):
            return False

    ns = _ns(tmp_path, safe=True, lock=BoomLock())
    assert m.hooks_load(ns) == {}
    assert ns.calls["paths"] == 0
    assert ns._HOOKS_CACHE == {}


def test_no_files_returns_empty_dict_and_updates_cache(tmp_path):
    ns = _ns(tmp_path, files=[])
    r = m.hooks_load(ns)
    assert r == {}
    assert ns._HOOKS_CACHE == {"mtime": (), "data": {}, "path": ns.HOOKS_FILE,
                               "paths": [], "error": ""}


def test_missing_file_skipped_with_none_mtime_sig(tmp_path):
    p = str(tmp_path / "nope.json")
    ns = _ns(tmp_path, files=[(p, "ws", False)])
    assert m.hooks_load(ns) == {}
    assert ns._HOOKS_CACHE["mtime"] == ((p, None),)
    assert ns._HOOKS_CACHE["paths"] == [p]
    assert ns._HOOKS_CACHE["error"] == ""
    assert ns.calls["norm"] == []


def test_loads_and_passes_source_keyword(tmp_path):
    p = _write(tmp_path / "h.json", {"pre": [{"cmd": "a"}]})
    ns = _ns(tmp_path, files=[(p, "workspace", False)])
    r = m.hooks_load(ns)
    assert r == {"pre": [{"cmd": "a"}]}
    assert ns.calls["norm"] == [({"pre": [{"cmd": "a"}]}, "workspace")]
    assert ns._HOOKS_CACHE["data"] is r
    assert ns._HOOKS_CACHE["error"] == ""


def test_merges_multiple_files_in_order_and_skips_empty_chains(tmp_path):
    p1 = _write(tmp_path / "a.json", {"pre": [1], "post": []})
    p2 = _write(tmp_path / "b.json", {"pre": [2], "stop": [3]})
    ns = _ns(tmp_path, files=[(p1, "ws", False), (p2, "user", False)])
    r = m.hooks_load(ns)
    assert r == {"pre": [1, 2], "stop": [3]}
    assert "post" not in r
    assert [c[1] for c in ns.calls["norm"]] == ["ws", "user"]
    assert ns._HOOKS_CACHE["paths"] == [p1, p2]


def test_missing_file_among_existing_is_skipped(tmp_path):
    p1 = str(tmp_path / "gone.json")
    p2 = _write(tmp_path / "b.json", {"pre": [2]})
    ns = _ns(tmp_path, files=[(p1, "ws", False), (p2, "user", False)])
    assert m.hooks_load(ns) == {"pre": [2]}
    assert ns._HOOKS_CACHE["mtime"][0] == (p1, None)


def test_cache_hit_returns_same_object_without_reading(tmp_path):
    p = _write(tmp_path / "h.json", {"pre": [1]})
    ns = _ns(tmp_path, files=[(p, "ws", False)])
    r1 = m.hooks_load(ns)
    r2 = m.hooks_load(ns)
    assert r2 is r1
    assert len(ns.calls["norm"]) == 1


def test_cache_miss_when_mtime_changes(tmp_path):
    f = tmp_path / "h.json"
    p = _write(f, {"pre": [1]})
    ns = _ns(tmp_path, files=[(p, "ws", False)])
    assert m.hooks_load(ns) == {"pre": [1]}
    _write(f, {"pre": [9]})
    st = _os.stat(p)
    _os.utime(p, (st.st_atime, st.st_mtime + 10))
    assert m.hooks_load(ns) == {"pre": [9]}
    assert len(ns.calls["norm"]) == 2


def test_force_bypasses_cache(tmp_path):
    p = _write(tmp_path / "h.json", {"pre": [1]})
    ns = _ns(tmp_path, files=[(p, "ws", False)])
    r1 = m.hooks_load(ns)
    r2 = m.hooks_load(ns, force=True)
    assert r2 == r1 and r2 is not r1
    assert len(ns.calls["norm"]) == 2


def test_cache_ignored_when_data_not_dict(tmp_path):
    p = _write(tmp_path / "h.json", {"pre": [1]})
    sig = ((p, _os.path.getmtime(p)),)
    cache = {"mtime": sig, "data": ["bad"]}
    ns = _ns(tmp_path, files=[(p, "ws", False)], cache=cache)
    assert m.hooks_load(ns) == {"pre": [1]}
    assert len(ns.calls["norm"]) == 1


def test_cache_data_none_not_hit(tmp_path):
    p = _write(tmp_path / "h.json", {"pre": [1]})
    sig = ((p, _os.path.getmtime(p)),)
    ns = _ns(tmp_path, files=[(p, "ws", False)], cache={"mtime": sig, "data": None})
    assert m.hooks_load(ns) == {"pre": [1]}


def test_cache_hit_with_empty_dict_data(tmp_path):
    p = _write(tmp_path / "h.json", {"pre": [1]})
    sig = ((p, _os.path.getmtime(p)),)
    sentinel = {}
    ns = _ns(tmp_path, files=[(p, "ws", False)], cache={"mtime": sig, "data": sentinel})
    assert m.hooks_load(ns) is sentinel
    assert ns.calls["norm"] == []


def test_malformed_json_falls_back_to_last_good_and_logs_warn(tmp_path):
    f = tmp_path / "h.json"
    p = _write(f, {"pre": [1]})
    ns = _ns(tmp_path, files=[(p, "ws", False)])
    good = m.hooks_load(ns)
    f.write_text("{not json", encoding="utf-8")
    st = _os.stat(p)
    _os.utime(p, (st.st_atime, st.st_mtime + 10))
    r = m.hooks_load(ns)
    assert r == good == {"pre": [1]}
    assert len(ns.logs) == 1
    msg, lvl = ns.logs[0]
    assert lvl == "warn"
    assert msg.startswith("HOOKS_V1: hooks.json nevalidan (ws: ")
    assert ns._HOOKS_CACHE["error"].startswith("ws: ")
    assert len(ns._HOOKS_CACHE["error"]) <= len("ws: ") + 120


def test_malformed_json_without_previous_cache_returns_empty_dict(tmp_path):
    p = str(tmp_path / "h.json")
    (tmp_path / "h.json").write_text("][", encoding="utf-8")
    ns = _ns(tmp_path, files=[(p, "user", False)])
    assert m.hooks_load(ns) == {}
    assert ns._HOOKS_CACHE["data"] == {}
    assert ns._HOOKS_CACHE["error"].startswith("user: ")


def test_error_breaks_loop_and_discards_partial_merge(tmp_path):
    p1 = _write(tmp_path / "a.json", {"pre": [1]})
    p2 = str(tmp_path / "b.json")
    (tmp_path / "b.json").write_text("oops", encoding="utf-8")
    p3 = _write(tmp_path / "c.json", {"pre": [3]})
    ns = _ns(tmp_path, files=[(p1, "a", False), (p2, "b", False), (p3, "c", False)],
             cache={"data": {"old": [0]}})
    r = m.hooks_load(ns)
    assert r == {"old": [0]}
    assert [c[1] for c in ns.calls["norm"]] == ["a"]  # c never reached
    assert ns._HOOKS_CACHE["error"].startswith("b: ")


def test_norm_exception_is_handled_like_bad_json(tmp_path):
    p = _write(tmp_path / "h.json", {"pre": [1]})

    def bad_norm(raw, source=None):
        raise ValueError("x" * 500)

    ns = _ns(tmp_path, files=[(p, "ws", False)], norm=bad_norm)
    assert m.hooks_load(ns) == {}
    assert ns._HOOKS_CACHE["error"] == "ws: " + "x" * 120
    assert ns.logs[0][1] == "warn"


def test_paths_error_propagates_and_cache_untouched(tmp_path):
    ns = _ns(tmp_path)

    def boom():
        raise RuntimeError("paths")

    ns._hooks_paths = boom
    with pytest.raises(RuntimeError):
        m.hooks_load(ns)
    assert ns._HOOKS_CACHE == {}


def test_chmod_applied_when_flag_true(tmp_path):
    p = _write(tmp_path / "h.json", {"pre": [1]})
    _os.chmod(p, 0o644)
    ns = _ns(tmp_path, files=[(p, "ws", True)])
    m.hooks_load(ns)
    assert _os.stat(p).st_mode & 0o777 == 0o600


def test_chmod_not_applied_when_flag_false(tmp_path):
    p = _write(tmp_path / "h.json", {"pre": [1]})
    _os.chmod(p, 0o644)
    ns = _ns(tmp_path, files=[(p, "ws", False)])
    m.hooks_load(ns)
    assert _os.stat(p).st_mode & 0o777 == 0o644


def test_chmod_failure_is_swallowed(tmp_path):
    p = _write(tmp_path / "h.json", {"pre": [1]})

    class FakeOs:
        path = _os.path

        @staticmethod
        def chmod(*a):
            raise PermissionError("no")

    ns = _ns(tmp_path, files=[(p, "ws", True)])
    ns.os = FakeOs
    assert m.hooks_load(ns) == {"pre": [1]}
    assert ns.logs == []


def test_getmtime_exception_gives_none_sig_and_skips(tmp_path):
    class FakeOs:
        class path:
            @staticmethod
            def getmtime(p):
                raise OSError("x")

    ns = _ns(tmp_path, files=[("/x/y.json", "ws", False)])
    ns.os = FakeOs
    assert m.hooks_load(ns) == {}
    assert ns._HOOKS_CACHE["mtime"] == (("/x/y.json", None),)


def test_lock_held_during_load_and_released_after(tmp_path):
    events = []

    class Lock:
        def __enter__(self):
            events.append("enter")

        def __exit__(self, *a):
            events.append("exit")
            return False

    ns = _ns(tmp_path, lock=Lock())
    orig = ns._hooks_paths

    def paths():
        events.append("paths")
        return orig()

    ns._hooks_paths = paths
    m.hooks_load(ns)
    assert events == ["enter", "paths", "exit"]


def test_lock_released_on_exception(tmp_path):
    lock = threading.Lock()
    ns = _ns(tmp_path, lock=lock)
    ns._hooks_paths = lambda: (_ for _ in ()).throw(RuntimeError("x"))
    with pytest.raises(RuntimeError):
        m.hooks_load(ns)
    assert lock.acquire(blocking=False)
    lock.release()


def test_cache_hit_still_acquires_lock(tmp_path):
    count = []

    class Lock:
        def __enter__(self):
            count.append(1)

        def __exit__(self, *a):
            return False

    ns = _ns(tmp_path, lock=Lock())
    m.hooks_load(ns)
    m.hooks_load(ns)
    assert len(count) == 2


def test_no_log_on_success(tmp_path):
    p = _write(tmp_path / "h.json", {"pre": [1]})
    ns = _ns(tmp_path, files=[(p, "ws", False)])
    m.hooks_load(ns)
    assert ns.logs == []


def test_wrapper_default_force_false(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "_hooks_load_core",
                        lambda h, force=False: seen.append((h, force)) or {"k": 1})
    assert g._hooks_load() == {"k": 1}
    assert seen[0][0] is __import__("sys").modules[g.__name__]
    assert seen[0][1] is False


def test_wrapper_forwards_force_keyword(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "_hooks_load_core",
                        lambda h, **kw: seen.append(kw) or None)
    assert g._hooks_load(force=True) is None
    assert g._hooks_load(True) is None
    assert seen == [{"force": True}, {"force": True}]


def test_wrapper_safe_mode_end_to_end(monkeypatch):
    monkeypatch.setattr(g, "_safe_mode_on", lambda: True)
    assert g._hooks_load() == {}
    assert g._hooks_load(force=True) == {}
