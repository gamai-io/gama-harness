"""Small runtime wiring classes extracted from gama_harness.py (2027-01-01)."""
import contextvars as _cvars
import json
import threading as _threading


class _NullLockV1:
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False


class _HookHTTPResponse:
    """HTTP_HOOK_RESPONSE_V1: requests-compatible synthetic response from a session.http.request hook."""
    def __init__(self, status=200, headers=None, body=None):
        self.status_code = int(status or 200)
        self.headers = dict(headers or {})
        self.encoding = "utf-8"
        if isinstance(body, (dict, list)):
            self._json = body
            self.text = json.dumps(body, ensure_ascii=False)
        elif body is None:
            self._json = {}
            self.text = ""
        else:
            self.text = str(body)
            try:
                self._json = json.loads(self.text)
            except Exception:
                self._json = None
        self.content = self.text.encode("utf-8", "replace")
    def json(self):
        if self._json is None:
            raise ValueError("hook response is not JSON")
        return self._json
    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError("hook response HTTP %d" % self.status_code)
    def iter_lines(self, decode_unicode=False, *a, **k):
        for _ln in self.text.splitlines():
            yield _ln if decode_unicode else _ln.encode("utf-8", "replace")
    def close(self):
        return None
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False


class _EditJournal:
    """UNDO_JOURNAL_V1: GLOBAL journal (not thread-local) because /undo_edit comes from another thread."""
    def __init__(self):
        self.items = []
        self.lock = _threading.RLock()


class _LastFileProxy(object):
    """List-compatible proxy: [0] = last file of THIS session (global fallback when sid is unknown)."""
    def __init__(self, harness=None):
        self._h = harness
        self._g = None
        self._by_sid = {}
    def __getitem__(self, _k):
        _s = self._h._cur_sid_now()
        if _s:
            return self._by_sid.get(_s)
        return self._g
    def __setitem__(self, _k, _v):
        self._g = _v
        _s = self._h._cur_sid_now()
        if _s:
            self._by_sid[_s] = _v
        try:
            self._h._artifact_note(_v)
        except Exception:
            pass
    def get(self, _k, _d=None):
        _v = self[_k]
        return _d if _v is None else _v


class _NoProgState(object):
    """Stanje no-progress stopa: hash + semanticki otisak prethodnog rezultata."""
    __slots__ = ("evidence", "h", "reason", "sim_streak", "tool", "words")
    def __init__(self, h=None, words=None, tool=None, evidence=None, sim_streak=0, reason=""):
        self.h = h
        self.words = words if words is not None else frozenset()
        self.tool = tool
        self.evidence = evidence if evidence is not None else frozenset()
        self.sim_streak = int(sim_streak or 0)
        self.reason = reason or ""


class _EffectiveTextCtx:
    """EFFECTIVE_TEXT_CTX_V1 (2026-12-17): per-context effective text (previously a global list
    leaked between parallel requests, and the tool thread did not inherit it). Same API: [0]."""
    def __init__(self):
        self._v = _cvars.ContextVar("gama_effective_text", default="")
    def __getitem__(self, i):
        return self._v.get() if i == 0 else None
    def __setitem__(self, i, val):
        if i == 0:
            self._v.set(str(val or ""))
