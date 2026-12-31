"""Offline characterization tests for gama_sess_fork and its harness wrapper."""
import collections
import os
import re
import threading
import time
import types

import pytest

import gama_sess_fork as m
import gama_harness as g


def _make(sessions=None, meta=None, hist_max=100, config=None, **over):
    calls = {"claim": [], "touch": [], "persist": 0, "deque": []}
    ns = types.SimpleNamespace()
    ns.CONFIG = config if config is not None else {}
    ns.HIST_MAX = hist_max
    ns.SESSIONS = sessions if sessions is not None else {}
    ns.SESSIONS_LOCK = threading.RLock()
    ns.SESS_META = meta if meta is not None else {}
    ns._re = re
    ns._redact_secrets = lambda s: "R(%s)" % (s,)

    def _deque(sid):
        calls["deque"].append(sid)
        d = collections.deque()
        ns.SESSIONS[sid] = d
        return d

    ns._sess_deque = _deque
    ns._sess_meta_touch = lambda sid, **kw: calls["touch"].append((sid, kw))
    ns._sess_owner_claim = lambda sid, tok: calls["claim"].append((sid, tok))

    def _persist():
        calls["persist"] += 1

    ns._sess_persist = _persist
    ns.os = os
    ns.time = time
    for k, v in over.items():
        setattr(ns, k, v)
    return ns, calls


def _msgs(n):
    return [{"role": "user" if i % 2 == 0 else "assistant", "content": "c%d" % i} for i in range(n)]


@pytest.mark.parametrize("sid", [None, "", "nope", 0])
def test_unknown_session(sid):
    ns, calls = _make(sessions={"a": collections.deque(_msgs(1))})
    r = m.sess_fork(ns, sid)
    assert r == {"ok": False, "err": "unknown session", "sid": str(sid or "")}
    assert calls["persist"] == 0 and calls["deque"] == []


def test_basic_fork_auto_sid_and_shape():
    ns, calls = _make(sessions={"a": collections.deque(_msgs(3))}, meta={"a": {"plan": "P"}},
                      config={"token": "cfgtok"})
    r = m.sess_fork(ns, "a")
    assert r["ok"] is True and r["from"] == "a"
    assert re.match(r"^a-fork-[0-9a-f]{6}$", r["sid"])
    assert r["messages"] == r["count"] == 3
    assert r["msgs"][0] == {"role": "user", "content": "R(c0)"}
    assert "at_index" not in r
    nsid = r["sid"]
    assert [x["content"] for x in ns.SESSIONS[nsid]] == ["c0", "c1", "c2"]
    assert calls["claim"] == [(nsid, "cfgtok")]
    sid, kw = calls["touch"][0]
    assert sid == nsid and kw["n"] == 3 and isinstance(kw["ts"], int)
    assert kw["extra"] == {"parent_sid": "a", "fork_at": None, "plan": "P"}
    assert calls["persist"] == 1


def test_meta_without_plan_and_deepcopy():
    orig = _msgs(2)
    ns, calls = _make(sessions={"a": collections.deque(orig)}, meta={"a": {"plan": ""}})
    r = m.sess_fork(ns, "a", new_sid="b")
    assert calls["touch"][0][1]["extra"] == {"parent_sid": "a", "fork_at": None}
    ns.SESSIONS["b"][0]["content"] = "mut"
    assert orig[0]["content"] == "c0"
    assert r["sid"] == "b"


def test_missing_meta_and_empty_session():
    ns, calls = _make(sessions={"a": []})
    r = m.sess_fork(ns, "a", new_sid="  b  ")
    assert r["ok"] and r["sid"] == "b" and r["messages"] == 0 and r["msgs"] == []


def test_token_explicit_vs_config_vs_empty():
    ns, calls = _make(sessions={"a": [1 and {"role": "u", "content": "x"}]}, config={"token": "cfg"})
    m.sess_fork(ns, "a", new_sid="b1", token="mine")
    m.sess_fork(ns, "a", new_sid="b2")
    ns.CONFIG.clear()
    m.sess_fork(ns, "a", new_sid="b3")
    assert calls["claim"] == [("b1", "mine"), ("b2", "cfg"), ("b3", "")]


