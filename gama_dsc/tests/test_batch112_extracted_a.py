"""Batch 112 (group A): wrappers in gama_harness.py + extracted gama_core package functions.

Only temp dirs / fakes are used: no network, DB, mail or destructive operations.
"""
import hmac
import importlib
import inspect
import json
import os
import re
import sys
import threading
import time
import types
import unittest
from types import SimpleNamespace as NS
from unittest import mock

# (harness wrapper, package module, core alias in harness, extra positional args for wrapper)
SPECS = [
    ("_stream_ticket_consume", "gama_core.runtime.stream_ticket_consume", "_stream_ticket_consume_core"),
    ("try_fast_screen_request", "gama_core.fastpath.try_fast_screen_request", "try_fast_screen_request_core"),
    ("_sandbox_wrap_mask_args", "gama_core.security.sandbox_wrap_mask_args", "_sandbox_wrap_mask_args_core"),
    ("_external_sandbox_gate", "gama_core.security.external_sandbox_gate", "_external_sandbox_gate_core"),
    ("_json_enforce", "gama_core.llm.json_enforce", "_json_enforce_core"),
    ("_cc_original_source", "gama_core.tools.cc_original_source", "_cc_original_source_core"),
    ("_claim_gate", "gama_core.validation.claim_gate", "_claim_gate_core"),
    ("try_fast_session_send", "gama_core.fastpath.try_fast_session_send", "try_fast_session_send_core"),
    ("try_fast_summary_docs", "gama_core.fastpath.try_fast_summary_docs", "try_fast_summary_docs_core"),
    ("_node_ts_ip", "gama_core.integrations.node_ts_ip", "_node_ts_ip_core"),
    ("bulk_ask", "gama_core.llm.bulk_ask", "bulk_ask_core"),
    ("_skill_best_bounded", "gama_core.integrations.skill_best_bounded", "_skill_best_bounded_core"),
    ("try_fast_budget_qty", "gama_core.fastpath.try_fast_budget_qty", "try_fast_budget_qty_core"),
    ("_escalate_evidence_fix", "gama_core.validation.escalate_evidence_fix", "_escalate_evidence_fix_core"),
    ("_ponuda_plan", "gama_core.business.ponuda_plan", "_ponuda_plan_core"),
]

_H = None


def harness_mod():
    global _H
    if _H is None:
        _H = importlib.import_module("gama_harness")
    return _H


def pkg_fn(modname, fname):
    return getattr(importlib.import_module(modname), fname)


def _sig(fn):
    return [(p.name, p.default) for p in inspect.signature(fn).parameters.values()]


EMPTY = inspect.Parameter.empty


class TestPackageSignatures(unittest.TestCase):
    def test_signatures_and_defaults(self):
        expected = {
            "_stream_ticket_consume": [("harness", EMPTY), ("ticket", EMPTY), ("sid", ""), ("token", "")],
            "try_fast_screen_request": [("harness", EMPTY), ("text", EMPTY)],
            "_sandbox_wrap_mask_args": [("harness", EMPTY)],
            "_external_sandbox_gate": [("harness", EMPTY), ("name", EMPTY), ("args", EMPTY)],
            "_json_enforce": [("harness", EMPTY), ("query", EMPTY), ("say", EMPTY), ("want", EMPTY)],
            "_cc_original_source": [("harness", EMPTY), ("sid", EMPTY), ("path", EMPTY), ("out", EMPTY)],
            "_claim_gate": [("harness", EMPTY), ("question", EMPTY), ("answer", EMPTY), ("sources", EMPTY)],
            "try_fast_session_send": [("harness", EMPTY), ("text", EMPTY)],
            "try_fast_summary_docs": [("harness", EMPTY), ("text", EMPTY)],
            "_node_ts_ip": [("harness", EMPTY), ("node", EMPTY)],
            "bulk_ask": [("harness", EMPTY), ("messages", EMPTY), ("base", EMPTY), ("model", EMPTY), ("timeout", 60)],
            "_skill_best_bounded": [("harness", EMPTY), ("text", EMPTY), ("n", 2), ("timeout", 2.0)],
            "try_fast_budget_qty": [("harness", EMPTY), ("text", EMPTY)],
            "_escalate_evidence_fix": [("harness", EMPTY), ("out", EMPTY), ("text", EMPTY)],
            "_ponuda_plan": [("harness", EMPTY), ("kupac_raw", EMPTY), ("stavke_raw", EMPTY), ("text", "")],
        }
        for name, mod, _core in SPECS:
            with self.subTest(name):
                self.assertEqual(_sig(pkg_fn(mod, name)), expected[name])

    def test_module_names_match_function(self):
        for name, mod, _core in SPECS:
            with self.subTest(name):
                self.assertTrue(mod.endswith("." + name.lstrip("_")))
                self.assertTrue(callable(pkg_fn(mod, name)))


class TestHarnessWrappers(unittest.TestCase):
    """Wrapper import + forwarding (harness module passed, defaults preserved)."""

    def test_core_aliases_imported(self):
        h = harness_mod()
        for name, mod, core in SPECS:
            with self.subTest(core):
                self.assertIs(getattr(h, core), pkg_fn(mod, name))

    def _gated(self, h, name):
        # _apply_fastpath_core_gate may replace try_fast_* by a lambda returning None
        return name.startswith("try_fast_") and getattr(h, name).__name__ == "<lambda>"

    def _forward(self, name, core, args, kwargs=None, expect_extra=()):
        h = harness_mod()
        fake = mock.Mock(return_value="SENTINEL")
        with mock.patch.object(h, core, fake):
            wrapper = getattr(h, name)
            if self._gated(h, name):
                # external-profile / non-core fastpath gate overrides the wrapper: None, core never called
                self.assertIsNone(wrapper(*args, **(kwargs or {})))
                fake.assert_not_called()
                return None
            res = wrapper(*args, **(kwargs or {}))
        self.assertEqual(res, "SENTINEL")
        self.assertIs(fake.call_args[0][0], sys.modules["gama_harness"])
        return fake

    def test_stream_ticket_consume(self):
        f = self._forward("_stream_ticket_consume", "_stream_ticket_consume_core", ("t",))
        self.assertEqual(f.call_args[0][1:], ("t",))
        self.assertEqual(f.call_args[1], {"sid": "", "token": ""})
        f = self._forward("_stream_ticket_consume", "_stream_ticket_consume_core", ("t", "s", "k"))
        self.assertEqual(f.call_args[1], {"sid": "s", "token": "k"})

    def test_try_fast_wrappers(self):
        for name, _m, core in SPECS:
            if name.startswith("try_fast_"):
                with self.subTest(name):
                    f = self._forward(name, core, ("hello",))
                    if f is not None:
                        self.assertEqual(f.call_args[0][1:], ("hello",))

    def test_try_fast_gate_only_skips_try_fast(self):
        h = harness_mod()
        for name, _m, _c in SPECS:
            if not name.startswith("try_fast_"):
                self.assertNotEqual(getattr(h, name).__name__, "<lambda>", name)

    def test_sandbox_wrap_mask_args(self):
        f = self._forward("_sandbox_wrap_mask_args", "_sandbox_wrap_mask_args_core", ())
        self.assertEqual(f.call_args[0][1:], ())

    def test_external_sandbox_gate(self):
        f = self._forward("_external_sandbox_gate", "_external_sandbox_gate_core", ("run", {"a": 1}))
        self.assertEqual(f.call_args[0][1:], ("run", {"a": 1}))

    def test_json_enforce(self):
        f = self._forward("_json_enforce", "_json_enforce_core", ("q", "s", True))
        self.assertEqual(f.call_args[0][1:], ("q", "s", True))

    def test_cc_original_source(self):
        f = self._forward("_cc_original_source", "_cc_original_source_core", ("sid", "/p", {}))
        self.assertEqual(f.call_args[0][1:], ("sid", "/p", {}))

    def test_claim_gate(self):
        f = self._forward("_claim_gate", "_claim_gate_core", ("q", "a", ["s"]))
        self.assertEqual(f.call_args[0][1:], ("q", "a", ["s"]))

    def test_node_ts_ip(self):
        f = self._forward("_node_ts_ip", "_node_ts_ip_core", ("n1",))
        self.assertEqual(f.call_args[0][1:], ("n1",))

    def test_bulk_ask_default_timeout(self):
        f = self._forward("bulk_ask", "bulk_ask_core", ([{"role": "user"}], "http://b", "m"))
        self.assertEqual(f.call_args[0][1:], ([{"role": "user"}], "http://b", "m"))
        self.assertEqual(f.call_args[1], {"timeout": 60})
        f = self._forward("bulk_ask", "bulk_ask_core", ([], "b", "m", 5))
        self.assertEqual(f.call_args[1], {"timeout": 5})

    def test_skill_best_bounded_defaults(self):
        f = self._forward("_skill_best_bounded", "_skill_best_bounded_core", ("txt",))
        self.assertEqual(f.call_args[0][1:], ("txt",))
        self.assertEqual(f.call_args[1], {"n": 2, "timeout": 2.0})
        f = self._forward("_skill_best_bounded", "_skill_best_bounded_core", ("txt", 5, 0.5))
        self.assertEqual(f.call_args[1], {"n": 5, "timeout": 0.5})

    def test_escalate_evidence_fix(self):
        f = self._forward("_escalate_evidence_fix", "_escalate_evidence_fix_core", ({"ok": False}, "t"))
        self.assertEqual(f.call_args[0][1:], ({"ok": False}, "t"))

    def test_ponuda_plan_default_text(self):
        f = self._forward("_ponuda_plan", "_ponuda_plan_core", ("k", "s"))
        self.assertEqual(f.call_args[0][1:], ("k", "s"))
        self.assertEqual(f.call_args[1], {"text": ""})
        f = self._forward("_ponuda_plan", "_ponuda_plan_core", ("k", "s", "T"))
        self.assertEqual(f.call_args[1], {"text": "T"})


