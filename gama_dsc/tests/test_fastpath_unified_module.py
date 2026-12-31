"""Offline characterization tests for gama_fastpath_unified.fastpath_unified
and the harness wrapper g.fastpath_unified(text, sid=None)."""
import base64
import json as _json
import os as _os
import re as _real_re
import types

import pytest

import gama_fastpath_unified as fu
import gama_harness as g

_TRY_NAMES = """file_stats ram_question log_tail diag sysinfo resume_guard hajde_guard kontiraj
kupac_fakture mail_draft csv_report git_inspect session_recap kupac stock schedule_add ponuda_check
doc_ponuda counts system_report windows recall fetch screenshot shell open_title capital_pct
find_func inventory ponuda_info price_change_ask qr pdf doc ponuda export file gui hands shot web
research crew freeapi cijena injection pdv date_diff files_count baze analytics remote sistem
repomap memory znakovi changelog recap""".split()


def _boom(*a, **k):
    raise RuntimeError("boom")


def _ns(**kw):
    """Fake harness namespace with every attr the module reads (all fastpaths miss by default)."""
    logs = []
    n = types.SimpleNamespace(
        DATA_DIR="/nonexistent_gama_data",
        _SHOT_ASK_RE=_real_re.compile(r"NEVERMATCH_ASK"),
        _SHOT_DESC_RE=_real_re.compile(r"NEVERMATCH_DESC"),
        _deep_b64=lambda r: "",
        _fastpath_off=lambda: False,
        _looks_compound=lambda t: False,
        _plan_guard_answer=lambda t: None,
        _re=_real_re,
        _route_v2=lambda t: None,
        _safety_refuse=lambda t: None,
        _shot_describe_fast=lambda t: None,
        _single_intent=lambda t: True,
        exec_tool=lambda name, args: {},
        fleet_status=lambda: {},
        json=_json,
        log=lambda *a, **k: logs.append(a),
        math_answer=lambda t: None,
        node_hits=lambda t: [],
        os=_os,
        re=_real_re,
        tool_subagent=lambda task, max_steps=8: {"ok": False, "err": "x"},
        try_eval_guard_v2=lambda t: None,
    )
    for name in _TRY_NAMES:
        setattr(n, "try_fast_" + name, lambda *a, **k: None)
    for k, v in kw.items():
        setattr(n, k, v)
    n._logs = logs
    return n


def run(text="hello there", sid=None, **kw):
    return fu.fastpath_unified(_ns(**kw), text, sid=sid)


def _hit(name):
    return lambda *a, **k: {"say": name}


def test_namespace_covers_module_header():
    src = open(fu.__file__).read()
    attrs = set(_real_re.findall(r"= h\.(\w+)", src))
    assert attrs - set(vars(_ns())) == set()


def test_fastpath_off_returns_none():
    assert run(_fastpath_off=lambda: True, _safety_refuse=lambda t: {"ok": False}) is None


@pytest.mark.parametrize("text", ["", "   \n\t"])
def test_empty_text_none(text):
    assert run(text, _safety_refuse=lambda t: {"ok": False}) is None


def test_none_text_stringified():
    seen = []
    assert run(None, _single_intent=lambda t: seen.append(t) or False) is None
    assert seen == ["None", "None"]


def test_nonstring_text_coerced():
    seen = []
    run(12345, _route_v2=lambda t: seen.append(t))
    assert seen == ["12345"]


def test_default_all_miss_returns_none():
    assert run() is None


def test_safety_refuse_wins():
    r = {"ok": False, "fastpath": "safety"}
    assert run(_safety_refuse=lambda t: r, try_fast_file_stats=lambda t: {"ok": True}) is r


def test_early_file_stats_hit_and_exception():
    hit = {"ok": True, "say": "stats"}
    ns = _ns(try_fast_file_stats=lambda t: hit)
    assert fu.fastpath_unified(ns, "x") is hit
    assert any("FASTPATH file_stats" in a[0] for a in ns._logs)
    ns = _ns(try_fast_file_stats=_boom, try_fast_ram_question=lambda t: {"say": "ram"})
    assert fu.fastpath_unified(ns, "x") == {"say": "ram"}
    assert any("FILE_STATS_FP_V1 early greska" in a[0] for a in ns._logs)


def test_log_tail_and_diag_sysinfo_order():
    assert run(try_fast_log_tail=lambda t: {"say": "tail"}) == {"say": "tail"}
    d = {"fastpath": "diag"}
    assert run(try_fast_diag=lambda t: d) is d
    s = {"fastpath": "sysinfo"}
    assert run(try_fast_diag=_boom, try_fast_sysinfo=lambda t: s) is s


