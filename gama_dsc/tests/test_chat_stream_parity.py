"""Regression tests for /chat_stream parity with /chat (bounded envelope, plan/mode, lock safety)."""
import json
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import gama_harness as g

_REAL_HIST_USER_BEGIN = g._hist_user_begin
_REAL_HIST_RECORD = g._hist_record


def _wait_lock_free(sid, timeout=2.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not g._sid_lock(sid).locked():
            return True
        time.sleep(0.02)
    return not g._sid_lock(sid).locked()


def _wait_busy_and_lock_free(sid, expected_busy, timeout=2.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        with g._BUSY_LOCK:
            busy = g.BUSY[0]
        if busy == expected_busy and not g._sid_lock(sid).locked():
            return True
        time.sleep(0.02)
    with g._BUSY_LOCK:
        busy = g.BUSY[0]
    return busy == expected_busy and not g._sid_lock(sid).locked()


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
    monkeypatch.setattr(g, "_llm_configured", lambda: True)
    monkeypatch.setattr(g, "_owner_mark", lambda *a, **k: None)
    monkeypatch.setattr(g, "_contract_compile", lambda text: {"limits": [], "required": [], "deliverables": []})
    monkeypatch.setattr(g, "_hist_user_begin", lambda *a, **k: None)
    monkeypatch.setattr(g, "_hist_record", lambda *a, **k: None)
    monkeypatch.setattr(g, "_sess_persist", lambda *a, **k: None)
    monkeypatch.setattr(g, "_conv_mem_add_turn", lambda *a, **k: None)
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
    with g._BUSY_LOCK:
        _saved_busy = g.BUSY[0]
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
        with g._BUSY_LOCK:
            g.BUSY[0] = _saved_busy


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
    assert _wait_lock_free(sid)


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
    assert _wait_lock_free(sid)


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
    assert _wait_lock_free(sid)

    sid2 = "test-stream-manual"
    status2, events2 = _post_stream(stream_server, {"text": "hello", "sid": sid2, "mode": "manual"})
    assert status2 == 200
    assert events2[-1][0] == "done"
    assert (sid2, "manual") in mode_sets
    assert (sid2, True) in approve_sets
    assert _wait_lock_free(sid2)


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
    assert _wait_lock_free(sid)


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
    assert _wait_lock_free(sid)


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
    assert _wait_lock_free(sid)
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
    assert _wait_lock_free(sid)
    assert not g._stop_flagged(sid)


def _post_json(port, body):
    req = urllib.request.Request(
        "http://127.0.0.1:%d/chat_stream" % port,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Token": "tok"},
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.status, json.loads(r.read().decode("utf-8"))


def _post_stream_error(port, body):
    import urllib.error

    req = urllib.request.Request(
        "http://127.0.0.1:%d/chat_stream" % port,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Token": "tok"},
    )
    try:
        urllib.request.urlopen(req, timeout=15)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))
    raise AssertionError("expected HTTP error")


def test_stream_unknown_and_denied_model_return_400(stream_server, monkeypatch):
    called = {"n": 0}

    def fake_bounded(*a, **k):
        called["n"] += 1
        return {"ok": True, "say": "nope", "steps": 0, "trajectory": [], "engine": "fake"}

    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)
    monkeypatch.setattr(g, "_model_examples", lambda n=3: ["m1", "m2", "m3"])
    monkeypatch.setattr(g, "_model_override_validate", lambda m: None)
    sid = "test-stream-unknown-model"
    code, body = _post_stream_error(stream_server, {"text": "hi", "sid": sid, "model": "bogus-model"})
    assert code == 400
    assert body.get("err") == "unknown model"
    assert body.get("model") == "bogus-model"
    assert body.get("examples") == ["m1", "m2", "m3"]
    assert called["n"] == 0
    assert _wait_lock_free(sid)

    monkeypatch.setattr(g, "_model_override_validate", lambda m: "m1")
    monkeypatch.setattr(g, "_model_denied", lambda m: True)
    sid2 = "test-stream-denied-model"
    code2, body2 = _post_stream_error(stream_server, {"text": "hi", "sid": sid2, "model": "m1"})
    assert code2 == 400
    assert "model currently unavailable" in str(body2.get("err") or "")
    assert called["n"] == 0
    assert _wait_lock_free(sid2)


