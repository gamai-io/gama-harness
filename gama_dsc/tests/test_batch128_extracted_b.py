"""Batch 128 group B: wrapper forwarding (static AST) and package behavior with fake harnesses.

No network, DB, mail or destructive operations; temp dirs / fakes only.
"""
import ast
import fnmatch
import inspect
import json
import os
import re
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
NODEF = inspect.Parameter.empty

SPEC = {
    "_traj_sig": ("gama_core.validation.traj_sig", [("traj", NODEF)]),
    "_repeat_guard": ("gama_core.runtime.repeat_guard", [("text", NODEF), ("sid", NODEF), ("out", NODEF), ("policy", None)]),
    "_mail_draft_customer_term": ("gama_core.integrations.mail_draft_customer_term", [("text", NODEF)]),
    "_mem_files": ("gama_core.memory.mem_files", [("root", NODEF), ("ttl", 60.0)]),
    "_ponuda_last_get": ("gama_core.business.ponuda_last_get", [("sid", NODEF)]),
    "try_fast_shot": ("gama_core.fastpath.try_fast_shot", [("text", NODEF)]),
    "_shell_wrote": ("gama_core.security.shell_wrote", [("traj", NODEF)]),
    "_tests_for": ("gama_core.validation.tests_for", [("path", NODEF)]),
    "_perm_session_approve": ("gama_core.security.perm_session_approve", [("sid", NODEF), ("tool", NODEF), ("text", NODEF), ("args", None)]),
    "_perm_match": ("gama_core.security.perm_match", [("pattern", NODEF), ("tool", NODEF), ("text", NODEF)]),
    "_perm_pattern_valid": ("gama_core.security.perm_pattern_valid", [("pat", NODEF)]),
    "_claim_literal_evidence": ("gama_core.validation.claim_literal_evidence", [("sentence", NODEF), ("doc_lower", NODEF)]),
    "_register_registry_pilot": ("gama_core.tools.register_registry_pilot", []),
    "_nt4_focus_title": ("gama_core.integrations.nt4_focus_title", [("res", NODEF)]),
    "_mfe_ok": ("gama_core.validation.mfe_ok", [("p", NODEF)]),
}
F = {n: getattr(import_module(m), n) for n, (m, _) in SPEC.items()}
HARNESS_DEFAULTS = {"_repeat_guard": ["None"], "_mem_files": ["60.0"], "_perm_session_approve": ["None"]}
KW_FWD = {"_repeat_guard": {"policy"}, "_mem_files": {"ttl"}, "_perm_session_approve": {"args"}}


def _harness_def(name):
    for node in HARNESS_TREE.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    return None


def H(**kw):
    return types.SimpleNamespace(**kw)


class TestWrappers(unittest.TestCase):
    def test_wrapper_forwarding(self):
        for name, (_mod, params) in SPEC.items():
            with self.subTest(name=name):
                node = _harness_def(name)
                self.assertIsNotNone(node)
                a = node.args
                names = [x.arg for x in a.args]
                self.assertEqual(names, [p for p, _ in params])
                defaults = [ast.unparse(d) for d in a.defaults]
                self.assertEqual(defaults, HARNESS_DEFAULTS.get(name, []))
                self.assertEqual(len(node.body), 1)
                ret = node.body[0]
                self.assertIsInstance(ret, ast.Return)
                call = ret.value
                self.assertEqual(call.func.id, name + "_core")
                self.assertEqual(ast.unparse(call.args[0]), "sys.modules[__name__]")
                self.assertEqual([ast.unparse(x) for x in call.args[1:]],
                                 [p for p, _ in params if p not in KW_FWD.get(name, ())])
                self.assertEqual({k.arg for k in call.keywords}, KW_FWD.get(name, set()))
                for k in call.keywords:
                    self.assertEqual(ast.unparse(k.value), k.arg)

    def test_wrapper_imports_core(self):
        for name, (mod, _) in SPEC.items():
            with self.subTest(name=name):
                self.assertIn("from %s import %s as %s_core" % (mod, name, name), HARNESS_SRC)

    def test_package_signatures(self):
        for name, (_mod, params) in SPEC.items():
            with self.subTest(name=name):
                ps = list(inspect.signature(F[name]).parameters.values())
                self.assertEqual(ps[0].name, "harness")
                self.assertEqual([(p.name, p.default) for p in ps[1:]], params)


