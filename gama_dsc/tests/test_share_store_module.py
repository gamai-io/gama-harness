"""Characterization tests for extracted gama_share_store.py and harness wrappers."""
import json
import os
import stat
import time
from collections import deque

import pytest

import gama_harness as g
import gama_share_store as ss


@pytest.fixture
def env(tmp_path, monkeypatch):
    f = tmp_path / "_shares.json"
    monkeypatch.setattr(g, "_SHARES_FILE", str(f))
    monkeypatch.setattr(g, "_SHARES", {})
    monkeypatch.setattr(g, "SESSIONS", {})
    monkeypatch.setattr(g, "_sess_owner_ok", lambda sid, tok: True)
    monkeypatch.setattr(g, "_token_admin_ok", lambda tok: False)
    monkeypatch.setattr(g, "_sess_owner_any_cfg", lambda sid, tok: False)
    monkeypatch.setattr(g, "_sid_owner_hash", lambda tok, sid: "own-" + str(tok))
    monkeypatch.setattr(g, "_secret_scrub", lambda s: s)
    monkeypatch.setattr(g, "_strip_meta", lambda s: s)
    return f


def _sess(sid="s1", msgs=None):
    g.SESSIONS[sid] = deque(msgs if msgs is not None else [{"role": "user", "content": "hi", "ts": 1}])


# ---- load / save ----
def test_load_merges_dicts_and_ignores_invalid(env):
    env.write_text(json.dumps({"a": {"sid": "s"}, "b": "notdict", "c": [1], 5: {"x": 1}}))
    g._SHARES["pre"] = {"sid": "p"}
    ss.shares_load(g)
    assert set(g._SHARES) == {"pre", "a", "5"}
    assert g._SHARES["a"] == {"sid": "s"}


def test_load_missing_file_and_bad_json_and_non_dict(env):
    ss.shares_load(g)
    assert g._SHARES == {}
    env.write_text("{not json")
    ss.shares_load(g)
    assert g._SHARES == {}
    env.write_text("[1,2]")
    ss.shares_load(g)
    assert g._SHARES == {}


def test_save_writes_0600_json(env):
    g._SHARES["t"] = {"sid": "s", "exp": 5}
    ss.shares_save(g)
    assert json.loads(env.read_text()) == {"t": {"sid": "s", "exp": 5}}
    assert stat.S_IMODE(os.stat(env).st_mode) == 0o600
    assert [p for p in os.listdir(env.parent) if ".tmp." in p] == []


# ---- create ----
def test_create_rejects_non_owner(env, monkeypatch):
    _sess()
    monkeypatch.setattr(g, "_sess_owner_ok", lambda s, t: False)
    r = ss.share_create(g, "s1", "tok")
    assert r["ok"] is False and r["sid"] == "s1"
    assert g._SHARES == {}


def test_create_admin_allowed_when_not_owner(env, monkeypatch):
    _sess()
    monkeypatch.setattr(g, "_sess_owner_ok", lambda s, t: False)
    monkeypatch.setattr(g, "_token_admin_ok", lambda t: True)
    assert ss.share_create(g, "s1", "tok")["ok"] is True


def test_create_missing_session(env):
    r = ss.share_create(g, "nope", "tok")
    assert r == {"ok": False, "err": "session does not exist", "sid": "nope"}


def test_create_success_defaults(env):
    _sess()
    t0 = time.time()
    r = ss.share_create(g, "s1", "tok")
    assert r["ok"] is True
    t = r["token"]
    assert r["url"] == "/share/%s/view" % t and r["json"] == "/share/" + t
    assert r["ttl_s"] == 86400
    assert abs(r["expires"] - (t0 + 86400)) < 5
    assert g._SHARES[t]["owner"] == "own-tok" and g._SHARES[t]["sid"] == "s1"
    assert t in json.loads(env.read_text())


@pytest.mark.parametrize("inp,exp", [(1, 60), (10, 60), (100, 100), (10 ** 9, 7 * 86400),
                                      (None, 86400), (0, 86400), ("abc", 86400)])
def test_create_ttl_clamp(env, inp, exp):
    _sess()
    assert ss.share_create(g, "s1", "tok", ttl_s=inp)["ttl_s"] == exp


def test_create_cap_20_per_owner(env):
    _sess()
    now = time.time()
    for i in range(20):
        g._SHARES["k%d" % i] = {"sid": "s1", "ts": now, "exp": now + 1000, "owner": "own-tok"}
    r = ss.share_create(g, "s1", "tok")
    assert r["ok"] is False and "max 20" in r["err"]
    # other owner not affected
    assert ss.share_create(g, "s1", "other")["ok"] is True


