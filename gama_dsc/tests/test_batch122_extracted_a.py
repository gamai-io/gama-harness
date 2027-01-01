"""Offline tests for batch 122 group A extractions (gama_harness wrappers -> gama_core packages).

Only temp files / fakes are used: no network, DB, mail or destructive operations.
"""
import hashlib
import inspect
import json
import os
import re
import sys
import threading
import time
import types

import pytest

import gama_harness as g
from gama_core.validation.failed_test_after_last_green import _failed_test_after_last_green as c_failed
from gama_core.sessions.hist_dedupe import _hist_dedupe as c_hist_dedupe
from gama_core.runtime.compact_archive_read import _compact_archive_read as c_arch_read
from gama_core.sessions.ctx_pressure import _ctx_pressure as c_ctx_pressure
from gama_core.runtime.prune_state import _prune_state as c_prune_state
from gama_core.runtime.chat_deadline_arm import _chat_deadline_arm as c_dl_arm
from gama_core.runtime.ui_state import _ui_state as c_ui_state
from gama_core.storage.ck_prune import _ck_prune as c_ck_prune
from gama_core.memory.ms_recall_answer import _ms_recall_answer as c_ms_recall
from gama_core.text.constraint_fix import _constraint_fix as c_constraint_fix
from gama_core.tools.lsp_warm import _lsp_warm as c_lsp_warm
from gama_core.mcp.nt4_mcp_apply_disabled import _nt4_mcp_apply_disabled as c_nt4
from gama_core.validation.review_repo_default import _review_repo_default as c_review_repo
from gama_core.integrations.push_notify_sync import _push_notify_sync as c_push_sync
from gama_core.security.ro_eligible import _ro_eligible as c_ro_eligible


def NS(**kw):
    return types.SimpleNamespace(**kw)


# ---------------------------------------------------------------- wrapper forwarding
WRAPPERS = [
    ("_failed_test_after_last_green", "_failed_test_after_last_green_core", ([],), {}, ([],), {}),
    ("_hist_dedupe", "_hist_dedupe_core", ([],), {}, ([],), {}),
    ("_compact_archive_read", "_compact_archive_read_core", ("s",), {}, ("s",), {"limit": 50}),
    ("_ctx_pressure", "_ctx_pressure_core", (), {}, (), {"sid": None, "model": None}),
    ("_prune_state", "_prune_state_core", (), {}, (), {}),
    ("_chat_deadline_arm", "_chat_deadline_arm_core", ("s",), {}, ("s",), {"secs": None}),
    ("_ui_state", "_ui_state_core", (), {}, (), {"sid": None}),
    ("_ck_prune", "_ck_prune_core", (), {}, (), {}),
    ("_ms_recall_answer", "_ms_recall_answer_core", ("t",), {}, ("t",), {"sid": ""}),
    ("_constraint_fix", "_constraint_fix_core", ({},), {}, ({},), {}),
    ("_lsp_warm", "_lsp_warm_core", (), {}, (), {}),
    ("_nt4_mcp_apply_disabled", "_nt4_mcp_apply_disabled_core", (None,), {}, (None,), {}),
    ("_review_repo_default", "_review_repo_default_core", (), {}, (), {}),
    ("_push_notify_sync", "_push_notify_sync_core", ("T",), {}, ("T",),
     {"body": "", "tag": "gamacode", "url": "/ui"}),
    ("_ro_eligible", "_ro_eligible_core", ({},), {}, ({},), {}),
]


@pytest.mark.parametrize("name,core,args,kwargs,exp_args,exp_kwargs", WRAPPERS, ids=[w[0] for w in WRAPPERS])
def test_wrapper_forwards_harness_and_defaults(monkeypatch, name, core, args, kwargs, exp_args, exp_kwargs):
    wrapper = getattr(g, name, None)
    if wrapper is None or not hasattr(g, core) or getattr(wrapper, "__name__", "") in ("<lambda>", "_pub_none"):
        pytest.skip("%s gated/absent under the current profile" % name)
    seen = {}

    def rec(h, *a, **k):
        seen["h"], seen["a"], seen["k"] = h, a, k
        return "SENTINEL"

    monkeypatch.setattr(g, core, rec)
    assert wrapper(*args, **kwargs) == "SENTINEL"
    assert seen["h"] is sys.modules[g.__name__]
    assert seen["a"] == exp_args
    assert seen["k"] == exp_kwargs


