"""Offline tests for batch 125 group A extractions (gama_harness wrappers -> gama_core packages).

Only temp files / fakes are used: no network, DB, mail or destructive operations.
"""
import inspect
import json
import os
import re
import sys
import threading
import types

import pytest

import gama_harness as g
from gama_core.web.tavily import _tavily as c_tavily
from gama_core.web.brave import _brave as c_brave
from gama_core.web.serper import _serper as c_serper
from gama_core.web.mojeek_html import _mojeek_html as c_mojeek
from gama_core.text.naturalize_motor import _naturalize_motor as c_nat
from gama_core.fastpath.try_fast_open_title import try_fast_open_title as c_open_title
from gama_core.fastpath.try_fast_shell import try_fast_shell as c_shell
from gama_core.validation.rg2_run_bounded import _rg2_run_bounded as c_rg2
from gama_core.validation.claimed_output_paths import _claimed_output_paths as c_claimed
from gama_core.integrations.hc_shellify_local import _hc_shellify_local as c_shellify
from gama_core.llm.payfallback_providers import _payfallback_providers as c_payfb
from gama_core.llm.provider_settings_state import _provider_settings_state as c_pss
from gama_core.llm.prov_cooldown import _prov_cooldown as c_cool
from gama_core.runtime.log import log as c_log
from gama_core.runtime.eyes_loop import eyes_loop as c_eyes


def NS(**kw):
    return types.SimpleNamespace(**kw)


def _raiser(exc):
    def f(*a, **k):
        raise exc
    return f


# ---------------------------------------------------------------- wrapper forwarding
WRAPPERS = [
    ("_tavily", "_tavily_core", ("q",), {}, ("q",), {"n": 6}),
    ("_brave", "_brave_core", ("q",), {}, ("q",), {"n": 6}),
    ("_serper", "_serper_core", ("q",), {}, ("q",), {"n": 6}),
    ("_mojeek_html", "_mojeek_html_core", ("q",), {}, ("q",), {"n": 8}),
    ("_naturalize_motor", "_naturalize_motor_core", ("r", "q"), {}, ("r", "q"), {}),
    ("try_fast_open_title", "try_fast_open_title_core", ("t",), {}, ("t",), {}),
    ("try_fast_shell", "try_fast_shell_core", ("t",), {}, ("t",), {}),
    ("_rg2_run_bounded", "_rg2_run_bounded_core", ({}, 3), {}, ({}, 3), {}),
    ("_claimed_output_paths", "_claimed_output_paths_core", ("s",), {}, ("s",), {}),
    ("_hc_shellify_local", "_hc_shellify_local_core", ("c",), {}, ("c",), {}),
    ("_payfallback_providers", "_payfallback_providers_core", ([],), {}, ([],), {"tries": 2}),
    ("_provider_settings_state", "_provider_settings_state_core", (), {}, (), {}),
    ("_prov_cooldown", "_prov_cooldown_core", ("k",), {}, ("k",), {"resp": None, "exc": None, "base": 120}),
    ("log", "log_core", ("m",), {}, ("m",), {"level": "info"}),
    ("eyes_loop", "eyes_loop_core", (), {}, (), {}),
]


@pytest.mark.parametrize("name,core,args,kwargs,exp_args,exp_kwargs", WRAPPERS, ids=[w[0] for w in WRAPPERS])
def test_wrapper_forwards_harness_and_defaults(monkeypatch, name, core, args, kwargs, exp_args, exp_kwargs):
    wrapper = getattr(g, name, None)
    if wrapper is None or not hasattr(g, core) or getattr(wrapper, "__name__", "") in ("<lambda>", "_pub_none"):
        pytest.skip("%s gated/absent under the current profile" % name)
    seen = {}

    def rec(h, *a, **k):
        seen["h"], seen["a"], seen["k"] = h, a, k
        return "SENTINEL"

    monkeypatch.setattr(g, core, rec)
    assert wrapper(*args, **kwargs) == "SENTINEL"
    assert seen["h"] is sys.modules[g.__name__]
    assert seen["a"] == exp_args
    assert seen["k"] == exp_kwargs


