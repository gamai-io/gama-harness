"""Extracted from gama_harness (_nt4_json_save) into gama_core.tools.nt4_json_save; live harness context resolved at call time."""


def _nt4_json_save(harness, path, data, mode=None):
    h = harness
    json = h.json
    os = h.os
    try:
        _tmp = path + ".tmp"
        with open(_tmp, "w", encoding="utf-8") as _f:
            json.dump(data, _f, ensure_ascii=False, indent=1)
        os.replace(_tmp, path)
        if mode is not None:
            try:
                os.chmod(path, mode)
            except Exception:
                pass
        return True
    except Exception:
        return False

