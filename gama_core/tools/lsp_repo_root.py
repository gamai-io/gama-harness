"""Extracted from gama_harness (_lsp_repo_root) into gama_core.tools.lsp_repo_root; live harness context resolved at call time."""


def _lsp_repo_root(harness, path):
    """Nearest parent with .git (or dirname of file) — for references outside a single file."""
    h = harness
    os = h.os
    try:
        d = path if os.path.isdir(path) else os.path.dirname(path)
        d = os.path.realpath(d)
        cur = d
        _broad = ("/", "/tmp", "/var/tmp", "~", "/home", "/opt", "/usr", "/var")
        for _ in range(12):
            if os.path.exists(os.path.join(cur, ".git")) and cur not in _broad:
                return cur
            nxt = os.path.dirname(cur)
            if nxt == cur:
                break
            cur = nxt
        return d
    except Exception:
        return path or ""

