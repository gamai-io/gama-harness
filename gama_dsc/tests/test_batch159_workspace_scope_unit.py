"""Batch 159 (P0-3a): workspace-scoped edits by default. Deterministic, offline."""

import ast
import os
from pathlib import Path

import pytest

from gama_core.runtime import permission_modes as PM
from gama_core.runtime import permission_profiles as PP

ROOT = Path(__file__).resolve().parents[2]
SCOPE_ENVS = ("GAMA_WORKSPACE_SCOPE", "GAMA_WORKDIR", "GAMA_PROJECT_DIR",
              "GAMA_FS_EXTRA_ROOTS", "GAMA_PERMISSION_MODE",
              "GAMA_PROFILE_ENFORCE_FS_ROOTS", "GAMA_GUARDIAN")


@pytest.fixture
def ws(tmp_path, monkeypatch):
    for k in SCOPE_ENVS:
        monkeypatch.delenv(k, raising=False)
    root = tmp_path / "ws"
    root.mkdir()
    other = tmp_path / "other"
    other.mkdir()
    monkeypatch.chdir(root)
    return root, other


def _real(p):
    return os.path.realpath(str(p))


def _roots(**kw):
    return [_real(r) for r in PP.workspace_roots(**kw)]


# ---------------------------------------------------------------- workspace_roots

def test_roots_default_is_cwd(ws):
    root, _ = ws
    assert _roots() == [_real(root)]


def test_roots_explicit_cwd(ws, tmp_path):
    _, other = ws
    assert _roots(cwd=str(other))[0] == _real(other)


def test_roots_env_workdir_project_extra(ws, monkeypatch, tmp_path):
    root, other = ws
    a = tmp_path / "a"
    b = tmp_path / "b"
    c = tmp_path / "c"
    for d in (a, b, c):
        d.mkdir()
    monkeypatch.setenv("GAMA_WORKDIR", str(a))
    monkeypatch.setenv("GAMA_PROJECT_DIR", str(b))
    monkeypatch.setenv("GAMA_FS_EXTRA_ROOTS", os.pathsep.join([str(c), str(other)]))
    got = _roots()
    for d in (root, a, b, c, other):
        assert _real(d) in got


def test_roots_dedupe(ws, monkeypatch):
    root, _ = ws
    monkeypatch.setenv("GAMA_WORKDIR", str(root))
    monkeypatch.setenv("GAMA_PROJECT_DIR", str(root))
    monkeypatch.setenv("GAMA_FS_EXTRA_ROOTS", os.pathsep.join([str(root), str(root)]))
    assert _roots().count(_real(root)) == 1


def test_roots_extra_param(ws, tmp_path):
    x = tmp_path / "x"
    x.mkdir()
    assert _real(x) in _roots(extra=[str(x)])


def test_roots_ignores_blank_env(ws, monkeypatch):
    root, _ = ws
    monkeypatch.setenv("GAMA_FS_EXTRA_ROOTS", os.pathsep + " " + os.pathsep)
    monkeypatch.setenv("GAMA_WORKDIR", "")
    assert _roots() == [_real(root)]


# ------------------------------------------------- write_paths_outside_workspace

def _out(tool, args, profile=None, cwd=None):
    prof = profile if profile is not None else PP.get_profile("acceptEdits")
    res = PP.write_paths_outside_workspace(prof, tool, args, cwd=cwd)
    return [_real(x) for x in res]


def test_relative_inside_is_clean(ws):
    assert _out("fs_write", {"path": "sub/file.txt"}) == []


def test_absolute_inside_is_clean(ws):
    root, _ = ws
    assert _out("fs_write", {"path": str(root / "a.txt")}) == []


def test_absolute_outside_reported(ws):
    _, other = ws
    res = _out("fs_write", {"path": str(other / "a.txt")})
    assert res == [_real(other / "a.txt")]


def test_dotdot_escape(ws):
    root, other = ws
    res = _out("fs_write", {"path": "../other/x.txt"})
    assert res == [_real(other / "x.txt")]


def test_dotdot_staying_inside(ws):
    assert _out("fs_write", {"path": "a/../b.txt"}) == []


def test_symlink_escape(ws):
    root, other = ws
    link = root / "link"
    link.symlink_to(other, target_is_directory=True)
    res = _out("fs_write", {"path": "link/x.txt"})
    assert res == [_real(other / "x.txt")]


def test_relative_resolved_against_arg_cwd(ws):
    root, other = ws
    res = _out("fs_write", {"path": "x.txt", "cwd": str(other)})
    assert _real(other / "x.txt") in res


def test_relative_resolved_against_workdir_arg(ws):
    root, other = ws
    res = _out("fs_write", {"path": "x.txt", "workdir": str(other)})
    assert _real(other / "x.txt") in res


