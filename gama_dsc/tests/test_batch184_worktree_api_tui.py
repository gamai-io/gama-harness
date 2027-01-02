"""Batch 184 offline tests: worktree_actions (diff/test/merge/reject), /session/worktree HTTP actions, TUI /worktree."""
import os
import queue
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gama_tui as tui
from gama_core.integrations import worktree_actions as wa

# reuse the HTTP server fixture/helpers from the existing worktree HTTP tests
from test_import_worktree_http import iw_server, _req, _err  # noqa: F401

pytestmark = pytest.mark.skipif(not shutil.which("git"), reason="git not available")

_GENV = None


def _genv(tmp_path):
    e = dict(os.environ)
    e.update(HOME=str(tmp_path / "home"), GIT_CONFIG_NOSYSTEM="1",
             GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@test",
             GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@test")
    for k in list(e):
        if k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
            e.pop(k)
    return e


def _run(tmp_path, *args, cwd=None):
    r = subprocess.run(["git"] + list(args), cwd=str(cwd) if cwd else None, env=_genv(tmp_path),
                       capture_output=True, text=True)
    assert r.returncode == 0, (args, r.stdout, r.stderr)
    return r.stdout.strip()


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "home").mkdir()
    rp = tmp_path / "repo"
    rp.mkdir()
    _run(tmp_path, "init", "-q", str(rp))
    (rp / "a.txt").write_text("one\n", encoding="utf-8")
    _run(tmp_path, "-C", str(rp), "add", "a.txt")
    _run(tmp_path, "-C", str(rp), "commit", "-q", "-m", "init")
    return rp


@pytest.fixture
def wt(tmp_path, repo):
    path = tmp_path / "wt1"
    _run(tmp_path, "-C", str(repo), "worktree", "add", "-q", "-b", "gama-wt1", str(path))
    return path, "gama-wt1"


def _branches(tmp_path, repo):
    return _run(tmp_path, "-C", str(repo), "branch", "--list").replace("*", "").split()


# ---------------- worktree_diff ----------------
def test_diff_clean(wt):
    path, _b = wt
    r = wa.worktree_diff(str(path))
    assert r["ok"] is True and r["changed"] is False
    assert r["files"] == [] and r["truncated"] is False


def test_diff_detects_modified_untracked_and_staged(wt):
    path, _b = wt
    (path / "a.txt").write_text("one\ntwo\n", encoding="utf-8")
    (path / "new.txt").write_text("fresh\n", encoding="utf-8")
    r = wa.worktree_diff(str(path))
    assert r["ok"] is True and r["changed"] is True
    assert set(r["files"]) == {"a.txt", "new.txt"}
    assert "+two" in r["diff"] and "+fresh" in r["diff"]
    assert "a.txt" in r["stat"]
    assert r["truncated"] is False


def test_diff_truncates(wt):
    path, _b = wt
    (path / "big.txt").write_text("x" * 5000 + "\n", encoding="utf-8")
    r = wa.worktree_diff(str(path), max_chars=100)
    assert r["ok"] is True and r["truncated"] is True
    assert "[truncated" in r["diff"]
    assert len(r["diff"]) < 300
    # bad max_chars falls back to default
    r2 = wa.worktree_diff(str(path), max_chars="zzz")
    assert r2["ok"] is True and r2["truncated"] is False


def test_diff_invalid_path(tmp_path):
    assert wa.worktree_diff("")["ok"] is False
    assert wa.worktree_diff(None)["ok"] is False
    assert wa.worktree_diff(str(tmp_path / "nope"))["ok"] is False
    plain = tmp_path / "plain"
    plain.mkdir()
    r = wa.worktree_diff(str(plain))
    assert r["ok"] is False and r["err"]


# ---------------- worktree_test ----------------
def test_test_explicit_success_and_failure(tmp_path):
    d = tmp_path / "t"
    d.mkdir()
    ok = wa.worktree_test(str(d), cmd='%s -c "print(123)"' % sys.executable, timeout=30)
    assert ok["ok"] is True and ok["rc"] == 0 and ok["timeout"] is False
    assert "123" in ok["stdout_tail"]
    bad = wa.worktree_test(str(d), cmd='%s -c "import sys; sys.exit(3)"' % sys.executable, timeout=30)
    assert bad["ok"] is False and bad["rc"] == 3 and bad["timeout"] is False


