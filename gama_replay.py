"""Replay and verify GAMA durable step traces (journal v1).

A trace is the JSON shape produced by ``gama_journal.export_trace`` (run row
plus a ``steps`` list).  This module can:

* load a trace from the journal SQLite DB (read-only) or from a JSON export,
* verify structural integrity (contiguous seq, duplicate ids, parents,
  input hashes, canonical JSON outputs),
* replay a run in ``recorded`` / ``verify`` / ``live`` mode,
* redact secrets before printing a trace.

Journal v1 stores ``input_hash`` but not the raw input.  Input hashes can only
be recomputed when the trace carries an ``input`` field (e.g. an enriched JSON
export).  Likewise canonical output bytes are only byte-checked when the trace
carries ``output_raw``.  Journal DB loads always carry ``output_raw``.

This module is standalone and read-only with respect to the journal; it never
writes runs or steps and does not change the live harness.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import inspect
import json
import os
import pathlib
import re
import sqlite3
import sys
import urllib.parse

DEFAULT_REDACT_KEYS = ("token", "password", "secret", "authorization")
REDACTED = "***"
VALID_MODES = ("recorded", "verify", "live")
HASH_RE = re.compile(r"^[0-9a-f]{64}$")
KEY_ENV = "GAMA_JOURNAL_KEY"


class TraceError(Exception):
    """The trace cannot be loaded at all."""


class TraceCorruption(TraceError):
    """The trace was loaded but failed verification."""


def canonical_json(obj) -> str:
    """Same canonical form as gama_journal v1."""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), default=str)


def hash_input(obj) -> str:
    """Same input digest as gama_journal v1."""
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def journal_key():
    """Return the configured HMAC key bytes, or ``None`` when signing is off."""
    raw = os.environ.get(KEY_ENV)
    if raw is None or raw == "":
        return None
    return raw.encode("utf-8")


def signing_payload(run_id, step_id, seq, input_hash, output, error, ok, ms,
                    receipt_id, code_version) -> dict:
    """Canonical dict signed by gama_journal for one step."""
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
        raise TraceError("%s is not set; cannot verify signatures" % KEY_ENV)
    if isinstance(key, str):
        key = key.encode("utf-8")
    return hmac.new(key, canonical_json(payload).encode("utf-8"),
                    hashlib.sha256).hexdigest()


def check_step_signature(payload: dict, sig, key=None):
    """Return ``None`` when valid, else a human readable reason."""
    if key is None:
        key = journal_key()
    if key is None:
        return None
    if not sig:
        return "is missing a signature"
    expected = sign_step(payload, key)
    if not hmac.compare_digest(expected, str(sig)):
        return "signature mismatch (wrong key or tampered step)"
    return None


def _step_payload(run_id, step) -> dict:
    output = step.get("output")
    if "output" not in step and isinstance(step.get("output_raw"), str):
        try:
            output = json.loads(step["output_raw"])
        except (TypeError, ValueError):
            output = step.get("output_raw")
    return signing_payload(
        run_id, step.get("step_id"), step.get("seq"), step.get("input_hash"),
        output, step.get("error"), _is_ok(step.get("ok", True)),
        step.get("ms"), step.get("receipt_id"), step.get("code_version"),
    )


def _db_path(db_path=None) -> str:
    if db_path:
        return str(db_path)
    env = os.environ.get("GAMA_JOURNAL_DB")
    if env:
        return env
    try:
        import gama_journal as journal
        return journal.DB_PATH
    except ImportError:
        return "/opt/gama-harness/_journal.db"


def _parse_dupe_free(raw: str):
    def hook(pairs):
        out = {}
        for key, value in pairs:
            if key in out:
                raise ValueError("duplicate key %r" % key)
            out[key] = value
        return out

    return json.loads(raw, object_pairs_hook=hook)


def _load_from_journal(run_id: str, db_path=None) -> dict:
    path = _db_path(db_path)
    if not pathlib.Path(path).exists():
        raise TraceError("journal db not found: %s" % path)
    resolved = pathlib.Path(path).resolve().as_posix()
    uri = "file:%s?mode=ro" % urllib.parse.quote(resolved)
    try:
        con = sqlite3.connect(uri, uri=True, timeout=30)
    except sqlite3.Error as exc:
        raise TraceError("cannot open journal db: %s" % exc)
    con.row_factory = sqlite3.Row
    try:
        run = con.execute("SELECT * FROM runs WHERE run_id=?", (run_id,)).fetchone()
        if run is None:
            raise TraceError("unknown run %s" % run_id)
        rows = con.execute(
            "SELECT * FROM steps WHERE run_id=? ORDER BY seq", (run_id,)
        ).fetchall()
    except sqlite3.Error as exc:
        raise TraceError("cannot read journal db: %s" % exc)
    finally:
        con.close()

    trace = {key: run[key] for key in run.keys()}  # noqa: SIM118 - sqlite3.Row
    try:
        trace["meta"] = json.loads(trace.get("meta") or "{}")
    except (TypeError, ValueError):
        trace["meta"] = {}

    steps = []
    for row in rows:
        raw = row["output"]
        output = None
        if raw is not None:
            try:
                output = json.loads(raw)
            except (TypeError, ValueError):
                output = raw
        steps.append({
            "step_id": row["step_id"],
            "seq": row["seq"],
            "name": row["name"],
            "parent_id": row["parent_id"],
            "input_hash": row["input_hash"],
            "output": output,
            "output_raw": raw,
            "error": row["error"],
            "ok": bool(row["ok"]),
            "ms": row["ms"],
            "receipt_id": row["receipt_id"],
            "code_version": row["code_version"],
            "sig": row["sig"] if "sig" in row.keys() else None,
            "created_at": row["created_at"],
        })
    trace["steps"] = steps
    return trace


def load_trace(source, *, db_path=None) -> dict:
    """Load a trace dict, a JSON file path, or a journal run id."""
    if isinstance(source, dict):
        return source
    if source is None:
        raise TraceError("run id or trace required")
    path = pathlib.Path(str(source))
    if path.is_file() and path.suffix.lower() == ".json":
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise TraceError("cannot read trace %s: %s" % (path, exc))
        if not isinstance(data, dict):
            raise TraceError("trace must be a JSON object")
        return data
    return _load_from_journal(str(source), db_path=db_path)


def _is_ok(value) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "ok", "done")
    return bool(value)


def verify_trace(trace, *, key=None, allow_unsigned=False,
                 allow_reserved=False) -> dict:
    """Verify a loaded trace.  Returns a report; never raises for corruption.

    Fail closed: when ``key`` is ``None`` (``GAMA_JOURNAL_KEY`` unset) and the
    trace has steps, verification fails unless ``allow_unsigned=True`` was
    explicitly passed.  This prevents a signed (or edited) trace from passing
    on a host that lacks the HMAC key.  ``allow_unsigned`` is a deliberate
    opt-in for legacy unsigned traces; even then signed steps are only warned
    about, never verified.

    ``__running__`` reservations are incomplete steps: they are reported as
    invalid unless ``allow_reserved=True`` is passed explicitly.  They never
    carry a signature and are never executed by replay.
    """
    if not isinstance(trace, dict):
        raise TraceError("trace must be an object")
    if key is None:
        key = journal_key()
    errors = []
    warnings = []
    run_id = trace.get("run_id")
    if not run_id:
        errors.append("trace has no run_id")

    raw_steps = trace.get("steps")
    if not isinstance(raw_steps, list):
        errors.append("trace steps must be a list")
        raw_steps = []

    by_id = {}
    duplicate_ids = set()
    missing_input = 0
    missing_raw = 0
    signed_without_key = 0
    reserved_ids = []

    for index, step in enumerate(raw_steps):
        if not isinstance(step, dict):
            errors.append("step index %d is not an object" % index)
            continue
        sid = step.get("step_id")
        if not sid:
            errors.append("step index %d has no step_id" % index)
            sid = "index %d" % index
        elif sid in by_id:
            duplicate_ids.add(sid)
            errors.append("duplicate step id %s" % sid)
        else:
            by_id[sid] = step

        seq = step.get("seq")
        if not isinstance(seq, int) or isinstance(seq, bool):
            errors.append("step %s has non-integer seq %r" % (sid, seq))

        input_hash = step.get("input_hash")
        if not isinstance(input_hash, str) or not HASH_RE.match(input_hash):
            errors.append("step %s has invalid input_hash" % sid)
        if "input" in step:
            recomputed = hash_input(step.get("input"))
            if isinstance(input_hash, str) and recomputed != input_hash:
                errors.append(
                    "step %s input hash mismatch (stored %s, recomputed %s)"
                    % (sid, input_hash[:12], recomputed[:12]))
        else:
            missing_input += 1

        ok = _is_ok(step.get("ok", True))
        error = step.get("error")
        reserved = error == "__running__"
        if reserved:
            reserved_ids.append(sid)
        has_output = "output" in step or "output_raw" in step
        if ok:
            if error:
                errors.append("step %s is ok but has error" % sid)
            if not has_output:
                errors.append("step %s is ok but has no output" % sid)
        else:
            if not error:
                errors.append("step %s failed but has no error" % sid)

        sig = step.get("sig")
        if reserved:
            # An in-progress reservation is deliberately unsigned; its
            # incompleteness is reported through reserved_ids below.
            pass
        elif key is not None:
            reason = check_step_signature(
                _step_payload(run_id, step), sig, key)
            if reason:
                errors.append("step %s %s" % (sid, reason))
        elif sig:
            signed_without_key += 1

        raw = step.get("output_raw")
        if raw is not None:
            if not isinstance(raw, str):
                errors.append("step %s output_raw is not a string" % sid)
            else:
                try:
                    parsed = _parse_dupe_free(raw)
                    if canonical_json(parsed) != raw:
                        errors.append("step %s output is not canonical" % sid)
                except (TypeError, ValueError) as exc:
                    errors.append(
                        "step %s output is not valid JSON: %s" % (sid, exc))
        else:
            missing_raw += 1
            if "output" in step:
                try:
                    if json.loads(canonical_json(step.get("output"))) != step.get("output"):
                        errors.append("step %s output does not round-trip" % sid)
                except (TypeError, ValueError) as exc:
                    errors.append(
                        "step %s output is not JSON-serializable: %s" % (sid, exc))

    seqs = [step.get("seq") for step in raw_steps
            if isinstance(step, dict)
            and isinstance(step.get("seq"), int)
            and not isinstance(step.get("seq"), bool)]
    if len(set(seqs)) != len(seqs):
        errors.append("duplicate seq values")
    if len(seqs) == len(raw_steps) and seqs:
        expected = list(range(1, len(seqs) + 1))
        if sorted(seqs) != expected:
            errors.append("seq is not contiguous 1..%d: %s"
                          % (len(seqs), sorted(seqs)))

    for sid, step in by_id.items():
        parent = step.get("parent_id")
        if parent in (None, ""):
            continue
        if parent == sid:
            errors.append("step %s references itself as parent" % sid)
            continue
        if parent not in by_id:
            errors.append("step %s references unknown parent %s" % (sid, parent))
            continue
        parent_seq = by_id[parent].get("seq")
        child_seq = step.get("seq")
        if (isinstance(parent_seq, int) and isinstance(child_seq, int)
                and parent_seq >= child_seq):
            errors.append("step %s parent %s does not precede it" % (sid, parent))

    if missing_input:
        warnings.append(
            "%d step(s) have no raw input; input_hash format checked only"
            % missing_input)
    if missing_raw:
        warnings.append(
            "%d step(s) have no output_raw; canonical bytes not checked"
            % missing_raw)
    if reserved_ids:
        if allow_reserved:
            warnings.append(
                "%d step(s) are still reserved (__running__) and were allowed"
                % len(reserved_ids))
        else:
            for reserved_id in reserved_ids:
                errors.append(
                    "step %s is reserved (__running__); step did not complete"
                    % reserved_id)
    if key is None and raw_steps:
        if allow_unsigned:
            if signed_without_key:
                warnings.append(
                    "%d signed step(s) present but %s is not set; signatures "
                    "were NOT verified (allow_unsigned=True)"
                    % (signed_without_key, KEY_ENV))
            else:
                warnings.append(
                    "%s is not set; trace accepted without signature "
                    "verification (allow_unsigned=True)" % KEY_ENV)
        elif signed_without_key:
            errors.append(
                "%d signed step(s) present but %s is not set; signatures "
                "cannot be verified (fail closed; pass --allow-unsigned to "
                "override)" % (signed_without_key, KEY_ENV))
        else:
            errors.append(
                "no %s set and trace is unsigned; unauthenticated trace "
                "rejected (pass --allow-unsigned to accept)" % KEY_ENV)

    return {
        "run_id": run_id,
        "workflow": trace.get("workflow"),
        "status": trace.get("status"),
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "step_count": len(raw_steps),
        "reserved": reserved_ids,
    }


def _handler_spec(handlers, step_id):
    spec = handlers.get(step_id) if handlers else None
    if isinstance(spec, dict):
        return spec.get("fn") or spec.get("handler"), spec.get("input")
    return spec, None


def _takes_positional(fn) -> bool:
    try:
        signature = inspect.signature(fn)
    except (TypeError, ValueError):
        return False
    for param in signature.parameters.values():
        if param.kind == inspect.Parameter.VAR_POSITIONAL:
            return True
        if param.kind in (inspect.Parameter.POSITIONAL_ONLY,
                          inspect.Parameter.POSITIONAL_OR_KEYWORD):
            return True
    return False


def _invoke(fn, value):
    if _takes_positional(fn):
        return fn(value)
    return fn()


def replay(run_id=None, handlers=None, mode="recorded", *, trace=None,
           db_path=None, allow_corrupt=False, key=None, allow_unsigned=False,
           allow_reserved=False):
    """Replay a run trace.

    mode='recorded'  stored outputs are returned; a handler is called only for
                     a step that is missing from the trace.
    mode='verify'    stored outputs are returned; handlers are NEVER called.
    mode='live'      stored outputs are returned; missing steps run handlers.

    Handlers map ``step_id -> callable`` or
    ``step_id -> {"fn": callable, "input": value}``.  A callable that accepts
    one positional argument receives the input hint (``None`` when absent).
    """
    if mode not in VALID_MODES:
        raise ValueError("mode must be one of %s" % (VALID_MODES,))
    handlers = handlers or {}
    if trace is None:
        if not run_id:
            raise TraceError("run_id or trace required")
        trace = load_trace(run_id, db_path=db_path)
    elif run_id and trace.get("run_id") and trace.get("run_id") != run_id:
        raise TraceError("trace run_id %s does not match %s"
                         % (trace.get("run_id"), run_id))

    report = verify_trace(trace, key=key, allow_unsigned=allow_unsigned,
                          allow_reserved=allow_reserved)
    if not report["valid"] and not allow_corrupt:
        raise TraceCorruption("; ".join(report["errors"]))

    ordered = [step for step in trace.get("steps", []) if isinstance(step, dict)]
    ordered.sort(key=lambda step: step.get("seq")
                 if isinstance(step.get("seq"), int) else 0)
    stored = {}
    order = []
    for step in ordered:
        sid = step.get("step_id")
        if sid in stored:
            continue
        stored[sid] = step
        order.append(sid)
    for sid in handlers:
        if sid not in stored:
            order.append(sid)

    results = []
    executed = 0
    for sid in order:
        step = stored.get(sid)
        if step is None:
            if mode == "verify":
                results.append({"step_id": sid, "status": "missing",
                                "error": "no recorded step"})
                continue
            fn, hint = _handler_spec(handlers, sid)
            if fn is None:
                results.append({"step_id": sid, "status": "missing",
                                "error": "no handler"})
                continue
            value = _invoke(fn, hint)
            executed += 1
            results.append({"step_id": sid, "status": "executed",
                            "output": value})
            continue

        if _is_ok(step.get("ok", True)):
            results.append({
                "step_id": sid,
                "seq": step.get("seq"),
                "status": "replayed",
                "output": step.get("output"),
                "input_hash": step.get("input_hash"),
            })
        elif step.get("error") == "__running__":
            # A reservation is not a failure: report it as reserved and never
            # call a handler for it.
            results.append({
                "step_id": sid,
                "seq": step.get("seq"),
                "status": "reserved",
                "error": step.get("error"),
            })
        else:
            results.append({
                "step_id": sid,
                "seq": step.get("seq"),
                "status": "failed",
                "error": step.get("error"),
            })

    return {
        "run_id": trace.get("run_id", run_id),
        "mode": mode,
        "valid": report["valid"],
        "errors": report["errors"],
        "warnings": report["warnings"],
        "executed": executed,
        "steps": results,
    }


def redact(obj, keys=DEFAULT_REDACT_KEYS, replacement=REDACTED):
    """Return a copy with values under sensitive keys replaced."""
    lowered = tuple(str(key).lower() for key in keys)

    def walk(value):
        if isinstance(value, dict):
            out = {}
            for key, item in value.items():
                if any(secret in str(key).lower() for secret in lowered):
                    out[key] = replacement
                else:
                    out[key] = walk(item)
            return out
        if isinstance(value, (list, tuple)):
            return [walk(item) for item in value]
        if isinstance(value, str):
            stripped = value.strip()
            if stripped[:1] in ("{", "[") and stripped[-1:] in ("}", "]"):
                try:
                    parsed = json.loads(value)
                except ValueError:
                    return value
                if isinstance(parsed, (dict, list)):
                    return canonical_json(walk(parsed))
        return value

    return walk(obj)


def _load_cli_trace(args) -> dict:
    if getattr(args, "trace", None):
        path = pathlib.Path(args.trace)
        if not path.is_file():
            raise TraceError("trace file not found: %s" % path)
        try:
            trace = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise TraceError("cannot read trace: %s" % exc)
        if not isinstance(trace, dict):
            raise TraceError("trace must be a JSON object")
        if args.run_id and trace.get("run_id") and trace.get("run_id") != args.run_id:
            raise TraceError("trace run_id %s does not match %s"
                             % (trace.get("run_id"), args.run_id))
        return trace
    if not args.run_id:
        raise TraceError("RUN_ID or --trace required")
    return load_trace(args.run_id, db_path=args.db)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="gama_replay.py",
        description="Verify and replay GAMA journal traces.")
    sub = parser.add_subparsers(dest="cmd")

    verify = sub.add_parser("verify", help="verify a run trace")
    verify.add_argument("run_id", nargs="?")
    verify.add_argument("--db", help="journal sqlite path")
    verify.add_argument("--trace", help="JSON trace export")
    verify.add_argument("--json", action="store_true", help="print JSON report")
    verify.add_argument(
        "--allow-unsigned", action="store_true",
        help="accept a trace with no GAMA_JOURNAL_KEY (explicit opt-in; "
             "signatures are not verified)")
    verify.add_argument(
        "--allow-reserved", action="store_true",
        help="accept (never execute) steps still reserved as __running__")

    show = sub.add_parser("show", help="print a run trace")
    show.add_argument("run_id", nargs="?")
    show.add_argument("--db", help="journal sqlite path")
    show.add_argument("--trace", help="JSON trace export")
    show.add_argument("--redact", action="store_true", help="redact secrets")
    show.add_argument("--keys", default=",".join(DEFAULT_REDACT_KEYS),
                      help="comma separated redaction keys")
    show.add_argument(
        "--allow-unsigned", action="store_true",
        help="accept a trace with no GAMA_JOURNAL_KEY (explicit opt-in)")
    show.add_argument(
        "--allow-reserved", action="store_true",
        help="accept (never execute) steps still reserved as __running__")

    args = parser.parse_args(argv)
    if not args.cmd:
        parser.print_usage(sys.stderr)
        return 2

    try:
        trace = _load_cli_trace(args)
        report = verify_trace(trace, allow_unsigned=args.allow_unsigned,
                              allow_reserved=args.allow_reserved)
    except TraceError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1

    if args.cmd == "verify":
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print("%s workflow=%s status=%s steps=%d valid=%s" % (
                report.get("run_id"), report.get("workflow"),
                report.get("status"), report.get("step_count", 0),
                report.get("valid")))
            for warning in report["warnings"]:
                print("WARN: %s" % warning)
            for error in report["errors"]:
                print("CORRUPT: %s" % error)
        return 0 if report["valid"] else 1

    keys = [key.strip() for key in args.keys.split(",") if key.strip()]
    obj = redact(trace, keys) if args.redact else trace
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))
    for warning in report["warnings"]:
        print("WARN: %s" % warning, file=sys.stderr)
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
