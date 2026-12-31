"""Offline characterization tests for gama_exec_tool_hooks.exec_tool_hooks and the harness wrapper."""
import contextvars
import json
import os
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_exec_tool_hooks import exec_tool_hooks  # noqa: E402

PRE_OK = {"blocked": False, "args": None, "context": [], "reason": "", "ran": 0, "errors": []}


def make_h(core=None, pre=None, post=None, **over):
    h = types.SimpleNamespace()
    h.logs, h.hook_calls, h.core_calls, h.emitted = [], [], [], []
    h.PLAN_WRITE_TOOLS = {"fs_write", "bash", "schedule", "git"}
    h._APPROVAL_FIELD = "_approved"
    h._BATCH_N = {}
    h._CUR_SID_V = contextvars.ContextVar("sid", default="s1")
    h._TOOL_CALL_ID_V = contextvars.ContextVar("cid", default="")

    def _core(name, args):
        h.core_calls.append((name, dict(args)))
        return dict(ok=True, v=1) if core is None else core(name, args)

    h._EXEC_TOOL_CORE = _core
    h._HOOKS_STATS = dict(pre=0, post=0, blocked=0, last=None)
    h._LOOP_GUARD = dict()
    h._PLAN_READ_ACTIONS = {"list", "status", "diff"}
    h._PUBLIC_BLOCKED_TOOLS = {"secret_tool"}
    h._TIMEOUT_CLEANED = set()
    h._TIMEOUT_CLEANED_LOCK = threading.Lock()
    h._approval_has_args = lambda a: bool(isinstance(a, dict) and a.get("_has_appr"))
    h._approval_record = lambda *a, **k: dict(id="ap1")
    h._approval_strip_args = lambda a: dict((k, v) for k, v in a.items() if k != "_approved")
    h._emit_change = lambda *a, **k: h.emitted.append((a, k))
    h._external_profile = lambda: False
    h._hooks_admin = lambda action, name, a: dict(ok=True, admin=action)
    h._no_limit = lambda: False
    h._plan_mode_active = lambda: False
    h._policy_ask_result = lambda cn, kind, rec=None, args=None: dict(ok=False, ask=kind, rec=rec)
    h._profile = lambda: "p"
    h._sa_bypass = lambda *a: False
    h._scope_write_check = lambda cn, args, sid: None
    h._self_admin = lambda args: dict(ok=True, self_admin=True)
    h._superadmin = lambda: False
    h._tool_canon = lambda n: str(n)
    h._toolset_allowed = lambda n: True
    h._toolset_current = lambda: {"a", "b"}
    h._truncate = lambda s, n=100: str(s)[:n]
    h.json, h.os, h.time = json, os, __import__("time")
    h.log = lambda m, lvl="info": h.logs.append((lvl, m))

    def _run_hooks(event, payload, tool=None):
        h.hook_calls.append((event, payload))
        r = pre if event == "PreToolUse" else post if event == "PostToolUse" else None
        if callable(r):
            return r(payload)
        return dict(PRE_OK, **(r or dict()))

    h._run_hooks = _run_hooks
    for k, v in over.items():
        setattr(h, k, v)
    return h


def fake_perms(pm=None, mode_fn=None, profile=None):
    gp = types.ModuleType("gama_permissions")
    gp.check = lambda name, args, sid=None: dict(pm or dict(effect="allow"))
    gm = types.ModuleType("gama_permission_modes")
    gm.current_mode = lambda sid: "default"
    gm.apply_mode = mode_fn or (lambda mode, name, args, pm: pm)
    gm.apply_profile_gate = lambda sid, cn, args: profile
    return dict(gama_permissions=gp, gama_permission_modes=gm)


