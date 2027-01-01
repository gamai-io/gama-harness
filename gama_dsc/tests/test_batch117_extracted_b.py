"""Batch 117 group B: wrapper forwarding (static AST) + package function behavior with fakes.

No network, DB, mail or destructive operations. Harness wrappers are replaced by a
fastpath gate (lambda returning None) at runtime, so forwarding is verified statically
on the harness source (i.e. skipped only when gated, never by importing the harness).
"""
import ast
import inspect
import re
import sys
import time as _time
import types
import unicodedata
import unittest
from importlib import import_module
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
HARNESS_SRC = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
HARNESS_TREE = ast.parse(HARNESS_SRC)

NAMES = [
    "try_fast_kupac_fakture",
    "try_fast_memory",
    "try_fast_ponuda_check",
    "try_fast_ponuda_info",
    "try_fast_recall_empty",
    "try_fast_screenshot",
    "try_fast_sid_fact",
    "try_fast_stock",
    "try_fast_windows",
]
NODEF = inspect.Parameter.empty
EXPECTED_SIGS = {n: [("harness", NODEF), ("text", NODEF)] for n in NAMES}
EXPECTED_SIGS["try_fast_sid_fact"] = [("harness", NODEF), ("text", NODEF), ("sid", None)]

F = {n: getattr(import_module("gama_core.fastpath." + n), n) for n in NAMES}


def sig(fn):
    return [(p.name, p.default) for p in inspect.signature(fn).parameters.values()]


def H(**kw):
    return types.SimpleNamespace(**kw)


def folda(s):
    s = unicodedata.normalize("NFD", s)
    return "".join(c for c in s if unicodedata.category(c) != "Mn").replace("đ", "d")


def harness_func(name):
    for node in HARNESS_TREE.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    return None


def noattr(h, attr):
    d = dict(vars(h))
    d.pop(attr)
    return types.SimpleNamespace(**d)


class TestWrappers(unittest.TestCase):
    def test_import_line_present(self):
        for n in NAMES:
            with self.subTest(n=n):
                pat = r"^from gama_core\.fastpath\.%s import %s as %s_core$" % (n, n, n)
                self.assertRegex(HARNESS_SRC, re.compile(pat, re.M))

    def test_wrapper_forwards_harness_module(self):
        for n in NAMES:
            with self.subTest(n=n):
                fn = harness_func(n)
                self.assertIsNotNone(fn)
                self.assertEqual(len(fn.body), 1 if ast.get_docstring(fn) is None else 2)
                ret = fn.body[-1]
                self.assertIsInstance(ret, ast.Return)
                call = ret.value
                self.assertEqual(call.func.id, n + "_core")
                first = call.args[0]
                self.assertEqual(ast.unparse(first), "sys.modules[__name__]")

    def test_wrapper_params_and_defaults(self):
        for n in NAMES:
            with self.subTest(n=n):
                fn = harness_func(n)
                names = [a.arg for a in fn.args.args]
                exp = [p for p, _ in EXPECTED_SIGS[n][1:]]
                self.assertEqual(names, exp)
                defaults = [ast.literal_eval(d) for d in fn.args.defaults]
                exp_def = [d for _, d in EXPECTED_SIGS[n][1:] if d is not NODEF]
                self.assertEqual(defaults, exp_def)
                call = fn.body[-1].value
                fwd = [ast.unparse(a) for a in call.args[1:]] + ["%s=%s" % (k.arg, ast.unparse(k.value)) for k in call.keywords]
                if n == "try_fast_sid_fact":
                    self.assertEqual(fwd, ["text", "sid=sid"])
                else:
                    self.assertEqual(fwd, ["text"])

    def test_gate_replaces_try_fast_wrappers(self):
        # external profile gate: every try_fast_* (not *_core) is replaced by a None-returning lambda
        gate_src = HARNESS_SRC + "\n" + (
            ROOT / "gama_core" / "fastpath" / "apply_fastpath_core_gate_core.py").read_text(encoding="utf-8")
        self.assertIn('_n.startswith("try_fast_") and not _n.endswith("_core")', gate_src)
        self.assertIn('_g[_n] = (lambda _f: (lambda *a, **k: None))(_v)', gate_src)
        gate = lambda _f: (lambda *a, **k: None)  # noqa: E731
        for n in NAMES:
            self.assertIsNone(gate(F[n])("x", sid="s"))


