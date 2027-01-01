"""Batch 151: static tests for HarnessHandler methods extracted to gama_core.web.handler_methods."""
import ast
import os

import gama_core.web.handler_methods as hm

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MOD_PATH = os.path.join(ROOT, "gama_core", "web", "handler_methods.py")
HARNESS_PATH = os.path.join(ROOT, "gama_harness.py")

NAMES = ["handle", "_auth_ok", "_read_body", "do_GET", "do_POST", "do_OPTIONS",
         "_loopback_host_ok", "_method_not_allowed", "_bearer_token", "_client_token",
         "_is_loopback_client", "_private_client", "_body_dict_or_400"]
DUMMY = "_ExtractedHarnessHandlerMethods"


def _parse(path):
    with open(path, encoding="utf-8") as f:
        src = f.read()
    return src, ast.parse(src)


MOD_SRC, MOD_TREE = _parse(MOD_PATH)
H_SRC, H_TREE = _parse(HARNESS_PATH)


def _dummy():
    return next(n for n in MOD_TREE.body if isinstance(n, ast.ClassDef) and n.name == DUMMY)


def _dummy_funcs():
    return {n.name: n for n in _dummy().body if isinstance(n, ast.FunctionDef)}


def _handler_class():
    return next(n for n in H_TREE.body if isinstance(n, ast.ClassDef) and n.name == "HarnessHandler")


def _handler_funcs():
    out = {}
    for n in _handler_class().body:
        if isinstance(n, ast.FunctionDef):
            out.setdefault(n.name, []).append(n)
    return out


def test_module_docstring():
    assert ast.get_docstring(MOD_TREE)


def test_dummy_class_present_and_methods():
    assert sum(isinstance(n, ast.ClassDef) and n.name == DUMMY for n in MOD_TREE.body) == 1
    funcs = _dummy_funcs()
    assert sorted(funcs) == sorted(NAMES)
    assert len([n for n in _dummy().body if isinstance(n, ast.FunctionDef)]) == 13


def test_module_assignments():
    assigns = {}
    for n in MOD_TREE.body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            v = n.value
            assert isinstance(v, ast.Attribute) and isinstance(v.value, ast.Name) and v.value.id == DUMMY
            assert v.attr == n.targets[0].id
            assigns[n.targets[0].id] = v
    assert sorted(assigns) == sorted(NAMES)
    assert len(assigns) == 13


def test_package_first_params():
    for name, fn in _dummy_funcs().items():
        assert [a.arg for a in fn.args.args][:2] == ["harness", "self"], name


def test_representative_signatures():
    f = _dummy_funcs()
    for name in NAMES:
        if name == "_read_body":
            continue
        assert [a.arg for a in f[name].args.args] == ["harness", "self"], name
    rb = f["_read_body"]
    assert [a.arg for a in rb.args.args] == ["harness", "self", "max_bytes"]
    assert len(rb.args.defaults) == 1 and ast.literal_eval(rb.args.defaults[0]) is None


def test_runtime_attributes_exist():
    for name in NAMES:
        assert callable(getattr(hm, name)), name


def test_harness_wrappers_exist_and_delegate():
    funcs = _handler_funcs()
    for name in NAMES:
        assert name in funcs, name
        assert len(funcs[name]) == 1, "duplicate definition: " + name
        fn = funcs[name][0]
        params = [a.arg for a in fn.args.args]
        if name == "_read_body":
            assert params == ["self", "max_bytes"]
            assert len(fn.args.defaults) == 1 and ast.literal_eval(fn.args.defaults[0]) is None
        else:
            assert params == ["self"], name
            assert not fn.args.defaults
        body = [s for s in fn.body if not (isinstance(s, ast.Expr) and isinstance(getattr(s, "value", None), ast.Constant))]
        assert len(body) == 1 and isinstance(body[0], ast.Return), name
        call = body[0].value
        assert isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
        assert call.func.id == name + "_core", name
        assert ast.unparse(call.args[0]) == "sys.modules[__name__]"
        assert isinstance(call.args[1], ast.Name) and call.args[1].id == "self"
        if name == "_read_body":
            assert len(call.args) == 2
            assert [(k.arg, ast.unparse(k.value)) for k in call.keywords] == [("max_bytes", "max_bytes")]
        else:
            assert len(call.args) == 2 and not call.keywords


def test_imports_present():
    imported = {}
    for n in H_TREE.body:
        if isinstance(n, ast.ImportFrom) and n.module == "gama_core.web.handler_methods":
            for a in n.names:
                imported[a.name] = a.asname
    assert sorted(imported) == sorted(NAMES)
    for name in NAMES:
        assert imported[name] == name + "_core", name


def test_no_duplicate_definitions_in_harness():
    top = [n.name for n in H_TREE.body if isinstance(n, ast.FunctionDef)]
    for name in NAMES:
        assert name not in top, name
    assert sum(isinstance(n, ast.ClassDef) and n.name == "HarnessHandler" for n in H_TREE.body) == 1
    for name, defs in _handler_funcs().items():
        if name in NAMES:
            assert len(defs) == 1, name
