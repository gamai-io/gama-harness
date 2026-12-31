"""Offline characterization tests for gama_nt4_vault.nt4_vault and harness wrapper g._nt4_vault.

Note: module actions are add|list|use|remove (not get/set/delete).
"""
import json
import re
import threading
import time
import types

import pytest

import gama_harness as g
import gama_nt4_vault as mod


class FakeFernet:
    def encrypt(self, b):
        return b"enc:" + b[::-1]

    def decrypt(self, b):
        if not b.startswith(b"enc:"):
            raise ValueError("bad token")
        return b[4:][::-1]


def _ns(tmp_path, fernet="default", save_ok=True, cdp=None):
    vault_path = str(tmp_path / "_vault.json")
    state = {"db": {}, "cleared": 0, "saves": [], "cdp": []}

    def load():
        return json.loads(json.dumps(state["db"]))

    def save(path, data, mode):
        state["saves"].append((path, mode))
        if not save_ok:
            return False
        state["db"] = json.loads(json.dumps(data))
        return True

    def clear():
        state["cleared"] += 1

    def default_cdp(a, t):
        return {"ok": True}

    def cdp_fn(a, t):
        state["cdp"].append((dict(a), t))
        return (cdp or default_cdp)(a, t)

    fer = FakeFernet() if fernet == "default" else fernet
    ns = types.SimpleNamespace(
        _NT4_LCK={"vault": threading.Lock()},
        _NT4_VAULT=vault_path,
        _clear_gw_cache=clear,
        _nt4_cdp=cdp_fn,
        _nt4_json_save=save,
        _nt4_vault_f=lambda args=None: fer,
        _nt4_vault_load=load,
        _re=re.I and re,
        re=re,
        time=time,
    )
    ns._re = re
    return ns, state


def _add(ns, site="s.com", user="u", pwd="p", **kw):
    a = {"action": "add", "site": site, "user": user, "password": pwd}
    a.update(kw)
    return mod.nt4_vault(ns, a)


def test_invalid_action(tmp_path):
    ns, _ = _ns(tmp_path)
    for a in ({}, {"action": "get"}, {"action": "delete"}, {"action": None}):
        r = mod.nt4_vault(ns, a)
        assert r == {"ok": False, "err": "action must be add|list|use|remove"}


def test_vault_unavailable(tmp_path):
    ns, _ = _ns(tmp_path, fernet=None)
    r = mod.nt4_vault(ns, {"action": "list"})
    assert r["ok"] is False and "vault is not available" in r["err"]


def test_validation_site_user_password(tmp_path):
    ns, st = _ns(tmp_path)
    for act in ("add", "remove", "use"):
        assert mod.nt4_vault(ns, {"action": act, "user": "u"}) == {"ok": False, "err": "site je obavezan"}
        assert mod.nt4_vault(ns, {"action": act, "site": "s"}) == {"ok": False, "err": "user je obavezan"}
    r = mod.nt4_vault(ns, {"action": "add", "site": "s", "user": "u"})
    assert r == {"ok": False, "err": "password je obavezan"}
    assert st["saves"] == []


def test_add_encrypts_and_persists(tmp_path):
    ns, st = _ns(tmp_path)
    r = _add(ns, pwd="secret", fields={"k" * 150: "v" * 600, 1: 2})
    assert r == {"ok": True, "site": "s.com", "user": "u", "saved": True, "mask": "****"}
    assert "secret" not in json.dumps(r)
    rec = st["db"]["s.com"]["u"]
    assert rec["password"] != "secret" and "secret" not in json.dumps(st["db"])
    assert FakeFernet().decrypt(rec["password"].encode()) == b"secret"
    assert list(rec["fields"].keys()) == ["k" * 100, "1"]
    assert len(rec["fields"]["k" * 100]) == 500
    assert isinstance(rec["ts"], int)
    assert st["saves"] == [(ns._NT4_VAULT, 0o600)]
    assert st["cleared"] == 1


