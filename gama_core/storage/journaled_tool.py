"""Journaled tool wrapper for GAMA.

``run_tool_journaled`` puts a tool call through, in this order:

1. optional policy preflight (``gama_policy.check`` or compatible),
2. optional SIGIL authorize (``gama_sigil_guard.authorize`` or compatible),
3. ``gama_journal.step`` memoization keyed by ``tool + args`` hash,
4. optional SIGIL record, executed inside the journaled step.

A completed step is replayed from the journal without re-running policy,
authorize, the tool, or record. Denials are never journaled, because no side
effect happened. This module uses the public journal API and one direct update
of the ``receipt_id`` column; it does not modify ``gama_journal.py`` or the
SIGIL guard.

Contracts (all optional):

* ``policy_check(tool, args) -> dict`` with ``decision`` in
  ``allow|ask|deny`` (same shape as ``gama_policy.check``).
* ``guard_authorize(tool, args, sid=...) -> ctx | None``; a dict with
  ``denied`` truthy stops the call (same shape as
  ``gama_sigil_guard.authorize``).
* ``guard_record(ctx, result, ok=True) -> receipt | None`` (same shape as
  ``gama_sigil_guard.record``).

``fn`` is a zero-argument callable that performs the real side effect; bind
``args`` in the closure.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import sqlite3

import gama_journal as J

_MARK = "__gama_journaled_tool_v1__"


def _canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), default=str)


def _input_hash(payload) -> str:
    """Match ``gama_journal._hash`` so stored and peeked hashes agree."""
    fn = getattr(J, "_hash", None)
    if callable(fn):
        return fn(payload)
    return hashlib.sha256(_canon(payload).encode("utf-8")).hexdigest()


def _find_step(run_id: str, step_id: str) -> dict | None:
    for row in J.steps(run_id):
        if row.get("step_id") == step_id:
            return row
    return None


def _wrap(output, receipt, receipt_id, record_error):
    return {_MARK: 1, "output": output, "receipt": receipt,
            "receipt_id": receipt_id, "record_error": record_error}


def _unwrap(value):
    if isinstance(value, dict) and value.get(_MARK) == 1:
        return (value.get("output"), value.get("receipt"),
                value.get("receipt_id"), value.get("record_error"))
    return value, None, None, None


def _receipt_id(receipt) -> str | None:
    if isinstance(receipt, str) and receipt:
        return receipt
    if not isinstance(receipt, dict):
        return None
    for key in ("receipt_id", "id"):
        value = receipt.get(key)
        if value:
            return str(value)
    inner = receipt.get("receipt")
    if isinstance(inner, dict):
        for key in ("receipt_id", "id"):
            value = inner.get(key)
            if value:
                return str(value)
    if isinstance(inner, str) and inner:
        return inner
    return None


def _set_receipt(run_id: str, step_id: str, receipt_id: str | None) -> str | None:
    """Persist receipt_id on the journal row. Returns an error string on failure."""
    if not receipt_id:
        return None
    sql = "UPDATE steps SET receipt_id=? WHERE run_id=? AND step_id=?"
    args = (str(receipt_id), run_id, step_id)
    conn_fn = getattr(J, "_conn", None)
    if callable(conn_fn):
        try:
            with conn_fn() as con:
                con.execute(sql, args)
            return None
        except Exception as exc:
            return "%s: %s" % (type(exc).__name__, exc)
    try:
        con = sqlite3.connect(str(J.DB_PATH), timeout=30)
        try:
            con.execute(sql, args)
            con.commit()
        finally:
            con.close()
        return None
    except Exception as exc:
        return "%s: %s" % (type(exc).__name__, exc)


def _policy_denied(policy_check, tool, args) -> dict | None:
    if policy_check is None:
        return None
    try:
        decision = policy_check(tool, args)
    except Exception as exc:
        return {"phase": "policy", "decision": "deny", "reason": "policy error",
                "policy": None,
                "error": "policy check failed: %s" % str(exc)[:200]}
    if decision is None:
        return None
    if not isinstance(decision, dict):
        return {"phase": "policy", "decision": "deny",
                "reason": "policy returned non-dict", "policy": None,
                "error": "policy returned %s, failing closed"
                         % type(decision).__name__}
    if decision.get("shadow") and not decision.get("enforced"):
        return None
    verdict = str(decision.get("decision") or "allow").strip().lower()
    if verdict in ("allow", "permit", "ok"):
        return None
    if verdict in ("deny", "ask"):
        reason = decision.get("reason") or "no reason"
        return {"phase": "policy", "decision": verdict, "reason": reason,
                "policy": decision,
                "error": "policy %s: %s" % (verdict, reason)}
    return {"phase": "policy", "decision": "deny",
            "reason": "unknown policy decision %r" % verdict,
            "policy": decision,
            "error": "policy decision %r is not allow/ask/deny, failing closed"
                     % verdict}


def _call_authorize(fn, tool, args, sid):
    try:
        sig = inspect.signature(fn)
        takes_sid = "sid" in sig.parameters or any(
            p.kind == inspect.Parameter.VAR_KEYWORD
            for p in sig.parameters.values())
    except (TypeError, ValueError):
        takes_sid = False
    if takes_sid:
        return fn(tool, args, sid=sid)
    return fn(tool, args)


def _authorize(guard_authorize, tool, args, sid) -> tuple:
    if guard_authorize is None:
        return None, None
    try:
        ctx = _call_authorize(guard_authorize, tool, args, sid)
    except Exception as exc:
        return None, {"phase": "authorize",
                      "error": "authorize failed: %s" % str(exc)[:200]}
    if isinstance(ctx, dict) and ctx.get("denied"):
        return None, {"phase": "authorize",
                      "error": str(ctx.get("err") or "authorize denied")[:300],
                      "reason": ctx.get("reason"),
                      "policy": ctx.get("policy")}
    return ctx, None


def _call_record(fn, ctx, output):
    try:
        sig = inspect.signature(fn)
        takes_ok = "ok" in sig.parameters or any(
            p.kind == inspect.Parameter.VAR_KEYWORD
            for p in sig.parameters.values())
    except (TypeError, ValueError):
        takes_ok = False
    if takes_ok:
        return fn(ctx, output, ok=True)
    return fn(ctx, output)


def _record(guard_record, ctx, output) -> tuple:
    if guard_record is None or ctx is None:
        return None, None, None
    try:
        receipt = _call_record(guard_record, ctx, output)
    except Exception as exc:
        return None, None, "guard record failed: %s" % str(exc)[:200]
    return receipt, _receipt_id(receipt), None


def _approved(value) -> bool:
    if value is True:
        return True
    if isinstance(value, str):
        return value.strip().lower() in ("approved", "approve", "ok", "allowed")
    return False


def _approval_gate(policy, tool, args, run_id, step_id, approval_id,
                   approval_create, approval_status, approval_consume):
    if not isinstance(policy, dict) or policy.get("decision") != "ask":
        return None
    if approval_id:
        if not callable(approval_consume):
            return {"phase": "approval", "approval_id": str(approval_id),
                    "approval_status": "error", "reason": "consume callback required",
                    "error": "approval_consume callback is required for approval ids"}
        try:
            ok = approval_consume(approval_id, tool, args, run_id)
        except Exception as exc:
            return {"phase": "approval", "approval_id": str(approval_id),
                    "approval_status": "error", "reason": "approval error",
                    "error": "approval consume failed: %s" % str(exc)[:200]}
        if ok:
            return None
        try:
            state = approval_status(approval_id) if callable(approval_status) else "unapproved"
        except Exception:
            state = "error"
        return {"phase": "approval", "approval_id": str(approval_id),
                "approval_status": str(state), "reason": "approval required",
                "error": "approval %s: %s" % (approval_id, state)}
    if callable(approval_create):
        try:
            aid = approval_create(tool, args, policy.get("reason") or "",
                                  run_id, step_id)
        except Exception as exc:
            return {"phase": "approval", "approval_status": "error",
                    "reason": "approval create failed",
                    "error": "approval create failed: %s" % str(exc)[:200]}
        return {"phase": "approval", "approval_id": str(aid),
                "approval_status": "pending", "reason": "approval required",
                "error": "approval required: %s" % aid}
    return {"phase": "policy", "decision": "ask",
            "reason": policy.get("reason") or "approval required",
            "policy": policy, "error": "policy ask: %s" % (policy.get("reason") or "approval required")}


def _result(*, run_id, step_id, tool, ok, denied=False, replay=False,
            phase="execute", output=None, receipt=None, receipt_id=None,
            error=None, decision=None, reason=None, policy=None,
            record_error=None, journal_failed=False,
            receipt_store_error=None, approval_id=None, approval_status=None):
    return {
        "run_id": run_id,
        "step_id": step_id,
        "tool": tool,
        "ok": bool(ok),
        "denied": bool(denied),
        "replay": bool(replay),
        "phase": phase,
        "output": output,
        "receipt": receipt,
        "receipt_id": receipt_id,
        "error": error,
        "decision": decision,
        "reason": reason,
        "policy": policy,
        "record_error": record_error,
        "journal_failed": bool(journal_failed),
        "receipt_store_error": receipt_store_error,
        "approval_id": approval_id,
        "approval_status": approval_status,
    }


def _replay(existing: dict, run_id: str, step_id: str, tool: str) -> dict:
    output, receipt, receipt_id, record_error = _unwrap(existing.get("output"))
    if not receipt_id:
        receipt_id = existing.get("receipt_id")
    if not existing.get("ok"):
        return _result(
            run_id=run_id, step_id=step_id, tool=tool, ok=False, replay=True,
            phase="replay", receipt=receipt, receipt_id=receipt_id,
            error=existing.get("error") or "unknown error",
            record_error=record_error, journal_failed=True)
    return _result(
        run_id=run_id, step_id=step_id, tool=tool, ok=True, replay=True,
        phase="replay", output=output, receipt=receipt, receipt_id=receipt_id,
        record_error=record_error)


def run_tool_journaled(run_id, tool, args, fn, *, guard_authorize=None,
                       guard_record=None, policy_check=None, step_id=None,
                       sid="", name=None, parent_id=None, code_version=None,
                       raise_on_error=False, approval_id=None,
                       approval_create=None, approval_status=None,
                       approval_consume=None):
    """Run one tool call through policy -> SIGIL authorize -> journal -> record.

    Returns a result dict. On replay of a completed step it returns the recorded
    output and receipt without invoking policy, authorize, ``fn`` or record.
    """
    if not callable(fn):
        raise TypeError("fn must be callable")
    if not run_id:
        raise J.JournalError("run_id is required")
    tool = str(tool or "")
    args = {} if args is None else args
    payload = {"tool": tool, "args": args}
    input_hash = _input_hash(payload)
    step_id = str(step_id) if step_id else "%s:%s" % (tool, input_hash)

    existing = _find_step(run_id, step_id)
    if existing is not None:
        if existing.get("input_hash") != input_hash:
            raise J.JournalConflict(
                "step %s already ran with different input" % step_id)
        return _replay(existing, run_id, step_id, tool)

    denied = _policy_denied(policy_check, tool, args)
    if denied is not None:
        if denied.get("decision") == "ask":
            gate = _approval_gate(
                denied.get("policy") or {"decision": "ask", "reason": denied.get("reason")},
                tool, args, run_id, step_id, approval_id,
                approval_create, approval_status, approval_consume)
            if gate is not None:
                return _result(
                    run_id=run_id, step_id=step_id, tool=tool, ok=False,
                    denied=True, phase=gate.get("phase", "approval"),
                    error=gate.get("error"), decision=gate.get("decision", "ask"),
                    reason=gate.get("reason"), policy=gate.get("policy"),
                    approval_id=gate.get("approval_id"),
                    approval_status=gate.get("approval_status"))
        else:
            return _result(
                run_id=run_id, step_id=step_id, tool=tool, ok=False, denied=True,
                phase=denied["phase"], error=denied.get("error"),
                decision=denied.get("decision"), reason=denied.get("reason"),
                policy=denied.get("policy"))

    ctx, denied = _authorize(guard_authorize, tool, args, sid)
    if denied is not None:
        return _result(
            run_id=run_id, step_id=step_id, tool=tool, ok=False, denied=True,
            phase=denied["phase"], error=denied.get("error"),
            reason=denied.get("reason"), policy=denied.get("policy"))

    holder = {"receipt_id": None, "ran": False}

    def _run():
        output = fn()
        receipt, receipt_id, record_error = _record(guard_record, ctx, output)
        holder["receipt_id"] = receipt_id
        holder["ran"] = True
        return _wrap(output, receipt, receipt_id, record_error)

    try:
        value = J.step(run_id, step_id, _run, input=payload,
                       name=name or tool or step_id, parent_id=parent_id,
                       code_version=code_version)
    except J.JournalConflict:
        raise
    except Exception as exc:
        if raise_on_error:
            raise
        if isinstance(exc, J.JournalStepFailed):
            return _result(
                run_id=run_id, step_id=step_id, tool=tool, ok=False,
                replay=True, phase="replay", error=exc.error,
                journal_failed=True)
        return _result(
            run_id=run_id, step_id=step_id, tool=tool, ok=False,
            phase="execute", error="%s: %s" % (type(exc).__name__, exc))

    output, receipt, wrapped_receipt_id, record_error = _unwrap(value)
    receipt_id = holder["receipt_id"] or wrapped_receipt_id
    replay = not holder["ran"]
    store_error = None
    if holder["ran"] and receipt_id:
        store_error = _set_receipt(run_id, step_id, receipt_id)
    return _result(
        run_id=run_id, step_id=step_id, tool=tool, ok=True, replay=replay,
        phase="replay" if replay else "execute", output=output,
        receipt=receipt, receipt_id=receipt_id, record_error=record_error,
        receipt_store_error=store_error)
