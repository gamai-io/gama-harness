"""Offline characterization tests for gama_llm_opts and the harness wrappers."""
import threading
import types

import pytest

import gama_llm_opts as m
import gama_harness as g


class _Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def time(self):
        return self.t


def _ns(ctx=None, max_=512, ttl=7200, now=1000.0):
    ns = types.SimpleNamespace()
    ns._LLM_OPTS = {}
    ns._LLM_OPTS_LOCK = threading.Lock()
    ns._LLM_OPTS_MAX = max_
    ns._LLM_OPTS_TTL = ttl
    ns._LLM_EFFORT_LAST = {"v": ""}
    ns.time = _Clock(now)
    ctx = ctx if ctx is not None else {}
    ns._llm_ctx_get = lambda k, d=None: ctx.get(k, d)
    ns._ctx = ctx
    ns._llm_effort_norm = lambda v: m.llm_effort_norm(ns, v)
    ns._llm_opts_get = lambda request_id=None: m.llm_opts_get(ns, request_id=request_id)
    ns._llm_effective_opts = lambda temperature=None, seed=None: m.llm_effective_opts(ns, temperature, seed)
    ns._llm_effective_effort = lambda: m.llm_effective_effort(ns)
    return ns


# ---------------- hmac_eq ----------------
def test_hmac_eq_equal_and_unequal():
    ns = _ns()
    assert m.hmac_eq(ns, "abc", "abc") is True
    assert m.hmac_eq(ns, "abc", "abd") is False
    assert m.hmac_eq(ns, "abc", "abcd") is False
    assert m.hmac_eq(ns, "", "") is True


def test_hmac_eq_non_ascii_and_surrogates():
    ns = _ns()
    assert m.hmac_eq(ns, "čšž", "čšž") is True
    assert m.hmac_eq(ns, "čšž", "csz") is False
    assert m.hmac_eq(ns, "\ud800", "\ud800") is True
    assert m.hmac_eq(ns, "\ud800", "x") is False


def test_hmac_eq_bytes_and_mixed_and_bad_types():
    ns = _ns()
    assert m.hmac_eq(ns, b"ab", b"ab") is True
    assert m.hmac_eq(ns, "ab", b"ab") is True
    assert m.hmac_eq(ns, b"ab", b"ac") is False
    assert m.hmac_eq(ns, None, "a") is False
    assert m.hmac_eq(ns, 1, 1) is False
    assert m.hmac_eq(ns, None, None) is False


def test_hmac_eq_uses_compare_digest(monkeypatch):
    import hmac
    calls = []
    real = hmac.compare_digest
    monkeypatch.setattr(hmac, "compare_digest", lambda a, b: calls.append((a, b)) or real(a, b))
    assert m.hmac_eq(_ns(), "x", "x") is True
    assert calls == [(b"x", b"x")]


# ---------------- effort ----------------
@pytest.mark.parametrize("v,exp", [
    ("low", "low"), (" HIGH ", "high"), ("Medium", "medium"), ("xhigh", "xhigh"),
    ("MAX", "max"), ("", ""), (None, ""), ("ultra", ""), (0, ""), ("hi gh", ""),
])
def test_effort_norm(v, exp):
    assert m.llm_effort_norm(_ns(), v) == exp


def test_effort_norm_str_raises():
    class Bad:
        def __bool__(self):
            return True

        def __str__(self):
            raise RuntimeError("x")
    assert m.llm_effort_norm(_ns(), Bad()) == ""


def test_effort_set():
    ns = _ns()
    m.llm_effort_set(ns, " High ")
    assert ns._LLM_EFFORT_LAST["v"] == "high"
    m.llm_effort_set(ns, "bogus")
    assert ns._LLM_EFFORT_LAST["v"] == ""


def test_effort_set_swallows_errors():
    ns = _ns()
    ns._llm_effort_norm = lambda v: 1 / 0
    ns._LLM_EFFORT_LAST["v"] = "low"
    m.llm_effort_set(ns, "high")
    assert ns._LLM_EFFORT_LAST["v"] == "low"


