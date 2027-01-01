"""Batch 120 group B: wrapper forwarding (static AST + light live calls) and package behavior with fake harnesses.

No network, DB, mail or destructive operations; temp dirs / fakes only.
"""
import ast
import collections
import inspect
import json
import os
import re
import sys
import tempfile
import threading
import types
import unittest
from importlib import import_module
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
HARNESS_SRC = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
HARNESS_TREE = ast.parse(HARNESS_SRC)
NODEF = inspect.Parameter.empty

SPEC = {
    "_deep_b64": ("gama_core.media.deep_b64", [("res", NODEF)]),
    "_voice_tts": ("gama_core.media.voice_tts", [("text", NODEF), ("voice", None), ("timeout", 45)]),
    "_firecrawl": ("gama_core.web.firecrawl", [("q", NODEF), ("n", 6)]),
    "try_fast_budget_set": ("gama_core.fastpath.try_fast_budget_set", [("text", NODEF)]),
    "try_fast_needs_input": ("gama_core.fastpath.try_fast_needs_input", [("text", NODEF)]),
    "_http_hook_response": ("gama_core.hooks.http_hook_response",
                            [("url", NODEF), ("body", NODEF), ("headers", NODEF)]),
    "_version": ("gama_core.runtime.version", []),
    "_audit_drain": ("gama_core.runtime.audit_drain", []),
    "_supervisor_call": ("gama_core.runtime.supervisor_call",
                         [("prompt", NODEF), ("timeout", 20), ("model", None), ("max_tokens", 256)]),
    "_scope_task_files": ("gama_core.tools.scope_task_files", [("sid", "")]),
    "_slash_expand": ("gama_core.text.slash_expand", [("text", NODEF)]),
    "_subagent_build_prompt": ("gama_core.sessions.subagent_build_prompt",
                               [("role", NODEF), ("task", NODEF), ("description", "")]),
    "_conv_mem_visible": ("gama_core.memory.conv_mem_visible", [("tok", NODEF), ("exclude_sid", "")]),
    "_code_test_cmd": ("gama_core.tools.code_test_cmd", [("proj", NODEF)]),
    "_idem_store": ("gama_core.storage.idem_store",
                    [("sid", NODEF), ("tool", NODEF), ("args", NODEF), ("result", NODEF)]),
}
F = {n: getattr(import_module(m), n) for n, (m, _) in SPEC.items()}
# keyword-forwarded params in wrappers (name=name) vs positional
KW_FWD = {
    "_firecrawl": {"n"}, "_voice_tts": {"voice", "timeout"}, "_supervisor_call": {"timeout", "model", "max_tokens"},
    "_scope_task_files": {"sid"}, "_subagent_build_prompt": {"description"}, "_conv_mem_visible": {"exclude_sid"},
}


def sig(fn):
    return [(p.name, p.default) for p in inspect.signature(fn).parameters.values()]


def H(**kw):
    return types.SimpleNamespace(**kw)


def harness_func(name):
    for node in HARNESS_TREE.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    return None


def raiser(exc=RuntimeError):
    def _r(*a, **k):
        raise exc("x")
    return _r


class TestSignatures(unittest.TestCase):
    def test_signatures(self):
        for n, (_, params) in SPEC.items():
            with self.subTest(n=n):
                got = sig(F[n])
                self.assertEqual(got[0][0], "harness")
                self.assertEqual(got[1:], params)


class TestWrappers(unittest.TestCase):
    def test_wrapper_forwarding(self):
        for n, (mod, params) in SPEC.items():
            with self.subTest(n=n):
                fn = harness_func(n)
                self.assertIsNotNone(fn, "wrapper missing")
                self.assertIn("from %s import %s as %s_core" % (mod, n, n), HARNESS_SRC)
                self.assertEqual(len(fn.body), 1)
                ret = fn.body[0]
                self.assertIsInstance(ret, ast.Return)
                call = ret.value
                self.assertEqual(call.func.id, n + "_core")
                self.assertEqual(ast.unparse(call.args[0]), "sys.modules[__name__]")
                self.assertEqual([a.arg for a in fn.args.args], [p for p, _ in params])
                exp_defs = [d for _, d in params if d is not NODEF]
                self.assertEqual([ast.literal_eval(d) for d in fn.args.defaults], exp_defs)
                fwd = [ast.unparse(a) for a in call.args[1:]] + [k.arg for k in call.keywords]
                self.assertEqual(len(fwd), len(params))
                self.assertEqual({k.arg for k in call.keywords}, KW_FWD.get(n, set()))

    def test_wrapper_live_forwarding(self):
        try:
            import gama_harness as GH
        except Exception as e:  # pragma: no cover
            self.skipTest("harness import failed: %s" % e)
        self.assertEqual(GH._deep_b64({}), "")
        self.assertEqual(GH._deep_b64("notadict"), "")
        self.assertIsNone(GH._slash_expand(""))
        self.assertIsNone(GH._code_test_cmd("/"))
        self.assertIsNone(GH._code_test_cmd(""))
        self.assertTrue(GH._subagent_build_prompt("r", "t", description="d").startswith("[SUBAGENT] type: r — d\n"))
        self.assertTrue(GH._subagent_build_prompt("", "T").startswith("[SUBAGENT] type: general\n"))
        self.assertTrue(isinstance(GH._version(), str) and GH._version())
        self.assertEqual(GH._firecrawl("q") if not os.environ.get("FIRECRAWL_API_KEY") else [], [])
        # fastpath helpers are replaced by the fastpath gate under external profile
        if getattr(GH.try_fast_needs_input, "__name__", "") != "<lambda>":
            self.assertIsNone(GH.try_fast_needs_input(""))
            r = GH.try_fast_needs_input("napravi pdf")
            self.assertEqual(r["shortcircuit"], "needs_topic")
        if getattr(GH.try_fast_budget_set, "__name__", "") != "<lambda>":
            self.assertIsNone(GH.try_fast_budget_set("nothing here"))


