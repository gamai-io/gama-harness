"""Offline characterization tests for gama_litellm_code.litellm_code and harness wrapper g._litellm_code."""
import contextvars
import json as _json
import types

import pytest

import gama_litellm_code as mod
import gama_harness as g


class FakeResp:
    def __init__(self, code=200, text=""):
        self.status_code = code
        self.text = text


def _ok(content="print(1)"):
    return FakeResp(200, _json.dumps({"choices": [{"message": {"content": content}}], "usage": {"x": 1}}))


class Clock:
    def __init__(self, step=0.0):
        self.t = 1000.0
        self.step = step

    def time(self):
        v = self.t
        self.t += self.step
        return v


def _ns(responses=None, key="sk-test", precheck=None, sid=None, clock=None, log_raises=False,
        env=None, requests_none=False):
    posts, usage, logs, prechecks = [], [], [], []
    resp = list(responses or [])
    cv = contextvars.ContextVar("sid", default=None)
    if sid is not None:
        cv.set(sid)

    def post(url, json=None, timeout=None, headers=None):
        posts.append({"url": url, "json": json, "timeout": timeout, "headers": headers})
        r = resp.pop(0) if resp else _ok()
        if isinstance(r, Exception):
            raise r
        return r

    def pre(messages, model=None, sid=None, max_out=None):
        prechecks.append({"messages": messages, "model": model, "sid": sid, "max_out": max_out})
        if isinstance(precheck, Exception):
            raise precheck
        return precheck

    def lg(m):
        if log_raises:
            raise RuntimeError("boom")
        logs.append(m)

    environ = dict(env or {})
    os_ns = types.SimpleNamespace(environ=types.SimpleNamespace(get=lambda k, d=None: environ.get(k, d)))
    ns = types.SimpleNamespace(
        _CUR_SID_V=cv,
        _budget_precheck=pre,
        _litellm_master_key=lambda: key,
        _strip_code_fence=lambda s: str(s).replace("```python", "").replace("```", "").strip(),
        _usage_add=lambda j, model=None: usage.append((j, model)),
        json=_json,
        log=lg,
        os=os_ns,
        requests=None if requests_none else types.SimpleNamespace(post=post),
        time=clock or Clock(),
    )
    ns.posts, ns.usage, ns.logs, ns.prechecks = posts, usage, logs, prechecks
    return ns


def test_success_defaults():
    ns = _ns([_ok("x = 1")])
    r = mod.litellm_code(ns, "napravi x")
    assert r["ok"] is True and r["code"] == "x = 1"
    assert r["model"] == "deepseek-flash" and r["llm_calls"] == 1 and isinstance(r["ms"], int)
    p = ns.posts[0]
    assert p["url"] == "http://127.0.0.1:4000/v1/chat/completions"
    assert p["headers"]["Authorization"] == "Bearer sk-test"
    assert p["json"]["max_tokens"] == 1200 and p["json"]["temperature"] == 0 and p["json"]["stream"] is False
    assert p["json"]["messages"][0]["content"].endswith("Zadatak: napravi x")
    assert p["timeout"][0] == 3
    assert len(ns.usage) == 1 and ns.usage[0][1] == "deepseek-flash"
    assert ns.logs and ns.logs[0].startswith("LLM_CALL fast_code model=deepseek-flash")
    assert "try=1" in ns.logs[0]


def test_env_url_and_model():
    ns = _ns([_ok()], env={"GAMA_FAST_CODE_URL": "http://h/x", "GAMA_FAST_CODE_MODEL": "mm"})
    r = mod.litellm_code(ns, "t")
    assert r["model"] == "mm"
    assert ns.posts[0]["url"] == "http://h/x" and ns.posts[0]["json"]["model"] == "mm"


def test_empty_prompt():
    ns = _ns([_ok()])
    mod.litellm_code(ns, None)
    assert ns.posts[0]["json"]["messages"][0]["content"].endswith("Zadatak: ")


def test_prompt_truncation_and_zero_falls_back():
    ns = _ns([_ok(), _ok()])
    mod.litellm_code(ns, "a" * 10000, max_prompt_chars=50)
    c = ns.posts[0]["json"]["messages"][0]["content"]
    assert c.endswith("a" * 50) and not c.endswith("a" * 51)
    mod.litellm_code(ns, "b" * 10000, max_prompt_chars=0)
    c = ns.posts[1]["json"]["messages"][0]["content"]
    assert c.endswith("b" * 4000) and not c.endswith("b" * 4001)


def test_max_tokens_forwarded_and_precheck_args():
    ns = _ns([_ok()], sid="S1")
    mod.litellm_code(ns, "t", max_tokens=77)
    assert ns.posts[0]["json"]["max_tokens"] == 77
    pc = ns.prechecks[0]
    assert pc["max_out"] == 77 and pc["sid"] == "S1" and pc["model"] == "deepseek-flash"
    assert pc["messages"][0]["role"] == "user"


def test_sid_none_when_unset_and_max_tokens_zero_default():
    ns = _ns([_ok()])
    mod.litellm_code(ns, "t", max_tokens=0)
    assert ns.prechecks[0]["sid"] is None and ns.prechecks[0]["max_out"] == 1200


def test_budget_block_returned_no_http():
    blk = {"ok": False, "err": "budget"}
    ns = _ns(precheck=blk)
    assert mod.litellm_code(ns, "t") is blk
    assert ns.posts == []


def test_budget_precheck_exception_propagates():
    ns = _ns(precheck=ValueError("x"))
    with pytest.raises(ValueError):
        mod.litellm_code(ns, "t")