def test_stream_auto_model_still_streams(stream_server, monkeypatch):
    seen = {}

    def fake_bounded(text, sid, max_steps, model, timeout=None):
        seen["model"] = model
        return {"ok": True, "say": "auto ok", "steps": 0, "trajectory": [], "engine": "fake"}

    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)
    sid = "test-stream-auto-model"
    status, events = _post_stream(stream_server, {"text": "hi", "sid": sid, "model": "auto"})
    assert status == 200
    assert events[-1][0] == "done" and events[-1][1].get("say") == "auto ok"
    assert _wait_lock_free(sid)


def test_stream_input_bounds_return_413(stream_server, monkeypatch):
    called = {"n": 0}

    def fake_bounded(*a, **k):
        called["n"] += 1
        return {"ok": True, "say": "nope", "steps": 0, "trajectory": [], "engine": "fake"}

    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)

    sid = "test-stream-too-long"
    code, body = _post_stream_error(stream_server, {"text": "a" * 60001, "sid": sid})
    assert code == 413
    assert "text je predugacak" in str(body.get("err") or "")
    assert called["n"] == 0 and not g._sid_lock(sid).locked()

    monkeypatch.setenv("GAMA_MAX_TEXT", "100")
    sid2 = "test-stream-max-text"
    code2, body2 = _post_stream_error(stream_server, {"text": "a" * 150, "sid": sid2})
    assert code2 == 413
    assert "text prevelik" in str(body2.get("err") or "")
    assert called["n"] == 0 and not g._sid_lock(sid2).locked()

    sid3 = "test-stream-symbols"
    code3, body3 = _post_stream_error(stream_server, {"text": "!" * 2500, "sid": sid3})
    assert code3 == 413
    assert "not readable text" in str(body3.get("err") or "")
    assert called["n"] == 0 and not g._sid_lock(sid3).locked()


def test_stream_session_budget_preflight(stream_server, monkeypatch):
    budget_calls = []
    called = {"n": 0}

    def fake_bounded(*a, **k):
        called["n"] += 1
        return {"ok": True, "say": "nope", "steps": 0, "trajectory": [], "engine": "fake"}

    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)
    monkeypatch.setattr(g, "_budget_override", lambda usd, tok: budget_calls.append((usd, tok)))
    monkeypatch.setattr(g, "_session_budget_exceeded",
                        lambda sid: {"ok": False, "err": "session_budget", "limit": 1.0,
                                     "session_cost_usd": 2.0, "window_h": 24, "sid": sid})
    sid = "test-stream-budget"
    status, body = _post_json(stream_server, {"text": "hi", "sid": sid, "max_cost_usd": 0.5})
    assert status == 200
    assert body.get("err") == "session_budget"
    assert "Stopped due to session budget" in str(body.get("say") or "")
    assert (0.5, None) in budget_calls
    assert called["n"] == 0
    assert _wait_lock_free(sid)


def test_stream_stop_command_bumps_generation_before_worker(stream_server, monkeypatch):
    order = []
    monkeypatch.setattr(g, "_stop_gen_bump", lambda sid: order.append(("stop", sid)) or 7)
    monkeypatch.setattr(g, "_run_agent_bounded",
                        lambda text, sid, max_steps, model, timeout=None: order.append(("bounded", sid)) or
                        {"ok": True, "say": "ok", "steps": 0, "trajectory": [], "engine": "fake"})
    sid = "test-stream-stopcmd"
    status, events = _post_stream(stream_server, {"text": "stani", "sid": sid})
    assert status == 200
    assert events[-1][0] == "done"
    assert order[:2] == [("stop", sid), ("bounded", sid)]

    sid2 = "test-stream-no-stopcmd"
    status2, events2 = _post_stream(stream_server, {"text": "hello", "sid": sid2})
    assert status2 == 200 and events2[-1][0] == "done"
    assert ("stop", sid2) not in order
    assert ("bounded", sid2) in order


def test_stream_model_validation_exception_fails_closed(stream_server, monkeypatch):
    called = {"n": 0}

    def fake_bounded(*a, **k):
        called["n"] += 1
        return {"ok": True, "say": "nope", "steps": 0, "trajectory": [], "engine": "fake"}

    def boom(m):
        raise RuntimeError("provider registry down")

    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)
    monkeypatch.setattr(g, "_model_override_validate", boom)
    monkeypatch.setattr(g, "_model_examples", lambda n=3: ["m1"])
    sid = "test-stream-model-err"
    code, body = _post_stream_error(stream_server, {"text": "hi", "sid": sid, "model": "deepseek-flash"})
    assert code == 400
    assert "model validation failed" in str(body.get("err") or "")
    assert called["n"] == 0
    assert _wait_lock_free(sid)


