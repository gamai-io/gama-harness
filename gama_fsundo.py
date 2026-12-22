#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FS UNDO / per-session FS checkpoint za /opt/gama-harness (samo stdlib).

Pravi tar.gz snapshot fajlova/direktorija PRIJE mutirajucih alata i vraca ih
na disk po potrebi. Za razliku od /undo (session snapshot), ovaj modul stvarno
vraca stanje fajlova na disku.

Arhive: /tmp/gama_fsundo/<safe_sid>/<ts>.tar.gz (override GAMA_FSUNDO_DIR).

Sigurnost:
  - sid se sanitizuje (bez putanje),
  - dozvoljeni korijeni za citanje/upis: root, /tmp, /root, /opt, /home,
  - preskace .git, __pycache__, node_modules, .venv, snapshots i symlinkove,
  - cap max_mb (prekoracenje -> ok False, arhiva se ne pise),
  - restore: tar-slip guard (odbija "..", apsolutne, symlink/hardlink) i
    provjerava realpath cilja; prvo validira SVE clanove pa tek onda ekstraktuje.

Ne dira gama_harness.py i ne restartuje servis.

CLI:
    python3 gama_fsundo.py create <sid> <path...> [--root DIR] [--max-mb N]
    python3 gama_fsundo.py list <sid>
    python3 gama_fsundo.py restore <sid> [--id CID]
    python3 gama_fsundo.py prune <sid> [--keep N] [--json]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tarfile
import time

DEFAULT_ROOT = "/opt/gama-harness"
DEFAULT_MAX_MB = 50

_BASE_DIR = os.environ.get("GAMA_FSUNDO_DIR", "/tmp/gama_fsundo")
_ALLOWED_ABS = ("/tmp", "/root", "/opt", "/home")
_SKIP_NAMES = frozenset((".git", "__pycache__", "node_modules", ".venv", "snapshots"))
_ABS_PREFIX = "__ABS__/"
_BAD_SID_RE = re.compile(r"[^A-Za-z0-9._-]+")


class FsUndoError(Exception):
    """Greska u fsundo operaciji (poruka je namijenjena korisniku)."""


def _base_dir():
    """Bazni folder arhiva (env se cita svaki put radi testova)."""
    return os.environ.get("GAMA_FSUNDO_DIR") or _BASE_DIR


def _safe_sid(sid):
    """Sanitizuj sid u bezbjedno ime foldera."""
    s = _BAD_SID_RE.sub("_", str(sid or "")).strip("._")
    return (s or "default")[:80]


def _sid_dir(sid):
    return os.path.join(_base_dir(), _safe_sid(sid))


def _within(path, parent):
    return path == parent or path.startswith(parent + os.sep)


def _is_allowed_abs(path):
    return any(_within(path, base) for base in _ALLOWED_ABS)


def _resolve(path, root):
    """Apsolutizuj i provjeri putanju; vrati (realpath, None) ili (None, err)."""
    if not isinstance(path, str) or not path.strip():
        return None, "prazna putanja"
    root_real = os.path.realpath(root)
    abs_p = os.path.realpath(path if os.path.isabs(path) else os.path.join(root, path))
    if not os.path.exists(abs_p):
        return None, "ne postoji: %s" % path
    if not (_within(abs_p, root_real) or _is_allowed_abs(abs_p)):
        return None, "putanja van dozvoljenih korijena: %s" % path
    return abs_p, None


def _is_skipped(name):
    return name in _SKIP_NAMES


def _iter_files(abs_p):
    """Daj regularne fajlove ispod abs_p, preskacuci SKIP imena i symlinkove."""
    if os.path.islink(abs_p):
        return
    if os.path.isfile(abs_p):
        yield abs_p
        return
    for dirpath, dirnames, filenames in os.walk(abs_p, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if not _is_skipped(d))
        for fn in sorted(filenames):
            if _is_skipped(fn):
                continue
            fp = os.path.join(dirpath, fn)
            if os.path.islink(fp) or not os.path.isfile(fp):
                continue
            yield fp


def _arcname(abs_file, root_real):
    """Ime clana u arhivi (root-relative ili __ABS__/ za vanjske putanje)."""
    if _within(abs_file, root_real):
        rel = os.path.relpath(abs_file, root_real)
    else:
        rel = _ABS_PREFIX + os.path.relpath(abs_file, os.sep)
    return rel.replace(os.sep, "/")


