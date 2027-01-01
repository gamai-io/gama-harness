"""Batch 113 (group A): wrappers in gama_harness.py + extracted gama_core package functions.

Only temp dirs / fakes are used: no network, DB, mail or destructive operations.
"""
import base64
import hashlib
import importlib
import inspect
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace as NS
from unittest import mock

SPECS = [
    ("_app_workspace_ensure", "gama_core.runtime.app_workspace_ensure", "_app_workspace_ensure_core"),
    ("_approval_approve", "gama_core.security.approval_approve", "_approval_approve_core"),
    ("_bg_subs_save", "gama_core.runtime.bg_subs_save", "_bg_subs_save_core"),
    ("_bg_subs_ensure_loaded", "gama_core.runtime.bg_subs_ensure_loaded", "_bg_subs_ensure_loaded_core"),
    ("_bing_html", "gama_core.web.bing_html", "_bing_html_core"),
    ("_bullet_fix", "gama_core.text.bullet_fix", "_bullet_fix_core"),
    ("_capture_hc_shot", "gama_core.integrations.capture_hc_shot", "_capture_hc_shot_core"),
    ("_claude_fallback", "gama_core.llm.claude_fallback", "_claude_fallback_core"),
    ("_code_delegate_opencode", "gama_core.tools.code_delegate_opencode", "_code_delegate_opencode_core"),
    ("_code_verify_run", "gama_core.tools.code_verify_run", "_code_verify_run_core"),
    ("_compact_active_work", "gama_core.runtime.compact_active_work", "_compact_active_work_core"),
    ("_compact_archive_add", "gama_core.runtime.compact_archive_add", "_compact_archive_add_core"),
    ("_conv_mem_add_turn", "gama_core.memory.conv_mem_add_turn", "_conv_mem_add_turn_core"),
    ("_ct_end", "gama_core.storage.ct_end", "_ct_end_core"),
    ("_ct_restore", "gama_core.storage.ct_restore", "_ct_restore_core"),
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


def _sig(fn):
    return [(p.name, p.default) for p in inspect.signature(fn).parameters.values()]


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


class TestPackageSignatures(unittest.TestCase):
    def test_signatures_and_defaults(self):
        expected = {
            "_app_workspace_ensure": [("harness", EMPTY), ("text", EMPTY), ("sid", None)],
            "_approval_approve": [("harness", EMPTY), ("aid", EMPTY), ("sid", EMPTY), ("action", "approve")],
            "_bg_subs_save": [("harness", EMPTY)],
            "_bg_subs_ensure_loaded": [("harness", EMPTY)],
            "_bing_html": [("harness", EMPTY), ("q", EMPTY), ("n", 8)],
            "_bullet_fix": [("harness", EMPTY), ("text", EMPTY), ("out", EMPTY)],
            "_capture_hc_shot": [("harness", EMPTY), ("node", EMPTY), ("timeout", 90)],
            "_claude_fallback": [("harness", EMPTY), ("prompt", EMPTY), ("timeout", 200)],
            "_code_delegate_opencode": [("harness", EMPTY), ("text", EMPTY), ("proj", EMPTY), ("timeout", None)],
            "_code_verify_run": [("harness", EMPTY), ("proj", EMPTY), ("cmd", EMPTY), ("timeout", 180)],
            "_compact_active_work": [("harness", EMPTY), ("sid", EMPTY)],
            "_compact_archive_add": [("harness", EMPTY), ("sid", EMPTY), ("msgs", EMPTY)],
            "_conv_mem_add_turn": [("harness", EMPTY), ("sid", EMPTY), ("utext", EMPTY), ("say", EMPTY), ("model", "")],
            "_ct_end": [("harness", EMPTY), ("ch", EMPTY), ("ok", True)],
            "_ct_restore": [("harness", EMPTY), ("items", EMPTY)],
        }
        for name, mod, _core in SPECS:
            with self.subTest(name):
                self.assertEqual(_sig(pkg_fn(mod, name)), expected[name])

    def test_module_names_match_function(self):
        for name, mod, _core in SPECS:
            with self.subTest(name):
                self.assertTrue(mod.endswith("." + name.lstrip("_")))


class TestHarnessWrappers(unittest.TestCase):
    def test_core_aliases_imported(self):
        h = harness_mod()
        for name, mod, core in SPECS:
            with self.subTest(core):
                self.assertIs(getattr(h, core), pkg_fn(mod, name))

    def _gated(self, h, name):
        return name.startswith("try_fast_") and getattr(h, name).__name__ == "<lambda>"

    def _forward(self, name, core, args, kwargs=None):
        h = harness_mod()
        fake = mock.Mock(return_value="SENTINEL")
        with mock.patch.object(h, core, fake):
            wrapper = getattr(h, name)
            if self._gated(h, name):
                self.assertIsNone(wrapper(*args, **(kwargs or {})))
                fake.assert_not_called()
                return None
            res = wrapper(*args, **(kwargs or {}))
        self.assertEqual(res, "SENTINEL")
        self.assertIs(fake.call_args[0][0], sys.modules["gama_harness"])
        return fake

    def test_wrapper_defaults_forwarded(self):
        cases = [
            ("_app_workspace_ensure", ("t",), {}, ("t",), {"sid": None}),
            ("_app_workspace_ensure", ("t", "s"), {}, ("t",), {"sid": "s"}),
            ("_approval_approve", ("a", "s"), {}, ("a", "s"), {"action": "approve"}),
            ("_approval_approve", ("a", "s", "deny"), {}, ("a", "s"), {"action": "deny"}),
            ("_bg_subs_save", (), {}, (), {}),
            ("_bg_subs_ensure_loaded", (), {}, (), {}),
            ("_bing_html", ("q",), {}, ("q",), {"n": 8}),
            ("_bing_html", ("q", 3), {}, ("q",), {"n": 3}),
            ("_bullet_fix", ("t", {"say": "x"}), {}, ("t", {"say": "x"}), {}),
            ("_capture_hc_shot", ("n1",), {}, ("n1",), {"timeout": 90}),
            ("_capture_hc_shot", ("n1", 5), {}, ("n1",), {"timeout": 5}),
            ("_claude_fallback", ("p",), {}, ("p",), {"timeout": 200}),
            ("_claude_fallback", ("p", 9), {}, ("p",), {"timeout": 9}),
            ("_code_delegate_opencode", ("t", "/p"), {}, ("t", "/p"), {"timeout": None}),
            ("_code_delegate_opencode", ("t", "/p", 4), {}, ("t", "/p"), {"timeout": 4}),
            ("_code_verify_run", ("/p", ["x"]), {}, ("/p", ["x"]), {"timeout": 180}),
            ("_code_verify_run", ("/p", ["x"], 7), {}, ("/p", ["x"]), {"timeout": 7}),
            ("_compact_active_work", ("s",), {}, ("s",), {}),
            ("_compact_archive_add", ("s", []), {}, ("s", []), {}),
            ("_conv_mem_add_turn", ("s", "u", "a"), {}, ("s", "u", "a"), {"model": ""}),
            ("_conv_mem_add_turn", ("s", "u", "a", "m"), {}, ("s", "u", "a"), {"model": "m"}),
            ("_ct_end", ({"id": 1},), {}, ({"id": 1},), {"ok": True}),
            ("_ct_end", ({"id": 1}, False), {}, ({"id": 1},), {"ok": False}),
            ("_ct_restore", ([],), {}, ([],), {}),
        ]
        cores = {n: c for n, _m, c in SPECS}
        for name, args, kw, pos, kws in cases:
            with self.subTest(name=name, args=args):
                f = self._forward(name, cores[name], args, kw)
                self.assertEqual(f.call_args[0][1:], pos)
                self.assertEqual(f.call_args[1], kws)


# ---------------------------------------------------------------- behaviour
class TestBadHarness(unittest.TestCase):
    def test_empty_harness_raises_attribute_error(self):
        args = {
            "_app_workspace_ensure": ("t",), "_approval_approve": ("a", "s"), "_bg_subs_save": (),
            "_bg_subs_ensure_loaded": (), "_bing_html": ("q",), "_bullet_fix": ("t", {}),
            "_capture_hc_shot": ("n",), "_claude_fallback": ("p",), "_code_delegate_opencode": ("t", "/p"),
            "_code_verify_run": ("/p", ["x"]), "_compact_active_work": ("s",),
            "_compact_archive_add": ("s", []), "_conv_mem_add_turn": ("s", "u", "a"),
            "_ct_end": ({"id": 1},), "_ct_restore": ([],),
        }
        for name, mod, _c in SPECS:
            with self.subTest(name):
                with self.assertRaises(AttributeError):
                    pkg_fn(mod, name)(NS(), *args[name])


class TestAppWorkspaceEnsure(unittest.TestCase):
    def _h(self, tmp, fs_ok=True):
        class Cur:
            def get(self):
                return ""
        self.last = []
        self.logs = []
        return NS(_APP_WS_BY_SID={}, _CUR_SID_V=Cur(), _folda=lambda s: s, _fs_ok=lambda p, create=False: fs_ok,
                  _sid_last_dir_set=self.last.append, log=lambda *a, **k: self.logs.append(a), os=os)

    def test_generates_deterministic_workspace(self):
        fn = pkg_fn("gama_core.runtime.app_workspace_ensure", "_app_workspace_ensure")
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"GAMA_APP_WORKSPACE": tmp}):
            h = self._h(tmp)
            ws = fn(h, "Build Todo App!", sid="s1")
            self.assertTrue(ws.startswith(tmp + os.sep + "build-todo-app-"))
            self.assertTrue(os.path.isdir(ws))
            self.assertEqual(fn(h, "other text", sid="s1"), ws)  # cached by sid
            self.assertEqual(self.last[-1], ws)
            ws2 = fn(self._h(tmp), "Build Todo App!", sid="s1")
            self.assertEqual(ws, ws2)

    def test_path_in_text_used(self):
        fn = pkg_fn("gama_core.runtime.app_workspace_ensure", "_app_workspace_ensure")
        h = self._h("/tmp")
        self.assertEqual(fn(h, "make it in /tmp/myproj/main.py please", sid="z"), "/tmp/myproj")

    def test_empty_text_slug_and_errors(self):
        fn = pkg_fn("gama_core.runtime.app_workspace_ensure", "_app_workspace_ensure")
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"GAMA_APP_WORKSPACE": tmp}):
            ws = fn(self._h(tmp), "", sid="q")
            self.assertTrue(os.path.basename(ws).startswith("app-"))
            h = self._h(tmp)
            h._folda = None  # not callable -> internal exception swallowed -> ""
            self.assertEqual(fn(h, "x", sid="y"), "")


