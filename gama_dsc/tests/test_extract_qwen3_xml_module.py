"""Offline characterization tests for gama_extract_qwen3_xml and its wrapper."""
import json
import re
import types

import pytest

import gama_extract_qwen3_xml as m
import gama_harness as g


def _ns(re_mod=None, json_mod=None):
    return types.SimpleNamespace(_re=re_mod or re, json=json_mod or json)


def _run(text, **kw):
    return m.extract_qwen3_xml(_ns(), text, **kw)


def _args(call):
    return json.loads(call["function"]["arguments"])


# ---- basic shapes -------------------------------------------------------

def test_single_call_shape():
    out = _run("<function=read><parameter=path>/tmp/a</parameter></function>")
    assert out == [{"id": "qx0", "type": "function",
                    "function": {"name": "read", "arguments": '{"path": "/tmp/a"}'}}]


def test_result_is_list_of_dicts_with_string_arguments():
    out = _run("<function=f><parameter=a>1</parameter></function>")
    assert isinstance(out, list) and isinstance(out[0], dict)
    assert set(out[0]) == {"id", "type", "function"}
    assert set(out[0]["function"]) == {"name", "arguments"}
    assert isinstance(out[0]["function"]["arguments"], str)


def test_no_params_gives_empty_object():
    out = _run("<function=ping></function>")
    assert out[0]["function"]["arguments"] == "{}"


def test_multiple_calls_ids_sequential():
    t = ("<function=a><parameter=x>1</parameter></function>"
         "<function=b><parameter=y>2</parameter></function>"
         "<function=c></function>")
    out = _run(t)
    assert [c["id"] for c in out] == ["qx0", "qx1", "qx2"]
    assert [c["function"]["name"] for c in out] == ["a", "b", "c"]


def test_tool_call_wrapper_tags_stripped():
    t = "<tool_call>\n<function=a><parameter=x>v</parameter></function>\n</tool_call>"
    out = _run(t)
    assert len(out) == 1 and _args(out[0]) == {"x": "v"}


def test_multiple_tool_call_blocks_case_insensitive():
    t = ("<TOOL_CALL><function=a></function></TOOL_CALL>"
         "<Tool_Call ><FUNCTION=b></FUNCTION></Tool_Call >")
    out = _run(t)
    assert [c["function"]["name"] for c in out] == ["a", "b"]


def test_surrounding_prose_ignored():
    t = "Sure thing.\n<function=a><parameter=x>1</parameter></function>\nDone."
    out = _run(t)
    assert len(out) == 1 and _args(out[0]) == {"x": 1}


def test_whitespace_in_tags():
    out = _run("<function = foo ><parameter = k >  val  </parameter></function>")
    assert out[0]["function"]["name"] == "foo"
    assert _args(out[0]) == {"k": "val"}


def test_name_charset():
    out = _run("<function=a.b-c_9></function>")
    assert out[0]["function"]["name"] == "a.b-c_9"


# ---- value coercion -----------------------------------------------------

@pytest.mark.parametrize("raw,expected", [
    ("42", 42), ("-7", -7), ("0", 0),
    ("3.14", 3.14), ("-0.5", -0.5),
    ("true", True), ("False", False), ("TRUE", True),
    ("hello", "hello"), ("1e5", "1e5"), ("1.", "1."), (".5", ".5"),
    ("+3", "+3"), ("12abc", "12abc"),
])
def test_scalar_coercion(raw, expected):
    out = _run("<function=f><parameter=v>%s</parameter></function>" % raw)
    val = _args(out[0])["v"]
    assert val == expected and type(val) is type(expected)


def test_json_object_and_array_parsed():
    t = ('<function=f><parameter=o>{"a": [1, 2], "b": null}</parameter>'
         '<parameter=l>[1, "x", true]</parameter></function>')
    assert _args(_run(t)[0]) == {"o": {"a": [1, 2], "b": None}, "l": [1, "x", True]}


def test_malformed_json_kept_as_string():
    out = _run("<function=f><parameter=o>{not json</parameter></function>")
    assert _args(out[0]) == {"o": "{not json"}


