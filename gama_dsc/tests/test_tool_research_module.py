"""Offline characterization tests for gama_tool_research.tool_research and the harness wrapper."""
import ast
import os
import sys
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import gama_tool_research as M  # noqa: E402


class FakeHarness:
    def __init__(self, external=True, search=None, fetch=None, llm=None, answer=None):
        self.external = external
        self.search = search
        self.fetch = fetch
        self.llm = llm
        self.answer = answer
        self.search_calls = []
        self.fetch_calls = []
        self.llm_calls = []
        self.answer_calls = []

    def _external_profile(self):
        return self.external

    def _web_answer(self, q):
        self.answer_calls.append(q)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer

    def llm_chat(self, messages, timeout=None):
        self.llm_calls.append((messages, timeout))
        if isinstance(self.llm, Exception):
            raise self.llm
        if callable(self.llm):
            return self.llm(messages, timeout)
        return self.llm if self.llm is not None else {"message": {"content": "odgovor [1]"}}

    def web_fetch(self, url, n=None):
        self.fetch_calls.append((url, n))
        if callable(self.fetch):
            return self.fetch(url)
        return self.fetch if self.fetch is not None else {"text": "tekst " + url}

    def web_search(self, q, n=None):
        self.search_calls.append((q, n))
        if isinstance(self.search, Exception):
            raise self.search
        return self.search if self.search is not None else {"results": []}


RESULTS = {"results": [{"url": "http://a", "title": "A"}, {"url": "http://b"}]}


def test_empty_question():
    h = FakeHarness()
    for q in ("", None, "   "):
        assert M.tool_research(h, q) == {"ok": False, "err": "no questions"}
    assert h.search_calls == []


def test_long_question_truncated_for_search_but_full_in_prompt():
    h = FakeHarness(search=RESULTS)
    q = "x" * 800
    M.tool_research(h, q)
    assert h.search_calls == [("x" * 500, 8)]
    assert h.llm_calls[0][0][1]["content"].startswith(q + "\n\nIZVORI:\n")


def _stub_gr(monkeypatch, ask):
    mod = types.ModuleType("gama_research")
    mod.ask = ask
    monkeypatch.setitem(sys.modules, "gama_research", mod)


def test_internal_profile_uses_research_v2(monkeypatch):
    _stub_gr(monkeypatch, lambda q: {"answer": "A2", "sources": ["s"], "fresh_sources": ["f"], "verification": "v"})
    h = FakeHarness(external=False)
    r = M.tool_research(h, "pitanje")
    assert r == {"ok": True, "engine": "research_v2", "out": "A2", "sources": ["s"],
                 "fresh_sources": ["f"], "verification": "v"}
    assert h.search_calls == []


@pytest.mark.parametrize("ret", [None, {}, {"answer": "  "}])
def test_internal_profile_empty_answer_falls_through(monkeypatch, ret):
    _stub_gr(monkeypatch, lambda q: ret)
    h = FakeHarness(external=False, search=RESULTS)
    r = M.tool_research(h, "p")
    assert r["engine"] == "research"
    assert h.search_calls


def test_internal_profile_exception_falls_through(monkeypatch):
    def boom(q):
        raise RuntimeError("x")
    _stub_gr(monkeypatch, boom)
    h = FakeHarness(external=False, search=RESULTS)
    assert M.tool_research(h, "p")["ok"] is True


def test_external_profile_skips_research_v2(monkeypatch):
    called = []
    _stub_gr(monkeypatch, lambda q: called.append(q) or {"answer": "A2"})
    h = FakeHarness(external=True, search=RESULTS)
    r = M.tool_research(h, "p")
    assert called == []
    assert r["engine"] == "research"


def test_success_shape_sources_citations_and_prompt():
    h = FakeHarness(search=RESULTS, llm={"message": {"content": "  Tvrdnja [1][2]  "}})
    r = M.tool_research(h, "Šta je?", timeout=42)
    assert r["ok"] is True and r["engine"] == "research"
    assert r["sources"] == ["http://a", "http://b"]
    assert r["out"] == "Tvrdnja [1][2]\n\n**Izvori:**\n[1] http://a\n[2] http://b"
    msgs, timeout = h.llm_calls[0]
    assert timeout == 42
    assert msgs[0]["role"] == "system" and "[n]" in msgs[0]["content"]
    user = msgs[1]["content"]
    assert user.startswith("Šta je?\n\nIZVORI:\n")
    assert "[1] A (http://a)\ntekst http://a" in user
    # missing title falls back to url
    assert "[2] http://b (http://b)\ntekst http://b" in user
    assert h.fetch_calls == [("http://a", 6000), ("http://b", 6000)]


def test_default_timeout_180():
    h = FakeHarness(search=RESULTS)
    M.tool_research(h, "p")
    assert h.llm_calls[0][1] == 180


