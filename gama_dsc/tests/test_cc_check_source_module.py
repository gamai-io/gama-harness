"""Offline characterization tests for gama_cc_check_source.cc_check_source and harness wrapper g._cc_check_source."""
import ast
import types

import gama_cc_check_source as mod
import gama_harness as g


def _funcs(tree):
    out = {}
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            a = n.args
            sig = tuple(x.arg for x in list(a.posonlyargs) + list(a.args))
            out[n.name] = {"sig": sig, "node": n, "dump": ast.dump(n)}
    return out


def _has_hints(node):
    a = node.args
    allargs = list(a.posonlyargs) + list(a.args) + list(a.kwonlyargs)
    return node.returns is not None or any(x.annotation is not None for x in allargs)


def _named(funcs, text):
    return [n for n in funcs if n in (text or "").split()]


def _self_calls(node, name):
    return any(isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id == name
               for x in ast.walk(node))


def make_harness(**over):
    ns = types.SimpleNamespace(_cc_funcs=_funcs, _cc_has_hints=_has_hints,
                               _cc_named_targets=_named, _cc_self_calls=_self_calls)
    for k, v in over.items():
        setattr(ns, k, v)
    return ns


def run(old, new, text="", wants=(), h=None):
    return mod.cc_check_source(h or make_harness(), old, new, text, set(wants))


# ---------- parse errors ----------

def test_new_syntax_error_skips_check():
    r = run("def f(): pass", "def f(:", wants=["list comprehension"])
    assert isinstance(r, tuple) and len(r) == 2
    assert r[0] == []
    assert len(r[1]) == 1
    assert r[1][0].startswith("kod se ne moze parsirati (")
    assert r[1][0].endswith(") — provjera preskocena.")


def test_old_syntax_error_warns_and_drops_comparison():
    p, w = run("def f(:", "def f(a): return a", wants=["sacuvaj potpis"])
    assert p == []
    assert w == ["original se ne moze parsirati — poredjenje potpisa preskoceno.",
                 "potpis nije moguce uporediti (original nije poznat)."]


def test_old_syntax_error_without_wants_only_parse_warning():
    p, w = run("def f(:", "def f(): pass")
    assert p == []
    assert w == ["original se ne moze parsirati — poredjenje potpisa preskoceno."]


# ---------- empty / None sources ----------

def test_empty_new_source_no_wants():
    assert run(None, "") == ([], [])
    assert run(None, None) == ([], [])


def test_empty_source_list_comp_is_problem_and_sure():
    p, w = run(None, "", wants=["list comprehension"])
    assert p == ["trazeno list comprehension nije ispunjeno (nadeno: nema list comprehension)."]
    assert w == []


def test_old_empty_string_is_parsed_not_none():
    # old_src == "" is not None -> parsed to empty tree -> comparison available
    p, w = run("", "def f(): pass", wants=["sacuvaj potpis"])
    assert (p, w) == ([], [])


# ---------- result shape ----------

def test_result_is_tuple_of_lists():
    r = run("def f(): pass", "def f(): pass")
    assert isinstance(r, tuple) and isinstance(r[0], list) and isinstance(r[1], list)
    assert r == ([], [])


# ---------- comprehensions ----------

def test_list_comprehension_satisfied():
    assert run("def f(x): return x", "def f(x): return [i for i in x]",
               wants=["list comprehension"]) == ([], [])


def test_list_comprehension_generator_found():
    p, w = run("def f(x): return x", "def f(x): return list(i for i in x)",
               wants=["list comprehension"])
    assert p == ["trazeno list comprehension nije ispunjeno (nadeno: generator expression)."]
    assert w == []


def test_list_comprehension_missing():
    p, _ = run("def f(x): return x", "def f(x): return x", wants=["list comprehension"])
    assert p == ["trazeno list comprehension nije ispunjeno (nadeno: nema list comprehension)."]


def test_dict_comprehension_missing_and_present():
    p, _ = run("def f(x): return x", "def f(x): return x", wants=["dict comprehension"])
    assert p == ["trazeno dict comprehension nije ispunjeno (nadeno: nema dict comprehension)."]
    assert run("def f(x): return x", "def f(x): return {i: i for i in x}",
               wants=["dict comprehension"]) == ([], [])


def test_scan_limited_to_changed_function():
    old = "def f(x): return [i for i in x]\ndef g(x): return x"
    new = "def f(x): return [i for i in x]\ndef g(x): return x + 1"
    # only g changed -> scan g only -> unchanged f's list comp is not counted
    p, _ = run(old, new, wants=["list comprehension"])
    assert len(p) == 1
    # if both are changed, both are scanned and f's list comp is found
    new2 = "def f(x): return [i for i in x]\ndef g(x): return [y for y in x]"
    assert run(old, new2, wants=["list comprehension"]) == ([], [])


def test_unchanged_functions_fall_back_to_all():
    src = "def f(x): return [i for i in x]"
    assert run(src, src, wants=["list comprehension"]) == ([], [])


