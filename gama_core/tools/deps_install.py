"""Extracted from gama_harness (_deps_install) into gama_core.tools.deps_install; live harness context resolved at call time."""


def _deps_install(harness, proj, timeout=180):
    """DEPS_INSTALL_V1: install project dependencies (requirements/package.json) before tests."""
    h = harness
    os = h.os
    subprocess = h.subprocess
    sys = h.sys
    time = h.time
    try:
        proj = str(proj or "")
        if not proj or not os.path.isdir(proj):
            return {"ok": False, "err": "project does not exist"}
        _req = os.path.join(proj, "requirements.txt")
        _pkg = os.path.join(proj, "package.json")
        _t0 = time.time()
        if os.path.isfile(_req):
            _cmd = [sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check",
                    "--break-system-packages", "-r", _req]
            _r = subprocess.run(_cmd, cwd=proj, capture_output=True, text=True, timeout=int(timeout), errors="replace")
            return {"ok": _r.returncode == 0, "cmd": "pip install -r requirements.txt",
                    "ms": int((time.time() - _t0) * 1000),
                    "out": ((_r.stdout or "") + ("\n" + _r.stderr if _r.stderr else ""))[-2000:]}
        if os.path.isfile(_pkg):
            _r = subprocess.run(["npm", "install", "--silent"], cwd=proj, capture_output=True,
                                text=True, timeout=int(timeout), errors="replace")
            return {"ok": _r.returncode == 0, "cmd": "npm install",
                    "ms": int((time.time() - _t0) * 1000),
                    "out": ((_r.stdout or "") + ("\n" + _r.stderr if _r.stderr else ""))[-2000:]}
        return {"ok": False, "err": "no requirements.txt/package.json", "ms": 0}
    except Exception as e:
        return {"ok": False, "err": "deps_install: %s" % str(e)[:200]}

