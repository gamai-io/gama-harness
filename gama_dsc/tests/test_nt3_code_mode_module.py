"""Offline characterization tests for gama_nt3_code_mode.nt3_code_mode and the harness wrapper."""
import os as _real_os
import subprocess as _real_subprocess
import sys
import types

import pytest

sys.path.insert(0, _real_os.path.dirname(_real_os.path.dirname(_real_os.path.dirname(_real_os.path.abspath(__file__)))))

import gama_nt3_code_mode  # noqa: E402
from gama_nt3_code_mode import nt3_code_mode  # noqa: E402

HEADER = "# HDR\n"
ALLOW = ("read_file", "list_dir")


class FakeTime:
    def __init__(self, now=1000.0):
        self.now = now

    def time(self):
        return self.now


class FakeOS:
    """Delegates to real os but with controllable geteuid/urandom."""
    path = _real_os.path

    def __init__(self, euid=0):
        self.euid = euid

    def geteuid(self):
        return self.euid

    def urandom(self, n):
        return b"\xab\xcd\xef"[:n]

    def makedirs(self, *a, **k):
        return _real_os.makedirs(*a, **k)


class FakeSub:
    TimeoutExpired = _real_subprocess.TimeoutExpired

    def __init__(self, result=None, exc=None):
        self.result = result
        self.exc = exc
        self.calls = []

    def run(self, cmd, **kw):
        self.calls.append((cmd, kw))
        if self.exc is not None:
            raise self.exc
        return self.result


def make_h(tmp_path, euid=0, **over):
    h = types.SimpleNamespace()
    h._NT3_CODE_ALLOW = ALLOW
    h._NT3_CODE_HEADER = HEADER
    h.helper_calls = []
    h.helper_ret = {"ok": True, "out": "o", "err": "", "rc": 0}

    def _helper_call(op, **kw):
        h.helper_calls.append((op, kw))
        return h.helper_ret

    h._helper_call = _helper_call
    h.broad = False
    h._nt3_code_broad_enabled = lambda: h.broad
    h.eff = {"read_file", "list_dir", "web_fetch"}
    h._nt3_code_effective_allow = lambda: h.eff
    h._nt3_code_name_denied = lambda n: n.startswith("bad_")
    h.packs = []

    def _pack(out, err, rc, d, allow, t0, to):
        h.packs.append((out, err, rc, d, allow, t0, to))
        return {"ok": rc == 0, "out": out, "err": err, "rc": rc, "dir": d}

    h._nt3_code_pack = _pack
    h.preexec_to = []

    def _preexec(to):
        h.preexec_to.append(to)
        return "PREEXEC"

    h._nt3_code_preexec = _preexec
    h.static_ret = ""
    h.static_seen = []

    def _static(src):
        h.static_seen.append(src)
        return h.static_ret

    h._nt3_code_static_check = _static
    h.token_calls = []
    h.token_ret = ("TOK", set(ALLOW))

    def _tok(tools, sid):
        h.token_calls.append((tools, sid))
        return h.token_ret

    h._nt3_code_token_new = _tok
    h._nt3_sid = lambda args: "sid-%s" % args.get("s", "x")
    h._nt_out_dir = lambda: str(tmp_path)
    h.os = FakeOS(euid)
    h.subprocess = FakeSub(types.SimpleNamespace(stdout="so", stderr="se", returncode=0))
    h.time = FakeTime()
    for k, v in over.items():
        setattr(h, k, v)
    return h


# ---- validation ----

@pytest.mark.parametrize("args", [{}, {"code": ""}, {"code": "   \n"}, {"script": " "}, {"code": None}])
def test_empty_code(tmp_path, args):
    h = make_h(tmp_path)
    assert nt3_code_mode(h, args) == {"ok": False, "err": "code je obavezan"}
    assert h.static_seen == []


def test_script_alias_used(tmp_path):
    h = make_h(tmp_path)
    nt3_code_mode(h, {"script": "print(1)"})
    assert h.static_seen == ["print(1)"]


@pytest.mark.parametrize("given,exp", [(None, 60), (0, 60), ("abc", 60), (1, 5), (3, 5),
                                       (30, 30), (500, 120), ("45", 45)])
def test_timeout_clamp(tmp_path, given, exp):
    h = make_h(tmp_path, euid=1000)
    args = {"code": "x=1"}
    if given is not None:
        args["timeout_s"] = given
    nt3_code_mode(h, args)
    assert h.helper_calls[0][1]["timeout_s"] == exp


def test_static_check_rejects(tmp_path):
    h = make_h(tmp_path)
    h.static_ret = "import os zabranjen"
    r = nt3_code_mode(h, {"code": "import os"})
    assert r == {"ok": False, "err": "code_mode: import os zabranjen"}
    assert h.token_calls == []


# ---- allow / deny / broad ----

def test_tools_scalar_wrapped_and_sid(tmp_path):
    h = make_h(tmp_path)
    nt3_code_mode(h, {"code": "x", "tools": "read_file", "s": "7"})
    assert h.token_calls == [(["read_file"], "sid-7")]