def test_named_target_scoping():
    old = "def f(x): return x\ndef g(x): return x"
    new = "def f(x): return [i for i in x]\ndef g(x): return x"
    assert run(old, new, text="uredi g", wants=["list comprehension"])[0] != []
    assert run(old, new, text="uredi f", wants=["list comprehension"]) == ([], [])


# ---------- sacuvaj potpis ----------

def test_signature_changed():
    p, w = run("def f(a): return a", "def f(a, b): return a", wants=["sacuvaj potpis"])
    assert p == ["trazeno sacuvaj potpis nije ispunjeno (nadeno: f (promijenjen))."]
    assert w == []


def test_signature_preserved_passes():
    assert run("def f(a): return a", "def f(a):\n    return [a]", wants=["sacuvaj potpis"]) == ([], [])


def test_function_omitted_reported_sorted():
    old = "def b(): pass\ndef a(): pass\ndef c(): pass"
    new = "def c(): pass"
    p, _ = run(old, new, wants=["sacuvaj potpis"])
    assert p == ["trazeno sacuvaj potpis nije ispunjeno (nadeno: a (uklonjena), b (uklonjena))."]


def test_signature_bad_list_truncated_to_four():
    old = "\n".join("def f%d(): pass" % i for i in range(6))
    p, _ = run(old, "x = 1", wants=["sacuvaj potpis"])
    assert p == ["trazeno sacuvaj potpis nije ispunjeno (nadeno: f0 (uklonjena), f1 (uklonjena), "
                 "f2 (uklonjena), f3 (uklonjena))."]


def test_signature_mixed_changed_and_removed():
    old = "def a(x): pass\ndef b(): pass"
    new = "def a(x, y): pass"
    p, _ = run(old, new, wants=["sacuvaj potpis"])
    assert p == ["trazeno sacuvaj potpis nije ispunjeno (nadeno: a (promijenjen), b (uklonjena))."]


def test_signature_named_scope_only():
    old = "def a(x): pass\ndef b(): pass"
    new = "def a(x, y): pass\ndef b(): pass"
    assert run(old, new, text="b", wants=["sacuvaj potpis"]) == ([], [])
    p, _ = run(old, new, text="a", wants=["sacuvaj potpis"])
    assert "a (promijenjen)" in p[0]


def test_signature_without_old_warns():
    p, w = run(None, "def f(): pass", wants=["sacuvaj potpis"])
    assert p == []
    assert w == ["potpis nije moguce uporediti (original nije poznat)."]


# ---------- bez type hints ----------

def test_type_hints_no_old_no_named_warns():
    p, w = run(None, "def f(a: int): pass", wants=["bez type hints"])
    assert p == []
    assert w == ["type hints nije moguce provjeriti bez originala/ciljne funkcije."]


def test_type_hints_found_in_changed_function():
    p, _ = run("def f(a): pass", "def f(a: int): pass", wants=["bez type hints"])
    assert p == ["trazeno bez type hints nije ispunjeno (nadeno: type hints u f)."]


def test_type_hints_return_annotation_counts():
    p, _ = run("def f(a): pass", "def f(a) -> int: pass", wants=["bez type hints"])
    assert len(p) == 1


def test_type_hints_absent_passes():
    assert run("def f(a: int): pass", "def f(a): pass", wants=["bez type hints"]) == ([], [])


def test_type_hints_with_named_target_no_old():
    p, w = run(None, "def f(a: int): pass\ndef g(): pass", text="f", wants=["bez type hints"])
    assert p == ["trazeno bez type hints nije ispunjeno (nadeno: type hints u f)."]
    assert w == []


# ---------- iterativno / rekurzivno ----------

REC = "def f(n):\n    return 1 if n < 2 else n * f(n - 1)"
ITER = "def f(n):\n    r = 1\n    for i in range(2, n + 1):\n        r *= i\n    return r"


def test_iterativno_with_recursion_fails():
    p, _ = run(ITER, REC, wants=["iterativno"])
    assert p == ["trazeno iterativno nije ispunjeno (nadeno: rekurzija u f)."]


def test_iterativno_valid_refactor_passes():
    assert run(REC, ITER, wants=["iterativno"]) == ([], [])


def test_iterativno_without_target_warns():
    p, w = run(None, REC, wants=["iterativno"])
    assert p == []
    assert w == ["iterativno: ciljna funkcija nije odredjena (original nije poznat)."]


def test_rekurzivno_missing_recursion_fails():
    p, _ = run(REC, ITER, wants=["rekurzivno"])
    assert p == ["trazeno rekurzivno nije ispunjeno (nadeno: nema rekurzivnog poziva)."]


def test_rekurzivno_valid_refactor_passes():
    assert run(ITER, REC, wants=["rekurzivno"]) == ([], [])


def test_rekurzivno_without_target_warns():
    p, w = run(None, ITER, wants=["rekurzivno"])
    assert p == []
    assert w == ["rekurzivno: ciljna funkcija nije odredjena (original nije poznat)."]


