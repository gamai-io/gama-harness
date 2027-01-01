"""Batch 116 group B: wrapper forwarding (static AST) + package function behavior with fakes/temp dirs.

No network, DB, mail or destructive operations.
"""
import ast
import base64
import inspect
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

SPECS = [
    ("_verify_branch", "gama_core.agent.verify_branch"),
    ("_view_gate", "gama_core.validation.view_gate"),
    ("_vision_gemini_openai", "gama_core.media.vision_gemini_openai"),
    ("_window_control", "gama_core.integrations.window_control"),
    ("_word_count_fix", "gama_core.text.word_count_fix"),
    ("_work_keep_note", "gama_core.memory.work_keep_note"),
    ("_work_note_add", "gama_core.memory.work_note_add"),
    ("_working_set", "gama_core.sessions.working_set"),
    ("business_router", "gama_core.business.business_router"),
    ("file_get", "gama_core.tools.file_get"),
    ("fleet_summary", "gama_core.integrations.fleet_summary"),
    ("usage_stats", "gama_core.runtime.usage_stats"),
    ("wa_send_file", "gama_core.integrations.wa_send_file"),
    ("swarm", "gama_core.agent.swarm"),
    ("tool_code", "gama_core.tools.tool_code"),
]

NODEF = inspect.Parameter.empty

EXPECTED_SIGS = {
    "_verify_branch": [("harness", NODEF), ("node", NODEF), ("cmd", NODEF), ("res", NODEF), ("pre", None)],
    "_view_gate": [("harness", NODEF), ("name", NODEF), ("args", NODEF)],
    "_vision_gemini_openai": [("harness", NODEF), ("prompt", NODEF), ("b64", NODEF)],
    "_window_control": [("harness", NODEF), ("op", NODEF), ("title", ""), ("node", "")],
    "_word_count_fix": [("harness", NODEF), ("text", NODEF), ("out", NODEF)],
    "_work_keep_note": [("harness", NODEF), ("cmd", NODEF), ("cwd", NODEF)],
    "_work_note_add": [("harness", NODEF), ("sid", NODEF), ("text", NODEF)],
    "_working_set": [("harness", NODEF), ("sid", NODEF)],
    "business_router": [("harness", NODEF), ("text", NODEF)],
    "file_get": [("harness", NODEF), ("node", NODEF), ("remote_path", NODEF), ("max_txt", 200000)],
    "fleet_summary": [("harness", NODEF)],
    "usage_stats": [("harness", NODEF), ("args", NODEF)],
    "wa_send_file": [("harness", NODEF), ("path", None), ("number", None), ("caption", None)],
    "swarm": [("harness", NODEF), ("goal", NODEF), ("agents", 8)],
    "tool_code": [("harness", NODEF), ("prompt", NODEF), ("node", "server"), ("model", ""), ("timeout", 900)],
}


def pkg_fn(modname, fname):
    return getattr(import_module(modname), fname)


def sig(fn):
    return [(p.name, p.default) for p in inspect.signature(fn).parameters.values()]


def H(**kw):
    return types.SimpleNamespace(**kw)


def harness_func(name):
    for node in HARNESS_TREE.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    return None


F = {name: pkg_fn(mod, name) for name, mod in SPECS}


class TestWrappers(unittest.TestCase):
    def test_import_line_present(self):
        for name, mod in SPECS:
            with self.subTest(name=name):
                pat = r"^from %s import %s as %s_core$" % (re.escape(mod), re.escape(name), re.escape(name))
                self.assertRegex(HARNESS_SRC, re.compile(pat, re.M))

    def test_wrapper_forwards_harness_module(self):
        for name, _mod in SPECS:
            with self.subTest(name=name):
                fn = harness_func(name)
                self.assertIsNotNone(fn, name)
                body = [n for n in fn.body
                        if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))]
                self.assertEqual(len(body), 1)
                self.assertIsInstance(body[0], ast.Return)
                call = body[0].value
                self.assertIsInstance(call, ast.Call)
                self.assertEqual(call.func.id, name + "_core")
                self.assertEqual(ast.unparse(call.args[0]), "sys.modules[__name__]")
                self.assertEqual([a.arg for a in fn.args.args], [p[0] for p in EXPECTED_SIGS[name]][1:])

    def test_wrapper_defaults_preserved(self):
        for name, _mod in SPECS:
            with self.subTest(name=name):
                fn = harness_func(name)
                pkg_defaults = [p[1] for p in EXPECTED_SIGS[name][1:] if p[1] is not NODEF]
                self.assertEqual([ast.literal_eval(d) for d in fn.args.defaults], pkg_defaults)

    def test_package_signatures(self):
        for name, mod in SPECS:
            with self.subTest(name=name):
                fn = F[name]
                self.assertEqual(sig(fn), EXPECTED_SIGS[name])
                self.assertEqual(fn.__module__, mod)


class TestBadHarnessEagerAttributeError(unittest.TestCase):
    def test_eager_attribute_error(self):
        calls = {
            "_verify_branch": ("n", "c", {}),
            "_view_gate": ("run", {}),
            "_vision_gemini_openai": ("p", "b"),
            "_window_control": ("list",),
            "_word_count_fix": ("t", {}),
            "_work_keep_note": ("c", "/"),
            "_work_note_add": ("s", "t"),
            "_working_set": ("s",),
            "business_router": ("t",),
            "file_get": ("n", "/p"),
            "fleet_summary": (),
            "usage_stats": ({},),
            "wa_send_file": (),
            "swarm": ("g",),
            "tool_code": ("p",),
        }
        for name, _mod in SPECS:
            with self.subTest(name=name):
                with self.assertRaises(AttributeError):
                    F[name](H(), *calls[name])


