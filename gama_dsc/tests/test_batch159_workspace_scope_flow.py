"""Batch 159: default acceptEdits edits are workspace-scoped (outside writes -> ask).

Offline/deterministic: real gama_permissions.check + gama_permission_modes.apply_mode /
apply_profile_gate run through gama_core.tools.exec_tool_hooks; the core is a recording fake.
"""
import contextvars
import json
import os
import sys
import threading
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_core.tools.exec_tool_hooks import exec_tool_hooks  # noqa: E402

PRE_OK = {"blocked": False, "args": None, "context": [], "reason": "", "ran": 0, "errors": []}

_ENV_CLEAR = (
    "GAMA_PERMISSION_MODE", "GAMA_DEFAULT_PERMISSION_MODE", "GAMA_WORKSPACE_SCOPE",
    "GAMA_FS_EXTRA_ROOTS", "GAMA_PRODUCT_STRICT", "GAMA_PUBLIC", "GAMA_PERMISSIONS_DEFAULT",
    "GAMA_PROFILE_ENFORCE_FS_ROOTS",
)


def make_h():
    h = types.SimpleNamespace()
    h.logs, h.core_calls = [], []
    h.PLAN_WRITE_TOOLS = {"fs_write", "bash", "schedule", "git"}
    h._APPROVAL_FIELD = "_approved"
    h._BATCH_N = {}
    h._CUR_SID_V = contextvars.ContextVar("sid_b159", default="s159")
    h._TOOL_CALL_ID_V = contextvars.ContextVar("cid_b159", default="")

    def _core(name, args):
        h.core_calls.append((name, dict(args)))
        return {"ok": True}

    h._EXEC_TOOL_CORE = _core
    h._HOOKS_STATS = dict(pre=0, post=0, blocked=0, last=None)
    h._LOOP_GUARD = {}
    h._PLAN_READ_ACTIONS = {"list", "status", "diff"}
    h._PUBLIC_BLOCKED_TOOLS = set()
    h._TIMEOUT_CLEANED = set()
    h._TIMEOUT_CLEANED_LOCK = threading.Lock()
    h._approval_has_args = lambda a: False
    h._approval_record = lambda *a, **k: None
    h._approval_strip_args = lambda a: dict((k, v) for k, v in a.items() if k != "_approved")
    h._emit_change = lambda *a, **k: None
    h._external_profile = lambda: False
    h._hooks_admin = lambda action, name, a: {"ok": True}
    h._no_limit = lambda: False
    h._plan_mode_active = lambda: False
    h._policy_ask_result = lambda cn, kind, rec=None, args=None: {"ok": False, "ask": kind}
    h._profile = lambda: "external"
    h._sa_bypass = lambda *a: False
    h._scope_write_check = lambda cn, a, sid: None
    h._self_admin = lambda args: {"ok": True}
    h._superadmin = lambda: False
    h._tool_canon = lambda n: str(n)
    h._toolset_allowed = lambda n: True
    h._toolset_current = lambda: {"a"}
    h._truncate = lambda s, n=100: str(s)[:n]
    h.json, h.os, h.time = json, os, __import__("time")
    h.log = lambda m, lvl="info": h.logs.append((lvl, m))
    h._run_hooks = lambda event, payload, tool=None: dict(PRE_OK)
    return h


@pytest.fixture
def env(monkeypatch, tmp_path):
    for k in _ENV_CLEAR:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("GAMA_PROFILE", "external")
    monkeypatch.setenv("GAMA_APPROVALS_FLOW", "0")
    import gama_permissions
    monkeypatch.setattr(gama_permissions, "_load_rules", lambda: [])
    ws = tmp_path / "b159_ws"
    out = tmp_path / "b159_outside"
    ws.mkdir()
    out.mkdir()
    monkeypatch.chdir(ws)
    return types.SimpleNamespace(ws=ws, out=out, tmp=tmp_path, h=make_h())


def run(env, name, args):
    return exec_tool_hooks(env.h, name, args)


