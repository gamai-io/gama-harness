"""Offline characterization tests for gama_slash_command and the harness wrapper."""
import sys
import threading
import time
import types

import pytest

import gama_slash_command as sc
import gama_harness as g

NAMES = {"clear", "model", "status", "cost", "context", "mcp", "permissions", "help"}


class _Deque(list):
    pass


class _Mem:
    def __init__(self, exc=None):
        self.cleared = []
        self.exc = exc

    def clear_session(self, sid):
        if self.exc:
            raise self.exc
        self.cleared.append(sid)


def _ns(**kw):
    state = {"deques": {}, "model": {}, "forgot": [], "persist": 0}

    def _sess_deque(sid):
        return state["deques"].setdefault(sid, _Deque())

    def _model_get(sid):
        return state["model"].get(sid)

    def _model_set(sid, m):
        state["model"][sid] = m

    def _forget(sid):
        state["forgot"].append(sid)

    def _persist():
        state["persist"] += 1

    d = dict(
        CONFIG={"model": "cfg-model"},
        MCP_TOOLS={"a": 1},
        SESSIONS={"s1": {"x": 1}, "s2": {}},
        TOOLS={"t1": 1, "t2": 2},
        _BOOT_TS=time.time() - 100,
        _PUBMEM=_Mem(),
        _SESS_DELETED=set(),
        _SLASH_NAMES=set(NAMES),
        _conv_mem_forget_sid=_forget,
        _profile=lambda: "prof",
        _sess_deque=_sess_deque,
        _sess_persist=_persist,
        _session_cost_24h=lambda sid: 0.5,
        _session_limit_usd=lambda: 2.0,
        _slash_mcp_names=lambda: ["m1", "m2"],
        _slash_model_get=_model_get,
        _slash_model_set=_model_set,
        _toolset_current=lambda: None,
        threading=threading,
        time=time,
    )
    d.update(kw)
    ns = types.SimpleNamespace(**d)
    ns.state = state
    return ns


# ---------- non-matching input ----------

@pytest.mark.parametrize("text", [None, "", "   ", "hello", "/", " / ", "x /clear", "/unknown", "/unknown arg", "//clear"])
def test_non_slash_or_unknown_returns_none(text):
    assert sc.slash_command(_ns(), "s", text) is None


def test_name_must_be_in_slash_names():
    h = _ns(_SLASH_NAMES={"model"})
    assert sc.slash_command(h, "s", "/status") is None
    assert sc.slash_command(h, "s", "/model")["command"] == "model"


def test_case_insensitive_and_whitespace():
    r = sc.slash_command(_ns(), "s", "   /MODEL   foo  ")
    assert r["model"] == "foo" and r["command"] == "model"


def test_envelope_fields():
    r = sc.slash_command(_ns(), "s", "/mcp")
    assert r["ok"] is True and r["fastpath"] == "slash" and r["engine"] == "slash"
    assert isinstance(r["say"], str)


def test_listed_name_without_handler_returns_none():
    h = _ns(_SLASH_NAMES=NAMES | {"zzz"})
    assert sc.slash_command(h, "s", "/zzz") is None


# ---------- /clear ----------

def test_clear_full():
    h = _ns()
    h.state["deques"]["s1"] = _Deque([{"content": "a"}, {"content": "b"}])
    r = sc.slash_command(h, "s1", "/clear")
    assert r["cleared"] is True
    assert "(2 poruka)" in r["say"]
    assert h.state["deques"]["s1"] == []
    assert "s1" not in h.SESSIONS and "s2" in h.SESSIONS
    assert "s1" in h._SESS_DELETED
    assert h._PUBMEM.cleared == ["s1"]
    assert h.state["forgot"] == ["s1"]
    assert h.state["persist"] == 1


def test_clear_pubmem_none():
    h = _ns(_PUBMEM=None)
    r = sc.slash_command(h, "s1", "/clear")
    assert r["cleared"] is True


def test_clear_swallows_all_errors():
    def boom(*a, **k):
        raise RuntimeError("x")

    h = _ns(_sess_deque=boom, _PUBMEM=_Mem(exc=ValueError("p")), _conv_mem_forget_sid=boom, _sess_persist=boom)
    r = sc.slash_command(h, "s1", "/clear")
    assert r["ok"] and "(0 poruka)" in r["say"]
    assert "s1" not in h.SESSIONS