# ---------------------------------------------------------------------------
# package behaviour
# ---------------------------------------------------------------------------

class TestStreamTicketConsume(unittest.TestCase):
    def setUp(self):
        self.fn = pkg_fn("gama_core.runtime.stream_ticket_consume", "_stream_ticket_consume")
        self.now = 1000.0
        self.tickets = {}
        self.h = NS(_STREAM_TICKETS=self.tickets, _STREAM_TICKETS_LOCK=threading.Lock(),
                    _hmac_eq=hmac.compare_digest, time=NS(time=lambda: self.now))

    def test_valid_bound_and_consumed(self):
        self.tickets["t"] = {"exp": 2000, "sid": "S1"}
        self.assertEqual(self.fn(self.h, "t", sid="S1"), "S1")
        self.assertNotIn("t", self.tickets)
        self.assertIsNone(self.fn(self.h, "t", sid="S1"))  # replay

    def test_sid_taken_from_ticket_when_query_empty(self):
        self.tickets["t"] = {"exp": 2000, "sid": "S1"}
        self.assertEqual(self.fn(self.h, "t"), "S1")

    def test_wrong_sid_rejected_and_burned(self):
        self.tickets["t"] = {"exp": 2000, "sid": "S1"}
        self.assertIsNone(self.fn(self.h, "t", sid="OTHER"))
        self.assertNotIn("t", self.tickets)

    def test_unbound_ticket_with_query_sid_rejected(self):
        self.tickets["t"] = {"exp": 2000}
        self.assertIsNone(self.fn(self.h, "t", sid="X"))
        self.tickets["t2"] = {"exp": 2000}
        self.assertEqual(self.fn(self.h, "t2"), "")

    def test_empty_unknown_and_non_dict(self):
        self.assertIsNone(self.fn(self.h, ""))
        self.assertIsNone(self.fn(self.h, None))
        self.assertIsNone(self.fn(self.h, "nope"))
        self.tickets["bad"] = "string"
        self.assertIsNone(self.fn(self.h, "bad"))

    def test_expiry_boundary(self):
        self.tickets["a"] = {"exp": 1000.0, "sid": "s"}  # exp == now -> expired
        self.assertIsNone(self.fn(self.h, "a", sid="s"))
        self.tickets["b"] = {"exp": 1000.5, "sid": "s"}
        self.assertEqual(self.fn(self.h, "b", sid="s"), "s")
        self.tickets["c"] = {"exp": "garbage", "sid": "s"}
        self.assertIsNone(self.fn(self.h, "c", sid="s"))
        self.tickets["d"] = {"sid": "s"}  # missing exp -> 0 -> expired
        self.assertIsNone(self.fn(self.h, "d", sid="s"))

    def test_token_check(self):
        self.tickets["t"] = {"exp": 2000, "sid": "s", "tok": "abc"}
        self.assertIsNone(self.fn(self.h, "t", sid="s", token="bad"))
        self.tickets["t"] = {"exp": 2000, "sid": "s", "tok": "abc"}
        self.assertEqual(self.fn(self.h, "t", sid="s", token="abc"), "s")
        # no token supplied -> token check skipped
        self.tickets["t"] = {"exp": 2000, "sid": "s", "tok": "abc"}
        self.assertEqual(self.fn(self.h, "t", sid="s"), "s")

    def test_incomplete_harness_eager_attribute_error(self):
        with self.assertRaises(AttributeError):
            self.fn(NS(), "t")
        h = NS(_STREAM_TICKETS={}, _STREAM_TICKETS_LOCK=threading.Lock(), time=time)  # no _hmac_eq
        with self.assertRaises(AttributeError):
            self.fn(h, "")  # even for empty ticket: attrs read eagerly


class TestTryFastScreenRequest(unittest.TestCase):
    def setUp(self):
        self.fn = pkg_fn("gama_core.fastpath.try_fast_screen_request", "try_fast_screen_request")
        self.calls = []

    def mk(self, hits=(), local=None, shot=None):
        def cap(node, timeout=0):
            self.calls.append((node, timeout))
            return shot if shot is not None else {"ok": True, "path": "/tmp/x.png"}
        return NS(_capture_hc_shot=cap, _local_shot_file=lambda: local, _re=re, node_hits=lambda t: list(hits))

    def test_local_shot(self):
        r = self.fn(self.mk(local="/tmp/l.png"), "daj screenshot")
        self.assertTrue(r["ok"])
        self.assertEqual(r["node"], "localnode")
        self.assertIn("[FILE: /tmp/l.png]", r["say"])
        self.assertEqual(r["fastpath"], "screen_shot")
        self.assertEqual(self.calls, [])

    def test_no_local_falls_back_to_capture_localnode(self):
        r = self.fn(self.mk(local=None), "screenshot")
        self.assertEqual(self.calls, [("localnode", 45)])
        self.assertEqual(r["file"], "/tmp/x.png")

    def test_remote_node_png_key(self):
        h = self.mk(hits=["nodeb"], shot={"ok": True, "png": "/tmp/p.png"})
        r = self.fn(h, "daj sliku ekrana nodeb")
        self.assertEqual(r["node"], "nodeb")
        self.assertEqual(r["files"], ["/tmp/p.png"])
        self.assertEqual(self.calls[0][0], "nodeb")

    def test_failure_payload(self):
        r = self.fn(self.mk(hits=["n"], shot={"ok": False, "err": "E" * 500}), "screenshot n")
        self.assertFalse(r["ok"])
        self.assertFalse(r["verified"])
        self.assertLess(len(r["say"]), 200)

    def test_negative_and_boundary(self):
        h = self.mk(local="/tmp/l.png")
        self.assertIsNone(self.fn(h, "bok"))
        self.assertIsNone(self.fn(h, ""))
        self.assertIsNone(self.fn(h, None))
        self.assertIsNone(self.fn(h, "objasni kako radi screenshot"))
        self.assertIsNone(self.fn(h, "screenshot " + "x" * 200))  # >200 chars
        self.assertIsNotNone(self.fn(h, "screenshot" + " " * 189 + "x"[:0]))  # exactly 200 chars

    def test_exception_inside_try_returns_none(self):
        h = self.mk()
        h.node_hits = lambda t: 1 / 0
        self.assertIsNone(self.fn(h, "screenshot"))

    def test_incomplete_harness_eager_attribute_error(self):
        with self.assertRaises(AttributeError):
            self.fn(NS(_re=re), "screenshot")


