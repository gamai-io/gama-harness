#!/usr/bin/env python3
"""GAMA snapshot/fork — snapshotovanje i fork radnog dira (workspace).

Javne API funkcije:
  take(workdir, label)          -> {ok, path, bytes, duration_ms, ...}
  list()                        -> {ok, items: [{name,label,path,bytes,mtime,ts}], count}
  prune(keep=10, max_total_mb=500)
                                -> zadrzi keep najnovijih; brise najstarije dok
                                   ukupno ne padne pod limit; samo u SNAPSHOT_DIR
  restore(label, dest, force)   -> {ok, dest, snapshot, members} | {ok: False, err}
  fork(src, dest)               -> {ok, src, dest} | {ok: False, err}

Sve operacije imaju try/except i nikad ne bacaju — uvijek vraćaju dict sa ok.
Tar-slip zaštita: restore odbija apsolutne putanje, ".." komponente i linkove
koji vode van dest.
KORUPCIJA: restore prvo validira i ekstraktuje u privremeni direktorij, pa tek
onda prebacuje u dest. Korumpiran/nevalidan tar -> {ok: False, err} i dest
ostaje potpuno netaknut (nema djelimičnog ekstraktovanja).

CLI:
  python3 gama_snapshot.py take <workdir> <label> [--json]
  python3 gama_snapshot.py list [--json]
  python3 gama_snapshot.py restore <label> <dest> [--force] [--json]
  python3 gama_snapshot.py prune [--keep N] [--max-mb M] [--json]
  python3 gama_snapshot.py fork <src> <dest> [--json]
"""
import json
import os
import shutil
import tarfile
import tempfile
import time

SNAPSHOT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "snapshots")

# imenom isključeno iz snapshot-a (veliko/otpad)
_EXCLUDE_DIRS = ("__pycache__", "node_modules", ".venv")
# prefiks isključen (npr. veliki .git/objects pakovi)
_EXCLUDE_PREFIXES = (".git/objects",)


def _norm(name):
    return str(name or "").replace("\\", "/")


def _excluded(arcname):
    n = _norm(arcname)
    parts = n.split("/")
    for p in parts:
        if p in _EXCLUDE_DIRS:
            return True
    n2 = n.removeprefix("./")
    return any(n2 == pref or n2.startswith(pref + "/") for pref in _EXCLUDE_PREFIXES)


def _safe_label(label):
    s = os.path.basename(str(label or "").strip())
    s = s.removesuffix(".tar.gz")
    out = []
    for ch in s:
        out.append(ch if (ch.isalnum() or ch in "._-") else "_")
    s = "".join(out)
    while s and s[0] in "._":
        s = s[1:]
    while s and s[-1] in "._":
        s = s[:-1]
    if s in ("", ".", ".."):
        return ""
    return s


def _err(e):
    return {"ok": False, "err": "%s: %s" % (type(e).__name__, e)}


def take(workdir, label):
    """Snapshotuj workdir u SNAPSHOT_DIR/<label>_<ts>.tar.gz."""
    t0 = time.time()
    try:
        workdir = os.path.abspath(str(workdir))
        if not os.path.isdir(workdir):
            return {"ok": False, "err": "workdir ne postoji: %s" % workdir}
        safe = _safe_label(label)
        if not safe:
            return {"ok": False, "err": "lose oznacen label: %r" % (label,)}
        os.makedirs(SNAPSHOT_DIR, exist_ok=True)
        ts = time.strftime("%Y%m%d_%H%M%S")
        out = os.path.join(SNAPSHOT_DIR, "%s_%s.tar.gz" % (safe, ts))
        n = 0
        with tarfile.open(out, "w:gz") as tar:
            for root, dirs, files in os.walk(workdir):
                rel = os.path.relpath(root, workdir)
                rel = "" if rel == "." else rel
                dirs[:] = [
                    d for d in dirs
                    if not _excluded(os.path.join(rel, d) if rel else d)
                ]
                for fn in files:
                    p = os.path.join(root, fn)
                    a = os.path.relpath(p, workdir)
                    if _excluded(a):
                        continue
                    tar.add(p, arcname=a)
                    n += 1
        return {
            "ok": True,
            "path": out,
            "bytes": os.path.getsize(out),
            "duration_ms": int((time.time() - t0) * 1000),
            "files": n,
        }
    except Exception as e:
        return _err(e)


