"""Offline characterization tests for gama_exec_tool.exec_tool and the harness
wrapper g.exec_tool(name, args). Uses a fake harness namespace; the lazily imported
sibling modules (gama_toolfix/policy/turnplan/evidence/p0) are stubbed in sys.modules."""
import contextvars
import re
import sys
import threading
import types

import pytest

import gama_exec_tool as get
import gama_harness as g


class _FakeOS:
    environ = {}

    class path:
        files = set()

        @staticmethod
        def isfile(p):
            return p in _FakeOS.path.files

        @staticmethod
        def abspath(p):
            return "/abs/" + p.lstrip("/")

        @staticmethod
        def basename(p):
            return p.rsplit("/", 1)[-1]

        @staticmethod
        def dirname(p):
            return "/x"


class _Clock:
    def __init__(self):
        self.t = 100.0

    def time(self):
        self.t += 0.01
        return self.t


def _cv(default=None):
    return contextvars.ContextVar("v_%d" % id(object()), default=default)


def _ns(**kw):
    calls = {"log": [], "ui_call": [], "ui_result": [], "hk_emit": [], "stop": [],
             "read_hash": [], "final": [], "approval_record": [], "fsundo": []}
    final = kw.pop("final", lambda n, a: {"ok": True, "n": n})
    sid_v = _cv("sid1")
    user_v = _cv("")
    d = dict(
        MCP_NAMES=set(), PLUGIN_TOOLS=set(), _AGENT_TOOL_CTX=_cv(False),
        _CUR_SID_V=sid_v, _CUR_USER_V=user_v, _EFFECTIVE_TEXT=[""],
        _EXEC_CACHE_LOCK=threading.Lock(), _HANDLER_NAMES={"fs_read", "fs_write"},
        _HARBOR_BRIDGE_TOOLS={"run"}, _LAST_WRITE={}, _REP_G={},
        _TAINT_ASK_RE=re.compile(r"(?i)ask"), _TAINT_EXTERNAL=set(),
        _approval_consume=lambda n, a, s: False,
        _approval_record=lambda n, a, s, k: calls["approval_record"].append((n, s, k)) or {"rec": 1},
        _approvals_ask_bypass=lambda: False, _approvals_enabled=lambda: True,
        _auto_diag=lambda n, a, r: r,
        _cap_tool_result=lambda r: r,
        _code_like=lambda t: False,
        _coerce_tool_args=lambda n, a: a,
        _cur_user=lambda: user_v.get(),
        _doc_tool_gate=lambda n, a: None,
        _exec_plan_fresh=lambda s: False,
        _exec_tool_final=lambda n, a: (calls["final"].append((n, a)), final(n, a))[1],
        _external_profile=lambda: False,
        _external_sandbox_gate=lambda n, a: None,
        _fsundo_before=lambda n, a: calls["fsundo"].append(n),
        _harbor_bridge_active=lambda: False,
        _harbor_bridge_call=lambda n, a: None,
        _hk_active=lambda ev: False, _hk_args_blob=lambda a: a,
        _hk_emit=lambda ev, p: calls["hk_emit"].append((ev, p)) or None,
        _hk_sid=lambda: "sid1",
        _hook_stop_set=lambda s: calls["stop"].append(s),
        _intent_get=lambda s: None, _no_limit=lambda: False,
        _policy_ask_result=lambda n, k, managed=False, rec=None, args=None: {"ok": False, "ask_for": n, "kind": k},
        _product_desktop=lambda: True, _profile_full=lambda: False, _re=re,
        _read_hash_set=lambda s, p: calls["read_hash"].append((s, p)),
        _read_hash_stale=lambda s, p: False,
        _sa_bypass=lambda *a: False, _sandbox_level=lambda: "workspace",
        _sandbox_level_gate=lambda n, a: None,
        _schema_check=lambda n, a: None, _superadmin=lambda s: False,
        _taint_active=lambda s: [],
        _ui_tool_call=lambda n, a: calls["ui_call"].append(n),
        _ui_tool_result=lambda n, ok, ms, r: calls["ui_result"].append((n, ok)),
        log=lambda m, lvl="info": calls["log"].append((lvl, m)),
        os=_FakeOS, time=_Clock(),
    )
    d.update(kw)
    ns = types.SimpleNamespace(**d)
    ns.calls = calls
    return ns


