"""Local append-only anchor log for GAMA journal runs (v1).

The anchor log is a small JSONL file that records the SHA-256 "head" of a
journal run at a point in time. It is deliberately separate from
``gama_journal.py`` and never writes to the journal database.

``compute_head(run_id)`` reads the run's steps through
``gama_journal.steps()`` (so HMAC signatures are verified when
``GAMA_JOURNAL_KEY`` is set) and hashes a canonical JSON document containing
the run id and every step's id, seq, input hash, output, error, ok flag, ms,
receipt id, code version and signature. The result is deterministic for an
unchanged journal.

``anchor(run_id)`` appends a record only when the head differs from the latest
anchor of that run. ``verify(run_id)`` recomputes the head, compares it with the
latest anchor and walks that run's anchor chain. Each record contains
``{ts, run_id, head, prev_head, seq}`` where ``seq`` is the per-run anchor
sequence (1, 2, ...) and ``prev_head`` is the previous anchor head for the same
run (``None`` for the first one).

Security boundary (important):

* This is a *local* anchor. It is **not** external notarization and does not
  prove anything to a third party.
* Whoever controls the HMAC key can re-sign edited journal rows and recompute
  the head, so a key holder can forge a consistent history.
* Whoever owns the anchor log can rewrite it (or delete its tail), so the log
  detects accidental or local tampering only.
* It cannot detect an attacker who edits both the journal and the anchor log,
  or who truncates the newest anchors before verification.
* HMAC and hashes provide integrity, not confidentiality: outputs remain
  plaintext in the journal and only the head is stored in the anchor log.

This module is standalone and does not change the live harness.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import sys
import time

import gama_journal as J

LOG_ENV = "GAMA_ANCHOR_LOG"
LOG_PATH = "/opt/gama-harness/journal_anchor.log"
LOG_MODE = 0o600
STEP_FIELDS = ("step_id", "seq", "input_hash", "output", "error", "ok", "ms",
               "receipt_id", "code_version", "sig")


class AnchorError(Exception):
    """Base error for anchor operations."""


class AnchorLogError(AnchorError):
    """The anchor log is unreadable, malformed or its chain is broken."""


class UnknownRun(AnchorError):
    """The requested run is not present in the journal."""


def log_path() -> str:
    """Anchor log path; ``GAMA_ANCHOR_LOG`` overrides the module default."""
    return os.environ.get(LOG_ENV) or LOG_PATH


def _canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), default=str)


def _sha256(obj) -> str:
    return hashlib.sha256(_canon(obj).encode("utf-8")).hexdigest()


def _norm_step(row: dict) -> dict:
    ms = row.get("ms")
    return {
        "step_id": row.get("step_id"),
        "seq": row.get("seq"),
        "input_hash": row.get("input_hash"),
        "output": row.get("output"),
        "error": row.get("error"),
        "ok": bool(row.get("ok")),
        "ms": float(ms) if ms is not None else None,
        "receipt_id": row.get("receipt_id"),
        "code_version": row.get("code_version"),
        "sig": row.get("sig"),
    }


def compute_head(run_id: str) -> str:
    """Return the canonical SHA-256 head of ``run_id``.

    ``gama_journal.steps()`` verifies every completed row when
    ``GAMA_JOURNAL_KEY`` is set and raises ``JournalIntegrityError`` on a
    missing or mismatching signature; that error is allowed to propagate so an
    anchor is never computed over an unverified journal.

    Steps are ordered by ``(seq, step_id)`` so the digest stays deterministic
    even if two rows accidentally share a sequence number. Raises
    :class:`UnknownRun` when the run does not exist.
    """
    if not run_id:
        raise AnchorError("run_id is required")
    run_id = str(run_id)
    if J.get_run(run_id) is None:
        raise UnknownRun("unknown run %s" % run_id)
    rows = J.steps(run_id)
    steps = sorted((_norm_step(row) for row in rows),
                   key=lambda row: (row["seq"], row["step_id"]))
    return _sha256({"run_id": run_id, "steps": steps})


def _read_fd(fd: int) -> list[dict]:
    size = os.fstat(fd).st_size
    if size <= 0:
        return []
    raw = os.pread(fd, size, 0)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise AnchorLogError("anchor log is not valid UTF-8: %s" % exc)
    records = []
    for lineno, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except ValueError as exc:
            raise AnchorLogError(
                "corrupt anchor log line %d: %s" % (lineno, exc))
        if not isinstance(record, dict):
            raise AnchorLogError(
                "corrupt anchor log line %d: expected a JSON object" % lineno)
        records.append(record)
    return records


def _read_records() -> list[dict]:
    """Read all records under a shared lock; a missing file means no records."""
    path = log_path()
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_CLOEXEC", 0))
    except FileNotFoundError:
        return []
    try:
        fcntl.flock(fd, fcntl.LOCK_SH)
        try:
            return _read_fd(fd)
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def _check_run_chain(anchors: list[dict], run_id: str) -> None:
    """Validate one run's anchor chain (seq 1..N, head/prev_head links)."""
    previous = None
    for position, record in enumerate(anchors, 1):
        seq = record.get("seq")
        if seq != position:
            raise AnchorLogError(
                "anchor chain broken for run %s: expected seq %d, found %r"
                % (run_id, position, seq))
        prev_head = record.get("prev_head")
        if position == 1:
            if prev_head is not None:
                raise AnchorLogError(
                    "anchor chain broken for run %s: first seq 1 has "
                    "prev_head %r instead of null" % (run_id, prev_head))
        elif prev_head != previous:
            raise AnchorLogError(
                "anchor chain broken for run %s: seq %d prev_head does not "
                "match previous head" % (run_id, position))
        head = record.get("head")
        if not isinstance(head, str) or not head:
            raise AnchorLogError(
                "anchor chain broken for run %s: seq %d has no head"
                % (run_id, position))
        previous = head


