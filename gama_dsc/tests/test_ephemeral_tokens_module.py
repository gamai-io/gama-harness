"""Offline characterization tests for gama_ephemeral_tokens and the harness wrappers."""
import contextvars
import json
import os
import threading
import time
import types

import pytest

import gama_ephemeral_tokens as et
import gama_harness as g


def _ns(**kw):
    h = types.SimpleNamespace(
        os=os, json=json, time=time,
        _EPH_TOKENS={}, _EPH_LOADED=[False], _EPH_LOCK=threading.RLock(),
        _INVITES={}, _INV_LOCK=threading.Lock(), _INV_MAX=3,
        _JOIN_HITS={}, _JOIN_LOCK=threading.Lock(),
        CONFIG={}, _CUR_TOKEN_V=contextvars.ContextVar("t", default=""),
        _external_profile=lambda: False, _profile_full=lambda: False,
        _grant_active=lambda: False, _grant_info=lambda sid=None: (False, "", 0),
        _is_owner_token=lambda t: False, _owner_active=lambda: False,
        _owner_token_ok=lambda: False, _token_admin_ok=lambda: False,
        _grant_set=lambda *a, **k: None,
        logs=[],
    )
    h.log = lambda *a, **k: h.logs.append(a)
    h._eph_store_path = lambda: et.eph_store_path(h)
    h._eph_load_locked = lambda: et.eph_load_locked(h)
    h._eph_save_locked = lambda: et.eph_save_locked(h)
    h._superadmin = lambda sid=None: et.superadmin(h, sid)
    for k, v in kw.items():
        setattr(h, k, v)
    return h


def _boom(*a, **k):
    raise RuntimeError("boom")