def test_stream_stop_command_bumps_even_when_session_budget_exceeded(stream_server, monkeypatch):
    order = []
    monkeypatch.setattr(g, "_stop_gen_bump", lambda sid: order.append(("stop", sid)) or 8)
    monkeypatch.setattr(g, "_run_agent_bounded",
                        lambda *a, **k: order.append(("bounded", "unexpected")) or
                        {"ok": True, "say": "nope", "steps": 0, "trajectory": [], "engine": "fake"})
    monkeypatch.setattr(g, "_session_budget_exceeded",
                        lambda sid: {"ok": False, "err": "session_budget", "limit": 1.0,
                                     "session_cost_usd": 2.0, "window_h": 24, "sid": sid})
    sid = "test-stream-stop-budget"
    status, body = _post_json(stream_server, {"text": "prekini", "sid": sid})
    assert status == 200
    assert body.get("err") == "session_budget"
    assert order == [("stop", sid)]
    assert _wait_lock_free(sid)


def _use_real_history(monkeypatch):
    monkeypatch.setattr(g, "_hist_user_begin", _REAL_HIST_USER_BEGIN)
    monkeypatch.setattr(g, "_hist_record", _REAL_HIST_RECORD)


def test_stream_history_normal_turn_records_one_pair(stream_server, monkeypatch):
    _use_real_history(monkeypatch)
    sid = "test-stream-hist-normal"
    g.SESSIONS.pop(sid, None)
    seen = {}

    def fake_bounded(text, sid, max_steps, model, timeout=None):
        seen["roles_during"] = [m.get("role") for m in list(g._sess_deque(sid))]
        return {"ok": True, "say": "final answer", "steps": 1, "trajectory": [{"tool": "shell", "ok": True}],
                "engine": "fake", "model_served": "m1"}

    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)
    status, events = _post_stream(stream_server, {"text": "hello history", "sid": sid})
    assert status == 200 and events[-1][0] == "done"
    assert seen["roles_during"] == ["user"]
    msgs = list(g._sess_deque(sid))
    assert [m.get("role") for m in msgs] == ["user", "assistant"]
    assert msgs[0].get("content") == "hello history"
    assert msgs[1].get("content") == "final answer"
    assert msgs[1].get("model") == "m1"
    g.SESSIONS.pop(sid, None)


def test_stream_history_records_shortcircuit_turn(stream_server, monkeypatch):
    _use_real_history(monkeypatch)
    sid = "test-stream-hist-sc"
    g.SESSIONS.pop(sid, None)
    monkeypatch.setattr(g, "_structured_shortcircuit",
                        lambda text: {"ok": True, "say": "quick sc", "steps": 0, "fastpath": "test"})
    status, events = _post_stream(stream_server, {"text": "quick history", "sid": sid})
    assert status == 200 and events[-1][1].get("say") == "quick sc"
    msgs = list(g._sess_deque(sid))
    assert [m.get("role") for m in msgs] == ["user", "assistant"]
    assert msgs[0].get("content") == "quick history"
    assert msgs[1].get("content") == "quick sc"
    g.SESSIONS.pop(sid, None)


def test_stream_history_resume_boilerplate_is_stripped(stream_server, monkeypatch):
    _use_real_history(monkeypatch)
    sid = "test-stream-hist-resume"
    g.SESSIONS.pop(sid, None)
    monkeypatch.setattr(g, "_auto_resume_wanted", lambda sid, text: None)
    text = "NASTAVAK ISTOG ZADATKA (test): x\nKORISNIK SADA: pravi tekst"
    monkeypatch.setattr(g, "_run_agent_bounded",
                        lambda text, sid, max_steps, model, timeout=None:
                        {"ok": True, "say": "nastavljeno", "steps": 1, "trajectory": [], "engine": "fake"})
    status, events = _post_stream(stream_server, {"text": text, "sid": sid})
    assert status == 200 and events[-1][0] == "done"
    msgs = list(g._sess_deque(sid))
    assert [m.get("role") for m in msgs] == ["user", "assistant"]
    assert msgs[0].get("content") == "pravi tekst"
    assert "NASTAVAK" not in msgs[0].get("content", "")
    g.SESSIONS.pop(sid, None)


