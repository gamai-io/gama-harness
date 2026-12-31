"""Offline characterization tests for gama_term_sessions and the harness _term_* wrappers."""
import ast
import hashlib
import os as _real_os
import sys
import threading
import time as _real_time
import types
import unittest
from types import SimpleNamespace
from unittest import mock

import gama_term_sessions as ts

HARNESS_PATH = _real_os.path.join(
    _real_os.path.dirname(_real_os.path.dirname(_real_os.path.dirname(_real_os.path.abspath(__file__)))),
    "gama_harness.py",
)


class FakeOS:
    WNOHANG = 1
    environ = {"PATH": "/p", "HOME": "/h", "LANG": "", "LC_ALL": "", "USER": "u"}

    def __init__(self):
        self.killed = []
        self.closed = []
        self.written = []
        self.blocking = []
        self.dirs = set()
        self.write_exc = None
        self.waitpid_result = (0, 0)
        self.waitpid_exc = None
        self.killpg_exc = None
        self.close_exc = None
        self.path = SimpleNamespace(isdir=lambda p: p in self.dirs, expanduser=lambda p: "/home/x")

    def killpg(self, pid, sig):
        self.killed.append((pid, sig))
        if self.killpg_exc:
            raise self.killpg_exc

    def close(self, fd):
        self.closed.append(fd)
        if self.close_exc:
            raise self.close_exc

    def write(self, fd, b):
        if self.write_exc:
            raise self.write_exc
        self.written.append((fd, b))
        return len(b)

    def waitpid(self, pid, flags):
        if self.waitpid_exc:
            raise self.waitpid_exc
        return self.waitpid_result

    def set_blocking(self, fd, flag):
        self.blocking.append((fd, flag))


class FakeThread:
    started = []

    def __init__(self, target=None, daemon=None):
        self.target = target
        self.daemon = daemon

    def start(self):
        FakeThread.started.append(self)


class FakeTime:
    def __init__(self, now=1000.0):
        self.now = now

    def time(self):
        return self.now


def make_harness(**kw):
    os_ = FakeOS()
    h = SimpleNamespace(
        _TERMS={},
        _TERM_LOCK=threading.RLock(),
        _TERM_MAX=2,
        _TERM_BUF_MAX=16,
        _TERM_IDLE_S=100,
        os=os_,
        threading=SimpleNamespace(Thread=FakeThread),
        time=FakeTime(),
        uuid=SimpleNamespace(uuid4=lambda: SimpleNamespace(hex="ab" * 16)),
        _hmac_eq=lambda a, b: a == b,
        _token_admin_ok=lambda tok: tok == "ADMIN",
    )
    h._term_cleanup = lambda: ts.term_cleanup(h)
    h._term_owner_hash = lambda tok: ts.term_owner_hash(h, tok)
    for k, v in kw.items():
        setattr(h, k, v)
    return h


def sess(**kw):
    d = {"fd": 5, "pid": 50, "buf": bytearray(), "next": 0, "alive": True, "used": 1000.0, "owner": ""}
    d.update(kw)
    return d


class TestCleanup(unittest.TestCase):
    def test_idle_removed_and_killed(self):
        h = make_harness()
        h._TERMS.update({"old": sess(used=800.0), "new": sess(fd=6, pid=60, used=990.0)})
        ts.term_cleanup(h)
        self.assertNotIn("old", h._TERMS)
        self.assertIn("new", h._TERMS)
        self.assertEqual(h.os.killed, [(50, 9)])
        self.assertEqual(h.os.closed, [5])

    def test_dead_but_recent_is_kept(self):
        h = make_harness()
        h._TERMS["d"] = sess(alive=False, used=999.0)
        ts.term_cleanup(h)
        self.assertIn("d", h._TERMS)
        self.assertEqual(h.os.killed, [])

    def test_kill_close_errors_swallowed(self):
        h = make_harness()
        h.os.killpg_exc = ProcessLookupError()
        h.os.close_exc = OSError()
        h._TERMS["old"] = sess(used=0)
        ts.term_cleanup(h)
        self.assertEqual(h._TERMS, {})

    def test_missing_used_treated_as_zero(self):
        h = make_harness()
        h._TERMS["x"] = {"fd": 1, "pid": 2}
        ts.term_cleanup(h)
        self.assertEqual(h._TERMS, {})