def test_wrapper_overrides_forwarded(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_prov_cooldown_core", lambda h, *a, **k: seen.update(a=a, k=k) or 1)
    g._prov_cooldown("k", resp="R", exc="E", base=5)
    assert seen["a"] == ("k",)
    assert seen["k"] == {"resp": "R", "exc": "E", "base": 5}
    monkeypatch.setattr(g, "_payfallback_providers_core", lambda h, *a, **k: seen.update(a=a, k=k) or 1)
    g._payfallback_providers([1], tries=5)
    assert seen["k"] == {"tries": 5}
    monkeypatch.setattr(g, "log_core", lambda h, *a, **k: seen.update(a=a, k=k) or 1)
    g.log("x", "error")
    assert seen["k"] == {"level": "error"}


# ---------------------------------------------------------------- signatures
SIGS = [
    (c_tavily, ["harness", "q", "n"], {"n": 6}),
    (c_brave, ["harness", "q", "n"], {"n": 6}),
    (c_serper, ["harness", "q", "n"], {"n": 6}),
    (c_mojeek, ["harness", "q", "n"], {"n": 8}),
    (c_nat, ["harness", "raw", "q"], {}),
    (c_open_title, ["harness", "text"], {}),
    (c_shell, ["harness", "text"], {}),
    (c_rg2, ["harness", "payload", "seconds"], {}),
    (c_claimed, ["harness", "say"], {}),
    (c_shellify, ["harness", "cmd"], {}),
    (c_payfb, ["harness", "provs", "tries"], {"tries": 2}),
    (c_pss, ["harness"], {}),
    (c_cool, ["harness", "_dk", "resp", "exc", "base"], {"resp": None, "exc": None, "base": 120}),
    (c_log, ["harness", "msg", "level"], {"level": "info"}),
    (c_eyes, ["harness"], {}),
]


@pytest.mark.parametrize("fn,params,defaults", SIGS, ids=[s[0].__name__ for s in SIGS])
def test_signature_and_defaults(fn, params, defaults):
    sig = inspect.signature(fn)
    assert list(sig.parameters) == params
    got = {k: v.default for k, v in sig.parameters.items() if v.default is not inspect.Parameter.empty}
    assert got == defaults


# ---------------------------------------------------------------- bad harness -> eager AttributeError
BAD = [
    (c_tavily, ("q",)), (c_brave, ("q",)), (c_serper, ("q",)), (c_mojeek, ("q",)),
    (c_nat, ("r", "q")), (c_open_title, ("t",)), (c_shell, ("t",)), (c_rg2, ({}, 1)),
    (c_claimed, ("s",)), (c_shellify, ("c",)), (c_payfb, ([],)), (c_pss, ()),
    (c_cool, ("k",)), (c_log, ("m",)), (c_eyes, ()),
]


@pytest.mark.parametrize("fn,args", BAD, ids=[b[0].__name__ for b in BAD])
def test_bad_harness_raises_attribute_error(fn, args):
    with pytest.raises(AttributeError):
        fn(NS(), *args)


# ---------------------------------------------------------------- web search fakes
class Resp:
    def __init__(self, status=200, data=None, text="", ok=True):
        self.status_code = status
        self._data = data
        self.text = text
        self.ok = ok

    def json(self):
        if isinstance(self._data, Exception):
            raise self._data
        return self._data


class Req:
    def __init__(self, resp=None, exc=None):
        self.resp, self.exc, self.calls = resp, exc, []

    def _do(self, method, url, **kw):
        self.calls.append((method, url, kw))
        if self.exc:
            raise self.exc
        return self.resp

    def post(self, url, **kw):
        return self._do("post", url, **kw)

    def get(self, url, **kw):
        return self._do("get", url, **kw)


def web_h(req, key="K", dead=False):
    marks = []
    h = NS(_dead=lambda n: dead, _env_key=lambda n: key, _mark_dead=lambda n, s: marks.append((n, s)),
           requests=req, _re=re, _clean_href=lambda x: x)
    h.marks = marks
    return h


@pytest.mark.parametrize("fn,status_list,name", [
    (c_tavily, (401, 402, 403, 429, 432), "tavily"),
    (c_brave, (401, 402, 403, 429), "brave"),
    (c_serper, (400, 401, 402, 403, 429), "serper"),
])
def test_api_dead_status_marks_dead(fn, status_list, name):
    for st in status_list:
        h = web_h(Req(Resp(st, {})))
        assert fn(h, "q") == []
        assert h.marks == [(name, 600)]


@pytest.mark.parametrize("fn", [c_tavily, c_brave, c_serper])
def test_api_no_key_none_requests_dead_or_exception(fn):
    req = Req(Resp(200, {}))
    assert fn(web_h(req, key=""), "q") == []
    assert fn(web_h(req, dead=True), "q") == []
    assert fn(web_h(None), "q") == []
    assert req.calls == []
    assert fn(web_h(Req(exc=RuntimeError("x"))), "q") == []
    assert fn(web_h(Req(Resp(200, ValueError("bad json")))), "q") == []


def test_tavily_parses_results_and_truncates():
    data = {"results": [{"url": "http://a", "title": "A", "content": "x" * 500}, {"title": "nourl"}, {"url": "http://b"}]}
    req = Req(Resp(200, data))
    out = c_tavily(web_h(req), "hello", n=3)
    assert out == [{"url": "http://a", "title": "A", "snippet": "x" * 300, "src": "tavily"},
                   {"url": "http://b", "title": "", "snippet": "", "src": "tavily"}]
    kw = req.calls[0][2]
    assert kw["json"]["query"] == "hello" and kw["json"]["max_results"] == 3 and kw["json"]["api_key"] == "K"
    assert c_tavily(web_h(Req(Resp(200, None))), "q") == []


def test_brave_parses_and_count_boundary():
    data = {"web": {"results": [{"url": "u1", "title": "T", "description": "D"}, {"title": "no"}]}}
    req = Req(Resp(200, data))
    assert c_brave(web_h(req), "q", n=0) == [{"url": "u1", "title": "T", "snippet": "D", "src": "brave"}]
    assert req.calls[0][2]["params"]["count"] == 1
    assert req.calls[0][2]["headers"]["X-Subscription-Token"] == "K"
    assert c_brave(web_h(Req(Resp(200, {"web": None}))), "q") == []
    assert c_brave(web_h(Req(Resp(200, {}))), "q", n="bad") == []  # int('bad') raises inside try


def test_serper_parses_and_recency_flag():
    data = {"organic": [{"link": "L", "title": "T", "snippet": "S"}, {"title": "nolink"}]}
    req = Req(Resp(200, data))
    assert c_serper(web_h(req), "vijesti danas", n=4) == [{"url": "L", "title": "T", "snippet": "S", "src": "serper"}]
    assert req.calls[0][2]["json"] == {"q": "vijesti danas", "num": 4, "tbs": "qdr:d"}
    req2 = Req(Resp(200, data))
    c_serper(web_h(req2), "plain query")
    assert "tbs" not in req2.calls[0][2]["json"]
    assert req2.calls[0][2]["json"]["num"] == 6


HTML = ('<a class="x" href="z"></a>'
        '<a rel="n" class="title" href="http://one.example/a">Hello &amp; <b>World</b></a>'
        '<a class="title" href="/relative">Rel</a>'
        '<a class="title" href="https://two.example">Two</a>')


def test_mojeek_parse_limit_and_filters():
    req = Req(Resp(200, text=HTML))
    out = c_mojeek(web_h(req), "q")
    assert out == [{"url": "http://one.example/a", "title": "Hello & World", "snippet": "", "src": "mojeek"},
                   {"url": "https://two.example", "title": "Two", "snippet": "", "src": "mojeek"}]
    h = web_h(Req(Resp(200, text=HTML)))
    assert len(c_mojeek(h, "q", n=1)) == 1
    assert h.marks == []


def test_mojeek_empty_marks_dead_and_not_ok_or_error():
    h = web_h(Req(Resp(200, text="<html>challenge</html>")))
    assert c_mojeek(h, "q") == []
    assert h.marks == [("mojeek", 300)]
    h2 = web_h(Req(Resp(503, text="", ok=False)))
    assert c_mojeek(h2, "q") == [] and h2.marks == []
    assert c_mojeek(web_h(Req(exc=RuntimeError("net"))), "q") == []
    assert len(c_mojeek(web_h(Req(Resp(200, text=HTML))), "q", n=0)) == 1  # appends first item before len(out) >= n break


# ---------------------------------------------------------------- naturalize_motor
def nat_h(raw_flag=True, reply=None, exc=None):
    calls = []

    def llm_chat(msgs, timeout=None):
        calls.append(msgs)
        if exc:
            raise exc
        return reply

    h = NS(_looks_raw_answer=lambda r: raw_flag, _re=re, llm_chat=llm_chat)
    h.calls = calls
    return h


def test_naturalize_not_raw_passthrough():
    h = nat_h(raw_flag=False)
    assert c_nat(h, "  plain text ", "q") == "plain text"
    assert c_nat(h, None, "q") == ""
    assert h.calls == []


def test_naturalize_list_single_and_pair():
    assert c_nat(nat_h(), "a\n\n b \nc", "q") == "Rezultat:\n- a\n- b\n- c"
    assert c_nat(nat_h(), "col1\tcol2", "q") == "Rezultat: col1 | col2"
    assert c_nat(nat_h(), "single", "q") == "Rezultat: single"


def test_naturalize_pair_llm_number_validation():
    ok = {"ok": True, "message": {"content": "Ukupno je 1.234 kom."}}
    h = nat_h(reply=ok)
    assert c_nat(h, "broj_artikala\n1.234", "koliko") == "Ukupno je 1.234 kom."
    assert len(h.calls) == 1
    bad = {"ok": True, "message": {"content": "Ima 999 komada"}}
    assert c_nat(nat_h(reply=bad), "broj_artikala\n1.234", "q") == "broj artikala: 1.234"
    assert c_nat(nat_h(reply={"ok": False}), "a_b\n5", "q") == "a b: 5"
    assert c_nat(nat_h(exc=RuntimeError("x")), "a_b\n5", "q") == "a b: 5"
    assert c_nat(nat_h(reply={"ok": True, "message": {"content": ""}}), "a_b\n5", "q") == "a b: 5"


# ---------------------------------------------------------------- fast paths
def test_open_title_negative_cases():
    h = NS(_folda=lambda s: s, _re=re, sys=sys)
    assert c_open_title(h, None) is None
    assert c_open_title(h, "open the title please") is None  # no url
    assert c_open_title(h, "http://x.com") is None  # no keywords
    assert c_open_title(h, "open http://x.com") is None  # no title keyword
    assert c_open_title(h, "title of http://x.com") is None  # no open keyword


def test_open_title_success_and_failure(monkeypatch):
    import subprocess
    h = NS(_folda=lambda s: s, _re=re, sys=sys)
    captured = {}

    def run_ok(cmd, **kw):
        captured["cmd"] = cmd
        return NS(stdout=json.dumps({"ok": True, "title": "Example", "url": "http://x.com/"}))

    monkeypatch.setattr(subprocess, "run", run_ok)
    r = c_open_title(h, "Open http://x.com, and tell me the TITLE".lower())
    assert r["ok"] is True and r["fastpath"] == "open_title" and r["steps"] == 0
    assert r["say"] == "**Naslov: Example**\n\nhttp://x.com/"
    assert json.loads(r["evidence_sources"][0])["title"] == "Example"
    assert json.loads(captured["cmd"][2]) == {"action": "open", "url": "http://x.com"}
    assert captured["cmd"][0] == sys.executable

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: NS(stdout=json.dumps({"ok": False})))
    assert c_open_title(h, "open http://x.com title") is None
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: NS(stdout=""))
    assert c_open_title(h, "open http://x.com title") is None
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: NS(stdout="not json"))
    assert c_open_title(h, "open http://x.com title") is None
    monkeypatch.setattr(subprocess, "run", _raiser(RuntimeError("boom")))
    assert c_open_title(h, "open http://x.com title") is None


