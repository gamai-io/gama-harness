"""Extracted from gama_harness (_helper_call) into gama_core.tools.helper_call; live harness context resolved at call time."""


def _helper_call(harness, cmd, **params):
    h = harness
    try:
        import gama_helper_client as _GHC
        fn = getattr(_GHC, cmd, None)
        if fn is not None and cmd in ('restart_self',):
            return fn(**params) if params else fn()
        if fn is not None and cmd in ('env_set', 'run_code', 'ping'):
            return fn(**params)
        return _GHC.call(cmd, **params)
    except Exception as e:
        return {'ok': False, 'err': 'helper: %s' % str(e)[:120]}