class TestApprovalApprove(unittest.TestCase):
    def _h(self, enabled=True, items=None):
        self.data = {"items": items if items is not None else {}}
        self.writes = []
        return NS(_APPROVALS_LOCK=threading.Lock(), _approvals_enabled=lambda: enabled,
                  _approvals_prune=lambda d, now: d, _approvals_read=lambda: self.data,
                  _approvals_write=lambda d: self.writes.append(d),
                  _hmac_eq=lambda a, b: a == b, time=time)

    def test_errors(self):
        fn = pkg_fn("gama_core.security.approval_approve", "_approval_approve")
        self.assertFalse(fn(self._h(enabled=False), "a", "s")["ok"])
        self.assertIn("required", fn(self._h(), "", "s")["err"])
        self.assertIn("required", fn(self._h(), "a", "")["err"])
        self.assertIn("unknown action", fn(self._h(), "a", "s", "bogus")["err"])
        self.assertIn("unknown or expired", fn(self._h(), "a", "s")["err"])
        now = int(time.time())
        h = self._h(items={"a": {"sid": "other", "expires": now + 99}})
        self.assertFalse(fn(h, "a", "s")["ok"])
        h = self._h(items={"a": {"sid": "s", "expires": now + 99, "used": True}})
        self.assertIn("already", fn(h, "a", "s")["err"])
        h = self._h(items={"a": {"sid": "s", "expires": now - 1}})
        r = fn(h, "a", "s")
        self.assertFalse(r["ok"])
        self.assertNotIn("a", self.data["items"])
        self.assertEqual(len(self.writes), 1)

    def test_approve_and_deny(self):
        fn = pkg_fn("gama_core.security.approval_approve", "_approval_approve")
        now = int(time.time())
        h = self._h(items={"a": {"sid": "s", "expires": now + 100, "tool": "bash"}})
        r = fn(h, " a ", " s ", "ALLOW")
        self.assertTrue(r["ok"])
        self.assertEqual(r["tool"], "bash")
        self.assertTrue(98 <= r["expires_s"] <= 100)
        self.assertTrue(self.data["items"]["a"]["approved"])
        h = self._h(items={"a": {"sid": "s", "expires": now + 100, "tool": "bash"}})
        r = fn(h, "a", "s", "Reject")
        self.assertTrue(r["ok"] and r["denied"])
        it = self.data["items"]["a"]
        self.assertTrue(it["used"] and it["denied"] and not it["approved"])