def test_relative_against_process_cwd_inside(ws):
    assert _out("write_file", {"file": "n.txt"}) == []


def test_multiple_keys(ws):
    root, other = ws
    res = _out("fs_move", {"src": "a.txt", "dst": str(other / "b.txt")})
    assert res == [_real(other / "b.txt")]
    res = _out("fs_copy", {"source": str(other / "s"), "dest": "d"})
    assert res == [_real(other / "s")]


def test_paths_and_files_lists(ws):
    root, other = ws
    res = _out("multi_file_edit", {"paths": ["ok.txt", str(other / "p.txt")],
                                   "files": [str(other / "f.txt")]})
    assert set(res) == {_real(other / "p.txt"), _real(other / "f.txt")}


def test_edits_list_paths(ws):
    root, other = ws
    res = _out("multi_file_edit", {"edits": [{"path": "in.txt"},
                                             {"path": str(other / "e.txt")}]})
    assert res == [_real(other / "e.txt")]


def test_apply_patch_unified_diff(ws):
    root, other = ws
    diff = ("--- a/inside.txt\n+++ b/inside.txt\n@@ -1 +1 @@\n-x\n+y\n"
            "--- %s\n+++ %s\n@@ -1 +1 @@\n-x\n+y\n" % (other / "o.txt", other / "o.txt"))
    res = _out("apply_patch", {"patch": diff})
    assert _real(other / "o.txt") in res
    assert not any(r.startswith(_real(root) + os.sep) for r in res)


def test_apply_patch_diff_dotdot(ws):
    root, other = ws
    diff = "--- a/../other/z.txt\n+++ b/../other/z.txt\n@@ -1 +1 @@\n-x\n+y\n"
    res = _out("apply_patch", {"diff": diff})
    assert _real(other / "z.txt") in res


def test_apply_patch_inside_only(ws):
    diff = "--- a/x.txt\n+++ b/x.txt\n@@ -1 +1 @@\n-x\n+y\n"
    assert _out("apply_patch", {"patch": diff}) == []


def test_non_write_tool_ignored(ws):
    _, other = ws
    assert _out("fs_read", {"path": str(other / "a")}) == []
    assert _out("web_fetch", {"path": str(other / "a")}) == []


def test_no_paths(ws):
    assert _out("fs_write", {}) == []
    assert _out("fs_write", None) == []
    assert _out("fs_write", {"content": "hi"}) == []


def test_extra_env_root_allows(ws, monkeypatch):
    _, other = ws
    monkeypatch.setenv("GAMA_FS_EXTRA_ROOTS", str(other))
    assert _out("fs_write", {"path": str(other / "a.txt")}) == []


def test_profile_fs_roots_only_when_enforced(ws):
    _, other = ws
    p = PP.get_profile("acceptEdits", {"fs_roots": [str(other)]})
    assert p["fs_roots_enforced"] is True
    assert _out("fs_write", {"path": str(other / "a.txt")}, profile=p) == []
    p2 = dict(p, fs_roots_enforced=False)
    assert _out("fs_write", {"path": str(other / "a.txt")}, profile=p2) != []


def test_explicit_cwd_param(ws):
    root, other = ws
    assert _out("fs_write", {"path": "x.txt"}, cwd=str(other)) == []
    assert _out("fs_write", {"path": str(root / "x.txt")}, cwd=str(other)) != []


# ------------------------------------------------------------- apply_profile_gate

@pytest.fixture
def gate(ws, monkeypatch):
    def run(mode, tool, args, profile=None, sid="s159"):
        monkeypatch.setenv("GAMA_PERMISSION_MODE", mode)
        if profile is not None:
            with PP.profile_context(profile):
                return PM.apply_profile_gate(sid, tool, args)
        return PM.apply_profile_gate(sid, tool, args)
    return run


def test_gate_accept_edits_outside_asks(ws, gate):
    _, other = ws
    d = gate("acceptEdits", "fs_write", {"path": str(other / "a.txt")})
    assert d["effect"] == "ask"
    assert d["reason"] == "path_outside_workspace"


def test_gate_accept_edits_inside_allows(ws, gate):
    root, _ = ws
    d = gate("acceptEdits", "fs_write", {"path": str(root / "a.txt")})
    assert d["effect"] == "allow"
    d = gate("acceptEdits", "fs_write", {"path": "rel.txt"})
    assert d["effect"] == "allow"


def test_gate_dotdot_asks(ws, gate):
    d = gate("acceptEdits", "fs_write", {"path": "../other/a.txt"})
    assert d["effect"] == "ask" and d["reason"] == "path_outside_workspace"


