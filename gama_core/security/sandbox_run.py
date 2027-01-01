"""Extracted from gama_harness (sandbox_run) into gama_core.security.sandbox_run; live harness context resolved at call time."""


def sandbox_run(harness, cmd, image="python:3.12-slim", net=False, timeout=120, node="localnode", mount=None):
    h = harness
    fleet_shell = h.fleet_shell
    import subprocess as _sp
    if not cmd:
        return {"ok": False, "err": "no command"}
    img = str(image or "python:3.12-slim")
    args = ["docker", "run", "--rm", "-i", "--cap-drop=ALL", "--security-opt=no-new-privileges",
            "--pids-limit", "256", "--memory", "1g", "--read-only",
            "--tmpfs", "/tmp:rw,size=128m,noexec,nosuid"]
    if not net:
        args += ["--network=none"]
    if mount:
        args += ["-v", str(mount) + ":/work", "-w", "/work"]
    args += [img, "sh", "-c", str(cmd)]
    if node and node != "localnode":
        try:
            import shlex as _shq
            r = fleet_shell(node, _shq.join([str(x) for x in args]), timeout=timeout)  # SANDBOX_QUOTE_V1
            return {"ok": bool(r.get("ok")), "node": node, "out": (r.get("out") or r.get("stdout") or "")[:6000], "err": (r.get("err") or "")[:300]}
        except Exception as e:
            return {"ok": False, "err": "sandbox ssh: %s" % str(e)[:150]}
    try:
        pr = _sp.run(args, capture_output=True, timeout=timeout)
        out = pr.stdout.decode("utf-8", "replace")
        err = pr.stderr.decode("utf-8", "replace")
        return {"ok": pr.returncode == 0, "node": "localnode", "image": img, "net": bool(net),
                "out": out[-6000:], "err": err[-1500:]}
    except Exception as e:
        return {"ok": False, "err": "sandbox: %s" % str(e)[:200]}

