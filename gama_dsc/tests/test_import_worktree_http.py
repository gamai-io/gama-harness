"""HTTP tests: POST /session/import transcript import + /session/worktree status/create/remove."""
import json
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
from collections import deque
from pathlib import Path
from http.server import ThreadingHTTPServer

import pytest

import gama_harness as g


@pytest.fixture
def iw_server(tmp_path, monkeypatch):
    monkeypatch.setitem(g.CONFIG, "token", "tok")
    monkeypatch.setattr(g, "_sess_isolation_on", lambda: False)
    monkeypatch.setattr(g, "_sess_persist", lambda *a, **k: None)
    monkeypatch.setattr(g, "_sess_meta_save", lambda *a, **k: None)
    monkeypatch.setattr(g, "WORKDIR", str(tmp_path / "workdir"))
    monkeypatch.setattr(g, "_wt_disk_path", lambda: str(tmp_path / "_worktrees.json"))
    monkeypatch.setitem(g._WORKTREE_DISK, "loaded", False)
    monkeypatch.setattr(g, "_SID_WORKTREE", {})
    (tmp_path / "workdir").mkdir()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), g.HarnessHandler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        yield port, tmp_path
    finally:
        srv.shutdown()
        srv.server_close()
        th.join(timeout=3)


def _req(port, path, method="POST", body=None, token="tok"):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"X-Token": token}
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=data,
                                 headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def _err(port, path, method="POST", body=None, token="tok"):
    with pytest.raises(urllib.error.HTTPError) as ei:
        _req(port, path, method=method, body=body, token=token)
    return ei.value.code, json.loads(ei.value.read().decode("utf-8"))


def test_session_import_transcript_auto_and_append(iw_server):
    port, _tmp = iw_server
    claude_raw = "\n".join(json.dumps(x) for x in [
        {"type": "user", "uuid": "u1", "sessionId": "cs1",
         "message": {"role": "user", "content": "hello claude"}},
        {"type": "assistant", "parentUuid": "u1",
         "message": {"role": "assistant", "content": [{"type": "text", "text": "hi there"}]}},
    ])
    r = _req(port, "/session/import", body={"transcript": claude_raw, "format": "auto",
                                            "filename": "claude-chat.jsonl"})
    assert r.get("ok") is True, r
    sid = r.get("sid")
    assert sid and r.get("transcript", {}).get("format") == "claude"
    assert r.get("count") == 2
    try:
        ms = _req(port, "/session?sid=" + sid, method="GET")
        msgs = ms.get("msgs") or []
        assert [m.get("role") for m in msgs] == ["user", "assistant"]
        assert "hello claude" in str(msgs[0].get("content"))
        # append another user message using the transcript contract too
        ap = _req(port, "/session/import", body={
            "sid": sid, "append": True,
            "transcript": json.dumps([{"role": "user", "content": "more"}]),
            "format": "generic", "filename": "more.json"})
        assert ap.get("ok") is True, ap
        assert ap.get("transcript", {}).get("format") == "generic"
        ms2 = _req(port, "/session?sid=" + sid, method="GET")
        assert len(ms2.get("msgs") or []) >= 3
        assert str((ms2.get("msgs") or [])[-1].get("content")) == "more"
        # invalid transcript / empty messages
        code, er = _err(port, "/session/import", body={"messages": []})
        assert code == 400
        code, er = _err(port, "/session/import", body={"transcript": "not-json-at-all", "format": "codex"})
        assert code == 400
        code, er = _err(port, "/session/import", body={"messages": [{"role": "user", "content": "x"}]}, token="bad")
        assert code == 401
    finally:
        with g.SESSIONS_LOCK:
            g.SESSIONS.pop(sid, None)
            g.SESS_META.pop(sid, None)


def test_session_worktree_status_create_remove(iw_server, monkeypatch):
    port, tmp = iw_server
    sid = "sid-wt-1"
    # validation
    code, er = _err(port, "/session/worktree", body={})
    assert code == 400 and "sid" in er["err"]
    code, er = _err(port, "/session/worktree", body={"sid": sid, "action": "bogus"})
    assert code == 400
    st0 = _req(port, "/session/worktree", body={"sid": sid, "action": "status"})
    assert st0.get("ok") is True and st0.get("worktree") == ""
    if not shutil.which("git"):
        pytest.skip("git not available")
    repo = tmp / "repo"
    repo.mkdir()
    env = dict(HOME=str(tmp / "home"), GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t",
               GIT_AUTHOR_EMAIL="t@test", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@test")
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / "a.txt").write_text("one\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "a.txt"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "init"], check=True, env={**__import__("os").environ, **env})
    monkeypatch.setenv("GAMA_WORKTREE_ROOTS", str(tmp))
    try:
        cr = _req(port, "/session/worktree", body={"sid": sid, "action": "create",
                                                   "repo": str(repo), "name": "wt1"})
        assert cr.get("ok") is True, cr
        wt_path = cr.get("worktree") or ""
        branch = cr.get("branch") or ""
        assert wt_path and branch.startswith("wt-")
        st1 = _req(port, "/session/worktree", body={"sid": sid, "action": "status"})
        assert st1.get("worktree") == wt_path and st1.get("branch") == branch
        assert st1.get("repo") == str(repo)
        # git summary for the active worktree (clean)
        g1 = st1.get("git") or {}
        assert g1.get("ok") is True, g1
        assert g1.get("target") == "worktree"
        assert g1.get("branch") == branch and g1.get("clean") is True
        # make an untracked file inside worktree -> summary shows it
        (Path(wt_path) / "new file.txt").write_text("x\n", encoding="utf-8")
        st1b = _req(port, "/session/worktree", body={"sid": sid, "action": "status"})
        g2 = st1b.get("git") or {}
        assert g2.get("ok") is True and g2.get("clean") is False
        assert g2.get("counts", {}).get("untracked") == 1
        assert any(c.get("path") == "new file.txt" for c in g2.get("changes") or [])
        rm = _req(port, "/session/worktree", body={"sid": sid, "action": "remove"})
        assert rm.get("ok") is True, rm
        st2 = _req(port, "/session/worktree", body={"sid": sid, "action": "status"})
        assert st2.get("worktree") == ""
    finally:
        with g.SESSIONS_LOCK:
            g.SESSIONS.pop(sid, None)
            g.SESS_META.pop(sid, None)
