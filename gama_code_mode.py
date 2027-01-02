#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_code_mode.py — CODE_MODE_V1: the model writes code instead of JSON tool calls.

Why: for 3+ dependent calls, JSON tool-calling pays for each tool's schema at every
step. Code Mode gives the model ONLY function signatures (name + arguments), the model
writes short Python that calls them, we execute it in a controlled environment.

Safety (fail-closed):
  * AST validation: only calls to whitelisted functions, literals,
    arithmetic, variables, if/for, print are allowed. No imports, attributes, lambdas,
    comprehensions, try/except, globals.
  * functions are mapped to our handlers via `exec_tool` (the same gates apply)
  * max 40 lines, max 10 tool calls, timeout per call
  * never SEND/IRREVERSIBLE without explicit allow

API:
  signatures(tools)            -> text with signatures for the prompt
  rank_tools(tools, query, k)   -> tool schemas ranked lexically for a query
  search_tools(tools, query, k) -> signature strings for matching tools
  lazy_catalog(tools, text)    -> pinned signatures + other tool names (lazy disclosure)
  build_messages(goal, tools)  -> messages for the model (lazy catalog for large catalogs)
  run(code, tool_names, call)  -> {ok, output, calls:[...], saved_tokens_est}
"""
from __future__ import annotations

import ast
import json
import os
import re
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

MAX_LINES = 40
MAX_TOOL_CALLS = 10

# Allowed safe builtins (no open/eval/exec/import/getattr...)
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


_TOKEN_RE = re.compile(r"[^a-z0-9]+")

_CORE_TOOLS = (
    "fs_read", "fs_write", "fs_edit", "apply_patch", "fs_grep", "fs_glob",
    "run", "shell", "test_run", "code_search_hybrid", "code_index",
    "tool_search", "list_tools", "subagent", "subagent_batch", "web_search",
    "git", "todo_write",
)


def _tokens(text: Any) -> List[str]:
    try:
        return [p for p in _TOKEN_RE.split(str(text or "").lower()) if p]
    except Exception:
        return []


def rank_tools(tools: Sequence[Dict[str, Any]], query: str, k: int = 8) -> List[Dict[str, Any]]:
    """Deterministic lexical ranking of tool schemas by name+description."""
    try:
        k_i = int(k)
    except Exception:
        k_i = 8
    if k_i <= 0:
        return []
    q_tokens = _tokens(query)
    if not q_tokens:
        return []
    ql = str(query or "").strip().lower()
    try:
        seq = list(tools or [])
    except Exception:
        return []
    items = []
    for idx, t in enumerate(seq):
        try:
            if not isinstance(t, dict):
                continue
            fn = t.get("function")
            if not isinstance(fn, dict):
                continue
            name = str(fn.get("name") or "").strip()
            if not name:
                continue
            nl = name.lower()
            desc = str(fn.get("description") or "").lower()
            name_tokens = set(_tokens(name))
            desc_tokens = set(_tokens(desc))
            score = 0
            if ql and nl == ql:
                score += 1000
            elif ql and nl.startswith(ql):
                score += 400
            elif ql and ql in nl:
                score += 200
            for tok in set(q_tokens):
                if tok == nl:
                    score += 300
                if tok in name_tokens:
                    score += 60
                elif tok in nl:
                    score += 30
                if tok in desc_tokens:
                    score += 10
                elif len(tok) >= 3 and tok in desc:
                    score += 3
            if len(ql) >= 3 and ql in desc:
                score += 15
            if score > 0:
                items.append((-score, nl, idx, t))
        except Exception:
            continue
    items.sort(key=lambda x: (x[0], x[1], x[2]))
    return [x[3] for x in items[:k_i]]


def search_tools(tools: Sequence[Dict[str, Any]], query: str, k: int = 8) -> List[str]:
    """Signature lines for tools matching `query` (lexical rank), max k."""
    try:
        if not str(query or "").strip():
            return []
        try:
            k_i = int(k)
        except Exception:
            k_i = 8
        if k_i <= 0:
            return []
        ranked = rank_tools(tools, query, k=k_i)
        if not ranked:
            return []
        return signatures(ranked).splitlines()[:k_i]
    except Exception:
        return []


def lazy_catalog(tools: Sequence[Dict[str, Any]], text: str = "",
                 pinned_k: int = 12, desc_cap: int = 60) -> str:
    """Lazy tool disclosure: pinned signatures + names-only list for the rest."""
    try:
        try:
            k_i = int(pinned_k)
        except Exception:
            k_i = 12
        try:
            seq = list(tools or [])
        except Exception:
            seq = []
        if not seq or k_i <= 0:
            return signatures(tools)
        order: List[str] = []
        by_name: Dict[str, Dict[str, Any]] = {}
        for t in seq:
            if not isinstance(t, dict):
                continue
            fn = t.get("function")
            if not isinstance(fn, dict):
                continue
            name = str(fn.get("name") or "").strip()
            if not name or name in by_name:
                continue
            by_name[name] = t
            order.append(name)
        if not order:
            return signatures(tools)
        pinned_names: List[str] = []
        seen: Set[str] = set()

        def _add(name: str) -> None:
            if len(pinned_names) >= k_i:
                return
            if name in by_name and name not in seen:
                seen.add(name)
                pinned_names.append(name)

        for t in rank_tools(seq, text, k=k_i):
            fn = t.get("function") if isinstance(t, dict) else {}
            if isinstance(fn, dict):
                _add(str(fn.get("name") or "").strip())
        for nm in _CORE_TOOLS:
            _add(nm)
        for nm in order:
            if len(pinned_names) >= k_i:
                break
            _add(nm)
        pinned = [by_name[n] for n in pinned_names]
        other_names = [n for n in order if n not in seen]
        other_text = ""
        if other_names:
            joined = ", ".join(other_names)
            try:
                import textwrap
                other_text = textwrap.fill(joined, width=100)
            except Exception:
                other_text = joined
        return ("Pinned tools (signatures):\n" + signatures(pinned, desc_cap=desc_cap) +
                "\nOther tools (names only; use search_tools(\"query\") to get signatures):\n" +
                other_text)
    except Exception:
        try:
            return signatures(tools)
        except Exception:
            return ""


def build_messages(goal: str, tools: Sequence[Dict[str, Any]],
                   lazy: Optional[bool] = None) -> List[Dict[str, str]]:
    try:
        env_raw = str(os.environ.get("GAMA_CODE_MODE_LAZY", "") or "").strip().lower()
    except Exception:
        env_raw = ""
    if lazy is False or env_raw in ("0", "false", "off", "no"):
        use_lazy = False
    elif lazy is not None:
        use_lazy = bool(lazy)
    else:
        try:
            n_tools = len(tools) if tools is not None else 0
        except Exception:
            n_tools = 0
        use_lazy = n_tools > 25 or env_raw in ("1", "true", "on", "yes")
    if not use_lazy:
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
    else:
        try:
            catalog = lazy_catalog(tools, str(goal or ""))
        except Exception:
            catalog = signatures(tools)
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
            "- Ako je rezultat greska ili listing umjesto sadrzaja, pozovi ispravnu funkciju sa ispravnim argumentom.\n"
            "- Ako alat nije u pinned listi, pozovi search_tools('upit') da dobijes njegov potpis, pa ga pozovi.\n\n"
            "%s" % (MAX_LINES, MAX_TOOL_CALLS, catalog)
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
            if (f.id not in allowed and f.id not in ("print", "search_tools")
                    and f.id not in _SAFE_BUILTINS):
                return False, "nepoznata funkcija: %s" % f.id, []
            if f.id not in ("print", "search_tools"):
                used.append(f.id)
    if len(used) > MAX_TOOL_CALLS:
        return False, "vise od %d poziva alata" % MAX_TOOL_CALLS, used
    return True, "", used


def run(code: str, allowed: Set[str], call: Callable[[str, Dict[str, Any]], Any],
        timeout_s: float = 30.0, tools: Optional[Sequence[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Execute code with mapped functions. `call(name, args)` returns a dict result."""
    ok, err, used = validate(code, allowed)
    if not ok:
        return {"ok": False, "err": err, "calls": [], "output": ""}
    out_buf: List[str] = []
    calls: List[Dict[str, Any]] = []
    ns: Dict[str, Any] = {}
    _tool_schemas: List[Dict[str, Any]] = []
    try:
        _allowed_lookup = set(allowed or [])
        if tools is not None:
            for _t in (tools or []):
                try:
                    _fn = _t.get("function") if isinstance(_t, dict) else None
                    if not isinstance(_fn, dict):
                        continue
                    _nm = str(_fn.get("name") or "").strip()
                    if _nm and _nm in _allowed_lookup:
                        _tool_schemas.append(_t)
                except Exception:
                    continue
        if not _tool_schemas:
            for _nm in sorted(str(x) for x in (allowed or []) if str(x or "").strip()):
                _tool_schemas.append({"function": {"name": _nm}})
    except Exception:
        _tool_schemas = []

    def _cm_search_tools(query: str, k: int = 8) -> List[str]:
        try:
            return search_tools(_tool_schemas, query, k=k)
        except Exception:
            return []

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
            if _nm in ("shell", "bash", "exec", "gamashell"):  # CODE_ALIAS_SHELL_V1: native shell is blocked by policy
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
    ns["search_tools"] = _cm_search_tools
    _NOISE_K = ("node", "cwd", "cached", "attempts", "verified", "_ts", "ms", "duration_ms")

    def _short(v, lim=400):
        t = v if isinstance(v, str) else str(v)
        t = t.replace("\r\n", "\n").strip()
        return t if len(t) <= lim else t[:lim].rstrip() + "..."

    def _human(v, depth=0):
        """Print in code mode: no raw dicts/JSON, as a clean message."""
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
    sys.path.insert(0, "~/.gamacode")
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