class TestSignatures(unittest.TestCase):
    def test_signatures(self):
        for n in NAMES:
            with self.subTest(n=n):
                self.assertEqual(sig(F[n]), EXPECTED_SIGS[n])

    def test_module_names(self):
        for n in NAMES:
            self.assertEqual(F[n].__module__, "gama_core.fastpath." + n)


# ---------------- kupac_fakture ----------------
def kf_h(sql=None, biz=True, allowed=True):
    logs = []
    return H(
        _biz_fp_allowed=lambda: allowed,
        _business_signal=lambda t: biz,
        _folda=folda,
        _local_sql=sql or (lambda q, db: {"rows": []}),
        _re=re,
        log=lambda m, lvl="info": logs.append(m),
        logs=logs,
    )


class TestKupacFakture(unittest.TestCase):
    fn = staticmethod(F["try_fast_kupac_fakture"])

    def test_success(self):
        calls = []

        def sql(q, db):
            calls.append((q, db))
            if "customers" in q:
                return {"rows": [["K001", "Acme d.o.o."]]}
            return {"rows": [[7]]}

        r = self.fn(kf_h(sql), "Koliko faktura ima kupac Acme?")
        self.assertTrue(r["ok"])
        self.assertEqual(r["fastpath"], "kupac_fakture")
        self.assertIn("**7 faktura**", r["say"])
        self.assertIn("K001", r["say"])
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(db == "appdb" for _, db in calls))

    def test_sql_quote_escaped(self):
        qs = []

        def sql(q, db):
            qs.append(q)
            return {"rows": []}

        self.fn(kf_h(sql), "broj faktura kupac O'Neil")
        self.assertIn("O''Neil", qs[0])

    def test_gates_and_negatives(self):
        self.assertIsNone(self.fn(kf_h(biz=False), "koliko faktura kupac Acme"))
        self.assertIsNone(self.fn(kf_h(allowed=False), "koliko faktura kupac Acme"))
        self.assertIsNone(self.fn(kf_h(), "dobar dan"))
        self.assertIsNone(self.fn(kf_h(), "koliko faktura ima"))  # no kupac
        self.assertIsNone(self.fn(kf_h(), "koliko faktura kupac Acme"))  # no rows
        self.assertIsNone(self.fn(kf_h(), None))

    def test_null_count_and_non_dict(self):
        def sql(q, db):
            return {"rows": [["K", "N"]]} if "customers" in q else {"rows": [[None]]}

        self.assertIsNone(self.fn(kf_h(sql), "koliko faktura kupac Acme"))
        self.assertIsNone(self.fn(kf_h(lambda q, d: "oops"), "koliko faktura kupac Acme"))

    def test_sql_exception_logged(self):
        def sql(q, db):
            raise RuntimeError("boom")

        h = kf_h(sql)
        self.assertIsNone(self.fn(h, "koliko faktura kupac Acme"))
        self.assertTrue(any("KUPAC_FAKTURE_FP_V1" in m for m in h.logs))

    def test_eager_attribute_error(self):
        h = kf_h()
        for a in ("_biz_fp_allowed", "_business_signal", "_folda", "_local_sql", "_re", "log"):
            with self.subTest(a=a):
                with self.assertRaises(AttributeError):
                    self.fn(noattr(h, a), "x")
        with self.assertRaises(AttributeError):
            self.fn(H(), "x")


# ---------------- memory ----------------
def mem_h(recall=None, ans=None, redact=None):
    return H(
        _brain_recall=recall or (lambda q, n: []),
        _folda=folda,
        _mem_answer=ans or (lambda q, n: ""),
        _re=re,
        _redact_secrets=redact or (lambda s: s),
    )


