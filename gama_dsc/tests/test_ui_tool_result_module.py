import os
import sys
import threading
import types
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import gama_ui_tool_result as m  # noqa: E402


def make_ns(**over):
    calls = {"track": [], "emit": [], "status": [], "state": [], "human": [], "scrub": []}
    st = {"tool_ids": {}}

    def human(r):
        calls["human"].append(r)
        return r if isinstance(r, str) else str(r.get("text", "")) if isinstance(r, dict) else str(r)

    def scrub(t):
        calls["scrub"].append(t)
        return t.replace("SECRET", "***")

    def ui_state(sid=None):
        calls["state"].append(sid)
        return (sid or "sid0", st)

    ns = types.SimpleNamespace(
        _UI_EVT_LOCK=threading.Lock(),
        _UI_EVT_META={"meta_tool"},
        _live_track_tool_result=lambda *a: calls["track"].append(a),
        _secret_scrub=scrub,
        _ui_human_result=human,
        _ui_state=ui_state,
        _ui_status=lambda *a, **k: calls["status"].append((a, k)),
        emit_event=lambda d: calls["emit"].append(d),
        time=types.SimpleNamespace(time=lambda: 1234.9),
    )
    for k, v in over.items():
        setattr(ns, k, v)
    return ns, calls, st


class TestUiToolResult(unittest.TestCase):
    def test_empty_and_meta_names_noop(self):
        for n in ("", None, "meta_tool"):
            ns, c, _ = make_ns()
            self.assertIsNone(m.ui_tool_result(ns, n, True, 1, "x"))
            self.assertEqual(c["emit"], [])
            self.assertEqual(c["track"], [])
            self.assertEqual(c["status"], [])
            self.assertEqual(c["human"], [])

    def test_basic_payload_and_status(self):
        ns, c, _ = make_ns()
        r = m.ui_tool_result(ns, "read", True, 12.7, "hello SECRET", sid="s1")
        self.assertIsNone(r)
        self.assertEqual(c["emit"], [{"type": "tool_result", "name": "read", "ok": True, "ms": 12,
                                       "text": "hello ***", "ts": 1234, "sid": "s1"}])
        self.assertEqual(c["track"], [("s1", "read", True, 12.7, "hello ***", None)])
        self.assertEqual(c["status"], [(("read: ok",), {"sid": "s1"})])

    def test_failure_status_and_none_ms(self):
        ns, c, _ = make_ns()
        m.ui_tool_result(ns, "bash", 0, None, "boom")
        self.assertEqual(c["emit"][0]["ok"], False)
        self.assertEqual(c["emit"][0]["ms"], 0)
        self.assertEqual(c["status"], [(("bash: greska",), {"sid": None})])
        self.assertEqual(c["emit"][0]["sid"], "sid0")

    def test_long_name_status_truncated(self):
        ns, c, _ = make_ns()
        m.ui_tool_result(ns, "n" * 100, True, 1, "x")
        self.assertEqual(c["status"][0][0][0], "n" * 60 + ": ok")
        self.assertEqual(c["emit"][0]["name"], "n" * 100)

    def test_text_truncation(self):
        ns, c, _ = make_ns()
        m.ui_tool_result(ns, "t", True, 1, "a" * 5000)
        self.assertEqual(len(c["emit"][0]["text"]), 4000)
        self.assertEqual(len(c["track"][0][4]), 2000)

    def test_tool_id_popped_from_state_queue(self):
        ns, c, st = make_ns()
        st["tool_ids"]["read"] = ["id1", "id2"]
        m.ui_tool_result(ns, "read", True, 1, "x")
        self.assertEqual(c["emit"][0]["id"], "id1")
        self.assertEqual(c["track"][0][5], "id1")
        self.assertEqual(st["tool_ids"]["read"], ["id2"])
        m.ui_tool_result(ns, "read", True, 1, "x")
        m.ui_tool_result(ns, "read", True, 1, "x")
        self.assertEqual(c["emit"][1]["id"], "id2")
        self.assertNotIn("id", c["emit"][2])

    def test_state_without_tool_ids_ok(self):
        ns, c, st = make_ns()
        st.clear()
        m.ui_tool_result(ns, "x", True, 1, "y")
        self.assertNotIn("id", c["emit"][0])

    def test_lock_error_swallowed_tid_none(self):
        class BadLock:
            def __enter__(self):
                raise RuntimeError("lock")

            def __exit__(self, *a):
                return False

        ns, c, st = make_ns(_UI_EVT_LOCK=BadLock())
        st["tool_ids"]["x"] = ["i"]
        m.ui_tool_result(ns, "x", True, 1, "y")
        self.assertNotIn("id", c["emit"][0])
        self.assertEqual(st["tool_ids"]["x"], ["i"])

    def test_lock_held_during_pop(self):
        held = []

        class L:
            def __enter__(s):
                held.append(1)

            def __exit__(s, *a):
                held.append(0)
                return False

        ns, c, st = make_ns(_UI_EVT_LOCK=L())
        m.ui_tool_result(ns, "x", True, 1, "y")
        self.assertEqual(held, [1, 0])

    def test_diff_unified_files_counts(self):
        diff = ("--- a/f.py\n+++ b/f.py\n@@\n-old\n+new1\n+new2\n"
                "--- a/g.py\n+++ b/g.py\n+x\n--- /dev/null\n+++ /dev/null\n")
        ns, c, _ = make_ns()
        m.ui_tool_result(ns, "edit", True, 1, {"text": "t", "diff": diff})
        d = c["emit"][0]
        self.assertEqual(d["diff"], diff)
        self.assertEqual(d["diff_files"], [{"path": "f.py", "add": 2, "del": 1},
                                           {"path": "g.py", "add": 1, "del": 0}])

    def test_diff_patch_key_and_dict_text(self):
        ns, c, _ = make_ns()
        m.ui_tool_result(ns, "edit", True, 1, {"patch": {"text": "+++ b/h\n+a"}})
        self.assertEqual(c["emit"][0]["diff"], "+++ b/h\n+a")
        self.assertEqual(c["emit"][0]["diff_files"], [{"path": "h", "add": 1, "del": 0}])

    def test_diff_fallback_path_without_headers(self):
        ns, c, _ = make_ns()
        m.ui_tool_result(ns, "edit", True, 1, {"diff": "+a\n+b\n-c", "path": "p.txt"})
        self.assertEqual(c["emit"][0]["diff_files"], [{"path": "p.txt", "add": 2, "del": 1}])

    def test_diff_without_path_no_files_and_truncated(self):
        ns, c, _ = make_ns()
        m.ui_tool_result(ns, "edit", True, 1, {"diff": "+" + "a" * 5000})
        self.assertEqual(len(c["emit"][0]["diff"]), 4000)
        self.assertNotIn("diff_files", c["emit"][0])

    def test_no_diff_for_non_dict(self):
        ns, c, _ = make_ns()
        m.ui_tool_result(ns, "edit", True, 1, "+++ b/x")
        self.assertNotIn("diff", c["emit"][0])

    def test_diff_files_capped_at_20(self):
        diff = "".join("+++ b/f%d\n+x\n" % i for i in range(30))
        ns, c, _ = make_ns()
        m.ui_tool_result(ns, "edit", True, 1, {"diff": diff})
        self.assertEqual(len(c["emit"][0]["diff_files"]), 20)

    def test_diff_parse_error_swallowed_emit_still_happens(self):
        class BadStr:
            def __str__(self):
                raise ValueError("x")

        ns, c, _ = make_ns()
        m.ui_tool_result(ns, "t", True, 1, {"text": "ok", "diff": BadStr()})
        self.assertEqual(len(c["emit"]), 1)
        self.assertNotIn("diff", c["emit"][0])

    def test_errors_swallowed(self):
        def boom(*a, **k):
            raise RuntimeError("x")

        for attr in ("_ui_human_result", "_ui_state", "_live_track_tool_result", "emit_event"):
            ns, c, _ = make_ns(**{attr: boom})
            self.assertIsNone(m.ui_tool_result(ns, "t", True, 1, "r"))
        ns, c, _ = make_ns(_ui_status=boom)
        self.assertIsNone(m.ui_tool_result(ns, "t", True, 1, "r"))
        self.assertEqual(len(c["emit"]), 1)

    def test_missing_dep_swallowed_by_attribute_error(self):
        ns, c, _ = make_ns()
        del ns.emit_event
        with self.assertRaises(AttributeError):
            m.ui_tool_result(ns, "t", True, 1, "r")

    def test_sid_empty_not_in_payload(self):
        ns, c, _ = make_ns(_ui_state=lambda sid=None: ("", {}))
        m.ui_tool_result(ns, "t", True, 1, "r")
        self.assertNotIn("sid", c["emit"][0])

    def test_live_mutation_of_meta_set(self):
        ns, c, _ = make_ns()
        ns._UI_EVT_META.add("late")
        m.ui_tool_result(ns, "late", True, 1, "r")
        self.assertEqual(c["emit"], [])


class TestHarnessWrapper(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import gama_harness as h
        except Exception as e:  # pragma: no cover
            raise unittest.SkipTest("gama_harness import failed: %r" % (e,))
        cls.h = h

    def test_wrapper_default_and_keyword_sid(self):
        h = self.h
        seen = []
        orig = h._ui_tool_result_core
        h._ui_tool_result_core = lambda *a, **k: seen.append((a, k)) or "ret"
        try:
            r1 = h._ui_tool_result("n", True, 5, "res")
            r2 = h._ui_tool_result("n", False, 6, "res2", sid="S")
        finally:
            h._ui_tool_result_core = orig
        self.assertEqual(r1, "ret")
        self.assertEqual(r2, "ret")
        self.assertIs(seen[0][0][0], sys.modules[h.__name__])
        self.assertEqual(seen[0][0][1:], ("n", True, 5, "res"))
        self.assertEqual(seen[0][1], {"sid": None})
        self.assertEqual(seen[1][0][1:], ("n", False, 6, "res2"))
        self.assertEqual(seen[1][1], {"sid": "S"})


if __name__ == "__main__":
    unittest.main()