@pytest.fixture(autouse=True)
def stubs(monkeypatch):
    _FakeOS.path.files = set()
    tf = types.ModuleType("gama_toolfix")
    tf.fix_call = lambda c: {"name": c["name"], "args": c["args"]}
    po = types.ModuleType("gama_policy")
    po.apply_policy = lambda m, c: {}
    tp = types.ModuleType("gama_turnplan")
    tp.WRITE_TOOLS = {"fs_write"}
    tp.classify = lambda t, sid=None: {"allow_write": True, "kind": "x"}
    tp.forbids_writes = lambda t: False
    ev = types.ModuleType("gama_evidence")
    ev.prep_tool = lambda sid, n, a: {}
    ev.finish_tool = lambda sid, ctx, n, a, r, ok: False
    p0 = types.ModuleType("gama_p0")
    p0.write_allowed = lambda t, s: None
    for m in (tf, po, tp, ev, p0):
        monkeypatch.setitem(sys.modules, m.__name__, m)
    return types.SimpleNamespace(toolfix=tf, policy=po, turnplan=tp, evidence=ev, p0=p0)


def run(ns, name="fs_read", args=None):
    return get.exec_tool(ns, name, {} if args is None else args)


# ---- happy path / dispatch
def test_dispatch_to_final_and_ui_events():
    ns = _ns()
    r = run(ns, "fs_read", {"path": "a"})
    assert r == {"ok": True, "n": "fs_read"}
    assert ns.calls["final"] == [("fs_read", {"path": "a"})]
    assert ns.calls["ui_call"] == ["fs_read"]
    assert ns.calls["ui_result"] == [("fs_read", True)]


def test_ui_events_skipped_in_agent_loop():
    ns = _ns(_AGENT_TOOL_CTX=_cv(True))
    run(ns)
    assert ns.calls["ui_call"] == [] and ns.calls["ui_result"] == []


def test_non_dict_result_ui_ok_false_and_returned():
    ns = _ns(final=lambda n, a: "text")
    assert run(ns) == "text"
    assert ns.calls["ui_result"] == [("fs_read", False)]


def test_final_exception_propagates_but_ui_result_emitted():
    def boom(n, a):
        raise RuntimeError("x")
    ns = _ns(final=boom)
    with pytest.raises(RuntimeError):
        run(ns)
    assert ns.calls["ui_result"] == [("fs_read", False)]


def test_cap_tool_result_and_auto_diag_applied():
    ns = _ns(_cap_tool_result=lambda r: dict(r, capped=1),
             _auto_diag=lambda n, a, r: dict(r, diag=n))
    r = run(ns)
    assert r["capped"] == 1 and r["diag"] == "fs_read"


def test_auto_diag_exception_ignored():
    def bad(n, a, r):
        raise ValueError
    ns = _ns(_auto_diag=bad)
    assert run(ns)["ok"] is True


# ---- arg coercion
def test_coerce_args_used_and_exception_ignored():
    ns = _ns(_coerce_tool_args=lambda n, a: {"coerced": n})
    run(ns, "fs_read", {"x": "1"})
    assert ns.calls["final"][0][1] == {"coerced": "fs_read"}

    def bad(n, a):
        raise ValueError
    ns2 = _ns(_coerce_tool_args=bad)
    run(ns2, "fs_read", {"x": "1"})
    assert ns2.calls["final"][0][1] == {"x": "1"}


