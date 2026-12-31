"""Offline characterization tests for gama_sandbox_tools and the harness wrappers."""
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import types

import pytest

import gama_harness as g
import gama_sandbox_tools as st


def _wrap_ns(tmp_path, **kw):
    sid = kw.pop("sid", "")
    logs = []
    h = types.SimpleNamespace(
        _CUR_SID_V=types.SimpleNamespace(get=lambda: sid),
        _SANDBOX_BYPASS=kw.pop("bypass", re.compile(r"\bsudo\b|\bdocker\b")),
        _SBX_ORIG=types.SimpleNamespace(),
        _bench_net_forced=kw.pop("bench", lambda: False),
        _cwd_effective=lambda: str(tmp_path),
        _fix_timeout_cd=kw.pop("fix", lambda c: c),
        _no_limit=kw.pop("no_limit", lambda: False),
        _re=re,
        _sandbox_mode=kw.pop("mode", lambda: "workspace"),
        _sandbox_wrap_mask_args=kw.pop("masks", lambda: ["--tmpfs", "/secret"]),
        _superadmin=kw.pop("superadmin", lambda s: False),
        log=lambda *a, **k: logs.append(a),
        os=os, time=time,
    )
    h.logs = logs
    return h


@pytest.fixture
def bwrap(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda n: "/usr/bin/" + n if n == "bwrap" else None)


def _argv(s):
    return shlex.split(s)


def _has(argv, seq):
    n = len(seq)
    return any(argv[i:i + n] == seq for i in range(len(argv) - n + 1))


# ---------------- sandbox_wrap_cmd ----------------

def test_wrap_basic_workspace(tmp_path, bwrap):
    h = _wrap_ns(tmp_path)
    out = st.sandbox_wrap_cmd(h, "echo 'hi there'", cwd=str(tmp_path))
    a = _argv(out)
    assert a[0] == "bwrap" and "--unshare-net" in a
    assert _has(a, ["--tmpfs", "/secret"])
    assert _has(a, ["--bind", str(tmp_path), str(tmp_path)])
    assert a[-3:] == ["/bin/bash", "-c", "echo 'hi there'"] or a[-2:] == ["-c", "echo 'hi there'"]
    assert a[a.index("--chdir") + 1] == str(tmp_path)
    assert h._SBX_ORIG.cmd == "echo 'hi there'"


def test_wrap_modes_readonly_net_off(tmp_path, bwrap):
    a = _argv(st.sandbox_wrap_cmd(_wrap_ns(tmp_path, mode=lambda: "readonly"), "ls", cwd=str(tmp_path)))
    assert "--unshare-net" in a and not _has(a, ["--bind", str(tmp_path), str(tmp_path)])
    a = _argv(st.sandbox_wrap_cmd(_wrap_ns(tmp_path, mode=lambda: "net"), "ls", cwd=str(tmp_path)))
    assert "--unshare-net" not in a and _has(a, ["--bind", str(tmp_path), str(tmp_path)])
    for m in ("0", "off", "false", "no", ""):
        assert st.sandbox_wrap_cmd(_wrap_ns(tmp_path, mode=lambda m=m: m), "ls") == "ls"


def test_wrap_superadmin_and_no_limit_return_cmd(tmp_path, bwrap):
    assert st.sandbox_wrap_cmd(_wrap_ns(tmp_path, no_limit=lambda: True), "ls") == "ls"
    h = _wrap_ns(tmp_path, superadmin=lambda s: s == "S1", sid="S1")
    assert st.sandbox_wrap_cmd(h, "ls") == "ls"
    assert not hasattr(h._SBX_ORIG, "cmd")


def test_wrap_bypass_and_empty(tmp_path, bwrap):
    h = _wrap_ns(tmp_path)
    assert st.sandbox_wrap_cmd(h, "sudo ls") == "sudo ls"
    assert st.sandbox_wrap_cmd(h, "") == ""
    assert st.sandbox_wrap_cmd(h, None) is None


def test_wrap_no_bwrap_returns_cmd(tmp_path, monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda n: None)
    assert st.sandbox_wrap_cmd(_wrap_ns(tmp_path), "ls") == "ls"


def test_wrap_secret_guard(tmp_path, bwrap):
    out = st.sandbox_wrap_cmd(_wrap_ns(tmp_path), "cat /etc/gama-harness.env")
    assert out.startswith("echo 'BLOCKED") and out.endswith("exit 3")


