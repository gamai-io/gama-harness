"""Offline characterization tests for gama_contract_guard.contract_guard and harness wrapper g._contract_guard."""
import json
import re
import types

import pytest

import gama_contract_guard as gcg
import gama_harness as g

CLI = {"cwd": "/w", "n": 3, "cmd": "python -m pkg", "mod": "pkg"}


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def time(self):
        return self.t


class Lock:
    def __init__(self):
        self.entered = 0
        self.held = False

    def __enter__(self):
        self.entered += 1
        self.held = True
        return self

    def __exit__(self, *a):
        self.held = False


def make_harness(cli=None, wr=None, plan_n=None, cli_check=(True, {}, ""), wc=None, found=None,
                 trim=None, wf_spec=False, wf_fb=(False, {}), pg=None, tries=None, clock=None, **over):
    logs = []
    calls = []
    clock = clock or Clock()

    def rec(name, ret):
        def fn(*a, **k):
            calls.append((name, a))
            if isinstance(ret, Exception):
                raise ret
            return ret
        return fn

    def default_trim(s, mx, pats):
        return " ".join(str(s).split()[:mx])

    ns = dict(
        _CONTRACT_LOCK=Lock(),
        _CONTRACT_TRIES={} if tries is None else tries,
        _cli_contract=rec("cli_contract", cli),
        _cli_contract_check=rec("cli_check", cli_check),
        _num_found=rec("num_found", found if found is not None else set()),
        _plan_guard_answer=rec("plan_guard", pg),
        _plan_n_wanted=rec("plan_n", plan_n),
        _re=re,
        _trim_words=trim or default_trim,
        _wc=wc or (lambda s: len(str(s).split())),
        _word_range_req=rec("wr", wr),
        _wordfreq_fallback=rec("wf_fb", wf_fb),
        _wordfreq_spec=rec("wf_spec", wf_spec),
        json=json,
        log=lambda *a: logs.append(a),
        time=clock,
    )
    ns.update(over)
    h = types.SimpleNamespace(**ns)
    h.logs, h.calls, h.clock = logs, calls, clock
    return h


def run(h, text="t", say="a b c", sid="s"):
    return gcg.contract_guard(h, text, say, sid, [], 0, [])


def test_no_contract_passthrough():
    h = make_harness()
    assert run(h) is None
    assert h._CONTRACT_TRIES == {}
    assert h.logs == []


def test_cli_ok_returns_none_no_tries():
    h = make_harness(cli=CLI, cli_check=(True, {}, "out"))
    assert run(h) is None
    assert h._CONTRACT_TRIES == {}


def test_cli_failure_nudge_first_try():
    h = make_harness(cli=CLI, cli_check=(False, {"err": "č"}, ""))
    r = run(h, sid="S1")
    assert r["nudge"] is True and r["kind"] == "cli"
    assert "`python -m pkg`" in r["hint"] and "/w" in r["hint"] and "č" in r["hint"] and "3 parova" in r["hint"]
    assert h._CONTRACT_TRIES["cli|S1|/w|3"] == (1, 1000.0)
    assert h._CONTRACT_LOCK.entered == 1 and h._CONTRACT_LOCK.held is False


def test_cli_hint_detail_truncated():
    h = make_harness(cli=CLI, cli_check=(False, {"e": "x" * 2000}, ""))
    r = run(h)
    assert len(r["hint"]) < 900


def test_cli_second_try_no_wordfreq_none():
    h = make_harness(cli=CLI, cli_check=(False, {}, ""), tries={"cli|s|/w|3": (1, 1000.0)})
    assert run(h) is None
    assert h._CONTRACT_TRIES["cli|s|/w|3"][0] == 2


def test_cli_second_try_wordfreq_fallback_ok():
    h = make_harness(cli=CLI, cli_check=(False, {}, ""), wf_spec=True, wf_fb=(True, {"a": 1}),
                     tries={"cli|s|/w|3": (1, 1000.0)})
    r = run(h)
    assert r == {"say": "Created package `pkg` in /w; command `python -m pkg` returns the requested JSON (verified).",
                 "kind": "cli"}
    assert any("wordfreq deterministic fallback ok=True" in l[0] for l in h.logs)


