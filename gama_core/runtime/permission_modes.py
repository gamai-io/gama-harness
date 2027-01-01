# -*- coding: utf-8 -*-
"""PERMISSION_MODES_V1: product permission presets on top of gama_permissions.check().

Modes: default (no override) | plan (read-only) | ask (mutating=ask) |
       acceptEdits (file edits allowed, shell/send ask) | yolo (mutating allowed; deny stays deny).

Deny from rules is NEVER loosened by a mode. Mode is read from GAMA_PERMISSION_MODE (env);
later per-session/request mode can override via caller.
"""
import os
import sys
import threading

MODES = ("default", "plan", "ask", "acceptEdits", "yolo")
_MODES_BY_SID: dict[str, str] = {}
_MODES_LOCK = threading.Lock()

_EDIT_TOOLS = {"fs_write", "fs_edit", "apply_patch", "multi_file_edit",
               "file_put", "write_file", "edit", "write", "str_replace",
               "fs_move", "fs_copy", "fs_delete", "file_delete"}
_SHELL_TOOLS = {"run", "shell", "bash", "exec", "gamashell", "sandbox_shell"}
_SEND_TOOLS = {"mail", "wa_send", "wa_send_file", "send_file", "ponuda"}
_MUTATING = _EDIT_TOOLS | _SHELL_TOOLS | _SEND_TOOLS | {
    "sql_write", "git_push", "git_pr", "mcp_add", "mcp_remove", "cache_clear",
    "office_edit", "pptx_create", "make_doc", "make_pdf", "make_xlsx", "docs_gen",
    "checkpoint", "rollback", "delete_file", "fs_delete"}


def normalize(mode):
    m = str(mode or "default").strip()
    if m in MODES:
        return m
    low = m.lower()
    if low in ("acceptedits", "accept_edits", "accept-edits", "edits"):
        return "acceptEdits"
    if low in ("plan", "ask", "yolo", "default"):
        return low
    return "default"


def set_mode(sid, mode):
    """PERMISSION_MODE_API_V1: per-session mode (in-memory, without restart)."""
    try:
        m = normalize(mode)
        s = str(sid or "")
        if not s:
            return {"ok": False, "err": "sid je obavezan"}
        with _MODES_LOCK:
            if len(_MODES_BY_SID) > 2000:
                _MODES_BY_SID.clear()
            _MODES_BY_SID[s] = m
        return {"ok": True, "sid": s, "mode": m}
    except Exception as e:
        return {"ok": False, "err": str(e)[:120]}


def clear_mode(sid):
    try:
        with _MODES_LOCK:
            _MODES_BY_SID.pop(str(sid or ""), None)
    except Exception:
        pass


def get_mode(sid):
    try:
        with _MODES_LOCK:
            return _MODES_BY_SID.get(str(sid or ""), "")
    except Exception:
        return ""


def current_mode(sid=""):
    _m = get_mode(sid) if sid else ""
    if _m:
        return normalize(_m)
    _env = str(os.environ.get("GAMA_PERMISSION_MODE", "") or "").strip()
    if _env:
        return normalize(_env)
    # SAFE_DEFAULT_2181: public desktop/external builds default to acceptEdits (file edits
    # allowed, shell/send ask) instead of yolo. Explicit GAMA_PERMISSION_MODE or rules in
    # permissions.json still take precedence; GAMA_DEFAULT_PERMISSION_MODE can override the
    # default explicitly (e.g. yolo) for an owner-controlled local install.
    try:
        if str(os.environ.get("GAMA_PRODUCT_STRICT", "0")).strip().lower() not in ("1", "true", "on", "yes"):
            if (getattr(sys, "frozen", False)
                    or str(os.environ.get("GAMA_PROFILE", "")).strip().lower() in ("", "external")
                    or str(os.environ.get("GAMA_PUBLIC", "0")).strip().lower() in ("1", "true", "on", "yes")):
                return normalize(os.environ.get("GAMA_DEFAULT_PERMISSION_MODE") or "acceptEdits")
    except Exception:
        pass
    return normalize("default")


def apply_mode(mode, tool, args, base):
    """Return decision dict (same shape as gama_permissions.check)."""
    base = dict(base or {"effect": "allow", "action": "tool", "resource": "", "rule": None})
    try:
        beff = str(base.get("effect") or "allow").lower()
        if beff == "deny":
            return base
        m = normalize(mode)
        t = str(tool or "").strip().lower()
        try:  # MODE_ALIASES_V1: same aliases as in permission engine (gama-local_write -> fs_write)
            from gama_permissions import _norm_tool as _nt
            t = _nt(t) or t
        except Exception:
            pass
        if m == "default":
            return base
        if m == "plan":
            if t in _MUTATING:
                return dict(base, effect="deny", mode=m,
                            err="PERMISSION_MODE plan: mutating alat '%s' je blokiran" % t)
            return base
        if m == "ask":
            if t in _MUTATING:
                return dict(base, effect="ask", mode=m)
            return base
        if m == "acceptEdits":
            if t in _EDIT_TOOLS:
                if beff == "ask":
                    return dict(base, effect="allow", mode=m)
                return base
            if t in _SHELL_TOOLS or t in _SEND_TOOLS:
                if beff == "allow":
                    return dict(base, effect="ask", mode=m)
            return base
        if m == "yolo":
            if beff == "ask":
                return dict(base, effect="allow", mode=m)
            return base
        return base
    except Exception:
        return base


