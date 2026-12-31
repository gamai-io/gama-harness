"""Offline characterization tests for gama_budget_precheck.budget_precheck and the harness wrapper."""
import os
import re
import sys
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import gama_budget_precheck  # noqa: E402
from gama_budget_precheck import budget_precheck  # noqa: E402


def make_h(mu=0.0, mt=0, lim=0.0, in_rate=1.0, out_rate=2.0, state=(0.0, 0, 0),
           sess=0.0, out_est=100, limits_exc=None):
    h = types.SimpleNamespace()
    h.calls = {"sess": [], "rate": [], "out": [], "status": []}
    h._BUDGET_TLS = types.SimpleNamespace()
    h._budget_est_tokens = lambda x: len(str(x))
    def _out(model):
        h.calls["out"].append(model)
        return out_est
    h._budget_est_out_tokens = _out
    def _limits():
        if limits_exc:
            raise limits_exc
        return (mu, mt)
    h._budget_limits = _limits
    def _rate(model):
        h.calls["rate"].append(model)
        return (in_rate, out_rate)
    h._budget_rate = _rate
    h._budget_state = lambda: state
    def _status(sid, extra):
        h.calls["status"].append((sid, extra))
        return {"sid": sid, "extra": extra}
    h._budget_status = _status
    def _sess(sid):
        h.calls["sess"].append(sid)
        if isinstance(sess, Exception):
            raise sess
        return sess
    h._session_cost_24h = _sess
    h._session_limit_usd = lambda: lim
    return h


MSG = [{"role": "user", "content": "x" * 10}]


def test_all_limits_disabled_returns_none_and_no_tls():
    h = make_h()
    assert budget_precheck(h, MSG) is None
    assert not hasattr(h._BUDGET_TLS, "precheck")
    assert h.calls["rate"] == []


def test_negative_limits_disabled():
    assert budget_precheck(make_h(mu=-1, mt=-5, lim=-2), MSG) is None


def test_limits_error_propagates():
    with pytest.raises(RuntimeError):
        budget_precheck(make_h(limits_exc=RuntimeError("x")), MSG)


def test_within_limits_none_but_records_tls():
    h = make_h(mu=10.0, state=(1.0, 50, 3))
    assert budget_precheck(h, MSG, model="m", max_out=1000) is None
    rec = h._BUDGET_TLS.precheck
    assert rec["prompt_tokens_est"] == 10
    assert rec["output_tokens_est"] == 1000
    assert rec["estimate_usd"] == round(10 / 1e6 * 1.0 + 1000 / 1e6 * 2.0, 8)
    assert rec["spent_usd"] == 1.0 and rec["tokens"] == 50 and rec["llm_calls"] == 3
    assert rec["max_cost_usd"] == 10.0 and rec["max_tokens"] == 0
    assert rec["session_max_cost_usd"] == 0.0
    assert rec["model"] == "m"
    assert rec["session_cost_usd"] == 0.0
    assert h.calls["out"] == []  # max_out given -> no estimate call


def test_prompt_includes_tool_calls_and_tools():
    h = make_h(mu=100.0)
    msgs = [{"content": "ab", "tool_calls": [1]}, "plain"]
    budget_precheck(h, msgs, tools=[{"a": 1}])
    expect = len("ab") + len(str([1])) + len("plain") + len(str([{"a": 1}]))
    assert h._BUDGET_TLS.precheck["prompt_tokens_est"] == expect


def test_empty_messages_and_none():
    h = make_h(mu=100.0)
    budget_precheck(h, None)
    assert h._BUDGET_TLS.precheck["prompt_tokens_est"] == 0


def test_messages_error_sets_prompt_one():
    h = make_h(mu=100.0)
    h._budget_est_tokens = lambda x: (_ for _ in ()).throw(ValueError("bad"))
    budget_precheck(h, MSG)
    assert h._BUDGET_TLS.precheck["prompt_tokens_est"] == 1


