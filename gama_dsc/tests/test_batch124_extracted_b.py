"""Batch 124 group B: wrapper forwarding (static AST) and package behavior with fake harnesses.

No network, DB, mail or destructive operations; temp dirs / fakes only.
"""
import ast
import base64
import contextvars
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
NODEF = inspect.Parameter.empty

SPEC = {
    "_perm_list": ("gama_core.security.perm_list", [("sid", ""), ("project", "")]),
    "_sse_ring_add": ("gama_core.runtime.sse_ring_add", [("sid", NODEF), ("ev", NODEF)]),
    "_external_sanitize": ("gama_core.security.external_sanitize", [("s", NODEF)]),
    "_review_target": ("gama_core.validation.review_target", [("text", NODEF)]),
    "exec_tool_core": ("gama_core.tools.exec_tool_core", [("name", NODEF), ("args", NODEF)]),
    "_nt6_ics_parse": ("gama_core.integrations.nt6_ics_parse", [("txt", NODEF)]),
    "list_tools": ("gama_core.tools.list_tools", [("cat", None)]),
    "_deferred_tool_search": ("gama_core.tools.deferred_tool_search", [("args", NODEF)]),
    "_sc_try_time_date": ("gama_core.sessions.sc_try_time_date", [("text", NODEF)]),
    "_progressive_level": ("gama_core.agent.progressive_level", [("env", NODEF)]),
    "_set_cur_text": ("gama_core.runtime.set_cur_text", [("text", NODEF)]),
    "_is_owner_token": ("gama_core.security.is_owner_token", [("tok", NODEF)]),
    "graph_query": ("gama_core.tools.graph_query", [("q", NODEF), ("k", 8)]),
    "_ct_reject": ("gama_core.storage.ct_reject", [("cid", NODEF), ("token", "")]),
    "_vision_vast": ("gama_core.media.vision_vast", [("prompt", NODEF), ("b64", NODEF), ("timeout", 60)]),
}
F = {n: getattr(import_module(m), n) for n, (m, _) in SPEC.items()}
KW_FWD = {
    "_perm_list": {"sid", "project"}, "list_tools": {"cat"}, "graph_query": {"k"},
    "_ct_reject": {"token"}, "_vision_vast": {"timeout"},
}
HARNESS_DEFAULTS = {
    "_perm_list": ["''", "''"], "list_tools": ["None"], "graph_query": ["8"],
    "_ct_reject": ["''"], "_vision_vast": ["60"],
}


def H(**kw):
    return types.SimpleNamespace(**kw)


def sig(fn):
    return [(p.name, p.default) for p in inspect.signature(fn).parameters.values()]


def harness_defs():
    return {n.name: n for n in HARNESS_TREE.body if isinstance(n, ast.FunctionDef)}


def raiser(*a, **k):
    raise RuntimeError("boom")


class TestWrappers(unittest.TestCase):
    def test_package_signatures(self):
        for n, (_, params) in SPEC.items():
            with self.subTest(fn=n):
                self.assertEqual(sig(F[n]), [("harness", NODEF)] + params)

    def test_wrapper_forwarding(self):
        defs = harness_defs()
        for n, (_, params) in SPEC.items():
            with self.subTest(fn=n):
                self.assertIn(n, defs)
                d = defs[n]
                self.assertEqual([a.arg for a in d.args.args], [p for p, _ in params])
                ret = d.body[-1]
                self.assertIsInstance(ret, ast.Return)
                call = ret.value
                self.assertEqual(call.func.id, n + "_core")
                self.assertEqual(ast.unparse(call.args[0]), "sys.modules[__name__]")
                fwd = [ast.unparse(a) for a in call.args[1:]]
                kws = {k.arg: ast.unparse(k.value) for k in call.keywords}
                for p, _ in params:
                    if p in KW_FWD.get(n, ()):
                        self.assertEqual(kws.get(p), p)
                    else:
                        self.assertIn(p, fwd)

    def test_imports_present(self):
        for n, (m, _) in SPEC.items():
            with self.subTest(fn=n):
                self.assertIn("from %s import %s as %s_core" % (m, n, n), HARNESS_SRC)

    def test_harness_defaults_preserved(self):
        defs = harness_defs()
        for n, exp in HARNESS_DEFAULTS.items():
            with self.subTest(fn=n):
                self.assertEqual([ast.unparse(x) for x in defs[n].args.defaults], exp)

    def test_bad_harness_eager_attribute_error(self):
        bad = H()
        calls = {
            "_perm_list": (), "_sse_ring_add": ("s", {}), "_external_sanitize": ("x",),
            "_review_target": ("x",), "exec_tool_core": ("n", {}), "list_tools": (),
            "_deferred_tool_search": ({},), "_sc_try_time_date": ("x",),
            "_set_cur_text": ("x",), "_is_owner_token": ("t",), "graph_query": ("q",),
            "_ct_reject": ("c",), "_vision_vast": ("p", "b"),
        }
        for n, a in calls.items():
            with self.subTest(fn=n):
                with self.assertRaises(AttributeError):
                    F[n](bad, *a)

    def test_no_harness_attr_needed(self):
        self.assertEqual(F["_nt6_ics_parse"](H(), ""), [])
        self.assertIsNone(F["_progressive_level"](H(), None))


