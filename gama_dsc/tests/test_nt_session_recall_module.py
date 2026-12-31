"""Offline characterization tests for gama_nt_session_recall.nt_session_recall
and the harness wrapper g._nt_session_recall."""
import contextvars
import json
import os
import re
import types

import gama_nt_session_recall as m
import gama_harness as g


def _ns(tmp_path, data=None, raw=None, **over):
    sf = tmp_path / "_sessions.json"
    if raw is not None:
        sf.write_text(raw, encoding="utf-8")
    elif data is not None:
        sf.write_text(json.dumps(data), encoding="utf-8")
    sid_v = contextvars.ContextVar("sid", default="")
    tok_v = contextvars.ContextVar("tok", default="")
    ns = types.SimpleNamespace(
        SESSION_FILE=str(sf),
        SESS_META={},
        _CUR_SID_V=sid_v,
        _CUR_TOKEN_V=tok_v,
        _conv_mem_recall_hits=lambda q, sid, lim, tok="", cur_sid="": [],
        _is_owner_token=lambda t: False,
        _nt_iso=lambda ts: "ISO(%s)" % ts,
        _re=re,
        _sess_can_access=lambda sid, tok, w=False: False,
        _sess_meta_load=lambda: None,
        _token_admin_ok=lambda t: False,
        json=json,
        os=os,
    )
    for k, v in over.items():
        setattr(ns, k, v)
    return ns


def _admin(ns):
    ns._CUR_TOKEN_V.set("tok")
    ns._token_admin_ok = lambda t: True


def test_query_required(tmp_path):
    ns = _ns(tmp_path, {})
    assert m.nt_session_recall(ns, {}) == {"ok": False, "err": "query je obavezan"}
    assert m.nt_session_recall(ns, {"query": "   "})["ok"] is False
    assert m.nt_session_recall(ns, {"query": None})["err"] == "query je obavezan"


def test_no_session_file(tmp_path):
    ns = _ns(tmp_path)
    assert m.nt_session_recall(ns, {"query": "x"}) == {"ok": False, "err": "no _sessions.json"}


def test_session_file_read_error(tmp_path):
    ns = _ns(tmp_path, raw="{not json")
    r = m.nt_session_recall(ns, {"query": "x"})
    assert r["ok"] is False and r["err"].startswith("sessions read: ")
    assert len(r["err"]) <= len("sessions read: ") + 160


def test_empty_json_null(tmp_path):
    ns = _ns(tmp_path, raw="null")
    r = m.nt_session_recall(ns, {"query": "hello"})
    assert r["ok"] is True and r["hits"] == [] and r["count"] == 0
    assert r["scanned_sessions"] == 0 and r["archive"] is True


def test_access_denied_no_token(tmp_path):
    ns = _ns(tmp_path, {"s1": [{"role": "user", "content": "hello world"}]})
    r = m.nt_session_recall(ns, {"query": "hello"})
    assert r["ok"] is True and r["hits"] == [] and r["scanned_sessions"] == 1


def test_admin_sees_all_with_shape(tmp_path):
    ns = _ns(tmp_path, {"s1": [{"role": "user", "content": "Hello World"}]})
    _admin(ns)
    r = m.nt_session_recall(ns, {"query": "hello"})
    assert r["query"] == "hello" and r["tokens"] == ["hello"]
    assert r["count"] == 1
    assert r["hits"] == [{"sid": "s1", "ts": "", "role": "user", "score": 1, "snippet": "Hello World"}]


def test_owner_sees_all(tmp_path):
    ns = _ns(tmp_path, {"s1": ["plain hello"]})
    ns._CUR_TOKEN_V.set("t")
    ns._is_owner_token = lambda t: True
    r = m.nt_session_recall(ns, {"query": "hello"})
    assert r["count"] == 1 and r["hits"][0]["role"] == ""
    assert r["hits"][0]["snippet"] == "plain hello"


def test_current_sid_allowed(tmp_path):
    ns = _ns(tmp_path, {"cur": ["hello a"], "other": ["hello b"]})
    ns._CUR_SID_V.set("cur")
    r = m.nt_session_recall(ns, {"query": "hello"})
    assert [h["sid"] for h in r["hits"]] == ["cur"]


