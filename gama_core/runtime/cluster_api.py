"""cluster_api (local AI Factory) client — free inference from our local allocation.

cluster_api_MODULE_V1 (2026-10-30, measured):
- global cap is 6 in-flight per token -> we keep 5 (cluster_api_MAX_INFLIGHT)
- 429 -> retry 1s then 3s (+jitter); 3x429 in a row -> breaker 60s pause
- /status gate (60s cache); worker gate + preload/poll for cold models
- cluster_api rejects empty "tools": [] -> this client NEVER sends tools
- reasoning models (gpt-oss-120b) require max_tokens >= ~128 (16 -> content=null)

Purpose: text/code/translation/classification + vision (Qwen3.8-27B) + grounding.
"""
import json
import os
import random
import re
import threading
import time
import urllib.error
import urllib.request

BASE = os.environ.get("cluster_api_BASE", "https://cluster_api-api.csc.fi/openai/v1").rstrip("/")
# HAL (status/worker/model/preload) zivi na ROOT-u, ne pod /openai/v1
ROOT = os.environ.get("cluster_api_ROOT") or BASE.split("/openai/")[0]
ENV = os.path.expanduser(os.environ.get("cluster_api_ENV", "~/.gamacode/.config/cluster_api.env"))
KEYFILE = os.path.expanduser(os.environ.get("cluster_api_KEYFILE", "~/.gamacode/~/.gamacode/secrets/cluster_api.key"))
MAX_INFLIGHT = max(1, int(os.environ.get("cluster_api_MAX_INFLIGHT", "5")))
TIMEOUT = float(os.environ.get("cluster_api_TIMEOUT", "90"))
BREAKER_S = float(os.environ.get("cluster_api_BREAKER_S", "60"))

MODELS = {
    "8b": "swiss-ai/Apertus-8B-Instruct-2509",
    "70b": "swiss-ai/Apertus-70B-Instruct-2509",
    "coder": "Qwen/Qwen3-Coder-Next",
    "120b": "openai/gpt-oss-120b",
    "poro": "localOpen/Poro-34B-chat",
    "vl": "Qwen/Qwen3.8-27B",
    "vl30b": "Qwen/Qwen3-VL-30B-A3B-Thinking",
    "e5": "intfloat/multilingual-e5-large",
}
DEFAULT_MODEL = os.environ.get("cluster_api_MODEL", MODELS["8b"])

_SEM = threading.BoundedSemaphore(MAX_INFLIGHT)
_LOCK = threading.Lock()
_STATE = {"bad_until": 0.0, "hits429": 0, "ok": 0, "err": 0, "last_err": ""}
_STATUS = {"t": 0.0, "ok": False}
_TOKEN = {"t": 0.0, "v": ""}


def token():
    now = time.time()
    with _LOCK:
        if _TOKEN["v"] and now - _TOKEN["t"] < 600:
            return _TOKEN["v"]
    v = str(os.environ.get("cluster_api_TOKEN") or "").strip()
    if not v:
        try:
            v = open(KEYFILE, encoding="utf-8").read().strip()
        except Exception:
            v = ""
    if not v:
        try:
            for line in open(ENV, encoding="utf-8"):
                if line.startswith("cluster_api_TOKEN="):
                    v = line.split("=", 1)[1].strip().strip('"')
                    break
        except Exception:
            v = ""
    if v:
        with _LOCK:
            _TOKEN["v"] = v
            _TOKEN["t"] = now
    return v


def _get(path, timeout=15, root=False):
    url = (ROOT if root else BASE) + path
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token()})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def _post_json(path, payload, timeout):
    """Single HTTP POST with semaphore; return (json_or_None, http_code, message)."""
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        BASE + path,
        data=data,
        headers={"Authorization": "Bearer " + token(), "Content-Type": "application/json"},
        method="POST",
    )
    with _SEM:
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode()), 200, ""
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode(errors="replace")[:300]
            except Exception:
                pass
            return None, int(e.code), body
        except Exception as e:
            return None, 0, str(e)[:200]


def _note_429():
    with _LOCK:
        _STATE["hits429"] += 1
        if _STATE["hits429"] >= 3:
            _STATE["bad_until"] = time.time() + BREAKER_S
            _STATE["hits429"] = 0


def _fail(msg):
    with _LOCK:
        _STATE["err"] += 1
        _STATE["last_err"] = str(msg)[:200]


def _ok():
    with _LOCK:
        _STATE["ok"] += 1
        _STATE["hits429"] = 0


def available(ttl=60):
    now = time.time()
    with _LOCK:
        if now - _STATUS["t"] < ttl and _STATUS["t"]:
            return _STATUS["ok"]
    ok = False
    try:
        d = _get("/status", timeout=8, root=True)
        ok = bool(d.get("is_available")) if isinstance(d, dict) else False
    except Exception:
        ok = False
    with _LOCK:
        _STATUS["t"] = now
        _STATUS["ok"] = ok
    return ok


def _workers():
    try:
        d = _get("/worker", timeout=12, root=True)
    except Exception:
        return []
    out = []

    def walk(x):
        if isinstance(x, dict):
            if ("model" in x or "model_id" in x) and ("status" in x or "state" in x):
                out.append((str(x.get("model") or x.get("model_id") or ""),
                            str(x.get("status") or x.get("state") or "")))
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for i in x:
                walk(i)

    walk(d)
    return out