def create(sid, paths, root=DEFAULT_ROOT, max_mb=DEFAULT_MAX_MB):
    """Napravi tar.gz snapshot; vrati {ok, id, file, bytes, files}."""
    root_real = os.path.realpath(root)
    if not os.path.isdir(root_real):
        return {"ok": False, "error": "root nije folder: %s" % root}

    if isinstance(paths, str):
        paths = [paths]

    members = []
    seen = set()
    errors = []
    for p in paths or []:
        abs_p, err = _resolve(p, root_real)
        if err:
            errors.append(err)
            continue
        for fp in _iter_files(abs_p):
            if fp in seen:
                continue
            seen.add(fp)
            try:
                size = os.path.getsize(fp)
            except OSError as exc:
                errors.append("stat %s: %s" % (fp, exc))
                continue
            members.append((fp, _arcname(fp, root_real), size))

    if errors:
        return {"ok": False, "error": "; ".join(errors), "files": []}

    total = sum(m[2] for m in members)
    cap = int(max_mb * 1024 * 1024)
    if total > cap:
        return {
            "ok": False,
            "error": "prekoracen cap: %d B > %d B (max_mb=%s)" % (total, cap, max_mb),
            "bytes": total,
            "files": [m[1] for m in members],
        }

    sid_dir = _sid_dir(sid)
    os.makedirs(sid_dir, exist_ok=True)

    ts = int(time.time() * 1000)
    while True:
        file_path = os.path.join(sid_dir, "%d.tar.gz" % ts)
        if not os.path.exists(file_path):
            break
        ts += 1
    cid = str(ts)

    try:
        with tarfile.open(file_path, "w:gz") as tf:
            for fp, arc, size in members:
                info = tarfile.TarInfo(name=arc)
                info.size = size
                info.mtime = int(os.path.getmtime(fp))
                info.mode = 0o644
                try:
                    with open(fp, "rb") as fh:
                        tf.addfile(info, fh)
                except OSError as exc:
                    raise FsUndoError("citaj %s: %s" % (fp, exc))
    except (OSError, FsUndoError, tarfile.TarError) as exc:
        try:
            if os.path.exists(file_path):
                os.remove(file_path)
        except OSError:
            pass
        return {"ok": False, "error": "pisanje arhive: %s" % exc, "files": []}

    return {
        "ok": True,
        "id": cid,
        "file": file_path,
        "bytes": os.path.getsize(file_path),
        "files": [m[1] for m in members],
    }


def _archives(sid):
    """Lista arhiva za sid, najnovija prva: [{id, file, bytes, ts}]."""
    sid_dir = _sid_dir(sid)
    out = []
    if not os.path.isdir(sid_dir):
        return out
    for fn in os.listdir(sid_dir):
        if not fn.endswith(".tar.gz"):
            continue
        fp = os.path.join(sid_dir, fn)
        if not os.path.isfile(fp):
            continue
        try:
            st = os.stat(fp)
        except OSError:
            continue
        cid = fn[: -len(".tar.gz")]
        head = cid.split(".")[0]
        ts = int(head) if head.isdigit() else 0
        out.append({"id": cid, "file": fp, "bytes": st.st_size, "ts": ts})
    out.sort(key=lambda e: (e["ts"], e["id"]), reverse=True)
    return out


def list(sid):  # noqa: A001 - namjerno ime po specifikaciji
    """Vrati listu snapshotova za sid, najnoviji prvi."""
    return _archives(sid)


def _validate_member(m, root_real):
    """Vrati (target, is_dir) ili baci FsUndoError (tar-slip guard)."""
    name = (m.name or "").replace("\\", "/")
    while name.startswith("./"):
        name = name[2:]
    name = name.rstrip("/")
    if not name:
        raise FsUndoError("prazno ime clana")
    if m.issym() or m.islnk():
        raise FsUndoError("symlink/hardlink nije dozvoljen: %s" % name)
    if not (m.isfile() or m.isdir()):
        raise FsUndoError("nedozvoljen tip clana: %s" % name)

    if name.startswith(_ABS_PREFIX):
        rel = name[len(_ABS_PREFIX):]
        if not rel or os.path.isabs(rel):
            raise FsUndoError("lose apsolutno ime: %s" % m.name)
        target = os.path.realpath(os.path.join(os.sep, rel))
        if not _is_allowed_abs(target):
            raise FsUndoError("apsolutni cilj van dozvoljenih: %s" % name)
    else:
        if os.path.isabs(name):
            raise FsUndoError("apsolutno ime nije dozvoljeno: %s" % name)
        if ".." in name.split("/"):
            raise FsUndoError("tar-slip ('..') odbijen: %s" % name)
        target = os.path.realpath(os.path.join(root_real, name))
        if not _within(target, root_real):
            raise FsUndoError("cilj van root-a: %s" % name)
    return target, m.isdir()


