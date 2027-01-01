"""Filesystem root/deny policy defaults extracted from gama_harness.py (2027-01-01)."""
import os


def init_fs_policy(harness):
    """Initialize live harness FS roots, deny list and expanded deny paths."""
    h = harness
    WORKDIR = h.WORKDIR
    DATA_DIR = h.DATA_DIR
    _NT_ROOTS = h._NT_ROOTS
    _BENCH_BASE = h._BENCH_BASE
    _GAMA_AGENTS_DIR = h._GAMA_AGENTS_DIR
    _state_dir = h._state_dir
    _FS_EXTRA_ROOTS = tuple(x.strip() for x in str(os.environ.get("GAMA_FS_EXTRA_ROOTS") or "").split(os.pathsep) if x.strip())
    _FS_ROOTS = tuple(dict.fromkeys(tuple(_NT_ROOTS) + (WORKDIR, DATA_DIR, "/tmp", "/tmp/out", "/tmp/bench_native",
                                                       _BENCH_BASE)
                                     + _FS_EXTRA_ROOTS))
    _FS_DENY_ABS = ("/etc/gama-harness.env", "/etc/gama-hc-token", "/etc/gama-hc-token.txt",
                    "/etc/gamacode/gamacode.env", "/etc/shadow", "/etc/gshadow",
                    "~/.ssh", "workspace/.aws", "workspace/.gnupg", "workspace/.config/gcloud", "workspace/.config/gh",
                    "workspace/.docker/config.json", "workspace/.kube", "workspace/.netrc", "workspace/.pgpass", "workspace/harness.json", "workspace/providers.json", "workspace/hosts.json", "workspace/watchdog_state.json", "workspace/_approvals.json", "workspace-cluster_api/harness.json",
                    # SHELL_RC_GUARD_V1 (2026-12-15, P1-05 test): shell rc/history/config may contain
                    # tokene, alias-e i kredencijale; fs_* ih ne smije citati ni za vlasnika.
                    "workspace/.bashrc", "workspace/.bash_profile", "workspace/.profile", "workspace/.zshrc",
                    "workspace/.bash_history", "workspace/.zsh_history", "workspace/.gitconfig",
                    "workspace/.wgetrc", "workspace/.curlrc", "workspace/.viminfo", "workspace/.lesshst")
    # Tajne (harness.json, providers.json, approvals, tokeni) ostaju zabranjene.
    try:
        _deny_names = (
                "config.env", "providers.json", "harness.json", "hosts.json",
                "_sessions.json", "_sessions_meta.json", "_session_owners.json",
                "_approvals.json", "_approvals.db", "_plan_modes.json",
                "_token_ledger.db", "_schedule.json", "_sched.lock",
                "_mcp_disabled.json", "_plugins_disabled.json", "_vault.json",
                "_node_tokens.json", "harness.log", "watchdog_state.json",
                "_shares.json", "_feedback.jsonl", "_asks.json", "_todos.json",
                "_ui_tabs.json", "_session_queues.json", "_worktrees.json",
                "_conversation_archive.jsonl", "_jobs.json", "_bg_subs.json",
                "_subagents.json", "_idem", "hooks.json", "policy.json",
                "mcp_servers.json", "_mcp_oauth_tokens.json")
        _deny_roots = tuple(dict.fromkeys(
            os.path.realpath(x) for x in (WORKDIR, DATA_DIR, _state_dir())
            if x))
        _FS_DENY_ABS = _FS_DENY_ABS + tuple(
            os.path.join(_dr, _n) for _dr in _deny_roots for _n in _deny_names)
    except Exception:
        pass
    _FS_DENY_ABS = _FS_DENY_ABS + ("workspace/_approvals.db", "workspace/_schedule.json",
                                  "/tmp/opencode/ok_token.txt", "/tmp/opencode", "workspace/.kaggle",
                                  (_GAMA_AGENTS_DIR + "/memory/private"), "workspace/~/.gamacode/secrets",
                                  "workspace/hooks.json", "workspace/plugins",
                                  "workspace/gama_harness.py", "workspace/gama_hooks.py",
                                  "workspace/gama_policy.py", "workspace/gama_sigil_guard.py",
                                  "workspace/gama_permissions.py", "workspace/.gama/permissions.json",
                                  "workspace/.gama/permissions.json")
    # FS_DENY_REALPATHS_V2: expand ~/workspace entries and add common credential stores.
    try:
        _FS_DENY_ABS_EXP = []
        _wd_real_d = os.path.realpath(WORKDIR)
        for _da in _FS_DENY_ABS:
            _da = os.path.expanduser(str(_da))
            if _da.startswith("workspace/"):
                _da = os.path.join(_wd_real_d, _da[len("workspace/"):])
            elif not os.path.isabs(_da):
                _da = os.path.join(_wd_real_d, _da)
            _FS_DENY_ABS_EXP.append(os.path.realpath(_da))
        for _extra_d in ("~/.config/gh", "~/.azure", "~/.gamacode/secrets", "~/.ssh", "~/.aws", "~/.gnupg",
                         "~/.config/gcloud", "~/.kube", "~/.docker/config.json"):
            _FS_DENY_ABS_EXP.append(os.path.realpath(os.path.expanduser(_extra_d)))
        _FS_DENY_ABS = tuple(dict.fromkeys(list(_FS_DENY_ABS) + _FS_DENY_ABS_EXP))
    except Exception:
        pass
    h._FS_EXTRA_ROOTS = _FS_EXTRA_ROOTS
    h._FS_ROOTS = _FS_ROOTS
    h._FS_DENY_ABS = _FS_DENY_ABS
    h._FS_DENY_ABS_EXP = _FS_DENY_ABS_EXP