@pytest.mark.parametrize("at,expected,reported", [
    (0, 0, 0), (2, 2, 2), ("2", 2, 2), (99, 4, 4), (2.9, 2, 2),
])
def test_at_index_variants(at, expected, reported):
    ns, calls = _make(sessions={"a": _msgs(4)})
    r = m.sess_fork(ns, "a", new_sid="b", at_index=at)
    assert r["ok"] and r["messages"] == expected and r["at_index"] == reported
    assert calls["touch"][0][1]["extra"]["fork_at"] == reported


@pytest.mark.parametrize("at", [None, ""])
def test_at_index_none_or_empty_means_full(at):
    ns, calls = _make(sessions={"a": _msgs(2)})
    r = m.sess_fork(ns, "a", new_sid="b", at_index=at)
    assert r["messages"] == 2 and "at_index" not in r


@pytest.mark.parametrize("at", [True, False, "x", [1], {}, "1.5"])
def test_at_index_invalid(at):
    ns, calls = _make(sessions={"a": _msgs(2)})
    r = m.sess_fork(ns, "a", new_sid="b", at_index=at)
    assert r == {"ok": False, "err": "at_index must be an integer"}
    assert "b" not in ns.SESSIONS and calls["persist"] == 0


def test_at_index_negative():
    ns, calls = _make(sessions={"a": _msgs(2)})
    r = m.sess_fork(ns, "a", new_sid="b", at_index=-1)
    assert r == {"ok": False, "err": "at_index ne smije biti negativan", "at_index": -1}
    assert calls["persist"] == 0


@pytest.mark.parametrize("nsid", ["bad sid", "x" * 201, "a/b", "č"])
def test_invalid_new_sid(nsid):
    ns, calls = _make(sessions={"a": _msgs(1)})
    assert m.sess_fork(ns, "a", new_sid=nsid) == {"ok": False, "err": "neispravan new_sid"}
    assert calls["persist"] == 0


def test_valid_new_sid_charset_and_max_len():
    ns, _ = _make(sessions={"a": _msgs(1)})
    assert m.sess_fork(ns, "a", new_sid="A_b.c:d@e|f-1")["ok"]
    assert m.sess_fork(ns, "a", new_sid="x" * 200)["ok"]


def test_new_sid_exists():
    ns, calls = _make(sessions={"a": _msgs(1), "b": []})
    r = m.sess_fork(ns, "a", new_sid="b")
    assert r == {"ok": False, "err": "session already exists", "sid": "b"}
    assert calls["persist"] == 0 and calls["deque"] == []


def test_new_sid_equal_parent_exists():
    ns, _ = _make(sessions={"a": _msgs(1)})
    assert m.sess_fork(ns, "a", new_sid="a")["err"] == "session already exists"


def test_hist_max_truncates_deque_but_not_result():
    ns, calls = _make(sessions={"a": _msgs(5)}, hist_max=2)
    r = m.sess_fork(ns, "a", new_sid="b")
    assert [x["content"] for x in ns.SESSIONS["b"]] == ["c3", "c4"]
    assert r["messages"] == 5 and len(r["msgs"]) == 5
    assert calls["touch"][0][1]["n"] == 5


def test_sliced_then_hist_max():
    ns, _ = _make(sessions={"a": _msgs(6)}, hist_max=2)
    r = m.sess_fork(ns, "a", new_sid="b", at_index=4)
    assert [x["content"] for x in ns.SESSIONS["b"]] == ["c2", "c3"]
    assert r["messages"] == 4


def test_redaction_and_missing_keys():
    ns, _ = _make(sessions={"a": [{"role": "user"}, {"content": "z"}]})
    r = m.sess_fork(ns, "a", new_sid="b")
    assert r["msgs"] == [{"role": "user", "content": "R(None)"},
                         {"role": None, "content": "R(z)"}]


