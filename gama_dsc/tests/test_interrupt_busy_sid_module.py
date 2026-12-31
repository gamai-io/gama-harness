"""Offline characterization tests for gama_interrupt_busy_sid and its wrapper."""
import threading
import types

import pytest

import gama_interrupt_busy_sid as m
import gama_harness as g


class _OS:
    def __init__(self, errors=None):
        self.removed = []
        self.errors = errors or {}

    def remove(self, p):
        self.removed.append(p)
        if p in self.errors:
            raise self.errors[p]


class _SK:
    """Fake lock recording acquire calls."""

    def __init__(self, locked=False, results=(True,), error=None):
        self._locked = locked
        self.results = list(results)
        self.error = error
        self.calls = []

    def locked(self):
        return self._locked

    def acquire(self, *a, **kw):
        self.calls.append((a, kw))
        if self.error:
            raise self.error
        return self.results.pop(0) if self.results else False


def _ns(tmp_path, flags=None, os_=None, stop_error=None, legacy=None, legacy_error=None):
    logs = []
    calls = {"stop": [], "legacy": []}

    def stop_file(sid):
        calls["stop"].append(sid)
        if stop_error:
            raise stop_error
        return str(tmp_path / ("stop_%s" % sid))

    def stop_file_legacy(sid):
        calls["legacy"].append(sid)
        if legacy_error:
            raise legacy_error
        return legacy

    ns = types.SimpleNamespace(
        _STOP_FLAGS={} if flags is None else flags,
        _STOP_FLAGS_LOCK=threading.Lock(),
        _stop_file=stop_file,
        _stop_file_legacy=stop_file_legacy,
        log=logs.append,
        os=os_ if os_ is not None else _OS(),
    )
    return ns, logs, calls


def test_sk_none_returns_true(tmp_path):
    ns, logs, calls = _ns(tmp_path)
    assert m.interrupt_busy_sid(ns, "s", None) is True
    assert logs == [] and calls["stop"] == []


def test_unlocked_acquires_and_clears_flag(tmp_path):
    ns, logs, calls = _ns(tmp_path, flags={"s1": True, "other": True})
    sk = _SK(locked=False, results=(True,))
    assert m.interrupt_busy_sid(ns, "s1", sk, timeout=2.0) is True
    assert sk.calls == [((), {"timeout": 2.0})]
    assert ns._STOP_FLAGS == {"other": True}
    assert logs == [] and calls["stop"] == []


def test_unlocked_acquire_fail_returns_false_keeps_flag(tmp_path):
    ns, _, _ = _ns(tmp_path, flags={"s1": True})
    sk = _SK(locked=False, results=(False,))
    assert m.interrupt_busy_sid(ns, "s1", sk) is False
    assert ns._STOP_FLAGS == {"s1": True}


@pytest.mark.parametrize("timeout,expected", [(0, 0.05), (-5, 0.05), (0.01, 0.05), (3, 3.0), ("2.5", 2.5)])
def test_unlocked_timeout_clamped(tmp_path, timeout, expected):
    ns, _, _ = _ns(tmp_path)
    sk = _SK(locked=False)
    m.interrupt_busy_sid(ns, "s", sk, timeout=timeout)
    assert sk.calls[0][1]["timeout"] == expected


def test_unlocked_invalid_timeout_returns_true(tmp_path):
    ns, _, _ = _ns(tmp_path)
    sk = _SK(locked=False)
    assert m.interrupt_busy_sid(ns, "s", sk, timeout="abc") is True
    assert sk.calls == []
    assert m.interrupt_busy_sid(ns, "s", sk, timeout=None) is True


@pytest.mark.parametrize("sid", [None, "", 0])
def test_unlocked_falsy_sid_pops_empty_key(tmp_path, sid):
    ns, _, _ = _ns(tmp_path, flags={"": True, "x": True})
    assert m.interrupt_busy_sid(ns, sid, _SK(locked=False)) is True
    assert ns._STOP_FLAGS == {"x": True}


def test_unlocked_flags_pop_error_swallowed(tmp_path):
    class Bad:
        def pop(self, *a):
            raise RuntimeError("x")

    ns, _, _ = _ns(tmp_path)
    ns._STOP_FLAGS = Bad()
    assert m.interrupt_busy_sid(ns, "s", _SK(locked=False)) is True