class TestPermList(unittest.TestCase):
    def mk(self, sess, ttl=100, fs=None, proj="/p"):
        return H(_PERM_FILE="/x/perm.json", _PERM_LOCK=threading.Lock(), _PERM_SESS=sess,
                 _PERM_SESS_TTL=ttl, _perm_project=lambda: proj,
                 _perm_read_fs=lambda: fs if fs is not None else {}, time=time)

    def test_success_filter_and_expiry(self):
        now = time.time()
        sess = {("s1", "bash", "ls"): now, ("s2", "bash", "pwd"): now, ("s1", "old", "x"): now - 1000}
        h = self.mk(sess, fs={"projects": {"/p": {"patterns": ["a"]}}})
        r = F["_perm_list"](h, sid="s1")
        self.assertTrue(r["ok"])
        self.assertEqual([e["pattern"] for e in r["session"]], ["bash:ls"])
        self.assertEqual(r["session"][0]["expires"], now + 100)
        self.assertEqual(r["project"], {"root": "/p", "patterns": ["a"]})
        self.assertEqual(r["ttl_s"], 100)
        self.assertNotIn(("s1", "old", "x"), sess)
        self.assertEqual(len(F["_perm_list"](h)["session"]), 2)

    def test_project_override_and_missing(self):
        h = self.mk({}, fs={"projects": {"/q": {"patterns": ["z"]}}})
        self.assertEqual(F["_perm_list"](h, project="/q")["project"]["patterns"], ["z"])
        self.assertEqual(F["_perm_list"](h)["project"], {"root": "/p", "patterns": []})

    def test_error_returns_not_ok(self):
        h = self.mk({})

        def bad():
            raise ValueError("e" * 300)

        h._perm_read_fs = bad
        r = F["_perm_list"](h)
        self.assertFalse(r["ok"])
        self.assertEqual(len(r["err"]), 160)


class TestSseRing(unittest.TestCase):
    def mk(self, mx=3):
        return H(_STREAM_RING={}, _STREAM_RING_LOCK=threading.Lock(), _STREAM_RING_MAX=mx, json=json)

    def test_add_order_and_max(self):
        h = self.mk()
        for q in (1, 2, 2, 1, 3, 4, 5):
            F["_sse_ring_add"](h, "s", {"_sse_seq": q, "v": q})
        self.assertEqual([x[0] for x in h._STREAM_RING["s"]], [3, 4, 5])

    def test_negative_inputs_ignored(self):
        h = self.mk()
        f = F["_sse_ring_add"]
        f(h, "", {"_sse_seq": 1})
        f(h, "s", "notdict")
        f(h, "s", {"no": 1})
        f(h, "s", {"_sse_seq": "abc"})
        self.assertEqual(h._STREAM_RING, {})

    def test_event_copied(self):
        h = self.mk()
        F["_sse_ring_add"](h, "s", {"_sse_seq": 1, "o": object()})
        self.assertIsInstance(h._STREAM_RING["s"][0][1]["o"], str)

    def test_evicts_oldest_over_2000(self):
        h = self.mk()
        for i in range(2001):
            F["_sse_ring_add"](h, "s%d" % i, {"_sse_seq": 1})
        self.assertEqual(len(h._STREAM_RING), 2000)
        self.assertNotIn("s0", h._STREAM_RING)


