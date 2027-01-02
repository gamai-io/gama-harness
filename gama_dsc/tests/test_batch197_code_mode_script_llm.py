"""Batch 197 offline tests: subprocess code_mode llm() callback via /code/api-like capability."""
import contextvars
import os
import sys
import threading
import time
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from gama_core.tools import code_callback_exec as cce  # noqa: E402


class _H:
    def __init__(self, external=False):
        self._NT3_CODE_TOKENS = {}
        self._NT3_CODE_TOK_LOCK = threading.Lock()
        self._nt3_code_effective_allow = lambda: {"fs_read"}
        self._CUR_TOKEN_V = contextvars.ContextVar("own", default="own0")
        self._CUR_SID_V = contextvars.ContextVar("sid", default="")
        self.time = time
        self.ext = external
        self.seen = {}

    def _external_profile(self):
        return self.ext

    def llm_chat(self, msgs, **kw):
        self.seen["msgs"] = msgs
        self.seen["kw"] = kw
        self.seen["sid"] = self._CUR_SID_V.get()
        self.seen["own"] = self._CUR_TOKEN_V.get()
        if self.seen.get("budget"):
            return {"ok": False, "budget_precheck": True}
        return {"ok": True, "message": {"content": "script-llm-answer"}, "model": "m1",
                "usage": {"prompt_tokens": 2}}


def _nt_new(h):
    from gama_core.tools.nt3_code_token_new import _nt3_code_token_new
    return _nt3_code_token_new(h, tools=["fs_read"], sid="sid-script")


def test_token_default_fail_closed(monkeypatch):
    h = _H()
    monkeypatch.delenv("GAMA_CODE_MODE_CALLBACKS", raising=False)
    tok, allow = _nt_new(h)
    rec = h._NT3_CODE_TOKENS[tok]
    assert rec["callbacks"] == [] and rec["cb_used"] == 0 and rec["cb_max"] == 8
    st, out = cce.code_callback_exec(h, tok, "/callbacks/llm", {"prompt": "hi"})
    assert st == 403 and out["ok"] is False
    # external profile fail-closed even if env enabled
    monkeypatch.setenv("GAMA_CODE_MODE_CALLBACKS", "all")
    he = _H(external=True)
    tok_e, _ = _nt_new(he)
    assert he._NT3_CODE_TOKENS[tok_e]["callbacks"] == []


def test_token_enabled_llm_and_exec_contextvars(monkeypatch):
    h = _H()
    monkeypatch.setenv("GAMA_CODE_MODE_CALLBACKS", "all")
    monkeypatch.setenv("GAMA_CODE_MODE_SCRIPT_CB_MAX", "3")
    tok, _ = _nt_new(h)
    rec = h._NT3_CODE_TOKENS[tok]
    assert rec["callbacks"] == ["llm"] and rec["cb_max"] == 3
    st, out = cce.code_callback_exec(h, tok, "/callbacks/llm",
                                     {"prompt": "p", "system": "s", "model": "m", "timeout_s": 5})
    assert st == 200 and out["ok"] and out["text"] == "script-llm-answer"
    msgs = h.seen["msgs"]
    assert msgs[0] == {"role": "system", "content": "s"}
    assert msgs[-1] == {"role": "user", "content": "p"}
    kw = h.seen["kw"]
    assert kw["tools"] is None and kw["temperature"] == 0.0 and kw["timeout"] == 5.0
    assert h.seen["sid"] == "sid-script" and h.seen["own"] == "own0"
    assert h._CUR_SID_V.get() == "" and h._CUR_TOKEN_V.get() == "own0"
    assert h._NT3_CODE_TOKENS[tok]["cb_used"] == 1


def test_callback_limits_expiry_args_and_errors(monkeypatch, tmp_path):
    h = _H()
    monkeypatch.setenv("GAMA_CODE_MODE_CALLBACKS", "llm")
    monkeypatch.setenv("GAMA_CODE_MODE_SCRIPT_CB_MAX", "2")
    tok, _ = _nt_new(h)
    assert cce.code_callback_exec(h, tok, "/callbacks/llm", {"prompt": "a"})[0] == 200
    assert cce.code_callback_exec(h, tok, "/callbacks/llm", {"prompt": "b"})[0] == 200
    st3, out3 = cce.code_callback_exec(h, tok, "/callbacks/llm", {"prompt": "c"})
    assert st3 == 429 and "limit" in out3["err"]
    # bad path / args
    tok2, _ = _nt_new(h)
    assert cce.code_callback_exec(h, tok2, "/callbacks/agent", {"prompt": "a"})[0] == 403
    assert cce.code_callback_exec(h, tok2, "/callbacks/llm", {"prompt": "a", "x": 1})[0] == 400
    assert cce.code_callback_exec(h, tok2, "/callbacks/llm", {"prompt": "a" * 8001})[0] == 400
    assert cce.code_callback_exec(h, tok2, "/callbacks/llm", "notdict")[0] == 400
    # expired token
    h._NT3_CODE_TOKENS[tok2]["exp"] = time.time() - 1
    assert cce.code_callback_exec(h, tok2, "/callbacks/llm", {"prompt": "a"})[0] == 403
    # invalid token
    assert cce.code_callback_exec(h, "gct_nope", "/callbacks/llm", {"prompt": "a"})[0] == 403
    # budget precheck passes through as ok false, still counts
    tok3, _ = _nt_new(h)
    h.seen["budget"] = True
    st, out = cce.code_callback_exec(h, tok3, "/callbacks/llm", {"prompt": "a"})
    assert st == 200 and out["ok"] is False and out["err"] == "budget_precheck"