# ---- harbor / schema (unknown / disabled tool)
def test_harbor_denies_tool_not_in_toolset():
    ns = _ns(_harbor_bridge_active=lambda: True)
    r = run(ns, "fs_write", {})
    assert r["ok"] is False and r["gate"] == "harbor_toolset" and r["node"] == "harbor"
    assert ns.calls["final"] == []


def test_harbor_bridge_remote_result_returned():
    ns = _ns(_harbor_bridge_active=lambda: True,
             _harbor_bridge_call=lambda n, a: {"ok": True, "remote": n})
    assert run(ns, "run", {"cmd": "ls"}) == {"ok": True, "remote": "run"}
    assert ns.calls["final"] == []


def test_harbor_bridge_none_falls_through_and_error_logged():
    ns = _ns(_harbor_bridge_active=lambda: True)
    assert run(ns, "run")["ok"] is True

    def bad():
        raise RuntimeError("x")
    ns2 = _ns(_harbor_bridge_active=bad)
    assert run(ns2)["ok"] is True
    assert any("HARBOR_BRIDGE_V1 skip" in m for _, m in ns2.calls["log"])


def test_schema_check_error_returned():
    ns = _ns(_schema_check=lambda n, a: {"ok": False, "err": "bad args"})
    assert run(ns) == {"ok": False, "err": "bad args"}
    assert ns.calls["final"] == []


def test_schema_check_exception_skipped():
    def bad(n, a):
        raise ValueError
    assert run(_ns(_schema_check=bad))["ok"] is True


# ---- stale read, taint, mail
def test_stale_read_blocks_write_unless_force_or_missing():
    _FakeOS.path.files = {"/p/f.txt"}
    ns = _ns(_read_hash_stale=lambda s, p: True)
    r = run(ns, "fs_write", {"path": "/p/f.txt"})
    assert r["gate"] == "stale_read" and "f.txt" in r["err"]
    assert ns.calls["final"] == []
    assert run(_ns(_read_hash_stale=lambda s, p: True), "fs_write",
               {"path": "/p/f.txt", "force": True})["ok"] is True
    _FakeOS.path.files = set()
    assert run(_ns(_read_hash_stale=lambda s, p: True), "fs_write", {"path": "/p/f.txt"})["ok"] is True


def test_taint_external_blocks_unless_user_asked():
    ns = _ns(_TAINT_EXTERNAL={"fs_read"}, _taint_active=lambda s: ["web", "mail"])
    r = run(ns)
    assert r["gate"] == "taint_external" and "web,mail" in r["err"]
    ns2 = _ns(_TAINT_EXTERNAL={"fs_read"}, _taint_active=lambda s: ["web"],
              _cur_user=lambda: "please ASK it")
    assert run(ns2)["ok"] is True
    ns3 = _ns(_TAINT_EXTERNAL={"fs_read"}, _taint_active=lambda s: [])
    assert run(ns3)["ok"] is True


def test_mail_requires_explicit_send_word():
    ns = _ns(_cur_user=lambda: "pogledaj mail")
    r = run(ns, "mail", {})
    assert r["needs_confirm"] is True and r["tool"] == "mail"
    assert ns.calls["final"] == []
    ns2 = _ns(_cur_user=lambda: "molim te posalji mail")
    assert run(ns2, "mail", {})["ok"] is True


# ---- toolfix alias normalization
def test_toolfix_alias_accepted_only_if_known(stubs):
    stubs.toolfix.fix_call = lambda c: {"name": "fs_write", "args": {"a": 1}}
    ns = _ns()
    run(ns, "alias_x", {})
    assert ns.calls["final"] == [("fs_write", {"a": 1})]
    ns2 = _ns(_HANDLER_NAMES={"fs_read"})  # target unknown -> keep original name, args from fix
    run(ns2, "alias_x", {})
    assert ns2.calls["final"][0][0] == "alias_x"
    ns3 = _ns(MCP_NAMES={"fs_write"}, _HANDLER_NAMES=set())
    run(ns3, "alias_x", {})
    assert ns3.calls["final"][0][0] == "fs_write"


