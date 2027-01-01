"""Extracted from gama_harness (_repo_snap) into gama_core.tools.repo_snap; live harness context resolved at call time."""


def _repo_snap(harness, root):
    """BEST_CANDIDATE_SNAP_V1 (2026-12-12): snapshot the diff BEFORE a repair attempt. Repair can
    break a patch that was good (coherence collapse). Returns (diff, ok)."""
    h = harness
    subprocess = h.subprocess
    try:
        _r = subprocess.run(["git", "diff"], cwd=root, capture_output=True, text=True, timeout=60)
        if _r.returncode != 0:
            return "", False
        return (_r.stdout or ""), True
    except Exception:
        return "", False

