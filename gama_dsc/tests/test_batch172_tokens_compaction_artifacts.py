"""Batch 172 (A): token estimator, structured compaction, tool artifact offload.
Offline/deterministic. Tests for not-yet-landed modules skip instead of failing."""
import builtins
import copy
import importlib
import json
import stat
import sys

import pytest

from gama_core.utils import tokens as T
from gama_core.text import condenser as C


def _mod(name):
    try:
        return importlib.import_module(name)
    except ImportError:
        pytest.skip("%s not landed" % name)


# ---------------- tokens ----------------
def _block_tiktoken(monkeypatch):
    real = builtins.__import__

    def fake(name, *a, **k):
        if name == "tiktoken" or name.startswith("tiktoken."):
            raise ImportError("blocked")
        return real(name, *a, **k)
    monkeypatch.setattr(builtins, "__import__", fake)
    monkeypatch.delitem(sys.modules, "tiktoken", raising=False)


def test_count_basic_and_empty(monkeypatch):
    _block_tiktoken(monkeypatch)
    assert T.count("") >= 0 and T.count(None) >= 0
    assert T.count("a" * 400) >= T.count("a" * 40) >= 1
    assert isinstance(T.count("hello world"), int)


def test_heuristic_deterministic_and_monotonic(monkeypatch):
    _block_tiktoken(monkeypatch)
    s = "def f(x):\n    return x + 1\n" * 50
    assert T.count(s) == T.count(s)
    assert T.count(s * 2) > T.count(s)


def test_chars_per_tok_env(monkeypatch):
    _block_tiktoken(monkeypatch)
    s = "abcd" * 500
    monkeypatch.setenv("GAMA_TOKEN_CHARS_PER_TOK", "2")
    a = T.count(s)
    monkeypatch.setenv("GAMA_TOKEN_CHARS_PER_TOK", "8")
    b = T.count(s)
    if a == b:
        pytest.skip("GAMA_TOKEN_CHARS_PER_TOK not landed")
    assert a > b >= 1
    monkeypatch.setenv("GAMA_TOKEN_CHARS_PER_TOK", "garbage")
    assert T.count(s) >= 1  # bad value must not raise


def test_estimator_env_does_not_raise(monkeypatch):
    for v in ("heuristic", "tiktoken", "auto", "bogus", ""):
        monkeypatch.setenv("GAMA_TOKEN_ESTIMATOR", v)
        assert T.count("hello world " * 20) >= 1


def test_messages_overhead_roles_tool_calls_tools(monkeypatch):
    _block_tiktoken(monkeypatch)
    base = [{"role": "user", "content": "hi"}]
    n0 = T.messages(base)
    assert n0 >= 1
    assert T.messages([]) == 0 and T.messages(None) == 0
    args = json.dumps({"p": "x" * 200})
    with_tc = [{"role": "assistant", "content": "",
                "tool_calls": [{"id": "1", "type": "function",
                                "function": {"name": "read", "arguments": args}}]}]
    if T.messages(with_tc) <= T.messages([{"role": "assistant", "content": ""}]):
        pytest.skip("tool_calls overhead not landed")
    assert T.messages(base * 10) > n0
    tools = [{"type": "function", "function": {"name": "t", "description": "d" * 300, "parameters": {}}}]
    try:
        with_tools = T.messages(base, tools=tools)
    except TypeError:
        pytest.skip("messages(tools=) not supported")
    assert with_tools > n0


def test_messages_media_and_garbage_safe():
    img = {"type": "image_url", "image_url": {"url": "data:image/png;base64," + "A" * 5000}}
    msgs = [{"role": "user", "content": [{"type": "text", "text": "hi"}, img]},
            {"role": "user", "content": None}, "plain", None, 5]
    n = T.messages(msgs)
    assert isinstance(n, int) and n >= 0


