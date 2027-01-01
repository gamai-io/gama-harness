"""Extracted from gama_harness (_exec_ro_one) into gama_core.tools.exec_ro_one; live harness context resolved at call time."""


def _exec_ro_one(harness, name, args):
    h = harness
    _MUTATING = h._MUTATING
    _SELFHEAL = h._SELFHEAL
    _exec_tool_timed = h._exec_tool_timed
    _ro_canon = h._ro_canon
    _tool_tmo = h._tool_tmo
    if _SELFHEAL is not None and str(name) not in _MUTATING and _ro_canon(name) not in _MUTATING:
        try:
            return _SELFHEAL.run_tool(name, args, exec_fn=lambda n, a: _exec_tool_timed(n, a, _tool_tmo(n, a)))
        except Exception:
            pass
    return _exec_tool_timed(name, args, _tool_tmo(name, args))