class TestTrajSig(unittest.TestCase):
    def test_basic(self):
        h = H(json=json)
        traj = [{"tool": "a", "args": {"b": 1, "a": 2}}, "junk", {"name": "n"}, {"tool": " "}]
        self.assertEqual(F["_traj_sig"](h, traj), 'a|{"a": 2, "b": 1}||n|')

    def test_empty_and_unserializable(self):
        h = H(json=json)
        self.assertEqual(F["_traj_sig"](h, None), "")
        self.assertEqual(F["_traj_sig"](h, [{"tool": "x", "args": {"s": {1}}}]), "x|{'s': {1}}")

    def test_non_iterable_and_bad_harness(self):
        self.assertEqual(F["_traj_sig"](H(json=json), 5), "")
        with self.assertRaises(AttributeError):
            F["_traj_sig"](H(), [])


class TestRepeatGuard(unittest.TestCase):
    def mk(self, bypass=False, prev=None, raises=False):
        self.stored = []

        def lookup(*a, **k):
            if raises:
                raise RuntimeError("x")
            return prev
        return H(_repeat_bypass=lambda t: bypass, _repeat_lookup=lookup,
                 _repeat_store=lambda *a, **k: self.stored.append((a, k)))

    def test_bypass_stores(self):
        out = {"ok": True}
        self.assertIs(F["_repeat_guard"](self.mk(bypass=True), "t", "s", out, policy="p"), out)
        self.assertEqual(self.stored[0][1], {"policy": "p"})

    def test_prev_returned_when_ok(self):
        prev = {"ok": True, "v": 1}
        self.assertIs(F["_repeat_guard"](self.mk(prev=prev), "t", "s", {"ok": True}), prev)
        self.assertEqual(self.stored, [])

    def test_prev_failed_out_ok_replaces(self):
        out = {"ok": True}
        self.assertIs(F["_repeat_guard"](self.mk(prev={"ok": False}), "t", "s", out), out)
        self.assertEqual(len(self.stored), 1)

    def test_prev_policy_denied_and_out_failed(self):
        p = {"denied": "repeat_policy"}
        self.assertIs(F["_repeat_guard"](self.mk(prev=p), "t", "s", {"ok": True}), p)
        p2 = {"ok": False}
        self.assertIs(F["_repeat_guard"](self.mk(prev=p2), "t", "s", {"ok": False}), p2)

    def test_no_prev_stores_and_errors_swallowed(self):
        out = {"ok": True}
        self.assertIs(F["_repeat_guard"](self.mk(), "t", "s", out), out)
        self.assertEqual(len(self.stored), 1)
        self.assertIs(F["_repeat_guard"](self.mk(raises=True), "t", "s", out), out)

    def test_non_dict_out_returns_prev(self):
        self.assertEqual(F["_repeat_guard"](self.mk(prev={"ok": False}), "t", "s", "str"), {"ok": False})

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_repeat_guard"](H(_repeat_bypass=1), "t", "s", {})


