"""Offline characterization tests for gama_cache_prefix_reorder.cache_prefix_reorder and its wrapper."""

import copy
import types

import gama_cache_prefix_reorder as m
import gama_harness as g


def _h():
    return types.SimpleNamespace()


def _msg(role, content=""):
    return {"role": role, "content": content}


def test_non_list_inputs_returned_unchanged():
    for v in (None, "abc", 5, {"role": "user"}, ("a", "b", "c", "d")):
        assert m.cache_prefix_reorder(_h(), v) is v


def test_empty_and_short_lists_return_same_object():
    for n in range(4):
        msgs = [_msg("user", str(i)) for i in range(n)]
        assert m.cache_prefix_reorder(_h(), msgs) is msgs


def test_no_user_message_returns_same_object():
    msgs = [_msg("system"), _msg("system"), _msg("assistant"), _msg("system")]
    assert m.cache_prefix_reorder(_h(), msgs) is m.cache_prefix_reorder(_h(), msgs)
    assert m.cache_prefix_reorder(_h(), msgs) is msgs


def test_last_user_at_index_one_or_zero_unchanged():
    msgs = [_msg("system"), _msg("user"), _msg("system"), _msg("assistant")]
    assert m.cache_prefix_reorder(_h(), msgs) is msgs
    msgs = [_msg("user"), _msg("system"), _msg("system"), _msg("assistant")]
    assert m.cache_prefix_reorder(_h(), msgs) is msgs


def test_no_dynamic_system_blocks_returns_same_object():
    msgs = [_msg("system"), _msg("user"), _msg("assistant"), _msg("user")]
    assert m.cache_prefix_reorder(_h(), msgs) is msgs


def test_moves_dynamic_system_before_last_user():
    s0, u1, s1, a1, u2 = (_msg("system", "s0"), _msg("user", "u1"), _msg("system", "s1"),
                          _msg("assistant", "a1"), _msg("user", "u2"))
    msgs = [s0, u1, s1, a1, u2]
    out = m.cache_prefix_reorder(_h(), msgs)
    assert out == [s0, u1, a1, s1, u2]
    assert isinstance(out, list) and out is not msgs


def test_multiple_dynamic_blocks_keep_stable_relative_order():
    s0 = _msg("system", "s0")
    d1, d2, d3 = _msg("system", "d1"), _msg("system", "d2"), _msg("system", "d3")
    u1, a1, u2 = _msg("user", "u1"), _msg("assistant", "a1"), _msg("user", "u2")
    out = m.cache_prefix_reorder(_h(), [s0, d1, u1, d2, a1, d3, u2])
    assert [x["content"] for x in out] == ["s0", "u1", "a1", "d1", "d2", "d3", "u2"]


def test_system_after_last_user_stays_in_place():
    s0, d1, u1, a1, tail = (_msg("system", "s0"), _msg("system", "d1"), _msg("user", "u1"),
                            _msg("assistant", "a1"), _msg("system", "tail"))
    out = m.cache_prefix_reorder(_h(), [s0, d1, u1, a1, tail])
    assert [x["content"] for x in out] == ["s0", "d1", "u1", "a1", "tail"] or \
        [x["content"] for x in out] == ["s0", "d1", "u1", "a1", "tail"]


def test_system_index_zero_never_moved():
    msgs = [_msg("system", "s0"), _msg("system", "d"), _msg("assistant"), _msg("user", "u")]
    out = m.cache_prefix_reorder(_h(), msgs)
    assert out[0]["content"] == "s0"
    assert out[-1]["content"] == "u"
    assert out[-2]["content"] == "d"


def test_non_dict_items_kept_and_not_treated_as_system_or_user():
    msgs = ["raw", _msg("user", "u1"), None, _msg("system", "d"), 42, _msg("user", "u2")]
    out = m.cache_prefix_reorder(_h(), msgs)
    assert out == ["raw", _msg("user", "u1"), None, 42, _msg("system", "d"), _msg("user", "u2")]


def test_only_non_dict_items_unchanged():
    msgs = ["a", "b", "c", "d", "e"]
    assert m.cache_prefix_reorder(_h(), msgs) is msgs


def test_role_variants_none_missing_nonstring_and_case():
    # None / missing role -> "" ; "System"/"USER" are case-sensitive and not matched.
    msgs = [_msg("system"), {"role": None}, {"content": "x"}, _msg("System"), _msg("USER")]
    assert m.cache_prefix_reorder(_h(), msgs) is msgs
    # non-string role is str()-ed: 1 != "user"
    msgs = [_msg("system"), {"role": 1}, _msg("system", "d"), _msg("user", "u")]
    out = m.cache_prefix_reorder(_h(), msgs)
    assert [x.get("content") for x in out] == [None, "d", "u"][:0] or out[-1]["content"] == "u"
    assert out[-2]["content"] == "d"


