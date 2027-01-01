"""Batch 112 group B: wrapper forwarding (static, via AST) + package function behavior with fakes/temp dirs."""
import ast
import inspect
import json
import os
import re
import sys
import tempfile
import threading
import time
import types
import unittest
from importlib import import_module
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
HARNESS_SRC = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
HARNESS_TREE = ast.parse(HARNESS_SRC)

SPECS = {
    "_sc_p12_doc": "gama_core.tools.sc_p12_doc",
    "_ui_tabs_purge_sid": "gama_core.runtime.ui_tabs_purge_sid",
    "checkpoint_create": "gama_core.storage.checkpoint_create",
    "_dev_parse_diags": "gama_core.tools.dev_parse_diags",
    "_evlog_read": "gama_core.storage.evlog_read",
    "_hc_news_answer": "gama_core.integrations.hc_news_answer",
    "_manifest_stats": "gama_core.runtime.manifest_stats",
    "_policy_rules_action": "gama_core.security.policy_rules_action",
    "try_fast_file_count": "gama_core.fastpath.try_fast_file_count",
    "try_fast_log_analysis": "gama_core.fastpath.try_fast_log_analysis",
    "try_fast_node_online": "gama_core.fastpath.try_fast_node_online",
    "_ck_resume_text": "gama_core.storage.ck_resume_text",
    "_nt4_vault_key": "gama_core.tools.nt4_vault_key",
    "_read_before_edit": "gama_core.validation.read_before_edit",
    "_ct_index_put": "gama_core.storage.ct_index_put",
}


def fn(name):
    return getattr(import_module(SPECS[name]), name)


def H(**kw):
    return types.SimpleNamespace(**kw)


def top_def(name):
    for n in HARNESS_TREE.body:
        if isinstance(n, ast.FunctionDef) and n.name == name:
            return n
    raise AssertionError("wrapper not found: " + name)


class TestWrappers(unittest.TestCase):
    def test_import_lines_present(self):
        for name, mod in SPECS.items():
            pat = "from %s import %s as %s_core" % (mod, name, name)
            self.assertIn(pat, HARNESS_SRC, name)

    def test_wrapper_forwarding_and_defaults(self):
        for name in SPECS:
            node = top_def(name)
            src = ast.get_source_segment(HARNESS_SRC, node)
            calls = []
            ns = {"sys": types.SimpleNamespace(modules={"__main__": "HARNESS"}), "__name__": "__main__"}
            ns[name + "_core"] = lambda *a, _n=name, **k: calls.append((_n, a, k)) or "R"
            exec(compile(src, "<w>", "exec"), ns)
            w = ns[name]
            pparams = list(inspect.signature(fn(name)).parameters.values())[1:]  # drop harness
            wparams = list(inspect.signature(w).parameters.values())
            self.assertEqual([p.name for p in pparams], [p.name for p in wparams], name)
            self.assertEqual([p.default for p in pparams], [p.default for p in wparams], name)
            n_req = sum(1 for p in pparams if p.default is inspect.Parameter.empty)
            self.assertEqual(w(*range(n_req)), "R")
            _, a, k = calls[-1]
            self.assertEqual(a[0], "HARNESS", name)
            self.assertEqual(list(a[1:]), list(range(n_req)), name)
            for p in pparams[n_req:]:
                if p.name in k:
                    self.assertEqual(k[p.name], p.default, name)

    def test_wrapper_passes_overrides(self):
        cases = {
            "checkpoint_create": (("lbl",), {}, ("HM",), {"label": "lbl"}),
            "_evlog_read": (("s",), {"since": 3, "limit": 9}, ("HM", "s"), {"since": 3, "limit": 9}),
            "_manifest_stats": ((), {"days": 2, "limit": 5}, ("HM",), {"days": 2, "limit": 5}),
            "_dev_parse_diags": (("t",), {"tool": "x"}, ("HM", "t"), {"tool": "x"}),
            "_sc_p12_doc": (("t",), {"raw": "r"}, ("HM", "t"), {"raw": "r"}),
            "_policy_rules_action": (("tl",), {"args": {"a": 1}}, ("HM", "tl"), {"args": {"a": 1}}),
        }
        for name, (a, k, ea, ek) in cases.items():
            calls = []
            ns = {"sys": types.SimpleNamespace(modules={"__main__": "HM"}), "__name__": "__main__",
                  name + "_core": lambda *x, **y: calls.append((x, y)) or 1}
            exec(ast.get_source_segment(HARNESS_SRC, top_def(name)), ns)
            ns[name](*a, **k)
            self.assertEqual(calls[-1], (ea, ek), name)

    def test_try_fast_wrappers_have_no_own_gate(self):
        for name in ("try_fast_file_count", "try_fast_log_analysis", "try_fast_node_online"):
            src = ast.get_source_segment(HARNESS_SRC, top_def(name))
            self.assertNotIn("_external_profile", src, name)
            self.assertNotIn("_fastpath_off", src, name)
            self.assertNotIn("_fastpath_explicit_off", src, name)
            self.assertIn("sys.modules[__name__]", src, name)

    def test_external_profile_gate_lives_at_call_site(self):
        # external-profile fastpath gate overrides in the dispatcher, not in wrappers
        src = HARNESS_SRC + "\n" + (ROOT / "gama_core" / "web" / "post_impl.py").read_text(encoding="utf-8")
        self.assertRegex(src, r"if \(not _external_profile\(\)\) and out is None and \(not _fastpath_explicit_off\(\)\)")
        self.assertIn("_dfn in (try_fast_csv_report, try_fast_git_inspect, try_fast_log_analysis,", src)

    def test_signatures(self):
        self.assertEqual(str(inspect.signature(fn("checkpoint_create"))), "(harness, label='')")
        self.assertEqual(str(inspect.signature(fn("_evlog_read"))), "(harness, sid, since=0, limit=200)")
        self.assertEqual(str(inspect.signature(fn("_manifest_stats"))), "(harness, days=7, limit=500)")
        self.assertEqual(str(inspect.signature(fn("_dev_parse_diags"))), "(harness, text, tool='')")
        self.assertEqual(str(inspect.signature(fn("_sc_p12_doc"))), "(harness, t, raw=None)")
        self.assertEqual(str(inspect.signature(fn("_policy_rules_action"))), "(harness, tool, args=None)")
        self.assertEqual(str(inspect.signature(fn("_hc_news_answer"))), "(harness)")
        self.assertEqual(str(inspect.signature(fn("_nt4_vault_key"))), "(harness)")