def assert_ask_outside(env, r):
    assert r.get("ok") is False
    assert r.get("needs_confirm") is True
    assert r.get("effect") == "ask"
    assert r.get("denied") == "permission_rules"
    assert "path_outside_workspace" in json.dumps(r.get("profile") or {}) or \
        "path_outside_workspace" in str(r.get("err"))
    assert env.h.core_calls == []


def test_inside_cwd_allowed(env):
    p = "b159_inside.txt"
    r = run(env, "fs_write", {"path": p, "content": "x"})
    assert r.get("ok") is True
    assert env.h.core_calls and env.h.core_calls[0][0] == "fs_write"
    assert not (env.ws / p).exists()  # fake core: no real write


def test_outside_cwd_asks(env):
    r = run(env, "fs_write", {"path": str(env.out / "b159_o.txt"), "content": "x"})
    assert_ask_outside(env, r)
    assert not (env.out / "b159_o.txt").exists()


def test_yolo_outside_reaches_core(env, monkeypatch):
    monkeypatch.setenv("GAMA_PERMISSION_MODE", "yolo")
    r = run(env, "fs_write", {"path": str(env.out / "b159_y.txt"), "content": "x"})
    assert r.get("ok") is True
    assert len(env.h.core_calls) == 1


def test_scope_off_outside_reaches_core(env, monkeypatch):
    monkeypatch.setenv("GAMA_WORKSPACE_SCOPE", "off")
    r = run(env, "fs_write", {"path": str(env.out / "b159_off.txt"), "content": "x"})
    assert r.get("ok") is True
    assert len(env.h.core_calls) == 1


def test_extra_roots_allow_outside(env, monkeypatch):
    monkeypatch.setenv("GAMA_FS_EXTRA_ROOTS", str(env.out))
    r = run(env, "fs_write", {"path": str(env.out / "b159_x.txt"), "content": "x"})
    assert r.get("ok") is True
    assert len(env.h.core_calls) == 1


def test_multi_file_edit_outside_asks(env):
    edits = [{"path": "b159_in.txt", "old": "a", "new": "b"},
             {"path": str(env.out / "b159_me.txt"), "old": "a", "new": "b"}]
    r = run(env, "multi_file_edit", {"edits": edits})
    assert_ask_outside(env, r)


def test_apply_patch_outside_asks(env):
    target = str(env.out / "b159_p.txt")
    patch = "--- a/%s\n+++ b/%s\n@@ -1 +1 @@\n-a\n+b\n" % (target, target)
    r = run(env, "apply_patch", {"patch": patch})
    assert_ask_outside(env, r)


def test_symlink_escape_asks(env):
    link = env.ws / "b159_link"
    try:
        os.symlink(str(env.out), str(link))
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unsupported")
    r = run(env, "fs_write", {"path": "b159_link/esc.txt", "content": "x"})
    assert_ask_outside(env, r)
    assert not (env.out / "esc.txt").exists()


def test_explicit_deny_stays_deny_under_scope(env, monkeypatch):
    import gama_permissions
    rules = [{"action": "edit", "resource": "*b159_denied*", "effect": "deny"}]
    monkeypatch.setattr(gama_permissions, "_load_rules", lambda: list(rules))
    for path in ("b159_denied_in.txt", str(env.out / "b159_denied_out.txt")):
        env.h.core_calls.clear()
        r = run(env, "fs_write", {"path": path, "content": "x"})
        assert r.get("ok") is False
        assert r.get("effect") == "deny"
        assert r.get("needs_confirm") is False
        assert env.h.core_calls == []


def test_write_alias_file_path_outside_asks(env):
    r = run(env, "Write", {"file_path": str(env.out / "b159_w.txt"), "content": "x"})
    assert_ask_outside(env, r)


def test_mcp_fs_write_outside_asks(env):
    r = run(env, "mcp__fs_write", {"path": str(env.out / "b159_mcp.txt"), "content": "x"})
    assert_ask_outside(env, r)


def test_move_to_outside_asks(env):
    r = run(env, "fs_move", {"src": "b159_in.txt", "to": str(env.out / "b159_to.txt")})
    assert_ask_outside(env, r)
