# -*- coding: utf-8 -*-
"""Characterization tests for extracted gama_cc_funcs.cc_funcs and harness wrapper."""
import ast
from types import SimpleNamespace

import pytest

import gama_cc_funcs as m
import gama_harness as g

H = SimpleNamespace()


def run(src):
    return m.cc_funcs(H, ast.parse(src))


def test_wrapper_identity_and_forwarding(monkeypatch):
    assert m.cc_funcs is g._cc_funcs_core
    seen = {}

    def fake(harness, tree):
        seen.update(harness=harness, tree=tree)
        return {"x": 1}

    monkeypatch.setattr(g, "_cc_funcs_core", fake)
    t = ast.parse("")
    assert g._cc_funcs(t) == {"x": 1}
    assert seen["harness"] is g and seen["tree"] is t


def test_wrapper_real_call():
    r = g._cc_funcs(ast.parse("def f(a): pass"))
    assert list(r) == ["f"]


def test_empty_tree_returns_empty_dict():
    r = run("")
    assert r == {} and isinstance(r, dict)


def test_simple_function_shape():
    r = run("def f(a, b=1): return a")
    e = r["f"]
    assert set(e) == {"sig", "node", "dump"}
    assert isinstance(e["node"], ast.FunctionDef)
    assert e["dump"] == ast.dump(e["node"])
    assert e["sig"] == ((("a", None), ("b", ast.dump(ast.Constant(1)))), None, (), None)


def test_sig_full_signature():
    r = run("def f(a, b=2, /, c=3, *args, d, e=4, **kw): pass")
    pos, va, kw, kwa = r["f"]["sig"]
    assert [p[0] for p in pos] == ["a", "b", "c"]
    assert pos[0][1] is None
    assert pos[1][1] == ast.dump(ast.Constant(2))
    assert pos[2][1] == ast.dump(ast.Constant(3))
    assert va == "args" and kwa == "kw"
    assert kw == (("d", None), ("e", ast.dump(ast.Constant(4))))


def test_sig_is_hashable_tuple():
    sig = run("def f(a=1, *, k=2): pass")["f"]["sig"]
    assert isinstance(sig, tuple) and isinstance(hash(sig), int)


def test_async_function():
    r = run("async def f(x): pass")
    assert isinstance(r["f"]["node"], ast.AsyncFunctionDef)


def test_nested_functions_qualified():
    r = run("def a():\n    def b():\n        def c(): pass\n")
    assert list(r) == ["a", "a.b", "a.b.c"]


def test_class_methods_qualified():
    r = run("class K:\n    def m(self): pass\n    async def n(self): pass\n    class In:\n        def z(self): pass\n")
    assert list(r) == ["K.m", "K.n", "K.In.z"]
    assert "K" not in r and "K.In" not in r


def test_class_inside_function():
    r = run("def f():\n    class C:\n        def m(self): pass\n")
    assert list(r) == ["f", "f.C.m"]


def test_decorators_kept_in_node_and_dump():
    r = run("@dec\n@other(1)\ndef f(): pass")
    assert len(r["f"]["node"].decorator_list) == 2
    assert "decorator_list=[Name" in r["f"]["dump"]


def test_decorated_class_method():
    r = run("@d\nclass K:\n    @property\n    def p(self): pass\n")
    assert "K.p" in r


def test_functions_in_control_flow():
    src = ("if True:\n    def a(): pass\nelse:\n    def b(): pass\n"
           "try:\n    def c(): pass\nexcept Exception:\n    pass\n"
           "for _ in []:\n    def d(): pass\n")
    assert set(run(src)) == {"a", "b", "c", "d"}


def test_lambda_not_collected():
    assert run("f = lambda x: x") == {}


def test_duplicate_names_last_wins():
    r = run("def f(a): pass\ndef f(a, b): pass")
    assert len(r) == 1
    assert [p[0] for p in r["f"]["sig"][0]] == ["a", "b"]


def test_unicode_names():
    r = run("def função(ñ='é'): pass\nclass Ç:\n    def método(self): pass")
    assert "função" in r and "Ç.método" in r
    assert r["função"]["sig"][0][0][0] == "ñ"


def test_stack_isolated_between_calls():
    run("def a():\n    def b(): pass")
    assert list(run("def c(): pass")) == ["c"]


def test_node_identity_from_tree():
    t = ast.parse("def f(): pass")
    r = m.cc_funcs(H, t)
    assert r["f"]["node"] is t.body[0]


def test_function_node_as_root_itself_not_collected():
    fn = ast.parse("def f():\n    def g(): pass").body[0]
    assert list(m.cc_funcs(H, fn)) == ["g"]


def test_harness_unused():
    assert set(m.cc_funcs(None, ast.parse("def f(): pass"))) == {"f"}


def test_none_tree_raises():
    with pytest.raises(AttributeError):
        m.cc_funcs(H, None)


def test_non_ast_object_raises():
    with pytest.raises(AttributeError):
        m.cc_funcs(H, object())


def test_string_tree_raises():
    with pytest.raises(AttributeError):
        m.cc_funcs(H, "def f(): pass")


def test_hand_built_empty_module():
    assert m.cc_funcs(H, ast.Module(body=[], type_ignores=[])) == {}


def test_hand_built_malformed_function_missing_args_raises():
    fn = ast.FunctionDef(name="f", body=[], decorator_list=[])
    with pytest.raises(AttributeError):
        m.cc_funcs(H, ast.Module(body=[fn], type_ignores=[]))


def test_hand_built_valid_function():
    args = ast.arguments(posonlyargs=[], args=[ast.arg(arg="x")], vararg=None,
                         kwonlyargs=[], kw_defaults=[], kwarg=None, defaults=[])
    fn = ast.FunctionDef(name="h", args=args, body=[ast.Pass()], decorator_list=[])
    r = m.cc_funcs(H, ast.Module(body=[fn], type_ignores=[]))
    assert r["h"]["sig"] == ((("x", None),), None, (), None)
    assert r["h"]["node"] is fn


def test_syntax_error_source_not_parsable():
    with pytest.raises(SyntaxError):
        run("def (:")
