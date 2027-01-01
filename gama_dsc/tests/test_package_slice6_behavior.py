"""Behavior tests for slice-6 modules moved into gama_core packages (root sys.modules alias shims).

Uses fake harness namespaces / temp dirs only: no network, processes, DB or mail.
"""
import importlib
import json
import os
import re
import shlex
import sys
import tempfile
import threading
import types
import unittest
import zipfile
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

PAIRS = {
    "decode_body": "gama_core.web.decode_body",
    "content_ok": "gama_core.validation.content_ok",
    "claim_guards": "gama_core.validation.claim_guards",
    "hooks_norm": "gama_core.hooks.hooks_norm",
    "zbroj": "gama_core.business.zbroj",
    "schema_check": "gama_core.tools.schema_check",
    "tool_args": "gama_core.tools.tool_args",
    "nt6_xml_items": "gama_core.tools.nt6_xml_items",
    "fmt_after_write": "gama_core.tools.fmt_after_write",
    "agent_stop": "gama_core.agent.agent_stop",
}


def ns(**kw):
    return types.SimpleNamespace(**kw)


class EnvPatch:
    def __init__(self, **kw):
        self.kw, self.old = kw, {}

    def __enter__(self):
        for k, v in self.kw.items():
            self.old[k] = os.environ.get(k)
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def __exit__(self, *a):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


class TestAliases(unittest.TestCase):
    def test_root_alias_is_package_module(self):
        for short, pkg in PAIRS.items():
            with self.subTest(module=short):
                root = importlib.import_module("gama_" + short)
                impl = importlib.import_module(pkg)
                self.assertIs(root, impl)
                self.assertIs(sys.modules["gama_" + short], impl)


class TestDecodeBody(unittest.TestCase):
    def setUp(self):
        self.m = importlib.import_module("gama_decode_body")
        self.h = ns(_re=re)

    def test_str_passthrough_and_empty(self):
        self.assertEqual(self.m.decode_body(self.h, "abc"), "abc")
        self.assertEqual(self.m.decode_body(self.h, b""), "")
        self.assertEqual(self.m.decode_body(self.h, None), "")

    def test_header_charset(self):
        raw = "čšž".encode("cp1250")
        self.assertEqual(self.m.decode_body(self.h, raw, "text/html; charset=windows-1250"), "čšž")

    def test_meta_charset_and_bom(self):
        raw = b'<meta charset="iso-8859-2">' + "č".encode("iso-8859-2")
        self.assertTrue(self.m.decode_body(self.h, raw).endswith("č"))
        self.assertEqual(self.m.decode_body(self.h, b"\xef\xbb\xbfhi"), "hi")

    def test_truncated_multibyte(self):
        raw = "ač".encode("utf-8")[:-1]
        self.assertEqual(self.m.decode_body(self.h, raw, "", truncated=True), "a")

    def test_bad_charset_falls_back_and_bad_harness(self):
        self.assertEqual(self.m.decode_body(self.h, b"ok", "charset=nonsense-x"), "ok")
        # eager harness binding: missing _re raises AttributeError before body
        with self.assertRaises(AttributeError):
            self.m.decode_body(ns(), b"ok")


