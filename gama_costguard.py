# -*- coding: utf-8 -*-
"""gama_costguard.py — TOKEN / COST budget enforcement (stdlib only).

Per-request budget (``Budget``) + per-session budgets (``track`` / ``check``)
for a single-file Python agent loop. Persists one JSON line per LLM call to
``out/cost.jsonl``.

Integration (see also the snippet at the bottom of this module):

    import gama_costguard as cg

    # inside llm_chat(), right after r.json() -> _jj:
    cg.track(sid, _jj.get("usage") or {}, model=m)

    # at the TOP of the agent loop, before the next LLM call:
    _b = cg.check(sid, cap_usd=0.50)
    if not _b["ok"]:
        return {"ok": False, "err": "BUDGET_EXCEEDED", "spent": _b["spent"]}

Env knobs:
    GAMA_COST_DIR     dir for cost.jsonl   (default <this dir>/out)
    GAMA_SID_CAP_USD  default per-session cap in USD (0/unset = unlimited)
    GAMA_PRICES       JSON dict, e.g. '{"deepseek-chat":[0.28,0.42]}'
"""
import json
import os
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.environ.get("GAMA_COST_DIR") or os.path.join(HERE, "out")
COST_JSONL = os.path.join(OUT_DIR, "cost.jsonl")

PRICE_PER = 1_000_000.0  # prices are USD per 1M tokens


def _env_cap():
    try:
        v = float(os.environ.get("GAMA_SID_CAP_USD") or 0)
        return v if v > 0 else None
    except Exception:
        return None


DEFAULT_CAP_USD = _env_cap()

# model -> (input $/1M, output $/1M)
PRICES = {
    "deepseek-chat": (0.28, 0.42), "deepseek-flash": (0.28, 0.42),
    "deepseek-v4-flash": (0.28, 0.42),
    "deepseek": (0.28, 0.42),
    "gpt-oss-120b": (0.15, 0.60),
    "openai/gpt-oss-120b": (0.15, 0.60),
    "gemini-flash": (0.75, 3.75),
    "gemini-flash-lite": (0.10, 0.40),
    "gemini-2.5-flash": (0.75, 3.75),
    "qwen2.5": (0.0, 0.0),
    "qwen2.5:3b": (0.0, 0.0),
    "qwen2.5:1.5b": (0.0, 0.0),
    "local": (0.0, 0.0),
    "default": (0.28, 0.42),
}


def _load_env_prices():
    try:
        raw = os.environ.get("GAMA_PRICES") or ""
        if raw:
            d = json.loads(raw)
            if isinstance(d, dict):
                for k, v in d.items():
                    if isinstance(v, (list, tuple)) and len(v) == 2:
                        PRICES[str(k)] = (float(v[0]), float(v[1]))
    except Exception:
        pass


_load_env_prices()


def _price(model):
    """Return (in_per_1M, out_per_1M) for a model name; fuzzy fallback."""
    m = str(model or "").strip().lower()
    if not m:
        return PRICES["default"]
    if m in PRICES:
        return PRICES[m]
    for k, v in PRICES.items():
        kk = k.lower()
        if kk == "default":
            continue
        if kk in m or m in kk:
            return v
    return PRICES["default"]


def _parse_usage(usage):
    """Accept dict (OpenAI-style) or (prompt, completion) tuple -> (p, c)."""
    if usage is None:
        return (0, 0)
    if isinstance(usage, (tuple, list)):
        try:
            return (int(usage[0] or 0), int(usage[1] or 0))
        except Exception:
            return (0, 0)
    if isinstance(usage, dict):
        p = usage.get("prompt_tokens")
        if p is None:
            p = usage.get("input_tokens")
        c = usage.get("completion_tokens")
        if c is None:
            c = usage.get("output_tokens")
        try:
            return (int(p or 0), int(c or 0))
        except Exception:
            return (0, 0)
    return (0, 0)


