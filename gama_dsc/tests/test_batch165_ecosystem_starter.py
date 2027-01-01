"""Batch 165: ecosystem starter examples + docs (offline, deterministic)."""
import json
import os
import re
import shutil
import socket
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

EX = ROOT / "examples"
DOCS = ROOT / "docs"
PLUG = EX / "plugins" / "hello-plugin"
MCP = EX / "mcp"

SECRET_RES = (
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"ghp_[A-Za-z0-9]{10,}"),
    re.compile(r"BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY"),
)

EXAMPLE_FILES = [
    "skills/repo-orient/SKILL.md",
    "agents/small-diff-reviewer.md",
    "plugins/hello-plugin/plugin.json",
    "plugins/hello-plugin/run.py",
    "mcp/mcp_servers.local.json",
    "mcp/mcp_servers.remote.json",
    "mcp/project.mcp.json",
]


def read(p):
    p = Path(p)
    assert p.exists(), "missing %s" % p
    return p.read_text(encoding="utf-8")


def load_json(p):
    return json.loads(read(p))


@pytest.fixture
def public_dns(monkeypatch):
    """Make URL validators deterministic offline: every host resolves to a public IP."""
    def fake(host, port, *a, **k):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port or 443))]
    monkeypatch.setattr(socket, "getaddrinfo", fake)


# ---------------------------------------------------------------- skill
def test_skill_example_parses():
    import gama_skills_admin as sk
    raw = read(EX / "skills/repo-orient/SKILL.md")
    s = sk.parse_skill_md(raw, name_hint="repo-orient")
    assert s, "parse_skill_md returned None"
    assert s["name"] == "repo-orient"
    assert len(s["description"]) >= 10
    assert len(s["body"].splitlines()) >= 5
    assert "*" not in (s.get("tools") or [])


def test_skill_discovered_via_env_root(monkeypatch, tmp_path):
    import gama_skills_admin as sk
    monkeypatch.setenv("GAMA_SKILLS_DIRS", str(EX / "skills"))
    monkeypatch.setenv("HOME", str(tmp_path))
    roots = [p for _s, p in sk.skill_dirs(cwd=str(tmp_path))]
    assert str(EX / "skills") in roots
    names = [x.get("name") for x in sk.list_skills(cwd=str(tmp_path))]
    assert "repo-orient" in names


# ---------------------------------------------------------------- agent
def test_agent_example_parses():
    import gama_agent_defs as ad
    raw = read(EX / "agents/small-diff-reviewer.md")
    a = ad.parse_agent_md(raw, name_hint="small-diff-reviewer")
    assert a, "parse_agent_md returned None"
    assert a["name"] == "small-diff-reviewer"
    assert a["description"].strip()
    assert a["prompt"].strip()
    assert a["tools"], "explicit tools expected"
    assert "*" not in a["tools"]
    assert not a.get("warnings"), a.get("warnings")
    tl = {t.lower() for t in a["tools"]}
    for bad in ("fs_write", "fs_edit", "shell", "bash", "exec"):
        assert bad not in tl


def test_agent_as_agent_types_and_non_builtin(monkeypatch, tmp_path):
    import gama_agent_defs as ad
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("GAMA_AGENTS_DIRS", str(EX / "agents"))
    types = ad.as_agent_types(cwd=str(tmp_path))
    by = {t["type"]: t for t in types}
    assert "small-diff-reviewer" in by
    t = by["small-diff-reviewer"]
    assert t["custom"] is True and t["prompt"] and t["use"]
    assert "*" not in t["tools"]
    import gama_harness as H
    builtin = getattr(H, "_AGENT_TYPES", None) or {}
    if isinstance(builtin, dict):
        names = set(builtin)
    else:
        names = {x.get("type") if isinstance(x, dict) else x for x in builtin}
    assert "small-diff-reviewer" not in names