def test_cli_second_try_wordfreq_fallback_fail():
    h = make_harness(cli=CLI, cli_check=(False, {}, ""), wf_spec=True, wf_fb=(False, {"x": 1}),
                     tries={"cli|s|/w|3": (1, 1000.0)})
    assert run(h) is None
    assert any("ok=False" in l[0] for l in h.logs)


def test_cli_takes_priority_over_words():
    h = make_harness(cli=CLI, wr=(1, 2), cli_check=(True, {}, ""))
    assert run(h) is None
    assert h._CONTRACT_TRIES == {}


def test_words_in_range_none():
    h = make_harness(wr=(2, 5), say="a b c")
    assert run(h) is None
    assert h._CONTRACT_TRIES == {}


def test_words_boundaries_inclusive():
    assert run(make_harness(wr=(3, 3), say="a b c")) is None


def test_words_nudge_first():
    h = make_harness(wr=(10, 20), say="a b c")
    r = run(h, sid="X")
    assert r["nudge"] and r["kind"] == "words"
    assert "3 rijeci" in r["hint"] and "10-20" in r["hint"]
    assert h._CONTRACT_TRIES["wr|X|10-20"] == (1, 1000.0)


def test_words_retry_too_long_trims():
    h = make_harness(wr=(2, 3), say="a b c d e f", tries={"wr|s|2-3": (1, 1000.0)})
    assert run(h, say="a b c d e f") == {"say": "a b c", "kind": "words"}


def test_words_retry_trim_below_min_none():
    h = make_harness(wr=(5, 6), say="a b c d e f g h", trim=lambda s, mx, p: "a",
                     tries={"wr|s|5-6": (1, 1000.0)})
    assert run(h) is None


def test_words_retry_too_short_none():
    h = make_harness(wr=(10, 20), say="a b", tries={"wr|s|10-20": (1, 1000.0)})
    assert run(h) is None


def test_words_trim_patterns_include_explain_terms():
    seen = {}

    def trim(s, mx, pats):
        seen["pats"] = pats
        return "a b"
    h = make_harness(wr=(2, 2), say="a b c d", trim=trim, tries={"wr|s|2-2": (1, 1000.0)})
    run(h, text="Objasni: kriptografija, sifriranje; x.")
    assert "handshake" in seen["pats"] and "kriptografija" in seen["pats"] and "sifriranje" in seen["pats"]
    assert "x" not in seen["pats"]


def test_words_text_non_string_ok():
    h = make_harness(wr=(1, 1), say="a b", tries={"wr|s|1-1": (1, 1000.0)})
    assert run(h, text=12345) == {"say": "a", "kind": "words"}


def test_plan_ok_none():
    h = make_harness(plan_n=3, found={1, 2, 3})
    assert run(h) is None


def test_plan_missing_nudge():
    h = make_harness(plan_n=3, found={1, 3})
    r = run(h)
    assert r["nudge"] and r["kind"] == "plan"
    assert "3 numerisanih" in r["hint"] and "[2]" in r["hint"]
    assert h._CONTRACT_TRIES["plan|s|3"] == (1, 1000.0)


def test_plan_too_many_nudges_with_empty_miss():
    h = make_harness(plan_n=2, found={1, 2, 3})
    r = run(h)
    assert r["nudge"] and "[]" in r["hint"]


def test_plan_retry_deterministic_answer():
    h = make_harness(plan_n=3, found={1}, pg={"steps": 3, "say": "1.a 2.b 3.c"},
                     tries={"plan|s|3": (1, 1000.0)})
    assert run(h) == {"say": "1.a 2.b 3.c", "kind": "plan"}


def test_plan_retry_step_mismatch_or_none():
    h = make_harness(plan_n=3, found={1}, pg={"steps": 2, "say": "x"}, tries={"plan|s|3": (1, 1000.0)})
    assert run(h) is None
    h = make_harness(plan_n=3, found={1}, pg=None, tries={"plan|s|3": (1, 1000.0)})
    assert run(h) is None


def test_retry_counter_increments_and_limit():
    h = make_harness(wr=(10, 20), say="a b c")
    assert run(h)["nudge"]
    assert run(h) is None
    assert run(h) is None
    assert h._CONTRACT_TRIES["wr|s|10-20"][0] == 3


