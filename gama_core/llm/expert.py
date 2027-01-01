"""Extracted from gama_harness (expert) into gama_core.llm.expert; live harness context resolved at call time."""


def expert(harness, pitanje, domena="", persona=""):
    h = harness
    CONFIG = h.CONFIG
    SSH = h.SSH
    gw_llm = h.gw_llm
    json = h.json
    if SSH is None:
        return {"ok": False, "err": "SSH modul nedostupan"}
    import base64 as _b64
    pitanje = str(pitanje or "").strip()
    if not pitanje:
        return {"ok": False, "err": "no questions"}
    spec = ("-p " + str(persona)) if persona else (("-d " + str(domena)) if domena else "")
    qb = _b64.b64encode(pitanje.encode("utf-8")).decode()
    cmd = 'python3 ~/.gamacode-bot/gama_persona.py ask %s "$(echo %s | base64 -d)"' % (spec, qb)
    r = SSH.exec(str(CONFIG.get("persona_host") or "remote1"), cmd, timeout=220)
    if r.get("ok"):
        last = None
        for ln in reversed((r.get("stdout") or "").splitlines()):
            ln = ln.strip()
            if ln.startswith("{") and ln.endswith("}"):
                try:
                    last = json.loads(ln)
                    break
                except Exception:
                    continue
        if last is not None:
            return last
    r2 = gw_llm("Ti si GAMA strucnjak (%s). Odgovori kratko i tacno na bosanskom: %s"
                % (str(persona or domena or "opcenito"), pitanje))
    if r2.get("ok") and r2.get("answer"):
        return {"ok": True, "answer": r2.get("answer"), "via": "gateway-fallback",
                "ssh_err": (r.get("err") or r.get("stderr") or "")[-150:]}
    return {"ok": False, "err": (r.get("err") or r.get("stderr") or "persona nedostupna")[-200:]}