def test_gate_default_mode_outside_asks(ws, gate):
    _, other = ws
    d = gate("default", "fs_write", {"path": str(other / "a.txt")})
    assert d["effect"] == "ask"


@pytest.mark.parametrize("val", ["off", "0", "false", "no", "legacy", "OFF"])
def test_gate_scope_off_allows(ws, gate, monkeypatch, val):
    _, other = ws
    monkeypatch.setenv("GAMA_WORKSPACE_SCOPE", val)
    d = gate("acceptEdits", "fs_write", {"path": str(other / "a.txt")})
    assert d["effect"] == "allow"
    assert d.get("reason") != "path_outside_workspace"


def test_gate_extra_roots_allows(ws, gate, monkeypatch):
    _, other = ws
    monkeypatch.setenv("GAMA_FS_EXTRA_ROOTS", str(other))
    d = gate("acceptEdits", "fs_write", {"path": str(other / "a.txt")})
    assert d["effect"] == "allow"


def test_gate_workdir_env(ws, gate, monkeypatch):
    _, other = ws
    monkeypatch.setenv("GAMA_WORKDIR", str(other))
    assert gate("acceptEdits", "fs_write", {"path": str(other / "a")})["effect"] == "allow"


def test_gate_project_dir_env(ws, gate, monkeypatch):
    _, other = ws
    monkeypatch.setenv("GAMA_PROJECT_DIR", str(other))
    assert gate("acceptEdits", "fs_write", {"path": str(other / "a")})["effect"] == "allow"


def test_gate_yolo_unaffected(ws, gate):
    _, other = ws
    d = gate("yolo", "fs_write", {"path": str(other / "a.txt")})
    assert d["effect"] == "allow"


def test_gate_plan_unaffected(ws, gate):
    _, other = ws
    d = gate("plan", "fs_write", {"path": str(other / "a.txt")})
    assert d["reason"] != "path_outside_workspace"
    assert d["effect"] == "deny"


def test_gate_ask_unaffected(ws, gate):
    _, other = ws
    d = gate("ask", "fs_write", {"path": str(other / "a.txt")})
    assert d["effect"] == "ask"
    assert d["reason"] != "path_outside_workspace"


def test_gate_explicit_fs_roots_outside_still_deny(ws, gate):
    root, other = ws
    prof = PP.get_profile("acceptEdits", {"fs_roots": [str(root)]})
    d = gate("acceptEdits", "fs_write", {"path": str(other / "a.txt")}, profile=prof)
    assert d["effect"] == "deny"
    assert d["reason"] == "path_outside_fs_roots"


def test_gate_explicit_fs_roots_inside_allows(ws, gate):
    root, _ = ws
    prof = PP.get_profile("acceptEdits", {"fs_roots": [str(root)]})
    d = gate("acceptEdits", "fs_write", {"path": str(root / "a.txt")}, profile=prof)
    assert d["effect"] == "allow"


def test_gate_custom_active_profile_outside_asks(ws, gate):
    _, other = ws
    prof = PP.get_profile("acceptEdits")
    d = gate("acceptEdits", "fs_write", {"path": str(other / "a")}, profile=prof)
    assert d["effect"] == "ask" and d["reason"] == "path_outside_workspace"


def test_gate_active_profile_yolo_mode_unaffected(ws, gate):
    _, other = ws
    prof = PP.get_profile("yolo")
    d = gate("acceptEdits", "fs_write", {"path": str(other / "a")}, profile=prof)
    assert d["effect"] == "allow"


def test_gate_non_write_tool_and_no_paths(ws, gate):
    _, other = ws
    assert gate("acceptEdits", "fs_read", {"path": str(other / "a")})["effect"] == "allow"
    assert gate("acceptEdits", "fs_write", {})["effect"] == "allow"


def test_gate_apply_patch_outside_asks(ws, gate):
    _, other = ws
    diff = "--- %s\n+++ %s\n@@ -1 +1 @@\n-x\n+y\n" % (other / "o.txt", other / "o.txt")
    d = gate("acceptEdits", "apply_patch", {"patch": diff})
    assert d["effect"] == "ask" and d["reason"] == "path_outside_workspace"


def test_gate_symlink_escape_asks(ws, gate):
    root, other = ws
    (root / "lnk").symlink_to(other, target_is_directory=True)
    d = gate("acceptEdits", "fs_write", {"path": "lnk/a.txt"})
    assert d["effect"] == "ask" and d["reason"] == "path_outside_workspace"


# ---------------------------------------------------------------- import hygiene

@pytest.mark.parametrize("rel", ["gama_core/runtime/permission_profiles.py",
                                 "gama_core/runtime/permission_modes.py"])