class TestMemory(unittest.TestCase):
    fn = staticmethod(F["try_fast_memory"])

    def test_success_uses_mem_answer(self):
        seen = []
        h = mem_h(ans=lambda q, n: seen.append((q, n)) or "odgovor")
        r = self.fn(h, "pretrazi memoriju za Projekt")
        self.assertEqual(r, {"ok": True, "say": "odgovor", "steps": 1, "engine": "memory", "fastpath": "memory"})
        self.assertEqual(seen, [("Projekt", 5)])

    def test_redaction_and_truncation(self):
        h = mem_h(ans=lambda q, n: "x" * 3000, redact=lambda s: s)
        self.assertEqual(len(self.fn(h, "pretrazi memoriju za Projekt")["say"]), 2500)
        h = mem_h(ans=lambda q, n: "secret", redact=lambda s: s.replace("secret", "***"))
        self.assertEqual(self.fn(h, "pretrazi memoriju za Projekt")["say"], "***")

    def test_redact_failure_falls_back(self):
        def bad(s):
            raise ValueError

        h = mem_h(ans=lambda q, n: "raw", redact=bad)
        self.assertEqual(self.fn(h, "pretrazi memoriju za Projekt")["say"], "raw")

    def test_brain_recall_hit_returns_none(self):
        h = mem_h(recall=lambda q, n: ["hit"], ans=lambda q, n: "odgovor")
        self.assertIsNone(self.fn(h, "pretrazi memoriju za Projekt"))

    def test_brain_recall_error_returns_none(self):
        def bad(q, n):
            raise RuntimeError

        self.assertIsNone(self.fn(mem_h(recall=bad, ans=lambda q, n: "a"), "pretrazi memoriju za Projekt"))

    def test_negatives(self):
        h = mem_h(ans=lambda q, n: "a")
        self.assertIsNone(self.fn(h, "pretrazi po memoriji procesa"))
        self.assertIsNone(self.fn(h, "memorija procesa zauzeta"))
        self.assertIsNone(self.fn(h, "zdravo"))
        self.assertIsNone(self.fn(h, "memorija"))  # no verb
        self.assertIsNone(self.fn(h, "pretrazi memoriju"))  # no query
        self.assertIsNone(self.fn(h, None))
        self.assertIsNone(self.fn(mem_h(), "pretrazi memoriju za Projekt"))  # empty answer

    def test_capitalized_word_fallback(self):
        seen = []
        h = mem_h(ans=lambda q, n: seen.append(q) or "a")
        self.fn(h, "reci sjecas se Banana")
        self.assertEqual(seen, ["Banana"])

    def test_eager_attribute_error(self):
        h = mem_h()
        for a in ("_brain_recall", "_folda", "_mem_answer", "_re", "_redact_secrets"):
            with self.subTest(a=a):
                with self.assertRaises(AttributeError):
                    self.fn(noattr(h, a), "x")


# ---------------- ponuda_check ----------------
def pc_h(rec=None, biz=True, allowed=True, say=None):
    logs = []
    return H(
        _biz_fp_allowed=lambda: allowed,
        _business_signal=lambda t: biz,
        _cur_sid_now=lambda: "sid1",
        _folda=folda,
        _ponuda_last_get=lambda sid: rec,
        _ponuda_last_say=say or (lambda r, note="": "SAY:" + note),
        _re=re,
        log=lambda m, *a: logs.append(m),
        logs=logs,
    )