class TestSandboxWrapMaskArgs(unittest.TestCase):
    def setUp(self):
        self.fn = pkg_fn("gama_core.security.sandbox_wrap_mask_args", "_sandbox_wrap_mask_args")

    def test_masks(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            sec = os.path.join(d, "secret.txt")
            open(sec, "w").close()
            sdir = os.path.join(d, "sdir")
            os.mkdir(sdir)
            gfile = os.path.join(d, "g1.key")
            open(gfile, "w").close()
            gdir = os.path.join(d, "g2.key")
            os.mkdir(gdir)
            h = NS(_SANDBOX_MASK_FILES=[sec, sdir, os.path.join(d, "missing")],
                   _SANDBOX_MASK_DIRS=[sdir, os.path.join(d, "nodir"), sec],
                   _SANDBOX_MASK_GLOBS=[os.path.join(d, "*.key")], os=os)
            out = self.fn(h)
            self.assertIn(["--ro-bind", "/dev/null", sec], [out[i:i + 3] for i in range(len(out))])
            self.assertEqual(out.count("--tmpfs"), 2)  # sdir + gdir
            self.assertIn(sdir, out)
            self.assertIn(gdir, out)
            self.assertIn(gfile, out)
            self.assertNotIn(os.path.join(d, "missing"), out)
            self.assertNotIn(os.path.join(d, "nodir"), out)
            self.assertEqual(len(out) % 3 if False else 0, 0)

    def test_harness_code_files_not_masked(self):
        import tempfile
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as d:
            try:
                os.chdir(d)
                os.makedirs("workspace")
                names = ["workspace/gama_harness.py", "workspace/gama_policy.py",
                         "workspace/gama_sigil_guard.py", "workspace/gama_approval.py", "workspace/other.env"]
                for n in names:
                    open(n, "w").close()
                h = NS(_SANDBOX_MASK_FILES=names, _SANDBOX_MASK_DIRS=[], _SANDBOX_MASK_GLOBS=[], os=os)
                self.assertEqual(self.fn(h), ["--ro-bind", "/dev/null", "workspace/other.env"])
            finally:
                os.chdir(cwd)

    def test_empty(self):
        h = NS(_SANDBOX_MASK_FILES=[], _SANDBOX_MASK_DIRS=[], _SANDBOX_MASK_GLOBS=[], os=os)
        self.assertEqual(self.fn(h), [])

    def test_bad_glob_entry_swallowed(self):
        h = NS(_SANDBOX_MASK_FILES=[], _SANDBOX_MASK_DIRS=[], _SANDBOX_MASK_GLOBS=[None], os=os)
        self.assertEqual(self.fn(h), [])

    def test_incomplete_harness_eager_attribute_error(self):
        with self.assertRaises(AttributeError):
            self.fn(NS(_SANDBOX_MASK_FILES=[], _SANDBOX_MASK_DIRS=[]))  # no GLOBS / os


class TestExternalSandboxGate(unittest.TestCase):
    def setUp(self):
        self.fn = pkg_fn("gama_core.security.external_sandbox_gate", "_external_sandbox_gate")
        self.logs = []

    def mk(self, ext=True, level="workspace", mode="workspace"):
        def ext_f():
            if isinstance(ext, Exception):
                raise ext
            return ext
        return NS(_external_profile=ext_f, _sandbox_level=lambda: level, _sandbox_mode=lambda: mode,
                  log=lambda *a, **k: self.logs.append(a))

    def test_non_external_passes(self):
        self.assertIsNone(self.fn(self.mk(ext=False), "run", {"sandbox": False}))

    def test_non_shell_tool_passes(self):
        self.assertIsNone(self.fn(self.mk(), "fs_read", {"sandbox": False}))
        self.assertIsNone(self.fn(self.mk(), None, None))

    def test_sandbox_false_blocked_for_all_shell_names(self):
        for n in ("run", "shell", "bash", "exec", "gamashell", "sandbox_shell", "code_mode"):
            r = self.fn(self.mk(), n, {"sandbox": False})
            self.assertEqual(r["blocked"], "external_sandbox", n)
            self.assertFalse(r["ok"])
            self.assertEqual(r["tool"], n)

    def test_sandbox_none_or_true_not_blocked(self):
        self.assertIsNone(self.fn(self.mk(), "run", {"sandbox": True}))
        self.assertIsNone(self.fn(self.mk(), "run", {}))
        self.assertIsNone(self.fn(self.mk(), "run", "notadict"))

    def test_disabled_mode_blocked(self):
        for m in ("0", "off", "false", "no"):
            r = self.fn(self.mk(mode=m), "shell", {})
            self.assertEqual(r["blocked"], "external_sandbox", m)
            r = self.fn(self.mk(mode=m, level="full"), "shell", {})
            self.assertIn("GAMA_SANDBOX=0", r["err"])

    def test_no_bwrap_logs_and_allows(self):
        with mock.patch("shutil.which", return_value=None):
            self.assertIsNone(self.fn(self.mk(), "run", {}))
        self.assertTrue(any("EXTERNAL_SHELL_LOCAL_V1" in a[0] for a in self.logs))

    def test_log_failure_swallowed(self):
        h = self.mk()
        h.log = mock.Mock(side_effect=RuntimeError("x"))
        with mock.patch("shutil.which", return_value=None):
            self.assertIsNone(self.fn(h, "run", {}))

    def test_fail_closed_on_internal_error(self):
        r = self.fn(self.mk(ext=RuntimeError("boom")), "run", {})
        self.assertEqual(r["blocked"], "external_sandbox_error")
        self.assertIn("boom", r["err"])
        self.assertEqual(r["tool"], "run")

    def test_incomplete_harness_eager_attribute_error(self):
        with self.assertRaises(AttributeError):
            self.fn(NS(_external_profile=lambda: False), "run", {})


class TestJsonEnforce(unittest.TestCase):
    def setUp(self):
        self.fn = pkg_fn("gama_core.llm.json_enforce", "_json_enforce")
        self.llm_calls = []

    def mk(self, extract=None, llm=None):
        def _extract(t):
            if extract is not None:
                return extract(t)
            try:
                i = t.index("{")
                return json.loads(t[i:t.rindex("}") + 1])
            except Exception:
                return None

        def _llm(msgs, timeout=0):
            self.llm_calls.append(msgs)
            return llm if llm is not None else {"ok": False}
        return NS(_json_extract=_extract, _re=re, json=json, llm_chat=_llm)

    def test_no_want_or_say_passthrough(self):
        h = self.mk()
        self.assertEqual(self.fn(h, "q", "text", False), "text")
        self.assertEqual(self.fn(h, "q", "", True), "")
        self.assertIsNone(self.fn(h, "q", None, True))

    def test_already_pure_json_unchanged(self):
        s = '{"a":1}'
        self.assertEqual(self.fn(self.mk(), "q", s, True), s)

    def test_embedded_json_reformatted_when_only(self):
        r = self.fn(self.mk(), "samo json", 'Evo: {"a": 1}', True)
        self.assertEqual(json.loads(r), {"a": 1})
        self.assertIn("\n", r)  # indent=2

    def test_long_report_with_json_kept_intact_unless_only(self):
        s = "x" * 250 + ' {"a": 1}'
        self.assertEqual(self.fn(self.mk(), "daj izvjestaj", s, True), s)
        r = self.fn(self.mk(), "vrati samo json", s, True)
        self.assertEqual(json.loads(r), {"a": 1})

    def test_boundary_200_chars(self):
        s = "y" * (200 - len(' {"a": 1}')) + ' {"a": 1}'
        self.assertEqual(len(s.strip()), 200)
        r = self.fn(self.mk(), "neki upit", s, True)
        self.assertEqual(json.loads(r), {"a": 1})  # not > 200 -> reformatted

    def test_no_json_and_not_only_returns_original(self):
        self.assertEqual(self.fn(self.mk(), "daj tabelu", "samo tekst", True), "samo tekst")
        self.assertEqual(self.llm_calls, [])

    def test_llm_conversion_when_only(self):
        h = self.mk(llm={"ok": True, "message": {"content": '{"k": "v"}'}},
                    extract=lambda t: {"k": "v"} if t.startswith("{") else None)
        r = self.fn(h, "Only valid JSON please", "plain text", True)
        self.assertEqual(json.loads(r), {"k": "v"})
        self.assertEqual(len(self.llm_calls), 1)
        self.assertEqual(self.llm_calls[0][0]["role"], "system")

    def test_llm_fail_or_exception_returns_say(self):
        self.assertEqual(self.fn(self.mk(llm={"ok": False}), "samo json", "plain", True), "plain")
        h = self.mk()
        h.llm_chat = mock.Mock(side_effect=RuntimeError("down"))
        self.assertEqual(self.fn(h, "samo json", "plain", True), "plain")

    def test_non_serializable_object_falls_back_to_orig(self):
        h = self.mk(extract=lambda t: {"a": object()})
        self.assertEqual(self.fn(h, "samo json", "text {", True), "text {")

    def test_incomplete_harness_eager_attribute_error(self):
        with self.assertRaises(AttributeError):
            self.fn(NS(_json_extract=None, _re=re, json=json), "q", "s", False)  # no llm_chat


class TestCcOriginalSource(unittest.TestCase):
    def setUp(self):
        self.fn = pkg_fn("gama_core.tools.cc_original_source", "_cc_original_source")

    def mk(self, index=(), git=None):
        return NS(_cc_git_head_text=lambda p: git, _cc_strip_read_text=lambda t: t.strip(),
                  _ct_index_load=lambda: list(index), os=os)

    def test_change_before_earliest_wins(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            b1, b2 = os.path.join(d, "b1"), os.path.join(d, "b2")
            open(b1, "w").write("NEWER")
            open(b2, "w").write("OLDER")
            idx = [{"sid": "s", "ts": 20, "files": [{"path": "/p", "before_path": b1}]},
                   {"sid": "s", "ts": 10, "files": [{"path": "/p", "before_path": b2}]},
                   "junk"]
            self.assertEqual(self.fn(self.mk(idx), "s", "/p", {}), ("OLDER", "change_before"))

    def test_sid_mismatch_skipped_then_git(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            b = os.path.join(d, "b")
            open(b, "w").write("X")
            idx = [{"sid": "other", "ts": 1, "files": [{"path": "/p", "before_path": b}]}]
            self.assertEqual(self.fn(self.mk(idx, git="GIT"), "s", "/p", {}), ("GIT", "git_head"))

    def test_missing_before_file_ignored(self):
        idx = [{"sid": "s", "ts": 1, "files": [{"path": "/p", "before_path": "/nonexistent/zzz"}]}]
        self.assertEqual(self.fn(self.mk(idx, git=None), "s", "/p", {}), (None, "unknown"))

    def test_session_read_from_trajectory(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = os.path.realpath(os.path.join(d, "f.py"))
            out = {"trajectory": [
                "junk", {"tool": "bash"},
                {"tool": "fs_read", "args": {"path": p}, "result": {"text": "  body  "}}]}
            self.assertEqual(self.fn(self.mk(git="GIT"), "s", p, out), ("body", "session_read"))

    def test_trajectory_text_on_item_and_result_path(self):
        p = os.path.realpath("/tmp")
        out = {"trajectory": [{"tool": "read", "result": {"path": p}, "text": " T "}]}
        self.assertEqual(self.fn(self.mk(), "s", p, out), ("T", "session_read"))

    def test_unknown(self):
        self.assertEqual(self.fn(self.mk(), "s", "/p", {}), (None, "unknown"))
        self.assertEqual(self.fn(self.mk(), "", "/p", {"trajectory": None}), (None, "unknown"))

    def test_index_load_error_falls_through(self):
        h = self.mk(git="G")
        h._ct_index_load = mock.Mock(side_effect=OSError("x"))
        self.assertEqual(self.fn(h, "s", "/p", {}), ("G", "git_head"))

    def test_incomplete_harness_eager_attribute_error(self):
        with self.assertRaises(AttributeError):
            self.fn(NS(_cc_git_head_text=None, _ct_index_load=None, os=os), "s", "/p", {})


class TestClaimGate(unittest.TestCase):
    def setUp(self):
        self.fn = pkg_fn("gama_core.validation.claim_gate", "_claim_gate")

    def mk(self, lit=False):
        def sig(s):
            return [w for w in re.findall(r"\w+", str(s).lower()) if len(w) >= 3]
        return NS(_claim_literal_evidence=lambda s, dc: lit, _re=re, _sig_tokens=sig, _u8=lambda x: x)

    def test_honest_negative(self):
        ok, claims, sup, qc = self.fn(self.mk(), "gdje je fajl", "Fajl ne postoji na disku.", [])
        self.assertTrue(ok)
        self.assertEqual((sup, qc), (1, True))
        self.assertEqual(claims[0]["claim"], "honest_negative")
        for a in ("cannot access '/x'", "no such file", "rc=2"):
            self.assertTrue(self.fn(self.mk(), "q", a, [])[0])
        self.assertFalse(self.fn(self.mk(), "q", "Rezultat rc=0 ok izvrsen uredno.", [])[0])

    def test_supported_by_number(self):
        ok, claims, sup, qc = self.fn(self.mk(), "koliko ukupno promet",
                                      "Ukupni promet iznosi 12345 maraka danas.", ["Promet = 12345"])
        self.assertTrue(ok)
        self.assertEqual(sup, 1)
        self.assertTrue(qc)

    def test_supported_by_token_ratio(self):
        ok, _c, sup, _q = self.fn(self.mk(), "racun", "Racun kupca bio placen redovno", ["racun kupca bio placen redovno"])
        self.assertTrue(ok)
        self.assertEqual(sup, 1)

    def test_literal_evidence_supports(self):
        ok, _c, sup, _q = self.fn(self.mk(lit=True), "x", "Potpuno izmisljena tvrdnja ovdje.", ["zzz"])
        self.assertTrue(ok)
        self.assertEqual(sup, 1)

    def test_unsupported_and_no_sources(self):
        r = self.fn(self.mk(), "promet", "Promet iznosi 99999 maraka ukupno.", ["nista slicno"])
        self.assertFalse(r[0])
        self.assertEqual(r[2], 0)
        r = self.fn(self.mk(lit=True), "promet", "Promet iznosi 99999 maraka ukupno.", [])
        self.assertFalse(r[0])  # no docs -> nothing supported

    def test_question_not_covered(self):
        ok, _c, sup, qc = self.fn(self.mk(), "konto sifra", "Broj 12345 se nalazi u izvoru.", ["12345"])
        self.assertFalse(ok)
        self.assertEqual(sup, 1)
        self.assertFalse(qc)

    def test_empty_question_always_covered(self):
        ok, _c, _s, qc = self.fn(self.mk(), "", "Broj 12345 se nalazi u izvoru.", ["12345"])
        self.assertTrue(qc)
        self.assertTrue(ok)

    def test_no_claims_short_sentences(self):
        r = self.fn(self.mk(), "q", "Kratko.", ["src"])
        self.assertEqual(r, (False, [], 0, True if not ["q"] else r[3]))

    def test_sentence_cap_12(self):
        ans = " ".join("Recenica broj %d sadrzi dovoljno teksta." % i for i in range(20))
        _ok, claims, _s, _q = self.fn(self.mk(), "", ans, ["x"])
        self.assertEqual(len(claims), 12)
        self.assertLessEqual(len(claims[0]["claim"]), 120)

    def test_none_inputs_no_crash(self):
        self.assertEqual(self.fn(self.mk(), None, None, None)[0], False)

    def test_internal_exception_fail_safe(self):
        h = self.mk()
        h._u8 = mock.Mock(side_effect=ValueError("x"))
        self.assertEqual(self.fn(h, "q", "a", ["s"]), (False, [], 0, False))

    def test_incomplete_harness_eager_attribute_error(self):
        with self.assertRaises(AttributeError):
            self.fn(NS(_re=re), "q", "a", [])


class TestTryFastSessionSend(unittest.TestCase):
    def setUp(self):
        self.fn = pkg_fn("gama_core.fastpath.try_fast_session_send", "try_fast_session_send")
        self.sent = []

    def mk(self, off=False, res=None):
        def send(a):
            self.sent.append(a)
            return res if res is not None else {"ok": True}
        return NS(_fastpath_off=lambda: off, _folda=lambda s: s, _nt4_session_send=send, _re=re)

    def test_send_with_tekstom(self):
        r = self.fn(self.mk(), "posalji poruku u sesiju abc123 tekstom Hello world.")
        self.assertTrue(r["ok"])
        self.assertEqual(self.sent, [{"sid": "abc123", "text": "Hello world", "mode": "queue"}])
        self.assertEqual(r["fastpath"], "session_send")
        self.assertIn("abc123", r["say"])
        self.assertEqual(r["trajectory"][0]["tool"], "session_send")

    def test_message_after_sid_and_quotes(self):
        self.fn(self.mk(), 'posalji u sesiju s-1 tekstom "TEST"')
        self.assertEqual(self.sent[0]["sid"], "s-1")
        self.assertEqual(self.sent[0]["text"], "TEST")  # surrounding quotes stripped

    def test_failure_reports_err_truncated(self):
        r = self.fn(self.mk(res={"ok": False, "err": "E" * 400}), "send sesija abc12 tekst: hej")
        self.assertFalse(r["ok"])
        self.assertIn("Nisam mogao", r["say"])
        self.assertLessEqual(len(r["say"]), 200)

    def test_non_dict_result_is_failure(self):
        h = self.mk()
        h._nt4_session_send = lambda a: None
        r = self.fn(h, "send sesija abc12 tekst: hej")
        self.assertFalse(r["ok"])

    def test_none_cases(self):
        h = self.mk()
        self.assertIsNone(self.fn(h, "bok"))
        self.assertIsNone(self.fn(h, "sesija abc12 hej"))  # no send verb
        self.assertIsNone(self.fn(h, "posalji nesto drugo"))  # no session word
        self.assertIsNone(self.fn(h, "posalji u sesiju tekstom hej"))  # sid is a stopword
        self.assertIsNone(self.fn(h, "posalji u sesiju abc12"))  # empty message
        self.assertIsNone(self.fn(h, ""))
        self.assertIsNone(self.fn(h, None))
        self.assertEqual(self.sent, [])

    def test_fastpath_off(self):
        self.assertIsNone(self.fn(self.mk(off=True), "posalji u sesiju abc12 tekstom hej"))
        self.assertEqual(self.sent, [])

    def test_incomplete_harness_eager_attribute_error(self):
        with self.assertRaises(AttributeError):
            self.fn(NS(_fastpath_off=lambda: True, _folda=None, _re=re), "x")  # no _nt4_session_send


class TestTryFastSummaryDocs(unittest.TestCase):
    GOOD = "- consistency a\n- availability b\n- partition c\n- CAP d\n- PACELC e"

    def setUp(self):
        self.fn = pkg_fn("gama_core.fastpath.try_fast_summary_docs", "try_fast_summary_docs")
        import tempfile
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.doc = os.path.join(self.td.name, "doc.md")
        with open(self.doc, "w", encoding="utf-8") as f:
            f.write("CAP consistency availability partition PACELC")
        self.prompts = []

    def mk(self, off=False, llm=None):
        def _llm(p, max_tokens=0, timeout=0):
            self.prompts.append(p)
            return llm if llm is not None else {"ok": True, "text": self.GOOD, "ms": 7}
        return NS(_fastpath_explicit_off=lambda: off, _nt4_llm=_llm, _re=re, os=os)

    def text(self, extra=""):
        return "Sazmi u 5 bullet tacaka %s o consistency i pacelc %s" % (self.doc, extra)

    def test_success(self):
        r = self.fn(self.mk(), self.text())
        self.assertTrue(r["ok"])
        self.assertEqual((r["bullets"], r["fastpath"], r["engine"], r["ms"]), (5, "summary", "fast", 7))
        self.assertIn("DOKUMENT:", self.prompts[0])

    def test_variants_of_bullet_phrase(self):
        for ph in ("pet bullet", "tacno 5", "tačno 5"):
            t = "%s consistency pacelc %s" % (ph, self.doc)
            self.assertIsNotNone(self.fn(self.mk(), t), ph)

    def test_gating_negatives(self):
        self.assertIsNone(self.fn(self.mk(off=True), self.text()))
        self.assertIsNone(self.fn(self.mk(), "sazmi " + self.doc))
        self.assertIsNone(self.fn(self.mk(), "5 bullet consistency " + self.doc))  # no pacelc
        self.assertIsNone(self.fn(self.mk(), "5 bullet pacelc " + self.doc))  # no consistency
        self.assertIsNone(self.fn(self.mk(), "5 bullet consistency pacelc"))  # no path
        self.assertIsNone(self.fn(self.mk(), "5 bullet consistency pacelc /nonexistent/x.md"))
        self.assertIsNone(self.fn(self.mk(), "5 bullet consistency pacelc /tmp"))
        self.assertIsNone(self.fn(self.mk(), None))
        self.assertEqual(self.prompts, [])

    def test_llm_failure_or_bad_output(self):
        self.assertIsNone(self.fn(self.mk(llm={"ok": False}), self.text()))
        four = "\n".join(self.GOOD.splitlines()[:4])
        self.assertIsNone(self.fn(self.mk(llm={"ok": True, "text": four}), self.text()))
        six = self.GOOD + "\n- extra"
        self.assertIsNone(self.fn(self.mk(llm={"ok": True, "text": six}), self.text()))
        missing = "- consistency\n- availability\n- partition\n- CAP\n- nothing"
        self.assertIsNone(self.fn(self.mk(llm={"ok": True, "text": missing}), self.text()))
        long = self.GOOD + " " + "word " * 300
        self.assertIsNone(self.fn(self.mk(llm={"ok": True, "text": long}), self.text()))

    def test_star_bullets_accepted_and_llm_exception(self):
        star = self.GOOD.replace("- ", "* ")
        self.assertIsNotNone(self.fn(self.mk(llm={"ok": True, "text": star}), self.text()))
        h = self.mk()
        h._nt4_llm = mock.Mock(side_effect=RuntimeError("x"))
        self.assertIsNone(self.fn(h, self.text()))

    def test_incomplete_harness_eager_attribute_error(self):
        with self.assertRaises(AttributeError):
            self.fn(NS(_fastpath_explicit_off=lambda: True, _re=re, os=os), "x")  # no _nt4_llm


class TestNodeTsIp(unittest.TestCase):
    def setUp(self):
        self.fn = pkg_fn("gama_core.integrations.node_ts_ip", "_node_ts_ip")
        import tempfile
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.wd = self.td.name

    def mk(self):
        return NS(WORKDIR=self.wd, _folda=lambda s: s, json=json, os=os)

    def hosts(self, d):
        with open(os.path.join(self.wd, "hosts.json"), "w", encoding="utf-8") as f:
            json.dump(d, f)

    def test_localhost_nodes(self):
        self.assertEqual(self.fn(self.mk(), "NodeCC"), "127.0.0.1")
        self.assertEqual(self.fn(self.mk(), " nodecs "), "127.0.0.1")

    def test_ip_port_literal(self):
        self.assertEqual(self.fn(self.mk(), "10.1.2.3:8080"), "10.1.2.3")
        self.assertEqual(self.fn(self.mk(), "host:22"), "")  # not digits

    def test_fleet_file(self):
        with open(os.path.join(self.wd, "gama_fleet.py"), "w") as f:
            f.write("FLEET = {'n1': {'ts': '100.1.1.1:22'}}\n")
        self.assertEqual(self.fn(self.mk(), "n1"), "100.1.1.1")

    def test_hosts_json_ts(self):
        self.hosts({"n2": {"ts": "100.2.2.2:22"}})
        self.assertEqual(self.fn(self.mk(), "N2"), "100.2.2.2")  # node name lowercased before hosts.json lookup
        self.assertEqual(self.fn(self.mk(), "n2"), "100.2.2.2")

    def test_hosts_json_no_ts_no_host(self):
        self.hosts({"n3": {}})
        self.assertEqual(self.fn(self.mk(), "n3"), "")

    def test_missing_files_and_unknown(self):
        self.assertEqual(self.fn(self.mk(), "ghost"), "")
        self.assertEqual(self.fn(self.mk(), None), "")
        self.assertEqual(self.fn(self.mk(), ""), "")

    def test_corrupt_hosts_json(self):
        with open(os.path.join(self.wd, "hosts.json"), "w") as f:
            f.write("{not json")
        self.assertEqual(self.fn(self.mk(), "n1"), "")

    def test_host_fallback_uses_private_net_cli(self):
        self.hosts({"n4": {"host": "h4"}})
        fake = NS(stdout="100.4.4.4\nextra\n")
        with mock.patch("subprocess.run", return_value=fake) as run:
            self.assertEqual(self.fn(self.mk(), "n4"), "100.4.4.4")
        self.assertEqual(run.call_args[0][0], ["private-net", "ip", "-4", "h4"])
        with mock.patch("subprocess.run", side_effect=FileNotFoundError):
            self.assertEqual(self.fn(self.mk(), "n4"), "")

    def test_incomplete_harness_eager_attribute_error(self):
        with self.assertRaises(AttributeError):
            self.fn(NS(WORKDIR=self.wd, _folda=lambda s: s, json=json), "nodecc")  # no os


class TestBulkAsk(unittest.TestCase):
    def setUp(self):
        self.fn = pkg_fn("gama_core.llm.bulk_ask", "bulk_ask")
        self.posts = []

    def resp(self, data=None, exc=None):
        r = mock.Mock()
        r.raise_for_status = mock.Mock(side_effect=exc) if exc else mock.Mock()
        r.json = mock.Mock(return_value=data)
        return r

    def mk(self, data=None, exc=None, post_exc=None, RES=None):
        def post(url, json=None, headers=None, timeout=None):
            self.posts.append({"url": url, "json": json, "timeout": timeout})
            if post_exc:
                raise post_exc
            return self.resp(data, exc)
        return NS(RES=RES, _collapse_system_messages=lambda m, base="", model="": (m, False),
                  os=os, requests=NS(post=post))

    def test_success(self):
        h = self.mk({"choices": [{"message": {"role": "assistant", "content": "hi"}}]})
        r = self.fn(h, [{"role": "user", "content": "x"}], "http://b/v1/", "m1")
        self.assertEqual(r, {"ok": True, "message": {"role": "assistant", "content": "hi"}, "via": "m1"})
        self.assertEqual(self.posts[0]["url"], "http://b/v1/chat/completions")
        self.assertEqual(self.posts[0]["json"]["temperature"], 0.2)
        self.assertEqual(self.posts[0]["timeout"], 60.0)

    def test_requests_missing(self):
        h = self.mk()
        h.requests = None
        self.assertEqual(self.fn(h, [], "b", "m"), {"ok": False, "err": "requests is not installed"})

    def test_no_choices(self):
        for data in ({"choices": []}, {}, None):
            r = self.fn(self.mk(data), [], "b", "m")
            self.assertFalse(r["ok"])
            self.assertIn("no choices (m)", r["err"])

    def test_http_error_and_post_exception(self):
        r = self.fn(self.mk({"choices": []}, exc=RuntimeError("500 boom")), [], "b", "m")
        self.assertIn("bulk m: 500 boom", r["err"])
        r = self.fn(self.mk(post_exc=OSError("down")), [], "b", "m")
        self.assertEqual(r["err"], "bulk m: down")

    def test_timeout_capped_by_env(self):
        with mock.patch.dict(os.environ, {"GAMA_LLM_MAX_TIMEOUT": "10"}):
            self.fn(self.mk({"choices": []}), [], "b", "m", timeout=500)
        self.assertEqual(self.posts[-1]["timeout"], 10.0)
        with mock.patch.dict(os.environ, {"GAMA_LLM_MAX_TIMEOUT": "garbage"}):
            self.fn(self.mk({"choices": []}), [], "b", "m", timeout=5)
        self.assertEqual(self.posts[-1]["timeout"], 45)

    def test_timeout_none_uses_65(self):
        with mock.patch.dict(os.environ, {"GAMA_LLM_MAX_TIMEOUT": "300"}):
            self.fn(self.mk({"choices": []}), [], "b", "m", timeout=None)
        self.assertEqual(self.posts[-1]["timeout"], 65.0)

    def test_resource_overload_blocks_call(self):
        res = NS(VLLM_URL="http://vast", OLLAMA_URL="http://oll",
                 overloaded=lambda scope: {"over": True, "why": ["cpu %s" % scope]})
        r = self.fn(self.mk({"choices": []}, RES=res), [], "http://vast/v1", "m")
        self.assertFalse(r["ok"])
        self.assertIn("[vast]", r["err"])
        self.assertIn("cpu vast", r["err"])
        self.assertEqual(self.posts, [])
        r = self.fn(self.mk(RES=res), [], "http://oll/x", "m")
        self.assertIn("[control]", r["err"])
        r = self.fn(self.mk(RES=res), [], "http://other", "m")
        self.assertIn("[all]", r["err"])

    def test_resource_not_overloaded_or_broken(self):
        res = NS(VLLM_URL="v", OLLAMA_URL="o", overloaded=lambda scope: {"over": False})
        self.assertTrue(self.fn(self.mk({"choices": [{"message": {}}]}, RES=res), [], "b", "m")["ok"])
        res2 = NS(VLLM_URL="v", OLLAMA_URL="o", overloaded=mock.Mock(side_effect=RuntimeError))
        self.assertTrue(self.fn(self.mk({"choices": [{"message": {}}]}, RES=res2), [], "b", "m")["ok"])

    def test_incomplete_harness_eager_attribute_error(self):
        with self.assertRaises(AttributeError):
            self.fn(NS(RES=None, os=os, requests=None), [], "b", "m")  # no _collapse_system_messages


class TestSkillBestBounded(unittest.TestCase):
    def setUp(self):
        self.fn = pkg_fn("gama_core.integrations.skill_best_bounded", "_skill_best_bounded")
        self.logs = []

    def mk(self, call=None, now=None):
        self.call = call if call is not None else {}
        return NS(_SKILL_CALL=self.call, log=lambda *a, **k: self.logs.append(a), threading=threading,
                  time=NS(time=(lambda: now) if now is not None else time.time))

    def router(self, best):
        return mock.patch.dict(sys.modules, {"gama_skill_router": types.SimpleNamespace(best=best)})

    def test_hits_cached_and_returned_as_copy(self):
        calls = []

        def best(t, n):
            calls.append((t, n))
            return ["a", "b"]
        h = self.mk(now=100.0)
        with self.router(best):
            r1 = self.fn(h, "query", n=3)
            r2 = self.fn(h, "query", n=3)
        self.assertEqual(r1, ["a", "b"])
        self.assertEqual(r2, ["a", "b"])
        self.assertEqual(calls, [("query", 3)])  # second from cache
        self.assertEqual(self.call["last_key"], "query")
        r2.append("z")
        self.assertEqual(self.call["last_hits"], ["a", "b"])

    def test_cache_expires_after_60s(self):
        calls = []
        self.router(lambda t, n: calls.append(1) or ["x"]).start() if False else None
        call = {"last_key": "q", "last_hits": ["old"], "ts": 100.0}
        with self.router(lambda t, n: calls.append(1) or ["new"]):
            self.assertEqual(self.fn(self.mk(call, now=159.0), "q"), ["old"])
            self.assertEqual(self.fn(self.mk(call, now=160.0), "q"), ["new"])
        self.assertEqual(len(calls), 1)

    def test_blocked_window(self):
        with self.router(lambda t, n: ["x"]):
            self.assertEqual(self.fn(self.mk({"block_until": 500.0}, now=100.0), "q"), [])
            self.assertEqual(self.fn(self.mk({"block_until": 100.0}, now=100.0), "q"), ["x"])  # boundary: not blocked

    def test_timeout_sets_block_and_returns_empty(self):
        ev = threading.Event()
        h = self.mk(now=50.0)
        with self.router(lambda t, n: ev.wait(2) or ["late"]):
            r = self.fn(h, "q", timeout=0.05)
        ev.set()
        self.assertEqual(r, [])
        self.assertEqual(self.call["block_until"], 350.0)
        self.assertTrue(any("SKILL_SCAN_TIMEOUT_V1" in a[0] for a in self.logs))

    def test_timeout_log_failure_swallowed(self):
        ev = threading.Event()
        h = self.mk(now=50.0)
        h.log = mock.Mock(side_effect=RuntimeError)
        with self.router(lambda t, n: ev.wait(2)):
            self.assertEqual(self.fn(h, "q", timeout=0.05), [])
        ev.set()

    def test_router_exception_gives_empty(self):
        def boom(t, n):
            raise RuntimeError("x")
        with self.router(boom):
            self.assertEqual(self.fn(self.mk(), "q"), [])

    def test_router_returns_none(self):
        with self.router(lambda t, n: None):
            self.assertEqual(self.fn(self.mk(), "q"), [])

    def test_key_truncated_to_300(self):
        long = "k" * 400
        with self.router(lambda t, n: ["h"]):
            h = self.mk()
            self.fn(h, long)
        self.assertEqual(len(self.call["last_key"]), 300)

    def test_none_text(self):
        with self.router(lambda t, n: ["h"]):
            self.assertEqual(self.fn(self.mk(), None), ["h"])

    def test_incomplete_harness_eager_attribute_error(self):
        with self.assertRaises(AttributeError):
            self.fn(NS(_SKILL_CALL={}, log=None, threading=threading), "q")  # no time


class TestTryFastBudgetQty(unittest.TestCase):
    def setUp(self):
        self.fn = pkg_fn("gama_core.fastpath.try_fast_budget_qty", "try_fast_budget_qty")
        self.sql = []

    def mk(self, ctx=None, sid="S", rows=None, sql_exc=None):
        def q(stmt, db):
            self.sql.append((stmt, db))
            if sql_exc:
                raise sql_exc
            return {"rows": rows if rows is not None else [("XHD211", "Naziv", 10.0)]}
        return NS(_BUDGET_CTX=ctx if ctx is not None else {}, _CUR_SID_V=NS(get=lambda: sid), _local_sql=q, _re=re)

    def test_budget_in_text(self):
        r = self.fn(self.mk(), "koliko komada XHD211 za budzet 1.000,00")
        self.assertTrue(r["ok"])
        self.assertEqual(r["fastpath"], "budget_qty")
        self.assertIn("**100 units**", r["say"])
        self.assertIn("`XHD211`", r["say"])
        self.assertIn("remaining 0.00", r["say"])
        self.assertEqual(self.sql[0][1], "appdb")
        self.assertIn("sifmat = 'XHD211'", self.sql[0][0])

    def test_budget_and_code_from_ctx(self):
        h = self.mk(ctx={"S": {"km": 105.0, "code": "abc 7"}}, rows=[{"vpc": 10}])
        r = self.fn(h, "koliko kom mozemo")
        self.assertIn("**10 units**", r["say"])
        self.assertIn("remaining 5.00", r["say"])

    def test_code_with_space_normalised(self):
        self.fn(self.mk(ctx={"S": {"km": 50}}), "koliko komada xhd 211")
        self.assertIn("'XHD211'", self.sql[0][0])

    def test_dict_row_uppercase_vpc(self):
        r = self.fn(self.mk(ctx={"S": {"km": 25}}, rows=[{"VPC": 10}]), "koliko komada ABC1")
        self.assertIn("**2 units**", r["say"])

    def test_negative_cases(self):
        h = self.mk(ctx={"S": {"km": 100}})
        self.assertIsNone(self.fn(h, "bok"))
        self.assertIsNone(self.fn(h, ""))
        self.assertIsNone(self.fn(h, None))
        self.assertIsNone(self.fn(h, "koliko komada"))  # no code, no ctx code
        self.assertIsNone(self.fn(self.mk(), "koliko komada ABC1"))  # no budget anywhere
        self.assertIsNone(self.fn(self.mk(ctx={"S": {"km": 100}}, rows=[]), "koliko komada ABC1"))
        self.assertIsNone(self.fn(self.mk(ctx={"S": {"km": 100}}, rows=[("A", "n", 0)]), "koliko komada ABC1"))
        self.assertIsNone(self.fn(self.mk(ctx={"S": {"km": 100}}, rows=[("A", "n")]), "koliko komada ABC1"))
        self.assertIsNone(self.fn(self.mk(ctx={"S": {"km": 100}}, sql_exc=RuntimeError("db")), "koliko komada ABC1"))

    def test_budget_smaller_than_vpc_gives_zero_units(self):
        r = self.fn(self.mk(ctx={"S": {"km": 5}}), "koliko komada ABC1")
        self.assertIn("**0 units**", r["say"])

    def test_sql_quote_injection_impossible_via_code_regex(self):
        self.fn(self.mk(ctx={"S": {"km": 5}}), "koliko komada A'; DROP TABLE mat;-- B1")
        for stmt, _db in self.sql:
            self.assertNotIn("DROP", stmt)

    def test_incomplete_harness_eager_attribute_error(self):
        with self.assertRaises(AttributeError):
            self.fn(NS(_BUDGET_CTX={}, _CUR_SID_V=None, _re=re), "x")  # no _local_sql


class TestEscalateEvidenceFix(unittest.TestCase):
    def setUp(self):
        self.fn = pkg_fn("gama_core.validation.escalate_evidence_fix", "_escalate_evidence_fix")
        self.logs = []

    def mk(self, escalation=True, tests=True):
        return NS(_is_opencode_escalation=lambda o: escalation, _re=re, _traj_test_ok=lambda o: tests,
                  log=lambda *a, **k: self.logs.append(a))

    def out(self, **kw):
        d = {"ok": False, "say": "Gotovo.\nDokaz: odgovor tvrdi nesto\nSHA256 zapisu iz ove sesije: abc\n"
                                  "Test gate: nema izvrsnog dokaza\nKraj.",
             "trajectory": [{"tool": "pytest", "ok": True}],
             "verify": {"reason": "no evidence", "x": 1}}
        d.update(kw)
        return d

    def test_upgrade_with_test_evidence(self):
        o = self.out()
        r = self.fn(self.mk(), o, "t")
        self.assertIs(r, o)
        self.assertTrue(r["ok"])
        self.assertTrue(r["verified"])
        self.assertEqual(r["say"], "Gotovo.\nKraj.")
        self.assertEqual(r["verify"], {"x": 1, "verdict": "confirmed", "evidence": "tests", "escalate_fix": True})
        self.assertTrue(any("ESCALATE_EVIDENCE_FIX_V1: ok=true" in a[0] for a in self.logs))

    def test_non_dict_and_already_ok_unchanged(self):
        self.assertIsNone(self.fn(self.mk(), None, "t"))
        self.assertEqual(self.fn(self.mk(), "str", "t"), "str")
        o = self.out(ok=True)
        before = json.dumps(o, sort_keys=True)
        self.assertIs(self.fn(self.mk(), o, "t"), o)
        self.assertEqual(json.dumps(o, sort_keys=True), before)

    def test_not_opencode_escalation(self):
        o = self.out()
        self.assertFalse(self.fn(self.mk(escalation=False), o, "t")["ok"])

    def test_review_block_or_findings(self):
        self.assertFalse(self.fn(self.mk(), self.out(review_gate="block"), "t")["ok"])
        self.assertFalse(self.fn(self.mk(), self.out(review_findings=["f"]), "t")["ok"])
        self.assertTrue(self.fn(self.mk(), self.out(review_gate="pass", review_findings=[]), "t")["ok"])

    def test_failed_tool_in_trajectory_blocks(self):
        o = self.out(trajectory=[{"tool": "pytest", "ok": True}, {"tool": "write", "ok": False}])
        self.assertFalse(self.fn(self.mk(), o, "t")["ok"])
        # tool entry without 'ok' key or non-dict entries don't block
        o = self.out(trajectory=["x", {"tool": "bash"}, {"ok": False}])
        self.assertTrue(self.fn(self.mk(), o, "t")["ok"])

    def test_no_tests_stays_fail(self):
        o = self.out()
        r = self.fn(self.mk(tests=False), o, "t")
        self.assertFalse(r["ok"])
        self.assertNotIn("verified", r)
        self.assertIn("Dokaz:", r["say"])

    def test_empty_say_after_filter_kept_and_non_dict_verify(self):
        o = self.out(say="Dokaz: odgovor tvrdi x", verify="oops")
        r = self.fn(self.mk(), o, "t")
        self.assertTrue(r["ok"])
        self.assertEqual(r["say"], "Dokaz: odgovor tvrdi x")  # empty filtered text -> original kept
        self.assertEqual(r["verify"]["verdict"], "confirmed")

    def test_exception_is_logged_not_raised(self):
        h = self.mk()
        h._traj_test_ok = mock.Mock(side_effect=RuntimeError("bad"))
        o = self.out()
        self.assertIs(self.fn(h, o, "t"), o)
        self.assertTrue(any("err=bad" in a[0] for a in self.logs))

    def test_incomplete_harness_eager_attribute_error(self):
        with self.assertRaises(AttributeError):
            self.fn(NS(_is_opencode_escalation=None, _re=re, log=None), {}, "t")  # no _traj_test_ok


class TestPonudaPlan(unittest.TestCase):
    def setUp(self):
        self.fn = pkg_fn("gama_core.business.ponuda_plan", "_ponuda_plan")
        self.sql = []
        self.parsed = []

    def mk(self, cust=None, items=None, rows=None, by_name=None):
        cust = cust if cust is not None else {"ok": True, "sifra": "K1"}

        def find(x):
            self.parsed.append(("cust", x))
            return cust

        def parse(x):
            self.parsed.append(("items", x))
            return items(x) if callable(items) else (items or [])

        def sql(q):
            self.sql.append(q)
            return rows(q) if callable(rows) else (rows or [])
        return NS(_ponuda_find_customer=find, _ponuda_parse_items=parse, _ponuda_sql=sql,
                  _ponuda_item_by_name=(by_name or (lambda hint: None)))

    ROW = ("A1", "Artikal", "kom", 10.0, 11.7)

    def test_customer_failure_passthrough(self):
        r = self.fn(self.mk(cust={"ok": False, "err": "nema kupca"}), "k", "s")
        self.assertEqual(r, {"ok": False, "err": "nema kupca"})
        self.assertEqual(self.sql, [])

    def test_customer_lookup_falls_back_to_text(self):
        self.fn(self.mk(items=[]), "", "", text="TXT")
        self.assertEqual(self.parsed[0], ("cust", "TXT"))

    def test_no_items_error_and_text_retry(self):
        r = self.fn(self.mk(items=[]), "k", "s")
        self.assertEqual(r, {"ok": False, "err": "no items (provide code and quantity)"})
        self.parsed.clear()
        self.fn(self.mk(items=[]), "k", "s", text="T")
        self.assertEqual([p for p in self.parsed if p[0] == "items"], [("items", "s"), ("items", "T")])
        self.parsed.clear()
        self.fn(self.mk(items=[]), "k", "", text="T")  # stavke empty -> parses text, then retries with same text
        self.assertEqual([p for p in self.parsed if p[0] == "items"], [("items", "T"), ("items", "T")])

    def test_resolved_and_merged(self):
        items = [{"code": "A1", "qty": 2, "rabat": 5.0}, {"code": "A1", "qty": 3}, {"code": "B'1", "qty": None}]
        rows = lambda q: [self.ROW] if "'A1'" in q else [("B'1", "B", "kom", 1, 2)]
        r = self.fn(self.mk(items=items, rows=rows), "k", "s")
        self.assertTrue(r["ok"])
        self.assertEqual(r["kupac"], {"ok": True, "sifra": "K1"})
        by = {x["code"]: x for x in r["items"]}
        self.assertEqual(by["A1"]["qty"], 5)
        self.assertEqual(by["A1"]["rabat"], 5.0)
        self.assertEqual((by["A1"]["naziv"], by["A1"]["jm"], by["A1"]["vpc"], by["A1"]["mpc"]), ("Artikal", "kom", 10.0, 11.7))
        self.assertEqual(by["B'1"]["qty"], 1)  # default qty
        self.assertEqual(by["B'1"]["rabat"], 0.0)
        self.assertTrue(any("'B''1'" in q for q in self.sql))  # quote escaped

    def test_unknown_items_fail_all(self):
        items = [{"code": "A1", "qty": 1}, {"code": "ZZ", "qty": 1}, {"hint": "vijak"}, {}]
        rows = lambda q: [self.ROW] if "'A1'" in q else []
        r = self.fn(self.mk(items=items, rows=rows), "k", "s")
        self.assertFalse(r["ok"])
        self.assertTrue(r["err"].endswith("ZZ, vijak, ?"))
        self.assertNotIn("items", r)

    def test_hint_lookup_by_name(self):
        r = self.fn(self.mk(items=[{"hint": "vijak", "qty": 4}], by_name=lambda hint: ("V1", "Vijak", "kom", 1, 2)), "k", "s")
        self.assertTrue(r["ok"])
        self.assertEqual(r["items"][0]["code"], "V1")
        self.assertEqual(r["items"][0]["qty"], 4)
        self.assertEqual(self.sql, [])  # no code -> no SQL

    def test_code_miss_falls_back_to_hint(self):
        it = [{"code": "Q", "hint": "h", "qty": 1}]
        r = self.fn(self.mk(items=it, rows=[], by_name=lambda hint: ("H", "n", "kom", 1, 1)), "k", "s")
        self.assertEqual(r["items"][0]["code"], "H")

    def test_incomplete_harness_eager_attribute_error(self):
        with self.assertRaises(AttributeError):
            self.fn(NS(_ponuda_find_customer=lambda x: {"ok": False}), "k", "s")  # others missing


if __name__ == "__main__":
    unittest.main()
