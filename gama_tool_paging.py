#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_tool_paging.py — TOOL_PAGING_V1: content-addressed storage for large tool outputs.

Idea: the model doesn't need the entire output (e.g. 500 lines of SQL) — it needs a reference,
hash and preview. The full output goes into CAS (SHA-256 addressed), and the model gets
`{_ref, _sha256, _bytes, _preview, _hint}` and can request a portion via `read_range`.

Why it's safe: the SHA-256 address guarantees integrity; `read_range` returns the exact
slice; no data loss. The model can always get the rest.

Env:
  GAMA_PAGING        1/0 (default 1)
  GAMA_PAGING_MIN    threshold in bytes (default 16000)
  GAMA_PAGING_DIR    folder for CAS (default ~/.gamacode/_cas)
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from typing import Any, Dict, Optional, Tuple

MIN_BYTES = int(os.environ.get("GAMA_PAGING_MIN", "4000"))
CAS_DIR = os.path.expanduser(os.environ.get("GAMA_PAGING_DIR", "~/.gamacode/_cas"))
_LOCK = threading.Lock()
_STATS = {"stored": 0, "bytes_in": 0, "bytes_out": 0, "reads": 0}


def enabled() -> bool:
    return os.environ.get("GAMA_PAGING", "1").strip().lower() not in ("0", "false", "off", "no")


def _ensure_dir() -> bool:
    try:
        os.makedirs(CAS_DIR, exist_ok=True)
        return True
    except Exception:
        return False


def _blob(obj: Any) -> bytes:
    if isinstance(obj, (dict, list)):
        return json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
    if isinstance(obj, bytes):
        return obj
    return str(obj).encode("utf-8")


def _parse(blob: bytes, as_json: bool) -> Any:
    if as_json:
        try:
            return json.loads(blob.decode("utf-8"))
        except Exception:
            return blob.decode("utf-8", "replace")
    try:
        return blob.decode("utf-8")
    except Exception:
        return blob


def store(obj: Any) -> Optional[Dict[str, Any]]:
    """Save the object to CAS; return {ref, sha256, bytes, preview} or None."""
    try:
        blob = _blob(obj)
        sha = hashlib.sha256(blob).hexdigest()
        if not _ensure_dir():
            return None
        path = os.path.join(CAS_DIR, sha[:2], sha[2:])
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if not os.path.exists(path):
            with _LOCK:
                tmp = path + ".tmp"
                with open(tmp, "wb") as f:
                    f.write(blob)
                os.replace(tmp, path)
        prev = blob[:1200].decode("utf-8", "replace")
        return {"ref": sha, "sha256": sha, "bytes": len(blob),
                "preview": prev, "created_at": int(time.time())}
    except Exception:
        return None


def read_range(ref: str, offset: int = 0, limit: int = 4000) -> Dict[str, Any]:
    """Return a slice from CAS by ref (sha256)."""
    try:
        ref = str(ref or "").strip()
        if len(ref) < 8 or not all(c in "0123456789abcdef" for c in ref.lower()):
            return {"ok": False, "err": "neispravan ref"}
        ref = ref.lower()
        path = os.path.join(CAS_DIR, ref[:2], ref[2:])
        if not os.path.exists(path):
            return {"ok": False, "err": "ref ne postoji"}
        with open(path, "rb") as f:
            data = f.read()
        # integritet
        if hashlib.sha256(data).hexdigest() != ref:
            return {"ok": False, "err": "hash mismatch (korupcija)"}
        off = max(0, int(offset or 0))
        lim = max(1, min(20000, int(limit or 4000)))
        chunk = data[off:off + lim]
        with _LOCK:
            _STATS["reads"] += 1
        return {"ok": True, "ref": ref, "total_bytes": len(data),
                "offset": off, "limit": lim, "returned": len(chunk),
                "more": off + len(chunk) < len(data),
                "text": chunk.decode("utf-8", "replace")}
    except Exception as e:
        return {"ok": False, "err": str(e)[:200]}