class TestPonudaCheck(unittest.TestCase):
    fn = staticmethod(F["try_fast_ponuda_check"])

    def test_success(self):
        h = pc_h(rec={"items": [1, 2]})
        r = self.fn(h, "Pokaži ponudu")
        self.assertTrue(r["ok"])
        self.assertTrue(r["read_only"])
        self.assertEqual(r["fastpath"], "ponuda_check")
        self.assertTrue(r["say"].startswith("SAY:"))
        self.assertEqual(r["trajectory"][0]["args"], {"sid": "sid1"})
        self.assertTrue(any("items=2" in m for m in h.logs))

    def test_no_offer(self):
        r = self.fn(pc_h(rec=None), "provjeri ponudu")
        self.assertFalse(r["ok"])
        self.assertEqual(r["steps"], 0)
        self.assertEqual(r["trajectory"], [])
        self.assertIn("err", r)

    def test_negatives(self):
        h = pc_h(rec={"items": []})
        self.assertIsNone(self.fn(h, "napravi ponudu"))
        self.assertIsNone(self.fn(h, "provjeri novu ponudu kreiraj"))
        self.assertIsNone(self.fn(h, "pokazi racun"))  # no ponuda
        self.assertIsNone(self.fn(h, "ponuda"))  # no verb
        self.assertIsNone(self.fn(pc_h(rec={}, biz=False), "provjeri ponudu"))
        self.assertIsNone(self.fn(pc_h(rec={}, allowed=False), "provjeri ponudu"))

    def test_non_string_text_and_errors(self):
        self.assertTrue(self.fn(pc_h(rec={"items": []}), "pokazi predracun")["ok"])

        def bad(r, note=""):
            raise RuntimeError("x")

        h = pc_h(rec={"items": []}, say=bad)
        self.assertIsNone(self.fn(h, "pokazi ponudu"))
        self.assertTrue(any("PONUDA_CHECK_V1 greska" in m for m in h.logs))

    def test_eager_attribute_error(self):
        h = pc_h()
        for a in ("_biz_fp_allowed", "_business_signal", "_cur_sid_now", "_folda",
                  "_ponuda_last_get", "_ponuda_last_say", "_re", "log"):
            with self.subTest(a=a):
                with self.assertRaises(AttributeError):
                    self.fn(noattr(h, a), "x")


# ---------------- ponuda_info ----------------
def pi_h(rec=None, off=False, biz=True, req=True, compare=None):
    logs = []
    return H(
        _business_signal=lambda t: biz,
        _cur_sid_now=lambda: "sid1",
        _fastpath_off=lambda: off,
        _ponuda_info_req=lambda t: req,
        _ponuda_last_get=lambda sid: rec,
        _re=re,
        log=lambda m, *a: logs.append(m),
        try_fast_ponuda_compare=compare or (lambda t: None),
        logs=logs,
    )


class TestPonudaInfo(unittest.TestCase):
    fn = staticmethod(F["try_fast_ponuda_info"])

    def test_success_full(self):
        rec = {"num": "P-1", "kupac": {"naziv": "Acme", "konto": "K1"},
               "items": [{"code": "A1", "qty": 2}, {"code": "B2"}], "gross": 117.5, "pdf": "/tmp/p.pdf"}
        r = self.fn(pi_h(rec), "zadnja ponuda")
        self.assertTrue(r["ok"])
        self.assertEqual(r["fastpath"], "ponuda-info")
        self.assertIn("Zadnja ponuda P-1", r["say"])
        self.assertIn("A1 x2, B2 x1", r["say"])
        self.assertIn("117.50 KM", r["say"])
        self.assertIn("PDF: /tmp/p.pdf", r["say"])
        self.assertEqual(r["ponuda"]["num"], "P-1")

    def test_minimal_record(self):
        r = self.fn(pi_h({"x": 1}), "zadnja ponuda")
        self.assertIn("kupac - (konto -)", r["say"])
        self.assertNotIn("Stavke", r["say"])
        self.assertNotIn("PDF", r["say"])

    def test_no_record(self):
        r = self.fn(pi_h(None), "zadnja ponuda")
        self.assertTrue(r["ok"])
        self.assertIn("No quote", r["say"])

    def test_compare_takes_precedence(self):
        sentinel = {"ok": True, "cmp": 1}
        self.assertIs(self.fn(pi_h({}, compare=lambda t: sentinel), "x"), sentinel)

    def test_negatives(self):
        self.assertIsNone(self.fn(pi_h({}, biz=False), "x"))
        self.assertIsNone(self.fn(pi_h({}, off=True), "x"))
        self.assertIsNone(self.fn(pi_h({}, req=False), "x"))
        self.assertIsNone(self.fn(pi_h({}), "ponuda posla za karijeru"))
        # job words but with business markers -> continues
        self.assertIsNotNone(self.fn(pi_h({}), "posao ponuda kupac X"))

    def test_error_logged(self):
        def bad(t):
            raise RuntimeError("x")

        h = pi_h({}, compare=bad)
        self.assertIsNone(self.fn(h, "x"))
        self.assertTrue(any("PONUDA_INFO_V1" in m for m in h.logs))
        h2 = pi_h({"gross": "abc"})
        self.assertIsNone(self.fn(h2, "x"))

    def test_eager_attribute_error(self):
        h = pi_h()
        for a in ("_business_signal", "_cur_sid_now", "_fastpath_off", "_ponuda_info_req",
                  "_ponuda_last_get", "_re", "log", "try_fast_ponuda_compare"):
            with self.subTest(a=a):
                with self.assertRaises(AttributeError):
                    self.fn(noattr(h, a), "x")


