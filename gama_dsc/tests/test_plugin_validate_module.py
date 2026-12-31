"""Offline characterization tests for gama_plugin_validate.plugin_validate and harness wrapper g._plugin_validate."""
import re
import types

import gama_harness as g
import gama_plugin_validate as pv


def _ns(**over):
    d = dict(
        PLUGIN_API_VERSION="1",
        _PLUGIN_NAME_RE=re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$"),
        _PLUGIN_TOOL_RE=re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}$"),
        _PLUGIN_SIDE_EFFECTS=("none", "read", "write", "send", "destructive"),
    )
    d.update(over)
    return types.SimpleNamespace(**d)


def _tool(**over):
    t = {
        "name": "t1",
        "description": "d",
        "parameters": {"type": "object"},
        "command": ["echo", "x"],
    }
    t.update(over)
    return t


def _mf(**over):
    m = {"name": "p", "apiVersion": "1", "description": "desc", "tools": [_tool()]}
    m.update(over)
    return m


def _v(mf, dirname="p", ns=None):
    return pv.plugin_validate(ns or _ns(), mf, dirname)


def test_valid_manifest():
    assert _v(_mf()) == []


def test_non_dict_manifest():
    for bad in (None, [], "x", 3):
        assert _v(bad) == ["manifest nije JSON objekat"]


def test_empty_manifest_ordering():
    assert _v({}) == [
        "missing name",
        'apiVersion mora biti "1" (nadeno None)',
        "nema description",
        "tools mora biti neprazna lista",
    ]


def test_name_missing_invalid_mismatch():
    assert _v(_mf(name="  "))[0] == "missing name"
    assert _v(_mf(name="-bad"))[0] == "name nevalidan (-bad)"
    assert _v(_mf(name="q")) == ["name 'q' != folder 'p'"]
    assert _v(_mf(name="x" * 80), dirname="d" * 80)[0] == "name nevalidan (%s)" % ("x" * 40)


def test_name_mismatch_truncation():
    n = "a" * 50
    assert _v(_mf(name=n), dirname="b" * 50) == ["name '%s' != folder '%s'" % ("a" * 40, "b" * 40)]


def test_api_version():
    assert _v(_mf(apiVersion=1)) == []
    assert _v(_mf(apiVersion=" 1 ")) == []
    assert _v(_mf(apiVersion="2")) == ['apiVersion mora biti "1" (nadeno \'2\')']
    m = _mf()
    del m["apiVersion"]
    assert _v(m) == ['apiVersion mora biti "1" (nadeno None)']


def test_api_version_uses_namespace():
    ns = _ns(PLUGIN_API_VERSION="2")
    assert _v(_mf(apiVersion="2"), ns=ns) == []
    assert _v(_mf(), ns=ns) == ['apiVersion mora biti "1" (nadeno \'1\')']


def test_description():
    assert _v(_mf(description="")) == ["nema description"]
    assert _v(_mf(description="  ")) == ["nema description"]
    assert _v(_mf(description=5)) == ["nema description"]


def test_permissions():
    assert _v(_mf(permissions={})) == []
    assert _v(_mf(permissions=None)) == []
    assert _v(_mf(permissions=[])) == ["permissions mora biti objekat"]
    assert _v(_mf(permissions="x")) == ["permissions mora biti objekat"]


def test_tools_missing_not_list_empty():
    for bad in (None, "x", {}, []):
        assert _v(_mf(tools=bad)) == ["tools mora biti neprazna lista"]
    m = _mf()
    del m["tools"]
    assert _v(m) == ["tools mora biti neprazna lista"]


def test_tool_not_dict():
    assert _v(_mf(tools=["x", _tool()])) == ["tools[0] nije objekat"]


def test_tool_invalid_names_skip_other_checks():
    assert _v(_mf(tools=[{}])) == ["tools[0].name nevalidan"]
    assert _v(_mf(tools=[_tool(name="bad name")])) == ["tools[0].name nevalidan"]
    assert _v(_mf(tools=[_tool(name=".x")])) == ["tools[0].name nevalidan"]


def test_tool_duplicate_continues_validation():
    errs = _v(_mf(tools=[_tool(), _tool(description="")]))
    assert errs == ["tools[1].name duplikat (t1)", "tools[1].description prazan"]


