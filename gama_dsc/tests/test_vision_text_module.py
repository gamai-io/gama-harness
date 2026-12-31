"""Offline characterization tests for gama_vision_text.vision_text
and the harness wrapper g._vision_text."""
import json
import types

import pytest

import gama_vision_text as gvt
import gama_harness as g

H = types.SimpleNamespace()


def vt(j):
    return gvt.vision_text(H, j)


@pytest.mark.parametrize("j", [None, "text", 5, [], [{"content": "x"}], 1.5, True])
def test_non_dict_returns_empty(j):
    assert vt(j) == ""


def test_empty_dict():
    assert vt({}) == ""


def test_choices_message_content_str_stripped():
    assert vt({"choices": [{"message": {"content": "  hi  \n"}}]}) == "hi"


def test_choices_message_content_parts():
    j = {"choices": [{"message": {"content": [
        "a", {"text": "b"}, {"content": "c"}, {"type": "image"}, 7, None, {"text": ""}]}}]}
    assert vt(j) == "a\nb\nc"


def test_choices_text_fallback():
    assert vt({"choices": [{"text": " legacy "}]}) == "legacy"


def test_choices_message_preferred_over_text():
    j = {"choices": [{"message": {"content": "M"}, "text": "T"}]}
    assert vt(j) == "M"


def test_blank_message_falls_to_text():
    j = {"choices": [{"message": {"content": "   "}, "text": "T"}]}
    assert vt(j) == "T"


def test_empty_parts_list_falls_through():
    j = {"choices": [{"message": {"content": [{"type": "x"}, ""]}}], "text": "top"}
    assert vt(j) == "top"


@pytest.mark.parametrize("key", ["content", "description", "text", "answer"])
def test_top_level_keys(key):
    assert vt({key: " v "}) == "v"


def test_top_level_priority_order():
    j = {"answer": "5", "text": "4", "description": "3", "content": "2",
         "message": {"content": "1"}}
    assert vt(j) == "1"
    del j["message"]
    assert vt(j) == "2"
    del j["content"]
    assert vt(j) == "3"
    del j["description"]
    assert vt(j) == "4"
    del j["text"]
    assert vt(j) == "5"


def test_top_level_content_list():
    assert vt({"content": [{"text": "x"}, "y"]}) == "x\ny"


def test_part_dict_text_precedence_over_content():
    assert vt({"content": [{"text": "T", "content": "C"}]}) == "T"


def test_part_non_str_text_stringified():
    assert vt({"content": [{"text": 12}]}) == "12"


@pytest.mark.parametrize("ch", [None, "x", {}, [], [None], ["s"], [5]])
def test_invalid_choices(ch):
    assert vt({"choices": ch}) == ""
    assert vt({"choices": ch, "text": "ok"}) == "ok"


def test_invalid_message_types():
    assert vt({"choices": [{"message": "str", "text": "t"}]}) == "t"
    assert vt({"message": ["x"], "content": "c"}) == "c"
    assert vt({"message": None}) == ""


def test_non_str_non_list_values_ignored():
    assert vt({"content": 5, "text": {"a": 1}, "answer": None}) == ""
    assert vt({"content": {"text": "x"}}) == ""


def test_unicode():
    assert vt({"content": "  zażółć \U0001F642 "}) == "zażółć \U0001F642"
    assert vt({"content": [{"text": "日本"}, "ñ"]}) == "日本\nñ"


def test_json_roundtrip_data():
    j = json.loads('{"choices":[{"message":{"content":[{"type":"text","text":"ol\\u00e1"}]}}]}')
    assert vt(j) == "olá"


def test_exception_swallowed():
    class Boom(dict):
        def get(self, *a, **k):
            raise RuntimeError("x")
    assert vt(Boom()) == ""


def test_harness_arg_unused():
    assert gvt.vision_text(None, {"text": "a"}) == "a"


def test_wrapper_forwards(monkeypatch):
    seen = {}

    def fake(h, j):
        seen["h"], seen["j"] = h, j
        return "R"
    monkeypatch.setattr(g, "_vision_text_core", fake)
    arg = {"a": 1}
    assert g._vision_text(arg) == "R"
    assert seen["j"] is arg
    assert seen["h"] is g


def test_wrapper_real():
    assert g._vision_text({"choices": [{"message": {"content": " z "}}]}) == "z"
    assert g._vision_text(None) == ""