# ---------------- recall_empty ----------------
def re_h(hist=(), off=None, sid="s1", deque=None):
    logs = []
    return H(
        _CUR_SID_V=types.SimpleNamespace(get=lambda: sid),
        _TL_FAST=types.SimpleNamespace(off=off),
        _re=re,
        _sess_deque=deque or (lambda s: list(hist)),
        log=lambda m, *a: logs.append(m),
        logs=logs,
    )


class TestRecallEmpty(unittest.TestCase):
    fn = staticmethod(F["try_fast_recall_empty"])

    def test_success_empty_session(self):
        r = self.fn(re_h(), "Koji kod si zapamtio?")
        self.assertTrue(r["ok"])
        self.assertEqual(r["fastpath"], "recall_empty")
        self.assertIs(r["verified"], False)
        self.assertEqual(r["steps"], 1)

    def test_default_sid_when_none(self):
        seen = []
        self.fn(re_h(sid=None, deque=lambda s: seen.append(s) or []), "koji kod")
        self.assertEqual(seen, ["default"])

    def test_negatives(self):
        self.assertIsNone(self.fn(re_h(hist=["a"]), "koji kod si zapamtio"))
        self.assertIsNone(self.fn(re_h(off=True), "koji kod si zapamtio"))
        self.assertIsNone(self.fn(re_h(), "x" * 201))
        self.assertIsNone(self.fn(re_h(), "vrijeme"))
        self.assertIsNone(self.fn(re_h(), None))

    def test_boundary_length(self):
        self.assertIsNotNone(self.fn(re_h(), "koji kod" + " " * 192))  # len 200
        self.assertIsNone(self.fn(re_h(), "koji kod" + " " * 193))  # len 201

    def test_off_only_when_true(self):
        self.assertIsNotNone(self.fn(re_h(off=False), "koji kod"))

    def test_deque_error_means_empty(self):
        def bad(s):
            raise RuntimeError

        self.assertIsNotNone(self.fn(re_h(deque=bad), "koji kod"))

    def test_eager_attribute_error(self):
        h = re_h()
        for a in ("_CUR_SID_V", "_TL_FAST", "_re", "_sess_deque", "log"):
            with self.subTest(a=a):
                with self.assertRaises(AttributeError):
                    self.fn(noattr(h, a), "x")


# ---------------- screenshot ----------------
def sh_h(result, calls=None, ftime=None):
    calls = calls if calls is not None else []

    def exec_tool(name, args):
        calls.append((name, args))
        if isinstance(result, Exception):
            raise result
        return result

    return H(
        _SHOT_ASK_RE=re.compile(r"opisi|describe", re.I),
        _SHOT_NODES=["kuca", "dispecer"],
        _SHOT_RE=re.compile(r"screenshot|slikaj", re.I),
        _folda=folda,
        _re=re,
        exec_tool=exec_tool,
        os=types.SimpleNamespace(makedirs=lambda *a, **k: None,
                                 path=types.SimpleNamespace(join=lambda *p: "/".join(p), getsize=lambda p: 2048)),
        time=types.SimpleNamespace(strftime=lambda f: "20270101_000000"),
    )


