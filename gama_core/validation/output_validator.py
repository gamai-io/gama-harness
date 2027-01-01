# -*- coding: utf-8 -*-
"""GAMA_OUTPUT_VALIDATOR_V1 (2026-11-13).

Validates text returned by models (code/JSON/SQL) before the UI displays it
or applies it as a diff. SGLang constrained decoding is not available (we are not
an inference engine), so we do validate+repair on the output.

Input:  validate(text, kind="code|json|sql|python|js")
Output: {ok, kind, errors:[{message,line,col}], repaired:bool, text,
        error, line, col}

- python: ast.parse + py_compile in a temp file (timeout 5 s)
- json:   json.loads; if it fails, extract the ```json block and fix trailing commas
- sql:    SELECT/WITH + balanced parentheses/quotes (ignores comments)
- js:     node --check (if node exists), otherwise bracket/quote balance
- code:   auto-detect language from ```lang, then heuristics
"""

from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

__all__ = ["detect_kind", "normalize_kind", "validate"]

_FENCE_RE = re.compile(r"```([\w#+.\-]*)[ \t]*\r?\n(.*?)```", re.DOTALL)
_SQL_HEAD_RE = re.compile(r"(?is)^\s*(select|with)\b")

_KIND_ALIASES = {
    "py": "python",
    "python": "python",
    "python3": "python",
    "json": "json",
    "jsonc": "json",
    "json5": "json",
    "sql": "sql",
    "js": "js",
    "javascript": "js",
    "mjs": "js",
    "cjs": "js",
    "node": "js",
    "code": "code",
    "auto": "code",
    "": "code",
}


def _err(message, line=None, col=None):
    return {"message": str(message), "line": line, "col": col}


def _line_col(text, index):
    """1-based (line, col) za offset u tekstu."""
    if index is None or index < 0:
        return None, None
    index = min(index, len(text))
    line = text.count("\n", 0, index) + 1
    last = text.rfind("\n", 0, index)
    col = index - last if last >= 0 else index + 1
    return line, col


def _first_fence(text):
    """Return (lang, code) of the first ```block or (None, None)."""
    m = _FENCE_RE.search(text)
    if not m:
        return None, None
    return (m.group(1) or "").strip().lower(), m.group(2)


def normalize_kind(kind):
    return _KIND_ALIASES.get(str(kind or "").strip().lower(), "code")


def detect_kind(text):
    """Detect language from ```lang, otherwise heuristics. Return python/json/sql/js/code."""
    lang, block = _first_fence(text or "")
    if lang:
        mapped = _KIND_ALIASES.get(lang)
        if mapped and mapped != "code":
            return mapped
    code = block if block is not None else (text or "")
    s = code.strip()
    if not s:
        return "code"
    if s[0] in "{[":
        try:
            json.loads(s)
            return "json"
        except (ValueError, TypeError):
            if re.search(r'"[^"\n]*"\s*:', s[:4000]):
                return "json"
    if _SQL_HEAD_RE.match(_strip_sql_comments(s)):
        return "sql"
    if re.search(r"(?m)^\s*(?:def |class |import |from \S+ import |async def )", s):
        return "python"
    if re.search(r"\b(?:function|const|let|var|=>|console\.log|export|module\.exports)\b", s):
        return "js"
    if re.search(r"\b(?:printf|include|std::|public static void)\b", s):
        return "code"
    return "code"


def _strip_sql_comments(code):
    """Strip leading comments/whitespace (for SELECT/WITH check)."""
    s = code
    while True:
        s = s.lstrip()
        if s.startswith("--"):
            nl = s.find("\n")
            s = "" if nl < 0 else s[nl + 1:]
            continue
        if s.startswith("/*"):
            end = s.find("*/")
            s = "" if end < 0 else s[end + 2:]
            continue
        return s


def _unwrap(text, kind):
    """If the text is a single ```block, return the interior; otherwise the original."""
    lang, block = _first_fence(text)
    if block is None:
        return text
    wanted = normalize_kind(kind)
    if lang:
        mapped = _KIND_ALIASES.get(lang)
        if mapped and mapped != "code" and mapped != wanted:
            return text
    return block


