"""Extracted from gama_harness (_cli_contract_check) into gama_core.text.cli_contract_check; live harness context resolved at call time."""


def _cli_contract_check(harness, _c):
    """Return (ok, detail, stdout). ok = valid JSON, len==N, [word,count], sorted (count desc, word asc)."""
    h = harness
    json = h.json
    os = h.os
    subprocess = h.subprocess
    try:
        _args = list(_c.get("args") or [])
        if not _args:
            return False, {"err": "cli_contract: no safe args"}, ""
        _env = {"PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
                "PYTHONPATH": str(_c["cwd"]), "HOME": os.environ.get("HOME", "/tmp"),
                "LANG": os.environ.get("LANG", "C.UTF-8"), "PYTHONIOENCODING": "utf-8"}
        p = subprocess.run(_args, shell=False, cwd=_c["cwd"], capture_output=True, text=True,
                           timeout=int(os.environ.get("GAMA_CONTRACT_CMD_TIMEOUT", "90")),
                           env=_env)
        out = (p.stdout or "").strip()
        if p.returncode != 0:
            return False, {"rc": p.returncode, "stderr": (p.stderr or "")[-600:], "stdout": out[-600:]}, out
        try:
            j = json.loads(out)
        except Exception:
            return False, {"err": "stdout is not JSON", "stdout": out[-600:]}, out
        if not isinstance(j, list):
            return False, {"err": "not a list", "got": str(j)[:300]}, out
        if len(j) != int(_c["n"]):
            return False, {"err": "len!=N", "len": len(j), "n": _c["n"], "got": str(j)[:400]}, out
        for it in j:
            if not (isinstance(it, list) and len(it) == 2 and isinstance(it[0], str) and isinstance(it[1], int)):
                return False, {"err": "item is not [word, number]", "got": str(it)[:200]}, out
        if j != sorted(j, key=lambda kv: (-kv[1], kv[0])):
            return False, {"err": "not sorted (number desc, word asc)", "got": str(j)[:400]}, out
        return True, {"len": len(j), "n": _c["n"]}, out
    except Exception as e:
        return False, {"err": "%s: %s" % (type(e).__name__, e)}, ""

