"""Batch 137 group B: extracted functions -> gama_core packages (fake harness, no network/DB/mail)."""
import ast
import contextvars
import importlib
import inspect
import json as _json
import os
import re
import socket
import threading
import time as _time
import types
import urllib.parse
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_SRC = ROOT / "gama_harness.py"

SPECS = [
    ("_hist_user_text", "gama_core.sessions.hist_user_text"),
    ("_sess_persist", "gama_core.sessions.sess_persist"),
    ("_perm_allow_or_none", "gama_core.security.perm_allow_or_none"),
    ("_cc_note", "gama_core.validation.cc_note"),
    ("eyes_ticket_ok", "gama_core.media.eyes_ticket_ok"),
    ("_turn_gen_ok", "gama_core.sessions.turn_gen_ok"),
    ("_turn_gen_new", "gama_core.sessions.turn_gen_new"),
    ("_review_count_pytest", "gama_core.validation.review_count_pytest"),
    ("_plugin_disabled_set", "gama_core.plugins.plugin_disabled_set"),
    ("_nt5_app_component", "gama_core.tools.nt5_app_component"),
    ("_nt4_vault_f", "gama_core.tools.nt4_vault_f"),
    ("_nt3_parse_at", "gama_core.tools.nt3_parse_at"),
    ("_nt3_sched_log", "gama_core.runtime.nt3_sched_log"),
    ("_gama_fmt", "gama_core.text.gama_fmt"),
    ("_mcp_cfg_count", "gama_core.mcp.mcp_cfg_count"),
    ("fleet_all", "gama_core.integrations.fleet_all"),
    ("wa_status", "gama_core.integrations.wa_status"),
    ("_recall_relevant", "gama_core.memory.recall_relevant"),
    ("_say_from_result", "gama_core.text.say_from_result"),
    ("_opencode_ask_disabled", "gama_core.agent.opencode_ask_disabled"),
    ("_llm_phase", "gama_core.llm.llm_phase"),
    ("_provider_base_local", "gama_core.llm.provider_base_local"),
    ("_is_timeout", "gama_core.llm.is_timeout"),
    ("_req_begin", "gama_core.runtime.req_begin"),
]

# functions that read no harness attribute -> no eager AttributeError
NO_EAGER_ATTR = {"_hist_user_text", "_llm_phase"}

_SRC = HARNESS_SRC.read_text(encoding="utf-8")
_TREE = ast.parse(_SRC)


def _wrapper_def(name):
    for n in _TREE.body:
        if isinstance(n, ast.FunctionDef) and n.name == name:
            return n
    return None


def _core(name, mod):
    return getattr(importlib.import_module(mod), name)


def C(name):
    return _core(name, dict(SPECS)[name])


def H(**kw):
    return types.SimpleNamespace(**kw)


# ---------- import / wrapper forwarding ----------

@pytest.mark.parametrize("name,mod", SPECS)
def test_package_function_importable_and_takes_harness(name, mod):
    assert list(inspect.signature(_core(name, mod)).parameters)[0] == "harness"


@pytest.mark.parametrize("name,mod", SPECS)
def test_harness_imports_core_alias(name, mod):
    assert "from %s import %s as %s_core" % (mod, name, name) in _SRC


@pytest.mark.parametrize("name,mod", SPECS)
def test_wrapper_forwards_harness_module(name, mod):
    node = _wrapper_def(name)
    assert node is not None
    seg = ast.get_source_segment(_SRC, node)
    marker = object()
    calls = []

    def rec(h, *a, **k):
        calls.append((h, a, k))
        return "RET"

    ns = {"__name__": "fakeh", "sys": types.SimpleNamespace(modules={"fakeh": marker}),
          name + "_core": rec}
    exec(compile(seg, "<wrapper>", "exec"), ns)
    wparams = list(inspect.signature(ns[name]).parameters.values())
    args = [1] * len([p for p in wparams if p.default is p.empty])
    assert ns[name](*args) == "RET"
    assert calls[0][0] is marker
    core_sig = inspect.signature(_core(name, mod))
    for p in wparams:
        assert p.name in core_sig.parameters
        if p.default is not p.empty:
            assert core_sig.parameters[p.name].default == p.default


def test_signature_defaults():
    assert inspect.signature(C("_cc_note")).parameters["timed_out"].default is False
    assert inspect.signature(C("_nt4_vault_f")).parameters["args"].default is None
    assert inspect.signature(C("fleet_all")).parameters["timeout"].default == 120
    assert inspect.signature(C("_opencode_ask_disabled")).parameters["timeout"].default == 900


