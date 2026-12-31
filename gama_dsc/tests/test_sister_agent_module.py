"""Offline characterization tests for gama_sister_agent.sister_agent and the harness wrapper."""
import json
import os
import re
import time
import types

import pytest

import gama_sister_agent as m

BY_KIND = {"kod": ["qwen", "codex", "claude"], "opis": ["claude", "opencode"]}
FALLBACK = {"opencode": ["opencode", "qwen", "codex", "claude"], "codex": ["codex", "claude"]}


class Resp:
    def __init__(self, status=200, data=None, raise_json=False):
        self.status_code = status
        self._d = data
        self._rj = raise_json

    def json(self):
        if self._rj:
            raise ValueError("bad json")
        return self._d


class Env:
    def __init__(self, results=None, remote=None, post=None):
        self.calls = []
        self.results = results or {}
        self.remote = remote or {}
        self.post_resp = post
        self.posts = []

    def _res(self, nm):
        r = self.results.get(nm, {"ok": False, "err": "x"})
        if isinstance(r, Exception):
            raise r
        return r

    def ns(self):
        def claude_ask(p, timeout=0):
            self.calls.append(("claude", p, timeout))
            return self._res("claude")

        def tool_opencode(p, model=""):
            self.calls.append(("opencode", p, model))
            return self._res("opencode")

        def tool_codex(p, timeout=0):
            self.calls.append(("codex", p, timeout))
            return self._res("codex")

        def tool_openhands(p):
            self.calls.append(("openhands", p))
            return self._res("openhands")

        def tool_dsh(p):
            self.calls.append(("dsh", p))
            return self._res("dsh")

        def cli(nm, p, timeout=0):
            self.calls.append(("cli:" + nm, p, timeout))
            return self._res(nm)

        def post(url, data=None, headers=None, timeout=0):
            self.posts.append((url, json.loads(data), headers, timeout))
            if isinstance(self.post_resp, Exception):
                raise self.post_resp
            return self.post_resp or Resp(200, {})

        return types.SimpleNamespace(
            _SISTER_BY_KIND=BY_KIND,
            _SISTER_FALLBACK=FALLBACK,
            _cli_sister=cli,
            _sister_remote_map=lambda: self.remote,
            claude_ask=claude_ask,
            json=json,
            os=os,
            re=re,
            requests=types.SimpleNamespace(post=post),
            time=time,
            tool_codex=tool_codex,
            tool_dsh=tool_dsh,
            tool_opencode=tool_opencode,
            tool_openhands=tool_openhands,
        )

    def names(self):
        return [c[0] for c in self.calls]


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for k in ("GAMA_SISTER_BUDGET", "GAMA_SISTER_TIMEOUT"):
        monkeypatch.delenv(k, raising=False)


def OK(out="hi", **kw):
    d = {"ok": True, "out": out}
    d.update(kw)
    return d


def test_empty_prompt():
    e = Env()
    for p in ("", "   \n", None):
        assert m.sister_agent(e.ns(), p) == {"ok": False, "err": "no prompt"}
    assert e.calls == []


def test_default_opencode_success():
    e = Env({"opencode": OK("answer")})
    r = m.sister_agent(e.ns(), "hello", model="mm")
    assert r == {"ok": True, "engine": "opencode", "via": "opencode", "out": "answer", "tried": ["opencode:ok"]}
    assert e.calls == [("opencode", "hello", "mm")]


def test_default_fallback_chain_order():
    e = Env({"opencode": {"ok": False}, "qwen": {"ok": True, "out": "  "}, "codex": OK("c")})
    r = m.sister_agent(e.ns(), "hello")
    assert e.names() == ["opencode", "cli:qwen", "codex"]
    assert r["engine"] == "codex"
    assert r["tried"] == ["opencode:no", "qwen:no", "codex:ok"]


