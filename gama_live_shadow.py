"""Fail-open SHADOW journal for live harness tool calls (observe only).

Every call still executes the real function exactly once and returns its exact
result object unchanged. The shadow journal records only metadata:

* tool name,
* number of argument keys,
* SHA-256 of the canonical arguments,
* SHA-256 and Python type of the result,
* ok flag and elapsed milliseconds.

Raw arguments, raw output and raw session ids are **never** written to the
journal, so secrets cannot leak through it.

On error only the exception **type** is stored by default; the truncated
message is included only when ``GAMA_LIVE_SHADOW_ERROR_DETAIL=1``.

The journal write happens synchronously after the tool returns, so a slow or
locked journal DB can add delay (it never changes the result). ``_conn`` honours
``GAMA_JOURNAL_TIMEOUT`` (seconds, default 30) to bound that wait.

Any journal/DB failure is swallowed and reported as one short stderr line; the
tool result is never blocked, delayed into failure, or altered.

This module is imported lazily by the harness only when ``GAMA_LIVE_SHADOW`` is
enabled, so the default path is unchanged.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
import uuid

import gama_journal as J

FLAG_ENV = "GAMA_LIVE_SHADOW"
TOOLS_ENV = "GAMA_LIVE_SHADOW_TOOLS"
SID_ENV = "GAMA_LIVE_SHADOW_SID"
ERROR_DETAIL_ENV = "GAMA_LIVE_SHADOW_ERROR_DETAIL"
RUN_PREFIX = "shadow-sess-"
WORKFLOW = "live-shadow"
STEP_PREFIX = "shadow"
_TRUTHY = ("1", "true", "yes", "on")
_PROCESS_NAMESPACE = None


def _truthy(value) -> bool:
    return str(value or "").strip().lower() in _TRUTHY


def enabled() -> bool:
    """``GAMA_LIVE_SHADOW`` master switch; default off."""
    return _truthy(os.environ.get(FLAG_ENV, "0"))


def allowlist() -> set:
    """Comma separated ``GAMA_LIVE_SHADOW_TOOLS`` allowlist (empty = all)."""
    raw = os.environ.get(TOOLS_ENV, "")
    return {part.strip() for part in str(raw).split(",") if part.strip()}


def tool_allowed(name) -> bool:
    allowed = allowlist()
    return not allowed or str(name) in allowed


def _process_namespace() -> str:
    """Random per-process session namespace, generated once per process.

    Used only when ``GAMA_LIVE_SHADOW_SID`` is absent so that separate processes
    are not merged under ``sha256("")``. The value itself is never stored; it is
    only hashed into ``run_id``.
    """
    global _PROCESS_NAMESPACE
    if _PROCESS_NAMESPACE is None:
        _PROCESS_NAMESPACE = "proc-%d-%s" % (os.getpid(), uuid.uuid4().hex)
    return _PROCESS_NAMESPACE


def _sid() -> str:
    explicit = os.environ.get(SID_ENV, "")
    if explicit:
        return explicit
    return _process_namespace()


def session_run_id(sid=None) -> str:
    """Deterministic run id; the raw sid is only hashed, never stored.

    An explicit ``sid`` (argument or ``GAMA_LIVE_SHADOW_SID``) is stable across
    processes. Without one, a random per-process namespace is used, so two
    processes never share a run id.
    """
    sid = _sid() if sid is None else sid
    digest = hashlib.sha256(str(sid or "").encode("utf-8")).hexdigest()
    return RUN_PREFIX + digest[:24]


def _error_detail_enabled() -> bool:
    return _truthy(os.environ.get(ERROR_DETAIL_ENV, "0"))


def _error_text(exc) -> str:
    """Exception type only by default; truncated message when detail is on."""
    name = type(exc).__name__
    if not _error_detail_enabled():
        return name
    try:
        message = str(exc)
    except Exception:
        message = ""
    return "%s: %s" % (name, message[:300])


def _canon(obj) -> str:
    try:
        return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                          separators=(",", ":"), default=str)
    except Exception:
        return repr(obj)


def _sha256(obj) -> str:
    return hashlib.sha256(_canon(obj).encode("utf-8")).hexdigest()


def _arg_keys(args) -> int:
    return len(args) if isinstance(args, dict) else 0


def _meta_input(name, args) -> dict:
    """Hash-only input descriptor; the raw arguments are never returned."""
    return {
        "tool": str(name),
        "arg_keys": _arg_keys(args),
        "args_sha256": _sha256({} if args is None else args),
    }


def _meta_output(value) -> dict:
    """Hash/type-only output descriptor; the raw output is never returned."""
    return {
        "output_sha256": _sha256(value),
        "output_type": type(value).__name__,
    }


def _warn(message) -> None:
    try:
        sys.stderr.write("gama_live_shadow: %s\n" % str(message)[:240])
    except Exception:
        pass


def _record(run_id, step_id, *, name, args, output=None, error=None,
            ok=True, ms=0.0) -> None:
    J.ensure_run(run_id, workflow=WORKFLOW, meta={"shadow": "v1"})
    J.record_completed(
        run_id, step_id,
        input=_meta_input(name, args),
        output=_meta_output(output) if ok else None,
        error=error, ok=ok, ms=ms, name=str(name))


def _step_id(name) -> str:
    return "%s:%s:%s" % (STEP_PREFIX, str(name), uuid.uuid4().hex)


def shadow_exec(name, args, fn):
    """Execute ``fn`` exactly once and best-effort journal metadata.

    Returns the exact object returned by ``fn`` (identity preserved). When the
    flag is off or the tool is not allowlisted, ``fn`` is called directly and
    nothing is written. An exception is journaled best-effort and re-raised as
    the same exception object.
    """
    if not enabled() or not tool_allowed(name):
        return fn()
    run_id = session_run_id()
    step_id = _step_id(name)
    started = time.time()
    try:
        result = fn()
    except BaseException as exc:
        ms = (time.time() - started) * 1000.0
        try:
            _record(run_id, step_id, name=name, args=args, output=None,
                    error=_error_text(exc), ok=False, ms=ms)
        except BaseException as jexc:
            _warn("journal error ignored: %s" % type(jexc).__name__)
        raise
    ms = (time.time() - started) * 1000.0
    try:
        _record(run_id, step_id, name=name, args=args, output=result,
                ok=True, ms=ms)
    except BaseException as jexc:
        _warn("journal error ignored: %s" % type(jexc).__name__)
    return result