def test_toolfix_exception_ignored(stubs):
    def bad(c):
        raise RuntimeError
    stubs.toolfix.fix_call = bad
    ns = _ns()
    run(ns, "fs_read", {"k": 1})
    assert ns.calls["final"] == [("fs_read", {"k": 1})]


# ---- plugin / MCP handlers
def test_proofgate_plugin_returns_none():
    ns = _ns(MCP_NAMES={"plugin__proofgate__x"}, _HANDLER_NAMES=set())
    assert run(ns, "plugin__proofgate__x") is None
    assert ns.calls["final"] == []


def test_unregistered_plugin_blocked_registered_allowed():
    ns = _ns(MCP_NAMES={"plugin__foo__bar"})
    r = run(ns, "plugin__foo__bar")
    assert r["blocked"] == "plugin" and r["ok"] is False
    ns2 = _ns(MCP_NAMES={"plugin__foo__bar"}, PLUGIN_TOOLS={"plugin__foo__bar"})
    assert run(ns2, "plugin__foo__bar")["ok"] is True
    ns3 = _ns(MCP_NAMES={"plugin__foo__bar"}, _cur_user=lambda: "use the plugin")
    assert run(ns3, "plugin__foo__bar")["ok"] is True


def test_mcp_name_reaches_final():
    ns = _ns(MCP_NAMES={"mcp__srv__t"})
    assert run(ns, "mcp__srv__t", {"q": 1})["n"] == "mcp__srv__t"


# ---- sandbox / policy gates
def test_external_sandbox_and_ladder_gates():
    ns = _ns(_external_sandbox_gate=lambda n, a: {"ok": False, "gate": "xsb"})
    assert run(ns)["gate"] == "xsb"
    ns2 = _ns(_sandbox_level_gate=lambda n, a: {"ok": False, "gate": "ladder"})
    assert run(ns2)["gate"] == "ladder"
    assert ns2.calls["final"] == []


def test_policy_refusal_blocks(stubs):
    stubs.policy.apply_policy = lambda m, c: {"refusal": "no " * 200, "matched_rule": "r1"}
    ns = _ns()
    r = run(ns)
    assert r["blocked"] == "policy" and r["rule"] == "r1" and len(r["err"]) == 300
    assert ns.calls["final"] == []


def test_policy_exception_ignored(stubs):
    def bad(m, c):
        raise RuntimeError
    stubs.policy.apply_policy = bad
    assert run(_ns())["ok"] is True


# ---- write gates
def test_chat_no_file_gate_blocks_write_without_request():
    ns = _ns(_product_desktop=lambda: False, _cur_user=lambda: "hello there",
             _intent_get=lambda s: {"allow_write": False})
    r = run(ns, "fs_write", {"path": "x"})
    assert r["gated"] == "chat_no_file"
    assert ns.calls["final"] == []


def test_chat_no_file_gate_passes_when_requested_or_swe_or_desktop():
    ns = _ns(_product_desktop=lambda: False, _cur_user=lambda: "create a file report.docx",
             _intent_get=lambda s: None)
    assert run(ns, "fs_write", {})["ok"] is True
    ns2 = _ns(_product_desktop=lambda: False, _cur_user=lambda: "hello there",
              _CUR_SID_V=_cv("swe-1"), _intent_get=lambda s: None)
    assert run(ns2, "fs_write", {})["ok"] is True
    ns3 = _ns(_cur_user=lambda: "hello there", _intent_get=lambda s: None)
    assert run(ns3, "fs_write", {})["ok"] is True


def test_no_write_brain_guard_memory_write(stubs):
    stubs.turnplan.forbids_writes = lambda t: True
    ns = _ns(_cur_user=lambda: "do not write")
    r = run(ns, "memory_write", {})
    assert r["gated"] == "no_write"
    ns2 = _ns(_cur_user=lambda: "do not write", _profile_full=lambda: True)
    assert run(ns2, "memory_write", {})["ok"] is True