class TestOwnerHash(unittest.TestCase):
    def test_deterministic_and_len(self):
        h = make_harness()
        a = ts.term_owner_hash(h, "tok")
        self.assertEqual(a, ts.term_owner_hash(h, "tok"))
        self.assertEqual(a, hashlib.sha256(b"tok").hexdigest()[:24])
        self.assertEqual(len(a), 24)
        self.assertNotEqual(a, ts.term_owner_hash(h, "other"))

    def test_none_equals_empty(self):
        h = make_harness()
        self.assertEqual(ts.term_owner_hash(h, None), ts.term_owner_hash(h, ""))

    def test_non_str_coerced(self):
        h = make_harness()
        self.assertEqual(ts.term_owner_hash(h, 123), ts.term_owner_hash(h, "123"))


class TestAuthorized(unittest.TestCase):
    def test_admin(self):
        h = make_harness()
        h._TERMS["t1"] = sess(owner="zzz")
        self.assertTrue(ts.term_authorized(h, "t1", "ADMIN"))

    def test_owner(self):
        h = make_harness()
        h._TERMS["t1"] = sess(owner=ts.term_owner_hash(h, "me"))
        self.assertTrue(ts.term_authorized(h, "t1", "me"))

    def test_denied_other_and_unowned_and_missing(self):
        h = make_harness()
        h._TERMS["t1"] = sess(owner=ts.term_owner_hash(h, "me"))
        h._TERMS["t2"] = sess(owner="")
        self.assertFalse(ts.term_authorized(h, "t1", "you"))
        self.assertFalse(ts.term_authorized(h, "t2", "me"))
        self.assertFalse(ts.term_authorized(h, "nope", "ADMIN"))
        self.assertFalse(ts.term_authorized(h, None, "ADMIN"))

    def test_non_dict_session_and_exception(self):
        h = make_harness()
        h._TERMS["t"] = "junk"
        self.assertFalse(ts.term_authorized(h, "t", "ADMIN"))
        h._TERMS["u"] = sess(owner="o")
        h._hmac_eq = mock.Mock(side_effect=RuntimeError)
        self.assertFalse(ts.term_authorized(h, "u", "x"))