@pytest.mark.parametrize("name", [s[0] for s in SPECS if s[0] not in NO_EAGER_ATTR])
def test_bad_harness_eager_attribute_error(name):
    fn = C(name)
    nreq = len([p for p in list(inspect.signature(fn).parameters.values())[1:]
                if p.default is p.empty])
    with pytest.raises(AttributeError):
        fn(H(), *([None] * nreq))


# ---------- _hist_user_text ----------

def test_hist_user_text_plain_and_none():
    f = C("_hist_user_text")
    assert f(None, "hello") == "hello"
    assert f(None, None) == ""
    assert f(None, 5) == "5"


def test_hist_user_text_state_block_stripped():
    f = C("_hist_user_text")
    t = "STANJE IZ PRETHODNOG TOKA: x\n\nNOVI ZAHTJEV: napravi x"
    assert f(None, "  " + t) == "napravi x"
    assert f(None, "abc\n\nNOVI ZAHTJEV: z") == "abc\n\nNOVI ZAHTJEV: z"
    assert f(None, "STANJE IZ PRETHODNOG TOKA only") == "STANJE IZ PRETHODNOG TOKA only"


def test_hist_user_text_nastavak_variants():
    f = C("_hist_user_text")
    assert f(None, "NASTAVAK ISTOG ZADATKA ... KORISNIK SADA: a KORISNIK SADA: b") == "b"
    assert f(None, "NASTAVAK ISTOG ZADATKA x\n\nNOVI ZAHTJEV: q\n\nNOVI ZAHTJEV: r") == "q\n\nNOVI ZAHTJEV: r"
    assert f(None, "NASTAVAK ISTOG ZADATKA nothing") == "NASTAVAK ISTOG ZADATKA nothing"


# ---------- _sess_persist ----------

def _sp_h(calls, last=0.0, now=1000.0):
    def locked():
        calls.append(1)
        return "R"
    return H(_SESS_LAST_WRITE=[last], _SESS_PERSIST_LOCK=threading.RLock(),
             _sess_persist_locked=locked, os=os, time=H(time=lambda: now))


def test_sess_persist_runs_and_updates_last_write(monkeypatch):
    monkeypatch.delenv("GAMA_SESS_PERSIST_MIN_S", raising=False)
    calls = []
    h = _sp_h(calls)
    assert C("_sess_persist")(h) == "R"
    assert calls == [1] and h._SESS_LAST_WRITE[0] == 1000.0


def test_sess_persist_throttled(monkeypatch):
    monkeypatch.setenv("GAMA_SESS_PERSIST_MIN_S", "10")
    calls = []
    h = _sp_h(calls, last=995.0)
    assert C("_sess_persist")(h) is None
    assert calls == []


def test_sess_persist_throttle_boundary_and_bad_env(monkeypatch):
    calls = []
    monkeypatch.setenv("GAMA_SESS_PERSIST_MIN_S", "10")
    assert C("_sess_persist")(_sp_h(calls, last=990.0)) == "R"  # elapsed == min -> runs
    monkeypatch.setenv("GAMA_SESS_PERSIST_MIN_S", "garbage")
    assert C("_sess_persist")(_sp_h(calls, last=999.9)) == "R"
    assert len(calls) == 2


def test_sess_persist_error_propagates_without_update(monkeypatch):
    monkeypatch.delenv("GAMA_SESS_PERSIST_MIN_S", raising=False)

    def boom():
        raise RuntimeError("x")

    h = _sp_h([])
    h._sess_persist_locked = boom
    with pytest.raises(RuntimeError):
        C("_sess_persist")(h)
    assert h._SESS_LAST_WRITE[0] == 0.0


# ---------- _perm_allow_or_none ----------

def _perm_h(check, sid="s1"):
    cv = contextvars.ContextVar("cv", default=sid)
    logs = []
    return H(_CUR_SID_V=cv, _perm_check=check, log=lambda *a, **k: logs.append(a)), logs


def test_perm_allow_hit():
    seen = []

    def chk(sid, name, args):
        seen.append((sid, name, args))
        return True, "Bash(ls)"

    h, logs = _perm_h(chk)
    r = C("_perm_allow_or_none")(h, "bash", {"c": 1})
    assert r["ok"] is True and r["allowed"] is True and r["permission"] == "Bash(ls)"
    assert seen == [("s1", "bash", {"c": 1})]
    assert "Bash(ls)" in logs[0][0]