def test_tools_none_passed_through(tmp_path):
    h = make_h(tmp_path)
    nt3_code_mode(h, {"code": "x"})
    assert h.token_calls == [(None, "sid-x")]


def test_non_broad_empty_allow_error(tmp_path):
    h = make_h(tmp_path)
    h.token_ret = ("T", set())
    r = nt3_code_mode(h, {"code": "x", "tools": ["nope"]})
    assert r == {"ok": False, "err": "code_mode: trazeni tools nisu u allowlisti (read_file, list_dir)"}


def test_broad_denied_and_not_in_eff(tmp_path):
    h = make_h(tmp_path)
    h.broad = True
    r = nt3_code_mode(h, {"code": "x", "tools": ["bad_x", "unknown", "read_file", "", None]})
    assert r["ok"] is False
    assert "bad_x, unknown" in r["err"]
    assert "allowlist: list_dir, read_file, web_fetch" in r["err"]
    assert h.token_calls == []


def test_broad_ok_tools_pass(tmp_path):
    h = make_h(tmp_path, euid=1000)
    h.broad = True
    r = nt3_code_mode(h, {"code": "x", "tools": ["web_fetch"]})
    assert r["ok"] is True


def test_broad_empty_allow_message_uses_effective(tmp_path):
    h = make_h(tmp_path)
    h.broad = True
    h.token_ret = ("T", set())
    r = nt3_code_mode(h, {"code": "x", "tools": ["web_fetch"]})
    assert r["err"] == "code_mode: trazeni tools nisu u allowlisti (list_dir, read_file, web_fetch)"


# ---- rootless helper path ----

def test_helper_success(tmp_path):
    h = make_h(tmp_path, euid=1000)
    r = nt3_code_mode(h, {"code": "print(1)", "timeout_s": 10})
    assert r["via"] == "code_mode_helper"
    assert r["ok"] is True and r["out"] == "o"
    op, kw = h.helper_calls[0]
    assert op == "run_code"
    assert kw["code"] == HEADER + "print(1)"
    assert kw["timeout_s"] == 10
    assert kw["env"]["GAMA_CODE_TOKEN"] == "TOK"
    assert kw["env"]["GAMA_CODE_MODE"] == "1"
    assert kw["env"]["GAMA_HARNESS_URL"] == "http://127.0.0.1:7125"
    assert "HOME" not in kw["env"]
    assert h.packs[0][3] == ""
    assert h.packs[0][4] == set(ALLOW)
    assert h.packs[0][6] == 10
    assert h.subprocess.calls == []


def test_helper_timeout(tmp_path):
    h = make_h(tmp_path, euid=1000)
    h.helper_ret = {"ok": False, "timeout": True}
    r = nt3_code_mode(h, {"code": "x", "timeout_s": 20})
    assert r["ok"] is False
    assert r["err"] == "code_mode: timeout 20s"
    assert r["ms"] == 0 and r["dir"] == "" and r["via"] == "code_mode_helper"
    assert r["tools"] == sorted(ALLOW)


def test_helper_nonok_with_rc_packs(tmp_path):
    h = make_h(tmp_path, euid=1000)
    h.helper_ret = {"ok": False, "rc": 3, "out": "O", "err": "E"}
    r = nt3_code_mode(h, {"code": "x"})
    assert r["rc"] == 3 and r["via"] == "code_mode_helper" and r["ok"] is False
    assert h.packs[0][:3] == ("O", "E", 3)


def test_helper_unavailable_non_dict(tmp_path):
    h = make_h(tmp_path, euid=1000)
    h.helper_ret = None
    r = nt3_code_mode(h, {"code": "x"})
    assert r == {"ok": False, "err": "code_mode rootless: helper: helper_unavailable",
                 "tools": sorted(ALLOW), "via": "code_mode_helper"}


def test_helper_error_truncated_no_rc(tmp_path):
    h = make_h(tmp_path, euid=1000)
    h.helper_ret = {"ok": False, "err": "E" * 400}
    r = nt3_code_mode(h, {"code": "x"})
    assert r["err"] == "code_mode rootless: helper: " + "E" * 160


def test_helper_empty_dict_fallback_msg(tmp_path):
    h = make_h(tmp_path, euid=1000)
    h.helper_ret = {}
    r = nt3_code_mode(h, {"code": "x"})
    assert r["err"].endswith("helper_unavailable")


def test_helper_ok_missing_fields(tmp_path):
    h = make_h(tmp_path, euid=1000)
    h.helper_ret = {"ok": True, "out": None, "err": None, "rc": 0}
    nt3_code_mode(h, {"code": "x"})
    assert h.packs[0][:3] == ("", "", 0)


# ---- root local path ----

