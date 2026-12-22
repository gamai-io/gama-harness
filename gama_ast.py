#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AST_RENAME_V1 — AST-based rename of a Python symbol.

Standalone module: it does NOT import or modify gama_harness.py and it is not
registered anywhere. The caller decides whether to expose it as a tool.

API:
    rename_symbol(target, old, new, dry_run=True) -> dict
        target : file (*.py) or directory (recursive, max 200 files,
                 __pycache__/.git/.venv skipped)
        finds  : FunctionDef/AsyncFunctionDef/ClassDef named ``old``,
                 ast.Name id == old, ast.Attribute attr == old and
                 import aliases (from x import old / import y as old).
        edits  : applied per line from the end to the start (exact columns),
                 atomically (tmp + os.replace), with a ``.bak_ast_<ts>`` backup.
        verify : py_compile on every changed file; on failure all files are
                 restored from the backups and {ok:False, err:"compile"} is
                 returned.

    Return (success):
        dry_run : {ok, changes:[{file,line,kind,col}], files, count, dry_run}
        apply   : {ok, changes, files, count, backup:[...], dry_run:False}

CLI:
    python3 gama_ast.py rename <target> <old> <new> [--apply] [--json]
"""
from __future__ import annotations

import argparse
import ast
import contextlib
import io
import json
import keyword
import os
import py_compile
import re
import shutil
import sys
import tempfile
import time
import tokenize

VERSION = "AST_RENAME_V1"
MAX_FILES = 200
SKIP_DIRS = {"__pycache__", ".git", ".venv"}
_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_DEF_KW_RE = re.compile(r"(?:async\s+)?def\s+|class\s+")


class RenameError(Exception):
    pass


def _valid_identifier(name):
    return (
        isinstance(name, str)
        and bool(_IDENT_RE.match(name))
        and not keyword.iskeyword(name)
    )


def _b2c(line, byte_off):
    """Convert an AST UTF-8 byte column to a string (character) index."""
    if byte_off <= 0:
        return 0
    raw = line.encode("utf-8")
    if byte_off >= len(raw):
        return len(line)
    return len(raw[:byte_off].decode("utf-8", "ignore"))


def _read_source(path):
    """Read a file respecting its PEP 263 encoding (BOM included)."""
    with open(path, "rb") as fh:
        raw = fh.read()
    try:
        encoding = tokenize.detect_encoding(io.BytesIO(raw).readline)[0]
    except (SyntaxError, UnicodeDecodeError):
        encoding = "utf-8"
    return raw.decode(encoding), encoding


def _iter_py_files(target):
    """Return up to MAX_FILES *.py files (deterministic order, no symlinks)."""
    if os.path.isfile(target):
        return [target] if target.endswith(".py") else []
    files = []
    for root, dirs, names in os.walk(target, followlinks=False):
        dirs[:] = sorted(
            d
            for d in dirs
            if d not in SKIP_DIRS and not os.path.islink(os.path.join(root, d))
        )
        for name in sorted(names):
            if not name.endswith(".py"):
                continue
            path = os.path.join(root, name)
            if os.path.islink(path):
                continue
            files.append(path)
            if len(files) >= MAX_FILES:
                return files
    return files


def _add_span(spans, lines, line_no, start, end, expected, kind):
    """Record (line, start, end, kind) only if the slice really is expected."""
    if line_no < 1 or line_no > len(lines):
        return
    line = lines[line_no - 1]
    if start < 0 or end > len(line) or start >= end:
        return
    if line[start:end] != expected:
        return
    spans.append((line_no, start, end, kind))


def _def_name_span(node, lines, old):
    """Locate the name token inside a def/async def/class header."""
    line = lines[node.lineno - 1]
    c0 = _b2c(line, node.col_offset)
    match = _DEF_KW_RE.match(line, c0)
    if match:
        start = match.end()
        if line[start:start + len(old)] == old:
            nxt = line[start + len(old):start + len(old) + 1]
            if not (nxt.isalnum() or nxt == "_"):
                return start, start + len(old)
    found = re.search(r"\b%s\b" % re.escape(old), line[c0:])
    if found:
        return c0 + found.start(), c0 + found.end()
    return None


def _collect_spans(text, old):
    """Parse ``text`` and return [(line, start, end, kind)] for ``old``."""
    lines = text.splitlines(keepends=True)
    tree = ast.parse(text)
    spans = []

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name == old:
                span = _def_name_span(node, lines, old)
                if span:
                    kind = "class" if isinstance(node, ast.ClassDef) else "func"
                    _add_span(spans, lines, node.lineno, span[0], span[1], old, kind)
        elif isinstance(node, ast.Name):
            if node.id == old:
                line = lines[node.lineno - 1]
                start = _b2c(line, node.col_offset)
                end = _b2c(line, node.end_col_offset)
                if line[start:end] != old:
                    start = end - len(old)
                _add_span(spans, lines, node.lineno, start, end, old, "name")
        elif isinstance(node, ast.Attribute):
            if node.attr == old:
                line = lines[node.end_lineno - 1]
                end = _b2c(line, node.end_col_offset)
                _add_span(spans, lines, node.end_lineno, end - len(old), end, old, "attr")
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                line = lines[alias.lineno - 1]
                start = _b2c(line, alias.col_offset)
                end = _b2c(line, alias.end_col_offset)
                if alias.name == old:
                    _add_span(spans, lines, alias.lineno, start, start + len(old), old, "import")
                if alias.asname == old:
                    _add_span(spans, lines, alias.lineno, end - len(old), end, old, "import")
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname == old:
                    line = lines[alias.lineno - 1]
                    end = _b2c(line, alias.end_col_offset)
                    _add_span(spans, lines, alias.lineno, end - len(old), end, old, "import")

    deduped = {}
    for line_no, start, end, kind in spans:
        deduped.setdefault((line_no, start, end), kind)
    return [(ln, s, e, kind) for (ln, s, e), kind in deduped.items()]


def _apply_spans(text, spans, old, new):
    """Replace spans in a single pass, walking lines/columns from the end."""
    lines = text.splitlines(keepends=True)
    for line_no, start, end, _kind in sorted(spans, key=lambda s: (s[0], s[1]), reverse=True):
        line = lines[line_no - 1]
        if line[start:end] != old:
            raise RenameError("conflict on line %d" % line_no)
        lines[line_no - 1] = line[:start] + new + line[end:]
    return "".join(lines)


def _atomic_write(path, data, encoding, mode):
    directory = os.path.dirname(path) or "."
    fd, tmp = tempfile.mkstemp(prefix=".gama_ast_tmp_", dir=directory)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data.encode(encoding))
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def rename_symbol(target, old, new, dry_run=True):
    """Rename symbol ``old`` -> ``new`` under ``target`` (dry-run by default)."""
    result = {
        "ok": False,
        "changes": [],
        "files": [],
        "count": 0,
        "dry_run": bool(dry_run),
        "version": VERSION,
    }
    try:
        if not _valid_identifier(old):
            raise RenameError("old nije validan Python identifikator: %r" % (old,))
        if not _valid_identifier(new):
            raise RenameError("new nije validan Python identifikator: %r" % (new,))
        if old == new:
            raise RenameError("old i new su isti")
        if not isinstance(target, (str, bytes, os.PathLike)) or not str(target).strip():
            raise RenameError("target je obavezan")
        path = os.path.abspath(os.path.expanduser(str(target)))
        if not os.path.exists(path):
            raise RenameError("target ne postoji: %s" % path)
    except RenameError as exc:
        result["err"] = str(exc)
        return result

    py_files = _iter_py_files(path)
    if not py_files:
        result["err"] = "nema pogodaka"
        return result

    sources = {}
    spans_by_file = {}
    changes = []
    skipped = []
    for file_path in py_files:
        try:
            text, encoding = _read_source(file_path)
            spans = _collect_spans(text, old)
        except (SyntaxError, ValueError, OSError, UnicodeDecodeError) as exc:
            skipped.append({"file": file_path, "err": "%s: %s" % (type(exc).__name__, exc)})
            continue
        if not spans:
            continue
        sources[file_path] = (text, encoding)
        spans_by_file[file_path] = spans
        for line_no, start, _end, kind in sorted(spans):
            changes.append(
                {"file": file_path, "line": line_no, "kind": kind, "col": start}
            )

    if skipped:
        result["skipped"] = skipped
    if not changes:
        result["err"] = "nema pogodaka"
        return result

    changes.sort(key=lambda c: (c["file"], c["line"], c["col"]))
    result["changes"] = changes
    result["files"] = sorted(spans_by_file)
    result["count"] = len(changes)

    if dry_run:
        result["ok"] = True
        return result

    try:
        for file_path, (text, _encoding) in sources.items():
            _apply_spans(text, spans_by_file[file_path], old, new)
    except RenameError as exc:
        result["err"] = str(exc)
        return result

    ts = time.strftime("%Y%m%d_%H%M%S_%f")
    written = []
    backups = []
    try:
        for file_path in sorted(sources):
            text, encoding = sources[file_path]
            new_text = _apply_spans(text, spans_by_file[file_path], old, new)
            mode = os.stat(file_path).st_mode
            backup = "%s.bak_ast_%s" % (file_path, ts)
            shutil.copy2(file_path, backup)
            backups.append(backup)
            _atomic_write(file_path, new_text, encoding, mode)
            written.append(file_path)

        compile_error = None
        with tempfile.TemporaryDirectory(prefix="gama_ast_pyc_") as pyc_dir:
            for idx, file_path in enumerate(written):
                cfile = os.path.join(pyc_dir, "%d_%s.pyc" % (idx, os.path.basename(file_path)))
                try:
                    py_compile.compile(file_path, cfile=cfile, doraise=True)
                except py_compile.PyCompileError as exc:
                    compile_error = str(exc)
                    break
        if compile_error is not None:
            raise RenameError("compile")
    except BaseException as exc:
        for file_path, backup in zip(written, backups, strict=False):
            with contextlib.suppress(OSError):
                shutil.copy2(backup, file_path)
        result["ok"] = False
        result["dry_run"] = False
        if isinstance(exc, RenameError) and str(exc) == "compile":
            result["err"] = "compile"
            result["detail"] = compile_error
        elif isinstance(exc, RenameError):
            result["err"] = str(exc)
        else:
            result["err"] = "apply: %s: %s" % (type(exc).__name__, exc)
        return result

    result["ok"] = True
    result["dry_run"] = False
    result["backup"] = backups
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="GAMA AST rename (dry-run default; %s)" % VERSION
    )
    sub = parser.add_subparsers(dest="command", required=True)

    ren = sub.add_parser("rename", help="rename a Python symbol")
    ren.add_argument("target", help="file (*.py) or directory (recursive)")
    ren.add_argument("old", help="existing symbol name")
    ren.add_argument("new", help="new symbol name")
    ren.add_argument("--apply", action="store_true", help="write changes (with .bak_ast_<ts>)")
    ren.add_argument("--json", action="store_true", help="JSON output")

    args = parser.parse_args(argv)
    res = rename_symbol(args.target, args.old, args.new, dry_run=not args.apply)

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    elif res.get("ok"):
        mode = "DRY-RUN" if res.get("dry_run") else "APPLY"
        print("%s %s: %s -> %s (%d izmjena, %d fajlova)" % (
            mode, args.target, args.old, args.new, res["count"], len(res["files"])
        ))
        for change in res["changes"]:
            print("  %s:%d [%s]" % (change["file"], change["line"], change["kind"]))
        for backup in res.get("backup") or []:
            print("  backup: %s" % backup)
    else:
        print("FAIL: %s" % res.get("err"))

    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