def resolve_profile(mode=None, sid="", overrides=None):
    """Return the declarative sandbox/permission profile for a mode/sid (gama_permission_profiles)."""
    try:
        import gama_permission_profiles as _PP
        _m = normalize(mode if mode is not None else current_mode(sid))
        prof = _PP.get_profile(_m, overrides=overrides)
        return dict({"ok": True}, **prof)
    except Exception as e:
        return {"ok": False, "err": str(e)[:160], "permission_mode": normalize(mode or "default")}


def resolve_child_profile(parent_profile, kind="subagent", overrides=None):
    """Child profile that cannot escalate parent permissions (subagent/plugin inheritance)."""
    try:
        import gama_permission_profiles as _PP
        prof = _PP.child_profile(parent_profile, kind=kind, overrides=overrides)
        return dict({"ok": True}, **prof)
    except Exception as e:
        return {"ok": False, "err": str(e)[:160]}


def current_profile(sid=""):
    """Active synthetic profile first, else the profile matching the current permission mode."""
    try:
        import gama_permission_profiles as _PP
        act = _PP.get_active_profile()
        if isinstance(act, dict):
            return act
        return _PP.get_profile(current_mode(sid))
    except Exception:
        return None


def apply_profile_gate(sid, tool, args=None):
    """Evaluate the declarative profile for a tool call.

    Returns {effect, reason}. Default fs_roots (cwd) are only enforced when explicitly
    overridden (profile.fs_roots_enforced) or GAMA_PROFILE_ENFORCE_FS_ROOTS=1; the harness
    filesystem allowlist still applies to every fs_* call.
    """
    try:
        import gama_permission_profiles as _PP
        prof = current_profile(sid)
        if not isinstance(prof, dict):
            return {"effect": "allow", "reason": "no_profile"}
        d = _PP.check_tool(prof, tool, args)
        if not isinstance(d, dict):
            return {"effect": "allow", "reason": "profile_invalid"}
        if d.get("reason") == "path_outside_fs_roots" and not prof.get("fs_roots_enforced"):
            try:
                if str(os.environ.get("GAMA_PROFILE_ENFORCE_FS_ROOTS", "0")).strip().lower() not in ("1", "true", "on", "yes"):
                    # Filesystem roots are deferred to the harness, but the mode/action
                    # profile decision (plan deny, ask, acceptEdits allow, ...) still applies.
                    _prof_deferred = dict(prof)
                    _prof_deferred["fs_roots"] = [os.path.abspath(os.sep)]
                    _d_re = _PP.check_tool(_prof_deferred, tool, args)
                    if isinstance(_d_re, dict) and _d_re.get("reason") == "path_outside_fs_roots":
                        d = {"effect": "allow", "reason": "fs_roots_deferred_to_harness"}
                    else:
                        d = _d_re
                else:
                    return d
            except Exception:
                pass
        if str(d.get("effect") or "").lower() != "deny":
            _mode = str(prof.get("permission_mode") or "").strip()
            if _mode in ("acceptEdits", "default"):
                _scope = str(os.environ.get("GAMA_WORKSPACE_SCOPE", "edits") or "edits").strip().lower()
                if _scope not in ("off", "0", "false", "no", "legacy"):
                    _scope_fn = getattr(_PP, "write_paths_outside_workspace", None)
                    if callable(_scope_fn):
                        try:
                            _outside = _scope_fn(prof, tool, args)
                        except Exception:
                            return {"effect": "deny", "reason": "workspace_scope_error"}
                        if _outside:
                            return {"effect": "ask", "reason": "path_outside_workspace",
                                    "paths": _outside[:5]}
        return d
    except Exception:
        return {"effect": "deny", "reason": "profile_error"}


def child_profile_for_sid(sid="", parent_profile=None, kind="subagent", overrides=None):
    """Non-escalating child profile (subagent/plugin) from the active/current parent profile."""
    try:
        import gama_permission_profiles as _PP
        parent = parent_profile
        if not isinstance(parent, dict):
            parent = current_profile(sid)
        if not isinstance(parent, dict):
            return None
        parent = {k: v for k, v in parent.items() if k != "ok"}
        return _PP.child_profile(parent, kind=kind, overrides=overrides)
    except Exception:
        return None
