"""Batch 119 (group A): wrappers in gama_harness.py + extracted gama_core package functions.

Only temp dirs / fakes are used: no network, DB, mail or destructive operations.
"""
import importlib
import inspect
import json
import os
import re
import shutil
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace as NS
from unittest import mock

SPECS = [
    ("_subagent_repo", "gama_core.sessions.subagent_repo", "_subagent_repo_core"),
    ("stream_final", "gama_core.runtime.stream_final", "stream_final_core"),
    ("_drop_summary_msgs", "gama_core.llm.drop_summary_msgs", "_drop_summary_msgs_core"),
    ("_drawing_read", "gama_core.media.drawing_read", "_drawing_read_core"),
    ("_apply_db_evidence", "gama_core.business.apply_db_evidence", "_apply_db_evidence_core"),
    ("tool_mail_draft", "gama_core.tools.tool_mail_draft", "tool_mail_draft_core"),
    ("_swarm_evidence", "gama_core.agent.swarm_evidence", "_swarm_evidence_core"),
    ("try_fast_gui", "gama_core.fastpath.try_fast_gui", "try_fast_gui_core"),
    ("_strip_dsml", "gama_core.text.strip_dsml", "_strip_dsml_core"),
    ("_iter_json_objs", "gama_core.text.iter_json_objs", "_iter_json_objs_core"),
    ("_word_range_fix", "gama_core.text.word_range_fix", "_word_range_fix_core"),
    ("_known_tool_names", "gama_core.tools.known_tool_names", "_known_tool_names_core"),
    ("_sc_p1_screenshot", "gama_core.media.sc_p1_screenshot", "_sc_p1_screenshot_core"),
    ("_push_vapid_keys", "gama_core.integrations.push_vapid_keys", "_push_vapid_keys_core"),
    ("_reason_from_payload", "gama_core.llm.reason_from_payload", "_reason_from_payload_core"),
]
EMPTY = inspect.Parameter.empty
_H = None


def harness_mod():
    global _H
    if _H is None:
        _H = importlib.import_module("gama_harness")
    return _H


def pkg_fn(modname, fname):
    return getattr(importlib.import_module(modname), fname)


def F(name):
    for n, m, _ in SPECS:
        if n == name:
            return pkg_fn(m, n)
    raise KeyError(name)


def _sig(fn):
    return [(p.name, p.default) for p in inspect.signature(fn).parameters.values()]


def _gated(hm, name):
    if not name.startswith("try_fast_"):
        return False
    return getattr(getattr(hm, name), "__name__", "") in ("<lambda>", "_pub_none")


class TestWrappers(unittest.TestCase):
    def test_core_alias_is_package_function(self):
        hm = harness_mod()
        for name, mod, alias in SPECS:
            with self.subTest(name=name):
                self.assertIs(getattr(hm, alias), pkg_fn(mod, name))

    def test_package_first_param_harness(self):
        for name, mod, _ in SPECS:
            with self.subTest(name=name):
                self.assertEqual(_sig(pkg_fn(mod, name))[0], ("harness", EMPTY))

    def test_wrapper_signature_minus_harness(self):
        hm = harness_mod()
        for name, mod, _ in SPECS:
            with self.subTest(name=name):
                if _gated(hm, name):
                    self.skipTest("gated by fastpath gate")
                self.assertEqual(_sig(getattr(hm, name)), _sig(pkg_fn(mod, name))[1:])

    def test_known_defaults(self):
        self.assertEqual(_sig(F("_subagent_repo")), [("harness", EMPTY), ("repo_hint", None)])
        self.assertEqual(_sig(F("stream_final")),
                         [("harness", EMPTY), ("say", EMPTY), ("engine", ""), ("fastpath", "")])
        self.assertEqual(_sig(F("_sc_p1_screenshot")), [("harness", EMPTY), ("t", EMPTY), ("raw", None)])
        self.assertEqual(_sig(F("_word_range_fix")), [("harness", EMPTY), ("text", EMPTY), ("say", EMPTY)])
        self.assertEqual(_sig(F("_swarm_evidence")), [("harness", EMPTY), ("workers", EMPTY), ("results", EMPTY)])
        self.assertEqual(_sig(F("_known_tool_names")), [("harness", EMPTY)])
        self.assertEqual(_sig(F("_push_vapid_keys")), [("harness", EMPTY)])

    def test_wrappers_forward_harness_and_args(self):
        hm = harness_mod()
        calls = {
            "_subagent_repo": (((), {}), (), {"repo_hint": None}),
            "stream_final": ((("say",), {}), ("say",), {"engine": "", "fastpath": ""}),
            "_drop_summary_msgs": ((([1],), {}), ([1],), {}),
            "_drawing_read": ((("/p",), {}), ("/p",), {}),
            "_apply_db_evidence": ((({"a": 1},), {}), ({"a": 1},), {}),
            "tool_mail_draft": ((({"x": 1},), {}), ({"x": 1},), {}),
            "_swarm_evidence": ((([], {}), {}), ([], {}), {}),
            "try_fast_gui": ((("t",), {}), ("t",), {}),
            "_strip_dsml": ((("s",), {}), ("s",), {}),
            "_iter_json_objs": ((("s",), {}), ("s",), {}),
            "_word_range_fix": ((("t", "s"), {}), ("t", "s"), {}),
            "_known_tool_names": (((), {}), (), {}),
            "_sc_p1_screenshot": ((("t",), {}), ("t",), {"raw": None}),
            "_push_vapid_keys": (((), {}), (), {}),
            "_reason_from_payload": ((({},), {}), ({},), {}),
        }
        for name, mod, alias in SPECS:
            with self.subTest(name=name):
                if _gated(hm, name):
                    self.skipTest("gated by fastpath gate")
                (a, kw), ea, ekw = calls[name]
                with mock.patch.object(hm, alias, return_value="SENT") as m:
                    r = getattr(hm, name)(*a, **kw)
                self.assertEqual(r, "SENT")
                args, kwargs = m.call_args
                self.assertIs(args[0], hm)
                self.assertEqual(tuple(args[1:]), ea)
                self.assertEqual(kwargs, ekw)