def test_tool_calls_estimate_error_swallowed():
    h = make_h(mu=100.0)
    def est(x):
        if isinstance(x, list):
            raise ValueError
        return 3
    h._budget_est_tokens = est
    budget_precheck(h, [{"content": "c", "tool_calls": [1]}])
    assert h._BUDGET_TLS.precheck["prompt_tokens_est"] == 3


def test_max_out_estimated_when_missing_and_error_fallback():
    h = make_h(mu=100.0, out_est=77)
    budget_precheck(h, MSG, model="mm")
    assert h._BUDGET_TLS.precheck["output_tokens_est"] == 77
    assert h.calls["out"] == ["mm"]
    h2 = make_h(mu=100.0)
    h2._budget_est_out_tokens = lambda m: (_ for _ in ()).throw(RuntimeError)
    budget_precheck(h2, MSG)
    assert h2._BUDGET_TLS.precheck["output_tokens_est"] == 4096
    h3 = make_h(mu=100.0)
    budget_precheck(h3, MSG, max_out="abc")
    assert h3._BUDGET_TLS.precheck["output_tokens_est"] == 4096


def test_model_none_becomes_empty_string():
    h = make_h(mu=100.0)
    budget_precheck(h, MSG)
    assert h._BUDGET_TLS.precheck["model"] == ""
    assert h.calls["rate"] == [None]


def test_cost_over_response_shape():
    h = make_h(mu=0.001, in_rate=0.0, out_rate=1000.0, state=(0.0005, 10, 2))
    r = budget_precheck(h, MSG, model="m", sid="S", max_out=10)
    est = round(10 / 1e6 * 1000.0, 8)
    assert r["ok"] is False and r["err"] == "budget_precheck"
    assert r["budget_precheck"] is True and r["budget"] == "cost"
    assert r["say"].startswith("Interrupted BEFORE LLM call: procjena ")
    assert r["say"].endswith("Nothing was spent.")
    assert "limit 0.001000" in r["say"]
    assert r["estimate_usd"] == est and r["spent_usd"] == 0.0005
    assert r["limit_usd"] == 0.001 and r["limit_tokens"] == 0
    assert r["session_limit_usd"] == 0.0 and r["session_cost_usd"] == 0.0
    assert r["prompt_tokens_est"] == 10 and r["output_tokens_est"] == 10
    assert r["budget_status"] == {"sid": "S", "extra": {"precheck": h._BUDGET_TLS.precheck}}
    assert h.calls["status"][0][0] == "S"


def test_cost_at_limit_not_over():
    # spent + est == limit exactly -> not over
    h = make_h(mu=1.0, in_rate=0.0, out_rate=0.0, state=(1.0, 0, 0))
    assert budget_precheck(h, MSG, max_out=5) is None


def test_tokens_over():
    h = make_h(mt=100, state=(0.0, 50, 0))
    r = budget_precheck(h, MSG, max_out=45)  # 50+10+45 = 105 > 100
    assert r["budget"] == "tokens"
    assert "procjena 10 + 45 tokena > limit 100" in r["say"]
    assert r["limit_tokens"] == 100 and r["limit_usd"] == 0.0


def test_tokens_exactly_at_limit_ok():
    h = make_h(mt=105, state=(0.0, 50, 0))
    assert budget_precheck(h, MSG, max_out=45) is None


def test_cost_takes_priority_over_tokens():
    h = make_h(mu=0.0000001, mt=1, in_rate=1.0, out_rate=1.0)
    assert budget_precheck(h, MSG, max_out=10)["budget"] == "cost"


def test_session_over_uses_sid_and_cost24h():
    h = make_h(lim=1.0, sess=0.9999999, in_rate=1.0, out_rate=1.0, state=(0.0, 0, 0))
    r = budget_precheck(h, MSG, sid="abc", max_out=10)
    assert r["budget"] == "session"
    assert "(24h)" in r["say"]
    assert r["session_cost_usd"] == round(0.9999999, 8)
    assert r["session_limit_usd"] == 1.0
    assert h.calls["sess"] == ["abc"]


def test_session_includes_spent():
    h = make_h(lim=1.0, sess=0.5, in_rate=0.0, out_rate=0.0, state=(0.6, 0, 0))
    assert budget_precheck(h, MSG, sid="s", max_out=1)["budget"] == "session"


