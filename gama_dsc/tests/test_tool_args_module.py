"""Offline characterization tests for gama_tool_args and the harness wrappers."""
import re
import types

import pytest

import gama_tool_args as gta
import gama_harness as g

TYPE_MAP = {
    "string": str, "integer": int, "number": (int, float), "boolean": bool,
    "array": list, "object": dict, "null": type(None),
}


def _tool(name, params):
    return {"function": {"name": name, "parameters": params}}


SCHEMA = {
    "type": "object",
    "properties": {
        "path": {"type": "string"},
        "n": {"type": "integer"},
        "mode": {"type": "string", "enum": ["a", "b"]},
        "multi": {"type": ["string", "integer"]},
    },
    "required": ["path"],
}


def _ns(tools=None, aliases=None, **extra):
    tools = [] if tools is None else tools
    ns = types.SimpleNamespace(
        _TYPE_MAP=TYPE_MAP,
        _SCHEMA_ALIASES=aliases or {},
        all_tools=lambda: tools,
        _re=re,
    )
    ns._json_type = lambda v: gta.json_type(ns, v)
    ns._tool_args_schema = lambda n: gta.tool_args_schema(ns, n)
    ns._tool_args_validate_manual = lambda s, a: gta.tool_args_validate_manual(ns, s, a)
    ns._tool_args_validate = lambda n, a: gta.tool_args_validate(ns, n, a)
    for k, v in extra.items():
        setattr(ns, k, v)
    return ns


# ---- schema lookup
def test_schema_found_by_name():
    ns = _ns([_tool("x", {"properties": {"a": {}}}), _tool("t", SCHEMA)])
    assert gta.tool_args_schema(ns, "t") is SCHEMA


def test_schema_missing_name():
    assert gta.tool_args_schema(_ns([_tool("t", SCHEMA)]), "nope") is None


def test_schema_empty_or_bad_properties():
    for params in ({}, {"properties": {}}, {"properties": []}, None):
        assert gta.tool_args_schema(_ns([_tool("t", params)]), "t") is None


def test_schema_all_tools_raises():
    def boom():
        raise RuntimeError("x")
    ns = _ns()
    ns.all_tools = boom
    assert gta.tool_args_schema(ns, "t") is None


def test_schema_tool_without_function():
    assert gta.tool_args_schema(_ns([{}]), "t") is None


# ---- json_type
@pytest.mark.parametrize("v,exp", [
    (True, "boolean"), (1, "integer"), (1.5, "number"), ("s", "string"),
    ([], "array"), ({}, "object"), (None, "NoneType"), (b"x", "bytes"),
])
def test_json_type(v, exp):
    assert gta.json_type(_ns(), v) == exp


# ---- manual validation
def _man(schema, args):
    return gta.tool_args_validate_manual(_ns(), schema, args)


def test_manual_ok_returns_none():
    assert _man(SCHEMA, {"path": "p", "n": 1, "mode": "a"}) is None


def test_manual_required_missing():
    assert _man(SCHEMA, {}) == [{"path": "path", "message": "required property missing"}]
    assert _man(SCHEMA, None) == [{"path": "path", "message": "required property missing"}]


def test_manual_type_error():
    out = _man(SCHEMA, {"path": 5})
    assert out == [{"path": "path", "message": "integer is not of type string"}]


def test_manual_bool_not_integer_or_number():
    assert _man({"properties": {"n": {"type": "integer"}}}, {"n": True})[0]["path"] == "n"
    assert _man({"properties": {"n": {"type": "number"}}}, {"n": True}) is not None
    assert _man({"properties": {"n": {"type": "boolean"}}}, {"n": True}) is None


def test_manual_type_list():
    assert _man(SCHEMA, {"path": "p", "multi": 3}) is None
    out = _man(SCHEMA, {"path": "p", "multi": [1]})
    assert out[0]["path"] == "multi" and "array is not of type" in out[0]["message"]


def test_manual_enum():
    out = _man(SCHEMA, {"path": "p", "mode": "z"})
    assert out == [{"path": "mode", "message": "'z' is not one of ['a', 'b']"}]


def test_manual_none_value_and_nonprop_skipped():
    assert _man(SCHEMA, {"path": "p", "n": None, "extra": 1}) is None
    assert _man({"properties": {"a": "notdict"}}, {"a": 1}) is None


def test_manual_unknown_type_ignored():
    assert _man({"properties": {"a": {"type": "weird"}}}, {"a": 1}) is None


def test_manual_does_not_check_items_or_nested():
    # characterization: manual fallback is shallow
    s = {"properties": {"l": {"type": "array", "items": {"type": "integer"}},
                        "o": {"type": "object", "properties": {"x": {"type": "integer"}}}}}
    assert _man(s, {"l": ["a"], "o": {"x": "s"}}) is None


def test_manual_type_error_skips_enum():
    s = {"properties": {"a": {"type": "string", "enum": ["x"]}}}
    out = _man(s, {"a": 1})
    assert len(out) == 1 and "not of type" in out[0]["message"]


# ---- validate (jsonschema path + aliases)
def test_validate_unknown_tool_and_no_schema():
    assert gta.tool_args_validate(_ns([_tool("t", SCHEMA)]), "nope", {}) is None
    assert gta.tool_args_validate(_ns([_tool("t", {})]), "t", {}) is None