def test_stream_history_error_turn_keeps_only_user(stream_server, monkeypatch):
    _use_real_history(monkeypatch)
    sid = "test-stream-hist-error"
    g.SESSIONS.pop(sid, None)

    def boom(*a, **k):
        raise RuntimeError("worker exploded")

    monkeypatch.setattr(g, "_run_agent_bounded", boom)
    status, events = _post_stream(stream_server, {"text": "will fail", "sid": sid})
    assert status == 200
    assert any(e == "error" for e, _ in events)
    msgs = list(g._sess_deque(sid))
    assert [m.get("role") for m in msgs] == ["user"]
    assert msgs[0].get("content") == "will fail"
    g.SESSIONS.pop(sid, None)


def test_stream_history_cached_result_is_not_recorded(stream_server, monkeypatch):
    _use_real_history(monkeypatch)
    sid = "test-stream-hist-cached"
    g.SESSIONS.pop(sid, None)
    monkeypatch.setattr(g, "_run_agent_bounded",
                        lambda text, sid, max_steps, model, timeout=None:
                        {"ok": True, "say": "cached answer", "cached": True, "steps": 0,
                         "trajectory": [], "engine": "fake"})
    status, events = _post_stream(stream_server, {"text": "cached turn", "sid": sid})
    assert status == 200 and events[-1][0] == "done"
    msgs = list(g._sess_deque(sid))
    assert [m.get("role") for m in msgs] == ["user"]
    g.SESSIONS.pop(sid, None)


def test_hist_user_text_strips_checkpoint_novi_zahtjev():
    txt = "NASTAVAK ISTOG ZADATKA (checkpoint, star 2 min). Zadatak JOS NIJE gotov.\n\nNOVI ZAHTJEV: uradi x"
    assert g._hist_user_text(txt) == "uradi x"
    assert g._hist_user_text("običan tekst") == "običan tekst"


def _vision_item():
    return {"path": "/tmp/opencode/img.png", "mime": "image/png", "sha": "abc", "bytes": 12}


def test_stream_images_vision_inline_propagates_to_worker(stream_server, monkeypatch):
    sid = "test-stream-attach-vision"
    seen = {}
    hist = []
    monkeypatch.setattr(g, "_mm_extract_images",
                        lambda body: ({"items": [_vision_item()], "errors": []}, 200))
    monkeypatch.setattr(g, "_mm_vision_ok", lambda model: True)
    monkeypatch.setattr(g, "_mm_vision_fallback_from_body",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("fallback must not run")))
    monkeypatch.setattr(g, "_hist_user_begin",
                        lambda sid, utext, attachments=None: hist.append((sid, utext, attachments)))

    def fake_bounded(text, sid, max_steps, model, timeout=None):
        seen["text"] = text
        seen["mm"] = g._mm_images_get()
        seen["media"] = g._MEDIA_REQ_V.get()
        return {"ok": True, "say": "slika ok", "steps": 1, "trajectory": [], "engine": "fake"}

    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)
    status, events = _post_stream(stream_server, {"text": "šta je na slici", "sid": sid,
                                                  "images": [{"path": "/tmp/opencode/img.png"}]})
    assert status == 200 and events[-1][0] == "done"
    assert seen["text"] == "šta je na slici"
    assert len(seen["mm"]) == 1 and seen["mm"][0]["path"].endswith("img.png")
    assert seen["media"] == 1
    assert hist and hist[0][1] == "šta je na slici"
    assert hist[0][2] and hist[0][2][0]["filename"] == "img.png" and hist[0][2][0]["is_image"] is True