# ---------------------------------------------------------------- _verify_branch
class TestVerifyBranch(unittest.TestCase):
    def mk(self, titles_seq):
        seq = list(titles_seq)
        sleeps = []

        def node_titles(node):
            return seq.pop(0) if len(seq) > 1 else seq[0]
        return H(APP_ALIASES={"firefox": ["firefox", "mozilla"]}, GUI_VERBS=("open", "start"),
                 _folda=lambda s: s, _node_titles=node_titles,
                 time=types.SimpleNamespace(sleep=lambda s: sleeps.append(s)), sleeps=sleeps)

    def test_passthrough(self):
        h = self.mk([[]])
        f = F["_verify_branch"]
        self.assertEqual(f(h, "n", "open x", "str"), "str")
        r = {"ok": False}
        self.assertIs(f(h, "n", "open x", r), r)
        r = {"ok": True}
        self.assertIs(f(h, "n", "ls", r), r)
        self.assertIs(f(h, "n", None, r), r)

    def test_opened(self):
        h = self.mk([[]])
        r = F["_verify_branch"](h, "n", "open x", {"ok": True, "opened": True})
        self.assertTrue(r["verified"])
        self.assertEqual(r["verify_windows"], [])

    def test_alias_verified(self):
        h = self.mk([["Mozilla Window"]])
        r = F["_verify_branch"](h, "n", "Open firefox", {"ok": True})
        self.assertTrue(r["verified"])
        self.assertEqual(r["verify_windows"], ["Mozilla Window"])
        self.assertEqual(h.sleeps, [])

    def test_not_verified_two_attempts(self):
        h = self.mk([["other"]])
        r = F["_verify_branch"](h, "n", "open firefox", {"ok": True})
        self.assertFalse(r["verified"])
        self.assertEqual(h.sleeps, [0.3, 0.3])

    def test_pre_new_window_and_truncate(self):
        titles = ["t%d" % i for i in range(12)]
        h = self.mk([titles])
        r = F["_verify_branch"](h, "n", "open zzz", {"ok": True}, pre=["t0"])
        self.assertTrue(r["verified"])
        self.assertEqual(len(r["verify_windows"]), 8)

    def test_no_token_any_title(self):
        h = self.mk([["a"]])
        r = F["_verify_branch"](h, "n", "open", {"ok": True})
        self.assertTrue(r["verified"])


# ---------------------------------------------------------------- _view_gate
class TestViewGate(unittest.TestCase):
    def mk(self, read_full):
        logs = []
        return H(_READ_FULL=read_full, _VIEW_CMDS={"cat", "less", "more"},
                 _cur_sid_any=lambda: "s1", _cwd_effective=lambda: "/w", log=logs.append, os=os, logs=logs)

    def test_blocked_soft(self):
        h = self.mk({("s1", "/w/a.py")})
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("GAMA_VIEW_GATE", None)
            os.environ.pop("GAMA_VIEW_GATE_SOFT", None)
            r = F["_view_gate"](h, "run", {"cmd": "cat a.py"})
        self.assertTrue(r["ok"])
        self.assertEqual(r["blocked"], "view_gate")
        self.assertTrue(r["skipped"])
        self.assertEqual(len(h.logs), 1)

    def test_blocked_hard(self):
        h = self.mk({("s1", "/w/a.py")})
        with mock.patch.dict(os.environ, {"GAMA_VIEW_GATE_SOFT": "off"}):
            os.environ.pop("GAMA_VIEW_GATE", None)
            r = F["_view_gate"](h, "shell", {"command": "less a.py"})
        self.assertFalse(r["ok"])
        self.assertIn("err", r)

    def test_cwd_arg_and_absolute(self):
        h = self.mk({("s1", "/x/b.txt")})
        with mock.patch.dict(os.environ, {}):
            os.environ.pop("GAMA_VIEW_GATE", None)
            self.assertIsNotNone(F["_view_gate"](h, "bash", {"cmd": "cat b.txt", "cwd": "/x"}))
            self.assertIsNotNone(F["_view_gate"](h, "bash", {"cmd": "cat /x/b.txt"}))

    def test_none_cases(self):
        h = self.mk({("s1", "/w/a.py")})
        f = F["_view_gate"]
        with mock.patch.dict(os.environ, {}):
            os.environ.pop("GAMA_VIEW_GATE", None)
            self.assertIsNone(f(h, "fs_read", {"cmd": "cat a.py"}))
            self.assertIsNone(f(h, "run", {"cmd": "cat a.py | head"}))
            self.assertIsNone(f(h, "run", {"cmd": "cat a.py b.py"}))
            self.assertIsNone(f(h, "run", {"cmd": "grep x a.py"}))
            self.assertIsNone(f(h, "run", {"cmd": "cat other.py"}))
            self.assertIsNone(f(h, "run", {}))
            self.assertIsNone(f(h, "run", None))
            self.assertIsNone(f(h, "run", {"cmd": "cat 'unterminated"}))
        with mock.patch.dict(os.environ, {"GAMA_VIEW_GATE": "0"}):
            self.assertIsNone(f(h, "run", {"cmd": "cat a.py"}))


# ---------------------------------------------------------------- _vision_gemini_openai
class FakeResp:
    def __init__(self, j=None):
        self._j = j

    def json(self):
        if isinstance(self._j, Exception):
            raise self._j
        return self._j


