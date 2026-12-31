"""Offline characterization tests for gama_local_shell and the harness wrapper."""
import contextvars
import os
import re
import sys
import threading
import time
import types

import gama_harness as g
import gama_local_shell as ls


def _ns(tmp_path, **kw):
    logs = []
    pg = []
    spawns = []
    h = types.SimpleNamespace(
        os=os, threading=threading, time=time,
        _CUR_SID_V=contextvars.ContextVar("sid", default=""),
        _TOOL_CALL_ID_V=contextvars.ContextVar("cid", default=""),
        _TOOL_DEADLINE_V=contextvars.ContextVar("dl", default=0),
        _TEST_MASK_RE=re.compile(r"pytest|unittest"),
        _bench_net_block=lambda c: None,
        _cwd_effective=lambda: str(tmp_path),
        _env_scrub=lambda s: s,
        _external_profile=lambda: False,
        _fastio_shell_cached=lambda c, cwd=None: None,
        _fastio_shell_store=lambda c, o, cwd=None: None,
        _info_leak_block=lambda c: None,
        _noninteractive_shell_env=lambda: dict(os.environ, NONINT="1"),
        _pgid_register=lambda pid, key: pg.append(("reg", key)),
        _pgid_unregister=lambda pid, key: pg.append(("unreg", key)),
        _profile=lambda: "full",
        _require_sandbox_enabled=lambda: False,
        _sandbox_cmd_list=lambda c, cwd: None,
        _sandbox_required_block=lambda c, cwd: {"ok": False, "blocked": "sandbox_required"},
        _self_restart_block=lambda c: None,
        _shell_env_scrub=lambda: dict(os.environ, SCRUBBED="1"),
        _sid_last_dir_get=lambda: "",
        _stash_note=lambda c, d: None,
        _truncate_middle=lambda s, n: s if len(s) <= n else s[:n],
        _work_keep_note=lambda c, d: None,
        emit_event=lambda e: None,
        log=lambda *a, **k: logs.append(a),
    )

    def spawn(**k):
        spawns.append(k)
        return {"ok": True, "pid": 1}

    h._nt_spawn = spawn
    for k, v in kw.items():
        setattr(h, k, v)
    h._logs, h._pg, h._spawns = logs, pg, spawns
    return h


def test_normal_command(tmp_path):
    h = _ns(tmp_path)
    r = ls.local_shell_raw(h, "echo hi; echo err 1>&2")
    assert r["ok"] is True and r["rc"] == 0
    assert r["out"] == "hi\n\nerr\n"
    assert r["node"] == "local" and r["cwd"] == str(tmp_path)
    assert r["sandboxed"] is False and r["masked"] is False
    assert [x[0] for x in h._pg] == ["reg", "unreg"]


def test_nonzero_rc_and_masked(tmp_path):
    h = _ns(tmp_path)
    r = ls.local_shell_raw(h, "echo pytest; exit 3")
    assert r["ok"] is False and r["rc"] == 3
    assert r["masked"] is True


def test_cached_fastio(tmp_path):
    h = _ns(tmp_path, _fastio_shell_cached=lambda c, cwd=None: "CACHED")
    r = ls.local_shell_raw(h, "ls")
    assert r == {"ok": True, "rc": 0, "out": "CACHED", "node": "local",
                 "cached": True, "cwd": str(tmp_path), "masked": False}


def test_store_called_on_success(tmp_path):
    stored = []
    h = _ns(tmp_path, _fastio_shell_store=lambda c, o, cwd=None: stored.append((c, o, cwd)))
    ls.local_shell_raw(h, "echo x")
    assert stored == [("echo x", "x\n", str(tmp_path))]


def test_guards_block(tmp_path):
    h = _ns(tmp_path, _info_leak_block=lambda c: "leak")
    r = ls.local_shell_raw(h, "cat secrets")
    assert r["blocked"] == "policy_info_leak" and r["err"] == "leak"
    h = _ns(tmp_path, _bench_net_block=lambda c: {"ok": False, "blocked": "net"})
    assert ls.local_shell_raw(h, "curl x") == {"ok": False, "blocked": "net"}
    h = _ns(tmp_path, _self_restart_block=lambda c: "no")
    r = ls.local_shell_raw(h, "systemctl restart x")
    assert r["blocked"] == "self_restart"


