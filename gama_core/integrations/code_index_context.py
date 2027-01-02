"""Batch 194: bounded read-only lexical code-index prompt snippets (tail system message)."""
from __future__ import annotations

import os
import re

MARKER = "KOD INDEKS (gama_codeindex"


def _env_on(name, default=True):
    raw = os.environ.get(name)
    if raw is None or str(raw).strip() == "":
        return default
    return str(raw).strip().lower() not in ("0", "false", "off", "no")


def _env_int(name, default, lo, hi):
    try:
        v = int(os.environ.get(name, str(default)) or default)
    except Exception:
        v = default
    return max(lo, min(hi, v))


def _clamp_float(value, lo, hi):
    try:
        v = float(value)
    except Exception:
        v = lo
    return max(lo, min(hi, v))


def _db_path_for(db_path=None, proj=None):
    if db_path:
        return str(db_path)
    _per_repo = bool(str(os.environ.get("GAMA_CODEINDEX_DIR") or "").strip()
                     or str(os.environ.get("GAMA_CODEINDEX_PER_REPO") or "").strip().lower()
                     in ("1", "true", "yes", "on"))
    if not _per_repo:
        env = os.environ.get("GAMA_CODEINDEX_DB")
        if env and str(env).strip():
            return str(env).strip()
    try:
        import gama_codeindex as _ci
        _res = getattr(_ci, "resolve_db_path", None)
        if callable(_res):
            out = str(_res(proj, None) or "")
            if out:
                return out
        return str(getattr(_ci, "DB_PATH", "") or "")
    except Exception:
        return ""


def _normalize_snippet(text, limit=280):
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    return s[:limit]


def build_code_index_context(proj, query, db_path=None, k=None, max_chars=None,
                             existing_text=""):
    """Return a bounded lexical snippet block from an EXISTING index, or ''."""
    try:
        if not _env_on("GAMA_CODEINDEX_CTX", True):
            return ""
        if not isinstance(proj, str) or not proj.strip():
            return ""
        root_abs = os.path.abspath(os.path.expanduser(proj))
        if not os.path.isdir(root_abs):
            return ""
        root_real = os.path.realpath(root_abs)
        try:
            home_real = os.path.realpath(os.path.expanduser("~"))
        except Exception:
            home_real = ""
        if root_real == os.path.abspath(os.sep) or (home_real and root_real == home_real):
            return ""
        q = str(query or "").strip()
        if not q or not re.search(r"\w{3,}", q, re.UNICODE):
            return ""
        qcap = _env_int("GAMA_CODEINDEX_CTX_QUERY_CHARS", 800, 100, 2000)
        q = q[:qcap]
        kk = _env_int("GAMA_CODEINDEX_CTX_K", 5, 1, 8) if k is None else max(1, min(8, int(k)))
        cap = _env_int("GAMA_CODEINDEX_CTX_CHARS", 1200, 200, 2000)
        if max_chars is not None:
            cap = max(200, min(2000, int(max_chars)))
        scan = _env_int("GAMA_CODEINDEX_CTX_SCAN", 3000, 100, 10000)
        timeout_ms = _env_int("GAMA_CODEINDEX_CTX_TIMEOUT_MS", 150, 50, 1000)
        db = _db_path_for(db_path, proj=root_abs)
        if not db or not os.path.isfile(db) or os.path.islink(db):
            return ""
        try:
            if os.path.getsize(db) < 16:
                return ""
        except OSError:
            return ""
        try:
            import gama_codeindex as _ci
            if not _ci._looks_like_sqlite(db):
                return ""
            raw_k = min(24, max(kk * 3, 12))
            hits = _ci.search(root_abs, q, k=raw_k, db_path=db,
                              lexical_only=True, read_only=True,
                              max_rows=scan, deadline_ms=timeout_ms)
        except Exception:
            return ""
        if not isinstance(hits, list) or not hits:
            return ""
        existing = str(existing_text or "")
        existing_lines = set()
        for mpath, mline in re.findall(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+):(\d+)", existing):
            existing_lines.add((mpath.replace("\\", "/"), int(mline)))
        seen_keys = set()
        seen_snips = set()
        per_file = {}
        lines = []
        header = "KOD INDEKS (gama_codeindex, leksicki, moze biti zastario; provjeri fs_read prije izmjene):"
        used = len(header)
        for h in hits:
            if not isinstance(h, dict):
                continue
            f = str(h.get("file") or "")
            if not f:
                continue
            try:
                if not os.path.realpath(f).startswith(root_real + os.sep):
                    continue
            except Exception:
                continue
            try:
                ln = int(h.get("line") or 0)
            except Exception:
                ln = 0
            key = (os.path.realpath(f), ln)
            if key in seen_keys:
                continue
            rel = os.path.relpath(f, root_abs).replace(os.sep, "/")
            snip = _normalize_snippet(h.get("snippet"))
            if not snip:
                continue
            norm = re.sub(r"\s+", " ", snip).strip().lower()
            if not norm or norm in seen_snips:
                continue
            if (rel, ln) in existing_lines or (f, ln) in existing_lines \
                    or (os.path.basename(rel), ln) in existing_lines:
                continue
            if per_file.get(rel, 0) >= 2:
                continue
            sym = str(h.get("symbol") or "").strip()[:60]
            line = "- %s:%d%s: %s" % (rel, ln, (" [%s]" % sym) if sym else "", snip)
            if used + 1 + len(line) > cap:
                break
            seen_keys.add(key)
            seen_snips.add(norm)
            per_file[rel] = per_file.get(rel, 0) + 1
            lines.append(line)
            used += 1 + len(line)
            if len(lines) >= kk:
                break
        if not lines:
            return ""
        block = header + "\n" + "\n".join(lines)
        return block[:cap]
    except Exception:
        return ""


def inject_code_index_context(messages, proj, query, db_path=None, k=None,
                              max_chars=None):
    """Append one tail marker block to messages; returns (messages, meta)."""
    meta = {"injected": False, "chars": 0, "reason": ""}
    try:
        if not isinstance(messages, list):
            meta["reason"] = "no_messages"
            return messages, meta
        if not _env_on("GAMA_CODEINDEX_CTX", True):
            meta["reason"] = "disabled"
            return messages, meta
        for m in messages:
            if isinstance(m, dict) and MARKER in str(m.get("content") or ""):
                meta["reason"] = "already_present"
                return messages, meta
        existing = "\n".join(str(m.get("content") or "") for m in messages
                             if isinstance(m, dict))
        block = build_code_index_context(proj, query, db_path=db_path, k=k,
                                         max_chars=max_chars, existing_text=existing)
        if not block:
            meta["reason"] = "no_hits"
            return messages, meta
        out = list(messages)
        out.append({"role": "system", "content": block})
        meta.update({"injected": True, "chars": len(block), "reason": "ok"})
        return out, meta
    except Exception as e:
        meta["reason"] = type(e).__name__
        return messages, meta
