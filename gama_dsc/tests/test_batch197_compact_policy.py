"""Batch 197 offline tests: compaction policy, guards, duplicate early/main call."""
import collections
import json
import math
import os
import re
import threading
import time
import types
from pathlib import Path

import pytest

from gama_core.sessions import compact_policy as cp
from gama_core.sessions import session_ops as so


def msgs(n):
    return [{"role": "user" if i % 2 == 0 else "assistant", "content": "m%d" % i} for i in range(n)]


def make_h(sessions=None, n_thr=40, tok_thr=10 ** 9, pressure=None, hist_tokens=0,
           summary_raises=False):
    calls = {"persist": 0, "events": [], "logs": [], "archive": []}
    h = types.SimpleNamespace()
    h.CONFIG = {"model": "m1"}
    h.HIST_MAX = 100
    h.SESSIONS = {k: collections.deque(v, maxlen=100) for k, v in (sessions or {}).items()}
    h.SESSIONS_LOCK = threading.RLock()
    h.SESS_META = {}
    h._PUBMEM = None
    h._compact_active_work = lambda sid: {"subagents": [], "jobs": [], "processes": []}
    h._compact_after = lambda: n_thr
    h._compact_archive_add = lambda sid, old: calls["archive"].append((sid, list(old)))
    if summary_raises:
        def _st(old):
            raise RuntimeError("boom")
        h._compact_summary_text = _st
    else:
        h._compact_summary_text = lambda old: ("SUM", "fake")
    h._compact_tokens = lambda sid: tok_thr
    h._context_window = lambda model: 1000
    h._ctx_pressure = lambda sid: dict(pressure or {})
    h._cwd_effective = lambda: "/proj"
    h._external_profile = lambda: False
    h._hard_facts = lambda sid: ""
    h._hist_tokens = lambda m: hist_tokens
    h._re = re
    h._sess_deque = lambda sid: h.SESSIONS.setdefault(str(sid or "default"), collections.deque(maxlen=100))
    h._sess_model_get = lambda sid: "m1"
    h.deque = collections.deque
    def persist():
        calls["persist"] += 1
    h._sess_persist = persist
    h._working_set = lambda sid: ""
    h.emit_event = lambda ev: calls["events"].append(ev)
    h.json = json
    h.log = lambda m: calls["logs"].append(m)
    h.os = os
    h.time = time
    return h, calls


def test_policy_env_parsers_and_clamps():
    assert cp.pct_trigger_from_env({}) == 80.0
    assert cp.pct_trigger_from_env({"GAMA_COMPACT_PCT": "0.5"}) == 50.0
    assert cp.pct_trigger_from_env({"GAMA_COMPACT_PCT": "0.1"}) == 20.0
    assert cp.pct_trigger_from_env({"GAMA_COMPACT_PCT": "0.99"}) == 95.0
    assert cp.pct_trigger_from_env({"GAMA_COMPACT_PCT": "90"}) == 90.0
    assert cp.pct_trigger_from_env({"GAMA_COMPACT_PCT": "junk"}) == 80.0
    assert cp.cooldown_from_env({}) == 60.0
    assert cp.cooldown_from_env({"GAMA_COMPACT_COOLDOWN_S": "5"}) == 5.0
    assert cp.cooldown_from_env({"GAMA_COMPACT_COOLDOWN_S": "-1"}) == 0.0
    assert cp.cooldown_from_env({"GAMA_COMPACT_COOLDOWN_S": "99999"}) == 3600.0
    assert cp.cooldown_from_env({"GAMA_COMPACT_COOLDOWN_S": "nan"}) == 60.0
    assert cp.min_new_msgs_from_env({}) == 2
    assert cp.min_new_msgs_from_env({"GAMA_COMPACT_MIN_NEW_MESSAGES": "3"}) == 3
    assert cp.min_new_msgs_from_env({"GAMA_COMPACT_MIN_NEW_MSGS": "4"}) == 4
    assert cp.min_new_msgs_from_env({"GAMA_COMPACT_MIN_NEW_MESSAGES": "0"}) == 0
    assert cp.min_new_msgs_from_env({"GAMA_COMPACT_MIN_NEW_MESSAGES": "999"}) == 100
    assert cp.min_new_msgs_from_env({"GAMA_COMPACT_MIN_NEW_MESSAGES": "junk"}) == 2
    assert cp.inflight_ttl_from_env({}) == 120.0
    assert cp.inflight_ttl_from_env({"GAMA_COMPACT_INFLIGHT_TTL_S": "10"}) == 10.0
    assert cp.inflight_ttl_from_env({"GAMA_COMPACT_INFLIGHT_TTL_S": "9999"}) == 900.0
    assert cp.inflight_ttl_from_env({"GAMA_COMPACT_INFLIGHT_TTL_S": "bad"}) == 120.0


def test_decide_compact_rules_and_garbage():
    d = cp.decide_compact(30, 100, 10.0, 40, 1000)
    assert d["should_compact"] is False and d["reason"] == "below_threshold"
    assert cp.decide_compact(45, 100, 10.0, 40, 1000)["reason"] == "count"
    assert cp.decide_compact(30, 2000, 10.0, 40, 1000)["reason"] == "tokens"
    assert cp.decide_compact(30, 100, 80.0, 40, 1000)["reason"] == "pressure"
    assert cp.decide_compact(30, 100, 10.0, 40, 1000, force=True)["reason"] == "force"
    assert cp.decide_compact(21, 100, 10.0, 40, 1000, force=True)["reason"] == "too_few"
    assert cp.decide_compact(21, 100, 80.0, 40, 1000)["reason"] == "too_few"
    d2 = cp.decide_compact(45, 100, 10.0, 40, 1000)
    assert d2["should_compact"] and d2["drop_count"] == 25 and d2["post_count"] == 20
    # garbage never raises
    for args in [("x", None, "nan", "bad", "bad"), (0, 0, -1, 0, 0)]:
        out = cp.decide_compact(*args)
        assert isinstance(out, dict)


