"""Batch 194: opt-in host callbacks for in-process Code Mode agent()/llm()."""
from __future__ import annotations

import os
import re
import time

_CALLBACK_NAMES = ("agent", "llm")


def enabled_callback_names(harness=None):
    raw = str(os.environ.get("GAMA_CODE_MODE_CALLBACKS") or "").strip().lower()
    if not raw or raw in ("0", "false", "off", "no"):
        return set()
    if harness is not None:
        try:
            if bool(harness._external_profile()):
                return set()
        except Exception:
            return set()  # fail closed on gate error
    toks = [x for x in re.split(r"[,\s]+", raw) if x]
    if any(t in ("1", "true", "on", "yes", "all") for t in toks):
        return set(_CALLBACK_NAMES)
    return {t for t in toks if t in _CALLBACK_NAMES}


def make_llm_callback(harness):
    h = harness

    def _llm(prompt, system=None, model=None, timeout_s=None):
        try:
            llm_chat = getattr(h, "llm_chat", None)
            if not callable(llm_chat):
                return {"ok": False, "err": "llm_chat unavailable"}
            msgs = []
            sys_txt = str(system or "").strip()
            if sys_txt:
                msgs.append({"role": "system", "content": sys_txt[:4000]})
            msgs.append({"role": "user", "content": str(prompt or "")[:8000]})
            try:
                tmo = max(0.05, min(120.0, float(timeout_s if timeout_s is not None else 60.0)))
            except Exception:
                tmo = 60.0
            kw = {"tools": None, "timeout": tmo, "temperature": 0.0}
            if model:
                _mv = str(model)[:80]
                _val = getattr(h, "_model_override_validate", None)
                if callable(_val):
                    try:
                        _norm = _val(_mv)
                        if not _norm:
                            return {"ok": False, "err": "unknown model", "model": _mv}
                        _mv = str(_norm)
                    except Exception:
                        return {"ok": False, "err": "invalid model", "model": _mv}
                kw["model"] = _mv
            res = llm_chat(msgs, **kw)
            if not isinstance(res, dict):
                res = {"ok": bool(res), "text": str(res)}
            if res.get("budget_precheck"):
                return {"ok": False, "err": "budget_precheck", "budget_precheck": True}
            msg = res.get("message") if isinstance(res.get("message"), dict) else {}
            text = str(msg.get("content") or res.get("text") or res.get("say") or "")[:8000]
            err = str(res.get("err") or res.get("error") or "")[:200]
            ok = bool(res.get("ok", True)) and bool(text) and not err
            out = {"ok": ok, "text": text, "model": str(res.get("model") or model or ""), "err": err}
            if isinstance(res.get("usage"), dict):
                out["usage"] = res.get("usage")
            return out
        except Exception as e:
            return {"ok": False, "err": "%s: %s" % (type(e).__name__, str(e)[:160])}

    return _llm


def make_agent_callback(harness):
    h = harness

    def _agent(task, agent=None, model=None, max_steps=None, timeout_s=None):
        try:
            allowed = getattr(h, "_toolset_allowed", None)
            try:
                if callable(allowed) and not allowed("subagent"):
                    return {"ok": False, "err": "subagent nije dozvoljen u toolsetu"}
            except Exception:
                return {"ok": False, "err": "toolset provjera nije dostupna"}  # fail closed
            _exec = getattr(h, "exec_tool", None)
            _sub = getattr(h, "tool_subagent", None)
            if not callable(_exec) and not callable(_sub):
                return {"ok": False, "err": "subagent nije dostupan"}
            try:
                tmo = max(0.05, min(600.0, float(timeout_s if timeout_s is not None else 60.0)))
            except Exception:
                tmo = 60.0
            if tmo < 5.0:  # tool_subagent enforces a 5s minimum; fail instead of overrunning deadline
                return {"ok": False, "err": "agent(): timeout_s mora biti >= 5s"}
            args = {"task": str(task or "")[:8000], "_deadline_ts": time.time() + tmo}
            if agent:
                args["agent"] = str(agent)[:80]
            if model:
                args["model"] = str(model)[:80]
            if max_steps is not None:
                try:
                    args["max_steps"] = max(1, min(20, int(max_steps)))
                except Exception:
                    return {"ok": False, "err": "nevazeci max_steps"}
            if callable(_exec):
                r = _exec("subagent", args)  # normal toolset/plan/hooks/policy gate
            else:
                r = _sub(**args)  # live harness wrapper takes no harness arg
            if not isinstance(r, dict):
                r = {"ok": bool(r), "say": str(r)}
            out = {"ok": bool(r.get("ok", False))}
            for k in ("say", "summary", "status", "sub_sid", "steps", "model", "timeout",
                      "guard", "cancelled", "err", "error"):
                if r.get(k) is not None:
                    v = r.get(k)
                    if k in ("say", "summary"):
                        out[k] = str(v)[:4000]
                    elif k in ("err", "error"):
                        out[k] = str(v)[:300]
                    else:
                        out[k] = v
            if isinstance(r.get("usage"), dict):
                out["usage"] = {kk: r["usage"][kk] for kk in
                                ("prompt_tokens", "completion_tokens", "cost_usd", "calls")
                                if kk in r["usage"]}
            if not out.get("ok") and not out.get("err"):
                out["err"] = str(r.get("error") or "subagent failed")[:300]
            return out
        except Exception as e:
            return {"ok": False, "err": "%s: %s" % (type(e).__name__, str(e)[:160])}

    return _agent


def callbacks_for_harness(harness):
    """Return {name: callable} when GAMA_CODE_MODE_CALLBACKS opts in, else None."""
    try:
        names = enabled_callback_names(harness)
        if not names:
            return None
        out = {}
        if "llm" in names:
            out["llm"] = make_llm_callback(harness)
        if "agent" in names:
            out["agent"] = make_agent_callback(harness)
        return out or None
    except Exception:
        return None
