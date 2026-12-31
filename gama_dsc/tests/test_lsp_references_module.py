"""Offline characterization tests for gama_lsp_references.lsp_references and harness wrapper g._lsp_references."""
import re
import types

import gama_lsp_references as m
import gama_harness as g


def make_harness(**over):
    calls = {"req": [], "grep": [], "ast": []}

    def _req(name, params):
        calls["req"].append((name, params))
        return (True, {}, 5, None)

    def _grep(sym, ab, dl, def_file=None):
        calls["grep"].append((sym, ab, dl, def_file))
        return [{"file": "g.py", "line": 1}]

    def _ast(ab, sym):
        calls["ast"].append((ab, sym))
        return [{"line": 42}]

    ns = types.SimpleNamespace(
        _lsp_ast_rows=_ast,
        _lsp_clean=lambda f: f if f else "",
        _lsp_grep_refs=_grep,
        _lsp_guard=lambda f: ("/abs/" + f, None),
        _lsp_outside=lambda p: False,
        _lsp_rel=lambda p: p.replace("/abs/", ""),
        _lsp_req=_req,
        _lsp_ret_path=lambda p: "R:" + p,
        _lsp_should_fallback=lambda e: False,
        _lsp_sym_rows=lambda d, n: [],
        _re=re,
    )
    for k, v in over.items():
        setattr(ns, k, v)
    ns.calls = calls
    return ns


def test_args_validation():
    h = make_harness()
    assert m.lsp_references(h, None) == {"ok": False, "err": "symbol je obavezan"}
    assert m.lsp_references(h, {"symbol": "   "})["ok"] is False
    assert m.lsp_references(h, {"symbol": None})["err"] == "symbol je obavezan"
    assert m.lsp_references(h, "x")["ok"] is False


def test_guard_error():
    h = make_harness(_lsp_guard=lambda f: ("", "blocked"))
    assert m.lsp_references(h, {"symbol": "s", "file": "a.py"}) == {"ok": False, "err": "blocked"}
    assert h.calls["req"] == []


def test_max_chars_clamp_and_invalid():
    for given, exp in [(5, 1000), (10 ** 9, 200000), ("bad", 20000), (None, 20000), (5000, 5000)]:
        h = make_harness()
        m.lsp_references(h, {"symbol": "s", "file": "a.py", "max_chars": given})
        assert h.calls["req"][0][1]["max_answer_chars"] == exp


def test_request_params_with_file():
    h = make_harness()
    out = m.lsp_references(h, {"symbol": " s ", "file": " a.py "})
    assert h.calls["req"] == [("find_referencing_symbols",
                               {"name_path": "s", "relative_path": "a.py", "max_answer_chars": 20000})]
    assert out == {"ok": True, "count": 0, "refs": [], "symbol": "s", "file": "a.py",
                   "ms": 5, "via": "serena/find_referencing_symbols"}


def test_no_file_no_definition():
    h = make_harness(_lsp_req=lambda n, p: (True, {}, 7, None))
    out = m.lsp_references(h, {"symbol": "foo"})
    assert out == {"ok": False, "err": "no definition for 'foo' (send file)", "ms": 7}


def test_no_file_req_fail_no_definition():
    h = make_harness(_lsp_req=lambda n, p: (False, None, 3, "x"),
                     _lsp_sym_rows=lambda d, n: [{"file": "z.py"}])
    out = m.lsp_references(h, {"symbol": "foo"})
    assert out["ok"] is False and out["ms"] == 3


def test_no_file_definition_found_and_ms_accumulates():
    seen = []

    def req(name, params):
        seen.append((name, params))
        if name == "find_symbol":
            return (True, {"d": 1}, 4, None)
        return (True, {}, 6, None)

    h = make_harness(_lsp_req=req, _lsp_sym_rows=lambda d, n: [{"file": "d.py", "name_path": "C/foo"}])
    out = m.lsp_references(h, {"symbol": "foo"})
    assert seen[0] == ("find_symbol", {"name_path_pattern": "foo", "substring_matching": True, "max_matches": 5})
    assert seen[1][1]["name_path"] == "C/foo" and seen[1][1]["relative_path"] == "d.py"
    assert out["symbol"] == "C/foo" and out["file"] == "d.py" and out["ms"] == 10