def test_add_truncates_site_user_and_keeps_existing_users(tmp_path):
    ns, st = _ns(tmp_path)
    _add(ns, user="a")
    _add(ns, user="b")
    assert set(st["db"]["s.com"]) == {"a", "b"}
    r = _add(ns, site="x" * 400, user="y" * 300)
    assert len(r["site"]) == 300 and len(r["user"]) == 200


def test_add_ignores_non_dict_fields_and_non_dict_site(tmp_path):
    ns, st = _ns(tmp_path)
    st["db"] = {"s.com": "garbage"}
    r = _add(ns, fields=["x"])
    assert r["ok"] is True
    assert st["db"]["s.com"]["u"]["fields"] == {}


def test_add_write_failure(tmp_path):
    ns, st = _ns(tmp_path, save_ok=False)
    r = _add(ns)
    assert r == {"ok": False, "err": "cannot write _vault.json"}
    assert st["cleared"] == 0


def test_list_masks_and_filters(tmp_path):
    ns, st = _ns(tmp_path)
    _add(ns, site="a", user="u1", pwd="p", fields={"f1": "x"})
    _add(ns, site="b", user="u2", pwd="p")
    st["db"]["c"] = "bad"
    st["db"]["a"]["bad"] = "notdict"
    r = mod.nt4_vault(ns, {"action": "list"})
    assert r["ok"] and r["count"] == 2
    assert {(i["site"], i["user"]) for i in r["items"]} == {("a", "u1"), ("b", "u2")}
    assert all(i["mask"] == "****" and "password" not in i for i in r["items"])
    assert [i for i in r["items"] if i["site"] == "a"][0]["fields"] == ["f1"]
    r2 = mod.nt4_vault(ns, {"action": "list", "site": "b"})
    assert r2["count"] == 1 and r2["items"][0]["site"] == "b"
    assert mod.nt4_vault(ns, {"action": "LIST "})["ok"] is True


def test_remove(tmp_path):
    ns, st = _ns(tmp_path)
    _add(ns, user="a")
    _add(ns, user="b")
    st["cleared"] = 0
    r = mod.nt4_vault(ns, {"action": "remove", "site": "s.com", "user": "a"})
    assert r == {"ok": True, "site": "s.com", "user": "a", "removed": True}
    assert set(st["db"]["s.com"]) == {"b"}
    assert st["cleared"] == 1
    mod.nt4_vault(ns, {"action": "remove", "site": "s.com", "user": "b"})
    assert "s.com" not in st["db"]


def test_remove_missing_and_write_failure(tmp_path):
    ns, st = _ns(tmp_path)
    r = mod.nt4_vault(ns, {"action": "remove", "site": "s", "user": "u"})
    assert r == {"ok": False, "err": "record does not exist"}
    _add(ns)
    ns._nt4_json_save = lambda *a: False
    r = mod.nt4_vault(ns, {"action": "remove", "site": "s.com", "user": "u"})
    assert r == {"ok": False, "err": "cannot write _vault.json"}


def test_use_missing_and_decrypt_failure(tmp_path):
    ns, st = _ns(tmp_path)
    assert mod.nt4_vault(ns, {"action": "use", "site": "s", "user": "u"}) == {
        "ok": False, "err": "record does not exist"}
    st["db"] = {"s": {"u": {"password": "garbage"}}}
    assert mod.nt4_vault(ns, {"action": "use", "site": "s", "user": "u"}) == {
        "ok": False, "err": "cannot decrypt record"}
    st["db"] = {"s": "notdict"}
    assert mod.nt4_vault(ns, {"action": "use", "site": "s", "user": "u"})["err"] == "record does not exist"


def test_use_dry_run_default_labels_masked(tmp_path):
    ns, st = _ns(tmp_path)
    _add(ns, site="s.com", user="bob", pwd="hunter2")
    r = mod.nt4_vault(ns, {"action": "use", "site": "s.com", "user": "bob", "dry_run": True})
    assert r["ok"] and r["dry_run"] is True and r["filled"] == 0 and r["total"] == 2
    assert r["plan"] == [{"label": "Username", "value": "bob"}, {"label": "Password", "value": "******"}]
    assert "hunter2" not in json.dumps(r)
    assert st["cdp"] == []