class TestScP12Doc(unittest.TestCase):
    def mk(self, result=None, exc=None):
        calls = []

        def call(name, args):
            calls.append((name, args))
            if exc:
                raise exc
            return result

        return H(_SC_P12_RE=re.compile(r"\b(?:napravi|generisi|kreiraj)\s+(?:mi\s+)?(word|pdf|sliku|dokument)\b", re.I),
                 _re=re, _sc_call=call, _sc_file_from_result=lambda r, k: "/tmp/%s.bin" % k), calls

    def test_no_match(self):
        h, calls = self.mk({"ok": True})
        self.assertIsNone(fn("_sc_p12_doc")(h, "zdravo svijete"))
        self.assertEqual(calls, [])

    def test_image(self):
        h, calls = self.mk({"ok": True})
        r = fn("_sc_p12_doc")(h, "napravi mi sliku o macki")
        self.assertEqual(calls, [("image", {"prompt": "macki"})])
        self.assertEqual(r, {"say": "Slika: macki", "file": "/tmp/img.bin", "draft": True, "doc_kind": "sliku"})

    def test_image_negative(self):
        f = fn("_sc_p12_doc")
        h, calls = self.mk({"ok": True})
        self.assertIsNone(f(h, "napravi sliku"))  # topic too short
        self.assertEqual(calls, [])
        self.assertIsNone(f(self.mk({"ok": False})[0], "napravi sliku o macki"))
        self.assertIsNone(f(self.mk("nije dict")[0], "napravi sliku o macki"))
        self.assertIsNone(f(self.mk(exc=RuntimeError("x"))[0], "napravi sliku o macki"))

    def test_pdf_and_word(self):
        f = fn("_sc_p12_doc")
        h, calls = self.mk({"ok": True, "say": "gotovo"})
        r = f(h, "napravi pdf o izvjestaju")
        self.assertEqual(calls[-1][0], "make_pdf")
        self.assertEqual(calls[-1][1]["title"], "Izvjestaju")
        self.assertEqual(calls[-1][1]["paras"][0], "Nacrt dokumenta: izvjestaju.")
        self.assertEqual(r["say"], "gotovo")
        self.assertEqual(r["doc_kind"], "pdf")
        self.assertEqual(r["file"], "/tmp/doc.bin")
        self.assertTrue(r["draft"])
        r = f(h, "kreiraj word za ponudu")
        self.assertEqual(calls[-1][0], "make_doc")
        self.assertEqual(calls[-1][1]["kind"], "docx")
        self.assertEqual(r["title"], "Ponudu")

    def test_empty_topic_and_long_title(self):
        f = fn("_sc_p12_doc")
        h, calls = self.mk({"ok": True})
        r = f(h, "generisi dokument")
        self.assertEqual(r["title"], "Dokument")
        self.assertEqual(calls[-1][1]["paras"], ["Nacrt dokumenta."])
        self.assertIn("Nacrt dokumenta: **Dokument**", r["say"])
        f(h, "napravi pdf o " + "x" * 200)
        self.assertEqual(len(calls[-1][1]["title"]), 80)

    def test_doc_failures(self):
        f = fn("_sc_p12_doc")
        self.assertIsNone(f(self.mk({"ok": False})[0], "napravi pdf o x"))
        self.assertIsNone(f(self.mk(exc=OSError())[0], "napravi pdf o x"))
        self.assertIsNone(f(self.mk(None)[0], "napravi word o x"))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            fn("_sc_p12_doc")(H(_re=re), "napravi pdf")


