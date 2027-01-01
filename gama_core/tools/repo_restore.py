"""Extracted from gama_harness (_repo_restore) into gama_core.tools.repo_restore; live harness context resolved at call time."""


def _repo_restore(harness, root, diff):
    """Restore the repo to the snapshotted diff. Returns True if it succeeded."""
    h = harness
    subprocess = h.subprocess
    try:
        if not str(diff or "").strip():
            return False
        subprocess.run(["git", "checkout", "--", "."], cwd=root, capture_output=True, timeout=120)
        _a = subprocess.run(["git", "apply", "-"], cwd=root, input=diff, text=True,
                            capture_output=True, timeout=120)
        return _a.returncode == 0
    except Exception:
        return False