def test_clear_sessions_error_skips_deleted_marker():
    class Bad:
        def pop(self, *a):
            raise RuntimeError

    h = _ns(SESSIONS=Bad())
    r = sc.slash_command(h, "s1", "/clear")
    assert r["cleared"] is True
    assert h._SESS_DELETED == set()


def test_clear_none_sid():
    h = _ns()
    r = sc.slash_command(h, None, "/clear")
    assert r["cleared"] is True
    assert "None" in h._SESS_DELETED
    assert h._PUBMEM.cleared == [""]


# ---------- /model ----------

def test_model_set_with_args():
    h = _ns()
    r = sc.slash_command(h, "s", "/model gpt-x extra")
    assert r["model"] == "gpt-x extra"
    assert h.state["model"]["s"] == "gpt-x extra"
    assert "Model za ovu sesiju: gpt-x extra" == r["say"]


def test_model_get_session_override():
    h = _ns()
    h.state["model"]["s"] = "sess-m"
    assert sc.slash_command(h, "s", "/model")["model"] == "sess-m"


def test_model_falls_back_to_config():
    assert sc.slash_command(_ns(), "s", "/model")["model"] == "cfg-model"


def test_model_falls_back_to_default():
    h = _ns(CONFIG={})
    assert sc.slash_command(h, "s", "/model")["model"] == "deepseek-flash"


def test_model_does_not_mutate_config():
    h = _ns()
    sc.slash_command(h, "s", "/model abc")
    assert h.CONFIG == {"model": "cfg-model"}


def test_model_set_error_propagates():
    def boom(sid, m):
        raise RuntimeError("no")

    with pytest.raises(RuntimeError):
        sc.slash_command(_ns(_slash_model_set=boom), "s", "/model x")


# ---------- /status ----------

def test_status_counts_and_uptime_quirk():
    r = sc.slash_command(_ns(), "s", "/status")
    assert r["sessions"] == 2
    assert r["tools"] == 3
    assert r["threads"] == threading.active_count()
    # uptime uses live harness _BOOT_TS (ns fixture booted 100s ago)
    assert 99 <= r["uptime_s"] <= 102
    assert "uptime=" in r["say"] and "threadova=" in r["say"]


def test_status_uptime_uses_harness_boot_ts():
    r = sc.slash_command(_ns(_BOOT_TS=time.time() - 50), "s", "/status")
    assert 49 <= r["uptime_s"] <= 53


# ---------- /cost ----------

def test_cost_values():
    r = sc.slash_command(_ns(), "s", "/cost")
    assert r["session_cost_usd"] == 0.5 and r["session_limit_usd"] == 2.0
    assert r["say"] == "Potrosnja ove sesije (24h): 0.500000 USD (limit 2.000000 USD)."


def test_cost_errors_default_zero():
    def boom(*a):
        raise RuntimeError

    r = sc.slash_command(_ns(_session_cost_24h=boom, _session_limit_usd=boom), "s", "/cost")
    assert r["session_cost_usd"] == 0.0 and r["session_limit_usd"] == 0.0


def test_cost_non_numeric():
    r = sc.slash_command(_ns(_session_cost_24h=lambda s: "abc"), "s", "/cost")
    assert r["session_cost_usd"] == 0.0


# ---------- /context ----------

def test_context_estimates():
    h = _ns()
    h.state["deques"]["s"] = _Deque([{"content": "a" * 8}, {"content": None}, None, {"content": "bbbb"}])
    r = sc.slash_command(h, "s", "/context")
    assert r["messages"] == 4 and r["chars"] == 12 and r["tokens_est"] == 3
    assert r["say"] == "Kontekst: 4 poruka, ~12 znakova, ~3 tokena."


def test_context_empty_and_error():
    assert sc.slash_command(_ns(), "s", "/context")["messages"] == 0

    def boom(sid):
        raise RuntimeError

    r = sc.slash_command(_ns(_sess_deque=boom), "s", "/context")
    assert r["messages"] == 0 and r["chars"] == 0


# ---------- /mcp ----------

def test_mcp_list_and_empty():
    r = sc.slash_command(_ns(), "s", "/mcp")
    assert r["servers"] == ["m1", "m2"] and r["count"] == 2
    assert r["say"] == "MCP serveri (2): m1, m2"
    r = sc.slash_command(_ns(_slash_mcp_names=lambda: []), "s", "/mcp")
    assert r["say"] == "MCP serveri (0): (nema)" and r["count"] == 0