class TestBgSubs(unittest.TestCase):
    def _h(self, path):
        return NS(_BG_SUBS={}, _BG_SUBS_FILE=path, _BG_SUBS_LOCK=threading.Lock(),
                  _BG_SUBS_SAVE_LOCK=threading.Lock(), _threading=threading, json=json, os=os,
                  _BG_SUBS_LOADED=[False], _bg_subs_notify=mock.Mock(), _bg_subs_save=mock.Mock())

    def test_save_sorted_capped_0600(self):
        fn = pkg_fn("gama_core.runtime.bg_subs_save", "_bg_subs_save")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "sub", "bg.json")
            h = self._h(path)
            for i in range(105):
                h._BG_SUBS["k%d" % i] = {"id": "id%d" % i, "ts": i}
            fn(h)
            data = json.load(open(path))
            self.assertEqual(len(data), 100)
            self.assertNotIn("id0", data)
            self.assertIn("id104", data)
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
            self.assertEqual([x for x in os.listdir(os.path.dirname(path)) if ".tmp." in x], [])

    def test_save_swallows_errors(self):
        fn = pkg_fn("gama_core.runtime.bg_subs_save", "_bg_subs_save")
        with tempfile.TemporaryDirectory() as tmp:
            h = self._h(os.path.join(tmp, "f", "bg.json"))
            h._BG_SUBS["a"] = {"id": "a", "ts": "not-a-number"}
            self.assertIsNone(fn(h))  # float() error swallowed

    def test_ensure_loaded_marks_interrupted_once(self):
        fn = pkg_fn("gama_core.runtime.bg_subs_ensure_loaded", "_bg_subs_ensure_loaded")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "bg.json")
            json.dump({"a": {"id": "a", "status": "running", "parent_sid": "P"},
                       "b": {"id": "b", "status": "done"}, "c": "junk"}, open(path, "w"))
            h = self._h(path)
            fn(h)
            self.assertTrue(h._BG_SUBS_LOADED[0])
            self.assertEqual(h._BG_SUBS["a"]["status"], "interrupted")
            self.assertTrue(h._BG_SUBS["a"]["recovery_notified"])
            self.assertEqual(h._BG_SUBS["b"]["status"], "done")
            self.assertNotIn("c", h._BG_SUBS)
            h._bg_subs_notify.assert_called_once()
            self.assertEqual(h._bg_subs_notify.call_args[0][:2], ("P", "a"))
            h._bg_subs_save.assert_called_once()
            fn(h)  # already loaded: no-op
            h._bg_subs_notify.assert_called_once()

    def test_ensure_loaded_corrupt_and_missing(self):
        fn = pkg_fn("gama_core.runtime.bg_subs_ensure_loaded", "_bg_subs_ensure_loaded")
        with tempfile.TemporaryDirectory() as tmp:
            bad = os.path.join(tmp, "bad.json")
            open(bad, "w").write("{not json")
            h = self._h(bad)
            fn(h)
            self.assertTrue(h._BG_SUBS_LOADED[0])
            self.assertEqual(h._BG_SUBS, {})
            h2 = self._h(os.path.join(tmp, "missing.json"))
            fn(h2)
            self.assertTrue(h2._BG_SUBS_LOADED[0])
            h2._bg_subs_save.assert_not_called()


BING = (
    '<li class="b_algo"><h2><a href="https://a.com/x">Alpha &amp; <b>Beta</b></a></h2><p>Snip &lt;1&gt;</p></li>'
    '<li class="b_algo"><h2><a href="https://www.bing.com/x">Bing</a></h2></li>'
    '<li class="b_algo"><h2><a href="/rel">Rel</a></h2></li>'
    '<li class="b_algo"><p>no h2</p></li>'
    '<li class="b_algo"><h2><a href="https://c.com/">Gamma</a></h2></li>'
)