def test_intent_read_only_guard(stubs):
    ns = _ns(_product_desktop=lambda: False, _cur_user=lambda: "explain stuff",
             _intent_get=lambda s: {"allow_write": False, "kind": "qa"})
    # fs_write also hits CHAT_NO_FILE first for non-write text; use a user text that passes it
    ns2 = _ns(_product_desktop=lambda: False, _cur_user=lambda: "write a file",
              _intent_get=lambda s: {"allow_write": True})
    assert run(ns2, "fs_write", {})["ok"] is True
    stubs.turnplan.WRITE_TOOLS = {"fs_edit_x"}
    ns3 = _ns(_product_desktop=lambda: False, _cur_user=lambda: "explain stuff",
              _intent_get=lambda s: {"allow_write": False, "kind": "qa"})
    r = run(ns3, "fs_edit_x", {})
    assert r["gated"] == "intent_read_only" and "qa" in r["err"]
    ns4 = _ns(_product_desktop=lambda: False, _cur_user=lambda: "explain stuff",
              _intent_get=lambda s: {"allow_write": False, "kind": "qa"}, _no_limit=lambda: True)
    assert run(ns4, "fs_edit_x", {})["ok"] is True


def test_doc_gate_blocks_unless_superadmin():
    gate = {"ok": False, "gate": "doc"}
    ns = _ns(_doc_tool_gate=lambda n, a: gate)
    assert run(ns) is gate
    ns2 = _ns(_doc_tool_gate=lambda n, a: gate, _superadmin=lambda s: True)
    assert run(ns2)["ok"] is True
    ns3 = _ns(_doc_tool_gate=lambda n, a: gate, _no_limit=lambda: True)
    assert run(ns3)["ok"] is True


# ---- hooks / approvals / destructive
def _hooks(ns, before=None, after=False):
    ns._hk_active = lambda ev: (ev == "before_tool" and before is not None) or (ev == "after_tool" and after)
    ns._hk_emit = lambda ev, p: (ns.calls["hk_emit"].append((ev, p)),
                                 before if ev == "before_tool" else None)[1]
    return ns


def test_hook_block_and_sa_bypass():
    ns = _hooks(_ns(), {"blocked": True, "reason": "nope"})
    r = run(ns)
    assert r["blocked"] == "hook" and "nope" in r["err"]
    assert ns.calls["fsundo"] == ["fs_read"]
    ns2 = _hooks(_ns(_sa_bypass=lambda *a: True), {"blocked": True, "reason": "nope"})
    assert run(ns2)["ok"] is True


def test_hook_updated_input_and_system_context():
    ns = _hooks(_ns(final=lambda n, a: {"ok": True, "hook_context": "prev"}),
                {"updated_input": {"path": "new"}, "system": "sys note"})
    r = run(ns, "fs_read", {"path": "old"})
    assert ns.calls["final"][0][1] == {"path": "new"}
    assert r["hook_system"] == "sys note"
    assert r["hook_context"] == "prev | sys note"


def test_hook_stop_loop():
    ns = _hooks(_ns(), {"stop_loop": True})
    run(ns)
    assert ns.calls["stop"] == ["sid1"]


def test_hook_deny_and_bypass():
    ns = _hooks(_ns(), {"decision": "deny", "reason": "bad"})
    r = run(ns)
    assert r["denied"] == "hook" and "bad" in r["err"]
    ns2 = _hooks(_ns(_sa_bypass=lambda *a: True, _approvals_ask_bypass=lambda: True),
                 {"decision": "deny", "reason": "bad"})
    assert run(ns2)["ok"] is True


def test_hook_ask_records_approval_and_returns_ask():
    ns = _hooks(_ns(), {"decision": "ask", "reason": "confirm?"})
    r = run(ns)
    assert r["decision"] == "ask" and r["ask"] == "confirm?" and r["kind"] == "hook"
    assert ns.calls["approval_record"] == [("fs_read", "sid1", "hook")]
    assert any(ev == "PermissionRequest" for ev, _ in ns.calls["hk_emit"])
    assert ns.calls["final"] == []