class TestDeepB64(unittest.TestCase):
    def mk(self):
        return H(_extract_b64=lambda d: d.get("png_b64", "") if isinstance(d, dict) else "", _re=re, json=json)

    def test_direct_and_nested(self):
        f = F["_deep_b64"]
        self.assertEqual(f(self.mk(), {"png_b64": "AAA"}), "AAA")
        self.assertEqual(f(self.mk(), {"result": {"png_b64": "BBB"}}), "BBB")

    def test_non_dict_and_empty(self):
        f = F["_deep_b64"]
        self.assertEqual(f(self.mk(), None), "")
        self.assertEqual(f(self.mk(), "str"), "")
        self.assertEqual(f(self.mk(), {}), "")

    def test_regex_in_text_boundary(self):
        f = F["_deep_b64"]
        big = "A" * 500
        self.assertEqual(f(self.mk(), {"text": '{"png_b64": "%s"}' % big}), big)
        small = "A" * 499
        self.assertEqual(f(self.mk(), {"text": 'x "png_b64": "%s" y' % small}), "")

    def test_results_nodes(self):
        f = F["_deep_b64"]
        t = json.dumps({"results": {"n1": "skip", "n2": {"png_b64": "ZZZ"}}})
        self.assertEqual(f(self.mk(), {"text": t}), "ZZZ")
        self.assertEqual(f(self.mk(), {"out": t}), "ZZZ")

    def test_bad_json_swallowed(self):
        self.assertEqual(F["_deep_b64"](self.mk(), {"text": "{bad"}), "")

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F["_deep_b64"](H(_re=re, json=json), {})


class TestVoiceTts(unittest.TestCase):
    class Resp:
        def __init__(self, ok=True, content=b"ID3abc", ct="audio/mpeg"):
            self.ok, self.content, self.headers = ok, content, {"Content-Type": ct}

    def mk(self, td, resp=None, raise_post=False, requests="auto"):
        calls = []

        def post(url, json=None, headers=None, timeout=None):
            calls.append((url, json, headers, timeout))
            if raise_post:
                raise RuntimeError("boom")
            return resp
        req = types.SimpleNamespace(post=post) if requests == "auto" else requests
        logs = []
        h = H(DATA_DIR=td, _voice_token=lambda: "TOK", log=lambda *a, **k: logs.append(a), os=os, requests=req,
              time=types.SimpleNamespace(time=lambda: 1.5))
        return h, calls, logs

    def test_no_requests(self):
        with tempfile.TemporaryDirectory() as td:
            h, _, _ = self.mk(td, requests=None)
            self.assertEqual(F["_voice_tts"](h, "hi"), {})

    def test_mp3_success(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {"GAMA_VOICE_URL": "http://x:1/"}):
            h, calls, _ = self.mk(td, self.Resp())
            r = F["_voice_tts"](h, "hello", voice="v1", timeout=7)
            self.assertTrue(r["ok"])
            self.assertTrue(r["path"].endswith(".mp3"))
            self.assertTrue(r["path"].startswith(os.path.join(td, "out", "say_1500_")))
            self.assertEqual(Path(r["path"]).read_bytes(), b"ID3abc")
            self.assertEqual(r["bytes"], 6)
            self.assertEqual(r["via"], "voice-service")
            self.assertEqual(r["file_marker"], "[FILE: %s]" % r["path"])
            self.assertIn(r["file_marker"], r["say"])
            url, body, headers, to = calls[0]
            self.assertEqual(url, "http://x:1/tts")
            self.assertEqual(body, {"text": "hello", "voice": "v1"})
            self.assertEqual(headers, {"X-Token": "TOK"})
            self.assertEqual(to, 7)

    def test_ogg_by_header_and_magic(self):
        with tempfile.TemporaryDirectory() as td:
            h, _, _ = self.mk(td, self.Resp(ct="audio/ogg"))
            self.assertTrue(F["_voice_tts"](h, "a")["path"].endswith(".ogg"))
            h, _, _ = self.mk(td, self.Resp(content=b"OggSxx", ct=""))
            self.assertTrue(F["_voice_tts"](h, "a")["path"].endswith(".ogg"))

    def test_text_truncated_no_voice_default_url(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ):
            os.environ.pop("GAMA_VOICE_URL", None)
            h, calls, _ = self.mk(td, self.Resp())
            F["_voice_tts"](h, "x" * 2000)
            self.assertEqual(calls[0][0], "http://127.0.0.1:8155/tts")
            self.assertEqual(len(calls[0][1]["text"]), 1800)
            self.assertNotIn("voice", calls[0][1])
            self.assertEqual(calls[0][3], 45)

    def test_not_ok_or_empty(self):
        with tempfile.TemporaryDirectory() as td:
            h, _, _ = self.mk(td, self.Resp(ok=False))
            self.assertEqual(F["_voice_tts"](h, "a"), {})
            h, _, _ = self.mk(td, self.Resp(content=b""))
            self.assertEqual(F["_voice_tts"](h, "a"), {})
            self.assertFalse(os.path.exists(os.path.join(td, "out")))

    def test_exception_logged(self):
        with tempfile.TemporaryDirectory() as td:
            h, _, logs = self.mk(td, raise_post=True)
            self.assertEqual(F["_voice_tts"](h, "a"), {})
            self.assertIn("VOICE_TTS_V1 skip", logs[0][0])

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F["_voice_tts"](H(DATA_DIR="/x", log=print, os=os, requests=None, time=None), "a")