def test_unlocked_acquire_raises_returns_true(tmp_path):
    ns, _, _ = _ns(tmp_path)
    assert m.interrupt_busy_sid(ns, "s", _SK(locked=False, error=RuntimeError("b"))) is True


def test_locked_sets_flag_writes_file_logs_and_cleans(tmp_path):
    os_ = _OS()
    ns, logs, calls = _ns(tmp_path, os_=os_, legacy="/legacy/s1")
    seen = {}
    sk = _SK(locked=True, results=(True,))
    orig = sk.acquire

    def acq(*a, **kw):
        seen["flag"] = ns._STOP_FLAGS.get("s1")
        seen["content"] = (tmp_path / "stop_s1").read_text(encoding="utf-8")
        return orig(*a, **kw)

    sk.acquire = acq
    assert m.interrupt_busy_sid(ns, "s1", sk, timeout=1.5) is True
    assert seen == {"flag": True, "content": "interrupt new message\n"}
    assert sk.calls == [((), {"timeout": 1.5})]
    assert logs == ["NEW_MSG_INTERRUPT_V1: sid=s1 - prekidam prethodni zahtjev"]
    assert "s1" not in ns._STOP_FLAGS
    assert os_.removed == [str(tmp_path / "stop_s1"), "/legacy/s1"]
    assert calls["stop"] == ["s1", "s1"] and calls["legacy"] == ["s1"]


def test_locked_timeout_returns_false_flag_stays(tmp_path):
    os_ = _OS()
    ns, logs, _ = _ns(tmp_path, os_=os_)
    sk = _SK(locked=True, results=(False,))
    assert m.interrupt_busy_sid(ns, "s1", sk) is False
    assert ns._STOP_FLAGS == {"s1": True}
    assert os_.removed == []
    assert len(logs) == 1
    assert (tmp_path / "stop_s1").exists()


def test_locked_raw_timeout_passed_through(tmp_path):
    ns, _, _ = _ns(tmp_path)
    sk = _SK(locked=True, results=(False,))
    m.interrupt_busy_sid(ns, "s", sk, timeout=0)
    assert sk.calls[0][1]["timeout"] == 0


@pytest.mark.parametrize("sid", [None, ""])
def test_locked_empty_sid_no_flag_no_file(tmp_path, sid):
    ns, logs, calls = _ns(tmp_path, legacy=None)
    sk = _SK(locked=True, results=(True,))
    assert m.interrupt_busy_sid(ns, sid, sk) is True
    assert ns._STOP_FLAGS == {}
    assert logs == ["NEW_MSG_INTERRUPT_V1: sid= - prekidam prethodni zahtjev"]
    # only cleanup call after acquire
    assert calls["stop"] == [""] and calls["legacy"] == [""]


def test_locked_unicode_sid_and_log_truncation(tmp_path):
    ns, logs, _ = _ns(tmp_path)
    sid = "šđčćž" * 10
    sk = _SK(locked=True, results=(False,))
    m.interrupt_busy_sid(ns, sid, sk)
    assert ns._STOP_FLAGS == {sid: True}
    assert logs == ["NEW_MSG_INTERRUPT_V1: sid=%s - prekidam prethodni zahtjev" % sid[:24]]
    assert len(sid[:24]) == 24


def test_locked_non_str_sid_stringified(tmp_path):
    ns, _, _ = _ns(tmp_path)
    m.interrupt_busy_sid(ns, 123, _SK(locked=True, results=(False,)))
    assert ns._STOP_FLAGS == {"123": True}


def test_locked_stop_file_error_swallowed_in_write(tmp_path):
    ns, logs, _ = _ns(tmp_path, stop_error=OSError("no"))
    sk = _SK(locked=True, results=(False,))
    assert m.interrupt_busy_sid(ns, "s", sk) is False
    assert ns._STOP_FLAGS == {"s": True}
    assert len(logs) == 1


def test_locked_stop_file_error_on_success_cleanup_still_true(tmp_path):
    ns, _, _ = _ns(tmp_path, stop_error=OSError("no"))
    sk = _SK(locked=True, results=(True,))
    assert m.interrupt_busy_sid(ns, "s", sk) is True
    assert "s" not in ns._STOP_FLAGS