class TestBingHtml(unittest.TestCase):
    def _h(self, resp=None, exc=None, relevant=lambda it, t: True):
        req = NS()
        self.calls = []

        def get(url, **kw):
            self.calls.append((url, kw))
            if exc:
                raise exc
            return resp
        req.get = get
        return NS(_clean_href=lambda s: s, _query_terms=lambda q: q.split(), _re=re,
                  _relevant=relevant, requests=req)

    def test_parse_and_filter(self):
        fn = pkg_fn("gama_core.web.bing_html", "_bing_html")
        h = self._h(NS(ok=True, text=BING))
        out = fn(h, "alpha")
        self.assertEqual([o["url"] for o in out], ["https://a.com/x", "https://c.com/"])
        self.assertEqual(out[0]["title"], "Alpha & Beta")
        self.assertEqual(out[0]["snippet"], "Snip <1>")
        self.assertEqual(out[0]["src"], "bing")
        self.assertEqual(out[1]["snippet"], "")
        self.assertEqual(self.calls[0][1]["params"], {"q": "alpha"})
        self.assertEqual(self.calls[0][1]["timeout"], 10)

    def test_limit_not_ok_exception_irrelevant(self):
        fn = pkg_fn("gama_core.web.bing_html", "_bing_html")
        self.assertEqual(len(fn(self._h(NS(ok=True, text=BING)), "q", n=1)), 1)
        self.assertEqual(fn(self._h(NS(ok=True, text=BING)), "q", n=0)[:0], [])
        self.assertEqual(fn(self._h(NS(ok=False, text=BING)), "q"), [])
        self.assertEqual(fn(self._h(exc=RuntimeError("x")), "q"), [])
        self.assertEqual(fn(self._h(NS(ok=True, text=BING), relevant=lambda i, t: False), "q"), [])


class TestBulletFix(unittest.TestCase):
    def _h(self, content="- a\n- b\n- c", llm=None):
        self.llm = llm or mock.Mock(return_value={"message": {"content": content}})
        return NS(_NUMW={"tri": 3, "dva": 2}, _re=re, _sane_model=lambda m: m, llm_chat=self.llm, os=os)

    def test_non_dict_and_no_request(self):
        fn = pkg_fn("gama_core.text.bullet_fix", "_bullet_fix")
        self.assertEqual(fn(self._h(), "3 bullets", "str"), "str")
        out = {"say": "text"}
        self.assertIs(fn(self._h(), "no format asked", out), out)
        self.llm.assert_not_called()

    def test_already_correct_not_called(self):
        fn = pkg_fn("gama_core.text.bullet_fix", "_bullet_fix")
        out = {"say": "- a\n* b\n1. c"}
        fn(self._h(), "give me 3 bullets", out)
        self.llm.assert_not_called()
        self.assertNotIn("bullet_fix", out)

    def test_rewrite_digit_and_word(self):
        fn = pkg_fn("gama_core.text.bullet_fix", "_bullet_fix")
        out = fn(self._h(), "sazmi u 3 bullet max 5 rijeci", {"say": "one sentence"})
        self.assertEqual(out["bullet_fix"], 3)
        self.assertEqual(out["say"], "- a\n- b\n- c")
        self.assertIn("TACNO 3", self.llm.call_args[0][0][0]["content"])
        self.assertIn("najvise 5 rijeci", self.llm.call_args[0][0][0]["content"])
        out = fn(self._h("- x\n- y"), "tri bullet", {"say": "s"})
        self.assertNotIn("bullet_fix", out)  # wrong count from llm -> unchanged
        out = fn(self._h("- x\n- y"), "dva bullet", {})
        self.assertEqual(out["bullet_fix"], 2)

    def test_llm_failure_swallowed(self):
        fn = pkg_fn("gama_core.text.bullet_fix", "_bullet_fix")
        out = {"say": "s"}
        self.assertIs(fn(self._h(llm=mock.Mock(side_effect=RuntimeError("x"))), "2 bullets", out), out)
        self.assertEqual(out, {"say": "s"})


class TestCaptureHcShot(unittest.TestCase):
    def _h(self, tmp, local=True, result=None, exc=None):
        calls = []

        def hc(a, timeout=0):
            calls.append(("hc", a, timeout))
            if exc:
                raise exc
            return result

        def fleet(node, a, timeout=0):
            calls.append(("fleet", node, a, timeout))
            return result
        self.calls = calls
        return NS(DATA_DIR=tmp, _extract_b64=lambda d: d.get("b64") if isinstance(d, dict) else None,
                  _is_local_target=lambda n: local, fleet_hc=fleet, hc=hc, os=os, time=time)

    def test_success_local_and_remote(self):
        fn = pkg_fn("gama_core.integrations.capture_hc_shot", "_capture_hc_shot")
        raw = b"notanimage"
        b = base64.b64encode(raw).decode()
        with tempfile.TemporaryDirectory() as tmp:
            r = fn(self._h(tmp, True, {"out": {"b64": b}}), "n/1", timeout=5)
            self.assertTrue(r["ok"])
            self.assertTrue(r["path"].startswith(os.path.join(tmp, "out", "shot_n_1_")))
            self.assertEqual(open(r["png"], "rb").read(), raw)
            self.assertEqual(self.calls[0], ("hc", "screenshot_b64", 5))
            r = fn(self._h(tmp, False, {"b64": b}), "node2")
            self.assertTrue(r["ok"])
            self.assertEqual(self.calls[0], ("fleet", "node2", "screenshot_b64", 90))

    def test_errors(self):
        fn = pkg_fn("gama_core.integrations.capture_hc_shot", "_capture_hc_shot")
        with tempfile.TemporaryDirectory() as tmp:
            r = fn(self._h(tmp, result={"err": "boom"}), "n")
            self.assertEqual((r["ok"], r["err"], r["node"]), (False, "boom", "n"))
            r = fn(self._h(tmp, result={}), "n")
            self.assertEqual(r["err"], "no image")
            r = fn(self._h(tmp, exc=RuntimeError("down")), "n")
            self.assertEqual(r["err"], "shot: down")
            r = fn(self._h(tmp, result={"out": {"b64": "!!!"}}), "n")  # b64decode ignores invalid chars -> empty image
            self.assertTrue(r["ok"])
            self.assertEqual(r["bytes"], 0)
            self.assertTrue(os.path.exists(r["png"]))