# ---------------- opts set/get/clear ----------------
def test_opts_set_get_roundtrip():
    ns = _ns()
    assert m.llm_opts_set(ns, "r1", temperature=0.5, seed=7, effort="HIGH") is True
    assert m.llm_opts_get(ns, "r1") == {"temperature": 0.5, "seed": 7, "effort": "high"}
    assert ns._LLM_OPTS["r1"]["ts"] == 1000.0


@pytest.mark.parametrize("rid", ["", None, "   "])
def test_opts_set_empty_rid(rid):
    ns = _ns()
    assert m.llm_opts_set(ns, rid, temperature=1) is False
    assert ns._LLM_OPTS == {}


def test_opts_set_strips_rid_and_overwrites():
    ns = _ns()
    m.llm_opts_set(ns, "  r  ", temperature=0.1)
    m.llm_opts_set(ns, "r", temperature=0.2)
    assert list(ns._LLM_OPTS) == ["r"]
    assert m.llm_opts_get(ns, "r")["temperature"] == 0.2


def test_opts_set_invalid_effort_becomes_empty():
    ns = _ns()
    m.llm_opts_set(ns, "r", effort="weird")
    assert m.llm_opts_get(ns, "r")["effort"] == ""


def test_opts_max_eviction_drops_expired_first():
    ns = _ns(max_=3, ttl=100)
    m.llm_opts_set(ns, "old1")
    m.llm_opts_set(ns, "old2")
    ns.time.t += 50
    m.llm_opts_set(ns, "fresh")
    ns.time.t += 60  # old1/old2 age 110 > ttl; fresh age 60
    m.llm_opts_set(ns, "new")
    assert set(ns._LLM_OPTS) == {"fresh", "new"}


def test_opts_max_eviction_fifo_when_none_expired():
    ns = _ns(max_=3, ttl=10000)
    for r in ("a", "b", "c"):
        m.llm_opts_set(ns, r)
    m.llm_opts_set(ns, "d")
    assert list(ns._LLM_OPTS) == ["b", "c", "d"]
    assert len(ns._LLM_OPTS) <= 3


def test_opts_set_failure_returns_false():
    ns = _ns()
    ns._LLM_OPTS_LOCK = None  # 'with None' raises
    assert m.llm_opts_set(ns, "r") is False


def test_opts_get_ttl_expiry_pops():
    ns = _ns(ttl=100)
    m.llm_opts_set(ns, "r", temperature=1)
    ns.time.t += 100
    assert m.llm_opts_get(ns, "r") is not None  # not strictly greater
    ns.time.t += 1
    assert m.llm_opts_get(ns, "r") is None
    assert "r" not in ns._LLM_OPTS


def test_opts_get_missing_and_no_rid():
    ns = _ns()
    assert m.llm_opts_get(ns, "nope") is None
    assert m.llm_opts_get(ns) is None
    assert m.llm_opts_get(ns, "") is None


def test_opts_get_uses_ctx_request_id():
    ns = _ns(ctx={"request_id": "ctxr"})
    m.llm_opts_set(ns, "ctxr", seed=3)
    assert m.llm_opts_get(ns)["seed"] == 3
    ns._ctx["request_id"] = "other"
    assert m.llm_opts_get(ns) is None
    # explicit id beats ctx
    assert m.llm_opts_get(ns, "ctxr")["seed"] == 3


def test_opts_get_returns_copy():
    ns = _ns()
    m.llm_opts_set(ns, "r", temperature=0.3)
    d = m.llm_opts_get(ns, "r")
    d["temperature"] = 9
    assert ns._LLM_OPTS["r"]["temperature"] == 0.3


def test_opts_clear():
    ns = _ns()
    m.llm_opts_set(ns, "r")
    m.llm_opts_clear(ns, "r")
    assert ns._LLM_OPTS == {}
    m.llm_opts_clear(ns, "missing")
    m.llm_opts_clear(ns, None)
    ns._LLM_OPTS_LOCK = None
    m.llm_opts_clear(ns, "r")  # swallowed


# ---------------- effective ----------------
def test_effective_opts_precedence():
    ns = _ns(ctx={"request_id": "r"})
    assert m.llm_effective_opts(ns) == (None, None)
    m.llm_opts_set(ns, "r", temperature=0.4, seed=5)
    assert m.llm_effective_opts(ns) == (0.4, 5)
    assert m.llm_effective_opts(ns, temperature=0.0, seed=0) == (0.0, 0)
    assert m.llm_effective_opts(ns, temperature=1.0) == (1.0, 5)


