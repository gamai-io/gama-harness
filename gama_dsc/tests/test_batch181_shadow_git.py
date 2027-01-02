"""Batch 181 offline tests: private shadow git snapshots + ct_* integration + shell targets."""
import hashlib
import os
import re
import shutil
import subprocess
import threading
import time
import types

import pytest

from gama_core.storage import ct_begin as ct_begin_mod
from gama_core.storage import ct_end as ct_end_mod
from gama_core.storage import ct_shell_targets as shell_mod
from gama_core.storage import ct_tool_changes as tc_mod
from gama_core.storage import shadow_git as sg

needs_git = pytest.mark.skipif(not shutil.which("git"), reason="git binary missing")


def _sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def _tree(root):
    out = {}
    for dp, _dn, fn in os.walk(root):
        for f in fn:
            p = os.path.join(dp, f)
            out[os.path.relpath(p, root)] = open(p, "rb").read()
    return out


@pytest.fixture
def ws(tmp_path):
    w = tmp_path / "ws"
    w.mkdir()
    return w


@pytest.fixture
def H(tmp_path, ws):
    return types.SimpleNamespace(_REWIND_DIR=str(tmp_path / "rw"), WORKDIR=str(ws))


# ---------------- enabled ----------------
@pytest.mark.parametrize("val,exp", [
    (None, False), ("", False), ("0", False), ("off", False), ("no", False),
    ("1", True), ("true", True), ("ON", True), (" yes ", True),
])
def test_enabled_env(monkeypatch, val, exp):
    if val is None:
        monkeypatch.delenv("GAMA_SHADOW_GIT", raising=False)
    else:
        monkeypatch.setenv("GAMA_SHADOW_GIT", val)
    assert sg.enabled() is exp
    assert sg.enabled(object()) is exp


# ---------------- snapshot / list / diff / restore ----------------
@needs_git
def test_snapshot_list_latest_diff(H, ws):
    (ws / "a.txt").write_text("one")
    (ws / "gone.txt").write_text("bye")
    s1 = sg.snapshot(H, str(ws), sid="s1", label="before")
    assert s1["ok"] and re.match(r"^[0-9a-f]{40,64}$", s1["commit"])
    assert s1["root"] == str(ws) and s1["label"] == "before"
    (ws / "a.txt").write_text("two")
    (ws / "new.txt").write_text("n")
    (ws / "gone.txt").unlink()
    s2 = sg.snapshot(H, str(ws), sid="s1", label="after")
    assert s2["ok"] and s2["commit"] != s1["commit"] and s2["tree"] != s1["tree"]

    lst = sg.list_snapshots(H, str(ws), sid="s1")
    assert [x["id"] for x in lst] == [s2["id"], s1["id"]] or {x["id"] for x in lst} == {s1["id"], s2["id"]}
    assert sg.latest(H, str(ws), sid="s1")["commit"] in (s1["commit"], s2["commit"])
    assert sg.list_snapshots(H, str(ws), sid="other") == []
    assert sg.latest(H, str(ws), sid="other") is None

    d = sg.diff(H, str(ws), s1["commit"], s2["commit"])
    assert d["ok"]
    st = {n["path"]: n["status"][:1] for n in d["names"]}
    assert st == {"a.txt": "M", "new.txt": "A", "gone.txt": "D"}
    assert "a.txt" in d["stat"]

    # vs worktree: currently identical to s2
    assert sg.diff(H, str(ws), s2["commit"])["names"] == []
    (ws / "a.txt").write_text("three")
    dw = sg.diff(H, str(ws), s2["commit"])
    assert [n["path"] for n in dw["names"]] == ["a.txt"]

    assert sg.diff(H, str(ws), "zz")["ok"] is False
    assert sg.diff(H, str(ws), s1["commit"], "not a sha")["ok"] is False


@needs_git
def test_snapshot_errors_fail_open(H, tmp_path):
    r = sg.snapshot(H, str(tmp_path / "missing"), sid="s")
    assert r["ok"] is False and "err" in r


