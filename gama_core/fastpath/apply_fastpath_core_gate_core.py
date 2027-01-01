"""Extracted from gama_harness (_apply_fastpath_core_gate_core) into gama_core.fastpath.apply_fastpath_core_gate_core; live harness context resolved at call time."""


def _apply_fastpath_core_gate_core(harness):
    """Disable every try_fast_* that is not in _FASTPATH_CORE (return None = 'not handled')."""
    h = harness
    _FASTPATH_CORE = h._FASTPATH_CORE
    _external_profile = h._external_profile
    log = h.log
    os = h.os
    try:
        _pub_ext = False
        try:
            _pub_ext = bool(_external_profile())
        except Exception:
            _pub_ext = False
        if (not _pub_ext) and str(os.environ.get("GAMA_FASTPATH_CORE_ONLY", "1")).strip().lower() in ("0", "false", "off", "no"):
            return
        _g = vars(harness)
        _off = []
        for _n, _v in list(_g.items()):
            if (_n.startswith("try_fast_") and not _n.endswith("_core")
                    and callable(_v) and ((_pub_ext) or (_n not in _FASTPATH_CORE))):
                _g[_n] = (lambda _f: (lambda *a, **k: None))(_v)
                _off.append(_n)
        try:
            vars(harness)["_FASTPATH_DISABLED"] = sorted(_off)
        except Exception:
            pass
        try:
            if not _external_profile():
                log("FASTPATH_CORE_V1: aktivno %d, ugaseno %d precica%s" % (
                    len(_FASTPATH_CORE), len(_off), (" -> " + ", ".join(sorted(_off)[:12])) if _off else ""))
        except Exception:
            pass
    except Exception:
        pass

