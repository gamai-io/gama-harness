"""Durable step journal for GAMA tool/workflow runs.

Every step is memoized by (run_id, step_id): the first call executes ``fn``
and stores a JSON output; later calls with the same input hash return the
stored output without re-running the side effect. A different input for the
same step is a conflict, never a silent overwrite. Errors are stored and
replayed as errors.

This module is standalone; it does not change the live harness unless a caller
chooses to wrap a tool with ``step``.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import pathlib
import sqlite3
import sys
import time
import uuid

DB_PATH = os.path.expanduser(os.environ.get("GAMA_JOURNAL_DB", "~/.gamacode/_journal.db"))
KEY_ENV = "GAMA_JOURNAL_KEY"
TIMEOUT_ENV = "GAMA_JOURNAL_TIMEOUT"
STALE_ENV = "GAMA_JOURNAL_STALE_S"
SYNC_ENV = "GAMA_JOURNAL_SYNCHRONOUS"
DEFAULT_TIMEOUT = 30.0
VALID_SYNC = ("NORMAL", "FULL")

# Fields covered by the optional per-step HMAC.  The order is only cosmetic:
# ``_canon`` sorts keys before signing.
SIGNED_FIELDS = ("run_id", "step_id", "seq", "input_hash", "output", "error",
                 "ok", "ms", "receipt_id", "code_version")


class JournalError(Exception):
    pass


class JournalConflict(JournalError):
    pass


class JournalBusy(JournalError):
    pass


class JournalIntegrityError(JournalError):
    """A stored step signature is missing or does not match its contents."""


class JournalStepFailed(JournalError):
    def __init__(self, step_id: str, error: str):
        super().__init__("step %s failed: %s" % (step_id, error))
        self.step_id = step_id
        self.error = error


def _canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), default=str)


def _hash(obj) -> str:
    return hashlib.sha256(_canon(obj).encode("utf-8")).hexdigest()


def journal_key():
    """Return the configured HMAC key bytes, or ``None`` when signing is off."""
    raw = os.environ.get(KEY_ENV)
    if raw is None or raw == "":
        return None
    return raw.encode("utf-8")


def signing_payload(run_id, step_id, seq, input_hash, output, error, ok, ms,
                    receipt_id, code_version) -> dict:
    """Canonical dict signed for one step.

    ``output`` is the parsed JSON value (``None`` for failed steps).  Every
    field is included so changing the stored output, error, status, timing or
    receipt invalidates the signature.
    """
    # ``ms`` is stored as a SQLite REAL, so an int passed by a caller comes
    # back as a float.  Coerce before signing so sign and verify agree.
    if ms is not None:
        try:
            ms = float(ms)
        except (TypeError, ValueError):
            pass
    return {
        "run_id": run_id,
        "step_id": step_id,
        "seq": seq,
        "input_hash": input_hash,
        "output": output,
        "error": error,
        "ok": bool(ok),
        "ms": ms,
        "receipt_id": receipt_id,
        "code_version": code_version,
    }


def sign_step(payload: dict, key=None) -> str:
    """HMAC-SHA256 of the canonical payload, hex encoded."""
    if key is None:
        key = journal_key()
    if key is None:
        raise JournalError("%s is not set; cannot sign step" % KEY_ENV)
    if isinstance(key, str):
        key = key.encode("utf-8")
    return hmac.new(key, _canon(payload).encode("utf-8"),
                    hashlib.sha256).hexdigest()


def check_step_signature(payload: dict, sig, key=None) -> str | None:
    """Return ``None`` when valid, else a human readable reason."""
    if key is None:
        key = journal_key()
    if key is None:
        return None
    if not sig:
        return "missing signature"
    expected = sign_step(payload, key)
    if not hmac.compare_digest(expected, str(sig)):
        return "signature mismatch (wrong key or tampered row)"
    return None


def _connect_timeout() -> float:
    """SQLite busy timeout seconds; ``GAMA_JOURNAL_TIMEOUT`` when valid."""
    raw = os.environ.get(TIMEOUT_ENV)
    if raw is None or raw == "":
        return DEFAULT_TIMEOUT
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return DEFAULT_TIMEOUT
    return value if value >= 0 else DEFAULT_TIMEOUT


def _stale_threshold() -> float:
    """Auto-reclaim age in seconds; ``0`` (default) disables reclaiming."""
    raw = os.environ.get(STALE_ENV)
    if raw is None or raw == "":
        return 0.0
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return 0.0
    return value if value > 0 else 0.0


def _synchronous_mode() -> str:
    """SQLite synchronous mode: ``NORMAL`` (default) or ``FULL``.

    ``GAMA_JOURNAL_SYNCHRONOUS=FULL`` fsyncs every commit for stronger
    durability at a throughput cost.  Unknown values fall back to ``NORMAL``.
    """
    raw = os.environ.get(SYNC_ENV)
    if raw is None or raw == "":
        return "NORMAL"
    value = raw.strip().upper()
    return value if value in VALID_SYNC else "NORMAL"


def _secure_sqlite_files(path) -> None:
    """Best-effort chmod 0600 on the database, ``-wal`` and ``-shm`` files."""
    base = str(path)
    for suffix in ("", "-wal", "-shm"):
        candidate = base + suffix
        if not os.path.exists(candidate):
            continue
        try:
            os.chmod(candidate, 0o600)
        except OSError:
            pass


def _conn() -> sqlite3.Connection:
    path = pathlib.Path(DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path), timeout=_connect_timeout())
    try:
        os.chmod(str(path), 0o600)
    except OSError:
        pass
    con.execute("PRAGMA journal_mode=WAL")
    # NORMAL is the default; GAMA_JOURNAL_SYNCHRONOUS=FULL makes every commit
    # fsync (stronger durability, slower).  The value is whitelisted above.
    con.execute("PRAGMA synchronous=%s" % _synchronous_mode())
    _secure_sqlite_files(path)
    con.executescript("""
        CREATE TABLE IF NOT EXISTS runs (
            run_id TEXT PRIMARY KEY,
            workflow TEXT NOT NULL,
            version TEXT,
            status TEXT NOT NULL DEFAULT 'running',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL,
            meta TEXT
        );
        CREATE TABLE IF NOT EXISTS steps (
            run_id TEXT NOT NULL,
            step_id TEXT NOT NULL,
            seq INTEGER NOT NULL,
            name TEXT,
            parent_id TEXT,
            input_hash TEXT NOT NULL,
            output TEXT,
            error TEXT,
            ok INTEGER NOT NULL,
            ms REAL,
            receipt_id TEXT,
            code_version TEXT,
            sig TEXT,
            created_at REAL NOT NULL,
            PRIMARY KEY (run_id, step_id)
        );
        CREATE INDEX IF NOT EXISTS steps_run_seq ON steps(run_id, seq);
    """)
    # Additive migration for journals created before HMAC support.
    columns = {row[1] for row in con.execute("PRAGMA table_info(steps)")}
    if "sig" not in columns:
        con.execute("ALTER TABLE steps ADD COLUMN sig TEXT")
        con.commit()
    # WAL/SHM may be created by the pragma or the DDL above; keep them private
    # as well so a side-car file cannot leak more than the database itself.
    _secure_sqlite_files(path)
    return con


def begin_run(workflow: str, version: str | None = None, meta=None,
              run_id: str | None = None) -> str:
    rid = run_id or ("run-" + uuid.uuid4().hex[:20])
    now = time.time()
    with _conn() as con:
        con.execute(
            "INSERT INTO runs(run_id, workflow, version, status, created_at, updated_at, meta)"
            " VALUES (?,?,?,?,?,?,?)",
            (rid, str(workflow), version, "running", now, now, _canon(meta or {})),
        )
    return rid


def finish_run(run_id: str, status: str = "done") -> None:
    with _conn() as con:
        con.execute("UPDATE runs SET status=?, updated_at=? WHERE run_id=?",
                    (str(status), time.time(), run_id))


def ensure_run(run_id: str, workflow: str = "live-shadow",
               version: str | None = None, meta=None) -> str:
    """Create a run if it is missing; leave an existing run untouched.

    Uses ``INSERT OR IGNORE`` so calls are idempotent. The workflow, version,
    status and meta of the first creation win. ``begin_run`` keeps its
    fail-on-duplicate behaviour; this helper is additive and never executes
    anything else.
    """
    if not run_id:
        raise JournalError("run_id is required")
    now = time.time()
    with _conn() as con:
        con.execute(
            "INSERT OR IGNORE INTO runs(run_id, workflow, version, status,"
            " created_at, updated_at, meta) VALUES (?,?,?,?,?,?,?)",
            (str(run_id), str(workflow), version, "running", now, now,
             _canon(meta or {})),
        )
    return str(run_id)


def record_completed(run_id: str, step_id: str, *, input=None, output=None,
                     error=None, ok=True, ms=0.0, name=None, parent_id=None,
                     receipt_id=None, code_version=None) -> dict:
    """Insert one already-completed step exactly once. Never executes anything.

    Unlike :func:`step` there is no reservation and no replay: the caller has
    already performed the work. ``input`` is stored only as its hash; ``output``
    is stored canonically. A duplicate ``(run_id, step_id)`` raises
    :class:`JournalConflict` (including the primary-key race path). When
    ``GAMA_JOURNAL_KEY`` is set the row is signed exactly like a ``step`` row.
    """
    if not run_id or not step_id:
        raise JournalError("run_id and step_id are required")
    run_id, step_id = str(run_id), str(step_id)
    input_hash = _hash(input)
    ok = bool(ok)
    ms = float(ms) if ms is not None else 0.0
    if ok:
        stored_output = _canon(output)
        signed_output = json.loads(stored_output)
        stored_error = None
    else:
        stored_output = None
        signed_output = None
        stored_error = error if error is not None else ""
    key = journal_key()
    con = _conn()
    try:
        con.execute("BEGIN IMMEDIATE")
        if con.execute("SELECT 1 FROM steps WHERE run_id=? AND step_id=?",
                       (run_id, step_id)).fetchone():
            raise JournalConflict(
                "step %s already recorded for run %s" % (step_id, run_id))
        seq = con.execute(
            "SELECT COALESCE(MAX(seq),0)+1 FROM steps WHERE run_id=?",
            (run_id,)).fetchone()[0]
        sig = None
        if key is not None:
            sig = sign_step(signing_payload(
                run_id, step_id, seq, input_hash, signed_output, stored_error,
                ok, ms, receipt_id, code_version), key)
        con.execute(
            "INSERT INTO steps(run_id, step_id, seq, name, parent_id,"
            " input_hash, output, error, ok, ms, receipt_id, code_version,"
            " sig, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (run_id, step_id, seq, name or step_id, parent_id, input_hash,
             stored_output, stored_error, 1 if ok else 0, ms, receipt_id,
             code_version, sig, time.time()),
        )
        con.commit()
    except JournalConflict:
        con.rollback()
        con.close()
        raise
    except sqlite3.IntegrityError as exc:
        con.rollback()
        con.close()
        raise JournalConflict(
            "step %s already recorded for run %s" % (step_id, run_id)) from exc
    except BaseException:
        con.rollback()
        con.close()
        raise
    con.close()
    return {"run_id": run_id, "step_id": step_id, "seq": seq,
            "input_hash": input_hash, "ok": ok, "ms": ms, "sig": sig}


def reclaim_stale(run_id: str, step_id: str | None = None,
                  older_than: float = 300.0, now: float | None = None) -> int:
    """Delete abandoned ``__running__`` reservations older than a cutoff.

    Only rows whose ``error`` is exactly ``__running__`` and whose
    ``created_at`` is strictly older than ``now - older_than`` are removed; a
    fresh reservation is never touched.  Runs inside ``BEGIN IMMEDIATE`` so a
    concurrent worker cannot observe a half-reclaimed reservation.  Returns the
    number of deleted rows.
    """
    if not run_id:
        raise JournalError("run_id is required")
    cutoff = float(time.time() if now is None else now) - float(older_than)
    con = _conn()
    try:
        con.execute("BEGIN IMMEDIATE")
        sql = ("DELETE FROM steps WHERE run_id=? AND error='__running__'"
               " AND created_at < ?")
        params = [str(run_id), cutoff]
        if step_id is not None:
            sql += " AND step_id=?"
            params.append(str(step_id))
        count = con.execute(sql, params).rowcount
        con.commit()
    except BaseException:
        con.rollback()
        con.close()
        raise
    con.close()
    return count


def get_run(run_id: str) -> dict | None:
    with _conn() as con:
        row = con.execute("SELECT * FROM runs WHERE run_id=?", (run_id,)).fetchone()
        if not row:
            return None
        cols = [d[0] for d in con.execute("SELECT * FROM runs LIMIT 0").description]
    out = dict(zip(cols, row))
    out["meta"] = json.loads(out.get("meta") or "{}")
    return out


def step(run_id: str, step_id: str, fn=None, *, input=None, name=None,
         parent_id=None, receipt_id=None, code_version=None):
    """Execute once and memoize. Returns stored output on replay."""
    if not run_id or not step_id:
        raise JournalError("run_id and step_id are required")
    ih = _hash(input)
    key = journal_key()
    con = _conn()
    try:
        con.execute("BEGIN IMMEDIATE")
        row = con.execute(
            "SELECT input_hash, output, error, ok, seq, ms, receipt_id,"
            " code_version, sig, created_at FROM steps"
            " WHERE run_id=? AND step_id=?",
            (run_id, step_id),
        ).fetchone()
        seq = None
        if row:
            (old_hash, output, error, ok, old_seq, old_ms, old_receipt,
             old_code, sig, old_created) = row
            if old_hash != ih:
                raise JournalConflict(
                    "step %s already ran with different input" % step_id)
            if error == "__running__":
                threshold = _stale_threshold()
                if (threshold > 0 and old_created is not None
                        and time.time() - old_created > threshold):
                    # Abandoned reservation: remove it and reuse its seq so the
                    # trace stays contiguous.  A fresh reservation is never
                    # reclaimed (the default threshold is 0 = disabled).
                    con.execute(
                        "DELETE FROM steps WHERE run_id=? AND step_id=?"
                        " AND error='__running__'", (run_id, step_id))
                    seq = old_seq
                else:
                    raise JournalBusy(
                        "step %s is already running" % step_id)
            else:
                if key is not None:
                    try:
                        parsed = json.loads(output) if output is not None else None
                    except (TypeError, ValueError):
                        parsed = output
                    reason = check_step_signature(
                        signing_payload(run_id, step_id, old_seq, old_hash, parsed,
                                        error, ok, old_ms, old_receipt, old_code),
                        sig, key)
                    if reason:
                        raise JournalIntegrityError(
                            "step %s: %s" % (step_id, reason))
                if not ok:
                    raise JournalStepFailed(step_id, error or "unknown error")
                result = json.loads(output) if output is not None else None
                con.rollback()
                con.close()
                return result
        if seq is None:
            seq = con.execute(
                "SELECT COALESCE(MAX(seq),0)+1 FROM steps WHERE run_id=?",
                (run_id,)).fetchone()[0]
        # Reserve before executing fn so a concurrent worker cannot run it too.
        con.execute(
            "INSERT INTO steps(run_id, step_id, seq, name, parent_id, input_hash,"
            " output, error, ok, ms, receipt_id, code_version, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (run_id, step_id, seq, name or step_id, parent_id, ih, None,
             "__running__", 0, 0.0, receipt_id, code_version, time.time()),
        )
        con.commit()
    except sqlite3.IntegrityError as exc:
        con.rollback()
        con.close()
        raise JournalBusy("step %s is already running" % step_id) from exc
    except Exception:
        con.rollback()
        con.close()
        raise
    started = time.time()
    try:
        value = fn() if callable(fn) else fn
    except Exception as exc:
        ms = float((time.time() - started) * 1000.0)
        err = "%s: %s" % (type(exc).__name__, exc)
        sig = None
        if key is not None:
            sig = sign_step(signing_payload(
                run_id, step_id, seq, ih, None, err, False, ms,
                receipt_id, code_version), key)
        with con:
            con.execute(
                "UPDATE steps SET output=?, error=?, ok=?, ms=?, sig=?"
                " WHERE run_id=? AND step_id=?",
                (None, err, 0, ms, sig, run_id, step_id),
            )
        con.close()
        raise
    ms = float((time.time() - started) * 1000.0)
    out = _canon(value)
    sig = None
    if key is not None:
        sig = sign_step(signing_payload(
            run_id, step_id, seq, ih, value, None, True, ms,
            receipt_id, code_version), key)
    with con:
        con.execute(
            "UPDATE steps SET output=?, error=?, ok=?, ms=?, sig=?"
            " WHERE run_id=? AND step_id=?",
            (out, None, 1, ms, sig, run_id, step_id),
        )
    con.close()
    return value


def steps(run_id: str) -> list[dict]:
    with _conn() as con:
        cur = con.execute("SELECT * FROM steps WHERE run_id=? ORDER BY seq", (run_id,))
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    key = journal_key()
    for r in rows:
        raw = r["output"]
        try:
            parsed = json.loads(raw) if raw is not None else None
        except (TypeError, ValueError):
            parsed = raw
        if key is not None and r.get("error") != "__running__":
            reason = check_step_signature(
                signing_payload(r["run_id"], r["step_id"], r["seq"],
                                r["input_hash"], parsed, r["error"], r["ok"],
                                r["ms"], r["receipt_id"], r["code_version"]),
                r.get("sig"), key)
            if reason:
                raise JournalIntegrityError(
                    "step %s: %s" % (r.get("step_id"), reason))
        r["output"] = parsed
    return rows


def export_trace(run_id: str) -> dict:
    run = get_run(run_id)
    if run is None:
        raise JournalError("unknown run %s" % run_id)
    run["steps"] = steps(run_id)
    return run


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print("usage: gama_journal.py list|show RUN_ID")
        return 0 if argv else 2
    if argv[0] == "list":
        with _conn() as con:
            rows = con.execute("SELECT run_id, workflow, status, created_at FROM runs ORDER BY created_at DESC LIMIT 50").fetchall()
        for r in rows:
            print("%s\t%s\t%s\t%s" % r)
        return 0
    if argv[0] == "show" and len(argv) > 1:
        print(json.dumps(export_trace(argv[1]), ensure_ascii=False, indent=2))
        return 0
    print("usage: gama_journal.py list|show RUN_ID", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
