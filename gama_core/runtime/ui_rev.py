"""Extracted from gama_harness (_ui_rev) into gama_core.runtime.ui_rev; live harness context resolved at call time."""


def _ui_rev(harness):
    h = harness
    _UI_DIR = h._UI_DIR
    os = h.os
    try:
        import hashlib as _hl
        _h = _hl.sha1()
        for _fn in ("index.html", "app.js", "clean.css", "mobile.css", "pwa.css", "style.css",
                    "opencode.css", "polish.css", "theme-boot.js", "i18n.js", "pwa.js", "live-panels.js", "vendor/xterm.css"):
            try:
                _st = os.stat(os.path.join(_UI_DIR, _fn))
                _h.update(("%s:%d:%d;" % (_fn, int(_st.st_mtime_ns), int(_st.st_size))).encode("utf-8"))
            except Exception:
                _h.update(("%s:missing;" % _fn).encode("utf-8"))
        return _h.hexdigest()[:16]
    except Exception:
        return ""