class TestVision(unittest.TestCase):
    def mk(self, requests, config=None):
        logs = []
        return H(CONFIG=config or {}, _vision_text=lambda j: (j or {}).get("t", ""), log=logs.append,
                 os=os, requests=requests, time=types.SimpleNamespace(time=lambda: 1.0), logs=logs)

    def test_guards(self):
        f = F["_vision_gemini_openai"]
        self.assertEqual(f(self.mk(None), "p", "abc"), {})
        self.assertEqual(f(self.mk(object()), "p", ""), {})
        with mock.patch.dict(os.environ, {}):
            os.environ.pop("GEMINI_API_KEY", None)
            self.assertEqual(f(self.mk(object()), "p", "abc"), {})

    def test_success_and_mime(self):
        calls = []

        def post(url, json=None, headers=None, timeout=None):
            calls.append((url, json, headers, timeout))
            return FakeResp({"t": "hello"})
        h = self.mk(types.SimpleNamespace(post=post), config={"gemini_key": "K"})
        with mock.patch.dict(os.environ, {}):
            os.environ.pop("GEMINI_API_KEY", None)
            os.environ.pop("GAMA_VISION_GEMINI_MODEL", None)
            os.environ.pop("GAMA_VISION_GEMINI_TIMEOUT", None)
            r = F["_vision_gemini_openai"](h, "p", "data:image/png;base64,/9j/AAAA")
        self.assertTrue(r["ok"])
        self.assertEqual(r["message"]["content"], "hello")
        self.assertEqual(r["via"], "gemini-openai-gemini-flash-latest")
        self.assertEqual(calls[0][2]["Authorization"], "Bearer K")
        self.assertEqual(calls[0][3], 8.0)
        self.assertEqual(calls[0][1]["messages"][0]["content"][1]["image_url"]["url"],
                         "data:image/jpeg;base64,/9j/AAAA")

    def test_fallback_model_then_fail(self):
        models = []

        def post(url, json=None, headers=None, timeout=None):
            models.append(json["model"])
            if len(models) == 1:
                raise RuntimeError("boom")
            return FakeResp(ValueError("bad"))
        h = self.mk(types.SimpleNamespace(post=post))
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k"}):
            os.environ.pop("GAMA_VISION_GEMINI_MODEL", None)
            r = F["_vision_gemini_openai"](h, "p", "AAAA")
        self.assertEqual(r, {})
        self.assertEqual(models, ["gemini-flash-latest", "gemini-3-flash-preview"])
        self.assertTrue(any("fallback" in x for x in h.logs))

    def test_bad_timeout_env_logs(self):
        h = self.mk(object())
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k", "GAMA_VISION_GEMINI_TIMEOUT": "abc"}):
            self.assertEqual(F["_vision_gemini_openai"](h, "p", "AAAA"), {})
        self.assertTrue(any("greska" in x for x in h.logs))


# ---------------------------------------------------------------- _window_control
class TestWindowControl(unittest.TestCase):
    def mk(self, local_out=None, remote=False):
        self.fleet_calls = []
        self.local_calls = []

        def local(op, t=""):
            self.local_calls.append((op, t))
            return local_out or {"ok": True, "out": "1|Term\n2|\n3|Editor\nnopipe"}

        def fleet(n, cmd, timeout=None):
            self.fleet_calls.append((n, cmd, timeout))
            return {"ok": True, "remote": True}
        h = H(_canon_node_name=lambda n: n, _is_local_target=lambda n: not remote,
              _window_local=local, fleet_hc=fleet, time=types.SimpleNamespace(sleep=lambda s: None))
        h._window_control = lambda op, title="", node="": F["_window_control"](h, op, title, node)
        return h

    def test_list_local(self):
        r = F["_window_control"](self.mk(), "LIST")
        self.assertEqual(r["windows"], [{"id": "1", "title": "Term"}, {"id": "3", "title": "Editor"}])
        self.assertEqual(r["node"], "local")

    def test_list_remote(self):
        h = self.mk(remote=True)
        r = F["_window_control"](h, "list", node="n1")
        self.assertTrue(r["remote"])
        self.assertEqual(self.fleet_calls, [("n1", "windows", 60)])

    def test_title_required(self):
        r = F["_window_control"](self.mk(), "focus", "  ")
        self.assertEqual(r["ok"], False)
        self.assertIn("obavezan", r["err"])

    def test_open_local(self):
        h = self.mk()
        r = F["_window_control"](h, "open", "calc")
        self.assertTrue(r["ok"])
        self.assertEqual(len(r["windows"]), 2)
        self.assertEqual(self.local_calls[0], ("open", "calc"))

    def test_other_op_local_and_remote(self):
        h = self.mk({"ok": False, "out": "x" * 400, "err": "e"})
        r = F["_window_control"](h, "Close", "w")
        self.assertFalse(r["ok"])
        self.assertEqual(r["op"], "close")
        self.assertEqual(len(r["out"]), 300)
        h = self.mk(remote=True)
        F["_window_control"](h, "close", "w", "n")
        self.assertEqual(self.fleet_calls[0][1], "close w")
        F["_window_control"](h, "open", "w", "n")
        self.assertEqual(self.fleet_calls[1][1], "open w")

    def test_exception(self):
        h = self.mk()
        h._window_local = mock.Mock(side_effect=RuntimeError("bum"))
        r = F["_window_control"](h, "focus", "w")
        self.assertFalse(r["ok"])
        self.assertIn("window: bum", r["err"])


# ---------------------------------------------------------------- _word_count_fix
class TestWordCountFix(unittest.TestCase):
    def mk(self, target, reply):
        logs = []
        self.llm_calls = []

        def llm(msgs, **kw):
            self.llm_calls.append((msgs, kw))
            return {"message": {"content": reply}}
        return H(_re=re, re=re, _sane_model=lambda m: "M:" + m, _word_target=lambda t: target,
                 llm_chat=llm, log=logs.append, os=os, logs=logs)

    def test_noop_cases(self):
        f = F["_word_count_fix"]
        h = self.mk(3, "x")
        self.assertEqual(f(h, "t", "str"), "str")
        out = {"say": "a b c"}
        self.assertIs(f(h, "t", out), out)
        self.assertNotIn("word_fix", out)
        self.assertEqual(self.llm_calls, [])
        h = self.mk(0, "x")
        f(h, "t", {"say": "a"})
        self.assertEqual(self.llm_calls, [])

    def test_rewrite(self):
        h = self.mk(2, "  nova recenica  ")
        with mock.patch.dict(os.environ, {}):
            os.environ.pop("GAMA_EXPLAIN_MODEL", None)
            r = F["_word_count_fix"](h, "t", {"say": "nova stara recenica"})
        self.assertEqual(r["say"], "nova recenica")
        self.assertEqual(r["word_fix"], 2)
        self.assertEqual(self.llm_calls[0][1]["model"], "M:deepseek/deepseek-flash")

    def test_sanity_reject(self):
        h = self.mk(2, "zzzz yyyy")
        r = F["_word_count_fix"](h, "t", {"say": "nova stara recenica"})
        self.assertEqual(r["say"], "nova stara recenica")
        self.assertNotIn("word_fix", r)
        self.assertTrue(any("SANITY" in x for x in h.logs))

    def test_empty_reply_and_exception(self):
        h = self.mk(2, "")
        out = {"say": "a b c"}
        self.assertEqual(F["_word_count_fix"](h, "t", out)["say"], "a b c")
        h.llm_chat = mock.Mock(side_effect=RuntimeError)
        self.assertIs(F["_word_count_fix"](h, "t", out), out)


