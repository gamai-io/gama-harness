# -*- coding: utf-8 -*-
"""Folder-interop tests: MCP config compat (Claude/Codex/OpenCode) and skill dir discovery.
All paths live under tmp_path; no real host configs, no network, no processes."""
import json

import pytest

import gama_mcp_compat as mc
import gama_mcp_stdio as ms
import gama_skillmem as sm
import gama_skills_admin as sa

ENV_KEYS = ("GAMA_MCP_ECOSYSTEM", "GAMA_PROFILE", "GAMA_PUBLIC", "GAMA_MCP_COMPAT_ALLOW_ANY",
            "GAMA_MCP_SERVERS_PATH", "GAMA_DATA_DIR", "GAMA_EXTRA_MCP", "GAMA_OPENCODE_CONFIG",
            "CODEX_HOME", "GAMA_ALLOW_OPERATOR", "GAMA_SKILLS_EXTRA", "GAMA_SKILLS_DIRS")


@pytest.fixture
def env(tmp_path, monkeypatch):
    for k in ENV_KEYS:
        monkeypatch.delenv(k, raising=False)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("CODEX_HOME", str(home / ".codex"))
    monkeypatch.setenv("GAMA_OPENCODE_CONFIG", str(home / ".config" / "opencode"))
    monkeypatch.setenv("GAMA_MCP_SERVERS_PATH", str(tmp_path / "none.json"))
    cwd = tmp_path / "proj"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    return home