class T(unittest.TestCase):
    def run_it(self, h, name="fs_read", args=None, perms=None, env=None):
        with mock.patch.dict(sys.modules, perms or fake_perms()), \
                mock.patch.dict(os.environ, env or dict()):
            return exec_tool_hooks(h, name, dict() if args is None else args)

    def test_happy_path_and_stats(self):
        h = make_h()
        r = self.run_it(h, "fs_read", dict(path="x"))
        self.assertEqual(r, dict(ok=True, v=1))
        self.assertEqual(h.core_calls, [("fs_read", dict(path="x"))])
        self.assertEqual([c[0] for c in h.hook_calls], ["PreToolUse", "PostToolUse"])
        self.assertEqual(h._HOOKS_STATS["pre"], 1)
        self.assertEqual(h._HOOKS_STATS["post"], 1)
        self.assertEqual(h._HOOKS_STATS["last"]["tool"], "fs_read")
        self.assertEqual(h.hook_calls[0][1]["sid"], "s1")
        self.assertEqual(h.hook_calls[0][1]["profile"], "p")

    def test_public_profile_blocks_tool(self):
        h = make_h(_external_profile=lambda: True)
        r = self.run_it(h, "secret_tool")
        self.assertFalse(r["ok"])
        self.assertIn("public GAMACODE", r["err"])
        self.assertEqual(h.core_calls, [])

    def test_self_admin_and_hooks_admin(self):
        h = make_h()
        self.assertEqual(self.run_it(h, "self_admin"), dict(ok=True, self_admin=True))
        self.assertEqual(self.run_it(h, "hooks_admin", dict(action="add")), dict(ok=True, admin="add"))
        self.assertEqual(self.run_it(h, "hooks_admin", "bad"), dict(ok=True, admin="list"))
        h2 = make_h(_toolset_allowed=lambda n: False)
        self.assertEqual(self.run_it(h2, "hooks_admin")["denied"], "toolset")

    def test_disabled_tools_env(self):
        h = make_h()
        r = self.run_it(h, "bash", env=dict(GAMA_DISABLED_TOOLS="x, bash"))
        self.assertTrue(r["disabled"])
        self.assertIn("bash", r["err"])
        self.assertEqual(h.core_calls, [])

    def test_toolset_deny(self):
        h = make_h(_toolset_allowed=lambda n: n == "a")
        r = self.run_it(h, "zzz")
        self.assertEqual(r["denied"], "toolset")
        self.assertEqual(r["allowed"], ["a", "b"])
        self.assertIn("TOOLSET_V1", r["err"])

        def bad():
            raise RuntimeError("x")
        h2 = make_h(_toolset_allowed=lambda n: False, _toolset_current=bad)
        self.assertEqual(self.run_it(h2, "q")["allowed"], [])

    def test_non_dict_args_coerced(self):
        h = make_h()
        self.run_it(h, "fs_read", args="junk")
        self.assertEqual(h.core_calls[0][1], dict())

    def test_scope_write_check_short_circuits(self):
        h = make_h(_scope_write_check=lambda cn, a, s: dict(ok=False, scope=1))
        self.assertEqual(self.run_it(h, "fs_write"), dict(ok=False, scope=1))
        self.assertEqual(h.hook_calls, [])

    def test_plan_mode_gate(self):
        h = make_h(_plan_mode_active=lambda: True)
        r = self.run_it(h, "fs_write", dict(path="p"))
        self.assertEqual(r["denied"], "plan_mode")
        self.assertEqual(r["mode"], "plan")
        self.assertEqual(h.core_calls, [])
        self.assertTrue(self.run_it(h, "git", dict(action="status"))["ok"])
        self.assertTrue(self.run_it(h, "schedule", dict())["ok"])
        self.assertEqual(self.run_it(h, "git", dict(action="push"))["denied"], "plan_mode")
        self.assertTrue(self.run_it(h, "fs_read")["ok"])
        h2 = make_h(_plan_mode_active=lambda: True, _superadmin=lambda: True)
        self.assertTrue(self.run_it(h2, "fs_write", dict())["ok"])
        h3 = make_h(_plan_mode_active=lambda: True, _no_limit=lambda: True)
        self.assertTrue(self.run_it(h3, "bash", dict())["ok"])

    def test_pre_hook_blocked(self):
        h = make_h(pre=dict(blocked=True, reason="nope", errors=["e1"]))
        r = self.run_it(h, "bash", dict(cmd="x"))
        self.assertEqual(r["blocked"], "hook")
        self.assertEqual(r["reason"], "nope")
        self.assertEqual(r["hook_errors"], ["e1"])
        self.assertEqual(h._HOOKS_STATS["blocked"], 1)
        self.assertTrue(h._HOOKS_STATS["last"]["blocked"])
        self.assertEqual(h.core_calls, [])
        self.assertEqual(h.emitted[0][0][0], "hook:block bash")

    def test_pre_hook_blocked_default_reason_and_sa_bypass(self):
        h = make_h(pre=dict(blocked=True))
        self.assertEqual(self.run_it(h, "bash")["reason"], "blocked by hook")
        h2 = make_h(pre=dict(blocked=True, reason="r"), _sa_bypass=lambda *a: True)
        self.assertTrue(self.run_it(h2, "bash")["ok"])
        self.assertEqual(len(h2.core_calls), 1)

    def test_pre_hook_updated_args_and_context(self):
        h = make_h(pre=dict(args=dict(path="new"), context=["c1", "c2"]))
        r = self.run_it(h, "fs_read", dict(path="old"))
        self.assertEqual(h.core_calls[0][1], dict(path="new"))
        self.assertEqual(r["hook_context"], "c1 | c2")
        self.assertTrue(any("args promijenjeni" in m for _, m in h.logs))

    def test_pre_hook_exception_is_swallowed(self):
        def boom(p):
            raise RuntimeError("hookfail")
        h = make_h(pre=boom)
        r = self.run_it(h, "fs_read", dict(a=1))
        self.assertTrue(r["ok"])
        self.assertTrue(any(l == "error" and "PreToolUse greska" in m for l, m in h.logs))
        self.assertEqual(h._HOOKS_STATS["pre"], 0)

    def test_approval_flag_propagates_to_hook_and_is_stripped(self):
        h = make_h()
        self.run_it(h, "bash", dict(_has_appr=True))
        payload = h.hook_calls[0][1]
        self.assertTrue(payload["confirm_destructive"])
        self.assertTrue(payload["args"]["_approved"])
        self.assertNotIn("_approved", h.core_calls[0][1])
        h2 = make_h(_APPROVAL_PENDING=True)
        self.run_it(h2, "bash", dict())
        self.assertTrue(h2.hook_calls[0][1]["confirm_destructive"])
        h3 = make_h()
        self.run_it(h3, "bash", dict(_appr_confirmed=1))
        self.assertTrue(h3.hook_calls[0][1]["confirm_destructive"])
        h4 = make_h()
        self.run_it(h4, "bash", dict())
        self.assertFalse(h4.hook_calls[0][1]["confirm_destructive"])

    def test_permission_deny(self):
        h = make_h()
        pm = dict(effect="deny", action="write", resource="/etc", rule=dict(g="*"))
        r = self.run_it(h, "fs_write", dict(path="/etc"), perms=fake_perms(pm))
        self.assertEqual(r["denied"], "permission_rules")
        self.assertEqual(r["effect"], "deny")
        self.assertFalse(r["needs_confirm"])
        self.assertIn("PERMISSION_RULES_V1 (deny)", r["err"])
        self.assertEqual(h.core_calls, [])

    def test_permission_ask_records_approval(self):
        h = make_h()
        pm = dict(effect="ask", action="w", resource="r", rule=dict())
        r = self.run_it(h, "bash", dict(c=1), perms=fake_perms(pm))
        self.assertEqual(r, dict(ok=False, ask="permission_rules", rec=dict(id="ap1")))
        self.assertEqual(h.core_calls, [])

    def test_permission_ask_without_record_falls_to_needs_confirm(self):
        h = make_h(_approval_record=lambda *a, **k: None)
        pm = dict(effect="ask", action="w", resource="r", rule=dict())
        r = self.run_it(h, "bash", dict(), perms=fake_perms(pm))
        self.assertTrue(r["needs_confirm"])
        self.assertEqual(r["effect"], "ask")

    def test_permission_ask_skipped_when_approval_pending(self):
        pm = dict(effect="ask", action="w", resource="r", rule=dict())
        h = make_h(_APPROVAL_PENDING=True)
        self.assertTrue(self.run_it(h, "bash", dict(), perms=fake_perms(pm))["ok"])
        h2 = make_h()
        self.assertTrue(self.run_it(h2, "bash", dict(_has_appr=True), perms=fake_perms(pm))["ok"])
        pmd = dict(pm, effect="deny")
        h3 = make_h(_APPROVAL_PENDING=True)
        self.assertEqual(self.run_it(h3, "bash", dict(), perms=fake_perms(pmd))["effect"], "deny")

    def test_permission_mode_override(self):
        h = make_h()
        perms = fake_perms(mode_fn=lambda mode, n, a, pm: dict(effect="deny", action="x", resource="y", rule=dict()))
        self.assertEqual(self.run_it(h, "bash", dict(), perms=perms)["denied"], "permission_rules")

    def test_permission_mode_exception_ignored(self):
        def bad(*a):
            raise RuntimeError("x")
        h = make_h()
        self.assertTrue(self.run_it(h, "bash", dict(), perms=fake_perms(mode_fn=bad))["ok"])

    def test_profile_gate_deny_and_ask(self):
        h = make_h()
        r = self.run_it(h, "bash", dict(), perms=fake_perms(profile=dict(effect="deny", reason="why")))
        self.assertEqual(r["effect"], "deny")
        self.assertEqual(r["profile"]["reason"], "why")
        self.assertIn("PERMISSION_PROFILE (deny)", r["err"])
        h2 = make_h(_approval_record=lambda *a, **k: None)
        r2 = self.run_it(h2, "bash", dict(), perms=fake_perms(profile=dict(effect="ask", reason="q")))
        self.assertTrue(r2["needs_confirm"])
        self.assertIn("PERMISSION_PROFILE (ask)", r2["err"])
        h3 = make_h()
        pm = dict(effect="deny", action="a", resource="r", rule=dict())
        r3 = self.run_it(h3, "bash", dict(), perms=fake_perms(pm, profile=dict(effect="ask", reason="q")))
        self.assertIsNone(r3["profile"])

    def test_permission_check_failure_proceeds(self):
        h = make_h()
        gp = types.ModuleType("gama_permissions")
        gp.check = lambda *a, **k: 1 / 0
        self.assertTrue(self.run_it(h, "bash", dict(), perms=dict(gama_permissions=gp))["ok"])

    def test_core_exception_wrapped(self):
        def boom(n, a):
            raise ValueError("kaboom")
        h = make_h(core=boom)
        r = self.run_it(h, "fs_read")
        self.assertFalse(r["ok"])
        self.assertEqual(r["err"], "exec_tool error: kaboom")
        self.assertEqual(h._HOOKS_STATS["post"], 1)

    def test_post_hook_context_blocked_errors(self):
        h = make_h(pre=dict(context=["pre"]),
                   post=dict(context=["post"], blocked=True, reason="bad", errors=["pe"]))
        r = self.run_it(h, "fs_read")
        self.assertEqual(r["hook_context"], "pre | post")
        self.assertEqual(r["hook_post_blocked"], "bad")
        self.assertEqual(r["hook_post_errors"], ["pe"])
        pay = h.hook_calls[-1][1]
        self.assertEqual(pay["event"], "PostToolUse")
        self.assertTrue(pay["result"]["ok"])

    def test_post_hook_exception_logged(self):
        def boom(p):
            raise RuntimeError("postfail")
        h = make_h(post=boom)
        self.assertTrue(self.run_it(h, "fs_read")["ok"])
        self.assertTrue(any("PostToolUse greska" in m for _, m in h.logs))

    def test_timeout_cleaned_skips_post_hook(self):
        h = make_h(pre=dict(context=["pre"]))
        h._TOOL_CALL_ID_V.set("call9")
        h._TIMEOUT_CLEANED.add("call9")
        r = self.run_it(h, "fs_read")
        self.assertEqual([c[0] for c in h.hook_calls], ["PreToolUse"])
        self.assertEqual(h._HOOKS_STATS["post"], 1)
        self.assertEqual(r["hook_context"], "pre")
        h2 = make_h()
        h2._TOOL_CALL_ID_V.set("other")
        h2._TIMEOUT_CLEANED.add("call9")
        self.run_it(h2, "fs_read")
        self.assertEqual([c[0] for c in h2.hook_calls], ["PreToolUse", "PostToolUse"])

    def test_non_dict_result_passthrough(self):
        h = make_h(core=lambda n, a: "plain", pre=dict(context=["c"]))
        self.assertEqual(self.run_it(h, "fs_read"), "plain")

    def test_post_tool_batch(self):
        h = make_h()
        orig = h._run_hooks

        def rh(event, payload, tool=None):
            if event == "PostToolBatch":
                h.hook_calls.append((event, payload))
                return dict(context=["batchctx"])
            return orig(event, payload, tool)

        h._run_hooks = rh
        env = dict(GAMA_HOOK_BATCH_N="2")
        r1 = self.run_it(h, "bash", dict(), env=env)
        self.assertNotIn("hook_context", r1)
        r2 = self.run_it(h, "bash", dict(), env=env)
        self.assertEqual(r2["hook_context"], "batchctx")
        self.assertEqual(h._BATCH_N["s1|batch"], 0)
        self.assertIn("PostToolBatch", [c[0] for c in h.hook_calls])
        h2 = make_h()
        self.run_it(h2, "fs_read", dict(), env=env)
        self.assertEqual(h2._BATCH_N, dict())

    def test_loop_guard_same_content(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "f.txt")
            Path(p).write_text("same")
            h = make_h()
            h._LOOP_GUARD["s1"] = dict()
            env = dict(GAMA_LOOP_DIFF_N="3")
            res = [self.run_it(h, "fs_write", dict(path=p), env=env) for _ in range(5)]
            self.assertNotIn("loop_guard", res[0])
            idx = [i for i, r in enumerate(res) if "loop_guard" in r]
            self.assertTrue(idx)
            # two loop-guard blocks (core + hooks) count the same repeated write -> nudge by 2nd write
            self.assertGreaterEqual(idx[0], 1)

    def test_loop_guard_changed_content_resets_and_no_state(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "f.txt")
            h = make_h()
            h._LOOP_GUARD["s1"] = dict()
            for i in range(4):
                Path(p).write_text("v%d" % i)
                self.assertNotIn("loop_guard", self.run_it(h, "fs_edit", dict(path=p)))
            # changed content resets in core block, then hooks block counts the new sig once
            self.assertEqual(h._LOOP_GUARD["s1"]["write_same"], 1)
            h2 = make_h()
            self.assertNotIn("loop_guard", self.run_it(h2, "fs_write", dict(path=p)))
            self.assertEqual(h2._LOOP_GUARD, dict())

    def test_loop_guard_not_applied_on_failure(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "f.txt")
            Path(p).write_text("x")
            h = make_h(core=lambda n, a: dict(ok=False))
            h._LOOP_GUARD["s1"] = dict(write_sig="zz", write_same=5)
            self.run_it(h, "fs_write", dict(path=p))
            self.assertEqual(h._LOOP_GUARD["s1"], dict(write_sig="zz", write_same=5))


class WrapperTests(unittest.TestCase):
    def test_wrapper_source_delegates(self):
        src = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
        self.assertIn("from gama_exec_tool_hooks import exec_tool_hooks as exec_tool_hooks_core", src)
        self.assertIn("def exec_tool_hooks(name, args):\n    return exec_tool_hooks_core(sys.modules[__name__], name, args)", src)

    def test_wrapper_shape_delegation(self):
        mod = types.ModuleType("fake_h")
        with mock.patch("gama_exec_tool_hooks.exec_tool_hooks", return_value=dict(ok=1)) as m:
            import gama_exec_tool_hooks as g
            sys.modules["fake_h"] = mod
            try:
                def wrap(name, args):
                    return g.exec_tool_hooks(sys.modules["fake_h"], name, args)
                self.assertEqual(wrap("t", dict(a=1)), dict(ok=1))
            finally:
                sys.modules.pop("fake_h", None)
            m.assert_called_once_with(mod, "t", dict(a=1))


if __name__ == "__main__":
    unittest.main()