# ---------------------------------------------------------------- _work_keep_note
class TestWorkKeepNote(unittest.TestCase):
    def mk(self, sid, keep_dir):
        logs = []
        return H(_CUR_SID_V=types.SimpleNamespace(get=lambda: sid), _KEEP_DIR=keep_dir,
                 _KEEP_TLS=threading.local(), _RE_REVERT=re.compile(r"git checkout -- (.+)$"),
                 log=logs.append, os=os, logs=logs)

    def test_saves_files(self):
        with tempfile.TemporaryDirectory() as d:
            keep = os.path.join(d, "keep")
            with open(os.path.join(d, "a.txt"), "wb") as f:
                f.write(b"DATA")
            h = self.mk("swe-1", keep)
            F["_work_keep_note"](h, "git checkout -- a.txt missing.txt -x .", d)
            dst = os.path.join(keep, "swe-1", "1", "a.txt.keep")
            with open(dst, "rb") as f:
                self.assertEqual(f.read(), b"DATA")
            self.assertEqual(len(os.listdir(os.path.join(keep, "swe-1", "1"))), 1)
            self.assertEqual(len(h.logs), 1)
            F["_work_keep_note"](h, "git checkout -- a.txt", d)
            self.assertTrue(os.path.exists(os.path.join(keep, "swe-1", "2", "a.txt.keep")))

    def test_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            keep = os.path.join(d, "keep")
            for sid, cmd in (("chat-1", "git checkout -- a"), ("swe-1", "ls"), (None, "git checkout -- a")):
                h = self.mk(sid, keep)
                self.assertIsNone(F["_work_keep_note"](h, cmd, d))
            self.assertFalse(os.path.exists(keep))

    def test_max_8(self):
        with tempfile.TemporaryDirectory() as d:
            names = ["f%d" % i for i in range(10)]
            for n in names:
                open(os.path.join(d, n), "w").close()
            h = self.mk("swe-2", os.path.join(d, "k"))
            F["_work_keep_note"](h, "git checkout -- " + " ".join(names), d)
            self.assertEqual(len(os.listdir(os.path.join(d, "k", "swe-2", "1"))), 8)


# ---------------------------------------------------------------- _work_note_add
class TestWorkNoteAdd(unittest.TestCase):
    def mk(self, live=None):
        return H(_LIVE_LOCK=threading.Lock(), _LIVE_TURNS=live if live is not None else {},
                 _WORK_NOTES_BY_SID={}, _WORK_NOTES_LOCK=threading.Lock(), _re=re,
                 _secret_scrub=lambda s: s.replace("SECRET", "***"),
                 time=types.SimpleNamespace(time=lambda: 42.0))

    def test_add_normalize_scrub_dedupe(self):
        h = self.mk()
        f = F["_work_note_add"]
        f(h, "s", "  hello   SECRET\nworld ")
        f(h, "s", "hello *** world")
        self.assertEqual(h._WORK_NOTES_BY_SID["s"], ["hello *** world"])
        f(h, "s", "x" * 3000)
        self.assertEqual(len(h._WORK_NOTES_BY_SID["s"][1]), 2000)

    def test_empty_ignored(self):
        h = self.mk()
        F["_work_note_add"](h, "s", "   ")
        F["_work_note_add"](h, "s", None)
        self.assertEqual(h._WORK_NOTES_BY_SID, {})

    def test_cap_24(self):
        h = self.mk()
        for i in range(30):
            F["_work_note_add"](h, None, "n%d" % i)
        arr = h._WORK_NOTES_BY_SID[""]
        self.assertEqual(len(arr), 24)
        self.assertEqual(arr[-1], "n29")
        self.assertEqual(arr[0], "n6")

    def test_live_notes(self):
        live = {"s": {}, "t": {"notes": "bad"}}
        h = self.mk(live)
        F["_work_note_add"](h, "s", "a")
        F["_work_note_add"](h, "s", "b")
        F["_work_note_add"](h, "t", "c")
        self.assertEqual(live["s"]["notes"], ["a", "b"])
        self.assertEqual(live["s"]["updated"], 42.0)
        self.assertEqual(live["t"]["notes"], ["c"])

    def test_scrub_exception_tolerated(self):
        h = self.mk()
        h._secret_scrub = mock.Mock(side_effect=RuntimeError)
        F["_work_note_add"](h, "s", "keep")
        self.assertEqual(h._WORK_NOTES_BY_SID["s"], ["keep"])


