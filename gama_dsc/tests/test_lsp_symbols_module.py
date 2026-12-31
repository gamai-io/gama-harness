"""Offline characterization tests for gama_lsp_symbols.lsp_symbols and harness wrapper g._lsp_symbols."""
import json as _json
import re
import types

import gama_lsp_symbols as gls
import gama_harness as g


def make_harness(req=(True, [], 5, None), sym_rows=None, outside=False, guard=None,
                 ast_rows=None, grep_rows=None, fallback=False, **over):
    calls = {"req": [], "guard": [], "ast": [], "grep": [], "sym": []}

    def _guard(f):
        calls["guard"].append(f)
        if guard is not None:
            return guard(f)
        return "/proj/" + f, None

    def _req(name, payload):
        calls["req"].append((name, dict(payload)))
        if isinstance(req, Exception):
            raise req
        return req

    def _sym(data, mx):
        calls["sym"].append((data, mx))
        return sym_rows(data, mx) if callable(sym_rows) else (sym_rows or [])

    def _ast(p, q, body):
        calls["ast"].append((p, q, body))
        return list(ast_rows or [])

    def _grep(q, p, body, mx):
        calls["grep"].append((q, p, body, mx))
        return list(grep_rows or [])

    ns = dict(
        _lsp_ast_rows=_ast, _lsp_clean=lambda f: f.replace("/dist/", "") if "/dist/" not in f else "",
        _lsp_grep_rows=_grep, _lsp_guard=_guard,
        _lsp_outside=(outside if callable(outside) else (lambda p: outside)),
        _lsp_rel=lambda p: p.replace("/proj/", ""), _lsp_req=_req,
        _lsp_should_fallback=(fallback if callable(fallback) else (lambda e: fallback)),
        _lsp_sym_rows=_sym, _re=re, json=_json,
    )
    ns.update(over)
    h = types.SimpleNamespace(**ns)
    h.calls = calls
    return h


def test_args_validation():
    h = make_harness()
    for a in (None, "x", [], {}, {"query": ""}, {"query": "   "}, {"query": None}):
        assert gls.lsp_symbols(h, a) == {"ok": False, "err": "query je obavezan"}
    assert h.calls["req"] == []


def test_success_no_file_substring_default():
    rows = [{"name_path": "A", "file": "a.py"}]
    h = make_harness(req=(True, "D", 7, None), sym_rows=rows)
    r = gls.lsp_symbols(h, {"query": " A "})
    assert r == {"ok": True, "count": 1, "symbols": rows, "ms": 7, "via": "serena/find_symbol"}
    name, req = h.calls["req"][0]
    assert name == "find_symbol"
    assert req == {"name_path_pattern": "A", "include_body": False, "substring_matching": True, "max_matches": 20}
    assert h.calls["sym"] == [("D", 20)]
    assert h.calls["guard"] == []


def test_file_sets_relative_path_and_substring_flag():
    h = make_harness(sym_rows=[{"x": 1}])
    gls.lsp_symbols(h, {"query": "q", "file": "app.py"})
    req = h.calls["req"][0][1]
    assert req["relative_path"] == "app.py"
    assert req["substring_matching"] is False
    assert h.calls["guard"] == ["app.py"]
    gls.lsp_symbols(h, {"query": "q", "file": "app.py", "substring": 1, "body": 1})
    req = h.calls["req"][1][1]
    assert req["substring_matching"] is True and req["include_body"] is True


def test_guard_error():
    h = make_harness(guard=lambda f: ("", "path blocked"))
    assert gls.lsp_symbols(h, {"query": "q", "file": "x"}) == {"ok": False, "err": "path blocked"}
    assert h.calls["req"] == []


def test_max_clamping():
    for given, want in ((None, 20), (0, 20), (-5, 1), (1, 1), (500, 200), ("7", 7), ("abc", 20), (3.9, 3)):
        h = make_harness(sym_rows=[{"a": 1}])
        gls.lsp_symbols(h, {"query": "q", "max": given})
        assert h.calls["req"][0][1]["max_matches"] == want, given