def test_locked_write_to_missing_dir_swallowed(tmp_path):
    ns, _, _ = _ns(tmp_path)
    ns._stop_file = lambda sid: str(tmp_path / "nodir" / "f")
    assert m.interrupt_busy_sid(ns, "s", _SK(locked=True, results=(False,))) is False
    assert ns._STOP_FLAGS == {"s": True}


def test_locked_legacy_error_swallowed_returns_got(tmp_path):
    os_ = _OS()
    ns, _, calls = _ns(tmp_path, os_=os_, legacy_error=RuntimeError("x"))
    assert m.interrupt_busy_sid(ns, "s", _SK(locked=True, results=(True,))) is True
    assert calls["legacy"] == ["s"]
    assert os_.removed == []  # tuple evaluation failed before any remove


def test_locked_remove_errors_swallowed_each_path(tmp_path):
    p1 = str(tmp_path / "stop_s")
    os_ = _OS(errors={p1: OSError("gone")})
    ns, _, _ = _ns(tmp_path, os_=os_, legacy="/leg")
    assert m.interrupt_busy_sid(ns, "s", _SK(locked=True, results=(True,))) is True
    assert os_.removed == [p1, "/leg"]


def test_locked_falsy_paths_skipped(tmp_path):
    os_ = _OS()
    ns, _, _ = _ns(tmp_path, os_=os_, legacy="")
    ns._stop_file = lambda sid: ""
    assert m.interrupt_busy_sid(ns, "s", _SK(locked=True, results=(True,))) is True
    assert os_.removed == []


def test_locked_acquire_raises_returns_true(tmp_path):
    ns, _, _ = _ns(tmp_path)
    assert m.interrupt_busy_sid(ns, "s", _SK(locked=True, error=RuntimeError("b"))) is True


def test_log_error_returns_true(tmp_path):
    ns, _, _ = _ns(tmp_path)

    def bad(msg):
        raise RuntimeError("log")

    ns.log = bad
    sk = _SK(locked=True, results=(False,))
    assert m.interrupt_busy_sid(ns, "s", sk) is True
    assert sk.calls == []


def test_sk_without_locked_attr_returns_true(tmp_path):
    ns, _, _ = _ns(tmp_path)
    assert m.interrupt_busy_sid(ns, "s", object()) is True


def test_real_lock_free_then_held(tmp_path):
    ns, _, _ = _ns(tmp_path)
    lk = threading.Lock()
    assert m.interrupt_busy_sid(ns, "s", lk, timeout=0.1) is True
    assert lk.locked()
    # now held: interrupt times out, flag set, file written
    assert m.interrupt_busy_sid(ns, "s", lk, timeout=0.05) is False
    assert ns._STOP_FLAGS == {"s": True}
    assert (tmp_path / "stop_s").exists()
    lk.release()


def test_real_lock_released_by_other_thread(tmp_path):
    ns, _, _ = _ns(tmp_path)
    ns.os = _OS()
    lk = threading.Lock()
    lk.acquire()
    threading.Timer(0.05, lk.release).start()
    assert m.interrupt_busy_sid(ns, "s", lk, timeout=3.0) is True
    assert "s" not in ns._STOP_FLAGS
    lk.release()


def test_wrapper_default_timeout_and_forwarding(monkeypatch):
    calls = []

    def fake(h, sid, sk, timeout=None):
        calls.append((h, sid, sk, timeout))
        return "R"

    monkeypatch.setattr(g, "_interrupt_busy_sid_core", fake)
    assert g._interrupt_busy_sid("a", "k") == "R"
    assert g._interrupt_busy_sid("b", "k2", timeout=25.0) == "R"
    assert g._interrupt_busy_sid(sid="c", sk=None, timeout=1) == "R"
    assert calls[0][0] is g and calls[0][1:] == ("a", "k", 8.0)
    assert calls[1][1:] == ("b", "k2", 25.0)
    assert calls[2][1:] == ("c", None, 1)


def test_wrapper_module_function_identity():
    assert g._interrupt_busy_sid_core is m.interrupt_busy_sid


def test_wrapper_live_none_sk():
    assert g._interrupt_busy_sid("s", None) is True
