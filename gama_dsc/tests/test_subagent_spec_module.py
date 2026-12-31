"""Offline characterization tests for gama_subagent_spec.subagent_spec and harness wrapper g._subagent_spec."""
import types

import pytest

import gama_subagent_spec as m
import gama_harness as g

KNOWN = ["fs_edit", "fs_write", "read", "run", "web"]


def _ns(known=None, restricted_tools=("run", "fs_write"), restricted_allow=("read", "web"),
        parse=None, canon=None, known_raises=False):
    known = list(KNOWN if known is None else known)

    def _known():
        if known_raises:
            raise RuntimeError("boom")
        return list(known)

    def _parse(lst):
        unk = [x for x in lst if x not in known]
        return {x for x in lst if x in known}, unk

    return types.SimpleNamespace(
        _SUBAGENT_RESTRICTED_ALLOW=set(restricted_allow),
        _SUBAGENT_RESTRICTED_TOOLS=set(restricted_tools),
        _known_tool_names=_known,
        _tool_canon=canon or (lambda x: str(x).strip().lower()),
        _toolset_parse=parse or _parse,
    )


def test_unrestricted_default():
    assert m.subagent_spec(_ns()) == (None, [], "auto")


@pytest.mark.parametrize("allow", ["", [], (), " , ", ["", "  "], 5])
def test_empty_allow_means_nothing(allow):
    assert m.subagent_spec(_ns(), tools_allow=allow) == ("", [], "auto")


def test_allow_none_deny_empty_unrestricted():
    assert m.subagent_spec(_ns(), tools_deny="") == (None, [], "auto")
    assert m.subagent_spec(_ns(), tools_deny=[" ", ""]) == (None, [], "auto")
    assert m.subagent_spec(_ns(), tools_deny=42) == (None, [], "auto")


def test_parse_error_none_base_returns_unrestricted_with_unknown():
    ns = _ns(parse=lambda lst: (None, ["bad"]))
    assert m.subagent_spec(ns, tools_allow="read") == (None, ["bad"], "auto")


def test_unknown_tools_reported():
    spec, unk, sb = m.subagent_spec(_ns(), tools_allow="read, nope,web")
    assert spec == "read,web"
    assert unk == ["nope"]
    assert sb == "auto"


def test_allow_sorted_and_deduped_via_set():
    spec, unk, _ = m.subagent_spec(_ns(), tools_allow=["web", "read", "web", "READ"])
    assert spec == "read,web"
    assert unk == []


def test_allow_tuple():
    assert m.subagent_spec(_ns(), tools_allow=("web", "read"))[0] == "read,web"


def test_alias_canonicalization():
    spec, unk, _ = m.subagent_spec(_ns(), tools_allow="bash,write,edit,Read")
    assert spec == "fs_edit,fs_write,read,run"
    assert unk == []
    spec, _, _ = m.subagent_spec(_ns(), tools_allow="shell,sh,terminal,cmd")
    assert spec == "run"


def test_alias_file_ops():
    ns = _ns(known=["fs_copy", "fs_delete", "fs_move"])
    spec, unk, _ = m.subagent_spec(
        ns, tools_allow="delete_file,file_move,file_copy,fs_move,file_delete")
    assert spec == "fs_copy,fs_delete,fs_move"
    assert unk == []


def test_tool_canon_applied_after_alias():
    ns = _ns(canon=lambda x: {"read": "READ"}.get(str(x), str(x)))
    seen = {}

    def parse(lst):
        seen["lst"] = list(lst)
        return set(lst), []

    ns._toolset_parse = parse
    m.subagent_spec(ns, tools_allow="read,bash")
    assert seen["lst"] == ["READ", "run"]


def test_deny_only_uses_known_minus_deny():
    assert m.subagent_spec(_ns(), tools_deny="run,web") == ("fs_edit,fs_write,read", [], "auto")


def test_deny_list_and_alias():
    spec, _, _ = m.subagent_spec(_ns(), tools_deny=["bash", "write"])
    assert spec == "fs_edit,read,web"


def test_deny_all_gives_empty_string():
    assert m.subagent_spec(_ns(), tools_deny=",".join(KNOWN)) == ("", [], "auto")


def test_allow_and_deny_combination():
    spec, unk, _ = m.subagent_spec(_ns(), tools_allow="read,run,web,zzz", tools_deny="run")
    assert spec == "read,web"
    assert unk == ["zzz"]