# ---------------------------------------------------------------- _working_set
class TestWorkingSet(unittest.TestCase):
    def mk(self, **over):
        j = types.SimpleNamespace(lock=threading.Lock(), items=[
            {"sid": "s", "path": "/a/x.py"}, {"sid": "other", "path": "/a/y.py"},
            {"sid": "", "path": "/a/z.py"}, {"sid": "s", "path": "/a/x.py"}])
        kw = dict(_EDIT_JOURNAL=j, _LAST_TEST={"s": {"cmd": "pytest", "ok": False, "rc": 1}},
                  _LAST_TEST_LOCK=threading.Lock(),
                  _PENDING_EDITS={"1": {"sid": "s", "path": "/p/q.py"}, "2": {"sid": "o", "path": "/p/r.py"}},
                  _PENDING_LOCK=threading.Lock(),
                  _todo_read=lambda sid: {"items": [{"done": True, "text": "a"}, {"text": "b"}]}, os=os)
        kw.update(over)
        return H(**kw)

    def test_full(self):
        lines = F["_working_set"](self.mk(), "s").split("\n")
        self.assertEqual(lines[0], "Izmijenjeni fajlovi: x.py, z.py")
        self.assertEqual(lines[1], "Zadnji test: pytest -> FAIL (rc=1)")
        self.assertEqual(lines[2], "Todo: [x] a; [ ] b")
        self.assertEqual(lines[3], "Ceka odobrenje: q.py")

    def test_empty_sid_includes_all(self):
        self.assertIn("y.py", F["_working_set"](self.mk(), ""))

    def test_empty_state(self):
        h = self.mk(_LAST_TEST={}, _PENDING_EDITS={}, _todo_read=lambda s: {})
        h._EDIT_JOURNAL.items = []
        self.assertEqual(F["_working_set"](h, "s"), "")

    def test_pass_and_failing_parts(self):
        h = self.mk(_LAST_TEST={"s": {"cmd": "t", "ok": True, "rc": 0}},
                    _todo_read=mock.Mock(side_effect=RuntimeError))
        r = F["_working_set"](h, "s")
        self.assertIn("PASS", r)
        self.assertNotIn("Todo", r)

    def test_journal_broken_returns_empty(self):
        self.assertEqual(F["_working_set"](self.mk(_EDIT_JOURNAL=object()), "s"), "")


# ---------------------------------------------------------------- business_router
class TestBusinessRouter(unittest.TestCase):
    NAMES = ["try_fast_baze", "try_fast_cijena", "try_fast_kontiraj", "try_fast_kupac",
             "try_fast_kupac_fakture", "try_fast_ponuda", "try_fast_prodaja_sazetak", "try_fast_stock"]

    def mk(self, signal=True, results=None):
        self.order = []
        results = results or {}
        kw = {}
        for n in self.NAMES:
            def mkfn(n):
                def fn(text):
                    self.order.append(n)
                    r = results.get(n)
                    if isinstance(r, Exception):
                        raise r
                    return r
                fn.__name__ = n
                return fn
            kw[n] = mkfn(n)
        self.logs = []
        return H(_TL_FAST=threading.local(), _business_signal=lambda t: signal,
                 _profile_business=lambda: True, log=self.logs.append, **kw)

    def test_no_signal(self):
        h = self.mk(False)
        self.assertIsNone(F["business_router"](h, "x"))
        self.assertEqual(self.order, [])

    def test_order_and_first_hit(self):
        h = self.mk(True, {"try_fast_kupac_fakture": RuntimeError("x"), "try_fast_stock": "STOCK",
                           "try_fast_ponuda": "PON"})
        self.assertEqual(F["business_router"](h, "t"), "STOCK")
        self.assertEqual(self.order, ["try_fast_kontiraj", "try_fast_kupac_fakture", "try_fast_cijena",
                                      "try_fast_stock"])

    def test_no_hit_and_tl_restored(self):
        h = self.mk(True)
        h._TL_FAST.off = True
        self.assertIsNone(F["business_router"](h, "t"))
        self.assertEqual(len(self.order), 8)
        self.assertIs(h._TL_FAST.off, True)

    def test_tl_off_false_during_call(self):
        h = self.mk(True)
        seen = []
        h.try_fast_kontiraj = lambda t: (seen.append(h._TL_FAST.off), None)[1]
        F["business_router"](h, "t")
        self.assertEqual(seen, [False])
        self.assertIsNone(getattr(h._TL_FAST, "off", None))

    def test_signal_exception(self):
        h = self.mk(True)
        h._business_signal = mock.Mock(side_effect=RuntimeError)
        self.assertIsNone(F["business_router"](h, "t"))


# ---------------------------------------------------------------- file_get
class TestFileGet(unittest.TestCase):
    def mk(self, sftp=None, blocked=False, deny_name=False, local=True):
        return H(_FS_DENY_ABS=("/etc/secret",), _FS_DENY_SEG={".ssh"},
                 _fs_deny_name=lambda p: deny_name, _is_local_target=lambda n: local,
                 _local_file_blocked=lambda p: blocked, _sftp=sftp, os=os)

    def test_local_read(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "f.txt")
            with open(p, "wb") as f:
                f.write("čćž".encode("utf-8"))
            r = F["file_get"](self.mk(), "", p)
            self.assertTrue(r["ok"])
            self.assertEqual(r["text"], "čćž")
            self.assertEqual(r["via"], "local")
            self.assertEqual(base64.b64decode(r["b64"]), "čćž".encode("utf-8"))
            self.assertEqual(r["node"], "local")
            r = F["file_get"](self.mk(), "x", p, max_txt=2)
            self.assertEqual(r["bytes"], 6)
            self.assertEqual(r["text"], "č")

    def test_latin1_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "f.bin")
            with open(p, "wb") as f:
                f.write(b"\xff\xfeabc")
            r = F["file_get"](self.mk(), "local", p)
            self.assertEqual(r["text"], "\xff\xfeabc")

    def test_missing(self):
        r = F["file_get"](self.mk(), "local", "/nonexistent/zzz")
        self.assertFalse(r["ok"])
        self.assertTrue(r["err"].startswith("local:"))

    def test_denied(self):
        f = F["file_get"]
        for p in ("/etc/secret", "/etc/secret/x", "/home/u/.ssh/id"):
            r = f(self.mk(), "local", p)
            self.assertFalse(r["ok"], p)
            self.assertIn("secrets", r["err"])
        self.assertIn("secrets", f(self.mk(deny_name=True), "local", "/tmp/x")["err"])
        self.assertIn("secrets", f(self.mk(blocked=True), "local", "/tmp/x")["err"])
        self.assertEqual(f(self.mk(blocked=True), "", "/tmp/x")["node"], "local")

    def test_remote(self):
        import io

        class SF:
            closed = False

            def open(self, p, m):
                return io.BytesIO(b"hello")

            def close(self):
                self.closed = True
        sf = SF()
        r = F["file_get"](self.mk(sftp=lambda n: sf, local=False), "srv", "/r/f")
        self.assertTrue(r["ok"])
        self.assertEqual(r["text"], "hello")
        self.assertNotIn("via", r)
        self.assertTrue(sf.closed)

    def test_remote_error(self):
        def boom(n):
            raise RuntimeError("no conn")
        r = F["file_get"](self.mk(sftp=boom, local=False), "srv", "/r/f")
        self.assertFalse(r["ok"])
        self.assertEqual(r["err"], "sftp: no conn")


