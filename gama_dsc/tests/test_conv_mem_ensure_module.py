"""Offline characterization tests for gama_conv_mem_ensure.conv_mem_ensure and harness wrapper g._conv_mem_ensure."""
import json
import os
import threading
import time
import types

import gama_harness as g
import gama_conv_mem_ensure as mod


def _ns(tmp_path, **over):
    calls = {"rewrite": 0}

    def _rewrite():
        calls["rewrite"] += 1

    h = types.SimpleNamespace(
        SESSIONS={},
        SESSIONS_LOCK=threading.Lock(),
        SESS_META={},
        _CONV_MEM_FILE=str(tmp_path / "conv_mem.jsonl"),
        _CONV_MEM_LOADED=[False],
        _CONV_MEM_LOCK=threading.Lock(),
        _CONV_MEM_SEQ=[0],
        _CONV_MEM_TURNS={},
        _conv_mem_clean=lambda t, n: str(t or "").strip()[:n],
        _conv_mem_key=lambda sid, u: "%s|%s" % (sid, u),
        _conv_mem_rewrite_locked=_rewrite,
        _conv_mem_skip_sid=lambda sid: str(sid).startswith("skip"),
        json=json,
        os=os,
        time=time,
        calls=calls,
    )
    for k, v in over.items():
        setattr(h, k, v)
    return h


def _write(h, lines):
    with open(h._CONV_MEM_FILE, "w", encoding="utf-8") as f:
        for ln in lines:
            f.write((ln if isinstance(ln, str) else json.dumps(ln)) + "\n")


def test_already_loaded_returns_immediately(tmp_path):
    h = _ns(tmp_path)
    h._CONV_MEM_LOADED[0] = True
    h._CONV_MEM_TURNS["x"] = {"keep": 1}
    h.SESSIONS["s"] = [{"role": "user", "content": "q"}, {"role": "assistant", "content": "a"}]
    assert mod.conv_mem_ensure(h) is None
    assert h._CONV_MEM_TURNS == {"x": {"keep": 1}}
    assert h.calls["rewrite"] == 0


def test_already_loaded_does_not_take_lock(tmp_path):
    h = _ns(tmp_path)
    h._CONV_MEM_LOADED[0] = True
    h._CONV_MEM_LOCK.acquire()
    try:
        mod.conv_mem_ensure(h)  # would deadlock if lock were taken
    finally:
        h._CONV_MEM_LOCK.release()


def test_loaded_flag_set_during_wait_skips_work(tmp_path):
    h = _ns(tmp_path)
    h._CONV_MEM_LOCK.acquire()
    t = threading.Thread(target=mod.conv_mem_ensure, args=(h,))
    t.start()
    time.sleep(0.05)
    h._CONV_MEM_LOADED[0] = True
    h._CONV_MEM_LOCK.release()
    t.join(5)
    assert not t.is_alive()
    assert h._CONV_MEM_TURNS == {}
    assert h._CONV_MEM_SEQ[0] == 0


def test_lock_released_after_run(tmp_path):
    h = _ns(tmp_path)
    mod.conv_mem_ensure(h)
    assert h._CONV_MEM_LOCK.acquire(False)
    h._CONV_MEM_LOCK.release()
    assert h._CONV_MEM_LOADED[0] is True


def test_missing_file_no_sessions(tmp_path):
    h = _ns(tmp_path)
    mod.conv_mem_ensure(h)
    assert h._CONV_MEM_TURNS == {}
    assert h._CONV_MEM_SEQ[0] == 0
    assert h._CONV_MEM_LOADED[0] is True
    assert h.calls["rewrite"] == 0


def test_load_valid_file(tmp_path):
    h = _ns(tmp_path)
    _write(h, [
        {"sid": "s1", "u": " hi ", "a": " yo ", "ts": 100.0, "topic": "T", "model": "m"},
        {"sid": "s2", "key": "custom", "u": "q", "a": "r", "ts": 1700000000000},
    ])
    mod.conv_mem_ensure(h)
    t = h._CONV_MEM_TURNS
    assert set(t) == {"s1|hi", "custom"}
    assert t["s1|hi"] == {"key": "s1|hi", "sid": "s1", "ts": 100.0, "u": "hi", "a": "yo",
                          "topic": "T", "model": "m", "seq": 1}
    assert t["custom"]["ts"] == 1700000000.0  # ms -> s
    assert t["custom"]["seq"] == 2
    assert h._CONV_MEM_SEQ[0] == 2
    assert h.calls["rewrite"] == 0  # file existed, nothing added


def test_missing_ts_uses_now(tmp_path):
    h = _ns(tmp_path)
    _write(h, [{"sid": "s", "u": "q", "a": "a"}])
    before = time.time()
    mod.conv_mem_ensure(h)
    assert before <= h._CONV_MEM_TURNS["s|q"]["ts"] <= time.time()