def test_resume_hajde_guards_receive_sid():
    got = []

    def rg(t, sid):
        got.append(("resume", sid))

    def hg(t, sid):
        got.append(("hajde", sid))
        return {"fastpath": "hajde"}
    r = run("hajde", sid="S1", try_fast_resume_guard=rg, try_fast_hajde_guard=hg)
    assert r == {"fastpath": "hajde"}
    assert got == [("resume", "S1"), ("hajde", "S1")]


def test_eval_guard_early_and_exception_swallowed():
    assert run(try_eval_guard_v2=lambda t: {"ok": True, "e": 1}) == {"ok": True, "e": 1}
    assert run(try_eval_guard_v2=_boom) is None


def test_kontiraj_and_kupac_fakture():
    assert run(try_fast_kontiraj=lambda t: {"say": "k"}) == {"say": "k"}
    assert run(try_fast_kupac_fakture=lambda t: {"say": "kf"}) == {"say": "kf"}
    ns = _ns(try_fast_kontiraj=_boom)
    assert fu.fastpath_unified(ns, "x") is None
    assert any("KONTIRAJ_FP_V1 greska" in a[0] for a in ns._logs)


def test_math_answer_sets_ok_default():
    assert run("2+2", math_answer=lambda t: {"say": "4"}) == {"say": "4", "ok": True}
    assert run("2+2", math_answer=lambda t: {"say": "4", "ok": False})["ok"] is False


def test_math_exception_logged():
    ns = _ns(math_answer=_boom)
    assert fu.fastpath_unified(ns, "x") is None
    assert any("MATH_FASTPATH_V1 greska" in a[0] for a in ns._logs)


def test_plan_guard_answer_and_exception():
    pg = {"ok": True, "say": "plan"}
    assert run(_plan_guard_answer=lambda t: pg) is pg
    ns = _ns(_plan_guard_answer=_boom)
    assert fu.fastpath_unified(ns, "x") is None
    assert any("PLAN_GUARD_V1 greska" in a[0] for a in ns._logs)


def test_subagent_success_shape():
    calls = []

    def ts(task, max_steps=8):
        calls.append((task, max_steps))
        return {"ok": True, "summary": "done", "steps": 3, "sub_sid": "s9", "usage": {"t": 1}, "ms": 5}
    r = run("Pod-agent: do thing", tool_subagent=ts)
    assert calls == [("do thing", 8)]
    assert r == {"ok": True, "say": "done", "engine": "subagent", "fastpath": "subagent",
                 "steps": 3, "sub_sid": "s9", "usage": {"t": 1}, "ms": 5}


def test_subagent_say_fallback_and_failures():
    r = run("subagent x", tool_subagent=lambda t, max_steps=8: {"ok": True, "say": "S"})
    assert r["say"] == "S" and r["steps"] == 1
    ns = _ns(tool_subagent=lambda t, max_steps=8: {"ok": False, "err": "nope"})
    assert fu.fastpath_unified(ns, "subagent x") is None
    assert any("SUBAGENT_FP_V1 greska: nope" in a[0] for a in ns._logs)
    assert run("subagent x", tool_subagent=_boom) is None


def test_mail_draft_gets_sid_and_is_not_none_check():
    got = []

    def md(t, sid):
        got.append(sid)
        return {"ms": 1, "engine": "e"}
    assert run("m", sid="Z", try_fast_mail_draft=md) == {"ms": 1, "engine": "e"}
    assert got == ["Z"]
    assert run(try_fast_mail_draft=lambda t, s: {}) == {}
    assert run(try_fast_mail_draft=_boom) is None


def test_csv_git_inspect_and_session_recap():
    assert run(try_fast_csv_report=lambda t: {"ms": 1, "file": "a"})["file"] == "a"
    assert run(try_fast_git_inspect=lambda t: {"ms": 1, "file": "b"})["file"] == "b"
    got = []
    r = run(sid="Q", try_fast_session_recap=lambda t, s: got.append(s) or {"say": "recap"})
    assert r == {"say": "recap"} and got == ["Q"]
    assert run(try_fast_csv_report=_boom) is None
    assert run(try_fast_session_recap=_boom) is None


def test_exact_first_kupac_stock_and_compound_guard():
    assert run(try_fast_kupac=_hit("kup")) == {"say": "kup"}
    assert run(try_fast_stock=_hit("st")) == {"say": "st"}
    for kw in ({"_looks_compound": lambda t: True}, {"_single_intent": lambda t: False}):
        assert run(try_fast_kupac=_hit("kup"), try_fast_stock=_hit("st"),
                   try_fast_windows=_hit("w"), try_fast_fetch=_hit("f"),
                   try_fast_screenshot=_hit("s"), **kw) is None


