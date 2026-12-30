"""Safe management of shared GAMA memory topic files.

Topics live as ``<name>.md`` files directly under
``~/.agents/memory/gama`` (or ``GAMA_MEMORY_DIR`` when set).

Pure stdlib. No import of ``gama_harness``, no network, no logging.
Every public function returns a dict and never raises.
"""
from __future__ import annotations

import errno
import os
import re
import tempfile
import time

MAX_TOPIC_BYTES = 256 * 1024
MAX_WRITE_BYTES = 128 * 1024
MAX_TOPICS = 300
MAX_SEARCH_HITS = 20
MAX_EXCERPT = 200

_TOPIC_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.:-]{0,80}$")
_SECRET_RULES = (
    (re.compile(r"sk-[A-Za-z0-9_-]{16,}"), "sk key"),
    (re.compile(r"ghp_[A-Za-z0-9]{20,}"), "github token"),
    (re.compile(r"AKIA[0-9A-Z]{16}"), "aws access key"),
    (
        re.compile(r"(?i)(password|token|api[_-]?key)\s*[:=]\s*\S{6,}"),
        "credential assignment",
    ),
)


def memory_root():
    """Return the directory holding shared GAMA memory topic files."""
    try:
        override = os.environ.get("GAMA_MEMORY_DIR")
        if override:
            return override
        return os.path.join(os.path.expanduser("~"), ".agents", "memory", "gama")
    except Exception:
        try:
            home = os.environ.get("HOME", "")
        except Exception:
            home = ""
        try:
            return os.path.join(home, ".agents", "memory", "gama")
        except Exception:
            return ""


def _safe_topic(name):
    """Validate and normalize a topic name; return base name or None."""
    try:
        if not isinstance(name, str):
            return None
        if not name or "/" in name or "\\" in name or "\x00" in name:
            return None
        if name.endswith(".md"):
            name = name[:-3]
        if not name or name.startswith(".") or ".." in name:
            return None
        if not _TOPIC_RE.fullmatch(name):
            return None
        return name
    except Exception:
        return None


def _has_symlink_component(path):
    """True when any existing component of *path* is a symlink (or on error)."""
    try:
        if not isinstance(path, str) or not path:
            return True
        absolute = os.path.abspath(path)
        drive, tail = os.path.splitdrive(absolute)
        cur = drive + os.sep if drive else os.sep
        for part in tail.split(os.sep):
            if not part:
                continue
            cur = os.path.join(cur, part)
            if os.path.islink(cur):
                return True
        return False
    except Exception:
        return True


def _checked_paths(name):
    """Return (root, path, None) for a safe topic, else (None, None, err)."""
    try:
        base = _safe_topic(name)
        if not base:
            return None, None, "invalid name"
        root = memory_root()
        if not isinstance(root, str) or not root:
            return None, None, "invalid memory root"
        if _has_symlink_component(root):
            return None, None, "symlink refused"
        root_abs = os.path.abspath(root)
        path = os.path.join(root, base + ".md")
        path_abs = os.path.abspath(path)
        if os.path.dirname(path_abs) != root_abs:
            return None, None, "path escape refused"
        if os.path.islink(path):
            return None, None, "symlink refused"
        root_real = os.path.realpath(root)
        path_real = os.path.realpath(path)
        if os.path.dirname(path_real) != root_real:
            return None, None, "path escape refused"
        return root, path, None
    except Exception as exc:
        return None, None, "path check failed: %s" % type(exc).__name__


def _safe_paths(name):
    """Return (root, path) for a safe topic, or None when refused."""
    root, path, err = _checked_paths(name)
    if err:
        return None
    return root, path


def _scan_topic_files(root):
    """Return [(name, path, lstat)] for safe direct *.md files in root."""
    try:
        if not isinstance(root, str) or not root:
            return []
        if _has_symlink_component(root):
            return []
        if not os.path.isdir(root):
            return []
        root_real = os.path.realpath(root)
        entries = os.listdir(root)
    except Exception:
        return []
    out = []
    for entry in entries:
        try:
            if not isinstance(entry, str):
                continue
            if entry.startswith(".") or not entry.endswith(".md"):
                continue
            name = entry[:-3]
            if not name or _safe_topic(name) != name:
                continue
            path = os.path.join(root, entry)
            if os.path.islink(path):
                continue
            st = os.lstat(path)
            if (st.st_mode & 0o170000) != 0o100000:
                continue
            if st.st_size > MAX_TOPIC_BYTES:
                continue
            if os.path.dirname(os.path.realpath(path)) != root_real:
                continue
            out.append((name, path, st))
        except Exception:
            continue
    return out