class TestScreenshot(unittest.TestCase):
    fn = staticmethod(F["try_fast_screenshot"])

    def test_success_jpg_default_node(self):
        calls = []
        h = sh_h({"out": {"jpg_b64": "aGVsbG8="}}, calls)
        with mock.patch("builtins.open", mock.mock_open()) as mo:
            r = self.fn(h, "screenshot")
        self.assertTrue(r["ok"])
        self.assertEqual(calls, [("hc", {"machine": "workstation", "cmd": "shot_fast"})])
        self.assertEqual(r["file"], "/tmp/workstation_20270101_000000.jpg")
        self.assertIn("(2.0 KB)", r["say"])
        self.assertEqual(r["download"], "/download?path=" + r["file"])
        mo.assert_called_once_with(r["file"], "wb")
        mo().write.assert_called_once_with(b"hello")

    def test_node_selection_and_png(self):
        calls = []
        h = sh_h({"png_b64": "aGk="}, calls)
        with mock.patch("builtins.open", mock.mock_open()):
            r = self.fn(h, "screenshot kuca")
            r2 = self.fn(h, "screenshot dispecer")
        self.assertEqual(calls[0][1]["machine"], "kuca")
        self.assertEqual(calls[1][1]["machine"], "workstation")
        self.assertTrue(r["file"].endswith(".png"))
        self.assertTrue(r2["file"].startswith("/tmp/workstation_"))

    def test_failure_no_image(self):
        r = self.fn(sh_h({"ok": False}), "screenshot")
        self.assertFalse(r["ok"])
        self.assertEqual(r["fastpath"], "screenshot")
        self.assertIn("Screenshot failed", r["say"])

    def test_negatives(self):
        self.assertIsNone(self.fn(sh_h({}), "zdravo"))
        self.assertIsNone(self.fn(sh_h({}), "screenshot i opisi"))  # ask -> not fast
        self.assertIsNone(self.fn(sh_h({}), None))

    def test_only_snimi_overrides_ask(self):
        h = sh_h({"out": {"png_b64": "aGk="}})
        with mock.patch("builtins.open", mock.mock_open()):
            self.assertTrue(self.fn(h, "samo snimi screenshot opisi")["ok"])

    def test_exec_error_returns_none(self):
        self.assertIsNone(self.fn(sh_h(RuntimeError("x")), "screenshot"))

    def test_eager_attribute_error(self):
        h = sh_h({})
        for a in ("_SHOT_ASK_RE", "_SHOT_NODES", "_SHOT_RE", "_folda", "_re", "exec_tool", "os", "time"):
            with self.subTest(a=a):
                with self.assertRaises(AttributeError):
                    self.fn(noattr(h, a), "x")


# ---------------- sid_fact ----------------
def sf_h(facts, off=None):
    return H(
        _TL_FAST=types.SimpleNamespace(off=off),
        _folda=folda,
        _re=re,
        _sid_fact_get=lambda sid: facts.get(sid, []) if isinstance(facts, dict) else facts,
        re=re,
    )