def test_kind_order_and_prefer_as_kind():
    e = Env({"qwen": OK("q")})
    r = m.sister_agent(e.ns(), "x", kind="kod")
    assert r["engine"] == "qwen" and e.names() == ["cli:qwen"]
    e2 = Env({"qwen": OK("q")})
    # prefer matching a kind name is treated as kind
    r2 = m.sister_agent(e2.ns(), "x", prefer="kod")
    assert r2["engine"] == "qwen" and r2["tried"] == ["qwen:ok"]


def test_unknown_kind_falls_back_to_default():
    e = Env({"opencode": OK("o")})
    r = m.sister_agent(e.ns(), "x", kind="nepoznato")
    assert r["engine"] == "opencode"


def test_explicit_prefer_goes_first():
    e = Env({"claude": OK("cl")})
    r = m.sister_agent(e.ns(), "x", prefer="claude")
    assert r["engine"] == "claude" and e.calls[0][0] == "claude"
    assert e.calls[0][2] <= 80


def test_prefer_uses_fallback_chain_then_explicit_front():
    e = Env({"codex": {"ok": False}, "claude": OK("z")})
    r = m.sister_agent(e.ns(), "x", prefer="codex")
    assert e.names() == ["codex", "claude"]
    assert r["tried"] == ["codex:no", "claude:ok"]


def test_prefer_unknown_name_alone_skipped():
    e = Env()
    r = m.sister_agent(e.ns(), "x", prefer="bogus")
    assert r["ok"] is False and r["tried"] == [] and r["engine"] == "bogus"
    assert e.calls == []


def test_prefer_not_in_fallback_map_gets_itself():
    e = Env({"gemini": OK("g")})
    r = m.sister_agent(e.ns(), "x", prefer="gemini")
    assert r["engine"] == "gemini" and e.calls[0][0] == "cli:gemini"


@pytest.mark.parametrize("nm,key", [("openhands", "openhands"), ("dsh", "dsh"), ("antigravity", "cli:antigravity"),
                                    ("kilo", "cli:kilo"), ("pi", "cli:pi")])
def test_dispatch_names(nm, key):
    e = Env({nm: OK("v")})
    r = m.sister_agent(e.ns(), "x", prefer=nm)
    assert r["ok"] and e.calls[0][0] == key


def test_mentioned_agent_in_prompt():
    e = Env({"codex": OK("c")})
    r = m.sister_agent(e.ns(), "pitaj codex da ovo provjeri")
    assert e.calls[0][0] == "codex" and r["engine"] == "codex"
    e2 = Env({"claude": OK("c")})
    m.sister_agent(e2.ns(), "claude: kaj ima")
    assert e2.calls[0][0] == "claude"
    e3 = Env({"antigravity": OK("a")})
    m.sister_agent(e3.ns(), "via agy sada")
    assert e3.calls[0][0] == "cli:antigravity"


def test_mention_order_full_chain():
    e = Env()
    m.sister_agent(e.ns(), "pitaj codex nesto")
    assert e.names() == ["codex", "claude", "cli:qwen"]


def test_kind_beats_mention():
    e = Env({"qwen": OK("q")})
    m.sister_agent(e.ns(), "pitaj codex nesto", kind="kod")
    assert e.calls[0][0] == "cli:qwen"


def test_timeouts_capped_per_engine():
    e = Env()
    m.sister_agent(e.ns(), "x", prefer="codex")
    assert e.calls[0][2] == 55
    e = Env()
    m.sister_agent(e.ns(), "x", kind="kod")  # qwen cli
    assert e.calls[0][2] == 45


def test_env_timeout_lowers_cap(monkeypatch):
    monkeypatch.setenv("GAMA_SISTER_TIMEOUT", "20")
    e = Env({"claude": OK("a")})
    m.sister_agent(e.ns(), "x", prefer="claude")
    assert e.calls[0][2] == 20