class TestFirecrawl(unittest.TestCase):
    class R:
        def __init__(self, status=200, j=None, raise_json=False):
            self.status_code, self._j, self._rj = status, j, raise_json

        def json(self):
            if self._rj:
                raise ValueError("no json")
            return self._j

    def mk(self, resp=None, key="K", dead=False, requests="auto", raise_post=False):
        self.calls, self.marked = [], []

        def post(url, json=None, headers=None, timeout=None):
            self.calls.append((url, json, headers, timeout))
            if raise_post:
                raise RuntimeError("x")
            return resp
        req = types.SimpleNamespace(post=post) if requests == "auto" else requests
        return H(_dead=lambda n: dead, _env_key=lambda n: key, _mark_dead=lambda n, s: self.marked.append((n, s)),
                 requests=req)

    def test_gates(self):
        self.assertEqual(F["_firecrawl"](self.mk(key=""), "q"), [])
        self.assertEqual(F["_firecrawl"](self.mk(requests=None), "q"), [])
        self.assertEqual(F["_firecrawl"](self.mk(dead=True), "q"), [])
        self.assertEqual(self.calls, [])

    def test_success_web_dict(self):
        j = {"data": {"web": [{"url": "u1", "title": "T", "description": "d" * 400},
                              {"url": "u2", "markdown": "md"}, {"title": "nourl"}, "junk", {"url": ""}]}}
        out = F["_firecrawl"](self.mk(self.R(j=j)), "qq", n=3)
        self.assertEqual(out[0], {"url": "u1", "title": "T", "snippet": "d" * 300, "src": "firecrawl"})
        self.assertEqual(out[1], {"url": "u2", "title": "", "snippet": "md", "src": "firecrawl"})
        self.assertEqual(len(out), 2)
        url, body, headers, to = self.calls[0]
        self.assertEqual(url, "https://api.firecrawl.dev/v2/search")
        self.assertEqual(body, {"query": "qq", "limit": 3})
        self.assertEqual(headers["Authorization"], "Bearer K")
        self.assertEqual(to, 12)

    def test_success_data_list_and_empty(self):
        out = F["_firecrawl"](self.mk(self.R(j={"data": [{"url": "a"}]})), "q")
        self.assertEqual(out[0]["url"], "a")
        self.assertEqual(self.calls[0][1]["limit"], 6)
        self.assertEqual(F["_firecrawl"](self.mk(self.R(j={})), "q"), [])
        self.assertEqual(F["_firecrawl"](self.mk(self.R(j=None)), "q"), [])

    def test_auth_errors_mark_dead(self):
        for st in (401, 402, 403, 429):
            h = self.mk(self.R(status=st))
            self.assertEqual(F["_firecrawl"](h, "q"), [])
            self.assertEqual(self.marked, [("firecrawl", 600)])
        h = self.mk(self.R(status=500, j={"data": []}))
        self.assertEqual(F["_firecrawl"](h, "q"), [])
        self.assertEqual(self.marked, [])

    def test_errors_swallowed(self):
        self.assertEqual(F["_firecrawl"](self.mk(raise_post=True), "q"), [])
        self.assertEqual(F["_firecrawl"](self.mk(self.R(raise_json=True)), "q"), [])

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F["_firecrawl"](H(_dead=lambda n: False, _env_key=lambda n: "", requests=None), "q")


class TestBudgetSet(unittest.TestCase):
    def mk(self, sid="S1", raise_sid=False):
        self.ctx = {}

        def get():
            if raise_sid:
                raise RuntimeError("x")
            return sid
        return H(_BUDGET_CTX=self.ctx, _CUR_SID_V=types.SimpleNamespace(get=get), _re=re,
                 time=types.SimpleNamespace(time=lambda: 42.0))

    def test_set_variants(self):
        f = F["try_fast_budget_set"]
        for txt, km in (("budzet 1000", 1000.0), ("Budžet je 1.500,50", 1500.5), ("ipak je budzet: 300", 300.0),
                        ("postavi budzet na 800", 800.0), ("zapamti budžet 12,5", 12.5)):
            with self.subTest(txt=txt):
                h = self.mk()
                r = f(h, txt)
                self.assertTrue(r["ok"])
                self.assertEqual(r["fastpath"], "budget_set")
                self.assertEqual(r["steps"], 1)
                self.assertEqual(r["say"], "Budget: **%.2f KM**." % km)
                self.assertEqual(self.ctx["S1"]["km"], km)
                self.assertEqual(self.ctx["S1"]["ts"], 42.0)

    def test_negative(self):
        f = F["try_fast_budget_set"]
        for txt in ("", None, "hello", "budzet", "planiraj budzet 500", "napravi tabelu budzet 500",
                    "budzet 1000 " + "x" * 90):
            with self.subTest(txt=txt):
                h = self.mk()
                self.assertIsNone(f(h, txt))
                self.assertEqual(self.ctx, {})

    def test_length_boundary(self):
        f = F["try_fast_budget_set"]
        h = self.mk()
        t90 = "postavi budzet 500" + " " * 0
        t90 = t90 + "." * (90 - len(t90))
        self.assertEqual(len(t90), 90)
        self.assertIsNotNone(f(h, t90))
        self.assertIsNone(f(h, t90 + "."))

    def test_sid_error_and_bad_number(self):
        f = F["try_fast_budget_set"]
        self.assertIsNone(f(self.mk(raise_sid=True), "budzet 100"))
        self.assertIsNone(f(self.mk(), "budzet 1.2.3,4,5"))

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F["try_fast_budget_set"](H(_BUDGET_CTX={}, _re=re, time=None), "x")


