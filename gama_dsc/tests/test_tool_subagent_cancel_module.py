"""Offline characterization tests for gama_tool_subagent_cancel.tool_subagent_cancel and harness wrapper."""
import contextvars
import threading
import types

import gama_tool_subagent_cancel as mod
import gama_harness as g


def make_h(active=None, bg=None, sid="", admin=False, nolimit=False, tokadm=False,
           ensure=None, save_exc=None, stop_exc=None, flag_exc=None, io_exc=None):
    log = []
    cv = contextvars.ContextVar("sid_c", default=sid)

    def ensure_loaded():
        log.append("ensure")
        if ensure:
            raise ensure

    def save():
        log.append("save")
        if save_exc:
            raise save_exc

    def io(s):
        log.append(("io", s))
        if io_exc:
            raise io_exc

    def flag(s):
        log.append(("flag", s))
        if flag_exc:
            raise flag_exc

    def stop(sid=None, **kw):
        log.append(("stop", sid))
        if stop_exc:
            raise stop_exc

    def superadmin(s):
        log.append(("superadmin", s))
        if isinstance(admin, Exception):
            raise admin
        return admin

    return types.SimpleNamespace(
        _ACTIVE_SUBS=dict(active or {}), _ACTIVE_SUBS_LOCK=threading.Lock(),
        _BG_SUBS=dict(bg or {}), _BG_SUBS_LOCK=threading.Lock(),
        _CUR_SID_V=cv, _bg_subs_ensure_loaded=ensure_loaded, _bg_subs_save=save,
        _cancel_sid_io=io, _no_limit=lambda: nolimit, _stop_flag_set=flag,
        _superadmin=superadmin, _token_admin_ok=lambda: tokadm, stop_apply=stop, log=log)


def call(h, args):
    return mod.tool_subagent_cancel(h, args)


def run(sid="s1", **kw):
    d = {"sub_sid": sid, "status": "running", "parent_sid": "P", "id": "i1", "bg_id": "b1"}
    d.update(kw)
    return d


def test_non_dict_args_cancel_all_own_running():
    for a in (None, "str", [], 5, {}):
        h = make_h(active={"s1": run()}, sid="P")
        r = call(h, a)
        assert r["ok"] and r["count"] == 1 and r["err"] == ""
        assert h.log[0] == "ensure"


def test_no_current_sid_not_owner_nothing_cancelled():
    h = make_h(active={"s1": run()}, sid="")
    r = call(h, {})
    assert r == {"ok": False, "cancelled": [], "count": 0, "err": "nema aktivnog subagenta za id ''"}
    assert h._ACTIVE_SUBS["s1"]["status"] == "running"


def test_missing_parent_sid_denied_for_non_admin():
    h = make_h(active={"s1": run(parent_sid="")}, sid="P")
    assert call(h, {})["count"] == 0


def test_other_owner_denied():
    h = make_h(active={"s1": run(parent_sid="Q")}, sid="P")
    assert call(h, {"id": "s1"})["ok"] is False
    assert ("stop", "s1") not in h.log


def test_admin_variants_cancel_foreign():
    for kw in ({"admin": True}, {"nolimit": True}, {"tokadm": True}):
        h = make_h(active={"s1": run(parent_sid="Q")}, sid="", **kw)
        assert call(h, {})["count"] == 1, kw


def test_admin_with_no_parent_sid():
    h = make_h(active={"s1": run(parent_sid="")}, admin=True)
    assert call(h, {})["count"] == 1


def test_superadmin_exception_means_non_admin():
    h = make_h(active={"s1": run()}, sid="P", admin=RuntimeError("x"), nolimit=True)
    assert call(h, {})["count"] == 0  # exception wipes both sid and admin


def test_id_lookup_by_each_key_and_aliases():
    for key in ("id", "sub_id", "sub_sid", "bg_id"):
        val = {"id": "i1", "sub_id": "i1", "sub_sid": "s1", "bg_id": "b1"}[key]
        h = make_h(active={"s1": run()}, sid="P")
        r = call(h, {key: "  %s  " % val})
        assert r["count"] == 1, key


