#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LSP_LIVE_V1 — live code intelligence for Python (stdlib only).

Provides four read-only operations used by the harness:

    diagnostics(path) -> {ok, via, items:[{file,line,severity,msg}]}
    symbols(path)     -> {ok, items:[{name,kind,line}]}
    references(path, symbol) -> {ok, root, symbol, items:[{file,line}]}
    hover(path, line) -> {ok, file, line, text, symbol}

``diagnostics`` prefers ``pyright --outputjson`` (timeout 30s, cwd = file's
directory) and falls back to a pure-stdlib ``compile()`` check (py_compile
style) when pyright is missing, fails, or times out.

This module does NOT import or modify ``gama_harness.py``. Nothing is
registered anywhere: the caller decides whether to expose it as a tool.
All four functions confine the target path to /tmp, /root, /opt, /home.

CLI:
    python3 gama_lsp_live.py diag    <path> [--json]
    python3 gama_lsp_live.py symbols <path> [--json]
    python3 gama_lsp_live.py refs    <path> --symbol NAME [--json]
    python3 gama_lsp_live.py hover   <path> --line N [--json]
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import sys

VERSION = "LSP_LIVE_V1"

_ALLOWED_ROOTS = ("/tmp", "/root", "/opt", "/home")
_SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv",
    "env", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".tox", "dist",
    "build", ".idea", ".vscode", ".eggs", "site-packages",
}
_MAX_FILES = 20000
_MAX_BYTES = 2 * 1024 * 1024
_PYRIGHT_TIMEOUT = 30


class LspLiveError(Exception):
    """Raised for invalid input paths/arguments."""


def _guard(path: str) -> str:
    """Resolve ``path`` and confine it to the allowed roots."""
    if not isinstance(path, str) or not path.strip():
        raise LspLiveError("path je obavezan")
    real = os.path.realpath(os.path.expanduser(path.strip()))
    allowed = False
    for root in _ALLOWED_ROOTS:
        if real == root or real.startswith(root + os.sep):
            allowed = True
            break
    if not allowed:
        raise LspLiveError(
            "putanja van dozvoljenih rootova (%s): %s"
            % (", ".join(_ALLOWED_ROOTS), real)
        )
    if not os.path.isfile(real):
        raise LspLiveError("file does not exist: %s" % real)
    if not os.access(real, os.R_OK):
        raise LspLiveError("fajl nije citljiv: %s" % real)
    return real


