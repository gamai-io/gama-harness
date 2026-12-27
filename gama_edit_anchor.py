# -*- coding: utf-8 -*-
"""Hash-anchored edit guard (hashline-style). Stdlib only.

Svaka linija ima stabilan 16-hex sha256 hash (bez \\r\\n; leading whitespace
je znacajan). Edit se primjenjuje samo ako hash na anchoru odgovara; inace
fail-closed (hash_mismatch / ambiguous / invalid). Ulaz se nikad ne mutira.
"""
import hashlib
import os
import tempfile

__all__ = ["hash_line", "line_anchors", "verify_anchor", "resolve_lines",
           "apply_anchored_patch", "write_anchored"]


def hash_line(line):
    s = str(line).rstrip("\r\n")
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def _split(text):
    """-> (segments, trailing_newline). Segments zadrzavaju eventualni \\r."""
    parts = text.split("\n")
    trailing = False
    if parts and parts[-1] == "":
        parts.pop()
        trailing = True
    return parts, trailing


def line_anchors(text):
    parts, _ = _split(text)
    return [{"line": i + 1, "hash": hash_line(p)} for i, p in enumerate(parts)]


def verify_anchor(text, line, expected_hash):
    parts, _ = _split(text)
    if not isinstance(line, int) or isinstance(line, bool) or not 1 <= line <= len(parts):
        return False
    return hash_line(parts[line - 1]) == expected_hash


def _resolve_one(parts, hashes, anchor, context):
    """-> (line1based|None, code)."""
    if isinstance(anchor, bool):
        return None, "invalid"
    if isinstance(anchor, int):
        if 1 <= anchor <= len(parts):
            return anchor, "ok"
        return None, "invalid"
    if not isinstance(anchor, dict):
        return None, "invalid"
    h = anchor.get("hash")
    hint = anchor.get("line")
    if not isinstance(h, str) or not h:
        return None, "invalid"
    if hint is not None and (not isinstance(hint, int) or isinstance(hint, bool)):
        return None, "invalid"
    cands = [i + 1 for i, x in enumerate(hashes) if x == h]
    if not cands:
        return None, "hash_mismatch"
    if len(cands) == 1:
        return cands[0], "ok"
    if hint is not None and context > 0:
        cands = [c for c in cands if abs(c - hint) <= context]
        if not cands:
            return None, "hash_mismatch"
        if len(cands) == 1:
            return cands[0], "ok"
    return None, "ambiguous"


def resolve_lines(text, anchors, context=0):
    """anchors: [{line, hash}] ili [int]. -> {ok, lines:[{line,hash,text}], err, code}."""
    parts, _ = _split(text)
    hashes = [hash_line(p) for p in parts]
    out = []
    for a in anchors or []:
        n, code = _resolve_one(parts, hashes, a, max(0, int(context or 0)))
        if n is None:
            return {"ok": False, "lines": [], "code": code,
                    "err": "cannot resolve anchor %r: %s" % (a, code)}
        out.append({"line": n, "hash": hashes[n - 1], "text": parts[n - 1].rstrip("\r")})
    return {"ok": True, "lines": out, "code": "ok", "err": ""}


def _fail(text, code, err):
    return {"ok": False, "text": text, "applied": 0, "removed": 0, "err": err, "code": code}


def apply_anchored_patch(text, ops, dry_run=False):
    if not isinstance(text, str) or not isinstance(ops, (list, tuple)):
        return _fail(text, "invalid", "text must be str and ops a list")
    parts, trailing = _split(text)
    hashes = [hash_line(p) for p in parts]
    plan = []  # (start_idx, end_idx_inclusive, replacement_lines|None)
    for op in ops:
        if not isinstance(op, dict):
            return _fail(text, "invalid", "op must be dict")
        if "start" in op or "end" in op:
            sa = {"line": op.get("start"), "hash": op.get("start_hash")}
            ea = {"line": op.get("end"), "hash": op.get("end_hash")}
            rep = op.get("replacement")
        elif "line" in op:
            sa = ea = {"line": op.get("line"), "hash": op.get("hash")}
            rep = op.get("replace_with")
        else:
            return _fail(text, "invalid", "op needs line or start/end")
        if rep is not None and not isinstance(rep, str):
            return _fail(text, "invalid", "replacement must be str or None")
        s, c = _resolve_one(parts, hashes, sa, 0)
        if s is None:
            return _fail(text, c, "start anchor: %s" % c)
        e, c = _resolve_one(parts, hashes, ea, 0)
        if e is None:
            return _fail(text, c, "end anchor: %s" % c)
        if e < s:
            return _fail(text, "invalid", "end before start")
        if rep is None:
            new = None
        else:
            body = rep[:-1] if rep.endswith("\n") else rep
            new = [x.rstrip("\r") for x in body.split("\n")]
        plan.append((s - 1, e - 1, new))
    plan.sort(key=lambda p: p[0])
    for a, b in zip(plan, plan[1:]):
        if b[0] <= a[1]:
            return _fail(text, "invalid", "overlapping ops")
    res = list(parts)
    removed = 0
    for s, e, new in sorted(plan, key=lambda p: -p[0]):
        crlf = parts[e].endswith("\r")
        repl = [] if new is None else [x + ("\r" if crlf else "") for x in new]
        removed += (e - s + 1)
        res[s:e + 1] = repl
    out = "\n".join(res) + ("\n" if trailing and res else "")
    return {"ok": True, "text": out, "applied": len(plan), "removed": removed,
            "err": "", "code": "ok", "dry_run": bool(dry_run)}


def write_anchored(path, ops, dry_run=False):
    try:
        with open(path, "rb") as f:
            text = f.read().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return _fail("", "invalid", "read failed: %s" % exc)
    res = apply_anchored_patch(text, ops, dry_run=dry_run)
    res["wrote"] = False
    if not res["ok"] or dry_run:
        return res
    try:
        mode = os.stat(path).st_mode & 0o777
    except OSError:
        mode = 0o644
    d = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".anchor-", dir=d)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(res["text"].encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
        res["wrote"] = True
    except OSError as exc:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        return _fail(text, "invalid", "write failed: %s" % exc)
    return res
