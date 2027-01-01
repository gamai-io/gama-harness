"""Extracted from gama_harness (_sandbox_required_block) into gama_core.security.sandbox_required_block; live harness context resolved at call time."""


def _sandbox_required_block(harness, cmd="", cwd="", reason=""):
    """SANDBOX_REQUIRED_V1: fail-closed result when GAMA_REQUIRE_SANDBOX=1 and no sandbox is used."""
    h = harness
    log = h.log
    _why = reason or "no OS sandbox wrapper (bwrap/srt) available or sandbox disabled/bypassed"
    _msg = (
        "GAMA_REQUIRE_SANDBOX=1: unsandboxed shell execution is blocked (%s). "
        "Plain shell/run requires an OS sandbox. Install/enable bwrap, keep GAMA_SANDBOX_EXEC "
        "enabled (not 0/off), do not set GAMA_SANDBOX_BYPASS, and do not rely on the "
        "owner/superadmin/no-limit unsandboxed path; or unset GAMA_REQUIRE_SANDBOX. "
        "Use sandbox_shell explicitly for a sandboxed command." % _why
    )
    try:
        log("SANDBOX_REQUIRED_V1: blokiran local_shell (%s) cmd=%s" % (_why, str(cmd or "")[:120]), "warn")
    except Exception:
        pass
    return {"ok": False, "blocked": "sandbox_required", "err": _msg, "node": "local",
            "cwd": str(cwd or ""), "sandboxed": False, "command": str(cmd or "")[:200]}

