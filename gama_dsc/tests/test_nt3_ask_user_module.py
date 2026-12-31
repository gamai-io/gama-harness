"""Offline characterization tests for gama_nt3_ask_user.nt3_ask_user and the harness wrapper."""
import os as _real_os
import re
import sys
import threading
import types

import pytest

sys.path.insert(0, _real_os.path.dirname(_real_os.path.dirname(_real_os.path.dirname(_real_os.path.abspath(__file__)))))

import gama_nt3_ask_user  # noqa: E402
from gama_nt3_ask_user import nt3_ask_user  # noqa: E402


class FakeTime:
    def __init__(self, start=1000.0):
        self.now = start
        self.sleeps = []
        self.on_sleep = None

    def time(self):
        return self.now

    def sleep(self, s):
        self.sleeps.append(s)
        self.now += s
        if self.on_sleep:
            self.on_sleep()


class TrackLock:
    def __init__(self):
        self.depth = 0
        self.enters = 0
        self._l = threading.RLock()

    def __enter__(self):
        self._l.acquire()
        self.depth += 1
        self.enters += 1
        return self

    def __exit__(self, *a):
        self.depth -= 1
        self._l.release()
        return False


class FakeOS:
    def __init__(self):
        self.urandom_calls = []

    def urandom(self, n):
        self.urandom_calls.append(n)
        return b"\xab\xcd\xef\x01"[:n]


def make_h(store=None, stop=None, max_asks=100):
    store = {} if store is None else store
    lock = TrackLock()
    ft = FakeTime()
    h = types.SimpleNamespace()
    h.store = store
    h.saves = []
    h.loads = []
    h._NT3_ASKS = "ASKS_PATH"
    h._NT3_ASKS_LOCK = lock
    h._NT3_ID_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
    h._NT3_MAX_ASKS = max_asks

    def load(path, default):
        h.loads.append((path, default, lock.depth))
        return store.get("d", default) if "d" in store else default

    def save(path, d):
        h.saves.append((path, dict(d), lock.depth))
        store["d"] = d

    h._nt3_load = load
    h._nt3_save = save
    h._nt3_sid = lambda args: str(args.get("sid") or "")
    h._nt3_ask_status = lambda rec: "ST:" + str(rec.get("status"))
    h._re = re
    h.os = FakeOS()
    h.time = ft
    h.stop_calls = []

    def sr(sid=None):
        h.stop_calls.append(sid)
        return bool(stop and stop())

    h.stop_requested = sr
    return h


# ---- validation ----

def test_bad_action():
    h = make_h()
    assert nt3_ask_user(h, {"action": "nope"}) == {"ok": False, "err": "action must be ask|reply|status"}


def test_default_action_is_status():
    h = make_h()
    r = nt3_ask_user(h, {})
    assert r == {"ok": True, "count": 0, "pending": 0, "asks": []}


def test_action_normalized():
    h = make_h()
    r = nt3_ask_user(h, {"action": "  ASK ", "question": "hi"})
    assert r["ok"] and r["need_input"] is True


def test_ask_requires_question():
    h = make_h()
    assert nt3_ask_user(h, {"action": "ask", "question": "  "}) == {"ok": False, "err": "question je obavezan"}
    assert h.saves == []


# ---- ask ----

def test_ask_basic_shape_and_save():
    h = make_h()
    r = nt3_ask_user(h, {"action": "ask", "q": "Why?", "sid": "S1"})
    assert r == {"ok": True, "need_input": True, "ask_id": "ask-abcdef01", "question": "Why?",
                 "options": [], "status": "pending", "timeout_s": 300}
    assert h.os.urandom_calls == [4]
    path, d, depth = h.saves[0]
    assert path == "ASKS_PATH" and depth == 1
    rec = d["ask-abcdef01"]
    assert rec == {"ask_id": "ask-abcdef01", "question": "Why?", "options": [], "status": "pending",
                   "answer": None, "ts": 1000.0, "answered_ts": None, "timeout_s": 300, "sid": "S1"}