def _w(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


# ---------------- 1) gama_mcp_compat ----------------

def test_load_codex(tmp_path):
    p = _w(tmp_path / "config.toml", """
[mcp_servers.alpha]
command = "npx"
args = ["-y", "pkg"]
env = { K = "v" }

[mcp_servers.beta]
url = "https://example.invalid/mcp"
enabled = false

[mcp_servers."bad name"]
command = "x"
""")
    d = mc.load_codex(str(p))
    assert set(d) == {"alpha", "beta"}
    assert d["alpha"]["command"] == ["npx", "-y", "pkg"]
    assert d["alpha"]["environment"] == {"K": "v"}
    assert d["alpha"]["type"] == "local" and d["alpha"]["source"] == "codex"
    assert d["beta"]["url"] == "https://example.invalid/mcp" and d["beta"]["enabled"] is False
    assert mc.load_codex(str(tmp_path / "missing.toml")) == {}
    assert mc.load_codex(str(_w(tmp_path / "bad.toml", "[[[ nope"))) == {}


def test_load_codex_default_codex_home(env):
    _w(env / ".codex" / "config.toml", '[mcp_servers.z]\ncommand = "node"\n')
    assert list(mc.load_codex()) == ["z"]


def test_load_claude_global_and_project(tmp_path):
    proj = tmp_path / "pp"
    p = _w(tmp_path / "claude.json", json.dumps({
        "mcpServers": {"g": {"command": "python3", "args": ["a.py"], "env": {"X": "1"}},
                       "shared": {"command": "node", "args": ["global.js"]}},
        "projects": {str(proj): {"mcpServers": {"pj": {"command": "uvx", "args": ["t"]},
                                                "shared": {"command": "node", "args": ["proj.js"]}}}},
    }))
    g = mc.load_claude(str(p))
    assert set(g) == {"g", "shared"} and g["g"]["command"] == ["python3", "a.py"]
    assert g["g"]["environment"] == {"X": "1"} and g["g"]["source"] == "claude"
    d = mc.load_claude(str(p), project=str(proj))
    assert d["pj"]["source"] == "claude-project"
    assert d["shared"]["command"] == ["node", "proj.js"]  # project local overrides global
    assert mc.load_claude(str(_w(tmp_path / "x.json", "{not json"))) == {}
    assert mc.load_claude(str(tmp_path / "nope.json")) == {}


def test_load_claude_default_home(env):
    _w(env / ".claude.json", json.dumps({"mcpServers": {"h": {"command": "deno"}}}))
    assert list(mc.load_claude()) == ["h"]


def test_load_opencode_jsonc(tmp_path):
    p = _w(tmp_path / "opencode.jsonc", """{
  // comment
  "mcp": {
    "loc": {"type": "local", "command": ["bun", "run", "x"], "environment": {"A": "b"},}, /* block */
    "rem": {"type": "remote", "url": "https://r.invalid/sse", "headers": {"Authorization": "t"}},
    "off": {"type": "local", "command": ["node"], "enabled": false},
  },
}""")
    d = mc.load_opencode(str(p))
    assert set(d) == {"loc", "rem", "off"}
    assert d["loc"]["command"] == ["bun", "run", "x"] and d["loc"]["environment"] == {"A": "b"}
    assert d["rem"]["type"] == "remote" and d["rem"]["headers"] == {"Authorization": "t"}
    assert d["off"]["enabled"] is False
    assert all(e["source"] == "opencode" for e in d.values())


def test_load_opencode_plain_json_and_candidates(env, tmp_path):
    _w(env / ".config" / "opencode" / "opencode.json", json.dumps({"mcp": {"u": {"command": ["node"]}}}))
    assert list(mc.load_opencode()) == ["u"]
    proj = tmp_path / "pr"
    _w(proj / ".opencode" / "opencode.json", json.dumps({"mcp": {"pp": {"command": ["uv"]}}}))
    assert set(mc.load_opencode(project=str(proj))) == {"u", "pp"}  # user + project merged
    _w(proj / ".opencode" / "opencode.json", json.dumps({"mcp": {"u": {"command": ["bun"]}}}))
    assert mc.load_opencode(project=str(proj))["u"]["command"] == ["bun"]  # project overrides global
    assert mc.load_opencode(str(_w(tmp_path / "e.json", "[]"))) == {}


def test_norm_entry_variants():
    n = mc._norm_entry
    assert n("a", {"command": ["npx", "-y", "p"]}, "s")["command"] == ["npx", "-y", "p"]
    assert n("a", {"command": "npx -y 'p q'"}, "s")["command"] == ["npx", "-y", "p q"]
    assert n("a", {"command": "npx", "args": ["x", 2]}, "s")["command"] == ["npx", "x", "2"]
    assert n("a", {"command": "  ", "args": ["x"]}, "s") is None
    assert n("a", {"command": []}, "s") is None
    assert n("a", {"command": "  "}, "s") is None
    assert n("a", {"command": "x", "environment": {"A": 1}, "env": {"B": 2}}, "s")["environment"] == {"A": "1"}
    assert n("-bad", {"command": "x"}, "s") is None
    assert n(5, {"command": "x"}, "s") is None
    assert n("a", "str", "s") is None
    assert n("a", {}, "s") is None
    assert n("a", {"url": "  "}, "s") is None
    assert n("a", {"url": "http://h", "type": "weird"}, "s") is None
    r = n("a", {"url": " http://h/ ", "type": "sse"}, "s")
    assert r["type"] == "sse" and r["url"] == "http://h/"
    assert n("a", {"url": "http://h"}, "s")["type"] == "remote"
    assert n("a", {"command": "x", "enabled": "false"}, "s")["enabled"] is False
    assert n("a", {"command": "x", "enabled": "yes"}, "s")["enabled"] is True


def test_discover_precedence(env, tmp_path):
    _w(env / ".config" / "opencode" / "opencode.json", json.dumps({"mcp": {
        "both": {"command": ["node", "oc"]}, "all": {"command": ["node", "oc"]}, "ooly": {"command": ["node"]}}}))
    _w(env / ".codex" / "config.toml",
       '[mcp_servers.all]\ncommand="python3"\n[mcp_servers.both]\ncommand="uv"\n[mcp_servers.conly]\ncommand="uv"\n')
    _w(env / ".claude.json", json.dumps({"mcpServers": {"all": {"command": "bun"}}}))
    d = mc.discover(cwd=str(tmp_path / "proj"))
    assert d["all"]["source"] == "claude" and d["all"]["command"] == ["bun"]
    assert d["both"]["source"] == "codex"
    assert d["ooly"]["source"] == "opencode" and d["conly"]["source"] == "codex"


def test_ecosystem_enabled(env, monkeypatch):
    assert mc.ecosystem_enabled() is False
    for prof in ("full", "code", "business", "general", "owner", "external", ""):
        monkeypatch.setenv("GAMA_PROFILE", prof)
        assert mc.ecosystem_enabled() is False  # explicit opt-in only
    monkeypatch.setenv("GAMA_MCP_ECOSYSTEM", "1")
    assert mc.ecosystem_enabled() is True
    monkeypatch.setenv("GAMA_MCP_ECOSYSTEM", "0")
    assert mc.ecosystem_enabled() is False
    monkeypatch.setenv("GAMA_MCP_ECOSYSTEM", "  ")
    assert mc.ecosystem_enabled() is False


def test_safe_runtime_entry(env, monkeypatch):
    s = mc.safe_runtime_entry
    assert s({"command": ["python3", "ok.py"]})
    assert s({"command": ["npx", "-y", "@modelcontextprotocol/server-memory"]})
    assert not s({"command": ["bash", "-c", "x"]})
    assert not s({"command": ["python3", "-c", "x"]})
    assert not s({"command": ["node", "-e", "x"]})
    assert not s({"command": ["npx", "-c", "x"]})
    assert not s({"command": ["npx", "x"]})  # npx package allowlist
    assert not s({"command": ["/tmp/evil/python3"]})
    assert not s({"command": ["python3", "ok.py"], "environment": {"LD_PRELOAD": "x"}})
    assert not s({"command": ["npx"], "enabled": False})
    assert not s({"command": []}) and not s({}) and not s(None) and not s({"command": "npx"})
    monkeypatch.setenv("GAMA_MCP_ALLOW_LOOPBACK", "1")
    assert s({"url": "http://127.0.0.1:9000/m", "type": "remote"}, name="rem")
    assert not s({"url": "http://h", "type": "remote"}, name="rem")
    assert not s({"url": "file:///etc/passwd", "type": "remote"}, name="rem")
    assert not s({"url": "http://127.0.0.1:9000/m", "type": "remote",
                  "headers": {"Authorization": "Bearer secret"}}, name="rem")
    assert not s({"url": "  "})
    monkeypatch.setenv("GAMA_MCP_COMPAT_ALLOW_ANY", "1")
    assert not s({"command": ["bash"]})
    assert not s({"command": ["bash"], "enabled": False})


def test_runtime_entries_filters(env, tmp_path, monkeypatch):
    _w(env / ".codex" / "config.toml",
       '[mcp_servers.ok]\ncommand="python3"\nargs=["ok.py"]\n[mcp_servers.risky]\ncommand="bash"\n'
       '[mcp_servers.off]\ncommand="python3"\nargs=["off.py"]\nenabled=false\n[mcp_servers.rem]\nurl="http://127.0.0.1:9000/m"\n')
    monkeypatch.setenv("GAMA_MCP_ALLOW_LOOPBACK", "1")
    d = mc.runtime_entries(cwd=str(tmp_path / "proj"))
    assert set(d) == {"ok", "rem"}


# ---------------- 2) gama_mcp_stdio ----------------

def _setup_eco(env):
    _w(env / ".codex" / "config.toml",
       '[mcp_servers.eco]\ncommand="python3"\nargs=["eco.py"]\n[mcp_servers.risky]\ncommand="bash"\n'
       '[mcp_servers.off]\ncommand="python3"\nargs=["off.py"]\nenabled=false\n[mcp_servers.conflict]\ncommand="uvx"\n'
       '[mcp_servers.rem]\nurl="http://127.0.0.1:9000/m"\n')


def _native(tmp_path, monkeypatch, doc):
    p = tmp_path / "reg.json"
    p.write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf-8")
    monkeypatch.setenv("GAMA_MCP_SERVERS_PATH", str(p))


def test_registry_ecosystem_off_by_default(env, tmp_path, monkeypatch):
    _setup_eco(env)
    _native(tmp_path, monkeypatch, {"servers": {"nat": {"command": ["node", "n"]}}})
    assert set(ms._registry_entries()) == {"nat"}
    assert set(ms.default_servers()) == {"nat"}
    assert ms.remote_servers() == {}


def test_registry_ecosystem_merge_and_native_wins(env, tmp_path, monkeypatch):
    _setup_eco(env)
    monkeypatch.setenv("GAMA_MCP_ALLOW_LOOPBACK", "1")
    _native(tmp_path, monkeypatch, {"servers": {"nat": {"command": ["node", "n"]},
                                                 "conflict": {"command": ["python3", "native.py"]}}})
    monkeypatch.setenv("GAMA_MCP_ECOSYSTEM", "1")
    ent = ms._registry_entries()
    assert set(ent) == {"nat", "conflict", "eco", "rem"}  # risky + off excluded
    assert ent["conflict"]["command"] == ["python3", "native.py"]
    ds = ms.default_servers()
    assert set(ds) == {"nat", "conflict", "eco"}
    assert ds["eco"][0] == ["python3", "eco.py"]
    assert ds["conflict"][0] == ["python3", "native.py"]
    rs = ms.remote_servers()
    assert set(rs) == {"rem"} and rs["rem"]["url"] == "http://127.0.0.1:9000/m"


def test_registry_ecosystem_explicit_opt_in(env, monkeypatch):
    _setup_eco(env)
    monkeypatch.setenv("GAMA_MCP_ALLOW_LOOPBACK", "1")
    monkeypatch.setenv("GAMA_PROFILE", "full")
    assert ms._registry_entries() == {}  # opt-in only
    monkeypatch.setenv("GAMA_MCP_ECOSYSTEM", "1")
    assert {"eco", "rem"} <= set(ms._registry_entries())
    assert "risky" not in ms._registry_entries()
    monkeypatch.setenv("GAMA_MCP_COMPAT_ALLOW_ANY", "1")
    assert "risky" not in ms._registry_entries()  # native validation still enforced
    assert "off" not in ms._registry_entries()


def test_registry_malformed_native_env_off(env, tmp_path, monkeypatch):
    _setup_eco(env)
    _native(tmp_path, monkeypatch, "{ not json")
    assert ms._registry_entries() == {}
    assert ms.default_servers() == {}
    assert ms.remote_servers() == {}


def test_registry_malformed_native_env_on_does_not_merge(env, tmp_path, monkeypatch):
    _setup_eco(env)
    _native(tmp_path, monkeypatch, "{ not json")
    monkeypatch.setenv("GAMA_MCP_ECOSYSTEM", "1")
    assert ms._registry_entries() == {}


def test_extra_mcp_wins_over_ecosystem(env, monkeypatch):
    _setup_eco(env)
    monkeypatch.setenv("GAMA_MCP_ECOSYSTEM", "1")
    monkeypatch.setenv("GAMA_EXTRA_MCP", json.dumps([{"name": "eco", "command": ["x"]}]))
    assert ms.default_servers()["eco"][0] == ["x"]


# ---------------- 3) skills ----------------

def _skill(d, name="s"):
    _w(d / name / "SKILL.md", "---\nname: %s\ndescription: d %s\n---\nbody\n" % (name, name))


@pytest.fixture
def sk(env, tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_PROFILE", "full")
    monkeypatch.setenv("GAMA_SKILLS_EXTRA", "")
    cwd = tmp_path / "proj"
    monkeypatch.setattr(sm, "WORKDIR", str(cwd))
    monkeypatch.setattr(sm, "SKILLS_DIR", str(tmp_path / "no_skills_dir"))
    monkeypatch.setattr(sm, "SCAN_CACHE", str(tmp_path / "scan_cache.json"))
    return env, cwd


def test_skillmem_dirs_codex_user_and_project(sk):
    home, cwd = sk
    ud, pd = home / ".codex" / "skills", cwd / ".codex" / "skills"
    _skill(ud, "usr")
    _skill(pd, "prj")
    dirs = sm._skill_dirs()
    assert str(ud) in dirs and str(pd) in dirs
    names = {i["name"] for i in sm._scan_walk()}
    assert {"usr", "prj"} <= names


def test_skillmem_codex_home_override(sk, tmp_path, monkeypatch):
    alt = tmp_path / "altcodex"
    monkeypatch.setenv("CODEX_HOME", str(alt))
    _skill(alt / "skills", "alt")
    _skill(sk[0] / ".codex" / "skills", "default_home")
    assert str(alt / "skills") in sm._skill_dirs()
    assert str(sk[0] / ".codex" / "skills") not in sm._skill_dirs()
    assert {i["name"] for i in sm._scan_walk()} == {"alt"}


def test_skillmem_excludes_trash(sk):
    home, cwd = sk
    root = home / ".codex" / "skills"
    _skill(root, "live")
    _skill(root / ".trash", "dead")
    _skill(root / "grp" / ".TRASH", "dead2")
    names = {i["name"] for i in sm._scan_walk()}
    assert "live" in names and "dead" not in names and "dead2" not in names


def test_skillmem_public_profile_skips_user_codex(sk, monkeypatch):
    home, cwd = sk
    monkeypatch.setenv("GAMA_PROFILE", "external")
    _skill(home / ".codex" / "skills", "usr")
    _skill(cwd / ".codex" / "skills", "prj")
    dirs = sm._skill_dirs()
    assert str(home / ".codex" / "skills") not in dirs
    assert str(cwd / ".codex" / "skills") in dirs


def test_admin_skill_dirs(env, tmp_path, monkeypatch):
    home, cwd = env, tmp_path / "proj"
    monkeypatch.setenv("GAMA_PROFILE", "full")
    expect_user = [home / ".config" / "opencode" / "skills", home / ".codex" / "skills"]
    expect_proj = [cwd / ".opencode" / "skills", cwd / ".codex" / "skills"]
    for d in expect_user + expect_proj:
        d.mkdir(parents=True)
    paths = {p: s for s, p in sa.skill_dirs(str(cwd))}
    for d in expect_user:
        assert paths[str(d)] == "user"
    for d in expect_proj:
        assert paths[str(d)] == "project"


def test_admin_skill_dirs_codex_home_and_missing(env, tmp_path, monkeypatch):
    alt = tmp_path / "ac"
    (alt / "skills").mkdir(parents=True)
    monkeypatch.setenv("CODEX_HOME", str(alt))
    res = sa.skill_dirs(str(tmp_path / "proj"))
    assert res == [("user", str(alt / "skills"))]
