# -*- coding: utf-8 -*-
"""Exact-prefix prompt-cache discipline helper (stdlib only).

Tracks the stable leading system-message prefix (+ optional tool signature) across
agent-loop steps. If the prefix changes mid-session, the prompt cache is cold; the
caller can reset cache health and emit a diagnostic event.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import tempfile
import time

__all__ = ["prefix_messages", "prefix_fingerprint", "PrefixGuard",
           "snapshot_enabled", "apply_snapshot", "clear_snapshot", "snapshot_path"]

_SNAP_ENV_OFF = ("0", "false", "off", "no")
_SNAP_MAX_PREFIX_BYTES = 512 * 1024
_SNAP_MAX_FILES = 300


def prefix_messages(messages):
    """Leading contiguous system messages (the stable cacheable prefix)."""
    out = []
    for m in messages or []:
        if isinstance(m, dict) and str(m.get("role") or "") == "system":
            out.append({"role": "system", "content": str(m.get("content") or "")})
        else:
            break
    return out


def _tools_sig(tools):
    items = []
    for t in tools or []:
        if isinstance(t, dict):
            fn = t.get("function") if isinstance(t.get("function"), dict) else t
            n = str(fn.get("name") or "")
            if n:
                params = fn.get("parameters")
                if params is None:
                    params = fn.get("inputSchema")
                items.append({"name": n,
                              "description": str(fn.get("description") or ""),
                              "parameters": params if isinstance(params, (dict, list)) else {}})
    # dedupe by canonical JSON; schema/description changes must invalidate the prefix cache too
    seen = {}
    for it in items:
        seen[json.dumps(it, ensure_ascii=False, sort_keys=True, separators=(",", ":"))] = it
    return sorted(seen.values(), key=lambda x: (x["name"], json.dumps(x, sort_keys=True)))


def prefix_fingerprint(messages, tools=None):
    prefix = prefix_messages(messages)
    raw = json.dumps({"prefix": prefix, "tools": _tools_sig(tools)},
                     ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8", "replace")).hexdigest()[:32]


class PrefixGuard:
    """Observe messages each step; report when the exact prefix changed."""

    def __init__(self, tools=None):
        self.tools = tools or []
        self.initial = None
        self.last = None
        self.changes = 0

    def reset(self, messages=None, tools=None):
        if tools is not None:
            self.tools = tools
        fp = prefix_fingerprint(messages or [], self.tools)
        self.initial = fp
        self.last = fp
        return fp

    def observe(self, messages, tools=None):
        if tools is not None:
            self.tools = tools
        fp = prefix_fingerprint(messages, self.tools)
        first = self.last is None
        changed = (not first) and (fp != self.last)
        if first:
            self.initial = fp
            self.last = fp
        elif changed:
            self.changes += 1
            self.last = fp
        return {"first": first, "changed": changed, "fingerprint": fp,
                "initial": self.initial, "changes": self.changes}


def snapshot_enabled():
    """Prompt snapshot is on by default; GAMA_PROMPT_SNAPSHOT=off disables it."""
    try:
        v = str(os.environ.get("GAMA_PROMPT_SNAPSHOT", "1") or "1").strip().lower()
        return v not in _SNAP_ENV_OFF
    except Exception:
        return True


def _snapshot_dir():
    d = str(os.environ.get("GAMA_PROMPT_SNAPSHOT_DIR") or "").strip()
    if not d:
        d = os.path.expanduser("~/.gamacode/prompt_snapshots")
    return os.path.expanduser(d)


def _snapshot_key(sid):
    return hashlib.sha256(str(sid or "").encode("utf-8", "replace")).hexdigest()[:32]


def snapshot_path(sid):
    return os.path.join(_snapshot_dir(), _snapshot_key(sid) + ".json")


def _safe_mode_context():
    try:
        import gama_safemode as _sfm
        return "1" if _sfm.safe_mode_enabled() else "0"
    except Exception:
        return "0"


def _load_snapshot(path, sid=None):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        if not isinstance(d, dict):
            return None
        if int(d.get("version") or 0) != 1:
            return None
        if not isinstance(d.get("prefix"), list) or not d.get("fingerprint"):
            return None
        if not d.get("tools_hash"):
            return None
        if sid is not None and d.get("sid_hash") != _snapshot_key(sid):
            return None
        return d
    except Exception:
        return None


def _prune_snapshots(d, keep_path):
    try:
        files = [os.path.join(d, x) for x in os.listdir(d) if x.endswith(".json")]
        if len(files) <= _SNAP_MAX_FILES:
            return
        files.sort(key=lambda p: (os.path.getmtime(p), p))
        for p in files[:max(0, len(files) - _SNAP_MAX_FILES)]:
            if os.path.realpath(p) == os.path.realpath(keep_path):
                continue
            try:
                os.remove(p)
            except Exception:
                pass
    except Exception:
        pass


def _save_snapshot(path, data):
    d = os.path.dirname(path)
    try:
        os.makedirs(d, mode=0o700, exist_ok=True)
        try:
            os.chmod(d, 0o700)
        except Exception:
            pass
        tmp = None
        try:
            fd, tmp = tempfile.mkstemp(prefix=".snap-", dir=d)
            os.chmod(tmp, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
            os.replace(tmp, path)
            try:
                os.chmod(path, 0o600)
            except Exception:
                pass
        finally:
            if tmp and os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except Exception:
                    pass
        _prune_snapshots(d, path)
        return True
    except Exception:
        return False


def _is_compaction(messages):
    try:
        for m in messages or []:
            if not isinstance(m, dict):
                continue
            c = m.get("content")
            if isinstance(c, str):
                head = c.lstrip()[:24]
                if head.startswith("SAZETAK") or head.startswith("[compact]"):
                    return True
            elif isinstance(c, list):
                for part in c[:2]:
                    if isinstance(part, dict) and isinstance(part.get("text"), str):
                        head = part["text"].lstrip()[:24]
                        if head.startswith("SAZETAK") or head.startswith("[compact]"):
                            return True
    except Exception:
        pass
    return False


def _tools_hash(tools):
    raw = json.dumps(_tools_sig(tools), ensure_ascii=False, sort_keys=True,
                     separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8", "replace")).hexdigest()[:32]


def clear_snapshot(sid):
    try:
        p = snapshot_path(sid)
        if os.path.isfile(p):
            os.remove(p)
            return True
    except Exception:
        pass
    return False


def apply_snapshot(sid, messages, tools=None, context_key="", reset=False):
    """Keep the first-seen system prefix stable per session (cache reuse on resume).

    Returns ``(messages_out, info)``. The stored prefix is only used when the
    tool signature hash and context key (model/mode/profile/safe-mode) match;
    compaction markers, tool changes or context changes recapture the snapshot.
    Never raises; on any error returns the original messages.
    """
    try:
        if not isinstance(messages, list) or not messages:
            return messages, {"active": False, "action": "empty"}
        if not sid or not snapshot_enabled():
            return messages, {"active": False, "action": "disabled"}
        prefix = prefix_messages(messages)
        if not prefix:
            return messages, {"active": False, "action": "no_prefix"}
        # Preserve full leading system message dicts (extra fields, block/list content)
        try:
            prefix_raw = copy.deepcopy(messages[:len(prefix)])
        except Exception:
            prefix_raw = [{"role": "system", "content": str(x.get("content") or "")}
                          for x in prefix]
        ck = "%s|sf=%s" % (str(context_key or ""), _safe_mode_context())
        th = _tools_hash(tools)
        cur_fp = prefix_fingerprint(messages, tools)
        p = snapshot_path(sid)
        snap = None if reset else _load_snapshot(p, sid=sid)
        comp = _is_compaction(messages)
        if (comp and snap and snap.get("tools_hash") == th
                and snap.get("context_key") == ck
                and snap.get("fingerprint") == cur_fp
                and snap.get("prefix") == prefix_raw):
            return messages, {"active": True, "action": "unchanged",
                              "fingerprint": cur_fp, "session": _snapshot_key(sid)}
        action = None
        if comp:
            action = "reset_compaction"
        elif not snap:
            action = "created"
        elif snap.get("tools_hash") != th:
            action = "reset_tools"
        elif snap.get("context_key") != ck:
            action = "reset_context"
        if action:
            raw = json.dumps(prefix_raw, ensure_ascii=False, default=str)
            if len(raw.encode("utf-8", "replace")) > _SNAP_MAX_PREFIX_BYTES:
                return messages, {"active": False, "action": "too_large",
                                  "fingerprint": cur_fp}
            saved = _save_snapshot(p, {
                "version": 1,
                "sid_hash": _snapshot_key(sid),
                "context_key": ck,
                "tools_hash": th,
                "fingerprint": cur_fp,
                "prefix": prefix_raw,
                "created_ts": int(time.time()),
            })
            return messages, {"active": bool(saved), "action": action if saved else "save_failed",
                              "fingerprint": cur_fp, "session": _snapshot_key(sid)}
        if snap.get("fingerprint") == cur_fp and snap.get("prefix") == prefix_raw:
            return messages, {"active": True, "action": "unchanged",
                              "fingerprint": cur_fp, "session": _snapshot_key(sid)}
        saved_prefix = [copy.deepcopy(x) for x in (snap.get("prefix") or [])
                        if isinstance(x, dict) and str(x.get("role") or "") == "system"]
        if not saved_prefix:
            return messages, {"active": True, "action": "unchanged",
                              "fingerprint": cur_fp, "session": _snapshot_key(sid)}
        out = saved_prefix + list(messages[len(prefix):])
        return out, {"active": True, "action": "restored",
                     "fingerprint": cur_fp,
                     "saved_fingerprint": snap.get("fingerprint"),
                     "session": _snapshot_key(sid)}
    except Exception:
        return messages, {"active": False, "action": "error"}