def list():
    """Lista snapshotova (naziv, label, velicina, datum)."""
    try:
        items = []
        if os.path.isdir(SNAPSHOT_DIR):
            for name in sorted(os.listdir(SNAPSHOT_DIR)):
                if not name.endswith(".tar.gz"):
                    continue
                p = os.path.join(SNAPSHOT_DIR, name)
                if not os.path.isfile(p):
                    continue
                st = os.stat(p)
                items.append({
                    "name": name,
                    "label": name[: -len(".tar.gz")],
                    "path": p,
                    "bytes": st.st_size,
                    "mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime)),
                    "ts": st.st_mtime,
                })
        return {"ok": True, "items": items, "count": len(items)}
    except Exception as e:
        return _err(e)


def _snapshot_files():
    """Vrati (realpath SNAPSHOT_DIR, [{name,path,bytes,ts}]) — samo .tar.gz fajlovi
    koji stvarno leže unutar SNAPSHOT_DIR (realpath guard)."""
    snap_real = os.path.realpath(SNAPSHOT_DIR)
    out = []
    if not os.path.isdir(SNAPSHOT_DIR):
        return snap_real, out
    for name in os.listdir(SNAPSHOT_DIR):
        if not name.endswith(".tar.gz"):
            continue
        p = os.path.join(SNAPSHOT_DIR, name)
        if not os.path.isfile(p):
            continue
        if not os.path.realpath(p).startswith(snap_real + os.sep):
            continue
        try:
            st = os.stat(p)
        except OSError:
            continue
        out.append({"name": name, "path": p, "bytes": st.st_size, "ts": st.st_mtime})
    return snap_real, out


def _remove_snapshot(item, snap_real):
    p = os.path.realpath(item["path"])
    if not p.startswith(snap_real + os.sep) or not os.path.isfile(p):
        return False
    try:
        os.remove(p)
        return True
    except OSError:
        return False


def prune(keep=10, max_total_mb=500):
    """Zadrži `keep` najnovijih snapshota; ako je ukupno > max_total_mb, briši
    najstarije dok ne padne ispod. NIKAD ne briše van SNAPSHOT_DIR.
    Vraća {ok, removed,[...], kept, total_bytes}."""
    try:
        snap_real, files = _snapshot_files()
        files.sort(key=lambda it: (it["ts"], it["name"]), reverse=True)
        keep_n = max(0, int(keep))
        remaining = files
        removed = []
        if len(remaining) > keep_n:
            for it in remaining[keep_n:]:
                if _remove_snapshot(it, snap_real):
                    removed.append(it["name"])
            remaining = remaining[:keep_n]
        limit = max(0.0, float(max_total_mb)) * 1024 * 1024
        total = sum(it["bytes"] for it in remaining)
        while total > limit and remaining:
            it = remaining.pop()  # najstariji od preostalih
            if _remove_snapshot(it, snap_real):
                removed.append(it["name"])
                total -= it["bytes"]
        return {
            "ok": True,
            "removed": removed,
            "kept": len(remaining),
            "total_bytes": total,
        }
    except Exception as e:
        return _err(e)


def _resolve(label):
    s = str(label or "").strip()
    if not s or not os.path.isdir(SNAPSHOT_DIR):
        return None
    base = os.path.basename(s)
    snap_dir = os.path.realpath(SNAPSHOT_DIR)
    cand = os.path.join(SNAPSHOT_DIR, base)
    for c in (cand, cand + ".tar.gz"):
        if os.path.isfile(c) and os.path.realpath(c).startswith(snap_dir + os.sep):
            return c
    matches = [
        n for n in os.listdir(SNAPSHOT_DIR)
        if n.endswith(".tar.gz") and n.startswith(base)
        and os.path.realpath(os.path.join(SNAPSHOT_DIR, n)).startswith(snap_dir + os.sep)
    ]
    if len(matches) == 1:
        return os.path.join(SNAPSHOT_DIR, matches[0])
    return None


def _unsafe_member(name):
    n = _norm(name)
    if not n:
        return True
    if n.startswith("/") or n.startswith("\\") or (len(n) > 1 and n[1] == ":"):
        return True
    return any(p == ".." for p in n.split("/"))


