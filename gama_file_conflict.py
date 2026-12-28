# -*- coding: utf-8 -*-
"""SWARM_FILE_CONFLICT_V1 (jcode-inspired): non-blocking cross-session file conflict warnings.

The registry remembers only metadata (sid, real path, sha256, mtime_ns, kind, ts) and
never file contents. It is thread-safe, bounded to MAX_ENTRIES entries (lazy LRU prune)
and disabled when GAMA_FILE_CONFLICT=0/false/off/no.
"""
from __future__ import annotations

import hashlib
import os
import threading
import time
from collections import OrderedDict

MAX_ENTRIES = 5000
_MAX_ENTRIES = MAX_ENTRIES

_DISABLED_VALUES = ("0", "false", "off", "no", "disabled")

_LOCK = threading.RLock()
# (sid, realpath) -> {sid, path, sha, mtime_ns, kind, ts}
_REG: OrderedDict[tuple[str, str], dict] = OrderedDict()


def enabled() -> bool:
    """Return True unless GAMA_FILE_CONFLICT explicitly disables the feature."""
    try:
        return str(os.environ.get("GAMA_FILE_CONFLICT", "1")).strip().lower() not in _DISABLED_VALUES
    except Exception:
        return True


def _sid_str(sid) -> str:
    try:
        value = str(sid or "").strip()
    except Exception:
        value = ""
    return value or "default"


def _realpath(path) -> str:
    try:
        raw = str(path or "").strip()
        if not raw:
            return ""
        return os.path.realpath(os.path.expanduser(raw))
    except Exception:
        return str(path or "")


def _disk_info(path, need_sha: bool = True):
    """Return (sha256_or_None, mtime_ns_or_None) for path; never raises."""
    try:
        st = os.stat(path)
    except Exception:
        return None, None
    mtime_ns = getattr(st, "st_mtime_ns", None)
    if mtime_ns is None:
        try:
            mtime_ns = int(st.st_mtime * 1_000_000_000)
        except Exception:
            mtime_ns = None
    if not need_sha:
        return None, mtime_ns
    try:
        digest = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest(), mtime_ns
    except Exception:
        return None, mtime_ns


def _note(kind: str, sid, path, sha=None):
    if not enabled():
        return None
    real = _realpath(path)
    if not real:
        return None
    sha_value = str(sha) if sha is not None else None
    disk_sha, mtime_ns = _disk_info(real, need_sha=(sha_value is None))
    if sha_value is None:
        sha_value = disk_sha
    rec = {
        "sid": _sid_str(sid),
        "path": real,
        "sha": sha_value,
        "mtime_ns": mtime_ns,
        "kind": kind,
        "ts": time.time(),
    }
    key = (rec["sid"], real)
    with _LOCK:
        if key in _REG:
            del _REG[key]
        _REG[key] = rec
        while len(_REG) > MAX_ENTRIES:
            _REG.popitem(last=False)
    return rec


def note_read(sid, path, sha=None):
    """Record that sid read path (sha256/mtime_ns only, no contents)."""
    return _note("read", sid, path, sha=sha)


def note_write(sid, path, sha=None):
    """Record that sid wrote path (writer identity + sha256/mtime_ns only)."""
    return _note("write", sid, path, sha=sha)


def check_write(sid, path, new_sha=None):
    """Check whether path changed on disk since this sid's last note_read/note_write.

    Returns {conflict, warning, other_sids, expected_sha, current_sha, mtime_changed}.
    Non-blocking by design: callers decide whether to surface warning.
    """
    result = {
        "conflict": False,
        "warning": None,
        "other_sids": [],
        "expected_sha": None,
        "current_sha": None,
        "mtime_changed": False,
    }
    if not enabled():
        return result
    real = _realpath(path)
    if not real:
        return result
    current_sha, current_mtime = _disk_info(real, need_sha=True)
    result["current_sha"] = current_sha
    sid_s = _sid_str(sid)
    with _LOCK:
        rec = _REG.get((sid_s, real))
        if rec is None:
            # No prior read/write for this session: never warn.
            return result
        expected_sha = rec.get("sha")
        expected_mtime = rec.get("mtime_ns")
        mtime_changed = bool(expected_mtime is not None and current_mtime != expected_mtime)
        others = set()
        for (osid, opath), orec in _REG.items():
            if opath != real or osid == sid_s:
                continue
            if orec.get("kind") != "write":
                continue
            # druga sesija je krivac samo ako je pisala POSLIJE naseg citanja/upisa i sha se razlikuje
            newer = float(orec.get("ts") or 0.0) > float(rec.get("ts") or 0.0)
            if newer and orec.get("sha") != expected_sha:
                others.add(osid)
    content_changed = current_sha != expected_sha
    conflict = bool(content_changed or mtime_changed)
    warning = None
    if conflict:
        details = []
        if others:
            details.append("other_sids=" + ",".join(sorted(others)[:5]))
        else:
            details.append("external_change")
        if expected_sha and current_sha:
            details.append("sha %s->%s" % (expected_sha[:12], current_sha[:12]))
        elif expected_sha and not current_sha:
            details.append("file_deleted")
        elif not expected_sha and current_sha:
            details.append("file_created")
        if not content_changed and mtime_changed:
            details.append("mtime_changed")
        if new_sha is not None:
            details.append("new_sha=%s" % str(new_sha)[:12])
        base = os.path.basename(real) or real
        warning = (
            "FILE_CONFLICT_V1: %s je promijenjen poslije tvog zadnjeg citanja/upisa (%s). "
            "Procitao si staru verziju; procitaj ponovo prije upisa." % (base, "; ".join(details))
        )
    result.update(
        {
            "conflict": conflict,
            "warning": warning,
            "other_sids": sorted(others),
            "expected_sha": expected_sha,
            "current_sha": current_sha,
            "mtime_changed": mtime_changed,
        }
    )
    return result


def reset():
    """Clear the registry (tests / explicit reset)."""
    with _LOCK:
        _REG.clear()


def registry_size() -> int:
    """Current number of registry entries (bounded by MAX_ENTRIES)."""
    with _LOCK:
        return len(_REG)