# ---------------------------------------------------------------- fleet_summary
class TestFleetSummary(unittest.TestCase):
    def mk(self, cache_t=0.0, cache_s="", now=1000.0, summary="FRESH", mod_none=False):
        self.mod_calls = 0

        def fleet_mod():
            self.mod_calls += 1
            return None if mod_none else types.SimpleNamespace(summary_text=lambda: summary)
        return H(_FLEET_SUM_CACHE={"t": cache_t, "s": cache_s}, _FLEET_SWR={"busy": 0, "t": 0.0},
                 _fleet_mod=fleet_mod, _threading=threading, time=types.SimpleNamespace(time=lambda: now))

    def test_fresh_cache(self):
        h = self.mk(cache_t=990.0, cache_s="CACHED")
        self.assertEqual(F["fleet_summary"](h), "CACHED")
        self.assertEqual(self.mod_calls, 0)

    def test_no_cache_fetch_and_store(self):
        h = self.mk()
        self.assertEqual(F["fleet_summary"](h), "FRESH")
        self.assertEqual(h._FLEET_SUM_CACHE["s"], "FRESH")
        self.assertEqual(h._FLEET_SUM_CACHE["t"], 1000.0)

    def test_expired_cache_refetch(self):
        h = self.mk(cache_t=0.0, cache_s="OLD", now=1000.0)
        self.assertEqual(F["fleet_summary"](h), "FRESH")

    def test_stale_swr_returns_cache_and_bg_refresh(self):
        h = self.mk(cache_t=900.0, cache_s="OLD", now=1000.0, summary="NEW")
        started = []
        class FakeThread:
            def __init__(self, target=None, daemon=False):
                self.target = target
            def start(self):
                started.append(self.target)
        h._threading = types.SimpleNamespace(Thread=FakeThread)
        self.assertEqual(F["fleet_summary"](h), "OLD")
        self.assertEqual(len(started), 1)
        self.assertEqual(h._FLEET_SWR["busy"], 1)
        started[0]()
        self.assertEqual(h._FLEET_SUM_CACHE["s"], "NEW")
        self.assertEqual(h._FLEET_SWR["busy"], 0)

    def test_stale_swr_busy_no_thread(self):
        h = self.mk(cache_t=900.0, cache_s="OLD", now=1000.0)
        h._FLEET_SWR["busy"] = 1
        self.assertEqual(F["fleet_summary"](h), "OLD")
        self.assertEqual(self.mod_calls, 0)

    def test_no_module(self):
        h = self.mk(mod_none=True)
        self.assertEqual(F["fleet_summary"](h), "")
        self.assertEqual(h._FLEET_SUM_CACHE["s"], "")


# ---------------------------------------------------------------- usage_stats
class TestUsageStats(unittest.TestCase):
    def mk(self, run):
        import json as _json
        import subprocess
        self.cmds = []

        def sub_run(cmd, **kw):
            self.cmds.append(cmd)
            return run(cmd, **kw)
        sp = types.SimpleNamespace(run=sub_run, TimeoutExpired=subprocess.TimeoutExpired)
        return H(WORKDIR="/wd", json=_json, os=os, subprocess=sp, sys=sys,
                 time=types.SimpleNamespace(time=lambda: 1.0))

    def ok_run(self, stdout='{"rows": [1]}', rc=0, stderr=""):
        return lambda cmd, **kw: types.SimpleNamespace(stdout=stdout, returncode=rc, stderr=stderr)

    def test_success_defaults(self):
        h = self.mk(self.ok_run())
        r = F["usage_stats"](h, None)
        self.assertTrue(r["ok"])
        self.assertEqual((r["days"], r["by"], r["rows"], r["exit_code"]), (1, ["engine"], [1], 0))
        self.assertEqual(self.cmds[0][1], os.path.join("/wd", "gama_stats.py"))
        self.assertEqual(self.cmds[0][-1], "--json")

    def test_days_clamp_and_bad(self):
        h = self.mk(self.ok_run())
        f = F["usage_stats"]
        self.assertEqual(f(h, {"days": 9999})["days"], 365)
        self.assertEqual(f(h, {"days": -5})["days"], 1)
        self.assertEqual(f(h, {"days": "abc"})["days"], 1)
        self.assertEqual(f(h, {"days": 0})["days"], 1)

    def test_by_validation(self):
        h = self.mk(self.ok_run())
        f = F["usage_stats"]
        r = f(h, {"by": "bogus"})
        self.assertFalse(r["ok"])
        self.assertIn("--by must be", r["err"])
        self.assertFalse(f(h, {"by": "day,zzz"})["ok"])
        self.assertEqual(self.cmds, [])
        self.assertEqual(f(h, {"by": "Day, Model"})["by"], ["day", "model"])
        self.assertEqual(self.cmds[-1][-2], "day,model")
        self.assertFalse(f(h, {"by": ","})["ok"])

    def test_non_json(self):
        h = self.mk(self.ok_run(stdout="nope", rc=2, stderr="traceback"))
        r = F["usage_stats"](h, {})
        self.assertFalse(r["ok"])
        self.assertEqual(r["exit_code"], 2)
        self.assertIn("traceback", r["err"])
        h = self.mk(self.ok_run(stdout="[1,2]"))
        self.assertFalse(F["usage_stats"](h, {})["ok"])

    def test_timeout_and_exception(self):
        import subprocess

        def to(cmd, **kw):
            raise subprocess.TimeoutExpired(cmd, 60)
        r = F["usage_stats"](self.mk(to), {"days": 3})
        self.assertEqual((r["ok"], r["err"], r["ms"], r["days"]), (False, "timeout", 60000, 3))

        def bad(cmd, **kw):
            raise OSError("nope")
        r = F["usage_stats"](self.mk(bad), {})
        self.assertIn("gama_stats: nope", r["err"])


