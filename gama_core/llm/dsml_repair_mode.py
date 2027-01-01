"""Extracted from gama_harness (_dsml_repair_mode) into gama_core.llm.dsml_repair_mode; live harness context resolved at call time."""


def _dsml_repair_mode(harness, out):
    """DSML_POLICY_V3 (2026-12-29): never fake success; never rerun side-effect tools.

    If successful mutating/exec tools already ran, scrub the DSML text (do not replay the turn).
    Otherwise retry with a tool-capable agent; if retry fails the caller returns an honest partial.
    """
    h = harness
    _has_dsml = h._has_dsml
    try:
        if not isinstance(out, dict):
            return "none"
        if not _has_dsml(out.get("say")):
            return "none"
        try:
            _side = {"fs_write", "fs_edit", "apply_patch", "multi_file_edit", "file_put", "write_file",
                     "run", "shell", "bash", "test_run", "mail", "mail_draft", "wa_send", "wa_send_file",
                     "send_file", "make_doc", "make_pdf", "make_xlsx", "sql_write", "hc", "fleet", "subagent"}
            try:
                _side |= set(vars(harness).get("_MUTATING") or ()) | set(vars(harness).get("_MUTATING_SHELL") or ())
            except Exception:
                pass
            if any(isinstance(t, dict) and t.get("ok") and str(t.get("tool") or "") in _side
                   for t in (out.get("trajectory") or [])):
                return "scrub"
        except Exception:
            pass
        return "retry"
    except Exception:
        return "retry"

