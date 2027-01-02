"""Batch 173 offline tests: TUI SSE parser, turn reducer, chat_stream transport, state dir."""
import json
import os
import stat
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import gama_tui as tui

SECRET = "tok-SECRET-173"


def _sse(name, obj, eid=None):
    s = ""
    if eid:
        s += "id: %s\n" % eid
    if name:
        s += "event: %s\n" % name
    return s + "data: %s\n\n" % json.dumps(obj)


# ---- parser -------------------------------------------------------------

def test_parser_chunk_boundaries_every_split():
    text = ': comment\nid: 7\nevent: delta\ndata: {"text": "hi"}\n\nevent: done\ndata: {"say": "x"}\n\n'
    for i in range(len(text) + 1):
        p = tui.SSEBlockParser()
        blocks = p.feed(text[:i]) + p.feed(text[i:]) + p.flush()
        assert [b["event"] for b in blocks] == ["delta", "done"], i
        assert blocks[0]["id"] == "7"
        assert json.loads(blocks[0]["data"]) == {"text": "hi"}


def test_parser_bytes_split_utf8_and_crlf():
    raw = 'event: delta\r\ndata: {"text": "šđ"}\r\n\r\n'.encode("utf-8")
    p = tui.SSEBlockParser()
    out = []
    for b in raw:
        out += p.feed(bytes([b]))
    out += p.flush()
    assert len(out) == 1 and json.loads(out[0]["data"])["text"] == "šđ"


def test_parser_multiline_data_joined():
    p = tui.SSEBlockParser()
    blocks = p.feed("data: a\ndata: b\n\n")
    assert blocks == [{"event": "", "data": "a\nb", "id": ""}]


def test_parser_done_and_comments_ignored_and_flush_trailing():
    p = tui.SSEBlockParser()
    assert p.feed(": keepalive\n\ndata: [DONE]\n\n") == []
    assert p.feed('event: x\ndata: {"a": 1}') == []
    assert len(p.flush()) == 1


def test_parse_sse_events_malformed_and_typed():
    text = (
        'event: delta\ndata: {"text": "a"}\n\n'
        "event: tool\ndata: not-json\n\n"
        "data: [1,2]\n\n"
        'data: {"type": "gama_text", "text": "b"}\n\n'
        '{"type": "gama_reason", "text": "r"}\n'
    )
    evs = tui.parse_sse_events(text)
    assert [e["type"] for e in evs] == ["delta", "gama_text", "gama_reason"]
    assert tui.parse_sse_events(None) == []
    assert tui.parse_sse_events(["event: done", 'data: {"say": "z"}', ""])[0]["type"] == "done"


def test_parse_sse_events_id_propagates():
    evs = tui.parse_sse_events('id: 42\nevent: delta\ndata: {"text": "a"}\n\n')
    assert evs[0]["_sse_id"] == "42"


def test_dedupe_by_id():
    evs = tui.parse_sse_events(
        'id: 1\nevent: delta\ndata: {"text": "a"}\n\n'
        'id: 1\nevent: delta\ndata: {"text": "a"}\n\n')
    assert len(tui.dedupe_sse_events(evs)) == 1


# ---- reducer ------------------------------------------------------------

def _reduce(events):
    st = tui.new_turn_state()
    for e in events:
        tui.reduce_turn_event(st, e)
    return st


def test_legacy_typed_events_reduce():
    st = _reduce([{"type": "gama_text", "text": "Hel"}, {"type": "gama_text", "text": "lo"},
                  {"type": "gama_reason", "text": "think"}])
    assert st["text"] == "Hello" and st["reasoning"] == "think"


def test_reducer_full_sequence():
    diff = "--- a/x.py\n+++ b/x.py\n@@\n-old\n+new1\n+new2\n"
    evs = [
        {"type": "delta", "text": "Working "},
        {"type": "reason", "text": "plan it"},
        {"type": "tool", "id": "t1", "name": "edit_file", "args": {"path": "x.py"}},
        {"type": "tool_result", "id": "t1", "name": "edit_file", "ok": True, "ms": 42,
         "text": "edited", "diff": diff},
        {"type": "edit_pending", "id": "p1", "path": "y.py"},
        {"type": "step_receipt", "step": 1, "prompt_tokens": 10, "completion_tokens": 5, "cost_usd": 0.01},
        {"type": "diag", "file": "x.py", "items": [{"line": 1, "message": "bad"}]},
        {"type": "result_meta", "ctx_pct": 12.5, "plan_id": "pl1", "mode": "plan",
         "usage": {"total_tokens": 99}, "cost_usd": 0.05, "model_served": "m1"},
        {"type": "done", "say": "All done"},
    ]
    st = _reduce(evs)
    t = st["tools"]["t1"]
    assert t["status"] == "done" and t["ok"] is True and t["ms"] == 42
    assert st["diff_stats"] == {"add": 2, "del": 1, "files": 1}
    assert st["files"]["x.py"]["add"] == 2
    assert st["pending"][0]["path"] == "y.py"
    assert st["reasoning"] == "plan it"
    assert st["diagnostics"] and st["diagnostics"][0]["message"] == "bad"
    assert st["plan"]["plan_id"] == "pl1"
    assert st["ctx_pct"] == 12.5
    assert st["usage"]["total_tokens"] == 99
    assert st["cost_usd"] == pytest.approx(0.05)
    assert st["model_served"] == "m1"
    assert st["done"] is True and st["say"] == "All done"
    tui.finalize_turn_state(st)
    assert st["text"] == "All done" and st["say"] == "All done"