class TestClaudeFallback(unittest.TestCase):
    def _h(self, **fns):
        self.logs = []
        d = dict(_claude_limit_hit=lambda t: "limit" in (t or ""), _cli_sister=mock.Mock(return_value={"ok": False}),
                 tool_codex=mock.Mock(return_value={"ok": False}), tool_opencode=mock.Mock(return_value={"ok": False}))
        d.update(fns)
        return NS(_re=re, log=lambda *a, **k: self.logs.append(a), os=os, time=time, **d)

    def test_qwen_first_success(self):
        fn = pkg_fn("gama_core.llm.claude_fallback", "_claude_fallback")
        h = self._h(_cli_sister=mock.Mock(return_value={"ok": True, "out": " hi "}))
        r = fn(h, "plain question")
        self.assertTrue(r["ok"])
        self.assertEqual((r["answer"], r["engine"], r["via"]), ("hi", "qwen", "claude-limit->qwen"))
        self.assertEqual(r["fallback_tried"], ["qwen:ok"])
        h.tool_codex.assert_not_called()

    def test_pathy_prefers_opencode_and_order(self):
        fn = pkg_fn("gama_core.llm.claude_fallback", "_claude_fallback")
        h = self._h(tool_opencode=mock.Mock(return_value={"ok": True, "answer": "done"}))
        r = fn(h, "read /tmp/file.txt")
        self.assertEqual(r["engine"], "opencode")
        h._cli_sister.assert_not_called()

    def test_all_fail_tried_labels(self):
        fn = pkg_fn("gama_core.llm.claude_fallback", "_claude_fallback")
        h = self._h(_cli_sister=mock.Mock(return_value={"ok": True, "out": "limit reached"}),
                    tool_codex=mock.Mock(side_effect=RuntimeError("x")),
                    tool_opencode=mock.Mock(return_value={"ok": True, "out": ""}))
        r = fn(h, "hello")
        self.assertFalse(r["ok"])
        self.assertEqual(r["fallback_tried"], ["qwen:limit", "codex:no", "opencode:no"])  # exception has empty txt -> :no
        self.assertIn("qwen:limit", r["err"])

    def test_answer_cap_and_tiny_budget(self):
        fn = pkg_fn("gama_core.llm.claude_fallback", "_claude_fallback")
        h = self._h(_cli_sister=mock.Mock(return_value={"ok": True, "out": "x" * 50}))
        with mock.patch.dict(os.environ, {"GAMA_CLAUDE_SAY_MAX": "10"}):
            self.assertEqual(len(fn(h, "q")["answer"]), 10)
        # timeout below 15 is clamped to 15s budget -> still runs; None -> 50s default
        self.assertTrue(fn(self._h(_cli_sister=mock.Mock(return_value={"ok": True, "out": "a"})), "q", timeout=1)["ok"])
        self.assertTrue(fn(self._h(_cli_sister=mock.Mock(return_value={"ok": True, "out": "a"})), "q", timeout=None)["ok"])


class TestCodeDelegateOpencode(unittest.TestCase):
    def test_currently_returns_none_without_running_anything(self):
        fn = pkg_fn("gama_core.tools.code_delegate_opencode", "_code_delegate_opencode")
        sp = NS(run=mock.Mock(), TimeoutExpired=subprocess.TimeoutExpired)
        sh = NS(which=mock.Mock(return_value="/bin/opencode"))
        h = NS(log=mock.Mock(), os=os, shutil=sh, subprocess=sp, time=time)
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(fn(h, "fix it", tmp))
            self.assertIsNone(fn(h, "fix it", "/nonexistent", timeout=3))
            self.assertIsNone(fn(h, "", ""))
        sp.run.assert_not_called()
        sh.which.assert_not_called()


