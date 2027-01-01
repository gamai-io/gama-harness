"""Regression tests for SSE replay/ring, queue backpressure, /chat_stream tail drain + gama_reset."""
import json
import queue
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

import gama_harness as g


def _parse_sse(raw):
    events = []
    for block in raw.split("\n\n"):
        if not block.strip():
            continue
        ev, data, eid = "message", "", ""
        for line in block.splitlines():
            if line.startswith("event: "):
                ev = line[7:].strip()
            elif line.startswith("data: "):
                data += line[6:].strip()
            elif line.startswith("id: "):
                eid = line[4:].strip()
        try:
            payload = json.loads(data) if data else {}
        except Exception:
            payload = {"_raw": data}
        events.append((ev, payload, eid))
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
        with g._BUSY_LOCK:
            g.BUSY[0] = _saved_busy


def _post_stream(port, body):
    req = urllib.request.Request(
        "http://127.0.0.1:%d/chat_stream" % port,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Token": "tok"},
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status, _parse_sse(r.read().decode("utf-8"))


# ------------------------- queue backpressure -------------------------

def test_stream_put_drops_oldest_text_not_control_events():
    q = queue.Queue(maxsize=3)
    assert g._stream_put(q, {"type": "gama_text", "text": "a", "sid": "s"})
    assert g._stream_put(q, {"type": "tool_call", "name": "shell", "sid": "s"})
    assert g._stream_put(q, {"type": "done", "ok": True, "sid": "s"})
    assert q.full()
    # incoming text drops oldest text delta, not tool_call/done
    assert g._stream_put(q, {"type": "gama_text", "text": "b", "sid": "s"}) is True
    items = []
    while not q.empty():
        items.append(q.get_nowait())
    types = [x["type"] for x in items]
    assert "tool_call" in types and "done" in types
    assert any(x["type"] == "gama_text" and x["text"] == "b" for x in items)
    assert not any(x.get("text") == "a" for x in items)


def test_stream_put_keeps_terminal_events_when_queue_full_of_controls():
    q = queue.Queue(maxsize=3)
    g._stream_put(q, {"type": "tool_call", "name": "x", "sid": "s"})
    g._stream_put(q, {"type": "done", "ok": True, "sid": "s"})
    g._stream_put(q, {"type": "error", "err": "e", "sid": "s"})
    # incoming text with no text in queue: reject text, never evict controls
    assert g._stream_put(q, {"type": "gama_text", "text": "z", "sid": "s"}) is False
    types = []
    while not q.empty():
        types.append(q.get_nowait()["type"])
    assert "done" in types and "error" in types
    # incoming control evicts oldest non-terminal control, keeps done/error
    q2 = queue.Queue(maxsize=3)
    g._stream_put(q2, {"type": "tool_call", "name": "a", "sid": "s"})
    g._stream_put(q2, {"type": "done", "ok": True, "sid": "s"})
    g._stream_put(q2, {"type": "error", "err": "e", "sid": "s"})
    assert g._stream_put(q2, {"type": "tool_result", "name": "a", "sid": "s"}) is True
    types2 = []
    while not q2.empty():
        types2.append(q2.get_nowait()["type"])
    assert "tool_result" in types2 and "done" in types2 and "error" in types2
    assert "tool_call" not in types2


# ------------------------- replay ring -------------------------

def test_emit_event_fills_replay_ring_without_subscribers(monkeypatch):
    sid = "sid-ring-no-sub-test"
    monkeypatch.setattr(g, "_evlog_append", lambda *a, **k: None)
    monkeypatch.setattr(g, "_live_append", lambda *a, **k: None)
    monkeypatch.setattr(g, "_streamed_sid_mark", lambda *a, **k: None)
    with g._STREAM_RING_LOCK:
        g._STREAM_RING.pop(sid, None)
        old_seq = g._SSE_SEQ[0]
    try:
        for txt in ["a", "b", "c", "d", "e"]:
            g.emit_event({"type": "gama_text", "text": txt, "sid": sid})
        with g._STREAM_RING_LOCK:
            ring = list(g._STREAM_RING.get(sid) or [])
        assert len(ring) == 5
        seqs = [q for q, _ in ring]
        assert seqs == sorted(seqs) and len(set(seqs)) == 5
        assert "".join(ev.get("text") or "" for _, ev in ring) == "abcde"
        replay = g._sse_ring_since(sid, seqs[1])
        assert [ev.get("text") for _, ev in replay] == ["c", "d", "e"]
    finally:
        with g._STREAM_RING_LOCK:
            g._STREAM_RING.pop(sid, None)
            g._SSE_SEQ[0] = max(old_seq, g._SSE_SEQ[0])


def test_stream_replay_registers_before_snapshot():
    src = Path(g.__file__).read_text(encoding="utf-8") + "\n" + (
        Path(g.__file__).resolve().parent / "gama_core" / "web" / "get_impl.py").read_text(encoding="utf-8")
    i = src.index("STREAM_REG_BEFORE_REPLAY_V1")
    seg = src[i:i + 900]
    assert seg.index("_stream_register(_q, _qsid)") < seg.index("_sse_ring_since(_qsid")


# ------------------------- /chat_stream tail + reset -------------------------

def test_chat_stream_drains_tail_tool_result_before_done(stream_server, monkeypatch):
    def fake_bounded(text, sid, max_steps, model, timeout=None):
        g.emit_event({"type": "tool_result", "sid": sid, "name": "shell", "ok": True, "text": "tail-ok"})
        return {"ok": True, "say": "done-answer", "steps": 1, "trajectory": [], "engine": "fake"}

    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)
    status, events = _post_stream(stream_server, {"text": "hello", "sid": "test-tail-drain", "max_steps": 1})
    assert status == 200
    names = [e[0] for e in events]
    assert "tool_result" in names, names
    assert names.index("tool_result") < names.index("done")
    assert names[-1] == "done"


def test_chat_stream_forwards_gama_reset_and_clears_acc(stream_server, monkeypatch):
    def fake_bounded(text, sid, max_steps, model, timeout=None):
        g.emit_event({"type": "gama_text", "sid": sid, "text": "partial"})
        time.sleep(0.05)
        g.emit_event({"type": "gama_reset", "sid": sid})
        time.sleep(0.05)
        g.emit_event({"type": "gama_text", "sid": sid, "text": "final"})
        time.sleep(0.3)
        return {"ok": True, "say": "final", "steps": 1, "trajectory": [], "engine": "fake"}

    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)
    status, events = _post_stream(stream_server, {"text": "hello", "sid": "test-gama-reset", "max_steps": 1})
    assert status == 200
    names = [e[0] for e in events]
    assert "reset" in names, names
    assert any(n == "message" and p.get("type") == "gama_reset" for n, p, _ in events)
    # after reset, no duplicate of partial in final delta/replace text
    deltas = [p.get("text") or "" for n, p, _ in events if n == "delta"]
    assert "partial" in deltas and "final" in deltas
    assert "".join(deltas).endswith("final")