def test_empty_param_value():
    # v[:1] == "" and "" in "{[" is True -> json.loads fails -> stays ""
    out = _run("<function=f><parameter=k></parameter></function>")
    assert _args(out[0]) == {"k": ""}


def test_nested_function_like_text_in_param_value():
    t = '<function=f><parameter=code>{"x": "<b>hi</b>"}</parameter></function>'
    assert _args(_run(t)[0]) == {"code": {"x": "<b>hi</b>"}}


def test_multiline_value_stripped():
    t = "<function=f><parameter=s>\n  line1\nline2  \n</parameter></function>"
    assert _args(_run(t)[0]) == {"s": "line1\nline2"}


def test_duplicate_param_last_wins():
    t = "<function=f><parameter=a>1</parameter><parameter=a>2</parameter></function>"
    assert _args(_run(t)[0]) == {"a": 2}


# ---- partial / incomplete ----------------------------------------------

def test_missing_closing_function_tag():
    out = _run("<function=f><parameter=a>1</parameter>")
    assert _args(out[0]) == {"a": 1}


def test_missing_closing_parameter_tag_before_next_param():
    out = _run("<function=f><parameter=a>1<parameter=b>2</function>")
    assert _args(out[0]) == {"a": 1, "b": 2}


def test_missing_closing_parameter_before_function_end():
    out = _run("<function=f><parameter=a>xyz</function>")
    assert _args(out[0]) == {"a": "xyz"}


def test_truncated_at_end_of_text():
    out = _run("<function=f><parameter=a>partial")
    assert _args(out[0]) == {"a": "partial"}


def test_function_open_without_name_gt_returns_empty():
    assert _run("<function=") == []
    assert _run("<function") == []


def test_function_without_equals_returns_empty():
    assert _run("<function>x</function>") == []


def test_param_without_function_returns_empty():
    assert _run("<parameter=a>1</parameter>") == []


# ---- empty / None / non-str --------------------------------------------

@pytest.mark.parametrize("val", [None, "", 0, False, [], {}])
def test_falsy_inputs(val):
    assert _run(val) == []


def test_no_function_text():
    assert _run("just some text") == []


def test_non_str_coerced_via_str():
    class T:
        def __str__(self):
            return "<function=f><parameter=a>1</parameter></function>"
    out = _run(T())
    assert _args(out[0]) == {"a": 1}


def test_non_str_without_function():
    assert _run(12345) == []
    assert _run(["<x>"]) == []


def test_bytes_stringified_repr_has_no_function_match_semantics():
    # str(b"...") yields "b'...'" which still contains the markup
    out = _run(b"<function=f></function>")
    assert out and out[0]["function"]["name"] == "f"


def test_str_raising_returns_empty():
    class Bad:
        def __bool__(self):
            return True

        def __str__(self):
            raise RuntimeError("boom")
    assert _run(Bad()) == []


# ---- max_calls ----------------------------------------------------------

def _many(n):
    return "".join("<function=f%d></function>" % i for i in range(n))


def test_default_max_calls_is_three():
    out = _run(_many(6))
    assert [c["function"]["name"] for c in out] == ["f0", "f1", "f2"]


def test_custom_max_calls():
    assert len(_run(_many(6), max_calls=5)) == 5
    assert len(_run(_many(6), max_calls=1)) == 1
    assert len(_run(_many(2), max_calls=10)) == 2


@pytest.mark.parametrize("mc", [0, -1, -100])
def test_zero_or_negative_max_calls_still_returns_first(mc):
    # the limit is checked after appending, so at least one call is emitted
    out = _run(_many(4), max_calls=mc)
    assert [c["function"]["name"] for c in out] == ["f0"]


def test_max_calls_zero_with_no_calls():
    assert _run("nothing", max_calls=0) == []


def test_max_calls_bad_type_returns_empty():
    assert _run(_many(2), max_calls=None) == []  # int >= None raises -> []
    assert _run(_many(2), max_calls="x") == []


