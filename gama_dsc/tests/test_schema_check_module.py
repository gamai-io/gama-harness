"""Offline characterization tests for gama_schema_check.schema_check
and the harness wrapper g._schema_check."""
import json as _json
import types

import pytest

import gama_schema_check as gsc
import gama_harness as g


ALIASES = {"path": ("path", "file", "filepath"), "content": ("content", "text")}


class _Env:
    def __init__(self, env):
        self.environ = env


def make_h(schema=None, env=None, aliases=None, seen=None):
    def _sp(name):
        if seen is not None:
            seen.append(name)
        return schema

    return types.SimpleNamespace(
        _SCHEMA_ALIASES=ALIASES if aliases is None else aliases,
        _schema_params=_sp,
        json=_json,
        os=_Env(env if env is not None else {}),
    )


def sch(required=None, **props):
    d = {"type": "object", "properties": {k: {"type": v} for k, v in props.items()}}
    if required is not None:
        d["required"] = required
    return d


@pytest.mark.parametrize("v", ["0", "false", "off", "no", " FALSE ", "No", "OFF"])
def test_env_disable_values(v):
    h = make_h(sch(["a"], a="string"), env={"GAMA_SCHEMA_ARGS": v})
    assert gsc.schema_check(h, "t", {}) is None


@pytest.mark.parametrize("v", ["1", "", "yes", "on", "true"])
def test_env_other_values_enable(v):
    h = make_h(sch(["a"], a="string"), env={"GAMA_SCHEMA_ARGS": v})
    assert gsc.schema_check(h, "t", {})["gate"] == "args_schema"


def test_env_default_enabled():
    assert gsc.schema_check(make_h(sch(["a"])), "t", {})["missing"] == ["a"]


@pytest.mark.parametrize("s", [None, {}, [], "str", 0])
def test_missing_or_bad_schema_none(s):
    assert gsc.schema_check(make_h(s), "t", {"a": 1}) is None


def test_schema_params_called_with_name():
    seen = []
    gsc.schema_check(make_h(None, seen=seen), "mytool", {})
    assert seen == ["mytool"]


def test_required_missing_error_shape():
    r = gsc.schema_check(make_h(sch(["a", "b"], a="string")), "tool", {"a": "x"})
    assert set(r) == {"ok", "gate", "tool", "err", "missing"}
    assert r["ok"] is False and r["gate"] == "args_schema" and r["tool"] == "tool"
    assert r["missing"] == ["b"]
    assert r["err"].startswith("Missing required arguments: b. Schema: ")
    assert '"required": ["a", "b"]' in r["err"]


def test_missing_truncated_to_four_and_schema_400():
    req = ["r%d" % i for i in range(6)]
    p = sch(req)
    p["description"] = "x" * 1000
    r = gsc.schema_check(make_h(p), "t", {})
    assert r["missing"] == req[:4]
    assert "r0, r1, r2, r3." in r["err"]
    assert len(r["err"].split("Schema: ", 1)[1]) == 400


@pytest.mark.parametrize("val", [None, ""])
def test_empty_values_count_as_missing(val):
    r = gsc.schema_check(make_h(sch(["a"])), "t", {"a": val})
    assert r["missing"] == ["a"]


@pytest.mark.parametrize("val", [0, False, [], {}])
def test_falsy_nonempty_values_present(val):
    assert gsc.schema_check(make_h(sch(["a"])), "t", {"a": val}) is None


def test_alias_satisfies_and_copies_into_args():
    a = {"file": "/x"}
    assert gsc.schema_check(make_h(sch(["path"])), "t", a) is None
    assert a["path"] == "/x" and a["file"] == "/x"


def test_alias_first_nonempty_wins():
    a = {"path": "", "file": None, "filepath": "/z"}
    assert gsc.schema_check(make_h(sch(["path"])), "t", a) is None
    # direct key already present -> not overwritten, alias value satisfies requirement
    assert a["path"] == "" and a["filepath"] == "/z"


def test_alias_direct_key_not_overwritten():
    a = {"path": "/p", "file": "/f"}
    gsc.schema_check(make_h(sch(["path"])), "t", a)
    assert a["path"] == "/p"


def test_no_alias_entry_uses_key_itself():
    r = gsc.schema_check(make_h(sch(["zzz"]), aliases={}), "t", {"path": "x"})
    assert r["missing"] == ["zzz"]


def test_alias_not_matching_reports_missing():
    r = gsc.schema_check(make_h(sch(["content"])), "t", {"body": "x"})
    assert r["missing"] == ["content"]


@pytest.mark.parametrize("args", [None, "str", [1], 5])
def test_non_dict_args_treated_empty(args):
    assert gsc.schema_check(make_h(sch(["a"])), "t", args)["missing"] == ["a"]
    assert gsc.schema_check(make_h(sch()), "t", args) is None


def test_required_none_or_absent():
    assert gsc.schema_check(make_h({"properties": {}}), "t", {}) is None
    assert gsc.schema_check(make_h({"required": None, "properties": {"a": {}}}), "t", {}) is None


BAD = [
    ("string", {"x": 1}), ("string", [1]),
    ("object", "s"), ("object", [1]), ("object", None),
    ("array", {}), ("array", "s"), ("array", (1,)),
    ("boolean", 1), ("boolean", "true"), ("boolean", 0),
    ("integer", 1.5), ("integer", "1"), ("integer", True),
    ("number", "1"), ("number", False), ("number", [1]),
]
GOOD = [
    ("string", "s"), ("string", 5), ("string", None),
    ("object", {}), ("array", []), ("boolean", True), ("boolean", False),
    ("integer", 3), ("integer", 0), ("number", 3), ("number", 2.5),
    ("null", None), ("null", "anything"), ("null", 5),
    ("", 5), ("unknown", [1]),
]


