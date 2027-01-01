"""Batch 120 (group A): wrappers in gama_harness.py + extracted gama_core package functions.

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
    ("_mail_draft_validate", "gama_core.integrations.mail_draft_validate", "_mail_draft_validate_core"),
    ("try_fast_date_diff", "gama_core.fastpath.try_fast_date_diff", "try_fast_date_diff_core"),
    ("try_fast_znakovi", "gama_core.fastpath.try_fast_znakovi", "try_fast_znakovi_core"),
    ("web_fetch", "gama_core.web.web_fetch", "web_fetch_core"),
    ("_extract_dsml_toolcalls", "gama_core.text.extract_dsml_toolcalls", "_extract_dsml_toolcalls_core"),
    ("_sessions_rows", "gama_core.sessions.sessions_rows", "_sessions_rows_core"),
    ("_wordfreq_fallback", "gama_core.text.wordfreq_fallback", "_wordfreq_fallback_core"),
    ("_emit_diff_event", "gama_core.runtime.emit_diff_event", "_emit_diff_event_core"),
    ("_word_target", "gama_core.text.word_target", "_word_target_core"),
    ("_shell_write_do", "gama_core.tools.shell_write_do", "_shell_write_do_core"),
    ("_is_code_task", "gama_core.agent.is_code_task", "_is_code_task_core"),
    ("_token_scope_ok", "gama_core.security.token_scope_ok", "_token_scope_ok_core"),
    ("_cm_strip_receipts", "gama_core.text.cm_strip_receipts", "_cm_strip_receipts_core"),
    ("_continue_if_cut", "gama_core.runtime.continue_if_cut", "_continue_if_cut_core"),
    ("_ct_file_diff", "gama_core.storage.ct_file_diff", "_ct_file_diff_core"),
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
        self.assertEqual(_sig(F("_mail_draft_validate")),
                         [("harness", EMPTY), ("body", EMPTY), ("cust", EMPTY), ("rec", EMPTY)])
        self.assertEqual(_sig(F("web_fetch")), [("harness", EMPTY), ("url", EMPTY), ("limit", 6000)])
        self.assertEqual(_sig(F("_shell_write_do")),
                         [("harness", EMPTY), ("path", EMPTY), ("content", EMPTY), ("sid", None)])
        self.assertEqual(_sig(F("_token_scope_ok")), [("harness", EMPTY), ("tok", EMPTY), ("scope", "read")])
        self.assertEqual(_sig(F("_continue_if_cut")),
                         [("harness", EMPTY), ("text", EMPTY), ("say", EMPTY), ("sid", None)])
        self.assertEqual(_sig(F("_ct_file_diff")),
                         [("harness", EMPTY), ("path", EMPTY), ("bp", EMPTY), ("ap", EMPTY), ("existed", True)])
        self.assertEqual(_sig(F("_emit_diff_event")),
                         [("harness", EMPTY), ("path", EMPTY), ("before", EMPTY), ("after", EMPTY)])
        self.assertEqual(_sig(F("_sessions_rows")),
                         [("harness", EMPTY), ("is_loopback", EMPTY), ("token", EMPTY)])

    def test_wrappers_forward_harness_and_args(self):
        hm = harness_mod()
        calls = {
            "_mail_draft_validate": ((("b", {}, {}), {}), ("b", {}, {}), {}),
            "try_fast_date_diff": ((("t",), {}), ("t",), {}),
            "try_fast_znakovi": ((("t",), {}), ("t",), {}),
            "web_fetch": ((("http://x",), {}), ("http://x",), {"limit": 6000}),
            "_extract_dsml_toolcalls": ((("c",), {}), ("c",), {}),
            "_sessions_rows": (((True, "tok"), {}), (True, "tok"), {}),
            "_wordfreq_fallback": ((({"a": 1},), {}), ({"a": 1},), {}),
            "_emit_diff_event": ((("p", "a", "b"), {}), ("p", "a", "b"), {}),
            "_word_target": ((("t",), {}), ("t",), {}),
            "_shell_write_do": ((("p", "c"), {}), ("p", "c"), {"sid": None}),
            "_is_code_task": ((("t",), {}), ("t",), {}),
            "_token_scope_ok": ((("tok",), {}), ("tok",), {"scope": "read"}),
            "_cm_strip_receipts": ((("t",), {}), ("t",), {}),
            "_continue_if_cut": ((("t", "s"), {}), ("t", "s"), {"sid": None}),
            "_ct_file_diff": ((("p", "b", "a"), {}), ("p", "b", "a"), {"existed": True}),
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

    def test_wrappers_forward_explicit_kwargs(self):
        hm = harness_mod()
        with mock.patch.object(hm, "web_fetch_core", return_value="S") as m:
            hm.web_fetch("u", limit=5)
        self.assertEqual(m.call_args[1], {"limit": 5})
        with mock.patch.object(hm, "_token_scope_ok_core", return_value="S") as m:
            hm._token_scope_ok("t", scope="write")
        self.assertEqual(m.call_args[1], {"scope": "write"})
        with mock.patch.object(hm, "_shell_write_do_core", return_value="S") as m:
            hm._shell_write_do("p", "c", sid="s1")
        self.assertEqual(m.call_args[1], {"sid": "s1"})
        with mock.patch.object(hm, "_ct_file_diff_core", return_value="S") as m:
            hm._ct_file_diff("p", "b", "a", existed=False)
        self.assertEqual(m.call_args[1], {"existed": False})


class TestMailDraftValidate(unittest.TestCase):
    def _h(self):
        return NS(
            _DRAFT_BAD_RE=re.compile(r"(?i)verifikacijski"),
            _DRAFT_CLAIM_RE=re.compile(r"(?i)u prilogu"),
            _DRAFT_DAYS_RE=re.compile(r"(?i)\d+\s*dana"),
            _DRAFT_MONEY_RE=re.compile(r"(?i)\d+\s*KM"),
            _folda=lambda s: s, re=re)

    def _body(self, extra=""):
        return ("Postovani, hvala na upitu kompanije ACME. Javit cemo se uskoro sa informacijama "
                "o vasem upitu. Lijep pozdrav, GAMA tim" + extra)

    def test_ok(self):
        self.assertEqual(F("_mail_draft_validate")(self._h(), self._body(), {"naziv": "Acme d.o.o."}, {}),
                         (True, ""))

    def test_length(self):
        f = F("_mail_draft_validate")
        self.assertEqual(f(self._h(), "kratko", {}, {}), (False, "duzina"))
        self.assertEqual(f(self._h(), "x" * 1401, {}, {}), (False, "duzina"))
        self.assertEqual(f(self._h(), None, {}, {}), (False, "duzina"))

    def test_rejections(self):
        f = F("_mail_draft_validate")
        h = self._h()
        self.assertEqual(f(h, self._body(" verifikacijski"), {}, {})[1], "verifikacijski-kod")
        self.assertEqual(f(h, self._body(" 50 KM"), {}, {})[1], "izmislena-cijena")
        self.assertEqual(f(h, self._body(" u prilogu"), {}, {})[1], "lazna-tvrdnja-prilog/slanje")
        self.assertEqual(f(h, self._body(" 3 dana"), {}, {})[1], "izmislen-rok")

    def test_customer_and_signature(self):
        f = F("_mail_draft_validate")
        h = self._h()
        self.assertEqual(f(h, self._body(), {"naziv": "Zeta firma"}, {}), (False, "nema-kupca"))
        body = ("Postovani, hvala na upitu kompanije ACME. Javit cemo se uskoro sa informacijama "
                "o vasem upitu. Lijep pozdrav, tim")
        self.assertEqual(f(h, body, {}, {}), (False, "nema-potpisa"))

    def test_exception_reason(self):
        f = F("_mail_draft_validate")
        h = self._h()
        h._folda = mock.Mock(side_effect=ValueError("boom"))
        ok, why = f(h, self._body(), {"naziv": "Acme"}, {})
        self.assertFalse(ok)
        self.assertEqual(why, "exc:boom")

    def test_bad_harness_attribute_error(self):
        with self.assertRaises(AttributeError):
            F("_mail_draft_validate")(NS(), self._body(), {}, {})


class TestDateDiff(unittest.TestCase):
    def test_basic(self):
        r = F("try_fast_date_diff")(NS(), "koliko dana od 25.02.2027 do 01.03.2027")
        self.assertTrue(r["ok"])
        self.assertEqual(r["fastpath"], "date_diff")
        self.assertIn("4 dana", r["say"])
        self.assertEqual(r["trajectory"][0]["args"], {"od": "25.02.2027", "do": "01.03.2027"})

    def test_reversed_order(self):
        r = F("try_fast_date_diff")(NS(), "razlika datuma 01.03.2027 i 25.02.2027")
        self.assertIn("4 dana", r["say"])

    def test_same_day_zero(self):
        r = F("try_fast_date_diff")(NS(), "koliko dana 1.1.2027 i 01/01/2027")
        self.assertIn("0 dana", r["say"])

    def test_negative(self):
        f = F("try_fast_date_diff")
        self.assertIsNone(f(NS(), ""))
        self.assertIsNone(f(NS(), None))
        self.assertIsNone(f(NS(), "koliko dana do 01.03.2027"))  # only one date
        self.assertIsNone(f(NS(), "neki tekst 01.03.2027 02.03.2027"))  # no trigger
        self.assertIsNone(f(NS(), "koliko dana 31.02.2027 i 01.03.2027"))  # invalid date


class TestZnakovi(unittest.TestCase):
    def _h(self, summary=None, status=None):
        def fs():
            if isinstance(summary, Exception):
                raise summary
            return summary

        def st():
            if isinstance(status, Exception):
                raise status
            return status
        return NS(_folda=lambda s: s, _re=re, fleet_summary=fs, fleet_status=st)

    def test_no_match(self):
        self.assertIsNone(F("try_fast_znakovi")(self._h("x"), "dobar dan"))
        self.assertIsNone(F("try_fast_znakovi")(self._h("x"), None))

    def test_summary(self):
        r = F("try_fast_znakovi")(self._h("5/5 online"), "Znakovi zivota")
        self.assertEqual(r["fastpath"], "znakovi")
        self.assertTrue(r["say"].startswith("**Znakovi zivota:**\n5/5 online"))
        self.assertEqual(r["engine"], "fleet")

    def test_summary_truncated(self):
        r = F("try_fast_znakovi")(self._h("a" * 5000), "stanje sistema")
        self.assertEqual(len(r["say"]), len("**Znakovi zivota:**\n") + 3000)

    def test_status_fallback(self):
        r = F("try_fast_znakovi")(self._h("", {"online": 2, "total": 3}), "stanje remote")
        self.assertIn("remote: 2/3 online.", r["say"])

    def test_default_message(self):
        r = F("try_fast_znakovi")(self._h(RuntimeError("x"), RuntimeError("y")), "kako stoji")
        self.assertIn("GAMA online", r["say"])

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F("try_fast_znakovi")(NS(), "znakovi zivota")


class TestWebFetch(unittest.TestCase):
    def _h(self, ssrf_ok=True, c4=False, ex=("TEXT", ""), plain="", c4_text=""):
        calls = []

        def ex_fn(u, limit=0):
            calls.append(("ex", u, limit))
            return ex

        def plain_fn(u, limit=0):
            calls.append(("plain", u, limit))
            return plain

        def c4_fn(u, limit):
            calls.append(("c4", u, limit))
            return c4_text
        return NS(_crawl4ai_extract=c4_fn, _crawl4ai_on=lambda: c4,
                  _fetch_page_text=plain_fn, _fetch_page_text_ex=ex_fn,
                  _ssrf_check=lambda u: (ssrf_ok, "" if ssrf_ok else "private", []),
                  _ssrf_ok=lambda u: ssrf_ok, calls=calls)

    def test_success_and_scheme_prefix(self):
        h = self._h(ex=("hello world", ""))
        r = F("web_fetch")(h, "example.com", limit=5)
        self.assertEqual(r, {"ok": True, "url": "https://example.com", "text": "hello", "bytes": 11})

    def test_ssrf_block(self):
        h = self._h(ssrf_ok=False)
        r = F("web_fetch")(h, "http://127.0.0.1")
        self.assertFalse(r["ok"])
        self.assertTrue(r["err"].startswith("SSRF_BLOCK: private"))
        self.assertEqual(h.calls, [])

    def test_crawl4ai_first(self):
        h = self._h(c4=True, c4_text="C4")
        r = F("web_fetch")(h, "http://a.b")
        self.assertEqual(r["text"], "C4")
        self.assertEqual([c[0] for c in h.calls], ["c4"])

    def test_fallback_to_plain(self):
        h = self._h(ex=("", "timeout"), plain="PLAIN")
        r = F("web_fetch")(h, "http://a.b")
        self.assertTrue(r["ok"])
        self.assertEqual(r["text"], "PLAIN")

    def test_pdf_error_skips_plain(self):
        h = self._h(ex=("", "PDF too big"), plain="PLAIN")
        r = F("web_fetch")(h, "http://a.b")
        self.assertFalse(r["ok"])
        self.assertEqual(r["err"], "PDF too big")
        self.assertNotIn("plain", [c[0] for c in h.calls])

    def test_empty_default_error(self):
        h = self._h(ex=("", ""), plain="")
        r = F("web_fetch")(h, "http://a.b")
        self.assertEqual(r["err"], "fetch failed (empty content)")
        self.assertEqual(r["bytes"], 0)

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F("web_fetch")(NS(), "http://a.b")


class TestExtractDsml(unittest.TestCase):
    H = NS(_re=re, json=json)

    def test_empty(self):
        f = F("_extract_dsml_toolcalls")
        self.assertEqual(f(self.H, ""), [])
        self.assertEqual(f(self.H, None), [])
        self.assertEqual(f(self.H, "plain text"), [])

    def test_parse(self):
        s = ('<|DSML|invoke name="fs_read"><|DSML|parameter name="path">/tmp/x</|DSML|parameter>'
             '<|DSML|parameter name="n">5</|DSML|parameter></|DSML|invoke>')
        out = F("_extract_dsml_toolcalls")(self.H, s)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["id"], "dsml0")
        self.assertEqual(out[0]["function"]["name"], "fs_read")
        self.assertEqual(json.loads(out[0]["function"]["arguments"]), {"path": "/tmp/x", "n": "5"})

    def test_fullwidth_and_multiple(self):
        one = '<｜DSML｜invoke name="a"></｜DSML｜invoke>'
        out = F("_extract_dsml_toolcalls")(self.H, one + one)
        self.assertEqual([o["id"] for o in out], ["dsml0", "dsml1"])
        self.assertEqual(out[0]["function"]["arguments"], "{}")

    def test_invoke_without_name_skipped(self):
        s = '<|DSML|invoke foo="a"></|DSML|invoke>'
        self.assertEqual(F("_extract_dsml_toolcalls")(self.H, s), [])

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F("_extract_dsml_toolcalls")(NS(), "x")


class TestSessionsRows(unittest.TestCase):
    def _h(self, sessions, meta=None, access=lambda k, t, l: True):
        return NS(SESSIONS=sessions, SESSIONS_LOCK=threading.RLock(), SESS_META=meta or {},
                  _bench_sid_is=lambda k: k.startswith("bench"),
                  _looks_bench_sid=lambda k, t: False,
                  _redact_secrets=lambda s: s.replace("SECRET", "***"),
                  _sess_can_access=access)

    def test_rows_sorted_and_fields(self):
        ss = {
            "a": [{"role": "system", "content": "s"}, {"role": "user", "content": "hi SECRET"},
                  {"role": "assistant", "content": "yo"}],
            "b": [{"role": "user", "content": "x"}],
            "bench1": [],
        }
        meta = {"a": {"ts": 10, "name": "nm"}, "b": {"ts": 20}}
        rows = F("_sessions_rows")(self._h(ss, meta), True, "t")
        self.assertEqual([r["sid"] for r in rows], ["b", "a", "bench1"])
        a = rows[1]
        self.assertEqual((a["n"], a["title"], a["last"], a["name"], a["bench"], a["ts"]),
                         (3, "hi ***", "yo", "nm", False, 10))
        self.assertTrue(rows[2]["bench"])
        self.assertEqual(rows[2]["last"], "")

    def test_filters_sub_and_access(self):
        ss = {"sub-1": [], "ok": [], "no": []}
        h = self._h(ss, access=lambda k, t, l: k != "no")
        self.assertEqual([r["sid"] for r in F("_sessions_rows")(h, False, "t")], ["ok"])

    def test_title_truncated(self):
        ss = {"a": [{"role": "user", "content": "x" * 200}]}
        r = F("_sessions_rows")(self._h(ss), True, "")[0]
        self.assertEqual(len(r["title"]), 70)
        self.assertEqual(len(r["last"]), 90)

    def test_bad_entry_skipped(self):
        ss = {"bad": None, "ok": []}
        self.assertEqual([r["sid"] for r in F("_sessions_rows")(self._h(ss), True, "")], ["ok"])

    def test_empty_and_bad_harness(self):
        self.assertEqual(F("_sessions_rows")(self._h({}), True, ""), [])
        with self.assertRaises(AttributeError):
            F("_sessions_rows")(NS(), True, "")


class TestWordfreqFallback(unittest.TestCase):
    def test_writes_package_and_returns_check(self):
        d = tempfile.mkdtemp()
        try:
            seen = []

            def chk(c):
                seen.append(c)
                return True, {"ok": 1}, "out"
            h = NS(_cli_contract_check=chk, io=__import__("io"), os=os)
            c = {"cwd": d, "mod": "wf"}
            self.assertEqual(F("_wordfreq_fallback")(h, c), (True, {"ok": 1}))
            self.assertIs(seen[0], c)
            for fn in ("__init__.py", "core.py", "__main__.py"):
                self.assertTrue(os.path.isfile(os.path.join(d, "wf", fn)))
            with open(os.path.join(d, "wf", "core.py"), encoding="utf-8") as f:
                self.assertIn("def top_words", f.read())
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_error_returns_false(self):
        h = NS(_cli_contract_check=lambda c: (True, {}, ""), io=__import__("io"), os=os)
        ok, det = F("_wordfreq_fallback")(h, {})  # KeyError on cwd
        self.assertFalse(ok)
        self.assertTrue(det["err"].startswith("KeyError"))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F("_wordfreq_fallback")(NS(), {})


class TestEmitDiffEvent(unittest.TestCase):
    def _h(self, **kw):
        ev, jr, lg = [], [], []
        h = NS(_journal_add=lambda *a: jr.append(a), emit_event=ev.append, log=lg.append, time=time,
               ev=ev, jr=jr, lg=lg)
        for k, v in kw.items():
            setattr(h, k, v)
        return h

    def test_diff_emitted(self):
        h = self._h()
        d = F("_emit_diff_event")(h, "f.txt", "a\nb\n", "a\nc\nd\n")
        self.assertIn("-b", d)
        self.assertIn("+c", d)
        self.assertEqual(h.jr, [("f.txt", "a\nb\n", "a\nc\nd\n")])
        e = h.ev[0]
        self.assertEqual((e["type"], e["path"], e["added"], e["removed"]), ("gama_diff", "f.txt", 2, 1))
        self.assertTrue(h.lg[0].startswith("DIFF_EVENT_V1: f.txt +2 -1"))

    def test_no_change_no_event(self):
        h = self._h()
        self.assertEqual(F("_emit_diff_event")(h, "f", "same", "same"), "")
        self.assertEqual(h.ev, [])
        self.assertEqual(len(h.jr), 1)

    def test_none_inputs(self):
        h = self._h()
        self.assertEqual(F("_emit_diff_event")(h, "f", None, None), "")

    def test_truncation_400000(self):
        h = self._h()
        F("_emit_diff_event")(h, "f", "", "x" * 500000)
        self.assertEqual(len(h.jr[0][2]), 400000)

    def test_log_failure_ignored(self):
        def bad(_m):
            raise RuntimeError("x")
        h = self._h(log=bad)
        self.assertIn("+b", F("_emit_diff_event")(h, "f", "", "b\n"))
        self.assertEqual(len(h.ev), 1)

    def test_journal_error_returns_empty(self):
        def bad(*a):
            raise RuntimeError("x")
        h = self._h(_journal_add=bad)
        self.assertEqual(F("_emit_diff_event")(h, "f", "a", "b"), "")
        self.assertEqual(h.ev, [])

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F("_emit_diff_event")(NS(), "f", "a", "b")


class TestWordTarget(unittest.TestCase):
    H = NS(_folda=lambda s: s, _re=re)

    def test_cases(self):
        f = F("_word_target")
        cases = [
            ("napisi tacno 50 rijeci", 50),
            ("write exactly 30 words", 30),
            ("napisi 100 rijeci o tome", 100),
            ("in 20 words please", 20),
            ("max 12 words", 0),
            ("oko 100 rijeci", 0),
            ("around 100 words", 0),
            ("50 do 100 rijeci", 0),
            ("10-20 words", 0),
            ("each 5 words", 0),
            ("3 bullets of 10 words", 0),
            ("bez broja", 0),
            ("", 0),
            (None, 0),
        ]
        for t, exp in cases:
            with self.subTest(t=t):
                self.assertEqual(f(self.H, t), exp)

    def test_folda_error_returns_zero(self):
        h = NS(_folda=mock.Mock(side_effect=ValueError), _re=re)
        self.assertEqual(F("_word_target")(h, "50 words"), 0)

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F("_word_target")(NS(), "x")


class TestShellWriteDo(unittest.TestCase):
    class _Var:
        def __init__(self, v=""):
            self.v = v

        def get(self):
            return self.v

    def _h(self, freeze=None, rt=None, mark=None, diff=None):
        marks, diffs, fz = [], [], []

        def freeze_fn(sid, path, a):
            fz.append((sid, path, a))
            return freeze
        return NS(_CUR_SID_V=self._Var("cursid"), _freeze_blocked=freeze_fn,
                  _read_tests_preflight=lambda tool, a: rt,
                  _read_mark=mark or (lambda s, p: marks.append((s, p))),
                  _emit_diff_event=diff or (lambda p, b, a: diffs.append((p, b, a))),
                  os=os, marks=marks, diffs=diffs, fz=fz)

    def test_write(self):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "sub", "f.txt")
            h = self._h()
            r = F("_shell_write_do")(h, p, "hello", sid="S1")
            self.assertTrue(r["ok"])
            self.assertEqual(r["path"], os.path.abspath(p))
            with open(p, encoding="utf-8") as f:
                self.assertEqual(f.read(), "hello")
            self.assertEqual(h.marks, [("S1", os.path.abspath(p))])
            self.assertEqual(h.diffs, [(os.path.abspath(p), "", "hello")])
            self.assertEqual(h.fz[0][0], "S1")
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_default_sid_from_context(self):
        d = tempfile.mkdtemp()
        try:
            h = self._h()
            F("_shell_write_do")(h, os.path.join(d, "f"), "x")
            self.assertEqual(h.fz[0][0], "cursid")
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_freeze_blocks(self):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "f")
            blocked = {"ok": False, "err": "FREEZE"}
            self.assertEqual(F("_shell_write_do")(self._h(freeze=blocked), p, "x"), blocked)
            self.assertFalse(os.path.exists(p))
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_read_tests_blocks(self):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "f")
            blocked = {"ok": False, "err": "READ_TESTS"}
            self.assertEqual(F("_shell_write_do")(self._h(rt=blocked), p, "x"), blocked)
            self.assertFalse(os.path.exists(p))
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_hook_errors_ignored(self):
        d = tempfile.mkdtemp()
        try:
            def bad(*a):
                raise RuntimeError("x")
            h = self._h(mark=bad, diff=bad)
            self.assertTrue(F("_shell_write_do")(h, os.path.join(d, "f"), "x")["ok"])
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_write_error(self):
        d = tempfile.mkdtemp()
        try:
            r = F("_shell_write_do")(self._h(), d, "x")  # path is a directory
            self.assertFalse(r["ok"])
            self.assertTrue(r["err"].startswith("write: "))
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F("_shell_write_do")(NS(), "p", "c")


class TestIsCodeTask(unittest.TestCase):
    def _h(self, **kw):
        base = dict(
            _CHAT_NO_TOOL_RE=re.compile(r"NOTOOL"),
            _CHAT_ONLY_RE=re.compile(r"CHATONLY"),
            _CODE_ASKS_PROSE_RE=re.compile(r"ASKPROSE"),
            _CODE_HARD_RE=re.compile(r"HARD"),
            _CODE_PROSE_RE=re.compile(r"PROSE"),
            _CODE_TASK_RE=re.compile(r"TASK"),
            _is_multistep=lambda t: "MULTI" in t)
        base.update(kw)
        return NS(**base)

    def _f(self, t, **kw):
        # neutralise optional gama_turnplan classification so only the regex gates are tested
        import sys
        fake = NS(classify=lambda t: {})
        with mock.patch.dict(sys.modules, {"gama_turnplan": fake}):
            return F("_is_code_task")(self._h(**kw), t)

    def test_positive(self):
        self.assertTrue(self._f("TASK HARD"))

    def test_negative_gates(self):
        self.assertFalse(self._f("TASK HARD NOTOOL"))
        self.assertFalse(self._f("TASK HARD CHATONLY"))
        self.assertFalse(self._f("TASK HARD ASKPROSE"))
        self.assertFalse(self._f("TASK HARD MULTI"))
        self.assertFalse(self._f("HARD"))
        self.assertFalse(self._f("TASK HARD PROSE"))
        self.assertFalse(self._f("TASK"))
        self.assertFalse(self._f(None))

    def test_chat_only_length_boundary(self):
        self.assertFalse(self._f("TASK HARD CHATONLY"))
        long = "TASK HARD CHATONLY " + "x" * 200
        self.assertTrue(self._f(long))

    def test_turnplan_code_fix_true(self):
        import sys
        fake = NS(classify=lambda t: {"allow_write": True, "kind": "code_fix"})
        with mock.patch.dict(sys.modules, {"gama_turnplan": fake}):
            self.assertTrue(F("_is_code_task")(self._h(), "nothing matching"))

    def test_turnplan_question_false(self):
        import sys
        fake = NS(classify=lambda t: {"kind": "question", "artifact": "text"})
        with mock.patch.dict(sys.modules, {"gama_turnplan": fake}):
            self.assertFalse(F("_is_code_task")(self._h(), "TASK HARD"))

    def test_regex_error_false(self):
        self.assertFalse(self._f("TASK HARD", _is_multistep=mock.Mock(side_effect=ValueError)))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F("_is_code_task")(NS(), "x")


class TestTokenScopeOk(unittest.TestCase):
    def _h(self, owner=False, eph=None, config=None, oidc=False):
        return NS(CONFIG=config or {}, _eph_token=lambda t: eph,
                  _hmac_eq=lambda a, b: a == b, _oidc_token_ok=lambda t, s: oidc,
                  _owner_token_ok=lambda t: owner, os=NS(environ={}))

    def test_empty(self):
        f = F("_token_scope_ok")
        self.assertFalse(f(self._h(owner=True), ""))
        self.assertFalse(f(self._h(owner=True), None))
        self.assertFalse(f(self._h(owner=True), "   "))

    def test_owner(self):
        self.assertTrue(F("_token_scope_ok")(self._h(owner=True), "t"))

    def test_ephemeral_scopes(self):
        f = F("_token_scope_ok")
        h = self._h(eph={"scopes": ["Read"]})
        self.assertTrue(f(h, "t"))
        self.assertTrue(f(h, "t", scope="READ"))
        self.assertFalse(f(h, "t", scope="write"))
        self.assertFalse(f(self._h(eph={}), "t"))

    def test_config_and_env_token(self):
        f = F("_token_scope_ok")
        self.assertTrue(f(self._h(config={"token": "secret"}), " secret "))
        h = self._h()
        h.os.environ["GAMA_OWNER_TOKEN"] = "envtok"
        self.assertTrue(f(h, "envtok"))

    def test_oidc_fallback(self):
        import sys
        fake = NS(check=lambda t, s: {"ok": False})
        with mock.patch.dict(sys.modules, {"gama_auth": fake}):
            self.assertTrue(F("_token_scope_ok")(self._h(oidc=True), "zzz"))
            self.assertFalse(F("_token_scope_ok")(self._h(oidc=False), "zzz"))

    def test_gama_auth_ok(self):
        import sys
        fake = NS(check=lambda t, s: {"ok": True})
        with mock.patch.dict(sys.modules, {"gama_auth": fake}):
            self.assertTrue(F("_token_scope_ok")(self._h(), "zzz"))

    def test_exception_false(self):
        h = self._h()
        h._owner_token_ok = mock.Mock(side_effect=RuntimeError)
        self.assertFalse(F("_token_scope_ok")(h, "t"))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F("_token_scope_ok")(NS(), "t")


class TestCmStripReceipts(unittest.TestCase):
    H = NS()

    def test_no_markers(self):
        self.assertEqual(F("_cm_strip_receipts")(self.H, "plain"), "plain")
        self.assertEqual(F("_cm_strip_receipts")(self.H, ""), "")

    def test_strip_receipt_nested(self):
        s = "{'a': 1, '_gtl_receipt': {'x': {'y': 2}, 'z': 3}}"
        self.assertEqual(F("_cm_strip_receipts")(self.H, s), "{'a': 1, }")  # existing substring-removal quirk keeps comma

    def test_strip_both(self):
        s = "{'a': 1, '_gtl_receipt': {'k': 1}, '_sigil': {'s': 2}}"
        self.assertEqual(F("_cm_strip_receipts")(self.H, s), "{'a': 1, , }")

    def test_marker_without_brace(self):
        s = "text '_sigil' no brace"
        self.assertEqual(F("_cm_strip_receipts")(self.H, s), s)

    def test_none_raises(self):
        with self.assertRaises(AttributeError):
            F("_cm_strip_receipts")(self.H, None)


class TestContinueIfCut(unittest.TestCase):
    def _h(self, reply=None):
        calls, logs = [], []

        def llm(msgs, **kw):
            calls.append((msgs, kw))
            if isinstance(reply, Exception):
                raise reply
            return reply
        return NS(llm_chat=llm, log=logs.append, os=os, calls=calls, logs=logs)

    def _cut(self, n=130):
        return " ".join(["rijec"] * n)

    def setUp(self):
        self._env = mock.patch.dict(os.environ, {"GAMA_CONTINUATION": "1"})
        self._env.start()

    def tearDown(self):
        self._env.stop()

    def test_disabled(self):
        for v in ("0", "false", "OFF", "no"):
            with mock.patch.dict(os.environ, {"GAMA_CONTINUATION": v}):
                h = self._h({"message": {"content": "more"}})
                self.assertEqual(F("_continue_if_cut")(h, "q", self._cut()), self._cut())
                self.assertEqual(h.calls, [])

    def test_short_text_untouched(self):
        h = self._h({"message": {"content": "more"}})
        s = " ".join(["w"] * 119)
        self.assertEqual(F("_continue_if_cut")(h, "q", s), s)
        self.assertEqual(h.calls, [])

    def test_terminal_punct_untouched(self):
        h = self._h({"message": {"content": "more"}})
        s = self._cut() + "."
        self.assertEqual(F("_continue_if_cut")(h, "q", s), s)
        self.assertEqual(h.calls, [])

    def test_continues(self):
        h = self._h({"message": {"content": " nastavak teksta "}})
        s = self._cut(120)
        r = F("_continue_if_cut")(h, "pitanje", s)
        self.assertEqual(r, s + " nastavak teksta")
        msgs, kw = h.calls[0]
        self.assertEqual(kw["tools"], None)
        self.assertEqual(kw["timeout"], 60)
        self.assertEqual(msgs[1]["content"], "pitanje")
        self.assertEqual(msgs[2]["role"], "assistant")

    def test_empty_continuation(self):
        h = self._h({"error": "x"})
        s = self._cut()
        self.assertEqual(F("_continue_if_cut")(h, "q", s), s)
        self.assertTrue(any("prazan nastavak" in m for m in h.logs))

    def test_duplicate_continuation_ignored(self):
        s = self._cut()
        h = self._h({"message": {"content": s[-50:]}})
        self.assertEqual(F("_continue_if_cut")(h, "q", s), s)

    def test_llm_exception_returns_original(self):
        h = self._h(RuntimeError("x"))
        s = self._cut()
        self.assertEqual(F("_continue_if_cut")(h, "q", s), s)

    def test_none_say(self):
        self.assertEqual(F("_continue_if_cut")(self._h(None), "q", None), "")  # continuation enabled -> str(say or "")

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F("_continue_if_cut")(NS(), "q", "s")


class TestCtFileDiff(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def _w(self, name, data):
        p = os.path.join(self.d, name)
        with open(p, "wb") as f:
            f.write(data)
        return p

    def test_diff(self):
        b = self._w("b", b"a\nb\n")
        a = self._w("a", b"a\nc\n")
        out = F("_ct_file_diff")(NS(), "f.txt", b, a)
        self.assertIn("--- f.txt (prije)", out)
        self.assertIn("+++ f.txt (poslije)", out)
        self.assertIn("-b", out)
        self.assertIn("+c", out)

    def test_new_file(self):
        a = self._w("a", b"x\n")
        out = F("_ct_file_diff")(NS(), "f", None, a, existed=False)
        self.assertIn("--- /dev/null", out)
        self.assertIn("+x", out)

    def test_identical_empty(self):
        b = self._w("b", b"same\n")
        a = self._w("a", b"same\n")
        self.assertEqual(F("_ct_file_diff")(NS(), "f", b, a), "")

    def test_missing_files_empty(self):
        self.assertEqual(F("_ct_file_diff")(NS(), "f", "/nonexistent/x", "/nonexistent/y"), "")

    def test_binary(self):
        b = self._w("b", b"\x00\x01")
        a = self._w("a", b"abc")
        self.assertEqual(F("_ct_file_diff")(NS(), "f", b, a), "(binarni fajl: 2 -> 3 bajtova)")

    def test_truncated_over_500(self):
        b = self._w("b", b"")
        a = self._w("a", ("\n".join("l%d" % i for i in range(700)) + "\n").encode())
        out = F("_ct_file_diff")(NS(), "f", b, a).split("\n")
        self.assertEqual(len(out), 501)
        self.assertIn("skraceno; ukupno", out[-1])


if __name__ == "__main__":
    unittest.main()