def test_no_file_definition_without_name_path():
    h = make_harness(_lsp_sym_rows=lambda d, n: [{"file": "d.py"}])
    out = m.lsp_references(h, {"symbol": "foo"})
    assert out["symbol"] == "foo"


def test_outside_python_fallback_grep_with_ast_line():
    h = make_harness(_lsp_outside=lambda p: True)
    out = m.lsp_references(h, {"symbol": "s", "file": "a.py"})
    assert out == {"ok": True, "count": 1, "refs": [{"file": "g.py", "line": 1}], "symbol": "s",
                   "file": "R:/abs/a.py", "ms": 0, "via": "fallback", "fallback": "grep"}
    assert h.calls["grep"] == [("s", "/abs/a.py", 42, "/abs/a.py")]
    assert h.calls["req"] == []


def test_outside_non_python_no_ast():
    h = make_harness(_lsp_outside=lambda p: True)
    m.lsp_references(h, {"symbol": "s", "file": "a.js"})
    assert h.calls["ast"] == []
    assert h.calls["grep"][0][2] is None


def test_outside_python_ast_empty():
    h = make_harness(_lsp_outside=lambda p: True, _lsp_ast_rows=lambda a, s: [])
    m.lsp_references(h, {"symbol": "s", "file": "a.py"})
    assert h.calls["grep"][0][2] is None


def test_fallback_when_request_fails():
    h = make_harness(_lsp_req=lambda n, p: (False, None, 9, "boom"))
    out = m.lsp_references(h, {"symbol": "s", "file": "a.py"})
    assert out["via"] == "fallback" and out["ms"] == 9 and out["ok"] is True


def test_fallback_when_should_fallback():
    h = make_harness(_lsp_should_fallback=lambda e: True,
                     _lsp_req=lambda n, p: (True, {}, 2, "weird"))
    out = m.lsp_references(h, {"symbol": "s", "file": "a.py"})
    assert out["fallback"] == "grep" and out["ms"] == 2


def test_fallback_when_outside_after_request_only():
    state = {"n": 0}

    def outside(p):
        state["n"] += 1
        return state["n"] >= 2

    h = make_harness(_lsp_outside=outside)
    out = m.lsp_references(h, {"symbol": "s", "file": "a.py"})
    assert out["via"] == "fallback"
    assert len(h.calls["req"]) == 1


def test_error_without_file_no_fallback():
    h = make_harness(_lsp_req=lambda n, p: (False, None, 1, "err1"),
                     _lsp_sym_rows=lambda d, n: [{"file": "d.py"}])
    # find_symbol fails -> no rows used
    assert m.lsp_references(h, {"symbol": "s"})["ok"] is False

    calls = []

    def req(n, p):
        calls.append(n)
        if n == "find_symbol":
            return (True, {}, 1, None)
        return (False, None, 2, "err2")

    h = make_harness(_lsp_req=req, _lsp_sym_rows=lambda d, n: [{"file": "d.py"}])
    assert m.lsp_references(h, {"symbol": "s"}) == {"ok": False, "err": "err2", "ms": 3}


def test_error_default_message():
    def req(n, p):
        if n == "find_symbol":
            return (True, {}, 0, None)
        return (False, None, 0, None)

    h = make_harness(_lsp_req=req, _lsp_sym_rows=lambda d, n: [{"file": "d.py"}])
    assert m.lsp_references(h, {"symbol": "s"})["err"] == "reference nisu uspjele"