def test_create_cleans_expired_before_cap(env):
    _sess()
    now = time.time()
    for i in range(20):
        g._SHARES["old%d" % i] = {"sid": "s1", "ts": 1, "exp": now - 5, "owner": "own-tok"}
    r = ss.share_create(g, "s1", "tok")
    assert r["ok"] is True
    assert not any(k.startswith("old") for k in g._SHARES)


# ---- list ----
def test_list_requires_sid_and_owner(env, monkeypatch):
    assert ss.share_list(g, "", "tok") == {"ok": False, "err": "sid is required"}
    monkeypatch.setattr(g, "_sess_owner_ok", lambda s, t: False)
    r = ss.share_list(g, "s1", "tok")
    assert r["ok"] is False and r["sid"] == "s1"


def test_list_scoped_sorted_cleanup_count(env):
    now = time.time()
    g._SHARES.update({
        "a": {"sid": "s1", "ts": now, "exp": now + 500, "owner": "x"},
        "b": {"sid": "s1", "ts": now, "exp": now + 100, "owner": "x"},
        "c": {"sid": "s2", "ts": now, "exp": now + 100, "owner": "x"},
        "dead": {"sid": "s1", "ts": 1, "exp": now - 1, "owner": "x"},
    })
    r = ss.share_list(g, "s1", "tok")
    assert r["ok"] and r["count"] == 2
    assert [i["token"] for i in r["shares"]] == ["b", "a"]
    assert r["shares"][0]["url"] == "/share/b/view" and r["shares"][0]["active"] is True
    assert "dead" not in g._SHARES
    assert "dead" not in json.loads(env.read_text())


def test_list_non_owner_admin_sees_only_own_hash(env, monkeypatch):
    now = time.time()
    g._SHARES.update({
        "mine": {"sid": "s1", "ts": now, "exp": now + 100, "owner": "own-tok"},
        "theirs": {"sid": "s1", "ts": now, "exp": now + 100, "owner": "zzz"},
    })
    # _own is not True (e.g. None) but admin by cfg -> sees all for sid
    monkeypatch.setattr(g, "_sess_owner_ok", lambda s, t: None)
    monkeypatch.setattr(g, "_sess_owner_any_cfg", lambda s, t: True)
    assert ss.share_list(g, "s1", "tok")["count"] == 2


# ---- revoke ----
def test_revoke_validation_and_permission(env, monkeypatch):
    assert ss.share_revoke(g, "", "t", "tok")["err"] == "sid and token are required"
    assert ss.share_revoke(g, "s1", "", "tok")["err"] == "sid and token are required"
    monkeypatch.setattr(g, "_sess_owner_ok", lambda s, t: False)
    r = ss.share_revoke(g, "s1", "t", "tok")
    assert r["ok"] is False and r["sid"] == "s1"


def test_revoke_not_found_and_wrong_sid(env):
    g._SHARES["t"] = {"sid": "other", "exp": time.time() + 99}
    assert ss.share_revoke(g, "s1", "missing", "tok")["err"] == "share link not found"
    assert ss.share_revoke(g, "s1", "t", "tok")["err"] == "share link not found"
    assert "t" in g._SHARES


def test_revoke_wrong_owner_when_admin_only(env, monkeypatch):
    g._SHARES["t"] = {"sid": "s1", "exp": time.time() + 99, "owner": "zzz"}
    monkeypatch.setattr(g, "_sess_owner_ok", lambda s, t: None)
    monkeypatch.setattr(g, "_sess_owner_any_cfg", lambda s, t: False)
    monkeypatch.setattr(g, "_token_admin_ok", lambda t: True)
    # admin bypasses owner check
    assert ss.share_revoke(g, "s1", "t", "tok")["ok"] is True


def test_revoke_success_persists(env):
    g._SHARES["t"] = {"sid": "s1", "exp": time.time() + 99, "owner": "own-tok"}
    r = ss.share_revoke(g, "s1", "t", "tok")
    assert r == {"ok": True, "sid": "s1", "token": "t", "revoked": 1}
    assert "t" not in g._SHARES
    assert json.loads(env.read_text()) == {}


# ---- lookup ----
def _share(tok="t", sid="s1", exp=None):
    g._SHARES[tok] = {"sid": sid, "ts": 10, "exp": exp if exp is not None else time.time() + 99}