def test_id_alias_priority_id_first():
    h = make_h(active={"s1": run(), "s2": run("s2", id="i2", bg_id="b2")}, sid="P")
    r = call(h, {"id": "s2", "sub_id": "s1"})
    assert [c["sub_sid"] for c in r["cancelled"]] == ["s2"]


def test_id_unknown_error_truncated():
    h = make_h(active={"s1": run()}, sid="P")
    r = call(h, {"id": "z" * 200})
    assert r["ok"] is False and r["err"] == "nema aktivnog subagenta za id '%s'" % ("z" * 80)


def test_id_skips_non_running_active():
    h = make_h(active={"s1": run(status="done")}, sid="P")
    assert call(h, {"id": "s1"})["count"] == 0


def test_bg_only_lookup_by_id():
    h = make_h(bg={"b9": {"status": "running", "sub_sid": "sb", "parent_sid": "P"}}, sid="P")
    r = call(h, {"id": "b9"})
    assert r["cancelled"] == [{"id": "b9", "sub_sid": "sb", "cancelled": True}]
    assert h._BG_SUBS["b9"] == {"status": "cancelled", "sub_sid": "sb", "parent_sid": "P", "ok": False,
                                "cancelled": True, "err": "cancelled"}
    assert ("stop", "sb") in h.log


def test_bg_not_used_when_active_matches():
    h = make_h(active={"s1": run()}, bg={"b1": {"status": "running", "parent_sid": "P", "sub_sid": "s1"}}, sid="P")
    r = call(h, {"id": "b1"})
    assert r["count"] == 1
    assert h._BG_SUBS["b1"]["status"] == "cancelled"  # via bg_id in target


def test_bg_not_running_or_foreign_ignored():
    h = make_h(bg={"b1": {"status": "done", "parent_sid": "P"}, "b2": {"status": "running", "parent_sid": "Q"}}, sid="P")
    assert call(h, {"id": "b1"})["count"] == 0
    assert call(h, {"id": "b2"})["count"] == 0
    assert h._BG_SUBS["b2"]["status"] == "running"


def test_bg_without_sub_sid_skips_stop_calls():
    h = make_h(bg={"b1": {"status": "running", "parent_sid": "P"}}, sid="P")
    r = call(h, {"id": "b1"})
    assert r["cancelled"] == [{"id": "b1", "sub_sid": "", "cancelled": True}]
    assert not any(isinstance(x, tuple) and x[0] in ("stop", "flag", "io") for x in h.log)
    assert h.log[-1] == "save"


def test_all_includes_bg_dedup_by_bg_id():
    h = make_h(active={"s1": run()},
               bg={"b1": {"status": "running", "parent_sid": "P", "sub_sid": "s1"},
                   "b2": {"status": "running", "parent_sid": "P", "sub_sid": "s2"},
                   "b3": {"status": "done", "parent_sid": "P"}}, sid="P")
    r = call(h, {"all": 1})
    assert r["count"] == 2
    assert [c["id"] for c in r["cancelled"]] == ["b1", "b2"]


def test_all_ignores_id_filter():
    h = make_h(active={"s1": run(), "s2": run("s2", id="i2", bg_id="b2")}, sid="P")
    assert call(h, {"all": True, "id": "s1"})["count"] == 2


def test_no_id_no_all_only_active_not_bg():
    h = make_h(bg={"b1": {"status": "running", "parent_sid": "P"}}, sid="P")
    assert call(h, {})["count"] == 0
    assert h._BG_SUBS["b1"]["status"] == "running"


def test_stop_sequence_and_active_mutation():
    h = make_h(active={"s1": run()}, sid="P")
    r = call(h, {})
    assert [x for x in h.log if isinstance(x, tuple) and x[0] in ("stop", "flag", "io")] == [
        ("stop", "s1"), ("flag", "s1"), ("io", "s1")]
    assert h.log[-1] == "save"
    a = h._ACTIVE_SUBS["s1"]
    assert a["status"] == "cancelled" and a["ok"] is False and a["cancelled"] is True
    assert r["cancelled"] == [{"id": "b1", "sub_sid": "s1", "cancelled": True}]


