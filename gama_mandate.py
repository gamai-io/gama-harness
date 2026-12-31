"""Extracted from gama_harness (gama_mandate); live harness context resolved at call time."""


def mandate(harness, args):
    """MANDATE_TOOL_V1: read-only Mandate (gama-mandate) — check/verify/signers/chain/version."""
    h = harness
    json = h.json
    os = h.os
    shutil = h.shutil
    subprocess = h.subprocess
    a = args or {}
    act = str(a.get("action") or "version").lower()
    exe = shutil.which("mandate")
    if not exe:
        for _c in ("/usr/local/bin/mandate", "/var/lib/gama/shared/mandate/bin/mandate",
                   "workspace/mandate/bin/mandate", "workspace/.local/bin/mandate"):
            if os.path.isfile(_c) and os.access(_c, os.X_OK):
                exe = _c
                break
    if not exe:
        return {"ok": False, "err": "mandate is not installed (pip install gama-mandate)"}
    cwd = ("/var/lib/gama/shared/mandate" if os.path.isdir("/var/lib/gama/shared/mandate")
           else ("workspace/mandate" if os.path.isdir("workspace/mandate") else None))
    tmp = None
    try:
        if act == "version":
            cmd = [exe, "version"]
        elif act == "signers":
            cmd = [exe, "signers"]
            if a.get("signers"):
                cmd += ["--signers", str(a["signers"])]
        elif act == "chain":
            cmd = [exe, "chain"]
            if a.get("ledger"):
                cmd += ["--ledger", str(a["ledger"])]
        elif act == "policy":
            cmd = [exe, "policy"]
        elif act == "check":
            intent = a.get("intent")
            if isinstance(intent, str) and intent.strip().startswith("{"):
                try:
                    intent = json.loads(intent)
                except Exception:
                    pass
            if isinstance(intent, dict):
                tmp = "/tmp/mandate_intent_%d.json" % os.getpid()
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(intent, f)
                pth = tmp
            else:
                pth = str(a.get("path") or a.get("intent") or "")
            if not pth or not os.path.isfile(pth):
                return {"ok": False, "err": "intent file does not exist"}
            cmd = [exe, "check", "--intent", pth]
            if a.get("policy"):
                cmd += ["--policy", str(a["policy"])]
        elif act == "verify":
            g = str(a.get("grant") or "")
            i = str(a.get("intent") or "")
            if not g or not i:
                return {"ok": False, "err": "grant i intent su obavezni (putanje)"}
            cmd = [exe, "verify", "--grant", g, "--intent", i]
        else:
            return {"ok": False, "err": "unknown action: %s" % act}
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=25, cwd=cwd)
        _ok = (r.returncode == 0) if act in ("verify",) else (r.returncode in (0, 10))
        return {"ok": _ok, "rc": r.returncode, "action": act,
                "out": (r.stdout or "")[-3000:], "err": (r.stderr or "")[-800:]}
    except Exception as e:
        return {"ok": False, "err": "mandate: %s" % str(e)[:200]}
    finally:
        if tmp:
            try:
                os.unlink(tmp)
            except Exception:
                pass