def test_no_top_level_gama_harness_import(rel):
    tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Import):
            assert all(a.name.split(".")[0] != "gama_harness" for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert (node.module or "").split(".")[0] != "gama_harness"


def test_apply_patch_codex_style_headers(ws):
    root, other = ws
    patch = ("*** Begin Patch\n"
             "*** Update File: %s\n"
             "@@\n-x\n+y\n"
             "*** Add File: %s\n"
             "+new\n"
             "*** Move to: %s\n"
             "*** End Patch\n" % (other / "u.txt", other / "new.txt", other / "moved.txt"))
    res = _out("apply_patch", {"input": patch})
    assert _real(other / "u.txt") in res
    assert _real(other / "new.txt") in res
    assert _real(other / "moved.txt") in res


def test_apply_patch_git_headers(ws):
    _, other = ws
    diff = ("diff --git a/in.txt b/%s\n"
            "rename to %s\n"
            "copy to %s\n" % (other / "g.txt", other / "r.txt", other / "c.txt"))
    res = _out("apply_patch", {"patch": diff})
    assert _real(other / "g.txt") in res
    assert _real(other / "r.txt") in res
    assert _real(other / "c.txt") in res


def test_repo_cwd_workdir_targets_checked(ws):
    _, other = ws
    assert _real(other) in _out("autofix", {"repo": str(other)})
    assert _real(other) in _out("git_push", {"cwd": str(other)})
    assert _real(other) in _out("autofix", {"workdir": str(other)})


def test_alias_and_extended_arg_keys(ws):
    _, other = ws
    assert _real(other / "fp.txt") in _out("Write", {"file_path": str(other / "fp.txt")})
    assert _real(other / "fp2.txt") in _out("Edit", {"filePath": str(other / "fp2.txt")})
    assert _real(other / "dst.txt") in _out("file_copy", {"src_path": "a", "dst_path": str(other / "dst.txt")})
    assert _real(other / "p.pptx") in _out("pptx_create", {"out": str(other / "p.pptx")})
    assert _real(other / "d.md") in _out("docs_gen", {"path": "in.py", "out": str(other / "d.md")})


def test_multi_file_edit_over_100_and_dict_entries(ws):
    _, other = ws
    edits = [{"path": "in.txt"}] * 100 + [{"path": str(other / "last.txt")}]
    assert _real(other / "last.txt") in _out("multi_file_edit", {"edits": edits})
    assert _real(other / "x.txt") in _out("multi_file_edit", {"files": [{"path": str(other / "x.txt")}]})


def test_mcp_wrapper_targets_checked(ws):
    _, other = ws
    assert _real(other / "m.txt") in _out("mcp__fs_write", {"path": str(other / "m.txt")})
    assert _real(other / "mc.txt") in _out("mcp_call", {"tool": "fs_write", "args": {"path": str(other / "mc.txt")}})
    assert _out("mcp__fs_read", {"path": str(other / "r.txt")}) == []


def test_project_dir_colon_list_and_windows_path(ws, monkeypatch):
    _, other = ws
    monkeypatch.setenv("GAMA_PROJECT_DIR", "%s:%s" % (other, ws[0]))
    assert _out("fs_write", {"path": str(other / "ok.txt")}) == []
    assert _out("fs_write", {"path": "C:\\\\Users\\\\x\\\\evil.txt"}) != []


def test_apply_patch_repo_base(ws, tmp_path):
    root, other = ws
    repo = root / "repo"
    repo.mkdir()
    diff_rel = "--- a/../sibling.txt\n+++ b/../sibling.txt\n@@ -1 +1 @@\n-x\n+y\n"
    assert _out("apply_patch", {"repo": str(repo), "patch": diff_rel}) == []
    res_cwd = _out(
        "apply_patch", {"repo": str(repo), "patch": "--- a/x.txt\n+++ b/x.txt\n@@ -1 +1 @@\n-x\n+y\n"},
        cwd=str(other))
    assert _real(repo / "x.txt") in res_cwd
    assert _real(other / "abs.txt") in _out(
        "apply_patch", {"repo": str(repo), "patch": "--- %s\n+++ %s\n@@ -1 +1 @@\n-x\n+y\n" % (other / "abs.txt", other / "abs.txt")})


def test_from_to_and_output_aliases(ws):
    _, other = ws
    assert _real(other / "to.txt") in _out("fs_move", {"src": "a.txt", "to": str(other / "to.txt")})
    assert _real(other / "from.txt") in _out("fs_copy", {"from": str(other / "from.txt"), "to": "b.txt"})
    assert _real(other / "out.txt") in _out("fs_write", {"path": "a.txt", "output": str(other / "out.txt")})
