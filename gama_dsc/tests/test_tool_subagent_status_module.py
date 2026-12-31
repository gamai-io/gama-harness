"""Offline characterization tests for gama_tool_subagent_status.tool_subagent_status and harness wrapper."""
import contextvars
import threading
import types

import pytest

import gama_tool_subagent_status as mod
import gama_harness as g


def make_h(active=None, bg=None, hist=None, sid="", admin=False, nolimit=False, tokadm=False,
           ensure=None, hist_exc=False):
    log = []
    cv = contextvars.ContextVar("sid_t", default=sid)
    hist = list(hist or [])

    def ensure_loaded():
        log.append("ensure")
        if ensure:
            raise ensure

    def hist_list(limit=None):
        log.append(("hist", limit))
        if hist_exc:
            raise RuntimeError("hist boom")
        return list(hist)

    def superadmin(s):
        log.append(("superadmin", s))
        if isinstance(admin, Exception):
            raise admin
        return admin

    return types.SimpleNamespace(
        _ACTIVE_SUBS=dict(active or {}), _ACTIVE_SUBS_LOCK=threading.Lock(),
        _BG_SUBS=dict(bg or {}), _BG_SUBS_LOCK=threading.Lock(),
        _CUR_SID_V=cv, _bg_subs_ensure_loaded=ensure_loaded,
        _no_limit=lambda: nolimit, _subagent_hist_list=hist_list,
        _superadmin=superadmin, _token_admin_ok=lambda: tokadm, log=log)


def call(h, args):
    return mod.tool_subagent_status(h, args)


def test_ensure_loaded_called_and_ensure_error():
    h = make_h()
    call(h, None)
    assert h.log[0] == "ensure"
    h = make_h(ensure=RuntimeError("load fail"))
    assert call(h, {}) == {"ok": False, "err": "subagent_status: load fail"}


@pytest.mark.parametrize("args", [None, {}, "x", "", 5, [], {"id": ""}, {"id": "  "}, {"id": None}])
def test_empty_or_nondict_lists(args):
    h = make_h(active={"a": {"id": "a", "status": "running"}, "b": {"id": "b", "status": "done"}},
               bg={"c": {"id": "c"}})
    r = call(h, args)
    assert r["ok"] and r["list"] is True
    assert r["running"] == 1
    assert [x["id"] for x in r["active"]] == ["a", "b"]
    assert [x["id"] for x in r["background"]] == ["c"]


@pytest.mark.parametrize("args", [{"list": True, "id": "c"}, {"action": "list", "id": "c"}])
def test_list_variants_override_id(args):
    h = make_h(bg={"c": {"id": "c"}})
    assert call(h, args)["list"] is True


def test_action_other_with_id_is_lookup():
    h = make_h(bg={"c": {"id": "c", "ok": True, "say": "hi"}})
    r = call(h, {"action": "status", "id": "c"})
    assert "list" not in r and r["subagent"]["say"] == "hi"


def test_list_copies_entries_and_bg_limited_50():
    bg = {str(i): {"id": str(i)} for i in range(60)}
    act = {"a": {"id": "a", "status": "running"}}
    h = make_h(active=act, bg=bg)
    r = call(h, {})
    assert [x["id"] for x in r["background"]] == [str(i) for i in range(10, 60)]
    r["active"][0]["id"] = "mut"
    assert act["a"]["id"] == "a"


def test_list_malformed_state_tolerated():
    h = make_h()
    h._ACTIVE_SUBS = {"a": 5}  # dict(5) raises
    h._BG_SUBS = None
    r = call(h, {})
    assert r == {"ok": True, "list": True, "active": [], "background": [], "running": 0}


def test_list_sid_filtering_non_admin():
    act = {"a": {"id": "a", "parent_sid": "S"}, "b": {"id": "b", "parent_sid": "T"}, "c": {"id": "c"}}
    bg = {"x": {"id": "x", "parent_sid": "S"}, "y": {"id": "y", "parent_sid": "T"}, "z": {"id": "z"}}
    hist = [{"id": "h1", "parent_sid": "S"}, {"id": "h2", "parent_sid": "T"}, {"id": "h3"},
            {"id": "x", "parent_sid": "S"}, {"sub_sid": "z", "parent_sid": "S"}, {"parent_sid": "S"}]
    h = make_h(active=act, bg=bg, hist=hist, sid="S")
    r = call(h, {})
    assert [x["id"] for x in r["active"]] == ["a"]
    # bg keeps own + unowned; hist only own, deduped by sub_sid/id; empty-id hist skipped
    assert [x.get("id") for x in r["background"]] == ["x", "z", "h1"]


@pytest.mark.parametrize("kw", [{"admin": True}, {"nolimit": True}, {"tokadm": True}])
def test_list_admin_sees_all(kw):
    act = {"a": {"id": "a", "parent_sid": "T"}}
    h = make_h(active=act, hist=[{"id": "h", "parent_sid": "T"}], sid="S", **kw)
    r = call(h, {})
    assert len(r["active"]) == 1
    assert [x["id"] for x in r["background"]] == ["h"]


def test_list_no_sid_no_filter():
    h = make_h(active={"a": {"id": "a", "parent_sid": "T"}}, sid="")
    assert len(call(h, {})["active"]) == 1


def test_list_auth_exception_means_not_admin():
    h = make_h(active={"a": {"id": "a", "parent_sid": "T"}}, sid="S", admin=RuntimeError("x"))
    assert call(h, {})["active"] == []


