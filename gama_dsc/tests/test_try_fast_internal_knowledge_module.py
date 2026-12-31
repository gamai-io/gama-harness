"""Offline characterization tests for gama_try_fast_internal_knowledge.try_fast_internal_knowledge and the harness wrapper."""
import re
import subprocess
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_try_fast_internal_knowledge import try_fast_internal_knowledge  # noqa: E402

Q = "sta je sigil u sistemu"


class FakeResp:
    def __init__(self, payload):
        self.payload = payload

    def json(self):
        if isinstance(self.payload, Exception):
            raise self.payload
        return self.payload


class FakeRequests:
    def __init__(self, payload=None, exc=None):
        self.payload = payload
        self.exc = exc
        self.calls = []

    def get(self, url, **kw):
        self.calls.append((url, kw))
        if self.exc:
            raise self.exc
        return FakeResp(self.payload)


def make_h(payload=None, exc=None, llm=None, env=None):
    llm_calls = []

    def llm_chat(msgs, **kw):
        llm_calls.append((msgs, kw))
        if isinstance(llm, Exception):
            raise llm
        return {"message": {"content": "odgovor"}} if llm is None else llm

    fake_os = types.SimpleNamespace(environ=dict(env or {}))
    h = types.SimpleNamespace(
        _GAMAOS_DIR="/nonexistent_gamaos",
        _brain_hdr=lambda: {"X-Key": "k"},
        _brain_url=lambda: "http://brain",
        _folda=lambda s: s,
        _re=re,
        _sane_model=lambda m: "sane:" + m,
        llm_chat=llm_chat,
        os=fake_os,
        requests=FakeRequests(payload if payload is not None else {"hits": []}, exc),
    )
    h.llm_calls = llm_calls
    return h


@pytest.fixture(autouse=True)
def no_grep(monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: types.SimpleNamespace(stdout="", returncode=1))


@pytest.mark.parametrize("text", [None, "", "abc", "sigil?", "x" * 401])
def test_length_gate(text):
    h = make_h()
    assert try_fast_internal_knowledge(h, text) is None
    assert h.llm_calls == [] and h.requests.calls == []


@pytest.mark.parametrize("text", [
    "napravi mi sigil sta je",
    "pokreni harness sta je to",
    "popravi sigil, sta je problem",
    "obrisi memory sta je",
])
def test_action_gate(text):
    h = make_h()
    assert try_fast_internal_knowledge(h, text) is None
    assert h.llm_calls == []


@pytest.mark.parametrize("text", [
    "sta je sigil u /tmp/x",
    "sta je sigil u ~/docs",
    "sta je sigil na https://a.b",
    "sta je sigil u tax.py",
    "sta je harness u cfg.yaml",
])
def test_local_path_gate(text):
    h = make_h()
    assert try_fast_internal_knowledge(h, text) is None
    assert h.requests.calls == []


@pytest.mark.parametrize("text", [
    "sta je sigil fajl",
    "sta je harness kod",
    "sta je sigil funkcija",
    "sta je harness modul",
    "sta je sigil bug",
    "sta je sigil test",
    "procitaj sta je sigil",
])
def test_file_code_gate(text):
    h = make_h()
    assert try_fast_internal_knowledge(h, text) is None
    assert h.requests.calls == []


def test_not_internal_or_not_question():
    h = make_h()
    assert try_fast_internal_knowledge(h, "sta je banana voce") is None
    assert try_fast_internal_knowledge(h, "sigil je lijep danas") is None
    assert try_fast_internal_knowledge(h, "what is human brain exactly") is None
    assert try_fast_internal_knowledge(h, "sta je mozak covek") is None
    assert h.llm_calls == []


def test_success_with_brain_hits():
    hits = [{"text": "A" * 500}, {"snippet": "B"}, {"text": ""}, {"text": "C"}, {"x": 1}]
    h = make_h(payload={"hits": hits}, llm={"message": {"content": "  odgovor  "}},
               env={"GAMA_EXPLAIN_MODEL": "m1"})
    r = try_fast_internal_knowledge(h, "  " + Q + "  ")
    assert r == {
        "ok": True, "say": "odgovor", "steps": 1, "engine": "knowledge", "fastpath": "knowledge",
        "evidence_sources": [{"tool": "memory_search", "ref": "brain:3"}],
        "trajectory": [{"tool": "memory_search", "ok": True}],
    }
    url, kw = h.requests.calls[0]
    assert url == "http://brain/search"
    assert kw["headers"] == {"X-Key": "k"}
    assert kw["params"] == {"q": Q, "k": 5}
    assert kw["timeout"] == 15
    msgs, lkw = h.llm_calls[0]
    assert msgs[0]["role"] == "system" and msgs[1]["role"] == "user"
    assert msgs[1]["content"].startswith("PITANJE: " + Q)
    assert "A" * 400 in msgs[1]["content"] and "A" * 401 not in msgs[1]["content"]
    assert "\n---\n" in msgs[1]["content"]
    assert lkw == {"tools": None, "timeout": 35, "temperature": 0.2, "model": "sane:m1"}


def test_default_model():
    h = make_h(payload={"hits": [{"text": "a"}] * 3})
    try_fast_internal_knowledge(h, Q)
    assert h.llm_calls[0][1]["model"] == "sane:deepseek/deepseek-flash"