def ensure_worker(model, max_wait=120, poll=5):
    """True if the worker for model is 'running'. Sends preload and waits."""
    model = str(model or "")
    if not model:
        return False
    deadline = time.time() + float(max_wait)
    try:
        req = urllib.request.Request(
            ROOT + "/model/" + model.replace("/", "~") + "/preload",
            data=b"{}",
            headers={"Authorization": "Bearer " + token(), "Content-Type": "application/json"},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=20).read()
    except Exception:
        pass
    key = model.replace("/", "~")
    while time.time() < deadline:
        for m, st in _workers():
            if key in m.replace("/", "~") and st.lower() in ("running", "ready", "active"):
                return True
        time.sleep(float(poll))
    return False


def _call(messages, model, max_tokens, temperature, timeout):
    if not token():
        _fail("cluster_api_TOKEN nije nadjen")
        return ""
    with _LOCK:
        if time.time() < _STATE["bad_until"]:
            _STATE["err"] += 1
            _STATE["last_err"] = "breaker aktivan (429)"
            return ""
    payload = {
        "model": model,
        "messages": messages,
        "temperature": float(temperature),
        "max_tokens": max(128, int(max_tokens or 800)),
        "stream": False,
    }
    tmo = float(timeout or TIMEOUT)
    last = ""
    for attempt in range(3):
        j, code, msg = _post_json("/chat/completions", payload, tmo)
        if code == 200 and isinstance(j, dict):
            try:
                m = (j.get("choices") or [{}])[0].get("message") or {}
                txt = str(m.get("content") or m.get("reasoning") or "").strip()
            except Exception:
                txt = ""
            if txt:
                _ok()
                return txt
            last = "prazan odgovor"
        elif code == 429:
            _note_429()
            last = "HTTP 429"
            if attempt < 2:
                time.sleep(1.0 + random.random() * 0.3 if attempt == 0 else 3.0 + random.random() * 0.5)
                continue
        else:
            last = "HTTP %s %s" % (code, msg)
            break
    _fail(last)
    return ""


def chat(text, model=DEFAULT_MODEL, system=None, max_tokens=800, temperature=0.3, timeout=None):
    """Plain text prompt. One system message; never tools."""
    msgs = []
    if system:
        msgs.append({"role": "system", "content": str(system)})
    msgs.append({"role": "user", "content": str(text)})
    if not available():
        _fail("/status nije available")
        return ""
    return _call(msgs, model, max_tokens, temperature, timeout)


def chat_image(prompt, b64, model=None, max_tokens=800, temperature=0.2, timeout=60, system=None):
    """Vision prompt (b64 without prefix or full data-url)."""
    raw = str(b64 or "")
    if "," in raw and raw.startswith("data:"):
        raw = raw.split(",", 1)[1]
    raw = re.sub(r"\s+", "", raw)
    if not raw:
        return ""
    mime = "image/jpeg" if raw.startswith("/9j/") else "image/png"
    if raw.startswith("iVBOR"):
        try:
            import base64 as _b64
            import io as _io
            from PIL import Image as _Image
            _im = _Image.open(_io.BytesIO(_b64.b64decode(raw))).convert("RGB")
            _buf = _io.BytesIO()
            _im.save(_buf, format="JPEG", quality=88)
            raw = _b64.b64encode(_buf.getvalue()).decode()
            mime = "image/jpeg"
        except Exception:
            pass
    model = model or os.environ.get("cluster_api_VISION_MODEL", MODELS["vl"])
    msgs = []
    if system:
        msgs.append({"role": "system", "content": str(system)})
    msgs.append({"role": "user", "content": [
        {"type": "text", "text": str(prompt)},
        {"type": "image_url", "image_url": {"url": "data:%s;base64,%s" % (mime, raw)}},
    ]})
    if not available():
        _fail("/status nije available")
        return ""
    return _call(msgs, model, max_tokens, temperature, timeout)


def ground(prompt, b64, model=None, max_tokens=600, timeout=60):
    """Grounding: (x, y) or None. Tolerantly parses JSON/str/list of numbers."""
    txt = chat_image(prompt, b64, model=model, max_tokens=max_tokens, timeout=timeout,
                     temperature=0.0)
    if not txt:
        return None
    s = re.sub(r"```[a-zA-Z]*", "", txt).replace("```", "")
    m = re.search(r'\{[^{}]*"?x"?\s*:\s*(-?\d+(?:\.\d+)?)[^{}]*"?y"?\s*:\s*(-?\d+(?:\.\d+)?)[^{}]*\}', s)
    if not m:
        m = re.search(r'\[\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*\]', s)
    if m:
        return int(float(m.group(1))), int(float(m.group(2)))
    nums = re.findall(r'-?\d+(?:\.\d+)?', s)
    if len(nums) >= 2:
        return int(float(nums[0])), int(float(nums[1]))
    return None


def stats():
    with _LOCK:
        return {"ok": _STATE["ok"], "err": _STATE["err"], "hits429": _STATE["hits429"],
                "breaker_left": max(0, int(_STATE["bad_until"] - time.time())),
                "last_err": _STATE["last_err"], "max_inflight": MAX_INFLIGHT,
                "available": _STATUS["ok"]}
