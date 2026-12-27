# -*- coding: utf-8 -*-
import copy

import gama_condenser as cd


def convo(n=6, size=1000):
    m = [{"role": "system", "content": "SYS"}, {"role": "user", "content": "first"}]
    for i in range(n):
        m.append({"role": "assistant", "content": "", "tool_calls": [{"id": "c%d" % i, "function": {"name": "t"}}]})
        m.append({"role": "tool", "tool_call_id": "c%d" % i, "content": ("out%d " % i) * size})
    m.append({"role": "user", "content": "last question"})
    m.append({"role": "assistant", "content": "answer"})
    return m


def pairs_ok(msgs):
    calls = {tc["id"] for m in msgs for tc in m.get("tool_calls") or []}
    res = {m["tool_call_id"] for m in msgs if m["role"] == "tool"}
    return calls == res


def test_short_unchanged():
    m = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "yo"}]
    new, info = cd.condense(m)
    assert new == m and new is not m and not info["compacted"]


def test_observation_masking_pairing_and_protection():
    m = convo()
    snap = copy.deepcopy(m)
    new, info = cd.condense(m, "observation_masking", max_chars=5000, keep_recent=4)
    assert m == snap and info["compacted"] and info["chars_after"] < info["chars_before"]
    assert len(new) == len(m) and pairs_ok(new)
    assert new[0] == m[0] and new[1] == m[1] and new[-4:] == m[-4:]
    assert new[3]["content"].startswith("[observation masked")
    assert new[3]["tool_call_id"] == "c0" and new[3]["role"] == "tool"
    assert cd.condense(m, max_chars=5000, keep_recent=4)[0] == new  # deterministic


def test_recent_n_drops_pairs_together():
    m = convo()
    snap = copy.deepcopy(m)
    for k in (3, 4, 5):  # k cuts through tool pairs at different points
        new, info = cd.condense(m, "recent_n", max_chars=5000, keep_recent=k)
        assert info["compacted"] and pairs_ok(new)
        assert new[0]["role"] == "system" and new[1]["content"] == "first"
        assert new[-k:] == m[-k:] and len(new) < len(m)
    assert m == snap


def test_llm_summary_called_and_bounded():
    m = convo()
    seen = []

    def summ(old):
        seen.append(old)
        return "S" * 10000

    new, info = cd.condense(m, "llm_summary", max_chars=5000, keep_recent=4, summarizer=summ)
    assert len(seen) == 1 and info["strategy"] == "llm_summary" and pairs_ok(new)
    marks = [x for x in new if str(x["content"]).startswith("[summary]")]
    assert len(marks) == 1 and len(marks[0]["content"]) <= cd.SUMMARY_MAX + 20
    assert new[0]["content"] == "SYS" and new[1]["content"] == "first" and new[-4:] == m[-4:]


def test_llm_summary_fallbacks():
    m = convo()
    new, info = cd.condense(m, "llm_summary", max_chars=5000, keep_recent=4)
    assert info["strategy"] == "observation_masking" and any("fell back" in n for n in info["notes"])
    assert info["compacted"]

    def boom(_):
        raise RuntimeError("x")

    _, info2 = cd.condense(m, "llm_summary", max_chars=5000, keep_recent=4, summarizer=boom)
    assert info2["strategy"] == "observation_masking" and info2["compacted"]


def test_unknown_strategy_falls_back():
    _, info = cd.condense(convo(), "nope", max_chars=5000, keep_recent=4)
    assert info["strategy"] == "observation_masking" and info["compacted"]


def test_prompt_prefix_guard_stability_and_change():
    import gama_prompt_prefix as pp
    msgs = [{"role": "system", "content": "stable system"}, {"role": "user", "content": "hi"}]
    g = pp.PrefixGuard(tools=[{"function": {"name": "fs_read"}}])
    r1 = g.observe(msgs)
    assert r1["first"] is True and r1["changed"] is False
    msgs.append({"role": "assistant", "content": "ok"})
    r2 = g.observe(msgs)
    assert r2["changed"] is False
    msgs[0] = {"role": "system", "content": "mutated system"}
    r3 = g.observe(msgs)
    assert r3["changed"] is True and g.changes == 1
    r4 = g.observe(msgs, tools=[{"function": {"name": "fs_write"}}])
    assert r4["changed"] is True and g.changes == 2
