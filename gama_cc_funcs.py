"""Extracted from gama_harness (gama_cc_funcs); live harness context resolved at call time."""


def cc_funcs(harness, tree):
    h = harness
    import ast as _ast
    _out, _stack = {}, []

    def _sig(n):
        _a = n.args
        _pos = list(_a.posonlyargs) + list(_a.args)
        _defs = list(_a.defaults)
        _off = len(_pos) - len(_defs)
        _posk = []
        for _i, _x in enumerate(_pos):
            _d = _defs[_i - _off] if _i >= _off else None
            _posk.append((_x.arg, _ast.dump(_d) if _d is not None else None))
        _kw = [(_x.arg, _ast.dump(_d) if _d is not None else None)
               for _x, _d in zip(list(_a.kwonlyargs), list(_a.kw_defaults))]
        return (tuple(_posk), (_a.vararg.arg if _a.vararg else None), tuple(_kw),
                (_a.kwarg.arg if _a.kwarg else None))

    def _walk(node):
        for _ch in _ast.iter_child_nodes(node):
            if isinstance(_ch, (_ast.FunctionDef, _ast.AsyncFunctionDef)):
                _q = ".".join(_stack + [_ch.name])
                _out[_q] = {"sig": _sig(_ch), "node": _ch, "dump": _ast.dump(_ch)}
                _stack.append(_ch.name)
                _walk(_ch)
                _stack.pop()
            elif isinstance(_ch, _ast.ClassDef):
                _stack.append(_ch.name)
                _walk(_ch)
                _stack.pop()
            else:
                _walk(_ch)

    _walk(tree)
    return _out


