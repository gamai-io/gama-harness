"""Batch 172 (B): context overflow detection/recovery + reactive retry. Offline."""
import copy
import inspect
import json

import pytest

import gama_harness as g
from gama_core.llm import context_overflow as co
from gama_core.llm import llm_chat_core, llm_chat_stream_core, models_stream
from gama_core.llm.context_overflow import is_overflow, recover


class FakeResp:
    def __init__(self, status_code=200, payload=None, text="", lines=()):
        self.status_code = status_code
        self.headers = {}
        self._p = payload or {}
        self.text = text
        self.lines = list(lines)
        self.closed = False

    def json(self):
        if self.status_code >= 400:
            raise ValueError("no json")
        return self._p

    def raise_for_status(self):
        if self.status_code >= 400:
            e = RuntimeError("HTTP %s" % self.status_code)
            e.response = self
            raise e

    def iter_lines(self, decode_unicode=True):
        for ln in self.lines:
            yield ln

    def close(self):
        self.closed = True


# ---------- is_overflow ----------
OVERFLOW_MSGS = [
    "This model's maximum context length is 8192 tokens",
    "context_length_exceeded",
    "prompt is too long: 250000 tokens > 200000 maximum",
    "request too large for model; reduce the length of the messages",
    "Input is too long for requested model",
    "too many tokens in request",
    "the request exceeds the available context size (n_ctx=4096)",
    "max_model_len 32768 exceeded",
    "Your input exceeds the context window of this model",
    "maximum context length is 131072 tokens. However, you requested 140000",
]


@pytest.mark.parametrize("status", [400, 413, 422])
@pytest.mark.parametrize("msg", OVERFLOW_MSGS)
def test_is_overflow_positive(status, msg):
    assert is_overflow(json.dumps({"error": {"message": msg}}), status)
    assert is_overflow(msg, status)
    assert is_overflow(msg.upper(), status)


@pytest.mark.parametrize("status", [401, 403, 404, 429, 500, 502, 503])
def test_is_overflow_status_gated(status):
    assert not is_overflow("maximum context length is 8192 tokens", status)


@pytest.mark.parametrize("status", ["400", " 413 ", "HTTP 422"])
def test_is_overflow_status_as_string(status):
    assert is_overflow("maximum context length is 8192 tokens", status)


def test_is_overflow_dict_and_bytes_payload():
    assert is_overflow({"error": {"message": "context_length_exceeded"}}, 400)
    assert is_overflow(b"prompt is too long", 400)


@pytest.mark.parametrize("msg", ["invalid api key", "bad request: unknown field", "", "rate limit",
                                 "model not found"])
def test_is_overflow_negative_text(msg):
    assert not is_overflow(msg, 400)


@pytest.mark.parametrize("msg", [
    "rate limit exceeded: too many requests (context length)",
    "429 maximum context length",
    "Unauthorized: invalid api key, context length",
    "503 service unavailable, prompt is too long",
    "request timed out, context length",
])
def test_is_overflow_no_status_hard_negatives(msg):
    assert not is_overflow(msg)


def test_is_overflow_no_status_text_only_positive():
    assert is_overflow("This model's maximum context length is 8192 tokens")


@pytest.mark.parametrize("bad", [(None, None), (None, 400), ("", 400), (object(), 400),
                                 (12345, 400), ("\x00\xff garbage", 400), ("x" * 10000, 400),
                                 ("maximum context length", "abc"), ("maximum context length", object())])
def test_is_overflow_garbage_never_raises(bad):
    assert is_overflow(*bad) is False