def test_perm_allow_miss_and_error_return_none():
    h, _ = _perm_h(lambda *a: (False, None))
    assert C("_perm_allow_or_none")(h, "x", {}) is None

    def boom(*a):
        raise RuntimeError("x")

    h, _ = _perm_h(boom)
    assert C("_perm_allow_or_none")(h, "x", {}) is None


def test_perm_allow_none_sid_becomes_empty():
    seen = []
    h, _ = _perm_h(lambda sid, n, a: seen.append(sid) or (False, None), sid=None)
    C("_perm_allow_or_none")(h, "x", {})
    assert seen == [""]


# ---------- _cc_note ----------

def _cc_h():
    logs = []
    return H(_CC_BREAK={}, log=lambda *a: logs.append(a), os=os, time=H(time=lambda: 100.0)), logs


def test_cc_note_success_resets():
    h, logs = _cc_h()
    h._CC_BREAK["fails"] = 5
    C("_cc_note")(h, "summary")
    assert h._CC_BREAK["fails"] == 0 and not logs


def test_cc_note_first_failure_no_break_second_breaks(monkeypatch):
    monkeypatch.delenv("GAMA_CC_COOLDOWN", raising=False)
    h, logs = _cc_h()
    C("_cc_note")(h, "")
    assert h._CC_BREAK == {"fails": 1} and not logs
    C("_cc_note")(h, None, timed_out=True)
    assert h._CC_BREAK["fails"] == 2 and h._CC_BREAK["until"] == 700.0
    assert "timeout" in logs[0][0] and logs[0][1] == "warn"


def test_cc_note_custom_cooldown_and_empty_text(monkeypatch):
    monkeypatch.setenv("GAMA_CC_COOLDOWN", "30")
    h, logs = _cc_h()
    h._CC_BREAK["fails"] = 1
    C("_cc_note")(h, "")
    assert h._CC_BREAK["until"] == 130.0 and "prazno" in logs[0][0]


def test_cc_note_bad_cooldown_swallowed(monkeypatch):
    monkeypatch.setenv("GAMA_CC_COOLDOWN", "abc")
    h, _ = _cc_h()
    h._CC_BREAK["fails"] = 1
    assert C("_cc_note")(h, "") is None
    assert "until" not in h._CC_BREAK


# ---------- eyes_ticket_ok ----------

def _ticket(secret, node, exp):
    import hashlib
    import hmac
    msg = ("%s|%d" % (node.lower(), exp)).encode()
    return "%d.%s" % (exp, hmac.new(secret, msg, hashlib.sha256).hexdigest()[:32])


def _eyes_h():
    import hmac
    return H(_eyes_secret=lambda: b"sekret", _hmac_eq=hmac.compare_digest)


def test_eyes_ticket_valid_and_case_insensitive_node():
    exp = int(_time.time()) + 100
    t = _ticket(b"sekret", "NodeA", exp)
    assert C("eyes_ticket_ok")(_eyes_h(), "nodea", t) is True
    assert C("eyes_ticket_ok")(_eyes_h(), "NODEA", t) is True


def test_eyes_ticket_expired_wrong_node_or_sig():
    exp = int(_time.time()) - 5
    assert C("eyes_ticket_ok")(_eyes_h(), "a", _ticket(b"sekret", "a", exp)) is False
    exp = int(_time.time()) + 100
    assert C("eyes_ticket_ok")(_eyes_h(), "b", _ticket(b"sekret", "a", exp)) is False
    assert C("eyes_ticket_ok")(_eyes_h(), "a", _ticket(b"other", "a", exp)) is False


@pytest.mark.parametrize("bad", [None, "", "nodot", "abc.def", ".", 5])
def test_eyes_ticket_malformed(bad):
    assert C("eyes_ticket_ok")(_eyes_h(), "a", bad) is False


# ---------- _turn_gen_new / _turn_gen_ok ----------

def _tg_h(gen=None):
    return H(_TURN_GEN={}, _TURN_GEN_LOCK=threading.Lock(), _TURN_GEN_V=contextvars.ContextVar("g", default=gen))