class TestSubagentRepo(unittest.TestCase):
    def _h(self, run, cwd=None, default=None):
        def _raise():
            raise RuntimeError("x")
        return NS(_cwd_effective=cwd or _raise, _git_default_repo=default or _raise, _nt_run=run, os=os)

    def test_hint_used(self):
        d = tempfile.mkdtemp()
        try:
            seen = []

            def run(cmd, cwd, t):
                seen.append((cmd, cwd, t))
                return {"ok": True, "out": "noise\n" + d + "\n"}
            r = F("_subagent_repo")(self._h(run), repo_hint=d)
            self.assertEqual(r, d)
            self.assertEqual(seen[0][0], ["git", "-C", os.path.abspath(d), "rev-parse", "--show-toplevel"])
            self.assertEqual(seen[0][2], 10)
        finally:
            shutil.rmtree(d)

    def test_none_when_nothing(self):
        run = lambda *a: {"ok": False}
        self.assertIsNone(F("_subagent_repo")(self._h(run)))

    def test_skips_missing_dir_and_falls_back(self):
        d = tempfile.mkdtemp()
        try:
            run = lambda cmd, cwd, t: {"ok": True, "out": d}
            h = self._h(run, cwd=lambda: "/nonexistent/zzz", default=lambda: d)
            self.assertEqual(F("_subagent_repo")(h, "/nonexistent/yyy"), d)
        finally:
            shutil.rmtree(d)

    def test_toplevel_not_dir_and_empty_out(self):
        d = tempfile.mkdtemp()
        try:
            h = self._h(lambda *a: {"ok": True, "out": "/nonexistent/top"}, cwd=lambda: d)
            self.assertIsNone(F("_subagent_repo")(h))
            h = self._h(lambda *a: {"ok": True, "out": ""}, cwd=lambda: d)
            self.assertIsNone(F("_subagent_repo")(h))
        finally:
            shutil.rmtree(d)

    def test_blank_candidates_ignored(self):
        h = self._h(lambda *a: self.fail("should not run"), cwd=lambda: "  ", default=lambda: None)
        self.assertIsNone(F("_subagent_repo")(h, ""))

    def test_bad_harness_attribute_error(self):
        with self.assertRaises(AttributeError):
            F("_subagent_repo")(NS())