def test_response_parsing_line_from_snippet():
    data = {"f1.py": {"Function": [
        {"name_path": "a", "content_around_reference": "x\n >1346: foo()", "body_location": {"start_line": 5}},
    ]}}
    h = make_harness(_lsp_req=lambda n, p: (True, data, 1, None))
    out = m.lsp_references(h, {"symbol": "s", "file": "a.py"})
    assert out["refs"] == [{"file": "f1.py", "kind": "Function", "name_path": "a",
                            "line": 1347, "snippet": "x\n >1346: foo()"}]
    assert out["count"] == 1


def test_response_parsing_line_from_body_location():
    data = {"f1.py": {"K": [{"name_path": "a", "body_location": {"start_line": 9}},
                            {"name_path": "b", "body_location": {"start_line": "x"}},
                            {"name_path": "c"}]}}
    h = make_harness(_lsp_req=lambda n, p: (True, data, 1, None))
    refs = m.lsp_references(h, {"symbol": "s", "file": "a.py"})["refs"]
    assert [r["line"] for r in refs] == [10, None, 0]
    assert all(r["snippet"] == "" for r in refs)


def test_snippet_truncated_last_300():
    snip = "a" * 400 + "END"
    data = {"f": {"K": [{"content_around_reference": snip}]}}
    h = make_harness(_lsp_req=lambda n, p: (True, data, 1, None))
    r = m.lsp_references(h, {"symbol": "s", "file": "a.py"})["refs"][0]
    assert len(r["snippet"]) == 300 and r["snippet"].endswith("END")


def test_filtering_bad_shapes():
    data = {"": {"K": [{"name_path": "x"}]},
            "bad": ["not dict"],
            "ok.py": {"K": [None, "str", {"name_path": "good"}], "E": None}}
    h = make_harness(_lsp_req=lambda n, p: (True, data, 1, None),
                     _lsp_clean=lambda f: f)
    refs = m.lsp_references(h, {"symbol": "s", "file": "a.py"})["refs"]
    assert [r["name_path"] for r in refs] == ["good"]


def test_clean_returns_empty_skips():
    h = make_harness(_lsp_req=lambda n, p: (True, {"f": {"K": [{"name_path": "x"}]}}, 1, None),
                     _lsp_clean=lambda f: "")
    assert m.lsp_references(h, {"symbol": "s", "file": "a.py"})["refs"] == []


def test_limit_300_per_kind_break():
    items = [{"name_path": str(i)} for i in range(500)]
    h = make_harness(_lsp_req=lambda n, p: (True, {"f": {"K": items}}, 1, None))
    out = m.lsp_references(h, {"symbol": "s", "file": "a.py"})
    assert out["count"] == 300 and len(out["refs"]) == 300


def test_note_when_empty_with_text():
    h = make_harness(_lsp_req=lambda n, p: (True, {"text": "t" * 500}, 1, None))
    out = m.lsp_references(h, {"symbol": "s", "file": "a.py"})
    assert out["refs"] == [] and out["note"] == "t" * 300


def test_no_note_without_text_or_non_dict():
    h = make_harness(_lsp_req=lambda n, p: (True, {}, 1, None))
    assert "note" not in m.lsp_references(h, {"symbol": "s", "file": "a.py"})
    h = make_harness(_lsp_req=lambda n, p: (True, ["x"], 1, None))
    out = m.lsp_references(h, {"symbol": "s", "file": "a.py"})
    assert out["refs"] == [] and "note" not in out


def test_wrapper_forwards(monkeypatch):
    seen = {}

    def fake(harness, args):
        seen["h"] = harness
        seen["a"] = args
        return {"ok": "fwd"}

    monkeypatch.setattr(g, "_lsp_references_core", fake)
    assert g._lsp_references({"symbol": "q"}) == {"ok": "fwd"}
    assert seen["h"] is g and seen["a"] == {"symbol": "q"}


def test_wrapper_real_args_validation():
    assert g._lsp_references({}) == {"ok": False, "err": "symbol je obavezan"}
