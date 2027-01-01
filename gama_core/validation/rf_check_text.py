"""Extracted from gama_harness (_rf_check_text) into gama_core.validation.rf_check_text; live harness context resolved at call time."""


def _rf_check_text(harness, text, path):
    """RF_BASELINE_V1: diagnostics for GIVEN text (written to temp file then deleted)."""
    h = harness
    _rf_check = h._rf_check
    os = h.os
    _tmp = ""
    try:
        import tempfile as _tf
        _dir = _tf.mkdtemp(prefix="rfb_")
        _tmp = os.path.join(_dir, "base.py")
        with open(_tmp, "w", encoding="utf-8", errors="replace") as _f:
            _f.write(str(text or ""))
        _e = _rf_check(_tmp)
        return list(_e or [])
    except Exception:
        return []
    finally:
        try:
            if _tmp and os.path.isfile(_tmp):
                os.remove(_tmp)
                os.rmdir(os.path.dirname(_tmp))
        except Exception:
            pass