def test_corrupt_lines_and_invalid_entries_skipped(tmp_path):
    h = _ns(tmp_path)
    _write(h, [
        "not json {",
        "",
        "   ",
        "[1,2]",
        "123",
        {"u": "q", "a": "a"},                       # no sid
        {"sid": "skipme", "u": "q", "a": "a"},      # skip sid
        {"sid": "s", "u": "q", "a": ""},            # empty answer
        {"sid": "ok", "u": "q", "a": "a", "ts": 5},
    ])
    mod.conv_mem_ensure(h)
    assert list(h._CONV_MEM_TURNS) == ["ok|q"]
    assert h._CONV_MEM_SEQ[0] == 1


def test_field_truncation(tmp_path):
    h = _ns(tmp_path)
    _write(h, [{"sid": "s", "u": "u" * 3000, "a": "a" * 3000, "topic": "t" * 300,
                "model": "m" * 200, "ts": 1}])
    mod.conv_mem_ensure(h)
    (turn,) = h._CONV_MEM_TURNS.values()
    assert len(turn["u"]) == 2000 and len(turn["a"]) == 2000
    assert len(turn["topic"]) == 100
    assert len(turn["model"]) == 80


def test_duplicate_key_overwrites_but_seq_increments(tmp_path):
    h = _ns(tmp_path)
    _write(h, [{"sid": "s", "u": "q", "a": "first", "ts": 1},
               {"sid": "s", "u": "q", "a": "second", "ts": 2}])
    mod.conv_mem_ensure(h)
    assert len(h._CONV_MEM_TURNS) == 1
    assert h._CONV_MEM_TURNS["s|q"]["a"] == "second"
    assert h._CONV_MEM_TURNS["s|q"]["seq"] == 2
    assert h._CONV_MEM_SEQ[0] == 2


def test_file_read_error_is_swallowed(tmp_path):
    h = _ns(tmp_path)
    os.mkdir(h._CONV_MEM_FILE)  # isfile False -> treated as missing
    mod.conv_mem_ensure(h)
    assert h._CONV_MEM_LOADED[0] is True

    h2 = _ns(tmp_path)
    fake_os = types.SimpleNamespace(path=types.SimpleNamespace(isfile=lambda p: True))
    h2.os = fake_os
    h2._CONV_MEM_FILE = str(tmp_path / "nonexistent.jsonl")  # open raises
    mod.conv_mem_ensure(h2)
    assert h2._CONV_MEM_LOADED[0] is True
    assert h2._CONV_MEM_TURNS == {}
    assert h2.calls["rewrite"] == 0


def test_seed_from_sessions_missing_file_rewrites(tmp_path):
    h = _ns(tmp_path)
    h.SESSIONS["s1"] = [
        {"role": "user", "content": "first q"},
        {"role": "assistant", "content": "first a", "ts": 50, "model": "mm"},
        {"role": "user", "content": "second q"},
        {"role": "assistant", "content": "second a", "ts": 1500000000000},
    ]
    mod.conv_mem_ensure(h)
    t = h._CONV_MEM_TURNS
    assert set(t) == {"s1|first q", "s1|second q"}
    assert t["s1|first q"] == {"key": "s1|first q", "sid": "s1", "ts": 50.0, "u": "first q",
                               "a": "first a", "topic": "first q", "model": "mm", "seq": 1}
    assert t["s1|second q"]["topic"] == "first q"
    assert t["s1|second q"]["ts"] == 1500000000.0
    assert h._CONV_MEM_SEQ[0] == 2
    assert h.calls["rewrite"] == 1


def test_seed_with_existing_file_and_nothing_added_no_rewrite(tmp_path):
    h = _ns(tmp_path)
    _write(h, [{"sid": "s1", "u": "q", "a": "a", "ts": 1}])
    h.SESSIONS["s1"] = [{"role": "user", "content": "q"}, {"role": "assistant", "content": "a"}]
    mod.conv_mem_ensure(h)
    assert len(h._CONV_MEM_TURNS) == 1
    assert h._CONV_MEM_TURNS["s1|q"]["seq"] == 1  # file entry kept
    assert h.calls["rewrite"] == 0


def test_seed_added_with_existing_file_rewrites(tmp_path):
    h = _ns(tmp_path)
    _write(h, [{"sid": "s1", "u": "q", "a": "a", "ts": 1}])
    h.SESSIONS["s2"] = [{"role": "user", "content": "x"}, {"role": "assistant", "content": "y"}]
    mod.conv_mem_ensure(h)
    assert set(h._CONV_MEM_TURNS) == {"s1|q", "s2|x"}
    assert h._CONV_MEM_TURNS["s2|x"]["seq"] == 2
    assert h.calls["rewrite"] == 1