def shell_h(result=None, exc=None):
    calls = []

    def exec_tool(name, args):
        calls.append((name, args))
        if exc:
            raise exc
        return result

    h = NS(_SHELL_DIRECT_RE=re.compile(r"^\s*shell:\s*(.*)$", re.I | re.S), exec_tool=exec_tool)
    h.calls = calls
    return h


def test_shell_negative_and_boundary():
    h = shell_h({"ok": True})
    assert c_shell(h, None) is None
    assert c_shell(h, "echo hi") is None
    assert c_shell(h, "shell:   ") is None
    assert c_shell(h, "shell: " + "x" * 4001) is None
    assert h.calls == []
    r = c_shell(h, "shell: " + "x" * 4000)
    assert r["ok"] is True and len(h.calls) == 1


def test_shell_success_failure_and_exception():
    h = shell_h({"ok": True, "out": "o" * 5000})
    r = c_shell(h, "shell: ls -la")
    assert h.calls == [("run", {"cmd": "ls -la", "timeout": 180})]
    assert r["fastpath"] == "shell_direct" and r["steps"] == 0 and r["ok"] is True
    assert r["say"] == "**Izvrseno (local):**\n```\n%s\n```" % ("o" * 3000)
    r2 = c_shell(shell_h({"ok": False, "rc": 2, "out": "bad"}), "shell: false")
    assert r2["ok"] is False and "rc=2" in r2["say"] and "bad" in r2["say"]
    r3 = c_shell(shell_h(exc=RuntimeError("E" * 500)), "shell: x")
    assert r3["ok"] is False and "rc=-1" in r3["say"] and ("E" * 200) in r3["say"] and ("E" * 201) not in r3["say"]
    assert c_shell(shell_h(result=None), "shell: x") is None  # None.get -> caught -> None


