"""Offline characterization tests for gama_sess_export.sess_export and harness wrapper g._sess_export."""
import sys
import threading
import types

import pytest

import gama_sess_export as m
import gama_harness as g


def _redact(s):
    return s.replace("SECRET", "[REDACTED]") if isinstance(s, str) else s


class _Lock:
    def __init__(self):
        self.enters = 0
        self.exits = 0
        self.inside = False

    def __enter__(self):
        self.enters += 1
        self.inside = True
        return self

    def __exit__(self, *a):
        self.exits += 1
        self.inside = False
        return False


def _ns(sessions=None, meta=None, now=1700000000.9, redact=_redact):
    return types.SimpleNamespace(
        SESSIONS=sessions if sessions is not None else {},
        SESSIONS_LOCK=_Lock(),
        SESS_META=meta if meta is not None else {},
        _redact_secrets=redact,
        time=types.SimpleNamespace(time=lambda: now),
    )


@pytest.mark.parametrize("sid", [None, "", "nope"])
def test_missing_sid(sid):
    ns = _ns({"a": [{"role": "user", "content": "x"}]})
    r = m.sess_export(ns, sid)
    assert r == {"ok": False, "err": "unknown session", "sid": str(sid or "")}


def test_empty_session_list_and_none():
    ns = _ns({"e": [], "n": None})
    assert m.sess_export(ns, "e")["ok"] is False
    assert m.sess_export(ns, "n")["err"] == "unknown session"


def test_sid_coerced_to_str():
    ns = _ns({"5": [{"role": "user", "content": "hi"}]})
    r = m.sess_export(ns, 5)
    assert r["ok"] is True and r["sid"] == "5"


def test_lock_used_and_released():
    ns = _ns({"a": [{"role": "user", "content": "x"}]})
    m.sess_export(ns, "a")
    assert ns.SESSIONS_LOCK.enters == 1 and ns.SESSIONS_LOCK.exits == 1
    m.sess_export(ns, "zzz")
    assert ns.SESSIONS_LOCK.enters == 2 and ns.SESSIONS_LOCK.exits == 2


def test_real_lock_works():
    ns = _ns({"a": [{"role": "user", "content": "x"}]})
    ns.SESSIONS_LOCK = threading.Lock()
    assert m.sess_export(ns, "a")["ok"] is True
    assert not ns.SESSIONS_LOCK.locked()


def test_snapshot_copies_live_data():
    msgs = [{"role": "user", "content": "orig"}]
    ns = _ns({"a": msgs})
    r = m.sess_export(ns, "a")
    msgs[0]["content"] = "changed"
    msgs.append({"role": "assistant", "content": "late"})
    assert r["session"][0]["content"] == "orig" and r["meta"]["n"] == 1


def test_full_shape_redacted():
    msgs = [
        {"role": "user", "content": "my SECRET key", "ts": 5},
        {"role": "assistant", "content": "ok SECRET", "ts": 6, "model": "m1",
         "reasoning": "think SECRET", "steps": [{"a": "SECRET", "b": ["SECRET"]}],
         "extra": "dropped", "notes": None},
    ]
    ns = _ns({"s": msgs}, {"s": {"ts": 42, "parent_sid": "p", "fork_at": 3,
                                  "name": "nSECRET", "plan": None, "title": "tSECRET"}})
    r = m.sess_export(ns, "s")
    assert r["ok"] is True and r["v"] == 2 and r["redacted"] is True and r["sid"] == "s"
    assert r["messages"] == [
        {"role": "user", "content": "my [REDACTED] key", "ts": 5},
        {"role": "assistant", "content": "ok [REDACTED]", "ts": 6},
    ]
    assert r["session"][0] == {"role": "user", "content": "my [REDACTED] key", "ts": 5}
    s1 = r["session"][1]
    assert s1["reasoning"] == "think [REDACTED]"
    assert s1["steps"] == [{"a": "[REDACTED]", "b": ["[REDACTED]"]}]
    assert s1["model"] == "m1" and "extra" not in s1 and "notes" not in s1
    assert r["meta"] == {"ts": 42, "n": 2, "title": "my [REDACTED] key", "parent_sid": "p",
                         "fork_at": 3, "exported_at": 1700000000}
    assert r["meta_full"] == {"ts": 42, "n": 2, "name": "n[REDACTED]", "plan": None,
                              "title": "t[REDACTED]", "parent_sid": "p", "fork_at": 3}


def test_raw_true_skips_session_redaction_but_not_messages_or_meta_title():
    msgs = [{"role": "user", "content": "a SECRET", "reasoning": "r SECRET"}]
    ns = _ns({"s": msgs}, {"s": {"name": "SECRET", "title": "SECRET"}})
    r = m.sess_export(ns, "s", raw=True)
    assert r["redacted"] is False
    assert r["session"][0]["content"] == "a SECRET" and r["session"][0]["reasoning"] == "r SECRET"
    assert r["meta_full"]["name"] == "SECRET" and r["meta_full"]["title"] == "SECRET"
    # messages and meta.title always go through _redact_secrets
    assert r["messages"][0]["content"] == "a [REDACTED]"
    assert r["meta"]["title"] == "a [REDACTED]"