def test_seed_skip_sids_and_bad_messages(tmp_path):
    h = _ns(tmp_path)
    h.SESSIONS["skip1"] = [{"role": "user", "content": "q"}, {"role": "assistant", "content": "a"}]
    h.SESSIONS["s"] = [
        "junk",
        {"role": "assistant", "content": "orphan"},          # no prior user
        {"role": "user", "content": "q1"},
        {"role": "assistant", "content": ""},                # empty answer dropped
        {"role": "user", "content": [{"type": "text", "text": "multi"}, "x", {"text": "part"}]},
        {"role": "assistant", "content": [{"text": "ans"}]},
    ]
    mod.conv_mem_ensure(h)
    assert list(h._CONV_MEM_TURNS) == ["s|multi part"]
    t = h._CONV_MEM_TURNS["s|multi part"]
    assert t["topic"] == "q1"
    assert t["a"] == "ans"
    assert h.calls["rewrite"] == 1


def test_seed_does_not_duplicate_existing_key(tmp_path):
    h = _ns(tmp_path)
    _write(h, [{"sid": "s", "u": "q", "a": "from file", "ts": 1}])
    h.SESSIONS["s"] = [{"role": "user", "content": "q"}, {"role": "assistant", "content": "from mem"}]
    mod.conv_mem_ensure(h)
    assert h._CONV_MEM_TURNS["s|q"]["a"] == "from file"


def test_seed_ts_from_meta_and_fallback(tmp_path):
    h = _ns(tmp_path)
    h.SESSIONS["s"] = [{"role": "user", "content": "q"}, {"role": "assistant", "content": "a"}]
    h.SESS_META["s"] = {"ts": 2000000000000}
    mod.conv_mem_ensure(h)
    assert h._CONV_MEM_TURNS["s|q"]["ts"] == 2000000000.0

    h2 = _ns(tmp_path)
    h2.SESSIONS["s"] = [{"role": "user", "content": "q"}, {"role": "assistant", "content": "a"}]
    before = time.time()
    mod.conv_mem_ensure(h2)
    assert before <= h2._CONV_MEM_TURNS["s|q"]["ts"] <= time.time()


def test_sess_meta_not_dict_tolerated(tmp_path):
    h = _ns(tmp_path, SESS_META=None)
    h.SESSIONS["s"] = [{"role": "user", "content": "q"}, {"role": "assistant", "content": "a"}]
    mod.conv_mem_ensure(h)
    assert "s|q" in h._CONV_MEM_TURNS


def test_sessions_snapshot_error_swallowed(tmp_path):
    class Bad:
        def items(self):
            raise RuntimeError("boom")

    h = _ns(tmp_path, SESSIONS=Bad())
    mod.conv_mem_ensure(h)
    assert h._CONV_MEM_LOADED[0] is True
    assert h._CONV_MEM_TURNS == {}


def test_state_updates_clear_existing_turns_in_place(tmp_path):
    h = _ns(tmp_path)
    turns = h._CONV_MEM_TURNS
    turns["stale"] = {"x": 1}
    h._CONV_MEM_SEQ[0] = 99
    _write(h, [{"sid": "s", "u": "q", "a": "a", "ts": 1}])
    mod.conv_mem_ensure(h)
    assert h._CONV_MEM_TURNS is turns
    assert "stale" not in turns
    assert h._CONV_MEM_SEQ[0] == 1


def test_second_call_is_noop(tmp_path):
    h = _ns(tmp_path)
    h.SESSIONS["s"] = [{"role": "user", "content": "q"}, {"role": "assistant", "content": "a"}]
    mod.conv_mem_ensure(h)
    mod.conv_mem_ensure(h)
    assert h.calls["rewrite"] == 1
    assert h._CONV_MEM_SEQ[0] == 1


def test_rewrite_called_while_lock_held(tmp_path):
    h = _ns(tmp_path)
    held = []
    h._conv_mem_rewrite_locked = lambda: held.append(h._CONV_MEM_LOCK.locked())
    h.SESSIONS["s"] = [{"role": "user", "content": "q"}, {"role": "assistant", "content": "a"}]
    mod.conv_mem_ensure(h)
    assert held == [True]


def test_rewrite_error_propagates(tmp_path):
    h = _ns(tmp_path)

    def boom():
        raise RuntimeError("rw")

    h._conv_mem_rewrite_locked = boom
    h.SESSIONS["s"] = [{"role": "user", "content": "q"}, {"role": "assistant", "content": "a"}]
    try:
        mod.conv_mem_ensure(h)
        raised = False
    except RuntimeError:
        raised = True
    assert raised
    assert h._CONV_MEM_LOADED[0] is True
    assert h._CONV_MEM_LOCK.acquire(False)
    h._CONV_MEM_LOCK.release()


def test_wrapper_forwards_live_harness(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "_conv_mem_ensure_core", lambda harness: seen.append(harness) or "r")
    assert g._conv_mem_ensure() == "r"
    assert len(seen) == 1
    assert seen[0] is g