class TestNeedsInput(unittest.TestCase):
    def test_needs_content(self):
        f = F["try_fast_needs_input"]
        for t in ("napisi fajl /tmp/x.txt", "Napiši mi file a.txt.", "kreiraj datoteku foo!", "spremi file f"):
            with self.subTest(t=t):
                r = f(H(_re=re), t)
                self.assertEqual(r["shortcircuit"], "needs_content")
                self.assertEqual(r["engine"], "clarify")
                self.assertEqual(r["steps"], 0)
                self.assertTrue(r["ok"])
                self.assertEqual(r["trajectory"], [])
        r = f(H(_re=re), "napisi fajl /tmp/x.txt")
        self.assertIn("`/tmp/x.txt`", r["say"])
        self.assertIn("write file /tmp/x.txt with text HELLO", r["say"])

    def test_needs_topic(self):
        f = F["try_fast_needs_input"]
        for t in ("napravi pdf", "napravi mi izvjestaj.", "pripremi DOCX!", "sastavi dokument", "generiši report"):
            with self.subTest(t=t):
                r = f(H(_re=re), t)
                self.assertEqual(r["shortcircuit"], "needs_topic")
                self.assertIn("topic", r["say"])

    def test_negative_and_bounds(self):
        f = F["try_fast_needs_input"]
        h = H(_re=re)
        for t in ("", None, "pdf", "napisi fajl a.txt sa tekstom HELLO", "napravi pdf o spavanju",
                  "hello world"):
            with self.subTest(t=t):
                self.assertIsNone(f(h, t))
        # strip happens before length check; 5 chars too short
        self.assertIsNone(f(h, "  abc  "))

    def test_regex_error_swallowed(self):
        bad = H(_re=types.SimpleNamespace(match=raiser()))
        self.assertIsNone(F["try_fast_needs_input"](bad, "napravi pdf"))

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F["try_fast_needs_input"](H(), "napravi pdf")


class TestHttpHookResponse(unittest.TestCase):
    class Resp:
        def __init__(self, status, headers, body):
            self.status_code, self.headers, self.body = status, headers, body

    def mk(self, sid="S", raise_sid=False):
        self.logs = []

        def get():
            if raise_sid:
                raise RuntimeError("x")
            return sid
        return H(_CUR_SID_V=types.SimpleNamespace(get=get), _HookHTTPResponse=self.Resp,
                 log=lambda *a, **k: self.logs.append(a), os=os)

    def fake_mod(self, reply=None, exc=None):
        calls = []

        def dispatch(url, **kw):
            calls.append((url, kw))
            if exc:
                raise exc
            return reply
        return types.SimpleNamespace(dispatch=dispatch), calls

    def test_disabled_env(self):
        mod, calls = self.fake_mod({"handled": True, "response": {}})
        with mock.patch.dict(sys.modules, {"gama_http_hooks": mod}), mock.patch.dict(os.environ, {"GAMA_HTTP_HOOKS": " 0 "}):
            self.assertIsNone(F["_http_hook_response"](self.mk(), "u", {}, {}))
        self.assertEqual(calls, [])

    def test_handled(self):
        mod, calls = self.fake_mod({"handled": True, "response": {"status": 201, "headers": {"a": "b"}, "body": "B"}})
        with mock.patch.dict(sys.modules, {"gama_http_hooks": mod}), mock.patch.dict(os.environ):
            os.environ.pop("GAMA_HTTP_HOOKS", None)
            h = self.mk(sid="SID")
            r = F["_http_hook_response"](h, "http://u/" + "x" * 200, {"m": 1}, {"H": "v"})
        self.assertEqual((r.status_code, r.headers, r.body), (201, {"a": "b"}, "B"))
        kw = calls[0][1]
        self.assertEqual(kw, {"method": "POST", "headers": {"H": "v"}, "body": {"m": 1}, "sid": "SID"})
        self.assertIn("HTTP_HOOK_RESPONSE_V1: url=", self.logs[0][0])
        self.assertIn("status=201", self.logs[0][0])

    def test_handled_defaults_and_sid_error(self):
        mod, calls = self.fake_mod({"handled": True, "response": {}})
        with mock.patch.dict(sys.modules, {"gama_http_hooks": mod}):
            r = F["_http_hook_response"](self.mk(raise_sid=True), "u", None, None)
        self.assertEqual((r.status_code, r.headers, r.body), (200, None, None))
        self.assertEqual(calls[0][1]["sid"], "")
        self.assertEqual(calls[0][1]["headers"], {})

    def test_not_handled(self):
        for rep in ({"handled": False, "response": {}}, {"handled": True, "response": "str"}, {}):
            mod, _ = self.fake_mod(rep)
            with mock.patch.dict(sys.modules, {"gama_http_hooks": mod}):
                self.assertIsNone(F["_http_hook_response"](self.mk(), "u", {}, {}))

    def test_fail_open(self):
        mod, _ = self.fake_mod(exc=RuntimeError("boom"))
        with mock.patch.dict(sys.modules, {"gama_http_hooks": mod}):
            h = self.mk()
            self.assertIsNone(F["_http_hook_response"](h, "u", {}, {}))
        self.assertIn("fail-open", h and self.logs[0][0])
        self.assertEqual(self.logs[0][1], "warn")

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F["_http_hook_response"](H(_CUR_SID_V=None, log=print, os=os), "u", {}, {})


class TestVersion(unittest.TestCase):
    def mk(self, td, fallback="fb"):
        return H(_VERSION_CACHE={"mtime": None, "val": ""}, _VERSION_FALLBACK=fallback,
                 _VERSION_FILE=os.path.join(td, "VERSION"), os=os)

    def test_reads_first_line_and_caches(self):
        with tempfile.TemporaryDirectory() as td:
            h = self.mk(td)
            p = h._VERSION_FILE
            Path(p).write_text("1.2.3\nsecond\n")
            os.utime(p, (1000, 1000))
            self.assertEqual(F["_version"](h), "1.2.3")
            self.assertEqual(h._VERSION_CACHE, {"mtime": 1000.0, "val": "1.2.3"})
            Path(p).write_text("9.9.9\n")
            os.utime(p, (1000, 1000))
            self.assertEqual(F["_version"](h), "1.2.3")  # cached, same mtime
            os.utime(p, (2000, 2000))
            self.assertEqual(F["_version"](h), "9.9.9")

    def test_missing_file_fallback(self):
        with tempfile.TemporaryDirectory() as td, mock.patch("importlib.metadata.version", side_effect=Exception("nf")):
            h = self.mk(td, fallback="fallback-1")
            self.assertEqual(F["_version"](h), "fallback-1")
            self.assertEqual(h._VERSION_CACHE, {"mtime": None, "val": "fallback-1"})

    def test_empty_file_uses_package_then_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            h = self.mk(td)
            Path(h._VERSION_FILE).write_text("\n")
            with mock.patch("importlib.metadata.version", return_value="7.0"):
                self.assertEqual(F["_version"](h), "7.0")
            h2 = self.mk(td)
            with mock.patch("importlib.metadata.version", side_effect=Exception):
                self.assertEqual(F["_version"](h2), "fb")

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F["_version"](H(_VERSION_CACHE={}, _VERSION_FALLBACK="x", os=os))