@pytest.mark.parametrize("name", ["schedule_add", "ponuda_check", "doc_ponuda", "counts",
                                  "system_report", "windows", "recall", "fetch", "screenshot"])
def test_exact_first_misc_hits(name):
    assert run(**{"try_fast_" + name: _hit(name)}) == {"say": name}


def test_compound_still_allows_recall_and_shell():
    c = {"_looks_compound": lambda t: True}
    assert run(try_fast_recall=_hit("rc"), **c) == {"say": "rc"}
    assert run(try_fast_shell=_hit("sh"), **c) == {"say": "sh"}


def test_exact_first_inner_exception_swallowed():
    assert run(try_fast_schedule_add=_boom, try_fast_counts=_hit("c")) == {"say": "c"}


def test_open_title_and_capital_pct_require_ok():
    assert run(try_fast_open_title=lambda t: {"say": "x"}) is None
    assert run(try_fast_open_title=lambda t: {"ok": True, "say": "x"})["say"] == "x"
    assert run(try_fast_capital_pct=lambda t: {"ok": True, "say": "cp"})["say"] == "cp"


def test_math_pct_branch():
    txt = "koliko je 15% od 200"
    calls = []

    def ma(t):
        calls.append(1)
        return None if len(calls) == 1 else {"ok": True, "fastpath": "math_pct"}
    assert run(txt, math_answer=ma)["fastpath"] == "math_pct"
    assert len(calls) == 2
    calls.clear()
    assert run(txt, math_answer=ma, _looks_compound=lambda t: True) is None
    assert len(calls) == 1


def test_exact_first_exception_then_router_continues():
    ns = _ns(try_fast_kupac=_boom, _route_v2=lambda t: {"ok": True, "r": 1})
    assert fu.fastpath_unified(ns, "short") == {"ok": True, "r": 1}


def test_not_single_intent_returns_none():
    assert run(_single_intent=lambda t: False, _route_v2=lambda t: {"ok": True}) is None


def test_single_intent_raising_returns_none():
    assert run("hello", _single_intent=_boom, _route_v2=lambda t: {"ok": True}) is None


def test_long_text_skips_router_and_later_stages():
    assert run("a" * 101, _route_v2=lambda t: {"ok": True}, try_fast_web=lambda t: {"ok": True}) is None


def test_route_v2_results():
    r = {"ok": True, "say": "routed"}
    assert run(_route_v2=lambda t: r) is r
    assert run(_route_v2=lambda t: {"ok": False}) is None
    assert run(_route_v2=_boom) is None


def test_fleet_status_summary():
    fs = {"cvorovi": {"a": {"ok": True}, "b": {"offline": True}}, "active": ["a"],
          "online": 1, "ukupno": 2, "fails": ["b"]}
    r = run("fleet", fleet_status=lambda: fs)
    assert r["ok"] is True and r["engine"] == "fast-cmd" and r["steps"] == 1
    assert r["say"] == "remote: 1/2 online: a  |  offline: b"
    assert r["trajectory"] == [{"tool": "fleet_status", "ok": True}]


def test_fleet_status_many_online():
    res = {c: {"ok": True} for c in "abcde"}
    assert run("who", fleet_status=lambda: {"results": res})["say"] == "remote: 5/5 online: a, b, c, d, e"


def test_fleet_unavailable():
    for fs in ({}, None):
        r = run("fleet", fleet_status=lambda: fs)
        assert r["ok"] is False and r["say"] == "Fleet unavailable (live check failed)."
        assert r["trajectory"] == [{"tool": "fleet_status", "ok": False}]


def test_inventory_with_node_uses_exec_tool_hc():
    calls = []

    def et(name, args):
        calls.append((name, args))
        return {"cpu": 4}
    r = run("inventory nodeA", node_hits=lambda t: ["nodeA"], exec_tool=et)
    assert calls == [("hc", {"host": "nodeA", "cmd": "inventory"})]
    assert r["say"].startswith("Inventory nodeA:\n") and '"cpu": 4' in r["say"]
    assert r["engine"] == "fast-cmd"


def test_inventory_without_node_uses_fleet_status():
    assert run("inventory", fleet_status=lambda: {"x": 1})["say"] == 'Inventory remote:\n{"x": 1}'
    assert run("inventar", fleet_status=lambda: None)["say"] == "Inventory remote:\n{}"


def test_screenshot_success_writes_file(tmp_path):
    calls = []
    payload = base64.b64encode(b"x" * 2000).decode()

    def et(name, args):
        calls.append((name, args))
        return {"b": payload}
    (tmp_path / "out").mkdir()
    r = run("screenshot nodeA", node_hits=lambda t: ["nodeA"], exec_tool=et,
            _deep_b64=lambda res: res["b"], DATA_DIR=str(tmp_path))
    assert calls == [("hc", {"host": "nodeA", "cmd": "screenshot_b64"})]
    p = str(tmp_path / "out" / "shot_nodeA.png")
    assert r["file"] == p and ("[FILE: %s]" % p) in r["say"] and r["ok"] is True
    assert _os.path.getsize(p) == 2000


