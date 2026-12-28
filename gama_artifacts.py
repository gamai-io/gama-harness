# -*- coding: utf-8 -*-
"""Artifact envelope v1: content-addressed deliverables (diag/report/export/media).

Design:
  - envelope has id (content-addressed), type, sha256, bytes, producer, filename,
    metadata, created_ts, executable=False;
  - store under ~/.gamacode/artifacts (GAMA_ARTIFACTS_DIR) with 0700 dirs and
    0600 files, atomic write; never executes content and never sets +x;
  - filename sanitized (no path traversal), metadata/bytes bounded;
  - load/verify recompute sha256; mismatches fail closed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
import time

VERSION = "ARTIFACT_ENVELOPE_V1"
SCHEMA = "artifact-v1"
MAX_BYTES = 50 * 1024 * 1024
MAX_METADATA_BYTES = 20 * 1024
MAX_FILENAME = 120
ARTIFACT_TYPES = ("diff", "patch", "test_report", "report", "media", "export", "log", "other")
_ID_RE = re.compile(r"^art_[a-f0-9]{16}$")
_KIND_ALIASES = {"tests": "test_report", "test": "test_report", "testreport": "test_report",
                 "test-report": "test_report", "docs": "report", "file": "export"}


def artifacts_root(root=None):
    return os.path.expanduser(root or os.environ.get("GAMA_ARTIFACTS_DIR") or "~/.gamacode/artifacts")


def _norm_kind(kind):
    k = str(kind or "").strip().lower()
    k = _KIND_ALIASES.get(k, k)
    if k not in ARTIFACT_TYPES:
        return None
    return k


def _safe_filename(name, default="artifact.bin"):
    raw = str(name or "").strip().replace("\\", "/").split("/")[-1]
    raw = re.sub(r"[^A-Za-z0-9._-]", "_", raw)
    raw = raw.strip("._") or default
    if raw.lower() == "artifact.json":
        raw = "content_" + raw
    if len(raw) > MAX_FILENAME:
        stem, dot, ext = raw.rpartition(".")
        if dot and len(ext) <= 12:
            raw = stem[:MAX_FILENAME - len(ext) - 1] + "." + ext
        else:
            raw = raw[:MAX_FILENAME]
    return raw


def _read_content(data=None, path=None, max_bytes=MAX_BYTES):
    max_bytes = min(MAX_BYTES, max(1, int(max_bytes or MAX_BYTES)))
    if path is not None:
        p = str(path)
        try:
            if os.path.islink(p):
                return None, "path must be a regular non-symlink file"
            flags = os.O_RDONLY
            if hasattr(os, "O_NOFOLLOW"):
                flags |= os.O_NOFOLLOW
            if hasattr(os, "O_NONBLOCK"):
                flags |= os.O_NONBLOCK
            fd = os.open(p, flags)
            try:
                st = os.fstat(fd)
                if not stat.S_ISREG(st.st_mode):
                    return None, "path must be a regular non-symlink file"
                if st.st_size > max_bytes:
                    return None, "artifact too large (%d > %d bytes)" % (st.st_size, max_bytes)
                with os.fdopen(fd, "rb") as f:
                    fd = None
                    raw = f.read(max_bytes + 1)
            finally:
                if fd is not None:
                    os.close(fd)
            if len(raw) > max_bytes:
                return None, "artifact too large (> %d bytes)" % max_bytes
        except Exception as e:
            return None, "cannot read path: %s" % type(e).__name__
    elif data is not None:
        if isinstance(data, bytes):
            raw = data
        elif isinstance(data, bytearray):
            raw = bytes(data)
        elif isinstance(data, str):
            raw = data.encode("utf-8")
        else:
            return None, "data must be str/bytes"
        if len(raw) > max_bytes:
            return None, "artifact too large (%d > %d bytes)" % (len(raw), max_bytes)
    else:
        return None, "data or path is required"
    return raw, None


def _clean_metadata(metadata):
    if metadata is None:
        return {}, None
    if not isinstance(metadata, dict):
        return None, "metadata must be an object"
    try:
        blob = json.dumps(metadata, ensure_ascii=False, default=str)
    except Exception:
        return None, "metadata is not JSON-serializable"
    if len(blob.encode("utf-8", "replace")) > MAX_METADATA_BYTES:
        return None, "metadata too large"
    return json.loads(blob), None


def _artifact_id(kind, sha256):
    h = hashlib.sha256(("%s:%s" % (kind, sha256)).encode("utf-8")).hexdigest()[:16]
    return "art_" + h


def make_artifact(kind, data=None, path=None, producer="", filename="", metadata=None,
                  max_bytes=MAX_BYTES, _include_raw=False):
    """Build an artifact envelope. Returns {ok, artifact} or {ok: False, err}."""
    k = _norm_kind(kind)
    if not k:
        return {"ok": False, "err": "invalid artifact type (allowed: %s)" % ",".join(ARTIFACT_TYPES)}
    raw, err = _read_content(data=data, path=path, max_bytes=max_bytes)
    if err:
        return {"ok": False, "err": err}
    meta, merr = _clean_metadata(metadata)
    if merr:
        return {"ok": False, "err": merr}
    sha = hashlib.sha256(raw).hexdigest()
    fn = _safe_filename(filename or (os.path.basename(str(path)) if path else ""),
                        default=("artifact." + ("bin" if k in ("media",) else "txt")))
    env = {
        "schema": SCHEMA,
        "version": VERSION,
        "id": _artifact_id(k, sha),
        "type": k,
        "sha256": sha,
        "bytes": len(raw),
        "producer": str(producer or "")[:120],
        "filename": fn,
        "metadata": meta,
        "created_ts": int(time.time()),
        "executable": False,
    }
    out = {"ok": True, "artifact": env, "data_bytes": len(raw)}
    if _include_raw:
        out["_raw"] = raw
    return out


def verify_artifact(envelope, data=None, path=None):
    """Validate envelope fields and optionally content bytes/hash."""
    errs = []
    if not isinstance(envelope, dict):
        return {"ok": False, "errors": ["envelope must be an object"]}
    if envelope.get("schema") != SCHEMA:
        errs.append("schema mismatch")
    if not _ID_RE.match(str(envelope.get("id") or "")):
        errs.append("invalid artifact id")
    if _norm_kind(envelope.get("type")) is None:
        errs.append("invalid artifact type")
    sha = str(envelope.get("sha256") or "")
    if not re.match(r"^[a-f0-9]{64}$", sha):
        errs.append("invalid sha256")
    try:
        sz = int(envelope.get("bytes"))
        if sz < 0 or sz > MAX_BYTES:
            errs.append("invalid bytes")
    except Exception:
        errs.append("invalid bytes")
        sz = -1
    if envelope.get("executable") is not False:
        errs.append("executable must be false")
    if not errs:
        if envelope.get("id") != _artifact_id(envelope.get("type"), sha):
            errs.append("id does not match type/sha256")
    if data is not None or path is not None:
        raw, rerr = _read_content(data=data, path=path)
        if rerr:
            errs.append(rerr)
        else:
            if len(raw) != sz:
                errs.append("size mismatch")
            if hashlib.sha256(raw).hexdigest() != sha:
                errs.append("sha256 mismatch")
    return {"ok": not errs, "errors": errs}


def _atomic_write(path, raw, mode=0o600):
    d = os.path.dirname(path) or "."
    os.makedirs(d, mode=0o700, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".art-", dir=d)
    try:
        os.chmod(tmp, mode)
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
        os.replace(tmp, path)
        try:
            os.chmod(path, mode)
        except Exception:
            pass
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except Exception:
                pass


def store_artifact(kind, data=None, path=None, producer="", filename="", metadata=None,
                   root=None, max_bytes=MAX_BYTES):
    """Build + persist artifact atomically (0600 files, 0700 dirs); idempotent by id."""
    mk = make_artifact(kind, data=data, path=path, producer=producer, filename=filename,
                       metadata=metadata, max_bytes=max_bytes, _include_raw=True)
    if not mk.get("ok"):
        return mk
    env = mk["artifact"]
    raw = mk.get("_raw") or b""
    base = artifacts_root(root)
    adir = os.path.join(base, env["id"])
    env_path = os.path.join(adir, "artifact.json")
    content_path = os.path.join(adir, env["filename"])
    try:
        if os.path.islink(base):
            return {"ok": False, "err": "symlink artifact root rejected"}
        os.makedirs(base, mode=0o700, exist_ok=True)
        try:
            os.chmod(base, 0o700)
        except Exception:
            pass
        if os.path.islink(adir):
            return {"ok": False, "err": "symlink artifact directory rejected"}
        os.makedirs(adir, mode=0o700, exist_ok=True)
        try:
            os.chmod(adir, 0o700)
        except Exception:
            pass
        if os.path.isfile(env_path):
            try:
                old = load_artifact(env["id"], root=base)
                old_env = old.get("artifact") if isinstance(old, dict) else None
                if (old.get("ok") and isinstance(old_env, dict)
                        and old_env.get("sha256") == env["sha256"]):
                    out = dict(old_env)
                    out["stored_path"] = os.path.join(adir, old_env["filename"])
                    out["envelope_path"] = env_path
                    return {"ok": True, "artifact": out, "deduplicated": True}
            except Exception:
                pass
        _atomic_write(content_path, raw, 0o600)
        _atomic_write(env_path, json.dumps(env, ensure_ascii=False, indent=1).encode("utf-8"), 0o600)
        out = dict(env)
        out["stored_path"] = content_path
        out["envelope_path"] = env_path
        return {"ok": True, "artifact": out, "deduplicated": False}
    except Exception as e:
        return {"ok": False, "err": "store failed: %s" % type(e).__name__}


def load_artifact(artifact_id, root=None):
    aid = str(artifact_id or "")
    if not _ID_RE.match(aid):
        return {"ok": False, "err": "invalid artifact id"}
    adir = os.path.join(artifacts_root(root), aid)
    env_path = os.path.join(adir, "artifact.json")
    try:
        if os.path.islink(env_path) or os.path.islink(adir):
            return {"ok": False, "err": "symlink artifact rejected"}
        with open(env_path, encoding="utf-8") as f:
            env = json.load(f)
    except Exception:
        return {"ok": False, "err": "artifact not found"}
    ver = verify_artifact(env)
    if not ver.get("ok"):
        return {"ok": False, "err": "invalid envelope: " + "; ".join(ver.get("errors") or [])}
    fn = _safe_filename(env.get("filename"))
    cp = os.path.join(adir, fn)
    try:
        if os.path.islink(cp) or not os.path.isfile(cp):
            return {"ok": False, "err": "artifact content missing"}
        with open(cp, "rb") as f:
            raw = f.read(MAX_BYTES + 1)
    except Exception:
        return {"ok": False, "err": "cannot read artifact content"}
    if len(raw) > MAX_BYTES:
        return {"ok": False, "err": "artifact content too large"}
    chk = verify_artifact(env, data=raw)
    if not chk.get("ok"):
        return {"ok": False, "err": "content verification failed: " + "; ".join(chk.get("errors") or [])}
    return {"ok": True, "artifact": env, "content": raw, "size": len(raw)}


def list_artifacts(root=None, limit=200):
    base = artifacts_root(root)
    out = []
    try:
        names = sorted(x for x in os.listdir(base) if _ID_RE.match(x))
    except Exception:
        return out
    for aid in names:
        try:
            p = os.path.join(base, aid, "artifact.json")
            if os.path.islink(p):
                continue
            with open(p, encoding="utf-8") as f:
                env = json.load(f)
            if isinstance(env, dict) and env.get("id") == aid:
                out.append(env)
        except Exception:
            continue
    def _ts(e):
        try:
            return float(e.get("created_ts") or 0)
        except Exception:
            return 0.0
    out.sort(key=_ts, reverse=True)
    return out[:max(1, int(limit or 200))]

def main(argv=None):
    ap = argparse.ArgumentParser(prog="gama-artifacts",
                                 description="GAMACODE artifact envelope CLI (content-addressed, no execution)")
    ap.add_argument("--root", default=None)
    ap.add_argument("--json", action="store_true")
    sub = ap.add_subparsers(dest="command", required=True)
    def _common(sp):
        sp.add_argument("--root", default=argparse.SUPPRESS)
        sp.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
    sp = sub.add_parser("store", help="store a file as artifact")
    _common(sp)
    sp.add_argument("path")
    sp.add_argument("--type", required=True, dest="kind")
    sp.add_argument("--producer", default="")
    sp.add_argument("--filename", default="")
    sp.add_argument("--metadata", default="")
    sp = sub.add_parser("list", help="list stored artifacts")
    _common(sp)
    sp.add_argument("--limit", type=int, default=50)
    sp = sub.add_parser("verify", help="verify artifact envelope/content")
    _common(sp)
    sp.add_argument("id")
    sp = sub.add_parser("show", help="show artifact content")
    _common(sp)
    sp.add_argument("id")
    args = ap.parse_args(argv)
    root = args.root
    if args.command == "store":
        meta = {}
        if args.metadata:
            try:
                meta = json.loads(args.metadata)
            except Exception:
                print("greska: --metadata nije JSON", file=sys.stderr)
                return 2
        res = store_artifact(args.kind, path=args.path, producer=args.producer,
                             filename=args.filename, metadata=meta, root=root)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        elif res.get("ok"):
            print(res["artifact"]["id"], res["artifact"]["sha256"], res["artifact"]["filename"])
        else:
            print("greska: %s" % res.get("err"), file=sys.stderr)
        return 0 if res.get("ok") else 2
    if args.command == "list":
        items = list_artifacts(root, limit=args.limit)
        if args.json:
            print(json.dumps(items, ensure_ascii=False, indent=2))
        else:
            for a in items:
                print("%s %-12s %8d %s %s" % (
                    a.get("id"), a.get("type"), int(a.get("bytes") or 0),
                    str(a.get("filename") or ""), str(a.get("producer") or "")))
            print("total=%d" % len(items))
        return 0
    loaded = load_artifact(args.id, root=root)
    if args.command == "verify":
        if args.json:
            print(json.dumps({"ok": loaded.get("ok"), "errors": [loaded.get("err")] if loaded.get("err") else [],
                              "artifact": loaded.get("artifact")}, ensure_ascii=False, indent=2))
        elif loaded.get("ok"):
            print("OK %s %s" % (args.id, loaded.get("artifact", {}).get("sha256")))
        else:
            print("INVALID: %s" % loaded.get("err"), file=sys.stderr)
        return 0 if loaded.get("ok") else 1
    if not loaded.get("ok"):
        print("greska: %s" % loaded.get("err"), file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps({"ok": True, "artifact": loaded.get("artifact"),
                          "size": loaded.get("size")}, ensure_ascii=False, indent=2))
    else:
        try:
            sys.stdout.buffer.write(loaded.get("content") or b"")
        except Exception:
            sys.stdout.write((loaded.get("content") or b"").decode("utf-8", "replace"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
