"""Batch 121 group B: wrapper forwarding (static AST) and package behavior with fake harnesses.

No network, DB, mail or destructive operations; temp dirs / fakes only.
"""
import ast
import hashlib
import inspect
import json
import os
import re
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
    "_harbor_bridge_register": ("gama_core.mcp.harbor_bridge_register", [("sid", NODEF), ("url", NODEF)]),
    "_ci_status": ("gama_core.tools.ci_status", [("args", NODEF)]),
    "_sandbox_cwd_mode": ("gama_core.security.sandbox_cwd_mode", [("cwd", NODEF)]),
    "_slash_tool": ("gama_core.tools.slash_tool", [("args", NODEF)]),
    "_managed_load": ("gama_core.security.managed_load", [("force", False)]),
    "_policy_first_string": ("gama_core.security.policy_first_string", [("args", NODEF)]),
    "_turn_reason_append": ("gama_core.sessions.turn_reason_append", [("sid", NODEF), ("text", NODEF)]),
    "_stub_note": ("gama_core.text.stub_note", [("text", NODEF), ("proj", ""), ("sid", "")]),
    "_idem_check": ("gama_core.storage.idem_check", [("sid", NODEF), ("tool", NODEF), ("args", NODEF)]),
    "_test_integrity_check": ("gama_core.validation.test_integrity_check", [("sid", NODEF), ("cwd", NODEF)]),
    "_general_biz_action": ("gama_core.business.general_biz_action", [("text", NODEF)]),
    "_repeat_store": ("gama_core.runtime.repeat_store",
                      [("text", NODEF), ("sid", NODEF), ("out", NODEF), ("policy", None)]),
    "_fc_sid": ("gama_core.runtime.fc_sid", [("sid", None)]),
    "_ponuda_last_put": ("gama_core.business.ponuda_last_put",
                         [("sid", NODEF), ("cust", NODEF), ("items", NODEF), ("extra", None)]),
    "_crawl4ai_extract": ("gama_core.web.crawl4ai_extract", [("url", NODEF), ("limit", 6000)]),
}
F = {n: getattr(import_module(m), n) for n, (m, _) in SPEC.items()}
KW_FWD = {
    "_managed_load": {"force"}, "_stub_note": {"proj", "sid"}, "_repeat_store": {"policy"},
    "_fc_sid": {"sid"}, "_ponuda_last_put": {"extra"}, "_crawl4ai_extract": {"limit"},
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


class TestWrappers(unittest.TestCase):
    def test_wrapper_forwarding_static(self):
        for name, (mod, params) in SPEC.items():
            with self.subTest(name=name):
                node = harness_func(name)
                self.assertIsNotNone(node)
                self.assertEqual([a.arg for a in node.args.args], [p for p, _ in params])
                defaults = [ast.literal_eval(d) for d in node.args.defaults]
                self.assertEqual(defaults, [d for _, d in params if d is not NODEF])
                ret = node.body[-1]
                self.assertIsInstance(ret, ast.Return)
                call = ret.value
                self.assertEqual(call.func.id, name + "_core")
                self.assertEqual(ast.unparse(call.args[0]), "sys.modules[__name__]")
                pos = [ast.unparse(a) for a in call.args[1:]]
                kws = {k.arg: ast.unparse(k.value) for k in call.keywords}
                kwset = KW_FWD.get(name, set())
                self.assertEqual(set(kws), kwset)
                for k in kwset:
                    self.assertEqual(kws[k], k)
                self.assertEqual(pos, [p for p, _ in params if p not in kwset])

    def test_wrapper_imports_core(self):
        for name, (mod, _) in SPEC.items():
            with self.subTest(name=name):
                self.assertIn("from %s import %s as %s_core" % (mod, name, name), HARNESS_SRC)

    def test_package_signature(self):
        for name, (mod, params) in SPEC.items():
            with self.subTest(name=name):
                self.assertEqual(sig(F[name]), [("harness", NODEF)] + params)
                self.assertEqual(F[name].__module__, mod)


class TestHarborBridge(unittest.TestCase):
    def mk(self, mx=3, ttl=100.0, now=1000.0):
        return H(_HARBOR_BRIDGE_BY_SID={}, _HARBOR_BRIDGE_LOCK=threading.Lock(), _HARBOR_BRIDGE_MAX=mx,
                 _HARBOR_BRIDGE_TS={}, _HARBOR_BRIDGE_TTL_S=ttl, time=H(time=lambda: now))

    def test_register_and_blank(self):
        h = self.mk()
        F["_harbor_bridge_register"](h, "s1", " http://x ")
        self.assertEqual(h._HARBOR_BRIDGE_BY_SID, {"s1": "http://x"})
        self.assertEqual(h._HARBOR_BRIDGE_TS["s1"], 1000.0)
        F["_harbor_bridge_register"](h, "", "u")
        F["_harbor_bridge_register"](h, "s2", "  ")
        F["_harbor_bridge_register"](h, None, None)
        self.assertEqual(list(h._HARBOR_BRIDGE_BY_SID), ["s1"])

    def test_lru_eviction_keeps_current(self):
        h = self.mk(mx=2)
        for s in ("a", "b", "c"):
            F["_harbor_bridge_register"](h, s, "u" + s)
        self.assertEqual(list(h._HARBOR_BRIDGE_BY_SID), ["b", "c"])
        F["_harbor_bridge_register"](h, "c", "new")
        self.assertEqual(h._HARBOR_BRIDGE_BY_SID["c"], "new")
        self.assertLessEqual(len(h._HARBOR_BRIDGE_BY_SID), 2)

    def test_ttl_expiry(self):
        h = self.mk(ttl=10)
        h._HARBOR_BRIDGE_BY_SID.update({"old": "u", "me": "u2"})
        h._HARBOR_BRIDGE_TS.update({"old": 0, "me": 0})
        F["_harbor_bridge_register"](h, "me", "u3")
        self.assertNotIn("old", h._HARBOR_BRIDGE_BY_SID)
        self.assertEqual(h._HARBOR_BRIDGE_BY_SID["me"], "u3")

    def test_bad_harness_eager_attr_error(self):
        with self.assertRaises(AttributeError):
            F["_harbor_bridge_register"](H(), "s", "u")

    def test_runtime_error_swallowed(self):
        h = self.mk()
        h.time = H(time=lambda: 1 / 0)
        F["_harbor_bridge_register"](h, "s", "u")
        self.assertEqual(h._HARBOR_BRIDGE_BY_SID, {})


class TestCiStatus(unittest.TestCase):
    def mk(self, wd):
        return H(WORKDIR=wd, json=json, os=os)

    def test_no_gh(self):
        with mock.patch("shutil.which", return_value=None):
            r = F["_ci_status"](self.mk("/tmp"), {})
        self.assertEqual(r, {"ok": False, "err": "gh is not installed"})

    def test_missing_repo(self):
        with mock.patch("shutil.which", return_value="/x/gh"):
            r = F["_ci_status"](self.mk("/tmp"), {"repo": "/nonexistent_zz_dir"})
        self.assertFalse(r["ok"])
        self.assertIn("repo does not exist", r["err"])

    def test_success_and_limit_clamp(self):
        calls = []

        def fake_run(cmd, **kw):
            calls.append((cmd, kw))
            return types.SimpleNamespace(returncode=0, stdout='[{"status":"completed"}]', stderr="")
        with tempfile.TemporaryDirectory() as d, mock.patch("shutil.which", return_value="/x/gh"), \
                mock.patch("subprocess.run", fake_run):
            r = F["_ci_status"](self.mk("/tmp"), {"repo": d, "limit": 999})
            self.assertEqual(r, {"ok": True, "repo": d, "runs": [{"status": "completed"}]})
            self.assertEqual(calls[0][0][4], "20")
            self.assertEqual(calls[0][1]["cwd"], d)
            F["_ci_status"](self.mk(d), {"limit": "abc"})
            self.assertEqual(calls[1][0][4], "5")
            self.assertEqual(calls[1][1]["cwd"], d)
            F["_ci_status"](self.mk(d), {"limit": -4})
            self.assertEqual(calls[2][0][4], "1")

    def test_gh_failure(self):
        def fake_run(cmd, **kw):
            return types.SimpleNamespace(returncode=1, stdout="", stderr="boom")
        with mock.patch("shutil.which", return_value="/x/gh"), mock.patch("subprocess.run", fake_run):
            r = F["_ci_status"](self.mk("/tmp"), None)
        self.assertEqual(r, {"ok": False, "err": "boom"})

    def test_bad_json(self):
        def fake_run(cmd, **kw):
            return types.SimpleNamespace(returncode=0, stdout="{notjson", stderr="")
        with mock.patch("shutil.which", return_value="/x/gh"), mock.patch("subprocess.run", fake_run):
            r = F["_ci_status"](self.mk("/tmp"), {})
        self.assertFalse(r["ok"])
        self.assertTrue(r["err"].startswith("ci_status:"))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_ci_status"](H(), {})


class TestSandboxCwd(unittest.TestCase):
    def mk(self, roots, deny=lambda p: False):
        return H(_SANDBOX_CWD_ROOTS=roots, _fs_deny_name=deny, os=os)

    def test_missing(self):
        r = F["_sandbox_cwd_mode"](self.mk(["/tmp"]), "/nonexistent_zz")
        self.assertIsNone(r[0])
        self.assertIn("cwd ne postoji", r[1])
        self.assertIsNone(F["_sandbox_cwd_mode"](self.mk(["/tmp"]), "")[0])

    def test_tmp_exact_readonly(self):
        r = F["_sandbox_cwd_mode"](self.mk([]), "/tmp")
        self.assertEqual(r, (os.path.realpath("/tmp"), False))

    def test_allowed_root_rw_and_deny(self):
        with tempfile.TemporaryDirectory() as d:
            root = os.path.realpath(d)
            sub = os.path.join(root, "sub")
            os.mkdir(sub)
            self.assertEqual(F["_sandbox_cwd_mode"](self.mk([root]), sub), (sub, True))
            self.assertEqual(F["_sandbox_cwd_mode"](self.mk([root]), root), (root, True))
            r = F["_sandbox_cwd_mode"](self.mk([root], deny=lambda p: True), sub)
            self.assertIsNone(r[0])
            self.assertIn("osjetljiva", r[1])

    def test_outside_allowlist(self):
        with tempfile.TemporaryDirectory() as d:
            real = os.path.realpath(d)
            if real.startswith("/tmp/"):
                self.assertEqual(F["_sandbox_cwd_mode"](self.mk(["/nonroot"]), real), (real, False))
                r = F["_sandbox_cwd_mode"](self.mk(["/nonroot"], deny=lambda p: True), real)
                self.assertIn("osjetljiva", r[1])
        r = F["_sandbox_cwd_mode"](self.mk(["/nonroot"]), "/usr")
        self.assertIsNone(r[0])
        self.assertIn("cwd nije dozvoljen", r[1])

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_sandbox_cwd_mode"](H(), "/tmp")


class TestSlashTool(unittest.TestCase):
    def mk(self):
        cmds = {"b": {"name": "b", "description": "B", "body": "hi $ARGUMENTS", "model": "m",
                      "allowed_tools_list": ["x"]},
                "a": {"name": "a", "description": "A", "body": "", "source": "proj", "argument_hint": "h"}}
        return H(_slash_files=lambda: cmds, _slash_render_prompt=lambda body, a: "%s|%s" % (body, a))

    def test_list_default_sorted(self):
        r = F["_slash_tool"](self.mk(), None)
        self.assertTrue(r["ok"])
        self.assertEqual(r["count"], 2)
        self.assertEqual([c["name"] for c in r["commands"]], ["a", "b"])
        self.assertEqual(r["commands"][0]["source"], "proj")
        self.assertEqual(r["commands"][1]["source"], "custom")
        self.assertEqual(r["commands"][1]["allowed_tools"], ["x"])

    def test_run(self):
        r = F["_slash_tool"](self.mk(), {"action": " RUN ", "name": "/b", "args": "zz"})
        self.assertEqual(r["prompt"], "hi $ARGUMENTS|zz")
        self.assertEqual(r["model"], "m")
        self.assertEqual(r["name"], "b")

    def test_run_unknown_and_bad_action(self):
        r = F["_slash_tool"](self.mk(), {"action": "run", "name": "nope"})
        self.assertFalse(r["ok"])
        self.assertEqual(r["available"], ["a", "b"])
        r = F["_slash_tool"](self.mk(), {"action": "zap"})
        self.assertEqual(r, {"ok": False, "err": "unknown action: zap"})

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_slash_tool"](H(), {})


class TestManagedLoad(unittest.TestCase):
    def mk(self, path):
        return H(_MANAGED={"path": None, "mtime": None, "pol": None, "err": ""},
                 _MANAGED_LOCK=threading.Lock(), _managed_norm=lambda d: {"norm": d},
                 _managed_path=lambda: path, json=json, os=os)

    def test_missing_file_allow(self):
        h = self.mk("/nonexistent_zz/managed.json")
        self.assertEqual(F["_managed_load"](h), ({"norm": {"version": 1, "default": "allow"}}, ""))

    def test_valid_and_cached(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "m.json")
            Path(p).write_text('{"version": 2}')
            h = self.mk(p)
            pol, err = F["_managed_load"](h)
            self.assertEqual((pol, err), ({"norm": {"version": 2}}, ""))
            h._managed_norm = lambda d: {"other": 1}
            self.assertIs(F["_managed_load"](h)[0], pol)
            self.assertEqual(F["_managed_load"](h, force=True)[0], {"other": 1})

    def test_invalid_fail_closed(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "m.json")
            Path(p).write_text("{bad")
            pol, err = F["_managed_load"](self.mk(p))
            self.assertEqual(pol, {"norm": {"version": 1, "default": "deny"}})
            self.assertTrue(err.startswith("managed policy nevalidna:"))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_managed_load"](H())


class TestPolicyFirstString(unittest.TestCase):
    def test_cases(self):
        def f(a):
            return F["_policy_first_string"](object(), a)
        self.assertEqual(f({"text": "t", "command": "ls"}), "ls")
        self.assertEqual(f({"command": "  ", "path": "/p"}), "/p")
        self.assertEqual(f({"zzz": 1, "other": "o"}), "o")
        self.assertEqual(f({"l": [1, " ", "x"]}), "x")
        self.assertEqual(f(["", "a", "b"]), "a")
        self.assertEqual(f(("q",)), "q")
        for bad in (None, 5, "str", {}, [], {"a": 1}):
            self.assertEqual(f(bad), "")

    def test_no_harness_attrs_read(self):
        self.assertEqual(F["_policy_first_string"](H(), {"url": "u"}), "u")


class TestTurnReason(unittest.TestCase):
    def mk(self, ok=True, mx=10):
        return H(HIST_REASON_MAX=mx, _TURN_REASON={}, _TURN_REASON_CHUNKS={},
                 _TURN_REASON_LOCK=threading.Lock(), _turn_gen_ok=lambda s: ok)

    def test_append(self):
        h = self.mk()
        F["_turn_reason_append"](h, " s ", "abc")
        F["_turn_reason_append"](h, "s", "def")
        self.assertEqual(h._TURN_REASON_CHUNKS["s"], ["abc", "def"])
        self.assertEqual(h._TURN_REASON["s"], "")

    def test_legacy_seed_and_trim(self):
        h = self.mk(mx=5)
        h._TURN_REASON["s"] = "old"
        for t in ("aaaa", "bbbb", "cccc"):
            F["_turn_reason_append"](h, "s", t)
        self.assertEqual(h._TURN_REASON_CHUNKS["s"], ["bbbb", "cccc"])

    def test_ignored(self):
        h = self.mk()
        F["_turn_reason_append"](h, "", "x")
        F["_turn_reason_append"](h, "s", "")
        F["_turn_reason_append"](h, None, "x")
        self.assertEqual(h._TURN_REASON_CHUNKS, {})
        h2 = self.mk(ok=False)
        F["_turn_reason_append"](h2, "s", "x")
        self.assertEqual(h2._TURN_REASON_CHUNKS, {})

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_turn_reason_append"](H(), "s", "x")


class TestStubNote(unittest.TestCase):
    def mk(self, cands):
        def sha(p):
            return hashlib.sha256(Path(p).read_bytes()).hexdigest()
        return H(_STUB_BASE={}, _STUB_LOCK=threading.Lock(), _deliverable_candidates=lambda t: cands,
                 _sha256_file=sha, os=os)

    def test_records_nonempty_only(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "a.txt").write_text("hello")
            Path(d, "empty.txt").write_text("")
            h = self.mk(["a.txt", "empty.txt", "missing.txt"])
            self.assertTrue(F["_stub_note"](h, "t", proj=d, sid="S"))
            key = "S|" + os.path.realpath(os.path.join(d, "a.txt"))
            self.assertEqual(list(h._STUB_BASE), [key])
            self.assertEqual(h._STUB_BASE[key], hashlib.sha256(b"hello").hexdigest())
            Path(d, "a.txt").write_text("changed")
            F["_stub_note"](h, "t", proj=d, sid="S")
            self.assertEqual(h._STUB_BASE[key], hashlib.sha256(b"hello").hexdigest())

    def test_absolute_and_clear(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "f")
            Path(p).write_text("x")
            h = self.mk([p])
            h._STUB_BASE.update({str(i): "h" for i in range(501)})
            self.assertTrue(F["_stub_note"](h, "t"))
            self.assertEqual(h._STUB_BASE, {})

    def test_failure_returns_false(self):
        h = self.mk([])
        h._deliverable_candidates = lambda t: 1 / 0
        self.assertFalse(F["_stub_note"](h, "t"))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_stub_note"](H(), "t")


class TestIdemCheck(unittest.TestCase):
    def mk(self, entry=None, now=1000.0, key="k", ttl=100):
        logs = []
        h = H(_IDEM_TOOLS=("mail",), _IDEM_TTL=ttl, _idem_key=lambda s, t, a: key,
              _idem_load=lambda s: {"k": entry} if entry is not None else {},
              log=lambda *a: logs.append(a), os=os, time=H(time=lambda: now))
        h.logs = logs
        return h

    def test_hit(self):
        h = self.mk({"ts": 950, "summary": "sent"})
        r = F["_idem_check"](h, "s", "mail", {})
        self.assertTrue(r["dedup"] and r["already_done"])
        self.assertEqual(r["say"], "sent")
        self.assertIn("50 s ago", r["note"])
        self.assertEqual(h.logs[0][1], "warn")

    def test_misses(self):
        e = {"ts": 950}
        self.assertIsNone(F["_idem_check"](self.mk(e), "s", "other", {}))
        self.assertIsNone(F["_idem_check"](self.mk(e), "s", "mail", {"force": True}))
        self.assertIsNone(F["_idem_check"](self.mk(e, key=""), "s", "mail", {}))
        self.assertIsNone(F["_idem_check"](self.mk(None), "s", "mail", {}))
        self.assertIsNone(F["_idem_check"](self.mk({"ts": 1}, ttl=10), "s", "mail", {}))

    def test_env_disabled(self):
        for v in ("0", "off", "FALSE", "no"):
            with mock.patch.dict(os.environ, {"GAMA_IDEM": v}):
                self.assertIsNone(F["_idem_check"](self.mk({"ts": 999}), "s", "mail", {}))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_idem_check"](H(), "s", "mail", {})


class TestTestIntegrity(unittest.TestCase):
    def mk(self, snap, edit_ok=None):
        h = H(_TEST_EDIT_OK=edit_ok or {}, _TEST_LOCK={}, _TEST_LOCK_LOCK=threading.Lock(), _TEST_TAMPER={},
              os=os)
        h.snap = snap
        h._test_snapshot = lambda cwd: h.snap
        return h

    def test_flow(self):
        h = self.mk({"/a/t1.py": "h1"})
        self.assertEqual(F["_test_integrity_check"](h, "s", "/a"), {"tampered": [], "new": []})
        self.assertEqual(h._TEST_LOCK["s"], {"/a/t1.py": "h1"})
        self.assertEqual(F["_test_integrity_check"](h, "s", "/a"), {"tampered": [], "new": []})
        h.snap = {"/a/t1.py": "h2", "/a/t2.py": "x"}
        r = F["_test_integrity_check"](h, "s", "/a")
        self.assertEqual(r, {"tampered": ["/a/t1.py"], "new": ["/a/t2.py"]})
        self.assertEqual(h._TEST_TAMPER["s"], "t1.py")
        h.snap = {"/a/t2.py": "x"}
        r = F["_test_integrity_check"](h, "s", "/a")
        self.assertEqual(r["tampered"], ["/a/t1.py"])

    def test_empty_snapshot(self):
        h = self.mk({})
        self.assertEqual(F["_test_integrity_check"](h, "s", "/a"), {"tampered": [], "new": []})
        self.assertEqual(h._TEST_LOCK, {})

    def test_edit_ok_relocks(self):
        h = self.mk({"p": "2", "q": "3"}, edit_ok={"s": True})
        h._TEST_LOCK["s"] = {"p": "1"}
        r = F["_test_integrity_check"](h, "s", "/a")
        self.assertEqual(r, {"tampered": [], "new": ["q"]})
        self.assertEqual(h._TEST_LOCK["s"], {"p": "2", "q": "3"})
        self.assertEqual(h._TEST_TAMPER, {})

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_test_integrity_check"](H(), "s", "/a")


class TestGeneralBizAction(unittest.TestCase):
    def mk(self):
        return H(_folda=lambda s: s, _re=re)

    def test_positive(self):
        for t in ("napravi ponudu za kupca", "kreiraj fakturu",
                  "select * from customers", "sql select 1", "provjeri zalihe",
                  "koja je cijena za sifra 5", "obrisi iz appdb tabelu"):
            with self.subTest(t=t):
                self.assertTrue(F["_general_biz_action"](self.mk(), t))

    def test_negative(self):
        for t in ("", None, "kupac je kralj, cijena je visoka", "hello world", "objasni ponudu",
                  "koliko kupaca ima", 0):
            with self.subTest(t=t):
                self.assertFalse(F["_general_biz_action"](self.mk(), t))

    def test_folda_error(self):
        h = H(_folda=lambda s: 1 / 0, _re=re)
        self.assertFalse(F["_general_biz_action"](h, "napravi ponudu"))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_general_biz_action"](H(), "x")


class TestRepeatStore(unittest.TestCase):
    def mk(self):
        return H(_MUTATING={"write"}, _REPEAT_MEM={}, _TOOLSPEC_TLS=H(raw="RAW"),
                 _repeat_key=lambda t, s: (t, s), _request_tools_policy=lambda raw: "pol:%s" % raw,
                 _workdir_fp=lambda t: "fp", time=H(time=lambda: 5.0))

    def test_store(self):
        h = self.mk()
        out = {"say": "hi", "trajectory": [{"tool": "read"}]}
        F["_repeat_store"](h, "t", "s", out)
        ts, o, fp, mut, pol = h._REPEAT_MEM[("t", "s")]
        self.assertEqual((ts, fp, mut, pol), (5.0, "fp", False, "pol:RAW"))
        self.assertEqual(o, out)
        self.assertIsNot(o, out)

    def test_mutating_detection_and_policy(self):
        h = self.mk()
        F["_repeat_store"](h, "a", "s", {"say": "x", "trajectory": [{"name": "write"}]}, policy="P")
        self.assertEqual(h._REPEAT_MEM[("a", "s")][3:], (True, "P"))
        F["_repeat_store"](h, "b", "s", {"say": "x", "trajectory": [{"tool": "bash"}]})
        self.assertTrue(h._REPEAT_MEM[("b", "s")][3])
        F["_repeat_store"](h, "c", "s", {"say": "x", "file": "f"})
        self.assertTrue(h._REPEAT_MEM[("c", "s")][3])
        F["_repeat_store"](h, "d", "s", {"say": "x", "trajectory": ["notdict"]})
        self.assertTrue(h._REPEAT_MEM[("d", "s")][3])

    def test_skips(self):
        h = self.mk()
        F["_repeat_store"](h, "t", "s", {"say": ""})
        F["_repeat_store"](h, "t", "s", {})
        F["_repeat_store"](h, "t", "s", "notdict")
        self.assertEqual(h._REPEAT_MEM, {})

    def test_prune(self):
        h = self.mk()
        for i in range(800):
            h._REPEAT_MEM[("o", i)] = (float(i) / 1000.0, {}, "", False, None)  # all older than new ts=5.0
        F["_repeat_store"](h, "new", "s", {"say": "x"})
        self.assertEqual(len(h._REPEAT_MEM), 400)
        self.assertIn(("new", "s"), h._REPEAT_MEM)

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_repeat_store"](H(), "t", "s", {})


class TestFcSid(unittest.TestCase):
    def mk(self, cv="", now="", anyv=""):
        return H(_CUR_SID_V=H(get=lambda: cv), _cur_sid_now=lambda: now, _cur_sid_any=lambda: anyv)

    def test_priority(self):
        self.assertEqual(F["_fc_sid"](self.mk("c", "n", "a"), "given"), "given")
        self.assertEqual(F["_fc_sid"](self.mk("c", "n", "a")), "c")
        self.assertEqual(F["_fc_sid"](self.mk("", "n", "a")), "n")
        self.assertEqual(F["_fc_sid"](self.mk("", "", "a")), "a")
        self.assertEqual(F["_fc_sid"](self.mk()), "")

    def test_errors_fall_through(self):
        def boom():
            raise RuntimeError
        h = H(_CUR_SID_V=H(get=boom), _cur_sid_now=boom, _cur_sid_any=boom)
        self.assertEqual(F["_fc_sid"](h), "")
        h2 = H(_CUR_SID_V=H(get=boom), _cur_sid_now=lambda: "n", _cur_sid_any=boom)
        self.assertEqual(F["_fc_sid"](h2), "n")

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_fc_sid"](H())


class TestPonudaLastPut(unittest.TestCase):
    def mk(self, wd):
        hist = []
        h = H(WORKDIR=wd, _PONUDA_LAST={}, _PONUDA_LAST_LOCK=threading.Lock(),
              _ponuda_hist_put=lambda s, r: hist.append((s, r)), json=json, os=os, time=H(time=lambda: 7.0))
        h.hist = hist
        return h

    def test_put_and_file(self):
        with tempfile.TemporaryDirectory() as d:
            h = self.mk(d)
            F["_ponuda_last_put"](h, "s", "Kupac", [1], extra={"pdf": "a.pdf", "skip": None})
            self.assertEqual(h._PONUDA_LAST["s"], {"ts": 7.0, "kupac": "Kupac", "items": [1], "pdf": "a.pdf"})
            self.assertEqual(h.hist[0][0], "s")
            data = json.loads(Path(d, "_ponuda_last.json").read_text())
            self.assertEqual(data["s"]["pdf"], "a.pdf")

    def test_limit_50_in_file(self):
        with tempfile.TemporaryDirectory() as d:
            h = self.mk(d)
            for i in range(60):
                F["_ponuda_last_put"](h, "s%d" % i, "c", [])
            data = json.loads(Path(d, "_ponuda_last.json").read_text())
            self.assertEqual(len(data), 50)
            self.assertIn("s59", data)

    def test_empty_sid_and_bad_extra(self):
        with tempfile.TemporaryDirectory() as d:
            h = self.mk(d)
            F["_ponuda_last_put"](h, "", "c", [])
            self.assertEqual(h._PONUDA_LAST, {})
            F["_ponuda_last_put"](h, "s", "c", [], extra="notdict")
            self.assertEqual(set(h._PONUDA_LAST["s"]), {"ts", "kupac", "items"})

    def test_unwritable_workdir_still_stored(self):
        h = self.mk("/nonexistent_zz/dir")
        F["_ponuda_last_put"](h, "s", "c", [])
        self.assertIn("s", h._PONUDA_LAST)

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_ponuda_last_put"](H(), "s", "c", [])


class TestCrawl4ai(unittest.TestCase):
    def mk(self, on=True):
        return H(_C4AI_BIN="/bin/py", _C4AI_CACHE={}, _C4AI_SCRIPT="s.py", _crawl4ai_on=lambda: on, os=os)

    def test_off(self):
        self.assertEqual(F["_crawl4ai_extract"](self.mk(False), "http://x"), "")

    def test_success_cached(self):
        calls = []

        def fake_run(cmd, **kw):
            calls.append((cmd, kw))
            return types.SimpleNamespace(stdout=("y" * 100).encode())
        h = self.mk()
        with mock.patch("subprocess.run", fake_run):
            self.assertEqual(F["_crawl4ai_extract"](h, "http://x", 50), "y" * 100)
            self.assertEqual(F["_crawl4ai_extract"](h, "http://x", 50), "y" * 100)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], ["/bin/py", "s.py", "http://x", "50"])
        self.assertIn(("http://x", 50), h._C4AI_CACHE)

    def test_short_output_and_error(self):
        h = self.mk()
        with mock.patch("subprocess.run", lambda *a, **k: types.SimpleNamespace(stdout=b"short")):
            self.assertEqual(F["_crawl4ai_extract"](h, "u"), "")
        self.assertEqual(h._C4AI_CACHE, {})

        def boom(*a, **k):
            raise OSError("no venv")
        with mock.patch("subprocess.run", boom):
            self.assertEqual(F["_crawl4ai_extract"](h, "u2"), "")

    def test_cache_cleared_when_large(self):
        h = self.mk()
        h._C4AI_CACHE.update({("k%d" % i, 1): "v" for i in range(129)})
        with mock.patch("subprocess.run", lambda *a, **k: types.SimpleNamespace(stdout=b"z" * 90)):
            F["_crawl4ai_extract"](h, "new")
        self.assertEqual(list(h._C4AI_CACHE), [("new", 6000)])

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_crawl4ai_extract"](H(), "u")


if __name__ == "__main__":
    unittest.main()
