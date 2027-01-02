"""Batch 175: plan_mode tool (C) — direct module tests against the live harness module."""
import os

import pytest

import gama_harness as g
from gama_core.agent import plan_mode as pm


@pytest.fixture
def plan_env(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "PLANS_DIR", str(tmp_path / "plans"))
    monkeypatch.setattr(g, "PLAN_MODES_FILE", str(tmp_path / "_plan_modes.json"))
    with g.PLAN_MODES_LOCK:
        saved_modes = dict(g.PLAN_MODES)
        g.PLAN_MODES.clear()
    with g._PLAN_BY_SID_LOCK:
        saved_by = dict(g._PLAN_BY_SID)
        g._PLAN_BY_SID.clear()
    try:
        saved_ctx = g._PLAN_MODE_V.get()
    except Exception:
        saved_ctx = ""
    try:
        yield tmp_path
    finally:
        try:
            g._PLAN_MODE_V.set(saved_ctx)
        except Exception:
            pass
        with g.PLAN_MODES_LOCK:
            g.PLAN_MODES.clear()
            g.PLAN_MODES.update(saved_modes)
        with g._PLAN_BY_SID_LOCK:
            g._PLAN_BY_SID.clear()
            g._PLAN_BY_SID.update(saved_by)


def test_bad_action_rejected(plan_env):
    r = pm.plan_mode(g, {"action": "explode", "sid": "s1"})
    assert r["ok"] is False and "action" in r["err"]


def test_enter_status_exit_cycle(plan_env):
    r = pm.plan_mode(g, {"action": "enter", "sid": "s-cycle", "goal": "Fix parser",
                         "steps": ["inspect", {"text": "patch", "status": "doing"}]})
    assert r["ok"] and r["mode"] == "plan" and r["plan_id"]
    assert os.path.isfile(r["plan_path"])
    assert g._plan_sid_mode("s-cycle") == "plan"
    st = pm.plan_mode(g, {"action": "status", "sid": "s-cycle"})
    assert st["ok"] and st["mode"] == "plan" and st["has_plan"] is True
    assert st["plan_id"] == r["plan_id"]
    ex = pm.plan_mode(g, {"action": "exit", "sid": "s-cycle"})
    assert ex["ok"] and ex["mode"] == "plan"
    assert ex.get("needs_approval") is True and ex.get("approved") is False
    assert g._plan_sid_mode("s-cycle") == "plan"
    st2 = pm.plan_mode(g, {"action": "status", "sid": "s-cycle"})
    assert st2["mode"] == "plan"


def test_status_default_no_plan(plan_env):
    st = pm.plan_mode(g, {"sid": "s-none"})
    assert st["ok"] and st["action"] == "status" and st["has_plan"] is False


def test_update_current_plan_content_append_and_replace(plan_env):
    r = pm.plan_mode(g, {"action": "enter", "sid": "s-up", "goal": "Goal X"})
    path = r["plan_path"]
    u = pm.plan_mode(g, {"action": "update", "sid": "s-up", "append": "## Koraci\n\n1. one\n2. two\n"})
    assert u["ok"], u
    assert "1. one" in open(path, encoding="utf-8").read()
    u2 = pm.plan_mode(g, {"action": "update", "sid": "s-up", "old": "1. one", "new": "1. uno"})
    assert u2["ok"] and "1. uno" in open(path, encoding="utf-8").read()
    u3 = pm.plan_mode(g, {"action": "update", "sid": "s-up", "step_index": 1, "status": "done"})
    assert u3["ok"] and u3["status"] == "done"
    assert "[x] uno" in open(path, encoding="utf-8").read()
    bad = pm.plan_mode(g, {"action": "update", "sid": "s-up", "old": "zzz-none", "new": "q"})
    assert bad["ok"] is False
    assert pm.plan_mode(g, {"action": "update", "sid": "s-up"})["ok"] is False


def test_update_rejects_traversal_and_other_sid(plan_env, tmp_path):
    a = pm.plan_mode(g, {"action": "enter", "sid": "s-a", "goal": "A"})
    b = pm.plan_mode(g, {"action": "enter", "sid": "s-b", "goal": "B"})
    before_b = open(b["plan_path"], encoding="utf-8").read()
    r = pm.plan_mode(g, {"action": "update", "sid": "s-a", "plan_id": b["plan_id"], "append": "HACK"})
    assert r["ok"] is False
    r = pm.plan_mode(g, {"action": "update", "sid": "s-a", "plan_id": "../../evil", "append": "HACK"})
    assert r["ok"] is False
    victim = tmp_path / "victim.md"
    victim.write_text("keep", encoding="utf-8")
    r = pm.plan_mode(g, {"action": "update", "sid": "s-a", "path": str(victim), "append": "HACK"})
    assert r["ok"] is False
    assert victim.read_text(encoding="utf-8") == "keep"
    assert open(b["plan_path"], encoding="utf-8").read() == before_b
    assert "HACK" not in open(a["plan_path"], encoding="utf-8").read()
    r = pm.plan_mode(g, {"action": "update", "sid": "s-nobody", "append": "x"})
    assert r["ok"] is False