def test_redact_called_for_raw_false_only_on_strings():
    calls = []

    def red(s):
        calls.append(s)
        return s

    ns = _ns({"s": [{"role": "user", "content": "c", "ts": 1}]}, redact=red)
    m.sess_export(ns, "s", raw=False)
    n_false = len(calls)
    assert "c" in calls and "user" in calls and 1 not in calls
    calls.clear()
    m.sess_export(ns, "s", raw=True)
    assert len(calls) < n_false  # only title + messages content


def test_redact_exception_falls_back_to_original():
    def red(s):
        if s == "boom":
            raise ValueError("x")
        return s

    ns = _ns({"s": [{"role": "user", "content": "ok", "reasoning": "boom"}]}, redact=red)
    r = m.sess_export(ns, "s")
    assert r["session"][0]["reasoning"] == "boom"


def test_dict_keys_stringified_and_nested():
    ns = _ns({"s": [{"role": "user", "content": "c", "receipts": {1: ["SECRET", {2: "SECRET"}]}}]})
    r = m.sess_export(ns, "s")
    assert r["session"][0]["receipts"] == {"1": ["[REDACTED]", {"2": "[REDACTED]"}]}


def test_title_first_user_message_truncated_70():
    long = "x" * 100
    ns = _ns({"s": [{"role": "assistant", "content": "a"},
                    {"role": "user", "content": long},
                    {"role": "user", "content": "second"}]})
    r = m.sess_export(ns, "s")
    assert r["meta"]["title"] == "x" * 70
    # content None -> empty title
    ns2 = _ns({"s": [{"role": "user", "content": None}]})
    assert m.sess_export(ns2, "s")["meta"]["title"] == ""
    ns3 = _ns({"s": [{"role": "assistant", "content": "a"}]})
    assert m.sess_export(ns3, "s")["meta"]["title"] == ""


def test_missing_content_defaults_empty_and_messages_none():
    ns = _ns({"s": [{"role": "assistant"}]})
    r = m.sess_export(ns, "s")
    assert r["session"] == [{"role": "assistant", "content": ""}]
    assert r["messages"] == [{"role": "assistant", "content": None, "ts": None}]


def test_falsy_values_kept_none_dropped():
    ns = _ns({"s": [{"role": "user", "content": "", "ts": 0, "compact": False, "steer": None}]})
    s = m.sess_export(ns, "s")["session"][0]
    assert s == {"role": "user", "content": "", "ts": 0, "compact": False}


def test_meta_missing_or_none_defaults():
    ns = _ns({"s": [{"role": "user", "content": "c"}]}, {"s": None})
    r = m.sess_export(ns, "s")
    assert r["meta"]["ts"] == 0 and r["meta"]["parent_sid"] is None
    assert r["meta_full"] == {"ts": 0, "n": 1, "name": None, "plan": None, "title": None,
                              "parent_sid": None, "fork_at": None}
    ns2 = _ns({"s": [{"role": "user", "content": "c"}]}, {"s": {"ts": None}})
    assert m.sess_export(ns2, "s")["meta"]["ts"] == 0


def test_exported_at_deterministic_int():
    ns = _ns({"s": [{"role": "user", "content": "c"}]}, now=12.99)
    assert m.sess_export(ns, "s")["meta"]["exported_at"] == 12


def test_meta_does_not_mutate_live():
    meta = {"s": {"ts": 1, "name": "SECRET"}}
    sess = {"s": [{"role": "user", "content": "SECRET"}]}
    ns = _ns(sess, meta)
    m.sess_export(ns, "s")
    assert meta == {"s": {"ts": 1, "name": "SECRET"}}
    assert sess == {"s": [{"role": "user", "content": "SECRET"}]}


def test_errors_propagate():
    ns = _ns({"s": [{"role": "user", "content": "c"}]})
    del ns.SESS_META
    with pytest.raises(AttributeError):
        m.sess_export(ns, "s")
    ns2 = _ns({"s": ["notadict"]})
    with pytest.raises(ValueError):
        m.sess_export(ns2, "s")


def test_redact_error_in_messages_propagates():
    def red(s):
        raise RuntimeError("bad")

    ns = _ns({"s": [{"role": "user", "content": "c"}]}, redact=red)
    with pytest.raises(RuntimeError):
        m.sess_export(ns, "s", raw=True)


def test_wrapper_default_raw_false(monkeypatch):
    seen = []

    def fake(h, sid, raw=None):
        seen.append((h, sid, raw))
        return {"x": 1}

    monkeypatch.setattr(g, "_sess_export_core", fake)
    assert g._sess_export("abc") == {"x": 1}
    assert seen == [(sys.modules[g.__name__], "abc", False)]


def test_wrapper_forwards_raw_keyword_and_positional(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "_sess_export_core", lambda h, sid, raw=None: seen.append((sid, raw)))
    g._sess_export("a", raw=True)
    g._sess_export("b", True)
    assert seen == [("a", True), ("b", True)]
    assert g._sess_export("c", raw=0) is None and seen[-1] == ("c", 0)


def test_wrapper_live_context_end_to_end(monkeypatch):
    monkeypatch.setitem(g.SESSIONS, "tst-sess-export", [{"role": "user", "content": "hello", "ts": 1}])
    try:
        r = g._sess_export("tst-sess-export")
        assert r["ok"] is True and r["redacted"] is True and r["meta"]["n"] == 1
        assert g._sess_export("tst-sess-export-missing")["ok"] is False
    finally:
        g.SESS_META.pop("tst-sess-export", None)
