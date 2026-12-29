"""Custom slash commands V2: project/user/install scan, frontmatter, args, /slash/list."""
import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import gama_harness as g


def _write(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def _setup_dirs(tmp_path, monkeypatch):
    proj = tmp_path / "proj"
    home = tmp_path / "home"
    proj.mkdir()
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(g, "_cwd_effective", lambda: str(proj))
    monkeypatch.setattr(g, "WORKDIR", str(proj))
    return proj, home


def test_custom_commands_sources_frontmatter_and_namespaces(tmp_path, monkeypatch):
    proj, home = _setup_dirs(tmp_path, monkeypatch)
    _write(proj / ".gama" / "commands" / "deploy.md",
           "---\ndescription: Deploy service\nargument-hint: <service> <env>\n"
           "model: deepseek-flash\nallowed-tools: shell fs_read, fs_grep\n---\n"
           "Deploy $1 to $2. All: $ARGUMENTS / {{args}}\n")
    _write(proj / ".gama" / "commands" / "team" / "review.md",
           "---\ndescription: Team review\n---\nReview $1\n")
    _write(home / ".gamacode" / "commands" / "global.md",
           "---\ndescription: Global cmd\n---\nGlobal body\n")
    _write(proj / ".claude" / "commands" / "claudecmd.md",
           "---\ndescription: Claude cmd\n---\nClaude compat body\n")
    _write(proj / ".gama" / "commands" / "ignored.txt", "nope")
    _write(proj / ".gama" / "commands" / ".hidden.md", "hidden")

    cmds = g._slash_files()
    assert "deploy" in cmds and "team:review" in cmds and "global" in cmds
    assert "claudecmd" in cmds and "ignored" not in cmds and ".hidden" not in cmds
    d = cmds["deploy"]
    assert d["source"] == "project"
    assert d["description"] == "Deploy service"
    assert d["argument_hint"] == "<service> <env>"
    assert d["model"] == "deepseek-flash"
    assert d["allowed_tools_list"] == ["shell", "fs_read", "fs_grep"]
    assert cmds["team:review"]["source"] == "project"
    assert cmds["global"]["source"] == "user"
    assert cmds["claudecmd"]["source"] == "project"
    # install commands remain available
    assert cmds["review"]["source"] == "install"


def test_slash_expand_placeholders_model_and_namespace(tmp_path, monkeypatch):
    proj, home = _setup_dirs(tmp_path, monkeypatch)
    _write(proj / ".gama" / "commands" / "deploy.md",
           "---\ndescription: Deploy\nargument-hint: <svc> <env>\nmodel: deepseek-flash\n"
           "allowed-tools: shell fs_read\n---\nDeploy $1 to $2 [{{args}}] ($ARGUMENTS) missing=$3\n")
    _write(proj / ".gama" / "commands" / "team" / "review.md",
           "---\ndescription: R\n---\nReview $1\n")
    r = g._slash_expand("/deploy api prod")
    assert r is not None
    assert r["name"] == "deploy" and r["args"] == "api prod"
    assert "Deploy api to prod [api prod] (api prod) missing=" in r["prompt"]
    assert r["model"] == "deepseek-flash"
    assert r["allowed_tools"] == ["shell", "fs_read"]
    assert r["source"] == "project"
    r2 = g._slash_expand("/team:review src/app.py")
    assert r2 and "Review src/app.py" in r2["prompt"]
    # built-in commands never expand from markdown
    assert g._slash_expand("/help") is None
    assert g._slash_expand("/test foo") is None
    # missing custom command -> None, traversal rejected
    assert g._slash_expand("/nope x") is None
    assert g._slash_expand("/../deploy x") is None


def test_slash_list_includes_builtin_and_custom(tmp_path, monkeypatch):
    proj, home = _setup_dirs(tmp_path, monkeypatch)
    _write(proj / ".gama" / "commands" / "deploy.md",
           "---\ndescription: Deploy service\nargument-hint: <svc>\nmodel: deepseek-flash\n"
           "allowed-tools: shell\n---\nDeploy $1\n")
    _write(proj / ".gama" / "commands" / "help.md", "---\ndescription: override should skip\n---\nx")
    rows = g._slash_list_commands()
    by = {r["name"]: r for r in rows}
    assert "/help" in by and by["/help"]["source"] == "builtin"
    assert "/compact" in by and "/model" in by
    assert "/deploy" in by
    d = by["/deploy"]
    assert d["description"] == "Deploy service"
    assert d["argument_hint"] == "<svc>"
    assert d["source"] == "project"
    assert d["model"] == "deepseek-flash"
    assert d["allowed_tools"] == ["shell"]
    # custom /help must not override builtin /help
    assert by["/help"]["source"] == "builtin"
    assert by["/help"]["description"] != "override should skip"


def test_slash_tool_list_and_run_custom(tmp_path, monkeypatch):
    proj, home = _setup_dirs(tmp_path, monkeypatch)
    _write(proj / ".gama" / "commands" / "deploy.md",
           "---\ndescription: Deploy\nargument-hint: <svc>\n---\nDeploy $1 now\n")
    lst = g._slash_tool({"action": "list"})
    assert lst.get("ok") and any(c["name"] == "deploy" for c in lst["commands"])
    run = g._slash_tool({"action": "run", "name": "deploy", "args": "api"})
    assert run.get("ok") and run["prompt"] == "Deploy api now"
    assert not g._slash_tool({"action": "run", "name": "missing"}).get("ok")


@pytest.fixture
def slash_server(monkeypatch):
    monkeypatch.setitem(g.CONFIG, "token", "tok")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), g.HarnessHandler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        yield port
    finally:
        srv.shutdown()
        srv.server_close()
        th.join(timeout=3)


def test_slash_list_http_endpoint(slash_server, tmp_path, monkeypatch):
    proj, home = _setup_dirs(tmp_path, monkeypatch)
    _write(proj / ".gama" / "commands" / "deploy.md",
           "---\ndescription: Deploy\nargument-hint: <svc>\nmodel: deepseek-flash\n---\nDeploy $1\n")
    req = urllib.request.Request("http://127.0.0.1:%d/slash/list" % slash_server,
                                 headers={"X-Token": "tok"})
    with urllib.request.urlopen(req, timeout=10) as r:
        data = json.loads(r.read().decode("utf-8"))
    assert data.get("ok") is True and data.get("count") == len(data.get("commands") or [])
    by = {x["name"]: x for x in data["commands"]}
    assert "/help" in by and "/deploy" in by
    assert by["/deploy"]["source"] == "project" and by["/deploy"]["model"] == "deepseek-flash"
    # no token -> 401
    req2 = urllib.request.Request("http://127.0.0.1:%d/slash/list" % slash_server)
    with pytest.raises(urllib.error.HTTPError) as ei:
        urllib.request.urlopen(req2, timeout=10)
    assert ei.value.code == 401