class TestMailTerm(unittest.TestCase):
    def t(self, s):
        return F["_mail_draft_customer_term"](H(re=re), s)

    def test_cases(self):
        self.assertEqual(self.t("napisi mail za ACME, bez slanja"), "ACME")
        self.assertEqual(self.t("pripremi draft za kupca Pero Peric i ne salji"), "Pero Peric")
        self.assertEqual(self.t("za firmu Alfa Beta Gama Delta Epsilon"), "Alfa Beta Gama Delta")

    def test_negative_boundary(self):
        self.assertEqual(self.t("nema kljucne rijeci"), "")
        self.assertEqual(self.t(None), "")
        self.assertEqual(self.t("za x"), "")
        self.assertEqual(self.t("za molim mail"), "")

    def test_bad_harness_and_error(self):
        with self.assertRaises(AttributeError):
            F["_mail_draft_customer_term"](H(), "za ACME")
        self.assertEqual(F["_mail_draft_customer_term"](H(re=None), "za ACME"), "")


class TestMemFiles(unittest.TestCase):
    def mk(self):
        return H(_MEM_LIST_CACHE={"root": None, "ts": 0.0, "files": []},
                 _MEM_SKIP_DIRS=("archive",), time=time)

    def test_list_skip_cache(self):
        with tempfile.TemporaryDirectory() as d:
            for rel in ("a.md", "sub/b.md", "archive_old/c.md", "sub/x.txt", "archive/deep/d.md"):
                p = Path(d, rel)
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("x")
            h = self.mk()
            got = sorted(os.path.relpath(x, d) for x in F["_mem_files"](h, d))
            self.assertEqual(got, ["a.md", "sub/b.md"])
            Path(d, "new.md").write_text("x")
            self.assertEqual(len(F["_mem_files"](h, d)), 2)  # cached
            self.assertEqual(len(F["_mem_files"](h, d, ttl=0.0)), 3)  # ttl expired

    def test_missing_root_and_bad_harness(self):
        self.assertEqual(F["_mem_files"](self.mk(), "/nonexistent_xyz_dir"), [])
        self.assertEqual(F["_mem_files"](H(_MEM_LIST_CACHE={}, _MEM_SKIP_DIRS=(), time=time), "/tmp"), [])
        with self.assertRaises(AttributeError):
            F["_mem_files"](H(), "/tmp")


class TestPonudaLast(unittest.TestCase):
    def test_cache_file_and_none(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "_ponuda_last.json").write_text(json.dumps({"s1": {"n": 1}}))
            cache = {"s2": {"n": 2}}
            h = H(WORKDIR=d, _PONUDA_LAST=cache, _PONUDA_LAST_LOCK=threading.Lock(), json=json, os=os)
            self.assertEqual(F["_ponuda_last_get"](h, "s2"), {"n": 2})
            self.assertEqual(F["_ponuda_last_get"](h, "s1"), {"n": 1})
            self.assertEqual(cache["s1"], {"n": 1})
            self.assertIsNone(F["_ponuda_last_get"](h, "zz"))
            self.assertIsNone(F["_ponuda_last_get"](h, ""))
            self.assertIsNone(F["_ponuda_last_get"](h, None))

    def test_missing_file_and_bad_harness(self):
        with tempfile.TemporaryDirectory() as d:
            h = H(WORKDIR=d, _PONUDA_LAST={}, _PONUDA_LAST_LOCK=threading.Lock(), json=json, os=os)
            self.assertIsNone(F["_ponuda_last_get"](h, "a"))
        with self.assertRaises(AttributeError):
            F["_ponuda_last_get"](H(WORKDIR="/tmp"), "a")


class TestFastShot(unittest.TestCase):
    def mk(self, off=False):
        return H(_fastpath_off=lambda: off, _folda=lambda s: s, _re=re)

    def test_hosts(self):
        f = F["try_fast_shot"]
        self.assertEqual(f(self.mk(), "Screenshot servera server"), "server")
        self.assertEqual(f(self.mk(), "uslikaj nodeb"), "nodeb")
        self.assertEqual(f(self.mk(), "snimak ekrana telefon"), "tablet")
        self.assertEqual(f(self.mk(), "skrinsjot kuc"), "kuca")

    def test_negative(self):
        f = F["try_fast_shot"]
        self.assertIsNone(f(self.mk(), "screenshot nepoznato"))
        self.assertIsNone(f(self.mk(), "hello server"))
        self.assertIsNone(f(self.mk(), None))
        self.assertIsNone(f(self.mk(off=True), "screenshot server"))

    def test_folda_error_and_bad_harness(self):
        def boom(s):
            raise ValueError
        self.assertIsNone(F["try_fast_shot"](H(_fastpath_off=lambda: False, _folda=boom, _re=re), "screenshot server"))
        with self.assertRaises(AttributeError):
            F["try_fast_shot"](H(_fastpath_off=lambda: False), "x")