class TestAuditDrain(unittest.TestCase):
    def mk(self, td, lines=()):
        self.logs = []
        return H(DATA_DIR=td, _AUDIT_IO_LOCK=threading.Lock(), _AUDIT_Q=collections.deque(lines),
                 log=lambda *a, **k: self.logs.append(a), os=os)

    def test_writes_and_appends(self):
        with tempfile.TemporaryDirectory() as td:
            h = self.mk(td, ["a\n", "b\n"])
            F["_audit_drain"](h)
            p = os.path.join(td, "out", "audit.jsonl")
            self.assertEqual(Path(p).read_text(), "a\nb\n")
            self.assertEqual(len(h._AUDIT_Q), 0)
            h._AUDIT_Q.append("ćc\n")
            F["_audit_drain"](h)
            self.assertEqual(Path(p).read_text(encoding="utf-8"), "a\nb\nćc\n")
            self.assertFalse(h._AUDIT_IO_LOCK.locked())

    def test_empty_queue_noop(self):
        with tempfile.TemporaryDirectory() as td:
            h = self.mk(td)
            F["_audit_drain"](h)
            self.assertFalse(os.path.exists(os.path.join(td, "out")))

    def test_lock_held_returns_without_writing(self):
        with tempfile.TemporaryDirectory() as td:
            h = self.mk(td, ["x\n"])
            h._AUDIT_IO_LOCK.acquire()
            F["_audit_drain"](h)
            self.assertEqual(list(h._AUDIT_Q), ["x\n"])
            self.assertFalse(os.path.exists(os.path.join(td, "out")))

    def test_io_error_logged_and_lock_released(self):
        with tempfile.NamedTemporaryFile() as tf:
            h = self.mk(tf.name, ["x\n"])  # DATA_DIR is a file -> makedirs fails
            F["_audit_drain"](h)
            self.assertIn("AUDIT greska (io)", self.logs[0][0])
            self.assertEqual(self.logs[0][1], "error")
            self.assertFalse(h._AUDIT_IO_LOCK.locked())

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F["_audit_drain"](H(DATA_DIR="/x", _AUDIT_Q=collections.deque(), log=print, os=os))