def test_antigravity_cap_60():
    e = Env({"antigravity": OK("a")})
    m.sister_agent(e.ns(), "x", prefer="antigravity")
    assert e.calls[0][2] == 60


def test_bad_budget_env_defaults(monkeypatch):
    monkeypatch.setenv("GAMA_SISTER_BUDGET", "abc")
    e = Env({"opencode": OK("o")})
    assert m.sister_agent(e.ns(), "x")["ok"] is True


def test_budget_exhausted_skips(monkeypatch):
    monkeypatch.setenv("GAMA_SISTER_BUDGET", "3")
    e = Env({"opencode": OK("o")})
    r = m.sister_agent(e.ns(), "x")
    assert r == {"ok": False, "err": "svi sestrinski agenti pali", "tried": ["opencode:skip_budget"], "engine": "opencode"}
    assert e.calls == []


def test_exception_in_tool_is_caught_and_chain_continues():
    e = Env({"opencode": RuntimeError("boom" * 100), "qwen": OK("q")})
    r = m.sister_agent(e.ns(), "x")
    assert r["engine"] == "qwen" and r["tried"] == ["opencode:no", "qwen:ok"]


def test_timeout_exception_all_fail():
    e = Env({n: TimeoutError("t") for n in ("opencode", "qwen", "codex", "claude")})
    r = m.sister_agent(e.ns(), "x")
    assert r["ok"] is False
    assert r["tried"] == ["opencode:no", "qwen:no", "codex:no", "claude:no"]
    assert r["err"] == "svi sestrinski agenti pali"


def test_answer_and_say_keys_and_ok_false_with_text():
    e = Env({"opencode": {"ok": True, "answer": " A "}})
    assert m.sister_agent(e.ns(), "x")["out"] == "A"
    e = Env({"opencode": {"ok": True, "say": "S"}})
    assert m.sister_agent(e.ns(), "x")["out"] == "S"
    e = Env({"opencode": {"ok": False, "out": "txt"}, "qwen": OK("q")})
    assert m.sister_agent(e.ns(), "x")["engine"] == "qwen"


def test_engine_via_and_extra_keys_passthrough():
    e = Env({"opencode": OK("o", engine="oc2", via="viaX", fallback_from="a", fallback_reason="r",
                            primary_engine="p", skipped_primary="s", ignored="no")})
    r = m.sister_agent(e.ns(), "x")
    assert r == {"ok": True, "engine": "oc2", "via": "viaX", "out": "o", "tried": ["opencode:ok"],
                 "fallback_from": "a", "fallback_reason": "r", "primary_engine": "p", "skipped_primary": "s"}


def test_via_defaults_to_engine():
    e = Env({"opencode": OK("o", engine="E")})
    assert m.sister_agent(e.ns(), "x")["via"] == "E"


def test_remote_success_after_local_fail():
    e = Env({}, remote={"qwen": ("http://h:1/", "tok")},
            post=Resp(200, {"result": {"ok": True, "out": " remote "}}))
    r = m.sister_agent(e.ns(), "task", kind="kod")
    assert r == {"ok": True, "engine": "qwen", "via": "qwen@remote", "out": "remote",
                 "tried": ["qwen:no", "codex:no", "claude:no", "qwen@remote:ok"]}
    url, body, hdr, to = e.posts[0]
    assert url == "http://h:1/mcp/call"
    assert body == {"tool": "sister", "args": {"task": "task", "agent": "qwen", "kind": "kod"}}
    assert hdr == {"Content-Type": "application/json", "X-Token": "tok"}
    assert 30 <= to <= 240


def test_remote_say_key_used():
    e = Env({}, remote={"opencode": ("http://h", "t")}, post=Resp(200, {"result": {"ok": True, "say": "S"}}))
    r = m.sister_agent(e.ns(), "x", prefer="opencode")
    assert r["via"] == "opencode@remote" and r["out"] == "S"