def test_list_hist_exception_ignored():
    h = make_h(bg={"c": {"id": "c"}}, hist_exc=True)
    r = call(h, {})
    assert r["ok"] and [x["id"] for x in r["background"]] == ["c"]


def test_list_hist_called_without_limit():
    h = make_h()
    call(h, {})
    assert ("hist", None) in h.log


def test_lookup_bg_result_shape():
    bg = {"b1": {"id": "b1", "ok": False, "say": "z" * 3000, "parent_sid": "S"}}
    h = make_h(bg=bg, sid="S")
    r = call(h, {"id": " b1 "})
    assert r["ok"] is True and r["call_ok"] is True and r["result_ok"] is False
    assert len(r["say"]) == 2000
    assert r["subagent"]["say"] == r["say"]
    assert "ok" not in r["subagent"]
    assert r["id"] == "b1"
    assert bg["b1"]["ok"] is False and len(bg["b1"]["say"]) == 3000


def test_lookup_without_ok_key_result_ok_none_and_say_default():
    h = make_h(bg={"b": {"id": "b", "say": None}})
    r = call(h, {"id": "b"})
    assert r["result_ok"] is None and r["subagent"]["say"] == "" and r["ok"] is True


def test_lookup_result_ok_not_clobbering_ok():
    h = make_h(bg={"b": {"id": "b", "ok": False}})
    r = call(h, {"id": "b"})
    assert r["ok"] is True and r["result_ok"] is False


@pytest.mark.parametrize("key", ["sub_sid", "id", "bg_id"])
def test_lookup_active_by_keys(key):
    h = make_h(active={"k": {key: "Q", "status": "running", "ok": True}})
    r = call(h, {"id": "Q"})
    assert r["ok"] and r["subagent"][key] == "Q" and r["result_ok"] is True


def test_lookup_bg_priority_over_active_and_hist():
    h = make_h(bg={"Q": {"id": "Q", "src": "bg"}}, active={"a": {"id": "Q", "src": "act"}},
               hist=[{"id": "Q", "src": "hist"}])
    assert call(h, {"id": "Q"})["src"] == "bg"
    assert ("hist", 200) not in h.log


@pytest.mark.parametrize("key", ["sub_sid", "id", "bg_id"])
def test_lookup_hist_by_keys(key):
    h = make_h(hist=[{"id": "other"}, {key: "Q", "src": "hist"}])
    assert call(h, {"id": "Q"})["src"] == "hist"
    assert ("hist", 200) in h.log


def test_lookup_not_found_truncates_id():
    h = make_h()
    assert call(h, {"id": "n" * 200}) == {"ok": False, "err": "no background subagent: " + "n" * 80}


def test_lookup_numeric_id_stringified():
    h = make_h(bg={"12": {"id": "12"}})
    assert call(h, {"id": 12})["ok"] is True


def test_lookup_forbidden_other_session():
    h = make_h(bg={"b": {"id": "b", "parent_sid": "T"}}, sid="S")
    assert call(h, {"id": "b"}) == {"ok": False, "err": "forbidden: subagent belongs to another session"}


def test_lookup_unowned_forbidden_for_non_admin_with_sid():
    h = make_h(bg={"b": {"id": "b"}}, sid="S")
    assert call(h, {"id": "b"})["ok"] is False


@pytest.mark.parametrize("kw", [{"admin": True}, {"nolimit": True}, {"tokadm": True}])
def test_lookup_admin_allowed(kw):
    h = make_h(bg={"b": {"id": "b", "parent_sid": "T"}}, sid="S", **kw)
    assert call(h, {"id": "b"})["ok"] is True


def test_lookup_no_sid_allowed():
    h = make_h(bg={"b": {"id": "b", "parent_sid": "T"}}, sid="")
    assert call(h, {"id": "b"})["ok"] is True


def test_lookup_auth_exception_skips_check():
    h = make_h(bg={"b": {"id": "b", "parent_sid": "T"}}, sid="S", admin=RuntimeError("x"))
    assert call(h, {"id": "b"})["ok"] is True


def test_lookup_same_session_allowed():
    h = make_h(bg={"b": {"id": "b", "parent_sid": "S"}}, sid="S")
    assert call(h, {"id": "b"})["ok"] is True


def test_lookup_hist_exception_returns_error_dict():
    h = make_h(hist_exc=True)
    assert call(h, {"id": "q"}) == {"ok": False, "err": "subagent_status: hist boom"}


def test_error_message_truncated_150():
    h = make_h(ensure=RuntimeError("e" * 300))
    assert call(h, {})["err"] == "subagent_status: " + "e" * 150


def test_wrapper_forwards(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "tool_subagent_status_core",
                        lambda harness, args: seen.append((harness, args)) or {"fwd": 1})
    a = {"id": "x"}
    assert g.tool_subagent_status(a) == {"fwd": 1}
    assert seen[0][0] is g and seen[0][1] is a


def test_wrapper_live_harness_uses_module_state(monkeypatch):
    monkeypatch.setattr(g, "_bg_subs_ensure_loaded", lambda: None)
    monkeypatch.setattr(g, "_BG_SUBS", {"zz": {"id": "zz", "ok": True, "say": "s"}})
    monkeypatch.setattr(g, "_subagent_hist_list", lambda limit=None: [])
    monkeypatch.setattr(g, "_superadmin", lambda s: True)
    r = g.tool_subagent_status({"id": "zz"})
    assert r["ok"] and r["result_ok"] is True and r["say"] == "s"