def test_session_ops_cooldown_min_new_and_force(monkeypatch):
    monkeypatch.delenv("GAMA_COMPACT_COOLDOWN_S", raising=False)
    monkeypatch.delenv("GAMA_COMPACT_MIN_NEW_MESSAGES", raising=False)
    monkeypatch.delenv("GAMA_COMPACT_MIN_NEW_MSGS", raising=False)
    h, calls = make_h({"s": msgs(45)}, n_thr=20)
    r1 = so.sess_compact(h, "s")
    assert r1["compacted"] and r1["after"] == 21
    # after compaction 21 msgs; add 1 -> 22 triggers count but cooldown blocks
    h.SESSIONS["s"].append({"role": "user", "content": "new1"})
    r2 = so.sess_compact(h, "s")
    assert r2["ok"] and r2["compacted"] is False and r2.get("reason") == "cooldown"
    assert calls["persist"] == 1 and len(calls["events"]) == 1
    # cooldown off but min_new default 2 blocks with 1 new message
    monkeypatch.setenv("GAMA_COMPACT_COOLDOWN_S", "0")
    r3 = so.sess_compact(h, "s")
    assert r3["compacted"] is False and r3.get("reason") == "min_new_messages"
    # second new message allows compaction
    h.SESSIONS["s"].append({"role": "user", "content": "new2"})
    r4 = so.sess_compact(h, "s")
    assert r4["compacted"] is True
    # force bypasses cooldown/min-new
    h.SESSIONS["s"].append({"role": "user", "content": "new3"})
    r5 = so.sess_compact(h, "s", force=True)
    assert r5["compacted"] is True
    # global count tests untouched
    h2, _ = make_h({"s": msgs(45)}, n_thr=40)
    r6 = so.sess_compact(h2, "s")
    assert r6["compacted"] and r6["after"] == 21 and r6["removed"] == 25


def test_session_ops_cooldown_expiry_clock(monkeypatch):
    monkeypatch.setenv("GAMA_COMPACT_COOLDOWN_S", "10")
    monkeypatch.setenv("GAMA_COMPACT_MIN_NEW_MESSAGES", "2")
    clock = [1000.0]
    h, _ = make_h({"s": msgs(45)}, n_thr=20)
    h.time = types.SimpleNamespace(time=lambda: clock[0])
    assert so.sess_compact(h, "s")["compacted"] is True
    h.SESSIONS["s"].extend([{"role": "user", "content": "a"}, {"role": "user", "content": "b"}])
    clock[0] = 1005.0
    assert so.sess_compact(h, "s").get("reason") == "cooldown"
    clock[0] = 1010.0
    assert so.sess_compact(h, "s")["compacted"] is True


def test_session_ops_inflight_ttl_and_failure_release(monkeypatch):
    monkeypatch.setenv("GAMA_COMPACT_COOLDOWN_S", "0")
    monkeypatch.setenv("GAMA_COMPACT_MIN_NEW_MESSAGES", "0")
    monkeypatch.setenv("GAMA_COMPACT_INFLIGHT_TTL_S", "60")
    started = threading.Event()
    release = threading.Event()
    h, _ = make_h({"s": msgs(45)}, n_thr=40)
    orig = h._compact_summary_text
    def slow(old):
        started.set()
        release.wait(3)
        return orig(old)
    h._compact_summary_text = slow
    res = {}
    th = threading.Thread(target=lambda: res.setdefault("r", so.sess_compact(h, "s")))
    th.start()
    assert started.wait(2)
    r2 = so.sess_compact(h, "s")
    assert r2["compacted"] is False and r2.get("reason") == "in_flight"
    release.set()
    th.join(3)
    assert res["r"]["compacted"] is True
    # failed summary releases in-flight and does not record cooldown
    hf, _ = make_h({"s": msgs(45)}, n_thr=40, summary_raises=True)
    rf = so.sess_compact(hf, "s")
    assert rf["ok"] is False and rf["err"].startswith("compact: boom")
    hf._compact_summary_text = lambda old: ("SUM", "fake")
    assert so.sess_compact(hf, "s")["compacted"] is True
    # stale inflight takeover
    hs, _ = make_h({"s": msgs(45)}, n_thr=40)
    hs._COMPACT_INFLIGHT = {"s": time.time() - 999}
    assert so.sess_compact(hs, "s")["compacted"] is True
    # state isolation between harnesses
    ha, _ = make_h({"s": msgs(45)}, n_thr=40)
    hb, _ = make_h({"s": msgs(45)}, n_thr=40)
    monkeypatch.setenv("GAMA_COMPACT_COOLDOWN_S", "60")
    assert so.sess_compact(ha, "s")["compacted"] is True
    assert so.sess_compact(hb, "s")["compacted"] is True


def test_post_impl_early_main_duplicate_guard_source():
    src = (Path(__file__).resolve().parents[2] / "gama_core" / "web" / "post_impl.py").read_text(encoding="utf-8")
    assert "_early_compacted = False" in src
    assert "_early_compacted = True" in src
    assert 'reason": "early_compacted"' in src
    assert "if _early_compacted:" in src