class TestContentOk(unittest.TestCase):
    def setUp(self):
        self.m = importlib.import_module("gama_content_ok")
        self.h = ns(json=json, os=os)
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)

    def w(self, name, data):
        p = os.path.join(self.d.name, name)
        with open(p, "w") as f:
            f.write(data)
        return p

    def test_missing_and_empty(self):
        self.assertFalse(self.m.content_ok(self.h, "")[0])
        self.assertFalse(self.m.content_ok(self.h, os.path.join(self.d.name, "no"))[0])
        self.assertFalse(self.m.content_ok(self.h, self.w("e.txt", ""))[0])

    def test_json_py(self):
        self.assertEqual(self.m.content_ok(self.h, self.w("a.json", '{"a":1}')), (True, "json ok"))
        ok, why = self.m.content_ok(self.h, self.w("b.json", "{bad"))
        self.assertFalse(ok)
        self.assertTrue(why.startswith("json:"))
        self.assertTrue(self.m.content_ok(self.h, self.w("a.py", "x = 1\n"))[0])
        self.assertFalse(self.m.content_ok(self.h, self.w("b.py", "def (:\n"))[0])

    def test_zip(self):
        p = os.path.join(self.d.name, "a.zip")
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("f.txt", "x")
        self.assertEqual(self.m.content_ok(self.h, p), (True, "zip ok (1 fajlova)"))
        p2 = os.path.join(self.d.name, "dirs.zip")
        with zipfile.ZipFile(p2, "w") as z:
            z.writestr("d/", "")
        self.assertEqual(self.m.content_ok(self.h, p2), (False, "zip: nema nijednog fajla"))
        self.assertFalse(self.m.content_ok(self.h, self.w("bad.zip", "notzip"))[0])

    def test_other_ok(self):
        self.assertEqual(self.m.content_ok(self.h, self.w("a.txt", "x")), (True, "ok"))


class TestClaimGuards(unittest.TestCase):
    def setUp(self):
        self.m = importlib.import_module("gama_claim_guards")
        self.h = ns(
            _re=re, _folda=lambda s: s.replace("č", "c"),
            _DL_RE=re.compile(r"(?P<label>rok isporuke)(?P<mid>:\s*)(?P<val>\d+ dana)", re.I),
            _DOSTAVA_CLAIM_RE=re.compile(r"dostava\s+uključena|isporuka\s+uključena", re.I),
            _SCHED_CLAIM_RE=re.compile(r"zakazao sam", re.I),
            _SCHED_NEG_RE=re.compile(r"nisam zakazao", re.I),
        )
        self.h._claim_content_guard = lambda say, tools, text, g: self.m.claim_content_guard(self.h, say, tools, text, g)
        self.h._schedule_claim_guard = lambda *a, **k: self.m.schedule_claim_guard(self.h, *a, **k)

    def test_deadline_scrub(self):
        m, h = self.m, self.h
        self.assertEqual(m.deadline_scrub(h, "rok isporuke: 10 dana", "ponuda"), "rok isporuke: po dogovoru")
        self.assertEqual(m.deadline_scrub(h, "rok isporuke: 10 dana", "rok 10 dana"), "rok isporuke: 10 dana")
        self.assertEqual(m.deadline_scrub(h, "", "x"), "")
        self.assertEqual(m.deadline_scrub(h, None, "x"), "")

    def test_dostava(self):
        m, h = self.m, self.h
        self.assertEqual(m.dostava_claim_guard(h, "Dostava uključena."), ("Dostava: po dogovoru.", True))
        self.assertEqual(m.dostava_claim_guard(h, "Isporuka uključena"), ("Isporuka: po dogovoru", True))
        self.assertEqual(m.dostava_claim_guard(h, "nista"), ("nista", False))
        self.assertEqual(m.dostava_claim_guard(h, ""), ("", False))

    def test_schedule(self):
        m, h = self.m, self.h
        out, ch = m.schedule_claim_guard(h, "Zakazao sam sastanak", [], None)
        self.assertTrue(ch)
        self.assertIn("Nisam zakazao", out)
        self.assertEqual(m.schedule_claim_guard(h, "Zakazao sam", [{"tool": "schedule"}]), ("Zakazao sam", False))
        self.assertEqual(m.schedule_claim_guard(h, "Nisam zakazao. zakazao sam?", []),
                         ("Nisam zakazao. zakazao sam?", False))
        out, ch = m.schedule_claim_guard(h, "Zakazao sam", [], "obican tekst")
        self.assertTrue(ch)

    def test_content_guard_draft_skips_quoted(self):
        def g(s, tools, text, inner, **k):
            return s.upper(), True
        out, hit = self.m.claim_content_guard(self.h, "abc\n> quoted\nxyz", [], "napravi nacrt", g)
        self.assertTrue(hit)
        self.assertIn("> quoted", out)
        self.assertIn("ABC", out)


