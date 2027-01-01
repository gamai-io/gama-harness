"""Extracted from gama_harness (_external_sandbox_gate) into gama_core.security.external_sandbox_gate; live harness context resolved at call time."""


def _external_sandbox_gate(harness, name, args):
    """EXTERNAL_SANDBOX_GATE_V2: blocks explicit sandbox=false / disabled sandbox in external profile.
    On platforms without bwrap/srt (Windows/macOS desktop) the product intentionally falls back
    to the local user shell with a scrubbed environment and shell_policy/approval gates."""
    h = harness
    _external_profile = h._external_profile
    _sandbox_level = h._sandbox_level
    _sandbox_mode = h._sandbox_mode
    log = h.log
    try:
        if not _external_profile():
            return None
        _n = str(name or "")
        if _n not in ("run", "shell", "bash", "exec", "gamashell", "sandbox_shell", "code_mode"):
            return None
        if isinstance(args, dict) and args.get("sandbox") is False:
            return {"ok": False, "blocked": "external_sandbox", "tool": _n,
                    "err": "EXTERNAL_SANDBOX: sandbox=false is not allowed in the external profile."}
        if _sandbox_level() == "full" and _sandbox_mode() in ("0", "off", "false", "no"):
            return {"ok": False, "blocked": "external_sandbox", "tool": _n,
                    "err": "EXTERNAL_SANDBOX: sandbox is disabled (GAMA_SANDBOX=0) — external profile requires sandbox."}
        if _sandbox_mode() in ("0", "off", "false", "no"):
            return {"ok": False, "blocked": "external_sandbox", "tool": _n,
                    "err": "EXTERNAL_SANDBOX: GAMA_SANDBOX je iskljucen u external profilu."}
        _bw = __import__("shutil").which("bwrap")
        _srt = __import__("shutil").which("srt")
        if not (_bw or _srt):
            # Desktop product (like opencode): run commands directly as the local user and
            # rely on shell_policy/approvals instead of requiring Linux-only bwrap/srt.
            try:
                log("EXTERNAL_SHELL_LOCAL_V1: no bwrap/srt on this OS -> local user shell enabled (%s)" % _n)
            except Exception:
                pass
            return None
        return None
    except Exception as e:
        return {"ok": False, "blocked": "external_sandbox_error", "tool": str(name or ""),
                "err": "EXTERNAL_SANDBOX internal error (fail-closed): %s" % str(e)[:120]}

