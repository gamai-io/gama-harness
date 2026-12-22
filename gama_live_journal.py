"""Session-scoped live journal wrapper for GAMA tool calls (prototype).

This module is a **design/prototype**. It is not imported by ``gama_harness.py``
and it does not change any live service. A caller that wants to use it must
inject every gate explicitly:

    policy_check   -> gama_policy.check
    authorize      -> gama_sigil_guard.authorize
    record         -> gama_sigil_guard.record
    approval_create-> gama_approval.create_request
    approval_status-> gama_approval.status
    approval_consume-> gama_approval.consume_approved

``wrap_tool_call`` runs one tool call through:

1. session -> durable ``run_id`` (``sess-<sha256(sid)[:24]>`` by default),
2. replay preflight (``step_id`` defaults to ``tool:sha256(canonical args)``),
3. injected policy preflight,
4. injected one-shot approval gate for policy ``ask``,
5. injected SIGIL authorize (or a caller-supplied ``auth_ctx``),
6. durable journal step, real call, injected SIGIL record,
7. receipt id mirrored onto the journal row.

Completed steps replay from the journal without invoking policy, approval,
authorize, ``fn`` or record. Explicit ``mode="replay"`` never invokes ``fn`` and
returns a miss instead of executing when the step is absent.

Design constraints:

* no imports of ``gama_harness``, ``gama_policy``, ``gama_sigil_guard`` or
  ``gama_approval`` at module load; all gates are callables,
* only the public ``gama_journal`` API plus one direct ``receipt_id`` UPDATE,
* no network calls, no approval notifications, no service restart.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import sqlite3

import gama_journal as J

_MARK = "__gama_live_journal_v1__"
_MODES = ("execute", "replay")
_APPROVED = ("approved", "approve", "ok", "allowed")


class LiveJournalError(J.JournalError):
    pass


def _canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), default=str)


def _session_hash(sid) -> str:
    return hashlib.sha256(str(sid or "").encode("utf-8")).hexdigest()


def session_run_id(sid) -> str:
    """Deterministic run id for a session; the raw sid is never stored."""
    if not str(sid or ""):
        raise LiveJournalError("sid is required to derive a session run_id")
    return "sess-" + _session_hash(sid)[:24]


def _input_hash(payload) -> str:
    fn = getattr(J, "_hash", None)
    if callable(fn):
        return fn(payload)
    return hashlib.sha256(_canon(payload).encode("utf-8")).hexdigest()


def _default_step_id(tool: str, args) -> str:
    return "%s:%s" % (tool, _input_hash({"tool": tool, "args": args}))


def _find_step(run_id: str, step_id: str) -> dict | None:
    for row in J.steps(run_id):
        if row.get("step_id") == step_id:
            return row
    return None


def _ensure_run(sid, run_id, workflow: str, version: str | None) -> str:
    if not run_id:
        run_id = session_run_id(sid)
    shash = _session_hash(sid) if str(sid or "") else None
    existing = J.get_run(run_id)
    if existing is not None:
        meta = existing.get("meta") or {}
        old = meta.get("session_hash") if isinstance(meta, dict) else None
        if shash and old and old != shash:
            raise LiveJournalError(
                "run %s belongs to a different session" % run_id)
        return run_id
    meta = {"live_journal": "v1"}
    if shash:
        meta["session_hash"] = shash
    try:
        J.begin_run(workflow, version, meta=meta, run_id=run_id)
    except Exception:
        if J.get_run(run_id) is None:
            raise
    return run_id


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


def _policy_gate(policy_check, tool, args) -> dict | None:
    """Return a denial dict, or None to continue. Fails closed."""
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


def _approved_state(value) -> bool:
    if value is True:
        return True
    if isinstance(value, str):
        return value.strip().lower() in _APPROVED
    return False


def _approval_denied(message, *, approval_id=None, approval_status=None,
                     reason="approval required", policy=None):
    return {"phase": "approval", "decision": "ask", "reason": reason,
            "policy": policy, "error": message,
            "approval_id": str(approval_id) if approval_id else None,
            "approval_status": approval_status, "approval_consumed": False}


def _approval_gate(policy, tool, args, run_id, step_id, *,
                   approval_id, approval_create, approval_status,
                   approval_consume) -> dict | None:
    """Handle policy ``ask``. Return None to continue, or a denial dict.

    One-shot semantics: the preferred path is ``approval_consume(tool, args,
    run_id)`` which atomically consumes an already-approved request. If an
    explicit ``approval_id`` is supplied it is first checked with
    ``approval_status``; when ``approval_consume`` is also supplied the consumed
    id must match the explicit id.
    """
    reason = (policy or {}).get("reason") or "approval required"

    if not approval_id and callable(approval_consume):
        try:
            consumed = approval_consume(tool, args, run_id)
        except Exception as exc:
            return _approval_denied(
                "approval consume failed: %s" % str(exc)[:200],
                reason=reason, policy=policy)
        if consumed:
            return {"phase": "approval", "decision": "ask",
                    "reason": reason, "policy": policy,
                    "ok": True, "approval_id": str(consumed),
                    "approval_status": "consumed", "approval_consumed": True}

    if approval_id:
        try:
            state = approval_status(approval_id) if callable(approval_status) else None
        except Exception as exc:
            return _approval_denied(
                "approval check failed: %s" % str(exc)[:200],
                approval_id=approval_id, reason=reason, policy=policy)
        if not _approved_state(state):
            return _approval_denied(
                "approval %s: %s" % (approval_id, state),
                approval_id=approval_id, approval_status=state,
                reason=reason, policy=policy)
        consumed = False
        if callable(approval_consume):
            try:
                used = approval_consume(tool, args, run_id)
            except Exception as exc:
                return _approval_denied(
                    "approval consume failed: %s" % str(exc)[:200],
                    approval_id=approval_id, approval_status=state,
                    reason=reason, policy=policy)
            if not used:
                return _approval_denied(
                    "approval %s is not consumable (one-shot already used)"
                    % approval_id,
                    approval_id=approval_id, approval_status=state,
                    reason=reason, policy=policy)
            if str(used) != str(approval_id):
                return _approval_denied(
                    "approval mismatch: checked %s but consumed %s"
                    % (approval_id, used),
                    approval_id=approval_id, approval_status=state,
                    reason=reason, policy=policy)
            consumed = True
        return {"phase": "approval", "decision": "ask", "reason": reason,
                "policy": policy, "ok": True,
                "approval_id": str(approval_id),
                "approval_status": "consumed" if consumed else state,
                "approval_consumed": consumed}

    if callable(approval_create):
        try:
            aid = approval_create(tool, args, reason, run_id, step_id)
        except Exception as exc:
            return _approval_denied(
                "approval create failed: %s" % str(exc)[:200],
                reason=reason, policy=policy)
        return _approval_denied(
            "approval required: %s" % aid, approval_id=aid,
            approval_status="pending", reason=reason, policy=policy)

    return _approval_denied("policy ask: %s" % reason, reason=reason,
                            policy=policy)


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


def _authorize_gate(authorize, auth_ctx, tool, args, sid) -> tuple:
    if auth_ctx is not None:
        if isinstance(auth_ctx, dict) and auth_ctx.get("denied"):
            return None, {"phase": "authorize",
                          "error": str(auth_ctx.get("err")
                                       or "authorize denied")[:300],
                          "reason": auth_ctx.get("reason"),
                          "policy": auth_ctx.get("policy"),
                          "approval_id": auth_ctx.get("approval_id"),
                          "approval_status": auth_ctx.get("approval_status")}
        return auth_ctx, None
    if authorize is None:
        return None, None
    try:
        ctx = _call_authorize(authorize, tool, args, sid)
    except Exception as exc:
        return None, {"phase": "authorize",
                      "error": "authorize failed: %s" % str(exc)[:200]}
    if isinstance(ctx, dict) and ctx.get("denied"):
        return None, {"phase": "authorize",
                      "error": str(ctx.get("err")
                                   or "authorize denied")[:300],
                      "reason": ctx.get("reason"),
                      "policy": ctx.get("policy"),
                      "approval_id": ctx.get("approval_id"),
                      "approval_status": ctx.get("approval_status")}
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


def _record_gate(record, ctx, output) -> tuple:
    if record is None or ctx is None:
        return None, None, None
    try:
        receipt = _call_record(record, ctx, output)
    except Exception as exc:
        return None, None, "guard record failed: %s" % str(exc)[:200]
    rid = _receipt_id(receipt)
    if (isinstance(receipt, dict) and receipt.get("error")
            and not receipt.get("receipt") and not rid):
        return None, None, str(receipt.get("error"))[:200]
    return receipt, rid, None


def _wrap(output, receipt, receipt_id, record_error, approval):
    return {_MARK: 1, "output": output, "receipt": receipt,
            "receipt_id": receipt_id, "record_error": record_error,
            "approval": approval}


def _unwrap(value):
    if isinstance(value, dict) and value.get(_MARK) == 1:
        return (value.get("output"), value.get("receipt"),
                value.get("receipt_id"), value.get("record_error"),
                value.get("approval"))
    return value, None, None, None, None


def _result(*, run_id, session_hash, tool, step_id, ok, mode, denied=False,
            replay=False, replay_miss=False, phase="execute", output=None,
            receipt=None, receipt_id=None, error=None, decision=None,
            reason=None, policy=None, record_error=None, journal_failed=False,
            receipt_store_error=None, approval_id=None, approval_status=None,
            approval_consumed=False):
    return {
        "run_id": run_id,
        "session_hash": session_hash,
        "tool": tool,
        "step_id": step_id,
        "ok": bool(ok),
        "denied": bool(denied),
        "replay": bool(replay),
        "replay_miss": bool(replay_miss),
        "phase": phase,
        "mode": mode,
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
        "approval_consumed": bool(approval_consumed),
    }


def _replay(existing: dict, *, run_id, session_hash, tool, step_id, mode):
    output, receipt, receipt_id, record_error, approval = _unwrap(
        existing.get("output"))
    if not receipt_id:
        receipt_id = existing.get("receipt_id")
    approval = approval if isinstance(approval, dict) else {}
    if not existing.get("ok"):
        return _result(
            run_id=run_id, session_hash=session_hash, tool=tool,
            step_id=step_id, ok=False, mode=mode, replay=True,
            phase="replay", receipt=receipt, receipt_id=receipt_id,
            error=existing.get("error") or "unknown error",
            record_error=record_error, journal_failed=True,
            approval_id=approval.get("approval_id"),
            approval_status=approval.get("approval_status"),
            approval_consumed=bool(approval.get("approval_consumed")))
    return _result(
        run_id=run_id, session_hash=session_hash, tool=tool, step_id=step_id,
        ok=True, mode=mode, replay=True, phase="replay", output=output,
        receipt=receipt, receipt_id=receipt_id, record_error=record_error,
        approval_id=approval.get("approval_id"),
        approval_status=approval.get("approval_status"),
        approval_consumed=bool(approval.get("approval_consumed")))


def wrap_tool_call(sid, tool, args, fn, *, run_id=None, step_id=None,
                   mode="execute", policy_check=None, authorize=None,
                   auth_ctx=None, record=None, approval_id=None,
                   approval_create=None, approval_status=None,
                   approval_consume=None, name=None, parent_id=None,
                   code_version=None, run_workflow="live-tool",
                   run_version=None, raise_on_error=False):
    """Run one tool call through the session journal and injected gates.

    ``fn`` is a zero-argument callable that performs the real side effect (bind
    ``args`` in the closure). ``args`` is used for hashing and for the injected
    policy/approval/authorize callbacks, not passed to ``fn``.

    ``mode="execute"`` (default) executes a missing step and replays a recorded
    one. ``mode="replay"`` never executes: a missing step returns
    ``ok=False, replay=True, replay_miss=True`` without calling any gate.
    """
    if not callable(fn):
        raise TypeError("fn must be callable")
    mode = str(mode or "execute").strip().lower()
    if mode not in _MODES:
        raise LiveJournalError("mode must be one of %s" % (", ".join(_MODES)))
    if not str(sid or "") and not run_id:
        raise LiveJournalError("sid or run_id is required")
    tool = str(tool or "")
    args = {} if args is None else args
    shash = _session_hash(sid) if str(sid or "") else None

    payload = {"tool": tool, "args": args}
    input_hash = _input_hash(payload)
    step_id = str(step_id) if step_id else _default_step_id(tool, args)

    if mode == "replay":
        if not run_id:
            run_id = session_run_id(sid)
        run = J.get_run(run_id)
        if run is None:
            return _result(
                run_id=run_id, session_hash=shash, tool=tool, step_id=step_id,
                ok=False, mode=mode, replay=True, replay_miss=True,
                phase="replay", error="no recorded step %s" % step_id)
        meta = run.get("meta") or {}
        old = meta.get("session_hash") if isinstance(meta, dict) else None
        if shash and old and old != shash:
            raise LiveJournalError(
                "run %s belongs to a different session" % run_id)
    else:
        run_id = _ensure_run(sid, run_id, run_workflow, run_version)

    existing = _find_step(run_id, step_id)
    if existing is not None:
        if existing.get("input_hash") != input_hash:
            raise J.JournalConflict(
                "step %s already ran with different input" % step_id)
        return _replay(existing, run_id=run_id, session_hash=shash, tool=tool,
                       step_id=step_id, mode=mode)

    if mode == "replay":
        return _result(
            run_id=run_id, session_hash=shash, tool=tool, step_id=step_id,
            ok=False, mode=mode, replay=True, replay_miss=True,
            phase="replay", error="no recorded step %s" % step_id)

    denied = _policy_gate(policy_check, tool, args)
    approval = {}
    if denied is not None:
        if denied.get("decision") == "ask":
            gate = _approval_gate(
                denied.get("policy") or {"decision": "ask",
                                         "reason": denied.get("reason")},
                tool, args, run_id, step_id, approval_id=approval_id,
                approval_create=approval_create,
                approval_status=approval_status,
                approval_consume=approval_consume)
            if gate is not None and not gate.get("ok"):
                return _result(
                    run_id=run_id, session_hash=shash, tool=tool,
                    step_id=step_id, ok=False, mode=mode, denied=True,
                    phase=gate.get("phase", "approval"),
                    error=gate.get("error"), decision="ask",
                    reason=gate.get("reason"), policy=gate.get("policy"),
                    approval_id=gate.get("approval_id"),
                    approval_status=gate.get("approval_status"),
                    approval_consumed=gate.get("approval_consumed", False))
            if gate is not None and gate.get("ok"):
                approval = gate
        else:
            return _result(
                run_id=run_id, session_hash=shash, tool=tool,
                step_id=step_id, ok=False, mode=mode, denied=True,
                phase=denied["phase"], error=denied.get("error"),
                decision=denied.get("decision"), reason=denied.get("reason"),
                policy=denied.get("policy"),
                approval_id=denied.get("approval_id"),
                approval_status=denied.get("approval_status"))

    ctx, denied2 = _authorize_gate(authorize, auth_ctx, tool, args, sid)
    if denied2 is not None:
        return _result(
            run_id=run_id, session_hash=shash, tool=tool, step_id=step_id,
            ok=False, mode=mode, denied=True, phase=denied2["phase"],
            error=denied2.get("error"), reason=denied2.get("reason"),
            policy=denied2.get("policy"),
            approval_id=denied2.get("approval_id"),
            approval_status=denied2.get("approval_status"))

    holder = {"receipt_id": None, "ran": False, "approval": approval or None}

    def _run():
        output = fn()
        receipt, rid, record_error = _record_gate(record, ctx, output)
        holder["receipt_id"] = rid
        holder["ran"] = True
        return _wrap(output, receipt, rid, record_error, holder["approval"])

    try:
        value = J.step(run_id, step_id, _run, input=payload,
                       name=name or tool or step_id, parent_id=parent_id,
                       code_version=code_version)
    except J.JournalConflict:
        raise
    except J.JournalStepFailed as exc:
        return _result(
            run_id=run_id, session_hash=shash, tool=tool, step_id=step_id,
            ok=False, mode=mode, replay=True, phase="replay",
            error=exc.error, journal_failed=True)
    except Exception as exc:
        if raise_on_error:
            raise
        return _result(
            run_id=run_id, session_hash=shash, tool=tool, step_id=step_id,
            ok=False, mode=mode, phase="execute",
            error="%s: %s" % (type(exc).__name__, exc))

    output, receipt, wrapped_rid, record_error, wrapped_approval = _unwrap(value)
    rid = holder["receipt_id"] or wrapped_rid
    replay = not holder["ran"]
    store_error = None
    if holder["ran"] and rid:
        store_error = _set_receipt(run_id, step_id, rid)
    approval = wrapped_approval if isinstance(wrapped_approval, dict) else {}
    return _result(
        run_id=run_id, session_hash=shash, tool=tool, step_id=step_id,
        ok=True, mode=mode, replay=replay,
        phase="replay" if replay else "execute", output=output,
        receipt=receipt, receipt_id=rid, record_error=record_error,
        receipt_store_error=store_error,
        approval_id=approval.get("approval_id"),
        approval_status=approval.get("approval_status"),
        approval_consumed=bool(approval.get("approval_consumed")))
