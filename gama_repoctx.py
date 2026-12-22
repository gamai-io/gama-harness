#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_repoctx.py — kontekst repozitorija za LLM (GAMA_REPOCTX_V1).

Skenira repo (.py/.js/.ts/.go/.rs/.md), AST-parsira .py (simboli + importi),
detektuje testove, framework i entrypointove, pa vraca kompaktan dict ili
Markdown. Bez vanjskih zavisnosti.

Upotreba:
  python3 gama_repoctx.py <repo> [--max-files N] [--max-chars N] [--json|--md]
"""
import argparse
import ast
import contextlib
import json
import os
import re
import sys

EXTS = {".py", ".js", ".ts", ".go", ".rs", ".md"}
SKIP_DIRS = {
    ".git", "__pycache__", "node_modules", ".venv", "venv", "dist", "build",
    ".mypy_cache", ".pytest_cache", ".tox", ".idea", ".vscode", "target",
    "site-packages", ".next", ".turbo",
}
MAX_FILE_BYTES = 400000
SCAN_LIMIT = 5000
SYMBOL_CAP = 300
DEFAULT_MAX_CHARS = 20000
ENTRY_NAMES = {"main.py", "__main__.py", "cli.py", "manage.py", "app.py"}

_RE_DEF = re.compile(r"^[ \t]*(?:async[ \t]+)?def[ \t]+([A-Za-z_]\w*)", re.M)
_RE_CLASS = re.compile(r"^[ \t]*class[ \t]+([A-Za-z_]\w*)", re.M)
_RE_IMPORT = re.compile(
    r"^[ \t]*(?:from[ \t]+([\w.]+)[ \t]+import|import[ \t]+([\w., \t]+))", re.M)
_GENERIC = [
    (re.compile(r"^[ \t]*(?:export[ \t]+)?(?:async[ \t]+)?function[ \t]+"
                r"([A-Za-z_$][\w$]*)", re.M), "def"),
    (re.compile(r"^[ \t]*(?:export[ \t]+)?class[ \t]+([A-Za-z_$][\w$]*)", re.M),
     "class"),
    (re.compile(r"^[ \t]*(?:const|let|var)[ \t]+([A-Za-z_$][\w$]*)[ \t]*="
                r"[ \t]*(?:async[ \t]*)?(?:function|\()", re.M), "def"),
    (re.compile(r"^[ \t]*func[ \t]+(?:\([^)]*\)[ \t]*)?([A-Za-z_]\w*)", re.M),
     "def"),
    (re.compile(r"^[ \t]*(?:pub[ \t]+)?(?:async[ \t]+)?fn[ \t]+([A-Za-z_]\w*)",
                re.M), "def"),
    (re.compile(r"^[ \t]*(?:pub[ \t]+)?(?:struct|enum|trait|impl)[ \t]+"
                r"([A-Za-z_]\w*)", re.M), "class"),
    (re.compile(r"^[ \t]*type[ \t]+([A-Za-z_]\w*)", re.M), "class"),
]


def _read(path):
    try:
        if os.path.getsize(path) > MAX_FILE_BYTES:
            return None
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return None


def _re_symbols(text, rel):
    out = []
    for rx, kind in ((_RE_DEF, "def"), (_RE_CLASS, "class")):
        for m in rx.finditer(text):
            out.append({"file": rel, "name": m.group(1), "kind": kind,
                        "line": text.count("\n", 0, m.start()) + 1})
    return out


def _re_imports(text):
    deps = []
    for m in _RE_IMPORT.finditer(text):
        chunk = m.group(1) or m.group(2) or ""
        for part in chunk.replace(",", " ").split():
            name = part.split(".")[0].strip()
            if name and name != "as":
                deps.append(name)
    return deps


def _py_symbols(text, rel):
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return _re_symbols(text, rel), _re_imports(text)
    out = []
    deps = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out.append({"file": rel, "name": node.name, "kind": "def",
                        "line": node.lineno})
        elif isinstance(node, ast.ClassDef):
            out.append({"file": rel, "name": node.name, "kind": "class",
                        "line": node.lineno})
        elif isinstance(node, ast.Import):
            for alias in node.names:
                deps.append(alias.name.split(".")[0])
        elif (isinstance(node, ast.ImportFrom) and node.level == 0
                and node.module):
            deps.append(node.module.split(".")[0])
    out.sort(key=lambda s: (s["line"], s["name"]))
    return out, deps


def _generic_symbols(text, rel):
    out = []
    for rx, kind in _GENERIC:
        for m in rx.finditer(text):
            out.append({"file": rel, "name": m.group(1), "kind": kind,
                        "line": text.count("\n", 0, m.start()) + 1})
    out.sort(key=lambda s: (s["line"], s["name"]))
    return out


def _dedup_symbols(syms):
    seen = set()
    res = []
    for s in syms:
        key = (s["file"], s["name"], s["line"])
        if key not in seen:
            seen.add(key)
            res.append(s)
    return res


def _candidate_paths(repo):
    paths = []
    for dirpath, dirnames, filenames in os.walk(repo):
        dirnames[:] = sorted(
            d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
        for fn in sorted(filenames):
            if os.path.splitext(fn)[1].lower() not in EXTS:
                continue
            fp = os.path.join(dirpath, fn)
            if not os.path.isfile(fp):
                continue
            paths.append(os.path.relpath(fp, repo))
            if len(paths) >= SCAN_LIMIT:
                return paths
    return sorted(paths)


def _is_test(rel):
    return "test" in rel.lower()


def _framework(repo, rels):
    def has(name):
        return os.path.isfile(os.path.join(repo, name))

    py_tests = any(r.endswith(".py") and _is_test(r) for r in rels)
    pytest_cfg = has("pytest.ini") or has("conftest.py") or has("tox.ini")
    for name in ("pyproject.toml", "setup.cfg"):
        path = os.path.join(repo, name)
        if os.path.isfile(path):
            try:
                with open(path, encoding="utf-8", errors="replace") as fh:
                    pytest_cfg = pytest_cfg or "pytest" in fh.read().lower()
            except OSError:
                pass
    if pytest_cfg or py_tests:
        return "pytest"
    pkg = os.path.join(repo, "package.json")
    if os.path.isfile(pkg):
        blob = ""
        try:
            with open(pkg, encoding="utf-8", errors="replace") as fh:
                blob = fh.read().lower()
        except OSError:
            pass
        for fw in ("vitest", "jest", "mocha", "ava", "jasmine"):
            if fw in blob:
                return fw
        return "npm"
    if has("go.mod"):
        return "go"
    if has("Cargo.toml"):
        return "cargo"
    return ""


def _entrypoints(repo, rels):
    out = []
    for rel in rels:
        base = os.path.basename(rel)
        if base in ENTRY_NAMES or base == "__main__.py":
            out.append(rel)
    pkg = os.path.join(repo, "package.json")
    if os.path.isfile(pkg):
        try:
            with open(pkg, encoding="utf-8", errors="replace") as fh:
                data = json.load(fh)
            scripts = data.get("scripts") or {}
            if isinstance(scripts, dict):
                for name in sorted(scripts):
                    out.append("package.json:" + str(name))
        except (OSError, ValueError):
            pass
    if os.path.isfile(os.path.join(repo, "Dockerfile")):
        out.append("Dockerfile")
    seen = set()
    res = []
    for item in out:
        if item not in seen:
            seen.add(item)
            res.append(item)
    return res


def build_context(repo, max_files=200, max_chars=DEFAULT_MAX_CHARS):
    """Skeniraj repo i vrati kompaktan kontekst (dict)."""
    try:
        max_files = max(0, int(max_files))
        max_chars = max(0, int(max_chars))
    except (TypeError, ValueError):
        max_files, max_chars = 200, DEFAULT_MAX_CHARS
    repo_abs = os.path.abspath(repo) if repo else ""
    base = {
        "ok": False, "repo": repo_abs, "files": 0, "symbols_count": 0,
        "symbols": [], "tests": [], "framework": "", "entrypoints": [],
        "deps": [], "size_bytes": 0, "max_chars": max_chars, "file_list": [],
    }
    if not repo_abs or not os.path.isdir(repo_abs):
        base["error"] = "repo ne postoji ili nije direktorij: %s" % (repo or "")
        return base

    candidates = _candidate_paths(repo_abs)
    rels = candidates[:max_files]
    symbols = []
    deps = set()
    size_bytes = 0
    for rel in rels:
        path = os.path.join(repo_abs, rel)
        with contextlib.suppress(OSError):
            size_bytes += os.path.getsize(path)
        text = _read(path)
        if text is None:
            continue
        ext = os.path.splitext(rel)[1].lower()
        if ext == ".py":
            syms, imp = _py_symbols(text, rel)
            symbols.extend(syms)
            deps.update(d for d in imp if d)
        elif ext in (".js", ".ts", ".go", ".rs"):
            symbols.extend(_generic_symbols(text, rel))
    symbols = _dedup_symbols(symbols)
    total_symbols = len(symbols)

    return {
        "ok": True,
        "repo": repo_abs,
        "files": len(rels),
        "symbols_count": total_symbols,
        "symbols": symbols[:SYMBOL_CAP],
        "tests": [r for r in rels if _is_test(r)],
        "framework": _framework(repo_abs, rels),
        "entrypoints": _entrypoints(repo_abs, rels),
        "deps": sorted(deps),
        "size_bytes": size_bytes,
        "max_chars": max_chars,
        "file_list": rels,
    }


def _clamp(text, max_chars):
    if max_chars <= 0:
        return ""
    if len(text) <= max_chars:
        return text
    tail = "\n… (skraćeno)"
    cut = text[:max_chars]
    idx = cut.rfind("\n")
    if idx > 0:
        cut = cut[:idx]
    if len(cut) + len(tail) <= max_chars:
        return cut + tail
    return cut[:max_chars]


def to_markdown(ctx, max_chars=None):
    """Kompaktan Markdown iz build_context(), najviše max_chars znakova."""
    if not isinstance(ctx, dict):
        return ""
    if max_chars is None:
        try:
            max_chars = int(ctx.get("max_chars") or DEFAULT_MAX_CHARS)
        except (TypeError, ValueError):
            max_chars = DEFAULT_MAX_CHARS
    repo = ctx.get("repo") or ""
    name = os.path.basename(str(repo).rstrip(os.sep)) or str(repo) or "(repo)"
    lines = ["# Repo kontekst: %s" % name, ""]
    if not ctx.get("ok"):
        lines.append("- ok: False (%s)" % (ctx.get("error") or "nepoznata greška"))
        return _clamp("\n".join(lines), max_chars)
    lines.append("- putanja: %s" % repo)
    lines.append("- fajlovi: %d | simboli: %d | veličina: %d B"
                 % (ctx.get("files", 0), ctx.get("symbols_count", 0),
                    ctx.get("size_bytes", 0)))
    lines.append("- framework: %s" % (ctx.get("framework") or "nepoznat"))
    lines.append("")

    entry = ctx.get("entrypoints") or []
    if entry:
        lines.append("## Entrypoints")
        lines.extend("- %s" % e for e in entry)
        lines.append("")

    groups = []
    index = {}
    for sym in ctx.get("symbols") or []:
        rel = sym.get("file") or "?"
        if rel not in index:
            index[rel] = []
            groups.append(rel)
        index[rel].append(sym)
    if groups:
        lines.append("## Simboli")
        for rel in groups:
            lines.append("### %s" % rel)
            for sym in index[rel]:
                lines.append("- %s %s (L%s)"
                             % (sym.get("kind", "def"), sym.get("name", "?"),
                                sym.get("line", 0)))
        lines.append("")

    tests = ctx.get("tests") or []
    if tests:
        lines.append("## Testovi (%d)" % len(tests))
        lines.extend("- %s" % t for t in tests)
        lines.append("")

    deps = ctx.get("deps") or []
    if deps:
        lines.append("## Zavisnosti")
        lines.append(", ".join(deps))
        lines.append("")

    files = ctx.get("file_list") or []
    if files:
        lines.append("## Fajlovi (%d)" % len(files))
        lines.extend("- %s" % f for f in files)

    return _clamp("\n".join(lines), max_chars)


def main(argv=None):
    ap = argparse.ArgumentParser(description="GAMA repo kontekst (repoctx)")
    ap.add_argument("repo", nargs="?", default=".")
    ap.add_argument("--max-files", type=int, default=200)
    ap.add_argument("--max-chars", type=int, default=DEFAULT_MAX_CHARS)
    fmt = ap.add_mutually_exclusive_group()
    fmt.add_argument("--json", action="store_true", help="JSON izlaz (default)")
    fmt.add_argument("--md", action="store_true", help="Markdown izlaz")
    args = ap.parse_args(argv)

    ctx = build_context(args.repo, max_files=args.max_files,
                        max_chars=args.max_chars)
    if args.md:
        sys.stdout.write(to_markdown(ctx, args.max_chars))
        sys.stdout.write("\n")
    else:
        print(json.dumps(ctx, ensure_ascii=False, indent=2))
    return 0 if ctx.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
