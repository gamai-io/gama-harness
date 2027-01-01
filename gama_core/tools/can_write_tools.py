"""Extracted from gama_harness (_can_write_tools) into gama_core.tools.can_write_tools; live harness context resolved at call time."""


def _can_write_tools(harness):
    """True if the current toolset allows file writes/edits (restricted subagents: False)."""
    h = harness
    _toolset_allowed = h._toolset_allowed
    try:
        return any(_toolset_allowed(n) for n in (
            "fs_write", "fs_edit", "apply_patch", "multi_file_edit", "write_file", "file_put"))
    except Exception:
        return True