class TestStreamFinal(unittest.TestCase):
    def _h(self, **kw):
        ev, ph, stops = [], [], []
        d = dict(_STREAMED_FLAG=NS(on=False), _cur_sid_any=lambda: "s1",
                 _emit_stop_event=lambda s: stops.append(s), _stop_flagged=lambda s: False,
                 _streamed_sid_get=lambda s: False, _ui_phase=lambda p: ph.append(p),
                 emit_event=lambda e: ev.append(e))
        d.update(kw)
        h = NS(**d)
        h.ev, h.ph, h.stops = ev, ph, stops
        return h

    def test_chunks_1024(self):
        h = self._h()
        F("stream_final")(h, "a" * 2500)
        self.assertEqual([len(e["text"]) for e in h.ev], [1024, 1024, 452])
        self.assertTrue(all(e["type"] == "gama_text" for e in h.ev))
        self.assertEqual(h.ph, ["answering", "done"])

    def test_short_no_events(self):
        h = self._h()
        F("stream_final")(h, "a" * 29)
        self.assertEqual(h.ev, [])
        self.assertEqual(h.ph, ["answering"])
        F("stream_final")(h, None)
        self.assertEqual(h.ev, [])

    def test_boundary_30(self):
        h = self._h()
        F("stream_final")(h, "a" * 30)
        self.assertEqual(len(h.ev), 1)

    def test_skip_engines(self):
        for eng, fp in (("chat", ""), ("fast-chat", ""), ("cheap", ""), ("", "cheap")):
            h = self._h()
            F("stream_final")(h, "a" * 50, engine=eng, fastpath=fp)
            self.assertEqual(h.ev, [], (eng, fp))
        h = self._h()
        F("stream_final")(h, "a" * 50, engine="other", fastpath="x")
        self.assertEqual(len(h.ev), 1)

    def test_already_streamed(self):
        h = self._h(_STREAMED_FLAG=NS(on=True))
        F("stream_final")(h, "a" * 50)
        self.assertEqual(h.ev, [])
        h = self._h(_streamed_sid_get=lambda s: True)
        F("stream_final")(h, "a" * 50)
        self.assertEqual(h.ev, [])

    def test_stop_flag(self):
        h = self._h(_stop_flagged=lambda s: True)
        F("stream_final")(h, "a" * 50)
        self.assertEqual(h.ev, [])
        self.assertEqual(h.stops, ["s1"])
        self.assertEqual(h.ph, ["answering", "done"])

    def test_exceptions_swallowed(self):
        def boom(e):
            raise RuntimeError("b")
        h = self._h(emit_event=boom)
        F("stream_final")(h, "a" * 50)  # no raise

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F("stream_final")(NS(), "x" * 50)


class TestDropSummary(unittest.TestCase):
    H = NS(_re=re)

    def test_drops_and_mutates_in_place(self):
        msgs = [
            {"role": "user", "content": "hi"},
            {"role": "assistant", "content": "Nisam završio, reci nastavi"},
            {"role": "system", "content": "Ne pozivaj nove alate"},
            {"role": "assistant", "content": "ok", "tool_calls": [{"id": 1}]},
            "raw",
        ]
        orig = msgs
        n = F("_drop_summary_msgs")(self.H, msgs)
        self.assertEqual(n, 2)
        self.assertIs(msgs, orig)
        self.assertEqual(len(msgs), 3)
        self.assertEqual(msgs[0]["content"], "hi")
        self.assertEqual(msgs[-1], "raw")

    def test_keeps_long_and_tool_calls(self):
        msgs = [{"role": "assistant", "content": "nastavi " + "x" * 700},
                {"role": "assistant", "content": "nastavi", "tool_calls": [1]},
                {"role": "user", "content": "nastavi"},
                {"role": "system", "content": "summary " + "x" * 500}]
        self.assertEqual(F("_drop_summary_msgs")(self.H, msgs), 0)
        self.assertEqual(len(msgs), 4)

    def test_empty_and_error(self):
        self.assertEqual(F("_drop_summary_msgs")(self.H, []), 0)
        self.assertEqual(F("_drop_summary_msgs")(self.H, None), 0)

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F("_drop_summary_msgs")(NS(), [])