def test_screenshot_failure_paths(tmp_path):
    tiny = base64.b64encode(b"x").decode()
    (tmp_path / "out").mkdir()
    cases = [
        dict(_deep_b64=lambda res: ""),
        dict(exec_tool=_boom),
        dict(_deep_b64=lambda res: tiny, exec_tool=lambda n, a: {}),
        dict(_deep_b64=lambda res: tiny, exec_tool=lambda n, a: {}, DATA_DIR=str(tmp_path / "missing")),
    ]
    for kw in cases:
        base = dict(node_hits=lambda t: ["nodeA"], DATA_DIR=str(tmp_path))
        base.update(kw)
        r = run("screenshot nodeA", **base)
        assert r["ok"] is False and r["err"] == "screenshot_failed" and "**nodeA**" in r["say"]


def test_command_branch_exception_swallowed():
    assert run("fleet", fleet_status=_boom) is None


def test_long_command_text_skips_command_branch():
    called = []
    txt = "fleet " + "x" * 90
    assert run(txt, fleet_status=lambda: called.append(1) or {"results": {"a": {"ok": True}}}) is None
    assert called == []


def test_b_stage_functions_require_ok_and_order():
    assert run("q", try_fast_qr=lambda t: {"say": "no ok"}) is None
    assert run("q", try_fast_qr=lambda t: {"ok": True, "say": "qr"}) == {"ok": True, "say": "qr"}
    r = run("q", try_fast_find_func=lambda t: {"ok": True, "w": 1}, try_fast_web=lambda t: {"ok": True, "w": 2})
    assert r["w"] == 1
    r = run("q", try_fast_find_func=_boom, try_fast_web=lambda t: {"ok": True, "w": 2})
    assert r["w"] == 2


@pytest.mark.parametrize("name", ["injection", "pdv", "date_diff", "files_count", "baze", "analytics",
                                  "remote", "sistem", "repomap", "memory", "znakovi", "changelog", "recap"])
def test_d_stage_data_and_knowledge(name):
    assert run("q", **{"try_fast_" + name: lambda t: {"ok": True, "n": name}})["n"] == name


def test_d_stage_negatives():
    assert run("q", try_fast_recap=lambda t: {"ok": False}) is None
    assert run("q", try_fast_memory=_boom) is None


def test_unknown_tool_paths_return_none():
    assert run("qwertyuiop", try_fast_web=lambda t: "string", try_fast_znakovi=lambda t: ["x"]) is None


def test_eval_guard_not_ok_falls_through():
    calls = []

    def eg(t):
        calls.append(1)
        return {"ok": False}
    assert run("q", try_eval_guard_v2=eg) == {"ok": False}  # early truthy guard returns as-is
    assert len(calls) == 1


def test_shot_describe_branch():
    ns = dict(_SHOT_DESC_RE=_real_re.compile("opis"), _SHOT_ASK_RE=_real_re.compile("slik"),
              _shot_describe_fast=lambda t: {"say": "desc"})
    assert run("slikaj i opis", **ns) == {"say": "desc"}
    assert run("slikaj opis samo slik", **ns) is None
    assert run("slikaj i opis", _looks_compound=lambda t: True, **ns) is None


# ---- wrapper ----

def test_wrapper_forwards_sid_kwarg(monkeypatch):
    if getattr(g.fastpath_unified, "__name__", "") != "fastpath_unified":
        pytest.skip("external profile overrides fastpath_unified")
    seen = {}

    def fake(harness, text, sid=None):
        seen.update(h=harness, text=text, sid=sid)
        return {"ok": True}
    monkeypatch.setattr(g, "fastpath_unified_core", fake)
    assert g.fastpath_unified("hi", sid="S7") == {"ok": True}
    assert seen["h"] is g and seen["text"] == "hi" and seen["sid"] == "S7"
    seen.clear()
    g.fastpath_unified("yo")
    assert seen["sid"] is None


def test_wrapper_core_is_module_function():
    assert g.fastpath_unified_core is fu.fastpath_unified


def test_wrapper_live_fastpath_off_and_empty(monkeypatch):
    monkeypatch.setattr(g, "_fastpath_off", lambda: True)
    assert g.fastpath_unified("anything") is None
    monkeypatch.setattr(g, "_fastpath_off", lambda: False)
    assert g.fastpath_unified("   ") is None