def test_depth():
    h = make_harness(sym_rows=[{"a": 1}])
    gls.lsp_symbols(h, {"query": "q", "depth": 2})
    assert h.calls["req"][0][1]["depth"] == 2
    for d in (0, -1, None, "zz"):
        h = make_harness(sym_rows=[{"a": 1}])
        gls.lsp_symbols(h, {"query": "q", "depth": d})
        assert "depth" not in h.calls["req"][0][1]


def test_outside_skips_request_and_falls_back_ast():
    ast = [{"name_path": "f"}, {"name_path": "g"}, {"name_path": "h"}]
    h = make_harness(outside=True, ast_rows=ast)
    r = gls.lsp_symbols(h, {"query": "f", "file": "a.py", "max": 2, "body": True})
    assert h.calls["req"] == []
    assert r == {"ok": True, "count": 3, "symbols": ast[:2], "ms": 0, "via": "fallback", "fallback": "ast"}
    assert h.calls["ast"] == [("/proj/a.py", "f", True)]
    assert h.calls["grep"] == []


def test_outside_non_py_goes_to_grep():
    h = make_harness(outside=True, grep_rows=[{"n": 1}])
    r = gls.lsp_symbols(h, {"query": "f", "file": "a.js"})
    assert r["fallback"] == "grep" and r["count"] == 1 and r["via"] == "fallback"
    assert h.calls["ast"] == []
    assert h.calls["grep"] == [("f", "/proj/a.js", False, 20)]


def test_ast_empty_then_grep():
    h = make_harness(outside=True, ast_rows=[], grep_rows=[{"n": 1}, {"n": 2}])
    r = gls.lsp_symbols(h, {"query": "f", "file": "a.py"})
    assert r["fallback"] == "grep" and r["count"] == 2
    assert len(h.calls["ast"]) == 1 and len(h.calls["grep"]) == 1


def test_fallback_all_empty_outside_error():
    h = make_harness(outside=True)
    r = gls.lsp_symbols(h, {"query": "f", "file": "a.py"})
    assert r == {"ok": False, "err": "outside project (fast fallback)", "ms": 0}


def test_request_failure_fallback_on_should_fallback():
    h = make_harness(req=(False, None, 3, "boom"), fallback=True, ast_rows=[{"n": 1}])
    r = gls.lsp_symbols(h, {"query": "f", "file": "a.py"})
    assert r["via"] == "fallback" and r["fallback"] == "ast" and r["ms"] == 3


def test_request_failure_without_file_returns_error():
    h = make_harness(req=(False, None, 3, "boom"))
    assert gls.lsp_symbols(h, {"query": "f"}) == {"ok": False, "err": "boom", "ms": 3}
    assert h.calls["ast"] == [] and h.calls["grep"] == []


def test_failure_no_err_message():
    h = make_harness(req=(False, None, 1, None))
    assert gls.lsp_symbols(h, {"query": "f"}) == {"ok": False, "err": "find_symbol nije uspio", "ms": 1}


def test_ok_but_empty_no_symbols():
    h = make_harness(req=(True, [], 4, None), sym_rows=[])
    assert gls.lsp_symbols(h, {"query": "zz"}) == {"ok": False, "err": "no symbols for: zz", "ms": 4}


def test_ok_empty_with_file_not_fallback_when_ok_and_no_trigger():
    h = make_harness(req=(True, [], 4, None), sym_rows=[], ast_rows=[{"n": 1}])
    r = gls.lsp_symbols(h, {"query": "zz", "file": "a.py"})
    assert r == {"ok": False, "err": "no symbols for: zz", "ms": 4}
    assert h.calls["ast"] == []


def test_ok_empty_with_file_and_should_fallback():
    h = make_harness(req=(True, [], 4, "weird"), sym_rows=[], fallback=True, grep_rows=[{"n": 1}])
    r = gls.lsp_symbols(h, {"query": "zz", "file": "a.txt"})
    assert r["fallback"] == "grep" and r["ms"] == 4


