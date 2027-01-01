"""Sandbox cwd/mask policy defaults extracted from gama_harness.py (2027-01-01)."""
import os


def init_sandbox_masks(harness):
    """Initialize live harness sandbox cwd roots and mask tuples."""
    h = harness
    _gamacode_keys_FILE = h._gamacode_keys_FILE
    _SANDBOX_CWD_ROOTS = tuple(dict.fromkeys(x.strip() for x in str(
        os.environ.get("GAMA_SANDBOX_CWD_ROOTS") or
        "/tmp:/tmp/gamacode_subwt:/tmp/gama_sandbox:/tmp/bench_native:/tmp/repotest:"
        "workspace/out:workspace").split(":") if x.strip()))
    # SANDBOX_CONFINE_V2 (2026-10-23, N-01): host ~ i /home se skrivaju cijeli (tmpfs), a
    # (providers.json, harness env/json, opencode configs, vozni tokeni, backupi kljuceva).
    # explicitly chosen as cwd (SANDBOX_CWD_ROOTS) and then bound RW.
    _SANDBOX_MASK_FILES = (
        "workspace/.docker/config.json", "workspace/.netrc", "workspace/.pgpass",
        _gamacode_keys_FILE, "workspace/.bash_history", "workspace/.claude.json",
        "/etc/gama-harness.env", "/etc/gama-hc-token.env", "/etc/gama/permissions.json",
        "workspace/providers.json", "workspace/harness.json",
        "workspace/gama_secrets.py",
        "~/.gamacodecode/.env", "~/.gamacodecode/workspace/opencode_unified.jsonc",
        "~/.gamacodecode/.config/opencode/opencode.jsonc",
        "~/.gamacode/voice/token", "~/.gamacode-cognee/.env", "~/.gamacode-bus/secret",
        "/opt/searxng/.secret", "/opt/maxun/.env", "/opt/maxun/.maxun_api_key",
        "/opt/maxun/CREDENTIALS.txt",
        "~/.gamacode-remote1-backup/opencode/opencode_unified.jsonc",
        "~/.gamacode/backup/config/.gamacode_keys.env",
        "~/.gamacode/backup/config/opencode_unified.jsonc",
        "~/.gamacode/backup/site/gamai/.gumroad_token",
    )
    _SANDBOX_MASK_FILES = _SANDBOX_MASK_FILES + (
        "workspace/_sessions.json", "workspace/_sid_facts.json",
        "workspace/_ponuda_last.json", "workspace/_ponuda_hist.json",
        "workspace/harness.log", "workspace/_jobs.json",
        "session state", "workspace/_approvals.db",
        "workspace/_approvals.json",
        "workspace/_approvals.db.key",
        "workspace/_schedule.json",
        "workspace/tokens.json",
        "workspace/.claude_web_token",
        "workspace/.deepseek_web_token",
        "workspace/.gama_approval_web_token",
        "workspace/.gama_approval_web_operators.json",
        "workspace/gama_harness.py",
        "workspace/gama_policy.py",
        "workspace/gama_sigil_guard.py",
        "workspace/gama_approval.py")
    _SANDBOX_MASK_DIRS = ("~/.ssh", "workspace/.aws", "workspace/.gnupg", "workspace/.config/gcloud",
                          "workspace/.config/gh", "workspace/.kube", "workspace/.claude", "workspace/.codex",
                          "workspace/config", "workspace/.local/share/opencode",
                          "workspace/.agents")
    _SANDBOX_MASK_DIRS = _SANDBOX_MASK_DIRS + ("workspace/_changes",
                                               "workspace/_journal",
                                               "workspace/out")
    h._SANDBOX_CWD_ROOTS = _SANDBOX_CWD_ROOTS
    h._SANDBOX_MASK_FILES = _SANDBOX_MASK_FILES
    h._SANDBOX_MASK_DIRS = _SANDBOX_MASK_DIRS