def test_turn_gen_new_increments_per_sid():
    h = _tg_h()
    f = C("_turn_gen_new")
    assert [f(h, "a"), f(h, "a"), f(h, "b")] == [1, 2, 1]
    assert f(h, None) == 1 and "" in h._TURN_GEN


def test_turn_gen_new_trims_over_4000():
    h = _tg_h()
    h._TURN_GEN.update({"k%d" % i: 1 for i in range(4000)})
    assert C("_turn_gen_new")(h, "new") == 1
    assert len(h._TURN_GEN) == 3001 and "k0" not in h._TURN_GEN and "new" in h._TURN_GEN


def test_turn_gen_new_error_returns_none():
    class BadLock:
        def __enter__(self):
            raise RuntimeError("x")

        def __exit__(self, *a):
            return False

    h = _tg_h()
    h._TURN_GEN_LOCK = BadLock()
    assert C("_turn_gen_new")(h, "a") is None


def test_turn_gen_ok_semantics():
    f = C("_turn_gen_ok")
    h = _tg_h(gen=None)
    assert f(h, "a") is True  # no generation bound
    h = _tg_h(gen=2)
    h._TURN_GEN["a"] = 2
    assert f(h, "a") is True
    h._TURN_GEN["a"] = 3
    assert f(h, "a") is False
    assert f(h, "") is True and f(h, None) is True
    assert f(h, "unknown") is False  # 0 != 2


def test_turn_gen_ok_error_true():
    h = _tg_h(gen="notint")
    h._TURN_GEN["a"] = 1
    assert C("_turn_gen_ok")(h, "a") is True


# ---------- _review_count_pytest ----------

def test_review_count_pytest_summary():
    r = C("_review_count_pytest")(H(_re=re), "collected 12 items\n== 9 passed, 2 failed, 1 skipped, 3 errors in 1s ==")
    assert r == {"passed": 9, "failed": 2, "error": 3, "skipped": 1, "collected": 12}


def test_review_count_pytest_empty_and_singular():
    z = {"passed": 0, "failed": 0, "error": 0, "skipped": 0, "collected": 0}
    assert C("_review_count_pytest")(H(_re=re), "") == z
    assert C("_review_count_pytest")(H(_re=re), None) == z
    r = C("_review_count_pytest")(H(_re=re), "1 error in 0.1s, collected 1 item")
    assert r["error"] == 1 and r["collected"] == 1


def test_review_count_pytest_case_and_sums_repeats():
    r = C("_review_count_pytest")(H(_re=re), "2 PASSED then 3 passed; 4 deselected")
    assert r["passed"] == 5


# ---------- _plugin_disabled_set ----------

def _pd_h(path):
    logs = []
    return H(_PLUGINS_DISABLED_PATH=str(path), _plugin_log=lambda *a: logs.append(a), json=_json), logs


def test_plugin_disabled_list_and_dict(tmp_path):
    p = tmp_path / "d.json"
    p.write_text(_json.dumps(["a", 2, "a"]))
    h, _ = _pd_h(p)
    assert C("_plugin_disabled_set")(h) == {"a", "2"}
    p.write_text(_json.dumps({"disabled": ["x"]}))
    assert C("_plugin_disabled_set")(h) == {"x"}
    p.write_text(_json.dumps({"other": 1}))
    assert C("_plugin_disabled_set")(h) == set()


def test_plugin_disabled_missing_is_empty(tmp_path):
    h, logs = _pd_h(tmp_path / "none.json")
    assert C("_plugin_disabled_set")(h) == set() and not logs


def test_plugin_disabled_corrupt_fail_closed(tmp_path):
    p = tmp_path / "d.json"
    p.write_text("{oops")
    h, logs = _pd_h(p)
    assert C("_plugin_disabled_set")(h) == {"__corrupt__"}
    assert logs and logs[0][1] == "error"


# ---------- _nt5_app_component ----------

def _nt5_h():
    return H(_NT5_APPS={"my_app": ("pkg.x", "pkg.x/.Main")}, _folda=lambda s: s)


def test_nt5_app_component_empty():
    f = C("_nt5_app_component")
    assert f(_nt5_h(), None) == ("", "") and f(_nt5_h(), "  ") == ("", "")


def test_nt5_app_component_known_and_normalized():
    assert C("_nt5_app_component")(_nt5_h(), " My App ") == ("pkg.x", "pkg.x/.Main")