# ---------------------------------------------------------------- rg2_run_bounded
def test_rg2_result_error_timeout_and_empty():
    assert c_rg2(NS(review_run=lambda p: {"ok": True, "p": p}), {"a": 1}, 2) == {"ok": True, "p": {"a": 1}}
    assert c_rg2(NS(review_run=lambda p: None), {}, 2) == {}
    r = c_rg2(NS(review_run=_raiser(ValueError("E" * 300))), {}, 2)
    assert r["ok"] is False and r["degraded"] is True and r["timeout"] is False and r["findings"] == []
    assert r["err"] == "review: " + "E" * 200
    ev = threading.Event()
    try:
        assert c_rg2(NS(review_run=lambda p: ev.wait(5)), {}, 0.05) == {"_timeout": True}
    finally:
        ev.set()
    with pytest.raises(ValueError):
        c_rg2(NS(review_run=lambda p: {}), {}, "abc")


# ---------------------------------------------------------------- claimed_output_paths
def claim_h():
    return NS(_CLAIM_VERB_RE=re.compile(r"created|saved|napravio", re.I),
              _CLAIM_OUT_EXT_RE=re.compile(r"(\S+\.(?:pdf|txt|xlsx))"),
              _re=re)


def test_claimed_paths_basic_and_negative():
    h = claim_h()
    assert c_claimed(h, None) == []
    assert c_claimed(h, "") == []
    assert c_claimed(h, "see /tmp/a.pdf") == []  # no verb
    assert c_claimed(h, "I created /tmp/a.pdf and saved /tmp/b.txt and /tmp/a.pdf") == ["/tmp/a.pdf", "/tmp/b.txt"]
    assert c_claimed(h, "created nothing here") == []