def page_result(res: Any) -> Tuple[Any, Dict[str, Any]]:
    """If the output is large: save to CAS, return preview + ref. Otherwise return as is."""
    try:
        if not enabled():
            return res, {"strategy": "off"}
        blob = _blob(res)
        if len(blob) <= MIN_BYTES:
            return res, {"strategy": "small", "bytes": len(blob)}
        meta = store(res)
        if not meta:
            return res, {"strategy": "store_failed"}
        preview = meta["preview"]
        _orig_ok = True
        _orig_rc = None
        _orig_err = ""
        if isinstance(res, dict):
            _orig_ok = bool(res.get("ok", True))
            _orig_rc = res.get("rc")
            _orig_err = str(res.get("err") or res.get("error") or "")[:400]
        page = {
            "ok": _orig_ok,
            "rc": _orig_rc,
            "err": _orig_err,
            "_paged": True,
            "_ref": meta["ref"],
            "_sha256": meta["sha256"],
            "_bytes": meta["bytes"],
            "_preview": preview,
            "_hint": ("Pun izlaz je u CAS-u. Za ostatak pozovi read_range(ref=%s, offset=1200, limit=4000)."
                      % meta["ref"]),
        }
        with _LOCK:
            _STATS["stored"] += 1
            _STATS["bytes_in"] += len(blob)
            _STATS["bytes_out"] += len(json.dumps(page, ensure_ascii=False))
        saved = len(blob) - len(json.dumps(page, ensure_ascii=False))
        return page, {"strategy": "paged", "bytes_before": len(blob),
                      "bytes_after": len(json.dumps(page, ensure_ascii=False)),
                      "saved_bytes": max(0, saved), "tokens_saved_est": max(0, saved) // 4,
                      "ref": meta["ref"]}
    except Exception:
        return res, {"strategy": "error"}


def stats() -> Dict[str, Any]:
    with _LOCK:
        return dict(_STATS)


if __name__ == "__main__":
    big = {"rows": [{"id": i, "naziv": "Artikal %d" % i} for i in range(800)]}
    pg, meta = page_result(big)
    print("meta:", meta["strategy"], meta.get("saved_bytes"), "B ustupljeno")
    print("ref:", pg.get("_ref"))
    r = read_range(pg["_ref"], 0, 200)
    print("read_range:", r.get("ok"), r.get("returned"), "B, more:", r.get("more"))

# ---------------------------------------------------------------------------
# zamijeni referencom. Anthropic: -84% tokena na 100 turnova.
# ---------------------------------------------------------------------------
def dedup_messages(messages, min_bytes=200):
    """Replace duplicate tool messages with [DEDUP ref: <sha8>]. Returns (msgs, stats)."""
    try:
        if str(os.environ.get("GAMA_DEDUP", "1")).strip().lower() in ("0", "false", "off", "no"):
            return messages, {"dedup": 0}
        seen = {}
        out = []
        saved = 0
        n = 0
        for m in (messages or []):
            if not isinstance(m, dict):
                out.append(m)
                continue
            role = str(m.get("role") or "")
            content = m.get("content")
            if role not in ("tool", "function") or not isinstance(content, str) or len(content) < min_bytes:
                out.append(m)
                continue
            h = hashlib.sha256(content.encode("utf-8", "replace")).hexdigest()[:16]
            if h in seen:
                ref = "[DEDUP ref:%s] isti rezultat vec poslan ranije (%.1f KB)" % (h[:8], len(content) / 1024.0)
                nm = dict(m)
                nm["content"] = ref
                out.append(nm)
                saved += len(content) - len(ref)
                n += 1
            else:
                seen[h] = len(out)
                out.append(m)
        return out, {"dedup": n, "saved_bytes": max(0, saved), "tokens_saved_est": max(0, saved) // 4}
    except Exception:
        return messages, {"dedup": 0}