def test_background_spawn_plain(tmp_path):
    h = _ns(tmp_path)
    r = ls.local_shell_raw(h, "sleep 5", bg=True)
    assert h._spawns == [{"argv": ["/bin/sh", "-c", "sleep 5"], "cwd": str(tmp_path), "env_clean": True}]
    assert r["node"] == "local" and r["sandboxed"] is False and r["ok"] is True


def test_background_trailing_ampersand_and_sandbox(tmp_path):
    h = _ns(tmp_path, _sandbox_cmd_list=lambda c, cwd: ["bwrap", "--", c])
    r = ls.local_shell_raw(h, "serve &")
    assert h._spawns[0]["argv"] == ["bwrap", "--", "serve"]
    assert r["sandboxed"] is True


def test_background_require_sandbox_block(tmp_path):
    h = _ns(tmp_path, _require_sandbox_enabled=lambda: True)
    r = ls.local_shell_raw(h, "serve", bg=True)
    assert r["blocked"] == "sandbox_required" and h._spawns == []


def test_background_sandbox_list_exception(tmp_path):
    def boom(c, cwd):
        raise RuntimeError("x")
    h = _ns(tmp_path, _sandbox_cmd_list=boom)
    ls.local_shell_raw(h, "serve", bg=True)
    assert h._spawns[0]["argv"][0] == "/bin/sh"


def test_cwd_override_and_fallbacks(tmp_path):
    sub = tmp_path / "sub"
    sub.mkdir()
    h = _ns(tmp_path)
    r = ls.local_shell_raw(h, "pwd", cwd=str(sub))
    assert r["cwd"] == str(sub) and r["out"].strip() == str(sub.resolve())
    # nonexistent -> effective
    r = ls.local_shell_raw(h, "pwd", cwd=str(tmp_path / "nope"))
    assert r["cwd"] == str(tmp_path)
    # sid last dir used when no cwd
    h = _ns(tmp_path, _sid_last_dir_get=lambda: str(sub))
    assert ls.local_shell_raw(h, "true")["cwd"] == str(sub)


def test_require_sandbox_without_bwrap_blocks(tmp_path):
    h = _ns(tmp_path, _require_sandbox_enabled=lambda: True)
    r = ls.local_shell_raw(h, "echo hi")
    assert r == {"ok": False, "blocked": "sandbox_required"}


def test_sandbox_cmd_list_path(tmp_path, monkeypatch):
    import subprocess
    calls = {}

    class P:
        pid = 4242
        returncode = 0
        stdout = __import__("io").StringIO("boxed\n")
        stderr = __import__("io").StringIO("")

        def wait(self, timeout=None):
            return 0

    def fake_popen(argv, **kw):
        calls["argv"], calls["kw"] = argv, kw
        return P()

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    h = _ns(tmp_path, _sandbox_cmd_list=lambda c, cwd: ["bwrap", "x"],
            _require_sandbox_enabled=lambda: True)
    r = ls.local_shell_raw(h, "echo boxed")
    assert calls["argv"] == ["bwrap", "x"]
    assert calls["kw"]["shell"] is False and calls["kw"]["env"]["SCRUBBED"] == "1"
    assert r["sandboxed"] is True and r["out"] == "boxed\n" and r["ok"] is True
    assert any("SANDBOX_EXEC_V1" in str(a[0]) for a in h._logs)


def test_fallback_warning_once(tmp_path):
    h = _ns(tmp_path, _profile=lambda: "desktop")
    ls.local_shell_raw(h, "true")
    ls.local_shell_raw(h, "true")
    warns = [a for a in h._logs if "SANDBOX_FALLBACK_V1" in str(a[0])]
    assert len(warns) == 1 and warns[0][1] == "warn"
    assert h.__dict__["_SBX_FALLBACK_WARNED"] == {"warn"}


def test_no_fallback_warning_full_profile(tmp_path):
    h = _ns(tmp_path)
    ls.local_shell_raw(h, "true")
    assert not [a for a in h._logs if "SANDBOX_FALLBACK_V1" in str(a[0])]


def test_env_noninteractive_vs_external(tmp_path):
    h = _ns(tmp_path)
    r = ls.local_shell_raw(h, "echo $NONINT:$SCRUBBED:$PYTHONUNBUFFERED")
    assert r["out"].strip() == "1::1"
    h = _ns(tmp_path, _external_profile=lambda: True)
    r = ls.local_shell_raw(h, "echo $NONINT:$SCRUBBED:$PYTHONUNBUFFERED")
    assert r["out"].strip() == ":1:1"