def test_wrap_grep_guard_inserts_excludes_and_timeout(tmp_path, bwrap):
    out = st.sandbox_wrap_cmd(_wrap_ns(tmp_path), "grep -rn foo .", cwd=str(tmp_path))
    inner = _argv(out)[-1]
    assert inner.startswith("timeout 15 grep")
    assert "--exclude-dir=node_modules" in inner and "--exclude-dir=.git" in inner
    inner = _argv(st.sandbox_wrap_cmd(_wrap_ns(tmp_path), "grep -r --include=*.py x .", cwd=str(tmp_path)))[-1]
    assert inner == "grep -r --include=*.py x ."


def test_wrap_fix_timeout_cd_applied(tmp_path, bwrap):
    h = _wrap_ns(tmp_path, fix=lambda c: c.replace("timeout 5 cd x &&", "cd x && timeout 5"))
    out = st.sandbox_wrap_cmd(h, "timeout 5 cd x && ls", cwd=str(tmp_path))
    assert _argv(out)[-1] == "cd x && timeout 5 ls"
    assert h._SBX_ORIG.cmd == "cd x && timeout 5 ls"
    assert any("SHELL_TIMEOUT_CD_FIX_V1" in str(l[0]) for l in h.logs)


def test_wrap_net_tokens_switch_to_net(tmp_path, bwrap):
    a = _argv(st.sandbox_wrap_cmd(_wrap_ns(tmp_path), "curl http://x", cwd=str(tmp_path)))
    assert "--unshare-net" not in a


def test_wrap_script_with_net_usage(tmp_path, bwrap):
    (tmp_path / "s.py").write_text("import requests\n")
    (tmp_path / "t.py").write_text("print(1)\n")
    # no script-content import heuristic: both scripts run workspace-restricted (--unshare-net)
    a = _argv(st.sandbox_wrap_cmd(_wrap_ns(tmp_path), "python3 s.py", cwd=str(tmp_path)))
    assert "--unshare-net" in a
    a = _argv(st.sandbox_wrap_cmd(_wrap_ns(tmp_path), "python3 t.py", cwd=str(tmp_path)))
    assert "--unshare-net" in a


def test_wrap_bench_forces_no_net(tmp_path, bwrap):
    h = _wrap_ns(tmp_path, bench=lambda: True, mode=lambda: "net")
    a = _argv(st.sandbox_wrap_cmd(h, "curl http://x && pytest", cwd=str(tmp_path)))
    assert "--unshare-net" in a and _has(a, ["--bind", str(tmp_path), str(tmp_path)])


def test_wrap_net_mode_test_runner_passthrough(tmp_path, bwrap):
    h = _wrap_ns(tmp_path, mode=lambda: "net")
    assert st.sandbox_wrap_cmd(h, "pytest -x") == "pytest -x"
    h = _wrap_ns(tmp_path, mode=lambda: "workspace")
    assert st.sandbox_wrap_cmd(h, "pytest -x", cwd=str(tmp_path)).startswith("bwrap")


def test_wrap_default_cwd_and_home(tmp_path, bwrap, monkeypatch):
    monkeypatch.setenv("HOME", "/h/me")
    a = _argv(st.sandbox_wrap_cmd(_wrap_ns(tmp_path), "ls"))
    assert a[a.index("--chdir") + 1] == str(tmp_path)
    assert _has(a, ["--setenv", "HOME", "/h/me"])


def test_wrap_internal_error_returns_cmd(tmp_path, bwrap):
    def boom():
        raise RuntimeError("x")
    assert st.sandbox_wrap_cmd(_wrap_ns(tmp_path, masks=boom), "ls", cwd=str(tmp_path)) == "ls"


# ---------------- sandbox_shell ----------------

class _Sub:
    TimeoutExpired = subprocess.TimeoutExpired

    def __init__(self, result=None, exc=None):
        self.result, self.exc, self.calls = result, exc, []

    def run(self, argv, **kw):
        self.calls.append((argv, kw))
        if self.exc:
            raise self.exc
        return self.result


def _res(rc=0, out="o", err=""):
    return types.SimpleNamespace(returncode=rc, stdout=out, stderr=err)


