#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GAMA Skills Marketplace — overview, search, installation, and removal of skills.

Skill = a directory with SKILL.md that has YAML frontmatter (name, description).
Roots are /opt/gama-harness/.agents/skills and /opt/gama-harness/config/skills; they can be
overridden with the roots parameter (tests use temp directories).

Public functions (never throw, always return a dict):
  list(roots=None)                                            -> {ok, items, count}
  search(query, roots=None)                                   -> {ok, items, count}
  install(src, name=None, force=False, roots=None, root=None) -> {ok, path, files}
  uninstall(name, roots=None, root=None)                      -> {ok, removed}
  info(name, roots=None)                                      -> {ok, name, description, path, root, files, size, frontmatter}

Security: rejects absolute paths and ".." in src, symlinks, zip-slip,
target outside allowed roots, > 5 MB and > 200 files; installs atomically.
"""
import argparse
import contextlib
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile

DEFAULT_ROOTS = ("/opt/gama-harness/.agents/skills", "/opt/gama-harness/config/skills")
MAX_BYTES = 5 * 1024 * 1024
MAX_FILES = 200
MAX_LIMIT = 1000
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
SKILL_FILE = "SKILL.md"
FM_LIMIT = 256 * 1024


class MarketError(Exception):
    """Ocekivana greska marketplace operacije (mapira se u {ok: False, err})."""


def _err(exc):
    if isinstance(exc, MarketError):
        return str(exc)
    return "%s: %s" % (type(exc).__name__, exc)


def _page(limit, offset, default):
    try:
        lim = int(default if limit is None else limit)
        off = int(0 if offset is None else offset)
    except (TypeError, ValueError):
        raise MarketError("invalid limit/offset") from None
    if lim < 0 or off < 0:
        raise MarketError("invalid limit/offset: must be >= 0")
    if lim > MAX_LIMIT:
        lim = MAX_LIMIT
    return lim, off


def _paginate(items, limit, offset, default):
    lim, off = _page(limit, offset, default)
    return {
        "items": items[off:off + lim],
        "total": len(items),
        "limit": lim,
        "offset": off,
    }


def _read_text(path, limit=FM_LIMIT):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read(limit)
    except OSError:
        return ""


def parse_frontmatter(text):
    """Minimalni YAML frontmatter parser (name, description; block scalar > |)."""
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
        if v in (">", "|", ">-", "|-", ">+", "|+", ">- ", "|- "):
            v = ""
            key = k
        else:
            key = None
        if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
            v = v[1:-1]
        data[k] = v
    return data


def _skill_meta(root, entry, path):
    fm = parse_frontmatter(_read_text(path))
    name = str(fm.get("name") or entry).strip() or entry
    desc = " ".join(str(fm.get("description") or "").split())
    try:
        size = os.path.getsize(path)
    except OSError:
        size = 0
    return {
        "name": name,
        "description": desc,
        "path": path,
        "root": root,
        "dir": entry,
        "size": size,
    }


def _roots(roots=None):
    src = roots if roots else DEFAULT_ROOTS
    return [os.path.abspath(os.path.expanduser(str(r))) for r in src]


def _list_skills(roots=None):
    try:
        out = []
        seen = set()
        roots_abs = _roots(roots)
        for root in roots_abs:
            if not os.path.isdir(root):
                continue
            for entry in sorted(os.listdir(root)):
                d = os.path.join(root, entry)
                try:
                    if os.path.islink(d) or not os.path.isdir(d):
                        continue
                    skill_md = os.path.join(d, SKILL_FILE)
                    if os.path.islink(skill_md) or not os.path.isfile(skill_md):
                        continue
                    meta = _skill_meta(root, entry, skill_md)
                except OSError:
                    continue
                key = (meta["name"], os.path.realpath(d))
                if key in seen:
                    continue
                seen.add(key)
                out.append(meta)
        out.sort(key=lambda m: (m["name"].lower(), m["path"]))
        return {"ok": True, "items": out, "count": len(out), "roots": roots_abs}
    except Exception as exc:
        return {"ok": False, "err": _err(exc)}


def _tokens(query):
    return [t for t in re.split(r"[^0-9A-Za-z\u00c0-\u024f]+", query.lower()) if t]


def _subsequence(needle, haystack):
    it = iter(haystack)
    return all(ch in it for ch in needle)


def search(query, roots=None, limit=50, offset=0):
    try:
        q = str(query or "").strip()
        if not q:
            return {"ok": False, "err": "query required"}
        base = _list_skills(roots)
        if not base.get("ok"):
            return base
        toks = _tokens(q) or [q.lower()]
        ql = q.lower()
        hits = []
        for item in base["items"]:
            name_l = item["name"].lower()
            hay = name_l + " " + item["description"].lower()
            score = 0
            if ql in hay:
                score += 10
            if ql in name_l:
                score += 5
            for tok in toks:
                if tok in hay:
                    score += 3
                elif _subsequence(tok, hay):
                    score += 1
            if score > 0:
                hit = dict(item)
                hit["score"] = score
                hits.append(hit)
        hits.sort(key=lambda m: (-m["score"], m["name"].lower()))
        page = _paginate(hits, limit, offset, 50)
        return {
            "ok": True,
            "items": page["items"],
            "count": len(page["items"]),
            "total": page["total"],
            "limit": page["limit"],
            "offset": page["offset"],
            "query": q,
        }
    except MarketError as exc:
        return {"ok": False, "err": str(exc)}
    except Exception as exc:
        return {"ok": False, "err": _err(exc)}


def _check_name(name):
    if not isinstance(name, str):
        raise MarketError("name must be string")
    if not name or name != name.strip():
        raise MarketError("invalid name")
    if "/" in name or "\\" in name or "\x00" in name:
        raise MarketError("invalid name: path separator")
    if ".." in name or os.path.isabs(name) or not NAME_RE.match(name):
        raise MarketError("invalid name: %r" % (name,))
    return name


def _resolve_src(src):
    if not isinstance(src, str) or not src.strip():
        raise MarketError("src required")
    s = src.strip()
    if "\x00" in s:
        raise MarketError("invalid src")
    if os.path.isabs(s) or s.startswith("~"):
        raise MarketError("absolute src not allowed (use relative path)")
    norm = s.replace("\\", "/")
    parts = [p for p in norm.split("/") if p not in ("", ".")]
    if not parts:
        raise MarketError("invalid src")
    if any(p == ".." for p in parts):
        raise MarketError("path traversal not allowed in src")
    path = os.path.abspath(os.path.join(os.getcwd(), *parts))
    if not os.path.exists(path):
        raise MarketError("src not found: %s" % s)
    return path


def _pick_root(root, roots):
    allowed = _roots(roots)
    if root is None:
        return allowed[0]
    cand = os.path.abspath(os.path.expanduser(str(root)))
    creal = os.path.realpath(cand)
    for allowed_root in allowed:
        if creal == os.path.realpath(allowed_root):
            return cand
    raise MarketError("root not allowed: %s" % root)


def _target_in_root(root, name):
    root_abs = os.path.abspath(root)
    target = os.path.join(root_abs, name)
    parent_real = os.path.realpath(os.path.dirname(target))
    if parent_real != os.path.realpath(root_abs):
        raise MarketError("target escapes root")
    return target


def _scan_dir(src):
    files = 0
    total = 0
    for base, dirs, names in os.walk(src, followlinks=False):
        for d in dirs:
            if os.path.islink(os.path.join(base, d)):
                raise MarketError("symlink not allowed: %s" % d)
        for f in names:
            p = os.path.join(base, f)
            if os.path.islink(p):
                raise MarketError("symlink not allowed: %s" % f)
            if not os.path.isfile(p):
                raise MarketError("special file not allowed: %s" % f)
            files += 1
            with contextlib.suppress(OSError):
                total += os.path.getsize(p)
            if files > MAX_FILES:
                raise MarketError("too many files: > %d" % MAX_FILES)
            if total > MAX_BYTES:
                raise MarketError("too large: > %d bytes" % MAX_BYTES)
    return files, total


def _find_skill_root(path):
    if os.path.isfile(os.path.join(path, SKILL_FILE)):
        return path
    subs = [
        e
        for e in sorted(os.listdir(path))
        if os.path.isdir(os.path.join(path, e))
        and not os.path.islink(os.path.join(path, e))
        and os.path.isfile(os.path.join(path, e, SKILL_FILE))
    ]
    if len(subs) == 1:
        return os.path.join(path, subs[0])
    raise MarketError("%s not found or ambiguous in src" % SKILL_FILE)


def _zip_extract_safe(zpath, dest):
    try:
        zf = zipfile.ZipFile(zpath)
    except zipfile.BadZipFile as exc:
        raise MarketError("bad zip: %s" % exc) from exc
    with zf:
        infos = zf.infolist()
        files = [i for i in infos if not i.is_dir()]
        if len(files) > MAX_FILES:
            raise MarketError("too many files in zip: %d > %d" % (len(files), MAX_FILES))
        total = 0
        for info in infos:
            raw = info.filename
            n = raw.replace("\\", "/")
            if not n.strip("/"):
                raise MarketError("zip empty entry name")
            if n.startswith("/") or raw.startswith("~"):
                raise MarketError("zip absolute path not allowed")
            if re.match(r"^[A-Za-z]:", n):
                raise MarketError("zip absolute path not allowed")
            parts = [p for p in n.split("/") if p not in ("", ".")]
            if any(p == ".." for p in parts):
                raise MarketError("zip path traversal not allowed")
            mode = (info.external_attr >> 16) & 0o170000
            if mode == 0o120000:
                raise MarketError("zip symlink not allowed")
            if mode not in (0, 0o040000, 0o100000):
                raise MarketError("zip special file not allowed")
            total += info.file_size
            if total > MAX_BYTES:
                raise MarketError("zip too large: > %d bytes" % MAX_BYTES)
        for info in infos:
            zf.extract(info, dest)
    return len(files)


def install(src, name=None, force=False, roots=None, root=None):
    work = None
    try:
        src_path = _resolve_src(src)
        target_root = _pick_root(root, roots)
        is_zip = os.path.isfile(src_path) and src_path.lower().endswith(".zip")
        if is_zip:
            base_name = os.path.splitext(os.path.basename(src_path))[0]
        elif os.path.isdir(src_path):
            base_name = os.path.basename(os.path.normpath(src_path))
        else:
            raise MarketError("src must be a directory or .zip")
        skill_name = _check_name(name if name is not None else base_name)

        os.makedirs(target_root, exist_ok=True)
        target = _target_in_root(target_root, skill_name)
        if os.path.lexists(target) and not force:
            return {"ok": False, "err": "already installed: %s" % target, "exists": True}

        work = tempfile.mkdtemp(prefix=".gama_market_", dir=target_root)
        stage = os.path.join(work, "stage")
        if is_zip:
            os.makedirs(stage)
            _zip_extract_safe(src_path, stage)
            skill_src = _find_skill_root(stage)
            _scan_dir(skill_src)
        else:
            _scan_dir(src_path)
            skill_src = _find_skill_root(src_path)

        pkg = os.path.join(work, "pkg")
        shutil.copytree(skill_src, pkg)
        if not os.path.isfile(os.path.join(pkg, SKILL_FILE)):
            raise MarketError("staged package missing %s" % SKILL_FILE)

        old = None
        if os.path.lexists(target):
            if not force:
                return {"ok": False, "err": "already installed: %s" % target, "exists": True}
            if os.path.islink(target) or not os.path.isdir(target):
                raise MarketError("target is not a plain directory")
            old = os.path.join(work, "old")
            os.replace(target, old)
        try:
            os.replace(pkg, target)
        except OSError:
            if old is not None:
                os.replace(old, target)
            raise

        files_out = sorted(
            os.path.relpath(os.path.join(base, f), target).replace(os.sep, "/")
            for base, _dirs, fs in os.walk(target)
            for f in fs
        )
        return {
            "ok": True,
            "path": target,
            "files": files_out,
            "name": skill_name,
            "root": target_root,
            "count": len(files_out),
        }
    except MarketError as exc:
        return {"ok": False, "err": str(exc)}
    except Exception as exc:
        return {"ok": False, "err": _err(exc)}
    finally:
        if work:
            shutil.rmtree(work, ignore_errors=True)


def uninstall(name, roots=None, root=None):
    try:
        if not isinstance(name, str) or name.strip() in ("", ".", ".."):
            raise MarketError("refusing to remove root directory")
        skill_name = _check_name(name)
        candidates = [_pick_root(root, roots)] if root is not None else _roots(roots)
        removed = []
        for candidate in candidates:
            root_abs = os.path.abspath(candidate)
            path = os.path.join(root_abs, skill_name)
            if os.path.islink(path):
                raise MarketError("refusing to remove symlink: %s" % path)
            if not os.path.isdir(path):
                continue
            real = os.path.realpath(path)
            if real == os.path.realpath(root_abs):
                raise MarketError("refusing to remove root directory")
            if os.path.dirname(real) != os.path.realpath(root_abs):
                raise MarketError("target escapes root")
            if not os.path.isfile(os.path.join(real, SKILL_FILE)):
                raise MarketError("not a skill (missing %s): %s" % (SKILL_FILE, path))
            shutil.rmtree(real)
            removed.append(path)
            break
        if not removed:
            return {"ok": False, "err": "not installed: %s" % skill_name}
        return {"ok": True, "removed": removed, "name": skill_name}
    except MarketError as exc:
        return {"ok": False, "err": str(exc)}
    except Exception as exc:
        return {"ok": False, "err": _err(exc)}


def _dir_files(skill_dir):
    files = []
    total = 0
    for base, dirs, names in os.walk(skill_dir, followlinks=False):
        dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(base, d))]
        for f in names:
            p = os.path.join(base, f)
            if os.path.islink(p) or not os.path.isfile(p):
                continue
            try:
                size = os.path.getsize(p)
            except OSError:
                size = 0
            rel = os.path.relpath(p, skill_dir).replace(os.sep, "/")
            files.append({"path": rel, "size": size})
            total += size
    files.sort(key=lambda x: x["path"])
    return files, total


def _info_find(skill_name, roots_abs):
    for root in roots_abs:
        if not os.path.isdir(root):
            continue
        d = os.path.join(root, skill_name)
        if os.path.islink(d) or not os.path.isdir(d):
            continue
        real = os.path.realpath(d)
        if real != os.path.join(os.path.realpath(root), skill_name):
            continue
        skill_md = os.path.join(real, SKILL_FILE)
        if os.path.islink(skill_md) or not os.path.isfile(skill_md):
            continue
        return root, d, skill_md
    for root in roots_abs:
        if not os.path.isdir(root):
            continue
        try:
            entries = sorted(os.listdir(root))
        except OSError:
            continue
        for entry in entries:
            d = os.path.join(root, entry)
            if os.path.islink(d) or not os.path.isdir(d):
                continue
            skill_md = os.path.join(d, SKILL_FILE)
            if os.path.islink(skill_md) or not os.path.isfile(skill_md):
                continue
            fm = parse_frontmatter(_read_text(skill_md))
            if str(fm.get("name") or "").strip() == skill_name:
                return root, d, skill_md
    return None


def info(name, roots=None):
    try:
        skill_name = _check_name(name)
        roots_abs = _roots(roots)
        found = _info_find(skill_name, roots_abs)
        if not found:
            return {"ok": False, "err": "nema skilla", "name": skill_name}
        root, skill_dir, skill_md = found
        text = _read_text(skill_md)
        fm = parse_frontmatter(text)
        dir_name = os.path.basename(os.path.normpath(skill_dir))
        shown = str(fm.get("name") or dir_name).strip() or dir_name
        desc = " ".join(str(fm.get("description") or "").split())
        files, size = _dir_files(skill_dir)
        return {
            "ok": True,
            "name": shown,
            "description": desc,
            "path": skill_md,
            "root": root,
            "dir": skill_dir,
            "files": files,
            "count": len(files),
            "size": size,
            "frontmatter": fm,
        }
    except MarketError as exc:
        return {"ok": False, "err": str(exc)}
    except Exception as exc:
        return {"ok": False, "err": _err(exc)}


def list(roots=None, limit=200, offset=0):
    base = _list_skills(roots)
    if not base.get("ok"):
        return base
    try:
        page = _paginate(base["items"], limit, offset, 200)
    except MarketError as exc:
        return {"ok": False, "err": str(exc)}
    return {
        "ok": True,
        "items": page["items"],
        "count": len(page["items"]),
        "total": page["total"],
        "limit": page["limit"],
        "offset": page["offset"],
        "roots": base["roots"],
    }


def _emit(args, result):
    if getattr(args, "json", False):
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    if not result.get("ok"):
        print("FAIL: %s" % result.get("err", "unknown"))
        return
    cmd = args.cmd
    if cmd in ("list", "search"):
        print("%d skillova" % result.get("count", 0))
        for item in result.get("items", []):
            desc = (item.get("description") or "").strip()
            if len(desc) > 100:
                desc = desc[:97] + "..."
            print("%-32s %s" % (item.get("name", ""), desc))
    elif cmd == "install":
        print("OK %s (%d fajlova)" % (result.get("path"), result.get("count", 0)))
    elif cmd == "uninstall":
        print("OK uklonjeno: %s" % ", ".join(result.get("removed", [])))
    elif cmd == "info":
        print("%s — %s" % (result.get("name", ""), result.get("description", "") or "(bez opisa)"))
        print("path: %s" % result.get("path", ""))
        print("%d fajlova, %d bajtova" % (len(result.get("files", [])), result.get("size", 0)))


def main(argv=None):
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="JSON izlaz")
    parser = argparse.ArgumentParser(
        prog="gama_market.py",
        description="GAMA skills marketplace (list/search/install/uninstall/info)",
    )
    subs = parser.add_subparsers(dest="cmd")
    subs.add_parser("list", parents=[common], help="lista instaliranih skillova")
    sp_search = subs.add_parser("search", parents=[common], help="pretraga skillova")
    sp_search.add_argument("query")
    sp_info = subs.add_parser("info", parents=[common], help="detalji jednog skilla")
    sp_info.add_argument("name")
    sp_info.add_argument("--root")
    sp_install = subs.add_parser("install", parents=[common], help="instaliraj skill (relativna putanja)")
    sp_install.add_argument("src")
    sp_install.add_argument("--name")
    sp_install.add_argument("--force", action="store_true")
    sp_install.add_argument("--root")
    sp_uninstall = subs.add_parser("uninstall", parents=[common], help="ukloni skill")
    sp_uninstall.add_argument("name")
    sp_uninstall.add_argument("--root")

    args = parser.parse_args(argv)
    if not args.cmd:
        parser.print_help()
        return 2

    if args.cmd == "list":
        result = _list_skills()
    elif args.cmd == "search":
        result = search(args.query)
    elif args.cmd == "install":
        result = install(args.src, name=args.name, force=args.force, root=args.root)
    elif args.cmd == "info":
        root = getattr(args, "root", None)
        result = info(args.name, roots=[root] if root else None)
    else:
        result = uninstall(args.name, root=args.root)

    _emit(args, result)
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