class TestDrawingRead(unittest.TestCase):
    def test_missing_file(self):
        r = F("_drawing_read")(NS(), "/nonexistent/zz.png")
        self.assertTrue(r["ok"])
        self.assertEqual(r["path"], "/nonexistent/zz.png")
        self.assertIn("image_err", r)

    def test_image_stats_and_ocr_fake(self):
        try:
            from PIL import Image
        except Exception:
            self.skipTest("PIL missing")
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "a.png")
            Image.new("L", (4, 2), 0).save(p)
            fake = NS(stdout="TEXT", stderr="err", returncode=1)
            with mock.patch("subprocess.run", return_value=fake) as m:
                r = F("_drawing_read")(NS(), p)
            self.assertEqual(r["size"], [4, 2])
            self.assertEqual(r["mode"], "L")
            self.assertEqual(r["mean_luma"], 0.0)
            self.assertEqual(r["dark_pct"], 100.0)
            self.assertEqual(r["ocr"], "TEXT")
            self.assertEqual(r["ocr_err"], "err")
            self.assertEqual(m.call_args[0][0], ["tesseract", p, "stdout"])
        finally:
            shutil.rmtree(d)

    def test_ocr_missing_and_truncation(self):
        with mock.patch("subprocess.run", side_effect=FileNotFoundError("no tesseract")):
            r = F("_drawing_read")(NS(), "/nonexistent/q.png")
        self.assertIn("no tesseract", r["ocr_err"])
        fake = NS(stdout="x" * 20000, stderr="", returncode=0)
        with mock.patch("subprocess.run", return_value=fake):
            r = F("_drawing_read")(NS(), "/nonexistent/q.png")
        self.assertEqual(len(r["ocr"]), 12000)
        self.assertNotIn("ocr_err", r)


class TestApplyDbEvidence(unittest.TestCase):
    H = NS()
    SQL = [{"type": "sql"}]

    def test_non_dict_passthrough(self):
        self.assertEqual(F("_apply_db_evidence")(self.H, "x"), "x")
        self.assertIsNone(F("_apply_db_evidence")(self.H, None))

    def test_no_sql_evidence(self):
        o = {"evidence_sources": [{"type": "web"}, "s"], "engine": "db"}
        self.assertEqual(F("_apply_db_evidence")(self.H, o),
                         {"evidence_sources": [{"type": "web"}, "s"], "engine": "db"})

    def test_engine_db_verified(self):
        o = F("_apply_db_evidence")(self.H, {"evidence_sources": self.SQL, "engine": "DB"})
        self.assertTrue(o["verified"])
        self.assertEqual(o["verified_by"], "db")
        self.assertEqual(o["verify"], {"verdict": "confirmed", "verified_by": "db"})

    def test_fastpath_and_keeps_verify(self):
        o = F("_apply_db_evidence")(self.H, {"evidence_sources": self.SQL, "fastpath": "Stock",
                                             "verify": {"x": 1}})
        self.assertEqual(o["verify"]["x"], 1)
        self.assertEqual(o["verify"]["verdict"], "confirmed")

    def test_ok_false(self):
        o = F("_apply_db_evidence")(self.H, {"evidence_sources": self.SQL, "engine": "db", "ok": False})
        self.assertFalse(o["verified"])
        self.assertNotIn("verified_by", o)

    def test_other_engine_unchanged(self):
        o = F("_apply_db_evidence")(self.H, {"evidence_sources": self.SQL, "engine": "llm", "fastpath": "zzz"})
        self.assertNotIn("verified", o)


