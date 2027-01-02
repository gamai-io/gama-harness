# -*- coding: utf-8 -*-
"""Pure, stdlib-only loop reliability guards (batch 177 part B).

This module has no dependency on the agent loop or any provider.  It only
fingerprints tool calls/results, tracks consecutive no-progress repetitions
per turn and returns a small decision object that the agent loop can act on.

Policy (defaults, configurable via environment):

* ``GAMA_DOOM_GUARD``          -- ``1`` (default) enables the guard; ``0`` disables.
* ``GAMA_DOOM_NUDGE_N``        -- 3rd consecutive identical call+result -> nudge (0 disables).
* ``GAMA_DOOM_STOP_N``         -- 6th consecutive identical call+result -> stop (0 disables).
* ``GAMA_ERROR_NUDGE_N``       -- 3rd consecutive same tool error -> nudge (0 disables).
* ``GAMA_ERROR_STOP_N``        -- 6th consecutive same tool error -> stop (0 disables).

A repeated call whose result signature changes (productive polling/retry) resets
the doomed streak, so legitimate repeated calls are never stopped by default.

Task-specific nudge gating (``GAMA_LOOP_NUDGES``):

* ``auto`` (default) / ``on`` -- keep the existing loop behaviour (nudges enabled).
* ``off`` / ``0`` / ``false`` / ``no`` -- disable task-specific hill-climb,
  confidence/todo and verification nudges for predictable runs.

Safety nudges (doom-loop, repeated-error, readonly/deadline/empty/promise/
persistent) are not controlled by ``GAMA_LOOP_NUDGES``.
"""
from dataclasses import dataclass
import hashlib
import json
import os

DEFAULT_DOOM_NUDGE_N = 3
DEFAULT_DOOM_STOP_N = 6
DEFAULT_ERROR_NUDGE_N = 3
DEFAULT_ERROR_STOP_N = 6
_FP_LEN = 16

_FALSE_VALUES = ("0", "false", "off", "no", "disabled", "none")
_TRUE_VALUES = ("1", "true", "on", "yes", "enabled")


def _parse_bool(raw, default=True):
    if raw is None:
        return bool(default)
    s = str(raw).strip().lower()
    if not s:
        return bool(default)
    if s in _FALSE_VALUES:
        return False
    if s in _TRUE_VALUES:
        return True
    return bool(default)


def _parse_int(raw, default):
    if raw is None:
        return int(default)
    try:
        s = str(raw).strip()
        if not s:
            return int(default)
        return int(s)
    except Exception:
        return int(default)


def _env(env=None):
    return os.environ if env is None else env


def _env_bool(name, default, env=None):
    return _parse_bool(_env(env).get(name), default)


def _env_int(name, default, env=None):
    return _parse_int(_env(env).get(name), default)


def loop_nudges_enabled(kind="", env=None, code_task=None, model=None):
    """Return True when task-specific loop nudges for ``kind`` are enabled.

    ``GAMA_LOOP_NUDGES=auto`` (default) preserves the legacy behaviour (True).
    ``on`` is the same.  ``off`` disables task-specific nudges.  The extra
    ``code_task``/``model`` arguments are accepted for future profile-based
    selection but currently intentionally do not change the default.
    """
    raw = str(_env(env).get("GAMA_LOOP_NUDGES", "auto") or "auto").strip().lower()
    if raw in _FALSE_VALUES:
        return False
    # "auto", "on", "1", "true", "yes" and unknown values keep existing behaviour
    return True


def _canonical_args(args):
    if args is None:
        args = {}
    if isinstance(args, str):
        try:
            args = json.loads(args or "{}")
        except Exception:
            pass
    try:
        return json.dumps(args, sort_keys=True, ensure_ascii=False,
                          separators=(",", ":"), default=str)
    except Exception:
        try:
            return repr(args)
        except Exception:
            return ""