class TestUiTabsPurge(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.fp = os.path.join(self.td.name, "tabs.json")
        self.h = H(_UI_TABS_FILE=self.fp, _UI_TABS_LOCK=threading.Lock(), json=json, os=os)

    def test_purge_and_active_reassign(self):
        Path(self.fp).write_text(json.dumps({
            "u1": {"tabs": ["a", "b", "c"], "active": "c"},
            "u2": {"tabs": ["c"], "active": "c"},
            "u3": {"tabs": ["a"], "active": "a"},
            "bad": "x"}))
        self.assertIsNone(fn("_ui_tabs_purge_sid")(self.h, "c"))
        d = json.loads(Path(self.fp).read_text())
        self.assertEqual(d["u1"], {"tabs": ["a", "b"], "active": "b"})
        self.assertEqual(d["u2"], {"tabs": [], "active": ""})
        self.assertEqual(d["u3"], {"tabs": ["a"], "active": "a"})
        self.assertEqual(d["bad"], "x")
        self.assertFalse(os.path.exists(self.fp + ".tmp"))

    def test_noop_cases(self):
        f = fn("_ui_tabs_purge_sid")
        f(self.h, "a")  # file missing
        self.assertFalse(os.path.exists(self.fp))
        Path(self.fp).write_text('{"u":{"tabs":["a"],"active":"a"}}')
        before = os.stat(self.fp).st_mtime_ns
        f(self.h, "")
        f(self.h, None)
        f(self.h, "zzz")
        self.assertEqual(os.stat(self.fp).st_mtime_ns, before)
        Path(self.fp).write_text("not json")
        f(self.h, "a")  # swallowed
        self.assertEqual(Path(self.fp).read_text(), "not json")
        Path(self.fp).write_text("[1]")
        f(self.h, "a")
        self.assertEqual(Path(self.fp).read_text(), "[1]")

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            fn("_ui_tabs_purge_sid")(H(_UI_TABS_FILE=self.fp), "a")


class TestCheckpointCreate(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.work = os.path.join(self.td.name, "work")
        os.makedirs(self.work)
        Path(self.work, "a.txt").write_text("hello")
        self.ck = os.path.join(self.td.name, "ck")
        self.h = H(CHECK_DIR=self.ck, WORKDIR=self.work, os=os, time=time)

    def test_create_with_label(self):
        r = fn("checkpoint_create")(self.h, "mylabel")
        self.assertTrue(r["ok"], r)
        self.assertTrue(r["id"].startswith("ck_") and r["id"].endswith(".tar.gz"))
        self.assertGreater(r["bytes"], 0)
        self.assertEqual(r["err"], "")
        self.assertEqual(Path(self.ck, r["id"] + ".label").read_text(), "mylabel")

    def test_throttle_auto(self):
        os.makedirs(self.ck)
        p = Path(self.ck, "ck_20200101_000000.tar.gz")
        p.write_bytes(b"12345")
        r = fn("checkpoint_create")(self.h, "auto_x")
        self.assertEqual(r, {"ok": True, "id": "ck_20200101_000000.tar.gz", "bytes": 5,
                             "label": "auto_x", "throttled": True})
        old = time.time() - 1000
        os.utime(p, (old, old))
        r = fn("checkpoint_create")(self.h, "auto_x")
        self.assertNotIn("throttled", r)
        self.assertTrue(r["ok"], r)

    def test_retention_keeps_20(self):
        os.makedirs(self.ck)
        for i in range(25):
            Path(self.ck, "ck_0000%02d.tar.gz" % i).write_bytes(b"x")
        r = fn("checkpoint_create")(self.h, "")
        self.assertTrue(r["ok"], r)
        left = [x for x in os.listdir(self.ck) if x.endswith(".tar.gz")]
        self.assertEqual(len(left), 20)
        self.assertIn(r["id"], left)
        self.assertFalse(os.path.exists(os.path.join(self.ck, r["id"] + ".label")))

    def test_error(self):
        blocker = os.path.join(self.td.name, "blocker")
        Path(blocker).write_text("f")
        h = H(CHECK_DIR=os.path.join(blocker, "sub"), WORKDIR=self.work, os=os, time=time)
        r = fn("checkpoint_create")(h, "x")
        self.assertFalse(r["ok"])
        self.assertTrue(r["err"].startswith("checkpoint: "))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            fn("checkpoint_create")(H(CHECK_DIR="/x", WORKDIR="/y", os=os), "")


class TestDevParseDiags(unittest.TestCase):
    def mk(self, cap=200):
        return H(_DEV_DIAG_CAP=cap, _re=re,
                 _DEV_DIAG_RE=re.compile(r"^(?P<f>.+?):(?P<l>\d+)(?::(?P<c>\d+))?\s*[-:]?\s*(?:(?P<sev>error|warning|note|info)\b)?[:\s]*(?P<m>.+)$", re.I),
                 _DEV_DIAG_TSC=re.compile(r"^(?P<f>.+?)\((?P<l>\d+),(?P<c>\d+)\):\s*(?P<sev>error|warning)\s+(?P<m>.+)$", re.I))

    def test_basic(self):
        f = fn("_dev_parse_diags")
        r = f(self.mk(), "a.py:10:5: error: bad thing\nb/c.py:3: warning: meh\nd.py:7:1: note: fyi", tool="ruff")
        self.assertEqual(r[0], {"file": "a.py", "line": 10, "col": 5, "sev": "error", "msg": "bad thing", "tool": "ruff"})
        self.assertEqual((r[1]["sev"], r[1]["col"], r[1]["line"]), ("warning", None, 3))
        self.assertEqual(r[2]["sev"], "info")

    def test_tsc_and_code_severity(self):
        f = fn("_dev_parse_diags")
        r = f(self.mk(), "src/a.ts(3,4): error TS2322 nope\nx.py:2:1: E501 too long\nx.py:3:1: W291 trailing")
        self.assertEqual((r[0]["file"], r[0]["line"], r[0]["col"], r[0]["sev"]), ("src/a.ts", 3, 4, "error"))
        self.assertEqual(r[1]["sev"], "error")
        self.assertEqual(r[2]["sev"], "info")

    def test_filters_dedupe_cap(self):
        f = fn("_dev_parse_diags")
        h = self.mk()
        self.assertEqual(f(h, None), [])
        self.assertEqual(f(h, ""), [])
        self.assertEqual(f(h, "foo:3: bar"), [])  # not a path
        self.assertEqual(f(h, "Traceback.py:3: x"), [])
        self.assertEqual(f(h, "no match here"), [])
        self.assertEqual(f(h, "a.py:1:1: error: " + "x" * 700), [])
        self.assertEqual(len(f(h, "a.py:1:1: error: m\na.py:1:1: error: m")), 1)
        r = f(self.mk(cap=2), "\n".join("a.py:%d:1: error: m" % i for i in range(1, 6)))
        self.assertEqual([d["line"] for d in r], [1, 2])
        self.assertEqual(len(f(h, "a.py:1: error: " + "y" * 500)[0]["msg"]), 400)

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            fn("_dev_parse_diags")(H(_re=re), "x")


class TestEvlogRead(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.fp = os.path.join(self.td.name, "ev.jsonl")
        self.h = H(_evlog_path=lambda sid: self.fp, _sid_ok=lambda s: s != "bad", json=json, os=os)

    def test_read(self):
        Path(self.fp).write_text('{"a":1}\n\nnot json\n{"b":2}\n[1]\n')
        ev, last, total = fn("_evlog_read")(self.h, "s1")
        self.assertEqual(ev, [{"a": 1, "seq": 1}, {"b": 2, "seq": 4}])
        self.assertEqual((last, total), (5, 5))
        ev, _, _ = fn("_evlog_read")(self.h, "s1", since=1)
        self.assertEqual(ev, [{"b": 2, "seq": 4}])
        ev, _, _ = fn("_evlog_read")(self.h, "s1", since="x")
        self.assertEqual(len(ev), 2)

    def test_limit(self):
        Path(self.fp).write_text("".join('{"i":%d}\n' % i for i in range(10)))
        f = fn("_evlog_read")
        self.assertEqual([e["i"] for e in f(self.h, "s", limit=3)[0]], [7, 8, 9])
        self.assertEqual(len(f(self.h, "s", limit=-5)[0]), 1)
        self.assertEqual(len(f(self.h, "s", limit=0)[0]), 10)  # falsy -> 200
        self.assertEqual(len(f(self.h, "s", limit="zz")[0]), 10)
        self.assertEqual(len(f(self.h, "s", limit=99999)[0]), 10)

    def test_negative(self):
        f = fn("_evlog_read")
        self.assertEqual(f(self.h, ""), ([], 0, 0))
        self.assertEqual(f(self.h, None), ([], 0, 0))
        self.assertEqual(f(self.h, "bad"), ([], 0, 0))
        self.assertEqual(f(self.h, "ok"), ([], 0, 0))  # file missing
        h = H(_evlog_path=lambda s: 1 / 0, _sid_ok=lambda s: True, json=json, os=os)
        self.assertEqual(f(h, "ok"), ([], 0, 0))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            fn("_evlog_read")(H(_evlog_path=None, json=json, os=os), "s")


class TestHcNewsAnswer(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.old = os.getcwd()
        os.chdir(self.td.name)
        self.addCleanup(os.chdir, self.old)
        os.makedirs("workspace")
        self.h = H(_re=re, os=os, time=time, socket=types.SimpleNamespace(gethostname=lambda: "host1"))

    def test_today_files_and_caps(self):
        Path("workspace/gama_hc_daemon.py").write_text('_HC_CAPS = [\n "a_b", "c1",\n "Bad"]\n')
        Path("workspace/gama_hc_core.py").write_text("x" * 2048)
        r = fn("_hc_news_answer")(self.h)
        self.assertTrue(r["ok"])
        self.assertEqual(r["fastpath"], "hc-news")
        self.assertIn("host1", r["say"])
        self.assertIn("Danas izmijenjeno", r["say"])
        self.assertIn("gama_hc_core.py", r["say"])
        self.assertIn("2.0 KB", r["say"])
        self.assertIn("HC podrzava 2 komandi.", r["say"])

    def test_no_files(self):
        r = fn("_hc_news_answer")(self.h)
        self.assertIn("Nema HC fajlova izmijenjenih danas.", r["say"])
        self.assertNotIn("podrzava", r["say"])

    def test_old_files_not_today(self):
        p = Path("workspace/gama_fleet_most.py")
        p.write_text("x")
        old = time.time() - 10 * 86400
        os.utime(p, (old, old))
        self.assertIn("Nema HC fajlova", fn("_hc_news_answer")(self.h)["say"])

    def test_error_returns_none_and_bad_harness(self):
        h = H(_re=re, os=os, time=time, socket=types.SimpleNamespace(gethostname=lambda: 1 / 0))
        self.assertIsNone(fn("_hc_news_answer")(h))
        with self.assertRaises(AttributeError):
            fn("_hc_news_answer")(H(_re=re, os=os, time=time))


class TestManifestStats(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.h = H(DATA_DIR=self.td.name, json=json, os=os, time=time)
        self.dir = os.path.join(self.td.name, "out", "manifests")

    def put(self, name, d):
        os.makedirs(self.dir, exist_ok=True)
        Path(self.dir, name).write_text(d if isinstance(d, str) else json.dumps(d))

    def test_missing_dir(self):
        self.assertEqual(fn("_manifest_stats")(self.h), {"ok": True, "count": 0, "runs": []})

    def test_aggregate(self):
        now = time.time()
        self.put("1.json", {"ts": now, "ok": True, "steps": 4, "ms": 100, "model": "m1", "tools": ["a", "b"], "cost_usd": 0.5, "text": "hi"})
        self.put("2.json", {"ts": now, "ok": False, "steps": 2, "ms": 300, "model": "m1", "tools": ["a"], "cost_usd": 0.25})
        self.put("3.json", {"ts": now - 30 * 86400, "ok": True})  # too old
        self.put("4.json", "garbage")
        self.put("5.txt", {"ts": now})
        r = fn("_manifest_stats")(self.h)
        self.assertTrue(r["ok"])
        self.assertEqual((r["count"], r["ok_count"], r["ok_rate"]), (2, 1, 0.5))
        self.assertEqual(r["avg_steps"], 3.0)
        self.assertEqual(r["avg_ms"], 200)
        self.assertEqual(r["cost_usd_total"], 0.75)
        self.assertEqual(r["models"], {"m1": 2})
        self.assertEqual(r["top_tools"], {"a": 2, "b": 1})
        self.assertEqual(len(r["recent"]), 2)
        self.assertEqual(r["recent"][0]["text"], "hi")

    def test_days_limit_empty(self):
        now = time.time()
        self.put("1.json", {"ts": now - 3 * 86400, "ok": True})
        self.put("2.json", {"ts": now, "ok": True})
        f = fn("_manifest_stats")
        self.assertEqual(f(self.h, days=1)["count"], 1)
        self.assertEqual(f(self.h, days=7)["count"], 2)
        self.assertEqual(f(self.h, days=7, limit=1)["count"], 1)  # last file only
        self.assertEqual(f(self.h, days=0)["count"], 1)  # min 1 day
        r = f(self.h, days=1, limit=0) if False else None
        self.put("9.json", {"ts": now - 5 * 86400})
        e = fn("_manifest_stats")(H(DATA_DIR=self.td.name, json=json, os=os, time=time), days=1)
        self.assertEqual(e["count"], 1)

    def test_no_rows_rates_none(self):
        self.put("1.json", {"ts": 1})
        r = fn("_manifest_stats")(self.h)
        self.assertEqual(r["count"], 0)
        self.assertIsNone(r["ok_rate"])
        self.assertIsNone(r["avg_steps"])
        self.assertIsNone(r["avg_ms"])

    def test_error_and_bad_harness(self):
        self.put("1.json", {"ts": time.time()})
        r = fn("_manifest_stats")(self.h, days="abc")
        self.assertFalse(r["ok"])
        self.assertTrue(r["err"])
        with self.assertRaises(AttributeError):
            fn("_manifest_stats")(H(DATA_DIR="/x", json=json, os=os))


class TestPolicyRulesAction(unittest.TestCase):
    def mk(self, rules, raises=False):
        import fnmatch

        def load():
            if raises:
                raise RuntimeError("x")
            return {"rules": rules}

        return H(_policy_load=load, _policy_first_string=lambda a: str((a or {}).get("cmd", "")),
                 _tool_canon=lambda t: str(t).lower(), fnmatch=fnmatch)

    def test_none_cases(self):
        f = fn("_policy_rules_action")
        self.assertIsNone(f(self.mk([]), "run"))
        self.assertIsNone(f(self.mk([{"tool": "fs_write", "decision": "deny"}]), "run"))
        self.assertIsNone(f(self.mk([{"tool": "run", "decision": "deny"}], raises=True), "run"))
        self.assertIsNone(f(self.mk([{"tool": "run", "pattern": "git *", "decision": "deny"}]), "run", {"cmd": "ls"}))
        self.assertIsNone(f(self.mk([{"tool": "", "decision": "deny"}]), "run"))

    def test_decisions(self):
        f = fn("_policy_rules_action")
        self.assertEqual(f(self.mk([{"tool": "run", "decision": "deny"}]), "run"),
                         {"action": "deny", "rule": "rule:run:*", "tool": "run"})
        self.assertEqual(f(self.mk([{"tool": "run", "decision": "ask"}]), "run"),
                         {"action": "ask", "rule": "rule:run:*", "tool": "run", "needs_approval": True})
        self.assertEqual(f(self.mk([{"tool": "run", "decision": "ALLOW"}]), "run"),
                         {"action": "allow", "rule": "rule:run:*", "tool": "run"})

    def test_priority_deny_over_ask_over_allow(self):
        rules = [{"tool": "run", "decision": "allow"}, {"tool": "run", "decision": "ask"}, {"tool": "run", "decision": "deny"}]
        f = fn("_policy_rules_action")
        self.assertEqual(f(self.mk(rules), "run")["action"], "deny")
        self.assertEqual(f(self.mk(rules[:2]), "run")["action"], "ask")

    def test_alias_glob_pattern(self):
        f = fn("_policy_rules_action")
        self.assertEqual(f(self.mk([{"tool": "bash", "decision": "deny"}]), "run")["action"], "deny")
        self.assertEqual(f(self.mk([{"tool": "edit", "decision": "ask"}]), "fs_edit")["action"], "ask")
        self.assertEqual(f(self.mk([{"tool": "fs_*", "decision": "deny"}]), "fs_write")["action"], "deny")
        r = f(self.mk([{"tool": "run", "pattern": "RM -RF*", "decision": "deny"}]), "run", {"cmd": "rm -rf /tmp/x"})
        self.assertEqual(r, {"action": "deny", "rule": "rule:run:RM -RF*", "tool": "run"})
        self.assertIsNone(f(self.mk([{"tool": "run", "pattern": "rm*", "decision": "deny"}]), "run", None))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            fn("_policy_rules_action")(H(_policy_load=lambda: {}), "run")


class TestTryFastFileCount(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.logs = []
        self.h = H(_fs_ok=lambda p, create=False: p if p.startswith(self.td.name) else None,
                   _re=re, log=self.logs.append, os=os)

    def ask(self, content, unit="linija", raw=None):
        p = os.path.join(self.td.name, "f.txt")
        if raw is None:
            Path(p).write_text(content, encoding="utf-8")
        else:
            Path(p).write_bytes(raw)
        return fn("try_fast_file_count")(self.h, "koliko %s ima %s" % (unit, p))

    def test_lines(self):
        self.assertIn("**2 linije**", self.ask("a\nb\n")["say"])
        self.assertIn("**2 linije**", self.ask("a\nb")["say"])
        self.assertIn("**1 liniju**", self.ask("a")["say"])
        self.assertIn("**5 linija**", self.ask("1\n2\n3\n4\n5\n")["say"])
        self.assertIn("**11 linija**", self.ask("x\n" * 11)["say"])
        self.assertIn("**0 linija**", self.ask("")["say"])
        r = self.ask("a\nb\n", unit="redova")
        self.assertTrue(r["verified"])
        self.assertEqual((r["fastpath"], r["engine"], r["steps"]), ("file_count", "file_io", 1))
        self.assertEqual(r["trajectory"][0]["tool"], "fs_read")
        self.assertTrue(self.logs[-1].startswith("FILE_COUNT_FAST_V1"))

    def test_words_bytes_chars(self):
        self.assertIn("**3 riječi**", self.ask("a b c", unit="riječi")["say"])
        self.assertIn("**1 riječ**", self.ask("a", unit="rijeci")["say"])
        self.assertIn("**4 bajta**", self.ask("", unit="bajtova", raw=b"abcd")["say"])
        self.assertIn("**1 znak**", self.ask("č", unit="znakova")["say"])
        self.assertIn("**2 bajta**", self.ask("", unit="bajtova", raw=b"\xc4\x8d")["say"])

    def test_missing_and_outside(self):
        f = fn("try_fast_file_count")
        p = os.path.join(self.td.name, "nope.txt")
        r = f(self.h, "koliko linija ima %s" % p)
        self.assertIn("does not exist", r["say"])
        self.assertNotIn("verified", r)
        r = f(self.h, "koliko linija ima /etc/passwd")
        self.assertIn("does not exist", r["say"])

    def test_none_cases(self):
        f = fn("try_fast_file_count")
        self.assertIsNone(f(self.h, None))
        self.assertIsNone(f(self.h, "koliko linija ima fajl"))  # no slash
        self.assertIsNone(f(self.h, "hello /x"))  # too short / no match
        self.assertIsNone(f(self.h, "ko je /tmp/abc.txt?"))
        self.assertIsNone(f(self.h, "koliko linija ima /" + "a" * 250))
        self.assertIsNone(f(H(_fs_ok=lambda *a, **k: 1 / 0, _re=re, log=print, os=os), "koliko linija ima /tmp/a.txt"))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            fn("try_fast_file_count")(H(_re=re), "x")


class TestTryFastLogAnalysis(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.log = os.path.join(self.td.name, "app.log")
        self.off = False
        self.h = H(_fastpath_explicit_off=lambda: self.off, _re=re, os=os, time=time)

    def q(self, suffix=" koliko ERROR linija, top E#### i jedan request_id"):
        return fn("try_fast_log_analysis")(self.h, "U %s" % self.log + suffix)

    def test_success(self):
        Path(self.log).write_text(
            "INFO ok\nERROR E1001 req-abcdef01 fail\nERROR E1001 again\nERROR E2002 x\nERROR no code\n")
        r = self.q()
        self.assertTrue(r["ok"])
        self.assertEqual(r["fastpath"], "log_analysis")
        self.assertEqual(r["counts"], {"errors": 4, "top_code": "E1001", "top_count": 2, "request_id": "req-abcdef01"})
        self.assertIn("Ukupno ERROR linija: 4", r["say"])
        self.assertIn("req-abcdef01", r["say"])

    def test_no_request_id(self):
        Path(self.log).write_text("ERROR E3003 x\n")
        self.assertEqual(self.q()["counts"]["request_id"], "")
        self.assertIn("(nema)", self.q()["say"])

    def test_gate_and_negative(self):
        Path(self.log).write_text("ERROR E3003 x\n")
        self.off = True
        self.assertIsNone(self.q())
        self.off = False
        f = fn("try_fast_log_analysis")
        self.assertIsNone(f(self.h, "x" * 801))
        self.assertIsNone(f(self.h, None))
        self.assertIsNone(f(self.h, "pogledaj %s error request_id" % self.log.replace(".log", ".txt")))
        self.assertIsNone(f(self.h, "pogledaj %s request_id" % self.log))  # no 'error'
        self.assertIsNone(f(self.h, "pogledaj %s error" % self.log))  # no request_id/E####
        self.assertIsNone(f(self.h, "pogledaj /nonexistent/x.log error request_id"))
        Path(self.log).write_text("ERROR without codes\n")
        self.assertIsNone(self.q())
        Path(self.log).write_text("INFO only\n")
        self.assertIsNone(self.q())

    def test_bad_harness_eager(self):
        with self.assertRaises(AttributeError):
            fn("try_fast_log_analysis")(H(_re=re, os=os, time=time), "x")
        with self.assertRaises(AttributeError):
            fn("try_fast_log_analysis")(H(_fastpath_explicit_off=lambda: False, _re=re, os=os), "x")


class TestTryFastNodeOnline(unittest.TestCase):
    def mk(self, ret=None, exc=None, hits=("workstation",)):
        calls = []

        def hc(n, cmd, timeout=0):
            calls.append((n, cmd, timeout))
            if exc:
                raise exc
            return ret

        return H(_re=re, fleet_hc=hc, node_hits=lambda t: list(hits), time=time), calls

    def test_online(self):
        h, calls = self.mk({"ok": True, "out": {"host": "ws1", "os": "Win", "via": "ssh"}})
        r = fn("try_fast_node_online")(h, "je li workstation online")
        self.assertEqual(calls, [("workstation", "who", 12)])
        self.assertIn("**online**", r["say"])
        self.assertIn("`ws1`", r["say"])
        self.assertIn("veza: ssh", r["say"])
        self.assertTrue(r["verified"])
        self.assertEqual(r["fastpath"], "node_online")
        self.assertTrue(r["trajectory"][0]["ok"])

    def test_offline_and_errors(self):
        f = fn("try_fast_node_online")
        h, _ = self.mk({"ok": False, "err": "timeout"})
        r = f(h, "da li je workstation online")
        self.assertIn("**is not available** — timeout", r["say"])
        self.assertFalse(r["trajectory"][0]["ok"])
        h, _ = self.mk({"ok": True, "out": {"ok": False, "err": "refused"}})
        self.assertIn("refused", f(h, "je li workstation online")["say"])
        h, _ = self.mk(None)
        self.assertIn("bez odgovora", f(h, "je li workstation online")["say"])
        h, _ = self.mk(exc=RuntimeError("boom"))
        r = f(h, "je li workstation online")
        self.assertIn("cannot verify (boom)", r["say"])
        self.assertTrue(r["verified"])

    def test_none_cases(self):
        f = fn("try_fast_node_online")
        h, calls = self.mk({"ok": True, "out": {}})
        self.assertIsNone(f(h, None))
        self.assertIsNone(f(h, "je li workstation " + "x" * 200))
        self.assertIsNone(f(h, "koliko je sati"))
        self.assertIsNone(f(h, "je li workstation nesto"))
        self.assertEqual(f(h, "workstation online")["fastpath"], "node_online")  # 'online' bypasses first regex; hits used
        h2, calls2 = self.mk({"ok": True, "out": {}}, hits=())
        self.assertIsNone(f(h2, "je li workstation online"))
        self.assertEqual(calls2, [])

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            fn("try_fast_node_online")(H(_re=re, time=time, fleet_hc=None), "x")


class TestCkResumeText(unittest.TestCase):
    def mk(self, last=None):
        return H(_LAST_TEST=last or {}, _LAST_TEST_LOCK=threading.Lock(), os=os, time=time)

    def test_full(self):
        with tempfile.TemporaryDirectory() as td:
            ok = os.path.join(td, "ok.txt")
            Path(ok).write_text("x")
            ck = {"ts": time.time() - 125, "task": "napravi\nx", "step": 3, "sid": "s1",
                  "written": [{"path": ok, "size": 1}, {"path": os.path.join(td, "gone"), "size": 9}],
                  "last_tools": [{"tool": "t%d" % i, "arg": "a", "ok": i != 4} for i in range(6)]}
            r = fn("_ck_resume_text")(self.mk({"s1": {"cmd": "pytest", "ok": False}}), ck)
            self.assertIn("star 2 min", r)
            self.assertIn("ORIGINALNI ZADATAK: napravi x", r)
            self.assertIn("korak 3", r)
            self.assertIn("(1 B)", r)
            self.assertIn("NEDOSTAJE", r)
            self.assertIn("t5(a)", r)
            self.assertNotIn("t1(a)", r)
            self.assertIn("t4(a) FAILED", r)
            self.assertIn("ZADNJI TEST: pytest -> FAIL", r)
            self.assertTrue(r.rstrip().endswith("odgovori sa dokazom."))

    def test_empty_and_limits(self):
        f = fn("_ck_resume_text")
        r = f(self.mk(), None)
        self.assertIn("(nepoznat)", r)
        self.assertIn("nijedan fajl jos nije upisan", r)
        self.assertNotIn("ZADNJI ALATI", r)
        self.assertNotIn("ZADNJI TEST", r)
        self.assertIn("star 0 min", r)
        r = f(self.mk({"": {"cmd": "t", "ok": True}}), {"task": "T" * 5000, "step": 1})
        self.assertLessEqual(len(r), 3000)
        self.assertIn("ZADNJI TEST: t -> PASS", r)

    def test_errors(self):
        self.assertEqual(fn("_ck_resume_text")(self.mk(), {"ts": "bad"}), "")
        with self.assertRaises(AttributeError):
            fn("_ck_resume_text")(H(os=os, time=time), {})


class TestNt4VaultKey(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.envf = os.path.join(self.td.name, "h.env")
        self.old = os.environ.pop("GAMA_VAULT_KEY", None)
        self.addCleanup(self._restore)
        self.h = H(_NT4_ENVFILE=self.envf, _NT4_LCK={"key": threading.Lock()}, _env_file_set=lambda k, v: None, os=os)

    def _restore(self):
        os.environ.pop("GAMA_VAULT_KEY", None)
        if self.old is not None:
            os.environ["GAMA_VAULT_KEY"] = self.old

    def test_from_env(self):
        os.environ["GAMA_VAULT_KEY"] = "  envkey  "
        self.assertEqual(fn("_nt4_vault_key")(self.h), "envkey")
        self.assertFalse(os.path.exists(self.envf))

    def test_from_file(self):
        Path(self.envf).write_text('FOO=1\nGAMA_VAULT_KEY="filekey"\n')
        self.assertEqual(fn("_nt4_vault_key")(self.h), "filekey")
        self.assertEqual(os.environ["GAMA_VAULT_KEY"], "filekey")

    def test_generate_root_writes_file(self):
        try:
            import cryptography.fernet  # noqa: F401
        except Exception:
            self.skipTest("cryptography missing")
        Path(self.envf).write_text("A=1")  # no trailing newline
        with mock.patch.object(os, "geteuid", lambda: 0):
            k = fn("_nt4_vault_key")(self.h)
        self.assertTrue(k)
        self.assertEqual(os.environ["GAMA_VAULT_KEY"], k)
        txt = Path(self.envf).read_text()
        self.assertEqual(txt, "A=1\nGAMA_VAULT_KEY=%s\n" % k)
        self.assertEqual(os.stat(self.envf).st_mode & 0o777, 0o600)
        self.assertEqual(fn("_nt4_vault_key")(self.h), k)  # now cached in env

    def test_generate_nonroot_uses_env_file_set(self):
        try:
            import cryptography.fernet  # noqa: F401
        except Exception:
            self.skipTest("cryptography missing")
        got = []
        self.h._env_file_set = lambda k, v: got.append((k, v))
        with mock.patch.object(os, "geteuid", lambda: 1000):
            k = fn("_nt4_vault_key")(self.h)
        self.assertEqual(got, [("GAMA_VAULT_KEY", k)])
        self.assertFalse(os.path.exists(self.envf))

    def test_failure_returns_empty(self):
        with mock.patch.object(os, "geteuid", side_effect=RuntimeError("x")):
            k = fn("_nt4_vault_key")(self.h)
        # either cryptography missing or geteuid failed -> "" ; never raises
        self.assertEqual(k, "")
        self.assertNotIn("GAMA_VAULT_KEY", os.environ)

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            fn("_nt4_vault_key")(H(os=os))


class TestReadBeforeEdit(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.big = os.path.join(self.td.name, "big.py")
        Path(self.big).write_text("x" * 5000)
        self.small = os.path.join(self.td.name, "small.py")
        Path(self.small).write_text("x" * 100)
        self.logs = []
        self.read = set()
        self.h = H(_READ_ANY=self.read, _cur_sid_any=lambda: "s1", log=self.logs.append, os=os)
        self.old = os.environ.pop("GAMA_READ_BEFORE_EDIT", None)
        self.addCleanup(self._restore)

    def _restore(self):
        os.environ.pop("GAMA_READ_BEFORE_EDIT", None)
        if self.old is not None:
            os.environ["GAMA_READ_BEFORE_EDIT"] = self.old

    def test_blocks_unread_large(self):
        r = fn("_read_before_edit")(self.h, "fs_edit", {"path": self.big})
        self.assertFalse(r["ok"])
        self.assertEqual(r["blocked"], "read_before_edit")
        self.assertIn("big.py", r["err"])
        self.assertIn("5000 B", r["err"])
        self.assertTrue(self.logs[0].startswith("READ_BEFORE_EDIT_V1: blokiran fs_edit big.py"))
        self.assertEqual(fn("_read_before_edit")(self.h, "fs_write", {"file": self.big})["blocked"], "read_before_edit")

    def test_passes(self):
        f = fn("_read_before_edit")
        self.assertIsNone(f(self.h, "fs_edit", {"path": self.small}))
        self.assertIsNone(f(self.h, "fs_edit", {"path": os.path.join(self.td.name, "new.py")}))
        self.assertIsNone(f(self.h, "fs_read", {"path": self.big}))
        self.assertIsNone(f(self.h, "fs_edit", {}))
        self.assertIsNone(f(self.h, "fs_edit", None))
        self.assertIsNone(f(self.h, "fs_edit", "notdict"))
        self.read.add(("s1", os.path.abspath(self.big)))
        self.assertIsNone(f(self.h, "fs_edit", {"path": self.big}))
        self.assertIsNone(f(self.h, "multi_file_edit", {"edits": [{"path": self.big}]}))
        self.read.clear()
        self.read.add(("other", os.path.abspath(self.big)))  # other sid doesn't count
        self.assertIsNotNone(f(self.h, "fs_edit", {"path": self.big}))

    def test_realpath_read(self):
        link = os.path.join(self.td.name, "link.py")
        os.symlink(self.big, link)
        self.read.add(("s1", os.path.realpath(link)))
        self.assertIsNone(fn("_read_before_edit")(self.h, "fs_edit", {"path": link}))

    def test_multi_file_edit(self):
        f = fn("_read_before_edit")
        r = f(self.h, "multi_file_edit", {"edits": [{"path": self.small}, "junk", {"path": self.big}, {}]})
        self.assertEqual(r["blocked"], "read_before_edit")
        self.assertIsNone(f(self.h, "multi_file_edit", {"edits": []}))
        self.assertIsNone(f(self.h, "multi_file_edit", {}))

    def test_env_disable(self):
        for v in ("0", "false", "OFF", " no "):
            os.environ["GAMA_READ_BEFORE_EDIT"] = v
            self.assertIsNone(fn("_read_before_edit")(self.h, "fs_edit", {"path": self.big}), v)
        os.environ["GAMA_READ_BEFORE_EDIT"] = "1"
        self.assertIsNotNone(fn("_read_before_edit")(self.h, "fs_edit", {"path": self.big}))

    def test_boundary_4096(self):
        p = os.path.join(self.td.name, "b.py")
        Path(p).write_text("x" * 4095)
        self.assertIsNone(fn("_read_before_edit")(self.h, "fs_edit", {"path": p}))
        Path(p).write_text("x" * 4096)
        self.assertIsNotNone(fn("_read_before_edit")(self.h, "fs_edit", {"path": p}))

    def test_fail_open_and_bad_harness(self):
        h = H(_READ_ANY=self.read, _cur_sid_any=lambda: 1 / 0, log=print, os=os)
        self.assertIsNone(fn("_read_before_edit")(h, "fs_edit", {"path": self.big}))
        with self.assertRaises(AttributeError):
            fn("_read_before_edit")(H(os=os), "fs_edit", {})


class TestCtIndexPut(unittest.TestCase):
    def mk(self, items=None):
        idx = {"items": [], "dirty": False}
        saved = []
        h = H(_CT_IDX=idx, _CT_INDEX_LOCK=threading.Lock(), _ct_index_load=lambda: list(items or []),
              _ct_index_maybe_save=lambda: saved.append(1), _ct_iso=lambda ts: "ISO:%s" % ts)
        return h, idx, saved

    def test_insert(self):
        h, idx, saved = self.mk([{"id": "old", "ts": 1}])
        man = {"id": "c1", "ts": 5, "sid": "s", "tool": "fs_edit", "request_id": "r", "changed": 2,
               "files": [{"path": "/a", "existed": True, "before_sha": "b", "extra": "drop"}, {"nopath": 1}, "junk"]}
        self.assertIsNone(fn("_ct_index_put")(h, man))
        self.assertEqual([i["id"] for i in idx["items"]], ["old", "c1"])
        rec = idx["items"][1]
        self.assertEqual((rec["ts_iso"], rec["status"], rec["n_files"], rec["sid"], rec["tool"]), ("ISO:5", "pending", 1, "s", "fs_edit"))
        self.assertEqual(rec["files"][0]["path"], "/a")
        self.assertNotIn("extra", rec["files"][0])
        self.assertIsNone(rec["files"][0]["after_sha"])
        self.assertTrue(idx["dirty"])
        self.assertEqual(saved, [1])

    def test_replace_existing(self):
        h, idx, saved = self.mk([{"id": "c1", "ts": 1}, {"id": "c2", "ts": 2}])
        fn("_ct_index_put")(h, {"id": "c1", "ts": 9, "status": "done", "ts_iso": "X"})
        self.assertEqual([i["id"] for i in idx["items"]], ["c1", "c2"])
        self.assertEqual((idx["items"][0]["ts"], idx["items"][0]["status"], idx["items"][0]["ts_iso"]), (9, "done", "X"))
        self.assertEqual(idx["items"][0]["n_files"], 0)

    def test_no_id_noop(self):
        for man in (None, {}, {"id": ""}):
            h, idx, saved = self.mk()
            self.assertIsNone(fn("_ct_index_put")(h, man))
            self.assertEqual((idx["items"], idx["dirty"], saved), ([], False, []))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            fn("_ct_index_put")(H(), {"id": "x"})
        h, _, _ = self.mk()
        del h._ct_iso
        with self.assertRaises(AttributeError):
            fn("_ct_index_put")(h, {"id": "x"})


if __name__ == "__main__":
    unittest.main()