def test_stream_images_non_vision_fallback_description(stream_server, monkeypatch):
    sid = "test-stream-attach-fallback"
    seen = {}
    monkeypatch.setattr(g, "_mm_extract_images",
                        lambda body: ({"items": [_vision_item()], "errors": []}, 200))
    monkeypatch.setattr(g, "_mm_vision_ok", lambda model: False)
    monkeypatch.setattr(g, "_mm_vision_fallback_from_body",
                        lambda items, prompt, text: (str(text) + "\n\n[OPIS] mačka", ["stub"]))

    def fake_bounded(text, sid, max_steps, model, timeout=None):
        seen["text"] = text
        seen["mm"] = g._mm_images_get()
        seen["media"] = g._MEDIA_REQ_V.get()
        return {"ok": True, "say": "vidim mačku", "steps": 0, "trajectory": [], "engine": "fake"}

    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)
    status, events = _post_stream(stream_server, {"text": "opiši", "sid": sid,
                                                  "images": [{"path": "/tmp/opencode/img.png"}]})
    assert status == 200 and events[-1][0] == "done"
    assert "[OPIS] mačka" in seen["text"]
    assert seen["mm"] == []
    assert seen["media"] == 1


def test_stream_invalid_images_return_error_before_sse(stream_server, monkeypatch):
    called = {"n": 0}
    monkeypatch.setattr(g, "_mm_extract_images",
                        lambda body: ({"items": [], "errors": ["too many images"]}, 413))
    monkeypatch.setattr(g, "_run_agent_bounded",
                        lambda *a, **k: called.__setitem__("n", called["n"] + 1) or
                        {"ok": True, "say": "nope", "steps": 0, "trajectory": [], "engine": "fake"})
    sid = "test-stream-attach-invalid"
    code, body = _post_stream_error(stream_server, {"text": "hi", "sid": sid, "images": [{"x": 1}]})
    assert code == 413
    assert body.get("multimodal") is True
    assert "too many images" in (body.get("errors") or [])
    assert called["n"] == 0
    assert _wait_lock_free(sid)


def test_stream_files_document_and_unresolved(stream_server, monkeypatch):
    sid = "test-stream-attach-files"
    seen = {}

    def fake_resolve(sid, raw):
        return "/tmp/opencode/doc.txt" if raw == "doc.txt" else ""

    def fake_attach(text, sid, files):
        seen["attach_files"] = list(files)
        return str(text) + "\n\n[DOC:%s]" % ",".join(files)

    monkeypatch.setattr(g, "_media_resolve", fake_resolve)
    monkeypatch.setattr(g, "_media_attach_block", fake_attach)

    def fake_bounded(text, sid, max_steps, model, timeout=None):
        seen["text"] = text
        seen["media"] = g._MEDIA_REQ_V.get()
        return {"ok": True, "say": "dokument ok", "steps": 0, "trajectory": [], "engine": "fake"}

    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)
    status, events = _post_stream(stream_server, {"text": "analiziraj", "sid": sid,
                                                  "files": ["doc.txt", "missing.bin"]})
    assert status == 200 and events[-1][0] == "done"
    assert seen["attach_files"] == ["doc.txt"]
    assert "[DOC:doc.txt]" in seen["text"]
    assert "[PRILOZI]" in seen["text"] and "missing.bin" in seen["text"]
    assert seen["media"] == 2


def test_stream_audio_file_transcript_and_history_attachments(stream_server, monkeypatch):
    import types
    import sys

    sid = "test-stream-attach-audio"
    seen = {}
    hist = []
    fake_mm = types.SimpleNamespace(transcribe=lambda p: "zdravo iz audio fajla")
    monkeypatch.setitem(sys.modules, "gama_multimedia", fake_mm)
    monkeypatch.setattr(g, "_media_resolve", lambda sid, raw: "/tmp/opencode/clip.mp3")
    monkeypatch.setattr(g, "_hist_user_begin",
                        lambda sid, utext, attachments=None: hist.append((sid, utext, attachments)))

    def fake_bounded(text, sid, max_steps, model, timeout=None):
        seen["text"] = text
        return {"ok": True, "say": "transkribovano", "steps": 0, "trajectory": [], "engine": "fake"}

    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)
    status, events = _post_stream(stream_server, {"text": "poslušaj", "sid": sid, "files": ["clip.mp3"]})
    assert status == 200 and events[-1][0] == "done"
    assert '[Glasovna poruka: "zdravo iz audio fajla"]' in seen["text"]
    assert hist and hist[0][1] == "poslušaj"
    assert hist[0][2] and hist[0][2][0]["filename"] == "clip.mp3" and hist[0][2][0]["is_audio"] is True