def test_effective_effort():
    ns = _ns(ctx={"request_id": "r"})
    assert m.llm_effective_effort(ns) == ""
    ns._LLM_EFFORT_LAST["v"] = "high"  # must never leak
    assert m.llm_effective_effort(ns) == ""
    m.llm_opts_set(ns, "r", effort="low")
    assert m.llm_effective_effort(ns) == "low"


def test_effective_effort_error():
    ns = _ns()
    ns._llm_opts_get = lambda: 1 / 0
    assert m.llm_effective_effort(ns) == ""


# ---------------- apply ----------------
def test_apply_effort_variants():
    ns = _ns(ctx={"request_id": "r"})
    m.llm_opts_set(ns, "r", effort="high")
    b = {}
    assert m.llm_apply_effort(ns, b, base="https://api.openai.com/v1") == "high"
    assert b == {"reasoning_effort": "high"}
    b = {}
    assert m.llm_apply_effort(ns, b, base="https://OpenRouter.ai/api/v1", model="x") == "high"
    assert b == {"reasoning": {"effort": "high"}}
    b = {}
    m.llm_apply_effort(ns, b, base=None)
    assert b == {"reasoning_effort": "high"}


def test_apply_effort_noop_cases():
    ns = _ns(ctx={"request_id": "r"})
    b = {}
    assert m.llm_apply_effort(ns, b) == ""  # no opts
    assert b == {}
    m.llm_opts_set(ns, "r", effort="max")
    assert m.llm_apply_effort(ns, ["not", "dict"]) == ""
    ns2 = _ns()
    ns2._llm_effective_effort = lambda: 1 / 0
    assert m.llm_apply_effort(ns2, {}) == ""


def test_apply_opts():
    ns = _ns(ctx={"request_id": "r"})
    b = {}
    assert m.llm_apply_opts(ns, b) == (None, None)
    assert b == {}
    b = {}
    m.llm_apply_opts(ns, b, default_temp=0.2)
    assert b == {"temperature": 0.2}
    m.llm_opts_set(ns, "r", temperature="0.7", seed="42")
    b = {}
    assert m.llm_apply_opts(ns, b, default_temp=0.2) == ("0.7", "42")
    assert b == {"temperature": 0.7, "seed": 42}
    b = {}
    m.llm_apply_opts(ns, b, temperature=0, seed=0)
    assert b == {"temperature": 0.0, "seed": 0}


def test_apply_opts_unconvertible_skipped_no_default():
    ns = _ns()
    b = {}
    assert m.llm_apply_opts(ns, b, temperature="abc", seed="x", default_temp=0.5) == ("abc", "x")
    assert b == {}


# ---------------- validate ----------------
def test_validate_ok():
    ns = _ns()
    assert m.chat_llm_opts_validate(ns, {}) == (None, None, None)
    assert m.chat_llm_opts_validate(ns, None) == (None, None, None)
    assert m.chat_llm_opts_validate(ns, []) == (None, None, None)
    assert m.chat_llm_opts_validate(ns, {"temperature": 1, "seed": 5}) == (1.0, 5, None)
    assert m.chat_llm_opts_validate(ns, {"temperature": 0, "seed": -2147483648}) == (0.0, -2147483648, None)
    assert m.chat_llm_opts_validate(ns, {"temperature": 1.5, "seed": 4294967295}) == (1.5, 4294967295, None)


@pytest.mark.parametrize("t", [True, "0.5", [1], -0.01, 1.51, float("nan"), float("inf")])
def test_validate_bad_temperature(t):
    r = m.chat_llm_opts_validate(_ns(), {"temperature": t, "seed": 1})
    assert r[0] is None and r[1] is None and r[2] and "temperature" in r[2]


@pytest.mark.parametrize("s", [True, 1.5, "1", -2147483649, 4294967296])
def test_validate_bad_seed(s):
    r = m.chat_llm_opts_validate(_ns(), {"temperature": 0.5, "seed": s})
    assert r[0] is None and r[1] is None and r[2] and "seed" in r[2]