def test_claimed_paths_list_and_backtick_filters():
    h = claim_h()
    assert c_claimed(h, "created files:\n- /tmp/b.pdf\n2) /tmp/c.pdf") == []
    assert c_claimed(h, "saved: `/tmp/d.txt`") == ["/tmp/d.txt"]
    assert c_claimed(h, "- saved /tmp/e.pdf") == ["/tmp/e.pdf"]
    assert c_claimed(h, "created it as `/tmp/f.xlsx`") == ["/tmp/f.xlsx"]


def test_claimed_paths_error_returns_empty():
    h = NS(_CLAIM_VERB_RE=None, _CLAIM_OUT_EXT_RE=None, _re=re)
    assert c_claimed(h, "created /a.pdf") == []


# ---------------------------------------------------------------- hc_shellify_local
def shellify_h():
    return NS(_HC_SHELL_PROGS={"ls", "cat", "git"}, _re=re)


@pytest.mark.parametrize("cmd,exp", [
    ("run ls -la", "shell ls -la"),
    ("  RUN   git status  ", "shell git status"),
    ("run firefox", "run firefox"),
    ("run foo | grep x", "shell foo | grep x"),
    ("run /usr/bin/foo", "shell /usr/bin/foo"),
    ("run ./foo", "shell ./foo"),
    ("run deploy.sh --x", "shell deploy.sh --x"),
    ("run tool.py", "shell tool.py"),
    ("run 'cat' file", "shell 'cat' file"),
    ("run ", "run "),
    ("run", "run"),
    ("shell ls", "shell ls"),
    ("", ""),
    (None, ""),
])
def test_hc_shellify_cases(cmd, exp):
    assert c_shellify(shellify_h(), cmd) == exp