@pytest.fixture
def h(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_EPH_TOKENS_FILE", str(tmp_path / "eph.json"))
    return _ns()


# ---- store path ----
def test_store_path_env(h, tmp_path):
    assert et.eph_store_path(h) == str(tmp_path / "eph.json")


def test_store_path_default(monkeypatch):
    monkeypatch.delenv("GAMA_EPH_TOKENS_FILE", raising=False)
    p = et.eph_store_path(_ns())
    assert p.endswith("_eph_tokens.json")
    assert os.path.dirname(p) == os.path.dirname(os.path.abspath(et.__file__))


def test_store_path_error_returns_empty():
    bad = types.SimpleNamespace(os=types.SimpleNamespace())
    assert et.eph_store_path(bad) == ""


# ---- load / save ----
def test_load_keeps_unexpired_only(h, tmp_path):
    now = time.time()
    (tmp_path / "eph.json").write_text(json.dumps({
        "a": {"exp": now + 100}, "b": {"exp": now - 5}, "c": "junk", "d": {}}))
    et.eph_load_locked(h)
    assert list(h._EPH_TOKENS) == ["a"]
    assert h._EPH_LOADED[0] is True


def test_load_only_once(h, tmp_path):
    et.eph_load_locked(h)
    (tmp_path / "eph.json").write_text(json.dumps({"a": {"exp": time.time() + 99}}))
    et.eph_load_locked(h)
    assert h._EPH_TOKENS == {}


def test_load_missing_and_corrupt_and_nondict(h, tmp_path):
    et.eph_load_locked(h)
    assert h._EPH_TOKENS == {}
    h2 = _ns()
    (tmp_path / "eph.json").write_text("{not json")
    et.eph_load_locked(h2)
    assert h2._EPH_TOKENS == {} and h2._EPH_LOADED[0]
    h3 = _ns()
    (tmp_path / "eph.json").write_text("[1,2]")
    et.eph_load_locked(h3)
    assert h3._EPH_TOKENS == {}


def test_save_roundtrip_and_perms(h, tmp_path):
    h._EPH_TOKENS["x"] = {"sid": "s", "exp": time.time() + 50}
    et.eph_save_locked(h)
    p = tmp_path / "eph.json"
    assert json.loads(p.read_text()) == h._EPH_TOKENS
    assert not (tmp_path / "eph.json.tmp").exists()
    assert (p.stat().st_mode & 0o777) == 0o600


def test_save_empty_path_noop(h, tmp_path):
    h._eph_store_path = lambda: ""
    et.eph_save_locked(h)
    assert list(tmp_path.iterdir()) == []


def test_save_error_swallowed(h, tmp_path):
    h._eph_store_path = lambda: str(tmp_path / "nodir" / "x.json")
    et.eph_save_locked(h)  # no raise


# ---- token / issue ----
def test_token_lookup_blank_unknown(h):
    assert et.eph_token(h, "") is None
    assert et.eph_token(h, None) is None
    assert et.eph_token(h, "  ") is None
    assert et.eph_token(h, "nope") is None


def test_token_returns_copy_and_strips(h):
    h._EPH_TOKENS["t"] = {"sid": "s", "exp": time.time() + 100}
    r = et.eph_token(h, " t ")
    assert r["sid"] == "s"
    r["sid"] = "changed"
    assert h._EPH_TOKENS["t"]["sid"] == "s"


def test_token_expired_removed_and_persisted(h, tmp_path):
    h._EPH_LOADED[0] = True
    h._EPH_TOKENS["t"] = {"exp": time.time() - 1}
    assert et.eph_token(h, "t") is None
    assert "t" not in h._EPH_TOKENS
    assert json.loads((tmp_path / "eph.json").read_text()) == {}


def test_token_error_returns_none():
    assert et.eph_token(_ns(_EPH_LOCK=object()), "t") is None


def test_issue_defaults_and_persist(h, tmp_path):
    t = et.eph_issue(h)
    assert t
    r = h._EPH_TOKENS[t]
    assert r["sid"] == "" and r["scopes"] == ["read", "chat", "write"]
    assert 43200 - 5 < r["exp"] - time.time() <= 43200
    assert t in json.loads((tmp_path / "eph.json").read_text())


def test_issue_custom_scopes_sid_ttl(h):
    t = et.eph_issue(h, sid="abc", scopes=("admin",), ttl=120)
    r = h._EPH_TOKENS[t]
    assert r["sid"] == "abc" and r["scopes"] == ["admin"]
    assert 115 < r["exp"] - time.time() <= 120


def test_issue_ttl_min_60_and_zero_default(h):
    r = h._EPH_TOKENS[et.eph_issue(h, ttl=1)]
    assert 55 < r["exp"] - time.time() <= 60
    r0 = h._EPH_TOKENS[et.eph_issue(h, ttl=0)]
    assert r0["exp"] - time.time() > 43000


def test_issue_unique_tokens(h):
    assert et.eph_issue(h) != et.eph_issue(h)


def test_issue_purges_expired(h):
    h._EPH_LOADED[0] = True
    h._EPH_TOKENS["old"] = {"exp": time.time() - 1}
    et.eph_issue(h)
    assert "old" not in h._EPH_TOKENS


def test_issue_cap_trims_oldest_50(h):
    h._EPH_LOADED[0] = True
    now = time.time()
    for i in range(201):
        h._EPH_TOKENS["k%d" % i] = {"exp": now + 1000 + i}
    t = et.eph_issue(h)
    assert len(h._EPH_TOKENS) == 201 - 50 + 1
    assert "k0" not in h._EPH_TOKENS and "k49" not in h._EPH_TOKENS
    assert "k50" in h._EPH_TOKENS and t in h._EPH_TOKENS


def test_issue_error_returns_empty_string():
    assert et.eph_issue(_ns(_EPH_LOCK=object())) == ""


def test_issue_then_token_roundtrip(h):
    t = et.eph_issue(h, sid="z")
    assert et.eph_token(h, t)["sid"] == "z"


# ---- master token ----
def test_master_token_config_over_env(h, monkeypatch):
    monkeypatch.setenv("GAMA_HARNESS_TOKEN", "envtok")
    h.CONFIG = {"token": "cfg"}
    assert et.master_token(h) == "cfg"
    h.CONFIG = {}
    assert et.master_token(h) == "envtok"
    monkeypatch.delenv("GAMA_HARNESS_TOKEN")
    assert et.master_token(h) == ""


def test_master_token_config_error_falls_back_env(h, monkeypatch):
    monkeypatch.setenv("GAMA_HARNESS_TOKEN", "envtok")
    h.CONFIG = None
    assert et.master_token(h) == "envtok"


# ---- invites ----
def test_invite_mint_shape_and_ttl_clamp(h):
    r = et.invite_mint(h)
    assert set(r) == {"code", "sid", "expires_in_s", "superadmin"}
    assert r["expires_in_s"] == 900 and r["superadmin"] is False
    assert r["sid"].startswith("ui-")
    assert et.invite_mint(h, ttl=1)["expires_in_s"] == 60
    assert et.invite_mint(h, ttl=99999)["expires_in_s"] == 3600
    assert h._INVITES[r["code"]]["sa"] is False


def test_invite_mint_log_hides_code(h):
    r = et.invite_mint(h, sid="mysid")
    assert r["sid"] == "mysid"
    assert r["code"] not in str(h.logs)
    assert "INVITE_MINT_V1" in h.logs[-1][0]


def test_invite_mint_superadmin_grants():
    calls = []
    h = _ns(_grant_set=lambda *a: calls.append(a))
    r = et.invite_mint(h, ttl=100, superadmin=True, sid="s1")
    assert calls == [("s1", "superadmin", 43200.0)]
    assert h._INVITES[r["code"]]["sa"] is True
    calls.clear()
    et.invite_mint(h, ttl=3600, superadmin=True, sid="s1")
    # grant TTL is max(43200.0, ttl*4); clamped invite ttl<=3600 keeps the 43200 floor
    assert calls[0][2] == 43200.0


def test_invite_mint_not_superadmin_no_grant():
    calls = []
    h = _ns(_grant_set=lambda *a: calls.append(a))
    et.invite_mint(h)
    assert calls == []


def test_invite_mint_max_evicts_soonest_expiring(h):
    a = et.invite_mint(h, ttl=100)["code"]
    b = et.invite_mint(h, ttl=200)["code"]
    c = et.invite_mint(h, ttl=300)["code"]
    d = et.invite_mint(h, ttl=400)["code"]
    assert len(h._INVITES) == 3
    assert a not in h._INVITES and {b, c, d} == set(h._INVITES)


def test_invite_mint_purges_expired(h):
    h._INVITES["dead"] = {"exp": time.time() - 1}
    et.invite_mint(h)
    assert "dead" not in h._INVITES


def test_invite_mint_error_none():
    assert et.invite_mint(_ns(_INV_LOCK=object())) is None


def test_invite_take_single_use(h):
    r = et.invite_mint(h, sid="q")
    v = et.invite_take(h, r["code"])
    assert v["sid"] == "q" and v["sa"] is False
    assert et.invite_take(h, r["code"]) is None


def test_invite_take_unknown_blank_expired(h):
    assert et.invite_take(h, "x") is None
    assert et.invite_take(h, None) is None
    h._INVITES["e"] = {"exp": time.time() - 1}
    assert et.invite_take(h, "e") is None
    assert "e" not in h._INVITES


def test_invite_take_nondict_and_error(h):
    h._INVITES["n"] = "str"
    assert et.invite_take(h, "n") is None
    assert et.invite_take(_ns(_INV_LOCK=object()), "n") is None


# ---- join rate ----
def test_join_rate_limit_8_per_minute(h):
    assert all(et.join_rate_ok(h, "1.1.1.1") for _ in range(8))
    assert et.join_rate_ok(h, "1.1.1.1") is False
    assert et.join_rate_ok(h, "2.2.2.2") is True


def test_join_rate_old_hits_expire(h):
    h._JOIN_HITS["ip"] = [time.time() - 61] * 20
    assert et.join_rate_ok(h, "ip") is True
    assert len(h._JOIN_HITS["ip"]) == 1


def test_join_rate_error_allows():
    assert et.join_rate_ok(_ns(_JOIN_LOCK=object()), "ip") is True


# ---- sa_bypass / superadmin / no_limit ----
def test_sa_bypass_false_when_not_superadmin(h):
    assert et.sa_bypass(h, "gate", "n", "r") is False
    assert h.logs == []


def test_sa_bypass_true_logs_truncated(h):
    h._superadmin = lambda: True
    assert et.sa_bypass(h, "GATE", "n" * 100, "r" * 300) is True
    msg, lvl = h.logs[-1]
    assert lvl == "warn" and "SUPERADMIN_AUDIT_V1: GATE" in msg
    assert "n" * 40 in msg and "n" * 41 not in msg
    assert "r" * 140 in msg and "r" * 141 not in msg


def test_sa_bypass_error_false(h):
    h._superadmin = _boom
    assert et.sa_bypass(h, "g") is False


def test_superadmin_external_profile_blocks_all(h):
    h._external_profile = lambda: True
    h._owner_token_ok = lambda: True
    assert et.superadmin(h) is False


@pytest.mark.parametrize("attr", ["_owner_token_ok", "_owner_active", "_token_admin_ok"])
def test_superadmin_owner_and_admin_token(h, attr):
    setattr(h, attr, lambda: True)
    assert et.superadmin(h) is True


def test_superadmin_is_owner_token_from_ctx(h):
    h._is_owner_token = lambda t: t == "own"
    assert et.superadmin(h) is False
    h._CUR_TOKEN_V.set("own")
    assert et.superadmin(h) is True


def test_superadmin_token_check_error_falls_to_grant(h):
    h._token_admin_ok = _boom
    h._grant_info = lambda sid=None: (True, "superadmin", 1)
    assert et.superadmin(h, "s") is True


def test_superadmin_grant_levels_and_sid(h):
    seen = []

    def gi(sid=None):
        seen.append(sid)
        return (True, "admin", 1)
    h._grant_info = gi
    assert et.superadmin(h, "sid9") is False
    assert seen == ["sid9"]
    h._grant_info = lambda sid=None: (False, "superadmin", 1)
    assert et.superadmin(h) is False


def test_superadmin_error_false(h):
    h._external_profile = _boom
    assert et.superadmin(h) is False


def test_no_limit(h):
    assert et.no_limit(h) is False
    h._profile_full = lambda: True
    assert et.no_limit(h) is True
    h._profile_full = lambda: False
    h._grant_active = lambda: True
    assert et.no_limit(h) is True


def test_no_limit_error_false(h):
    h._profile_full = _boom
    assert et.no_limit(h) is False


# ---- live seams ----
def test_live_seam_store_path_and_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_EPH_TOKENS_FILE", str(tmp_path / "live.json"))
    assert g._eph_store_path() == str(tmp_path / "live.json")
    monkeypatch.setattr(g, "_EPH_TOKENS", {})
    monkeypatch.setattr(g, "_EPH_LOADED", [True])
    t = g._eph_issue("sx", scopes=["read"], ttl=300)
    assert g._eph_token(t)["scopes"] == ["read"]
    assert t in json.loads((tmp_path / "live.json").read_text())


def test_live_master_token(monkeypatch):
    monkeypatch.setattr(g, "CONFIG", {"token": "T1"})
    assert g._master_token() == "T1"


def test_live_invite_and_join(monkeypatch):
    monkeypatch.setattr(g, "_INVITES", {})
    monkeypatch.setattr(g, "_JOIN_HITS", {})
    monkeypatch.setattr(g, "_grant_set", lambda *a, **k: None)
    monkeypatch.setattr(g, "log", lambda *a, **k: None)
    r = g._invite_mint(ttl=100, sid="live")
    assert g._invite_take(r["code"])["sid"] == "live"
    assert g._invite_take(r["code"]) is None
    assert all(g._join_rate_ok("9.9.9.9") for _ in range(8))
    assert g._join_rate_ok("9.9.9.9") is False


def test_live_superadmin_sa_bypass_no_limit(monkeypatch):
    monkeypatch.setattr(g, "_external_profile", lambda: False)
    monkeypatch.setattr(g, "_owner_token_ok", lambda: True)
    monkeypatch.setattr(g, "log", lambda *a, **k: None)
    assert g._superadmin() is True
    assert g._sa_bypass("w", "n", "r") is True
    monkeypatch.setattr(g, "_profile_full", lambda: True)
    assert g._no_limit() is True


# ---- wrapper forwarding ----
def test_wrapper_kwarg_forwarding(monkeypatch):
    rec = {}

    def mk(name, ret):
        def f(harness, *a, **k):
            rec[name] = (harness, a, k)
            return ret
        return f
    monkeypatch.setattr(g, "_eph_issue_core", mk("issue", "TOK"))
    monkeypatch.setattr(g, "_invite_mint_core", mk("mint", {"code": "c"}))
    monkeypatch.setattr(g, "_sa_bypass_core", mk("sab", True))
    monkeypatch.setattr(g, "_superadmin_core", mk("sa", True))
    monkeypatch.setattr(g, "_eph_token_core", mk("tok", None))
    monkeypatch.setattr(g, "_invite_take_core", mk("take", None))
    monkeypatch.setattr(g, "_join_rate_ok_core", mk("join", True))
    assert g._eph_issue("s", scopes=["a"], ttl=77.0) == "TOK"
    assert rec["issue"][2] == {"sid": "s", "scopes": ["a"], "ttl": 77.0}
    assert g._invite_mint(ttl=5.0, superadmin=True, sid="z") == {"code": "c"}
    assert rec["mint"][2] == {"ttl": 5.0, "superadmin": True, "sid": "z"}
    assert g._sa_bypass("w", name="n", reason="r") is True
    assert rec["sab"][1] == ("w",) and rec["sab"][2] == {"name": "n", "reason": "r"}
    assert g._superadmin("sidx") is True
    assert rec["sa"][2] == {"sid": "sidx"}
    g._eph_token("tt")
    assert rec["tok"][1] == ("tt",)
    g._invite_take("cc")
    assert rec["take"][1] == ("cc",)
    g._join_rate_ok("ip")
    assert rec["join"][1] == ("ip",)
    assert rec["issue"][0] is g and rec["sa"][0] is g
