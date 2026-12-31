"""Extracted from gama_harness (gama_file_put_blocked); live harness context resolved at call time."""


def file_put_blocked(harness, path, local=True):
    """FILE_PUT_GUARD_V1: same secret/deny checks as file_get, plus symlink rejection locally."""
    h = harness
    _FS_DENY_ABS = h._FS_DENY_ABS
    _FS_DENY_SEG = h._FS_DENY_SEG
    _fs_deny_name = h._fs_deny_name
    _local_file_blocked = h._local_file_blocked
    os = h.os
    try:
        _raw = os.path.expanduser(str(path or "")) if local else str(path or "")
        if not str(_raw).strip():
            return "empty path"
        _cands = {str(path or ""), str(_raw)}
        if local:
            _abs = os.path.abspath(_raw)
            _cands.add(os.path.normpath(_abs))
            try:
                _rp = os.path.realpath(_abs)
                _cands.add(_rp)
            except Exception:
                _rp = _abs
            # reject symlinked final file or symlinked path components (allow platform root aliases)
            try:
                _cur = os.path.sep
                for _part in [x for x in _abs.split(os.path.sep) if x]:
                    _cur = os.path.join(_cur, _part)
                    if os.path.islink(_cur) and _cur not in ("/tmp", "/var", "/etc"):
                        return "symlinked path component is not allowed"
            except Exception:
                pass
        else:
            import posixpath as _pp
            _cands.add(_pp.normpath(_raw))
        if _local_file_blocked(_raw):
            return "writing secrets is not allowed"
        _base = os.path.basename(str(_raw).replace("\\", "/").rstrip("/")).lower()
        if _base in {
            "providers.json", "harness.json", "hosts.json", "config.env", "tokens.json",
            "token.json", "_sessions.json", "_sessions_meta.json", "_session_owners.json",
            "_approvals.json", "_approvals.db", "_schedule.json", "_shares.json",
            "_mcp_oauth_tokens.json", "_node_tokens.json", "_vault.json", "_jobs.json",
            "_bg_subs.json", "_subagents.json", "harness.log", "watchdog_state.json",
            "_token_ledger.db", "_mcp_disabled.json", "_plugins_disabled.json", "_todos.json",
            "_asks.json", "_feedback.jsonl", "_ui_tabs.json", "_session_queues.json",
            "_worktrees.json", "_conversation_archive.jsonl", "policy.json", "hooks.json",
            "mcp_servers.json", "sigil_control_token", "providers.json",
        }:
            return "writing secrets is not allowed"
        for _c in _cands:
            _cs = str(_c or "")
            if not _cs:
                continue
            if _cs in _FS_DENY_ABS or any(_cs == _x or _cs.startswith(str(_x).rstrip("/") + "/") for _x in _FS_DENY_ABS):
                return "writing secrets is not allowed"
            if any(_seg in _FS_DENY_SEG for _seg in _cs.replace("\\", "/").split("/") if _seg):
                return "writing secrets is not allowed"
            if _fs_deny_name(_cs):
                return "writing secrets is not allowed"
        return ""
    except Exception:
        return "path validation failed"