def test_nt5_app_component_slash_dot_unknown():
    f = C("_nt5_app_component")
    assert f(_nt5_h(), "com.a/.Act") == ("com.a", "com.a/.Act")
    assert f(_nt5_h(), "com.a") == ("com.a", "com.a/.Main")
    assert f(_nt5_h(), "plainword") == ("", "")


# ---------- _nt4_vault_f ----------

def test_nt4_vault_f_no_key_none():
    assert C("_nt4_vault_f")(H(_nt4_vault_key=lambda: ""), None) is None


def test_nt4_vault_f_invalid_key_none():
    pytest.importorskip("cryptography")
    assert C("_nt4_vault_f")(H(_nt4_vault_key=lambda: "notakey"), None) is None


def test_nt4_vault_f_valid_key_roundtrip():
    fernet = pytest.importorskip("cryptography.fernet")
    k = fernet.Fernet.generate_key().decode()
    f = C("_nt4_vault_f")(H(_nt4_vault_key=lambda: k))
    assert f.decrypt(f.encrypt(b"abc")) == b"abc"


# ---------- _nt3_parse_at ----------

def test_nt3_parse_at_formats_equivalent():
    h = H(time=_time)
    base = _time.mktime(_time.strptime("2026-10-21 10:00:00", "%Y-%m-%d %H:%M:%S"))
    f = C("_nt3_parse_at")
    for s in ("2026-10-21T10:00:00", "2026-10-21T10:00:00Z", "2026-10-21 10:00:00",
              "2026-10-21T10:00:00+00:00", "2026-10-21T10:00:00.123", " 2026-10-21T10:00:00 "):
        assert f(h, s) == base
    assert f(h, "2026-10-21T10:00") == base
    assert f(h, "2026-10-21 10:00") == base


@pytest.mark.parametrize("bad", [None, "", "  ", "garbage", "2026-13-01T00:00:00", 0])
def test_nt3_parse_at_invalid_none(bad):
    assert C("_nt3_parse_at")(H(time=_time), bad) is None


# ---------- _nt3_sched_log ----------

def test_nt3_sched_log_writes_somewhere(tmp_path):
    log_target = str(tmp_path / "out" / "schedule.log")

    def fake_makedirs(p, exist_ok=False):
        if str(p).startswith("/var/log"):
            raise PermissionError("no")
        return os.makedirs(p, exist_ok=exist_ok)

    fos = types.SimpleNamespace(path=os.path, makedirs=fake_makedirs)
    h = H(DATA_DIR=str(tmp_path), _nt_iso=lambda: "T0", os=fos)
    assert C("_nt3_sched_log")(h, "hello") == log_target
    assert Path(log_target).read_text(encoding="utf-8") == "T0 hello\n"
    assert C("_nt3_sched_log")(h, "again") == log_target
    assert Path(log_target).read_text(encoding="utf-8").splitlines() == ["T0 hello", "T0 again"]


def test_nt3_sched_log_all_fail_empty():
    def boom(*a, **k):
        raise OSError("no")

    fos = types.SimpleNamespace(path=os.path, makedirs=boom)
    assert C("_nt3_sched_log")(H(DATA_DIR="/x", _nt_iso=lambda: "T", os=fos), "m") == ""


# ---------- _gama_fmt ----------

def test_gama_fmt_cached_value_returned_without_load():
    sentinel = object()
    h = H(WORKDIR="/nonexistent", _FMT=[sentinel], log=lambda *a: None, os=os)
    assert C("_gama_fmt")(h) is sentinel


def test_gama_fmt_loads_module_from_workdir(tmp_path):
    (tmp_path / "gama_fmt.py").write_text("X = 42\n")
    h = H(WORKDIR=str(tmp_path), _FMT=[None], log=lambda *a: None, os=os)
    m = C("_gama_fmt")(h)
    assert m.X == 42 and h._FMT[0] is m


def test_gama_fmt_missing_sets_false_and_logs():
    logs = []
    h = H(WORKDIR="/nonexistent_dir_xyz", _FMT=[None], log=lambda *a: logs.append(a), os=os)
    assert C("_gama_fmt")(h) is False
    assert h._FMT[0] is False and logs and logs[0][1] == "warn"
    assert C("_gama_fmt")(h) is False and len(logs) == 1  # cached False


# ---------- _mcp_cfg_count ----------

def test_mcp_cfg_count_cached():
    h = H(WORKDIR="/nonexistent", _MCP_CFG_N=[7], os=os)
    assert C("_mcp_cfg_count")(h) == 7


