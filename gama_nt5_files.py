# -*- coding: utf-8 -*-
"""NATIVE_TOOLS_5 file helpers (pure stdlib), extracted from gama_harness."""
import hashlib
import os


def sha(path):
    try:
        with open(path, "rb") as _f:
            return hashlib.sha256(_f.read()).hexdigest()
    except Exception:
        return ""


def out_path(out, default_name, ext, out_dir, in_roots_fn):
    """Output only to allowed roots (default out_dir)."""
    _o = str(out or "").strip()
    if not _o:
        _o = os.path.join(out_dir, default_name)
    if os.path.isdir(_o):
        _o = os.path.join(_o, default_name)
    if not os.path.splitext(_o)[1]:
        _o = _o + ext
    if os.path.splitext(_o)[1].lower() != ext:
        _o = os.path.splitext(_o)[0] + ext
    _rp = in_roots_fn(_o, create=True)
    if not _rp:
        return None
    try:
        os.makedirs(os.path.dirname(_rp) or out_dir, exist_ok=True)
    except Exception:
        pass
    return _rp
