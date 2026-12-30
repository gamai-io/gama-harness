"""Offline characterization tests for gama_local_prompt and the gama_harness local-prompt wrappers."""
import json

import pytest

import gama_local_prompt as lp
import gama_harness as g


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv("GAMA_KEEP_SYSTEM_MESSAGES", raising=False)
    monkeypatch.delenv("GAMA_COLLAPSE_SYSTEM", raising=False)


def _local(monkeypatch, val=True):
    monkeypatch.setattr(g, "_provider_name_or_base_is_local", lambda base, name="", model="": val)


# ------------------------------------------------------- (1) collapse_system_messages
def test_collapse_non_list():
    assert lp.collapse_system_messages(g, "x") == ("x", False)
    assert lp.collapse_system_messages(g, None) == (None, False)


def test_collapse_keep_env_wins_even_forced(monkeypatch):
    _local(monkeypatch)
    monkeypatch.setenv("GAMA_KEEP_SYSTEM_MESSAGES", "1")
    monkeypatch.setenv("GAMA_COLLAPSE_SYSTEM", "1")
    msgs = [{"role": "system", "content": "a"}, {"role": "system", "content": "b"}]
    assert lp.collapse_system_messages(g, msgs) == (msgs, False)


def test_collapse_not_local_unchanged(monkeypatch):
    _local(monkeypatch, False)
    msgs = [{"role": "system", "content": "a"}, {"role": "system", "content": "b"}]
    out, ch = lp.collapse_system_messages(g, msgs)
    assert out is msgs and ch is False


def test_collapse_force_env(monkeypatch):
    _local(monkeypatch, False)
    monkeypatch.setenv("GAMA_COLLAPSE_SYSTEM", "yes")
    msgs = [{"role": "system", "content": "a"}, {"role": "system", "content": "b"}]
    out, ch = lp.collapse_system_messages(g, msgs)
    assert ch is True and out == [{"role": "system", "content": "a\n\nb"}]


def test_collapse_merge_and_order(monkeypatch):
    _local(monkeypatch)
    msgs = [{"role": "user", "content": "u"},
            {"role": "system", "content": "a"},
            {"role": "assistant", "content": "r"},
            {"role": "system", "content": {"k": "é"}}]
    out, ch = lp.collapse_system_messages(g, msgs)
    assert ch is True
    assert out[0] == {"role": "system", "content": "a\n\n" + json.dumps({"k": "é"}, ensure_ascii=False)}
    assert out[1:] == [msgs[0], msgs[2]]


def test_collapse_drops_empty_and_skips_non_dict(monkeypatch):
    _local(monkeypatch)
    msgs = ["junk", {"role": "system", "content": "  "}, {"role": "user", "content": "u"}]
    out, ch = lp.collapse_system_messages(g, msgs)
    assert ch is True and out == [{"role": "user", "content": "u"}]


def test_collapse_unchanged_returns_orig(monkeypatch):
    _local(monkeypatch)
    msgs = [{"role": "system", "content": "a"}, {"role": "user", "content": "u"}]
    out, ch = lp.collapse_system_messages(g, msgs)
    assert out is msgs and ch is False


def test_collapse_seam_receives_args(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "_provider_name_or_base_is_local",
                        lambda base, name="", model="": seen.append((base, name, model)) or False)
    lp.collapse_system_messages(g, [], base="B", name="N", model="M")
    assert seen == [("B", "N", "M")]


# ------------------------------------------------------- (2) local_slim_schema
def test_slim_schema_recursive():
    s = {"type": "object", "title": "T", "description": "d", "additionalProperties": False,
         "properties": {"a": {"type": "string", "description": "x", "default": "q", "examples": [1]},
                        "b": {"type": "array", "items": {"type": "object", "title": "z",
                                                         "properties": {"c": {"type": "integer", "description": "y"}}}},
                        "c": {"anyOf": [{"type": "string", "title": "t"}, {"type": "null"}]},
                        "d": {"oneOf": [{"type": "string", "default": 1}]},
                        "e": {"allOf": [{"type": "string", "description": "k"}]}},
         "required": ["a"]}
    assert g._local_slim_schema(s) == {
        "type": "object",
        "properties": {"a": {"type": "string"},
                       "b": {"type": "array", "items": {"type": "object", "properties": {"c": {"type": "integer"}}}},
                       "c": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                       "d": {"oneOf": [{"type": "string"}]},
                       "e": {"allOf": [{"type": "string"}]}},
        "required": ["a"]}