def _read(real: str) -> str:
    with open(real, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read()


# --------------------------------------------------------------------------- #
# diagnostics
# --------------------------------------------------------------------------- #
def _pyright_diagnostics(real: str):
    """Run pyright --outputjson. Returns (items, ok) or None if unusable."""
    exe = shutil.which("pyright")
    if not exe:
        return None
    cwd = os.path.dirname(real) or "."
    try:
        proc = subprocess.run(
            [exe, "--outputjson", real],
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=_PYRIGHT_TIMEOUT,
            text=True,
        )
    except (subprocess.TimeoutExpired, OSError):
        return None
    raw = (proc.stdout or "").strip()
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None

    items = []
    for diag in data.get("generalDiagnostics") or []:
        rng = diag.get("range") or {}
        start = rng.get("start") or {}
        line = int(start.get("line", 0)) + 1
        items.append({
            "file": diag.get("file") or real,
            "line": line,
            "severity": (diag.get("severity") or "error").lower(),
            "msg": diag.get("message") or "",
        })

    summary = data.get("summary") or {}
    error_count = summary.get("errorCount")
    if isinstance(error_count, int):
        ok = error_count == 0
    else:
        ok = not any(i["severity"] == "error" for i in items)
    return items, ok


def _compile_diagnostics(real: str):
    """Pure-stdlib py_compile-style check. Returns (items, ok)."""
    try:
        src = _read(real)
    except OSError as exc:
        return [{"file": real, "line": 0, "severity": "error", "msg": str(exc)}], False
    try:
        compile(src, real, "exec")
        return [], True
    except SyntaxError as exc:
        return [{
            "file": exc.filename or real,
            "line": int(exc.lineno or 0),
            "severity": "error",
            "msg": "%s: %s" % (type(exc).__name__, exc.msg or "syntax error"),
        }], False
    except (ValueError, TypeError) as exc:
        return [{
            "file": real,
            "line": 0,
            "severity": "error",
            "msg": "%s: %s" % (type(exc).__name__, exc),
        }], False


def diagnostics(path: str) -> dict:
    """Syntax/type diagnostics for a Python file."""
    try:
        real = _guard(path)
    except LspLiveError as exc:
        return {"ok": False, "via": "guard", "items": [], "error": str(exc)}

    via = "pyright"
    result = _pyright_diagnostics(real)
    if result is None:
        via = "py_compile"
        items, ok = _compile_diagnostics(real)
    else:
        items, ok = result
    return {"ok": ok, "via": via, "file": real, "items": items}


# --------------------------------------------------------------------------- #
# symbols (AST)
# --------------------------------------------------------------------------- #
def symbols(path: str) -> dict:
    """List def/class nodes with 1-based line numbers (AST, not LSP)."""
    try:
        real = _guard(path)
        tree = ast.parse(_read(real), filename=real)
    except LspLiveError as exc:
        return {"ok": False, "items": [], "error": str(exc)}
    except SyntaxError as exc:
        return {
            "ok": False,
            "items": [],
            "error": "SyntaxError: %s (linija %s)" % (exc.msg, exc.lineno),
        }

    items = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            kind = "class"
        elif isinstance(node, ast.AsyncFunctionDef):
            kind = "async def"
        elif isinstance(node, ast.FunctionDef):
            kind = "def"
        else:
            continue
        items.append({
            "name": node.name,
            "kind": kind,
            "line": int(getattr(node, "lineno", 0)),
            "end_line": int(getattr(node, "end_lineno", 0) or 0),
        })
    items.sort(key=lambda x: (x["line"], x["name"]))
    return {"ok": True, "file": real, "items": items}


# --------------------------------------------------------------------------- #
# references (word-boundary grep over the file's repo root)
# --------------------------------------------------------------------------- #
def _iter_py_files(root: str):
    seen = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames
            if d not in _SKIP_DIRS and not d.startswith(".git")
        )
        for name in sorted(filenames):
            if not name.endswith(".py"):
                continue
            full = os.path.join(dirpath, name)
            try:
                if os.path.getsize(full) > _MAX_BYTES:
                    continue
            except OSError:
                continue
            seen += 1
            if seen > _MAX_FILES:
                return
            yield full


def references(path: str, symbol: str) -> dict:
    """Find whole-word occurrences of ``symbol`` under the file's directory."""
    try:
        real = _guard(path)
    except LspLiveError as exc:
        return {"ok": False, "items": [], "error": str(exc)}
    if not isinstance(symbol, str) or not symbol.strip():
        return {"ok": False, "items": [], "error": "symbol je obavezan"}
    symbol = symbol.strip()
    root = os.path.dirname(real) or "."

    pattern = re.compile(
        r"(?<![A-Za-z0-9_])" + re.escape(symbol) + r"(?![A-Za-z0-9_])"
    )
    items = []
    for full in _iter_py_files(root):
        try:
            with open(full, "r", encoding="utf-8", errors="replace") as fh:
                for lineno, text in enumerate(fh, 1):
                    if pattern.search(text):
                        items.append({"file": full, "line": lineno})
        except OSError:
            continue
    return {"ok": True, "root": root, "symbol": symbol, "items": items}