def test_allow_all_denied_empty_keeps_unknown():
    assert m.subagent_spec(_ns(), tools_allow="read,zzz", tools_deny="read") == ("", ["zzz"], "auto")


def test_deny_case_insensitive_via_canon():
    assert m.subagent_spec(_ns(), tools_allow="read,web", tools_deny="WEB")[0] == "read"


def test_known_names_raises_returns_unrestricted():
    ns = _ns(known_raises=True)
    assert m.subagent_spec(ns, tools_deny="run") == (None, [], "auto")


def test_known_names_raises_restricted_not_needed():
    ns = _ns(known_raises=True)
    spec, unk, sb = m.subagent_spec(ns, sandbox="restricted")
    # restricted adds deny, base = restricted allow (no known_tool_names call)
    assert (spec, unk, sb) == ("read,web", [], "restricted")


def test_restricted_without_allow_uses_restricted_allow_minus_tools():
    ns = _ns(restricted_allow=("read", "web", "run"))
    assert m.subagent_spec(ns, sandbox="restricted") == ("read,web", [], "restricted")


def test_restricted_with_allow_removes_restricted_tools():
    spec, unk, sb = m.subagent_spec(_ns(), tools_allow="read,run,fs_write,web", sandbox="restricted")
    assert (spec, unk, sb) == ("read,web", [], "restricted")


def test_restricted_empty_restricted_tools_and_no_deny_is_unrestricted():
    ns = _ns(restricted_tools=())
    # deny empty -> unrestricted even in restricted mode
    assert m.subagent_spec(ns, sandbox="restricted") == (None, [], "restricted")


def test_restricted_plus_user_deny():
    spec, _, sb = m.subagent_spec(_ns(), tools_deny="web", sandbox="restricted")
    assert spec == "read"
    assert sb == "restricted"


def test_restricted_tools_canonicalized_with_alias():
    ns = _ns(restricted_tools=("bash", "write"))
    spec, _, _ = m.subagent_spec(ns, tools_allow="run,fs_write,read", sandbox="restricted")
    assert spec == "read"


@pytest.mark.parametrize("raw,exp", [
    ("auto", "auto"), ("AUTO", "auto"), (" Restricted ", "restricted"), ("none", "none"),
    ("NONE", "none"), ("weird", "auto"), ("", "auto"), (None, "auto"), (0, "auto"),
])
def test_sandbox_normalization(raw, exp):
    assert m.subagent_spec(_ns(), sandbox=raw)[2] == exp


def test_sandbox_none_no_deny_added():
    assert m.subagent_spec(_ns(), sandbox="none") == (None, [], "none")
    assert m.subagent_spec(_ns(), tools_allow="run", sandbox="none") == ("run", [], "none")


def test_return_shape():
    r = m.subagent_spec(_ns(), tools_allow="read,zz")
    assert isinstance(r, tuple) and len(r) == 3
    assert isinstance(r[0], str) and isinstance(r[1], list) and isinstance(r[2], str)


# ---- harness wrapper ----

def test_wrapper_forwards_defaults(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_subagent_spec_core", lambda *a, **k: calls.append((a, k)) or ("S", ["u"], "x"))
    assert g._subagent_spec() == ("S", ["u"], "x")
    (a, k), = calls
    assert a[0] is g.sys.modules[g.__name__]
    assert k == {"tools_allow": None, "tools_deny": None, "sandbox": "auto"}


def test_wrapper_forwards_keywords_and_positional(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_subagent_spec_core", lambda *a, **k: calls.append(k) or (None, [], "none"))
    g._subagent_spec("a,b", "c", "none")
    g._subagent_spec(tools_allow=["a"], tools_deny=["b"], sandbox="restricted")
    assert calls[0] == {"tools_allow": "a,b", "tools_deny": "c", "sandbox": "none"}
    assert calls[1] == {"tools_allow": ["a"], "tools_deny": ["b"], "sandbox": "restricted"}


def test_wrapper_live_shape_and_unrestricted_default():
    assert g._subagent_spec() == (None, [], "auto")
    r = g._subagent_spec(tools_allow="")
    assert r == ("", [], "auto")
    assert len(g._subagent_spec(sandbox="restricted")) == 3
