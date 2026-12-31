# -*- coding: utf-8 -*-
"""Characterization tests for extracted gama_sess_import (offline, fake harness)."""
import collections
import json
import os
import re
import threading
import time
import types

import gama_harness as g
import gama_sess_import as sim


def make_h(hist_max=1000, owner=True, token_cfg="cfgtok"):
    h = types.SimpleNamespace()
    h.CONFIG = {"token": token_cfg}
    h.HIST_MAX = hist_max
    h.HIST_REASON_MAX = 10
    h.SESSIONS = {}
    h.SESSIONS_LOCK = threading.RLock()
    h.SESS_META = {}
    h.calls = types.SimpleNamespace(owner_ok=[], claim=[], touch=[], persist=0, steps=[])
    h.owner_result = owner
    h.claim_raises = False
    h.persist_raises = False
    h.touch_raises = False

    def steps_compact(steps):
        h.calls.steps.append(steps)
        return [{"s": str(x)} for x in steps]

    def redact(s):
        return str(s).replace("SECRET", "***")

    def sess_deque(sid):
        return h.SESSIONS.setdefault(sid, collections.deque(maxlen=None))

    def meta_touch(sid, ts=None, n=None, extra=None):
        if h.touch_raises:
            raise RuntimeError("touch")
        h.calls.touch.append((sid, ts, n, dict(extra or {})))
        m = h.SESS_META.setdefault(sid, {})
        m.update(extra or {})
        m["n"] = n

    def owner_claim(sid, tok):
        h.calls.claim.append((sid, tok))
        if h.claim_raises:
            raise RuntimeError("claim")

    def owner_ok(sid, tok):
        h.calls.owner_ok.append((sid, tok))
        return h.owner_result

    def persist():
        h.calls.persist += 1
        if h.persist_raises:
            raise OSError("disk")

    h._hist_steps_compact = steps_compact
    h._re = re
    h._redact_secrets = redact
    h._sess_deque = sess_deque
    h._sess_meta_touch = meta_touch
    h._sess_owner_claim = owner_claim
    h._sess_owner_ok = owner_ok
    h._sess_persist = persist
    h.json = json
    h.os = os
    h.time = time
    return h


def U(c="hi", **kw):
    d = {"role": "user", "content": c}
    d.update(kw)
    return d


def run(h, msgs, sid="s1", **kw):
    return sim.sess_import(h, sid, msgs, **kw)


def test_invalid_messages():
    h = make_h()
    for bad in (None, [], "x", {"a": 1}):
        r = run(h, bad)
        assert r == {"ok": False, "err": "messages must be a non-empty list"}
    assert h.calls.persist == 0


def test_too_many_messages_uses_live_hist_max():
    h = make_h(hist_max=2)
    r = run(h, [U(), U(), U()])
    assert r == {"ok": False, "err": "too many messages (max 2)"}
    h.HIST_MAX = 3
    assert run(h, [U(), U(), U()])["ok"] is True
    h.HIST_MAX = 0  # falsy -> 1000
    assert run(h, [U()], sid="s2")["ok"] is True


def test_hist_max_truncates_to_tail():
    h = make_h(hist_max=2)
    r = run(h, [U("a"), U("b")])
    assert r["count"] == 2
    h.HIST_MAX = 5
    run(h, [U(str(i)) for i in range(5)], sid="s2")
    h.HIST_MAX = 3
    # fits max_msgs 3, tail slice [-3:]
    r = run(h, [U("1"), U("2"), U("3")], sid="s3")
    assert r["count"] == 3


def test_payload_limit(monkeypatch):
    h = make_h()
    monkeypatch.setenv("GAMA_SESSION_IMPORT_MAX_BYTES", "50")
    r = run(h, [U("x" * 100)])
    assert r == {"ok": False, "err": "payload too large (max 50 bytes)"}
    monkeypatch.setenv("GAMA_SESSION_IMPORT_MAX_BYTES", "garbage")
    assert run(h, [U("x" * 100)])["ok"] is True
    monkeypatch.setenv("GAMA_SESSION_IMPORT_MAX_BYTES", "")
    assert run(h, [U("x")], sid="s2")["ok"] is True


def test_invalid_message_shapes():
    h = make_h()
    assert run(h, ["x"])["err"] == "message 0 is not an object"
    r = run(h, [U(), {"role": "bogus" * 10, "content": "x"}])
    assert r["err"].startswith("message 1: invalid role ")
    assert len("bogus" * 10) > 20 and "bogus" * 4 in r["err"] and "bogus" * 5 not in r["err"]
    assert run(h, [{"role": "user"}])["err"] == "message 0: content is not text"
    assert run(h, [{"role": "user", "content": 5}])["err"] == "message 0: content is not text"
    assert run(h, [U("x" * 200001)])["err"] == "message 0: content too long"
    assert h.calls.persist == 0
    assert h.SESSIONS == {}


