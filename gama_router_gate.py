#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gama_router_gate.py — ROUTER GATE + OOS + CASCADE (2026-10-16)

Combines research findings (Kiss the Future / GitHub MCP + deep research) into ONE
deterministic layer ABOVE gama_router2.classify. Does NOT change classify() — only
adds fields and a decision, so integration is additive (flag ROUTER_GATE_V1).

Why (from 2025-2026 research):
  * deterministic first layer (0 LLM calls), escalate ONLY on low confidence;
  * OOS (out-of-scope) class: unknown -> NEVER force a tool, let it into the full loop;
  * cascade: confident intent -> 'fast', medium -> 'smart', uncertain -> 'escalate';
  * verification as an escalation signal (risk 0.5-0.7 -> must verify the result).

Output of apply(text):
  {"engine","risk","domain","mode","reason",   # from router2 (unchanged)
   "confidence": 0..1, "oos": bool, "gate": fast|smart|cascade|escalate|block,
   "escalate": bool, "verify": bool, "forced_tool": str|None}

FLAG: ROUTER_GATE_V1=0 disables (default 1 = enabled).
"""
from __future__ import annotations

import os
import re

try:
    import gama_router2 as _R2
except Exception:  # pragma: no cover
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import gama_router2 as _R2

_H = _R2._hits
_SQL_STRONG = _R2._SQL_STRONG
_HC_ACT = _R2._HC_ACT
_HC_NODE = _R2._HC_NODE

_Q_RE = re.compile(
    r"\?|\b(kako|zasto|zašto|sta|šta|koji|koja|koje|ko|kada|gdje|gde|koliko|objasni|"
    r"navedi|nabroji|uporedi|predlozi|predloži|daj mi|napisi|napiši|napravi|kreiraj|"
    r"izradi|pomogni|reci|kazi|kaži|sta je|šta je|kratko|detaljno)\b", re.I)


def _looks_like_question(t):
    return bool(_Q_RE.search(t or ""))

# pragovi (env-tunable)
CONF_FAST = float(os.environ.get("ROUTER_GATE_FAST", "0.80"))
CONF_SMART = float(os.environ.get("ROUTER_GATE_SMART", "0.50"))
VERIFY_RISK = float(os.environ.get("ROUTER_GATE_VERIFY_RISK", "0.50"))


def enabled() -> bool:
    return os.environ.get("ROUTER_GATE_V1", "1").strip().lower() not in ("0", "false", "no", "off")


def _confidence(text: str, r: dict) -> float:
    """Deterministic confidence (no LLM) from engine + signals."""
    eng = str(r.get("engine") or "")
    dom = str(r.get("domain") or "")
    t = (text or "").lower()
    if eng == "block":
        return 1.0
    if eng in ("sql", "motor") or dom == "sql":
        # router2: engine for the SQL domain is 'motor' (domain=='sql'). Strong DB word => high conf.
        return 0.90 if _H(t, _SQL_STRONG) else 0.45
    if eng == "hc" or dom == "hc":
        a, n = bool(_H(t, _HC_ACT)), bool(_H(t, _HC_NODE))
        if a and n:
            return 0.90
        return 0.55 if (a or n) else 0.40
    if eng in ("opencode", "code") or dom == "code":
        return 0.85
    if eng == "media" or dom == "media":
        return 0.85
    if eng == "wa":
        return 0.90
    if eng in ("claude", "swarm", "dag"):
        return 0.80
    if eng == "vllm":
        return 0.90 if t.strip() else 0.30
    if eng == "chat":
        if len(t) < 3:
            return 0.10
        if _looks_like_question(t) or len(t) >= 25:
            return 0.60
        return 0.45
    return 0.40


def apply(text: str) -> dict:
    """classify() + confidence + OOS + gate/cascade odluka."""
    r = dict(_R2.classify(text))
    eng = str(r.get("engine") or "")
    risk = float(r.get("risk", 0.0) or 0.0)
    conf = _confidence(text, r)

    if eng == "block":
        gate, escalate, oos = "block", False, False
    elif conf >= CONF_FAST:
        gate, escalate, oos = "fast", False, False
    elif conf >= CONF_SMART:
        gate, escalate, oos = "smart", False, False
    else:
        gate, escalate, oos = "escalate", True, True

    verify = bool(risk >= VERIFY_RISK) and eng not in ("block",)
    forced = eng if (gate in ("fast", "smart") and not oos and eng not in ("chat", "block")) else None

    r.update({
        "confidence": round(conf, 3),
        "oos": oos,
        "gate": gate,
        "escalate": escalate,
        "verify": verify,
        "forced_tool": forced,
    })
    return r


def health() -> dict:
    return {"enabled": enabled(),
            "thresholds": {"fast": CONF_FAST, "smart": CONF_SMART, "verify_risk": VERIFY_RISK},
            "engines": sorted(set(_R2._LANAC.keys()))}


if __name__ == "__main__":
    import json
    import sys
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    samples = sys.argv[1:] or [
        "rm -rf /",
        "koliko ima kupaca u bazi vp2026",
        "otvori notepad na podrumu",
        "zdravo kako si",
        "napisi python funkciju za CSV",
        "asdkjh qwerty zxcv nesto sasvim nepoznato i dugacko bez signala",
    ]
    for s in samples:
        print(json.dumps(apply(s), ensure_ascii=False))