# ---------------------------------------------------------------- wa_send_file
class TestWaSendFile(unittest.TestCase):
    def mk(self, requests, found=None, guard=(True, ""), config=None, pull=None, deny_name=False):
        self.guard_calls = []

        def wa_guard(num, x):
            self.guard_calls.append(num)
            return guard
        return H(CONFIG=config or {"wa_owner": "385"}, _FS_DENY_ABS=("/etc",),
                 _find_local_file=lambda p: found, _fs_deny_name=lambda p: deny_name,
                 _pull_remote=pull or (lambda n, p: None), _wa_base=lambda: "http://waha",
                 _wa_chatid=lambda n: str(n) + "@c.us", _wa_guard=wa_guard,
                 _wa_headers=lambda: {"X": "1"}, _wa_session=lambda: "default", os=os, requests=requests)

    def test_no_requests(self):
        r = F["wa_send_file"](self.mk(None))
        self.assertEqual(r, {"ok": False, "err": "requests is not installed"})

    def test_not_found(self):
        r = F["wa_send_file"](self.mk(object()), path="/nope.txt")
        self.assertFalse(r["ok"])
        self.assertIn("file not found", r["err"])

    def test_pdf_pull_remote(self):
        pulled = []
        h = self.mk(object(), found=None, pull=lambda n, p: pulled.append((n, p)))
        F["wa_send_file"](h, path="/x/Offer.PDF")
        self.assertEqual(pulled, [("remote1", "~/gama_offer/Offer.PDF")])

    def test_denied_path(self):
        with tempfile.NamedTemporaryFile() as tf:
            h = self.mk(object(), found=tf.name, deny_name=True)
            self.assertIn("file not found", F["wa_send_file"](h, path=tf.name)["err"])
        h = self.mk(object(), found="/etc/passwd")
        self.assertIn("file not found", F["wa_send_file"](h, path="/etc/passwd")["err"])

    def test_guard_fail(self):
        with tempfile.NamedTemporaryFile() as tf:
            h = self.mk(object(), found=tf.name, guard=(False, "blocked!"))
            self.assertEqual(F["wa_send_file"](h, path=tf.name), {"ok": False, "err": "blocked!"})

    def test_success(self):
        posts = []

        def post(url, headers=None, json=None, timeout=None):
            posts.append((url, headers, json, timeout))
            return types.SimpleNamespace(ok=True)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.pdf")
            with open(p, "wb") as f:
                f.write(b"%PDF")
            h = self.mk(types.SimpleNamespace(post=post), found=p)
            r = F["wa_send_file"](h, path=p, caption="cap")
            self.assertEqual(r, {"ok": True, "to": "385@c.us", "file": "a.pdf"})
            url, hd, body, to = posts[0]
            self.assertEqual(url, "http://waha/api/sendFile")
            self.assertEqual(body["file"]["mimetype"], "application/pdf")
            self.assertEqual(base64.b64decode(body["file"]["data"]), b"%PDF")
            self.assertEqual(body["caption"], "cap")
            self.assertEqual(to, 120)
            self.assertEqual(self.guard_calls, ["385"])
            F["wa_send_file"](h, path=p, number="555")
            self.assertNotIn("caption", posts[1][2])
            self.assertEqual(posts[1][2]["chatId"], "555@c.us")

    def test_http_error_and_exception(self):
        with tempfile.NamedTemporaryFile(suffix=".zzqq") as tf:
            bad = types.SimpleNamespace(
                post=lambda *a, **k: types.SimpleNamespace(ok=False, status_code=500, text="oops"))
            r = F["wa_send_file"](self.mk(bad, found=tf.name), path=tf.name)
            self.assertEqual(r["err"], "http 500 oops")

            def boom(*a, **k):
                raise RuntimeError("net")
            r = F["wa_send_file"](self.mk(types.SimpleNamespace(post=boom), found=tf.name), path=tf.name)
            self.assertIn("wa_send_file: net", r["err"])