def restore(label, dest, force=False):
    """Ekstrahuji snapshot u dest (dest mora postojati i biti prazan, ili force=True).

    Korumpiran/nevalidan tar -> {ok: False, err} bez tracebacka i BEZ ikakvih
    promjena u dest: prvo se sve validira i ekstraktuje u privremeni direktorij,
    pa se tek onda prebacuje u dest (nema djelimičnog ekstraktovanja)."""
    tmp = None
    try:
        snap = _resolve(label)
        if snap is None:
            return {"ok": False, "err": "nepoznat snapshot label: %r" % (label,)}
        dest = os.path.abspath(str(dest))
        if not os.path.isdir(dest):
            return {"ok": False, "err": "dest ne postoji: %s" % dest}
        if os.listdir(dest) and not force:
            return {"ok": False, "err": "dest nije prazan (%s) — koristi force=True" % dest}
        tmp = tempfile.mkdtemp(prefix="gama_restore_")
        with tarfile.open(snap, "r:gz") as tar:
            members = tar.getmembers()
            for m in members:
                if _unsafe_member(m.name):
                    return {"ok": False, "err": "tar-slip odbijen clan: %s" % m.name}
                if m.issym() or m.islnk():
                    tgt = _norm(m.linkname)
                    if tgt.startswith("/") or any(p == ".." for p in tgt.split("/")):
                        return {"ok": False, "err": "tar-slip link odbijen: %s -> %s" % (m.name, m.linkname)}
            try:
                tar.extractall(path=tmp, filter="data")
            except TypeError:
                tar.extractall(path=tmp)
        # Tek nakon uspjesnog cijelog ekstraktovanja prebaci u dest.
        for name in os.listdir(tmp):
            src = os.path.join(tmp, name)
            dst = os.path.join(dest, name)
            if os.path.isdir(src) and not os.path.islink(src):
                shutil.copytree(src, dst, dirs_exist_ok=True)
            else:
                if os.path.isdir(dst):
                    shutil.rmtree(dst)
                elif os.path.exists(dst):
                    os.remove(dst)
                shutil.move(src, dst)
        return {"ok": True, "dest": dest, "snapshot": snap, "members": len(members)}
    except (tarfile.TarError, EOFError, OSError) as e:
        return {"ok": False, "err": "snapshot corrupt: %s: %s" % (type(e).__name__, e)}
    except Exception as e:
        return _err(e)
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


def fork(src, dest):
    """Kopiraj src -> dest (fork okruzenja); bez .git, __pycache__, node_modules, .venv."""
    try:
        src = os.path.abspath(str(src))
        dest = os.path.abspath(str(dest))
        if not os.path.isdir(src):
            return {"ok": False, "err": "src ne postoji: %s" % src}
        if os.path.exists(dest):
            return {"ok": False, "err": "dest vec postoji: %s" % dest}
        skip = {".git", "__pycache__", "node_modules", ".venv"}

        def _ign(directory, names):
            return [n for n in names if n in skip]

        shutil.copytree(src, dest, ignore=_ign)
        return {"ok": True, "src": src, "dest": dest}
    except Exception as e:
        return _err(e)


def _emit(obj, as_json):
    text = json.dumps(obj, ensure_ascii=False) if as_json else json.dumps(
        obj, ensure_ascii=False, indent=2
    )
    print(text)


def _cli(argv):
    """CLI: take <workdir> <label> | list | restore <label> <dest> [--force]
    | prune [--keep N] [--max-mb M] | fork <src> <dest>  [--json]."""
    import argparse

    ap = argparse.ArgumentParser(prog="gama_snapshot.py")
    sub = ap.add_subparsers(dest="cmd")

    tp = sub.add_parser("take", help="napravi snapshot")
    tp.add_argument("workdir")
    tp.add_argument("label")
    tp.add_argument("--json", action="store_true")

    lp = sub.add_parser("list", help="lista snapshotova")
    lp.add_argument("--json", action="store_true")

    rp = sub.add_parser("restore", help="vrati snapshot u dest")
    rp.add_argument("label")
    rp.add_argument("dest")
    rp.add_argument("--force", action="store_true")
    rp.add_argument("--json", action="store_true")

    pp = sub.add_parser("prune", help="ocisti stare snapshotove")
    pp.add_argument("--keep", type=int, default=10)
    pp.add_argument("--max-mb", type=float, default=500.0)
    pp.add_argument("--json", action="store_true")

    fp = sub.add_parser("fork", help="fork radnog dira")
    fp.add_argument("src")
    fp.add_argument("dest")
    fp.add_argument("--json", action="store_true")

    args = ap.parse_args(argv)
    if args.cmd == "take":
        res = take(args.workdir, args.label)
    elif args.cmd == "restore":
        res = restore(args.label, args.dest, force=args.force)
    elif args.cmd == "prune":
        res = prune(keep=args.keep, max_total_mb=args.max_mb)
    elif args.cmd == "fork":
        res = fork(args.src, args.dest)
    else:  # "list" ili bez komande
        res = list()
        args.json = getattr(args, "json", False)
    _emit(res, args.json)
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    import sys

    sys.exit(_cli(sys.argv[1:]))