def test_mcp_cfg_count_from_module(tmp_path):
    (tmp_path / "gama_mcp_stdio.py").write_text("def default_servers():\n    return [1, 2, 3]\n")
    h = H(WORKDIR=str(tmp_path), _MCP_CFG_N=[None], os=os)
    assert C("_mcp_cfg_count")(h) == 3 and h._MCP_CFG_N[0] == 3


def test_mcp_cfg_count_none_servers_zero(tmp_path):
    (tmp_path / "gama_mcp_stdio.py").write_text("def default_servers():\n    return None\n")
    assert C("_mcp_cfg_count")(H(WORKDIR=str(tmp_path), _MCP_CFG_N=[None], os=os)) == 0


def test_mcp_cfg_count_missing_or_broken_zero(tmp_path):
    h = H(WORKDIR=str(tmp_path), _MCP_CFG_N=[None], os=os)
    assert C("_mcp_cfg_count")(h) == 0 and h._MCP_CFG_N[0] == 0
    (tmp_path / "gama_mcp_stdio.py").write_text("raise RuntimeError('x')\n")
    assert C("_mcp_cfg_count")(H(WORKDIR=str(tmp_path), _MCP_CFG_N=[None], os=os)) == 0


# ---------- fleet_all (fake requests, no network) ----------

class _Resp:
    def __init__(self, j):
        self._j = j

    def json(self):
        return self._j


def _fleet_h(resp=None, exc=None, config=None):
    calls = []

    def post(url, json=None, timeout=None):
        calls.append((url, json, timeout))
        if exc:
            raise exc
        return resp

    return H(CONFIG=config if config is not None else {}, os=os, requests=H(post=post)), calls


def test_fleet_all_requests_missing():
    r = C("fleet_all")(H(CONFIG={}, os=os, requests=None), "cmd")
    assert r == {"ok": False, "err": "requests is not installed"}


def test_fleet_all_success_and_default_url(monkeypatch):
    monkeypatch.delenv("GAMA_HC_TOKEN", raising=False)
    h, calls = _fleet_h(_Resp({"results": {"a": {"ok": True}, "b": {"ok": False}}}), config={"hc_tok": "T"})
    r = C("fleet_all")(h, "ls")
    assert r == {"ok": True, "results": {"a": {"ok": True}, "b": {"ok": False}}, "fails": ["b"]}
    assert calls == [("http://127.0.0.1:7200/fleet", {"cmd": "ls", "tok": "T"}, 120)]


def test_fleet_all_env_token_config_url_timeout_and_alt_keys(monkeypatch):
    monkeypatch.setenv("GAMA_HC_TOKEN", "ENVTOK")
    h, calls = _fleet_h(_Resp({"rezultati": {"n": None}, "fails": ["z"]}),
                        config={"fleet_most": "http://x/f", "hc_tok": "C"})
    r = C("fleet_all")(h, "c", timeout=5)
    assert r["results"] == {"n": None} and r["fails"] == ["z"]
    assert calls[0] == ("http://x/f", {"cmd": "c", "tok": "ENVTOK"}, 5)


def test_fleet_all_empty_json_and_error():
    h, _ = _fleet_h(_Resp(None))
    assert C("fleet_all")(h, "c") == {"ok": True, "results": {}, "fails": []}
    h, _ = _fleet_h(exc=RuntimeError("boom"))
    r = C("fleet_all")(h, "c")
    assert r["ok"] is False and r["err"] == "fleet_all: boom"


# ---------- wa_status (fake requests, no network) ----------

class _WaResp:
    def __init__(self, data, bad=False):
        self._d, self._bad = data, bad

    def raise_for_status(self):
        if self._bad:
            raise RuntimeError("HTTP 500")

    def json(self):
        return self._d


def _wa_h(resp, session="main", exc=None):
    seen = []

    def get(url, headers=None, timeout=None):
        seen.append((url, headers, timeout))
        if exc:
            raise exc
        return resp

    return H(_wa_base=lambda: "http://wa", _wa_headers=lambda: {"X": "1"}, _wa_session=lambda: session,
             requests=H(get=get)), seen


def test_wa_status_found_session():
    h, seen = _wa_h(_WaResp([{"name": "other"}, {"name": "main", "status": "WORKING", "me": {"id": "1@c.us"}}]))
    assert C("wa_status")(h) == {"ok": True, "session": "main", "status": "WORKING", "me": "1@c.us"}
    assert seen == [("http://wa/api/sessions", {"X": "1"}, 10)]