def test_hc_shellify_error_returns_original():
    h = NS(_HC_SHELL_PROGS=None, _re=re)
    assert c_shellify(h, "run ls") == "run ls"


# ---------------------------------------------------------------- payfallback_providers
def pf_h(providers, env=None, keys=None):
    keys = keys if keys is not None else {}
    return NS(_provider_list=lambda kind: providers,
              _resolve_provider_key=lambda k: keys.get(k),
              os=NS(environ=env if env is not None else {}))


def test_payfallback_filtering_order_and_tries():
    provs = [{"name": "deepseek", "base": "b1", "key": "k1"},
             {"name": "deepseek-pro", "base": "b2", "key": "k2"},
             {"name": "openai", "base": "b3", "key": "k3"},
             {"name": "deepseek-alt", "base": "b4", "key": "k4"},
             {"name": "deepseek-nokey", "base": "b5", "key": "none"}]
    keys = {"k1": "x", "k2": "x", "k3": "x", "k4": "x"}
    h = pf_h(provs, keys=keys)
    # default order: deepseek-pro first, then deepseek
    assert [p["name"] for p in c_payfb(h, [])] == ["deepseek-pro", "deepseek"]
    assert [p["name"] for p in c_payfb(h, [], tries=1)] == ["deepseek-pro"]
    assert c_payfb(h, [], tries=0) == []
    # excluded by name / base of primary
    assert [p["name"] for p in c_payfb(h, [{"name": "deepseek-pro"}])] == ["deepseek", "deepseek-alt"]
    assert [p["name"] for p in c_payfb(h, [{"base": "b1"}], tries=5)] == ["deepseek-pro", "deepseek-alt"]
    assert c_payfb(h, None, tries=True)[0]["name"] == "deepseek-pro"


def test_payfallback_env_override_and_errors():
    provs = [{"name": "Groq-1", "base": "g", "key": "k"}, {"name": "deepseek", "base": "d", "key": "k"}]
    h = pf_h(provs, env={"GAMA_PAYFALLBACK": " groq , deepseek "}, keys={"k": "v"})
    assert [p["name"] for p in c_payfb(h, [])] == ["Groq-1", "deepseek"]
    assert c_payfb(pf_h(provs, env={"GAMA_PAYFALLBACK": ""}, keys={"k": "v"}), []) == []
    assert c_payfb(pf_h(provs, keys={"k": "v"}), [], tries="bad") == []
    h_err = NS(_provider_list=_raiser(RuntimeError("x")), _resolve_provider_key=lambda k: k, os=NS(environ={}))
    assert c_payfb(h_err, []) == []


# ---------------------------------------------------------------- provider_settings_state
def pss_h(providers, env=None, configured=True):
    return NS(CONFIG={"llm_base": "http://b", "model": "m"},
              PROVIDERS=providers,
              _PROVIDER_PRESETS=[{"id": "p"}],
              _llm_configured=lambda: configured,
              _llm_key_ok=lambda v: bool(v) and v != "bad",
              _provider_public=lambda p, active: {"name": p.get("name"), "active": active},
              os=NS(environ=env or {}))