class TestExternalSanitize(unittest.TestCase):
    DENY = "I don't have that information."

    def mk(self, external=True, desktop=False):
        return H(EXTERNAL=external, _EXT_LEAK_STRICT_RE=re.compile(r"SECRETHOST"),
                 _REFUSE_MARKERS=("/etc/", "localhost"), _REPLACE_MARKERS=("my-server",),
                 _product_desktop=lambda: desktop, _re=re)

    def test_passthrough_when_not_external_or_empty(self):
        f = F["_external_sanitize"]
        self.assertEqual(f(self.mk(False), "SECRETHOST 1.2.3.4"), "SECRETHOST 1.2.3.4")
        self.assertEqual(f(self.mk(), ""), "")
        self.assertIsNone(f(self.mk(), None))

    def test_blocks(self):
        f = F["_external_sanitize"]
        h = self.mk()
        self.assertEqual(f(h, "a SECRETHOST b"), self.DENY)
        self.assertEqual(f(h, "ip 10.0.0.1"), self.DENY)
        self.assertEqual(f(h, "DESKTOP-ABC"), self.DENY)
        self.assertEqual(f(h, "see /etc/x on localhost"), self.DENY)
        self.assertEqual(f(h, "one /etc/ only"), "one /etc/ only")

    def test_replace_and_desktop(self):
        f = F["_external_sanitize"]
        self.assertEqual(f(self.mk(), "On My-Server now"), "On local environment now")
        self.assertEqual(f(self.mk(desktop=True), "ip 10.0.0.1"), "ip 10.0.0.1")
        self.assertEqual(f(self.mk(desktop=True), "SECRETHOST"), self.DENY)

    def test_exception_returns_input(self):
        h = self.mk()
        h._product_desktop = raiser
        self.assertEqual(F["_external_sanitize"](h, "abc"), "abc")