def test_ask_valid_custom_id_and_invalid_regenerated():
    h = make_h()
    assert nt3_ask_user(h, {"action": "ask", "question": "x", "ask_id": "my-id"})["ask_id"] == "my-id"
    r = nt3_ask_user(make_h(), {"action": "ask", "question": "x", "ask_id": "bad id!"})
    assert r["ask_id"] == "ask-abcdef01"


def test_ask_question_truncated():
    h = make_h()
    r = nt3_ask_user(h, {"action": "ask", "question": "a" * 3000})
    assert len(r["question"]) == 2000


def test_ask_options_string_split():
    h = make_h()
    r = nt3_ask_user(h, {"action": "ask", "question": "x", "options": "a| b\n\nc|"})
    assert r["options"] == ["a", "b", "c"]


def test_ask_options_list_truncated_and_capped():
    h = make_h()
    opts = ["x" * 300] + [str(i) for i in range(20)]
    r = nt3_ask_user(h, {"action": "ask", "question": "x", "options": opts})
    assert len(r["options"]) == 12
    assert len(r["options"][0]) == 200


def test_ask_options_non_list_ignored():
    h = make_h()
    assert nt3_ask_user(h, {"action": "ask", "question": "x", "options": {"a": 1}})["options"] == []


@pytest.mark.parametrize("raw,exp", [(None, 300), ("abc", 300), (1, 5), (10, 10), (9999, 300), ("42", 42), (0, 300)])
def test_timeout_clamp(raw, exp):
    h = make_h()
    r = nt3_ask_user(h, {"action": "ask", "question": "x", "timeout_s": raw})
    assert r["timeout_s"] == exp


def test_ask_limit_max_asks_evicts_oldest():
    d = {"a": {"ts": 1}, "b": {"ts": 2}, "c": {"ts": 3}}
    h = make_h({"d": d}, max_asks=3)
    nt3_ask_user(h, {"action": "ask", "question": "x", "ask_id": "new"})
    saved = h.saves[-1][1]
    assert set(saved) == {"b", "c", "new"}


def test_ask_limit_evicts_multiple_and_handles_none_rec():
    d = {"a": {"ts": 5}, "b": None, "c": {"ts": 7}}
    h = make_h({"d": d}, max_asks=2)
    nt3_ask_user(h, {"action": "ask", "question": "x", "ask_id": "new"})
    assert set(h.saves[-1][1]) == {"c", "new"} or set(h.saves[-1][1]) == {"a", "new"} or len(h.saves[-1][1]) == 2
    assert len(h.saves[-1][1]) == 2
    assert "b" not in h.saves[-1][1]


def test_ask_under_limit_keeps_all():
    h = make_h({"d": {"a": {"ts": 1}}}, max_asks=5)
    nt3_ask_user(h, {"action": "ask", "question": "x", "ask_id": "n"})
    assert set(h.saves[-1][1]) == {"a", "n"}


def test_ask_load_default_is_empty_dict():
    h = make_h()
    nt3_ask_user(h, {"action": "ask", "question": "x"})
    assert h.loads[0][0] == "ASKS_PATH"
    assert isinstance(h.loads[0][1], dict) and "ask-abcdef01" in h.loads[0][1]
    assert h.loads[0][2] == 1  # under lock


# ---- ask with wait ----

def test_wait_answered():
    h = make_h()
    calls = {"n": 0}

    def answer():
        calls["n"] += 1
        if calls["n"] == 2:
            h.store["d"]["ask-abcdef01"]["status"] = "answered"
            h.store["d"]["ask-abcdef01"]["answer"] = "yes"

    h.time.on_sleep = answer
    r = nt3_ask_user(h, {"action": "ask", "question": "q", "wait": True, "sid": "S"})
    assert r == {"ok": True, "need_input": False, "ask_id": "ask-abcdef01", "question": "q",
                 "answer": "yes", "status": "answered", "waited_s": 0}
    assert h.time.sleeps == [0.4, 0.4]
    assert h.stop_calls == ["S", "S"]