def test_lookup_unknown_and_expired(env):
    assert ss.share_lookup(g, "nope") is None
    _share(exp=time.time() - 1)
    assert ss.share_lookup(g, "t") is None
    assert "t" not in g._SHARES
    assert json.loads(env.read_text()) == {}


def test_lookup_default_last_60(env):
    _sess("s1", [{"role": "user", "content": "m%d" % i, "ts": i} for i in range(100)])
    _share()
    r = ss.share_lookup(g, "t")
    assert r["ok"] and r["live"] is True and r["total"] == 100 and r["since"] == 40
    assert len(r["messages"]) == 60 and r["messages"][0]["content"] == "m40"
    assert r["created"] == 10


def test_lookup_since_cursor(env):
    _sess("s1", [{"role": "user", "content": "m%d" % i, "ts": i} for i in range(5)])
    _share()
    r = ss.share_lookup(g, "t", since=3)
    assert [m["content"] for m in r["messages"]] == ["m3", "m4"] and r["since"] == 3
    assert ss.share_lookup(g, "t", since=999)["messages"] == []
    assert ss.share_lookup(g, "t", since=-5)["since"] == 0
    assert ss.share_lookup(g, "t", since="bad")["since"] == 0
    assert ss.share_lookup(g, "t", since=0)["total"] == 5


def test_lookup_scrubs_and_skips_non_dict(env, monkeypatch):
    _sess("s1", ["junk", {"role": "assistant", "content": "SECRET <meta>x", "ts": "7"},
                 {"role": "user", "content": "y" * 5000}])
    _share()
    monkeypatch.setattr(g, "_strip_meta", lambda s: s.replace("<meta>", ""))
    monkeypatch.setattr(g, "_secret_scrub", lambda s: s.replace("SECRET", "[redacted]"))
    r = ss.share_lookup(g, "t")
    assert len(r["messages"]) == 2
    assert r["messages"][0] == {"role": "assistant", "content": "[redacted] x", "ts": 7}
    assert len(r["messages"][1]["content"]) == 4000


def test_lookup_scrub_helper_errors_tolerated(env, monkeypatch):
    _sess("s1", [{"role": "user", "content": "raw", "ts": 1}])
    _share()

    def boom(s):
        raise RuntimeError("x")
    monkeypatch.setattr(g, "_strip_meta", boom)
    monkeypatch.setattr(g, "_secret_scrub", boom)
    assert ss.share_lookup(g, "t")["messages"][0]["content"] == "raw"


def test_lookup_missing_session_gives_empty(env):
    _share(sid="gone")
    r = ss.share_lookup(g, "t")
    assert r["ok"] and r["messages"] == [] and r["total"] == 0


# ---- live monkeypatch seam ----
def test_live_seam_honors_replaced_state_and_helpers(env, monkeypatch):
    _sess()
    new = {}
    monkeypatch.setattr(g, "_SHARES", new)
    r = ss.share_create(g, "s1", "tok")
    assert r["token"] in new
    monkeypatch.setattr(g, "_sess_owner_ok", lambda s, t: False)
    assert ss.share_create(g, "s1", "tok")["ok"] is False
    monkeypatch.setattr(g, "_sid_owner_hash", lambda t, s: "H2")
    monkeypatch.setattr(g, "_sess_owner_ok", lambda s, t: True)
    r2 = ss.share_create(g, "s1", "tok")
    assert new[r2["token"]]["owner"] == "H2"


# ---- wrappers ----
def test_wrappers_delegate(monkeypatch):
    calls = []
    for name in ("shares_load", "shares_save", "share_create", "share_list",
                 "share_revoke", "share_lookup"):
        monkeypatch.setattr(g, "_%s_core" % name,
                            (lambda n: lambda *a, **k: calls.append((n, a, k)) or n)(name))
    assert g._shares_load() == "shares_load"
    assert g._shares_save() == "shares_save"
    assert g._share_create("s", "tk", ttl_s=77) == "share_create"
    assert g._share_list("s", "tk") == "share_list"
    assert g._share_revoke("s", "st", "tk") == "share_revoke"
    assert g._share_lookup("t", since=4) == "share_lookup"
    d = {n: (a, k) for n, a, k in calls}
    assert d["shares_load"][0] == (g,) or d["shares_load"][0][0] is g
    assert d["share_create"] == ((g, "s", "tk"), {"ttl_s": 77})
    assert d["share_list"] == ((g, "s", "tk"), {})
    assert d["share_revoke"] == ((g, "s", "st", "tk"), {})
    assert d["share_lookup"] == ((g, "t"), {"since": 4})