class TestReviewTarget(unittest.TestCase):
    def mk(self, workdir, root_ok=True, code_ok=True):
        return H(WORKDIR=workdir, _REVIEW_PATH_RE=re.compile(r"(\S+\.py)"), _re=re,
                 _review_is_code_path=lambda p: code_ok, _review_under_root=lambda p: root_ok, os=os)

    def test_exact_path_and_basename_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.py")
            Path(p).write_text("x")
            h = self.mk(d)
            self.assertEqual(F["_review_target"](h, "review %s, please" % p), os.path.abspath(p))
            self.assertEqual(F["_review_target"](h, "review missing/dir/a.py"), os.path.abspath(p))

    def test_negative_cases(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.py")
            Path(p).write_text("x")
            self.assertIsNone(F["_review_target"](self.mk(d, root_ok=False), p))
            self.assertIsNone(F["_review_target"](self.mk(d, code_ok=False), p))
            self.assertIsNone(F["_review_target"](self.mk(d), "nothing here"))
            self.assertIsNone(F["_review_target"](self.mk(d), None))

    def test_repo_keyword_returns_cwd(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(F["_review_target"](self.mk(d), "pregledaj ovaj kod"),
                             os.path.abspath(os.getcwd()))
            self.assertIsNone(F["_review_target"](self.mk(d, root_ok=False), "review the repo"))


class TestExecToolCore(unittest.TestCase):
    def mk(self, external=False, guard=None, disp="RES"):
        self.seen = []
        return H(MCP_NAMES={"m1"}, MCP_TOOLS=[{"function": {"name": "m2"}}],
                 PRODUCT_ALLOWED_TOOLS={"ok_tool"}, _external_profile=lambda: external,
                 _lg_dispatch=lambda n, a: (self.seen.append((n, a)), disp)[1],
                 _lg_wrap_result=lambda n, a, r: ("wrapped", r),
                 _loop_guard_check=lambda n, a: guard)

    def test_normal_dispatch_and_nondict_args(self):
        f = F["exec_tool_core"]
        self.assertEqual(f(self.mk(), "t", {"a": 1}), ("wrapped", "RES"))
        self.assertEqual(self.seen, [("t", {"a": 1})])
        f(self.mk(), "t", "notdict")
        self.assertEqual(self.seen, [("t", {})])

    def test_guard_block_and_none_result(self):
        f = F["exec_tool_core"]
        self.assertEqual(f(self.mk(guard={"blocked": 1}), "t", {}), {"blocked": 1})
        self.assertEqual(self.seen, [])
        self.assertIsNone(f(self.mk(disp=None), "t", {}))

    def test_external_policy(self):
        f = F["exec_tool_core"]
        h = self.mk(external=True)
        r = f(h, "bad_tool", {})
        self.assertEqual((r["ok"], r["blocked"], r["tool"]), (False, "policy", "bad_tool"))
        for nm in ("ok_tool", "m1", "m2", "plugin__x", "mcp__y", ""):
            self.assertEqual(f(h, nm, {}), ("wrapped", "RES"), nm)


class TestIcs(unittest.TestCase):
    def test_parse(self):
        txt = ("BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nSUMMARY:Hi: there\r\nDTSTART;TZID=X:20260101T10\r\n"
               "junk\r\nEND:VEVENT\r\nBEGIN:vevent\r\nsummary:B\r\nEND:VEVENT\r\nEND:VCALENDAR")
        self.assertEqual(F["_nt6_ics_parse"](None, txt),
                         [{"SUMMARY": "Hi: there", "DTSTART": "20260101T10"}, {"SUMMARY": "B"}])

    def test_edges(self):
        f = F["_nt6_ics_parse"]
        self.assertEqual(f(None, None), [])
        self.assertEqual(f(None, "SUMMARY:x"), [])
        self.assertEqual(f(None, "BEGIN:VEVENT\nSUMMARY:x"), [])
        self.assertEqual(f(None, "BEGIN:VEVENT\nEND:VEVENT"), [{}])


class TestListTools(unittest.TestCase):
    def mk(self):
        idx = {"a_read": {"description": "d" * 200}, "b_write": {"description": "bw"},
               "zed": {}, "extra": {"description": "x"}}
        return H(CATEGORIES={"fs": ["a_read", "b_write", "gone"], "empty": ["gone"]}, _tool_index=lambda: idx)

    def test_all(self):
        r = F["list_tools"](self.mk())
        self.assertTrue(r["ok"])
        self.assertEqual(r["total"], 4)
        self.assertEqual([t["name"] for t in r["categories"]["fs"]], ["a_read", "b_write"])
        self.assertEqual(len(r["categories"]["fs"][0]["desc"]), 110)
        self.assertNotIn("empty", r["categories"])
        self.assertEqual([t["name"] for t in r["categories"]["other"]], ["extra", "zed"])
        self.assertEqual(r["categories"]["other"][1]["desc"], "")

    def test_cat_exact_and_substring(self):
        h = self.mk()
        r = F["list_tools"](h, cat="fs")
        self.assertEqual(list(r["categories"]), ["fs"])
        self.assertEqual([t["name"] for t in r["categories"]["fs"]], ["a_read", "b_write"])
        r = F["list_tools"](h, cat="WRITE")
        self.assertEqual([t["name"] for t in r["categories"]["WRITE"]], ["b_write"])
        self.assertEqual(F["list_tools"](h, cat="nomatch")["categories"], {"nomatch": []})


class TestDeferredSearch(unittest.TestCase):
    def mk(self, mod="default"):
        self.qs = []
        if mod == "default":
            def ts(q, k=10):
                self.qs.append((q, k))
                return [{"function": {"name": "t1"}}, {"function": {}}, {"function": {"name": "t2"}}]
            mod = H(tool_search=ts)
        return H(_deferred_query_norm=lambda q: str(q).strip(), _load_tool_lazy=lambda: mod)

    def test_success_and_k_clamp(self):
        f = F["_deferred_tool_search"]
        r = f(self.mk(), {"query": " send mail "})
        self.assertTrue(r["ok"])
        self.assertEqual((r["query"], r["names"]), ("send mail", ["t1", "t2"]))
        self.assertEqual(self.qs[-1], ("send mail", 10))
        for k, exp in ((100, 25), (0, 10), (-5, 1), ("x", 10), (3, 3)):
            f(self.mk(), {"name": "q", "k": k})
            self.assertEqual(self.qs[-1][1], exp, k)

    def test_errors(self):
        f = F["_deferred_tool_search"]
        self.assertFalse(f(self.mk(mod=None), {"query": "q"})["ok"])
        self.assertIn("requires", f(self.mk(), {})["err"])
        self.assertIn("requires", f(self.mk(), None)["err"])
        r = f(self.mk(mod=H(tool_search=raiser)), {"query": "q"})
        self.assertEqual((r["ok"], r["err"]), (False, "tool_search: boom"))
        r = f(self.mk(mod=H(tool_search=lambda q, k=10: None)), {"query": "q"})
        self.assertEqual((r["tools"], r["names"]), ([], []))


class TestTimeDate(unittest.TestCase):
    def mk(self, is_td=True):
        return H(_re=re, _sc_hit=lambda k, d: (k, d), _sc_is_time_date=lambda t: is_td, time=time)

    def test_hit_languages(self):
        f = F["_sc_try_time_date"]
        k, d = f(self.mk(), "what time is it")
        self.assertEqual(k, "time_date")
        self.assertTrue(d["say"].startswith("Today is "))
        self.assertRegex(d["now"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d$")
        k, d = f(self.mk(), "koliko je sati")
        self.assertTrue(d["say"].startswith("Danas je "))

    def test_fixed_time_weekday(self):
        fake = H(localtime=lambda: time.struct_time((2026, 1, 5, 9, 8, 7, 0, 5, 0)),
                 strftime=time.strftime)
        h = self.mk()
        h.time = fake
        _, d = F["_sc_try_time_date"](h, "date today")
        self.assertIn("05.01.2026.", d["say"])
        self.assertIn("(Monday)", d["say"])
        self.assertIn("09:08:07", d["say"])
        self.assertEqual(d["now"], "2026-01-05T09:08:07")

    def test_negative(self):
        f = F["_sc_try_time_date"]
        self.assertIsNone(f(self.mk(False), "hello"))
        self.assertIsNone(f(self.mk(False), None))


class TestProgressiveLevel(unittest.TestCase):
    def test_levels(self):
        f = F["_progressive_level"]
        self.assertEqual(f(None, {"tier": "read", "confidence": 0.85}), 0)
        self.assertEqual(f(None, {"tier": "READ", "confidence": 0.84}), 1)
        self.assertEqual(f(None, {"tier": "READ", "confidence": 0.59}), 2)
        self.assertEqual(f(None, {"tier": "READ", "confidence": 0.60}), 1)
        self.assertEqual(f(None, {"tier": "OTHER", "confidence": 0.99}), 1)
        for t in ("DRAFT", "send", "Irreversible"):
            self.assertEqual(f(None, {"tier": t, "confidence": 1.0}), 2)

    def test_fail_open(self):
        f = F["_progressive_level"]
        for env in (None, {}, "x", [], {"tier": ""}, {"tier": "READ"},
                    {"tier": "READ", "confidence": "bad"}, {"confidence": 1}):
            self.assertIsNone(f(None, env), env)
        self.assertEqual(f(None, {"tier": "SEND", "confidence": "0.5"}), 2)


class TestSetCurText(unittest.TestCase):
    def mk(self, sid="s1"):
        return H(_CUR_SID_V=contextvars.ContextVar("sid", default=sid), _CUR_TEXT_BY_SID={},
                 _CUR_TEXT_LAST=[None, None, None],
                 _CUR_TEXT_V=contextvars.ContextVar("t", default=""), time=time)

    def test_set(self):
        h = self.mk()
        F["_set_cur_text"](h, "hello")
        self.assertEqual(h._CUR_TEXT_V.get(), "hello")
        self.assertEqual(h._CUR_TEXT_LAST[0], "hello")
        self.assertEqual(h._CUR_TEXT_LAST[2], "s1")
        self.assertEqual(h._CUR_TEXT_BY_SID["s1"][0], "hello")
        F["_set_cur_text"](h, None)
        self.assertEqual(h._CUR_TEXT_V.get(), "")

    def test_no_sid_and_prune(self):
        h = self.mk(sid="")
        F["_set_cur_text"](h, "x")
        self.assertEqual(h._CUR_TEXT_BY_SID, {})
        h = self.mk()
        for i in range(500):
            h._CUR_TEXT_BY_SID["k%d" % i] = ("t", float(i))
        F["_set_cur_text"](h, "new")
        self.assertEqual(len(h._CUR_TEXT_BY_SID), 301)
        self.assertNotIn("k0", h._CUR_TEXT_BY_SID)
        self.assertIn("s1", h._CUR_TEXT_BY_SID)

    def test_swallows_errors(self):
        h = self.mk()
        h._CUR_TEXT_V = None
        F["_set_cur_text"](h, "x")


class TestIsOwnerToken(unittest.TestCase):
    def mk(self, owner=False, scope=False):
        return H(_owner_token_ok=lambda t: owner, _token_scope_ok=lambda t, s: (s == "admin" and scope))

    def test_paths(self):
        f = F["_is_owner_token"]
        self.assertTrue(f(self.mk(owner=True), "t"))
        self.assertTrue(f(self.mk(scope=True), "t"))
        self.assertFalse(f(self.mk(), ""))
        self.assertFalse(f(self.mk(), None))

    def test_gama_auth_fallback(self):
        f = F["_is_owner_token"]
        ok = types.ModuleType("gama_auth")
        ok.check = lambda t, s: {"ok": t == "good" and s == "admin"}
        with mock.patch.dict(sys.modules, {"gama_auth": ok}):
            self.assertTrue(f(self.mk(), "good"))
            self.assertFalse(f(self.mk(), "other"))
        bad = types.ModuleType("gama_auth")
        bad.check = raiser
        with mock.patch.dict(sys.modules, {"gama_auth": bad}):
            self.assertFalse(f(self.mk(), "good"))

    def test_scope_raises_falls_through(self):
        h = self.mk()
        h._token_scope_ok = raiser
        fake = types.ModuleType("gama_auth")
        fake.check = lambda t, s: {"ok": True}
        with mock.patch.dict(sys.modules, {"gama_auth": fake}):
            self.assertTrue(F["_is_owner_token"](h, "t"))

    def test_owner_check_raises(self):
        h = self.mk()
        h._owner_token_ok = raiser
        self.assertFalse(F["_is_owner_token"](h, "t"))


class TestGraphQuery(unittest.TestCase):
    GRAPH = {
        "nodes": [
            {"id": "n1", "label": "AuthService", "source_file": "auth.py", "source_location": "L1", "community": 1},
            {"id": "n2", "label": "Database", "source_file": "db.py"},
            {"id": "n3", "label": "auth helper", "source_file": "auth_util.py"},
        ],
        "links": [{"source": "n1", "target": "n2", "relation": "uses"},
                  {"source": "n3", "target": "n1", "relation": "calls"}],
    }

    def mk(self, g):
        return H(_graph_load=lambda: g, _re=re)

    def test_no_graph(self):
        r = F["graph_query"](self.mk(None), "x")
        self.assertFalse(r["ok"])
        self.assertIn("no graph.json", r["err"])

    def test_results_and_relations(self):
        r = F["graph_query"](self.mk(self.GRAPH), "auth service")
        self.assertTrue(r["ok"])
        self.assertEqual(r["count"], 2)
        top = r["rezultati"][0]
        self.assertEqual((top["label"], top["file"], top["loc"], top["community"]),
                         ("AuthService", "auth.py", "L1", 1))
        self.assertEqual(sorted((v["rel"], v["sa"]) for v in top["veze"]),
                         [("calls", "auth helper"), ("uses", "Database")])

    def test_k_limit_and_empty(self):
        self.assertEqual(F["graph_query"](self.mk(self.GRAPH), "auth", k=1)["count"], 1)
        r = F["graph_query"](self.mk(self.GRAPH), "zzzz")
        self.assertEqual((r["ok"], r["count"], r["rezultati"]), (False, 0, []))
        self.assertFalse(F["graph_query"](self.mk(self.GRAPH), None)["ok"])
        self.assertFalse(F["graph_query"](self.mk(self.GRAPH), "ab")["ok"])


class TestCtReject(unittest.TestCase):
    def mk(self, man=None, restore=None, owner_hash="hh"):
        self.written, self.indexed, self.restored = [], [], []
        man = {"id": "ct-1", "files": ["f"], "status": "applied"} if man is None else man
        rr = {"ok": True, "restored": ["a"], "removed": ["b"]} if restore is None else restore

        def restore_fn(files):
            self.restored.append(files)
            return rr

        return H(_CHANGES_LOCK=threading.Lock(), _CT_ID_RE=re.compile(r"^ct-\d+$"),
                 _ct_index_put=lambda m: self.indexed.append(dict(m)),
                 _ct_read_manifest=lambda cid: man if man else None,
                 _ct_restore=restore_fn,
                 _ct_write_manifest=lambda i, m: self.written.append((i, dict(m))),
                 _sid_owner_hash=lambda tok, sid: owner_hash, time=time)

    def test_invalid_id(self):
        h = self.mk()
        r = F["_ct_reject"](h, "bad id")
        self.assertEqual((r["ok"], r["err"]), (False, "neispravan change id"))
        self.assertEqual(F["_ct_reject"](h, None)["id"], "")
        self.assertEqual(len(F["_ct_reject"](h, "x" * 100)["id"]), 64)

    def test_missing_manifest(self):
        self.assertEqual(F["_ct_reject"](self.mk(man={}), "ct-1")["err"], "change does not exist")

    def test_success(self):
        h = self.mk()
        r = F["_ct_reject"](h, "ct-1")
        self.assertEqual((r["ok"], r["status"], r["conflict"]), (True, "rejected", False))
        self.assertEqual((r["restored"], r["removed"]), (["a"], ["b"]))
        self.assertEqual(self.restored, [["f"]])
        self.assertEqual(self.written[0][0], "ct-1")
        self.assertEqual(self.written[0][1]["status"], "rejected")
        self.assertIn("rejected_ts", self.written[0][1])
        self.assertEqual(len(self.indexed), 1)

    def test_conflict_no_write(self):
        h = self.mk(restore={"ok": False, "conflicts": ["c"]})
        r = F["_ct_reject"](h, "ct-1")
        self.assertEqual((r["ok"], r["conflict"], r["conflicts"], r["status"]), (False, True, ["c"], "applied"))
        self.assertEqual((self.written, self.indexed), ([], []))

    def test_owner_mismatch(self):
        man = {"id": "ct-1", "files": [], "owner": "other", "sid": "s"}
        h = self.mk(man=man, owner_hash="hh")
        r = F["_ct_reject"](h, "ct-1", token="tok")
        self.assertEqual(r["err"], "change does not exist")
        self.assertEqual(self.restored, [])
        h2 = self.mk(man={"id": "ct-1", "files": [], "owner": "hh", "sid": "s"})
        self.assertTrue(F["_ct_reject"](h2, "ct-1", token="tok")["ok"])
        h3 = self.mk(man=dict(man))
        self.assertTrue(F["_ct_reject"](h3, "ct-1")["ok"])


class TestVisionVast(unittest.TestCase):
    def mk(self):
        self.logs = []
        return H(log=self.logs.append, os=os)

    def test_empty_b64(self):
        self.assertEqual(F["_vision_vast"](self.mk(), "p", ""), {})
        self.assertEqual(F["_vision_vast"](self.mk(), "p", None), {})

    def test_success_and_data_uri(self):
        seen = []
        gm = types.ModuleType("gama_multimedia")

        def analyze(fp, prompt):
            seen.append((os.path.exists(fp), prompt, Path(fp).read_bytes()))
            self.fp = fp
            return "a cat"

        gm.analyze_image = analyze
        b = base64.b64encode(b"PNGDATA").decode()
        with mock.patch.dict(sys.modules, {"gama_multimedia": gm}):
            r = F["_vision_vast"](self.mk(), "what?", "data:image/png;base64," + b)
            self.assertEqual(r, {"ok": True, "message": {"content": "a cat"}, "via": "local-vl"})
            self.assertEqual(seen[0], (True, "what?", b"PNGDATA"))
            self.assertFalse(os.path.exists(self.fp))
            F["_vision_vast"](self.mk(), "", b)
            self.assertEqual(seen[1][1], "Opiši šta je na slici.")

    def test_bracket_or_empty_result_and_errors(self):
        b = base64.b64encode(b"x").decode()
        for txt in ("[error]", ""):
            gm = types.ModuleType("gama_multimedia")
            gm.analyze_image = lambda fp, p, t=txt: t
            with mock.patch.dict(sys.modules, {"gama_multimedia": gm}):
                self.assertEqual(F["_vision_vast"](self.mk(), "p", b), {})
        gm = types.ModuleType("gama_multimedia")
        gm.analyze_image = raiser
        h = self.mk()
        with mock.patch.dict(sys.modules, {"gama_multimedia": gm}):
            self.assertEqual(F["_vision_vast"](h, "p", b), {})
        self.assertTrue(self.logs and "VISION_local_VL_V1" in self.logs[0])
        self.assertEqual(F["_vision_vast"](self.mk(), "p", "!!notb64!!"), {})


if __name__ == "__main__":
    unittest.main()