def test_provider_settings_state_empty_and_filtering():
    st = c_pss(pss_h(None, configured=False))
    assert st == {"ok": True, "configured": False, "providers": [], "active": None,
                  "env": {"key_set": False, "key_env": "", "base": "http://b", "model": "m"},
                  "presets": [{"id": "p"}]}
    st = c_pss(pss_h(["junk", {"name": "a"}, 5, {"name": "b"}]))
    assert st["configured"] is True
    assert st["providers"] == [{"name": "a", "active": True}, {"name": "b", "active": False}]
    assert st["active"] == {"name": "a", "active": True}


def test_provider_settings_state_env_key_priority():
    env = {"OPENAI_API_KEY": "x", "DEEPSEEK_API_KEY": "y", "GROQ_API_KEY": "bad"}
    st = c_pss(pss_h([], env=env))
    assert st["env"]["key_set"] is True and st["env"]["key_env"] == "DEEPSEEK_API_KEY"
    st = c_pss(pss_h([], env={"GROQ_API_KEY": "bad"}))
    assert st["env"] == {"key_set": False, "key_env": "", "base": "http://b", "model": "m"}
    st = c_pss(pss_h([], env={"HARNESS_LLM_KEY": "z", "DEEPSEEK_API_KEY": "y"}))
    assert st["env"]["key_env"] == "HARNESS_LLM_KEY"


# ---------------------------------------------------------------- prov_cooldown
def cool_h(now=1000.0, retry_after=None, timeout=False):
    return NS(DEAD_UNTIL={}, _PAY_NEED={}, _is_timeout=lambda e: timeout,
              _retry_after_s=lambda r, d: retry_after, time=NS(time=lambda: now))


@pytest.mark.parametrize("code", [401, 403, 404, 402])
def test_cooldown_hard_errors_600s(code):
    h = cool_h()
    assert c_cool(h, "k", resp=NS(status_code=code)) == 1600.0
    assert h.DEAD_UNTIL == {"k": 1600.0}
    assert ("ts" in h._PAY_NEED) == (code == 402)


def test_cooldown_429_5xx_retry_after_and_base():
    h = cool_h()
    assert c_cool(h, "k", resp=NS(status_code=429)) == 1120.0
    assert c_cool(h, "k2", resp=NS(status_code=503), base=7) == 1007.0
    assert c_cool(cool_h(retry_after=30), "k", resp=NS(status_code=429)) == 1030.0
    assert c_cool(cool_h(retry_after=-50), "k", resp=NS(status_code=500)) == 1000.0  # clamped at 0


def test_cooldown_exception_paths_and_noop():
    exc = NS(response=NS(status_code=429))
    assert c_cool(cool_h(), "k", exc=exc, base=10) == 1010.0
    assert c_cool(cool_h(timeout=True), "k", exc=RuntimeError("t"), base=20) == 1020.0
    assert c_cool(cool_h(timeout=False), "k", exc=RuntimeError("t")) is None
    assert c_cool(cool_h(), "k", resp=NS(status_code=200)) is None
    assert c_cool(cool_h(), "k") is None
    # malformed status -> exception swallowed
    assert c_cool(cool_h(), "k", resp=NS(status_code="abc")) is None


# ---------------------------------------------------------------- log
class FakeLog:
    def __init__(self):
        self.rec = []

    def _mk(self, lvl):
        return lambda m: self.rec.append((lvl, m))

    def __getattr__(self, n):
        if n in ("info", "warning", "error", "critical", "debug"):
            return self._mk(n)
        raise AttributeError(n)


def log_h(env):
    lg = FakeLog()
    return NS(LOG=lg, os=NS(environ=env)), lg


INTERNAL = {"GAMA_PROFILE": "internal"}


def test_log_levels_and_sanitizing():
    h, lg = log_h(dict(INTERNAL))
    c_log(h, "hello\x00 wor\x01ld\tx\n")
    c_log(h, "w", level="warn")
    c_log(h, "e", level="error")
    c_log(h, "odd", level="nosuchlevel")
    assert lg.rec == [("info", "hello wor ld\tx\n"), ("warning", "w"), ("error", "e"), ("info", "odd")]