def test_self_calls_receives_last_qualified_segment():
    seen = []

    def funcs(tree):
        return {"Cls.m": {"sig": (), "node": tree, "dump": "x"}}

    def sc(node, name):
        seen.append(name)
        return False

    h = make_harness(_cc_funcs=funcs, _cc_self_calls=sc)
    p, _ = run("x = 1", "x = 2", wants=["rekurzivno"], h=h)
    assert seen == ["m"]
    assert p == ["trazeno rekurzivno nije ispunjeno (nadeno: nema rekurzivnog poziva)."]


# ---------- unsure target handling & ordering ----------

def test_unsure_problems_downgraded_to_warnings():
    new = "def f(): pass\ndef g(): pass"
    p, w = run(None, new, wants=["dict comprehension"])
    assert p == []
    assert w == ["trazeno dict comprehension nije ispunjeno (nadeno: nema dict comprehension).",
                 "ciljna funkcija nije pouzdano odredjena — samo upozorenje (bez ok=false)."]


def test_unsure_not_triggered_with_single_function():
    p, w = run(None, "def f(): pass", wants=["dict comprehension"])
    assert len(p) == 1 and w == []


def test_unsure_not_triggered_with_named_target():
    p, w = run(None, "def f(): pass\ndef g(): pass", text="g", wants=["dict comprehension"])
    assert len(p) == 1 and w == []


def test_unsure_preserves_existing_warnings_first():
    new = "def f(a: int): pass\ndef g(): pass"
    p, w = run(None, new, wants=["bez type hints", "dict comprehension"])
    assert p == []
    assert w[0] == "type hints nije moguce provjeriti bez originala/ciljne funkcije."
    assert w[1].startswith("trazeno dict comprehension")
    assert w[-1].startswith("ciljna funkcija nije pouzdano")
    assert len(w) == 3


def test_problem_ordering_follows_check_order():
    old = "def f(a): return a"
    new = "def f(a, b): return a"
    p, _ = run(old, new, wants=["rekurzivno", "sacuvaj potpis", "dict comprehension", "list comprehension"])
    assert [x.split(" nije")[0] for x in p] == [
        "trazeno list comprehension",
        "trazeno dict comprehension",
        "trazeno sacuvaj potpis",
        "trazeno rekurzivno",
    ]


def test_combined_wants_valid_refactor_clean():
    old = "def f(x):\n    r = []\n    for i in x:\n        r.append(i)\n    return r"
    new = "def f(x):\n    return [i for i in x]"
    wants = ["list comprehension", "sacuvaj potpis", "bez type hints", "iterativno"]
    assert run(old, new, wants=wants) == ([], [])


def test_wants_accepts_any_container():
    assert mod.cc_check_source(make_harness(), None, "def f(): pass", "", "list comprehension")[0] != []
    assert mod.cc_check_source(make_harness(), None, "def f(): pass", "", ["list comprehension"])[0] != []
    assert mod.cc_check_source(make_harness(), None, "def f(): pass", "", ())== ([], [])


# ---------- deps resolved from harness ----------

def test_deps_resolved_from_passed_harness():
    calls = {"funcs": 0, "named": 0}

    def funcs(tree):
        calls["funcs"] += 1
        return _funcs(tree)

    def named(f, t):
        calls["named"] += 1
        return _named(f, t)

    run("def f(): pass", "def f(): pass", h=make_harness(_cc_funcs=funcs, _cc_named_targets=named))
    assert calls == {"funcs": 2, "named": 1}  # old + new; named once


def test_old_none_funcs_called_once():
    n = []
    run(None, "def f(): pass", h=make_harness(_cc_funcs=lambda t: n.append(1) or _funcs(t)))
    assert n == [1]


# ---------- wrapper ----------

def test_wrapper_forwards_harness_module_and_args(monkeypatch):
    got = {}

    def fake(harness, old, new, text, wants):
        got.update(h=harness, a=(old, new, text, wants))
        return ["P"], ["W"]

    monkeypatch.setattr(g, "_cc_check_source_core", fake)
    r = g._cc_check_source("o", "n", "t", {"w"})
    assert r == (["P"], ["W"])
    assert got["h"] is g
    assert got["a"] == ("o", "n", "t", {"w"})


def test_wrapper_uses_live_harness_deps(monkeypatch):
    monkeypatch.setattr(g, "_cc_funcs", lambda tree: {"zz": {"sig": (), "node": tree, "dump": "d"}})
    monkeypatch.setattr(g, "_cc_named_targets", lambda f, t: [])
    monkeypatch.setattr(g, "_cc_has_hints", lambda n: True)
    monkeypatch.setattr(g, "_cc_self_calls", lambda n, name: True)
    p, w = g._cc_check_source(None, "x = 1", "", {"bez type hints", "iterativno"})
    assert p == []
    assert w[0] == "type hints nije moguce provjeriti bez originala/ciljne funkcije."


def test_wrapper_real_deps_end_to_end():
    p, w = g._cc_check_source("def f(a): return a", "def f(a, b): return a", "", {"sacuvaj potpis"})
    assert p == ["trazeno sacuvaj potpis nije ispunjeno (nadeno: f (promijenjen))."]
    assert w == []
    assert g._cc_check_source(None, "def f(:", "", {"x"})[0] == []