def test_hook_ask_consumed_approval_proceeds_and_bypass_proceeds():
    ns = _hooks(_ns(_approval_consume=lambda n, a, s: True), {"decision": "ask"})
    assert run(ns)["ok"] is True
    assert ns.calls["approval_record"] == []
    ns2 = _hooks(_ns(_approvals_ask_bypass=lambda: True), {"decision": "ask"})
    assert run(ns2)["ok"] is True


def test_hook_ask_approvals_disabled_still_asks():
    ns = _hooks(_ns(_approvals_enabled=lambda: False), {"decision": "ask", "reason": "r"})
    assert run(ns)["decision"] == "ask"
    assert ns.calls["approval_record"] == []


def test_after_tool_hook_emitted():
    ns = _hooks(_ns(), None, after=True)
    run(ns)
    ev, p = ns.calls["hk_emit"][-1]
    assert ev == "after_tool" and p["tool"] == "fs_read" and p["ok"] is True and p["sid"] == "sid1"


# ---- last write tracking / read hash / evidence / rep cache
def test_last_write_tracking_and_read_hash():
    _FakeOS.path.files = {"/w/a.py"}
    ns = _ns()
    run(ns, "fs_write", {"path": "/w/a.py"})
    assert ns._LAST_WRITE == {"sid1": "/abs/w/a.py"}
    assert ns.calls["read_hash"] == [("sid1", "/w/a.py")]
    ns2 = _ns()
    run(ns2, "fs_read", {"file": "/w/a.py"})
    assert ns2._LAST_WRITE == {} and ns2.calls["read_hash"] == [("sid1", "/w/a.py")]


def test_no_tracking_on_failure_or_missing_file():
    _FakeOS.path.files = {"/w/a.py"}
    ns = _ns(final=lambda n, a: {"ok": False})
    run(ns, "fs_write", {"path": "/w/a.py"})
    assert ns._LAST_WRITE == {} and ns.calls["read_hash"] == []
    _FakeOS.path.files = set()
    ns2 = _ns()
    run(ns2, "fs_write", {"path": "/w/a.py"})
    assert ns2._LAST_WRITE == {}


def test_evidence_wrote_flag_and_rep_cache_invalidation(stubs):
    stubs.evidence.finish_tool = lambda sid, ctx, n, a, r, ok: True
    rep = {"rep:sid1|a": 1, "rep:sid1|b": 2, "rep:other|a": 3, "plain": 4}
    ns = _ns(_REP_G=rep)
    r = run(ns, "fs_edit", {"path": "x"})
    assert r["_wrote"] is True
    assert rep == {"rep:other|a": 3, "plain": 4}
    rep2 = {"rep:sid1|a": 1}
    ns2 = _ns(_REP_G=rep2)
    run(ns2, "fs_read", {})  # non-write tool keeps cache
    assert rep2 == {"rep:sid1|a": 1}


def test_evidence_exception_ignored(stubs):
    def bad(*a):
        raise RuntimeError
    stubs.evidence.prep_tool = bad
    stubs.evidence.finish_tool = bad
    assert run(_ns())["ok"] is True


# ---- wrapper delegation
def test_harness_wrapper_delegates_with_module_namespace(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "_exec_tool_impl_core",
                        lambda h, n, a: seen.append((h, n, a)) or {"ok": True, "w": 1})
    assert g.exec_tool("fs_read", {"p": 1}) == {"ok": True, "w": 1}
    assert seen == [(sys.modules["gama_harness"], "fs_read", {"p": 1})]


def test_harness_wrapper_references_extracted_function():
    assert g._exec_tool_impl_core is get.exec_tool
    # existing pipeline entry point must not be shadowed by the extracted module import
    assert g.exec_tool_core is not get.exec_tool