def test_update_size_limit(plan_env):
    pm.plan_mode(g, {"action": "enter", "sid": "s-big", "goal": "G"})
    r = pm.plan_mode(g, {"action": "update", "sid": "s-big", "content": "x" * 70000})
    assert r["ok"] is False and "large" in r["err"]


def test_fake_harness_minimal(tmp_path):
    class H:
        PLANS_DIR = str(tmp_path / "pl")
        PLAN_MODES = {}
        _PLAN_BY_SID = {}

    h = H()
    r = pm.plan_mode(h, {"action": "enter", "sid": "f1", "goal": "hello"})
    assert r["ok"] and os.path.isfile(r["plan_path"])
    assert h.PLAN_MODES["f1"] == "plan"
    assert pm.plan_mode(h, {"action": "status", "sid": "f1"})["mode"] == "plan"
    ex_f1 = pm.plan_mode(h, {"action": "exit", "sid": "f1"})
    assert ex_f1["ok"] is True and ex_f1["mode"] == "plan"
    assert ex_f1.get("needs_approval") is True
    assert h.PLAN_MODES["f1"] == "plan"


def test_existing_exit_plan_unchanged(plan_env):
    g._plan_make("s-ex", "Fix the bug in parser and add tests")
    out = g._exit_plan({"sid": "s-ex", "plan": "1. Inspect\n2. Test"})
    assert out["ok"] is True and out["needs_approval"] is True and out["mode"] == "plan"
    assert out["plan_id"] and out["plan_path"]
    assert "Predlozeni plan (model)" in open(out["plan_path"], encoding="utf-8").read()


# ---------------------------------------------------------------------------
# plan_mode catalog / dispatch wiring
# ---------------------------------------------------------------------------
import contextvars
import json
import sys
import threading
import time
import types
from pathlib import Path
from unittest import mock

from gama_core.tools import tool_catalog as tc
from gama_core.llm import lg_dispatch as lgd
from gama_core.tools.exec_tool_hooks import exec_tool_hooks
from gama_dsc.tests.test_exec_tool_hooks_module import make_h, fake_perms


def test_catalog_plan_mode_schema():
    fn = tc.PLAN_MODE_TOOL["function"]
    assert fn["name"] == "plan_mode"
    props = fn["parameters"]["properties"]
    assert props["action"]["enum"] == ["enter", "exit", "update", "status"]
    for k in ("goal", "steps", "plan", "content", "append", "old", "new", "step_index", "status", "plan_id", "sid"):
        assert k in props
    assert fn["parameters"]["required"] == ["action"]
    names = [(t.get("function") or {}).get("name") for t in tc.TOOLS]
    assert names.count("plan_mode") == 1
    assert "plan" in names and "exit_plan" in names and "dev_run" in names


def test_catalog_len_contract_kept_and_iteration_exposes_plan_mode():
    assert isinstance(tc.TOOLS, list)
    raw = list.__len__(tc.TOOLS)
    assert len(tc.TOOLS) in (raw, raw - 1)
    assert sum(1 for _ in tc.TOOLS) == raw


def test_ensure_plan_mode_schema_in_live_harness(monkeypatch):
    fake = types.SimpleNamespace(TOOLS=[{"function": {"name": "other"}}], _HANDLER_NAMES=set(), _TOOLS_HAVE=set())
    monkeypatch.setitem(sys.modules, "gama_harness", fake)
    lgd._ensure_plan_mode_schema_in_live_harness()
    lgd._ensure_plan_mode_schema_in_live_harness()  # idempotent
    assert [t["function"]["name"] for t in fake.TOOLS].count("plan_mode") == 1
    assert "plan_mode" in fake._HANDLER_NAMES and "plan_mode" in fake._TOOLS_HAVE


def test_dispatch_branch_routes_plan_mode():
    import inspect
    src = inspect.getsource(lgd._lg_dispatch)
    assert 'name == "plan_mode"' in src and "_plan_mode_tool(harness, args)" in src
    assert lgd._plan_mode_tool is pm.plan_mode


def test_live_harness_has_plan_mode_after_dispatch_import():
    assert "plan_mode" in [(t.get("function") or {}).get("name") for t in g.TOOLS]


# ---------------------------------------------------------------------------
# plan sid fallback gate + dev_run format denied / read allowed
# ---------------------------------------------------------------------------
def _run_hooks(h, name, args=None, env=None):
    with mock.patch.dict(sys.modules, fake_perms()), mock.patch.dict("os.environ", env or {}):
        return exec_tool_hooks(h, name, {} if args is None else args)


def _plan_h(stored="plan", ctx="", **over):
    h = make_h(**over)
    h.PLAN_WRITE_TOOLS = {"fs_write", "bash", "schedule", "git"}
    h._PLAN_MODE_V = contextvars.ContextVar("pm", default=ctx)
    h._plan_sid_mode = lambda sid: stored
    return h


def test_plan_sid_fallback_denies_write_when_contextvar_empty():
    h = _plan_h(stored="plan", ctx="")
    r = _run_hooks(h, "fs_write", {"path": "p"})
    assert r["denied"] == "plan_mode" and h.core_calls == []