def test_stream_image_only_request_gets_default_prompt(stream_server, monkeypatch):
    sid = "test-stream-attach-image-only"
    seen = {}
    monkeypatch.setattr(g, "_mm_extract_images",
                        lambda body: ({"items": [_vision_item()], "errors": []}, 200))
    monkeypatch.setattr(g, "_mm_vision_ok", lambda model: True)

    def fake_bounded(text, sid, max_steps, model, timeout=None):
        seen["text"] = text
        return {"ok": True, "say": "opis slike", "steps": 0, "trajectory": [], "engine": "fake"}

    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)
    status, events = _post_stream(stream_server, {"sid": sid, "images": [{"path": "/tmp/opencode/img.png"}]})
    assert status == 200 and events[-1][0] == "done"
    assert seen["text"] == "Opiši priloženu sliku."


def test_stream_enriched_attachment_text_obeys_bounds(stream_server, monkeypatch):
    called = {"n": 0}
    sid = "test-stream-attach-too-big"
    monkeypatch.setenv("GAMA_MAX_TEXT", "100")
    monkeypatch.setattr(g, "_media_resolve", lambda sid, raw: "/tmp/opencode/doc.txt")
    monkeypatch.setattr(g, "_media_attach_block", lambda text, sid, files: str(text) + "x" * 200)
    monkeypatch.setattr(g, "_run_agent_bounded",
                        lambda *a, **k: called.__setitem__("n", called["n"] + 1) or
                        {"ok": True, "say": "nope", "steps": 0, "trajectory": [], "engine": "fake"})
    code, body = _post_stream_error(stream_server, {"text": "hi", "sid": sid, "files": ["doc.txt"]})
    assert code == 413
    assert "text prevelik" in str(body.get("err") or "")
    assert called["n"] == 0
    assert _wait_lock_free(sid)


def test_chat_endpoint_uses_shared_attachment_helper(stream_server, monkeypatch):
    sid = "test-chat-attach-shared"
    seen = {}
    hist = []
    monkeypatch.setattr(g, "_mm_extract_images",
                        lambda body: ({"items": [_vision_item()], "errors": []}, 200))
    monkeypatch.setattr(g, "_mm_vision_ok", lambda model: True)
    monkeypatch.setattr(g, "_hist_user_begin",
                        lambda sid, utext, attachments=None: hist.append((sid, utext, attachments)))

    def fake_bounded(text, sid, max_steps, model, timeout=None):
        seen["text"] = text
        seen["mm"] = g._mm_images_get()
        seen["media"] = g._MEDIA_REQ_V.get()
        return {"ok": True, "say": "chat attach ok", "steps": 0, "trajectory": [], "engine": "fake"}

    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)
    req = urllib.request.Request(
        "http://127.0.0.1:%d/chat" % stream_server,
        data=json.dumps({"text": "opis slike", "sid": sid, "images": [{"path": "/tmp/opencode/img.png"}]}).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Token": "tok"},
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        out = json.loads(r.read().decode("utf-8"))
    assert r.status == 200 and out.get("ok") is True and out.get("say") == "chat attach ok"
    assert seen["text"] == "opis slike"
    assert len(seen["mm"]) == 1 and seen["media"] == 1
    assert hist and hist[0][1] == "opis slike" and hist[0][2][0]["is_image"] is True


def test_stream_empty_without_attachments_rejected_before_session_claim(stream_server, monkeypatch):
    claimed = []
    monkeypatch.setattr(g, "_sess_claim_new", lambda sid, tok: claimed.append(sid) or True)
    sid = "test-stream-empty"
    code, body = _post_stream_error(stream_server, {"text": "   ", "sid": sid})
    assert code == 400 and body.get("err") == "no text"
    assert claimed == []
    assert _wait_lock_free(sid)


def test_stream_busy_max_zero_returns_429_json_without_sse(stream_server, monkeypatch):
    monkeypatch.setattr(g, "MAX_BUSY", 0)
    with g._BUSY_LOCK:
        base = g.BUSY[0]
    sid = "test-stream-busy-full"
    code, body = _post_stream_error(stream_server, {"text": "hi", "sid": sid})
    assert code == 429
    assert body.get("ok") is False
    assert "busy" in str(body.get("err") or "")
    assert body.get("max_busy") == 0
    assert body.get("busy") == base
    assert isinstance(body.get("retry_after"), int)
    with g._BUSY_LOCK:
        assert g.BUSY[0] == base
    assert _wait_lock_free(sid)


def test_chat_and_stream_busy_429_same_shape(stream_server, monkeypatch):
    import urllib.error
    monkeypatch.setattr(g, "MAX_BUSY", 0)

    def post_error(path, sid):
        req = urllib.request.Request(
            "http://127.0.0.1:%d%s" % (stream_server, path),
            data=json.dumps({"text": "hi", "sid": sid}).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-Token": "tok"},
        )
        try:
            urllib.request.urlopen(req, timeout=15)
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))
        raise AssertionError("expected 429")

    c1, b1 = post_error("/chat_stream", "test-busy-shape-stream")
    c2, b2 = post_error("/chat", "test-busy-shape-chat")
    assert c1 == 429 and c2 == 429
    for k in ("ok", "busy", "max_busy", "retry_after"):
        assert b1.get(k) == b2.get(k), k
    assert b1["max_busy"] == b2["max_busy"] == 0
    assert b1["retry_after"] == b2["retry_after"]