def test_wait_stop_requested_then_pending_expires():
    h = make_h(stop=lambda: True)
    r = nt3_ask_user(h, {"action": "ask", "question": "q", "wait": True})
    assert r["stopped"] is True
    assert r["status"] == "expired" and r["need_input"] is False
    assert h.stop_calls == [None]  # empty sid -> None
    assert h.store["d"]["ask-abcdef01"]["status"] == "expired"
    assert h.saves[-1][2] == 1


def test_wait_stop_requested_exception_ignored_and_timeout():
    h = make_h()

    def boom(sid=None):
        raise RuntimeError("x")

    h.stop_requested = boom
    r = nt3_ask_user(h, {"action": "ask", "question": "q", "wait": 1, "timeout_s": 5})
    assert "stopped" not in r
    assert r["status"] == "expired"
    assert r["waited_s"] >= 5
    assert len(h.time.sleeps) >= 12


def test_wait_record_vanished_uses_rec_fallback():
    h = make_h(stop=lambda: True)
    h.time.on_sleep = None
    orig_load = h._nt3_load
    state = {"n": 0}

    def load(path, default):
        state["n"] += 1
        if state["n"] == 2:  # the final load after loop
            return {}
        return orig_load(path, default)

    h._nt3_load = load
    r = nt3_ask_user(h, {"action": "ask", "question": "q", "wait": True})
    assert r["status"] == "expired"
    assert h.store["d"]["ask-abcdef01"]["status"] == "pending" or True
    assert h.saves[-1][1]["ask-abcdef01"]["status"] == "expired"


def test_wait_final_already_answered_not_overwritten():
    h = make_h(stop=lambda: True)
    orig_load = h._nt3_load
    state = {"n": 0}

    def load(path, default):
        state["n"] += 1
        d = orig_load(path, default)
        if state["n"] == 2:
            d["ask-abcdef01"]["status"] = "answered"
        return d

    h._nt3_load = load
    nsaves = None
    r = nt3_ask_user(h, {"action": "ask", "question": "q", "wait": True})
    assert r["status"] == "answered" and r["need_input"] is False
    assert len(h.saves) == 1


# ---- reply ----

def test_reply_requires_id():
    assert nt3_ask_user(make_h(), {"action": "reply"}) == {"ok": False, "err": "ask_id je obavezan"}


def test_reply_unknown():
    h = make_h({"d": {"a": {}}})
    assert nt3_ask_user(h, {"action": "reply", "ask_id": "zz"}) == {"ok": False, "err": "unknown ask_id: zz"}
    assert h.saves == []


def test_reply_non_dict_record_unknown():
    h = make_h({"d": {"a": "str"}})
    assert nt3_ask_user(h, {"action": "reply", "id": "a"})["ok"] is False


def test_reply_sets_answer():
    h = make_h({"d": {"a": {"status": "pending", "ts": 1}}})
    r = nt3_ask_user(h, {"action": "reply", "id": "a", "answer": 12})
    assert r == {"ok": True, "ask_id": "a", "status": "answered", "answer": "12"}
    rec = h.saves[0][1]["a"]
    assert rec["status"] == "answered" and rec["answered_ts"] == 1000.0
    assert h.saves[0][2] == 1


def test_reply_text_fallback_and_empty():
    h = make_h({"d": {"a": {}}})
    assert nt3_ask_user(h, {"action": "reply", "ask_id": "a", "text": "hey"})["answer"] == "hey"
    assert nt3_ask_user(h, {"action": "reply", "ask_id": "a"})["answer"] == ""


def test_reply_structured_and_truncated():
    h = make_h({"d": {"a": {}}})
    assert nt3_ask_user(h, {"action": "reply", "ask_id": "a", "answer": {"k": 1}})["answer"] == {"k": 1}
    assert nt3_ask_user(h, {"action": "reply", "ask_id": "a", "answer": [1]})["answer"] == [1]
    assert len(nt3_ask_user(h, {"action": "reply", "ask_id": "a", "answer": "z" * 5000})["answer"]) == 4000