def test_text_truncated_to_4000():
    h = FakeHarness(search={"results": [{"url": "u"}]}, fetch=lambda u: {"text": "y" * 9000})
    M.tool_research(h, "p")
    assert "y" * 4000 in h.llm_calls[0][0][1]["content"]
    assert "y" * 4001 not in h.llm_calls[0][0][1]["content"]


def test_only_first_six_links_fetched():
    res = {"results": [{"url": "u%d" % i} for i in range(10)]}
    h = FakeHarness(search=res)
    M.tool_research(h, "p")
    assert sorted(c[0] for c in h.fetch_calls) == ["u%d" % i for i in range(6)]


def test_fetch_errors_and_empty_skipped_and_renumbered():
    def fetch(u):
        if u == "bad":
            raise RuntimeError("boom")
        if u == "empty":
            return {"text": "   "}
        return {"text": "ok " + u}
    res = {"results": [{"url": "bad"}, {"url": "empty"}, {"title": "nourl"}, {"url": "good"}]}
    h = FakeHarness(search=res, fetch=fetch)
    r = M.tool_research(h, "p")
    assert r["sources"] == ["good"]
    assert "[1] good (good)" in h.llm_calls[0][0][1]["content"]


def test_no_results_no_web_answer():
    h = FakeHarness(search={"results": []}, answer=None)
    r = M.tool_research(h, "p")
    assert r == {"ok": False, "err": "no sources (search/fetch empty)", "q": "p"}
    assert h.llm_calls == []


def test_no_results_web_answer_fallback():
    h = FakeHarness(search={"results": []}, answer="direktno")
    assert M.tool_research(h, "p") == {"ok": True, "engine": "research", "out": "direktno", "sources": []}
    assert h.answer_calls == ["p"]


def test_web_answer_exception_gives_error():
    h = FakeHarness(search={"results": []}, answer=RuntimeError("x"))
    assert M.tool_research(h, "p")["err"] == "no sources (search/fetch empty)"


def test_search_exception_and_non_dict():
    h = FakeHarness(search=RuntimeError("down"))
    assert M.tool_research(h, "p")["ok"] is False
    h2 = FakeHarness(search=["not", "dict"])
    assert M.tool_research(h2, "p")["ok"] is False
    h3 = FakeHarness(search={"results": None})
    assert M.tool_research(h3, "p")["ok"] is False


def test_llm_error_and_timeout():
    h = FakeHarness(search=RESULTS, llm=RuntimeError("e" * 300))
    r = M.tool_research(h, "p")
    assert r["ok"] is False and r["err"] == "sinteza: " + "e" * 150
    h2 = FakeHarness(search=RESULTS, llm=TimeoutError("timed out"))
    assert M.tool_research(h2, "p") == {"ok": False, "err": "sinteza: timed out"}


@pytest.mark.parametrize("resp", [{}, {"message": None}, {"message": {"content": None}}, {"message": {"content": "  "}}])
def test_empty_synthesis(resp):
    h = FakeHarness(search=RESULTS, llm=resp)
    assert M.tool_research(h, "p") == {"ok": False, "err": "empty synthesis"}


def test_wrapper_source_forwards_defaults_and_keyword():
    """Wrapper in gama_harness.py (checked via AST; importing the monolith is heavy)."""
    src = open(os.path.join(ROOT, "gama_harness.py"), encoding="utf-8").read()
    tree = ast.parse(src)
    fn = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "tool_research"]
    assert len(fn) == 1
    fn = fn[0]
    assert [a.arg for a in fn.args.args] == ["question", "timeout"]
    assert [ast.literal_eval(d) for d in fn.args.defaults] == [180]
    call = fn.body[-1].value
    assert call.func.id == "tool_research_core"
    assert isinstance(call.args[0], ast.Subscript)
    assert ast.unparse(call.args[0]) == "sys.modules[__name__]"
    assert ast.unparse(call.args[1]) == "question"
    assert [(k.arg, ast.unparse(k.value)) for k in call.keywords] == [("timeout", "timeout")]
    assert "from gama_tool_research import tool_research as tool_research_core" in src


def test_wrapper_equivalent_forwarding(monkeypatch):
    """Replicate wrapper semantics against the real module with a fake harness module."""
    fake = FakeHarness(search=RESULTS)
    seen = {}
    real = M.tool_research

    def spy(harness, question, timeout=180):
        seen.update(h=harness, q=question, t=timeout)
        return real(harness, question, timeout=timeout)

    monkeypatch.setattr(M, "tool_research", spy)
    M.tool_research(fake, "q")
    assert seen == {"h": fake, "q": "q", "t": 180}
    M.tool_research(fake, "q", timeout=7)
    assert seen["t"] == 7 and fake.llm_calls[-1][1] == 7
