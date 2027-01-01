"""Batch 111 group B: wrapper forwarding (static, via AST) + package function behavior with fakes."""
import ast
import collections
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

ROOT = Path(__file__).resolve().parents[2]
HARNESS_SRC = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
HARNESS_TREE = ast.parse(HARNESS_SRC)

SPECS = {
    "_cli_contract_check": "gama_core.text.cli_contract_check",
    "_numbers_from_tools_check": "gama_core.validation.numbers_from_tools_check",
    "_lg_wrap_result": "gama_core.runtime.lg_wrap_result",
    "_ponuda_item_by_name": "gama_core.business.ponuda_item_by_name",
    "_push_subs_update": "gama_core.integrations.push_subs_update",
    "_pypi_stats_tool": "gama_core.web.pypi_stats_tool",
    "_ans_cache_ok": "gama_core.runtime.ans_cache_ok",
    "expert": "gama_core.llm.expert",
    "try_fast_open_url": "gama_core.fastpath.try_fast_open_url",
    "_deepgram_stt": "gama_core.media.deepgram_stt",
    "_mail_draft_write_files": "gama_core.integrations.mail_draft_write_files",
    "_original_facts_for": "gama_core.memory.original_facts_for",
    "plan_dag": "gama_core.agent.plan_dag",
    "_ctx_restore": "gama_core.sessions.ctx_restore",
    "_sql_rows": "gama_core.tools.sql_rows",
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
        calls = []
        ns = {"sys": types.SimpleNamespace(modules={"__main__": "HM"}), "__name__": "__main__",
              "plan_dag_core": lambda *a, **k: calls.append((a, k)) or 1}
        exec(ast.get_source_segment(HARNESS_SRC, top_def("plan_dag")), ns)
        ns["plan_dag"]("g", sys_prompt="s", timeout=5, model="m")
        self.assertEqual(calls[-1], (("HM", "g"), {"sys_prompt": "s", "timeout": 5, "model": "m"}))

    def test_try_fast_open_url_wrapper_has_no_own_gate(self):
        src = ast.get_source_segment(HARNESS_SRC, top_def("try_fast_open_url"))
        self.assertNotIn("_fastpath_off", src)
        self.assertNotIn("_external_profile", src)
        pkg_src = (Path(__file__).resolve().parents[2] / "gama_core" / "agent" /
                   "run_agent_core.py").read_text(encoding="utf-8")
        self.assertRegex(pkg_src, r"try_fast_open_url\(text\) if \(_SI and not _fastpath_off\(\)\)")


class TestCliContract(unittest.TestCase):
    def run_check(self, stdout, rc=0, n=2, args=("x",), raise_exc=None):
        def fake_run(a, **k):
            if raise_exc:
                raise raise_exc
            fake_run.kw = k
            return types.SimpleNamespace(stdout=stdout, stderr="err", returncode=rc)
        h = H(json=json, os=os, subprocess=types.SimpleNamespace(run=fake_run))
        r = fn("_cli_contract_check")(h, {"args": list(args), "cwd": "/tmp", "n": n})
        return r, fake_run

    def test_ok(self):
        (ok, d, out), fr = self.run_check('[["b",3],["a",2]]')
        self.assertTrue(ok)
        self.assertEqual(d, {"len": 2, "n": 2})
        self.assertFalse(fr.kw["shell"])
        self.assertEqual(fr.kw["env"]["PYTHONPATH"], "/tmp")

    def test_no_args(self):
        h = H(json=json, os=os, subprocess=None)
        ok, d, out = fn("_cli_contract_check")(h, {"cwd": "/tmp", "n": 1})
        self.assertFalse(ok)
        self.assertIn("no safe args", d["err"])

    def test_failures(self):
        self.assertEqual(self.run_check("x", rc=1)[0][1]["rc"], 1)
        self.assertIn("not JSON", self.run_check("nope")[0][1]["err"])
        self.assertEqual(self.run_check('{"a":1}')[0][1]["err"], "not a list")
        self.assertEqual(self.run_check('[["a",1]]')[0][1]["err"], "len!=N")
        self.assertIn("item", self.run_check('[["a",1],["b","x"]]')[0][1]["err"])
        self.assertIn("not sorted", self.run_check('[["a",1],["b",2]]')[0][1]["err"])
        self.assertIn("not sorted", self.run_check('[["b",2],["a",2]]')[0][1]["err"])
        r = self.run_check("", raise_exc=RuntimeError("boom"))[0]
        self.assertFalse(r[0])
        self.assertIn("RuntimeError: boom", r[1]["err"])


class TestNumbersFromTools(unittest.TestCase):
    def mk(self, nums):
        logs = []
        return H(_numbers_from_tools=lambda t: nums, _re=re, log=logs.append), logs

    def test_cases(self):
        f = fn("_numbers_from_tools_check")
        h, logs = self.mk({431380})
        self.assertEqual(f(h, "ima 431.380", [1], "q"), ("ima 431.380", 0))
        say, bad = f(h, "ima 500.000 ljudi", [1], "q")
        self.assertEqual(bad, 1)
        self.assertIn("nisu svi provjereni", say)
        self.assertTrue(logs)
        self.assertEqual(f(h, "broj 999 i 12", [1], "q")[1], 0)
        self.assertEqual(f(h, "godina 2024", [1], "q")[1], 1)
        self.assertEqual(f(h, "x 1,234,567 y", [1], "q")[1], 1)
        self.assertEqual(f(h, "x", [], "q"), ("x", 0))
        h2, _ = self.mk(set())
        self.assertEqual(f(h2, "99999", [1], "q"), ("99999", 0))

    def test_error_returns_input(self):
        h = H(_numbers_from_tools=lambda t: 1 / 0, _re=re, log=lambda m: None)
        self.assertEqual(fn("_numbers_from_tools_check")(h, "s", [1], "q"), ("s", 0))


class TestLgWrap(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.p = os.path.join(self.td.name, "f.txt")
        Path(self.p).write_text("same")
        self.addCleanup(self.td.cleanup)
        self.logs = []
        self.old = {k: os.environ.get(k) for k in ("GAMA_LOOP_GUARD", "GAMA_LOOP_DIFF_N")}
        os.environ.pop("GAMA_LOOP_GUARD", None)
        os.environ.pop("GAMA_LOOP_DIFF_N", None)
        self.addCleanup(self._restore)
        self.state = {}
        self.h = H(_CUR_SID_V=types.SimpleNamespace(get=lambda: "s1"), _LOOP_GUARD={"s1": self.state},
                   log=self.logs.append, os=os)

    def _restore(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_nudge_after_n_same(self):
        f = fn("_lg_wrap_result")
        res = [f(self.h, "fs_write", {"path": self.p}, {"ok": True}) for _ in range(5)]
        self.assertNotIn("loop_guard", res[0])
        self.assertNotIn("loop_guard", res[2])
        self.assertIn("loop_guard", res[3])
        self.assertEqual(self.state["write_same"], 1)  # reset at nudge on 4th call, incremented on 5th
        self.assertTrue(self.logs)

    def test_diff_content_resets(self):
        f = fn("_lg_wrap_result")
        f(self.h, "fs_write", {"path": self.p}, {"ok": True})
        f(self.h, "fs_write", {"path": self.p}, {"ok": True})
        self.assertEqual(self.state["write_same"], 1)
        Path(self.p).write_text("other")
        f(self.h, "fs_write", {"path": self.p}, {"ok": True})
        self.assertEqual(self.state["write_same"], 0)

    def test_passthrough(self):
        f = fn("_lg_wrap_result")
        r = {"ok": True}
        self.assertIs(f(self.h, "other_tool", {"path": self.p}, r), r)
        self.assertEqual(f(self.h, "fs_write", {"path": self.p}, {"ok": False}), {"ok": False})
        self.assertEqual(f(self.h, "fs_write", {"path": "/nonexistent/zz"}, {"ok": True}), {"ok": True})
        self.assertEqual(f(self.h, "fs_write", {}, {"ok": True}), {"ok": True})
        self.assertEqual(f(self.h, "fs_write", {"path": self.p}, "str"), "str")
        self.assertEqual(self.state, {})
        os.environ["GAMA_LOOP_GUARD"] = "off"
        f(self.h, "fs_write", {"path": self.p}, {"ok": True})
        self.assertEqual(self.state, {})

    def test_unknown_session_and_custom_n(self):
        f = fn("_lg_wrap_result")
        self.h._LOOP_GUARD.clear()
        self.assertEqual(f(self.h, "fs_write", {"path": self.p}, {"ok": True}), {"ok": True})
        self.h._LOOP_GUARD["s1"] = self.state
        os.environ["GAMA_LOOP_DIFF_N"] = "1"
        f(self.h, "write_file", {"file": self.p}, {"ok": True})
        r = f(self.h, "write_file", {"file": self.p}, {"ok": True})
        self.assertIn("loop_guard", r)


class TestPonudaItem(unittest.TestCase):
    def mk(self, rows):
        qs = []
        h = H(_PONUDA_PART=("CILINDAR", "SET"), _ponuda_norm=lambda s: s, _re=re,
              _ponuda_sql=lambda q: qs.append(q) or rows)
        return h, qs

    def test_empty_hint(self):
        h, qs = self.mk([])
        self.assertIsNone(fn("_ponuda_item_by_name")(h, "a !"))
        self.assertEqual(qs, [])

    def test_best_main_over_part(self):
        rows = [("1", "BRAVA CILINDAR X", "kom", "100", "1"), ("2", "BRAVA XL", "kom", "50", "1")]
        h, qs = self.mk(rows)
        r = fn("_ponuda_item_by_name")(h, "brava xl")
        self.assertEqual(r[0], "2")
        self.assertIn("TOP 100", qs[0])
        self.assertEqual(qs[0].count("LIKE '%BRAVA%'"), 2)

    def test_threshold_and_token_cap(self):
        h, qs = self.mk([("1", "UNRELATED", "kom", "x", "1")])
        self.assertIsNone(fn("_ponuda_item_by_name")(h, "abc"))
        h, qs = self.mk([])
        fn("_ponuda_item_by_name")(h, "aa bb cc dd ee ff")
        self.assertEqual(qs[0].count(" AND "), 3)
        self.assertNotIn("%EE%", qs[0])

    def test_price_bonus_comma(self):
        h, _ = self.mk([("1", "AB", "kom", "30000,5", "1")])
        self.assertEqual(fn("_ponuda_item_by_name")(h, "ab")[0], "1")


class TestPushSubs(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.f = os.path.join(self.td.name, "subs.json")
        self.h = H(_PUSH_LOCK=threading.Lock(), _PUSH_SUBS_FILE=self.f, json=json, os=os)

    def test_create_and_append(self):
        f = fn("_push_subs_update")
        ok, new = f(self.h, lambda l: l + [{"e": 1}])
        self.assertTrue(ok)
        self.assertEqual(new, [{"e": 1}])
        f(self.h, lambda l: l + [{"e": 2}])
        self.assertEqual(json.load(open(self.f)), [{"e": 1}, {"e": 2}])
        self.assertEqual(os.stat(self.f).st_mode & 0o777, 0o600)
        self.assertFalse(os.path.exists(self.f + ".tmp"))

    def test_none_cap_corrupt(self):
        f = fn("_push_subs_update")
        self.assertEqual(f(self.h, lambda l: None), (None, []))
        self.assertFalse(os.path.exists(self.f))
        ok, new = f(self.h, lambda l: list(range(50)))
        self.assertEqual(len(new), 30)
        Path(self.f).write_text("{not json")
        self.assertEqual(f(self.h, lambda l: l + ["x"])[1], ["x"])
        Path(self.f).write_text('{"a":1}')
        self.assertEqual(f(self.h, lambda l: l)[1], [])

    def test_mutator_error(self):
        self.assertEqual(fn("_push_subs_update")(self.h, lambda l: 1 / 0), (False, []))
        self.assertFalse(self.h._PUSH_LOCK.locked())


class TestPypiStats(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.old = os.getcwd()
        os.chdir(self.td.name)
        self.addCleanup(os.chdir, self.old)
        os.makedirs("workspace")

    def h(self):
        return H(WORKDIR=self.td.name, os=os, sys=sys, time=time)

    def test_cached(self):
        Path("workspace/_pypi_stats_last5.md").write_text("cached text")
        r = fn("_pypi_stats_tool")(self.h(), None)
        self.assertEqual((r["ok"], r["cached"], r["days"], r["say"]), (True, True, 5, "cached text"))

    def test_custom_and_bad_days(self):
        Path("workspace/_pypi_stats_last3.md").write_text("t3")
        self.assertEqual(fn("_pypi_stats_tool")(self.h(), {"days": "3"})["text"], "t3")
        Path("workspace/_pypi_stats_last5.md").write_text("t5")
        self.assertEqual(fn("_pypi_stats_tool")(self.h(), {"days": "abc"})["days"], 5)

    def test_stale_cache_runs_local_script(self):
        p = Path("workspace/_pypi_stats_last5.md")
        p.write_text("old")
        os.utime(p, (time.time() - 7 * 3600,) * 2)
        script = Path(self.td.name, "gama_pypi_stats.py")
        script.write_text("import sys\nprint('fresh ' + sys.argv[-1])\n")
        r = fn("_pypi_stats_tool")(self.h(), {})
        self.assertEqual((r["ok"], r["cached"], r["say"]), (True, False, "fresh 5"))
        self.assertEqual(p.read_text(), "fresh 5")
        p.unlink()
        script.write_text("import sys\nsys.stderr.write('bad')\nsys.exit(2)\n")
        r = fn("_pypi_stats_tool")(self.h(), {})
        self.assertFalse(r["ok"])
        self.assertIn("pypi_stats: bad", r["err"])


class TestAnsCacheOk(unittest.TestCase):
    def mk(self, contract=False, words=False):
        return H(_cli_contract=lambda t: contract, _folda=lambda s: s, _word_range_req=lambda t: words, re=re)

    def test_cases(self):
        f = fn("_ans_cache_ok")
        h = self.mk()
        self.assertTrue(f(h, "koliko je 2+2"))
        self.assertTrue(f(h, None))
        self.assertFalse(f(h, "run /tmp/bench now"))
        self.assertFalse(f(h, "bench_general x"))
        self.assertFalse(f(h, "vrati samo validan json"))
        self.assertFalse(f(h, "Vrati samo numerisani plan"))
        self.assertFalse(f(h, "napisi tacno 5 stavki"))
        self.assertFalse(f(h, "napravi mi fajl"))
        self.assertFalse(f(self.mk(contract=True), "hello"))
        self.assertFalse(f(self.mk(words=True), "hello"))

    def test_error_false(self):
        h = H(_cli_contract=lambda t: 1 / 0, _folda=lambda s: s, _word_range_req=lambda t: False, re=re)
        self.assertFalse(fn("_ans_cache_ok")(h, "hello"))


class FakeSSH:
    def __init__(self, res):
        self.res = res
        self.calls = []

    def exec(self, host, cmd, timeout=0):
        self.calls.append((host, cmd, timeout))
        return self.res


class TestExpert(unittest.TestCase):
    def test_no_ssh_and_empty(self):
        f = fn("expert")
        self.assertEqual(f(H(CONFIG={}, SSH=None, gw_llm=None, json=json), "q"),
                         {"ok": False, "err": "SSH modul nedostupan"})
        h = H(CONFIG={}, SSH=FakeSSH({}), gw_llm=None, json=json)
        self.assertEqual(f(h, "  ")["err"], "no questions")
        self.assertEqual(h.SSH.calls, [])

    def test_ssh_success_last_json_line(self):
        ssh = FakeSSH({"ok": True, "stdout": 'noise\n{"ok": true, "answer": "A"}\ntrail\n{bad}'})
        h = H(CONFIG={"persona_host": "hx"}, SSH=ssh, gw_llm=lambda p: self.fail("no fallback"), json=json)
        r = fn("expert")(h, "pitanje", domena="d")
        self.assertEqual(r, {"ok": True, "answer": "A"})
        host, cmd, to = ssh.calls[0]
        self.assertEqual((host, to), ("hx", 220))
        self.assertIn("ask -d d ", cmd)

    def test_persona_precedence_and_default_host(self):
        ssh = FakeSSH({"ok": True, "stdout": '{"ok": true}'})
        h = H(CONFIG={}, SSH=ssh, gw_llm=None, json=json)
        fn("expert")(h, "q", domena="d", persona="p")
        self.assertEqual(ssh.calls[0][0], "remote1")
        self.assertIn("-p p", ssh.calls[0][1])
        self.assertNotIn("-d d", ssh.calls[0][1])

    def test_fallback_and_failure(self):
        ssh = FakeSSH({"ok": False, "err": "x" * 300})
        h = H(CONFIG={}, SSH=ssh, gw_llm=lambda p: {"ok": True, "answer": "GW"}, json=json)
        r = fn("expert")(h, "q")
        self.assertEqual((r["via"], r["answer"]), ("gateway-fallback", "GW"))
        self.assertEqual(len(r["ssh_err"]), 150)
        h2 = H(CONFIG={}, SSH=ssh, gw_llm=lambda p: {"ok": False}, json=json)
        r = fn("expert")(h2, "q")
        self.assertFalse(r["ok"])
        self.assertEqual(len(r["err"]), 200)
        h3 = H(CONFIG={}, SSH=FakeSSH({"ok": True, "stdout": "no json"}), gw_llm=lambda p: {"ok": False}, json=json)
        self.assertEqual(fn("expert")(h3, "q")["err"], "persona nedostupna")


class TestTryFastOpenUrl(unittest.TestCase):
    def mk(self, off=False):
        return H(NODES=["workstation", "server"], NODE_ALIASES={"workstation": ["radna"]},
                 _fastpath_off=lambda: off, _re=re)

    def test_match(self):
        f = fn("try_fast_open_url")
        h = self.mk()
        self.assertEqual(f(h, "otvori gama.ba na edge u workstation"), ("workstation", "edge", "https://gama.ba"))
        self.assertEqual(f(h, "Open https://x.com/a on radna"), ("workstation", "chrome", "https://x.com/a"))

    def test_none_cases(self):
        f = fn("try_fast_open_url")
        h = self.mk()
        self.assertIsNone(f(h, "otvori gama.ba"))
        self.assertIsNone(f(h, "gama.ba workstation"))
        self.assertIsNone(f(h, "otvori nesto na workstation"))
        self.assertIsNone(f(h, None))
        self.assertIsNone(f(self.mk(off=True), "otvori gama.ba na workstation"))


class Resp:
    def __init__(self, ok=True, j=None, code=200):
        self.ok, self._j, self.status_code = ok, j, code

    def json(self):
        return self._j


class TestDeepgram(unittest.TestCase):
    def mk(self, resp=None, key="K", exc=None):
        calls, logs = [], []

        def post(url, **k):
            calls.append((url, k))
            if exc:
                raise exc
            return resp
        h = H(_env_key=lambda n: key, log=logs.append, os=os, requests=types.SimpleNamespace(post=post))
        return h, calls, logs

    def setUp(self):
        self.old = os.environ.pop("GAMA_DEEPGRAM_STT", None)
        self.addCleanup(self._restore)

    def _restore(self):
        if self.old is None:
            os.environ.pop("GAMA_DEEPGRAM_STT", None)
        else:
            os.environ["GAMA_DEEPGRAM_STT"] = self.old

    def test_success(self):
        j = {"results": {"channels": [{"alternatives": [{"transcript": " zdravo ", "confidence": 0.9}]}]}}
        h, calls, _ = self.mk(Resp(j=j))
        r = fn("_deepgram_stt")(h, b"raw")
        self.assertEqual(r, {"ok": True, "text": "zdravo", "via": "deepgram", "confidence": 0.9})
        url, k = calls[0]
        self.assertIn("language=hr", url)
        self.assertEqual(k["headers"]["Authorization"], "Token K")
        self.assertEqual(k["headers"]["Content-Type"], "audio/wav")
        fn("_deepgram_stt")(h, b"raw", lang="xx", ctype="audio/mp3")
        self.assertIn("language=xx", calls[1][0])
        self.assertEqual(calls[1][1]["headers"]["Content-Type"], "audio/mp3")

    def test_none_paths(self):
        f = fn("_deepgram_stt")
        self.assertIsNone(f(H(requests=None, os=os, log=print, _env_key=lambda n: "K"), b"x"))
        h, calls, _ = self.mk(Resp(j={}), key="")
        self.assertIsNone(f(h, b"x"))
        self.assertIsNone(f(h, b""))
        h, calls, logs = self.mk(Resp(ok=False, code=500))
        self.assertIsNone(f(h, b"x"))
        self.assertIn("http 500", logs[0])
        h, calls, logs = self.mk(Resp(j={"results": {"channels": [{"alternatives": [{"transcript": ""}]}]}}))
        self.assertIsNone(f(h, b"x"))
        h, calls, logs = self.mk(exc=RuntimeError("net"))
        self.assertIsNone(f(h, b"x"))
        self.assertIn("skip", logs[0])
        os.environ["GAMA_DEEPGRAM_STT"] = "off"
        h, calls, _ = self.mk(Resp(j={}))
        self.assertIsNone(f(h, b"x"))
        self.assertEqual(calls, [])


class TestMailDraft(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.logs = []
        self.h = H(DATA_DIR=self.td.name, log=self.logs.append, os=os, time=time)

    def test_writes_md_and_eml(self):
        md, eml, subj = fn("_mail_draft_write_files")(self.h, {"naziv": "Acme"}, {}, "Body text", to="a@b.c")
        self.assertTrue(md.endswith(".md") and eml.endswith(".eml"))
        self.assertTrue(md.startswith(os.path.join(self.td.name, "out")))
        self.assertIn("Follow-up — Acme", subj)
        t = Path(md).read_text()
        self.assertIn("To: a@b.c", t)
        self.assertIn("Customer: Acme", t)
        self.assertIn("Body text", t)
        e = Path(eml).read_text()
        self.assertIn("X-GAMA-Draft: 1", e)
        self.assertIn("To: a@b.c", e)

    def test_defaults_and_custom_subject(self):
        md, eml, subj = fn("_mail_draft_write_files")(self.h, None, None, "b", subject="S")
        self.assertEqual(subj, "S")
        self.assertIn("Customer: -", Path(md).read_text())
        self.assertNotIn("\nTo:", Path(eml).read_text())
        _, _, s2 = fn("_mail_draft_write_files")(self.h, {}, None, "b")
        self.assertTrue(s2.startswith("Follow-up — "))

    def test_error_returns_empty(self):
        bad = Path(self.td.name, "file")
        bad.write_text("x")
        h = H(DATA_DIR=str(bad), log=self.logs.append, os=os, time=time)
        self.assertEqual(fn("_mail_draft_write_files")(h, None, None, "b"), ("", "", ""))
        self.assertTrue(self.logs)


class TestOriginalFacts(unittest.TestCase):
    def mk(self, hist, orig=None):
        def get(sid, include_history=False, original=False):
            return (orig or ["ORIG"]) if original else hist
        return H(_folda=lambda s: s, _re=re, _sid_fact_clean=lambda s: str(s).strip(), _sid_fact_get=get)

    def test_no_field_falls_to_original(self):
        self.assertEqual(fn("_original_facts_for")(self.mk([]), "s", "sta je bilo"), ["ORIG"])

    def test_field_oldest_numeric(self):
        hist = ["budzet je poceo", "budzet 27450", "rok 10.5", "budzet 31000"]
        f = fn("_original_facts_for")
        self.assertEqual(f(self.mk(hist), "s", "originalni budzet"), ["budzet 27450"])
        self.assertEqual(f(self.mk(hist), "s", "budzet i rok"), ["budzet 27450", "rok 10.5"])

    def test_fallback_dedup_missing_cap(self):
        f = fn("_original_facts_for")
        self.assertEqual(f(self.mk(["klijent Acme"]), "s", "klijent"), ["klijent Acme"])
        self.assertEqual(f(self.mk(["rok 5"]), "s", "klijent"), [])
        self.assertEqual(f(self.mk(["budzet rok klijent faza 1"]), "s", "budzet rok klijent faza"),
                         ["budzet rok klijent faza 1"])
        hist = ["budzet 1", "rok 2", "klijent 3", "faza 4"]
        self.assertEqual(len(f(self.mk(hist), "s", "budzet rok klijent faza")), 3)

    def test_error_returns_empty(self):
        h = H(_folda=lambda s: s, _re=re, _sid_fact_clean=str, _sid_fact_get=lambda *a, **k: 1 / 0)
        self.assertEqual(fn("_original_facts_for")(h, "s", "x"), [])


class TestPlanDag(unittest.TestCase):
    def mk(self, resp, objs=None):
        calls = []

        def chat(msgs, model=None, timeout=0):
            calls.append((msgs, model, timeout))
            return resp
        return H(DAG_SYS="SYS", _iter_json_objs=objs or (lambda c: []), json=json, llm_chat=chat), calls

    def test_ok_normalisation(self):
        plan = {"subtasks": [{"id": "2", "node": " WS ", "cmd": " x ", "deps": [1, "3", "a"]}, "junk",
                             {"task": "t"}]}
        h, calls = self.mk({"ok": True, "message": {"content": json.dumps(plan)}})
        r, err = fn("plan_dag")(h, "goal", timeout=7, model="m")
        self.assertIsNone(err)
        self.assertEqual(r[0], {"id": 2, "node": "ws", "cmd": "x", "deps": [1, 3]})
        self.assertEqual(r[1], {"id": 3, "node": "auto", "cmd": "t", "deps": []})
        msgs, model, to = calls[0]
        self.assertEqual((model, to, msgs[0]["content"], msgs[1]["content"]), ("m", 7, "SYS", "Cilj: goal"))

    def test_custom_sys_prompt_and_embedded_json(self):
        plan = {"steps": [{"cmd": "a"}]}
        h, calls = self.mk({"ok": True, "message": {"content": "text"}}, objs=lambda c: ["x", plan])
        r, err = fn("plan_dag")(h, "g", sys_prompt="MY")
        self.assertEqual(r, [{"id": 1, "node": "auto", "cmd": "a", "deps": []}])
        self.assertEqual(calls[0][0][0]["content"], "MY")
        self.assertEqual(calls[0][2], 90)

    def test_failures(self):
        f = fn("plan_dag")
        h, _ = self.mk({"ok": False, "err": "down"})
        self.assertEqual(f(h, "g"), (None, "LLM: down"))
        h, _ = self.mk({"ok": True, "message": {"content": "blah"}})
        r, e = f(h, "g")
        self.assertIsNone(r)
        self.assertTrue(e.startswith("nema plana u: blah"))
        h, _ = self.mk({"ok": True, "message": {"content": json.dumps({"subtasks": ["a", 1]})}})
        self.assertEqual(f(h, "g"), (None, None))
        h = H(DAG_SYS="", _iter_json_objs=None, json=json, llm_chat=lambda *a, **k: 1 / 0)
        r, e = f(h, "g")
        self.assertIsNone(r)
        self.assertIn("division", e)


class TestCtxRestore(unittest.TestCase):
    def mk(self, rows, deque):
        self.persisted = []
        self.logs = []
        return H(_compact_archive_read=lambda s, n: rows, _sess_deque=lambda s: deque,
                 _sess_persist=lambda: self.persisted.append(1), log=self.logs.append)

    def test_errors(self):
        f = fn("_ctx_restore")
        self.assertEqual(f(self.mk([], collections.deque()), "", 5), {"ok": False, "err": "sid is required"})
        self.assertEqual(f(self.mk([], collections.deque()), "s")["err"], "no archived messages for that sid")

    def test_restore_order_with_summary(self):
        d = collections.deque([{"role": "system", "content": "SAZETAK x"}, {"role": "user", "content": "live"}])
        rows = [{"role": "user", "content": "a"}, {"role": "assistant", "content": "  "},
                {"role": "assistant", "content": "b" * 9000}]
        r = fn("_ctx_restore")(self.mk(rows, d), "sid1")
        self.assertEqual(r, {"ok": True, "restored": 2, "total": 4, "summary": True})
        items = list(d)
        self.assertTrue(items[0]["content"].startswith("SAZETAK"))
        self.assertEqual([i["content"][:1] for i in items[1:]], ["a", "b", "l"])
        self.assertEqual(len(items[2]["content"]), 8000)
        self.assertEqual(self.persisted, [1])

    def test_no_summary_and_persist_failure(self):
        d = collections.deque([{"role": "user", "content": "live"}])
        h = self.mk([{"role": "user", "content": "a"}], d)
        h._sess_persist = lambda: 1 / 0
        r = fn("_ctx_restore")(h, "s", n=1)
        self.assertEqual(r, {"ok": True, "restored": 1, "total": 2, "summary": False})

    def test_exception(self):
        h = H(_compact_archive_read=lambda s, n: 1 / 0, _sess_deque=None, _sess_persist=None, log=print)
        r = fn("_ctx_restore")(h, "s")
        self.assertFalse(r["ok"])
        self.assertTrue(r["err"].startswith("ctx_restore:"))


class TestSqlRows(unittest.TestCase):
    def mk(self, resp, cache=None):
        self.ev, self.mc = [], []

        def mcp(name, args):
            self.mc.append((name, args))
            return resp
        return H(_SQL_ROW_CACHE=cache if cache is not None else {}, _sql_evidence=lambda *a: self.ev.append(a),
                 mcp_call=mcp, time=time)

    def test_fetch_cache_and_hit(self):
        h = self.mk({"result": {"rows": [[1], [2]]}})
        f = fn("_sql_rows")
        self.assertEqual(f(h, "Q"), [[1], [2]])
        self.assertEqual(self.mc[0], ("sql", {"query": "Q", "db": "appdb"}))
        self.assertIn("Q", h._SQL_ROW_CACHE)
        self.assertEqual(f(h, "Q"), [[1], [2]])
        self.assertEqual(len(self.mc), 1)
        self.assertEqual(len(self.ev), 2)

    def test_top_level_rows_empty_and_error_not_cached(self):
        f = fn("_sql_rows")
        h = self.mk({"rows": [[9]]})
        self.assertEqual(f(h, "A"), [[9]])
        h = self.mk({"result": {"rows": []}})
        self.assertEqual(f(h, "B"), [])
        self.assertNotIn("B", h._SQL_ROW_CACHE)
        for q, resp in (("C", {"result": {"rows": [[1]], "ok": False}}),
                        ("D", {"ok": False, "rows": [[1]]}),
                        ("E", {"err": "x", "rows": [[1]]})):
            h = self.mk(resp)
            f(h, q)
            self.assertNotIn(q, h._SQL_ROW_CACHE)

    def test_expired_cache_refetches(self):
        h = self.mk({"rows": [[5]]}, cache={"Q": (time.time() - 500, [[0]])})
        self.assertEqual(fn("_sql_rows")(h, "Q"), [[5]])
        self.assertEqual(len(self.mc), 1)

    def test_cache_cap_drops_expired(self):
        now = time.time()
        cache = {"k%d" % i: (now - 1000 + i, [[i]]) for i in range(250)}
        cache["fresh"] = (now, [[1]])
        h = self.mk({"rows": [[7]]}, cache=cache)
        fn("_sql_rows")(h, "NEW")
        self.assertIn("NEW", cache)
        self.assertIn("fresh", cache)
        self.assertLessEqual(len(cache), 200)

    def test_cache_cap_evicts_oldest_when_all_fresh(self):
        now = time.time()
        cache = {"k%d" % i: (now - 100 + i * 0.01, [[i]]) for i in range(205)}
        h = self.mk({"rows": [[7]]}, cache=cache)
        fn("_sql_rows")(h, "NEW")
        self.assertEqual(len(cache), 200)
        self.assertNotIn("k0", cache)
        self.assertIn("NEW", cache)


if __name__ == "__main__":
    unittest.main()