class TestCodeVerifyRun(unittest.TestCase):
    def _h(self, deps=None):
        self.deps = deps or mock.Mock(return_value={"ok": False})
        return NS(_deps_install=self.deps, _re=re, os=os, subprocess=subprocess, time=time)

    def test_pass_fail_and_tail(self):
        fn = pkg_fn("gama_core.tools.code_verify_run", "_code_verify_run")
        with tempfile.TemporaryDirectory() as tmp:
            r = fn(self._h(), tmp, [sys.executable, "-c", "print('hi')"])
            self.assertEqual((r["ok"], r["rc"], r["out"], r["cwd"]), (True, 0, "hi", tmp))
            r = fn(self._h(), tmp, [sys.executable, "-c", "import sys;print('bad',file=sys.stderr);sys.exit(3)"])
            self.assertEqual((r["ok"], r["rc"]), (False, 3))
            self.assertIn("bad", r["out"])
            r = fn(self._h(), tmp, [sys.executable, "-c", "print('z'*6000)"])
            self.assertEqual(len(r["out"]), 4000)

    def test_no_tests_collected(self):
        fn = pkg_fn("gama_core.tools.code_verify_run", "_code_verify_run")
        with tempfile.TemporaryDirectory() as tmp:
            r = fn(self._h(), tmp, [sys.executable, "-c", "import sys;sys.exit(5)"])
            self.assertIsNone(r["ok"])
            self.assertEqual(r["skipped"], "no_tests_collected")
            r = fn(self._h(), tmp, [sys.executable, "-c", "print('no tests ran')"])
            self.assertEqual(r["skipped"], "no_tests_collected")

    def test_missing_module_triggers_deps_install_and_retry(self):
        fn = pkg_fn("gama_core.tools.code_verify_run", "_code_verify_run")
        with tempfile.TemporaryDirectory() as tmp:
            marker = os.path.join(tmp, "m")
            code = ("import os,sys\nif os.path.exists(%r): print('ok2'); sys.exit(0)\n"
                    "print('ModuleNotFoundError: x'); sys.exit(1)" % marker)

            def inst(p):
                open(marker, "w").close()
                return {"ok": True, "ms": 7}
            r = fn(self._h(mock.Mock(side_effect=inst)), tmp, [sys.executable, "-c", code])
            self.assertTrue(r["ok"] and r["deps_installed"])
            self.assertEqual(r["deps_ms"], 7)
            # deps install failing -> original failure returned
            r = fn(self._h(), tmp, [sys.executable, "-c", "print('No module named q');raise SystemExit(1)"])
            self.assertFalse(r["ok"])
            self.assertEqual(r["rc"], 1)

    def test_errors(self):
        fn = pkg_fn("gama_core.tools.code_verify_run", "_code_verify_run")
        with tempfile.TemporaryDirectory() as tmp:
            r = fn(self._h(), tmp, ["/nonexistent/bin-xyz"])
            self.assertEqual((r["ok"], r["rc"]), (False, -1))
            self.assertTrue(r["out"].startswith("verify greska"))
            r = fn(self._h(), tmp, [sys.executable, "-c", "import time;time.sleep(5)"], timeout=1)
            self.assertEqual(r["rc"], -1)
            r = fn(self._h(), tmp, [sys.executable, "-c", "pass"], timeout="bad")
            self.assertEqual(r["rc"], -1)


class TestCompactActiveWork(unittest.TestCase):
    def _h(self, **kw):
        d = dict(_ACTIVE_SUBS={}, _ACTIVE_SUBS_LOCK=threading.Lock(), _BG_JOBS={}, _BG_LOCK=threading.Lock(),
                 _BG_SUBS={}, _BG_SUBS_LOCK=threading.Lock(), _PROCS={}, _PROCS_LOCK=threading.Lock(),
                 _nt_proc_state=lambda v: v.get("state", "running"), job_list=lambda: {"jobs": []})
        d.update(kw)
        return NS(**d)

    def test_empty(self):
        fn = pkg_fn("gama_core.runtime.compact_active_work", "_compact_active_work")
        self.assertEqual(fn(self._h(), None), {"subagents": [], "jobs": [], "processes": []})

    def test_collects_and_dedups(self):
        fn = pkg_fn("gama_core.runtime.compact_active_work", "_compact_active_work")
        h = self._h(job_list=lambda: {"jobs": [
            {"id": "j1", "sid": "S", "status": "queued", "preview": "p" * 200},
            {"id": "c1", "sid": "S", "status": "running"},
            {"id": "jx", "sid": "other", "status": "running"},
            {"id": "jd", "sid": "S", "status": "done"}]})
        h._ACTIVE_SUBS["a"] = {"parent_sid": "S", "status": "running", "bg_id": "B1", "sub_sid": "ss1",
                               "role": "r", "description": "d" * 300}
        h._ACTIVE_SUBS["b"] = {"parent_sid": "S", "status": "done"}
        h._BG_SUBS["B1"] = {"parent_sid": "S", "status": "running", "sub_sid": "ss1"}  # dup
        h._BG_SUBS["B2"] = {"parent_sid": "S", "status": "running", "sub_sid": "ss2"}
        h._BG_SUBS["B3"] = {"parent_sid": "Z", "status": "running"}
        h._BG_JOBS["c1"] = {"sid": "S", "state": "running"}
        h._PROCS[11] = {"sid": "S", "cmd": "x" * 300, "persistent": 1}
        h._PROCS[12] = {"sid": "S", "state": "exited"}
        h._PROCS[13] = {"sid": "Q"}
        r = fn(h, "S")
        self.assertEqual([(s["id"], s["kind"]) for s in r["subagents"]], [("B1", "subagent"), ("B2", "subagent_bg")])
        self.assertEqual(len(r["subagents"][0]["description"]), 120)
        self.assertEqual([(j["id"], j["kind"]) for j in r["jobs"]], [("c1", "chat"), ("j1", "job")])
        self.assertEqual(len(r["jobs"][1]["preview"]), 100)
        self.assertEqual(r["processes"], [{"pid": 11, "cmd": "x" * 160, "persistent": True}])

    def test_caps_and_failures(self):
        fn = pkg_fn("gama_core.runtime.compact_active_work", "_compact_active_work")
        h = self._h()
        for i in range(30):
            h._BG_SUBS["b%d" % i] = {"parent_sid": "S", "status": "running"}
        self.assertEqual(len(fn(h, "S")["subagents"]), 20)
        h = self._h(job_list=mock.Mock(side_effect=RuntimeError("x")))
        self.assertEqual(fn(h, "S")["jobs"], [])


