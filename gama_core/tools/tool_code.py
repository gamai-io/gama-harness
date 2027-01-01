"""Extracted from gama_harness (tool_code) into gama_core.tools.tool_code; live harness context resolved at call time."""


def tool_code(harness, prompt, node="server", model="", timeout=900):
    """Hand 'write/explore': run opencode CLI (agent) on the node; prompt goes via STDIN (base64)."""
    h = harness
    SSH = h.SSH
    _model_ok = h._model_ok
    _opencode_exe = h._opencode_exe
    _opencode_parse_json_output = h._opencode_parse_json_output
    _opencode_safe_env = h._opencode_safe_env
    os = h.os
    if SSH is None:
        return {"ok": False, "err": "SSH modul nedostupan"}
    try:
        import base64 as _b64
        if not _model_ok(model):
            return {"ok": False, "err": "ARG_INJECTION_BLOCK: nedozvoljen model"}
        if str(node).lower() in ("", "local", "localhost", "127.0.0.1", "self", "ovaj", "localnode"):
            import subprocess as _sp2
            _exe_c = _opencode_exe()
            if not _exe_c:
                return {"ok": False, "node": "local", "err": "opencode CLI is not installed"}
            _mm = (["--model", str(model)] if model else [])
            _r = _sp2.run([_exe_c, "run", "--format", "json"] + _mm, input=str(prompt), capture_output=True, text=True, timeout=timeout, cwd=os.path.expanduser("~"), start_new_session=True, env=_opencode_safe_env())
            _raw_c = (_r.stdout or "").strip()
            _pc = _opencode_parse_json_output(_raw_c)
            _out = _pc.get("text") or _raw_c
            return {"ok": _r.returncode == 0 and bool(_out), "node": "local", "out": _out[-6000:],
                    "say": _out[:4000], "session_id": _pc.get("session_id") or "",
                    "err": (_r.stderr or "")[:300]}
        b64 = _b64.b64encode(str(prompt).encode("utf-8")).decode("ascii")
        m = ("--model " + str(model)) if model else ""
        cmd = "echo %s | base64 -d | opencode run %s" % (b64, m)
        r = SSH.exec(node, cmd, timeout=timeout)
        out = (r.get("stdout") or "").strip()
        return {"ok": bool(r.get("ok")) and bool(out), "node": node, "out": out[-6000:],
                "err": (r.get("stderr") or r.get("err") or "")[:300]}
    except Exception as e:
        return {"ok": False, "err": str(e)[:200]}