class TestOpen(unittest.TestCase):
    def setUp(self):
        FakeThread.started = []
        self.popen_calls = []
        outer = self

        class FakePopen:
            pid = 4242

            def __init__(self, *a, **k):
                outer.popen_calls.append((a, k))

            def poll(self):
                return 0

        self.pty = types.SimpleNamespace(openpty=lambda: (10, 11))
        self.fcntl = types.SimpleNamespace(ioctl=mock.Mock())
        self.struct = _real_struct()
        self.sp = types.SimpleNamespace(Popen=FakePopen)
        self.patch = mock.patch.dict(sys.modules, {"pty": self.pty, "fcntl": self.fcntl, "subprocess": self.sp})
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_success(self):
        h = make_harness()
        h.os.dirs.add("/work")
        r = ts.term_open(h, cwd="/work", sid="S", cols=100, rows=30, owner="me")
        self.assertEqual(r, {"ok": True, "tid": "t" + "ab" * 6, "cwd": "/work", "pid": 4242})
        st = h._TERMS[r["tid"]]
        self.assertEqual((st["fd"], st["pid"], st["sid"], st["rc"]), (10, 4242, "S", None))
        self.assertEqual(st["owner"], ts.term_owner_hash(h, "me"))
        self.assertTrue(st["alive"])
        self.assertEqual(h.os.closed, [11])
        self.assertEqual(h.os.blocking, [(10, False)])
        self.assertEqual(len(FakeThread.started), 1)
        self.assertTrue(FakeThread.started[0].daemon)
        a, k = self.popen_calls[0]
        self.assertEqual(a[0][0], "/bin/bash")
        self.assertEqual(k["cwd"], "/work")
        self.assertEqual((k["stdin"], k["stdout"], k["stderr"]), (11, 11, 11))
        self.assertTrue(k["start_new_session"])
        self.assertEqual(k["env"]["TERM"], "xterm-256color")
        self.assertNotIn("LANG", {kk for kk, v in k["env"].items() if not v})
        self.assertEqual(k["env"]["PATH"], "/p")
        self.assertNotIn("LC_ALL", k["env"])  # empty values dropped

    def test_ioctl_size_clamped(self):
        h = make_harness()
        ts.term_open(h, rows=1, cols=1)
        args = self.fcntl.ioctl.call_args[0]
        self.assertEqual(args[:2], (11, 0x5414))
        import struct
        self.assertEqual(struct.unpack("HHHH", args[2]), (20, 40, 0, 0))

    def test_cwd_fallback_to_home(self):
        h = make_harness()
        r = ts.term_open(h, cwd="/does/not/exist")
        self.assertEqual(r["cwd"], "/home/x")
        r2 = ts.term_open(make_harness(), cwd=None)
        self.assertEqual(r2["cwd"], "/home/x")

    def test_limit_reached_without_own(self):
        h = make_harness()
        h._TERMS.update({"a": sess(owner="x"), "b": sess(owner="y")})
        r = ts.term_open(h, owner="me")
        self.assertFalse(r["ok"])
        self.assertIn("limit", r["err"])
        self.assertEqual(len(h._TERMS), 2)
        self.assertEqual(self.popen_calls, [])

    def test_limit_evicts_own_oldest(self):
        h = make_harness()
        me = ts.term_owner_hash(h, "me")
        h._TERMS.update({
            "a": sess(owner=me, used=990.0, pid=1, fd=1),
            "b": sess(owner=me, used=980.0, pid=2, fd=2),
        })
        r = ts.term_open(h, owner="me")
        self.assertTrue(r["ok"])
        self.assertNotIn("b", h._TERMS)
        self.assertIn("a", h._TERMS)
        self.assertIn((2, 9), h.os.killed)
        self.assertIn(2, h.os.closed)

    def test_popen_failure_propagates_and_registers_nothing(self):
        h = make_harness()

        def boom(*a, **k):
            raise OSError("nospawn")

        self.sp.Popen = boom
        with self.assertRaises(OSError):
            ts.term_open(h)
        self.assertEqual(h._TERMS, {})

    def test_ioctl_and_slave_close_failure_tolerated(self):
        h = make_harness()
        self.fcntl.ioctl.side_effect = OSError
        h.os.close_exc = OSError()
        r = ts.term_open(h)
        self.assertTrue(r["ok"])

    def test_thread_start_failure_tolerated(self):
        h = make_harness()

        class BadThread:
            def __init__(self, **k):
                pass

            def start(self):
                raise RuntimeError

        h.threading = SimpleNamespace(Thread=BadThread)
        self.assertTrue(ts.term_open(h)["ok"])

    def test_reader_trims_buffer_and_marks_dead(self):
        h = make_harness()
        r = ts.term_open(h)
        st = h._TERMS[r["tid"]]
        reader = FakeThread.started[0].target
        chunks = [b"A" * 10, b"B" * 10, b""]
        fake_select = types.SimpleNamespace(select=lambda r_, w, x, t: (r_, [], []))
        h.os.read = lambda fd, n: chunks.pop(0)
        st["next"] = 12
        with mock.patch.dict(sys.modules, {"select": fake_select}):
            reader()
        self.assertEqual(bytes(st["buf"]), b"A" * 6 + b"B" * 10)
        self.assertEqual(st["next"], 12 - 4)
        self.assertFalse(st["alive"])
        self.assertEqual(st["rc"], 0)

    def test_reader_select_error_breaks(self):
        h = make_harness()
        r = ts.term_open(h)
        st = h._TERMS[r["tid"]]

        def bad(*a):
            raise ValueError

        with mock.patch.dict(sys.modules, {"select": types.SimpleNamespace(select=bad)}):
            FakeThread.started[0].target()
        self.assertFalse(st["alive"])


def _real_struct():
    import struct
    return struct