def _validate_python(code):
    try:
        ast.parse(code)
    except SyntaxError as exc:
        return [_err(exc.msg or "syntax error", exc.lineno, exc.offset)]
    except (ValueError, TypeError) as exc:
        return [_err(exc)]

    with tempfile.TemporaryDirectory(prefix="gama_val_") as tmp:
        path = os.path.join(tmp, "snippet.py")
        try:
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(code)
        except OSError as exc:
            return [_err("temp write failed: %s" % exc)]
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "py_compile", path],
                capture_output=True,
                text=True,
                timeout=5,
            )
        except subprocess.TimeoutExpired:
            return [_err("py_compile timeout (>5s)")]
        except OSError as exc:
            return [_err("py_compile nije pokrenut: %s" % exc)]
        if proc.returncode != 0:
            msg = (proc.stderr or proc.stdout or "").strip() or "py_compile failed"
            line = None
            col = None
            m = re.search(r":(\d+):(\d+)", msg)
            if m:
                line, col = int(m.group(1)), int(m.group(2))
            else:
                m = re.search(r"line (\d+)", msg)
                if m:
                    line = int(m.group(1))
            last = msg.splitlines()[-1] if msg else "py_compile failed"
            return [_err(last, line, col)]
    return []


def _strip_trailing_commas(code):
    """Remove commas immediately before } or ] outside strings."""
    out = []
    in_str = False
    quote = ""
    esc = False
    i = 0
    n = len(code)
    while i < n:
        ch = code[i]
        if in_str:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == quote:
                in_str = False
            i += 1
            continue
        if ch in ('"', "'"):
            in_str = True
            quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == ",":
            j = i + 1
            while j < n and code[j] in " \t\r\n":
                j += 1
            if j < n and code[j] in "}]":
                i += 1
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def _parse_json(text):
    return json.loads(text)


def _validate_json(text):
    try:
        _parse_json(text)
        return [], False, text
    except json.JSONDecodeError as exc:
        errors = [_err(exc.msg, exc.lineno, exc.colno)]
    except (ValueError, TypeError) as exc:
        errors = [_err(exc)]

    lang, block = _first_fence(text)
    candidates = []
    if block is not None:
        candidates.append(block.strip())
    candidates.append(text.strip())
    if lang in ("json", "jsonc", "json5") and block is not None:
        candidates.insert(0, block.strip())

    seen = set()
    for cand in candidates:
        if not cand or cand in seen:
            continue
        seen.add(cand)
        try:
            _parse_json(cand)
            return [], False, cand
        except (ValueError, TypeError):
            pass
        fixed = _strip_trailing_commas(cand)
        if fixed == cand:
            continue
        try:
            _parse_json(fixed)
            return [], True, fixed
        except json.JSONDecodeError as exc:
            errors = [_err(exc.msg, exc.lineno, exc.colno)]
        except (ValueError, TypeError) as exc:
            errors = [_err(exc)]
    return errors, False, text


def _sql_balance(code):
    errors = []
    stack = []
    single_open = None
    double_open = None
    i = 0
    n = len(code)
    while i < n:
        ch = code[i]
        nxt = code[i + 1] if i + 1 < n else ""
        if single_open is not None:
            if ch == "'":
                if nxt == "'":
                    i += 2
                    continue
                single_open = None
            i += 1
            continue
        if double_open is not None:
            if ch == '"':
                if nxt == '"':
                    i += 2
                    continue
                double_open = None
            i += 1
            continue
        if ch == "-" and nxt == "-":
            nl = code.find("\n", i + 2)
            i = n if nl < 0 else nl + 1
            continue
        if ch == "/" and nxt == "*":
            end = code.find("*/", i + 2)
            i = n if end < 0 else end + 2
            continue
        if ch == "'":
            single_open = i
            i += 1
            continue
        if ch == '"':
            double_open = i
            i += 1
            continue
        if ch == "(":
            stack.append(i)
        elif ch == ")":
            if stack:
                stack.pop()
            else:
                line, col = _line_col(code, i)
                errors.append(_err("nebalansirana zagrada: ')' bez '('", line, col))
        i += 1

    if single_open is not None:
        line, col = _line_col(code, single_open)
        errors.append(_err("nebalansiran jednostruki navodnik", line, col))
    if double_open is not None:
        line, col = _line_col(code, double_open)
        errors.append(_err("nebalansiran dvostruki navodnik", line, col))
    for pos in reversed(stack):
        line, col = _line_col(code, pos)
        errors.append(_err("nebalansirana zagrada: '(' bez ')'", line, col))
    return errors