class TestShellWrote(unittest.TestCase):
    h = H(_re=re)

    def t(self, traj):
        return F["_shell_wrote"](self.h, traj)

    def test_true(self):
        self.assertTrue(self.t([{"ok": True, "tool": "run", "args": {"cmd": "echo hi > f"}}]))
        self.assertTrue(self.t([{"ok": True, "tool": "shell", "wrote": True}]))
        self.assertTrue(self.t([{"ok": True, "tool": "bash", "args": {"command": "sed -i s/a/b/ f"}}]))
        self.assertTrue(self.t([{"ok": True, "tool": "test_run", "args": {"cmd": "cat x | tee y"}}]))

    def test_false(self):
        self.assertFalse(self.t([{"ok": True, "tool": "run", "args": {"cmd": "ls"}}]))
        self.assertFalse(self.t([{"ok": False, "tool": "run", "args": {"cmd": "echo > f"}}]))
        self.assertFalse(self.t([{"ok": True, "tool": "fs_read", "args": {"cmd": "echo > f"}}]))
        self.assertFalse(self.t(["x", None]))
        self.assertFalse(self.t(None))
        self.assertFalse(self.t([]))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_shell_wrote"](H(), [])


class TestTestsFor(unittest.TestCase):
    h = H(os=os)

    def test_named_and_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            for n in ("mod.py", "test_mod.py", "mod_test.go", "test_other.py", "note.txt"):
                Path(d, n).write_text("")
            got = F["_tests_for"](self.h, os.path.join(d, "mod.py"))
            self.assertEqual([os.path.basename(x) for x in got], ["test_mod.py", "mod_test.go"])
            got = F["_tests_for"](self.h, os.path.join(d, "zzz.py"))
            self.assertEqual([os.path.basename(x) for x in got], ["test_mod.py", "test_other.py"])

    def test_cap_and_errors(self):
        with tempfile.TemporaryDirectory() as d:
            for i in range(7):
                Path(d, "test_%d.py" % i).write_text("")
            self.assertEqual(len(F["_tests_for"](self.h, os.path.join(d, "q.py"))), 4)
        self.assertEqual(F["_tests_for"](self.h, "/nonexistent_dir_xyz/f.py"), [])
        with self.assertRaises(AttributeError):
            F["_tests_for"](H(), "f")


