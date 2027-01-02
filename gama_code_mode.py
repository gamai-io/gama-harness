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

Code Mode namespace helpers (inside run()):
  print(...)                     -> human-readable output
  search_tools(query, k=8)       -> tool signatures (lazy catalogs)
  call_tools(calls)              -> concurrent Promise.allSettled-style batch.
    calls: list/tuple of (name, args_dict) pairs or {"name": str, "args": dict} dicts.
    Returns list in input order; each entry:
      {"name", "ok", "result", "err", "status": "fulfilled"|"rejected",
       "value": result if ok else None, "reason": err if failed else None}
    Invalid/disallowed/over-quota entries are rejected individually; exceptions from
    a call become rejected entries. Max calls quota MAX_TOOL_CALLS is shared with
    normal wrapped calls and enforced under a lock; overall timeout marks pending
    entries rejected with err="timeout" (running threads are daemonized and may
    still finish side effects after the timeout; Python threads cannot be killed).
  agent(task, agent=None, model=None, max_steps=None, timeout_s=None) -> dict  (opt-in callback)
  llm(prompt, system=None, model=None, timeout_s=None) -> dict  (opt-in callback)
    Only available when callbacks=... is supplied by the host; not allowed in call_tools.
"""
from __future__ import annotations

import ast
import contextvars
import json
import os
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

MAX_LINES = 40
MAX_TOOL_CALLS = 10
_CALLBACK_NAMES = ("agent", "llm")
_CALLBACK_PARAMS = {
    "llm": ("prompt", "system", "model", "timeout_s"),
    "agent": ("task", "agent", "model", "max_steps", "timeout_s"),
}
_CALLBACK_DEFAULTS = {
    "llm": {"prompt": "", "system": None, "model": None},
    "agent": {"task": "", "agent": None, "model": None, "max_steps": None},
}


def _normalize_callbacks(callbacks):
    """Return (enabled_dict, err_or_None); unknown keys fail closed."""
    if callbacks is None:
        return {}, None
    if not isinstance(callbacks, dict):
        return {}, "callbacks mora biti dict"
    unknown = [str(k) for k in callbacks.keys() if k not in _CALLBACK_NAMES]
    if unknown:
        return {}, "nepoznat code_mode callback: %s" % unknown[0]
    out = {}
    for name in _CALLBACK_NAMES:
        if name in callbacks and callbacks[name] is not None:
            if not callable(callbacks[name]):
                return {}, "callback %s nije pozivljiv" % name
            out[name] = callbacks[name]
    return out, None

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
                   lazy: Optional[bool] = None,
                   callbacks: Optional[Dict[str, Callable[..., Any]]] = None) -> List[Dict[str, str]]:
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
            "- Ako je rezultat greska ili listing umjesto sadrzaja, pozovi ispravnu funkciju sa ispravnim argumentom.\n"
            "- Za vise nezavisnih poziva koristi call_tools([('tool', {...}), ...]) (paralelno; rezultati su u istom redoslijedu, provjeri ok/status svakog).\n\n"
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
            "- Ako alat nije u pinned listi, pozovi search_tools('upit') da dobijes njegov potpis, pa ga pozovi.\n"
            "- Za vise nezavisnih poziva koristi call_tools([('tool', {...}), ...]) (paralelno; rezultati su u istom redoslijedu, provjeri ok/status svakog).\n\n"
            "%s" % (MAX_LINES, MAX_TOOL_CALLS, catalog)
        )
    try:
        _cb_enabled, _cb_err = _normalize_callbacks(callbacks)
        _cb_lines = []
        if _cb_err is None:
            if "agent" in _cb_enabled:
                _cb_lines.append("- Ako trebas podzadatak/pod-agenta: agent(task='...', agent='general', model=None) vraca dict (ok, say/summary, status, steps); koristi ga umjesto rucnog lanca alata.")
            if "llm" in _cb_enabled:
                _cb_lines.append("- Za direktan LLM poziv bez alata: llm(prompt='...', system=None, model=None) vraca dict (ok, text).")
        if _cb_lines:
            sysmsg = sysmsg + "\n" + "\n".join(_cb_lines)
    except Exception:
        pass
    return [{"role": "system", "content": sysmsg},
            {"role": "user", "content": str(goal)[:2000]}]


def validate(code: str, allowed: Set[str],
             callbacks: Optional[Dict[str, Callable[..., Any]]] = None) -> Tuple[bool, str, List[str]]:
    """AST validacija. Vraca (ok, err, imena_alata_koja_koristi)."""
    _cb_map, _cb_err = _normalize_callbacks(callbacks)
    if _cb_err:
        return False, _cb_err, []
    try:
        if len(str(code or "").splitlines()) > MAX_LINES:
            return False, "kod je duzi od %d linija" % MAX_LINES, []
        tree = ast.parse(code or "", mode="exec")
    except SyntaxError as e:
        return False, "sintaksa: %s" % str(e)[:120], []
    used: List[str] = []
    special = ("print", "search_tools", "call_tools") + tuple(
        n for n in _CALLBACK_NAMES if n in _cb_map)  # special runtime names, not counted as tool calls
    for node in ast.walk(tree):
        if not isinstance(node, _SAFE_NODES):
            return False, "zabranjen konstrukt: %s" % type(node).__name__, []
        if isinstance(node, ast.Call):
            f = node.func
            if not isinstance(f, ast.Name):
                return False, "zabranjen poziv (nije ime funkcije)", []
            if f.id in _CALLBACK_NAMES and f.id not in _cb_map:
                return False, "%s() nije dostupna: code_mode callback nije omogucen" % f.id, []
            if (f.id not in allowed and f.id not in special
                    and f.id not in _SAFE_BUILTINS):
                return False, "nepoznata funkcija: %s" % f.id, []
            if f.id not in special:
                used.append(f.id)
    if len(used) > MAX_TOOL_CALLS:
        return False, "vise od %d poziva alata" % MAX_TOOL_CALLS, used
    return True, "", used


def run(code: str, allowed: Set[str], call: Callable[[str, Dict[str, Any]], Any],
        timeout_s: float = 30.0, tools: Optional[Sequence[Dict[str, Any]]] = None,
        callbacks: Optional[Dict[str, Callable[..., Any]]] = None) -> Dict[str, Any]:
    """Execute code with mapped functions. `call(name, args)` returns a dict result."""
    _cb_map, _cb_err = _normalize_callbacks(callbacks)
    if _cb_err:
        return {"ok": False, "err": _cb_err, "calls": [], "output": ""}
    ok, err, used = validate(code, allowed, callbacks=_cb_map)
    if not ok:
        return {"ok": False, "err": err, "calls": [], "output": ""}
    out_buf: List[str] = []
    calls: List[Dict[str, Any]] = []
    ns: Dict[str, Any] = {}
    _tool_schemas: List[Dict[str, Any]] = []
    _lock = threading.Lock()
    _quota = [0]  # shared MAX_TOOL_CALLS counter (wrapped calls + call_tools)
    _timed_out = [False]
    t0 = time.time()
    _deadline = t0 + max(1.0, float(timeout_s))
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

    def _normalize_call(name: str, a: Dict[str, Any]):
        _nm = str(name)
        if _nm in ("shell", "bash", "exec", "gamashell"):  # CODE_ALIAS_SHELL_V1: native shell is blocked by policy
            _cm = a.get("cmd") or a.get("command") or a.get("0") or ""
            return "run", {"cmd": str(_cm)}
        return _nm, a

    def _exec_call(_nm: str, a: Dict[str, Any]):
        _t0c = time.time()
        r = call(_nm, a)
        _blk = bool(isinstance(r, dict) and (r.get("blocked") or "policy deny" in str(r.get("err") or "")))
        _rec = {"name": _nm, "args": a, "ms": round((time.time() - _t0c) * 1000, 1),
                "blocked": _blk,
                "ok": bool(isinstance(r, dict) and r.get("ok", True))}
        with _lock:
            if not _timed_out[0]:
                calls.append(_rec)
        return r if r is not None else {}

    def _wrap(name: str):
        def fn(*args, **kwargs):
            with _lock:
                if _timed_out[0]:
                    raise TimeoutError("code mode timeout (%.0fs)" % timeout_s)
                if _quota[0] >= MAX_TOOL_CALLS:
                    raise RuntimeError("previse poziva alata")
                _quota[0] += 1
            a = dict(kwargs)
            try:
                props = list((kwargs or {}).keys())
                if args and not props:
                    a = {str(i): v for i, v in enumerate(args)}
            except Exception:
                pass
            _nm, a = _normalize_call(str(name), a)
            return _exec_call(_nm, a)
        return fn

    def _wrap_callback(name: str, cb: Callable[..., Any]):
        _params = _CALLBACK_PARAMS[name]
        _defaults = dict(_CALLBACK_DEFAULTS[name])
        def fn(*args, **kwargs):
            # validate args before consuming quota
            _assigned = {}
            if len(args) > len(_params):
                return {"ok": False, "err": "callback %s: previse argumenata" % name}
            for _i, _a in enumerate(args):
                _assigned[_params[_i]] = _a
            for _k, _v in kwargs.items():
                if _k not in _params:
                    return {"ok": False, "err": "callback %s: nepoznat argument: %s" % (name, _k)}
                if _k in _assigned:
                    return {"ok": False, "err": "callback %s: dupli argument: %s" % (name, _k)}
                _assigned[_k] = _v
            _vals = dict(_defaults)
            _vals.update({k: v for k, v in _assigned.items() if k != "timeout_s"})
            _raw_to = _assigned.get("timeout_s")
            with _lock:
                if _timed_out[0]:
                    raise TimeoutError("code mode timeout (%.0fs)" % timeout_s)
                if _quota[0] >= MAX_TOOL_CALLS:
                    raise RuntimeError("previse poziva alata")
                _quota[0] += 1
            _rem = _deadline - time.time()
            if _rem <= 0:
                with _lock:
                    _timed_out[0] = True
                raise TimeoutError("code mode timeout (%.0fs)" % timeout_s)
            _eff = _rem
            if _raw_to is not None:
                try:
                    _u = float(_raw_to)
                except Exception:
                    return {"ok": False, "err": "callback %s: nevazeci timeout_s" % name}
                if _u > 0:
                    _eff = min(_eff, _u)
            _eff = max(0.05, _eff)
            _cb_kw = {}
            if name == "llm":
                _cb_kw = {"prompt": str(_vals.get("prompt") if _vals.get("prompt") is not None else ""),
                          "system": _vals.get("system"), "model": _vals.get("model"),
                          "timeout_s": _eff}
            else:
                _cb_kw = {"task": str(_vals.get("task") if _vals.get("task") is not None else ""),
                          "agent": _vals.get("agent"), "model": _vals.get("model"),
                          "max_steps": _vals.get("max_steps"), "timeout_s": _eff}
            _t0c = time.time()
            try:
                _r = cb(**_cb_kw)
            except Exception as _ce:
                _rec = {"name": name, "args": _cb_kw, "ms": round((time.time() - _t0c) * 1000, 1),
                        "blocked": False, "ok": False, "callback": True}
                with _lock:
                    if not _timed_out[0]:
                        calls.append(_rec)
                return {"ok": False, "err": "callback %s: %s: %s" % (
                    name, type(_ce).__name__, str(_ce)[:200])}
            if not isinstance(_r, dict):
                _r = {"ok": True, "result": _r}
            _blk = bool(_r.get("blocked") or "policy deny" in str(_r.get("err") or ""))
            _rec = {"name": name, "args": _cb_kw, "ms": round((time.time() - _t0c) * 1000, 1),
                    "blocked": _blk, "ok": bool(_r.get("ok", True)), "callback": True}
            _late = False
            with _lock:
                if not _timed_out[0]:
                    calls.append(_rec)
                if time.time() > _deadline:
                    _timed_out[0] = True
                    _late = True
            if _late:
                raise TimeoutError("code mode timeout (%.0fs)" % timeout_s)
            return _r
        return fn

    def _rejected(name: Any, msg: str) -> Dict[str, Any]:
        return {"name": str(name or ""), "ok": False, "result": None, "err": str(msg),
                "status": "rejected", "value": None, "reason": str(msg)}

    def _parse_entry(entry: Any):
        if isinstance(entry, dict):
            nm = entry.get("name")
            a = entry.get("args", {})
            if a is None:
                a = {}
            if not isinstance(nm, str) or not nm.strip():
                return "", {}, "neispravan unos: name"
            if not isinstance(a, dict):
                return "", {}, "neispravan unos: args mora biti dict"
            return nm.strip(), dict(a), ""
        if isinstance(entry, (list, tuple)):
            if len(entry) != 2:
                return "", {}, "neispravan unos: ocekuje (name, args)"
            nm, a = entry[0], entry[1]
            if not isinstance(nm, str) or not nm.strip():
                return "", {}, "neispravan unos: name"
            if not isinstance(a, dict):
                return "", {}, "neispravan unos: args mora biti dict"
            return nm.strip(), dict(a), ""
        return "", {}, "neispravan unos"

    def _cm_call_tools(_batch):
        """Concurrent Promise.allSettled-style batch of tool calls (order preserved)."""
        try:
            seq = list(_batch) if isinstance(_batch, (list, tuple)) else None
        except Exception:
            seq = None
        if seq is None:
            return [_rejected("", "calls mora biti lista parova ili dictova")]
        entries: List[Dict[str, Any]] = [_rejected("", "nije pokrenuto") for _ in seq]
        work: List[Tuple[int, str, Dict[str, Any]]] = []
        for idx, entry in enumerate(seq):
            nm, a, perr = _parse_entry(entry)
            if perr:
                label = nm
                if not label:
                    try:
                        if isinstance(entry, dict) and entry.get("name") is not None:
                            label = str(entry.get("name"))
                        elif isinstance(entry, (list, tuple)) and entry:
                            label = str(entry[0])
                    except Exception:
                        label = ""
                entries[idx] = _rejected(label, perr)
                continue
            nn, na = _normalize_call(nm, a)
            if nm in _cb_map or nn in _cb_map:
                entries[idx] = _rejected(nm, "callback nije dozvoljen u call_tools")
                continue
            if nm not in _allowed_lookup and nn not in _allowed_lookup:
                entries[idx] = _rejected(nm, "nedozvoljen alat: %s" % nm)
                continue
            with _lock:
                if _timed_out[0]:
                    entries[idx] = _rejected(nn, "timeout")
                    continue
                if _quota[0] >= MAX_TOOL_CALLS:
                    entries[idx] = _rejected(nn, "previse poziva alata")
                    continue
                _quota[0] += 1
            work.append((idx, nn, na))
        if not work:
            return entries
        if _deadline - time.time() <= 0:
            for idx, nn, na in work:
                entries[idx] = _rejected(nn, "timeout")
            return entries
        def _job(nn: str, na: Dict[str, Any]):
            try:
                r = _exec_call(nn, na)
            except Exception as e:
                return _rejected(nn, "%s: %s" % (type(e).__name__, str(e)[:200]))
            okb = bool(r.get("ok", True)) if isinstance(r, dict) else True
            if okb:
                return {"name": nn, "ok": True, "result": r, "err": "",
                        "status": "fulfilled", "value": r, "reason": None}
            er = str(r.get("err") or r.get("error") or r.get("message") or "error") if isinstance(r, dict) else "error"
            return {"name": nn, "ok": False, "result": r, "err": er,
                    "status": "rejected", "value": None, "reason": er}

        results: List[Optional[Dict[str, Any]]] = [None] * len(work)
        done_cond = threading.Condition()
        remaining = [len(work)]

        def _runner(pos: int, nn: str, na: Dict[str, Any]):
            try:
                rr = _job(nn, na)
            except Exception as e:
                rr = _rejected(nn, "%s: %s" % (type(e).__name__, str(e)[:200]))
            with done_cond:
                results[pos] = rr
                remaining[0] -= 1
                done_cond.notify_all()

        for pos, (_orig_idx, nn, na) in enumerate(work):
            # each worker gets its own context snapshot (permission/profile/decision ContextVars)
            ctx = contextvars.copy_context()
            t = threading.Thread(target=ctx.run, args=(_runner, pos, nn, na),
                                 daemon=True, name="cm-call")
            t.start()
        timed_out = False
        _rem0 = max(0.0, _deadline - time.time())
        _wait_deadline = _deadline - min(0.25, _rem0 * 0.2)
        with done_cond:
            while remaining[0] > 0:
                rem = _wait_deadline - time.time()
                if rem <= 0:
                    timed_out = True
                    break
                done_cond.wait(timeout=min(rem, 0.05))
            if remaining[0] > 0:
                timed_out = True
            if timed_out:
                with _lock:
                    _timed_out[0] = True
            # Snapshot under the condition lock: a worker finishing after this
            # point must not turn a timed-out batch entry into "fulfilled".
            snapshot_results = list(results)
        for pos, (orig_idx, nn, na) in enumerate(work):
            rr = snapshot_results[pos]
            if isinstance(rr, dict):
                entries[orig_idx] = rr
            else:
                entries[orig_idx] = _rejected(nn, "timeout")
        return entries

    for n in allowed:
        if str(n) in _cb_map:
            continue
        ns[n] = _wrap(n)
    for _bn, _bf in _SAFE_BUILTINS.items():
        ns[_bn] = _bf
    ns["search_tools"] = _cm_search_tools
    ns["call_tools"] = _cm_call_tools
    for _cn in _CALLBACK_NAMES:
        if _cn in _cb_map:
            ns[_cn] = _wrap_callback(_cn, _cb_map[_cn])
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
        with _lock:
            _timed_out[0] = True
            snapshot = list(calls)
        return {"ok": False, "err": "%s: %s" % (type(e).__name__, str(e)[:180]),
                "calls": snapshot, "output": "\n".join(out_buf)[:4000]}
    with _lock:
        snapshot = list(calls)
    return {"ok": True, "calls": snapshot, "output": "\n".join(out_buf)[:8000],
            "ms": round((time.time() - t0) * 1000, 1),
            "tools_used": sorted(set(c["name"] for c in snapshot))}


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