def test_sess_can_access_used_and_exception_denies(tmp_path):
    calls = []

    def acc(sid, tok, w=False):
        calls.append((sid, tok, w))
        if sid == "boom":
            raise RuntimeError("x")
        return sid == "ok"

    ns = _ns(tmp_path, {"ok": ["hello"], "no": ["hello"], "boom": ["hello"]}, _sess_can_access=acc)
    ns._CUR_TOKEN_V.set("tk")
    r = m.nt_session_recall(ns, {"query": "hello"})
    assert [h["sid"] for h in r["hits"]] == ["ok"]
    assert ("ok", "tk", False) in calls


def test_scope_exception_falls_back_to_denied(tmp_path):
    def bad(t):
        raise RuntimeError("x")

    ns = _ns(tmp_path, {"s": ["hello"]}, _token_admin_ok=bad)
    ns._CUR_TOKEN_V.set("tk")
    r = m.nt_session_recall(ns, {"query": "hello"})
    assert r["hits"] == []


def test_sid_filter_substring(tmp_path):
    ns = _ns(tmp_path, {"abc": ["hello"], "xyz": ["hello"]})
    _admin(ns)
    r = m.nt_session_recall(ns, {"query": "hello", "sid": "bc"})
    assert [h["sid"] for h in r["hits"]] == ["abc"]
    assert r["scanned_sessions"] == 2


def test_limit_clamp_and_invalid(tmp_path):
    ns = _ns(tmp_path, {"s": ["hello %d" % i for i in range(60)]})
    _admin(ns)
    assert len(m.nt_session_recall(ns, {"query": "hello", "limit": 2})["hits"]) == 2
    assert len(m.nt_session_recall(ns, {"query": "hello", "limit": 999})["hits"]) == 50
    assert len(m.nt_session_recall(ns, {"query": "hello", "limit": -3})["hits"]) == 1
    assert len(m.nt_session_recall(ns, {"query": "hello", "limit": "abc"})["hits"]) == 5
    assert len(m.nt_session_recall(ns, {"query": "hello", "limit": 0})["hits"]) == 5
    assert len(m.nt_session_recall(ns, {"query": "hello"})["hits"]) == 5


def test_only_last_400_messages_scanned(tmp_path):
    msgs = ["needle old"] + ["filler"] * 400
    ns = _ns(tmp_path, {"s": msgs})
    _admin(ns)
    assert m.nt_session_recall(ns, {"query": "needle"})["count"] == 0


def test_non_list_msgs_skipped(tmp_path):
    ns = _ns(tmp_path, {"s": "hello", "t": {"a": "hello"}})
    _admin(ns)
    assert m.nt_session_recall(ns, {"query": "hello"})["count"] == 0


def test_list_content_joined_and_empty_skipped(tmp_path):
    data = {"s": [
        {"role": "assistant", "content": [{"text": "alpha hello"}, "junk", {"text": "beta"}]},
        {"role": "user", "content": ""},
        {"role": "user", "content": None},
    ]}
    ns = _ns(tmp_path, data)
    _admin(ns)
    r = m.nt_session_recall(ns, {"query": "beta"})
    assert r["count"] == 1
    assert r["hits"][0]["snippet"] == "alpha hello beta"
    assert r["hits"][0]["role"] == "assistant"


def test_scoring_tokens_and_sort(tmp_path):
    data = {"s": [{"role": "user", "content": "foo only"},
                  {"role": "user", "content": "foo and bar"}]}
    ns = _ns(tmp_path, data)
    _admin(ns)
    r = m.nt_session_recall(ns, {"query": "Foo, bar! x"})
    assert r["tokens"] == ["foo", "bar"]
    assert [h["score"] for h in r["hits"]] == [2, 1]


def test_single_char_query_falls_back_to_whole(tmp_path):
    ns = _ns(tmp_path, {"s": ["a b"]})
    _admin(ns)
    r = m.nt_session_recall(ns, {"query": "A"})
    assert r["tokens"] == ["a"] and r["count"] == 1


def test_snippet_truncation_with_ellipses(tmp_path):
    text = "x" * 200 + " needle " + "y" * 500
    ns = _ns(tmp_path, {"s": [{"role": "user", "content": text}]})
    _admin(ns)
    sn = m.nt_session_recall(ns, {"query": "needle"})["hits"][0]["snippet"]
    assert sn.startswith("...") and sn.endswith("...")
    assert "needle" in sn and len(sn) <= 400


def test_snippet_whitespace_collapsed(tmp_path):
    ns = _ns(tmp_path, {"s": ["hello\n\n  there\tfriend"]})
    _admin(ns)
    assert m.nt_session_recall(ns, {"query": "hello"})["hits"][0]["snippet"] == "hello there friend"


