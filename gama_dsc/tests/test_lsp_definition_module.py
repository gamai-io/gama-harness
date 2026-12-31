"""Offline characterization tests for gama_lsp_definition.lsp_definition and harness wrapper g._lsp_definition."""
import re
import types

import gama_lsp_definition as mod
import gama_harness as g


def _ns(**kw):
    calls = {"req": [], "ast": [], "grep": [], "guard": [], "sym": []}
    d = {
        "calls": calls,
        "req_results": [],
        "_re": re,
    }

    def _lsp_guard(f):
        calls["guard"].append(f)
        return d.get("guard_result", ("/proj/" + f, None))

    def _lsp_rel(a):
        return a.replace("/proj/", "")

    def _lsp_outside(a):
        return d.get("outside", False)

    def _lsp_req(tool, req):
        calls["req"].append((tool, dict(req)))
        rs = d["req_results"]
        if rs:
            return rs.pop(0)
        return (False, None, 0, "boom")

    def _lsp_sym_rows(data, n):
        calls["sym"].append((data, n))
        return d.get("sym_rows", [])

    def _lsp_should_fallback(err):
        return d.get("should_fallback", False)

    def _lsp_ast_rows(a, s, b):
        calls["ast"].append((a, s, b))
        return d.get("ast_rows", [])

    def _lsp_grep_rows(s, a, b, n):
        calls["grep"].append((s, a, b, n))
        return d.get("grep_rows", [])

    def _lsp_clean(p):
        return d.get("clean", lambda x: x)(p)

    d.update(_lsp_guard=_lsp_guard, _lsp_rel=_lsp_rel, _lsp_outside=_lsp_outside,
             _lsp_req=_lsp_req, _lsp_sym_rows=_lsp_sym_rows,
             _lsp_should_fallback=_lsp_should_fallback, _lsp_ast_rows=_lsp_ast_rows,
             _lsp_grep_rows=_lsp_grep_rows, _lsp_clean=_lsp_clean)
    d.update(kw)
    return types.SimpleNamespace(**d)


def test_args_validation():
    h = _ns()
    for a in (None, "x", [], {}, {"symbol": ""}, {"symbol": "  "}, {"symbol": None}):
        assert mod.lsp_definition(h, a) == {"ok": False, "err": "symbol je obavezan"}
    assert h.calls["req"] == []


def test_guard_error():
    h = _ns(guard_result=("", "bad path"))
    assert mod.lsp_definition(h, {"symbol": "f", "file": "x.py"}) == {"ok": False, "err": "bad path"}
    assert h.calls["req"] == []


def test_no_file_substring_request_and_serena_row():
    h = _ns(req_results=[(True, {"d": 1}, 5, None)], sym_rows=[{"file": "a.py", "line": 3}, {"file": "b"}])
    r = mod.lsp_definition(h, {"symbol": " f "})
    assert r == {"file": "a.py", "line": 3, "ok": True, "ms": 5, "via": "serena/find_symbol"}
    assert h.calls["req"] == [("find_symbol", {"name_path_pattern": "f", "include_body": False,
                                               "substring_matching": True})]
    assert h.calls["sym"] == [({"d": 1}, 20)]
    assert h.calls["guard"] == []


def test_file_request_relative_path_and_body():
    h = _ns(req_results=[(True, {}, 1, None)], sym_rows=[{"k": 1}])
    r = mod.lsp_definition(h, {"symbol": "f", "file": " a.py ", "body": 1})
    assert r["via"] == "serena/find_symbol"
    assert h.calls["guard"] == ["a.py"]
    assert h.calls["req"][0] == ("find_symbol", {"name_path_pattern": "f", "include_body": True,
                                                 "relative_path": "a.py"})


def test_no_file_no_rows_error():
    h = _ns(req_results=[(True, {}, 4, None)])
    assert mod.lsp_definition(h, {"symbol": "f"}) == {
        "ok": False, "err": "no definition for 'f' (send file for find_declaration fallback)", "ms": 4}