# ---- unicode / escapes --------------------------------------------------

def test_unicode_not_escaped_in_arguments():
    out = _run("<function=f><parameter=s>čćžšđ 日本語 😀</parameter></function>")
    raw = out[0]["function"]["arguments"]
    assert "čćžšđ 日本語 😀" in raw and "\\u" not in raw
    assert json.loads(raw) == {"s": "čćžšđ 日本語 😀"}


def test_quotes_and_backslashes_roundtrip():
    out = _run('<function=f><parameter=s>a "q" \\ b\\n</parameter></function>')
    assert _args(out[0]) == {"s": 'a "q" \\ b\\n'}


def test_html_entities_not_decoded():
    out = _run("<function=f><parameter=s>&lt;x&gt;</parameter></function>")
    assert _args(out[0]) == {"s": "&lt;x&gt;"}


def test_json_value_with_unicode_escape():
    out = _run('<function=f><parameter=o>{"k": "\\u010d"}</parameter></function>')
    assert _args(out[0]) == {"o": {"k": "č"}}


# ---- fake harness namespace --------------------------------------------

def test_uses_harness_re_and_json_proxies():
    calls = {"dumps": [], "loads": []}

    class J:
        @staticmethod
        def dumps(o, **kw):
            calls["dumps"].append((o, kw))
            return "DUMPED"

        @staticmethod
        def loads(s):
            calls["loads"].append(s)
            return "LOADED"

    out = m.extract_qwen3_xml(
        _ns(json_mod=J), "<function=f><parameter=o>{\"a\":1}</parameter></function>")
    assert out[0]["function"]["arguments"] == "DUMPED"
    assert calls["loads"] == ['{"a":1}']
    assert calls["dumps"] == [({"o": "LOADED"}, {"ensure_ascii": False})]


def test_re_proxy_failure_returns_empty():
    class BadRe:
        I = re.I
        S = re.S

        def sub(self, *a, **k):
            raise RuntimeError("x")

    assert m.extract_qwen3_xml(_ns(re_mod=BadRe()), "<function=f></function>") == []


def test_missing_harness_attrs_raise_attribute_error():
    with pytest.raises(AttributeError):
        m.extract_qwen3_xml(types.SimpleNamespace(), "<function=f></function>")


def test_json_loads_exception_is_swallowed():
    class J:
        dumps = staticmethod(json.dumps)

        @staticmethod
        def loads(s):
            raise ValueError("bad")

    out = m.extract_qwen3_xml(_ns(json_mod=J), "<function=f><parameter=o>[1]</parameter></function>")
    assert _args(out[0]) == {"o": "[1]"}


# ---- harness wrapper ----------------------------------------------------

def test_wrapper_default_max_calls_three(monkeypatch):
    seen = {}

    def fake(h, text, max_calls=None):
        seen.update(h=h, text=text, max_calls=max_calls)
        return ["R"]

    monkeypatch.setattr(g, "_extract_qwen3_xml_core", fake)
    assert g._extract_qwen3_xml("T") == ["R"]
    assert seen["text"] == "T" and seen["max_calls"] == 3
    assert seen["h"] is g.sys.modules[g.__name__]


def test_wrapper_keyword_forwarding(monkeypatch):
    seen = {}

    def fake(h, text, **kw):
        seen.update(kw)
        return []

    monkeypatch.setattr(g, "_extract_qwen3_xml_core", fake)
    g._extract_qwen3_xml("T", max_calls=7)
    assert seen == {"max_calls": 7}
    g._extract_qwen3_xml("T", 9)
    assert seen == {"max_calls": 9}


def test_wrapper_live_end_to_end():
    t = _many(5)
    out = g._extract_qwen3_xml(t)
    assert len(out) == 3
    assert len(g._extract_qwen3_xml(t, max_calls=4)) == 4
    assert g._extract_qwen3_xml(None) == []
    assert g._extract_qwen3_xml("<function=x><parameter=n>5</parameter></function>")[0][
        "function"]["arguments"] == '{"n": 5}'