MAXERR = 'Matched 12 > max_matches (5)\n{"a.py": ["A", "B"], "/dist/x.js": ["Z"], "b.py": ["C", "D"]}'


def test_max_matches_candidates():
    h = make_harness(req=(False, None, 9, MAXERR))
    r = gls.lsp_symbols(h, {"query": "q"})
    assert r == {"ok": True, "count": 4, "candidates": True, "matched": 12, "ms": 9,
                 "via": "serena/find_symbol(candidates)",
                 "symbols": [{"name_path": "A", "file": "a.py", "kind": None},
                             {"name_path": "B", "file": "a.py", "kind": None},
                             {"name_path": "C", "file": "b.py", "kind": None},
                             {"name_path": "D", "file": "b.py", "kind": None}]}


def test_max_matches_candidates_limited():
    h = make_harness(req=(False, None, 9, MAXERR))
    r = gls.lsp_symbols(h, {"query": "q", "max": 3})
    assert [s["name_path"] for s in r["symbols"]] == ["A", "B", "C"] and r["count"] == 3


def test_max_matches_limit_one_stops_in_first_file():
    h = make_harness(req=(False, None, 9, MAXERR))
    r = gls.lsp_symbols(h, {"query": "q", "max": 1})
    assert [s["name_path"] for s in r["symbols"]] == ["A"]


def test_max_matches_with_ok_true_and_no_syms_still_uses_error():
    h = make_harness(req=(True, [], 2, MAXERR), sym_rows=[])
    r = gls.lsp_symbols(h, {"query": "q"})
    assert r["candidates"] is True and r["matched"] == 12


def test_max_matches_bad_json_falls_through_to_error():
    err = "Matched 3 > max_matches (1)\n{not json"
    h = make_harness(req=(False, None, 1, err))
    assert gls.lsp_symbols(h, {"query": "q"}) == {"ok": False, "err": err, "ms": 1}


def test_max_matches_no_body_line_and_non_json():
    for err in ("Matched 3 > max_matches (1)", "Matched 3 > max_matches\nplain text"):
        h = make_harness(req=(False, None, 1, err))
        assert gls.lsp_symbols(h, {"query": "q"})["ok"] is False


def test_max_matches_all_cleaned_empty_and_null_names():
    err = 'Matched 3 > max_matches\n{"/dist/a.js": ["A"], "b.py": null, "c.py": []}'
    h = make_harness(req=(False, None, 1, err))
    r = gls.lsp_symbols(h, {"query": "q"})
    assert r == {"ok": False, "err": err, "ms": 1}


def test_max_matches_empty_falls_back_with_file():
    err = "Matched 3 > max_matches\n{}"
    h = make_harness(req=(False, None, 1, err), grep_rows=[{"n": 1}])
    r = gls.lsp_symbols(h, {"query": "q", "file": "a.txt"})
    assert r["fallback"] == "grep"


def test_fallback_slices_to_max():
    h = make_harness(outside=True, grep_rows=[{"n": i} for i in range(10)])
    r = gls.lsp_symbols(h, {"query": "q", "file": "a.txt", "max": 4})
    assert r["count"] == 10 and len(r["symbols"]) == 4


def test_req_exception_propagates():
    h = make_harness(req=RuntimeError("x"))
    try:
        gls.lsp_symbols(h, {"query": "q"})
    except RuntimeError:
        pass
    else:
        raise AssertionError("expected RuntimeError")


def test_wrapper_forwards_module_and_args(monkeypatch):
    seen = {}

    def fake(harness, args):
        seen["h"], seen["a"] = harness, args
        return {"ok": True, "sentinel": 1}

    monkeypatch.setattr(g, "_lsp_symbols_core", fake)
    a = {"query": "x"}
    assert g._lsp_symbols(a) == {"ok": True, "sentinel": 1}
    assert seen["h"] is g.sys.modules[g.__name__] and seen["a"] is a


def test_wrapper_live_validation():
    assert g._lsp_symbols({}) == {"ok": False, "err": "query je obavezan"}
    assert g._lsp_symbols(None) == {"ok": False, "err": "query je obavezan"}