class TestCompactArchiveAdd(unittest.TestCase):
    def _h(self, d):
        self.wr = []

        def uow(fp, data):
            self.wr.append(fp)
            with open(fp, "w") as f:
                f.write(data)
        return NS(_CK_ARCH=d, _undo_open_write=uow, json=json, os=os, time=time)

    def test_add_filter_and_cap(self):
        fn = pkg_fn("gama_core.runtime.compact_archive_add", "_compact_archive_add")
        with tempfile.TemporaryDirectory() as tmp:
            d = os.path.join(tmp, "arch")
            h = self._h(d)
            self.assertEqual(fn(h, "s", []), 0)
            self.assertEqual(fn(h, "s", [{"role": "bogus"}, "str", {"role": "user"}][:2]), 0)
            n = fn(h, "s", [{"role": "user", "content": "hi" * 3000}, {"role": "tool"}, {"role": "x"}])
            self.assertEqual(n, 2)
            fp = self.wr[-1]
            self.assertTrue(fp.startswith(d) and fp.endswith(".jsonl"))
            self.assertEqual(len(os.path.basename(fp)), 24 + 6)
            lines = open(fp).read().splitlines()
            self.assertEqual(len(json.loads(lines[0])["content"]), 4000)
            self.assertEqual(json.loads(lines[1])["content"], "")
            fn(h, "s", [{"role": "assistant", "content": "a"}] * 450)
            self.assertEqual(len(open(fp).read().splitlines()), 400)
            fn(h, "other", [{"role": "user", "content": "q"}])
            self.assertNotEqual(self.wr[-1], fp)

    def test_write_failure_returns_zero(self):
        fn = pkg_fn("gama_core.runtime.compact_archive_add", "_compact_archive_add")
        with tempfile.TemporaryDirectory() as tmp:
            h = self._h(tmp)
            h._undo_open_write = mock.Mock(side_effect=OSError("ro"))
            self.assertEqual(fn(h, "s", [{"role": "user", "content": "x"}]), 0)


class TestConvMemAddTurn(unittest.TestCase):
    def _h(self, tmp, enabled=True, skip=False):
        self.turns = {}
        self.seq = [0]
        return NS(_CONV_MEM_FILE=os.path.join(tmp, "m", "conv.jsonl"), _CONV_MEM_LOCK=threading.Lock(),
                  _CONV_MEM_SEQ=self.seq, _CONV_MEM_TURNS=self.turns,
                  _conv_mem_clean=lambda s, n: str(s or "").strip()[:n], _conv_mem_enabled=lambda: enabled,
                  _conv_mem_ensure=lambda: None, _conv_mem_key=lambda sid, t: "%s|%s" % (sid, t),
                  _conv_mem_skip_sid=lambda s: skip, json=json, os=os, time=time)

    def test_append_and_topic_model_preserved(self):
        fn = pkg_fn("gama_core.memory.conv_mem_add_turn", "_conv_mem_add_turn")
        with tempfile.TemporaryDirectory() as tmp:
            h = self._h(tmp)
            fn(h, "s1", "hello", "world", model="m1")
            self.assertEqual(self.seq[0], 1)
            rec = self.turns["s1|hello"]
            self.assertEqual((rec["u"], rec["a"], rec["topic"], rec["model"]), ("hello", "world", "hello", "m1"))
            self.assertEqual(os.stat(h._CONV_MEM_FILE).st_mode & 0o777, 0o600)
            fn(h, "s1", "hello", "again")
            rec2 = self.turns["s1|hello"]
            self.assertEqual((rec2["seq"], rec2["model"], rec2["a"]), (2, "m1", "again"))
            self.assertEqual(len(open(h._CONV_MEM_FILE).read().splitlines()), 2)

    def test_skips(self):
        fn = pkg_fn("gama_core.memory.conv_mem_add_turn", "_conv_mem_add_turn")
        with tempfile.TemporaryDirectory() as tmp:
            for h in (self._h(tmp, enabled=False), self._h(tmp, skip=True), self._h(tmp)):
                self.assertIsNone(fn(h, "s", "u", "   "))
                self.assertEqual(self.turns, {})
            fn(self._h(tmp, enabled=False), "s", "u", "a")
            fn(self._h(tmp, skip=True), "s", "u", "a")
            self.assertEqual(self.seq[0], 0)
            self.assertFalse(os.path.exists(os.path.join(tmp, "m")))

    def test_empty_user_uses_answer_key_and_write_error_swallowed(self):
        fn = pkg_fn("gama_core.memory.conv_mem_add_turn", "_conv_mem_add_turn")
        with tempfile.TemporaryDirectory() as tmp:
            h = self._h(tmp)
            fn(h, None, "", "ans")
            self.assertIn("|ans", self.turns)
            blocker = os.path.join(tmp, "blk")
            open(blocker, "w").close()
            h._CONV_MEM_FILE = os.path.join(blocker, "x", "c.jsonl")
            fn(h, "s", "u", "a")  # makedirs fails, swallowed, turn still recorded
            self.assertIn("s|u", self.turns)