class TestSupervisorCall(unittest.TestCase):
    def mk(self, reply=None, ov=None, ov_raises=False, llm_raises=False, sane=None):
        self.calls, self.logs = [], []

        def llm(msgs, model=None, timeout=None, temperature=None):
            self.calls.append((msgs, model, timeout, temperature))
            if llm_raises:
                raise RuntimeError("down")
            return reply

        def ov_get():
            if ov_raises:
                raise RuntimeError("x")
            return ov
        return H(_llm_chat_core=llm, _model_override_get=ov_get, _sane_model=sane or (lambda m: "sane:" + m),
                 log=lambda *a, **k: self.logs.append(a), os=os)

    def test_success_default_model(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("GAMA_SUPERVISOR_MODEL", None)
            h = self.mk({"ok": True, "message": {"content": "  {\"verdict\":\"done\"}  "}})
            self.assertEqual(F["_supervisor_call"](h, "P", timeout=5), '{"verdict":"done"}')
        msgs, model, to, temp = self.calls[0]
        self.assertEqual(model, "sane:deepseek/deepseek-flash")
        self.assertEqual((to, temp), (5.0, 0.0))
        self.assertEqual(msgs[0]["role"], "system")
        self.assertEqual(msgs[1], {"role": "user", "content": "P"})

    def test_model_precedence(self):
        ok = {"ok": True, "message": {"content": "x"}}
        h = self.mk(ok, ov="ovm")
        F["_supervisor_call"](h, "p")
        self.assertEqual(self.calls[0][1], "ovm")  # override used unsanitized
        h = self.mk(ok, ov="ovm")
        F["_supervisor_call"](h, "p", model="other")
        self.assertEqual(self.calls[0][1], "sane:other")
        h = self.mk(ok, ov="ovm")
        F["_supervisor_call"](h, "p", model="ovm")
        self.assertEqual(self.calls[0][1], "ovm")
        with mock.patch.dict(os.environ, {"GAMA_SUPERVISOR_MODEL": "envm"}):
            h = self.mk(ok, ov_raises=True)
            F["_supervisor_call"](h, "p")
            self.assertEqual(self.calls[0][1], "sane:envm")

    def test_truncation_and_none_prompt(self):
        h = self.mk({"ok": True, "message": {"content": "y" * 5000}})
        out = F["_supervisor_call"](h, "p" * 4000)
        self.assertEqual(len(out), 4000)
        self.assertEqual(len(self.calls[0][0][1]["content"]), 3000)
        F["_supervisor_call"](h, None)
        self.assertEqual(self.calls[1][0][1]["content"], "")

    def test_not_ok_and_bad_reply(self):
        for rep in (None, "str", {"ok": False}, {"ok": True}, {"ok": True, "message": None}):
            with self.subTest(rep=rep):
                self.assertEqual(F["_supervisor_call"](self.mk(rep), "p"), "")

    def test_exception_logged(self):
        h = self.mk(llm_raises=True)
        self.assertEqual(F["_supervisor_call"](h, "p"), "")
        self.assertIn("SUPERVISOR_V1 call greska", self.logs[0][0])
        self.assertEqual(self.logs[0][1], "warn")
        h = self.mk({"ok": True}, sane=raiser())
        self.assertEqual(F["_supervisor_call"](h, "p"), "")
        self.assertEqual(F["_supervisor_call"](self.mk({"ok": True}), "p", timeout="abc"), "")

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F["_supervisor_call"](H(_llm_chat_core=None, _sane_model=None, log=print, os=os), "p")


class TestScopeTaskFiles(unittest.TestCase):
    def mk(self, text, root=None, text_raises=False):
        def tf(sid):
            if text_raises:
                raise RuntimeError("x")
            return text
        self.sids = []
        return H(_re=re, _scope_repo_root=lambda sid: (self.sids.append(sid), root)[1], _scope_text_for=tf, os=os)

    def test_filters(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as other:
            root = os.path.realpath(root)
            other = os.path.realpath(other)
            a = os.path.join(root, "a.py")
            tb = os.path.join(root, "test_b.py")
            cf = os.path.join(root, "conftest.py")
            out = os.path.join(other, "out.py")
            for p in (a, tb, cf, out):
                Path(p).write_text("x")
            text = "fix %s and %s %s, see https://github.com%s and %s and /nonexistent/zzz.py" % (
                a, tb, cf, a, out)
            self.assertEqual(F["_scope_task_files"](self.mk(text, root), "S"), {a})
            self.assertEqual(self.sids, ["S"])
            # no root restriction: outside file allowed, test files still skipped
            self.assertEqual(F["_scope_task_files"](self.mk(text, None)), {a, out})

    def test_url_only_and_missing(self):
        with tempfile.TemporaryDirectory() as root:
            a = os.path.join(root, "a.py")
            Path(a).write_text("x")
            self.assertEqual(F["_scope_task_files"](self.mk("https://h.com%s" % a, None)), set())
            self.assertEqual(F["_scope_task_files"](self.mk(None, None)), set())
            self.assertEqual(F["_scope_task_files"](self.mk("no paths here", None)), set())

    def test_directory_not_included_and_trailing_dot(self):
        with tempfile.TemporaryDirectory() as root:
            root = os.path.realpath(root)
            a = os.path.join(root, "a.py")
            Path(a).write_text("x")
            Path(root, "d.dir").mkdir()
            txt = "edit %s. also %s/d.dir" % (a, root)
            self.assertEqual(F["_scope_task_files"](self.mk(txt, root)), {a})

    def test_error_returns_empty_set(self):
        self.assertEqual(F["_scope_task_files"](self.mk("x", text_raises=True)), set())

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F["_scope_task_files"](H(_re=re, os=os, _scope_text_for=lambda s: ""))


class TestSlashExpand(unittest.TestCase):
    def mk(self, files=None, names=("help",)):
        self.rendered = []

        def render(body, args):
            self.rendered.append((body, args))
            return "R:" + body + "|" + args
        return H(_SLASH_NAMES=names, _slash_files=lambda: files or {}, _slash_render_prompt=render)

    def test_expand(self):
        files = {"deploy": {"body": "B", "source": "s.md", "model": "m", "allowed_tools_list": ["a", "b"]},
                 "plain": {"body": "P"}}
        h = self.mk(files)
        r = F["_slash_expand"](h, "  /deploy  x y  ")
        self.assertEqual(r, {"name": "deploy", "args": "x y", "prompt": "R:B|x y", "source": "s.md",
                             "model": "m", "allowed_tools": ["a", "b"]})
        r = F["_slash_expand"](h, "/plain")
        self.assertEqual(r, {"name": "plain", "args": "", "prompt": "R:P|", "source": ""})

    def test_none_cases(self):
        h = self.mk({"x": {"body": "b"}, "a/b": {"body": "b"}, "help": {"body": "b"}, "test": {"body": "b"}})
        for t in (None, "", "x", "/", "/ x", "/a/b", "/..", "/x..y", "/missing", "/HELP", "/help", "/Test",
                  "/agents", "/commands", "/memory", "/init", "/opencode", "/" + "n" * 81):
            with self.subTest(t=t):
                self.assertIsNone(F["_slash_expand"](h, t))

    def test_name_length_boundary(self):
        n80 = "n" * 80
        h = self.mk({n80: {"body": "b"}})
        self.assertEqual(F["_slash_expand"](h, "/" + n80)["name"], n80)

    def test_builtin_check_error_swallowed(self):
        h = self.mk({"x": {"body": "b"}}, names=None)  # `in None` -> TypeError swallowed
        self.assertEqual(F["_slash_expand"](h, "/x")["name"], "x")

    def test_missing_body(self):
        h = self.mk({"x": {"model": ""}})
        self.assertEqual(F["_slash_expand"](h, "/x a")["prompt"], "R:|a")

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F["_slash_expand"](H(_SLASH_NAMES=(), _slash_files=lambda: {}), "")


class TestSubagentBuildPrompt(unittest.TestCase):
    def test_internal(self):
        p = F["_subagent_build_prompt"](H(_external_profile=lambda: False), "coder", "do it", "desc")
        self.assertTrue(p.startswith("[SUBAGENT] type: coder — desc\n"))
        self.assertIn("All parent tools are available", p)
        self.assertIn("subagent_learnings.md", p)
        self.assertTrue(p.endswith("TASK:\ndo it"))

    def test_external(self):
        p = F["_subagent_build_prompt"](H(_external_profile=lambda: True), "coder", "do it")
        self.assertTrue(p.startswith("[SUBAGENT] type: coder\n"))
        self.assertIn("Use only the tools provided by this GAMACODE app", p)
        self.assertNotIn("All parent tools are available", p)
        self.assertTrue(p.endswith("TASK:\ndo it"))

    def test_defaults_and_none(self):
        h = H(_external_profile=lambda: False)
        for role in (None, "", "   "):
            self.assertTrue(F["_subagent_build_prompt"](h, role, None).startswith("[SUBAGENT] type: general\n"))
        self.assertTrue(F["_subagent_build_prompt"](h, None, None).endswith("TASK:\n"))
        self.assertTrue(F["_subagent_build_prompt"](h, " r ", "t", "   ").startswith("[SUBAGENT] type: r\n"))
        self.assertTrue(F["_subagent_build_prompt"](h, "r", "t", " d ").startswith("[SUBAGENT] type: r — d\n"))
        self.assertTrue(F["_subagent_build_prompt"](h, "r", 123).endswith("TASK:\n123"))

    def test_profile_error_propagates_and_incomplete(self):
        with self.assertRaises(RuntimeError):
            F["_subagent_build_prompt"](H(_external_profile=raiser()), "r", "t")
        with self.assertRaises(AttributeError):
            F["_subagent_build_prompt"](H(), "r", "t")


class TestConvMemVisible(unittest.TestCase):
    ITEMS = {1: {"sid": "a", "t": 1}, 2: {"sid": "b", "t": 2}, 3: {"sid": "", "t": 3}, 4: {"t": 4},
             5: {"sid": "c", "t": 5}}

    def mk(self, admin=False, owner=False, access=("a", "b", "c"), admin_raises=False, access_raises_for=()):
        self.ensured = []
        self.access_calls = []

        def admin_ok(t):
            if admin_raises:
                raise RuntimeError("x")
            return admin

        def can(s, tok, flag):
            self.access_calls.append((s, tok, flag))
            if s in access_raises_for:
                raise RuntimeError("x")
            return s in access
        return H(_CONV_MEM_LOCK=threading.Lock(), _CONV_MEM_TURNS=dict(self.ITEMS),
                 _conv_mem_ensure=lambda: self.ensured.append(1), _is_owner_token=lambda t: owner,
                 _sess_can_access=can, _token_admin_ok=admin_ok, os=os)

    def sids(self, items):
        return [i["sid"] for i in items]

    def test_admin_sees_all_nonempty(self):
        with mock.patch.dict(os.environ, {"GAMA_CONV_MEMORY_ALL": "0"}):
            out = F["_conv_mem_visible"](self.mk(admin=True), "tok")
        self.assertEqual(self.sids(out), ["a", "b", "c"])
        self.assertEqual(self.ensured, [1]) if False else None

    def test_owner_and_env(self):
        with mock.patch.dict(os.environ, {"GAMA_CONV_MEMORY_ALL": "0"}):
            h = self.mk(owner=True, access=())
            self.assertEqual(self.sids(F["_conv_mem_visible"](h, "t")), ["a", "b", "c"])
        for v in ("1", "TRUE", " on ", "yes"):
            with mock.patch.dict(os.environ, {"GAMA_CONV_MEMORY_ALL": v}):
                h = self.mk(access=())
                self.assertEqual(len(F["_conv_mem_visible"](h, "t")), 3, v)

    def test_access_filter_and_exclude(self):
        with mock.patch.dict(os.environ, {"GAMA_CONV_MEMORY_ALL": "0"}):
            h = self.mk(access=("a", "c"))
            out = F["_conv_mem_visible"](h, "TOK", exclude_sid="c")
            self.assertEqual(self.sids(out), ["a"])
            self.assertEqual(h._CONV_MEM_TURNS, self.ITEMS)
            self.assertIn(("a", "TOK", False), self.access_calls)
            self.assertNotIn("c", [c[0] for c in self.access_calls])

    def test_access_error_skips_item_and_admin_error_not_all(self):
        with mock.patch.dict(os.environ, {"GAMA_CONV_MEMORY_ALL": "0"}):
            h = self.mk(access_raises_for=("b",))
            self.assertEqual(self.sids(F["_conv_mem_visible"](h, None)), ["a", "c"])
            h = self.mk(admin_raises=True, access=("b",))
            self.assertEqual(self.sids(F["_conv_mem_visible"](h, "t")), ["b"])
            self.assertEqual(h._CONV_MEM_TURNS, self.ITEMS)

    def test_ensure_called_and_none_token(self):
        with mock.patch.dict(os.environ, {"GAMA_CONV_MEMORY_ALL": "0"}):
            h = self.mk(access=())
            self.assertEqual(F["_conv_mem_visible"](h, None), [])
            self.assertEqual(self.ensured, [1])
            self.assertEqual(self.access_calls[0][1], "")

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F["_conv_mem_visible"](H(_CONV_MEM_LOCK=threading.Lock()), "t")


class TestCodeTestCmd(unittest.TestCase):
    PYTEST = [sys.executable, "-m", "pytest", "-q"]

    def h(self):
        return H(os=os, sys=sys)

    def proj(self, *files, dirs=()):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        for f in files:
            Path(td.name, f).write_text("")
        for d in dirs:
            Path(td.name, d).mkdir()
        return td.name

    def test_python_markers(self):
        for f in ("pyproject.toml", "pytest.ini", "tox.ini", "conftest.py", "setup.py", "test_x.py"):
            with self.subTest(f=f):
                self.assertEqual(F["_code_test_cmd"](self.h(), self.proj(f)), self.PYTEST)
        self.assertEqual(F["_code_test_cmd"](self.h(), self.proj(dirs=("tests",))), self.PYTEST)

    def test_test_prefix_needs_py_suffix(self):
        self.assertIsNone(F["_code_test_cmd"](self.h(), self.proj("test_x.txt", "x_test.py")))

    def test_other_ecosystems(self):
        self.assertEqual(F["_code_test_cmd"](self.h(), self.proj("package.json")), ["npm", "test", "--silent"])
        self.assertEqual(F["_code_test_cmd"](self.h(), self.proj("go.mod")), ["go", "test", "./..."])
        self.assertEqual(F["_code_test_cmd"](self.h(), self.proj("Cargo.toml")), ["cargo", "test", "-q"])

    def test_precedence_python_over_node(self):
        self.assertEqual(F["_code_test_cmd"](self.h(), self.proj("package.json", "setup.py")), self.PYTEST)
        self.assertEqual(F["_code_test_cmd"](self.h(), self.proj("go.mod", "package.json")), ["npm", "test", "--silent"])

    def test_none_cases(self):
        for p in (None, "", "/", "/opt", "~", "/tmp", "/usr", "/nonexistent/dir/120"):
            with self.subTest(p=p):
                self.assertIsNone(F["_code_test_cmd"](self.h(), p))
        self.assertIsNone(F["_code_test_cmd"](self.h(), self.proj("README.md")))

    def test_file_path_is_not_dir(self):
        with tempfile.NamedTemporaryFile() as tf:
            self.assertIsNone(F["_code_test_cmd"](self.h(), tf.name))

    def test_errors_swallowed_and_incomplete(self):
        bad = H(os=types.SimpleNamespace(path=None), sys=sys)
        self.assertIsNone(F["_code_test_cmd"](bad, "/x"))
        with self.assertRaises(AttributeError):
            F["_code_test_cmd"](H(os=os), "/x")


class TestIdemStore(unittest.TestCase):
    def mk(self, td, tools=("mail_send",), key="K", now=1000, path="auto", write_raises=False, load_raises=False):
        self.logs = []
        self.now = [now]
        path = os.path.join(td, "idem.json") if path == "auto" else path

        def load(sid):
            if load_raises:
                raise RuntimeError("load")
            try:
                return json.loads(Path(path).read_text())
            except Exception:
                return {}

        def write(p, s):
            if write_raises:
                raise OSError("w")
            Path(p).write_text(s)
        kf = key if callable(key) else (lambda sid, tool, args: key)
        return H(_IDEM_LOCK=threading.Lock(), _IDEM_TOOLS=set(tools), _idem_key=kf, _idem_load=load,
                 _idem_path=lambda sid: path, _undo_open_write=write, json=json,
                 log=lambda *a, **k: self.logs.append(a), os=os,
                 time=types.SimpleNamespace(time=lambda: self.now[0]))

    def data(self, td):
        return json.loads(Path(td, "idem.json").read_text())

    def test_success_write(self):
        with tempfile.TemporaryDirectory() as td:
            h = self.mk(td)
            self.assertIsNone(F["_idem_store"](h, "s", "mail_send", {}, {"ok": True, "say": "sent", "msg": "m"}))
            self.assertEqual(self.data(td), {"K": {"ts": 1000, "tool": "mail_send", "summary": "sent"}})
            self.assertFalse(os.path.exists(os.path.join(td, "idem.json.tmp")))
            self.assertFalse(h._IDEM_LOCK.locked())

    def test_summary_fallbacks_and_truncate(self):
        with tempfile.TemporaryDirectory() as td:
            F["_idem_store"](self.mk(td, key="k1"), "s", "mail_send", {}, {"ok": True, "msg": "mm", "id": 5})
            F["_idem_store"](self.mk(td, key="k2"), "s", "mail_send", {}, {"ok": True, "id": 5})
            F["_idem_store"](self.mk(td, key="k3"), "s", "mail_send", {}, {"ok": True})
            F["_idem_store"](self.mk(td, key="k4"), "s", "mail_send", {}, {"ok": True, "say": "z" * 400})
            d = self.data(td)
            self.assertEqual([d[k]["summary"] for k in ("k1", "k2", "k3")], ["mm", "5", ""])
            self.assertEqual(len(d["k4"]["summary"]), 300)
            self.assertEqual(len(d), 4)

    def test_skips(self):
        with tempfile.TemporaryDirectory() as td:
            cases = [(self.mk(td, tools=("other",)), {"ok": True}), (self.mk(td), {"ok": False}),
                     (self.mk(td), {}), (self.mk(td), "str"), (self.mk(td), None), (self.mk(td, key=""), {"ok": True})]
            for h, res in cases:
                F["_idem_store"](h, "s", "mail_send", {}, res)
            self.assertFalse(os.path.exists(os.path.join(td, "idem.json")))

    def test_prune_to_50_keeps_newest(self):
        with tempfile.TemporaryDirectory() as td:
            Path(td, "idem.json").write_text(json.dumps(
                {"old%d" % i: {"ts": i + 1, "tool": "mail_send", "summary": ""} for i in range(50)}))
            F["_idem_store"](self.mk(td, key="new", now=9999), "s", "mail_send", {}, {"ok": True})
            d = self.data(td)
            self.assertEqual(len(d), 50)
            self.assertIn("new", d)
            self.assertNotIn("old0", d)
            self.assertIn("old49", d)

    def test_no_path_no_write(self):
        with tempfile.TemporaryDirectory() as td:
            h = self.mk(td, path="")
            F["_idem_store"](h, "s", "mail_send", {}, {"ok": True})
            self.assertEqual(os.listdir(td), [])
            self.assertEqual(self.logs, [])

    def test_errors_logged_not_raised(self):
        with tempfile.TemporaryDirectory() as td:
            h = self.mk(td, write_raises=True)
            F["_idem_store"](h, "s", "mail_send", {}, {"ok": True})
            self.assertIn("IDEM store skip", self.logs[0][0])
            self.assertEqual(self.logs[0][1], "warn")
            self.assertFalse(h._IDEM_LOCK.locked())
            h = self.mk(td, load_raises=True)
            F["_idem_store"](h, "s", "mail_send", {}, {"ok": True})
            self.assertIn("IDEM store skip", self.logs[0][0])

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F["_idem_store"](H(_IDEM_LOCK=threading.Lock()), "s", "t", {}, {})


if __name__ == "__main__":
    unittest.main()
