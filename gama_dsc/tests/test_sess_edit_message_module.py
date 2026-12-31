"""Offline characterization tests for gama_sess_edit_message.sess_edit_message and harness wrapper g._sess_edit_message."""
import json
import threading
import time
import types
from collections import deque

import pytest

import gama_sess_edit_message as m
import gama_harness as g


def make_harness(msgs=None, sid="s1", hist_max=50, rewinds=None, **over):
    calls = {"touch": [], "meta_save": 0, "persist": 0, "rewind_save": [], "rewind_load": []}
    sessions = {}
    if msgs is not None:
        sessions[sid] = deque(msgs, maxlen=hist_max)

    def touch(s, **kw):
        calls["touch"].append((s, kw))

    def meta_save():
        calls["meta_save"] += 1

    def persist():
        calls["persist"] += 1

    def rload(s):
        calls["rewind_load"].append(s)
        return list(rewinds) if rewinds is not None else []

    def rsave(s, recs):
        calls["rewind_save"].append((s, recs))

    ns = types.SimpleNamespace(
        HIST_MAX=hist_max,
        SESSIONS=sessions,
        SESSIONS_LOCK=threading.RLock(),
        _redact_secrets=lambda s: s.replace("SECRET", "***"),
        _rewind_load=rload,
        _rewind_save=rsave,
        _sess_meta_save=meta_save,
        _sess_meta_touch=touch,
        _sess_persist=persist,
        deque=deque,
        json=json,
        time=time,
    )
    for k, v in over.items():
        setattr(ns, k, v)
    ns.calls = calls
    return ns


def conv():
    return [
        {"role": "user", "content": "q1"},
        {"role": "assistant", "content": "a1"},
        {"role": "user", "content": "q2", "attachments": [{"filename": "old"}]},
        {"role": "assistant", "content": "a2"},
    ]


# ---------- errors ----------

@pytest.mark.parametrize("index", [True, False, "x", None, []])
def test_bad_index(index):
    h = make_harness(conv())
    assert m.sess_edit_message(h, "s1", index, "t") == {"ok": False, "err": "index must be an integer"}


def test_text_not_string():
    assert m.sess_edit_message(make_harness(conv()), "s1", 0, 5) == {"ok": False, "err": "text must be a string"}


@pytest.mark.parametrize("t", ["", "   \n"])
def test_text_empty(t):
    assert m.sess_edit_message(make_harness(conv()), "s1", 0, t) == {"ok": False, "err": "text is required"}


def test_text_too_long_and_boundary():
    h = make_harness(conv())
    assert m.sess_edit_message(h, "s1", 0, "a" * 100001) == {"ok": False, "err": "text too long (max 100000)"}
    assert m.sess_edit_message(h, "s1", 0, "a" * 100000)["ok"] is True


@pytest.mark.parametrize("sid", [None, "", "nope"])
def test_unknown_session(sid):
    r = m.sess_edit_message(make_harness(conv()), sid, 0, "t")
    assert r == {"ok": False, "err": "unknown session", "sid": sid or ""}


def test_sid_coerced_to_str():
    h = make_harness(conv(), sid="123")
    assert m.sess_edit_message(h, 123, 0, "t")["sid"] == "123"


@pytest.mark.parametrize("idx", [-1, 4, 99])
def test_index_out_of_range(idx):
    r = m.sess_edit_message(make_harness(conv()), "s1", idx, "t")
    assert r == {"ok": False, "err": "index out of range", "index": idx, "count": 4}


def test_index_numeric_string_accepted():
    r = m.sess_edit_message(make_harness(conv()), "s1", "2", "t")
    assert r["ok"] is True and r["index"] == 2


def test_non_user_message_rejected():
    h = make_harness(conv())
    assert m.sess_edit_message(h, "s1", 1, "t") == {"ok": False, "err": "only user messages can be edited", "index": 1}
    assert len(h.SESSIONS["s1"]) == 4


def test_non_dict_message_rejected():
    h = make_harness(["str", {"role": "user", "content": "x"}])
    assert m.sess_edit_message(h, "s1", 0, "t")["err"] == "only user messages can be edited"


def test_files_invalid_no_mutation():
    h = make_harness(conv())
    assert m.sess_edit_message(h, "s1", 0, "t", files="x") == {"ok": False, "err": "files must be a list (max 8)"}
    assert m.sess_edit_message(h, "s1", 0, "t", files=[{}] * 9)["err"] == "files must be a list (max 8)"
    assert len(h.SESSIONS["s1"]) == 4
    assert h.calls["persist"] == 0


# ---------- success ----------

def test_edit_truncates_and_shape():
    h = make_harness(conv())
    t0 = int(time.time())
    r = m.sess_edit_message(h, "s1", 2, "  new SECRET  ")
    assert r["ok"] is True and r["sid"] == "s1" and r["index"] == 2
    assert r["count"] == 3 and r["removed"] == 1
    assert r["message"] == {"role": "user", "content": "new ***", "edited": True}
    assert r["messages"] == [
        {"role": "user", "content": "q1"},
        {"role": "assistant", "content": "a1"},
        {"role": "user", "content": "new ***"},
    ]
    stored = list(h.SESSIONS["s1"])
    assert len(stored) == 3
    assert stored[2]["content"] == "new SECRET"  # stripped, stored unredacted
    assert stored[2]["edited"] is True
    assert stored[2]["ts"] >= t0
    assert stored[2]["attachments"] == [{"filename": "old"}]  # preserved when files None