class TestCtEnd(unittest.TestCase):
    def _h(self, max_bytes=10 ** 6):
        self.manifests = []
        self.index = []
        self.prune = mock.Mock()
        return NS(_CHANGES_LOCK=threading.Lock(), _ct_index_put=self.index.append, _ct_iso=lambda ts: "ISO%s" % ts,
                  _ct_max_bytes=lambda: max_bytes, _ct_prune=self.prune, _ct_shutil=shutil,
                  _ct_write_manifest=lambda i, m: self.manifests.append((i, m)), _sha256_file=sha, os=os)

    def test_none_for_empty_and_bad(self):
        fn = pkg_fn("gama_core.storage.ct_end", "_ct_end")
        self.assertIsNone(fn(self._h(), None))
        self.assertIsNone(fn(self._h(), {}))
        self.assertIsNone(fn(self._h(), {"id": "c"}))  # missing dir -> swallowed

    def test_changed_file_indexed(self):
        fn = pkg_fn("gama_core.storage.ct_end", "_ct_end")
        with tempfile.TemporaryDirectory() as tmp:
            f = os.path.join(tmp, "a.txt")
            open(f, "w").write("new")
            ch = {"id": "c1", "ts": 5, "sid": "s", "tool": "edit", "dir": os.path.join(tmp, "chg"),
                  "files": [{"path": f, "before_sha": "old"}, {"path": ""}, {"path": os.path.join(tmp, "gone"), "before_sha": None}]}
            h = self._h()
            m = fn(h, ch)
            self.assertEqual((m["status"], m["ok"], m["changed"], m["n_files"], m["ts_iso"]), ("pending", True, 1, 3, "ISO5"))
            rec = ch["files"][0]
            self.assertEqual(rec["after_sha"], sha(f))
            self.assertEqual(open(rec["after_path"]).read(), "new")
            self.assertTrue(os.path.basename(rec["after_path"]).startswith("00_a.txt"))
            self.assertEqual(len(self.index), 1)
            self.prune.assert_called_once()

    def test_failed_unchanged_not_indexed_and_too_big(self):
        fn = pkg_fn("gama_core.storage.ct_end", "_ct_end")
        with tempfile.TemporaryDirectory() as tmp:
            f = os.path.join(tmp, "a.txt")
            open(f, "w").write("same")
            ch = {"id": "c2", "ts": 1, "dir": os.path.join(tmp, "c"), "files": [{"path": f, "before_sha": sha(f)}]}
            h = self._h()
            m = fn(h, ch, ok=False)
            self.assertEqual((m["status"], m["ok"], m["changed"]), ("failed", False, 0))
            self.assertEqual(self.index, [])
            self.assertEqual(len(self.manifests), 1)
            ch = {"id": "c3", "ts": 1, "dir": os.path.join(tmp, "d"), "files": [{"path": f, "before_sha": "x"}]}
            h = self._h(max_bytes=2)
            m = fn(h, ch, ok=False)
            self.assertEqual(ch["files"][0]["too_big"], 4)
            self.assertNotIn("after_path", ch["files"][0])
            self.assertEqual(m["changed"], 1)
            self.assertEqual(len(self.index), 1)  # changed -> indexed even if not ok


class TestCtRestore(unittest.TestCase):
    def _h(self, root):
        def safe(p):
            p = os.path.realpath(str(p))
            return p if p.startswith(os.path.realpath(root) + os.sep) else None
        return NS(_ct_max_bytes=lambda: 5 * 1024 * 1024, _ct_safe_path=safe, _ct_shutil=shutil,
                  _sha256_file=sha, os=os)

    def test_empty_and_filtered(self):
        fn = pkg_fn("gama_core.storage.ct_restore", "_ct_restore")
        with tempfile.TemporaryDirectory() as tmp:
            for items in (None, [], ["x", {"nopath": 1}]):
                self.assertEqual(fn(self._h(tmp), items),
                                 {"ok": True, "conflict": False, "restored": [], "removed": [], "conflicts": []})

    def test_restore_existing_and_remove_new(self):
        fn = pkg_fn("gama_core.storage.ct_restore", "_ct_restore")
        with tempfile.TemporaryDirectory() as tmp:
            tmp = os.path.realpath(tmp)
            f, g, bk = (os.path.join(tmp, n) for n in ("f.txt", "g.txt", "bk"))
            open(bk, "w").write("orig")
            open(f, "w").write("changed")
            open(g, "w").write("created")
            items = [{"path": f, "existed": True, "before_path": bk, "before_sha": sha(bk), "after_sha": sha(f)},
                     {"path": g, "existed": False, "after_sha": sha(g)}]
            r = fn(self._h(tmp), items)
            self.assertTrue(r["ok"])
            self.assertEqual(r["restored"], [f])
            self.assertEqual(r["removed"], [g])
            self.assertEqual(open(f).read(), "orig")
            self.assertFalse(os.path.exists(g))

    def test_conflicts(self):
        fn = pkg_fn("gama_core.storage.ct_restore", "_ct_restore")
        with tempfile.TemporaryDirectory() as tmp:
            tmp = os.path.realpath(tmp)
            f = os.path.join(tmp, "f.txt")
            open(f, "w").write("now")
            h = self._h(tmp)
            r = fn(h, [{"path": f, "existed": True, "after_sha": "different"}])
            self.assertTrue(r["conflict"] and not r["ok"])
            self.assertEqual(r["conflicts"][0]["reason"], "file changed after the change")
            self.assertEqual(r["conflicts"][0]["sha_expected"], "different")
            self.assertEqual(open(f).read(), "now")
            r = fn(h, [{"path": "/etc/passwd", "after_sha": "x"}])
            self.assertEqual(r["conflicts"][0]["reason"], "path not allowed")
            r = fn(h, [{"path": f, "too_big": 9 * 1024 * 1024}])
            self.assertIn("undo not saved (file >5 MB)", r["conflicts"][0]["reason"])
            # missing file with matching None sha and existed -> missing backup conflict
            ghost = os.path.join(tmp, "ghost")
            r = fn(h, [{"path": ghost, "existed": True, "after_sha": None, "before_path": None}])
            self.assertEqual(r["conflicts"][0]["reason"], "before backup nedostaje")
            self.assertFalse(r["ok"])
            r = fn(h, [{"path": f, "existed": True, "after_sha": sha(f), "too_big": 1, "before_path": None}])
            self.assertIn("nije snimljen", r["conflicts"][0]["reason"])

    def test_sha_mismatch_after_revert(self):
        fn = pkg_fn("gama_core.storage.ct_restore", "_ct_restore")
        with tempfile.TemporaryDirectory() as tmp:
            tmp = os.path.realpath(tmp)
            f, bk = os.path.join(tmp, "f"), os.path.join(tmp, "bk")
            open(f, "w").write("x")
            open(bk, "w").write("y")
            r = fn(self._h(tmp), [{"path": f, "existed": True, "before_path": bk,
                                   "before_sha": "wrong", "after_sha": sha(f)}])
            self.assertFalse(r["ok"])
            self.assertEqual(r["conflicts"][0]["reason"], "sha after revert does not match")
            self.assertEqual(r["restored"], [])


if __name__ == "__main__":
    unittest.main()