class TestSidFact(unittest.TestCase):
    fn = staticmethod(F["try_fast_sid_fact"])

    def test_success(self):
        h = sf_h({"s": ["sifra projekta je Zebra77", "nebitno"]})
        r = self.fn(h, "koja je sifra projekta zebra77?", sid="s")
        self.assertTrue(r["ok"])
        self.assertEqual(r["fastpath"], "sid_fact")
        self.assertIn("Zebra77", r["say"])
        self.assertEqual(r["steps"], 0)

    def test_latest_fact_preferred(self):
        h = sf_h({"s": ["sifra alfa77 stara", "sifra alfa77 nova"]})
        r = self.fn(h, "koja je sifra alfa77", sid="s")
        self.assertIn("nova", r["say"])

    def test_negatives(self):
        h = sf_h({"s": ["sifra projekta je Zebra77"]})
        self.assertIsNone(self.fn(h, "koja je sifra projekta zebra77"))  # no sid
        self.assertIsNone(self.fn(h, "koja je sifra", sid="other"))  # no facts
        self.assertIsNone(self.fn(h, "zebra77 sifra projekta", sid="s"))  # no question word
        self.assertIsNone(self.fn(h, "koja je banana", sid="s"))  # no overlap
        self.assertIsNone(self.fn(h, "koja je sifra", sid="s"))  # only generic single overlap
        self.assertIsNone(self.fn(sf_h({"s": ["a"]}), "koja je a", sid="s"))

    def test_fast_off(self):
        h = sf_h({"s": ["sifra projekta je Zebra77"]}, off=True)
        self.assertIsNone(self.fn(h, "koja je sifra projekta zebra77", sid="s"))
        h = sf_h({"s": ["sifra projekta je Zebra77"]}, off=False)
        self.assertIsNotNone(self.fn(h, "koja je sifra projekta zebra77", sid="s"))

    def test_truncation(self):
        long = "sifra zebra77 " + "x" * 500
        r = self.fn(sf_h({"s": [long]}), "koja je sifra zebra77 ?", sid="s")
        self.assertIsNone(r) if r is None else self.assertLessEqual(len(r["say"]), len('From this session: ""') + 300)

    def test_internal_error_swallowed(self):
        def bad(sid):
            raise RuntimeError

        h = sf_h({})
        h._sid_fact_get = bad
        self.assertIsNone(self.fn(h, "koja je sifra", sid="s"))

    def test_eager_attribute_error(self):
        h = sf_h({})
        for a in ("_TL_FAST", "_folda", "_re", "_sid_fact_get", "re"):
            with self.subTest(a=a):
                with self.assertRaises(AttributeError):
                    self.fn(noattr(h, a), "x")


# ---------------- stock ----------------
def st_h(rows=None, biz=True, allowed=True, seen=None):
    seen = seen if seen is not None else []

    def full(code):
        seen.append(code)
        return rows

    return H(
        _artikal_full=full,
        _artikal_say=lambda r, codes, naslov="": "%s|%s|%s" % (naslov, codes, r),
        _biz_fp_allowed=lambda: allowed,
        _business_signal=lambda t: biz,
        _folda=folda,
        _re=re,
        _typo_fix=lambda s: s,
    )


class TestStock(unittest.TestCase):
    fn = staticmethod(F["try_fast_stock"])

    def test_success_alnum_code(self):
        seen = []
        r = self.fn(st_h([1], seen=seen), "ima li AB123 na stanju")
        self.assertTrue(r["ok"])
        self.assertEqual(r["fastpath"], "stock")
        self.assertEqual(r["engine"], "db")
        self.assertIn("['AB123']", r["say"])
        self.assertIn("Artikal (appdb)", r["say"])
        self.assertEqual(seen, ["AB123"])

    def test_code_after_keyword(self):
        seen = []
        self.fn(st_h([1], seen=seen), "stanje sifra: xyz-9")
        self.assertEqual(seen, ["xyz-9"])

    def test_numeric_code_and_year_excluded(self):
        seen = []
        self.fn(st_h([1], seen=seen), "stanje 9031008 u 2026")
        self.assertEqual(seen, ["9031008"])
        seen2 = []
        self.assertIsNone(self.fn(st_h([1], seen=seen2), "stanje u 2026"))
        self.assertEqual(seen2, [])

    def test_excluded_words(self):
        self.assertIsNone(self.fn(st_h([1]), "ima li pdv1 na stanju".replace("pdv1", "pdv")))

    def test_negatives(self):
        self.assertIsNone(self.fn(st_h([1], biz=False), "ima li AB123"))
        self.assertIsNone(self.fn(st_h([1], allowed=False), "ima li AB123"))
        self.assertIsNone(self.fn(st_h([1]), "AB123"))  # no stock keyword
        self.assertIsNone(self.fn(st_h([]), "ima li AB123"))  # no rows
        self.assertIsNone(self.fn(st_h([1]), None))

    def test_error_swallowed(self):
        h = st_h([1])

        def bad(c):
            raise RuntimeError

        h._artikal_full = bad
        self.assertIsNone(self.fn(h, "ima li AB123"))

    def test_eager_attribute_error(self):
        h = st_h()
        for a in ("_artikal_full", "_artikal_say", "_biz_fp_allowed", "_business_signal",
                  "_folda", "_re", "_typo_fix"):
            with self.subTest(a=a):
                with self.assertRaises(AttributeError):
                    self.fn(noattr(h, a), "x")