def test_tool_error_result():
    st = _reduce([{"type": "tool", "id": "a", "name": "bash"},
                  {"type": "tool_result", "id": "a", "name": "bash", "ok": False, "ms": 3}])
    assert st["tools"]["a"]["status"] == "error" and st["tools"]["a"]["ok"] is False


def test_done_say_once_equal_and_different():
    st = _reduce([{"type": "delta", "text": "Answer"}, {"type": "done", "say": "Answer"}])
    tui.finalize_turn_state(st)
    assert st["text"] == "Answer" and st["say"] == "Answer"
    st = _reduce([{"type": "delta", "text": "partial"}, {"type": "done", "say": "Authoritative"}])
    tui.finalize_turn_state(st)
    assert st["text"] == "Authoritative" and "partial" not in st["text"]


def test_finalize_text_only_becomes_say_and_reasoning_snapshot():
    st = _reduce([{"type": "delta", "text": "only text"}])
    tui.finalize_turn_state(st, {"msgs": [{"role": "assistant", "reasoning": "from snapshot"}]})
    assert st["say"] == "only text" and st["reasoning"] == "from snapshot"
    st = _reduce([{"type": "reason", "text": "live"}])
    tui.finalize_turn_state(st, {"reasoning": "snap"})
    assert st["reasoning"] == "live"


def test_test_summary_parse():
    st = _reduce([
        {"type": "tool", "id": "t", "name": "bash"},
        {"type": "tool_result", "id": "t", "name": "bash",
         "text": "FAILED tests/test_a.py::t1\n1 failed, 3 passed in 0.2s"}])
    lt = st["last_test"]
    assert lt["passed"] == 3 and lt["failed"] == 1 and lt["ok"] is False
    st = _reduce([{"type": "tool_result", "id": "u", "name": "bash", "text": "5 passed in 1s"}])
    assert st["last_test"]["ok"] is True and st["last_test"]["passed"] == 5


def test_error_event_and_done_not_ok():
    st = _reduce([{"type": "error", "err": "boom"}])
    assert st["error"] == "boom"
    st = _reduce([{"type": "done", "ok": False, "err": "bad"}])
    assert st["error"] == "bad" and st["done"]


def test_reducer_never_raises_on_garbage():
    st = tui.new_turn_state()
    assert tui.reduce_turn_event(st, None) is False
    assert tui.reduce_turn_event(st, {"type": "nonsense"}) is False
    assert tui.reduce_turn_event(None, {"type": "delta"}) is False


# ---- transport with fake server ----------------------------------------

class _Fake:
    def __init__(self, mode):
        self.mode = mode
        self.posts = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n)
                outer.posts.append((self.path, self.headers.get("X-Token"), json.loads(body or b"{}")))
                if outer.mode == "sse":
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.end_headers()
                    for blk in (
                        _sse("delta", {"text": "Hi "}, "1"),
                        _sse("tool", {"id": "t1", "name": "read_file"}, "2"),
                        _sse("tool_result", {"id": "t1", "name": "read_file", "ok": True, "ms": 5}, "3"),
                        ": ping\n\n",
                        _sse("result_meta", {"ctx_pct": 3, "usage": {"total_tokens": 7}}, "4"),
                        _sse("done", {"say": "Hi there"}, "5"),
                    ):
                        self.wfile.write(blk.encode())
                        self.wfile.flush()
                    return
                table = {
                    "429": (429, {"ok": False, "err": "rate limited"}),
                    "400": (400, {"ok": False, "err": "bad request"}),
                    "json200": (200, {"ok": False, "err": "busy"}),
                }
                code, obj = table[outer.mode]
                raw = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.base = "http://127.0.0.1:%d" % self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


@pytest.fixture
def fake(request):
    f = _Fake(request.param)
    yield f
    f.close()