class TestPerm(unittest.TestCase):
    def mk(self):
        self.logs = []
        return H(_PERM_LOCK=threading.Lock(), _PERM_SESS={}, _re=re, log=self.logs.append, time=time)

    def test_approve(self):
        h = self.mk()
        self.assertTrue(F["_perm_session_approve"](h, "s", "Shell", "git status"))
        self.assertIn(("s", "shell", "git status"), h._PERM_SESS)
        self.assertEqual(len(self.logs), 1)
        self.assertTrue(F["_perm_session_approve"](h, None, "fs_edit", "/tmp/a"))
        self.assertIn(("", "fs_edit", "/tmp/a"), h._PERM_SESS)

    def test_approve_denied(self):
        h = self.mk()
        self.assertFalse(F["_perm_session_approve"](h, "s", "shell", "rm -rf /"))
        self.assertFalse(F["_perm_session_approve"](h, "s", "shell", "mkfs.ext4 /dev/sda"))
        self.assertFalse(F["_perm_session_approve"](h, "s", "", "dd if=a of=/dev/sda"))
        self.assertFalse(F["_perm_session_approve"](h, "s", "shell", "   "))
        self.assertFalse(F["_perm_session_approve"](h, "s", "x", None))
        self.assertEqual(h._PERM_SESS, {})

    def test_approve_bad_harness_and_error(self):
        with self.assertRaises(AttributeError):
            F["_perm_session_approve"](H(), "s", "t", "x")
        h = self.mk()
        h.time = None
        self.assertFalse(F["_perm_session_approve"](h, "s", "t", "x"))

    def test_match(self):
        def m(p, t, x):
            return F["_perm_match"](H(fnmatch=fnmatch), p, t, x)
        self.assertTrue(m("shell:git status", "shell", "git status"))
        self.assertFalse(m("shell:git status", "shell", "git status -s"))
        self.assertTrue(m("shell:git *", "SHELL", "git log"))
        self.assertFalse(m("shell:git *", "shell", "Git log"))
        self.assertTrue(m("fs:/tmp/[ab]?", "fs", "/tmp/a1"))
        self.assertFalse(m("nocolon", "shell", "x"))
        self.assertFalse(m("shell:", "shell", "x"))
        self.assertFalse(m("shell:*", "shell", ""))
        self.assertFalse(m("shell:*", "fs", "x"))
        self.assertFalse(m(None, "shell", "x"))
        with self.assertRaises(AttributeError):
            F["_perm_match"](H(), "a:b", "a", "b")

    def test_pattern_valid(self):
        def v(p):
            return F["_perm_pattern_valid"](H(), p)
        self.assertEqual(v("shell:git *"), (True, ""))
        for bad in ("", None, "abc", ":x", "x:", "x: ", "a:b\x01", "a:" + "b" * 200):
            with self.subTest(bad=bad):
                ok, err = v(bad)
                self.assertFalse(ok)
                self.assertTrue(err)
        self.assertTrue(v("a:" + "b" * 198)[0])  # exactly 200
        self.assertIn("predug", v("a:" + "b" * 199)[1])


class TestClaimEvidence(unittest.TestCase):
    h = H(_CLAIM_URL_RE=re.compile(r"(?:https?://)?(?:www\.)?[\w-]+\.(?:com|org|hr)[^\s]*", re.I), _re=re)

    def t(self, s, d):
        return F["_claim_literal_evidence"](self.h, s, d)

    def test_numbers(self):
        self.assertTrue(self.t("ima 12345 stavki", "broj 12345 tu"))
        self.assertFalse(self.t("ima 12 stavki", "broj 12 tu"))  # <3 digits
        self.assertFalse(self.t("ima 999 stavki", "nista"))

    def test_urls(self):
        self.assertTrue(self.t("vidi https://www.example.com/x.", "see example.com here"))
        self.assertTrue(self.t("vidi http://a.example.org/p)", "http://a.example.org/p"))
        self.assertFalse(self.t("vidi abc.com", "other"))
        self.assertTrue(self.t("vidi a.com/x", "a.com"))  # host "a.com" len 5 >= 4

    def test_empty_and_bad_harness(self):
        self.assertFalse(self.t("", "doc"))
        self.assertFalse(self.t("123", ""))
        self.assertFalse(self.t(None, None))
        with self.assertRaises(AttributeError):
            F["_claim_literal_evidence"](H(_re=re), "s", "d")


class TestRegistryPilot(unittest.TestCase):
    def test_disabled(self):
        h = H(_pilot_delegate=lambda *a: None, _tool_registry_pilot_enabled=lambda: False, log=lambda m: None)
        self.assertEqual(F["_register_registry_pilot"](h), 0)

    def test_enabled_error_logged(self):
        logs = []

        def boom():
            raise RuntimeError("enabled-check-failed")
        h = H(_pilot_delegate=None, _tool_registry_pilot_enabled=boom, log=logs.append)
        self.assertEqual(F["_register_registry_pilot"](h), 0)
        self.assertIn("enabled-check-failed", logs[0])

    def test_log_failure_swallowed(self):
        def boom():
            raise RuntimeError("x")

        def badlog(m):
            raise OSError
        h = H(_pilot_delegate=None, _tool_registry_pilot_enabled=boom, log=badlog)
        self.assertEqual(F["_register_registry_pilot"](h), 0)

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_register_registry_pilot"](H(_pilot_delegate=None))