# --------------------------------------------------------------------------- #
# hover (best-effort: line text + enclosing/nearest symbol)
# --------------------------------------------------------------------------- #
def _symbol_at_line(tree: ast.AST, line: int):
    best = None
    best_start = -1
    best_priority = -1

    def visit(node):
        nonlocal best, best_start, best_priority
        start = getattr(node, "lineno", None)
        end = getattr(node, "end_lineno", None)
        if start is not None and end is not None and start <= line <= end:
            name = None
            priority = 0
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = node.name
                priority = 2
            elif isinstance(node, ast.Name):
                name = node.id
                priority = 1
            elif isinstance(node, ast.arg):
                name = node.arg
                priority = 1
            if name and (start, priority) > (best_start, best_priority):
                best = name
                best_start = start
                best_priority = priority
        for child in ast.iter_child_nodes(node):
            visit(child)

    visit(tree)
    return best


def hover(path: str, line: int) -> dict:
    """Return the source line and the nearest symbol (AST best-effort)."""
    try:
        real = _guard(path)
        if line is None or int(line) < 1:
            raise LspLiveError("line mora biti >= 1")
        line = int(line)
        src = _read(real)
    except LspLiveError as exc:
        return {"ok": False, "error": str(exc)}
    except (TypeError, ValueError) as exc:
        return {"ok": False, "error": "line nije broj: %s" % exc}

    lines = src.splitlines()
    text = lines[line - 1] if 0 <= line - 1 < len(lines) else ""
    if not text.strip():
        return {"ok": False, "file": real, "line": line, "text": text,
                "symbol": None, "error": "linija je prazna ili van opsega"}

    try:
        tree = ast.parse(src, filename=real)
    except SyntaxError:
        return {"ok": False, "file": real, "line": line, "text": text,
                "symbol": None, "error": "SyntaxError (AST nedostupan)"}

    symbol = _symbol_at_line(tree, line)
    return {"ok": True, "file": real, "line": line, "text": text,
            "symbol": symbol, "via": "ast"}


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def _human(cmd: str, res: dict) -> str:
    if not res.get("ok"):
        return "GRESKA: %s" % (res.get("error") or res.get("items"))

    if cmd == "diag":
        out = ["OK (%s)" % res.get("via")] if res["ok"] else ["GRESKE (%s)" % res.get("via")]
        for it in res["items"]:
            out.append("  %s:%s [%s] %s"
                       % (it["file"], it["line"], it["severity"], it["msg"]))
        return "\n".join(out)

    if cmd == "symbols":
        out = ["%s %s  (linija %s)" % (it["kind"], it["name"], it["line"])
               for it in res["items"]]
        return "\n".join(out) if out else "(nema def/class)"

    if cmd == "refs":
        out = ["%s:%s" % (it["file"], it["line"]) for it in res["items"]]
        head = "%s -> %d pojava u %s" % (res.get("symbol"), len(out), res.get("root"))
        return head + ("\n" + "\n".join(out) if out else "")

    if cmd == "hover":
        return "%s:%s  %s\n  simbol: %s" % (
            res.get("file"), res.get("line"), (res.get("text") or "").strip(),
            res.get("symbol"))

    return json.dumps(res, ensure_ascii=False, indent=2)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="gama_lsp_live.py",
        description="Live Python code intelligence (%s)" % VERSION,
    )
    ap.add_argument("cmd", choices=("diag", "symbols", "refs", "hover"))
    ap.add_argument("path")
    ap.add_argument("--symbol", default=None)
    ap.add_argument("--line", type=int, default=None)
    ap.add_argument("--json", action="store_true", dest="as_json")
    args = ap.parse_args(argv)

    if args.cmd == "diag":
        res = diagnostics(args.path)
    elif args.cmd == "symbols":
        res = symbols(args.path)
    elif args.cmd == "refs":
        if not args.symbol:
            res = {"ok": False, "items": [], "error": "refs zahtijeva --symbol"}
        else:
            res = references(args.path, args.symbol)
    else:  # hover
        if args.line is None:
            res = {"ok": False, "error": "hover zahtijeva --line"}
        else:
            res = hover(args.path, args.line)

    if args.as_json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(_human(args.cmd, res))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