def test_validate_temperature_checked_before_seed():
    r = m.chat_llm_opts_validate(_ns(), {"temperature": 9, "seed": "x"})
    assert "temperature" in r[2]


# ---------------- live seams / wrappers ----------------
@pytest.fixture
def live(monkeypatch):
    monkeypatch.setattr(g, "_LLM_OPTS", {})
    monkeypatch.setattr(g, "_LLM_OPTS_MAX", 2)
    monkeypatch.setattr(g, "_LLM_OPTS_TTL", 100)
    monkeypatch.setattr(g, "_LLM_EFFORT_LAST", {"v": ""})
    clock = _Clock(500.0)
    monkeypatch.setattr(g, "time", clock)
    ctx = {}
    monkeypatch.setattr(g, "_llm_ctx_get", lambda k, d=None: ctx.get(k, d))
    return types.SimpleNamespace(clock=clock, ctx=ctx)


def test_wrapper_hmac_eq():
    assert g._hmac_eq("a", "a") is True
    assert g._hmac_eq("a", "b") is False
    assert g._hmac_eq("é", b"\xc3\xa9") is True


def test_wrapper_effort(live):
    assert g._llm_effort_norm(" LOW ") == "low"
    g._llm_effort_set("high")
    assert g._LLM_EFFORT_LAST["v"] == "high"


def test_wrapper_kwarg_forwarding(live, monkeypatch):
    seen = {}
    monkeypatch.setattr(m, "llm_opts_set", lambda h, rid, **kw: seen.update(rid=rid, kw=kw, h=h) or "ok")
    monkeypatch.setattr(g, "_llm_opts_set_core", m.llm_opts_set)
    assert g._llm_opts_set("r", temperature=1, seed=2, effort="low") == "ok"
    assert seen["rid"] == "r"
    assert seen["kw"] == {"temperature": 1, "seed": 2, "effort": "low"}
    import sys
    assert seen["h"] is sys.modules[g.__name__]


def test_wrapper_roundtrip_ttl_and_max(live):
    assert g._llm_opts_set("a", 0.1, 1, "high") is True
    assert g._llm_opts_get("a") == {"temperature": 0.1, "seed": 1, "effort": "high"}
    g._llm_opts_set("b")
    g._llm_opts_set("c")  # max=2 -> evict "a"
    assert list(g._LLM_OPTS) == ["b", "c"]
    live.clock.t += 101
    assert g._llm_opts_get("b") is None
    g._llm_opts_clear("c")
    assert g._LLM_OPTS == {} or "c" not in g._LLM_OPTS


def test_wrapper_ctx_request_id_and_effective(live):
    g._llm_opts_set("rid9", temperature=0.9, seed=9, effort="medium")
    assert g._llm_opts_get() is None
    live.ctx["request_id"] = "rid9"
    assert g._llm_opts_get()["seed"] == 9
    assert g._llm_effective_opts() == (0.9, 9)
    assert g._llm_effective_opts(temperature=0.1) == (0.1, 9)
    assert g._llm_effective_effort() == "medium"
    b = {}
    assert g._llm_apply_effort(b, base="https://openrouter.ai/x", model="m") == "medium"
    assert b == {"reasoning": {"effort": "medium"}}
    b = {}
    assert g._llm_apply_effort(b, "https://api.x") == "medium"
    assert b == {"reasoning_effort": "medium"}
    b = {}
    assert g._llm_apply_opts(b, default_temp=0.3) == (0.9, 9)
    assert b == {"temperature": 0.9, "seed": 9}


def test_wrapper_validate():
    assert g._chat_llm_opts_validate({"temperature": 0.5, "seed": 3}) == (0.5, 3, None)
    assert g._chat_llm_opts_validate({"temperature": 5})[2]
    assert g._chat_llm_opts_validate("x") == (None, None, None)


def test_wrapper_apply_opts_kwargs(live):
    b = {}
    assert g._llm_apply_opts(b, temperature=0.2, seed=4, default_temp=1) == (0.2, 4)
    assert b == {"temperature": 0.2, "seed": 4}