class TestHooksNorm(unittest.TestCase):
    def setUp(self):
        self.m = importlib.import_module("gama_hooks_norm")
        self.h = ns(_HOOK_ALIASES={"PreToolUse": ("pre_tool",)}, _HOOK_DEFAULT_TIMEOUT=5.0,
                    _HOOK_EVENTS=("PreToolUse", "PostToolUse"), _HOOK_HTTP_MAX_TIMEOUT=30.0,
                    _HOOK_HTTP_TIMEOUT=5.0, _shlex=shlex)

    def test_non_dict(self):
        self.assertEqual(self.m.hooks_norm(self.h, None), {})
        self.assertEqual(self.m.hooks_norm(self.h, []), {})

    def test_command_and_defaults(self):
        r = self.m.hooks_norm(self.h, {"hooks": {"PreToolUse": [{"matcher": "fs_*", "command": "mytool --x 1"}],
                                                  "PostToolUse": [{"command": ["tool", "a"], "timeout_s": 999}]}}, "ws")
        pre = r["PreToolUse"][0]
        self.assertEqual(pre["argv"], ["mytool", "--x", "1"])
        self.assertEqual(pre["matcher"], "fs_*")
        self.assertEqual(pre["on_error"], "block")
        self.assertEqual(pre["source"], "ws")
        post = r["PostToolUse"][0]
        self.assertEqual(post["timeout_s"], 60.0)
        self.assertEqual(post["on_error"], "allow")

    def test_rejections_alias_nested_http(self):
        data = {"pre_tool": [{"command": "bash -c id"}, {"command": "a\x01b"}, {"type": "prompt", "command": "x"},
                             {"type": "group", "matcher": "M", "hooks": [{"command": "ok1"}]},
                             {"command": "/nonexistent/abs/tool"}, {}],
                "PostToolUse": [{"type": "http", "url": " http://h/x ", "method": "delete", "timeout_ms": 999999,
                                 "headers": {"A": 1}}]}
        r = self.m.hooks_norm(self.h, data)
        self.assertEqual([c["argv"] for c in r["PreToolUse"]], [["ok1"]])
        self.assertEqual(r["PreToolUse"][0]["matcher"], "M")
        http = r["PostToolUse"][0]["http"]
        self.assertEqual((http["url"], http["method"], http["timeout_s"], http["headers"]),
                         ("http://h/x", "POST", 30.0, {"A": "1"}))

    def test_on_error_explicit(self):
        r = self.m.hooks_norm(self.h, {"PreToolUse": [{"command": "t", "on_error": "allow"}],
                                       "PostToolUse": [{"command": "t", "onFailure": "deny"}]})
        self.assertEqual(r["PreToolUse"][0]["on_error"], "allow")
        self.assertEqual(r["PostToolUse"][0]["on_error"], "block")


class TestZbroj(unittest.TestCase):
    def setUp(self):
        self.m = importlib.import_module("gama_zbroj")
        self.h = ns(_re=re)

    def z(self, e):
        return self.m.zbroj(self.h, e)

    def test_arith(self):
        self.assertEqual(self.z("2+3*4"), {"ok": True, "expr": "2+3*4", "value": 14})
        self.assertEqual(self.z("10/4")["value"], 2.5)
        self.assertEqual(self.z("2,5*2")["value"], 5)
        self.assertEqual(self.z("-(3)+1")["value"], -2)

    def test_errors(self):
        for e in ("__import__('os')", "2**", "abc", "", "1/0"):
            r = self.z(e)
            self.assertFalse(r["ok"], e)
            self.assertTrue(r["err"].startswith("zbroj:"))

    def test_patterns(self):
        self.assertEqual(self.z("15% od 200")["value"], 30.0)
        self.assertIn("= 30.00", self.z("15% od 200")["say"])
        self.assertEqual(self.z("117 bez pdv")["value"], 100.0)
        self.assertEqual(self.z("pdv na 100")["value"], 117.0)
        self.assertIn("195.58 KM", self.z("100 eur u km")["say"])
        self.assertAlmostEqual(self.z("195,583 km u eur")["value"], 100.0, 3)