def test_no_file_request_failed_still_no_file_error():
    h = _ns(req_results=[(False, None, 2, "x")])
    r = mod.lsp_definition(h, {"symbol": "f"})
    assert r["err"].startswith("no definition for 'f'") and r["ms"] == 2
    assert h.calls["ast"] == [] and h.calls["grep"] == []


def test_outside_skips_request_and_uses_ast_for_py():
    h = _ns(outside=True, ast_rows=[{"line": 7}], grep_rows=[{"line": 9}])
    r = mod.lsp_definition(h, {"symbol": "f", "file": "a.py", "body": True})
    assert r == {"line": 7, "ok": True, "ms": 0, "via": "fallback", "fallback": "ast"}
    assert h.calls["req"] == []
    assert h.calls["ast"] == [("/proj/a.py", "f", True)]
    assert h.calls["grep"] == []


def test_outside_non_py_goes_grep():
    h = _ns(outside=True, grep_rows=[{"line": 9}, {"line": 10}])
    r = mod.lsp_definition(h, {"symbol": "f", "file": "a.js"})
    assert r == {"line": 9, "ok": True, "ms": 0, "via": "fallback", "fallback": "grep"}
    assert h.calls["ast"] == []
    assert h.calls["grep"] == [("f", "/proj/a.js", False, 10)]


def test_py_ast_empty_falls_to_grep():
    h = _ns(outside=True, ast_rows=[], grep_rows=[{"line": 2}])
    r = mod.lsp_definition(h, {"symbol": "f", "file": "a.py"})
    assert r["fallback"] == "grep"
    assert len(h.calls["ast"]) == 1 and len(h.calls["grep"]) == 1


def test_not_ok_fallback_empty_returns_error_with_err():
    h = _ns(req_results=[(False, None, 3, "serena down")])
    r = mod.lsp_definition(h, {"symbol": "f", "file": "a.js"})
    assert r == {"ok": False, "err": "serena down", "ms": 3}
    assert h.calls["grep"] == [("f", "/proj/a.js", False, 10)]
    assert len(h.calls["req"]) == 1


def test_not_ok_no_err_message_default():
    h = _ns(req_results=[(False, None, 0, "")])
    r = mod.lsp_definition(h, {"symbol": "f", "file": "a.js"})
    assert r["err"] == "nema definicije za 'f'"


def test_ok_but_no_rows_calls_find_declaration():
    h = _ns(req_results=[(True, {}, 2, None),
                         (True, {"relative_path": "a.py", "name_path": "A/f", "kind": 12,
                                 "body_location": {"start_line": 4, "end_line": 9},
                                 "content": "x" * 5000}, 3, None)])
    r = mod.lsp_definition(h, {"symbol": "f.g", "file": "a.py", "body": True})
    assert r == {"ok": True, "name_path": "A/f", "kind": 12, "file": "a.py", "line": 5,
                 "end_line": 10, "ms": 5, "via": "serena/find_declaration", "body": "x" * 4000}
    assert h.calls["req"][1] == ("find_declaration", {"relative_path": "a.py",
                                                      "regex": r"(f\.g)\b", "include_body": True})


def test_declaration_no_body_when_not_requested_or_non_str():
    h = _ns(req_results=[(True, {}, 0, None), (True, {"relative_path": "a.py", "content": "c"}, 0, None)])
    r = mod.lsp_definition(h, {"symbol": "f", "file": "a.py"})
    assert "body" not in r
    assert r["name_path"] == "f" and r["kind"] is None
    assert r["line"] is None and r["end_line"] is None  # no body_location -> st=-1

    h = _ns(req_results=[(True, {}, 0, None), (True, {"content": 5}, 0, None)])
    r = mod.lsp_definition(h, {"symbol": "f", "file": "a.py", "body": True})
    assert "body" not in r and r["file"] == "a.py"  # relative_path defaults to _file


def test_declaration_bad_body_location_ints():
    h = _ns(req_results=[(True, {}, 0, None),
                         (True, {"relative_path": "a.py", "body_location": {"start_line": "zz"}}, 0, None)])
    r = mod.lsp_definition(h, {"symbol": "f", "file": "a.py"})
    assert r["ok"] is True and r["line"] is None and r["end_line"] is None


