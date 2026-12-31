"""Offline characterization tests for gama_extract_text_toolcalls and its harness wrapper."""
import json
import re
import types

import pytest

import gama_extract_text_toolcalls as mod
import gama_harness as g


def _ns(*, dsml=None, iterator=None, normalizer=None):
    calls = {"dsml": [], "iter": [], "normalize": []}

    def extract_dsml(content):
        calls["dsml"].append(content)
        return [] if dsml is None else dsml

    def iter_json_objs(content):
        calls["iter"].append(content)
        return [] if iterator is None else iterator

    def normalize_toolcall(content, allow_bare=False):
        calls["normalize"].append((content, allow_bare))
        if normalizer is None:
            return str(content)
        return normalizer(content, allow_bare)

    return types.SimpleNamespace(
        _extract_dsml_toolcalls=extract_dsml,
        _iter_json_objs=iter_json_objs,
        _normalize_toolcall=normalize_toolcall,
        _re=re,
        json=json,
        calls=calls,
    )


def test_falsy_content_returns_empty_after_dsml_probe():
    for content in (None, "", [], {}, 0):
        ns = _ns()
        assert mod.extract_text_toolcalls(ns, content) == []
        assert ns.calls["dsml"] == [content]
        assert ns.calls["normalize"] == []
        assert ns.calls["iter"] == []


def test_plain_string_list_dict_and_unicode_content_are_safe():
    for content in ("ordinary text", ["ordinary text"], {"body": "ordinary text"}, "žđ日本語"):
        ns = _ns()
        assert mod.extract_text_toolcalls(ns, content) == []
        assert ns.calls["normalize"] == [(content, False)]


def test_dsml_toolcalls_have_first_priority_and_preserve_shape():
    dsml = [{"id": "dsml0", "type": "function", "function": {"name": "lookup", "arguments": "{}"}}]
    ns = _ns(dsml=dsml, normalizer=lambda *_: "not reached")
    assert mod.extract_text_toolcalls(ns, "<|DSML|invoke name='lookup'>") is dsml
    assert ns.calls["normalize"] == []
    assert ns.calls["iter"] == []


def test_calculator_text_call_precedes_normalization_and_keeps_unicode_json():
    ns = _ns(normalizer=lambda *_: "not reached")
    got = mod.extract_text_toolcalls(ns, "Izračunaj zbroj( 2 + ž )")
    assert got == [{
        "id": "call_calc_text",
        "type": "function",
        "function": {"name": "zbroj", "arguments": '{"expr": "2 + ž"}'},
    }]
    assert ns.calls["normalize"] == []


def test_normalized_xml_toolcalls_use_txt_ids_and_parameter_order():
    normalized = (
        '<tool_call><function=search><parameter=query>žđ</parameter>'
        '<parameter=limit>2</parameter></function></tool_call>'
        '<tool_call><function=save><parameter=path>/tmp/x</parameter></function></tool_call>'
    )
    ns = _ns(normalizer=lambda content, allow_bare: normalized)
    assert mod.extract_text_toolcalls(ns, "raw") == [
        {"id": "txt0", "type": "function", "function": {
            "name": "search", "arguments": '{"query": "žđ", "limit": "2"}'}},
        {"id": "txt1", "type": "function", "function": {
            "name": "save", "arguments": '{"path": "/tmp/x"}'}},
    ]
    assert ns.calls["normalize"] == [("raw", False)]


def test_normalizer_failure_falls_through_to_json_only_when_gated():
    ns = _ns(normalizer=lambda content, allow_bare: content, iterator=["not json"])
    assert mod.extract_text_toolcalls(ns, "name appears here") == []
    assert ns.calls["iter"] == ["name appears here"]

    ns = _ns(normalizer=lambda content, allow_bare: content, iterator=["not json"])
    assert mod.extract_text_toolcalls(ns, "ordinary text") == []
    assert ns.calls["iter"] == []


def test_normalizer_none_and_exception_propagate():
    with pytest.raises(TypeError):
        mod.extract_text_toolcalls(_ns(normalizer=lambda *_: None), "text")

    def fail(*args):
        raise RuntimeError("normalizer failed")

    with pytest.raises(RuntimeError, match="normalizer failed"):
        mod.extract_text_toolcalls(_ns(normalizer=fail), "text")


def test_embedded_json_in_fence_and_array_preserves_order_duplicates_and_filters():
    content = "before ```json [{\"name\":\"a\"}, {\"tool\":\"b\"}] ``` after"
    chunks = [
        '{"name":"first","args":{"x":1}}',
        '{"name":"first","arguments":"{\\"y\\":2}"}',
        '{"tool":"second","parameters":{"u":"ž"}}',
        '{"function":{"name":"third"},"args":[1,2]}',
        '{"name":7,"args":{"ignored":true}}',
        "not json",
        "[1, 2]",
    ]
    ns = _ns(iterator=chunks)
    assert mod.extract_text_toolcalls(ns, content) == [
        {"id": "txt0", "type": "function", "function": {
            "name": "first", "arguments": '{"x": 1}'}},
        {"id": "txt1", "type": "function", "function": {
            "name": "first", "arguments": '{"y": 2}'}},
        {"id": "txt2", "type": "function", "function": {
            "name": "second", "arguments": '{"u": "ž"}'}},
        {"id": "txt3", "type": "function", "function": {
            "name": "third", "arguments": "{}"}},
    ]
    assert ns.calls["iter"] == [content]


def test_dict_content_with_name_uses_iterator_and_result_shapes_are_normalized():
    content = {"name": "container", "args": {"not": "used"}}
    ns = _ns(iterator=['{"name":"inside","args":{"ok":true}}'])
    assert mod.extract_text_toolcalls(ns, content) == [{
        "id": "txt0", "type": "function",
        "function": {"name": "inside", "arguments": '{"ok": true}'},
    }]
    assert ns.calls["iter"] == [content]


def test_harness_wrapper_forwards_harness_namespace_and_content(monkeypatch):
    seen = []

    def fake(harness, content):
        seen.append((harness, content))
        return [{"id": "forwarded"}]

    monkeypatch.setattr(g, "_extract_text_toolcalls_core", fake)
    assert g._extract_text_toolcalls("payload") == [{"id": "forwarded"}]
    assert seen == [(g, "payload")]