def test_tool_description():
    assert _v(_mf(tools=[_tool(description="  ")])) == ["tools[0].description prazan"]
    assert _v(_mf(tools=[_tool(description=None)])) == ["tools[0].description prazan"]


def test_tool_schema_variants():
    msg = ["tools[0].parameters mora biti JSON schema objekta"]
    assert _v(_mf(tools=[_tool(parameters={"type": "string"})])) == msg
    assert _v(_mf(tools=[_tool(parameters=[])])) == msg
    t = _tool()
    del t["parameters"]
    assert _v(_mf(tools=[t])) == msg
    t["schema"] = {"type": "object"}
    assert _v(_mf(tools=[t])) == []
    # "parameters" key present takes precedence over "schema"
    t2 = _tool(parameters=None, schema={"type": "object"})
    assert _v(_mf(tools=[t2])) == msg


def test_tool_command_variants():
    msg = ["tools[0].command mora biti neprazna lista stringova"]
    for bad in (None, "echo", [], [""], ["a", " "], ["a", 1], ("a",)):
        assert _v(_mf(tools=[_tool(command=bad)])) == msg
    assert _v(_mf(tools=[_tool(command=["a"])])) == []


def test_tool_side_effect():
    assert _v(_mf(tools=[_tool(side_effect="WRITE ")])) == []
    assert _v(_mf(tools=[_tool(side_effect="")])) == []
    assert _v(_mf(tools=[_tool(side_effect="boom")])) == ["tools[0].side_effect nevalidan (boom)"]
    ns = _ns(_PLUGIN_SIDE_EFFECTS=("none",))
    assert _v(_mf(tools=[_tool(side_effect="read")]), ns=ns) == ["tools[0].side_effect nevalidan (read)"]


def test_tool_timeout():
    msg = ["tools[0].timeout_s mora biti broj > 0"]
    for ok in (None, 0, 1, "2.5", 0.1, [], False):
        assert _v(_mf(tools=[_tool(timeout_s=ok)])) == []
    for bad in (-1, "abc", {"a": 1}, "-3"):
        assert _v(_mf(tools=[_tool(timeout_s=bad)])) == msg


def test_tool_name_re_from_namespace():
    ns = _ns(_PLUGIN_TOOL_RE=re.compile(r"^z$"))
    assert _v(_mf(), ns=ns) == ["tools[0].name nevalidan"]
    ns2 = _ns(_PLUGIN_NAME_RE=re.compile(r"^z$"))
    assert _v(_mf(), ns=ns2) == ["name nevalidan (p)"]


def test_multiple_errors_ordering():
    mf = {
        "name": "q",
        "apiVersion": "9",
        "description": "",
        "permissions": 1,
        "tools": [
            "x",
            _tool(name="a", description="", parameters=None, command=[], side_effect="zz", timeout_s=0),
            {"name": "!"},
        ],
    }
    assert _v(mf, dirname="p") == [
        "name 'q' != folder 'p'",
        'apiVersion mora biti "1" (nadeno \'9\')',
        "nema description",
        "permissions mora biti objekat",
        "tools[0] nije objekat",
        "tools[1].description prazan",
        "tools[1].parameters mora biti JSON schema objekta",
        "tools[1].command mora biti neprazna lista stringova",
        "tools[1].side_effect nevalidan (zz)",
        "tools[2].name nevalidan",
    ]


def test_does_not_mutate_manifest():
    mf = _mf()
    import copy
    snap = copy.deepcopy(mf)
    _v(mf)
    assert mf == snap


def test_wrapper_forwarding(monkeypatch):
    calls = []

    def fake(h, mf, dirname):
        calls.append((h, mf, dirname))
        return ["sentinel"]

    monkeypatch.setattr(g, "_plugin_validate_core", fake)
    mf = {"a": 1}
    assert g._plugin_validate(mf, "dd") == ["sentinel"]
    assert len(calls) == 1
    assert calls[0][0] is g and calls[0][1] is mf and calls[0][2] == "dd"


def test_wrapper_real_integration():
    assert g._plugin_validate(None, "x") == ["manifest nije JSON objekat"]
    assert g._plugin_validate(_mf(), "p") == []
    assert g._plugin_validate({}, "p")[0] == "missing name"
