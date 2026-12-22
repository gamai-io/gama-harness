#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GAMA skills import — skeniraj SKILL.md u poznatim rootovima i prekopiraj
nedostajuce skillove u odrediste bez overwrite-a.

Javne funkcije:
  scan(roots=None)                                  -> {ok, items, count, duplicates, skipped, roots}
  import_skills(dest="/opt/gama-harness/.agents/skills",
                dry_run=True, roots=None)          -> {ok, dest, dry_run, copied, skipped, duplicates, count}

Sigurnost: ime skilla mora biti jednostavno (bez "/", "\\", "..", apsolutnih
putanja); cilj se provjerava commonpath-om; kopiranje ide u temp dir unutar
odredista pa atomski os.rename; postojeci skill se NIKAD ne prepisuje.
Symlinkovi na direktorije se ne prate pri kopiranju (nema petlji).
"""
import argparse
import json
import os
import re
import shutil
import sys
import tempfile

DEFAULT_ROOTS = (
    "/opt/gama-harness/.agents/skills",
    "/opt/gama-harness/config/skills",
    "/opt/gamacode/workspace",
)
SKILL_FILE = "SKILL.md"
FM_LIMIT = 256 * 1024
MAX_DEPTH = 8
MAX_FILES = 2000
MAX_BYTES = 50 * 1024 * 1024
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,127}$")
SKIP_DIRS = {".git", "node_modules", "__pycache__"}


try:
    from gama_market import parse_frontmatter as _parse_frontmatter
except Exception:  # pragma: no cover - fallback ako gama_market nije dostupan
    def _parse_frontmatter(text):
        data = {}
        if not text:
            return data
        lines = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").split("\n")
        i = 0
        while i < len(lines) and not lines[i].strip():
            i += 1
        if i >= len(lines) or lines[i].strip() != "---":
            return data
        i += 1
        key = None
        while i < len(lines):
            raw = lines[i]
            i += 1
            if raw.strip() in ("---", "..."):
                break
            if not raw.strip():
                continue
            if raw[:1] in (" ", "\t"):
                if key:
                    data[key] = (data.get(key) or "") + " " + raw.strip()
                continue
            if ":" not in raw:
                key = None
                continue
            k, v = raw.split(":", 1)
            k = k.strip()
            v = v.strip()
            if v in (">", "|", ">-", "|-", ">+", "|+"):
                v = ""
                key = k
            else:
                key = None
            if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
                v = v[1:-1]
            data[k] = v
        return data


def _err(exc):
    return "%s: %s" % (type(exc).__name__, exc)


def _read_text(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read(FM_LIMIT)
    except OSError:
        return ""


def _safe_name(name):
    if not isinstance(name, str):
        return None
    name = name.strip()
    if not name or name in (".", ".."):
        return None
    if "/" in name or "\\" in name or "\x00" in name:
        return None
    if name != os.path.basename(name) or os.path.isabs(name):
        return None
    if name.startswith(".") or name.endswith("."):
        return None
    if not NAME_RE.match(name):
        return None
    return name


def _walk_skill_dirs(root):
    visited = set()
    for dirpath, dirnames, filenames in os.walk(root, followlinks=True, onerror=lambda e: None):
        try:
            real = os.path.realpath(dirpath)
        except OSError:
            dirnames[:] = []
            continue
        if real in visited:
            dirnames[:] = []
            continue
        visited.add(real)
        rel = os.path.relpath(dirpath, root)
        depth = 0 if rel == "." else rel.count(os.sep) + 1
        if depth >= MAX_DEPTH:
            dirnames[:] = []
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        if SKILL_FILE in filenames:
            path = os.path.join(dirpath, SKILL_FILE)
            try:
                if os.path.isfile(path):
                    yield dirpath, path
            except OSError:
                continue


def scan(roots=None):
    try:
        src = roots if roots is not None else DEFAULT_ROOTS
        if isinstance(src, str):
            src = [src]
        root_list = [os.path.abspath(os.path.expanduser(str(r))) for r in src]
    except Exception as exc:
        return {"ok": False, "err": _err(exc), "items": [], "count": 0}

    items = []
    duplicates = []
    skipped = []
    by_name = {}
    try:
        for root in root_list:
            if not os.path.isdir(root):
                skipped.append({"root": root, "reason": "root not found"})
                continue
            for dirpath, skill_path in _walk_skill_dirs(root):
                fm = _parse_frontmatter(_read_text(skill_path))
                raw_name = str(fm.get("name") or "").strip()
                name = raw_name or os.path.basename(os.path.normpath(dirpath))
                desc = " ".join(str(fm.get("description") or "").split())
                name_key = name.strip()
                item = {
                    "name": name_key,
                    "description": desc,
                    "path": skill_path,
                    "dir": dirpath,
                    "root": root,
                }
                existing = by_name.get(name_key)
                if existing is not None:
                    dup = dict(item)
                    dup["duplicate_of"] = existing["path"]
                    duplicates.append(dup)
                    continue
                by_name[name_key] = item
                items.append(item)
    except Exception as exc:
        return {"ok": False, "err": _err(exc), "items": [], "count": 0}

    items.sort(key=lambda m: (m["name"].lower(), m["path"]))
    return {
        "ok": True,
        "roots": root_list,
        "items": items,
        "count": len(items),
        "duplicates": duplicates,
        "skipped": skipped,
    }


def _count_tree(src):
    files = 0
    size = 0
    for dirpath, dirnames, filenames in os.walk(src, followlinks=False):
        dirnames[:] = [d for d in dirnames if not os.path.islink(os.path.join(dirpath, d))]
        for fname in filenames:
            fpath = os.path.join(dirpath, fname)
            if os.path.islink(fpath) and not os.path.exists(fpath):
                continue
            try:
                size += os.path.getsize(fpath)
            except OSError:
                continue
            files += 1
    return files, size


def _copy_tree(src, dst):
    files = 0
    size = 0
    os.makedirs(dst, exist_ok=True)
    for dirpath, dirnames, filenames in os.walk(src, followlinks=False):
        dirnames[:] = [d for d in dirnames if not os.path.islink(os.path.join(dirpath, d))]
        rel = os.path.relpath(dirpath, src)
        out_dir = dst if rel == "." else os.path.join(dst, rel)
        os.makedirs(out_dir, exist_ok=True)
        for fname in filenames:
            sp = os.path.join(dirpath, fname)
            if os.path.islink(sp) and not os.path.exists(sp):
                continue
            try:
                fsize = os.path.getsize(sp)
            except OSError:
                continue
            files += 1
            size += fsize
            if files > MAX_FILES:
                raise ValueError("too many files (>%d)" % MAX_FILES)
            if size > MAX_BYTES:
                raise ValueError("skill too large (>%d bytes)" % MAX_BYTES)
            shutil.copy2(sp, os.path.join(out_dir, fname))
    return files, size


def _default_skills_dest():
    sr = str(os.environ.get("GAMA_SHARED_ROOT") or "").strip()
    return os.path.join(sr, ".agents", "skills") if sr else "/opt/gama-harness/.agents/skills"


def import_skills(dest=None, dry_run=True, roots=None):
    dest = dest or _default_skills_dest()
    found = scan(roots)
    if not found.get("ok"):
        return found
    try:
        dest_abs = os.path.abspath(os.path.expanduser(str(dest)))
    except Exception as exc:
        return {"ok": False, "err": _err(exc)}
    if dest_abs == os.path.sep:
        return {"ok": False, "err": "refusing dest=/"}

    planned = []
    copied = []
    skipped = []
    seen_targets = set()
    if not dry_run:
        try:
            os.makedirs(dest_abs, exist_ok=True)
        except OSError as exc:
            return {"ok": False, "err": _err(exc)}

    for item in found["items"]:
        name = _safe_name(item["name"])
        if not name:
            skipped.append({"name": item["name"], "path": item["path"],
                            "reason": "unsafe name"})
            continue
        src_dir = item["dir"]
        if not os.path.isdir(src_dir) or not os.path.isfile(os.path.join(src_dir, SKILL_FILE)):
            skipped.append({"name": name, "path": item["path"], "reason": "invalid source dir"})
            continue
        target = os.path.join(dest_abs, name)
        try:
            if os.path.commonpath([dest_abs, os.path.abspath(target)]) != dest_abs:
                skipped.append({"name": name, "path": item["path"], "reason": "path escape"})
                continue
        except ValueError:
            skipped.append({"name": name, "path": item["path"], "reason": "path escape"})
            continue
        if target in seen_targets:
            skipped.append({"name": name, "path": item["path"], "reason": "duplicate target"})
            continue
        seen_targets.add(target)
        if os.path.lexists(target):
            skipped.append({"name": name, "path": item["path"], "reason": "exists"})
            continue

        entry = {"name": name, "src": src_dir, "target": target}
        if dry_run:
            planned.append(entry)
            continue

        staging = None
        try:
            files, size = _count_tree(src_dir)
            if files > MAX_FILES:
                raise ValueError("too many files (>%d)" % MAX_FILES)
            if size > MAX_BYTES:
                raise ValueError("skill too large (>%d bytes)" % MAX_BYTES)
            staging = tempfile.mkdtemp(prefix=".imp-%s-" % name.replace(" ", "_"),
                                       dir=dest_abs)
            nfiles, nbytes = _copy_tree(src_dir, staging)
            if os.path.lexists(target):
                raise FileExistsError(target)
            os.rename(staging, target)
            staging = None
            copied.append({"name": name, "target": target,
                           "files": nfiles, "bytes": nbytes})
        except FileExistsError:
            skipped.append({"name": name, "path": item["path"], "reason": "exists"})
        except Exception as exc:
            skipped.append({"name": name, "path": item["path"], "reason": _err(exc)})
        finally:
            if staging and os.path.isdir(staging):
                shutil.rmtree(staging, ignore_errors=True)

    return {
        "ok": True,
        "dest": dest_abs,
        "dry_run": bool(dry_run),
        "copied": copied,
        "planned": planned,
        "skipped": skipped,
        "duplicates": found["duplicates"],
        "count": {
            "found": found["count"],
            "duplicates": len(found["duplicates"]),
            "copied": len(copied),
            "planned": len(planned),
            "skipped": len(skipped),
        },
    }


def _paths_arg(value):
    if not value:
        return None
    return [p for p in re.split(r"[,\n]+", value) if p.strip()]


def main(argv=None):
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="JSON izlaz")
    common.add_argument("--roots", help="zarezom odvojena lista rootova")

    parser = argparse.ArgumentParser(
        prog="gama_skills_import.py",
        description="Skeniraj/uvezi GAMA skillove (SKILL.md) bez overwrite-a",
    )
    subs = parser.add_subparsers(dest="cmd")
    subs.add_parser("scan", parents=[common], help="popis skillova (dedupe po name)")

    sp_imp = subs.add_parser("import", parents=[common], help="uvezi nedostajuce skillove")
    sp_imp.add_argument("--dry-run", action="store_true", help="samo prikazi plan (default)")
    sp_imp.add_argument("--apply", action="store_true", help="stvarno kopiraj")
    sp_imp.add_argument("--dest", default="/opt/gama-harness/.agents/skills", help="odrediste")

    args = parser.parse_args(argv)
    if not args.cmd:
        parser.print_help()
        return 2

    roots = _paths_arg(args.roots)
    if args.cmd == "scan":
        res = scan(roots)
    else:
        if args.apply and args.dry_run:
            print("GRESKA: --dry-run i --apply su iskljucivi", file=sys.stderr)
            return 2
        dry = not args.apply
        res = import_skills(dest=args.dest, dry_run=dry, roots=roots)

    if args.json:
        print(json.dumps(res, ensure_ascii=False))
    elif not res.get("ok"):
        print("GRESKA: %s" % res.get("err"), file=sys.stderr)
    elif args.cmd == "scan":
        print("roots: %s" % ", ".join(res.get("roots") or []))
        print("skills: %d (unique), duplicates: %d, skipped: %d"
              % (res["count"], len(res["duplicates"]), len(res["skipped"])))
        for item in res["items"][:30]:
            print("  %-40s %s" % (item["name"], item["path"]))
        if len(res["items"]) > 30:
            print("  ... (%d vise)" % (len(res["items"]) - 30))
    else:
        tag = "PLAN (dry-run)" if res["dry_run"] else "KOPIRANO"
        print("%s: %s" % (tag, res["dest"]))
        print("found=%d planned=%d copied=%d skipped=%d duplicates=%d"
              % (res["count"]["found"], res["count"]["planned"],
                 res["count"]["copied"], res["count"]["skipped"],
                 res["count"]["duplicates"]))
        for item in (res["planned"] or res["copied"])[:30]:
            print("  %-40s %s" % (item["name"], item["target"]))
        rest = len(res["planned"] or res["copied"]) - 30
        if rest > 0:
            print("  ... (%d vise)" % rest)
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