def test_remote_not_ok_non200_and_missing_agents():
    e = Env({}, remote={"opencode": ("http://h", "t")}, post=Resp(500, {"result": {"ok": True, "out": "x"}}))
    r = m.sister_agent(e.ns(), "x")
    assert r["ok"] is False and r["tried"][-1] == "opencode@remote:no"
    assert len(e.posts) == 1  # only agents in the map are called


def test_remote_exception_and_bad_json():
    e = Env({}, remote={"opencode": ("http://h", "t")}, post=ConnectionError("down" * 30))
    r = m.sister_agent(e.ns(), "x")
    assert r["tried"][-1].startswith("opencode@remote:err(down")
    assert len(r["tried"][-1]) <= len("opencode@remote:err()") + 40
    e = Env({}, remote={"opencode": ("http://h", "t")}, post=Resp(200, raise_json=True))
    r = m.sister_agent(e.ns(), "x")
    assert r["tried"][-1].startswith("opencode@remote:err(")


def test_remote_map_raises_is_swallowed():
    e = Env()
    ns = e.ns()

    def boom():
        raise RuntimeError("no map")

    ns._sister_remote_map = boom
    r = m.sister_agent(ns, "x")
    assert r["ok"] is False and r["engine"] == "opencode"


def test_remote_after_budget_skip(monkeypatch):
    monkeypatch.setenv("GAMA_SISTER_BUDGET", "3")
    e = Env({}, remote={"opencode": ("http://h", "t")}, post=Resp(200, {"result": {"ok": True, "out": "r"}}))
    r = m.sister_agent(e.ns(), "x")
    assert r["ok"] and r["tried"] == ["opencode:skip_budget", "opencode@remote:ok"]
    assert e.posts[0][3] == 30


def test_failure_shape_engine_is_prefer():
    e = Env()
    r = m.sister_agent(e.ns(), "x", prefer="codex")
    assert r == {"ok": False, "err": "svi sestrinski agenti pali", "tried": ["codex:no", "claude:no"], "engine": "codex"}


# ---- harness wrapper ----

def _load_wrapper():
    import ast
    src = open(os.path.join(os.path.dirname(__file__), "..", "..", "gama_harness.py"), encoding="utf-8").read()
    tree = ast.parse(src)
    fn = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "sister_agent"][-1]
    return fn, src


def test_wrapper_signature_and_delegation():
    fn, src = _load_wrapper()
    assert [a.arg for a in fn.args.args] == ["prompt", "prefer", "model", "kind"]
    assert [ast_const(d) for d in fn.args.defaults] == ["opencode", "", ""]
    import sys
    import ast
    calls = []
    modules = types.ModuleType("gama_sister_agent")
    modules.sister_agent = lambda h, p, **kw: calls.append((h, p, kw)) or "R"
    ns = {"sys": sys, "sister_agent_core": modules.sister_agent, "__name__": "fake_mod"}
    sys.modules["fake_mod"] = types.ModuleType("fake_mod")
    try:
        mod = ast.Module(body=[fn], type_ignores=[])
        exec(compile(mod, "w", "exec"), ns)
        assert ns["sister_agent"]("p") == "R"
        assert ns["sister_agent"]("q", "claude", "mm", "kod") == "R"
        assert ns["sister_agent"]("r", kind="opis", model="z") == "R"
    finally:
        sys.modules.pop("fake_mod", None)
    h = sys.modules["fake_mod"] if False else calls[0][0]
    assert h.__name__ == "fake_mod"
    assert calls[0][1:] == ("p", {"prefer": "opencode", "model": "", "kind": ""})
    assert calls[1][1:] == ("q", {"prefer": "claude", "model": "mm", "kind": "kod"})
    assert calls[2][1:] == ("r", {"prefer": "opencode", "model": "z", "kind": "opis"})
    assert "from gama_sister_agent import sister_agent as sister_agent_core" in src


def ast_const(node):
    return node.value