def test_slim_schema_lists_primitives():
    assert lp.local_slim_schema(g, [{"title": "x", "type": "s"}, 3]) == [{"type": "s"}, 3]
    assert lp.local_slim_schema(g, 5) == 5
    assert lp.local_slim_schema(g, "s") == "s"
    assert lp.local_slim_schema(g, None) is None


def test_slim_schema_enum_kept_and_non_dict_properties_passthrough():
    assert lp.local_slim_schema(g, {"enum": ["a"], "properties": "weird"}) == {"enum": ["a"], "properties": "weird"}


# ------------------------------------------------------- (3) local_tools_compact
def _tool(name, desc="d", params=None):
    f = {"name": name, "description": desc}
    if params is not None:
        f["parameters"] = params
    return {"type": "function", "function": f}


def test_compact_keeps_in_keep_order(monkeypatch):
    monkeypatch.setattr(g, "_LOCAL_TOOL_KEEP", ("b", "a"))
    tools = [_tool("a"), _tool("zzz"), _tool("b", "x" * 200, {"type": "object", "title": "T", "properties": {}})]
    out = g._local_tools_compact(tools)
    assert [t["function"]["name"] for t in out] == ["b", "a"]
    assert out[0]["function"]["description"] == "x" * 90
    assert out[0]["function"]["parameters"] == {"type": "object", "properties": {}}
    assert out[1]["function"]["parameters"] == {"type": "object", "properties": {}}
    assert out[0]["type"] == "function"


def test_compact_dedup_first_wins(monkeypatch):
    monkeypatch.setattr(g, "_LOCAL_TOOL_KEEP", ("a",))
    out = lp.local_tools_compact(g, [_tool("a", "first"), _tool("a", "second")])
    assert len(out) == 1 and out[0]["function"]["description"] == "first"


def test_compact_fallback_first_12_named(monkeypatch):
    monkeypatch.setattr(g, "_LOCAL_TOOL_KEEP", ("nope",))
    tools = [{"function": {}}, {}, None] + [_tool("t%d" % i) for i in range(20)]
    out = lp.local_tools_compact(g, tools)
    # first 12 entries sliced, unnamed skipped -> 9 named
    assert [t["function"]["name"] for t in out] == ["t%d" % i for i in range(9)]


def test_compact_fallback_all_unnamed_returns_input(monkeypatch):
    monkeypatch.setattr(g, "_LOCAL_TOOL_KEEP", ("nope",))
    tools = [{"function": {}}, {"function": {"name": ""}}]
    assert lp.local_tools_compact(g, tools) is tools


def test_compact_non_list_empty():
    assert lp.local_tools_compact(g, None) is None
    assert lp.local_tools_compact(g, "x") == "x"
    e = []
    assert lp.local_tools_compact(g, e) is e


def test_compact_seam_live_keep(monkeypatch):
    tools = [_tool("fs_read"), _tool("other")]
    assert [t["function"]["name"] for t in g._local_tools_compact(tools)] == ["fs_read"]
    monkeypatch.setattr(g, "_LOCAL_TOOL_KEEP", ("other",))
    assert [t["function"]["name"] for t in g._local_tools_compact(tools)] == ["other"]


# ------------------------------------------------------- (4) trim_messages_for_local
def test_trim_non_list_empty():
    assert lp.trim_messages_for_local(g, None) is None
    e = []
    assert lp.trim_messages_for_local(g, e) is e


def test_trim_only_system():
    out = lp.trim_messages_for_local(g, [{"role": "system", "content": "s" * 5000}], max_chars=3000)
    assert out == [{"role": "system", "content": "s" * 3000}]


def test_trim_only_system_floor_2000():
    out = lp.trim_messages_for_local(g, [{"role": "system", "content": "s" * 5000}], max_chars=10)
    assert out[0]["content"] == "s" * 2000


def test_trim_no_sys_no_rest_returns_original():
    msgs = ["junk"]
    assert lp.trim_messages_for_local(g, msgs) is msgs


def test_trim_system_55pct_min_2500():
    msgs = [{"role": "system", "content": "s" * 30000}, {"role": "user", "content": "hi"}]
    out = lp.trim_messages_for_local(g, msgs, max_chars=18000)
    assert len(out[0]["content"]) == int(18000 * 0.55)
    out = lp.trim_messages_for_local(g, msgs, max_chars=2000)
    assert len(out[0]["content"]) == 2500


