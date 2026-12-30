# -*- coding: utf-8 -*-
"""NATIVE_TOOLS_3 JSON store helpers (pure stdlib), extracted from gama_harness."""
import json
import os
import time


def load(path, default=None, log_fn=None):
    """Tolerant JSON read; always returns dict. Parse error -> original saved as .corrupt."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as _f:
            _d = json.load(_f)
        return _d if isinstance(_d, dict) else dict(default or {})
    except Exception:
        try:
            if os.path.exists(path):
                os.replace(path, "%s.corrupt.%d" % (path, int(time.time())))
                if log_fn:
                    log_fn("NT3_LOAD_CORRUPT_V1: %s -> .corrupt" % path, "warning")
        except Exception:
            pass
        return dict(default or {})


def save(path, data, log_fn=None):
    """Atomically write JSON (tmp + os.replace, mode 0600)."""
    _tmp = "%s.tmp.%d" % (path, os.getpid())
    try:
        with open(_tmp, "w", encoding="utf-8") as _f:
            json.dump(data, _f, ensure_ascii=False, indent=1)
        try:
            os.chmod(_tmp, 0o600)
        except Exception:
            pass
        os.replace(_tmp, path)
        return True
    except Exception as _e:
        try:
            os.path.exists(_tmp) and os.remove(_tmp)
        except Exception:
            pass
        if log_fn:
            log_fn("nt3 save %s: %s" % (path, str(_e)[:120]), "warning")
        return False