def test_query_truncated_to_200():
    h = make_h()
    t = "sta je sigil " + "z" * 300
    try_fast_internal_knowledge(h, t)
    assert h.requests.calls[0][1]["params"]["q"] == t[:200]


def test_hits_limited_to_five():
    h = make_h(payload={"hits": [{"text": "t%d" % i} for i in range(9)]})
    r = try_fast_internal_knowledge(h, Q)
    assert r["evidence_sources"][0]["ref"] == "brain:5"


@pytest.mark.parametrize("kind", ["error", "timeout", "badjson", "none"])
def test_brain_failure_falls_back_to_no_hits(kind):
    if kind == "error":
        h = make_h(exc=RuntimeError("boom"))
    elif kind == "timeout":
        h = make_h(exc=TimeoutError("t"))
    elif kind == "badjson":
        h = make_h(payload=ValueError("bad"))
    else:
        h = make_h()
        h.requests.payload = None
    r = try_fast_internal_knowledge(h, Q)
    assert r["ok"] is True and r["evidence_sources"] == []
    assert "(nema pogodaka)" in h.llm_calls[0][0][1]["content"]


def test_local_grep_fallback(monkeypatch, tmp_path):
    f = tmp_path / "doc.md"
    f.write_text("\n".join("line%d" % i for i in range(50)), encoding="utf-8")
    calls = []

    def fake_run(cmd, **kw):
        calls.append(cmd)
        return types.SimpleNamespace(stdout=str(f) + "\n")

    monkeypatch.setattr(subprocess, "run", fake_run)
    h = make_h(payload={"hits": [{"text": "one"}]})
    r = try_fast_internal_knowledge(h, Q)
    assert calls[0][-2:] == ["sigil", "workspace/docs"] and len(calls) == 1
    ctx = h.llm_calls[0][0][1]["content"]
    assert "Fajlovi koji pominju 'sigil'" in ctx and str(f) in ctx
    assert "line29" in ctx and "line30" not in ctx
    assert r["evidence_sources"][0]["ref"] == "brain:3"


def test_local_grep_dir_cascade_and_final_gamaos(monkeypatch):
    calls = []

    def fake_run(cmd, **kw):
        calls.append(cmd)
        return types.SimpleNamespace(stdout="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    try_fast_internal_knowledge(make_h(), Q)
    assert [c[-1] for c in calls] == ["workspace/docs", "workspace/gama_dsc", "workspace"]

    calls.clear()

    def fake_run2(cmd, **kw):
        calls.append(cmd)
        if cmd[-1] != "/nonexistent_gamaos":
            raise OSError("no")
        return types.SimpleNamespace(stdout="")

    monkeypatch.setattr(subprocess, "run", fake_run2)
    try_fast_internal_knowledge(make_h(), Q)
    assert calls[-1] == ["grep", "-ril", "sigil", "/nonexistent_gamaos"]


def test_no_grep_when_three_hits_or_no_term(monkeypatch):
    calls = []
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: calls.append(a) or types.SimpleNamespace(stdout=""))
    try_fast_internal_knowledge(make_h(payload={"hits": [{"text": "a"}] * 3}), Q)
    assert calls == []
    try_fast_internal_knowledge(make_h(), "objasni opencode molim")  # no grep candidate term
    assert calls == []


def test_grep_unreadable_file_ignored(monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: types.SimpleNamespace(stdout="/no/such/file\n"))
    h = make_h()
    r = try_fast_internal_knowledge(h, Q)
    assert r["evidence_sources"][0]["ref"] == "brain:1"
    assert "Sadrzaj" not in h.llm_calls[0][0][1]["content"]


@pytest.mark.parametrize("llm", [{}, {"message": {"content": "  "}}, {"message": None}, {"message": {"content": None}}])
def test_empty_llm_returns_none(llm):
    assert try_fast_internal_knowledge(make_h(llm=llm), Q) is None


def test_llm_exception_returns_none():
    assert try_fast_internal_knowledge(make_h(llm=RuntimeError("x")), Q) is None


def test_say_truncated():
    h = make_h(llm={"message": {"content": "x" * 3000}})
    assert len(try_fast_internal_knowledge(h, Q)["say"]) == 2500


def test_context_joined_and_capped():
    h = make_h(payload={"hits": [{"text": "q" * 400}] * 5})
    try_fast_internal_knowledge(h, Q)
    ctx = h.llm_calls[0][0][1]["content"].split("KONTEKST IZ MEMORIJE:\n", 1)[1]
    assert len(ctx) == 5 * 400 + 4 * len("\n---\n")


def test_missing_dep_raises_before_try():
    h = make_h()
    del h.requests
    with pytest.raises(AttributeError):
        try_fast_internal_knowledge(h, Q)


def test_no_logging_side_effects():
    h = make_h()
    h.log = lambda *a, **k: pytest.fail("module does not log")
    assert try_fast_internal_knowledge(h, Q)["ok"] is True


def test_harness_wrapper_forwards(monkeypatch):
    gh = pytest.importorskip("gama_harness")
    if getattr(gh.try_fast_internal_knowledge, "__name__", "") != "try_fast_internal_knowledge":
        pytest.skip("external profile overrides try_fast_internal_knowledge")
    seen = []
    monkeypatch.setattr(gh, "try_fast_internal_knowledge_core",
                        lambda harness, text: seen.append((harness, text)) or "R")
    assert gh.try_fast_internal_knowledge("hello there") == "R"
    assert seen == [(sys.modules["gama_harness"], "hello there")]