class TestSchemaCheck(unittest.TestCase):
    def setUp(self):
        self.m = importlib.import_module("gama_schema_check")
        self.schema = {"required": ["path"], "properties": {
            "path": {"type": "string"}, "n": {"type": "integer"}, "f": {"type": "boolean"},
            "o": {"type": "object"}, "a": {"type": "array"}, "x": {"type": "number"}}}
        self.h = ns(_SCHEMA_ALIASES={"path": ("path", "file")},
                    _schema_params=lambda n: self.schema if n == "t" else None, json=json, os=os)

    def c(self, args, name="t"):
        return self.m.schema_check(self.h, name, args)

    def test_ok_and_unknown_tool(self):
        self.assertIsNone(self.c({"path": "a", "n": 1}))
        self.assertIsNone(self.c({}, name="other"))

    def test_missing_and_alias_fill(self):
        r = self.c({})
        self.assertEqual((r["ok"], r["missing"], r["gate"]), (False, ["path"], "args_schema"))
        a = {"file": "f"}
        self.assertIsNone(self.c(a))
        self.assertEqual(a["path"], "f")
        self.assertEqual(self.c({"path": ""})["missing"], ["path"])
        self.assertEqual(self.c(None)["missing"], ["path"])

    def test_types(self):
        for k, bad in (("path", [1]), ("n", True), ("n", 1.5), ("f", 1), ("o", []), ("a", {}), ("x", True)):
            r = self.c({"path": "p", k: bad})
            self.assertEqual(r["bad_arg"], k, (k, bad))
        self.assertIsNone(self.c({"path": "p", "x": 1, "unknown": object()}))

    def test_env_disable(self):
        with EnvPatch(GAMA_SCHEMA_ARGS="off"):
            self.assertIsNone(self.c({}))


class TestToolArgs(unittest.TestCase):
    def setUp(self):
        self.m = importlib.import_module("gama_tool_args")
        self.schema = {"type": "object", "required": ["path"],
                       "properties": {"path": {"type": "string"}, "mode": {"type": "string", "enum": ["r", "w"]},
                                      "n": {"type": ["integer", "null"]}}}
        tools = [{"function": {"name": "t", "parameters": self.schema}},
                 {"function": {"name": "empty", "parameters": {"properties": {}}}}]
        self.h = ns(all_tools=lambda: tools, _SCHEMA_ALIASES={"path": ("path", "file")}, _re=re,
                    _TYPE_MAP={"string": str, "integer": int, "number": (int, float), "boolean": bool,
                               "array": list, "object": dict, "null": type(None)})
        self.h._json_type = lambda v: self.m.json_type(self.h, v)
        self.h._tool_args_schema = lambda n: self.m.tool_args_schema(self.h, n)
        self.h._tool_args_validate_manual = lambda s, a: self.m.tool_args_validate_manual(self.h, s, a)
        self.h._tool_args_validate = lambda n, a: self.m.tool_args_validate(self.h, n, a)

    def test_schema_lookup(self):
        self.assertIs(self.m.tool_args_schema(self.h, "t"), self.schema)
        self.assertIsNone(self.m.tool_args_schema(self.h, "empty"))
        self.assertIsNone(self.m.tool_args_schema(self.h, "missing"))

        def boom():
            raise RuntimeError("x")
        self.assertIsNone(self.m.tool_args_schema(ns(all_tools=boom), "t"))

    def test_json_type(self):
        vals = (True, 1, 1.5, "s", [], {}, None)
        self.assertEqual([self.m.json_type(self.h, v) for v in vals],
                         ["boolean", "integer", "number", "string", "array", "object", "NoneType"])

    def test_manual_validate(self):
        def mv(a):
            return self.m.tool_args_validate_manual(self.h, self.schema, a)
        self.assertIsNone(mv({"path": "p", "mode": "r", "n": None}))
        self.assertEqual(mv({})[0], {"path": "path", "message": "required property missing"})
        self.assertIn("is not one of", mv({"path": "p", "mode": "x"})[0]["message"])
        self.assertIn("not of type", mv({"path": 3})[0]["message"])
        self.assertIn("not of type", mv({"path": "p", "n": True})[0]["message"])

    def test_validate_and_gate(self):
        v = self.m.tool_args_validate
        self.assertIsNone(v(self.h, "empty", {}))
        self.assertIsNone(v(self.h, "t", {"file": "f"}))  # alias fill
        bad = v(self.h, "t", {})
        self.assertEqual(bad[0]["path"], "path")
        st = {}
        self.assertEqual(self.m.tool_args_gate(self.h, "t", {"path": 1}, st)[0], "retry")
        self.assertEqual(self.m.tool_args_gate(self.h, "t", {"path": 1}, st)[0], "fail")
        self.assertEqual(self.m.tool_args_gate(self.h, "t", {"path": "p"}, st), ("ok", None))
        self.assertEqual(self.m.tool_args_gate(self.h, "t", {}, None)[0], "fail")


