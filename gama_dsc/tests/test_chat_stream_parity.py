"""Regression tests for /chat_stream parity with /chat (bounded envelope, plan/mode, lock safety)."""
import json
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import gama_harness as g


def _parse_sse(raw):
    events = []
    for block in raw.split("\n\n"):
        if not block.strip():
            continue
        ev, data = "message", ""
        for line in block.splitlines():
            if line.startswith("event: "):
                ev = line[7:].strip()
            elif line.startswith("data: "):
                data += line[6:].strip()
        try:
            payload = json.loads(data) if data else {}
        except Exception:
            payload = {"_raw": data}
        events.append((ev, payload))
    return events


@pytest.fixture
def stream_server(tmp_path, monkeypatch):
    monkeypatch.setitem(g.CONFIG, "token", "tok")
    monkeypatch.setattr(g, "_sess_isolation_on", lambda: False)
    monkeypatch.setattr(g, "_sess_claim_new", lambda *a, **k: True)
    monkeypatch.setattr(g, "_sess_guard", lambda *a, **k: True)
    monkeypatch.setattr(g, "_structured_shortcircuit", lambda text: None)
    monkeypatch.setattr(g, "_daily_blocked", lambda: None)
    monkeypatch.setattr(g, "_owner_mark", lambda *a, **k: None)
    monkeypatch.setattr(g, "_contract_compile", lambda text: {"limits": [], "required": [], "deliverables": []})
    monkeypatch.setattr(g, "_hist_user_begin", lambda *a, **k: None)
    monkeypatch.setattr(g, "_hist_record", lambda *a, **k: None)
    monkeypatch.setattr(g, "_rewind_snapshot", lambda *a, **k: None)
    monkeypatch.setattr(g, "_sess_compact", lambda *a, **k: {})
    monkeypatch.setattr(g, "_superadmin", lambda *a, **k: False)
    monkeypatch.setattr(g, "_no_limit", lambda: False)
    monkeypatch.setattr(g, "_product_desktop", lambda: False)
    monkeypatch.setattr(g, "_token_admin_ok", lambda *a, **k: False)
    monkeypatch.setattr(g, "_owner_token_ok", lambda *a, **k: False)
    monkeypatch.setattr(g, "_owner_active", lambda *a, **k: False)
    monkeypatch.setattr(g, "PLAN_MODES_FILE", str(tmp_path / "_plan_modes.json"))
    with g.PLAN_MODES_LOCK:
        _saved_modes = dict(g.PLAN_MODES)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), g.HarnessHandler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        yield port
    finally:
        srv.shutdown()
        srv.server_close()
        th.join(timeout=3)
        with g.PLAN_MODES_LOCK:
            g.PLAN_MODES.clear()
            g.PLAN_MODES.update(_saved_modes)


def _post_stream(port, body):
    req = urllib.request.Request(
        "http://127.0.0.1:%d/chat_stream" % port,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Token": "tok"},
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.status, _parse_sse(r.read().decode("utf-8"))


def test_stream_routes_through_bounded_envelope(stream_server, monkeypatch):
    calls = {}

    def fake_bounded(text, sid, max_steps, model, timeout=None):
        calls.update(text=text, sid=sid, max_steps=max_steps, model=model, timeout=timeout)
        return {"ok": True, "say": "hello-stream", "steps": 1, "trajectory": [], "engine": "fake"}

    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)
    sid = "test-stream-bounded"
    status, events = _post_stream(stream_server, {"text": "hello", "sid": sid, "max_steps": 3, "timeout": 7})
    names = [e[0] for e in events]
    assert status == 200
    assert names[:2] == ["meta", "message"]
    assert "result_meta" in names and names[-1] == "done"
    assert calls["sid"] == sid
    assert calls["max_steps"] == 3
    assert 1 <= calls["timeout"] <= 7
    assert events[-1][1].get("ok") is True
    assert not g._sid_lock(sid).locked()