@needs_git
def test_restore_paths_exact_delete_and_untouched(H, ws):
    (ws / "sub").mkdir()
    (ws / "a.txt").write_bytes(b"orig\x00\xff")
    (ws / "sub" / "b.txt").write_text("B0")
    (ws / "other.txt").write_text("O0")
    s1 = sg.snapshot(H, str(ws), sid="s")
    (ws / "a.txt").write_text("changed")
    (ws / "sub" / "b.txt").unlink()
    (ws / "added.txt").write_text("new")
    (ws / "other.txt").write_text("O-modified")
    r = sg.restore_paths(H, str(ws), s1["commit"],
                         ["a.txt", os.path.join("sub", "b.txt"), "added.txt"])
    assert r["ok"], r
    assert (ws / "a.txt").read_bytes() == b"orig\x00\xff"
    assert (ws / "sub" / "b.txt").read_text() == "B0"
    assert not (ws / "added.txt").exists()
    assert str(ws / "added.txt") in r["removed"] and "added.txt" in r["missing"]
    assert len(r["restored"]) == 2
    assert (ws / "other.txt").read_text() == "O-modified"


@needs_git
def test_restore_paths_executable_bit(H, ws):
    p = ws / "run.sh"
    p.write_text("#!/bin/sh\n")
    p.chmod(0o755)
    s1 = sg.snapshot(H, str(ws), sid="s")
    p.unlink()
    assert sg.restore_paths(H, str(ws), s1["commit"], ["run.sh"])["ok"]
    assert os.access(p, os.X_OK)


@needs_git
def test_restore_paths_rejects_bad_paths(H, ws, tmp_path):
    (ws / "a.txt").write_text("x")
    outside = tmp_path / "outside.txt"
    outside.write_text("keep")
    s1 = sg.snapshot(H, str(ws), sid="s")
    for bad in (["../outside.txt"], ["sub/../../outside.txt"], [str(outside)],
                [".git/config"], [""], ["a\x00b"], [".."], ["."], [123]):
        r = sg.restore_paths(H, str(ws), s1["commit"], bad)
        assert r["ok"] is False and r.get("err"), bad
    assert outside.read_text() == "keep"
    # atomic: a bad path in the list blocks the good one
    (ws / "a.txt").write_text("modified")
    r = sg.restore_paths(H, str(ws), s1["commit"], ["a.txt", "../x"])
    assert r["ok"] is False and (ws / "a.txt").read_text() == "modified"
    assert sg.restore_paths(H, str(ws), "nothex!", ["a.txt"])["ok"] is False


@needs_git
def test_restore_paths_rejects_symlink_escape(H, ws, tmp_path):
    (ws / "a.txt").write_text("x")
    s1 = sg.snapshot(H, str(ws), sid="s")
    out = tmp_path / "escape"
    out.mkdir()
    os.symlink(str(out), str(ws / "link"))
    r = sg.restore_paths(H, str(ws), s1["commit"], ["link/a.txt"])
    assert r["ok"] is False
    assert list(out.iterdir()) == []


@needs_git
def test_user_git_dir_untouched(H, ws):
    subprocess.run(["git", "init", "-q", str(ws)], check=True)
    (ws / "a.txt").write_text("1")
    before = _tree(str(ws / ".git"))
    s1 = sg.snapshot(H, str(ws), sid="s")
    assert s1["ok"]
    (ws / "a.txt").write_text("2")
    s2 = sg.snapshot(H, str(ws), sid="s")
    sg.diff(H, str(ws), s1["commit"], s2["commit"])
    sg.restore_paths(H, str(ws), s1["commit"], ["a.txt"])
    assert _tree(str(ws / ".git")) == before
    # shadow lives outside the workspace, not inside it
    assert not any(k.startswith("shadow") for k in os.listdir(str(ws)))
    assert os.path.isdir(os.path.join(H._REWIND_DIR, "shadow"))
    # .git content is never snapshotted
    names = subprocess.run(
        ["git", "--git-dir", os.path.join(sg._shadow_dir_for(H, str(ws)), ".git"),
         "ls-tree", "-r", "--name-only", s1["commit"]],
        capture_output=True, text=True).stdout.split()
    assert names == ["a.txt"]