class TestWriteReadResizeClose(unittest.TestCase):
    def test_write_ok_updates_used(self):
        h = make_harness()
        h._TERMS["t"] = sess(used=1.0)
        self.assertEqual(ts.term_write(h, "t", "héllo"), {"ok": True})
        self.assertEqual(h.os.written, [(5, "héllo".encode())])
        self.assertEqual(h._TERMS["t"]["used"], 1000.0)

    def test_write_none_and_missing_and_error(self):
        h = make_harness()
        self.assertEqual(ts.term_write(h, "x", "a"), {"ok": False, "err": "unknown terminal"})
        h._TERMS["t"] = sess()
        ts.term_write(h, "t", None)
        self.assertEqual(h.os.written[-1][1], b"")
        h.os.write_exc = OSError("e" * 300)
        r = ts.term_write(h, "t", "a")
        self.assertFalse(r["ok"])
        self.assertEqual(len(r["err"]), 120)

    def test_read_since_cursor(self):
        h = make_harness()
        h._TERMS["t"] = sess(buf=bytearray(b"hello world"))
        r = ts.term_read(h, "t")
        self.assertEqual((r["data"], r["next"], r["alive"], r["tid"]), ("hello world", 11, True, "t"))
        r = ts.term_read(h, "t", since=6)
        self.assertEqual((r["data"], r["next"]), ("world", 11))
        self.assertEqual(ts.term_read(h, "t", since=999)["data"], "")
        self.assertEqual(ts.term_read(h, "t", since=-5)["data"], "hello world")
        self.assertEqual(ts.term_read(h, "t", since=None)["data"], "hello world")

    def test_read_invalid_utf8_replaced(self):
        h = make_harness()
        h._TERMS["t"] = sess(buf=bytearray(b"a\xffb"))
        self.assertEqual(ts.term_read(h, "t")["data"], "a�b")

    def test_read_missing(self):
        h = make_harness()
        self.assertEqual(ts.term_read(h, "zz"), {"ok": False, "err": "unknown terminal"})

    def test_read_detects_exit(self):
        h = make_harness()
        h._TERMS["t"] = sess()
        h.os.waitpid_result = (50, 0)
        self.assertFalse(ts.term_read(h, "t")["alive"])

    def test_read_waitpid_error_ignored(self):
        h = make_harness()
        h._TERMS["t"] = sess()
        h.os.waitpid_exc = ChildProcessError()
        self.assertTrue(ts.term_read(h, "t")["alive"])

    def test_resize_ok_and_clamp(self):
        h = make_harness()
        h._TERMS["t"] = sess()
        fc = types.SimpleNamespace(ioctl=mock.Mock())
        with mock.patch.dict(sys.modules, {"fcntl": fc}):
            r = ts.term_resize(h, "t", 9999, 1)
            self.assertEqual(r, {"ok": True, "cols": 400, "rows": 5})
            r = ts.term_resize(h, "t", 100, 40)
            self.assertEqual(r, {"ok": True, "cols": 100, "rows": 40})
            r = ts.term_resize(h, "t", 0, 0)  # falsy -> defaults 80x24
            self.assertEqual((r["cols"], r["rows"]), (80, 24))
        self.assertEqual(h._TERMS["t"]["cols"], 80)
        self.assertIn((50, 28), h.os.killed)

    def test_resize_missing_and_errors(self):
        h = make_harness()
        self.assertEqual(ts.term_resize(h, "no", 1, 1), {"ok": False, "err": "unknown terminal"})
        h._TERMS["t"] = sess()
        fc = types.SimpleNamespace(ioctl=mock.Mock(side_effect=OSError("bad ioctl")))
        with mock.patch.dict(sys.modules, {"fcntl": fc}):
            r = ts.term_resize(h, "t", 80, 24)
        self.assertEqual(r, {"ok": False, "err": "bad ioctl"})
        with mock.patch.dict(sys.modules, {"fcntl": types.SimpleNamespace(ioctl=mock.Mock())}):
            r = ts.term_resize(h, "t", "abc", 24)
        self.assertFalse(r["ok"])

    def test_resize_sigwinch_failure_ignored(self):
        h = make_harness()
        h._TERMS["t"] = sess()
        h.os.killpg_exc = ProcessLookupError()
        with mock.patch.dict(sys.modules, {"fcntl": types.SimpleNamespace(ioctl=mock.Mock())}):
            self.assertTrue(ts.term_resize(h, "t", 80, 24)["ok"])

    def test_close(self):
        h = make_harness()
        h._TERMS["t"] = sess()
        self.assertEqual(ts.term_close(h, "t"), {"ok": True, "closed": True})
        self.assertEqual(h.os.killed, [(50, 9)])
        self.assertEqual(h.os.closed, [5])
        self.assertNotIn("t", h._TERMS)

    def test_close_missing_and_errors(self):
        h = make_harness()
        self.assertEqual(ts.term_close(h, "t"), {"ok": True, "closed": False})
        self.assertEqual(ts.term_close(h, None), {"ok": True, "closed": False})
        h._TERMS["t"] = sess()
        h.os.killpg_exc = OSError()
        h.os.close_exc = OSError()
        self.assertEqual(ts.term_close(h, "t"), {"ok": True, "closed": True})