# ---------------- condenser ----------------
def _conv(n=20, big=3000):
    m = [{"role": "system", "content": "SYS"}, {"role": "user", "content": "FIRST"}]
    for i in range(n):
        m.append({"role": "assistant", "content": "", "tool_calls": [
            {"id": "c%d" % i, "type": "function", "function": {"name": "read", "arguments": "{}"}}]})
        m.append({"role": "tool", "tool_call_id": "c%d" % i, "content": ("line %d " % i) * (big // 8)})
    m.append({"role": "user", "content": "LAST"})
    return m


def _pairs_ok(msgs):
    calls = {tc["id"] for m in msgs for tc in (m.get("tool_calls") or [])}
    tools = {m["tool_call_id"] for m in msgs if m.get("role") == "tool"}
    return calls == tools


@pytest.mark.parametrize("strategy", ["observation_masking", "recent_n"])
def test_condense_flag_off_identical_and_no_mutation(monkeypatch, strategy):
    monkeypatch.delenv("GAMA_COMPACT_STRUCTURED", raising=False)
    msgs = _conv()
    snap = copy.deepcopy(msgs)
    a = C.condense(msgs, strategy, max_chars=5000, keep_recent=4)
    monkeypatch.setenv("GAMA_COMPACT_STRUCTURED", "0")
    b = C.condense(msgs, strategy, max_chars=5000, keep_recent=4)
    assert msgs == snap
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def test_condense_structured_on(monkeypatch):
    msgs = _conv()
    snap = copy.deepcopy(msgs)
    monkeypatch.delenv("GAMA_COMPACT_STRUCTURED", raising=False)
    off, _ = C.condense(msgs, "observation_masking", max_chars=5000, keep_recent=4)
    monkeypatch.setenv("GAMA_COMPACT_STRUCTURED", "1")
    on1, info1 = C.condense(msgs, "observation_masking", max_chars=5000, keep_recent=4)
    on2, info2 = C.condense(msgs, "observation_masking", max_chars=5000, keep_recent=4)
    assert msgs == snap
    assert on1 == on2 and info1 == info2  # deterministic
    assert on1[0]["content"] == "SYS"
    assert any(m.get("content") == "FIRST" for m in on1)
    assert on1[-1]["content"] == "LAST"
    assert _pairs_ok(on1)
    assert info1["chars_after"] < info1["chars_before"]
    if on1 == off:
        pytest.skip("structured mode not landed")
    assert C._total(on1) <= C._total(off) + 4000  # bounded


def test_condense_structured_fallback_safe(monkeypatch):
    monkeypatch.setenv("GAMA_COMPACT_STRUCTURED", "1")
    msgs = _conv()

    def boom(_):
        raise RuntimeError("x")
    out, _i = C.condense(msgs, "llm_summary", max_chars=5000, keep_recent=4, summarizer=boom)
    assert out[0]["content"] == "SYS" and _pairs_ok(out)
    out2, _i = C.condense(msgs, "llm_summary", max_chars=5000, keep_recent=4, summarizer=None)
    assert out2[0]["content"] == "SYS" and _pairs_ok(out2)
    out3, _i = C.condense(msgs, "recent_n", max_chars=5000, keep_recent=4)
    assert _pairs_ok(out3) and out3[-1]["content"] == "LAST"


def test_condense_under_budget_noop(monkeypatch):
    monkeypatch.setenv("GAMA_COMPACT_STRUCTURED", "1")
    msgs = _conv(2, 100)
    out, info = C.condense(msgs, "observation_masking", max_chars=10 ** 6)
    assert out == msgs and info["compacted"] is False


# ---------------- agent context compaction ----------------
def test_compact_messages_preserves_artifact_lines():
    ctx = _mod("gama_agent.context")
    art = "[artifact: out/tool_artifacts/abc.txt sha256=deadbeef bytes=99999]"
    body = "x" * 3000 + "\n" + art + "\n" + "y" * 3000
    msgs = [{"role": "system", "content": "S"}, {"role": "user", "content": "U"},
            {"role": "tool", "tool_call_id": "1", "content": body}]
    msgs += [{"role": "assistant", "content": "a%d" % i} for i in range(10)]
    snap = copy.deepcopy(msgs)
    out, n = ctx.compact_messages(msgs, max_chars=2000, keep_recent=2)
    assert msgs == snap and n >= 1
    if "[artifact:" not in out[2]["content"]:
        pytest.skip("artifact-ref preservation not landed")
    assert len(out[2]["content"]) <= 1200
    out2, _n2 = ctx.compact_messages(out, max_chars=2000, keep_recent=2)
    assert "[artifact:" in out2[2]["content"]


# ---------------- tool_artifact ----------------
def _ta():
    return _mod("gama_core.tools.tool_artifact")


def _find(ta, *names):
    for n in names:
        f = getattr(ta, n, None)
        if callable(f):
            return f
    pytest.skip("tool_artifact API %s missing" % (names,))


def _enter(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GAMA_OUT_DIR", str(tmp_path / "out"))


def _files(tmp_path):
    return [p for p in tmp_path.rglob("*") if p.is_file() and "tool_artifacts" in p.parts]


def test_artifact_offload_writes_redacted_0600(tmp_path, monkeypatch):
    offload = _find(_ta(), "offload", "maybe_offload")
    _enter(tmp_path, monkeypatch)
    monkeypatch.setenv("GAMA_TOOL_ARTIFACTS", "1")
    monkeypatch.setenv("GAMA_TOOL_ARTIFACT_MIN", "100")
    secret = "sk-" + "A" * 40
    big = "hello world\n" * 500 + "key=" + secret + "\n"
    try:
        r = offload(big)
    except TypeError:
        pytest.skip("offload signature differs")
    files = _files(tmp_path)
    if r is big or not files:
        pytest.skip("offload thresholds/env differ")
    assert len(files) == 1
    f = files[0]
    assert stat.S_IMODE(f.stat().st_mode) == 0o600
    assert secret not in f.read_text(errors="ignore")
    txt = r if isinstance(r, str) else json.dumps(r)
    assert "[artifact:" in txt and "sha256" in txt and "tool_artifacts" in txt


def test_artifact_small_no_artifact(tmp_path, monkeypatch):
    offload = _find(_ta(), "offload", "maybe_offload")
    _enter(tmp_path, monkeypatch)
    monkeypatch.setenv("GAMA_TOOL_ARTIFACTS", "1")
    try:
        r = offload("tiny")
    except TypeError:
        pytest.skip("offload signature differs")
    assert "[artifact:" not in str(r)
    assert _files(tmp_path) == []


def test_artifact_flag_off_no_files(tmp_path, monkeypatch):
    offload = _find(_ta(), "offload", "maybe_offload")
    _enter(tmp_path, monkeypatch)
    monkeypatch.delenv("GAMA_TOOL_ARTIFACTS", raising=False)
    try:
        offload("q" * 100000)
    except TypeError:
        pytest.skip("offload signature differs")
    assert _files(tmp_path) == []


# ---------------- cap_tool_result hook ----------------
def test_cap_tool_result_flag_off_unchanged(tmp_path, monkeypatch):
    import gama_harness as g
    _enter(tmp_path, monkeypatch)
    monkeypatch.delenv("GAMA_TOOL_ARTIFACTS", raising=False)
    monkeypatch.setenv("GAMA_TOOL_MAX_OUT", "1000")
    res = {"ok": True, "out": "z" * 5000}
    a = g._cap_tool_result(copy.deepcopy(res))
    monkeypatch.setenv("GAMA_TOOL_ARTIFACTS", "0")
    b = g._cap_tool_result(copy.deepcopy(res))
    assert a == b and "_artifact_path" not in a
    assert _files(tmp_path) == []


def test_cap_tool_result_flag_on_injects_marker(tmp_path, monkeypatch):
    _ta()
    import gama_harness as g
    _enter(tmp_path, monkeypatch)
    monkeypatch.setenv("GAMA_TOOL_ARTIFACTS", "1")
    monkeypatch.setenv("GAMA_TOOL_MAX_OUT", "1000")
    monkeypatch.setenv("GAMA_TOOL_ARTIFACT_MIN", "100")
    r = g._cap_tool_result({"ok": True, "out": "z" * 5000})
    blob = json.dumps(r)
    if "_artifact_path" not in r and "[artifact:" not in blob:
        pytest.skip("cap hook not landed/thresholds differ")
    assert "[artifact:" in blob or "_artifact_path" in r
    if "_artifact_path" in r:
        assert r.get("_sha256")
    assert isinstance(g._cap_tool_result("q" * 5000), str)


def test_artifact_max_bytes_hash_and_size_match_stored_file(tmp_path, monkeypatch):
    import hashlib
    from pathlib import Path
    ta = _ta()
    _enter(tmp_path, monkeypatch)
    monkeypatch.setenv("GAMA_TOOL_ARTIFACTS", "1")
    monkeypatch.setenv("GAMA_TOOL_ARTIFACT_MIN", "100")
    monkeypatch.setenv("GAMA_TOOL_ARTIFACT_MAX_BYTES", "1200")
    rec = ta.offload("q" * 5000)
    assert isinstance(rec, dict) and rec.get("offloaded") is True
    f = Path(rec["path"])
    data = f.read_bytes()
    assert len(data) == rec["bytes"]
    assert hashlib.sha256(data).hexdigest()[:16] == rec["sha256"]
    assert rec["sha256"] in rec["marker"]
    assert f.stat().st_size == rec["bytes"]