class Budget:
    """Per-request/per-scope token+USD accumulator.

    ``add(usage)`` accumulates prompt+completion tokens and computes the USD
    delta using PRICES. ``spent_usd(model)`` returns the cost attributed to a
    model (or the total when model is omitted). ``over()`` / ``remaining()``
    compare against ``cap_usd`` (None = unlimited).
    """

    def __init__(self, cap_usd=None):
        self.cap_usd = float(cap_usd) if cap_usd else None
        self.prompt = 0
        self.completion = 0
        self.cost = 0.0
        self.requests = 0
        self.by_model = {}  # model -> [prompt, completion, usd]

    def add(self, usage, model=None):
        p, c = _parse_usage(usage)
        m = str(model or "default")
        inp, out = _price(m)
        add_usd = (p * inp + c * out) / PRICE_PER
        self.prompt += p
        self.completion += c
        self.cost += add_usd
        self.requests += 1
        bm = self.by_model.setdefault(m, [0, 0, 0.0])
        bm[0] += p
        bm[1] += c
        bm[2] += add_usd
        return {"prompt": p, "completion": c, "model": m,
                "add_usd": add_usd, "spent_usd": self.cost}

    def spent_usd(self, model=None):
        if not model:
            return self.cost
        m = str(model)
        if m in self.by_model:
            return self.by_model[m][2]
        ml = m.lower()
        for k, v in self.by_model.items():
            if ml in k.lower() or k.lower() in ml:
                return v[2]
        return 0.0

    def tokens(self):
        return {"prompt": self.prompt, "completion": self.completion,
                "total": self.prompt + self.completion}

    def over(self):
        return self.cap_usd is not None and self.cost > self.cap_usd

    def remaining(self):
        if self.cap_usd is None:
            return None
        return self.cap_usd - self.cost

    def snapshot(self):
        return {"cap_usd": self.cap_usd, "spent_usd": self.cost,
                "over": self.over(), "remaining": self.remaining(),
                "requests": self.requests, "tokens": self.tokens(),
                "by_model": {k: {"prompt": v[0], "completion": v[1], "usd": v[2]}
                             for k, v in self.by_model.items()}}


_LOCK = threading.RLock()
_SESSIONS = {}


def _get(sid, cap_usd=None):
    sid = str(sid)
    b = _SESSIONS.get(sid)
    if b is None:
        b = Budget(cap_usd if cap_usd is not None else DEFAULT_CAP_USD)
        _SESSIONS[sid] = b
    elif cap_usd is not None and b.cap_usd != float(cap_usd):
        b.cap_usd = float(cap_usd)
    return b