def test_owner_claim_error_swallowed():
    def boom(*a, **k):
        raise RuntimeError("claim")
    ns, calls = _make(sessions={"a": _msgs(1)}, _sess_owner_claim=boom)
    r = m.sess_fork(ns, "a", new_sid="b")
    assert r["ok"] and calls["persist"] == 1 and len(calls["touch"]) == 1


def test_meta_touch_error_swallowed():
    def boom(*a, **k):
        raise ValueError("touch")
    ns, calls = _make(sessions={"a": _msgs(1)}, _sess_meta_touch=boom)
    r = m.sess_fork(ns, "a", new_sid="b")
    assert r["ok"] and calls["persist"] == 1 and len(calls["claim"]) == 1


def test_persist_error_propagates():
    def boom():
        raise OSError("disk")
    ns, _ = _make(sessions={"a": _msgs(1)}, _sess_persist=boom)
    with pytest.raises(OSError):
        m.sess_fork(ns, "a", new_sid="b")


def test_sid_coerced_to_str():
    ns, _ = _make(sessions={"123": _msgs(1)})
    r = m.sess_fork(ns, 123, new_sid="b")
    assert r["from"] == "123"


def test_lock_not_held_during_callbacks():
    ns, _ = _make(sessions={"a": _msgs(1)})
    held = []

    def touch(sid, **kw):
        held.append("touch")

    def claim(sid, tok):
        # lock must be free for another thread; release from the owning thread
        ok = []

        def probe():
            got = ns.SESSIONS_LOCK.acquire(timeout=1)
            ok.append(got)
            if got:
                ns.SESSIONS_LOCK.release()
        t = threading.Thread(target=probe)
        t.start()
        t.join()
        held.append(bool(ok and ok[0]))

    ns._sess_owner_claim = claim
    ns._sess_meta_touch = touch
    assert m.sess_fork(ns, "a", new_sid="b")["ok"]
    assert held == [True, "touch"]


# ---- wrapper ----

def _spy(monkeypatch):
    seen = []

    def core(h, sid, new_sid=None, token="", at_index=None):
        seen.append((h, sid, new_sid, token, at_index))
        return {"ok": True, "spy": True}

    monkeypatch.setattr(g, "_sess_fork_core", core)
    return seen


def test_wrapper_defaults(monkeypatch):
    seen = _spy(monkeypatch)
    assert g._sess_fork("s") == {"ok": True, "spy": True}
    assert seen == [(g, "s", None, "", None)]


def test_wrapper_forwards_args(monkeypatch):
    seen = _spy(monkeypatch)
    g._sess_fork("s", "n", "tok", at_index=3)
    g._sess_fork("s2", new_sid="n2", token="t2", at_index="1")
    assert seen == [(g, "s", "n", "tok", 3), (g, "s2", "n2", "t2", "1")]


def test_wrapper_passes_through_none(monkeypatch):
    monkeypatch.setattr(g, "_sess_fork_core", lambda *a, **k: None)
    assert g._sess_fork("s") is None


def test_wrapper_live_harness_unknown_session():
    r = g._sess_fork("definitely-missing-sid-xyz")
    assert r == {"ok": False, "err": "unknown session", "sid": "definitely-missing-sid-xyz"}


def test_wrapper_live_fork_with_stubs(monkeypatch):
    sid = "tsf-parent"
    nsid = "tsf-child"
    monkeypatch.setitem(g.SESSIONS, sid, collections.deque(_msgs(2)))
    monkeypatch.setattr(g, "_sess_persist", lambda: None)
    monkeypatch.setattr(g, "_sess_owner_claim", lambda s, t: None)
    monkeypatch.setattr(g, "_sess_meta_touch", lambda s, **k: None)
    try:
        r = g._sess_fork(sid, nsid, "t", at_index=1)
        assert r["ok"] and r["sid"] == nsid and r["messages"] == 1 and r["at_index"] == 1
    finally:
        g.SESSIONS.pop(nsid, None)
