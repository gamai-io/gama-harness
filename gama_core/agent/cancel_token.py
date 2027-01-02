"""Cooperative cancellation token per session (stdlib only, never raises).

CANCEL_TOKEN_V1: lightweight threading.Event based token used by agent loops and
subagent tools to stop work promptly without depending on stop flags/files.
"""
import threading

_LOCK = threading.RLock()
_TOKENS = {}


class CancelToken:
    """Thread-safe cancellation token; first reason wins, idempotent cancel."""

    def __init__(self):
        self._event = threading.Event()
        self.reason = ""

    def cancel(self, reason=""):
        try:
            if not self._event.is_set():
                self.reason = str(reason or "")
                self._event.set()
        except Exception:
            pass
        return self

    def is_cancelled(self):
        try:
            return bool(self._event.is_set())
        except Exception:
            return False

    def check(self):
        return self.is_cancelled()

    def reset(self):
        try:
            self._event.clear()
            self.reason = ""
        except Exception:
            pass
        return self

    def wait(self, timeout=0):
        try:
            if timeout is None:
                return bool(self._event.wait())
            _t = max(0.0, float(timeout))
            return bool(self._event.wait(_t))
        except Exception:
            return self.is_cancelled()


def _key(sid):
    try:
        return "" if sid is None else str(sid)
    except Exception:
        return ""


def token_for(sid):
    """Return current token for sid, creating a fresh one if missing."""
    try:
        _k = _key(sid)
        with _LOCK:
            _tok = _TOKENS.get(_k)
            if _tok is None:
                _tok = CancelToken()
                _TOKENS[_k] = _tok
            return _tok
    except Exception:
        return CancelToken()


def reset_sid(sid):
    """Replace sid token with a fresh token and return it."""
    try:
        _k = _key(sid)
        _tok = CancelToken()
        with _LOCK:
            _TOKENS[_k] = _tok
        return _tok
    except Exception:
        return CancelToken()


def clear_sid(sid):
    """Remove sid token from registry."""
    try:
        _k = _key(sid)
        with _LOCK:
            _TOKENS.pop(_k, None)
    except Exception:
        pass


def cancel_sid(sid, reason=""):
    """Cancel current token for sid (creating it first if missing); return token."""
    try:
        _k = _key(sid)
        with _LOCK:
            _tok = _TOKENS.get(_k)
            if _tok is None:
                _tok = CancelToken()
                _TOKENS[_k] = _tok
        try:
            _tok.cancel(reason)
        except Exception:
            pass
        return _tok
    except Exception:
        return CancelToken().cancel(reason)


def is_cancelled(sid):
    """Safe bool: is sid currently cancelled?"""
    try:
        _k = _key(sid)
        with _LOCK:
            _tok = _TOKENS.get(_k)
        return bool(_tok.is_cancelled()) if _tok is not None else False
    except Exception:
        return False


def reason_for(sid):
    """Safe reason string for sid (empty if never cancelled or missing)."""
    try:
        _k = _key(sid)
        with _LOCK:
            _tok = _TOKENS.get(_k)
        return str(getattr(_tok, "reason", "") or "") if _tok is not None else ""
    except Exception:
        return ""