def test_plan_sid_fallback_uses_cur_sid_now_when_contextvar_empty():
    h = _plan_h(stored="plan", ctx="")
    h._CUR_SID_V = contextvars.ContextVar("sid_worker", default="")
    h._cur_sid_now = lambda: "worker-sid"
    h._plan_sid_mode = lambda sid: "plan" if sid == "worker-sid" else "act"
    r = _run_hooks(h, "fs_write", {"path": "p"})
    assert r["denied"] == "plan_mode" and h.core_calls == []


def test_plan_sid_fallback_not_used_when_contextvar_set_or_act():
    h = _plan_h(stored="plan", ctx="act")
    assert _run_hooks(h, "fs_write", {"path": "p"})["ok"] is True
    h2 = _plan_h(stored="act", ctx="")
    assert _run_hooks(h2, "fs_write", {"path": "p"})["ok"] is True


def test_plan_sid_fallback_superadmin_bypass_and_read_allowed():
    h = _plan_h(_superadmin=lambda: True)
    assert _run_hooks(h, "fs_write", {})["ok"] is True
    h2 = _plan_h()
    assert _run_hooks(h2, "fs_read", {"path": "x"})["ok"] is True
    assert _run_hooks(h2, "plan_mode", {"action": "status"})["ok"] is True
    assert _run_hooks(h2, "git", {"action": "status"})["ok"] is True


def test_plan_mode_extra_write_tools_denied():
    h = _plan_h(_plan_mode_active=lambda: True)
    for tool in ("lsp_rename", "quick_file_create", "office_edit"):
        assert _run_hooks(h, tool, {})["denied"] == "plan_mode"


def test_plan_mode_dev_run_format_and_fix_denied_read_allowed():
    h = _plan_h(_plan_mode_active=lambda: True)
    assert _run_hooks(h, "dev_run", {"action": "format"})["denied"] == "plan_mode"
    assert _run_hooks(h, "dev_run", {"action": "lint", "fix": True})["denied"] == "plan_mode"
    for act in ("lint", "test", "build", "typecheck"):
        assert _run_hooks(h, "dev_run", {"action": act})["ok"] is True
    h2 = _plan_h(stored="act")
    assert _run_hooks(h2, "dev_run", {"action": "format"})["ok"] is True


# ---------------------------------------------------------------------------
# todo write: warnings / errors / updated / stale / item shape
# ---------------------------------------------------------------------------
from gama_core.tools.nt_todo_write import nt_todo_write
from gama_core.sessions.todo_read import _todo_read
from gama_dsc.tests.test_nt_todo_write_module import _ns, _load


def test_todo_item_shape_and_result_fields_clean(tmp_path):
    ns = _ns(tmp_path)
    r = nt_todo_write(ns, {"sid": "s", "items": [{"text": "a", "status": "doing"}, "b"]})
    assert r["ok"] is True
    assert r["items"] == [{"text": "a", "status": "doing", "i": 0}, {"text": "b", "status": "todo", "i": 1}]
    assert r["warnings"] == [] and r["errors"] == []
    assert isinstance(r["updated"], float) and r["stale"] is False and r["age_s"] is None
    assert _load(ns)["s"]["items"] == r["items"]


def test_todo_warnings_nonstrict(tmp_path):
    ns = _ns(tmp_path)
    r = nt_todo_write(ns, {"sid": "s", "items": [
        {"text": "a", "status": "doing"}, {"text": "A", "status": "doing"},
        {"text": "", "status": "todo"}, {"text": "c", "status": "weird"}]})
    assert r["ok"] is True and r["errors"] == []
    joined = " | ".join(r["warnings"])
    assert "duplicate" in joined and "multiple doing" in joined
    assert "empty item" in joined and "invalid status" in joined
    assert [x["text"] for x in r["items"]] == ["a", "A", "c"]
    assert r["items"][2]["status"] == "todo"


def test_todo_done_without_doing_warning(tmp_path):
    r = nt_todo_write(_ns(tmp_path), {"sid": "s", "items": [{"text": "x", "status": "done"}]})
    assert r["ok"] is True and any("done without doing" in w for w in r["warnings"])


def test_todo_regression_warning(tmp_path):
    ns = _ns(tmp_path)
    nt_todo_write(ns, {"sid": "s", "items": [{"text": "a", "status": "doing"}, {"text": "b", "status": "done"}]})
    r = nt_todo_write(ns, {"sid": "s", "items": [{"text": "a", "status": "doing"}, {"text": "b", "status": "todo"}]})
    assert r["ok"] is True and any("regression" in w for w in r["warnings"])
    assert r["stale"] is False and isinstance(r["age_s"], float)