# ---------- recover ----------
def _conv(n=12, big=4000):
    m = [{"role": "system", "content": "SYS"}, {"role": "user", "content": "FIRST"}]
    for i in range(n):
        m.append({"role": "assistant", "content": "", "tool_calls": [
            {"id": "c%d" % i, "type": "function", "function": {"name": "r", "arguments": "{}"}}]})
        m.append({"role": "tool", "tool_call_id": "c%d" % i, "content": ("d%d " % i) * (big // 3)})
    m.append({"role": "user", "content": "LASTUSER"})
    return m


def _size(ms):
    return len(json.dumps(ms, default=str))


def _pairs_ok(msgs):
    calls = {tc["id"] for m in msgs for tc in (m.get("tool_calls") or [])}
    tools = {m["tool_call_id"] for m in msgs if m.get("role") == "tool"}
    return calls == tools


@pytest.mark.parametrize("level", [1, 2, 3])
def test_recover_level_shrinks_and_preserves(level):
    msgs = _conv()
    snap = copy.deepcopy(msgs)
    out, info = recover(msgs, level=level)
    assert msgs == snap  # input not mutated
    assert out is not msgs
    assert info["changed"] is True and info["level"] == level
    assert info["chars_after"] < info["chars_before"]
    assert out[0] == {"role": "system", "content": "SYS"}
    assert any(m.get("content") == "FIRST" for m in out)
    assert out[-1]["content"] == "LASTUSER"
    assert _pairs_ok(out)
    assert _size(out) < _size(msgs)
    out2, info2 = recover(msgs, level=level)  # deterministic
    assert out2 == out and info2 == info


def test_recover_level3_keeps_system_first_last_and_tool_pairs():
    msgs = _conv()
    out, info = recover(msgs, level=3, hard_chars=200)
    roles = [m["role"] for m in out]
    assert roles[0] == "system" and out[-1]["content"] == "LASTUSER"
    assert any(m.get("content") == "FIRST" for m in out)
    assert _pairs_ok(out)
    ids = [tc["id"] for m in out for tc in (m.get("tool_calls") or [])]
    assert ids == ["c10", "c11"]  # last 2 tool groups
    for m in out:
        if m["role"] == "tool":
            assert len(m["content"]) <= 200
            assert "[truncated]" in m["content"]


def test_recover_level_clamped():
    msgs = _conv()
    assert recover(msgs, level=99)[1]["level"] == 3
    assert recover(msgs, level=0)[1]["level"] == 1
    assert recover(msgs, level="x")[1]["level"] == 1


def test_recover_tiny_noop():
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "hi"}]
    for lvl in (1, 2, 3):
        out, info = recover(msgs, level=lvl)
        assert out == msgs and out is not msgs
        assert info["changed"] is False
        assert info["chars_before"] == info["chars_after"]


@pytest.mark.parametrize("bad", [None, [], [None, 1, "x"]])
def test_recover_garbage_never_raises(bad):
    out, info = recover(bad, level=1)
    assert info["changed"] is False
    assert isinstance(out, list)


def test_recover_multipart_content_truncated_level3():
    msgs = [{"role": "system", "content": "S"},
            {"role": "user", "content": [{"type": "text", "text": "T" * 5000}]}]
    out, info = recover(msgs, level=3, hard_chars=300)
    assert info["changed"] is True
    assert len(out[1]["content"][0]["text"]) <= 300
    assert msgs[1]["content"][0]["text"] == "T" * 5000


def test_recover_env_hard_chars(monkeypatch):
    monkeypatch.setenv("GAMA_OVERFLOW_HARD_CHARS", "100")
    out, info = recover(_conv(), level=3)
    assert max(len(m["content"]) for m in out if m["role"] == "tool") <= 100


# ---------- llm_chat_core retry ----------
def _setup(monkeypatch, prov):
    monkeypatch.setenv("GAMA_EXACT_CACHE", "0")
    monkeypatch.setattr(g, "_provider_list", lambda kind: [prov] if kind == "llm" else [])
    monkeypatch.setattr(g, "_effective_providers", lambda p: p)
    monkeypatch.setattr(g, "_resolve_provider_key", lambda k: "test-key-123456789")
    monkeypatch.setattr(g, "_provider_name_or_base_is_local", lambda *a, **k: False)
    monkeypatch.setattr(g, "_free_model_id", lambda m: None)
    monkeypatch.setattr(g, "_model_override_get", lambda: None)
    monkeypatch.setattr(g, "_external_profile", lambda: False)
    monkeypatch.setattr(g, "_profile_full", lambda: False)
    monkeypatch.setattr(g, "_usage_add", lambda *a, **k: None)
    monkeypatch.setattr(g, "_cost_track", lambda *a, **k: None)
    monkeypatch.setattr(g, "PROVIDERS", [prov])
    monkeypatch.setattr(g, "PROV_ALLOWED", tuple())
    monkeypatch.setattr(g, "PROV_FAST", tuple())
    monkeypatch.setattr(g.time, "sleep", lambda s: None)
    g.DEAD_UNTIL.clear()


PROV = {"name": "testp", "base": "https://prov.example", "model": "m1", "key": "env:KEY"}
OVF_TEXT = json.dumps({"error": {"message": "This model's maximum context length is 8192 tokens"}})
OK_PAYLOAD = {"choices": [{"message": {"content": "ok"}}],
              "usage": {"prompt_tokens": 1, "completion_tokens": 1}}


def test_llm_chat_core_overflow_retry(monkeypatch):
    _setup(monkeypatch, PROV)
    bodies = []

    def post(url, body, headers, timeout):
        bodies.append(copy.deepcopy(body))
        if len(bodies) == 1:
            return FakeResp(400, text=OVF_TEXT)
        return FakeResp(200, OK_PAYLOAD)

    monkeypatch.setattr(g, "_llm_post", post)
    msgs = _conv()
    snap = copy.deepcopy(msgs)
    r = g._llm_chat_core(msgs, timeout=30)
    assert r.get("ok") is True and r["message"]["content"] == "ok"
    assert len(bodies) == 2
    assert _size(bodies[1]["messages"]) < _size(bodies[0]["messages"])
    assert msgs == snap


def test_llm_chat_core_overflow_two_levels_then_success(monkeypatch):
    _setup(monkeypatch, PROV)
    bodies = []

    def post(url, body, headers, timeout):
        bodies.append(copy.deepcopy(body))
        if len(bodies) <= 2:
            return FakeResp(413, text=OVF_TEXT)
        return FakeResp(200, OK_PAYLOAD)

    monkeypatch.setattr(g, "_llm_post", post)
    r = g._llm_chat_core(_conv(), timeout=30)
    assert r.get("ok") is True
    assert len(bodies) == 3
    s = [_size(b["messages"]) for b in bodies]
    assert s[0] > s[1] >= s[2]


def test_llm_chat_core_overflow_retry_bounded(monkeypatch):
    _setup(monkeypatch, PROV)
    n = {"n": 0}

    def post(url, body, headers, timeout):
        n["n"] += 1
        return FakeResp(400, text="maximum context length exceeded")

    monkeypatch.setattr(g, "_llm_post", post)
    r = g._llm_chat_core(_conv(), timeout=30)
    assert r.get("ok") is False
    assert 2 <= n["n"] <= 6


def test_llm_chat_core_overflow_retry_disabled(monkeypatch):
    _setup(monkeypatch, PROV)
    monkeypatch.setenv("GAMA_OVERFLOW_RETRY", "0")
    n = {"n": 0}

    def post(url, body, headers, timeout):
        n["n"] += 1
        return FakeResp(400, text=OVF_TEXT)

    monkeypatch.setattr(g, "_llm_post", post)
    r = g._llm_chat_core(_conv(), timeout=30)
    assert r.get("ok") is False and n["n"] == 1


def test_non_overflow_400_not_retried(monkeypatch):
    _setup(monkeypatch, PROV)
    n = {"n": 0}

    def post(url, body, headers, timeout):
        n["n"] += 1
        return FakeResp(400, text="bad request")

    monkeypatch.setattr(g, "_llm_post", post)
    r = g._llm_chat_core(_conv(), timeout=30)
    assert r.get("ok") is False and n["n"] == 1


def test_overflow_text_with_500_not_retried(monkeypatch):
    _setup(monkeypatch, PROV)
    monkeypatch.setenv("GAMA_PROV_RETRIES", "0")
    bodies = []

    def post(url, body, headers, timeout):
        bodies.append(body)
        return FakeResp(500, text=OVF_TEXT)

    monkeypatch.setattr(g, "_llm_post", post)
    sizes_seen = set()
    g._llm_chat_core(_conv(), timeout=30)
    for b in bodies:
        sizes_seen.add(_size(b["messages"]))
    assert len(sizes_seen) == 1  # never shrunk


# ---------- stream core retry ----------
def _sse(obj):
    return "data: " + json.dumps(obj)


def test_llm_chat_stream_core_overflow_retry(monkeypatch):
    _setup(monkeypatch, PROV)
    bodies = []

    def post_stream(url, body, headers, timeout):
        bodies.append(copy.deepcopy(body))
        if len(bodies) == 1:
            return FakeResp(400, text=OVF_TEXT)
        return FakeResp(200, lines=[_sse({"choices": [{"delta": {"content": "ok"}}]}), "data: [DONE]"])

    monkeypatch.setattr(g, "_llm_post_stream", post_stream)
    r = g._llm_chat_stream_core(_conv(), timeout=30)
    assert len(bodies) == 2
    assert _size(bodies[1]["messages"]) < _size(bodies[0]["messages"])
    assert r.get("ok") is True


def test_llm_chat_stream_core_non_overflow_not_retried(monkeypatch):
    _setup(monkeypatch, PROV)
    n = {"n": 0}

    def post_stream(url, body, headers, timeout):
        n["n"] += 1
        return FakeResp(400, text="bad request")

    monkeypatch.setattr(g, "_llm_post_stream", post_stream)
    r = g._llm_chat_stream_core(_conv(), timeout=30)
    assert r.get("ok") is False and n["n"] == 1


# ---------- agent loop wiring ----------
def test_loop_overflow_retry_shrinks_messages():
    from gama_agent.loop import run
    from gama_agent.types import LoopBudget
    seen = []
    events = []

    def llm(messages, tools):
        seen.append(copy.deepcopy(messages))
        if len(seen) == 1:
            return {"error": "This model's maximum context length is 8192 tokens"}
        return {"content": "done", "tool_calls": []}

    hist = [
        {"role": "user", "content": "FIRST " + ("x" * 5000)},
        {"role": "assistant", "content": "assistant " + ("y" * 5000)},
        {"role": "user", "content": "middle " + ("z" * 5000)},
        {"role": "assistant", "content": "middle-a " + ("w" * 5000)},
    ]
    res = run("go", llm, lambda n, a: {"ok": True, "output": ""}, history=hist,
              budget=LoopBudget(max_steps=4, wall_s=20, tool_timeout_s=5),
              emit=lambda k, d=None: events.append(k))
    assert len(seen) >= 2
    assert _size(seen[1]) < _size(seen[0])
    assert "context_overflow" in events
    assert res.status != "failed" or "overflow" not in str(res.reason).lower()


def test_loop_non_overflow_error_not_retried():
    from gama_agent.loop import run
    from gama_agent.types import LoopBudget
    seen = []

    def llm(messages, tools):
        seen.append(len(messages))
        return {"content": "done", "error": "boom unrelated", "tool_calls": []}

    run("go", llm, lambda n, a: {"ok": True}, budget=LoopBudget(max_steps=2, wall_s=10, tool_timeout_s=5))
    assert len(seen) == 1


# ---------- wiring (source) ----------
@pytest.mark.parametrize("mod", [llm_chat_core, llm_chat_stream_core, models_stream])
def test_overflow_wired_in_sources(mod):
    src = inspect.getsource(mod)
    assert "from gama_core.llm.context_overflow import is_overflow, recover" in src
    assert "is_overflow(" in src and "recover(" in src
    assert "GAMA_OVERFLOW_RETRY" in src


def test_overflow_wired_in_loop_source():
    import gama_agent.loop as loop
    src = inspect.getsource(loop)
    assert "context_overflow import is_overflow, recover" in src
    assert "GAMA_OVERFLOW_RETRIES" in src
    assert co.__all__ == ["is_overflow", "recover"]


def test_loop_history_midpair_slice_drops_orphans_and_incomplete_pairs(monkeypatch):
    from gama_agent.loop import run
    from gama_agent.types import LoopBudget
    monkeypatch.setenv("GAMA_P2_HIST_KEEP", "4")
    seen = []

    def tc(i):
        return [{"id": "t%s" % i, "type": "function", "function": {"name": "r", "arguments": "{}"}}]

    hist = [
        {"role": "user", "content": "u0"},
        {"role": "assistant", "content": "", "tool_calls": tc("a")},
        {"role": "tool", "tool_call_id": "ta", "content": "ra"},
        {"role": "assistant", "content": "", "tool_calls": tc("b")},
        {"role": "tool", "tool_call_id": "tb", "content": "rb"},
        {"role": "assistant", "content": "", "tool_calls": tc("c")},
    ]
    # last 4 = orphan tool ta, valid pair b, incomplete pair c -> only pair b survives
    def llm(messages, tools):
        seen.append(copy.deepcopy(messages))
        return {"content": "done", "tool_calls": []}

    run("go", llm, lambda n, a: {"ok": True}, history=hist,
        budget=LoopBudget(max_steps=2, wall_s=10, tool_timeout_s=5))
    msgs = seen[0]
    call_ids = {tc["id"] for m in msgs for tc in (m.get("tool_calls") or [])}
    tool_ids = {m.get("tool_call_id") for m in msgs if m.get("role") == "tool"}
    assert tool_ids == call_ids == {"tb"}
    assert all(mid in ("tb",) for mid in tool_ids)

def test_loop_history_rejects_extra_tool_response(monkeypatch):
    from gama_agent.loop import run
    from gama_agent.types import LoopBudget
    monkeypatch.setenv("GAMA_P2_HIST_KEEP", "8")
    seen = []

    def llm(messages, tools):
        seen.append(copy.deepcopy(messages))
        return {"content": "done", "tool_calls": []}

    hist = [
        {"role": "assistant", "content": "", "tool_calls": [
            {"id": "b", "type": "function", "function": {"name": "r", "arguments": "{}"}}]},
        {"role": "tool", "tool_call_id": "b", "content": "rb"},
        {"role": "tool", "tool_call_id": "extra", "content": "re"},
        {"role": "user", "content": "after"},
    ]
    run("go", llm, lambda n, a: {"ok": True}, history=hist,
        budget=LoopBudget(max_steps=2, wall_s=10, tool_timeout_s=5))
    msgs = seen[0]
    assert not any(m.get("role") == "tool" for m in msgs)
    assert not any(m.get("tool_calls") for m in msgs)