def test_wa_status_session_missing_and_empty():
    h, _ = _wa_h(_WaResp([{"name": "other"}]))
    assert C("wa_status")(h) == {"ok": True, "session": None, "status": None, "me": None}
    h, _ = _wa_h(_WaResp(None))
    assert C("wa_status")(h)["ok"] is True


def test_wa_status_errors_and_no_requests():
    h, _ = _wa_h(_WaResp([], bad=True))
    r = C("wa_status")(h)
    assert r["ok"] is False and "HTTP 500" in r["err"]
    h, _ = _wa_h(None, exc=ConnectionError("down"))
    assert C("wa_status")(h)["err"] == "wa_status: down"
    h.requests = None
    assert C("wa_status")(h) == {"ok": False, "err": "requests is not installed"}


# ---------- _recall_relevant ----------

def _rr_h():
    return H(_folda=lambda s: s, re=re)


def test_recall_relevant_empty_query_true():
    f = C("_recall_relevant")
    assert f(_rr_h(), {}, "") is True
    assert f(_rr_h(), {}, "a b") is True  # all tokens < 3 chars


def test_recall_relevant_single_token():
    f = C("_recall_relevant")
    assert f(_rr_h(), {"text": "about python"}, "python") is True
    assert f(_rr_h(), {"text": "about java"}, "python") is False


def test_recall_relevant_threshold_60_percent():
    f = C("_recall_relevant")
    q = "alpha beta gamma delta epsilon"  # need round(3.0)=3
    assert f(_rr_h(), {"text": "alpha beta gamma"}, q) is True
    assert f(_rr_h(), {"text": "alpha beta"}, q) is False
    assert f(_rr_h(), {"text": "alpha"}, "alpha beta") is False  # need max(2, 1)=2


def test_recall_relevant_fields_ref_content_and_case():
    f = C("_recall_relevant")
    assert f(_rr_h(), {"ref": "Notes", "content": "PYTHON stuff"}, "python notes") is True


def test_recall_relevant_error_true():
    h = H(_folda=lambda s: 1 / 0, re=re)
    assert C("_recall_relevant")(h, {}, "abc") is True


# ---------- _say_from_result ----------

def test_say_from_result_non_dict():
    f = C("_say_from_result")
    h = H(json=_json)
    assert f(h, "hi") == "hi" and f(h, None) == "" and f(h, 12) == "12"
    assert len(f(h, "x" * 2000)) == 1200


def test_say_from_result_key_priority_and_strip():
    f = C("_say_from_result")
    h = H(json=_json)
    assert f(h, {"out": "o", "say": "  s  "}) == "s"
    assert f(h, {"say": "   ", "answer": "a"}) == "a"
    assert f(h, {"say": 5, "info": "i"}) == "i"
    assert len(f(h, {"text": "y" * 3000})) == 1200


def test_say_from_result_fallback_json_and_error():
    f = C("_say_from_result")
    assert f(H(json=_json), {"k": "č"}) == '{"k": "č"}'
    assert len(f(H(json=_json), {"k": "z" * 5000})) == 1200

    class Bad:
        @staticmethod
        def dumps(*a, **k):
            raise RuntimeError("x")

    assert f(H(json=Bad), {"k": 1}) == ""


# ---------- _opencode_ask_disabled (subprocess faked) ----------

def _fake_run(monkeypatch, out=None, exc=None, rec=None):
    import subprocess

    def run(cmd, **kw):
        if rec is not None:
            rec.append((cmd, kw))
        if exc:
            raise exc
        return types.SimpleNamespace(stdout=out)

    monkeypatch.setattr(subprocess, "run", run)


def test_opencode_ask_disabled_cleans_output(monkeypatch):
    rec = []
    _fake_run(monkeypatch, out="> build x\n\x1b[31mred\x1b[0m done \n", rec=rec)
    assert C("_opencode_ask_disabled")(H(_re=re), "prompt") == "red done"
    cmd, kw = rec[0]
    assert cmd == ["opencode", "run"] and kw["input"] == "prompt" and kw["timeout"] == 900


def test_opencode_ask_disabled_timeout_floor_and_tail(monkeypatch):
    rec = []
    _fake_run(monkeypatch, out="a" * 7000, rec=rec)
    r = C("_opencode_ask_disabled")(H(_re=re), "p", timeout=1)
    assert len(r) == 6000 and rec[0][1]["timeout"] == 30