def test_todo_strict_returns_errors_and_does_not_write(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_TODO_STRICT", "1")
    ns = _ns(tmp_path)
    r = nt_todo_write(ns, {"sid": "s", "items": [{"text": "a", "status": "done"}]})
    assert r["ok"] is False and r["errors"] and r["warnings"] == []
    assert r["err"].startswith("todo validation")
    assert not os.path.exists(ns._TODO_FILE)
    ok = nt_todo_write(ns, {"sid": "s", "items": [{"text": "a", "status": "doing"}]})
    assert ok["ok"] is True and ok["errors"] == []


def test_todo_stale_flag(tmp_path):
    ns = _ns(tmp_path)
    with open(ns._TODO_FILE, "w", encoding="utf-8") as f:
        json.dump({"s": {"items": [{"text": "a", "status": "doing", "i": 0}], "updated": time.time() - 7200}}, f)
    r = nt_todo_write(ns, {"sid": "s", "items": [{"text": "a", "status": "doing"}]})
    assert r["stale"] is True and r["age_s"] >= 7000


def test_todo_non_dict_args_safe(tmp_path):
    r = nt_todo_write(_ns(tmp_path), "junk")
    assert r["ok"] is True and r["sid"] == "cursid"


def _read_ns(path):
    return types.SimpleNamespace(
        _TODO_API_LOCK=threading.Lock(),
        _todo_item_norm=lambda it: it if isinstance(it, dict) else None,
        _todo_path=lambda sid: str(path),
        _todo_sid_safe=lambda sid: str(sid or "").strip(),
        json=json, os=os)


def test_todo_read_updated_field(tmp_path):
    fp = tmp_path / "t.json"
    fp.write_text(json.dumps({"items": [{"text": "a", "done": True}, {"text": "b"}], "updated": 5.5}), encoding="utf-8")
    r = _todo_read(_read_ns(fp), "sid1")
    assert r["ok"] and r["count"] == 2 and r["done"] == 1 and r["updated"] == 5.5
    fp.write_text(json.dumps({"items": [], "ts": "2020-01-01"}), encoding="utf-8")
    assert _todo_read(_read_ns(fp), "sid1")["updated"] == "2020-01-01"


def test_todo_read_missing_file_has_no_updated_and_contract(tmp_path):
    r = _todo_read(_read_ns(tmp_path / "nope.json"), "sid1")
    assert r == {"ok": True, "sid": "sid1", "items": [], "count": 0, "done": 0}
    assert _todo_read(_read_ns(tmp_path / "nope.json"), "")["ok"] is False


# ---------------------------------------------------------------------------
# fuzzy_apply new levels + replace_all + existing scores
# ---------------------------------------------------------------------------
from gama_core.text import fuzzy_apply as fa


def test_fuzzy_exact_scores_preserved():
    r = fa.fuzzy_apply("a\nfoo\nb\n", "foo", "bar")
    assert r["ok"] and r["match"] == "exact" and r["score"] == 1.0 and r["text"] == "a\nbar\nb\n"
    r = fa.fuzzy_apply("a\nfoo\nb\nfoo\n", "foo", "bar", replace_all=True)
    assert r["ok"] and r["replaced"] == 2 and r["text"] == "a\nbar\nb\nbar\n"
    r = fa.fuzzy_apply("a\nfoo\nb\nfoo\n", "foo", "bar")
    assert r["ok"] is False and "appears 2x" in r["err"]
    r = fa.fuzzy_apply("abc\n", "zzzzzzzz", "y")
    assert r["ok"] is False


def test_fuzzy_indent_flexible_level():
    text = "class A:\n    def f(self):\n        a = 1\n        b = 2\n"
    r = fa._fa_indent_flexible(text, "a = 1\nb = 2", "a = 9\nb = 8")
    assert r["ok"] and r["match"] == "indent_flexible" and r["score"] == 0.88 and r["replaced"] == 1
    assert r["text"] == "class A:\n    def f(self):\n        a = 9\n        b = 8\n"
    assert fa._fa_indent_flexible(text, "a = 1\nzz = 2", "x") is None


def test_fuzzy_indent_flexible_replace_all_and_ambiguity():
    text = "if x:\n    foo(1)\n    bar(2)\nif y:\n    foo(1)\n    bar(2)\n"
    amb = fa._fa_indent_flexible(text, "foo(1)\nbar(2)", "foo(3)\nbar(4)")
    assert amb["ok"] is False and "appears 2x" in amb["err"] and amb["count"] == 2
    r = fa._fa_indent_flexible(text, "foo(1)\nbar(2)", "foo(3)\nbar(4)", replace_all=True)
    assert r["ok"] and r["replaced"] == 2
    assert r["text"] == "if x:\n    foo(3)\n    bar(4)\nif y:\n    foo(3)\n    bar(4)\n"
    h = fa._fa_indent_flexible(text, "foo(1)\nbar(2)", "foo(3)\nbar(4)", hint_line=5)
    assert h["ok"] and h["text"].startswith("if x:\n    foo(1)") and "foo(3)" in h["text"]


def test_fuzzy_escape_level():
    r = fa._fa_escape_level("line1\nline2\n", "line1\\nline2", "X\\nY")
    assert r["ok"] and r["match"] == "escape_normalized" and r["score"] == 0.87
    assert r["text"] == "X\nY\n"
    assert fa._fa_escape_level("abc", "abc", "d") is None
    out, used = fa._fa_unescape("a\\nb\\t", allowed={"n"})
    assert out == "a\nb\\t" and used == {"n", "t"}


def test_fuzzy_shift_new_and_split_eol():
    assert fa._fa_split_eol("x\r\n") == ("x", "\r\n")
    assert fa._fa_split_eol("x\n") == ("x", "\n")
    assert fa._fa_split_eol("x\r") == ("x", "\r")
    assert fa._fa_split_eol("x") == ("x", "")
    assert fa._fa_shift_new("a\n  b", 4, "z\n") == "    a\n      b\n"
    assert fa._fa_shift_new("a", 0, "z\r\n") == "a\r\n"
    assert fa._fa_shift_new("a\n", -2, "z") == "a\n"


def test_fuzzy_block_anchor_returns_block_anchor_or_none():
    text = "def f():\n    x = 1\n    y = compute(x, 2)\n    return y\n"
    old = "def f():\n    x = 1\n    y = compute(x, 3)\n    return y"
    r = fa._fa_block_anchor(text, old, "def f():\n    return 0")
    assert r is None or (r["ok"] and r["match"] == "block_anchor" and r["score"] == 0.86)
    assert fa._fa_block_anchor("", old, "n") is None
    assert fa._fa_block_anchor(text, "one line only", "n") is None


def test_fuzzy_extra_env_switch(monkeypatch):
    monkeypatch.delenv("GAMA_FUZZY_EXTRA", raising=False)
    monkeypatch.delenv("GAMA_FUZZY_WINDOW_MIN", raising=False)
    assert fa._fa_extra_enabled() is True
    monkeypatch.setenv("GAMA_FUZZY_EXTRA", "0")
    assert fa._fa_extra_enabled() is False
    monkeypatch.setenv("GAMA_FUZZY_EXTRA", "1")
    monkeypatch.setenv("GAMA_FUZZY_WINDOW_MIN", "0.95")
    assert fa._fa_extra_enabled() is False
    monkeypatch.setenv("GAMA_FUZZY_WINDOW_MIN", "0.8")
    assert fa._fa_extra_enabled() is True


# ---------------------------------------------------------------------------
# apply_patch validation: prose / syntax / trailing newline / eol
# ---------------------------------------------------------------------------
from gama_core.validation import apply_patch as vap


def test_apply_edit_prose_rejected():
    r = vap.apply_edit("def f():\n    return 1\n", "return 1", "Let me fix this\nI'll change it now", 3, "x.py")
    assert r["ok"] is False and "PROSE_LEAK_GUARD_V1" in r["err"]
    assert r["text"] == "def f():\n    return 1\n"


def test_apply_edit_syntax_guard_only_for_py():
    src = "def f():\n    return 1\n"
    bad = vap.apply_edit(src, "return 1", "return (", 3, "x.py")
    assert bad["ok"] is False and "PY_SYNTAX_GUARD_V1" in bad["err"] and bad["text"] == src
    assert vap.apply_edit(src, "return 1", "return (", 3, "x.txt")["ok"] is True
    assert vap.apply_edit(src, "return 1", "return (", 3)["ok"] is True  # default path="" keeps contract
    good = vap.apply_edit(src, "return 1", "return 2", 3, "x.py")
    assert good["ok"] is True and "return 2" in good["text"]


def test_apply_edit_trailing_newline_and_crlf_preserved():
    src = "def f():\n    a = 1\n    b = 2\n"
    r = vap.apply_edit(src, "    a = 1\n    b = 2\n", "    a = 5\n    b = 6\n", 3, "x.py")
    assert r["ok"] and r["text"] == "def f():\n    a = 5\n    b = 6\n"
    crlf = "x = 1\r\ny = 2\r\n"
    r2 = vap.apply_edit(crlf, "x = 1\r\n", "x = 9\r\n", 3, "x.py")
    assert r2["ok"] and r2["text"] == "x = 9\r\ny = 2\r\n"


def test_split_eol_helper():
    assert vap._split_eol("a\r\n") == ("a", "\r\n")
    assert vap._split_eol("a\n") == ("a", "\n")
    assert vap._split_eol("a\r") == ("a", "\r")
    assert vap._split_eol("a") == ("a", "")


def test_looks_like_prose_threshold():
    assert vap._looks_like_prose("Let me do\nI'll do") is True
    assert vap._looks_like_prose("Let me do\nx = 1") is False
    assert vap._looks_like_prose("") is False


# ---------------------------------------------------------------------------
# nt_apply_patch formatter hook
# ---------------------------------------------------------------------------
from gama_dsc.tests.test_nt_apply_patch_module import Env, PATCH


def test_apply_patch_format_hook_nongit(tmp_path):
    e = Env(tmp_path, git=False)
    calls = []
    e.h._fmt_after_write = lambda p: (calls.append(p), {"ok": True, "formatter": "ruff", "changed": True})[1]
    r = e.call({"repo": e.repo, "patch": PATCH})
    assert r["ok"] and calls == ["a.py"]
    assert r["format"] == [{"path": "a.py", "ok": True, "formatter": "ruff", "changed": True}]


def test_apply_patch_format_hook_git_apply_and_non_dict_result(tmp_path):
    e = Env(tmp_path, runs=[(0, "", ""), (0, "", "")])
    e.h._fmt_after_write = lambda p: "fmt-ok"
    r = e.call({"repo": e.repo, "patch": PATCH})
    assert r["ok"] and r["format"] == [{"path": "a.py", "result": "fmt-ok"}]


def test_apply_patch_format_hook_absent_raising_none_and_check_only(tmp_path):
    e = Env(tmp_path, runs=[(0, "", ""), (0, "", "")])
    assert "format" not in e.call({"repo": e.repo, "patch": PATCH})
    e2 = Env(tmp_path, runs=[(0, "", ""), (0, "", "")])

    def boom(p):
        raise RuntimeError("x")
    e2.h._fmt_after_write = boom
    r2 = e2.call({"repo": e2.repo, "patch": PATCH})
    assert r2["ok"] and "format" not in r2
    e3 = Env(tmp_path, runs=[(0, "", ""), (0, "", "")])
    e3.h._fmt_after_write = lambda p: None
    assert "format" not in e3.call({"repo": e3.repo, "patch": PATCH})
    e4 = Env(tmp_path, git=False)
    called = []
    e4.h._fmt_after_write = lambda p: called.append(p)
    e4.call({"repo": e4.repo, "patch": PATCH, "check_only": True})
    assert called == []


# ---------------------------------------------------------------------------
# gama_fmt autodetect / vendor skip / old contract
# ---------------------------------------------------------------------------
import gama_fmt


def _root(tmp_path):
    (tmp_path / ".git").mkdir(exist_ok=True)
    return tmp_path


def test_fmt_detect_python_cfg(tmp_path):
    root = _root(tmp_path)
    f = root / "m.py"
    f.write_text("x=1\n", encoding="utf-8")
    assert gama_fmt._detect_python_cfg(f) == {"ruff": False, "black": False, "project": False}
    (root / "pyproject.toml").write_text("[project]\nname='x'\n", encoding="utf-8")
    c = gama_fmt._detect_python_cfg(f)
    assert c["project"] is True and c["ruff"] is False and c["black"] is False
    (root / "pyproject.toml").write_text("[tool.black]\nline-length=100\n", encoding="utf-8")
    assert gama_fmt._detect_python_cfg(f)["black"] is True
    (root / "pyproject.toml").write_text("[tool.ruff]\nline-length=100\n", encoding="utf-8")
    assert gama_fmt._detect_python_cfg(f)["ruff"] is True
    (root / "pyproject.toml").unlink()
    (root / "ruff.toml").write_text("", encoding="utf-8")
    assert gama_fmt._detect_python_cfg(f)["ruff"] is True


def test_fmt_detect_js_cfg(tmp_path):
    root = _root(tmp_path)
    f = root / "a.js"
    f.write_text("x\n", encoding="utf-8")
    assert gama_fmt._detect_js_cfg(f) == {"prettier": False, "biome": False}
    (root / "biome.json").write_text("{}", encoding="utf-8")
    assert gama_fmt._detect_js_cfg(f)["biome"] is True
    (root / ".prettierrc.json").write_text("{}", encoding="utf-8")
    assert gama_fmt._detect_js_cfg(f)["prettier"] is True
    (root / ".prettierrc.json").unlink()
    (root / "package.json").write_text('{"prettier": {}}', encoding="utf-8")
    assert gama_fmt._detect_js_cfg(f)["prettier"] is True


def test_fmt_config_dirs_stop_at_root_marker(tmp_path):
    root = _root(tmp_path)
    sub = root / "a" / "b"
    sub.mkdir(parents=True)
    dirs = gama_fmt._config_dirs(sub / "f.py")
    assert dirs[0] == sub and dirs[-1] == root and len(dirs) == 3


def test_fmt_ignored_dir_and_autodetect_flag(tmp_path, monkeypatch):
    assert gama_fmt._in_ignored_dir(Path("/x/node_modules/y/a.js")) is True
    assert gama_fmt._in_ignored_dir(Path("/x/vendor/a.go")) is True
    assert gama_fmt._in_ignored_dir(Path("/x/src/a.py")) is False
    monkeypatch.delenv("GAMA_FMT_AUTODETECT", raising=False)
    assert gama_fmt._autodetect_on() is True
    monkeypatch.setenv("GAMA_FMT_AUTODETECT", "off")
    assert gama_fmt._autodetect_on() is False


def test_fmt_vendor_skip(tmp_path, monkeypatch):
    root = _root(tmp_path)
    d = root / "node_modules" / "pkg"
    d.mkdir(parents=True)
    f = d / "a.js"
    f.write_text("x\n", encoding="utf-8")
    ran = []
    monkeypatch.setattr(gama_fmt, "_run", lambda *a, **k: ran.append(a) or (0, "", "", False))
    r = gama_fmt.format_file(str(f))
    assert r["ok"] is True and r["skipped"] is True and r["formatter"] == "none" and r["changed"] is False
    assert "ignored dir" in r["reason"] and ran == []


def _fake_tools(monkeypatch, ran):
    monkeypatch.setattr(gama_fmt, "_tool_ruff", lambda: ["RUFF"])
    monkeypatch.setattr(gama_fmt, "_tool_black", lambda: ["BLACK"])
    monkeypatch.setattr(gama_fmt, "_tool_prettier", lambda: ["PRETTIER"])
    monkeypatch.setattr(gama_fmt, "_tool_biome", lambda: ["BIOME"])
    monkeypatch.setattr(gama_fmt, "_run", lambda cmd, cwd=None, **k: ran.append(list(cmd)) or (0, "", "", False))


def test_fmt_python_order_autodetect(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_FMT_AUTODETECT", raising=False)
    root = _root(tmp_path)
    f = root / "m.py"
    f.write_text("x=1\n", encoding="utf-8")
    ran = []
    _fake_tools(monkeypatch, ran)
    assert gama_fmt.format_file(str(f))["formatter"] == "ruff"  # old contract: no config -> ruff
    (root / "pyproject.toml").write_text("[tool.black]\n", encoding="utf-8")
    assert gama_fmt.format_file(str(f))["formatter"] == "black"
    monkeypatch.setenv("GAMA_FMT_AUTODETECT", "0")
    assert gama_fmt.format_file(str(f))["formatter"] == "ruff"
    assert ran[-1][0] == "RUFF"


def test_fmt_js_order_autodetect(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_FMT_AUTODETECT", raising=False)
    root = _root(tmp_path)
    f = root / "a.js"
    f.write_text("x\n", encoding="utf-8")
    ran = []
    _fake_tools(monkeypatch, ran)
    assert gama_fmt.format_file(str(f))["formatter"] == "biome"  # old contract
    (root / ".prettierrc").write_text("{}", encoding="utf-8")
    r = gama_fmt.format_file(str(f))
    assert r["formatter"] == "prettier" and ran[-1][:2] == ["PRETTIER", "--write"]
    monkeypatch.setenv("GAMA_FMT_AUTODETECT", "0")
    assert gama_fmt.format_file(str(f))["formatter"] == "biome"


def test_fmt_fallback_when_preferred_tool_missing(tmp_path, monkeypatch):
    root = _root(tmp_path)
    (root / "pyproject.toml").write_text("[tool.black]\n", encoding="utf-8")
    f = root / "m.py"
    f.write_text("x=1\n", encoding="utf-8")
    ran = []
    _fake_tools(monkeypatch, ran)
    monkeypatch.setattr(gama_fmt, "_tool_black", lambda: None)
    assert gama_fmt.format_file(str(f))["formatter"] == "ruff"
    monkeypatch.setattr(gama_fmt, "_tool_ruff", lambda: None)
    r = gama_fmt.format_file(str(f))
    assert r["ok"] is True and r["formatter"] == "none" and r["skipped"] is True


def test_fmt_missing_file_error_contract(tmp_path):
    r = gama_fmt.format_file(str(tmp_path / "nope.py"))
    assert r["ok"] is False and "error" in r and r["formatter"] == "none"


# ---------------------------------------------------------------------------
# read_before_edit: ALL / FULL / apply_patch paths / stale guard targets
# ---------------------------------------------------------------------------
from gama_core.validation import read_before_edit as rbe
from gama_core.tools.exec_tool_final import _etf_target_paths


def _rbe_h(sid="s1", read_any=(), read_full=None, workdir=""):
    h = types.SimpleNamespace(
        _READ_ANY=set(read_any), _cur_sid_any=lambda: sid, log=lambda *a, **k: None, os=os, WORKDIR=workdir)
    if read_full is not None:
        h._READ_FULL = set(read_full)
    return h


def _big(tmp_path, name="big.py", n=5000):
    p = tmp_path / name
    p.write_text("x = 1\n" * (n // 6 + 1), encoding="utf-8")
    return str(p)


def _small(tmp_path, name="small.py"):
    p = tmp_path / name
    p.write_text("x = 1\n", encoding="utf-8")
    return str(p)


def test_rbe_default_small_passes_large_blocked(tmp_path, monkeypatch):
    for k in ("GAMA_READ_BEFORE_EDIT", "GAMA_READ_BEFORE_EDIT_ALL", "GAMA_READ_BEFORE_EDIT_FULL"):
        monkeypatch.delenv(k, raising=False)
    h = _rbe_h()
    assert rbe._read_before_edit(h, "fs_edit", {"path": _small(tmp_path)}) is None
    r = rbe._read_before_edit(h, "fs_edit", {"path": _big(tmp_path)})
    assert r["ok"] is False and r["blocked"] == "read_before_edit"
    assert rbe._read_before_edit(h, "fs_read", {"path": _big(tmp_path)}) is None


def test_rbe_all_sizes(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_READ_BEFORE_EDIT_ALL", "1")
    sp = _small(tmp_path)
    r = rbe._read_before_edit(_rbe_h(), "fs_write", {"path": sp})
    assert r["blocked"] == "read_before_edit"
    assert rbe._read_before_edit(_rbe_h(read_any=[("s1", os.path.abspath(sp))]), "fs_write", {"path": sp}) is None
    assert rbe._read_before_edit(_rbe_h(), "fs_write", {"path": str(tmp_path / "new.py")}) is None  # new file
    monkeypatch.setenv("GAMA_READ_BEFORE_EDIT", "0")
    assert rbe._read_before_edit(_rbe_h(), "fs_write", {"path": sp}) is None


def test_rbe_full_requires_full_read(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_READ_BEFORE_EDIT_FULL", "1")
    bp = _big(tmp_path)
    ap = os.path.abspath(bp)
    h = _rbe_h(read_any=[("s1", ap)], read_full=[])
    assert rbe._read_before_edit(h, "fs_edit", {"path": bp})["blocked"] == "read_before_edit"
    h2 = _rbe_h(read_any=[], read_full=[("s1", ap)])
    assert rbe._read_before_edit(h2, "fs_edit", {"path": bp}) is None
    h3 = _rbe_h(read_any=[("s1", ap)])  # no _READ_FULL tracking -> falls back to _READ_ANY
    assert rbe._read_before_edit(h3, "fs_edit", {"path": bp}) is None


def test_rbe_apply_patch_git_and_codex_paths(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_READ_BEFORE_EDIT_ALL", raising=False)
    monkeypatch.delenv("GAMA_READ_BEFORE_EDIT", raising=False)
    bp = _big(tmp_path, "pp.py")
    git = "diff --git a/pp.py b/pp.py\n--- a/pp.py\n+++ b/pp.py\n@@ -1 +1 @@\n-x\n+y\n"
    h = _rbe_h()
    r = rbe._read_before_edit(h, "apply_patch", {"patch": git, "repo": str(tmp_path)})
    assert r["blocked"] == "read_before_edit"
    h2 = _rbe_h(read_any=[("s1", os.path.abspath(bp))])
    assert rbe._read_before_edit(h2, "apply_patch", {"patch": git, "repo": str(tmp_path)}) is None
    codex = "*** Begin Patch\n*** Update File: pp.py\n@@\n-x\n+y\n*** End Patch\n"
    r2 = rbe._read_before_edit(_rbe_h(workdir=str(tmp_path)), "apply_patch", {"patch": codex})
    assert r2["blocked"] == "read_before_edit"


def test_rbe_patch_paths_parser(tmp_path):
    git = ("diff --git a/x/a.py b/x/a.py\n--- a/x/a.py\n+++ b/x/a.py\n@@ -1 +1 @@\n-1\n+2\n"
           "--- /dev/null\n+++ b/new.py\n@@ -0,0 +1 @@\n+1\n")
    out = rbe._rbe_patch_paths({"patch": git, "repo": "/r"}, os)
    assert out == ["/r/x/a.py", "/r/new.py"]
    codex = "*** Update File: a.py\n*** Add File: b.py\n*** Delete File: c.py\n"
    assert rbe._rbe_patch_paths({"input": codex, "cwd": "/w"}, os) == ["/w/a.py", "/w/b.py", "/w/c.py"]
    assert rbe._rbe_patch_paths({}, os) == []
    assert rbe._rbe_patch_paths({"patch": "*** Update File: /abs/a.py\n"}, os) == ["/abs/a.py"]


def test_rbe_target_paths_all_tools():
    assert rbe._rbe_target_paths("fs_edit", {"path": "/a"}, os) == ["/a"]
    assert rbe._rbe_target_paths("fs_write", {"file": "/b"}, os) == ["/b"]
    assert rbe._rbe_target_paths("fs_edit", {}, os) == []
    me = {"edits": [{"path": "/a"}, {"file": "/b"}, {"filePath": "/a"}, "junk"]}
    assert rbe._rbe_target_paths("multi_file_edit", me, os) == ["/a", "/b"]
    assert rbe._rbe_target_paths("apply_patch", {"path": "/p"}, os) == ["/p"]
    assert rbe._rbe_target_paths("apply_patch", {"patch": "*** Update File: /z.py\n"}, os) == ["/z.py"]


def test_rbe_multi_file_edit_any_unread_blocks(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_READ_BEFORE_EDIT_ALL", raising=False)
    monkeypatch.delenv("GAMA_READ_BEFORE_EDIT", raising=False)
    a, b = _big(tmp_path, "a.py"), _big(tmp_path, "b.py")
    h = _rbe_h(read_any=[("s1", os.path.abspath(a))])
    r = rbe._read_before_edit(h, "multi_file_edit", {"edits": [{"path": a}, {"path": b}]})
    assert r["blocked"] == "read_before_edit"
    h2 = _rbe_h(read_any=[("s1", os.path.abspath(a)), ("s1", os.path.abspath(b))])
    assert rbe._read_before_edit(h2, "multi_file_edit", {"edits": [{"path": a}, {"path": b}]}) is None


def test_stale_guard_targets_shared_with_final_wrapper():
    assert _etf_target_paths is rbe._rbe_target_paths
    p = "*** Update File: q.py\n"
    assert _etf_target_paths("apply_patch", {"patch": p, "repo": "/r"}, os, None) == ["/r/q.py"]
    assert _etf_target_paths("multi_file_edit", {"edits": [{"path": "/a"}, {"path": "/b"}]}, os, None) == ["/a", "/b"]


def test_rbe_env_on_helper(monkeypatch):
    monkeypatch.setenv("X175", "yes")
    assert rbe._rbe_env_on("X175", os) is True
    monkeypatch.setenv("X175", "0")
    assert rbe._rbe_env_on("X175", os) is False
    assert rbe._rbe_env_on("X175_UNSET", os) is False