def _hash(text, length=_FP_LEN):
    h = hashlib.sha256(str(text or "").encode("utf-8", "replace")).hexdigest()
    try:
        n = max(4, min(64, int(length or _FP_LEN)))
    except Exception:
        n = _FP_LEN
    return h[:n]


def tool_call_fingerprint(name, args=None, length=_FP_LEN):
    """Stable fingerprint of a tool call: name + normalized sorted-args JSON hash."""
    raw = "%s|%s" % (str(name or ""), _canonical_args(args))
    return _hash(raw, length)


def call_fingerprint(name, args=None, length=_FP_LEN):
    """Alias for :func:`tool_call_fingerprint`."""
    return tool_call_fingerprint(name, args, length=length)


def _result_rc(result):
    if not isinstance(result, dict):
        return None
    rc = result.get("rc")
    if rc is None and isinstance(result.get("meta"), dict):
        rc = result["meta"].get("rc")
    return rc


def _result_output(result):
    if not isinstance(result, dict):
        return str(result if result is not None else "")
    for key in ("output", "out", "stdout"):
        val = result.get(key)
        if val not in (None, ""):
            return str(val)
    meta = result.get("meta")
    if isinstance(meta, dict):
        for key in ("output", "out"):
            if meta.get(key) not in (None, ""):
                return str(meta.get(key))
    return ""


def result_fingerprint(result, length=_FP_LEN):
    """Stable fingerprint of a tool outcome (ok/error/rc/output).

    Output changes produce a different fingerprint, which is how the guard
    distinguishes productive repetitions (e.g. polling a job) from a doom loop.
    """
    if isinstance(result, dict):
        try:
            # Fingerprint the full canonical result so productive fields such as
            # data/items/job_id/count changes reset the streak (not only output).
            raw = json.dumps(result, sort_keys=True, ensure_ascii=False,
                             separators=(",", ":"), default=str)
        except Exception:
            raw = "%s|%s|%s|%s" % (
                result.get("ok"), result.get("error"), _result_rc(result),
                _result_output(result))
    else:
        try:
            raw = json.dumps({"value": result}, sort_keys=True, ensure_ascii=False,
                             separators=(",", ":"), default=str)
        except Exception:
            raw = str(result)
    return _hash(raw, length)


def result_is_error(result):
    """True when a tool result represents a failure (not approval-gated)."""
    if not isinstance(result, dict):
        return False
    if result.get("needs_approval") or result.get("approval_id") or result.get("_approval_id"):
        return False
    if str(result.get("gate") or "") == "approval":
        return False
    if result.get("ok") is False:
        return True
    if str(result.get("error") or "").strip():
        return True
    rc = _result_rc(result)
    if rc not in (None, "", 0, "0", "None"):
        return True
    return False


def tool_error_fingerprint(name, result, length=_FP_LEN):
    """Fingerprint of a repeated tool error (tool + error/rc or failing output)."""
    if isinstance(result, dict):
        err = str(result.get("error") or "").strip()
        rc = _result_rc(result)
        out = _result_output(result)
        basis = err[:300] if err else out[:500]
        raw = "%s|%s|%s" % (str(name or ""), "" if rc is None else str(rc), basis)
    else:
        raw = "%s|%s" % (str(name or ""), str(result))
    return _hash(raw, length)


@dataclass
class LoopGuardDecision:
    """Result of one :meth:`LoopGuard.observe` call."""

    action: str = "ok"          # ok | nudge | stop
    reason: str = ""            # doom_loop | repeated_tool_errors
    text: str = ""
    streak: int = 0
    error_streak: int = 0
    call_sig: str = ""
    result_sig: str = ""
    error_sig: str = ""
    tool: str = ""
    disabled: bool = False

    @property
    def nudge(self):
        return self.action == "nudge"

    @property
    def stop(self):
        return self.action == "stop"

    @property
    def should_nudge(self):
        return self.action == "nudge"

    @property
    def should_stop(self):
        return self.action == "stop"

    def to_dict(self):
        return {
            "action": self.action, "reason": self.reason, "text": self.text,
            "streak": self.streak, "error_streak": self.error_streak,
            "call_sig": self.call_sig, "result_sig": self.result_sig,
            "error_sig": self.error_sig, "tool": self.tool,
            "disabled": self.disabled,
        }


