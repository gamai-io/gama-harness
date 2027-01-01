"""Extracted from gama_harness (_otel_end) into gama_core.runtime.otel_end; live harness context resolved at call time."""


def _otel_end(harness, cm, sp, attributes=None, exc=None):
    h = harness
    try:
        if isinstance(sp, dict) and isinstance(sp.get("attributes"), dict) and attributes:
            sp["attributes"].update(attributes)
        if cm is not None:
            if exc is None:
                cm.__exit__(None, None, None)
            else:
                cm.__exit__(type(exc), exc, getattr(exc, "__traceback__", None))
    except Exception:
        pass