def test_validate_ok_and_errors():
    ns = _ns([_tool("t", SCHEMA)])
    assert gta.tool_args_validate(ns, "t", {"path": "p"}) is None
    out = gta.tool_args_validate(ns, "t", {"path": 1, "mode": "z"})
    paths = [o["path"] for o in out]
    assert paths == sorted(paths) == ["mode", "path"]


def test_validate_required_missing_path_from_message():
    ns = _ns([_tool("t", SCHEMA)])
    out = gta.tool_args_validate(ns, "t", {})
    assert out and out[0]["path"] == "path" and "required property" in out[0]["message"]


def test_validate_nested_and_items_paths():
    s = {"properties": {"l": {"type": "array", "items": {"type": "integer"}},
                        "o": {"type": "object", "properties": {"x": {"type": "integer"}}}}}
    ns = _ns([_tool("t", s)])
    out = gta.tool_args_validate(ns, "t", {"l": [1, "a"], "o": {"x": "s"}})
    assert {o["path"] for o in out} == {"l/1", "o/x"}


def test_validate_non_dict_args_treated_empty():
    ns = _ns([_tool("t", SCHEMA)])
    out = gta.tool_args_validate(ns, "t", "garbage")
    assert out[0]["path"] == "path"


def test_validate_alias_fill_satisfies_required():
    ns = _ns([_tool("t", SCHEMA)], aliases={"path": ("path", "file")})
    assert gta.tool_args_validate(ns, "t", {"file": "f"}) is None
    assert gta.tool_args_validate(ns, "t", {"path": "", "file": "f"}) is None
    assert gta.tool_args_validate(ns, "t", {"other": "f"}) is not None


def test_validate_message_truncated():
    s = {"properties": {"a": {"enum": ["x" * 1000]}}}
    out = gta.tool_args_validate(_ns([_tool("t", s)]), "t", {"a": "q"})
    assert len(out[0]["message"]) <= 300


def test_validate_falls_back_to_manual_without_jsonschema(monkeypatch):
    import builtins
    real = builtins.__import__

    def fake(name, *a, **k):
        if name == "jsonschema":
            raise ImportError
        return real(name, *a, **k)
    monkeypatch.setattr(builtins, "__import__", fake)
    ns = _ns([_tool("t", SCHEMA)])
    out = gta.tool_args_validate(ns, "t", {"path": 1})
    assert out == [{"path": "path", "message": "integer is not of type string"}]


# ---- gate
def _gate_ns(result):
    return types.SimpleNamespace(_tool_args_validate=lambda n, a: result)


BAD = [{"path": "p", "message": "m"}]


def test_gate_ok():
    assert gta.tool_args_gate(_gate_ns(None), "t", {}) == ("ok", None)
    assert gta.tool_args_gate(_gate_ns([]), "t", {}, {}) == ("ok", None)


def test_gate_fail_without_retry_state():
    assert gta.tool_args_gate(_gate_ns(BAD), "t", {}) == ("fail", BAD)
    assert gta.tool_args_gate(_gate_ns(BAD), "t", {}, "x") == ("fail", BAD)


def test_gate_retry_then_fail():
    st = {}
    h = _gate_ns(BAD)
    assert gta.tool_args_gate(h, "t", {}, st) == ("retry", BAD)
    assert st == {"t": 1}
    assert gta.tool_args_gate(h, "t", {}, st) == ("fail", BAD)
    assert gta.tool_args_gate(h, "u", {}, st) == ("retry", BAD)
    assert st == {"t": 1, "u": 1}


# ---- harness wrappers
def test_wrapper_json_type():
    assert g._json_type(True) == "boolean"
    assert g._json_type(2) == "integer"
    assert g._json_type([]) == "array"


def test_wrapper_delegation(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_tool_args_schema_core", lambda h, n: calls.append(("s", h, n)) or "S")
    monkeypatch.setattr(g, "_tool_args_validate_manual_core", lambda h, s, a: calls.append(("m", s, a)) or "M")
    monkeypatch.setattr(g, "_tool_args_validate_core", lambda h, n, a: calls.append(("v", n, a)) or "V")
    assert g._tool_args_schema("x") == "S"
    assert g._tool_args_validate_manual({"s": 1}, {"a": 1}) == "M"
    assert g._tool_args_validate("x", {"a": 1}) == "V"
    assert [c[0] for c in calls] == ["s", "m", "v"]
    assert calls[0][2] == "x" and calls[1][1:] == ({"s": 1}, {"a": 1})


def test_wrapper_gate_forwards_retry_state(monkeypatch):
    seen = {}

    def core(h, name, args, retry_state=None):
        seen.update(name=name, args=args, rs=retry_state)
        return ("ok", None)
    monkeypatch.setattr(g, "_tool_args_gate_core", core)
    st = {}
    assert g._tool_args_gate("t", {"a": 1}, st) == ("ok", None)
    assert seen["rs"] is st and seen["name"] == "t"
    g._tool_args_gate("t", {})
    assert seen["rs"] is None


def test_wrapper_gate_real_unknown_tool_ok():
    assert g._tool_args_gate("__no_such_tool__", {}, {}) == ("ok", None)