# ---------------- ct_begin / ct_end / ct_tool_changes integration ----------------
class Store:
    def __init__(self, tmp_path, ws, rewind):
        self.tmp = tmp_path
        self.base = tmp_path / "ctbase"
        self.ws = str(ws)
        self.manifests = {}
        self.index = {}
        ns = types.SimpleNamespace(
            _REWIND_DIR=str(rewind), WORKDIR=str(ws),
            _ct_base=lambda: str(self.base),
            _ct_max_bytes=lambda: 1024 * 1024,
            _ct_on=lambda: True,
            _ct_owner_for=lambda sid: "own:" + str(sid),
            _ct_req_get=lambda: "req1",
            _ct_safe_path=lambda p: str(p) if str(p).startswith(str(tmp_path)) else None,
            _ct_shutil=shutil,
            _cur_sid_any=lambda: "s1",
            _cur_sid_now=lambda: "s1",
            _fs_ok=lambda p, create=False: p,
            _llm_ctx_get=lambda k: "s1",
            _sha256_file=_sha,
            log=lambda *a, **k: None,
            os=os, time=time,
            _CHANGES_LOCK=threading.RLock(),
            _ct_iso=lambda ts: "iso",
            _ct_prune=lambda: None,
            _ct_write_manifest=lambda cid, man: self.manifests.__setitem__(cid, man),
            _ct_read_manifest=lambda cid: self.manifests.get(cid),
            _ct_index_put=lambda man: self.index.__setitem__(man["id"], man),
            _ct_index_load=lambda: list(self.index.values()),
            _ct_get=lambda cid: self.manifests.get(cid),
            _ct_list=lambda n: list(self.index.values())[:n],
            _ct_restore=lambda files: {"ok": False, "conflicts": [
                {"path": "x", "reason": "before backup missing"}]},
        )
        self.h = ns


@needs_git
def test_ct_begin_end_record_shadow(monkeypatch, tmp_path, ws):
    monkeypatch.setenv("GAMA_SHADOW_GIT", "1")
    S = Store(tmp_path, ws, tmp_path / "rw")
    p = ws / "a.txt"
    p.write_text("v1")
    ch = ct_begin_mod.ct_begin(S.h, "fs_write", [str(p), str(ws / "new.txt")])
    sb = ch["shadow_before"]
    assert sb["commit"] and sb["root"] == str(ws)
    p.write_text("v2")
    (ws / "new.txt").write_text("N")
    man = ct_end_mod._ct_end(S.h, ch, ok=True)
    assert man["shadow_before"] == sb
    sa = man["shadow_after"]
    assert sa["commit"] and sa["commit"] != sb["commit"]
    assert man["shadow_root"] == str(ws)
    assert S.manifests[ch["id"]]["shadow_after"] == sa
    d = sg.diff(S.h, str(ws), sb["commit"], sa["commit"])
    assert {n["path"] for n in d["names"]} == {"a.txt", "new.txt"}


def test_ct_begin_end_no_shadow_when_off(monkeypatch, tmp_path, ws):
    monkeypatch.delenv("GAMA_SHADOW_GIT", raising=False)
    S = Store(tmp_path, ws, tmp_path / "rw")
    p = ws / "a.txt"
    p.write_text("v1")
    ch = ct_begin_mod.ct_begin(S.h, "fs_write", [str(p)])
    assert "shadow_before" not in ch
    p.write_text("v2")
    man = ct_end_mod._ct_end(S.h, ch, ok=True)
    assert "shadow_before" not in man and "shadow_after" not in man
    assert not os.path.exists(str(tmp_path / "rw" / "shadow"))


@needs_git
def test_redo_shadow_fallback_when_after_backup_missing(monkeypatch, tmp_path, ws):
    monkeypatch.setenv("GAMA_SHADOW_GIT", "1")
    S = Store(tmp_path, ws, tmp_path / "rw")
    p = ws / "a.txt"
    q = ws / "new.txt"
    p.write_text("v1")
    ch = ct_begin_mod.ct_begin(S.h, "fs_write", [str(p), str(q)])
    p.write_text("v2")
    q.write_text("N")
    man = ct_end_mod._ct_end(S.h, ch, ok=True)
    cid = ch["id"]
    # simulate an undone state where after backups vanished
    for f in man["files"]:
        assert f["after_path"] and os.path.isfile(f["after_path"])
        os.remove(f["after_path"])
    p.write_text("v1")
    q.unlink()
    r = tc_mod.ct_tool_changes(S.h, {"op": "redo", "id": cid})
    assert r["ok"] is True and r["via"] == "shadow_git", r
    assert p.read_text() == "v2" and q.read_text() == "N"
    assert S.manifests[cid]["status"] == "redone"
    assert S.manifests[cid]["redone_via"] == "shadow_git"


@needs_git
def test_redo_shadow_conflict_blocks(monkeypatch, tmp_path, ws):
    monkeypatch.setenv("GAMA_SHADOW_GIT", "1")
    S = Store(tmp_path, ws, tmp_path / "rw")
    p = ws / "a.txt"
    p.write_text("v1")
    ch = ct_begin_mod.ct_begin(S.h, "fs_write", [str(p)])
    p.write_text("v2")
    man = ct_end_mod._ct_end(S.h, ch, ok=True)
    os.remove(man["files"][0]["after_path"])
    p.write_text("user edit after undo")
    r = tc_mod.ct_tool_changes(S.h, {"op": "redo", "id": ch["id"]})
    assert r["ok"] is False and r.get("conflict") is True
    assert p.read_text() == "user edit after undo"