def test_use_dry_run_field_mapping(tmp_path):
    ns, _ = _ns(tmp_path)
    _add(ns, pwd="pw")
    r = mod.nt4_vault(ns, {"action": "use", "site": "s.com", "user": "u", "dry_run": 1,
                           "fields": {"E-mail": "ignored", "Email": "x", "Lozinka": "y", "Other": "o"}})
    plan = {p["label"]: p["value"] for p in r["plan"]}
    assert plan == {"E-mail": "ignored", "Email": "u", "Lozinka": "******", "Other": "o"}
    # no password key -> Password appended
    r = mod.nt4_vault(ns, {"action": "use", "site": "s.com", "user": "u", "dry_run": True,
                           "fields": {"login": "z"}})
    plan = {p["label"]: p["value"] for p in r["plan"]}
    assert plan == {"login": "u", "Password": "******"}


def test_use_fills_via_cdp_with_open(tmp_path):
    ns, st = _ns(tmp_path)
    _add(ns, site="https://x.com/login", user="bob", pwd="pw")
    r = mod.nt4_vault(ns, {"action": "use", "site": "https://x.com/login", "user": "bob"})
    assert r["ok"] and r["opened"] is True and r["filled"] == 2 and r["total"] == 2
    assert r["labels"] == ["Username", "Password"] and r["errs"] == []
    assert st["cdp"][0] == ({"action": "open", "url": "https://x.com/login"}, 30)
    assert st["cdp"][1] == ({"action": "fill_label", "label": "Username", "value": "bob"}, 20)
    assert st["cdp"][2] == ({"action": "fill_label", "label": "Password", "value": "pw"}, 20)


def test_use_non_url_no_open_and_partial_errors(tmp_path):
    def cdp(a, t):
        if a["label"] == "Password":
            return {"ok": False, "err": "e" * 300}
        return {"ok": True}

    ns, st = _ns(tmp_path, cdp=cdp)
    _add(ns, site="plain", user="u", pwd="pw")
    r = mod.nt4_vault(ns, {"action": "use", "site": "plain", "user": "u"})
    assert r["ok"] is True and r["opened"] is False and r["filled"] == 1
    assert len(r["errs"]) == 1 and r["errs"][0].startswith("Password: ") and len(r["errs"][0]) == len("Password: ") + 120
    assert all(c[0]["action"] != "open" for c in st["cdp"])


def test_use_all_fail_and_open_failure(tmp_path):
    def cdp(a, t):
        if a["action"] == "open":
            return {"ok": False, "err": "no"}
        return {"ok": False, "out": "o"}

    ns, _ = _ns(tmp_path, cdp=cdp)
    _add(ns, site="http://h", user="u", pwd="pw")
    r = mod.nt4_vault(ns, {"action": "use", "site": "http://h", "user": "u"})
    assert r["ok"] is False and r["opened"] is False and r["filled"] == 0
    assert r["errs"] == ["Username: o", "Password: o"]


def test_use_timeout(tmp_path):
    ns, st = _ns(tmp_path)
    _add(ns, site="s", user="u", pwd="pw")
    clock = iter([1000.0, 2000.0, 2000.0, 2000.0])
    ns.time = types.SimpleNamespace(time=lambda: next(clock))
    r = mod.nt4_vault(ns, {"action": "use", "site": "s", "user": "u"})
    assert r["errs"] == ["timeout"] and r["filled"] == 0 and r["ok"] is False


def test_wrapper_delegation(monkeypatch):
    seen = {}

    def fake(h, a):
        seen["h"], seen["a"] = h, a
        return {"ok": "sentinel"}

    monkeypatch.setattr(g, "_nt4_vault_core", fake)
    args = {"action": "list"}
    assert g._nt4_vault(args) == {"ok": "sentinel"}
    assert seen["h"] is g and seen["a"] is args