class TestNt4Focus(unittest.TestCase):
    h = H(json=json)

    def t(self, r):
        return F["_nt4_focus_title"](self.h, r)

    def test_keys(self):
        self.assertEqual(self.t({"title": "Win"}), "Win")
        self.assertEqual(self.t({"node": "n", "out": {"window": "W"}}), "W")
        self.assertEqual(self.t({"via": "v", "out": {"focus": ["a", " ", "b"]}}), "a | b")
        self.assertEqual(self.t({"name": "N", "title": ""}), "N")

    def test_fallbacks(self):
        self.assertEqual(self.t({"out": "text"}), "text")
        self.assertEqual(self.t({"zz": 1}), '{"zz": 1}')
        self.assertEqual(self.t("plain"), "plain")
        self.assertEqual(self.t(None), "")

    def test_truncate_and_errors(self):
        self.assertEqual(len(self.t({"title": "x" * 500})), 200)
        self.assertEqual(F["_nt4_focus_title"](H(json=None), {"zz": 1}), "")
        with self.assertRaises(AttributeError):
            F["_nt4_focus_title"](H(), {})


class TestMfeOk(unittest.TestCase):
    def mk(self, owner=False, ext=False, deny_name=False, roots=(), deny=(), tenant=()):
        return H(_MFE_DENY=list(deny), _MFE_ROOTS=list(roots), _external_profile=lambda: ext,
                 _fs_deny_name=lambda p: deny_name, _nt_real=lambda p: os.path.realpath(p) if p else "",
                 _owner_active=lambda: owner, _tenant_fs_roots=lambda: list(tenant), os=os)

    def test_allowed_and_outside(self):
        with tempfile.TemporaryDirectory() as d:
            d = os.path.realpath(d)
            h = self.mk(roots=[d])
            f = os.path.join(d, "a.txt")
            self.assertEqual(F["_mfe_ok"](h, f), f)
            self.assertEqual(F["_mfe_ok"](h, d), d)
            self.assertIsNone(F["_mfe_ok"](h, d + "_sibling/x"))
            self.assertIsNone(F["_mfe_ok"](h, "/etc/passwd"))

    def test_deny_and_name(self):
        with tempfile.TemporaryDirectory() as d:
            d = os.path.realpath(d)
            sub = os.path.join(d, "priv")
            self.assertIsNone(F["_mfe_ok"](self.mk(roots=[d], deny=[sub]), os.path.join(sub, "f")))
            self.assertIsNone(F["_mfe_ok"](self.mk(roots=[d], deny=[sub]), sub))
            self.assertIsNone(F["_mfe_ok"](self.mk(roots=[d], deny_name=True), os.path.join(d, "f")))

    def test_owner_empty_tenant(self):
        self.assertEqual(F["_mfe_ok"](self.mk(owner=True), "/etc/hosts"), os.path.realpath("/etc/hosts"))
        self.assertIsNone(F["_mfe_ok"](self.mk(owner=True), ""))
        self.assertIsNone(F["_mfe_ok"](self.mk(), None))
        with tempfile.TemporaryDirectory() as d:
            d = os.path.realpath(d)
            f = os.path.join(d, "x")
            self.assertIsNone(F["_mfe_ok"](self.mk(tenant=[d]), f))
            self.assertEqual(F["_mfe_ok"](self.mk(tenant=[d], ext=True), f), f)

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_mfe_ok"](H(), "/tmp")


if __name__ == "__main__":
    unittest.main()