def test_opencode_ask_disabled_empty_and_error(monkeypatch):
    _fake_run(monkeypatch, out=None)
    assert C("_opencode_ask_disabled")(H(_re=re), "p") == ""
    _fake_run(monkeypatch, exc=FileNotFoundError("nope"))
    assert C("_opencode_ask_disabled")(H(_re=re), "p") == ""
    assert C("_opencode_ask_disabled")(H(_re=re), "p", timeout="bad") == ""


# ---------- _llm_phase ----------

def test_llm_phase_ingress_chat_loop():
    f = C("_llm_phase")
    u, a = {"role": "user"}, {"role": "assistant"}
    assert f(None, []) == "ingress" and f(None, None) == "ingress"
    assert f(None, [{"role": "system"}, u]) == "ingress"
    assert f(None, [{"role": "system"}, u, a]) == "chat"
    assert f(None, [u, a, {"role": "tool"}]) == "loop"
    assert f(None, [u, {"role": "function"}]) == "loop"


def test_llm_phase_ignores_non_dicts_and_errors():
    f = C("_llm_phase")
    assert f(None, ["x", None, {"role": "user"}]) == "ingress"
    assert f(None, 5) == "?"


# ---------- _provider_base_local ----------

def _pb_h():
    return H(urllib=urllib)


@pytest.mark.parametrize("base", [
    "http://localhost:11434", "http://127.0.0.1/v1", "http://[::1]:8080", "http://foo.localhost/",
    "http://10.0.0.5", "http://192.168.1.2:1234/v1", "http://172.16.0.1", "http://169.254.1.1",
    "HTTP://LOCALHOST",
])
def test_provider_base_local_true(base):
    assert C("_provider_base_local")(_pb_h(), base) is True


@pytest.mark.parametrize("base", [
    "https://api.openai.com/v1", "http://8.8.8.8", "http://example.com", "", None, "not a url", "http://",
])
def test_provider_base_local_false(base):
    assert C("_provider_base_local")(_pb_h(), base) is False


# ---------- _is_timeout ----------

class _FakeReqExc:
    class Timeout(Exception):
        pass


def _to_h(requests=None):
    return H(requests=requests if requests is not None else H(exceptions=_FakeReqExc), socket=socket)


def test_is_timeout_builtin_and_socket():
    f = C("_is_timeout")
    assert f(_to_h(), TimeoutError()) is True
    assert f(_to_h(), socket.timeout()) is True


def test_is_timeout_requests_and_name_heuristic():
    f = C("_is_timeout")
    assert f(_to_h(), _FakeReqExc.Timeout()) is True

    class ReadTimeoutError(Exception):
        pass

    assert f(_to_h(), ReadTimeoutError()) is True
    assert f(_to_h(), ValueError("timeout")) is False


def test_is_timeout_requests_none_or_no_exceptions():
    f = C("_is_timeout")
    h = H(requests=None, socket=socket)
    assert f(h, ValueError()) is False
    assert f(h, TimeoutError()) is True
    assert f(H(requests=H(), socket=socket), ValueError()) is False


# ---------- _req_begin ----------

def _rb_h(seq=0, lock=None):
    return H(_REQ_ACTIVE={}, _REQ_LOCK=lock or threading.Lock(), _REQ_SEQ=[seq],
             threading=threading, time=H(time=lambda: 42.0))


def test_req_begin_registers_request():
    h = _rb_h()
    assert C("_req_begin")(h, "GET", "/chat?x=1") == 1
    assert h._REQ_ACTIVE[1] == {"tid": threading.get_ident(), "method": "GET", "path": "/chat", "start_ts": 42.0}
    assert C("_req_begin")(h, None, None) == 2
    assert h._REQ_ACTIVE[2]["method"] == "" and h._REQ_ACTIVE[2]["path"] == ""


def test_req_begin_path_truncated_300():
    h = _rb_h()
    C("_req_begin")(h, "POST", "/" + "a" * 500)
    assert len(h._REQ_ACTIVE[1]["path"]) == 300


def test_req_begin_error_none():
    class BadLock:
        def __enter__(self):
            raise RuntimeError("x")

        def __exit__(self, *a):
            return False

    assert C("_req_begin")(_rb_h(lock=BadLock()), "GET", "/") is None