class TestMailDraft(unittest.TestCase):
    def _h(self, **kw):
        logs, seen = [], {}

        def write(c, r, b, s, t):
            seen["w"] = (c, r, b, s, t)
            return ("/o/d.md", "/o/d.eml", "SUBJ")
        d = dict(_cur_sid_now=lambda: "sid0", _mail_draft_kupac=lambda t: {"naziv": "ACME", "q": t},
                 _mail_draft_polish=lambda b: "P:" + b, _mail_draft_template=lambda c, r: "TPL",
                 _mail_draft_write_files=write, _ponuda_last_get=lambda s: {"kupac": {"naziv": "LAST"}},
                 _u8=lambda x: x, log=lambda m: logs.append(m))
        d.update(kw)
        h = NS(**d)
        h.logs, h.seen = logs, seen
        return h

    def test_success_with_body(self):
        h = self._h()
        r = F("tool_mail_draft")(h, {"kupac": "acme", "body": " hello ", "to": "a@b.c", "subject": "S"})
        self.assertTrue(r["ok"])
        self.assertFalse(r["sent"])
        self.assertTrue(r["no_send"])
        self.assertEqual(r["body"], "hello")
        self.assertEqual(r["kupac"], "ACME")
        self.assertEqual(r["file"], "/o/d.eml")
        self.assertEqual(r["files"], ["/o/d.eml", "/o/d.md"])
        self.assertEqual(h.seen["w"][3:], ("S", "a@b.c"))
        self.assertEqual(r["trajectory"][0]["args"], {"kupac": "acme", "sid": "sid0"})

    def test_body_from_template_and_last_offer(self):
        h = self._h()
        r = F("tool_mail_draft")(h, {"sid": "zz"})
        self.assertEqual(r["body"], "P:TPL")
        self.assertEqual(r["kupac"], "LAST")

    def test_non_dict_args(self):
        r = F("tool_mail_draft")(self._h(), None)
        self.assertTrue(r["ok"])

    def test_write_failure(self):
        h = self._h(_mail_draft_write_files=lambda *a: ("", "", ""))
        r = F("tool_mail_draft")(h, {"body": "b"})
        self.assertEqual(r, {"ok": False, "err": "cannot write draft to out/", "sent": False, "no_send": True})

    def test_md_only_files(self):
        h = self._h(_mail_draft_write_files=lambda *a: ("/o/d.md", "", "S"))
        r = F("tool_mail_draft")(h, {"body": "b"})
        self.assertEqual(r["files"], ["/o/d.md"])
        self.assertEqual(r["file"], "/o/d.md")

    def test_exception_logged(self):
        def boom(*a):
            raise ValueError("bad")
        h = self._h(_ponuda_last_get=boom)
        r = F("tool_mail_draft")(h, {})
        self.assertEqual(r["ok"], False)
        self.assertEqual(r["err"], "bad")
        self.assertTrue(r["no_send"])
        self.assertIn("bad", h.logs[0])

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F("tool_mail_draft")(NS(), {})


class TestSwarmEvidence(unittest.TestCase):
    H = NS(_re=re, json=json)

    def test_sql(self):
        w = [{"id": 1, "node": "sql", "cmd": "SELECT 1"}]
        r = F("_swarm_evidence")(self.H, w, {1: {"out": {"a": "č"}}})
        self.assertEqual(r, ['SQL `SELECT 1` -> {"a": "č"}'])

    def test_sql_truncation(self):
        w = [{"id": 1, "node": "sql", "cmd": "c" * 100}]
        r = F("_swarm_evidence")(self.H, w, {1: {"out": "x" * 900}})
        self.assertEqual(r[0], "SQL `%s` -> %s" % ("c" * 80, "x" * 500))

    def test_all_who(self):
        w = [{"id": 1, "node": "all", "cmd": "who"}, {"id": 2, "node": "all", "cmd": "who"}]
        res = {1: {"out": {"n1": {"ok": True}, "n2": {"ok": False}, "n3": 5, "n4": {"ok": 1}}},
               2: {"out": "plain"}}
        r = F("_swarm_evidence")(self.H, w, res)
        self.assertEqual(r, ["remote (2): n1, n4", "remote: plain"])

    def test_gpu(self):
        w = [{"id": 1, "node": "n", "cmd": "nvidia-smi"}, {"id": 2, "node": "n", "cmd": "nvidia-smi"}]
        res = {1: {"out": "GPU 0: Quadro RTX 5000\nfoo"}, 2: {"out": "nothing here"}}
        r = F("_swarm_evidence")(self.H, w, res)
        self.assertEqual(r, ["GPU: Quadro RTX 5000", "GPU: nothing here"])

    def test_inventory(self):
        w = [{"id": 1, "node": "n1", "cmd": "inventory"}, {"id": 2, "node": "n2", "cmd": "inventory"}]
        res = {1: {"out": {"disk_free_gb": 1, "disk_total_gb": 2, "ram_gb": 3, "cores": 4}}, 2: {"out": "str"}}
        self.assertEqual(F("_swarm_evidence")(self.H, w, res), ["n1: disk_free=1/2 GB, RAM=3 GB, cores=4"])

    def test_missing_results_and_empty(self):
        self.assertEqual(F("_swarm_evidence")(self.H, [], {}), [])
        self.assertEqual(F("_swarm_evidence")(self.H, [{"id": 9, "node": "sql", "cmd": "q"}], {}),
                         ["SQL `q` -> None"])
        self.assertEqual(F("_swarm_evidence")(self.H, [{"id": 9}], {}), [])

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F("_swarm_evidence")(NS(), [], {})