# ---------------------------------------------------------------- commands
@pytest.mark.parametrize("name", ["explain", "write-tests"])
def test_command_examples(name):
    import gama_harness as H
    from gama_core.text.slash import SLASH
    raw = read(ROOT / "commands" / ("%s.md" % name))
    desc, body, meta = H._slash_parse_md(raw)
    assert desc.strip()
    assert len(body) > 20
    assert "{{args}}" in body or "$ARGUMENTS" in body
    assert re.match(r"^[A-Za-z0-9_.:-]{1,80}$", name)
    assert "/" + name not in SLASH
    assert name not in {k.lstrip("/") for k in SLASH}
    assert "*" not in meta.get("allowed-tools", "")
    for attr in dir(H):
        if "RESERVED" in attr.upper():
            val = getattr(H, attr)
            if isinstance(val, (set, frozenset, list, tuple, dict)):
                assert name not in {str(x).lstrip("/") for x in val}


def test_commands_loaded_by_slash_files(monkeypatch):
    import gama_harness as H
    monkeypatch.setattr(H, "_slash_search_dirs", lambda cwd=None: [("install", str(ROOT / "commands"))])
    files = H._slash_files()
    for n in ("explain", "write-tests"):
        assert n in files, sorted(files)
        assert files[n]["description"] and files[n]["body"]


# ---------------------------------------------------------------- plugin
def test_plugin_check_ok():
    import gama_plugin_sdk as sdk
    rep = sdk.check_plugin(str(PLUG))
    assert rep["ok"] and rep["valid"], rep["errors"]
    assert rep["name"] == "hello-plugin"
    assert not rep["errors"]
    assert (PLUG / "run.py").is_file()


def test_plugin_run_py_compiles_and_harmless():
    src = read(PLUG / "run.py")
    compile(src, "run.py", "exec")
    for bad in ("os.system", "subprocess", "shutil.rmtree", "socket", "urllib", "requests", "eval(", "exec("):
        assert bad not in src, bad


def test_plugin_hooks_load_from_tmp_copy(tmp_path):
    import gama_hooks as hk
    import gama_plugin_sdk as sdk
    root = tmp_path / "plugins"
    root.mkdir()
    shutil.copytree(PLUG, root / "hello-plugin")
    assert sdk.check_plugin(str(root / "hello-plugin"))["ok"]
    hooks = hk.load_hooks(plugins_root=str(root))
    assert isinstance(hooks, dict)
    data = load_json(PLUG / "plugin.json")
    log_hook = PLUG / "hooks" / "log_event.py"
    if data.get("hooks"):
        got = [h for evs in hooks.values() for h in evs if h.get("plugin") == "hello-plugin"]
        assert got, "declared hooks must load"
    if log_hook.exists():
        src = read(log_hook)
        compile(src, "log_event.py", "exec")
        for bad in ("os.system", "subprocess", "rmtree", "socket", "urllib"):
            assert bad not in src


# ---------------------------------------------------------------- MCP
def test_mcp_local_native_registry():
    import gama_mcp_native as nat
    doc = load_json(MCP / "mcp_servers.local.json")
    assert isinstance(doc.get("servers"), dict) and doc["servers"]
    for name, raw in doc["servers"].items():
        assert raw["type"] == "local"
        assert isinstance(raw["command"], list) and raw["command"][0] == "python3"
        assert os.path.isabs(raw["command"][1]), "placeholder path must be absolute"
        assert isinstance(raw.get("environment"), dict)
        assert "enabled" in raw
        e = nat._validate_entry(name, raw)
        assert e["type"] == "local" and e["command"][0] == "python3"


def test_mcp_remote_native_registry(public_dns):
    import gama_mcp_native as nat
    doc = load_json(MCP / "mcp_servers.remote.json")
    assert doc["servers"]
    for name, raw in doc["servers"].items():
        assert raw["type"] == "remote"
        assert raw["transport"] == "streamable-http"
        assert raw["url"].startswith("https://example.invalid/mcp")
        assert raw["headers"]["Authorization"] == "env:MCP_TOKEN"
        assert nat._validate_headers(raw["headers"])["Authorization"] == "env:MCP_TOKEN"
        nat._validate_env(raw.get("environment") or {})
        assert nat._normalize_transport(raw["transport"])
        e = nat._validate_entry(name, raw)
        assert e["type"] == "remote"