# ---------------- windows ----------------
def win_h(res=None, off=False, local=True, hits=(), exc=None, calls=None):
    calls = calls if calls is not None else []

    def hc(cmd, timeout=None):
        calls.append(("hc", cmd, timeout))
        if exc:
            raise exc
        return res

    def fleet_hc(node, cmd, timeout=None):
        calls.append(("fleet", node, cmd, timeout))
        if exc:
            raise exc
        return res

    return H(
        IS_SELF_localnode=True,
        _SELF_HOSTNAME="selfhost",
        _canon_node_name=lambda n: str(n).lower(),
        _fastpath_off=lambda: off,
        _folda=folda,
        _is_local_target=lambda n: local,
        _re=re,
        _windows_names=lambda r: list((r or {}).get("windows", [])) if isinstance(r, dict) else [],
        fleet_hc=fleet_hc,
        hc=hc,
        node_hits=lambda t: list(hits),
        time=_time,
    )


class TestWindows(unittest.TestCase):
    fn = staticmethod(F["try_fast_windows"])

    def test_success_local(self):
        calls = []
        r = self.fn(win_h({"windows": ["A", "B"]}, calls=calls), "lista prozora")
        self.assertTrue(r["ok"])
        self.assertEqual(r["node"], "localnode")
        self.assertEqual(r["windows"], ["A", "B"])
        self.assertIn("(2)", r["say"])
        self.assertEqual(calls, [("hc", "windows", 10)])
        self.assertEqual(r["trajectory"][0]["args"], {"host": "localnode", "cmd": "windows"})

    def test_remote_node(self):
        calls = []
        r = self.fn(win_h({"windows": ["A"]}, local=False, hits=["Kuca"], calls=calls), "windows kuca")
        self.assertEqual(r["node"], "kuca")
        self.assertEqual(calls, [("fleet", "kuca", "windows", 10)])

    def test_truncates_to_25(self):
        r = self.fn(win_h({"windows": ["w%d" % i for i in range(40)]}), "windows")
        self.assertEqual(len(r["windows"]), 25)
        self.assertIn("(40)", r["say"])

    def test_empty_ok(self):
        r = self.fn(win_h({"ok": True, "windows": []}), "windows")
        self.assertTrue(r["ok"])
        self.assertIn("nema otvorenih prozora", r["say"])

    def test_error_response(self):
        r = self.fn(win_h({"ok": False, "err": "nope"}), "windows")
        self.assertFalse(r["ok"])
        self.assertEqual(r["err"], "nope")
        r = self.fn(win_h({"ok": False}), "windows")
        self.assertIn("timeout 10s", r["err"])

    def test_hc_exception(self):
        r = self.fn(win_h(exc=RuntimeError("down")), "windows")
        self.assertFalse(r["ok"])
        self.assertEqual(r["err"], "down")
        self.assertEqual(r["windows"], [])

    def test_negatives(self):
        self.assertIsNone(self.fn(win_h({}, off=True), "windows"))
        self.assertIsNone(self.fn(win_h({}), "zdravo"))
        self.assertIsNone(self.fn(win_h({}), "otvori prozor"))
        self.assertIsNone(self.fn(win_h({}), "prikazi prozore"))
        self.assertIsNone(self.fn(win_h({}), None))

    def test_self_hostname_when_not_localnode(self):
        h = win_h({"windows": ["A"]})
        h.IS_SELF_localnode = False
        self.assertEqual(self.fn(h, "windows")["node"], "selfhost")

    def test_eager_attribute_error(self):
        h = win_h()
        for a in ("IS_SELF_localnode", "_SELF_HOSTNAME", "_canon_node_name", "_fastpath_off", "_folda",
                  "_is_local_target", "_re", "_windows_names", "fleet_hc", "hc", "node_hits", "time"):
            with self.subTest(a=a):
                with self.assertRaises(AttributeError):
                    self.fn(noattr(h, a), "x")


if __name__ == "__main__":
    unittest.main()
