"""Extracted from gama_harness (_plugin_signature) into gama_core.plugins.plugin_signature; live harness context resolved at call time."""


def _plugin_signature(harness):
    """Cheap signature of plugin directory/manifest/disabled file (without reading content)."""
    h = harness
    PLUGIN_DIR = h.PLUGIN_DIR
    _PLUGINS_DISABLED_PATH = h._PLUGINS_DISABLED_PATH
    os = h.os
    _entries = ()
    try:
        _entries = tuple(sorted(os.listdir(PLUGIN_DIR)))
    except FileNotFoundError:
        _entries = ("__nodir__",)
    except Exception as _e:
        _entries = ("__direrr__:%s" % type(_e).__name__,)
    _parts = [str(PLUGIN_DIR), str(_PLUGINS_DISABLED_PATH), _entries]
    for _name in _entries:
        if _name.startswith("__"):
            continue
        try:
            _pdir = os.path.join(PLUGIN_DIR, _name)
            if not os.path.isdir(_pdir):
                continue
            _mfp = os.path.join(_pdir, "plugin.json")
            if not os.path.isfile(_mfp):
                continue
            _st = os.stat(_mfp)
            _parts.append((_name, _st.st_mtime_ns, _st.st_size))
        except Exception as _e:
            _parts.append((_name, "err", type(_e).__name__))
    try:
        _st = os.stat(_PLUGINS_DISABLED_PATH)
        _parts.append(("__disabled__", _st.st_mtime_ns, _st.st_size))
    except FileNotFoundError:
        _parts.append(("__disabled__", None, None))
    except Exception as _e:
        _parts.append(("__disabled__", "err", type(_e).__name__))
    return tuple(_parts)