def _shell_ns(tmp_path, which=None, sub=None, **kw):
    which = which if which is not None else {"bwrap": "/usr/bin/bwrap"}
    return types.SimpleNamespace(
        _SANDBOX_ETC_ALLOW=kw.pop("etc", [str(tmp_path / "etcf"), "/nonexistent_zz"]),
        _SANDBOX_HIDE_TREES=kw.pop("hide", ["/root/.ssh"]),
        _SANDBOX_MASK_DIRS=kw.pop("mdirs", [str(tmp_path / "md")]),
        _SANDBOX_MASK_FILES=kw.pop("mfiles", [str(tmp_path / "mf")]),
        _SANDBOX_MASK_GLOBS=kw.pop("mglobs", [str(tmp_path / "gl*")]),
        _add_noninteractive_defaults=lambda e: e.setdefault("CI", "1"),
        _env_scrub=kw.pop("scrub", lambda s: s),
        _info_leak_block=kw.pop("leak", lambda c: ""),
        _sandbox_cwd_mode=kw.pop("cwdmode", lambda c: (c, True)),
        _truncate_middle=kw.pop("trunc", lambda s, n: s),
        json=json, os=os, time=time,
        shutil=types.SimpleNamespace(which=lambda n: which.get(n)),
        subprocess=sub or _Sub(_res()),
        log=lambda *a, **k: None,
    )


def test_shell_requires_cmd(tmp_path):
    h = _shell_ns(tmp_path)
    assert st.sandbox_shell(h, None) == {"ok": False, "err": "cmd je obavezan"}
    assert st.sandbox_shell(h, {"cmd": "  "})["ok"] is False


def test_shell_info_leak_blocked(tmp_path):
    h = _shell_ns(tmp_path, leak=lambda c: "nope")
    r = st.sandbox_shell(h, {"cmd": "env"})
    assert r == {"ok": False, "err": "nope", "blocked": "policy_info_leak", "engine": "sandbox"}
    assert h.subprocess.calls == []


def test_shell_bwrap_argv_and_result(tmp_path):
    (tmp_path / "mf").write_text("s")
    (tmp_path / "md").mkdir()
    (tmp_path / "etcf").write_text("e")
    (tmp_path / "gl1").mkdir()
    (tmp_path / "gl2").write_text("x")
    sub = _Sub(_res(0, "out", "er"))
    h = _shell_ns(tmp_path, sub=sub)
    cwd = str(tmp_path)
    r = st.sandbox_shell(h, {"cmd": " echo hi ", "cwd": cwd, "timeout": 5})
    assert r["ok"] and r["rc"] == 0 and r["out"] == "out" and r["err"] == "er"
    assert r["engine"] == "bwrap" and r["net"] is False and r["cwd"] == cwd and isinstance(r["ms"], int)
    argv, kw = sub.calls[0]
    assert argv[0] == "/usr/bin/bwrap" and "--unshare-net" in argv
    assert argv[-3:] == ["/bin/bash", "-lc", "echo hi"]
    assert _has(argv, ["--ro-bind", "/dev/null", str(tmp_path / "mf")])
    assert _has(argv, ["--tmpfs", str(tmp_path / "md")])
    assert _has(argv, ["--tmpfs", str(tmp_path / "gl1")])
    assert _has(argv, ["--ro-bind", "/dev/null", str(tmp_path / "gl2")])
    assert _has(argv, ["--ro-bind", str(tmp_path / "etcf"), str(tmp_path / "etcf")])
    assert "/nonexistent_zz" not in argv
    assert _has(argv, ["--tmpfs", "/root/.ssh"])
    assert _has(argv, ["--bind", cwd, cwd])
    assert kw["timeout"] == 5 and kw["cwd"] == cwd and kw["capture_output"] and kw["text"]
    assert kw["env"]["HOME"] == "/tmp" and kw["env"]["CI"] == "1"
    assert argv[argv.index("--clearenv") + 1] == "--setenv"


def test_shell_net_true_and_ro_cwd_and_tmp(tmp_path):
    sub = _Sub(_res())
    h = _shell_ns(tmp_path, sub=sub, cwdmode=lambda c: (c, False))
    st.sandbox_shell(h, {"cmd": "x", "cwd": "/tmp/ws", "net": True})
    argv = sub.calls[0][0]
    assert "--unshare-net" not in argv
    assert _has(argv, ["--ro-bind", "/tmp/ws", "/tmp/ws"])
    sub2 = _Sub(_res())
    st.sandbox_shell(_shell_ns(tmp_path, sub=sub2), {"cmd": "x"})
    a2 = sub2.calls[0][0]
    assert not _has(a2, ["--bind", "/tmp", "/tmp"]) and not _has(a2, ["--ro-bind", "/tmp", "/tmp"])