def test_session_without_sid_not_queried():
    h = make_h(lim=1.0, sess=99.0)
    assert budget_precheck(h, MSG, max_out=1) is None
    assert h.calls["sess"] == []


def test_session_not_queried_when_limit_disabled():
    h = make_h(mu=100.0, sess=99.0)
    budget_precheck(h, MSG, sid="s")
    assert h.calls["sess"] == []


def test_session_cost_error_treated_as_zero():
    h = make_h(lim=1.0, sess=RuntimeError("db"))
    assert budget_precheck(h, MSG, sid="s", max_out=1) is None
    assert h._BUDGET_TLS.precheck["session_cost_usd"] == 0.0
    assert h.calls["sess"] == ["s"]


def test_tls_assignment_error_swallowed():
    h = make_h(mu=100.0)
    class Slots:
        __slots__ = ()
    h._BUDGET_TLS = Slots()
    assert budget_precheck(h, MSG) is None


def test_state_values_rounded_and_cast():
    h = make_h(mu=100.0, state=(1.123456789123, 7.9, 4.0))
    budget_precheck(h, MSG)
    rec = h._BUDGET_TLS.precheck
    assert rec["spent_usd"] == 1.12345679
    assert rec["tokens"] == 7 and rec["llm_calls"] == 4


def test_max_out_zero_falls_back_to_estimate():
    h = make_h(mu=100.0, out_est=33)
    budget_precheck(h, MSG, max_out=0)
    assert h._BUDGET_TLS.precheck["output_tokens_est"] == 33


def test_status_error_propagates():
    h = make_h(mt=1)
    h._budget_status = lambda sid, extra: (_ for _ in ()).throw(RuntimeError("s"))
    with pytest.raises(RuntimeError):
        budget_precheck(h, MSG, max_out=5)


def test_module_has_no_side_state():
    assert callable(gama_budget_precheck.budget_precheck)
    assert re.match(r"^[a-z_]+$", budget_precheck.__name__)


# ---- harness wrapper (loaded from source, no heavy harness import) ----

def _load_wrapper(core):
    src = open(os.path.join(ROOT, "gama_harness.py"), encoding="utf-8").read()
    m = re.search(r"^def _budget_precheck\(.*?(?=^\S)", src, re.S | re.M)
    assert m, "wrapper not found"
    assert "from gama_budget_precheck import budget_precheck as _budget_precheck_core" in src
    ns = {"sys": sys, "__name__": "fake_harness_mod", "_budget_precheck_core": core}
    fake = types.ModuleType("fake_harness_mod")
    sys.modules["fake_harness_mod"] = fake
    try:
        exec(m.group(0), ns)
    finally:
        pass
    return ns["_budget_precheck"], fake


def test_wrapper_defaults_forward_module_and_none():
    seen = []
    def core(h, messages, **kw):
        seen.append((h, messages, kw))
        return "R"
    w, fake = _load_wrapper(core)
    try:
        assert w(["m"]) == "R"
    finally:
        sys.modules.pop("fake_harness_mod", None)
    h, msgs, kw = seen[0]
    assert h is fake and msgs == ["m"]
    assert kw == {"tools": None, "model": None, "sid": None, "max_out": None}


def test_wrapper_keywords_forwarded():
    seen = []
    def core(h, messages, **kw):
        seen.append(kw)
        return None
    w, _ = _load_wrapper(core)
    try:
        assert w(["m"], tools=[1], model="mo", sid="s", max_out=9) is None
    finally:
        sys.modules.pop("fake_harness_mod", None)
    assert seen[0] == {"tools": [1], "model": "mo", "sid": "s", "max_out": 9}


def test_wrapper_end_to_end_with_real_core():
    h = make_h(mt=1)
    w, fake = _load_wrapper(budget_precheck)
    for k, v in vars(h).items():
        setattr(fake, k, v)
    try:
        r = w(MSG, model="m", sid="S", max_out=5)
    finally:
        sys.modules.pop("fake_harness_mod", None)
    assert r["budget_precheck"] is True and r["budget"] == "tokens"