def test_test_no_cmd_error(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_WORKTREE_TEST_CMD", raising=False)
    d = tmp_path / "empty"
    d.mkdir()
    r = wa.worktree_test(str(d))
    assert r["ok"] is False and "no test command" in r["err"] and r["rc"] is None


def test_test_env_cmd(tmp_path, monkeypatch):
    d = tmp_path / "e"
    d.mkdir()
    monkeypatch.setenv("GAMA_WORKTREE_TEST_CMD", '%s -c "print(7)"' % sys.executable)
    r = wa.worktree_test(str(d), timeout=30)
    assert r["ok"] is True and "7" in r["stdout_tail"]


def test_test_invalid_inputs(tmp_path):
    d = tmp_path / "i"
    d.mkdir()
    assert wa.worktree_test(str(tmp_path / "missing"), cmd="true")["ok"] is False
    assert wa.worktree_test(str(d), cmd=5)["ok"] is False
    assert wa.worktree_test(str(d), cmd="   ")["ok"] is False
    assert wa.worktree_test(str(d), cmd='unterminated "quote')["ok"] is False
    r = wa.worktree_test(str(d), cmd="definitely-not-a-command-xyz", timeout=10)
    assert r["ok"] is False and r["rc"] == 127


def test_test_timeout_clamped_and_expires(tmp_path, monkeypatch):
    assert wa._parse_test_timeout(1) == 5
    assert wa._parse_test_timeout(99999) == 600
    assert wa._parse_test_timeout("abc") == 120
    d = tmp_path / "to"
    d.mkdir()
    # use minimal allowed timeout (5s) by patching the parser for a fast deterministic test
    monkeypatch.setattr(wa, "_parse_test_timeout", lambda t: 1)
    r = wa.worktree_test(str(d), cmd='%s -c "import time; time.sleep(30)"' % sys.executable)
    assert r["ok"] is False and r["timeout"] is True and r["rc"] == 124


# ---------------- worktree_merge ----------------
def test_merge_clean_returns_commit(tmp_path, repo, wt):
    path, branch = wt
    (path / "feat.txt").write_text("feature\n", encoding="utf-8")
    r = wa.worktree_merge(str(repo), str(path), branch, message="add feat")
    assert r["ok"] is True and r["merged"] is True and r["changed"] is True
    assert r["commit"] and r["cleaned"] is False
    assert (repo / "feat.txt").read_text(encoding="utf-8") == "feature\n"
    assert _run(tmp_path, "-C", str(repo), "rev-parse", "--short", "HEAD").startswith(r["commit"][:7])
    assert os.path.isdir(str(path))


def test_merge_dirty_repo_refused(tmp_path, repo, wt):
    path, branch = wt
    (path / "feat.txt").write_text("feature\n", encoding="utf-8")
    (repo / "a.txt").write_text("dirty\n", encoding="utf-8")
    r = wa.worktree_merge(str(repo), str(path), branch)
    assert r["ok"] is False and r["dirty"] is True and r["conflict"] is False
    assert not (repo / "feat.txt").exists()


def test_merge_conflict_aborted_clean(tmp_path, repo, wt):
    path, branch = wt
    (path / "a.txt").write_text("from-wt\n", encoding="utf-8")
    (repo / "a.txt").write_text("from-main\n", encoding="utf-8")
    _run(tmp_path, "-C", str(repo), "commit", "-q", "-am", "main change")
    r = wa.worktree_merge(str(repo), str(path), branch)
    assert r["ok"] is False and r["conflict"] is True
    assert "a.txt" in r["files"]
    assert _run(tmp_path, "-C", str(repo), "status", "--porcelain", "--untracked-files=no") == ""
    assert not (repo / ".git" / "MERGE_HEAD").exists()
    assert (repo / "a.txt").read_text(encoding="utf-8") == "from-main\n"


def test_merge_nothing_to_merge(repo, wt):
    path, branch = wt
    r = wa.worktree_merge(str(repo), str(path), branch)
    assert r["ok"] is True and r["merged"] is False and r["changed"] is False
    assert r["note"] == "nothing to merge"


def test_merge_cleanup_removes_worktree_and_branch(tmp_path, repo, wt):
    path, branch = wt
    (path / "feat.txt").write_text("feature\n", encoding="utf-8")
    r = wa.worktree_merge(str(repo), str(path), branch, cleanup=True)
    assert r["ok"] is True and r["merged"] is True and r["cleaned"] is True
    assert not os.path.exists(str(path))
    assert branch not in _branches(tmp_path, repo)
    assert (repo / "feat.txt").exists()


def test_merge_invalid_branch_and_paths(tmp_path, repo, wt):
    path, branch = wt
    for bad in ("", None, "-x", "a..b", "a b", "/abs", "end/", "x;rm", "a" * 100, 5):
        r = wa.worktree_merge(str(repo), str(path), bad)
        assert r["ok"] is False and r["err"] == "invalid branch name", bad
    r = wa.worktree_merge(str(tmp_path / "nope"), str(path), branch)
    assert r["ok"] is False and r["err"].startswith("repo:")
    r = wa.worktree_merge(str(repo), str(tmp_path / "nope"), branch)
    assert r["ok"] is False and r["err"].startswith("worktree:")
    r = wa.worktree_merge(str(repo), str(path), "no-such-branch")
    assert r["ok"] is False and "branch not found" in r["err"]
    plain = tmp_path / "plain"
    plain.mkdir()
    r = wa.worktree_merge(str(plain), str(path), branch)
    assert r["ok"] is False and r["err"].startswith("repo:")


# ---------------- worktree_reject ----------------
def test_reject_removes_worktree_and_branch(tmp_path, repo, wt):
    path, branch = wt
    (path / "junk.txt").write_text("junk\n", encoding="utf-8")
    r = wa.worktree_reject(str(repo), str(path), branch)
    assert r["ok"] is True and r["branch_deleted"] is True
    assert not os.path.exists(str(path))
    assert branch not in _branches(tmp_path, repo)


def test_reject_fail_open(tmp_path, repo):
    r = wa.worktree_reject(str(repo), str(tmp_path / "gone"), "nope-branch")
    assert r["ok"] is True and r["branch_deleted"] is False
    r = wa.worktree_reject(None, None, None)
    assert r["ok"] is False


# ---------------- HTTP /session/worktree ----------------
def test_http_invalid_action_message(iw_server):
    port, _tmp = iw_server
    code, er = _err(port, "/session/worktree", body={"sid": "s-x", "action": "bogus"})
    assert code == 400
    for a in ("diff", "test", "merge", "reject"):
        assert a in er["err"]


@pytest.mark.parametrize("action", ["diff", "test", "merge", "reject"])
def test_http_actions_without_worktree_forbidden(iw_server, action):
    port, _tmp = iw_server
    code, er = _err(port, "/session/worktree", body={"sid": "s-none", "action": action})
    assert code == 403 and er["ok"] is False


def test_http_diff_test_merge_flow(iw_server, monkeypatch):
    port, tmp = iw_server
    (tmp / "home").mkdir(exist_ok=True)
    rp = tmp / "hrepo"
    rp.mkdir()
    _run(tmp, "init", "-q", str(rp))
    (rp / "a.txt").write_text("one\n", encoding="utf-8")
    _run(tmp, "-C", str(rp), "add", "a.txt")
    _run(tmp, "-C", str(rp), "commit", "-q", "-m", "init")
    monkeypatch.setenv("GAMA_WORKTREE_ROOTS", str(tmp))
    sid = "sid-wt-act"
    cr = _req(port, "/session/worktree", body={"sid": sid, "action": "create",
                                               "repo": str(rp), "name": "wtx"})
    assert cr.get("ok") is True, cr
    wpath = cr["worktree"]
    (open(os.path.join(wpath, "n.txt"), "w")).write("new\n")
    d = _req(port, "/session/worktree", body={"sid": sid, "action": "diff"})
    assert d["ok"] is True and d["action"] == "diff" and "n.txt" in d["files"]
    t = _req(port, "/session/worktree",
             body={"sid": sid, "action": "test", "cmd": '%s -c "print(5)"' % sys.executable, "timeout": 30})
    assert t["ok"] is True and t["rc"] == 0 and "5" in t["stdout_tail"]
    tf = _req(port, "/session/worktree",
              body={"sid": sid, "action": "test",
                    "cmd": '%s -c "import sys; sys.exit(2)"' % sys.executable, "timeout": 30})
    assert tf["ok"] is False and tf["rc"] == 2
    m = _req(port, "/session/worktree", body={"sid": sid, "action": "merge", "cleanup": True})
    assert m["ok"] is True and m["merged"] is True and m["cleaned"] is True and m["commit"]
    assert (rp / "n.txt").exists()
    st = _req(port, "/session/worktree", body={"sid": sid, "action": "status"})
    assert st["worktree"] == ""


def test_http_reject_flow(iw_server, monkeypatch):
    port, tmp = iw_server
    (tmp / "home").mkdir(exist_ok=True)
    rp = tmp / "rrepo"
    rp.mkdir()
    _run(tmp, "init", "-q", str(rp))
    (rp / "a.txt").write_text("one\n", encoding="utf-8")
    _run(tmp, "-C", str(rp), "add", "a.txt")
    _run(tmp, "-C", str(rp), "commit", "-q", "-m", "init")
    monkeypatch.setenv("GAMA_WORKTREE_ROOTS", str(tmp))
    sid = "sid-wt-rej"
    cr = _req(port, "/session/worktree", body={"sid": sid, "action": "create",
                                               "repo": str(rp), "name": "wty"})
    assert cr.get("ok") is True, cr
    wpath = cr["worktree"]
    r = _req(port, "/session/worktree", body={"sid": sid, "action": "reject"})
    assert r["ok"] is True and r["rejected"] is True
    assert not os.path.exists(wpath)
    st = _req(port, "/session/worktree", body={"sid": sid, "action": "status"})
    assert st["worktree"] == ""


# ---------------- TUI ----------------
TOKEN = "tok-184"


@pytest.fixture
def app(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    a = tui.App.__new__(tui.App)
    a.token = TOKEN
    a.base = "http://127.0.0.1:1"
    a.sid = "sid-184"
    a.lines = []
    a.blocks = []
    a.agent_mode = "build"
    a.q = queue.Queue()
    a.history = []
    a.attachments = []
    a.lang = "bs"
    a.config = tui.default_config()
    a._cfg_path = str(tmp_path / "cfg.json")
    for n in ("_persist_sid", "update_statusline"):
        monkeypatch.setattr(a, n, lambda *x, **k: None, raising=False)
    added = []
    monkeypatch.setattr(a, "add", lambda s, *x, **k: added.append(str(s)), raising=False)
    a.added = added
    return a


def _fake_action(monkeypatch, responses, calls):
    def fake(sid, action="status", token="", base="", **extra):
        calls.append((sid, action, token, base, extra))
        return responses[action]

    monkeypatch.setattr(tui, "worktree_action", fake)


def test_tui_slash_mapping_and_palette():
    assert tui.SLASH_COMMANDS["/worktree"] == "worktree"
    assert tui.SLASH_COMMANDS["/wt"] == "worktree"
    assert any(c[0] == "worktree" and c[2] == "/worktree" for c in tui.PALETTE_COMMANDS)
    assert "worktree" in tui.App._NETWORK_COMMANDS if hasattr(tui.App, "_NETWORK_COMMANDS") else True
    assert any("/worktree" in ln for ln in tui.HELP_LINES)
    assert any("/worktree" in ln for ln in tui.HELP_LINES_EN)


def test_tui_worktree_action_helper_posts(monkeypatch):
    seen = {}

    def fake_http(method, path, body=None, token="", base="", timeout=60):
        seen.update(method=method, path=path, body=body, token=token)
        return {"ok": True, "status": 200, "data": None}

    monkeypatch.setattr(tui, "_http", fake_http)
    r = tui.worktree_action("s1", "merge", token="T", cleanup=True, message=None)
    assert seen["method"] == "POST" and seen["path"] == "/session/worktree"
    assert seen["body"] == {"sid": "s1", "action": "merge", "cleanup": True}
    assert seen["token"] == "T"
    assert r["ok"] is True and r["data"] == {}


def test_tui_status(app, monkeypatch):
    calls = []
    _fake_action(monkeypatch, {"status": {"ok": True, "status": 200, "data": {
        "ok": True, "worktree": "/w/x", "branch": "gama-x", "repo": "/r",
        "git": {"ok": True, "clean": False, "counts": {"total": 1, "staged": 0, "unstaged": 1, "untracked": 0},
                "changes": [{"status": " M", "path": "a.txt"}]}}}}, calls)
    assert app.handle_slash("/worktree") is True
    assert calls[0][0] == "sid-184" and calls[0][1] == "status"
    assert calls[0][2] == TOKEN
    joined = "\n".join(app.added)
    assert "/w/x" in joined and "gama-x" in joined and "a.txt" in joined


def test_tui_diff_overlay_and_close(app, monkeypatch):
    calls = []
    _fake_action(monkeypatch, {"diff": {"ok": True, "status": 200, "data": {
        "ok": True, "files": ["a.txt"], "stat": " 1 file changed, 2 insertions(+), 1 deletion(-)",
        "diff": "diff --git a/a.txt b/a.txt\n+two\n-one"}}}, calls)
    app.handle_slash("/wt diff")
    assert calls[0][1] == "diff"
    assert app.diff_open is True
    assert app.worktree_diff_lines == ["diff --git a/a.txt b/a.txt", "+two", "-one"]
    assert len(app.diff_view()) == 3
    assert any("1 files, +2 -1" in s for s in app.added)
    app.close_diff()
    assert app.diff_open is False and app.worktree_diff_lines is None
    app.open_diff()
    assert app.worktree_diff_lines is None


def test_tui_test_with_cmd(app, monkeypatch):
    calls = []
    _fake_action(monkeypatch, {"test": {"ok": True, "status": 200, "data": {
        "ok": True, "rc": 0, "ms": 12, "timeout": False, "stdout_tail": "1 passed\nall good",
        "stderr_tail": ""}}}, calls)
    app.handle_slash("/worktree test pytest -q tests/x.py")
    assert calls[0][1] == "test" and calls[0][4] == {"cmd": "pytest -q tests/x.py"}
    joined = "\n".join(app.added)
    assert "rc=0" in joined and "1 passed" in joined


def test_tui_test_failure_payload_via_err_json(app, monkeypatch):
    import json
    calls = []
    body = {"ok": False, "rc": 1, "ms": 3, "timeout": False, "stdout_tail": "", "stderr_tail": "bad"}
    _fake_action(monkeypatch, {"test": {"ok": False, "status": 200, "err": json.dumps(body)}}, calls)
    app.handle_slash("/worktree test")
    assert calls[0][4] == {}
    assert any("rc=1" in s for s in app.added)


def test_tui_merge_variants(app, monkeypatch):
    calls = []
    resp = {"merge": {"ok": True, "status": 200, "data": {"ok": True, "merged": True, "commit": "abc1234",
                                                           "cleaned": True}}}
    _fake_action(monkeypatch, resp, calls)
    app.handle_slash("/worktree merge cleanup")
    assert calls[0][1] == "merge" and calls[0][4] == {"cleanup": True}
    assert any("merged abc1234" in s for s in app.added)
    assert any("cleanup" in s for s in app.added)
    # no cleanup flag
    app.added.clear()
    app.handle_slash("/worktree merge")
    assert calls[1][4] == {"cleanup": False}
    # conflict
    import json
    app.added.clear()
    resp["merge"] = {"ok": False, "status": 409,
                     "err": json.dumps({"ok": False, "conflict": True, "files": ["a.txt"], "err": "CONFLICT"})}
    app.handle_slash("/worktree merge")
    assert any("conflict" in s and "a.txt" in s for s in app.added)
    # dirty
    app.added.clear()
    resp["merge"] = {"ok": False, "status": 409,
                     "err": json.dumps({"ok": False, "dirty": True, "err": "repo has uncommitted changes"})}
    app.handle_slash("/worktree merge")
    assert any("dirty" in s for s in app.added)
    # nothing to merge
    app.added.clear()
    resp["merge"] = {"ok": True, "status": 200, "data": {"ok": True, "merged": False, "note": "nothing to merge"}}
    app.handle_slash("/worktree merge")
    assert any("nothing to merge" in s for s in app.added)


def test_tui_reject_and_remove(app, monkeypatch):
    calls = []
    _fake_action(monkeypatch, {"reject": {"ok": True, "status": 200, "data": {"ok": True, "removed": "/w/x"}}}, calls)
    app.handle_slash("/worktree reject")
    app.handle_slash("/worktree remove")
    assert [c[1] for c in calls] == ["reject", "reject"]
    assert any("rejected /w/x" in s for s in app.added)


def test_tui_error_and_unknown(app, monkeypatch):
    calls = []
    _fake_action(monkeypatch, {"status": {"ok": False, "status": 0, "err": "connection refused"}}, calls)
    app.handle_slash("/worktree status")
    assert any("greska" in s and "connection refused" in s for s in app.added)
    app.added.clear()
    n = len(calls)
    app.handle_slash("/worktree frobnicate")
    assert len(calls) == n
    assert any("koristi" in s for s in app.added)


def test_worktree_diff_does_not_mutate_real_index(tmp_path, wt):
    path, _b = wt
    (path / "a.txt").write_text("changed\n", encoding="utf-8")
    r = wa.worktree_diff(str(path))
    assert r["ok"] and r["changed"] and "a.txt" in r["files"]
    assert _run(tmp_path, "-C", str(path), "diff", "--cached", "--name-only") == ""


def test_worktree_merge_refuses_untracked_repo_file(tmp_path, repo, wt):
    path, branch = wt
    (path / "a.txt").write_text("changed\n", encoding="utf-8")
    (repo / "loose.txt").write_text("x\n", encoding="utf-8")
    r = wa.worktree_merge(str(repo), str(path), branch)
    assert r["ok"] is False and r.get("dirty") is True