# ---------- /permissions ----------

def test_permissions_unrestricted():
    r = sc.slash_command(_ns(), "s", "/permissions")
    assert r["profile"] == "prof"
    assert r["toolset"] == "unrestricted (svi alati)"
    assert "profil=prof" in r["say"] and "mutating" in r["say"]


def test_permissions_allowlist():
    r = sc.slash_command(_ns(_toolset_current=lambda: ["a", "b"]), "s", "/permissions")
    assert r["toolset"] == "allowlist (2 alata)"


def test_permissions_toolset_error():
    def boom():
        raise RuntimeError

    r = sc.slash_command(_ns(_toolset_current=boom), "s", "/permissions")
    assert r["toolset"] == "unrestricted (svi alati)"


# ---------- /help ----------

TABLE = [
    {"name": "/clear", "description": "Obrisi", "example": "/clear now"},
    {"name": "/model", "description": "Model"},
    {"name": "", "description": "skip"},
    None,
]


@pytest.fixture
def gs(monkeypatch):
    mod = types.ModuleType("gama_slash")
    mod.HELP_TABLE = list(TABLE)
    monkeypatch.setitem(sys.modules, "gama_slash", mod)
    return mod


def test_help_full_table(gs):
    r = sc.slash_command(_ns(), "s", "/help")
    assert r["count"] == 4
    assert r["commands"] == ["/clear - Obrisi", "/model - Model", "- skip"][:0] + ["/clear - Obrisi", "/model - Model"]
    assert r["say"].startswith("Komande (2):\n/clear - Obrisi\n/model - Model")


def test_help_specific_with_example(gs):
    r = sc.slash_command(_ns(), "s", "/help /CLEAR extra")
    assert r["help_for"] == "clear" and r["count"] == 1
    assert r["say"] == "/clear - Obrisi\nPrimjer: /clear now"
    assert r["table"] == [TABLE[0]]


def test_help_specific_default_example(gs):
    r = sc.slash_command(_ns(), "s", "/help model")
    assert r["say"].endswith("Primjer: /model")


def test_help_unknown_topic(gs):
    r = sc.slash_command(_ns(), "s", "/help nope")
    assert r["count"] == 0 and r["say"] == "Nepoznata komanda: /nope (vidi /help)"


def test_help_truncates_long_table(monkeypatch):
    mod = types.ModuleType("gama_slash")
    mod.HELP_TABLE = [{"name": "/c%d" % i, "description": "d" * 100} for i in range(100)]
    monkeypatch.setitem(sys.modules, "gama_slash", mod)
    r = sc.slash_command(_ns(), "s", "/help")
    assert r["say"].startswith("Komande (100, skraceno):")
    assert len(r["say"]) <= 4000
    assert r["count"] == 100


def test_help_fallback_when_no_table(monkeypatch):
    mod = types.ModuleType("gama_slash")
    mod.HELP_TABLE = []
    monkeypatch.setitem(sys.modules, "gama_slash", mod)
    r = sc.slash_command(_ns(), "s", "/help")
    assert len(r["commands"]) == 8
    assert r["say"].startswith("Komande:\n/clear")


def test_help_fallback_when_import_fails(monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_slash", None)
    r = sc.slash_command(_ns(), "s", "/help")
    assert "/help - ova lista" in r["commands"]


# ---------- harness wrapper ----------

def test_wrapper_forwards_harness_module(monkeypatch):
    calls = []

    def fake(h, sid, text):
        calls.append((h, sid, text))
        return {"ok": True}

    monkeypatch.setattr(g, "_slash_command_core", fake)
    assert g._slash_command("sid", "/x") == {"ok": True}
    assert calls == [(sys.modules[g.__name__], "sid", "/x")]


def test_wrapper_non_slash_none():
    assert g._slash_command("sid", "plain text") is None


def test_wrapper_live_harness_has_required_deps():
    for n in ("CONFIG", "MCP_TOOLS", "SESSIONS", "TOOLS", "_BOOT_TS", "_PUBMEM", "_SESS_DELETED",
              "_SLASH_NAMES", "_conv_mem_forget_sid", "_profile", "_sess_deque", "_sess_persist",
              "_session_cost_24h", "_session_limit_usd", "_slash_mcp_names", "_slash_model_get",
              "_slash_model_set", "_toolset_current", "threading", "time"):
        assert hasattr(g, n), n