def test_mcp_project_scopes():
    import gama_mcp_scopes as sc
    doc = load_json(MCP / "project.mcp.json")
    assert isinstance(doc.get("mcpServers"), dict) and doc["mcpServers"]
    for name, raw in doc["mcpServers"].items():
        assert isinstance(raw["command"], str)
        assert isinstance(raw.get("args"), list)
        assert isinstance(raw.get("env"), dict)
        e = sc._validate_entry(name, raw)
        assert e["type"] == "local"
        assert not e["warnings"], e["warnings"]


def test_mcp_remote_scopes_entry(public_dns):
    import gama_mcp_scopes as sc
    for name, raw in load_json(MCP / "mcp_servers.remote.json")["servers"].items():
        e = sc._validate_entry(name, raw)
        assert e["type"] == "remote" and e["headers"]["Authorization"] == "env:MCP_TOKEN"


# ---------------------------------------------------------------- hygiene
def test_no_secrets_in_examples_and_docs():
    files = [EX / f for f in EXAMPLE_FILES]
    files += [ROOT / "commands" / "explain.md", ROOT / "commands" / "write-tests.md",
              DOCS / "ECOSYSTEM.md", ROOT / "CONTRIBUTING.md"]
    opt = PLUG / "hooks" / "log_event.py"
    if opt.exists():
        files.append(opt)
    for f in files:
        txt = read(f)
        for rx in SECRET_RES:
            assert not rx.search(txt), "%s: %s" % (f, rx.pattern)


def test_no_example_under_repo_dot_gama_or_user_dirs():
    for f in EXAMPLE_FILES:
        assert (EX / f).is_file(), f
        assert ".gama" not in Path(f).parts
    for bad in (".gama", ".claude", ".gamacode"):
        d = ROOT / bad
        if d.exists():
            for f in d.rglob("*"):
                for n in ("repo-orient", "small-diff-reviewer", "hello-plugin"):
                    assert n not in f.name, f
    home = Path(os.path.expanduser("~"))
    assert not str(EX).startswith(str(home / ".gamacode"))
    assert not str(EX).startswith(str(home / ".claude"))


# ---------------------------------------------------------------- docs
def test_ecosystem_doc_cookbook():
    raw = read(DOCS / "ECOSYSTEM.md")
    t = raw.lower()
    assert len(raw.splitlines()) > 100
    for needle in (".gama/skills", ".claude/skills", "gama_skills_dirs", ".gama/agents",
                   "gama_agents_dirs", "commands", "skill.md"):
        assert needle in t, needle
    assert "plugin.json" in t
    assert re.search(r"scaffold|plugins?\s+(init|new|create)", t)
    assert re.search(r"validate|check_plugin|plugins?\s+check", t)
    assert "hooks.json" in t and "session_start" in t
    assert "allowlist" in t
    assert "env:" in t and "mcp_token" in t
    assert "approv" in t
    assert "example.invalid" in t
    assert "examples/" in t
    for f in ("repo-orient", "small-diff-reviewer", "hello-plugin", "explain", "write-tests"):
        assert f in t, f


def test_contributing_expanded():
    raw = read(ROOT / "CONTRIBUTING.md")
    t = raw.lower()
    assert len(raw.splitlines()) > 50
    assert "pip install -e" in t
    assert "pytest" in t
    assert "good first issue" in t
    assert "ecosystem" in t
    assert re.search(r"pull request|\bpr\b", t)


@pytest.mark.parametrize("path", [
    ROOT / "README.md", DOCS / "QUICKSTART.md", DOCS / "FIRST_10_MINUTES.md",
    DOCS / "SUPPORT.md", DOCS / "CLI.md"])
def test_docs_link_ecosystem(path):
    assert "ECOSYSTEM.md" in read(path), "%s must link ECOSYSTEM.md" % path.name


def test_ecosystem_relative_links_resolve():
    raw = read(DOCS / "ECOSYSTEM.md")
    for m in re.finditer(r"\]\((\.\./(?:examples|commands)/[^)#\s]+)", raw):
        assert (DOCS / m.group(1)).resolve().exists(), m.group(1)