def test_stream_tool_result_does_not_shadow_sid_lock(stream_server, monkeypatch):
    captured = {}
    orig_register = g._stream_register

    def fake_register(q, sid=""):
        captured[str(sid)] = q
        return orig_register(q, sid)

    def fake_bounded(text, sid, max_steps, model, timeout=None):
        q = captured.get(str(sid))
        assert q is not None
        q.put({"type": "tool_result", "sid": sid, "name": "shell", "ok": True, "text": "ok", "diff": "+x"})
        q.put({"type": "gama_text", "sid": sid, "text": "live"})
        time.sleep(0.4)  # let the SSE loop drain live events before the final result
        return {"ok": True, "say": "live done", "steps": 1, "trajectory": [], "engine": "fake"}

    monkeypatch.setattr(g, "_stream_register", fake_register)
    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)
    sid = "test-stream-toolresult"
    status, events = _post_stream(stream_server, {"text": "run shell", "sid": sid, "max_steps": 2})
    names = [e[0] for e in events]
    assert status == 200
    assert "tool_result" in names
    assert "delta" in names
    assert names[-1] == "done"
    # Regression: the tool_result scrub loop used to shadow _sk and leak the per-sid lock.
    assert not g._sid_lock(sid).locked()


def test_stream_plan_mode_and_manual_approval(stream_server, monkeypatch, tmp_path):
    seen = {}
    plan_path = str(tmp_path / "plan-test.md")

    def fake_plan_make(sid, text):
        seen["plan_make"] = (sid, text)
        return {"ok": True, "plan_id": "plan-test", "path": plan_path}

    def fake_bounded(text, sid, max_steps, model, timeout=None):
        seen["plan_mode"] = str(g._PLAN_MODE_V.get() or "")
        return {"ok": True, "say": "predlog plana", "steps": 1, "trajectory": [], "engine": "fake"}

    plan_sets, mode_sets, approve_sets = [], [], []
    orig_plan_set = g._plan_sid_set

    def fake_plan_set(sid, mode):
        plan_sets.append((sid, mode))
        return orig_plan_set(sid, mode)

    monkeypatch.setattr(g, "_plan_make", fake_plan_make)
    monkeypatch.setattr(g, "_plan_sid_set", fake_plan_set)
    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)
    monkeypatch.setattr(g, "_agent_mode_set", lambda sid, mode: mode_sets.append((sid, str(mode))))
    monkeypatch.setattr(g, "_approve_sid_set", lambda sid, on: approve_sets.append((sid, bool(on))))

    sid = "test-stream-plan"
    status, events = _post_stream(stream_server, {"text": "napravi plan", "sid": sid, "mode": "plan"})
    assert status == 200
    assert seen["plan_make"] == (sid, "napravi plan")
    assert seen["plan_mode"] == "plan"
    assert (sid, "plan") in plan_sets
    meta = [p for e, p in events if e == "result_meta"][-1]
    done = [p for e, p in events if e == "done"][-1]
    assert meta.get("plan_id") == "plan-test"
    assert meta.get("plan_path") == plan_path
    assert meta.get("mode") == "plan"
    assert "Plan je pripremljen" in str(done.get("say") or "")
    assert "/plan/plan-test/build" in str(done.get("say") or "")
    assert not g._sid_lock(sid).locked()

    sid2 = "test-stream-manual"
    status2, events2 = _post_stream(stream_server, {"text": "hello", "sid": sid2, "mode": "manual"})
    assert status2 == 200
    assert events2[-1][0] == "done"
    assert (sid2, "manual") in mode_sets
    assert (sid2, True) in approve_sets
    assert not g._sid_lock(sid2).locked()


