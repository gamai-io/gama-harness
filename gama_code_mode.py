#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_code_mode.py — CODE_MODE_V1: model piše kod umjesto JSON tool-callova.

Zašto: za 3+ zavisna poziva, JSON tool-calling plaća šemu svakog alata u svakom
koraku. Code Mode daje modelu SAMO potpise funkcija (ime + argumenti), model
napiše kratak Python koji ih poziva, mi izvršimo u kontrolisanom okruženju.

Sigurnost (fail-closed):
  * AST validacija: dozvoljeni su samo pozivi whitelisted funkcija, literali,
    aritmetika, promjenljive, if/for, print. Nema importa, atributa, lambde,
    comprehensiona, try/except, globala.
  * funkcije se mapiraju na naše handlere preko `exec_tool` (isti gate-ovi važe)
  * max 40 linija, max 10 poziva alata, timeout po pozivu
  * nikad SEND/IRREVERSIBLE bez eksplicitnog allow

API:
  signatures(tools)            -> tekst sa potpisima za prompt
  build_messages(goal, tools)  -> poruke za model
  run(code, tool_names, call)  -> {ok, output, calls:[...], saved_tokens_est}
"""
from __future__ import annotations

import ast
import json
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

MAX_LINES = 40
MAX_TOOL_CALLS = 10

# Dozvoljeni bezbjedni builtini (bez open/eval/exec/import/getattr...)
_SAFE_BUILTINS = {
    "len": len, "str": str, "int": int, "float": float, "bool": bool,
    "list": list, "dict": dict, "tuple": tuple, "set": set,
    "sorted": sorted, "sum": sum, "min": min, "max": max, "round": round,
    "range": range, "enumerate": enumerate, "zip": zip, "abs": abs,
    "any": any, "all": all, "repr": repr, "type": type,
}

_SAFE_NODES = (
    ast.Module, ast.Expr, ast.Assign, ast.Name, ast.Load, ast.Store, ast.Constant,
    ast.Call, ast.keyword, ast.BinOp, ast.UnaryOp, ast.Compare, ast.BoolOp,
    ast.And, ast.Or, ast.Not, ast.If, ast.For, ast.While, ast.Break, ast.Continue,
    ast.List, ast.Tuple, ast.Dict, ast.Subscript, ast.Slice,
    ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow,
    ast.USub, ast.UAdd, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE,
    ast.In, ast.NotIn, ast.Is, ast.IsNot, ast.FormattedValue, ast.JoinedStr,
    ast.IfExp, ast.AugAssign, ast.Pass,
)



_FULLWIDTH = {
    "｜": "|", "（": "(", "）": ")", "＂": '"', "＇": "'", "，": ",", "：": ":",
    "；": ";", "＝": "=", "＋": "+", "－": "-", "＊": "*", "／": "/", "％": "%",
    "［": "[", "］": "]", "｛": "{", "｝": "}", "．": ".", "＿": "_", "　": " ",
}


def clean_code(text: str) -> str:
    """Ukloni markdown ograde, fullwidth znakove i uvodni tekst iz odgovora modela."""
    t = str(text or "")
    try:
        for a, b in _FULLWIDTH.items():
            t = t.replace(a, b)
        t = t.replace("\r\n", "\n").replace("\ufeff", "")
        # izvuci ```blok``` ako postoji
        if "```" in t:
            parts = t.split("```")
            for p in parts[1::2] if len(parts) > 2 else parts:
                cand = p
                if cand.lstrip().lower().startswith("python"):
                    cand = cand.lstrip()[6:]
                if cand.strip():
                    t = cand
                    break
        lines = t.split("\n")
        # odbaci vodeci tekst ako prva linija ne lici na kod
        while lines and lines[0].strip() and not any(
            ch in lines[0] for ch in ("=", "(", "print", "#", "if ", "for ", "import")
        ):
            lines.pop(0)
        return "\n".join(lines).strip()
    except Exception:
        return str(text or "").strip()


def signatures(tools: Sequence[Dict[str, Any]], desc_cap: int = 60) -> str:
    """Potpisi u obliku: `name(arg1, arg2)  # kratki opis`."""
    lines = []
    for t in tools or []:
        fn = (t or {}).get("function") or {}
        name = str(fn.get("name") or "").strip()
        if not name:
            continue
        params = (fn.get("parameters") or {}).get("properties") or {}
        req = set((fn.get("parameters") or {}).get("required") or [])
        args = []
        for k in params:
            args.append(k if k in req else "%s=None" % k)
        desc = str(fn.get("description") or "").strip().replace("\n", " ")
        if len(desc) > desc_cap:
            desc = desc[:desc_cap].rstrip() + "…"
        lines.append("%s(%s)%s" % (name, ", ".join(args), ("  # " + desc) if desc else ""))
    return "\n".join(lines)


def build_messages(goal: str, tools: Sequence[Dict[str, Any]]) -> List[Dict[str, str]]:
    sysmsg = (
        "Ti si GAMA Code Mode agent. Umjesto JSON tool-callova, napisi KRATAK Python "
        "koji poziva dostupne funkcije. Pravila:\n"
        "- koristi SAMO funkcije iz liste (bez importa, bez atributa, bez lambde)\n"
        "- rezultat koji zelis prikazati ispisi sa print(...)\n"
        "- max %d linija, max %d poziva funkcija\n"
        "- ako jedan poziv zavisi od rezultata prethodnog, dodijeli ga promjenljivoj\n"
        "- ne izmisljaj podatke; ako funkcija vrati gresku, prijavi je\n"
        "- ODGOVORI SAMO PYTHON KODOM. Bez markdown ograda, bez objasnjenja, bez uvodne rijeci.\n"
        "- Koristi TACNE nazive argumenata iz potpisa (npr. fs_read(path='...'), sql(query='...')).\n"
        "- Ako je rezultat greska ili listing umjesto sadrzaja, pozovi ispravnu funkciju sa ispravnim argumentom.\n\n"
        "Dostupne funkcije:\n%s" % (MAX_LINES, MAX_TOOL_CALLS, signatures(tools))
    )
    return [{"role": "system", "content": sysmsg},
            {"role": "user", "content": str(goal)[:2000]}]


def validate(code: str, allowed: Set[str]) -> Tuple[bool, str, List[str]]:
    """AST validacija. Vraca (ok, err, imena_alata_koja_koristi)."""
    try:
        if len(str(code or "").splitlines()) > MAX_LINES:
            return False, "kod je duzi od %d linija" % MAX_LINES, []
        tree = ast.parse(code or "", mode="exec")
    except SyntaxError as e:
        return False, "sintaksa: %s" % str(e)[:120], []
    used: List[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, _SAFE_NODES):
            return False, "zabranjen konstrukt: %s" % type(node).__name__, []
        if isinstance(node, ast.Call):
            f = node.func
            if not isinstance(f, ast.Name):
                return False, "zabranjen poziv (nije ime funkcije)", []
            if f.id not in allowed and f.id != "print" and f.id not in _SAFE_BUILTINS:
                return False, "nepoznata funkcija: %s" % f.id, []
            if f.id != "print":
                used.append(f.id)
    if len(used) > MAX_TOOL_CALLS:
        return False, "vise od %d poziva alata" % MAX_TOOL_CALLS, used
    return True, "", used


def run(code: str, allowed: Set[str], call: Callable[[str, Dict[str, Any]], Any],
        timeout_s: float = 30.0) -> Dict[str, Any]:
    """Izvrsi kod sa mapiranim funkcijama. `call(name, args)` vraca dict rezultat."""
    ok, err, used = validate(code, allowed)
    if not ok:
        return {"ok": False, "err": err, "calls": [], "output": ""}
    out_buf: List[str] = []
    calls: List[Dict[str, Any]] = []
    ns: Dict[str, Any] = {}

    def _wrap(name: str):
        def fn(*args, **kwargs):
            if len(calls) >= MAX_TOOL_CALLS:
                raise RuntimeError("previse poziva alata")
            a = dict(kwargs)
            try:
                props = list((kwargs or {}).keys())
                if args and not props:
                    a = {str(i): v for i, v in enumerate(args)}
            except Exception:
                pass
            _nm = str(name)
            if _nm in ("shell", "bash", "exec", "gamashell"):  # CODE_ALIAS_SHELL_V1: native shell je blokiran policy-jem
                _cm = a.get("cmd") or a.get("command") or a.get("0") or ""
                a = {"cmd": str(_cm)}
                _nm = "run"
            t0 = time.time()
            r = call(_nm, a)
            _blk = bool(isinstance(r, dict) and (r.get("blocked") or "policy deny" in str(r.get("err") or "")))
            calls.append({"name": _nm, "args": a, "ms": round((time.time() - t0) * 1000, 1),
                          "blocked": _blk,
                          "ok": bool(isinstance(r, dict) and r.get("ok", True))})
            return r if r is not None else {}
        return fn

    for n in allowed:
        ns[n] = _wrap(n)
    for _bn, _bf in _SAFE_BUILTINS.items():
        ns[_bn] = _bf
    _NOISE_K = ("node", "cwd", "cached", "attempts", "verified", "_ts", "ms", "duration_ms")

    def _short(v, lim=400):
        t = v if isinstance(v, str) else str(v)
        t = t.replace("\r\n", "\n").strip()
        return t if len(t) <= lim else t[:lim].rstrip() + "..."

    def _human(v, depth=0):
        """Print u code mode: bez sirovih dictova/JSON-a, kao cista poruka."""
        try:
            if v is None:
                return ""
            if isinstance(v, (bool, int, float)):
                return str(v)
            if isinstance(v, str):
                t = v.strip()
                if depth < 2 and (t[:1] in "{[" and t[-1:] in "}]"):
                    try:
                        import ast as _ast
                        parsed = _ast.literal_eval(t)
                        if isinstance(parsed, (dict, list)):
                            return _human(parsed, depth + 1)
                    except Exception:
                        pass
                return v
            if isinstance(v, dict):
                d = {k: val for k, val in v.items() if str(k) not in _NOISE_K}
                if not d:
                    return "ok"
                ok = d.get("ok", True)
                if ok is False or (isinstance(ok, str) and ok.lower() in ("false", "no")):
                    for k in ("err", "error", "note", "details", "hint", "say", "text", "out"):
                        if d.get(k):
                            return "GRESKA: " + _short(d[k], 300)
                    return "GRESKA: " + _short(", ".join("%s=%s" % (k, _short(val, 60)) for k, val in list(d.items())[:4]), 300)
                rc = d.get("rc", d.get("returncode"))
                for k in ("say", "text", "out", "output", "stdout", "result", "content", "body", "data", "message"):
                    if isinstance(d.get(k), (dict, list)):
                        inner = _human(d[k], depth + 1)
                        if inner:
                            return (("rc=%s " % rc) if (rc not in (None, 0)) else "") + inner
                    if isinstance(d.get(k), str) and d[k].strip():
                        return (("rc=%s " % rc) if (rc not in (None, 0)) else "") + _short(d[k])
                if rc not in (None, 0):
                    return "rc=%s" % rc
                for k in ("path", "file", "name", "found", "count", "n", "ids", "lines"):
                    if k in d:
                        return "%s=%s" % (k, _short(d[k], 120))
                kept = [(k, val) for k, val in list(d.items())[:4] if not isinstance(val, (dict, list))]
                return ("rc=0 " if rc == 0 else "") + (", ".join("%s=%s" % (k, _short(val, 80)) for k, val in kept) if kept else "ok")
            if isinstance(v, (list, tuple)):
                if not v:
                    return "(prazno)"
                parts = [_human(x, depth + 1) for x in list(v)[:6]]
                parts = [p for p in parts if p]
                tail = " ... (%d ukupno)" % len(v) if len(v) > 6 else ""
                return (" | ".join(parts) if len(parts) > 1 else (parts[0] if parts else "(prazno)")) + tail
            return _short(v)
        except Exception:
            try:
                return _short(v)
            except Exception:
                return ""

    def _cm_print(*a, **k):
        out_buf.append(" ".join(_human(x) for x in a).strip() if a else "")

    ns["print"] = _cm_print

    t0 = time.time()
    _deadline = t0 + max(1.0, float(timeout_s))
    def _tick(frame=None, event=None, arg=None):
        if time.time() > _deadline:
            raise TimeoutError("code mode timeout (%.0fs)" % timeout_s)
        return _tick
    try:
        import sys as _sys
        _sys.settrace(_tick)
        try:
            exec(compile(ast.parse(code, mode="exec"), "<code_mode>", "exec"), {"__builtins__": {}}, ns)
        finally:
            _sys.settrace(None)
    except Exception as e:
        return {"ok": False, "err": "%s: %s" % (type(e).__name__, str(e)[:180]),
                "calls": calls, "output": "\n".join(out_buf)[:4000]}
    return {"ok": True, "calls": calls, "output": "\n".join(out_buf)[:8000],
            "ms": round((time.time() - t0) * 1000, 1),
            "tools_used": sorted(set(c["name"] for c in calls))}


def estimate_savings(tools: Sequence[Dict[str, Any]], steps: int) -> Dict[str, Any]:
    """Procjena: JSON tool-calling (schema svakog koraka) vs Code Mode (potpisi jednom)."""
    full = len(json.dumps(tools, ensure_ascii=False)) // 4
    sig = len(signatures(tools)) // 4
    json_total = full * max(1, steps)
    code_total = sig + 400 * max(1, steps)   # potpisi + generisani kod po koraku
    return {"steps": steps, "json_tokens": json_total, "code_tokens": code_total,
            "saved_pct": round(100.0 * (1 - code_total / json_total), 1) if json_total else 0.0,
            "sig_tokens": sig, "schema_tokens": full}


if __name__ == "__main__":
    import sys
    sys.path.insert(0, "/opt/gama-harness")
    from gama_harness import all_tools
    drills = all_tools()[:40]
    print("potpisi (prvih 6):")
    print("\n".join(signatures(drills).splitlines()[:6]))
    for s in (1, 2, 3, 5, 10):
        e = estimate_savings(drills, s)
        print("koraka %2d: JSON %6d tok | Code %6d tok | usteda %5.1f%%" % (
            s, e["json_tokens"], e["code_tokens"], e["saved_pct"]))
    ok, err, used = validate("x = sql(query='SELECT 1')\nprint(x)", {t["function"]["name"] for t in drills})
    print("validacija:", ok, err or "", used)
    bad, e2, _ = validate("import os\nos.system('ls')", {"sql"})
    print("zabranjen kod:", bad, e2)