def test_content_dict_list_serialized_and_redacted():
    h = make_h()
    run(h, [U({"k": "SECRET"}), {"role": "tool", "content": ["a", "é"]}])
    d = list(h.SESSIONS["s1"])
    assert d[0]["content"] == '{"k": "***"}'
    assert d[1]["content"] == '["a", "é"]'
    assert d[1]["role"] == "tool"


def test_field_filtering_and_sanitization():
    h = make_h()
    m = U("SECRET c", ts="12", reasoning="SECRET0123456789ZZ", model="m" * 200,
          notes="n" * 5000, compact="c" * 5000, steer=True, steer_id="id" * 100,
          unknown="drop", extra=1)
    run(h, [m])
    o = list(h.SESSIONS["s1"])[0]
    assert o["content"] == "*** c"
    assert o["ts"] == 12
    assert o["reasoning"] == "***0123456"  # redact first, then cut to HIST_REASON_MAX=10
    assert len(o["model"]) == 120
    assert len(o["notes"]) == 4000 and len(o["compact"]) == 4000
    assert o["steer"] is True and len(o["steer_id"]) == 120
    assert "unknown" not in o and "extra" not in o


def test_bad_ts_and_wrong_types_ignored():
    h = make_h()
    run(h, [U(ts="abc", reasoning=5, model=1, notes=[], compact=2, steer="yes", steer_id=3,
              steps="x", receipts="x", attachments="x", compact_info="x")])
    o = list(h.SESSIONS["s1"])[0]
    assert o == {"role": "user", "content": "hi"}


def test_compact_info_receipts():
    h = make_h()
    ci = {"a": "SECRET"}
    rc = [{"i": i} for i in range(100)]
    run(h, [U(compact_info=ci, receipts=rc)])
    o = list(h.SESSIONS["s1"])[0]
    assert o["compact_info"] == {"a": "***"}
    assert o["receipts"] == rc[:60]
    # too large -> dropped
    run(h, [U(compact_info={"a": "x" * 9000}, receipts=[{"a": "x" * 70000}])], sid="s2")
    o = list(h.SESSIONS["s2"])[0]
    assert "compact_info" not in o and "receipts" not in o
    # list compact_info capped at 20 items
    run(h, [U(compact_info=list(range(30)))], sid="s3")
    assert list(h.SESSIONS["s3"])[0]["compact_info"] == list(range(20))


def test_steps_compaction():
    h = make_h()
    run(h, [U(steps=[1, 2])])
    assert list(h.SESSIONS["s1"])[0]["steps"] == [{"s": "1"}, {"s": "2"}]
    assert h.calls.steps == [[1, 2]]
    run(h, [U(steps=[])], sid="s2")  # empty compact result omitted
    assert "steps" not in list(h.SESSIONS["s2"])[0]
    h._hist_steps_compact = lambda s: (_ for _ in ()).throw(ValueError("x"))
    assert run(h, [U(steps=[1])], sid="s3")["ok"] is True
    assert "steps" not in list(h.SESSIONS["s3"])[0]


def test_attachments():
    h = make_h()
    atts = [{"filename": "SECRET.png", "is_image": 1, "mime": "image/png", "extra": 1},
            "str", {"nofile": 1}, {"filename": "a" * 300, "is_audio": True}] + \
           [{"filename": "f%d" % i} for i in range(10)]
    run(h, [U(attachments=atts)])
    a = list(h.SESSIONS["s1"])[0]["attachments"]
    assert a[0] == {"filename": "***.png", "is_image": True, "is_audio": False, "mime": "image/png"}
    assert len(a[1]["filename"]) == 200 and a[1]["is_audio"] is True and a[1]["mime"] == ""
    assert len(a) == 6  # only first 8 entries considered: 2 valid + f0..f3


def test_sid_validation_and_autogen():
    h = make_h()
    assert run(h, [U()], sid="bad sid")["err"] == "invalid sid"
    assert run(h, [U()], sid="a" * 201)["err"] == "invalid sid"
    r = run(h, [U()], sid="")
    assert r["ok"] and r["sid"].startswith("import-") and len(r["sid"]) == 15
    r = run(h, [U()], sid=None)
    assert r["sid"].startswith("import-")
    assert run(h, [U()], sid="  ok:1  ")["sid"] == "ok:1"