def test_wrapper_passes_explicit_kwargs(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_ctx_pressure_core", lambda h, **k: seen.update(k) or "X")
    assert g._ctx_pressure(sid="s1", model="m1") == "X"
    assert seen == {"sid": "s1", "model": "m1"}
    monkeypatch.setattr(g, "_push_notify_sync_core", lambda h, t, **k: seen.update(k, t=t) or "Y")
    assert g._push_notify_sync("T", body="b", tag="tg", url="/u") == "Y"
    assert seen["body"] == "b" and seen["tag"] == "tg" and seen["url"] == "/u" and seen["t"] == "T"


CORE_SIGS = [
    (c_failed, ["harness", "traj"], {}),
    (c_hist_dedupe, ["harness", "msgs"], {}),
    (c_arch_read, ["harness", "sid", "limit"], {"limit": 50}),
    (c_ctx_pressure, ["harness", "sid", "model"], {"sid": None, "model": None}),
    (c_prune_state, ["harness"], {}),
    (c_dl_arm, ["harness", "sid", "secs"], {"secs": None}),
    (c_ui_state, ["harness", "sid"], {"sid": None}),
    (c_ck_prune, ["harness"], {}),
    (c_ms_recall, ["harness", "text", "sid"], {"sid": ""}),
    (c_constraint_fix, ["harness", "c"], {}),
    (c_lsp_warm, ["harness"], {}),
    (c_nt4, ["harness", "mgr"], {}),
    (c_review_repo, ["harness"], {}),
    (c_push_sync, ["harness", "title", "body", "tag", "url"], {"body": "", "tag": "gamacode", "url": "/ui"}),
    (c_ro_eligible, ["harness", "tc"], {}),
]


@pytest.mark.parametrize("fn,params,defaults", CORE_SIGS, ids=[c[0].__name__ for c in CORE_SIGS])
def test_core_signature_and_defaults(fn, params, defaults):
    sig = inspect.signature(fn)
    assert list(sig.parameters) == params
    got = {k: p.default for k, p in sig.parameters.items() if p.default is not inspect.Parameter.empty}
    assert got == defaults


@pytest.mark.parametrize("fn,params,defaults", CORE_SIGS, ids=[c[0].__name__ for c in CORE_SIGS])
def test_bad_harness_attribute_error(fn, params, defaults):
    # every core reads harness attrs eagerly (outside try) -> AttributeError on an empty harness
    args = [object()] + [None] * (len(params) - 1 - len(defaults))
    if fn is c_constraint_fix:
        args = [object(), {"n": 3}]
    with pytest.raises(AttributeError):
        fn(*args)


# ---------------------------------------------------------------- failed_test_after_last_green
def _fail_h():
    return NS(_EVID_TEST_CMD_RE=r"pytest|unittest", _re=re,
              _test_output_failed=lambda o: "FAILED" in o)


def test_failed_no_test_cmd_false():
    assert c_failed(_fail_h(), [{"tool": "run", "args": {"cmd": "ls"}, "ok": True}]) is False
    assert c_failed(_fail_h(), None) is False
    assert c_failed(_fail_h(), []) is False


def test_failed_last_not_ok_true():
    tr = [{"tool": "run", "args": {"cmd": "pytest"}, "ok": False}]
    assert c_failed(_fail_h(), tr) is True


def test_failed_only_last_check_counts():
    tr = [{"tool": "run", "args": {"cmd": "pytest"}, "ok": False},
          {"tool": "shell", "args": {"command": "pytest -q"}, "ok": True, "out": "3 passed"}]
    assert c_failed(_fail_h(), tr) is False


def test_failed_output_patterns():
    base = {"tool": "bash", "args": {"cmd": "pytest"}, "ok": True}
    assert c_failed(_fail_h(), [dict(base, out="1 FAILED")]) is True
    assert c_failed(_fail_h(), [dict(base, out_tail="AssertionError: x")]) is True
    assert c_failed(_fail_h(), [dict(base, out_tail_n="no tests ran")]) is True
    assert c_failed(_fail_h(), [dict(base, out="all good")]) is False


def test_failed_ignores_non_dict_and_other_tools():
    tr = ["junk", {"tool": "read", "args": {"cmd": "pytest"}, "ok": False}]
    assert c_failed(_fail_h(), tr) is False


def test_failed_internal_error_false():
    h = NS(_EVID_TEST_CMD_RE="(", _re=re, _test_output_failed=lambda o: False)
    assert c_failed(h, [{"tool": "run", "args": {"cmd": "x"}, "ok": False}]) is False


# ---------------------------------------------------------------- hist_dedupe
def _hd():
    return NS(_hist_sig=lambda c: str(c).strip())


def _m(r, c):
    return {"role": r, "content": c}


def test_hist_dedupe_removes_duplicate_pair():
    msgs = [_m("user", "a"), _m("assistant", "b"), _m("user", "a"), _m("assistant", "b")]
    assert c_hist_dedupe(_hd(), msgs) == msgs[:2]


def test_hist_dedupe_keeps_distinct_and_filters_non_dicts():
    msgs = [_m("user", "a"), _m("assistant", "b"), _m("user", "c"), _m("assistant", "b")]
    assert c_hist_dedupe(_hd(), msgs) == msgs
    assert c_hist_dedupe(_hd(), ["x", None] + msgs) == msgs
    assert c_hist_dedupe(_hd(), None) == []


def test_hist_dedupe_boundary_three_messages_untouched():
    msgs = [_m("user", "a"), _m("assistant", "b"), _m("user", "a")]
    assert c_hist_dedupe(_hd(), msgs) == msgs


def test_hist_dedupe_uses_sig_normalisation():
    msgs = [_m("user", "a "), _m("assistant", "b"), _m("user", " a"), _m("assistant", "b ")]
    assert len(c_hist_dedupe(_hd(), msgs)) == 2


# ---------------------------------------------------------------- compact_archive_read
def _arch_file(d, sid):
    safe = hashlib.sha256(("cx|" + str(sid or "")).encode()).hexdigest()[:24]
    return os.path.join(str(d), safe + ".jsonl")


def test_archive_read_missing_file(tmp_path):
    h = NS(_CK_ARCH=str(tmp_path), json=json, os=os)
    assert c_arch_read(h, "nosuch") == []


def test_archive_read_rows_limit_and_filtering(tmp_path):
    h = NS(_CK_ARCH=str(tmp_path), json=json, os=os)
    lines = [json.dumps({"role": "user", "content": "m%d" % i, "ts": i}) for i in range(5)]
    lines += ["", "not json", json.dumps({"role": "bogus", "content": "x"}), json.dumps([1]),
              json.dumps({"role": "assistant", "content": None})]
    with open(_arch_file(tmp_path, "s1"), "w") as f:
        f.write("\n".join(lines) + "\n")
    rows = c_arch_read(h, "s1", limit=50)
    assert len(rows) == 6
    assert rows[0] == {"role": "user", "content": "m0", "ts": 0}
    assert rows[-1] == {"role": "assistant", "content": "", "ts": None}
    assert [r["content"] for r in c_arch_read(h, "s1", limit=2)] == ["m4", ""]
    assert len(c_arch_read(h, "s1", limit=0)) == 1  # clamped to >= 1
    assert c_arch_read(h, "s1", limit="bad") == []  # error swallowed


# ---------------------------------------------------------------- ctx_pressure
def _cp(**over):
    base = dict(CONFIG={"model": "cfg"}, _context_window=lambda m: 1000 if m else 0,
                _hard_facts=lambda sid: "x" * 4, _hist_tokens=lambda msgs: 10,
                _sess_deque=lambda sid: [1, 2], _sess_model_get=lambda sid: None,
                _sys_prompt=lambda: "x" * 8)
    base.update(over)
    return NS(**base)


def test_ctx_pressure_sum_and_pct():
    r = c_ctx_pressure(_cp(), sid="s")
    assert r == {"tokens": 13, "hist": 10, "sys": 2, "facts": 1, "window": 1000, "pct": 1.3}


def test_ctx_pressure_model_resolution():
    seen = []
    h = _cp(_context_window=lambda m: seen.append(m) or 100, _sess_model_get=lambda s: "sess")
    c_ctx_pressure(h, "s")
    c_ctx_pressure(h, "s", model="explicit")
    assert seen == ["sess", "explicit"]
    seen.clear()
    c_ctx_pressure(_cp(_context_window=lambda m: seen.append(m) or 100), "s")
    assert seen == ["cfg"]


def test_ctx_pressure_sys_and_facts_errors_tolerated_zero_window():
    def boom(*a):
        raise RuntimeError("x")
    r = c_ctx_pressure(_cp(_sys_prompt=boom, _hard_facts=boom, _context_window=lambda m: 0))
    assert (r["sys"], r["facts"], r["pct"], r["window"], r["tokens"]) == (0, 0, 0.0, 0, 10)


def test_ctx_pressure_hist_error_zeroes():
    def boom(*a):
        raise RuntimeError("x")
    assert c_ctx_pressure(_cp(_hist_tokens=boom)) == {"tokens": 0, "hist": 0, "sys": 0, "facts": 0,
                                                      "window": 0, "pct": 0.0}


# ---------------------------------------------------------------- prune_state
def _age(p, secs):
    t = time.time() - secs
    os.utime(p, (t, t))


def test_prune_state_removes_only_old(tmp_path):
    wd, dd = tmp_path / "wd", tmp_path / "dd"
    (dd / "_journal").mkdir(parents=True)
    wd.mkdir()
    files = {"stop_old.txt": 90000, "stop_new.txt": 10, "old.tmp": 90000, "new.tmp": 10,
             "keep_old.txt": 90000}
    for n, a in files.items():
        p = wd / n
        p.write_text("x")
        _age(str(p), a)
    for n, a in {"old.j": 31 * 86400, "new.j": 86400}.items():
        p = dd / "_journal" / n
        p.write_text("x")
        _age(str(p), a)
    h = NS(DATA_DIR=str(dd), WORKDIR=str(wd), os=os, time=time)
    assert c_prune_state(h) is None
    assert sorted(os.listdir(wd)) == ["keep_old.txt", "new.tmp", "stop_new.txt"]
    assert os.listdir(dd / "_journal") == ["new.j"]


def test_prune_state_missing_workdir_swallowed(tmp_path):
    h = NS(DATA_DIR=str(tmp_path), WORKDIR=str(tmp_path / "nope"), os=os, time=time)
    assert c_prune_state(h) is None


# ---------------------------------------------------------------- chat_deadline_arm
def _dl_h():
    return NS(_CHAT_DL={}, _CHAT_DL_LOCK=threading.Lock(), _chat_deadline_fire=lambda *a: None,
              _threading=threading, os=os)


def _cancel_all(h):
    for v in h._CHAT_DL.values():
        v[1].cancel()


def test_dl_arm_registers_and_rearm_cancels_old():
    h = _dl_h()
    try:
        n1 = c_dl_arm(h, "s1", secs=3600)
        assert len(n1) == 8 and h._CHAT_DL["s1"][0] == n1
        t1 = h._CHAT_DL["s1"][1]
        assert t1.daemon and t1.is_alive()
        n2 = c_dl_arm(h, "s1", secs=3600)
        assert n2 != n1 and h._CHAT_DL["s1"][0] == n2 and h._CHAT_DL["s1"][2] is False
        t1.join(1)
        assert not t1.is_alive()
    finally:
        _cancel_all(h)


def test_dl_arm_negative_cases():
    h = _dl_h()
    assert c_dl_arm(h, "", secs=10) is None
    assert c_dl_arm(h, None, secs=10) is None
    assert c_dl_arm(h, "s", secs=0) is None
    assert c_dl_arm(h, "s", secs=-5) is None
    assert c_dl_arm(h, "s", secs="abc") is None
    assert h._CHAT_DL == {}


def test_dl_arm_env_default(monkeypatch):
    h = _dl_h()
    monkeypatch.setenv("GAMA_CHAT_MAX_S", "0")
    assert c_dl_arm(h, "s") is None
    monkeypatch.setenv("GAMA_CHAT_MAX_S", "7200")
    try:
        assert c_dl_arm(h, "s")
        assert h._CHAT_DL["s"][1].interval == 7200.0
    finally:
        _cancel_all(h)


# ---------------------------------------------------------------- ui_state
def _ui_h(cur="cur"):
    return NS(_UI_EVT_LOCK=threading.Lock(), _UI_EVT_STATE={}, _cur_sid_any=lambda: cur, time=time)


def test_ui_state_creates_and_reuses():
    h = _ui_h()
    sid, st = c_ui_state(h, "a")
    assert sid == "a"
    assert set(st) == {"phase", "tools", "last_status", "t0", "step", "max_steps"}
    assert st["step"] == 0 and st["phase"] == "" and st["tools"] is False
    st["step"] = 5
    assert c_ui_state(h, "a")[1] is st


def test_ui_state_default_sid_and_errors():
    assert c_ui_state(_ui_h("curr"))[0] == "curr"
    assert c_ui_state(_ui_h("curr"), "")[0] == ""
    assert c_ui_state(_ui_h(None))[0] == ""

    def boom():
        raise RuntimeError
    h2 = _ui_h()
    h2._cur_sid_any = boom
    assert c_ui_state(h2)[0] == ""


def test_ui_state_evicts_old_entries_when_full():
    h = _ui_h()
    now = time.time()
    for i in range(2000):
        h._UI_EVT_STATE["k%d" % i] = {"t0": now - 7200 if i < 1600 else now}
    c_ui_state(h, "new")
    assert "new" in h._UI_EVT_STATE
    assert len(h._UI_EVT_STATE) == 2000 - 1500 + 1
    assert "k0" not in h._UI_EVT_STATE and "k1599" in h._UI_EVT_STATE


def test_ui_state_evicts_oldest_when_all_fresh():
    h = _ui_h()
    for i in range(2000):
        h._UI_EVT_STATE["k%d" % i] = {"t0": time.time()}
    c_ui_state(h, "new")
    assert len(h._UI_EVT_STATE) == 2000 and "new" in h._UI_EVT_STATE and "k0" not in h._UI_EVT_STATE


# ---------------------------------------------------------------- ck_prune
def test_ck_prune_limits_and_cleans_tmp(tmp_path):
    names = ["%024x.json" % i for i in range(1, 6)]
    for i, n in enumerate(names):
        p = tmp_path / n
        p.write_text("{}")
        _age(str(p), 1000 - i * 10)  # names[0] oldest
    (tmp_path / "junk.json").write_text("x")
    (tmp_path / "old.tmp").write_text("x")
    _age(str(tmp_path / "old.tmp"), 1000)
    (tmp_path / "new.tmp").write_text("x")
    h = NS(_CK_MAX=2, _ck_dir=lambda: str(tmp_path), os=os, time=time)
    assert c_ck_prune(h) is None
    assert sorted(os.listdir(tmp_path)) == sorted(["junk.json", "new.tmp", names[3], names[4]])


def test_ck_prune_under_limit_and_errors(tmp_path):
    (tmp_path / ("%024x.json" % 1)).write_text("{}")
    h = NS(_CK_MAX=5, _ck_dir=lambda: str(tmp_path), os=os, time=time)
    c_ck_prune(h)
    assert len(os.listdir(tmp_path)) == 1
    h2 = NS(_CK_MAX=5, _ck_dir=lambda: str(tmp_path / "nope"), os=os, time=time)
    assert c_ck_prune(h2) is None


# ---------------------------------------------------------------- ms_recall_answer
def _fake_ms(monkeypatch, hits, capture=None):
    def recall(q, sid="", k=5, allow_pii=False):
        if capture is not None:
            capture.update(q=q, sid=sid, k=k, allow_pii=allow_pii)
        return hits
    monkeypatch.setitem(sys.modules, "gama_memory_service", types.SimpleNamespace(recall=recall))


def test_ms_recall_single_hit(monkeypatch):
    cap = {}
    _fake_ms(monkeypatch, [{"type": "fact", "value": "V" * 500, "id": 1, "scope": "s",
                            "source_ref": "r", "score": 0.9}], cap)
    r = c_ms_recall(NS(_re=re), "koliko je sati", sid="S")
    assert r["say"] == "Iz memorije: **%s**" % ("V" * 400)
    assert r["ok"] and r["verified"] and r["shortcircuit"] == "recall_ms" and r["engine"] == "memory"
    assert r["memory_sources"] == [{"id": 1, "scope": "s", "source_ref": "r", "score": 0.9}]
    assert r["trajectory"][0]["args"]["q"] == "koliko je sati"
    assert cap == {"q": "koliko je sati", "sid": "S", "k": 5, "allow_pii": True}  # contains substring "ko je"


def test_ms_recall_multi_filters_and_caps(monkeypatch):
    hits = [{"type": "fact", "value": "a"}, {"type": "junk", "value": "zz"}] + \
           [{"type": "entity", "value": "v%d" % i} for i in range(5)]
    _fake_ms(monkeypatch, hits)
    r = c_ms_recall(NS(_re=re), "q")
    assert r["say"] == "Iz memorije:\n- a\n- v0\n- v1\n- v2"
    assert len(r["memory_sources"]) == 4


def test_ms_recall_pii_flag_and_empty(monkeypatch):
    cap = {}
    _fake_ms(monkeypatch, [], cap)
    assert c_ms_recall(NS(_re=re), "koji je email kupca") is None
    assert cap["allow_pii"] is True
    assert c_ms_recall(NS(_re=re), None) is None
    assert cap["q"] == ""


def test_ms_recall_only_wrong_types_and_import_error(monkeypatch):
    _fake_ms(monkeypatch, [{"type": "note", "value": "x"}])
    assert c_ms_recall(NS(_re=re), "q") is None
    monkeypatch.setitem(sys.modules, "gama_memory_service", None)  # import error -> None
    assert c_ms_recall(NS(_re=re), "q") is None


# ---------------------------------------------------------------- constraint_fix
POOL = ["alpha", "beta", "gamma", "delta", "x", "epsilon"]


def _cf():
    return NS(_CONSTRAINT_POOL=POOL)


def test_constraint_fix_basic_n():
    assert c_constraint_fix(_cf(), {"n": 1, "letter": "z"}) == "alpha"
    assert c_constraint_fix(_cf(), {"n": 3, "letter": "z"}) == "alpha beta gamma"


def test_constraint_fix_letter_excludes_words():
    # words without 'a' and len>=2: only "epsilon"
    assert c_constraint_fix(_cf(), {"n": 1, "letter": "a"}) == "epsilon"
    assert c_constraint_fix(_cf(), {"n": 2, "letter": "a"}) is None


def test_constraint_fix_include():
    assert c_constraint_fix(_cf(), {"n": 1, "include": "foo"}) == "foo"
    assert c_constraint_fix(_cf(), {"n": 3, "include": "foo"}) == "alpha beta foo"
    assert c_constraint_fix(_cf(), {"n": 2, "include": "alpha"}) == "beta alpha"
    assert c_constraint_fix(_cf(), {"n": 3, "include": "bar", "letter": "a"}) is None
    assert c_constraint_fix(_cf(), {"n": 2, "include": "abc", "letter": "b"}) is None  # include has letter


def test_constraint_fix_invalid():
    assert c_constraint_fix(_cf(), {}) is None
    assert c_constraint_fix(_cf(), {"n": 0, "letter": "a"}) is None
    assert c_constraint_fix(_cf(), {"n": 9, "letter": "a"}) is None
    assert c_constraint_fix(_cf(), {"n": 3}) is None  # n without letter/include
    assert c_constraint_fix(_cf(), {"n": 8, "letter": "z"}) is None
    assert c_constraint_fix(_cf(), {"n": 7, "letter": "z"}) is None  # pool too small
    assert c_constraint_fix(_cf(), {"letter": "a"}) is None
    with pytest.raises(AttributeError):
        c_constraint_fix(_cf(), None)
    with pytest.raises(ValueError):
        c_constraint_fix(_cf(), {"n": "x", "letter": "a"})


# ---------------------------------------------------------------- lsp_warm
def _lw(mm, req, logs, sleeps):
    return NS(_lsp_req=req, _mcp_mgr=mm, log=lambda *a: logs.append(a),
              time=NS(sleep=lambda s: sleeps.append(s)))


def test_lsp_warm_success_first_try():
    logs, sleeps, calls = [], [], []
    mm = NS(tool_map={"get_symbols_overview": "serena"})

    def req(name, args, timeout=None):
        calls.append((name, args, timeout))
        return True, {}, 12, None
    assert c_lsp_warm(_lw(lambda: mm, req, logs, sleeps)) is None
    assert len(calls) == 1 and calls[0][0] == "get_symbols_overview" and calls[0][2] == 40
    assert calls[0][1]["relative_path"] == "gama_harness.py"
    assert sleeps == [] and "ok=True" in logs[0][0]


def test_lsp_warm_never_ready_waits_12_times():
    logs, sleeps, called = [], [], []
    c_lsp_warm(_lw(lambda: None, lambda *a, **k: called.append(1), logs, sleeps))
    assert sleeps == [5] * 11 and called == []
    assert [l[0] for l in logs] == ["LSP_WARMUP_V1: cekam serena (%d/12)" % i for i in (1, 6, 12)]


def test_lsp_warm_retries_on_failure_then_ok():
    logs, sleeps = [], []
    mm = NS(tool_map={"get_symbols_overview": 1})
    results = iter([(False, None, 1, "err"), (True, {}, 2, None)])
    c_lsp_warm(_lw(lambda: mm, lambda *a, **k: next(results), logs, sleeps))
    assert sleeps == [5]


def test_lsp_warm_mgr_and_req_errors():
    logs, sleeps = [], []

    def bad_mgr():
        raise RuntimeError("no mgr")
    c_lsp_warm(_lw(bad_mgr, None, logs, sleeps))
    assert len(sleeps) == 11
    logs2, sleeps2 = [], []
    mm = NS(tool_map={"get_symbols_overview": 1})

    def bad_req(*a, **k):
        raise RuntimeError("boom")
    c_lsp_warm(_lw(lambda: mm, bad_req, logs2, sleeps2))
    assert len(logs2) == 12 and logs2[0][1] == "warning" and "boom" in logs2[0][0]


# ---------------------------------------------------------------- nt4_mcp_apply_disabled
class _Client:
    def __init__(self, fail=False):
        self.proc = NS(terminate=self._t)
        self.fail = fail
        self.terminated = False

    def _t(self):
        self.terminated = True
        if self.fail:
            raise RuntimeError("x")


def _mgr():
    a, b = _Client(), _Client(fail=True)
    return NS(servers={"a": a, "b": b, "c": _Client()},
              tool_map={"t1": "a", "t2": "a", "t3": "b", "t4": "c"}), a, b


def test_nt4_removes_disabled_servers():
    m, a, b = _mgr()
    h = NS(_mcp_is_mgr=lambda x: True, _nt4_mcp_disabled=lambda: ["a", "b", "zzz"])
    assert c_nt4(h, m) == 2
    assert list(m.servers) == ["c"] and m.tool_map == {"t4": "c"}
    assert a.terminated and b.terminated


def test_nt4_noop_cases():
    m, _, _ = _mgr()
    assert c_nt4(NS(_mcp_is_mgr=lambda x: True, _nt4_mcp_disabled=lambda: []), m) == 0
    assert c_nt4(NS(_mcp_is_mgr=lambda x: False, _nt4_mcp_disabled=lambda: ["a"]), m) == 0
    assert len(m.servers) == 3

    def boom():
        raise RuntimeError
    assert c_nt4(NS(_mcp_is_mgr=lambda x: True, _nt4_mcp_disabled=boom), m) == 0


def test_nt4_client_without_proc():
    m = NS(servers={"a": object()}, tool_map={"t": "a"})
    h = NS(_mcp_is_mgr=lambda x: True, _nt4_mcp_disabled=lambda: ["a"])
    assert c_nt4(h, m) == 1 and m.servers == {} and m.tool_map == {}


# ---------------------------------------------------------------- review_repo_default
def _rr(**over):
    base = dict(WORKDIR="/WD", _cur_user=lambda: "", _cwd_effective=lambda: "/cwd",
                _nearest_git_root=lambda p: None, _re=re, _sid_last_dir_get=lambda: "")
    base.update(over)
    return NS(**base)


def test_review_repo_fallback_workdir():
    assert c_review_repo(_rr()) == "/WD"


def test_review_repo_priority_last_dir_then_text_then_cwd():
    roots = {"/last": "/R1", "/text/x": "/R2", "/cwd": "/R3"}
    nr = lambda p: roots.get(p)
    assert c_review_repo(_rr(_nearest_git_root=nr, _sid_last_dir_get=lambda: "/last",
                             _cur_user=lambda: "see /text/x.")) == "/R1"
    assert c_review_repo(_rr(_nearest_git_root=nr, _cur_user=lambda: "see /text/x, ok")) == "/R2"
    assert c_review_repo(_rr(_nearest_git_root=nr)) == "/R3"


def test_review_repo_errors_skip_to_next():
    def boom(*a):
        raise RuntimeError
    assert c_review_repo(_rr(_sid_last_dir_get=boom, _cur_user=boom, _cwd_effective=boom)) == "/WD"
    seen = []
    c_review_repo(_rr(_nearest_git_root=lambda p: seen.append(p),
                      _cur_user=lambda: " ".join("/p%d" % i for i in range(9))))
    assert seen == ["", "/p0", "/p1", "/p2", "/p3", "/p4", "/p5", "/cwd"]


# ---------------------------------------------------------------- push_notify_sync
def _pn(subs, vapid="V", send=None, updates=None):
    return NS(_push_send_one=send or (lambda s, p, v: (True, 201, None)),
              _push_subs_get=lambda: subs,
              _push_subs_update=(updates.append if updates is not None else (lambda f: None)),
              _push_vapid_keys=lambda: vapid, json=json)


def test_push_no_subs_and_no_vapid():
    assert c_push_sync(_pn([]), "t") == []
    assert c_push_sync(_pn(None), "t") == []
    assert c_push_sync(_pn([{"endpoint": "e"}], vapid=None), "t") == [{"ok": False, "err": "vapid unavailable"}]


def test_push_sends_truncated_payload():
    sent = []
    h = _pn([{"endpoint": "E" * 100}], send=lambda s, p, v: sent.append((s, p, v)) or (True, 201, None))
    out = c_push_sync(h, "T" * 200, body="b" * 500, tag="t" * 60, url="/" + "u" * 400)
    assert out == [{"endpoint": "E" * 80, "ok": True, "code": 201, "err": None}]
    p = sent[0][1]
    assert len(p["title"]) == 120 and len(p["body"]) == 300 and len(p["tag"]) == 40 and len(p["url"]) == 300
    assert sent[0][2] == "V"
    c_push_sync(h, None, body=None, tag=None, url=None)
    assert sent[1][1] == {"title": "GAMACODE", "body": "", "tag": "gamacode", "url": "/ui"}


def test_push_big_payload_shrinks_body():
    sent = []
    h = _pn([{"endpoint": "e"}], send=lambda s, p, v: sent.append(p) or (True, 201, None))
    c_push_sync(h, "😀" * 120, body="😀" * 300, tag="😀" * 40, url="😀" * 300)
    assert len(sent[0]["body"]) == 120


def test_push_dead_subs_pruned_and_errors_recorded():
    updates = []
    subs = [{"endpoint": "gone"}, {"endpoint": "ok"}, {"endpoint": "err"}]

    def send(s, p, v):
        if s["endpoint"] == "gone":
            return False, 410, "gone"
        if s["endpoint"] == "err":
            raise RuntimeError("net")
        return True, 201, None
    out = c_push_sync(_pn(subs, send=send, updates=updates), "t")
    assert [o["ok"] for o in out] == [False, True, False]
    assert out[2]["err"] == "net" and "code" not in out[2]
    assert len(updates) == 1
    assert updates[0](subs) == [{"endpoint": "ok"}, {"endpoint": "err"}]


def test_push_no_update_when_none_dead():
    updates = []
    c_push_sync(_pn([{"endpoint": "a"}], updates=updates), "t")
    assert updates == []


# ---------------------------------------------------------------- ro_eligible
def _ro(**over):
    base = dict(_MUTATING={"write"}, _READONLY_ALLOW={"read", "sql", "write"},
                _arg_gate=lambda n, a: None,
                _parse_args=lambda a: json.loads(a) if a else {},
                _ro_canon=lambda n: {"Read": "read"}.get(n, n),
                _ro_sql_readonly=lambda a: a.get("q") == "select")
    base.update(over)
    return NS(**base)


def _tc(name, args=None):
    return {"function": {"name": name, "arguments": json.dumps(args) if args is not None else None}}


def test_ro_eligible_ok_and_canon():
    assert c_ro_eligible(_ro(), _tc("read", {"p": 1})) == ("read", {"p": 1})
    assert c_ro_eligible(_ro(), _tc("Read")) == ("Read", {})


def test_ro_eligible_rejections():
    assert c_ro_eligible(_ro(), "x") is None
    assert c_ro_eligible(_ro(), {}) is None
    assert c_ro_eligible(_ro(), _tc("")) is None
    assert c_ro_eligible(_ro(), _tc("unknown")) is None
    assert c_ro_eligible(_ro(), _tc("write")) is None  # mutating even if allow-listed
    assert c_ro_eligible(_ro(_arg_gate=lambda n, a: "blocked"), _tc("read")) is None


def test_ro_eligible_sql_and_parse_edge():
    assert c_ro_eligible(_ro(), _tc("sql", {"q": "select"})) == ("sql", {"q": "select"})
    assert c_ro_eligible(_ro(), _tc("sql", {"q": "drop"})) is None
    assert c_ro_eligible(_ro(_parse_args=lambda a: "notdict"), _tc("read")) == ("read", {})
    assert c_ro_eligible(_ro(_MUTATING={"read"}), _tc("Read")) is None  # canonical name mutating

    def boom(a):
        raise ValueError
    assert c_ro_eligible(_ro(_parse_args=boom), _tc("read")) is None