# ---------------------------------------------------------------- swarm
class TestSwarm(unittest.TestCase):
    def mk(self, machine=False, subs=(None, "err")):
        self.calls = []
        h = H(SWARM_LLM_SYS="LLM{N}", SWARM_SYS="SYS{N}", _folda=lambda s: s, _re=re,
              is_machine_goal=lambda g: machine)

        def plan_dag(goal, sys_prompt=None):
            self.calls.append(("plan", goal, sys_prompt))
            if isinstance(subs, Exception):
                raise subs
            return subs
        h.plan_dag = plan_dag
        h.exec_dag = lambda goal, max_workers=None: self.calls.append(("dag", goal, max_workers)) or "DAG"
        h._exec_plan = lambda goal, s, max_workers=None, timeout=None, label=None: (
            self.calls.append(("plan_exec", goal, s, max_workers, timeout, label)) or "EXEC")
        h.swarm_fast = lambda goal, agents=None: self.calls.append(("fast", goal, agents)) or "FAST"
        return h

    def test_fast_default(self):
        h = self.mk()
        self.assertEqual(F["swarm"](h, "swarm 5 agenata: napisi nesto"), "FAST")
        self.assertEqual(self.calls, [("fast", "napisi nesto", 8)])

    def test_machine_goal_plan(self):
        h = self.mk(True, (["a", "b"], None))
        self.assertEqual(F["swarm"](h, "provjeri servere", agents=4), "EXEC")
        self.assertEqual(self.calls[0], ("plan", "provjeri servere", "SYS4"))
        self.assertEqual(self.calls[1][3:], (4, 200, "SWARM"))

    def test_machine_goal_no_subs_dag(self):
        h = self.mk(True, (None, "e"))
        self.assertEqual(F["swarm"](h, "provjeri servere", agents=3), "DAG")
        self.assertEqual(self.calls[-1], ("dag", "provjeri servere", 3))

    def test_biz_goal_not_machine_route(self):
        h = self.mk(True)
        self.assertEqual(F["swarm"](h, "Kupac lista"), "FAST")
        h = self.mk(True)
        self.assertEqual(F["swarm"](h, "gpu disk"), "FAST")

    def test_deep_swarm(self):
        h = self.mk(False, (["x"], None))
        self.assertEqual(F["swarm"](h, "duboki swarm analiza", agents=5), "EXEC")
        self.assertEqual(self.calls[0][2], "LLM4")
        h = self.mk(False, (["x"], None))
        F["swarm"](h, "detaljni swarm", agents=1)
        self.assertEqual(self.calls[0][2], "LLM2")

    def test_deep_plan_exception_falls_to_dag(self):
        h = self.mk(False, RuntimeError("x"))
        self.assertEqual(F["swarm"](h, "kvalitet swarm", agents=6), "DAG")
        self.assertEqual(self.calls[-1], ("dag", "kvalitet swarm", 6))

    def test_bad_agents_raises_outside_try(self):
        h = self.mk(True, (["a"], None))
        with self.assertRaises(ValueError):
            F["swarm"](h, "provjeri", agents="x")


# ---------------------------------------------------------------- tool_code
class TestToolCode(unittest.TestCase):
    def mk(self, ssh="default", model_ok=True, exe="/bin/oc"):
        if ssh == "default":
            self.ssh_calls = []

            def ex(node, cmd, timeout=None):
                self.ssh_calls.append((node, cmd, timeout))
                return {"ok": True, "stdout": " result \n", "stderr": ""}
            ssh = types.SimpleNamespace(exec=ex)
        return H(SSH=ssh, _model_ok=lambda m: model_ok, _opencode_exe=lambda: exe,
                 _opencode_parse_json_output=lambda raw: {"text": "parsed:" + raw, "session_id": "sid"},
                 _opencode_safe_env=lambda: {"A": "b"}, os=os)

    def test_no_ssh(self):
        r = F["tool_code"](self.mk(ssh=None), "p")
        self.assertFalse(r["ok"])
        self.assertIn("SSH", r["err"])

    def test_model_blocked(self):
        r = F["tool_code"](self.mk(model_ok=False), "p", model="x; rm")
        self.assertIn("ARG_INJECTION_BLOCK", r["err"])

    def test_remote(self):
        h = self.mk()
        r = F["tool_code"](h, "hello", node="srv", model="m1", timeout=5)
        self.assertTrue(r["ok"])
        self.assertEqual(r["out"], "result")
        node, cmd, to = self.ssh_calls[0]
        self.assertEqual((node, to), ("srv", 5))
        self.assertIn(base64.b64encode(b"hello").decode(), cmd)
        self.assertIn("opencode run --model m1", cmd)

    def test_remote_empty_output_and_error(self):
        h = self.mk()
        h.SSH = types.SimpleNamespace(exec=lambda n, c, timeout=None: {"ok": True, "stdout": "", "err": "bad"})
        r = F["tool_code"](h, "p", node="srv")
        self.assertFalse(r["ok"])
        self.assertEqual(r["err"], "bad")
        h.SSH = types.SimpleNamespace(exec=mock.Mock(side_effect=RuntimeError("down")))
        self.assertEqual(F["tool_code"](h, "p", node="srv"), {"ok": False, "err": "down"})

    def test_local_no_exe(self):
        r = F["tool_code"](self.mk(exe=None), "p", node="LOCAL")
        self.assertEqual(r["node"], "local")
        self.assertIn("not installed", r["err"])

    def test_local_run(self):
        h = self.mk()
        with mock.patch("subprocess.run") as run:
            run.return_value = types.SimpleNamespace(returncode=0, stdout=" raw ", stderr="e" * 500)
            r = F["tool_code"](h, "PROMPT", node="", model="mm", timeout=7)
        args, kw = run.call_args
        self.assertEqual(args[0], ["/bin/oc", "run", "--format", "json", "--model", "mm"])
        self.assertEqual(kw["input"], "PROMPT")
        self.assertEqual(kw["timeout"], 7)
        self.assertEqual(kw["env"], {"A": "b"})
        self.assertTrue(r["ok"])
        self.assertEqual(r["out"], "parsed:raw")
        self.assertEqual(r["session_id"], "sid")
        self.assertEqual(len(r["err"]), 300)

    def test_local_nonzero_rc(self):
        with mock.patch("subprocess.run") as run:
            run.return_value = types.SimpleNamespace(returncode=1, stdout="", stderr="")
            r = F["tool_code"](self.mk(), "p", node="self")
        self.assertFalse(r["ok"])
        self.assertEqual(run.call_args[0][0], ["/bin/oc", "run", "--format", "json"])


if __name__ == "__main__":
    unittest.main()