def _ensure_dir(path):
    """Create *path* with 0o700-ish permissions for newly created dirs."""
    try:
        absolute = os.path.abspath(path)
        missing = []
        cur = absolute
        while cur:
            if os.path.lexists(cur):
                if os.path.islink(cur) or not os.path.isdir(cur):
                    return False
                break
            missing.append(cur)
            parent = os.path.dirname(cur)
            if parent == cur:
                break
            cur = parent
        os.makedirs(absolute, mode=0o700, exist_ok=True)
        for directory in reversed(missing):
            try:
                os.chmod(directory, 0o700)
            except Exception:
                pass
        return True
    except Exception:
        return False


def _atomic_write(path, data):
    """Atomically replace *path* with bytes *data*. Never raises."""
    directory = os.path.dirname(path)
    fd = -1
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(
            prefix="." + os.path.basename(path) + ".",
            suffix=".tmp",
            dir=directory,
        )
        try:
            os.fchmod(fd, 0o600)
        except Exception:
            pass
        with os.fdopen(fd, "wb") as handle:
            fd = -1
            handle.write(data)
            handle.flush()
            try:
                os.fsync(handle.fileno())
            except Exception:
                pass
        try:
            os.chmod(tmp, 0o600)
        except Exception:
            pass
        os.replace(tmp, path)
        try:
            os.chmod(path, 0o600)
        except Exception:
            pass
        return True
    except Exception:
        if fd >= 0:
            try:
                os.close(fd)
            except Exception:
                pass
        if tmp:
            try:
                os.unlink(tmp)
            except Exception:
                pass
        return False