def test_root_success(tmp_path):
    h = make_h(tmp_path, euid=0)
    r = nt3_code_mode(h, {"code": "print(2)", "timeout_s": 15})
    d = r["dir"]
    assert d == str(tmp_path / "code-1000-abcdef")
    runner = _real_os.path.join(d, "runner.py")
    assert open(runner, encoding="utf-8").read() == HEADER + "print(2)"
    cmd, kw = h.subprocess.calls[0]
    assert cmd == ["/usr/bin/python3", "-I", runner]
    assert kw["timeout"] == 15 and kw["cwd"] == d
    assert kw["preexec_fn"] == "PREEXEC" and h.preexec_to == [15]
    assert kw["capture_output"] is True and kw["text"] is True
    env = kw["env"]
    assert env["HOME"] == d and env["TMPDIR"] == d
    assert env["GAMA_CODE_TOKEN"] == "TOK"
    assert set(env) == {"PATH", "HOME", "TMPDIR", "LANG", "LC_ALL", "PYTHONIOENCODING",
                        "PYTHONDONTWRITEBYTECODE", "GAMA_CODE_MODE", "GAMA_CODE_TOKEN",
                        "GAMA_HARNESS_URL"}
    assert h.packs[0] == ("so", "se", 0, d, set(ALLOW), 1000.0, 15)
    assert "via" not in r
    assert h.helper_calls == []


def test_root_none_output_normalised(tmp_path):
    h = make_h(tmp_path)
    h.subprocess = FakeSub(types.SimpleNamespace(stdout=None, stderr=None, returncode=2))
    r = nt3_code_mode(h, {"code": "x"})
    assert r["rc"] == 2 and r["out"] == "" and r["err"] == ""


def test_root_timeout(tmp_path):
    h = make_h(tmp_path)
    h.subprocess = FakeSub(exc=_real_subprocess.TimeoutExpired("c", 5))
    r = nt3_code_mode(h, {"code": "x", "timeout_s": 5})
    assert r["ok"] is False and r["err"] == "code_mode: timeout 5s"
    assert r["ms"] == 0 and r["tools"] == sorted(ALLOW)
    assert r["dir"].startswith(str(tmp_path / "code-"))


def test_root_subprocess_exception(tmp_path):
    h = make_h(tmp_path)
    h.subprocess = FakeSub(exc=OSError("x" * 300))
    r = nt3_code_mode(h, {"code": "x"})
    assert r["ok"] is False
    assert r["err"] == "code_mode run: " + "x" * 200
    assert r["dir"].startswith(str(tmp_path))


def test_root_makedirs_failure(tmp_path):
    h = make_h(tmp_path)

    def boom(*a, **k):
        raise PermissionError("nope")

    h.os.makedirs = boom
    r = nt3_code_mode(h, {"code": "x"})
    assert r == {"ok": False, "err": "code_mode dir: nope"}
    assert h.subprocess.calls == []


def test_root_write_failure(tmp_path, monkeypatch):
    h = make_h(tmp_path)
    real_open = open

    def bad_open(path, *a, **k):
        if str(path).endswith("runner.py"):
            raise OSError("disk full")
        return real_open(path, *a, **k)

    monkeypatch.setattr("builtins.open", bad_open)
    r = nt3_code_mode(h, {"code": "x"})
    assert r == {"ok": False, "err": "code_mode write: disk full"}
    assert h.subprocess.calls == []


def test_root_chown_nobody_called_and_errors_ignored(tmp_path, monkeypatch):
    calls = []
    fake = types.ModuleType("gama_codeexec")

    def chown(*a):
        calls.append(a)
        raise RuntimeError("ignored")

    fake.chown_nobody = chown
    monkeypatch.setitem(sys.modules, "gama_codeexec", fake)
    h = make_h(tmp_path)
    r = nt3_code_mode(h, {"code": "x"})
    assert r["ok"] is True
    assert len(calls) == 1 and calls[0][1].endswith("runner.py")


def test_time_elapsed_ms_on_timeout(tmp_path):
    h = make_h(tmp_path)

    class T(FakeTime):
        def __init__(self):
            super().__init__(100.0)

    h.time = T()

    def run(cmd, **kw):
        h.time.now += 2.5
        raise _real_subprocess.TimeoutExpired("c", 5)

    h.subprocess = types.SimpleNamespace(run=run, TimeoutExpired=_real_subprocess.TimeoutExpired)
    r = nt3_code_mode(h, {"code": "x"})
    assert r["ms"] == 2500


# ---- wrapper ----

def test_harness_wrapper_forwards(monkeypatch):
    import gama_harness as gh
    seen = {}

    def fake(harness, args):
        seen["h"] = harness
        seen["a"] = args
        return {"sentinel": 1}

    monkeypatch.setattr(gh, "_nt3_code_mode_core", fake)
    assert gh._nt3_code_mode({"code": "x"}) == {"sentinel": 1}
    assert seen["h"] is sys.modules[gh.__name__]
    assert seen["a"] == {"code": "x"}


def test_harness_namespace_has_deps():
    import gama_harness as gh
    for n in ("_NT3_CODE_ALLOW", "_NT3_CODE_HEADER", "_helper_call", "_nt3_code_broad_enabled",
              "_nt3_code_effective_allow", "_nt3_code_name_denied", "_nt3_code_pack",
              "_nt3_code_preexec", "_nt3_code_static_check", "_nt3_code_token_new", "_nt3_sid",
              "_nt_out_dir", "os", "subprocess", "time"):
        assert hasattr(gh, n), n
    assert gama_nt3_code_mode.nt3_code_mode is nt3_code_mode