def test_shell_timeout_clamping(tmp_path):
    for given, want in ((0, 60), (-5, 1), (9999, 300), ("abc", 60), (None, 60)):
        sub = _Sub(_res())
        st.sandbox_shell(_shell_ns(tmp_path, sub=sub), {"cmd": "x", "timeout": given})
        assert sub.calls[0][1]["timeout"] == want, given


def test_shell_cwd_rejected(tmp_path):
    h = _shell_ns(tmp_path, cwdmode=lambda c: ("", "cwd not allowed"))
    assert st.sandbox_shell(h, {"cmd": "x"}) == {"ok": False, "err": "cwd not allowed"}


def test_shell_nonzero_rc_scrub_truncate(tmp_path):
    seen = []
    h = _shell_ns(tmp_path, sub=_Sub(_res(2, "SECRET", None)),
                  scrub=lambda s: s.replace("SECRET", "***"),
                  trunc=lambda s, n: (seen.append(n) or s))
    r = st.sandbox_shell(h, {"cmd": "x"})
    assert r["ok"] is False and r["rc"] == 2 and r["out"] == "***" and r["err"] == ""
    assert seen == [8000, 4000]


def test_shell_timeout_and_exception(tmp_path):
    h = _shell_ns(tmp_path, sub=_Sub(exc=subprocess.TimeoutExpired("x", 3)))
    r = st.sandbox_shell(h, {"cmd": "x", "timeout": 3})
    assert r["ok"] is False and r["err"] == "timeout after 3s" and r["timeout"] == 3 and r["engine"] == "bwrap"
    h = _shell_ns(tmp_path, sub=_Sub(exc=OSError("bad")))
    assert st.sandbox_shell(h, {"cmd": "x"}) == {"ok": False, "err": "sandbox_shell: bad", "engine": "bwrap"}


def test_shell_no_engine(tmp_path):
    r = st.sandbox_shell(_shell_ns(tmp_path, which={}), {"cmd": "x"})
    assert r["blocked"] == "sandbox_required" and r["ok"] is False


def test_shell_srt_fallback(tmp_path):
    seen = {}

    class S(_Sub):
        def run(self, argv, **kw):
            with open(argv[2]) as f:
                seen["cfg"] = json.load(f)
            seen["path"] = argv[2]
            return super().run(argv, **kw)

    sub = S(_res(0, "ok"))
    h = _shell_ns(tmp_path, which={"srt": "/usr/bin/srt"}, sub=sub)
    r = st.sandbox_shell(h, {"cmd": "echo 1", "cwd": "/tmp/ws"})
    assert r["engine"] == "srt" and r["ok"]
    argv = sub.calls[0][0]
    assert argv[0] == "/usr/bin/srt" and argv[1] == "-s" and argv[3:] == ["-c", "echo 1"]
    cfg = seen["cfg"]
    assert cfg["filesystem"]["allowWrite"] == ["/tmp", "/tmp/ws"]
    assert "~" in cfg["filesystem"]["denyRead"] and str(tmp_path / "mf") in cfg["filesystem"]["denyRead"]
    assert cfg["network"]["deniedDomains"] == ["*"]
    assert not os.path.exists(seen["path"])


def test_shell_srt_rejects_net(tmp_path):
    h = _shell_ns(tmp_path, which={"srt": "/usr/bin/srt"})
    r = st.sandbox_shell(h, {"cmd": "x", "net": True})
    assert r["ok"] is False and r["engine"] == "srt" and r["net"] is True and "rejected" in r["err"]
    assert h.subprocess.calls == []


# ---------------- harness wrappers ----------------

def test_wrapper_wrap_cmd_kwargs(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_sandbox_wrap_cmd_core",
                        lambda h, cmd, cwd=None: seen.update(h=h, cmd=cmd, cwd=cwd) or "R")
    assert g._sandbox_wrap_cmd("ls", cwd="/x") == "R"
    assert seen == {"h": sys.modules[g.__name__], "cmd": "ls", "cwd": "/x"}
    g._sandbox_wrap_cmd("ls")
    assert seen["cwd"] is None


def test_wrapper_shell_passthrough(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_sandbox_shell_core", lambda h, a: seen.update(h=h, a=a) or {"ok": 1})
    assert g._sandbox_shell({"cmd": "x"}) == {"ok": 1}
    assert seen["h"] is sys.modules[g.__name__] and seen["a"] == {"cmd": "x"}


def test_wrapper_live_empty_cmd():
    assert g._sandbox_shell({}) == {"ok": False, "err": "cmd je obavezan"}