def test_no_master_key():
    ns = _ns(key="")
    assert mod.litellm_code(ns, "t") == {"ok": False, "err": "no litellm key"}
    assert ns.posts == [] and ns.prechecks == []


def test_http_failure_status():
    ns = _ns([FakeResp(500, "server down " * 50)])
    r = mod.litellm_code(ns, "t")
    assert r["ok"] is False and r["err"].startswith("http 500: server down")
    assert len(r["err"]) <= len("http 500: ") + 160
    assert r["llm_calls"] == 1 and len(ns.posts) == 1


def test_http_400_model_error_default_model_no_retry():
    ns = _ns([FakeResp(400, "model not found")])
    r = mod.litellm_code(ns, "t")
    assert r["ok"] is False and len(ns.posts) == 1


def test_http_400_other_model_retries_deepseek_flash():
    ns = _ns([FakeResp(400, "model not found"), _ok("y")], env={"GAMA_FAST_CODE_MODEL": "weird"})
    r = mod.litellm_code(ns, "t")
    assert r["ok"] is True and r["model"] == "deepseek-flash" and r["llm_calls"] == 2
    assert [p["json"]["model"] for p in ns.posts] == ["weird", "deepseek-flash"]


def test_http_400_unrelated_no_retry():
    ns = _ns([FakeResp(400, "bad request")], env={"GAMA_FAST_CODE_MODEL": "weird"})
    r = mod.litellm_code(ns, "t")
    assert r["ok"] is False and len(ns.posts) == 1


def test_timeout_exception():
    ns = _ns([TimeoutError("timed out " * 30)])
    r = mod.litellm_code(ns, "t")
    assert r["ok"] is False and r["err"].startswith("http: timed out")
    assert len(r["err"]) <= len("http: ") + 120 and r["llm_calls"] == 1


def test_bad_json():
    ns = _ns([FakeResp(200, "not json")])
    r = mod.litellm_code(ns, "t")
    assert r["ok"] is False and r["err"].startswith("json: ") and ns.usage == []


def test_empty_choices():
    ns = _ns([FakeResp(200, _json.dumps({"choices": []}))])
    r = mod.litellm_code(ns, "t")
    assert r == {"ok": False, "err": "prazan odgovor", "ms": r["ms"], "llm_calls": 1}
    assert len(ns.usage) == 1  # usage recorded even if empty


def test_null_content_empty():
    ns = _ns([FakeResp(200, _json.dumps({"choices": [{"message": {"content": None}}]}))])
    assert mod.litellm_code(ns, "t")["err"] == "prazan odgovor"


def test_fence_stripped_and_fence_only_is_empty():
    ns = _ns([_ok("```python\nprint(2)\n```")])
    assert mod.litellm_code(ns, "t")["code"] == "print(2)"
    ns = _ns([_ok("```\n```")])
    assert mod.litellm_code(ns, "t")["err"] == "prazan odgovor"


def test_code_truncated_6000():
    ns = _ns([_ok("z" * 9000)])
    assert len(mod.litellm_code(ns, "t")["code"]) == 6000


def test_log_exception_swallowed():
    ns = _ns([_ok("q")], log_raises=True)
    assert mod.litellm_code(ns, "t")["ok"] is True


def test_timeout_clamped_min_and_remaining_deadline_break():
    # timeout=0 -> deadline clamped to 2.0s; first time() call per step consumed by clock
    ns = _ns([_ok()], clock=Clock(step=1.0))
    r = mod.litellm_code(ns, "t", timeout=0)
    # t0=1000, dl=1002, loop time=1001 -> rem=1.0 <1.5 -> break, no http
    assert ns.posts == []
    assert r["ok"] is False and r["err"] == "litellm timeout" and r["llm_calls"] == 1


def test_timeout_passed_as_read_timeout():
    ns = _ns([_ok()])
    mod.litellm_code(ns, "t", timeout=20)
    assert ns.posts[0]["timeout"] == (3, 20.0)


def test_urllib_fallback_when_requests_none(monkeypatch):
    import urllib.request as ur
    seen = {}

    class R:
        status = 200

        def read(self):
            return _json.dumps({"choices": [{"message": {"content": "u"}}]}).encode()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(rq, timeout=None):
        seen["url"] = rq.full_url
        seen["timeout"] = timeout
        seen["auth"] = rq.get_header("Authorization")
        return R()

    monkeypatch.setattr(ur, "urlopen", fake_urlopen)
    ns = _ns(requests_none=True)
    r = mod.litellm_code(ns, "t")
    assert r["ok"] is True and r["code"] == "u"
    assert seen["auth"] == "Bearer sk-test" and seen["url"].startswith("http://127.0.0.1")


# ---- harness wrapper ----

def test_wrapper_defaults(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_litellm_code_core",
                        lambda h, text, **kw: calls.append((h, text, kw)) or {"ok": True})
    assert g._litellm_code("hello") == {"ok": True}
    h, text, kw = calls[0]
    assert h is g and text == "hello"
    assert kw == {"timeout": 12.0, "max_tokens": 1200, "max_prompt_chars": 4000}


def test_wrapper_keyword_forwarding(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_litellm_code_core",
                        lambda h, text, **kw: calls.append(kw) or {"ok": False})
    g._litellm_code("x", timeout=5.0, max_tokens=10, max_prompt_chars=20)
    assert calls[0] == {"timeout": 5.0, "max_tokens": 10, "max_prompt_chars": 20}


def test_wrapper_live_harness_namespace(monkeypatch):
    monkeypatch.setattr(g, "_litellm_master_key", lambda: "")
    assert g._litellm_code("x") == {"ok": False, "err": "no litellm key"}
