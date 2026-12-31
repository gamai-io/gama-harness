"""Extracted from gama_harness (gama_vast_state_live); live harness context resolved at call time."""


def vast_state_live(harness, force=False):
    """VAST_MODELS_LIVE_V1: stvarno stanje Vast GPU + Vast CPU (nodev2)."""
    h = harness
    _VAST_STATE_CACHE = h._VAST_STATE_CACHE
    json = h.json
    os = h.os
    subprocess = h.subprocess
    time = h.time
    import urllib.request as _ur
    def _jsec(sec):
        try:
            i = sec.find("{")
            if i < 0: return {}
            return json.JSONDecoder().raw_decode(sec[i:])[0]
        except Exception:
            return {}
    if not force and _VAST_STATE_CACHE[0] + 60 > time.time() and _VAST_STATE_CACHE[1]:
        return _VAST_STATE_CACHE[1]
    out = {"vast": {}, "nodev2": {}}
    try:
        sh = ("nvidia-smi --query-gpu=name,memory.total,memory.used,memory.free --format=csv,noheader 2>/dev/null || echo NO_NVIDIA; "
              "echo __OLLAMA__; curl -sS -m 4 http://127.0.0.1:11434/api/ps || true; "
              "echo; echo __VLLM__; curl -sS -m 4 http://127.0.0.1:8100/v1/models || true")
        r = subprocess.run(["ssh","-o","BatchMode=yes","-o","ConnectTimeout=6","-i", os.environ.get("GAMA_VAST_SSH_KEY",""),
                            "-p", os.environ.get("GAMA_VAST_SSH_PORT","22"), os.environ.get("GAMA_VAST_SSH_HOST","127.0.0.1"), sh], capture_output=True, text=True, timeout=14)
        txt = (r.stdout or "") + "\n" + (r.stderr or "")
        gpu = ""; ollama = {}; vllm = ""
        for line in txt.splitlines():
            if "MiB" in line and "," in line and not gpu: gpu = line.strip()
        if "__OLLAMA__" in txt:
            try:
                a = txt.split("__OLLAMA__",1)[1].split("__VLLM__",1)[0].strip()
                ollama = _jsec(a)
            except Exception: pass
        if "__VLLM__" in txt:
            try:
                a = txt.split("__VLLM__",1)[1].strip()
                j = _jsec(a)
                vllm = ", ".join(x.get("id","") for x in j.get("data",[]) if x.get("id"))
            except Exception: pass
        out["vast"] = {"gpu": gpu or "nema nvidia-smi", "ollama": ollama.get("models",[]), "vllm": vllm,
                       "ssh_rc": r.returncode, "err": (r.stderr or "")[:200] if r.returncode else ""}
    except Exception as e:
        out["vast"] = {"err": str(e)[:200]}
    try:
        tok = os.environ.get("GAMA_HC_TOKEN") or ""
        body = json.dumps({"cmd": ("shell nvidia-smi --query-gpu=name,memory.total,memory.used,memory.free --format=csv,noheader 2>/dev/null || echo NO_NVIDIA; "
                                    "echo __OLLAMA__; curl -sS -m 4 http://127.0.0.1:11434/api/ps || true; "
                                    "echo; echo __VLLM__; curl -sS -m 4 http://127.0.0.1:8100/v1/models || true"),
                           "to":"nodev2","tok":tok}).encode()
        req = _ur.Request("http://127.0.0.1:7200/fleet", data=body, headers={"Content-Type":"application/json"})
        with _ur.urlopen(req, timeout=12) as resp:
            j = json.loads(resp.read().decode("utf-8","replace"))
        o = (j.get("results") or {}).get("nodev2") or {}
        txt = o.get("out") or ""
        gpu = ""; ollama = {}; vllm = ""
        for line in txt.splitlines():
            if "MiB" in line and "," in line and not gpu: gpu = line.strip()
        if "__OLLAMA__" in txt:
            try:
                a = txt.split("__OLLAMA__",1)[1].split("__VLLM__",1)[0].strip()
                ollama = _jsec(a)
            except Exception: pass
        if "__VLLM__" in txt:
            try:
                a = txt.split("__VLLM__",1)[1].strip()
                jj = _jsec(a)
                vllm = ", ".join(x.get("id","") for x in jj.get("data",[]) if x.get("id"))
            except Exception: pass
        out["nodev2"] = {"gpu": gpu or "nema nvidia-smi", "ollama": ollama.get("models",[]), "vllm": vllm,
                         "ok": o.get("ok"), "err": (o.get("err","")[:200] if not gpu else "")}
    except Exception as e:
        out["nodev2"] = {"err": str(e)[:200]}
    _VAST_STATE_CACHE[0] = time.time(); _VAST_STATE_CACHE[1] = out
    return out