def _validate_sql(code):
    stripped = code.strip()
    if not stripped:
        return [_err("prazan SQL")]
    errors = []
    if not _SQL_HEAD_RE.match(_strip_sql_comments(stripped)):
        errors.append(_err("SQL mora početi sa SELECT ili WITH"))
    errors.extend(_sql_balance(code))
    return errors


def _balance_brackets(code):
    pairs = {")": "(", "]": "[", "}": "{"}
    stack = []
    errors = []
    in_str = None
    esc = False
    for i, ch in enumerate(code):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == in_str:
                in_str = None
            continue
        if ch in ("'", '"', "`"):
            in_str = ch
            continue
        if ch in "([{":
            stack.append((ch, i))
        elif ch in ")]}":
            if not stack or stack[-1][0] != pairs[ch]:
                line, col = _line_col(code, i)
                errors.append(_err("nebalansiran '%s'" % ch, line, col))
            else:
                stack.pop()
    if in_str:
        errors.append(_err("nebalansiran navodnik %s" % in_str))
    for ch, pos in reversed(stack):
        line, col = _line_col(code, pos)
        errors.append(_err("nebalansiran '%s'" % ch, line, col))
    return errors


def _parse_node_error(stderr, code):
    msg = (stderr or "").strip()
    if not msg:
        return _err("node --check failed")
    line = None
    col = None
    m = re.search(r"\.mjs:(\d+)(?::(\d+))?", msg)
    if m:
        line = int(m.group(1))
        col = int(m.group(2)) if m.group(2) else None
    lines = [ln.strip() for ln in msg.splitlines() if ln.strip()]
    reason = "node --check failed"
    for ln in lines:
        if "SyntaxError:" in ln:
            reason = ln.split("SyntaxError:", 1)[1].strip()
            break
    else:
        if lines:
            reason = lines[-1]
    return _err(reason, line, col)


def _validate_js(code):
    node = shutil.which("node")
    if not node:
        return _balance_brackets(code)
    with tempfile.TemporaryDirectory(prefix="gama_val_") as tmp:
        path = os.path.join(tmp, "snippet.mjs")
        try:
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(code)
        except OSError as exc:
            return [_err("temp write failed: %s" % exc)]
        try:
            proc = subprocess.run(
                [node, "--check", path],
                capture_output=True,
                text=True,
                timeout=5,
            )
        except subprocess.TimeoutExpired:
            return [_err("node --check timeout (>5s)")]
        except OSError as exc:
            return _balance_brackets(code) or [_err("node --check nije pokrenut: %s" % exc)]
        if proc.returncode != 0:
            return [_parse_node_error(proc.stderr or proc.stdout, code)]
    return []


_DISPATCH = {
    "python": _validate_python,
    "json": _validate_json,
    "sql": _validate_sql,
    "js": _validate_js,
}


def _pack(kind, errors, repaired, text):
    result = {
        "ok": not errors,
        "kind": kind,
        "errors": errors,
        "repaired": bool(repaired),
        "text": text,
    }
    first = errors[0] if errors else {}
    result.update(
        {
            "error": first.get("message"),
            "line": first.get("line"),
            "col": first.get("col"),
        }
    )
    return result


def validate(text, kind="code"):
    """Validate model output. See module docstring."""
    if text is None:
        text = ""
    elif not isinstance(text, str):
        text = str(text)

    requested = normalize_kind(kind)
    if not text.strip():
        return _pack(requested, [_err("prazan tekst")], False, text)

    resolved = detect_kind(text) if requested == "code" else requested

    code = _unwrap(text, resolved)
    if resolved == "json":
        errors, repaired, checked = _validate_json(code)
        return _pack("json", errors, repaired, checked)

    validator = _DISPATCH.get(resolved)
    if validator is None:
        resolved = "code"
        errors = _balance_brackets(code)
    else:
        errors = validator(code)
    return _pack(resolved, errors, False, code)