def _atomic_write_at(dir_fd, name, data):
    """Atomically replace name inside dir_fd (O_NOFOLLOW temp+replace, dirfd-relative)."""
    tmp = ".%s.%s.tmp" % (name, os.urandom(6).hex())
    fd = -1
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
                     0o600, dir_fd=dir_fd)
        with os.fdopen(fd, "wb") as handle:
            fd = -1
            handle.write(data)
            handle.flush()
            try:
                os.fsync(handle.fileno())
            except Exception:
                pass
        os.replace(tmp, name, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
        try:
            os.chmod(name, 0o600, dir_fd=dir_fd)
        except Exception:
            pass
        return True
    except Exception:
        if fd >= 0:
            try:
                os.close(fd)
            except Exception:
                pass
        try:
            os.unlink(tmp, dir_fd=dir_fd)
        except Exception:
            pass
        return False


def _secret_error(content):
    try:
        for pattern, label in _SECRET_RULES:
            if pattern.search(content):
                return "secret detected: %s" % label
    except Exception:
        return "secret detected: scan failed"
    return None


def _open_dir_nofollow(path):
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    return os.open(path, flags)


def _read_nofollow(path, max_bytes=MAX_TOPIC_BYTES, dir_fd=None, name=None):
    """O_NOFOLLOW read of a regular file with a byte cap (optional dir_fd). Raises OSError/ValueError."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    if dir_fd is not None:
        fd = os.open(name, flags, dir_fd=dir_fd)
    else:
        fd = os.open(path, flags)
    try:
        st = os.fstat(fd)
        if (st.st_mode & 0o170000) != 0o100000:
            raise OSError("not a regular file")
        if st.st_size > max_bytes:
            raise ValueError("file too large")
        chunks = []
        total = 0
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise ValueError("file too large")
            chunks.append(chunk)
        return b"".join(chunks), st
    finally:
        try:
            os.close(fd)
        except Exception:
            pass


def _secret_error_bytes(data):
    try:
        return _secret_error(bytes(data).decode("utf-8", "replace"))
    except Exception:
        return "secret detected: scan failed"


def list_topics():
    """List safe topic files, newest first (capped to 300)."""
    try:
        root = memory_root()
        if not isinstance(root, str) or not root:
            return {"ok": True, "topics": [], "count": 0}
        files = _scan_topic_files(root)
        files.sort(key=lambda item: (-item[2].st_mtime, item[0].lower()))
        topics = [
            {
                "name": name,
                "file": path,
                "bytes": int(st.st_size),
                "mtime": st.st_mtime,
            }
            for name, path, st in files[:MAX_TOPICS]
        ]
        return {"ok": True, "topics": topics, "count": len(topics)}
    except Exception:
        return {"ok": True, "topics": [], "count": 0}


def get_topic(name):
    """Read one topic file (UTF-8 with replacement, capped at 256 KiB)."""
    try:
        base = _safe_topic(name)
        if not base:
            return {"ok": False, "err": "invalid name"}
        root, path, err = _checked_paths(base)
        if err:
            return {"ok": False, "err": err}
        if os.path.islink(path):
            return {"ok": False, "err": "symlink refused"}
        if not os.path.exists(path):
            return {"ok": False, "err": "not found"}
        try:
            _rfd = _open_dir_nofollow(root)
        except FileNotFoundError:
            return {"ok": False, "err": "not found"}
        except OSError as exc:
            if getattr(exc, "errno", None) == getattr(errno, "ELOOP", 40):
                return {"ok": False, "err": "symlink refused"}
            return {"ok": False, "err": "read failed"}
        try:
            raw, st = _read_nofollow(path, MAX_TOPIC_BYTES, dir_fd=_rfd, name=base + ".md")
        except FileNotFoundError:
            return {"ok": False, "err": "not found"}
        except ValueError:
            return {"ok": False, "err": "file too large"}
        except OSError as exc:
            if getattr(exc, "errno", None) == getattr(errno, "ELOOP", 40):
                return {"ok": False, "err": "symlink refused"}
            return {"ok": False, "err": "read failed"}
        except Exception:
            return {"ok": False, "err": "read failed"}
        finally:
            try:
                os.close(_rfd)
            except Exception:
                pass
        try:
            text = raw.decode("utf-8", "replace")
        except Exception:
            text = ""
        _inj_w = []
        try:
            import gama_prompt_guard as _PGM2
            _inj_w = _PGM2.check(text)
        except Exception:
            _inj_w = []
        return {
            "ok": True,
            "name": base,
            "content": text,
            "bytes": len(raw),
            "mtime": st.st_mtime,
            "injection_warnings": _inj_w,
        }
    except Exception as exc:
        return {"ok": False, "err": "error: %s" % type(exc).__name__}


def save_topic(name, content, mode="replace", backup=True):
    """Create/replace/append a topic atomically, refusing obvious secrets."""
    try:
        base = _safe_topic(name)
        if not base:
            return {"ok": False, "err": "invalid name"}
        if mode not in ("replace", "append"):
            return {"ok": False, "err": "invalid mode"}
        if not isinstance(content, str):
            return {"ok": False, "err": "content must be a string"}

        root, path, err = _checked_paths(base)
        if err:
            return {"ok": False, "err": err}

        secret = _secret_error(content)
        if secret:
            return {"ok": False, "err": secret}

        try:
            content_bytes = content.encode("utf-8")
        except Exception:
            return {"ok": False, "err": "content encode failed"}
        if len(content_bytes) > MAX_WRITE_BYTES:
            return {"ok": False, "err": "content too large"}

        existed = False
        old_bytes = None
        _sfd0 = None
        try:
            if os.path.isdir(root):
                _sfd0 = _open_dir_nofollow(root)
        except Exception:
            _sfd0 = None
        if _sfd0 is not None:
            try:
                _st_old = os.stat(base + ".md", dir_fd=_sfd0, follow_symlinks=False)
                if (_st_old.st_mode & 0o170000) != 0o100000:
                    return {"ok": False, "err": "symlink refused" if (_st_old.st_mode & 0o170000) == 0o120000 else "target is not a regular file"}
                existed = True
                try:
                    old_bytes, _old_st = _read_nofollow(path, MAX_TOPIC_BYTES, dir_fd=_sfd0, name=base + ".md")
                except Exception:
                    if mode == "append":
                        return {"ok": False, "err": "read failed"}
                    old_bytes = None
            except FileNotFoundError:
                existed = False
            except Exception:
                existed = False
            finally:
                try:
                    os.close(_sfd0)
                except Exception:
                    pass
        elif os.path.lexists(path):
            if os.path.islink(path):
                return {"ok": False, "err": "symlink refused"}
            if not os.path.isfile(path):
                return {"ok": False, "err": "target is not a regular file"}
            existed = True
            try:
                old_bytes, _old_st = _read_nofollow(path, MAX_TOPIC_BYTES)
            except Exception:
                if mode == "append":
                    return {"ok": False, "err": "read failed"}
                old_bytes = None

        if mode == "append" and existed:
            old_text = ""
            if old_bytes is not None:
                try:
                    old_text = old_bytes.decode("utf-8", "replace")
                except Exception:
                    old_text = ""
            final_text = old_text + "\n" + content
        else:
            final_text = content
        secret_final = _secret_error(final_text)
        if secret_final:
            return {"ok": False, "err": secret_final}
        try:  # PROMPT_INJECTION_GUARD_V1: memory is injected as context; reject obvious hijack text
            import gama_prompt_guard as _PGM
            _pg_rej = _PGM.reject_reason(final_text)
            if _pg_rej:
                return {"ok": False, "err": _pg_rej}
        except Exception:
            pass
        try:
            final_bytes = final_text.encode("utf-8")
        except Exception:
            return {"ok": False, "err": "content encode failed"}
        if len(final_bytes) > MAX_WRITE_BYTES:
            return {"ok": False, "err": "content too large"}

        if not _ensure_dir(root):
            return {"ok": False, "err": "could not create memory dir"}

        # Re-validate after creating/checking the directory.
        root, path, err = _checked_paths(base)
        if err:
            return {"ok": False, "err": err}
        if os.path.islink(path):
            return {"ok": False, "err": "symlink refused"}

        try:
            _wfd = _open_dir_nofollow(root)
        except Exception:
            return {"ok": False, "err": "could not open memory dir"}
        try:
            if existed and backup and old_bytes is not None and not _secret_error_bytes(old_bytes):
                try:
                    _atomic_write_at(_wfd, base + ".md.bak", old_bytes)
                except Exception:
                    pass
            if not _atomic_write_at(_wfd, base + ".md", final_bytes):
                return {"ok": False, "err": "write failed"}
        finally:
            try:
                os.close(_wfd)
            except Exception:
                pass
        return {
            "ok": True,
            "name": base,
            "path": path,
            "bytes": len(final_bytes),
            "created": not existed,
        }
    except Exception as exc:
        return {"ok": False, "err": "error: %s" % type(exc).__name__}


def _trash_root():
    try:
        root = memory_root()
        if root:
            return os.path.join(os.path.dirname(os.path.abspath(root)), ".trash", "gama")
        return os.path.join(
            os.path.expanduser("~"), ".agents", "memory", ".trash", "gama"
        )
    except Exception:
        try:
            return os.path.join(
                os.environ.get("HOME", ""), ".agents", "memory", ".trash", "gama"
            )
        except Exception:
            return ""


def _copy_then_unlink(src, dst):
    """Fallback move across filesystems. Returns True only if src is gone."""
    in_fd = -1
    out_fd = -1
    try:
        in_fd = os.open(src, os.O_RDONLY)
        out_fd = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        while True:
            chunk = os.read(in_fd, 65536)
            if not chunk:
                break
            view = chunk
            while view:
                written = os.write(out_fd, view)
                if written <= 0:
                    raise OSError("short write")
                view = view[written:]
        try:
            os.fsync(out_fd)
        except Exception:
            pass
        try:
            os.close(in_fd)
        except Exception:
            pass
        in_fd = -1
        try:
            os.close(out_fd)
        except Exception:
            pass
        out_fd = -1
        try:
            os.chmod(dst, 0o600)
        except Exception:
            pass
        try:
            os.unlink(src)
        except Exception:
            try:
                os.unlink(dst)
            except Exception:
                pass
            return False
        return not os.path.lexists(src)
    except Exception:
        for fd in (in_fd, out_fd):
            if fd >= 0:
                try:
                    os.close(fd)
                except Exception:
                    pass
        try:
            if os.path.lexists(dst):
                os.unlink(dst)
        except Exception:
            pass
        return False


def delete_topic(name, confirm=False):
    """Move a topic file into the shared trash directory (never hard-delete)."""
    try:
        if confirm is not True:
            return {"ok": False, "err": "confirm required"}
        base = _safe_topic(name)
        if not base:
            return {"ok": False, "err": "invalid name"}
        root, path, err = _checked_paths(base)
        if err:
            return {"ok": False, "err": err}
        if os.path.islink(path):
            return {"ok": False, "err": "symlink refused"}
        if not os.path.lexists(path):
            return {"ok": False, "err": "not found"}
        try:
            st = os.lstat(path)
        except Exception:
            return {"ok": False, "err": "not found"}
        if (st.st_mode & 0o170000) != 0o100000:
            return {"ok": False, "err": "target is not a regular file"}
        if os.path.dirname(os.path.realpath(path)) != os.path.realpath(root):
            return {"ok": False, "err": "path escape refused"}

        trash_dir = _trash_root()
        if not trash_dir or _has_symlink_component(trash_dir):
            return {"ok": False, "err": "symlink refused"}
        if not _ensure_dir(trash_dir):
            return {"ok": False, "err": "could not create trash dir"}
        if _has_symlink_component(trash_dir):
            return {"ok": False, "err": "symlink refused"}

        timestamp = int(time.time())
        trash_path = os.path.join(trash_dir, "%s-%d.md" % (base, timestamp))
        counter = 1
        while os.path.lexists(trash_path) and counter <= 1000:
            trash_path = os.path.join(
                trash_dir, "%s-%d-%d.md" % (base, timestamp, counter)
            )
            counter += 1
        if os.path.lexists(trash_path):
            return {"ok": False, "err": "trash target exists"}
        if os.path.islink(trash_path):
            return {"ok": False, "err": "symlink refused"}
        trash_abs = os.path.abspath(trash_dir)
        trash_path_abs = os.path.abspath(trash_path)
        if os.path.dirname(trash_path_abs) != trash_abs:
            return {"ok": False, "err": "path escape refused"}
        if os.path.dirname(os.path.realpath(trash_path)) != os.path.realpath(trash_dir):
            return {"ok": False, "err": "path escape refused"}

        moved = False
        try:
            os.replace(path, trash_path)
            moved = True
        except Exception:
            try:
                moved = _copy_then_unlink(path, trash_path)
            except Exception:
                moved = False
        if not moved:
            return {"ok": False, "err": "move failed"}
        if os.path.lexists(path):
            return {"ok": False, "err": "source still exists"}
        return {"ok": True, "name": base, "trashed_to": trash_path}
    except Exception as exc:
        return {"ok": False, "err": "error: %s" % type(exc).__name__}


def _make_excerpt(line, needle):
    try:
        clean = line.strip()
        if len(clean) <= MAX_EXCERPT:
            return clean
        pos = clean.lower().find(needle)
        if pos < 0:
            return clean[:MAX_EXCERPT]
        room = MAX_EXCERPT - len(needle)
        start = max(0, pos - max(0, room) // 2)
        if start + MAX_EXCERPT > len(clean):
            start = max(0, len(clean) - MAX_EXCERPT)
        return clean[start : start + MAX_EXCERPT]
    except Exception:
        try:
            return str(line)[:MAX_EXCERPT]
        except Exception:
            return ""


def search_topics(query, limit=20):
    """Case-insensitive substring search over topic names and content lines."""
    _sfd_s = None
    try:
        if not isinstance(query, str) or not query.strip():
            return {"ok": True, "hits": [], "count": 0}
        try:
            max_hits = int(limit)
        except Exception:
            max_hits = MAX_SEARCH_HITS
        if max_hits <= 0:
            return {"ok": True, "hits": [], "count": 0}
        if max_hits > MAX_SEARCH_HITS:
            max_hits = MAX_SEARCH_HITS
        root = memory_root()
        if not isinstance(root, str) or not root:
            return {"ok": True, "hits": [], "count": 0}
        files = _scan_topic_files(root)
        files.sort(key=lambda item: item[0].lower())
        try:
            _sfd_s = _open_dir_nofollow(root)
        except Exception:
            return {"ok": True, "hits": [], "count": 0}
        needle = query.lower()
        hits = []
        for name, path, _st in files:
            if len(hits) >= max_hits:
                break
            try:
                raw, _sst = _read_nofollow(path, MAX_TOPIC_BYTES, dir_fd=_sfd_s, name=name + ".md")
            except Exception:
                continue
            if len(raw) > MAX_TOPIC_BYTES:
                continue
            try:
                text = raw.decode("utf-8", "replace")
            except Exception:
                continue
            if needle in name.lower():
                hits.append({"name": name, "line": 0, "excerpt": name[:MAX_EXCERPT]})
                if len(hits) >= max_hits:
                    break
            for lineno, line in enumerate(text.splitlines(), 1):
                if needle in line.lower():
                    hits.append({"name": name, "line": lineno,
                                 "excerpt": _make_excerpt(line, needle)})
                    if len(hits) >= max_hits:
                        break
        return {"ok": True, "hits": hits, "count": len(hits)}
    except Exception:
        return {"ok": True, "hits": [], "count": 0}
    finally:
        if _sfd_s is not None:
            try:
                os.close(_sfd_s)
            except Exception:
                pass