@pytest.mark.parametrize("t,v", BAD)
def test_type_mismatch_error(t, v):
    r = gsc.schema_check(make_h(sch(**{"p": t})), "tool", {"p": v})
    assert r == {
        "ok": False, "gate": "args_schema", "tool": "tool",
        "err": "Argument 'p' must be of type %s (got: %s)." % (t, type(v).__name__),
        "bad_arg": "p", "expected_type": t,
    }


@pytest.mark.parametrize("t,v", GOOD)
def test_type_ok(t, v):
    assert gsc.schema_check(make_h(sch(**{"p": t})), "t", {"p": v}) is None


def test_missing_type_key_and_null_type_skip():
    h = make_h({"properties": {"p": {}, "q": {"type": None}}})
    assert gsc.schema_check(h, "t", {"p": [1], "q": {}}) is None


def test_enum_options_not_enforced():
    p = {"properties": {"m": {"type": "string", "enum": ["a", "b"]}}}
    assert gsc.schema_check(make_h(p), "t", {"m": "zzz"}) is None


def test_unknown_args_ignored():
    assert gsc.schema_check(make_h(sch(a="string")), "t", {"other": {1: 2}}) is None


def test_non_dict_property_spec_skipped():
    h = make_h({"properties": {"p": "string", "q": None, "r": ["integer"]}})
    assert gsc.schema_check(h, "t", {"p": 1, "q": 1, "r": "x"}) is None


def test_properties_none_ok():
    assert gsc.schema_check(make_h({"properties": None}), "t", {"a": 1}) is None


def test_only_first_25_args_checked():
    args = {"k%d" % i: "ok" for i in range(25)}
    args["late"] = 5
    props = {"late": {"type": "string"}, "k0": {"type": "string"}}
    props["late"] = {"type": "object"}
    assert gsc.schema_check(make_h({"properties": props}), "t", args) is None
    args2 = {"early": 5}
    args2.update({"k%d" % i: "ok" for i in range(5)})
    r = gsc.schema_check(make_h({"properties": {"early": {"type": "object"}}}), "t", args2)
    assert r["bad_arg"] == "early"


def test_first_bad_arg_reported_in_order():
    r = gsc.schema_check(make_h(sch(a="integer", b="array")), "t", {"a": "x", "b": 1})
    assert r["bad_arg"] == "a"


def test_missing_checked_before_types():
    r = gsc.schema_check(make_h(sch(["r"], a="integer")), "t", {"a": "x"})
    assert "missing" in r and "bad_arg" not in r


def test_tool_name_stringified():
    r = gsc.schema_check(make_h(sch(["a"])), 123, {})
    assert r["tool"] == "123"


def test_non_str_required_key_stringified():
    r = gsc.schema_check(make_h(sch([7])), "t", {})
    assert r["missing"] == ["7"]


def test_malformed_schema_exceptions_return_none():
    assert gsc.schema_check(make_h({"required": 5}), "t", {}) is None
    assert gsc.schema_check(make_h({"properties": [1]}), "t", {"a": 1}) is None


def test_schema_params_raises_returns_none():
    h = make_h(None)

    def boom(name):
        raise RuntimeError("x")

    h._schema_params = boom
    assert gsc.schema_check(h, "t", {}) is None


def test_env_raises_returns_none():
    h = make_h(sch(["a"]))
    h.os = types.SimpleNamespace()  # no environ
    assert gsc.schema_check(h, "t", {}) is None


def test_unserializable_schema_swallowed():
    p = {"required": ["a"], "bad": object()}
    assert gsc.schema_check(make_h(p), "t", {}) is None


def test_missing_harness_dep_raises_attribute_error():
    h = make_h(None)
    del h._SCHEMA_ALIASES
    with pytest.raises(AttributeError):
        gsc.schema_check(h, "t", {})


def test_non_ascii_schema_kept():
    r = gsc.schema_check(make_h(sch(["ç"])), "t", {})
    assert "ç" in r["err"]


# ---- harness wrapper ----

def test_wrapper_forwards_harness_module(monkeypatch):
    calls = []

    def fake(h, name, args):
        calls.append((h, name, args))
        return "SENTINEL"

    monkeypatch.setattr(g, "_schema_check_core", fake)
    a = {"x": 1}
    assert g._schema_check("n", a) == "SENTINEL"
    assert calls == [(g, "n", a)]


def test_wrapper_live_context_monkeypatched(monkeypatch):
    monkeypatch.setattr(g, "_schema_params", lambda name: sch(["a"], a="integer"))
    monkeypatch.setenv("GAMA_SCHEMA_ARGS", "1")
    assert g._schema_check("t", {})["missing"] == ["a"]
    assert g._schema_check("t", {"a": "x"})["bad_arg"] == "a"
    assert g._schema_check("t", {"a": 1}) is None
    monkeypatch.setenv("GAMA_SCHEMA_ARGS", "off")
    assert g._schema_check("t", {}) is None


def test_wrapper_alias_uses_harness_aliases(monkeypatch):
    monkeypatch.setattr(g, "_schema_params", lambda name: sch(["path"]))
    monkeypatch.delenv("GAMA_SCHEMA_ARGS", raising=False)
    a = {"file": "/f"}
    assert g._schema_check("t", a) is None
    assert a["path"] == "/f"
