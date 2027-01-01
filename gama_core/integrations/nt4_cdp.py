"""Extracted from gama_harness (_nt4_cdp) into gama_core.integrations.nt4_cdp; live harness context resolved at call time."""


def _nt4_cdp(harness, req, timeout=20):
    """NATIVE_TOOLS_4_V1: gama_cdp.py (CDP/Playwright), argv without shell=True."""
    h = harness
    _cdp_script = h._cdp_script
    json = h.json
    subprocess = h.subprocess
    sys = h.sys
    try:
        _pr = subprocess.run([sys.executable, _cdp_script(), json.dumps(req, ensure_ascii=False), "--inline"],
                             capture_output=True, text=True, timeout=int(timeout))
        _out = (_pr.stdout or "").strip()
        if not _out:
            return {"ok": False, "err": "cdp: empty output"}
        try:
            _j = json.loads(_out)
            return _j if isinstance(_j, dict) else {"ok": True, "result": _j}
        except Exception:
            return {"ok": _pr.returncode == 0, "out": _out[:400]}
    except Exception as _e:
        return {"ok": False, "err": "cdp: %s" % str(_e)[:160]}