class TestHarnessWrappers(unittest.TestCase):
    """Load the real wrapper defs from gama_harness.py (without importing the huge module)."""

    @classmethod
    def setUpClass(cls):
        with open(HARNESS_PATH, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        names = {"_term_cleanup", "_term_owner_hash", "_term_authorized", "_term_open",
                 "_term_write", "_term_read", "_term_resize", "_term_close"}
        funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
        assert {f.name for f in funcs} == names, "wrapper defs not found"
        cls.mod = types.ModuleType("_fake_harness_for_term_test")
        cls.mod.sys = sys
        cls.calls = []
        for core in ("cleanup", "owner_hash", "authorized", "open", "write", "read", "resize", "close"):
            setattr(cls.mod, "_term_%s_core" % core, cls._spy(core))
        code = compile(ast.Module(body=funcs, type_ignores=[]), HARNESS_PATH, "exec")
        sys.modules[cls.mod.__name__] = cls.mod
        exec(code, cls.mod.__dict__)

    @classmethod
    def tearDownClass(cls):
        sys.modules.pop(cls.mod.__name__, None)

    @classmethod
    def _spy(cls, name):
        def f(*a, **k):
            cls.calls.append((name, a, k))
            return ("ret", name)
        return f

    def setUp(self):
        type(self).calls.clear()

    def last(self):
        return type(self).calls[-1]

    def test_simple_forwarding(self):
        m = self.mod
        self.assertEqual(m._term_cleanup(), ("ret", "cleanup"))
        self.assertEqual(self.last(), ("cleanup", (m,), {}))
        m._term_owner_hash("t")
        self.assertEqual(self.last(), ("owner_hash", (m, "t"), {}))
        m._term_authorized("id", "tok")
        self.assertEqual(self.last(), ("authorized", (m, "id", "tok"), {}))
        m._term_write("id", "d")
        self.assertEqual(self.last(), ("write", (m, "id", "d"), {}))
        m._term_resize("id", 1, 2)
        self.assertEqual(self.last(), ("resize", (m, "id", 1, 2), {}))
        m._term_close("id")
        self.assertEqual(self.last(), ("close", (m, "id"), {}))

    def test_open_defaults_forwarded(self):
        m = self.mod
        m._term_open()
        self.assertEqual(self.last(), ("open", (m,), {"cwd": None, "sid": "", "cols": 120, "rows": 32, "owner": ""}))
        m._term_open("/x", "S", 80, 24, "o")
        self.assertEqual(self.last()[2], {"cwd": "/x", "sid": "S", "cols": 80, "rows": 24, "owner": "o"})

    def test_read_since_default_and_explicit(self):
        m = self.mod
        m._term_read("id")
        self.assertEqual(self.last(), ("read", (m, "id"), {"since": 0}))
        m._term_read("id", 7)
        self.assertEqual(self.last(), ("read", (m, "id"), {"since": 7}))


if __name__ == "__main__":
    unittest.main()