def test_content_variants_do_not_matter():
    for c in (None, "", "ünï 🎉 日本語", ["part"], {"k": 1}, 0):
        s0, d, a, u = _msg("system", "s0"), _msg("system", c), _msg("assistant", c), _msg("user", c)
        out = m.cache_prefix_reorder(_h(), [s0, a, d, u])
        assert out == [s0, a, d, u]
        out = m.cache_prefix_reorder(_h(), [s0, d, a, u])
        assert out == [s0, a, d, u]


def test_unicode_content_preserved_and_ordered():
    msgs = [_msg("system", "é"), _msg("system", "日本"), _msg("assistant", "🎉"), _msg("user", "ñ")]
    out = m.cache_prefix_reorder(_h(), msgs)
    assert [x["content"] for x in out] == ["é", "🎉", "日本", "ñ"]


def test_extra_keys_preserved_and_same_dict_objects_reused():
    d = {"role": "system", "content": "d", "cache_control": {"type": "ephemeral"}, "name": "x"}
    s0, u1, a, u2 = _msg("system"), _msg("user", "1"), _msg("assistant"), _msg("user", "2")
    out = m.cache_prefix_reorder(_h(), [s0, d, u1, a, u2])
    assert any(x is d for x in out)
    assert d == {"role": "system", "content": "d", "cache_control": {"type": "ephemeral"}, "name": "x"}


def test_input_list_not_mutated_when_reordered():
    msgs = [_msg("system", "s0"), _msg("system", "d"), _msg("user", "u1"), _msg("assistant"), _msg("user", "u2")]
    before = copy.deepcopy(msgs)
    ids = [id(x) for x in msgs]
    out = m.cache_prefix_reorder(_h(), msgs)
    assert out is not msgs
    assert msgs == before
    assert [id(x) for x in msgs] == ids


def test_idempotent():
    msgs = [_msg("system", "s0"), _msg("system", "d1"), _msg("user", "u1"),
            _msg("system", "d2"), _msg("assistant", "a"), _msg("user", "u2")]
    once = m.cache_prefix_reorder(_h(), msgs)
    twice = m.cache_prefix_reorder(_h(), once)
    assert twice == once
    assert twice is not once  # fresh list each call, same stable order


def test_dynamic_blocks_inserted_directly_before_last_user_when_trailing_assistant():
    msgs = [_msg("system", "s0"), _msg("user", "u1"), _msg("system", "d"),
            _msg("user", "u2"), _msg("assistant", "a")]
    out = m.cache_prefix_reorder(_h(), msgs)
    assert [x["content"] for x in out] == ["s0", "u1", "d", "u2", "a"]


def test_tool_role_messages_untouched():
    msgs = [_msg("system", "s0"), _msg("user", "u1"), {"role": "tool", "content": "t"},
            _msg("system", "d"), _msg("user", "u2")]
    out = m.cache_prefix_reorder(_h(), msgs)
    assert [x["content"] for x in out] == ["s0", "u1", "t", "d", "u2"]


def test_exception_in_processing_returns_original_messages():
    class Boom(dict):
        def get(self, *a, **k):
            raise RuntimeError("boom")

    msgs = [_msg("system"), _msg("system"), _msg("assistant"), Boom(role="user")]
    assert m.cache_prefix_reorder(_h(), msgs) is msgs


def test_harness_arg_is_unused():
    msgs = [_msg("system", "s0"), _msg("system", "d"), _msg("user", "u1"), _msg("user", "u2")]
    assert m.cache_prefix_reorder(None, msgs) == m.cache_prefix_reorder(_h(), msgs)
    assert m.cache_prefix_reorder(object(), msgs) == m.cache_prefix_reorder(_h(), msgs)


def test_wrapper_forwards_harness_module_and_messages(monkeypatch):
    seen = {}

    def fake(harness, messages):
        seen["h"], seen["m"] = harness, messages
        return "sentinel"

    monkeypatch.setattr(g, "_cache_prefix_reorder_core", fake)
    msgs = [_msg("user")]
    assert g._cache_prefix_reorder(msgs) == "sentinel"
    assert seen["m"] is msgs
    assert seen["h"] is g.sys.modules[g.__name__]


def test_wrapper_matches_core_result():
    msgs = [_msg("system", "s0"), _msg("system", "d"), _msg("user", "u1"),
            _msg("assistant"), _msg("user", "u2")]
    assert g._cache_prefix_reorder(msgs) == m.cache_prefix_reorder(_h(), msgs)
    short = [_msg("user")]
    assert g._cache_prefix_reorder(short) is short