def test_owner_mismatch_and_no_owner():
    h = make_h(owner=False)
    r = run(h, [U()])
    assert r == {"ok": False, "err": "sid pripada drugom vlasniku", "sid": "s1"}
    assert h.calls.persist == 0 and h.SESSIONS == {}
    h = make_h(owner=None)
    assert run(h, [U()])["ok"] is True  # unknown sid with owner None -> allowed
    r = run(h, [U()])  # existing non-empty session without owner -> refused
    assert r == {"ok": False, "err": "sid has no owner", "sid": "s1"}
    h.SESSIONS["e"] = collections.deque()  # empty deque counts as not existing
    assert run(h, [U()], sid="e")["ok"] is True


def test_token_resolution_and_claim():
    h = make_h()
    run(h, [U()], token="mytok")
    assert h.calls.owner_ok == [("s1", "mytok")]
    assert h.calls.claim == [("s1", "mytok")]
    h2 = make_h(token_cfg="cfgtok")
    run(h2, [U()])
    assert h2.calls.owner_ok == [("s1", "cfgtok")]
    assert h2.calls.claim == [("s1", "cfgtok")]
    h3 = make_h()
    h3.CONFIG = {}
    run(h3, [U()])
    assert h3.calls.claim == [("s1", "")]


def test_claim_error_swallowed():
    h = make_h()
    h.claim_raises = True
    assert run(h, [U()])["ok"] is True
    assert h.calls.persist == 1


def test_append_vs_new():
    h = make_h()
    run(h, [U("a"), U("b")])
    r = run(h, [U("c")], append=True)
    assert r["append"] is True and r["count"] == 1 and r["messages"] == 1
    assert [m["content"] for m in h.SESSIONS["s1"]] == ["a", "b", "c"]
    r = run(h, [U("z")])
    assert r == {"ok": True, "sid": "s1", "count": 1, "messages": 1,
                 "append": False, "v": 2, "redacted": True}
    assert [m["content"] for m in h.SESSIONS["s1"]] == ["z"]
    assert h.calls.touch[0][2] == 2 and h.calls.touch[1][2] == 3
    assert h.calls.touch[-1][2] == 1


def test_meta_sanitization():
    h = make_h()
    meta = {"name": "  my   SECRET  name ", "title": "t" * 300, "plan": "p" * 2000,
            "parent_sid": " par:1 ", "fork_at": 7.9, "other": "x"}
    run(h, [U()], meta=meta)
    sid, ts, n, extra = h.calls.touch[-1]
    assert extra == {"name": "my *** name", "title": "t" * 120, "plan": "p" * 1200,
                     "parent_sid": "par:1", "fork_at": 7}
    assert isinstance(ts, int)


def test_meta_rejects_bad_values():
    h = make_h()
    run(h, [U()], meta={"name": "   ", "title": 5, "plan": 3, "parent_sid": "bad sid",
                        "fork_at": True})
    assert h.calls.touch[-1][3] == {}
    run(h, [U()], sid="s2", meta="notdict")
    assert h.calls.touch[-1][3] == {}
    run(h, [U()], sid="s3", meta={"parent_sid": 5, "fork_at": "3"})
    assert h.calls.touch[-1][3] == {}


def test_meta_merge_on_append_keeps_existing():
    h = make_h()
    h.SESS_META["s1"] = {"name": "old", "title": "", "plan": None}
    meta = {"name": "new", "title": "T", "plan": "P", "fork_at": 0}
    run(h, [U()], append=True, meta=meta)
    assert h.calls.touch[-1][3] == {"title": "T", "plan": "P", "fork_at": 0}
    run(h, [U()], meta=meta)  # non-append overwrites
    assert h.calls.touch[-1][3] == {"name": "new", "title": "T", "plan": "P", "fork_at": 0}


def test_meta_touch_error_swallowed_and_persist_called():
    h = make_h()
    h.touch_raises = True
    r = run(h, [U()])
    assert r["ok"] is True and h.calls.persist == 1


def test_persist_error_propagates():
    h = make_h()
    h.persist_raises = True
    try:
        run(h, [U()])
    except OSError as e:
        assert str(e) == "disk"
    else:
        raise AssertionError("expected OSError")
    assert len(h.SESSIONS["s1"]) == 1  # stored before persist failure


def test_wrapper_forwards_kwargs(monkeypatch):
    seen = {}

    def fake(harness, sid, messages, token="", append=False, meta=None):
        seen.update(harness=harness, sid=sid, messages=messages, token=token,
                    append=append, meta=meta)
        return {"ok": True}

    monkeypatch.setattr(g, "_sess_import_core", fake)
    r = g._sess_import("sx", [U()], token="t", append=True, meta={"name": "n"})
    assert r == {"ok": True}
    assert seen["harness"] is g and seen["sid"] == "sx"
    assert seen["token"] == "t" and seen["append"] is True and seen["meta"] == {"name": "n"}
    g._sess_import("sy", [U()])
    assert seen["token"] == "" and seen["append"] is False and seen["meta"] is None