def doom_nudge_text(tool, streak, call_sig="", result_sig="", stop_n=0):
    where = ""
    if call_sig or result_sig:
        where = " (call=%s result=%s)" % (call_sig or "-", result_sig or "-")
    tail = ""
    if stop_n and int(stop_n) > 0:
        tail = " After %d identical no-progress calls the loop will be stopped." % int(stop_n)
    return (
        "DOOM_LOOP_NUDGE: the same tool call '%s' has repeated %d times with the same "
        "result and no progress%s. Change the arguments/approach or use a different "
        "tool; do not repeat the identical call unchanged.%s"
        % (str(tool or "tool")[:80], int(streak), where, tail)
    )


def error_nudge_text(tool, streak, error_sig="", stop_n=0):
    where = (" (error=%s)" % error_sig) if error_sig else ""
    tail = ""
    if stop_n and int(stop_n) > 0:
        tail = " After %d consecutive identical failures the loop will be stopped." % int(stop_n)
    return (
        "REPEATED_TOOL_ERROR_NUDGE: tool '%s' failed %d times in a row with the same "
        "error signature%s. Diagnose the root cause and change the arguments/approach "
        "instead of retrying the same failing call.%s"
        % (str(tool or "tool")[:80], int(streak), where, tail)
    )


def doom_stop_text(tool, streak, stop_n, reason="doom_loop"):
    limit = int(stop_n) if stop_n else int(streak)
    return (
        "Stopped (%s): no progress after %d repeated tool calls (limit %d). "
        "Last tool call: '%s' produced the same result again, so continuing would only "
        "repeat the same failing loop. Change the approach or arguments."
        % (str(reason or "doom_loop"), int(streak), limit, str(tool or "tool")[:80])
    )