class TestTryFastGui(unittest.TestCase):
    def _h(self, off=False):
        return NS(APP_ALIASES={"notepad": ["Notepad++", "np"]},
                  NODE_ALIASES={"ws1": ["radna", "ws"], "ws2": []},
                  _fastpath_off=lambda: off, _re=re)

    def test_open_app_on_node(self):
        r = F("try_fast_gui")(self._h(), "otvori notepad na ws1")
        self.assertEqual(r, ("ws1", "Notepad++", ""))

    def test_alias_node_and_type(self):
        r = F("try_fast_gui")(self._h(), "Pokreni calc preko WS i ukucaj hello world")
        self.assertEqual(r, ("ws1", "calc", "hello world"))

    def test_reversed_form(self):
        r = F("try_fast_gui")(self._h(), "open na radna paint")
        self.assertEqual(r, ("ws1", "paint", ""))

    def test_negatives(self):
        f = F("try_fast_gui")
        self.assertIsNone(f(self._h(), "otvori notepad na nepoznat"))
        self.assertIsNone(f(self._h(), "otvori fajl na ws1"))
        self.assertIsNone(f(self._h(), "hello"))
        self.assertIsNone(f(self._h(off=True), "otvori notepad na ws1"))

    def test_non_str(self):
        self.assertIsNone(F("try_fast_gui")(self._h(), 123))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F("try_fast_gui")(NS(), "x")

    def test_wrapper_live_or_gated(self):
        hm = harness_mod()
        if _gated(hm, "try_fast_gui"):
            self.skipTest("gated by fastpath gate")
        self.assertTrue(callable(hm.try_fast_gui))


class TestStripDsml(unittest.TestCase):
    H = NS(_re=re)

    def test_plain(self):
        self.assertEqual(F("_strip_dsml")(self.H, "  hello  "), "hello")
        self.assertEqual(F("_strip_dsml")(self.H, None), "")

    def test_tool_call_blocks(self):
        f = F("_strip_dsml")
        self.assertEqual(f(self.H, "a <tool_call>x</tool_call> b"), "a  b")
        self.assertEqual(f(self.H, "ans <tool_calls> unclosed stuff"), "ans")

    def test_dsml_markup(self):
        s = ("before\n<｜DSML｜function_calls>\n<｜DSML｜invoke name=\"x\">\n"
             "</｜DSML｜invoke>\n</｜DSML｜function_calls>\nafter")
        out = F("_strip_dsml")(self.H, s)
        self.assertNotIn("DSML", out)
        self.assertIn("before", out)
        self.assertIn("after", out)

    def test_dsml_lines_dropped(self):
        out = F("_strip_dsml")(self.H, "keep\nline with DSML here\nINVOKE x\nok")
        self.assertEqual(out, "keep\nok")

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F("_strip_dsml")(NS(), "x")


class TestIterJsonObjs(unittest.TestCase):
    def _l(self, s):
        return list(F("_iter_json_objs")(None, s))

    def test_multiple_and_nested(self):
        self.assertEqual(self._l('x {"a":{"b":1}} y {"c":2}'), ['{"a":{"b":1}}', '{"c":2}'])

    def test_braces_in_strings(self):
        self.assertEqual(self._l('{"a":"}{\\"}"}'), ['{"a":"}{\\"}"}'])

    def test_unbalanced(self):
        self.assertEqual(self._l('{"a":1'), [])
        self.assertEqual(self._l("} } {"), [])
        self.assertEqual(self._l(""), [])

    def test_is_generator_and_ignores_harness(self):
        self.assertTrue(inspect.isgeneratorfunction(F("_iter_json_objs")))
        self.assertEqual(list(F("_iter_json_objs")(NS(), "{}")), ["{}"])

    def test_non_str_error(self):
        with self.assertRaises(TypeError):
            list(F("_iter_json_objs")(None, None))