def _persist(rec):
    try:
        os.makedirs(OUT_DIR, exist_ok=True)
        line = dict(rec)
        line["ts"] = time.time()
        with open(COST_JSONL, "a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
    except Exception:
        pass


def track(sid, usage, model=None, cap_usd=None):
    """Add one LLM call's usage to a session budget; persist to cost.jsonl.

    Returns the call record incl. running session spend/over flag.
    """
    with _LOCK:
        b = _get(sid, cap_usd)
        rec = b.add(usage, model)
        rec.update({"sid": str(sid), "over": b.over(),
                    "cap_usd": b.cap_usd, "requests": b.requests})
        _persist(rec)
        return rec


def check(sid, cap_usd=None):
    """Gate for the agent loop. -> {"ok", "spent", "over"} (+ extras).

    CAP_NOT_STICKY_V1 (2026-11-26): the cap is NOT remembered per session. Previously,
    check(sid, cap_usd=100) permanently raised the cap for that session, so the env cap
    no longer applied (the test caught it). Now the passed value or _env_cap()/DEFAULT_CAP_USD
    is used every time.
    """
    with _LOCK:
        _cap = cap_usd if cap_usd is not None else _env_cap()
        _cap = _cap if _cap is not None else DEFAULT_CAP_USD
        b = _SESSIONS.get(str(sid))
        if b is not None:
            b.cap_usd = float(_cap)
        if b is None:
            return {"ok": True, "spent": 0.0, "over": False,
                    "cap_usd": cap_usd, "remaining": None}
        return {"ok": not b.over(), "spent": b.cost, "over": b.over(),
                "cap_usd": b.cap_usd, "remaining": b.remaining()}


def add_response(sid, resp_json, model=None, cap_usd=None):
    """Convenience: track from a full OpenAI-style response JSON."""
    u = None
    if isinstance(resp_json, dict):
        u = resp_json.get("usage")
    return track(sid, u or {}, model=model, cap_usd=cap_usd)


def budget(sid):
    """Return the live Budget object for a sid (creating it if needed)."""
    with _LOCK:
        return _get(sid)


def session_snapshot(sid):
    with _LOCK:
        b = _SESSIONS.get(str(sid))
        return b.snapshot() if b else None


def reset(sid=None):
    with _LOCK:
        if sid is None:
            _SESSIONS.clear()
        else:
            _SESSIONS.pop(str(sid), None)


def self_test(verbose=True):
    """Add usage for 3 models, verify spent_usd and over() with a small cap."""
    checks = {}
    b = Budget(cap_usd=0.001)  # deliberately tiny cap
    r1 = b.add({"prompt_tokens": 1000, "completion_tokens": 500}, "deepseek-chat")
    r2 = b.add({"prompt_tokens": 2000, "completion_tokens": 1000}, "gpt-oss-120b")
    r3 = b.add({"prompt_tokens": 100000, "completion_tokens": 100000}, "qwen2.5")

    exp_deep = (1000 * 0.28 + 500 * 0.42) / PRICE_PER      # 0.00049
    exp_oss = (2000 * 0.15 + 1000 * 0.60) / PRICE_PER      # 0.0009
    exp_qwen = 0.0
    exp_total = exp_deep + exp_oss + exp_qwen

    checks["deepseek_add_usd"] = abs(r1["add_usd"] - exp_deep) < 1e-12
    checks["gpt_oss_add_usd"] = abs(r2["add_usd"] - exp_oss) < 1e-12
    checks["qwen_local_free"] = abs(r3["add_usd"] - exp_qwen) < 1e-12
    checks["spent_deepseek"] = abs(b.spent_usd("deepseek-chat") - exp_deep) < 1e-12
    checks["spent_gpt_oss"] = abs(b.spent_usd("gpt-oss-120b") - exp_oss) < 1e-12
    checks["spent_qwen"] = abs(b.spent_usd("qwen2.5") - exp_qwen) < 1e-12
    checks["total_spent"] = abs(b.spent_usd() - exp_total) < 1e-12
    checks["tokens_total"] = b.tokens()["total"] == 204500
    checks["over_tiny_cap"] = b.over() is True           # 0.00139 > 0.001
    checks["remaining_negative"] = b.remaining() < 0
    checks["not_over_without_cap"] = Budget().over() is False

    # global per-sid track/check + persistence
    sid = "selftest-%d" % int(time.time())
    reset(sid)
    track(sid, {"prompt_tokens": 10, "completion_tokens": 5}, "deepseek-chat")
    c1 = check(sid)
    track(sid, {"prompt_tokens": 10_000_000, "completion_tokens": 10_000_000},
          "gpt-oss-120b")
    c2 = check(sid, cap_usd=0.001)
    checks["check_ok_under_cap"] = c1["ok"] is True and c1["spent"] >= 0
    checks["check_aborts_over_cap"] = c2["ok"] is False and c2["over"] is True
    checks["cost_jsonl_written"] = os.path.exists(COST_JSONL)
    reset(sid)

    ok = all(checks.values())
    result = {"ok": ok, "checks": checks,
              "spent": {"deepseek": exp_deep, "gpt-oss-120b": exp_oss,
                        "qwen2.5": exp_qwen, "total": exp_total},
              "cost_jsonl": COST_JSONL}
    if verbose:
        for k, v in checks.items():
            print("  [%s] %s" % ("PASS" if v else "FAIL", k))
        print("SELF-TEST: %s (total $%.6f, cost log %s)"
              % ("OK" if ok else "FAIL", exp_total, COST_JSONL))
    return result


if __name__ == "__main__":
    _r = self_test()
    raise SystemExit(0 if _r["ok"] else 1)