def anchor(run_id: str) -> dict:
    """Append an anchor for ``run_id`` when its head changed.

    Returns the newly appended record, or the existing latest record when the
    head is unchanged (so repeated calls never duplicate an anchor). The log is
    opened ``O_APPEND``, exclusive-locked for the read/compare/write window,
    written as one JSONL line and ``fsync``-ed. Raises :class:`AnchorLogError`
    when the existing chain for the run is already broken, so a corrupt history
    is never silently extended.
    """
    head = compute_head(run_id)
    run_id = str(run_id)
    path = log_path()
    parent = os.path.dirname(path) or "."
    os.makedirs(parent, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_APPEND, LOG_MODE)
    try:
        try:
            os.chmod(path, LOG_MODE)
        except OSError:
            pass
        fcntl.flock(fd, fcntl.LOCK_EX)
        records = _read_fd(fd)
        anchors = [record for record in records
                   if record.get("run_id") == run_id]
        _check_run_chain(anchors, run_id)
        if anchors and anchors[-1].get("head") == head:
            return anchors[-1]
        seq = (int(anchors[-1].get("seq", 0)) + 1) if anchors else 1
        prev_head = anchors[-1].get("head") if anchors else None
        record = {"ts": time.time(), "run_id": run_id, "head": head,
                  "prev_head": prev_head, "seq": seq}
        data = (_canon(record) + "\n").encode("utf-8")
        os.write(fd, data)
        os.fsync(fd)
        return record
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def list_anchors(run_id: str | None = None) -> list[dict]:
    """Return anchor records in file order, optionally filtered by run."""
    records = _read_records()
    if run_id is None:
        return records
    return [record for record in records if record.get("run_id") == str(run_id)]


def verify(run_id: str) -> dict:
    """Compare the current journal head with the latest anchor of ``run_id``.

    Returns ``{ok, head, anchored_head, reason}``. ``ok`` is true only when the
    run exists, its HMAC signatures verify (when a key is set), the anchor chain
    for the run is internally consistent, and the recomputed head equals the
    latest anchored head. It never raises for an expected failure; inspect
    ``reason`` instead.
    """
    result = {"ok": False, "head": None, "anchored_head": None, "reason": ""}
    if not run_id:
        result["reason"] = "run_id is required"
        return result
    run_id = str(run_id)
    if J.get_run(run_id) is None:
        result["reason"] = "missing run %s" % run_id
        return result
    try:
        records = _read_records()
    except AnchorLogError as exc:
        result["reason"] = "anchor log error: %s" % exc
        return result
    anchors = [record for record in records if record.get("run_id") == run_id]
    if anchors:
        result["anchored_head"] = anchors[-1].get("head")
    try:
        result["head"] = compute_head(run_id)
    except J.JournalIntegrityError as exc:
        result["reason"] = "journal integrity error: %s" % exc
        return result
    except AnchorError as exc:
        result["reason"] = str(exc)
        return result
    if not anchors:
        result["reason"] = "no anchor for run %s" % run_id
        return result
    try:
        _check_run_chain(anchors, run_id)
    except AnchorLogError as exc:
        result["reason"] = str(exc)
        return result
    if anchors[-1].get("head") != result["head"]:
        result["reason"] = "head mismatch: journal changed since the last anchor"
        return result
    result["ok"] = True
    result["reason"] = "ok"
    return result


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    usage = ("usage: gama_journal_anchor.py anchor RUN_ID | "
             "verify RUN_ID | head RUN_ID | list [RUN_ID]")
    if not argv or argv[0] in ("-h", "--help"):
        print(usage)
        return 0 if argv else 2
    command = argv[0]
    if command == "anchor" and len(argv) >= 2:
        try:
            record = anchor(argv[1])
        except AnchorError as exc:
            print("error: %s" % exc, file=sys.stderr)
            return 1
        print(json.dumps(record, ensure_ascii=False, sort_keys=True))
        return 0
    if command == "verify" and len(argv) >= 2:
        result = verify(argv[1])
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0 if result["ok"] else 1
    if command == "head" and len(argv) >= 2:
        try:
            print(compute_head(argv[1]))
        except AnchorError as exc:
            print("error: %s" % exc, file=sys.stderr)
            return 1
        return 0
    if command == "list":
        run_id = argv[1] if len(argv) > 1 else None
        try:
            records = list_anchors(run_id)
        except AnchorError as exc:
            print("error: %s" % exc, file=sys.stderr)
            return 1
        for record in records:
            print(json.dumps(record, ensure_ascii=False, sort_keys=True))
        return 0
    print(usage, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