class TestWordRangeFix(unittest.TestCase):
    def _h(self, req, logs=None, trim=None):
        logs = logs if logs is not None else []
        return NS(_re=re, _trim_words=trim or (lambda s, m, p: " ".join(s.split()[:m])),
                  _wc=lambda s: len(str(s).split()), _word_range_req=lambda t: req,
                  log=lambda m: logs.append(m))

    def test_no_contract(self):
        self.assertEqual(F("_word_range_fix")(self._h(None), "t", "a b c"), (True, "a b c"))

    def test_in_range(self):
        self.assertEqual(F("_word_range_fix")(self._h((2, 3)), "t", "a b c"), (True, "a b c"))
        self.assertEqual(F("_word_range_fix")(self._h((3, 3)), "t", "a b c"), (True, "a b c"))

    def test_too_long_trimmed(self):
        logs = []
        r = F("_word_range_fix")(self._h((2, 3), logs), "t", "a b c d e")
        self.assertEqual(r, (True, "a b c"))
        self.assertIn("5 -> 3", logs[0])

    def test_trim_fails_or_too_short(self):
        r = F("_word_range_fix")(self._h((4, 5), trim=lambda s, m, p: "a"), "t", "a b c d e f g")
        self.assertEqual(r, (False, "a b c d e f g"))
        self.assertEqual(F("_word_range_fix")(self._h((5, 9)), "t", "a b"), (False, "a b"))

    def test_patterns_from_objasni(self):
        got = {}

        def trim(s, m, p):
            got["p"] = p
            return "a b"
        F("_word_range_fix")(self._h((1, 2), trim=trim), "Objasni: kopiranje podataka, x.", "a b c d")
        self.assertIn("kopiranje podataka", got["p"])
        self.assertNotIn("x", got["p"])
        self.assertIn("backup", got["p"])

    def test_exception_is_ok(self):
        def boom(t):
            raise RuntimeError
        h = self._h(None)
        h._word_range_req = boom
        self.assertEqual(F("_word_range_fix")(h, "t", "s"), (True, "s"))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F("_word_range_fix")(NS(), "t", "s")


class TestKnownToolNames(unittest.TestCase):
    def _h(self, **kw):
        d = dict(MCP_TOOLS=[{"name": "mcp1"}, "junk", {"x": 1}], _HANDLER_NAMES=["h1", "h2"],
                 _KNOWN_TOOLS={"ts": 0.0, "names": set()}, _ext_names=lambda: {"ext1"},
                 all_tools=lambda: [{"function": {"name": "t1"}}, {"function": {}}, {}], time=time)
        d.update(kw)
        return NS(**d)

    def test_union_and_cache(self):
        h = self._h()
        n = F("_known_tool_names")(h)
        self.assertEqual(n, {"h1", "h2", "t1", "mcp1", "ext1"})
        self.assertIs(h._KNOWN_TOOLS["names"], n)
        h._ext_names = lambda: self.fail("cache expected")
        self.assertIs(F("_known_tool_names")(h), n)

    def test_cache_expired(self):
        h = self._h()
        h._KNOWN_TOOLS.update(ts=time.time() - 120, names={"old"})
        self.assertIn("h1", F("_known_tool_names")(h))

    def test_sources_failing(self):
        def boom(*a):
            raise RuntimeError
        h = self._h(all_tools=boom, _ext_names=boom, MCP_TOOLS=None)
        self.assertEqual(F("_known_tool_names")(h), {"h1", "h2"})

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F("_known_tool_names")(NS())


class TestScP1Screenshot(unittest.TestCase):
    def _h(self, **kw):
        calls = []

        def call(tool, a):
            calls.append((tool, a))
            return {"ok": True}
        d = dict(_SC_P1_RE=re.compile(r"skrin|screenshot"), _SC_P1_ASK_RE=re.compile(r"kako"), _re=re,
                 _sc_call=call, _sc_node_pick=lambda t: "pc1" if "pc1" in t else None,
                 _sc_shot_file=lambda r, n: "/f/%s.png" % n)
        d.update(kw)
        h = NS(**d)
        h.calls = calls
        return h

    def test_success_with_node(self):
        h = self._h()
        r = F("_sc_p1_screenshot")(h, "screenshot pc1")
        self.assertEqual(r["node"], "pc1")
        self.assertEqual(r["file"], "/f/pc1.png")
        self.assertIn("[FILE: /f/pc1.png]", r["say"])
        self.assertEqual(h.calls, [("hc", {"machine": "pc1", "cmd": "screenshot"})])

    def test_imperative_default_node(self):
        r = F("_sc_p1_screenshot")(self._h(), "daj screenshot")
        self.assertEqual(r["node"], "workstation")

    def test_fullmatch_bare(self):
        r = F("_sc_p1_screenshot")(self._h(), "screenshot")
        self.assertEqual(r["node"], "workstation")

    def test_negatives(self):
        f = F("_sc_p1_screenshot")
        self.assertIsNone(f(self._h(), "hello"))
        self.assertIsNone(f(self._h(), "kako screenshot pc1"))
        self.assertIsNone(f(self._h(), "screenshot je nesto"))

    def test_fallback_commands_and_all_fail(self):
        h = self._h(_sc_shot_file=lambda r, n: "")
        self.assertIsNone(F("_sc_p1_screenshot")(h, "screenshot pc1"))
        self.assertEqual([c[1]["cmd"] for c in h.calls], ["screenshot", "shot_fast", "screenshot_b64"])

    def test_call_errors_then_success(self):
        state = {"n": 0}

        def call(t, a):
            state["n"] += 1
            if state["n"] == 1:
                raise RuntimeError
            if state["n"] == 2:
                return {"ok": False}
            return {"ok": True}
        r = F("_sc_p1_screenshot")(self._h(_sc_call=call), "screenshot pc1")
        self.assertEqual(r["file"], "/f/pc1.png")
        self.assertEqual(state["n"], 3)

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F("_sc_p1_screenshot")(NS(), "x")