def test_declaration_end_defaults_to_start():
    h = _ns(req_results=[(True, {}, 0, None),
                         (True, {"relative_path": "a.py", "body_location": {"start_line": 2}}, 0, None)])
    r = mod.lsp_definition(h, {"symbol": "f", "file": "a.py"})
    assert r["line"] == 3 and r["end_line"] == 3


def test_declaration_clean_empty_falls_through_to_error():
    h = _ns(req_results=[(True, {}, 0, None), (True, {"relative_path": "a.py"}, 1, None)],
            clean=lambda p: "")
    r = mod.lsp_definition(h, {"symbol": "f", "file": "a.py"})
    assert r == {"ok": False, "err": "nema definicije za 'f'", "ms": 1}


def test_declaration_non_dict_data_error_uses_err2():
    h = _ns(req_results=[(True, {}, 1, None), (False, None, 2, "decl err")])
    r = mod.lsp_definition(h, {"symbol": "f", "file": "a.py"})
    assert r == {"ok": False, "err": "decl err", "ms": 3}
    assert h.calls["ast"] == [] and h.calls["grep"] == []


def test_declaration_fallback_when_should_fallback_err2():
    h = _ns(should_fallback=True, ast_rows=[{"line": 1}],
            req_results=[(True, {}, 1, None), (False, None, 2, "e2")])
    # first-branch condition: ok True and no outside/should_fallback? should_fallback True triggers it early
    r = mod.lsp_definition(h, {"symbol": "f", "file": "a.py"})
    assert r["via"] == "fallback" and r["fallback"] == "ast" and r["ms"] == 1
    assert len(h.calls["req"]) == 1


def test_second_fallback_branch_via_stateful_should_fallback():
    h = _ns(req_results=[(True, {}, 1, None), (False, None, 2, "e2")], grep_rows=[{"line": 8}])
    seq = iter([False, True])
    h._lsp_should_fallback = lambda e: next(seq)
    r = mod.lsp_definition(h, {"symbol": "f", "file": "a.js"})
    assert r == {"line": 8, "ok": True, "ms": 3, "via": "fallback", "fallback": "grep"}
    assert [c[0] for c in h.calls["req"]] == ["find_symbol", "find_declaration"]


def test_second_fallback_empty_returns_err2_over_err():
    h = _ns(req_results=[(True, {}, 1, None), (False, None, 2, "e2")])
    seq = iter([False, True])
    h._lsp_should_fallback = lambda e: next(seq)
    r = mod.lsp_definition(h, {"symbol": "f", "file": "a.js"})
    assert r == {"ok": False, "err": "e2", "ms": 3}


def test_serena_row_not_mutated():
    row = {"line": 1}
    h = _ns(req_results=[(True, {}, 0, None)], sym_rows=[row])
    r = mod.lsp_definition(h, {"symbol": "f"})
    assert row == {"line": 1} and r is not row


def test_wrapper_forwards_live_harness(monkeypatch):
    seen = {}

    def fake(harness, args):
        seen["h"], seen["a"] = harness, args
        return {"ok": True, "x": 1}

    monkeypatch.setattr(g, "_lsp_definition_core", fake)
    a = {"symbol": "s"}
    assert g._lsp_definition(a) == {"ok": True, "x": 1}
    assert seen["h"] is g and seen["a"] is a


def test_wrapper_end_to_end_with_patched_harness(monkeypatch):
    monkeypatch.setattr(g, "_lsp_req", lambda t, r: (True, {}, 1, None))
    monkeypatch.setattr(g, "_lsp_sym_rows", lambda d, n: [{"file": "z.py", "line": 1}])
    assert g._lsp_definition({"symbol": "z"}) == {"file": "z.py", "line": 1, "ok": True, "ms": 1,
                                                  "via": "serena/find_symbol"}
    assert g._lsp_definition(None) == {"ok": False, "err": "symbol je obavezan"}
