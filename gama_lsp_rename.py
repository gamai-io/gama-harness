#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LSP_RENAME_V1 — native `lsp_rename` prototype (dry-run by default).

Python semantic rename via Jedi (same module / project-aware Jedi scope).
Does NOT import or modify gama_harness.py. Nothing is registered anywhere:
the caller (core agent) decides whether to expose it as a tool.

API:
    rename(file, line, col, new_name, apply=False) -> dict
        {ok, file, changes:[{file,line,col,old,new}], applied, backups, diff, via}

Line is 1-based, column is 1-based (Jedi's column is 0-based internally).
Dry-run is the default; ``apply=True`` writes only after a timestamped
``.bak_rename_<ts>`` backup and after every change has been re-validated
against the current file content (no partial writes).

CLI:
    python3 gama_lsp_rename.py --file F --line L --col C --new-name NAME
    python3 gama_lsp_rename.py ... --apply [--json]
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import sys
import time

try:
    import jedi
except Exception as exc:  # pragma: no cover - dependency gate
    jedi = None
    _JEDI_ERR = str(exc)
else:
    _JEDI_ERR = ""

VERSION = "LSP_RENAME_V1"
_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_BLOCKED = ("/proc", "/sys", "/dev", "/boot", "/run")


class RenameError(Exception):
    pass


def _guard(path: str) -> str:
    """Resolve and validate the target path (mirrors the harness LSP guard)."""
    if not isinstance(path, str) or not path.strip():
        raise RenameError("file je obavezan")
    real = os.path.realpath(os.path.expanduser(path.strip()))
    for prefix in _BLOCKED:
        if real == prefix or real.startswith(prefix + "/"):
            raise RenameError("putanja je blokirana: %s" % prefix)
    if not os.path.isfile(real):
        raise RenameError("file does not exist: %s" % real)
    if not os.access(real, os.R_OK):
        raise RenameError("fajl nije citljiv: %s" % real)
    return real


def _diff_path(name: str, default_file: str) -> str:
    """Resolve a diff header path (a/foo.py, b/foo.py, foo.py) to a real path."""
    p = name.strip()
    if p.startswith("a/") or p.startswith("b/"):
        p = p[2:]
    if not os.path.isabs(p):
        base = os.path.dirname(os.path.abspath(default_file)) if default_file else os.getcwd()
        p = os.path.join(base, p)
    return os.path.normpath(p)


def _parse_multi_diff(diff: str, default_file: str):
    """Parse a jedi unified diff into [{file,line,col,old,new}] (1-based)."""
    changes = []
    cur_file = default_file
    old_line = 0
    dels, adds = [], []

    def emit(old_no, old_txt, new_txt):
        if old_txt == new_txt:
            return
        old_body = old_txt.rstrip("\r\n")
        new_body = new_txt.rstrip("\r\n")
        changes.append({
            "file": cur_file,
            "line": old_no,
            "col": 1,
            "old": old_body,
            "new": new_body,
            "old_line": old_body,
            "new_line": new_body,
        })

    def flush():
        nonlocal dels, adds
        for i, (ln, txt) in enumerate(dels):
            emit(ln, txt, adds[i] if i < len(adds) else "")
        dels, adds = [], []

    for raw in diff.splitlines():
        if raw.startswith("--- "):
            flush()
            continue
        if raw.startswith("+++ "):
            flush()
            cur_file = _diff_path(raw[4:], default_file)
            continue
        if raw.startswith("@@"):
            flush()
            m = re.match(r"^@@ -(\d+)(?:,\d+)? \+\d+(?:,\d+)? @@", raw)
            if m:
                old_line = int(m.group(1))
            continue
        if raw.startswith("-"):
            dels.append((old_line, raw[1:]))
            old_line += 1
        elif raw.startswith("+"):
            adds.append(raw[1:])
        else:
            flush()
            old_line += 1
    flush()
    return changes


def _pair_block(dels, adds):
    """Pair removed lines with added lines inside one hunk (index-wise)."""
    out = []
    for i, (ln, txt) in enumerate(dels):
        new_txt = adds[i] if i < len(adds) else ""
        out.append((ln, txt, new_txt))
    return out


def _read_lines(path: str):
    with open(path, "r", encoding="utf-8", errors="surrogateescape", newline="") as f:
        return f.read().splitlines(keepends=True)


def _apply_changes(changes, backups=None):
    """Validate everything first, then write. Returns list of backups."""
    by_file = {}
    for ch in changes:
        by_file.setdefault(ch["file"], []).append(ch)

    backups = list(backups or [])
    staged = {}
    ts = time.strftime("%Y%m%d_%H%M%S")
    for path, chs in by_file.items():
        lines = _read_lines(path)
        # newest change first so earlier columns stay valid
        ordered = sorted(chs, key=lambda c: (c["line"], c["col"]), reverse=True)
        for ch in ordered:
            idx = ch["line"] - 1
            if idx < 0 or idx >= len(lines):
                raise RenameError("linija van opsega: %s:%s" % (path, ch["line"]))
            text = lines[idx]
            start = ch["col"] - 1
            end = start + len(ch["old"]) if ch["old"] else start
            if text[start:end] != ch["old"]:
                raise RenameError(
                    "nesklad na %s:%s:%s (ocekivano %r, nadjeno %r)"
                    % (path, ch["line"], ch["col"], ch["old"], text[start:end]))
            lines[idx] = text[:start] + ch["new"] + text[end:]
        staged[path] = lines

    for path, lines in staged.items():
        backup = "%s.bak_rename_%s" % (path, ts)
        with open(backup, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
            f.write("".join(_read_lines(path)))
        backups.append(backup)
        tmp = path + ".tmp_rename"
        with open(tmp, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
            f.write("".join(lines))
        os.replace(tmp, path)
    return backups


def rename(file, line, col, new_name, apply=False):
    """Jedi semantic rename. Dry-run unless ``apply`` is True."""
    if jedi is None:
        return {"ok": False, "via": VERSION, "error": "jedi nije instaliran: %s" % _JEDI_ERR,
                "dependency": "jedi"}
    try:
        path = _guard(file)
        if not isinstance(new_name, str) or not _IDENT_RE.match(new_name):
            raise RenameError("neispravan new_name (ocekivan identifikator)")
        try:
            line = int(line)
            col = int(col)
        except (TypeError, ValueError):
            raise RenameError("line/col moraju biti brojevi")
        if line < 1 or col < 1:
            raise RenameError("line/col su 1-based i moraju biti >= 1")
    except RenameError as exc:
        return {"ok": False, "via": VERSION, "error": str(exc)}

    if not path.endswith(".py"):
        return {"ok": False, "via": VERSION,
                "error": "prototip podrzava samo Python (.py); za ostale jezike treba pravi LSP",
                "dependency": "jedi(python-only)"}

    try:
        script = jedi.Script(path=path)
        try:
            refac = script.rename(line, col, new_name=new_name)
        except TypeError:  # jedi < 0.18 signature
            refac = script.rename(new_name, line, col)
        refacs = refac if isinstance(refac, (list, tuple)) else [refac]
        diffs = []
        changed_files = []
        for r in refacs:
            diffs.append(r.get_diff())
            try:
                changed_files.extend(str(p) for p in r.get_changed_files())
            except Exception:
                pass
        diff = "".join(diffs)
        if not diff.strip():
            raise RenameError("jedi nije nasao promjenu (pogresna pozicija ili simbol nije preimenovan)")
        default_file = changed_files[0] if changed_files else path
        raw = _parse_multi_diff(diff, default_file)
        changes = [c for c in raw]
        if not changes:
            raise RenameError("diff nije parsiran u izmjene")
        backups = []
        if apply:
            backups = _apply_changes(changes)
        return {
            "ok": True,
            "via": VERSION,
            "mode": "apply" if apply else "dry-run",
            "file": path,
            "new_name": new_name,
            "files": sorted({c["file"] for c in changes}),
            "changes": changes,
            "applied": bool(apply),
            "backups": backups,
            "diff": diff,
        }
    except RenameError as exc:
        return {"ok": False, "via": VERSION, "error": str(exc)}
    except Exception as exc:  # never leak a traceback to the agent
        return {"ok": False, "via": VERSION, "error": "%s: %s" % (type(exc).__name__, exc)}


def main(argv=None):
    ap = argparse.ArgumentParser(description="GAMA native lsp_rename prototype (dry-run default)")
    ap.add_argument("--file", "-f", required=True)
    ap.add_argument("--line", "-l", type=int, required=True)
    ap.add_argument("--col", "-c", type=int, required=True)
    ap.add_argument("--new-name", "-n", required=True)
    ap.add_argument("--apply", action="store_true", help="upisi izmjene (uz .bak_rename_<ts>)")
    ap.add_argument("--json", action="store_true", help="JSON izlaz (default je citljiv tekst)")
    args = ap.parse_args(argv)
    res = rename(args.file, args.line, args.col, args.new_name, apply=args.apply)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        if res.get("ok"):
            print("%s %s (%d izmjena)" % (res["mode"].upper(), res["file"], len(res["changes"])))
            for c in res["changes"]:
                print("  %s:%d:%d  %s -> %s" % (c["file"], c["line"], c["col"], c["old"], c["new"]))
            for b in res.get("backups") or []:
                print("  backup: %s" % b)
        else:
            print("FAIL: %s" % res.get("error"))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