class LoopGuard:
    """Per-turn tracker for identical no-progress tool calls and repeated errors."""

    def __init__(self, enabled=True, nudge_n=DEFAULT_DOOM_NUDGE_N,
                 stop_n=DEFAULT_DOOM_STOP_N,
                 error_nudge_n=DEFAULT_ERROR_NUDGE_N,
                 error_stop_n=DEFAULT_ERROR_STOP_N):
        self.enabled = bool(enabled)
        self.nudge_n = max(0, _parse_int(nudge_n, DEFAULT_DOOM_NUDGE_N))
        self.stop_n = max(0, _parse_int(stop_n, DEFAULT_DOOM_STOP_N))
        self.error_nudge_n = max(0, _parse_int(error_nudge_n, DEFAULT_ERROR_NUDGE_N))
        self.error_stop_n = max(0, _parse_int(error_stop_n, DEFAULT_ERROR_STOP_N))
        self.reset()

    @classmethod
    def from_env(cls, env=None):
        env = _env(env)
        return cls(
            enabled=_env_bool("GAMA_DOOM_GUARD", True, env),
            nudge_n=_env_int("GAMA_DOOM_NUDGE_N", DEFAULT_DOOM_NUDGE_N, env),
            stop_n=_env_int("GAMA_DOOM_STOP_N", DEFAULT_DOOM_STOP_N, env),
            error_nudge_n=_env_int("GAMA_ERROR_NUDGE_N", DEFAULT_ERROR_NUDGE_N, env),
            error_stop_n=_env_int("GAMA_ERROR_STOP_N", DEFAULT_ERROR_STOP_N, env),
        )

    def reset(self):
        self.calls = 0
        self.last_call_sig = None
        self.last_result_sig = None
        self.streak = 0
        self.max_streak = 0
        self.progress_resets = 0
        self.last_error_sig = None
        self.error_streak = 0
        self.max_error_streak = 0
        self.nudges = 0
        self.stops = 0
        self.last_decision = None

    @staticmethod
    def result_signature(result):
        return result_fingerprint(result)

    @staticmethod
    def call_signature(name, args=None):
        return tool_call_fingerprint(name, args)

    def observe(self, name, args=None, result=None):
        call_sig = tool_call_fingerprint(name, args)
        res_sig = result_fingerprint(result)
        return self.observe_fingerprints(call_sig, res_sig, tool=name, result=result)

    def observe_fingerprints(self, call_sig, result_sig, tool="", result=None):
        """Update trackers from fingerprints; ``result`` optionally used for errors.

        Returns a :class:`LoopGuardDecision` (action ``ok`` when nothing to do).
        """
        if not self.enabled:
            return LoopGuardDecision(action="ok", disabled=True, tool=str(tool or ""),
                                     call_sig=str(call_sig or ""),
                                     result_sig=str(result_sig or ""))
        call_sig = str(call_sig or "")
        res_sig = str(result_sig or "")
        self.calls += 1
        if call_sig == self.last_call_sig and res_sig == self.last_result_sig:
            self.streak += 1
        else:
            if call_sig == self.last_call_sig and res_sig != self.last_result_sig:
                # Same call but the outcome changed -> productive repetition resets streak.
                self.progress_resets += 1
            self.streak = 1
        self.last_call_sig = call_sig
        self.last_result_sig = res_sig
        if self.streak > self.max_streak:
            self.max_streak = self.streak

        # Repeated-error tracker: consecutive failures with the same error signature.
        err = bool(result is not None and result_is_error(result))
        err_sig = ""
        if err:
            err_sig = tool_error_fingerprint(tool, result)
            if err_sig == self.last_error_sig:
                self.error_streak += 1
            else:
                self.error_streak = 1
                self.last_error_sig = err_sig
            if self.error_streak > self.max_error_streak:
                self.max_error_streak = self.error_streak
        else:
            self.error_streak = 0
            self.last_error_sig = None

        decision = LoopGuardDecision(action="ok", streak=self.streak,
                                     error_streak=self.error_streak,
                                     call_sig=call_sig, result_sig=res_sig,
                                     error_sig=err_sig, tool=str(tool or ""))

        # 1) Identical call + identical result (doom loop) has priority.
        if self.stop_n > 0 and self.streak >= self.stop_n:
            decision.action = "stop"
            decision.reason = "doom_loop"
            decision.text = doom_stop_text(tool, self.streak, self.stop_n, "doom_loop")
            self.stops += 1
            self.last_decision = decision
            return decision
        if self.nudge_n > 0 and self.streak == self.nudge_n:
            decision.action = "nudge"
            decision.reason = "doom_loop"
            decision.text = doom_nudge_text(tool, self.streak, call_sig, res_sig,
                                            stop_n=self.stop_n)
            self.nudges += 1
            self.last_decision = decision
            return decision

        # 2) Bounded repeated-error recovery (different calls, same error).
        if err:
            if self.error_stop_n > 0 and self.error_streak >= self.error_stop_n:
                decision.action = "stop"
                decision.reason = "repeated_tool_errors"
                decision.text = doom_stop_text(tool, self.error_streak,
                                               self.error_stop_n,
                                               "repeated_tool_errors")
                self.stops += 1
                self.last_decision = decision
                return decision
            if self.error_nudge_n > 0 and self.error_streak == self.error_nudge_n:
                decision.action = "nudge"
                decision.reason = "repeated_tool_errors"
                decision.text = error_nudge_text(tool, self.error_streak, err_sig,
                                                 stop_n=self.error_stop_n)
                self.nudges += 1
                self.last_decision = decision
                return decision

        self.last_decision = decision
        return decision


# Backwards-friendly short alias.
DoomGuard = LoopGuard


def guard_from_env(env=None):
    """Convenience factory."""
    return LoopGuard.from_env(env)
