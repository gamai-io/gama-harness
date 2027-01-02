"""Batch 194: bounded best-effort GC for compact archive JSONL files."""
import hashlib
import os
import stat
import threading
import time

_GC_LOCK = threading.Lock()
_LAST_GC = {}


def _env_num(name, default, cast=float):
    raw = os.environ.get(name)
    if raw is None or str(raw).strip() == "":
        return default
    try:
        return cast(raw)
    except Exception:
        return default


def _within(path, root_real):
    try:
        rp = os.path.realpath(path)
        return rp == root_real or rp.startswith(root_real + os.sep)
    except Exception:
        return False


def gc_compact_archives(root, ttl_s=None, max_files=None, max_bytes=None,
                        protect_hashes=None, now=None, min_age_s=None):
    """Delete archived JSONL files by TTL/count/bytes with safety guards; never raises."""
    out = {"ok": True, "removed": 0, "freed_bytes": 0, "kept": 0, "errors": []}
    try:
        if not isinstance(root, str) or not root.strip():
            return out
        root_abs = os.path.abspath(root)
        if os.path.islink(root_abs) or not os.path.isdir(root_abs):
            return out
        root_real = os.path.realpath(root_abs)
        if ttl_s is None:
            ttl_s = _env_num("GAMA_COMPACT_ARCHIVE_TTL_S", 30.0 * 86400.0)
        if max_files is None:
            max_files = _env_num("GAMA_COMPACT_ARCHIVE_MAX_FILES", 500, int)
        if max_bytes is None:
            max_bytes = _env_num("GAMA_COMPACT_ARCHIVE_MAX_BYTES", 64 * 1024 * 1024, int)
        if min_age_s is None:
            min_age_s = _env_num("GAMA_COMPACT_ARCHIVE_MIN_AGE_S", 60.0)
        try:
            ttl_s = float(ttl_s or 0.0)
            max_files = int(max_files or 0)
            max_bytes = int(max_bytes or 0)
            min_age_s = max(0.0, float(min_age_s or 0.0))
        except Exception:
            ttl_s, max_files, max_bytes, min_age_s = 30.0 * 86400.0, 500, 64 * 1024 * 1024, 60.0
        now = time.time() if now is None else float(now)
        protect = {str(x) for x in (protect_hashes or ())}
        files = []
        try:
            entries = list(os.scandir(root_abs))
        except Exception as e:
            out["errors"].append("%s: %s" % (type(e).__name__, str(e)[:120]))
            return out
        for ent in entries:
            try:
                name = str(ent.name)
                if not name.endswith(".jsonl"):
                    continue
                p = os.path.join(root_abs, name)
                if os.path.islink(p) or not ent.is_file(follow_symlinks=False):
                    continue
                if not _within(p, root_real):
                    continue
                stem = name[:-6]
                st = os.stat(p, follow_symlinks=False)
                if not stat.S_ISREG(st.st_mode):
                    continue
                files.append({"path": p, "name": name, "mtime": float(st.st_mtime),
                              "size": int(st.st_size), "stem": stem,
                              "protected": stem in protect})
            except Exception:
                continue
        # never delete freshly-written files (race with compact_archive_add)
        def _eligible(f):
            return (not f.get("protected")) and (now - f["mtime"]) >= min_age_s

        removed = set()
        freed = 0

        def _rm(f):
            nonlocal freed
            if f["path"] in removed:
                return False
            try:
                os.unlink(f["path"])
                removed.add(f["path"])
                freed += f["size"]
                return True
            except FileNotFoundError:
                removed.add(f["path"])
                return False
            except Exception as e:
                out["errors"].append("%s: %s" % (type(e).__name__, str(e)[:120]))
                return False

        if ttl_s > 0:
            for f in sorted(files, key=lambda x: (x["mtime"], x["name"])):
                if not _eligible(f):
                    continue
                if (now - f["mtime"]) > ttl_s:
                    _rm(f)
        remaining = [f for f in files if f["path"] not in removed]
        if max_files > 0 and len(remaining) > max_files:
            # newest first kept; delete oldest removable until within count
            for f in sorted(remaining, key=lambda x: (x["mtime"], x["name"])):
                if len(remaining) <= max_files:
                    break
                if not _eligible(f):
                    continue
                if _rm(f):
                    remaining = [x for x in remaining if x["path"] not in removed]
        if max_bytes > 0:
            total = sum(f["size"] for f in remaining)
            if total > max_bytes:
                newest_path = max(remaining, key=lambda x: (x["mtime"], x["name"]))["path"] if remaining else None
                for f in sorted(remaining, key=lambda x: (x["mtime"], x["name"])):
                    if total <= max_bytes or len(remaining) <= 1:
                        break
                    if f["path"] == newest_path or not _eligible(f):
                        continue
                    if _rm(f):
                        removed.add(f["path"])
                        total -= f["size"]
                        remaining = [x for x in remaining if x["path"] not in removed]
        out["removed"] = len(removed)
        out["freed_bytes"] = freed
        out["kept"] = len([f for f in files if f["path"] not in removed])
        return out
    except Exception as e:
        out["ok"] = True
        out["errors"].append("%s: %s" % (type(e).__name__, str(e)[:120]))
        return out


def gc_maybe_throttled(root, protect_hashes=None, interval_s=None):
    """Throttled GC wrapper used from prune; never raises."""
    try:
        if interval_s is None:
            interval_s = _env_num("GAMA_COMPACT_ARCHIVE_GC_INTERVAL_S", 600.0)
        try:
            interval_s = float(interval_s or 0.0)
        except Exception:
            interval_s = 600.0
        key = os.path.abspath(str(root))
        now = time.monotonic()
        with _GC_LOCK:
            last = _LAST_GC.get(key)
            if interval_s > 0 and last is not None and (now - last) < interval_s:
                return {"ok": True, "skipped": True, "reason": "throttled", "removed": 0}
            _LAST_GC[key] = now
        return gc_compact_archives(root, protect_hashes=protect_hashes)
    except Exception:
        return {"ok": True, "removed": 0, "errors": []}


def protect_hashes_for_sids(sids):
    out = set()
    try:
        for s in sids or ():
            out.add(hashlib.sha256(("cx|" + str(s)).encode("utf-8", "replace")).hexdigest()[:24])
    except Exception:
        pass
    return out