def test_edit_first_drops_all_after():
    h = make_harness(conv())
    r = m.sess_edit_message(h, "s1", 0, "x")
    assert r["count"] == 1 and r["removed"] == 3


def test_edit_does_not_mutate_original_message():
    msgs = conv()
    h = make_harness(msgs)
    m.sess_edit_message(h, "s1", 0, "x")
    assert msgs[0] == {"role": "user", "content": "q1"}


def test_meta_persist_calls():
    h = make_harness(conv())
    m.sess_edit_message(h, "s1", 2, "x")
    assert len(h.calls["touch"]) == 1
    s, kw = h.calls["touch"][0]
    assert s == "s1" and kw["n"] == 3 and isinstance(kw["ts"], int)
    assert h.calls["meta_save"] == 1
    assert h.calls["persist"] == 1


def test_meta_and_persist_failures_swallowed():
    def boom(*a, **k):
        raise RuntimeError("x")

    h = make_harness(conv(), _sess_meta_touch=boom, _sess_persist=boom)
    assert m.sess_edit_message(h, "s1", 0, "x")["ok"] is True


def test_deque_maxlen():
    h = make_harness(conv())
    h.HIST_MAX = 2
    r = m.sess_edit_message(h, "s1", 2, "x")
    assert h.SESSIONS["s1"].maxlen == 2
    assert isinstance(h.SESSIONS["s1"], deque)
    assert len(h.SESSIONS["s1"]) == 2
    assert r["count"] == 3  # return count reflects pre-maxlen list
    assert list(h.SESSIONS["s1"])[-1]["content"] == "x"


# ---------- files ----------

def test_files_cleaned():
    h = make_harness(conv())
    files = [
        {"filename": "a.png", "mime": "image/png", "path": "/p/a", "is_image": 1, "is_audio": 0, "junk": 1},
        {"mime": "x"},  # no filename -> dropped
        "notdict",
        {"filename": "f" * 400, "mime": None},
    ]
    m.sess_edit_message(h, "s1", 0, "x", files=files)
    att = h.SESSIONS["s1"][0]["attachments"]
    assert att[0] == {"filename": "a.png", "mime": "image/png", "path": "/p/a", "is_image": True, "is_audio": False}
    assert att[1] == {"filename": "f" * 300}
    assert len(att) == 2


def test_files_empty_list_clears_attachments():
    h = make_harness(conv())
    m.sess_edit_message(h, "s1", 2, "x", files=[])
    assert h.SESSIONS["s1"][2]["attachments"] == []


# ---------- rewind ----------

def test_rewind_prunes_tail_snapshots():
    recs = [{"messages_len": 1}, {"messages_len": 3}, {"messages_len": 4}, {"messages_len": "bad"}, {}]
    h = make_harness(conv(), rewinds=recs)
    m.sess_edit_message(h, "s1", 2, "x")  # idx 2 -> keep messages_len <= 3
    assert h.calls["rewind_load"] == ["s1"]
    assert h.calls["rewind_save"] == [("s1", [recs[0], recs[1], recs[3], recs[4]])]


def test_rewind_no_save_when_nothing_pruned():
    h = make_harness(conv(), rewinds=[{"messages_len": 1}])
    m.sess_edit_message(h, "s1", 2, "x")
    assert h.calls["rewind_save"] == []


def test_rewind_empty_and_errors_swallowed():
    h = make_harness(conv(), rewinds=[])
    assert m.sess_edit_message(h, "s1", 0, "x")["ok"] is True
    assert h.calls["rewind_save"] == []

    def boom(s):
        raise RuntimeError

    h2 = make_harness(conv(), _rewind_load=boom)
    assert m.sess_edit_message(h2, "s1", 0, "x")["ok"] is True


# ---------- messages serialization ----------

def test_messages_content_serialization():
    msgs = [
        {"role": "assistant", "content": None},
        {"role": "assistant", "content": [{"k": "SECRET é"}]},
        {"role": "assistant", "content": "z" * 5000},
        {"role": "user", "content": "q"},
    ]
    h = make_harness(msgs)
    r = m.sess_edit_message(h, "s1", 3, "x")
    out = [x["content"] for x in r["messages"]]
    assert out[0] == ""
    assert out[1] == '[{"k": "*** é"}]'
    assert out[2] == "z" * 5000  # str content not truncated
    big = make_harness([{"role": "assistant", "content": ["y" * 6000]}, {"role": "user", "content": "q"}])
    r2 = m.sess_edit_message(big, "s1", 1, "x")
    assert len(r2["messages"][0]["content"]) == 4000


# ---------- wrapper ----------

def test_wrapper_forwards_default_files(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "_sess_edit_message_core",
                        lambda hh, *a, **k: seen.append((hh, a, k)) or "R")
    assert g._sess_edit_message("s", 1, "t") == "R"
    hh, a, k = seen[0]
    assert hh is g and a == ("s", 1, "t") and k == {"files": None}


def test_wrapper_forwards_files_keyword(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "_sess_edit_message_core",
                        lambda hh, *a, **k: seen.append((a, k)) or "R")
    f = [{"filename": "a"}]
    g._sess_edit_message("s", 1, "t", files=f)
    assert seen == [(("s", 1, "t"), {"files": f})]


def test_wrapper_is_module_function():
    assert g._sess_edit_message_core is m.sess_edit_message