class TestNt6XmlItems(unittest.TestCase):
    def setUp(self):
        self.m = importlib.import_module("gama_nt6_xml_items")
        self.h = ns(_nt6_epub=lambda s: "E:" + s)

    def test_rss(self):
        raw = ("<rss><channel><item><title>T</title><link>http://a</link><pubDate>Mon</pubDate></item>"
               "<item><description>only</description></item></channel></rss>")
        r = self.m.nt6_xml_items(self.h, raw, "src")
        self.assertEqual(r, [{"title": "T", "link": "http://a", "published": "Mon", "source": "src", "_dt": "E:Mon"}])

    def test_atom_namespaced_href(self):
        raw = ('<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>A</title><link href="http://x"/>'
               "<updated>2020</updated></entry></feed>")
        r = self.m.nt6_xml_items(self.h, raw, "s")
        self.assertEqual((r[0]["title"], r[0]["link"], r[0]["published"]), ("A", "http://x", "2020"))

    def test_invalid_and_truncation(self):
        self.assertEqual(self.m.nt6_xml_items(self.h, "<not xml", "s"), [])
        raw = "<r><item><title>%s</title></item></r>" % ("x" * 500)
        self.assertEqual(len(self.m.nt6_xml_items(self.h, raw, "s")[0]["title"]), 300)


class FakeFmt:
    def __init__(self, res=None, boom=False):
        self.res, self.boom = res, boom

    def format_file(self, p):
        if self.boom:
            raise RuntimeError("x" * 300)
        return self.res

    def lint_file(self, p):
        return ["i%d" % i for i in range(12)]