def test_env_exception_falls_back_to_inherited(tmp_path):
    def boom():
        raise RuntimeError
    h = _ns(tmp_path, _noninteractive_shell_env=boom)
    r = ls.local_shell_raw(h, "echo ok")
    assert r["ok"] is True and r["out"] == "ok\n"


def test_timeout(tmp_path):
    h = _ns(tmp_path)
    r = ls.local_shell_raw(h, "echo start; sleep 10", timeout=0.5)
    assert r["ok"] is False and r["timeout"] is True
    assert r["err"] == "timeout 0.5s" and r["node"] == "local"
    assert r["killed_pgid"] > 0 and r["cwd"] == str(tmp_path)
    assert "out" in r
    assert any("PROC_GROUP_KILL_V1" in str(a[0]) for a in h._logs)


def test_tool_deadline_expired(tmp_path):
    h = _ns(tmp_path)
    h._TOOL_DEADLINE_V.set(time.monotonic() - 1)
    r = ls.local_shell_raw(h, "echo no", timeout=5)
    assert r["timeout"] is True and r["killed_pgid"] == 0 and r["out"] == ""
    assert r["err"] == "timeout 5s"


def test_tool_deadline_shortens_timeout(tmp_path):
    h = _ns(tmp_path)
    h._TOOL_DEADLINE_V.set(time.monotonic() + 0.4)
    t0 = time.monotonic()
    r = ls.local_shell_raw(h, "sleep 10", timeout=60)
    assert r["timeout"] is True and time.monotonic() - t0 < 5


def test_call_id_registration_and_events(tmp_path):
    events = []
    h = _ns(tmp_path, emit_event=events.append)
    h._CUR_SID_V.set("sid1")
    h._TOOL_CALL_ID_V.set("c1")
    ls.local_shell_raw(h, "echo a")
    assert ("reg", "sid1") in h._pg and ("reg", "call:c1") in h._pg
    assert ("unreg", "call:c1") in h._pg
    assert events and events[0]["stream"] == "stdout" and events[0]["sid"] == "sid1"


def test_output_truncated_and_scrubbed(tmp_path):
    h = _ns(tmp_path, _env_scrub=lambda s: s.replace("SECRET", "***"),
            _truncate_middle=lambda s, n: s[:5])
    r = ls.local_shell_raw(h, "echo SECRET SECRET")
    assert r["out"] == "SECRE"
    h = _ns(tmp_path, _env_scrub=lambda s: s.replace("SECRET", "***"))
    assert ls.local_shell_raw(h, "echo SECRET")["out"] == "***\n"


def test_popen_error_shape(tmp_path, monkeypatch):
    import subprocess

    def boom(*a, **k):
        raise OSError("nope")
    monkeypatch.setattr(subprocess, "Popen", boom)
    h = _ns(tmp_path)
    r = ls.local_shell_raw(h, "echo x")
    assert r == {"ok": False, "err": "nope", "node": "local", "cwd": str(tmp_path)}


def test_stash_and_work_keep_exceptions_ignored(tmp_path):
    def boom(c, d):
        raise RuntimeError
    h = _ns(tmp_path, _stash_note=boom, _work_keep_note=boom)
    assert ls.local_shell_raw(h, "true")["ok"] is True


def test_wrapper_forwards_kwargs(monkeypatch):
    seen = {}

    def fake(harness, cmd, **kw):
        seen["h"], seen["cmd"], seen["kw"] = harness, cmd, kw
        return {"ok": True}

    monkeypatch.setattr(g, "_local_shell_raw_core", fake)
    assert g._local_shell_raw("ls", timeout=7, cwd="/x", bg=True) == {"ok": True}
    assert seen["h"] is sys.modules[g.__name__]
    assert seen["cmd"] == "ls"
    assert seen["kw"] == {"timeout": 7, "cwd": "/x", "bg": True}


def test_wrapper_defaults(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_local_shell_raw_core",
                        lambda h, c, **kw: seen.update(kw=kw) or {})
    g._local_shell_raw("ls")
    assert seen["kw"] == {"timeout": 600, "cwd": None, "bg": False}