@pytest.fixture(autouse=True)
def _no_chat(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("legacy chat() fallback must not be called")
    monkeypatch.setattr(tui, "chat", boom)


@pytest.mark.parametrize("fake", ["sse"], indirect=True)
def test_stream_chat_events_happy_single_post(fake):
    seen = []
    r = tui.stream_chat_events("hello", "sid1", token=SECRET, base=fake.base, on_event=seen.append)
    assert r["ok"] is True and r["final"] == "Hi there"
    assert len(fake.posts) == 1
    path, tok, body = fake.posts[0]
    assert path == "/chat_stream" and tok == SECRET
    assert body["text"] == "hello" and body["sid"] == "sid1"
    assert r["state"]["tools"]["t1"]["ms"] == 5
    assert r["state"]["ctx_pct"] == 3
    assert len(seen) == 5


@pytest.mark.parametrize("fake,code", [("429", 429), ("400", 400)], indirect=["fake"])
def test_stream_chat_events_http_error_no_resubmit(fake, code):
    r = tui.stream_chat_events("hello", "sid1", token=SECRET, base=fake.base)
    assert r["ok"] is False and r["status"] == code
    assert r["error"] in ("rate limited", "bad request")
    assert SECRET not in json.dumps(r, default=str)
    assert len(fake.posts) == 1


@pytest.mark.parametrize("fake", ["json200"], indirect=True)
def test_stream_chat_events_json_200_error(fake):
    r = tui.stream_chat_events("hello", "sid1", token=SECRET, base=fake.base)
    assert r["ok"] is False and "busy" in r["error"]
    assert len(fake.posts) == 1


def test_stream_chat_events_rejects_plain_http_remote():
    r = tui.stream_chat_events("x", "s", token=SECRET, base="http://example.com")
    assert r["ok"] is False and SECRET not in r["error"]


def test_stream_chat_events_connection_refused_no_fallback():
    r = tui.stream_chat_events("x", "s", token=SECRET, base="http://127.0.0.1:1", timeout=2)
    assert r["ok"] is False


# ---- state dir / sids ---------------------------------------------------

@pytest.fixture
def clean_env(monkeypatch, tmp_path):
    for k in ("GAMA_TUI_STATE_DIR", "XDG_STATE_HOME", "GAMA_TUI_SIDS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    return tmp_path


def test_state_dir_precedence(clean_env, monkeypatch):
    tmp = clean_env
    assert tui.state_dir() == os.path.join(str(tmp / "home"), ".local", "state", "gama", "tui")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp / "xdg"))
    assert tui.state_dir() == os.path.join(str(tmp / "xdg"), "gama", "tui")
    monkeypatch.setenv("GAMA_TUI_STATE_DIR", str(tmp / "explicit"))
    assert tui.state_dir() == str(tmp / "explicit")
    assert tui.sids_path() == os.path.join(str(tmp / "explicit"), "sessions.json")
    monkeypatch.setenv("GAMA_TUI_SIDS", str(tmp / "s.json"))
    assert tui.sids_path() == str(tmp / "s.json")


def test_remember_sid_atomic_mode_0600(clean_env, monkeypatch):
    sd = clean_env / "state"
    monkeypatch.setenv("GAMA_TUI_STATE_DIR", str(sd))
    monkeypatch.setattr(tui, "SIDS_FILE", str(clean_env / "no-legacy.json"))
    assert tui.remember_sid("abc", ["l1"]) is True
    p = tui.sids_path()
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(str(sd)).st_mode) == 0o700
    assert tui.local_sid_log("abc") == ["l1"]
    assert [f for f in os.listdir(str(sd)) if ".tmp" in f] == []


def test_legacy_tmp_migration(clean_env, monkeypatch):
    legacy = clean_env / "legacy.json"
    legacy.write_text(json.dumps({"old": {"ts": 1, "log": ["x"]}}))
    monkeypatch.setattr(tui, "SIDS_FILE", str(legacy))
    monkeypatch.setenv("GAMA_TUI_STATE_DIR", str(clean_env / "new"))
    assert tui.local_sid_log("old") == ["x"]
    p = tui.sids_path()
    assert os.path.exists(p) and stat.S_IMODE(os.stat(p).st_mode) == 0o600
    with open(p) as f:
        assert json.load(f)["old"]["log"] == ["x"]


def test_corrupt_sids_returns_empty(clean_env, monkeypatch):
    monkeypatch.setenv("GAMA_TUI_STATE_DIR", str(clean_env / "s"))
    os.makedirs(str(clean_env / "s"))
    (clean_env / "s" / "sessions.json").write_text("{not json")
    assert tui._read_sids() == {}


# ---- harness_state / worker --------------------------------------------

def test_stream_ui_types_includes_diag():
    from gama_core.runtime import harness_state as hs
    assert "diag" in hs._STREAM_UI_TYPES


def test_worker_has_single_chat_call():
    import inspect
    src = inspect.getsource(tui.App)
    assert src.count("chat(text, self.sid") <= 1