@needs_git
def test_undo_shadow_fallback_when_before_backup_missing(monkeypatch, tmp_path, ws):
    monkeypatch.setenv("GAMA_SHADOW_GIT", "1")
    S = Store(tmp_path, ws, tmp_path / "rw")
    p = ws / "a.txt"
    q = ws / "new.txt"
    p.write_text("v1")
    ch = ct_begin_mod.ct_begin(S.h, "fs_write", [str(p), str(q)])
    p.write_text("v2")
    q.write_text("N")
    ct_end_mod._ct_end(S.h, ch, ok=True)
    r = tc_mod.ct_tool_changes(S.h, {"op": "undo", "id": ch["id"]})
    assert r["ok"] is True and r["via"] == "shadow_git", r
    assert p.read_text() == "v1" and not q.exists()
    assert S.manifests[ch["id"]]["status"] == "undone"


def test_redo_backup_path_unchanged_without_shadow(monkeypatch, tmp_path, ws):
    monkeypatch.delenv("GAMA_SHADOW_GIT", raising=False)
    S = Store(tmp_path, ws, tmp_path / "rw")
    p = ws / "a.txt"
    p.write_text("v1")
    ch = ct_begin_mod.ct_begin(S.h, "fs_write", [str(p)])
    p.write_text("v2")
    ct_end_mod._ct_end(S.h, ch, ok=True)
    p.write_text("v1")
    r = tc_mod.ct_tool_changes(S.h, {"op": "redo", "id": ch["id"]})
    assert r["ok"] is True and "via" not in r and p.read_text() == "v2"


# ---------------- shell targets ----------------
def _shell(cmd, cwd="/base"):
    import gama_harness as g
    ns = types.SimpleNamespace(
        _CT_CPMV_RE=g._CT_CPMV_RE, _CT_REDIR_RE=g._CT_REDIR_RE, _CT_RM_RE=g._CT_RM_RE,
        _CT_SED_I_RE=g._CT_SED_I_RE, _CT_TEE_RE=g._CT_TEE_RE, _re=re, os=os)
    return shell_mod.ct_shell_targets(ns, cmd, cwd=cwd)


def test_shell_old_behavior_preserved():
    assert _shell("echo x > a.txt") == ["/base/a.txt"]
    assert _shell("echo x >> /etc/foo.conf") == ["/etc/foo.conf"]
    assert _shell("echo x | tee -a out.log") == ["/base/out.log"]
    assert _shell("cp a.txt b.txt") == ["/base/b.txt"]
    assert _shell("mv a.txt b.txt") == ["/base/b.txt", "/base/a.txt"]
    assert _shell("cp a.txt dir/") == []
    assert _shell("echo x > /dev/null") == []


def test_shell_dd_truncate():
    assert "/base/out.img" in _shell("dd if=/dev/zero of=out.img bs=1 count=1")
    assert "/abs/x.bin" in _shell("dd if=a of='/abs/x.bin'")
    assert _shell("dd if=a bs=1") == []
    t = _shell("truncate -s 0 a.log b.log")
    assert "/base/a.log" in t and "/base/b.log" in t and "/base/0" not in t
    assert "/base/ref" not in _shell("truncate -r ref tgt") and "/base/tgt" in _shell("truncate -r ref tgt")


def test_shell_install_and_ln_and_checkout():
    assert _shell("install -m 755 src.sh bin/dst.sh") == ["/base/bin/dst.sh"]
    assert _shell("install -d newdir") == []
    assert _shell("install -t dir src.sh") == []
    assert "/base/link" in _shell("ln -sf target link")
    assert _shell("ln target hard") == []
    assert "/base/f.py" in _shell("git checkout -- f.py")


@needs_git
def test_size_cap_reason_mb(H, ws, monkeypatch):
    (ws / "big.bin").write_bytes(b"x" * 4096)
    monkeypatch.setenv("GAMA_SHADOW_GIT_MAX_MB", "0.001")
    monkeypatch.delenv("GAMA_SHADOW_GIT_MAX_FILES", raising=False)
    r = sg.snapshot(H, str(ws), sid="cap", label="cap")
    assert r["ok"] is False and "MB" in r.get("err", "")
