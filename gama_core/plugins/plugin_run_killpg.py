"""Extracted from gama_harness (_plugin_run_killpg) into gama_core.plugins.plugin_run_killpg; live harness context resolved at call time."""


def _plugin_run_killpg(harness, cmd, cwd, env, payload, tmo):
    """PLUGIN_KILLPG_V1 (2026-10-22): plugin in its own session; on timeout kill the ENTIRE group
    (child/children must not survive). Returns (rc, stdout, stderr); TimeoutExpired is propagated."""
    h = harness
    os = h.os
    subprocess = h.subprocess
    import signal as _killsig
    pr = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, cwd=cwd, env=env, start_new_session=True)
    try:
        out, err = pr.communicate(input=payload, timeout=tmo)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(pr.pid), _killsig.SIGKILL)
        except Exception:
            try:
                pr.kill()
            except Exception:
                pass
        try:
            pr.communicate(timeout=2)
        except Exception:
            pass
        raise
    return pr.returncode, out, err