class TestPushVapidKeys(unittest.TestCase):
    def _h(self, path):
        return NS(_PUSH_LOCK=threading.Lock(), _PUSH_VAPID_FILE=path,
                  _b64u_enc=lambda b: "B64:%d" % len(b), json=json, os=os)

    def test_existing_file_returned(self):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "v.json")
            with open(p, "w") as f:
                json.dump({"priv": "P", "pub": "U"}, f)
            self.assertEqual(F("_push_vapid_keys")(self._h(p)), {"priv": "P", "pub": "U"})
        finally:
            shutil.rmtree(d)

    def test_generates_and_persists(self):
        try:
            import cryptography  # noqa
        except Exception:
            self.skipTest("cryptography missing")
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "v.json")
            r = F("_push_vapid_keys")(self._h(p))
            self.assertIn("BEGIN PRIVATE KEY", r["priv"])
            self.assertEqual(r["pub"], "B64:65")
            self.assertTrue(r["sub"].startswith("mailto:"))
            with open(p) as f:
                self.assertEqual(json.load(f), r)
            self.assertEqual(os.stat(p).st_mode & 0o777, 0o600)
            self.assertFalse(os.path.exists(p + ".tmp"))
            self.assertEqual(F("_push_vapid_keys")(self._h(p)), r)
        finally:
            shutil.rmtree(d)

    def test_incomplete_existing_regenerated(self):
        try:
            import cryptography  # noqa
        except Exception:
            self.skipTest("cryptography missing")
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "v.json")
            with open(p, "w") as f:
                json.dump({"priv": "P"}, f)
            r = F("_push_vapid_keys")(self._h(p))
            self.assertIn("BEGIN PRIVATE KEY", r["priv"])
        finally:
            shutil.rmtree(d)

    def test_corrupt_file_returns_none(self):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "v.json")
            with open(p, "w") as f:
                f.write("{not json")
            self.assertIsNone(F("_push_vapid_keys")(self._h(p)))
        finally:
            shutil.rmtree(d)

    def test_unwritable_dir_returns_none(self):
        try:
            import cryptography  # noqa
        except Exception:
            self.skipTest("cryptography missing")
        h = self._h("/nonexistent_dir_zz/v.json")
        self.assertIsNone(F("_push_vapid_keys")(h))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F("_push_vapid_keys")(NS())


class TestReasonFromPayload(unittest.TestCase):
    def _r(self, o):
        return F("_reason_from_payload")(NS(), o)

    def test_non_dict(self):
        for o in (None, "s", [1], 3):
            self.assertIsNone(self._r(o))

    def test_priority(self):
        self.assertEqual(self._r({"reasoning_content": "rc", "reasoning": "r"}), "rc")
        self.assertEqual(self._r({"reasoning_content": "", "reasoning": "r"}), "r")
        self.assertEqual(self._r({"reasoning": 5, "reasoning_details": [{"text": "d"}]}), "d")

    def test_details_join(self):
        rd = [{"text": "a"}, "x", {"text": ""}, {"text": 3}, {"text": "b"}]
        self.assertEqual(self._r({"reasoning_details": rd}), "ab")

    def test_none_cases(self):
        self.assertIsNone(self._r({}))
        self.assertIsNone(self._r({"reasoning_details": []}))
        self.assertIsNone(self._r({"reasoning_details": "str"}))
        self.assertIsNone(self._r({"reasoning_details": [{"text": ""}]}))

    def test_harness_unused(self):
        self.assertEqual(F("_reason_from_payload")(None, {"reasoning": "z"}), "z")


if __name__ == "__main__":
    unittest.main()