class TestFmtAfterWrite(unittest.TestCase):
    def setUp(self):
        self.m = importlib.import_module("gama_fmt_after_write")
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.inside = os.path.join(self.d.name, "a.py")
        self.h = ns(WORKDIR=self.d.name, _fmt_should_skip=lambda p: False,
                    _gama_fmt=lambda: FakeFmt({"ok": True, "formatter": "black", "changed": 1, "ms": 7}),
                    os=os, threading=threading)

    def test_outside_workdir_skipped(self):
        with EnvPatch(GAMA_FORMAT_EXT=None):
            r = self.m.fmt_after_write(self.h, "/elsewhere/x.py")
        self.assertEqual((r["formatter"], r["ok"]), ("skipped", True))
        self.assertIn("FORMAT_SCOPE_V2", r["reason"])

    def test_inside_ok_and_skip_big_repo(self):
        with EnvPatch(GAMA_FORMAT_EXT=None, GAMA_FMT_LINT=None):
            self.assertEqual(self.m.fmt_after_write(self.h, self.inside),
                             {"formatter": "black", "changed": True, "ms": 7, "ok": True})
            self.h._fmt_should_skip = lambda p: True
            self.assertIn("FMT_SKIP_BIG_REPO_V1", self.m.fmt_after_write(self.h, self.inside)["reason"])

    def test_no_formatter_and_errors(self):
        with EnvPatch(GAMA_FORMAT_EXT="1", GAMA_FMT_LINT=None):
            self.h._gama_fmt = lambda: None
            self.assertIsNone(self.m.fmt_after_write(self.h, "/x.py"))
            self.h._gama_fmt = lambda: FakeFmt(boom=True)
            r = self.m.fmt_after_write(self.h, "/x.py")
            self.assertFalse(r["ok"])
            self.assertTrue(r["error"].startswith("RuntimeError:"))
            self.h._gama_fmt = lambda: FakeFmt({"ok": False, "reason": "bad"})
            self.assertEqual(self.m.fmt_after_write(self.h, "/x.py")["error"], "bad")

    def test_lint_option(self):
        with EnvPatch(GAMA_FORMAT_EXT="1", GAMA_FMT_LINT="1"):
            r = self.m.fmt_after_write(self.h, "/x.py")
        self.assertEqual(r["lint"]["count"], 12)
        self.assertEqual(len(r["lint"]["issues"]), 10)


class TestAgentStop(unittest.TestCase):
    def setUp(self):
        self.m = importlib.import_module("gama_agent_stop")
        self.logs = []
        self.hooks = []
        self.h = ns(_UNC_TLS=types.SimpleNamespace(skip_bad=False), _harbor_bridge_active=lambda s: False,
                    _re=re, _repo_loop_repo_dir=lambda t, tr: None,
                    _run_hooks=lambda *a, **k: (self.hooks.append((a, k)) or {"blocked": False}),
                    _test_output_failed=lambda o: False, log=self.logs.append, os=os)

    def test_harbor_bridge_short_circuits(self):
        self.h._harbor_bridge_active = lambda s: True
        self.assertEqual(self.m.agent_stop_check(self.h, {}, "t", "sid"), "")
        self.assertEqual(self.hooks, [])

    def test_write_only_python_compiles(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "ok.py")
            Path(p).write_text("x = 1\n")
            out = {"trajectory": [{"ok": True, "tool": "fs_write", "args": {"path": p}}]}
            self.assertEqual(self.m.agent_stop_check(self.h, out, "napravi skriptu", "s"), "")
            self.assertTrue(any("WRITE_ONLY_PROOF_V1" in x for x in self.logs))
            self.assertEqual(self.hooks, [])

    def test_hook_blocks_and_disabled_env(self):
        self.h._run_hooks = lambda *a, **k: {"blocked": True, "reason": "not done"}
        with EnvPatch(GAMA_AGENT_STOP_HOOK="1", GAMA_UNCERTAINTY_GATE="0"):
            self.assertEqual(self.m.agent_stop_check(self.h, {"ok": False, "say": "s"}, "x", "s"), "not done")
            self.h._run_hooks = lambda *a, **k: {"blocked": True, "context": ["a", "b"]}
            self.assertEqual(self.m.agent_stop_check(self.h, {"ok": False}, "x", "s"), "a | b")
        with EnvPatch(GAMA_AGENT_STOP_HOOK="0"):
            self.assertEqual(self.m.agent_stop_check(self.h, {"ok": False}, "x", "s"), "")

    def test_hook_exception_is_swallowed(self):
        def boom(*a, **k):
            raise RuntimeError("hook exploded")
        self.h._run_hooks = boom
        with EnvPatch(GAMA_AGENT_STOP_HOOK="1", GAMA_UNCERTAINTY_GATE="0"):
            self.assertEqual(self.m.agent_stop_check(self.h, {"ok": False}, "x", "s"), "")
        self.assertTrue(any("skip" in x for x in self.logs))


if __name__ == "__main__":
    unittest.main()