def test_cancel_id_falls_back_to_sid_then_requested_id():
    h = make_h(active={"s1": {"sub_sid": "s1", "status": "running", "parent_sid": "P"}}, sid="P")
    assert call(h, {})["cancelled"][0]["id"] == "s1"


def test_active_removal_not_performed_entries_stay():
    h = make_h(active={"s1": run()}, sid="P")
    call(h, {})
    assert "s1" in h._ACTIVE_SUBS


def test_other_active_matching_bg_id_also_cancelled():
    h = make_h(active={"s1": run(), "s2": run("s2", id="i2", bg_id="b1")}, sid="P")
    call(h, {"id": "s1"})
    assert h._ACTIVE_SUBS["s2"]["status"] == "cancelled"


def test_active_snapshot_not_mutated_through_copy():
    orig = run()
    h = make_h(active={"s1": orig}, sid="P")
    h._ACTIVE_SUBS["s1"] = orig
    call(h, {})
    assert orig["status"] == "cancelled"  # live dict updated, not just snapshot


def test_stop_helpers_exceptions_swallowed():
    h = make_h(active={"s1": run()}, sid="P", stop_exc=RuntimeError("a"),
               flag_exc=RuntimeError("b"), io_exc=RuntimeError("c"))
    r = call(h, {})
    assert r["ok"] and r["count"] == 1
    assert ("io", "s1") in h.log


def test_save_exception_swallowed():
    h = make_h(active={"s1": run()}, sid="P", save_exc=RuntimeError("s"))
    assert call(h, {})["ok"] is True


def test_save_called_even_when_nothing_cancelled():
    h = make_h(sid="P")
    r = call(h, {})
    assert r["ok"] is False and r["count"] == 0
    assert h.log == ["ensure", ("superadmin", "P"), "save"]


def test_ensure_error_returns_err_truncated():
    h = make_h(ensure=RuntimeError("e" * 300))
    assert call(h, {}) == {"ok": False, "err": "subagent_cancel: " + "e" * 150}


def test_malformed_active_entry_non_dict_returns_error():
    h = make_h(sid="P")
    h._ACTIVE_SUBS["bad"] = 5
    r = call(h, {})
    assert r["ok"] is False and r["err"].startswith("subagent_cancel:")


def test_malformed_bg_entry_non_dict_returns_error():
    h = make_h(sid="P")
    h._BG_SUBS["bad"] = None
    assert call(h, {})["err"].startswith("subagent_cancel:")


def test_none_ids_in_args_treated_empty():
    h = make_h(active={"s1": run()}, sid="P")
    r = call(h, {"id": None, "sub_id": None})
    assert r["count"] == 1


def test_sid_cur_none_value_treated_empty():
    h = make_h(active={"s1": run()}, sid=None)
    assert call(h, {})["count"] == 0


def test_superadmin_called_with_current_sid():
    h = make_h(sid="P")
    call(h, {})
    assert ("superadmin", "P") in h.log


def test_wrapper_forwards(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "tool_subagent_cancel_core",
                        lambda harness, args: seen.append((harness, args)) or {"fwd": 1})
    a = {"id": "x"}
    assert g.tool_subagent_cancel(a) == {"fwd": 1}
    assert seen[0][0] is g and seen[0][1] is a


def test_wrapper_live_harness_uses_module_state(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_bg_subs_ensure_loaded", lambda: None)
    monkeypatch.setattr(g, "_bg_subs_save", lambda: calls.append("save"))
    monkeypatch.setattr(g, "_BG_SUBS", {"zz": {"status": "running", "sub_sid": "", "parent_sid": "P"}})
    monkeypatch.setattr(g, "_ACTIVE_SUBS", {})
    monkeypatch.setattr(g, "_superadmin", lambda s: True)
    r = g.tool_subagent_cancel({"id": "zz"})
    assert r["ok"] and r["cancelled"][0]["id"] == "zz"
    assert g._BG_SUBS["zz"]["status"] == "cancelled" and calls == ["save"]