def restore(sid, cid=None, root=DEFAULT_ROOT):
    """Ekstraktuj posljednji (ili cid) snapshot u root; vrati {ok, restored}."""
    root_real = os.path.realpath(root)
    archives = _archives(sid)
    if not archives:
        return {"ok": False, "error": "nema snapshotova za sid %s" % _safe_sid(sid), "restored": []}

    chosen = None
    if cid is None:
        chosen = archives[0]
    else:
        cid_s = str(cid)
        for e in archives:
            if e["id"] == cid_s or os.path.basename(e["file"]) == cid_s:
                chosen = e
                break
    if chosen is None:
        return {"ok": False, "error": "snapshot %s ne postoji" % cid, "restored": []}

    try:
        tf = tarfile.open(chosen["file"], "r:gz")
    except (OSError, tarfile.TarError) as exc:
        return {"ok": False, "error": "otvaranje arhive: %s" % exc, "restored": []}

    with tf:
        plan = []
        try:
            for m in tf.getmembers():
                plan.append((m,) + _validate_member(m, root_real))
        except FsUndoError as exc:
            return {"ok": False, "error": str(exc), "restored": []}

        restored = []
        try:
            for m, target, is_dir in plan:
                if is_dir:
                    os.makedirs(target, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(target) or root_real, exist_ok=True)
                src = tf.extractfile(m)
                if src is None:
                    raise FsUndoError("ne mogu procitati clan: %s" % m.name)
                with src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                try:
                    os.chmod(target, m.mode & 0o777 or 0o644)
                except OSError:
                    pass
                restored.append(target)
        except (OSError, FsUndoError) as exc:
            return {"ok": False, "error": "restore: %s" % exc, "restored": restored}

    return {"ok": True, "id": chosen["id"], "restored": restored}


def prune(sid, keep=5):
    """Zadrzi `keep` najnovijih snapshotova, obrisi starije."""
    try:
        keep = int(keep)
    except (TypeError, ValueError):
        return {"ok": False, "error": "keep mora biti broj"}
    if keep < 0:
        return {"ok": False, "error": "keep mora biti >= 0"}

    archives = _archives(sid)
    removed = []
    for e in archives[keep:]:
        try:
            os.remove(e["file"])
            removed.append(e["id"])
        except OSError:
            continue
    return {"ok": True, "kept": [e["id"] for e in archives[:keep]], "removed": removed}


def _print(result, as_json):
    if as_json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


def main(argv=None):
    ap = argparse.ArgumentParser(prog="gama_fsundo", description="FS undo snapshots (stdlib)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("create")
    c.add_argument("sid")
    c.add_argument("paths", nargs="+")
    c.add_argument("--root", default=DEFAULT_ROOT)
    c.add_argument("--max-mb", type=float, default=DEFAULT_MAX_MB)
    c.add_argument("--json", action="store_true")

    l = sub.add_parser("list")
    l.add_argument("sid")
    l.add_argument("--json", action="store_true")

    r = sub.add_parser("restore")
    r.add_argument("sid")
    r.add_argument("--id", default=None)
    r.add_argument("--root", default=DEFAULT_ROOT)
    r.add_argument("--json", action="store_true")

    p = sub.add_parser("prune")
    p.add_argument("sid")
    p.add_argument("--keep", type=int, default=5)
    p.add_argument("--json", action="store_true")

    args = ap.parse_args(argv)

    if args.cmd == "create":
        res = create(args.sid, args.paths, root=args.root, max_mb=args.max_mb)
        return _print(res, args.json)
    if args.cmd == "list":
        res = {"ok": True, "snapshots": list(args.sid)}
        return _print(res, args.json)
    if args.cmd == "restore":
        res = restore(args.sid, cid=args.id, root=args.root)
        return _print(res, args.json)
    res = prune(args.sid, keep=args.keep)
    return _print(res, args.json)


if __name__ == "__main__":
    sys.exit(main())