def test_stream_busy_restored_on_success_error_and_thread_failure(stream_server, monkeypatch):
    with g._BUSY_LOCK:
        base = g.BUSY[0]

    monkeypatch.setattr(g, "_run_agent_bounded",
                        lambda text, sid, max_steps, model, timeout=None:
                        {"ok": True, "say": "ok", "steps": 0, "trajectory": [], "engine": "fake"})
    sid1 = "test-busy-ok"
    status, events = _post_stream(stream_server, {"text": "hi", "sid": sid1})
    assert status == 200 and events[-1][0] == "done"
    assert _wait_busy_and_lock_free(sid1, base)

    monkeypatch.setattr(g, "_run_agent_bounded",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    sid2 = "test-busy-error"
    status2, events2 = _post_stream(stream_server, {"text": "hi", "sid": sid2})
    assert status2 == 200 and any(e == "error" for e, _ in events2)
    assert _wait_busy_and_lock_free(sid2, base)

    monkeypatch.setattr(g, "_ts_thread",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no thread")))
    sid3 = "test-busy-thread-fail"
    status3, events3 = _post_stream(stream_server, {"text": "hi", "sid": sid3})
    assert status3 == 200
    assert any(e == "done" and p.get("err") == "stream_worker_start_failed" for e, p in events3)
    assert _wait_busy_and_lock_free(sid3, base)


def test_stream_busy_restored_on_plan_failure_and_closing_429(stream_server, monkeypatch):
    with g._BUSY_LOCK:
        base = g.BUSY[0]

    monkeypatch.setattr(g, "_plan_make", lambda sid, text: (_ for _ in ()).throw(RuntimeError("plan fail")))
    sid1 = "test-busy-plan-fail"
    code, body = _post_stream_error(stream_server, {"text": "plan", "sid": sid1, "mode": "plan"})
    assert code == 500 and "plan mode" in str(body.get("err") or "")
    assert _wait_busy_and_lock_free(sid1, base)

    sid2 = "test-busy-closing"
    lk = g._sid_lock(sid2)
    assert lk.acquire(timeout=1)
    monkeypatch.setattr(g, "_interrupt_busy_sid", lambda *a, **k: False)
    try:
        code2, body2 = _post_stream_error(stream_server, {"text": "hi", "sid": sid2})
        assert code2 == 429 and "still closing" in str(body2.get("err") or "")
        with g._BUSY_LOCK:
            assert g.BUSY[0] == base
    finally:
        try:
            lk.release()
        except Exception:
            pass


def test_stream_busy_release_is_once_and_does_not_double_decrement(stream_server, monkeypatch):
    with g._BUSY_LOCK:
        base = g.BUSY[0]
    rel = g._busy_release_once_factory()
    assert g._busy_try_acquire()[0] is True
    assert rel() is True
    assert rel() is False
    with g._BUSY_LOCK:
        assert g.BUSY[0] == base

    # A failing stream while an unrelated request occupies one slot must restore that slot exactly.
    with g._BUSY_LOCK:
        g.BUSY[0] = base + 1
    try:
        monkeypatch.setattr(g, "_ts_thread",
                            lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no thread")))
        sid = "test-busy-no-double"
        status, events = _post_stream(stream_server, {"text": "hi", "sid": sid})
        assert status == 200 and events[-1][0] == "done"
        assert _wait_busy_and_lock_free(sid, base + 1)
    finally:
        with g._BUSY_LOCK:
            g.BUSY[0] = base