def test_trim_large_middle_truncated():
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "u" * 50000}]
    out = lp.trim_messages_for_local(g, msgs, max_chars=18000)
    budget = 18000 - 1 - 100
    assert len(out[1]["content"]) == max(1200, budget // 2)
    assert len(msgs[1]["content"]) == 50000  # original not mutated


def test_trim_keeps_newest_within_budget():
    msgs = [{"role": "system", "content": "s"}] + [
        {"role": "user" if i % 2 == 0 else "assistant", "content": "%03d" % i + "x" * 997} for i in range(60)]
    out = lp.trim_messages_for_local(g, msgs, max_chars=6000)
    kept = out[1:]
    assert out[0]["role"] == "system"
    assert 0 < len(kept) < 60
    assert kept[-1] is msgs[-1]
    assert kept == msgs[-len(kept):]
    assert sum(len(json.dumps(m, ensure_ascii=False)) for m in kept) <= 6000


def test_trim_pops_leading_tool_and_skips_non_dict():
    msgs = [{"role": "system", "content": "s"}, "junk",
            {"role": "user", "content": "u"},
            {"role": "tool", "content": "t1"},
            {"role": "tool", "content": "t2"}]
    out = lp.trim_messages_for_local(g, msgs)
    assert out == [{"role": "system", "content": "s"}, {"role": "user", "content": "u"},
                   {"role": "tool", "content": "t1"}, {"role": "tool", "content": "t2"}]
    msgs2 = [{"role": "system", "content": "s"}, {"role": "tool", "content": "t"}, {"role": "user", "content": "u"}]
    assert lp.trim_messages_for_local(g, msgs2)[1:] == [{"role": "user", "content": "u"}]
    # only tool messages -> all popped -> only system remains
    msgs3 = [{"role": "system", "content": "s"}, {"role": "tool", "content": "t"}]
    assert lp.trim_messages_for_local(g, msgs3) == [{"role": "system", "content": "s"}]


def test_trim_non_str_system_json_dumped():
    msgs = [{"role": "system", "content": {"a": 1}}, {"role": "user", "content": "u"}]
    out = lp.trim_messages_for_local(g, msgs)
    assert out[0]["content"] == json.dumps({"a": 1}, ensure_ascii=False)


# ------------------------------------------------------- (5) wrappers
def test_wrapper_collapse_forwards_kwargs(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_collapse_system_messages_core",
                        lambda h, m, **kw: calls.append((h, m, kw)) or ("R", True))
    assert g._collapse_system_messages([1], base="b", name="n", model="m") == ("R", True)
    h, m, kw = calls[0]
    assert h is g and m == [1] and kw == {"base": "b", "name": "n", "model": "m"}


def test_wrapper_slim_forwards(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_local_slim_schema_core", lambda h, o, **kw: calls.append((h, o, kw)) or "R")
    assert g._local_slim_schema({"a": 1}, depth=3) == "R"
    assert calls == [(g, {"a": 1}, {"depth": 3})]


def test_wrapper_compact_forwards(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_local_tools_compact_core", lambda h, t: calls.append((h, t)) or "R")
    assert g._local_tools_compact([1]) == "R"
    assert calls == [(g, [1])]


def test_wrapper_trim_forwards(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_trim_messages_for_local_core", lambda h, m, **kw: calls.append((h, m, kw)) or "R")
    assert g._trim_messages_for_local([1], max_chars=777) == "R"
    assert g._trim_messages_for_local([2]) == "R"
    assert calls == [(g, [1], {"max_chars": 777}), (g, [2], {"max_chars": 18000})]


def test_wrapper_collapse_live_seam(monkeypatch):
    msgs = [{"role": "system", "content": "a"}, {"role": "system", "content": "b"}]
    _local(monkeypatch, False)
    assert g._collapse_system_messages(msgs, base="x") == (msgs, False)
    _local(monkeypatch, True)
    out, ch = g._collapse_system_messages(msgs, base="x")
    assert ch is True and out == [{"role": "system", "content": "a\n\nb"}]


def test_wrapper_slim_live_recursion(monkeypatch):
    # core recurses through the live harness wrapper
    calls = []
    orig = g._local_slim_schema

    def spy(o, depth=0):
        calls.append(depth)
        return orig(o, depth=depth)

    monkeypatch.setattr(g, "_local_slim_schema", spy)
    lp.local_slim_schema(g, {"properties": {"a": {"type": "string"}}})
    assert calls == [1]