def test_log_truncates_long_messages():
    h, lg = log_h(dict(INTERNAL))
    c_log(h, "a" * 7000)
    assert lg.rec[0][1] == "a" * 6000 + " ...[log skracen]"
    c_log(h, "b" * 6000)
    assert lg.rec[1][1] == "b" * 6000


def test_log_external_profile_filters():
    for env in ({"GAMA_PROFILE": "external"}, {}, {"GAMA_PROFILE": "internal", "GAMA_PUBLIC": "1"}):
        h, lg = log_h(env)
        c_log(h, "chatty")
        c_log(h, "GAMACODE start now")
        c_log(h, "GAMACODE ready")
        c_log(h, "PREAGENT_BUDGET_V1 x", level="warning")
        c_log(h, "real warning", level="warning")
        c_log(h, "boom", level="error")
        assert [m for _, m in lg.rec] == ["GAMACODE start now", "GAMACODE ready", "real warning", "boom"]


def test_log_verbose_overrides_external():
    h, lg = log_h({"GAMA_PROFILE": "external", "GAMA_VERBOSE_LOG": "1"})
    c_log(h, "chatty")
    c_log(h, "PROV_FALLBACK_V1 x")
    assert [m for _, m in lg.rec] == ["chatty", "PROV_FALLBACK_V1 x"]


def test_log_swallows_logger_errors():
    h = NS(LOG=NS(info=_raiser(RuntimeError("x"))), os=NS(environ=dict(INTERNAL)))
    assert c_log(h, "m") is None


# ---------------------------------------------------------------- eyes_loop
class Stop(BaseException):
    pass


def eyes_h(tmp_path, ext=False, b64="ABC" * 10, vision=None, sleeps=None, hc_exc=None, cfg=None):
    path = str(tmp_path / "eyes.txt")
    sleeps = sleeps if sleeps is not None else []
    calls = {"vision": 0}

    def sleep(s):
        sleeps.append(s)
        raise Stop()

    def vision_ask(prompt, b):
        calls["vision"] += 1
        return vision if vision is not None else {"ok": True, "message": {"content": "  desktop  "}}

    def hc(cmd, timeout=None):
        if hc_exc:
            raise hc_exc
        return "raw"

    h = NS(CONFIG=cfg if cfg is not None else {}, EYES_CTX=path, _external_profile=lambda: ext,
           _extract_b64=lambda r: b64, hc=hc, time=NS(sleep=sleep), vision_ask=vision_ask)
    h.path, h.sleeps, h.calls = path, sleeps, calls
    return h


def test_eyes_loop_external_profile_returns_immediately(tmp_path):
    h = eyes_h(tmp_path, ext=True)
    assert c_eyes(h) is None
    assert h.sleeps == [] and h.calls["vision"] == 0 and not os.path.exists(h.path)


def test_eyes_loop_writes_context_and_interval(tmp_path):
    h = eyes_h(tmp_path, cfg={"eyes_interval": 5})
    with pytest.raises(Stop):
        c_eyes(h)
    assert h.sleeps == [5]
    assert open(h.path, encoding="utf-8").read() == "desktop"


def test_eyes_loop_default_interval_and_truncation(tmp_path):
    big = {"ok": True, "message": {"content": "z" * 900}}
    h = eyes_h(tmp_path, vision=big, cfg={"eyes_interval": 0})
    with pytest.raises(Stop):
        c_eyes(h)
    assert h.sleeps == [12]
    assert open(h.path, encoding="utf-8").read() == "z" * 400


def test_eyes_loop_skips_on_failures(tmp_path):
    h = eyes_h(tmp_path, vision={"ok": False})
    with pytest.raises(Stop):
        c_eyes(h)
    assert not os.path.exists(h.path)
    h = eyes_h(tmp_path, b64="")
    with pytest.raises(Stop):
        c_eyes(h)
    assert h.calls["vision"] == 0
    h = eyes_h(tmp_path, hc_exc=RuntimeError("x"))
    with pytest.raises(Stop):
        c_eyes(h)
    assert h.calls["vision"] == 0
    h = eyes_h(tmp_path, vision={"ok": True, "message": {"content": ""}})
    with pytest.raises(Stop):
        c_eyes(h)
    assert not os.path.exists(h.path)