def test_retry_counter_resets_after_300s():
    h = make_harness(wr=(10, 20), say="a b c", tries={"wr|s|10-20": (5, 1000.0)})
    h.clock.t = 1301.0
    assert run(h)["nudge"] is True
    assert h._CONTRACT_TRIES["wr|s|10-20"] == (1, 1301.0)


def test_retry_counter_not_reset_at_300s_boundary():
    h = make_harness(wr=(10, 20), say="a b c", tries={"wr|s|10-20": (1, 1000.0)})
    h.clock.t = 1300.0
    assert run(h) is None
    assert h._CONTRACT_TRIES["wr|s|10-20"] == (2, 1300.0)


def test_keys_separate_by_sid():
    h = make_harness(wr=(10, 20), say="a")
    assert run(h, sid="a")["nudge"] and run(h, sid="b")["nudge"]
    assert set(h._CONTRACT_TRIES) == {"wr|a|10-20", "wr|b|10-20"}


def test_malformed_say_none_logged():
    h = make_harness(wr=(1, 2), wc=lambda s: len(s.split()))
    assert run(h, say=None) is None
    assert h.logs[-1][1] == "warn" and h.logs[-1][0].startswith("CONTRACT_GUARD greska:")


def test_helper_exception_logged_and_truncated():
    h = make_harness(cli=RuntimeError("x" * 500))
    assert run(h) is None
    assert len(h.logs[-1][0]) <= len("CONTRACT_GUARD greska: ") + 160
    assert h.logs[-1][1] == "warn"


def test_malformed_messages_traj_ignored():
    h = make_harness(wr=(10, 20), say="a")
    r = gcg.contract_guard(h, "t", "a", "s", object(), "step", None)
    assert r["nudge"] is True


def test_missing_dep_attribute_raises_outside_try():
    h = make_harness()
    del h._wc
    try:
        run(h)
    except AttributeError:
        return
    raise AssertionError("expected AttributeError")


def test_lock_entered_per_failure_and_released():
    h = make_harness(cli=CLI, cli_check=(False, {}, ""))
    run(h)
    run(h)
    assert h._CONTRACT_LOCK.entered == 2 and h._CONTRACT_LOCK.held is False


def test_live_dict_mutation_visible():
    d = {}
    h = make_harness(wr=(10, 20), say="a", tries=d)
    run(h)
    assert d


def test_wrapper_forwards_args(monkeypatch):
    if getattr(g._contract_guard, "__name__", "") != "_contract_guard":
        pytest.skip("external profile overrides _contract_guard")
    seen = {}

    def fake(harness, *a):
        seen["h"] = harness
        seen["a"] = a
        return {"say": "ok"}
    monkeypatch.setattr(g, "_contract_guard_core", fake)
    msgs, traj = [1], [2]
    assert g._contract_guard("t", "s", "sid", msgs, 4, traj) == {"say": "ok"}
    assert seen["h"] is g
    assert seen["a"] == ("t", "s", "sid", msgs, 4, traj)


def test_wrapper_real_core_no_contract(monkeypatch):
    if getattr(g._contract_guard, "__name__", "") != "_contract_guard":
        pytest.skip("external profile overrides _contract_guard")
    monkeypatch.setattr(g, "_cli_contract", lambda t: None)
    monkeypatch.setattr(g, "_word_range_req", lambda t: None)
    monkeypatch.setattr(g, "_plan_n_wanted", lambda t: None)
    assert g._contract_guard("hello", "x", "s", [], 0, []) is None


def test_wrapper_real_core_words_nudge(monkeypatch):
    if getattr(g._contract_guard, "__name__", "") != "_contract_guard":
        pytest.skip("external profile overrides _contract_guard")
    monkeypatch.setattr(g, "_cli_contract", lambda t: None)
    monkeypatch.setattr(g, "_word_range_req", lambda t: (10, 20))
    monkeypatch.setattr(g, "_plan_n_wanted", lambda t: None)
    monkeypatch.setattr(g, "_CONTRACT_TRIES", {})
    r = g._contract_guard("t", "a b", "s", [], 0, [])
    assert r["nudge"] and r["kind"] == "words"
    assert g._CONTRACT_TRIES["wr|s|10-20"][0] == 1