def test_token_new_compat_with_old_fake_harness(monkeypatch):
    # fake harness with only legacy attrs (no _external_profile) must not throw
    h = types.SimpleNamespace(
        _CUR_TOKEN_V=types.SimpleNamespace(get=lambda: "own"),
        _NT3_CODE_TOKENS={}, _NT3_CODE_TOK_LOCK=threading.Lock(),
        _nt3_code_effective_allow=lambda: {"fs_read"}, time=time)
    tok, allow = _nt_new(h)
    assert allow == {"fs_read"} and h._NT3_CODE_TOKENS[tok]["callbacks"] == []


def test_header_post_impl_and_allowlist_wiring():
    from gama_core.runtime import static_data as sd, harness_state as hs
    hdr = sd._NT3_CODE_HEADER
    assert "def llm(" in hdr and "/callbacks/llm" in hdr
    assert 'X-Gama-Code-Token": _TOKEN' in hdr
    assert "\n\n\ndef call_tool" in hdr and "\n\n\ndef gama_api" in hdr
    assert "def gama_api(" in hdr and "def api_fetch(" in hdr
    src = (ROOT / "gama_core" / "web" / "post_impl.py").read_text(encoding="utf-8")
    assert "/callbacks/llm" in src and "code_callback_exec" in src
    assert "llm" not in hs._NT3_CODE_ALLOW and "agent" not in hs._NT3_CODE_ALLOW
    # static checker accepts header + llm call; no imports/attrs added by user script
    from gama_core.tools.nt3_code_static_check import _nt3_code_static_check
    import gama_harness as g
    assert _nt3_code_static_check(g, "r = llm('hi')\nprint(r.get('text'))\n") == ""


def test_callback_security_edge_fixes(monkeypatch):
    h = _H()
    monkeypatch.setenv("GAMA_CODE_MODE_CALLBACKS", "llm")
    monkeypatch.setenv("GAMA_CODE_MODE_SCRIPT_CB_MAX", "3")
    tok, _ = _nt_new(h)
    # invalid args do not consume quota
    assert cce.code_callback_exec(h, tok, "/callbacks/llm", {"prompt": "x", "bad": 1})[0] == 400
    assert h._NT3_CODE_TOKENS[tok]["cb_used"] == 0
    assert cce.code_callback_exec(h, tok, "/callbacks/llm", {"prompt": "x", "timeout_s": 0})[0] == 400
    assert h._NT3_CODE_TOKENS[tok]["cb_used"] == 0
    # method enforcement when passed
    assert cce.code_callback_exec(h, tok, "/callbacks/llm", {"prompt": "x"}, method="GET")[0] == 403
    # explicit cb_max=0 closes, missing cb_max defaults 8
    h._NT3_CODE_TOKENS[tok]["cb_max"] = 0
    assert cce.code_callback_exec(h, tok, "/callbacks/llm", {"prompt": "x"})[0] == 429
    h._NT3_CODE_TOKENS[tok]["cb_max"] = 2
    h._NT3_CODE_TOKENS[tok]["cb_used"] = 0
    # external profile flip after token mint is rejected
    h.ext = True
    assert cce.code_callback_exec(h, tok, "/callbacks/llm", {"prompt": "x"})[0] == 403
    assert h._NT3_CODE_TOKENS[tok]["cb_used"] == 0
    # token_info exp==now boundary vs callback exp<=now
    h.ext = False
    h._NT3_CODE_TOKENS[tok]["exp"] = time.time() + 10
    h._NT3_CODE_TOKENS[tok]["callbacks"] = ["llm"]
    assert cce.code_callback_exec(h, tok, "/callbacks/llm", {"prompt": "x"})[0] == 200
    assert h._NT3_CODE_TOKENS[tok]["cb_used"] == 1


def test_cb_max_zero_env_and_empty_scope_context_restore(monkeypatch):
    h = _H()
    monkeypatch.setenv("GAMA_CODE_MODE_CALLBACKS", "llm")
    monkeypatch.setenv("GAMA_CODE_MODE_SCRIPT_CB_MAX", "0")
    tok, _ = _nt_new(h)
    assert h._NT3_CODE_TOKENS[tok]["cb_max"] == 0
    assert cce.code_callback_exec(h, tok, "/callbacks/llm", {"prompt": "x"})[0] == 429
    # token with empty sid/owner must still override ambient stale context and restore it
    monkeypatch.setenv("GAMA_CODE_MODE_SCRIPT_CB_MAX", "2")
    h2 = _H()
    from gama_core.tools.nt3_code_token_new import _nt3_code_token_new
    tok2, _ = _nt3_code_token_new(h2, tools=["fs_read"], sid="")
    assert h2._NT3_CODE_TOKENS[tok2]["sid"] == "" and h2._NT3_CODE_TOKENS[tok2]["owner_tok"] == "own0"
    # force owner empty on record to test empty owner override as well
    h2._NT3_CODE_TOKENS[tok2]["owner_tok"] = ""
    h2._CUR_SID_V.set("stale-sid")
    h2._CUR_TOKEN_V.set("stale-owner")
    st, out = cce.code_callback_exec(h2, tok2, "/callbacks/llm", {"prompt": "x"})
    assert st == 200 and out["ok"]
    assert h2.seen["sid"] == "" and h2.seen["own"] == ""
    assert h2._CUR_SID_V.get() == "stale-sid" and h2._CUR_TOKEN_V.get() == "stale-owner"