def test_ts_from_meta_ts_then_updated(tmp_path):
    ns = _ns(tmp_path, {"a": ["hello"], "b": ["hello"]},
             SESS_META={"a": {"ts": "2024-01-01"}, "b": {"updated": "U1"}})
    _admin(ns)
    r = m.nt_session_recall(ns, {"query": "hello"})
    ts = {h["sid"]: h["ts"] for h in r["hits"]}
    assert ts == {"a": "2024-01-01", "b": "U1"}


def test_ts_from_message_and_numeric_conversion(tmp_path):
    data = {"a": [{"role": "u", "content": "hello", "ts": "1700000000"}],
            "b": [{"role": "u", "content": "hello", "time": "1700000000123"}],
            "c": [{"role": "u", "content": "hello", "ts": "short"}]}
    ns = _ns(tmp_path, data)
    _admin(ns)
    ts = {h["sid"]: h["ts"] for h in m.nt_session_recall(ns, {"query": "hello"})["hits"]}
    assert ts["a"] == "ISO(1700000000.0)"
    assert ts["b"] == "ISO(1700000000.123)"
    assert ts["c"] == "short"


def test_nt_iso_failure_keeps_raw_ts(tmp_path):
    def bad(x):
        raise ValueError

    ns = _ns(tmp_path, {"a": [{"content": "hello", "ts": "1700000000"}]}, _nt_iso=bad)
    _admin(ns)
    assert m.nt_session_recall(ns, {"query": "hello"})["hits"][0]["ts"] == "1700000000"


def test_sess_meta_load_called_and_exception_ignored(tmp_path):
    called = []

    def load():
        called.append(1)
        raise RuntimeError("x")

    ns = _ns(tmp_path, {"s": ["hello"]}, _sess_meta_load=load)
    _admin(ns)
    assert m.nt_session_recall(ns, {"query": "hello"})["count"] == 1
    assert called == [1]


def test_non_dict_sess_meta_ok(tmp_path):
    ns = _ns(tmp_path, {"s": [{"content": "hello", "ts": "T"}]}, SESS_META=None)
    _admin(ns)
    assert m.nt_session_recall(ns, {"query": "hello"})["hits"][0]["ts"] == "T"


def test_archive_hits_merged_dedup_and_args(tmp_path):
    seen = {}

    def arch(q, sid, lim, tok="", cur_sid=""):
        seen.update(q=q, sid=sid, lim=lim, tok=tok, cur=cur_sid)
        return [{"sid": "s", "snippet": "hello", "score": 1},  # dup of live hit
                {"sid": "old", "snippet": "hello old", "score": 9}]

    ns = _ns(tmp_path, {"s": ["hello"]}, _conv_mem_recall_hits=arch)
    _admin(ns)
    ns._CUR_SID_V.set("cur")
    r = m.nt_session_recall(ns, {"query": " hello ", "sid": "", "limit": 7})
    assert seen == {"q": "hello", "sid": "", "lim": 7, "tok": "tok", "cur": "cur"}
    assert [h["sid"] for h in r["hits"]] == ["old", "s"]
    assert r["count"] == 2


def test_archive_exception_ignored(tmp_path):
    def bad(*a, **k):
        raise RuntimeError("x")

    ns = _ns(tmp_path, {"s": ["hello"]}, _conv_mem_recall_hits=bad)
    _admin(ns)
    r = m.nt_session_recall(ns, {"query": "hello"})
    assert r["ok"] is True and r["count"] == 1


def test_archive_only_when_no_session_hits(tmp_path):
    ns = _ns(tmp_path, {}, _conv_mem_recall_hits=lambda *a, **k: [{"sid": "o", "snippet": "z", "score": 1}])
    r = m.nt_session_recall(ns, {"query": "zzz"})
    assert r["count"] == 1 and r["hits"][0]["sid"] == "o"


def test_wrapper_forwards_harness_module(monkeypatch):
    seen = {}

    def fake(h, args):
        seen["h"], seen["args"] = h, args
        return {"ok": True, "fwd": 1}

    monkeypatch.setattr(g, "_nt_session_recall_core", fake)
    a = {"query": "q"}
    assert g._nt_session_recall(a) == {"ok": True, "fwd": 1}
    assert seen["h"] is g and seen["args"] is a


def test_wrapper_uses_core_binding():
    assert g._nt_session_recall_core is m.nt_session_recall
