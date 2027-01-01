"""Extracted from gama_harness (_review_run_tool) into gama_core.validation.review_run_tool; live harness context resolved at call time."""


def _review_run_tool(harness, argv, cwd, timeout=60):
    h = harness
    subprocess = h.subprocess
    try:
        p = subprocess.run(argv, cwd=cwd, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=timeout)
        return (p.returncode == 0, (p.stdout or ""), (p.stderr or ""), p.returncode, False)
    except subprocess.TimeoutExpired as e:
        return (False, (e.stdout if isinstance(e.stdout, str) else ""), "timeout", -1, True)
    except Exception as e:
        return (False, "", str(e), -2, False)