def test_stream_turn_abort_marks_stop_and_cancels(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_stop_flag_set", lambda sid: calls.append(("stop", sid)))
    monkeypatch.setattr(g, "_deadline_mark", lambda sid: calls.append(("deadline", sid)))
    monkeypatch.setattr(g, "_cancel_sid_io", lambda sid: calls.append(("cancel", sid)))
    g._stream_turn_abort("sid-x")
    assert calls == [("stop", "sid-x"), ("deadline", "sid-x"), ("cancel", "sid-x")]
    g._stream_turn_abort("")
    assert len(calls) == 3


def test_stream_shortcircuit_does_not_abort_itself(stream_server, monkeypatch):
    monkeypatch.setattr(g, "_structured_shortcircuit",
                        lambda text: {"ok": True, "say": "quick", "steps": 0, "fastpath": "test"})
    sid = "test-stream-sc"
    status, events = _post_stream(stream_server, {"text": "quick", "sid": sid})
    assert status == 200
    assert events[-1][0] == "done"
    assert events[-1][1].get("say") == "quick"
    assert not g._stop_flagged(sid)
    assert not g._sid_lock(sid).locked()


def test_stream_clears_stale_stop_flag_before_turn(stream_server, monkeypatch):
    sid = "test-stream-stale-stop"
    g._stop_flag_set(sid)
    seen = {}

    def fake_bounded(text, sid, max_steps, model, timeout=None):
        seen["flagged"] = g._stop_flagged(sid)
        return {"ok": True, "say": "ran", "steps": 1, "trajectory": [], "engine": "fake"}

    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)
    status, events = _post_stream(stream_server, {"text": "hello", "sid": sid})
    assert status == 200
    assert events[-1][0] == "done" and events[-1][1].get("ok") is True
    assert seen["flagged"] is False
    assert not g._stop_flagged(sid)
    assert not g._sid_lock(sid).locked()


def test_stream_plan_make_exception_releases_lock(stream_server, monkeypatch):
    import urllib.error

    def boom(sid, text):
        raise RuntimeError("plan fs failed")

    monkeypatch.setattr(g, "_plan_make", boom)
    sid = "test-stream-plan-err"
    req = urllib.request.Request(
        "http://127.0.0.1:%d/chat_stream" % stream_server,
        data=json.dumps({"text": "plan", "sid": sid, "mode": "plan"}).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Token": "tok"},
    )
    try:
        urllib.request.urlopen(req, timeout=15)
        raise AssertionError("expected HTTP 500")
    except urllib.error.HTTPError as e:
        assert e.code == 500
        body = json.loads(e.read().decode("utf-8"))
        assert "plan mode" in str(body.get("err") or "")
    assert not g._sid_lock(sid).locked()
    with g.PLAN_MODES_LOCK:
        g.PLAN_MODES.pop(sid, None)


def test_stream_deadline_aborts_worker_and_cleans_flags(stream_server, monkeypatch):
    monkeypatch.setenv("GAMA_STREAM_MAX_S", "0.2")
    sid = "test-stream-deadline"
    cancel_calls = []
    orig_cancel = g._cancel_sid_io

    def spy_cancel(s):
        cancel_calls.append(str(s))
        return orig_cancel(s)

    def fake_bounded(text, sid, max_steps, model, timeout=None):
        for _ in range(40):
            if g._stop_flagged(sid):
                return {"ok": False, "stopped": True, "say": "Zaustavljeno.", "steps": 0,
                        "engine": "stopped", "trajectory": []}
            time.sleep(0.05)
        return {"ok": True, "say": "late", "steps": 0, "trajectory": [], "engine": "fake"}

    monkeypatch.setattr(g, "_cancel_sid_io", spy_cancel)
    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)
    status, events = _post_stream(stream_server, {"text": "slow", "sid": sid})
    assert status == 200
    done = [p for e, p in events if e == "done"][-1]
    assert done.get("err") == "stream_deadline_exceeded"
    assert sid in cancel_calls
    # Wait briefly for the bounded worker to observe the stop flag and clean up.
    deadline = time.time() + 2.0
    while time.time() < deadline and (g._sid_lock(sid).locked() or g._stop_flagged(sid)):
        time.sleep(0.05)
    assert not g._sid_lock(sid).locked()
    assert not g._stop_flagged(sid)