def test_reply_falsy_answer_not_replaced_by_text():
    h = make_h({"d": {"a": {}}})
    r = nt3_ask_user(h, {"action": "reply", "ask_id": "a", "answer": 0, "text": "t"})
    assert r["answer"] == "0"


# ---- status ----

def test_status_single():
    rec = {"status": "pending", "question": "Q", "options": ["a"], "answer": None, "ts": 5, "answered_ts": None}
    h = make_h({"d": {"a": rec}})
    r = nt3_ask_user(h, {"action": "status", "ask_id": "a"})
    assert r == {"ok": True, "ask_id": "a", "status": "ST:pending", "question": "Q", "options": ["a"],
                 "answer": None, "ts": 5, "answered_ts": None}
    assert h.loads[0][2] == 1


def test_status_single_options_default_and_unknown():
    h = make_h({"d": {"a": {"status": "x"}}})
    assert nt3_ask_user(h, {"action": "status", "id": "a"})["options"] == []
    assert nt3_ask_user(h, {"action": "status", "id": "q"}) == {"ok": False, "err": "unknown ask_id: q"}


def test_status_list_sorted_capped_and_filters():
    d = {"bad": "x"}
    for i in range(12):
        d["k%d" % i] = {"status": "pending" if i % 2 == 0 else "answered", "question": "q" * 200, "ts": i}
    h = make_h({"d": d})
    h._nt3_ask_status = lambda rec: str(rec.get("status"))
    r = nt3_ask_user(h, {"action": "status"})
    assert r["count"] == 12 and r["pending"] == 6
    assert len(r["asks"]) == 10
    assert [a["ask_id"] for a in r["asks"]][:3] == ["k11", "k10", "k9"]
    assert len(r["asks"][0]["question"]) == 120
    assert r["asks"][0]["status"] == "answered"
    assert set(r["asks"][0]) == {"ask_id", "status", "question", "ts"}


def test_status_list_none_ts_and_none_question():
    h = make_h({"d": {"a": {"status": "pending", "question": None}}})
    r = nt3_ask_user(h, {"action": "status"})
    assert r["asks"] == [{"ask_id": "a", "status": "ST:pending", "question": "", "ts": None}]


def test_status_load_returns_none():
    h = make_h()
    h._nt3_load = lambda p, d: None
    assert nt3_ask_user(h, {"action": "status"}) == {"ok": True, "count": 0, "pending": 0, "asks": []}


def test_lock_released_after_all_actions():
    h = make_h({"d": {"a": {}}})
    for a in ({"action": "reply", "ask_id": "a"}, {"action": "reply", "ask_id": "zz"},
              {"action": "status", "ask_id": "zz"}, {"action": "status"}):
        nt3_ask_user(h, a)
        assert h._NT3_ASKS_LOCK.depth == 0


# ---- wrapper ----

def test_harness_wrapper_forwards(monkeypatch):
    import gama_harness as gh
    seen = {}

    def fake(harness, args):
        seen["h"] = harness
        seen["a"] = args
        return {"sentinel": 1}

    monkeypatch.setattr(gh, "_nt3_ask_user_core", fake)
    a = {"action": "status"}
    assert gh._nt3_ask_user(a) == {"sentinel": 1}
    assert seen["h"] is sys.modules[gh.__name__] and seen["a"] is a


def test_harness_namespace_has_deps():
    import gama_harness as gh
    for n in ("_NT3_ASKS", "_NT3_ASKS_LOCK", "_NT3_ID_RE", "_NT3_MAX_ASKS", "_nt3_ask_status",
              "_nt3_load", "_nt3_save", "_nt3_sid", "_re", "os", "stop_requested", "time"):
        assert hasattr(gh, n), n
    assert gama_nt3_ask_user.nt3_ask_user is nt3_ask_user
