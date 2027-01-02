"""Batch 178: OpenCode compatibility for gama_import, agent_defs, slash dirs."""
import json
import os
import types
from pathlib import Path

import pytest

import gama_import
from gama_import import apply_import, plan_import
from gama_core.integrations import agent_defs
from gama_core.tools.slash_search_dirs import _slash_search_dirs

JSONC = """{
  // line comment with "quotes" and sk-commentsecret
  "model": "anthropic/claude-test", /* block */
  "url": "http://example.com/a//b",
  "provider": {
    "anthropic": {"options": {"apiKey": "sk-provider-secret-123",},},
  },
  "mcp": {
    "demo": {"type": "local", "command": ["run"],
             "environment": {"GH": "ghp_abcdefSECRET123"},
             "headers": {"Authorization": "Bearer abcdef123456"},},
  },
  "instructions": ["AGENTS.md",],
}
"""
SECRETS = ["sk-provider-secret-123", "ghp_abcdefSECRET123", "abcdef123456"]


def _w(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("OPENCODE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("GAMA_AGENTS_DIRS", raising=False)


@pytest.fixture
def env(tmp_path):
    home, root = tmp_path / "home", tmp_path / "proj"
    home.mkdir()
    root.mkdir()
    cfg = home / ".config" / "opencode"
    _w(cfg / "opencode.jsonc", JSONC)
    _w(cfg / "agent" / "rev.md", "---\ndescription: reviewer\nmode: subagent\n---\nReview code.\n")
    _w(root / ".opencode" / "command" / "hello.md", "Say hello $ARGUMENTS\n")
    _w(root / ".opencode" / "skills" / "sk" / "SKILL.md", "# skill\n")
    _w(home / ".local/share/opencode/opencode.db", "SQLITE-SECRET-CONTENT sk-dbsecret")
    _w(home / ".local/share/opencode/storage/session/s1.json", "SESSION-SECRET-BODY")
    # other tools that must be excluded by --from opencode
    _w(home / ".codex/AGENTS.md", "codex")
    _w(home / ".claude/CLAUDE.md", "claude")
    return home, root


def _oc(plan):
    return [i for i in plan["items"] if i["tool"] == "opencode"]


def test_jsonc_parser_comments_and_trailing_commas():
    data = gama_import._loads_jsonc(JSONC)
    assert data["model"] == "anthropic/claude-test"
    assert data["url"] == "http://example.com/a//b"  # // inside string kept
    assert data["instructions"] == ["AGENTS.md"]
    with pytest.raises(ValueError):
        gama_import._loads_jsonc("{/* unterminated")


def test_plan_opencode_only_redacted(env):
    home, root = env
    before = sorted(p.relative_to(root) for p in root.rglob("*"))
    plan = plan_import(root=root, home=home, from_tool="opencode")
    assert sorted(p.relative_to(root) for p in root.rglob("*")) == before
    assert plan["ok"] and plan["dry_run"] is True
    assert {i["tool"] for i in plan["items"]} == {"opencode"}
    assert {s["tool"] for s in plan["sources"]} == {"opencode"}
    dumped = json.dumps(plan)
    for s in SECRETS + ["sk-dbsecret", "SQLITE-SECRET", "SESSION-SECRET", "sk-commentsecret"]:
        assert s not in dumped
    assert "[REDACTED]" in dumped
    kinds = {i["kind"]: i for i in _oc(plan)}
    assert {"config-summary", "agent", "command", "skill", "sessions-index"} <= set(kinds)
    cfg = json.loads(kinds["config-summary"]["preview"])
    assert cfg["model"] == "anthropic/claude-test"
    assert kinds["config-summary"]["target"] == ".gama/import/opencode/config-summary.json"
    assert kinds["agent"]["target"] == ".gama/agents/rev.md"
    assert kinds["command"]["target"] == ".gama/commands/hello.md"
    assert kinds["skill"]["target"] == ".agents/skills/sk/SKILL.md"
    assert kinds["sessions-index"]["target"] == ".gama/import/opencode/sessions-index.json"


def test_sessions_index_names_only_and_no_sessions_flag(env):
    home, root = env
    plan = plan_import(root=root, home=home, from_tool="opencode")
    idx = [i for i in plan["items"] if i["kind"] == "sessions-index"][0]
    names = {e["name"] for e in json.loads(idx["preview"])}
    assert "opencode.db" in names
    assert "SESSION-SECRET" not in idx["preview"]
    plan2 = plan_import(root=root, home=home, from_tool="opencode", include_sessions=False)
    assert not [i for i in plan2["items"] if i["kind"] == "sessions-index"]


def test_from_filter_excludes_other_tools(env):
    home, root = env
    allp = plan_import(root=root, home=home)
    assert {"codex", "claude", "opencode"} <= {i["tool"] for i in allp["items"]}
    both = plan_import(root=root, home=home, from_tool="opencode,codex")
    assert {i["tool"] for i in both["items"]} == {"opencode", "codex"}


def test_cli_json_from_opencode(env, capsys):
    home, root = env
    rc = gama_import.main(["--root", str(root), "--home", str(home), "--from", "opencode", "--json"])
    out = json.loads(capsys.readouterr().out)
    assert rc == 0
    assert out["items"] and {i["tool"] for i in out["items"]} == {"opencode"}
    assert "codex" not in {s["tool"] for s in out["sources"]}
    assert "sk-provider-secret-123" not in json.dumps(out)


def test_apply_writes_and_respects_conflicts(env):
    home, root = env
    plan = plan_import(root=root, home=home, from_tool="opencode")
    existing = root / ".gama/agents/rev.md"
    _w(existing, "keep me")
    res = apply_import(plan, root)
    assert ".gama/agents/rev.md" in res["conflicts"]
    assert existing.read_text() == "keep me"
    assert res["ok"] is False and not res["errors"]
    assert (root / ".gama/commands/hello.md").read_text() == "Say hello $ARGUMENTS\n"
    assert (root / ".agents/skills/sk/SKILL.md").read_text() == "# skill\n"
    summ = (root / ".gama/import/opencode/config-summary.json").read_text()
    assert "sk-provider-secret-123" not in summ and "ghp_abcdefSECRET123" not in summ
    assert json.loads(summ)["model"] == "anthropic/claude-test"
    sess = (root / ".gama/import/opencode/sessions-index.json").read_text()
    assert "SESSION-SECRET" not in sess
    assert not (root / ".gama/import/codex").exists()
    res = apply_import(plan, root, overwrite=True)
    assert res["ok"] and existing.read_text().startswith("---")


def test_opencode_config_dir_env(tmp_path, monkeypatch):
    home, root = tmp_path / "h", tmp_path / "r"
    home.mkdir(); root.mkdir()
    alt = tmp_path / "altcfg"
    _w(alt / "agents" / "x.md", "---\ndescription: d\n---\nbody\n")
    monkeypatch.setenv("OPENCODE_CONFIG_DIR", str(alt))
    plan = plan_import(root=root, home=home, from_tool="opencode")
    assert any(i["kind"] == "agent" and i["target"] == ".gama/agents/x.md" for i in plan["items"])


def test_invalid_jsonc_warns_not_crashes(tmp_path):
    home, root = tmp_path / "h", tmp_path / "r"
    home.mkdir(); root.mkdir()
    _w(root / "opencode.jsonc", "{ /* never closed ")
    plan = plan_import(root=root, home=home, from_tool="opencode")
    assert plan["ok"] and any("opencode" in w for w in plan["warnings"])


def test_existing_claude_codex_unaffected(tmp_path):
    home, root = tmp_path / "h", tmp_path / "r"
    home.mkdir(); root.mkdir()
    _w(home / ".codex/config.toml", 'model = "gpt-test"\n')
    _w(home / ".claude/skills/demo/SKILL.md", "# Demo")
    plan = plan_import(root=root, home=home)
    assert plan["ok"]
    assert not _oc(plan)
    assert any(i["tool"] == "codex" and i["kind"] == "config-summary" for i in plan["items"])
    assert any(i["tool"] == "claude" and i["target"] == ".agents/skills/demo/SKILL.md" for i in plan["items"])
    only = plan_import(root=root, home=home, from_tool="claude")
    assert {i["tool"] for i in only["items"]} == {"claude"}


def test_agent_dirs_and_load(tmp_path, monkeypatch):
    home, proj = tmp_path / "h", tmp_path / "p"
    monkeypatch.setenv("HOME", str(home))
    _w(proj / ".opencode/agent/a1.md", "---\ndescription: one\n---\nPrompt one\n")
    _w(proj / ".opencode/agents/a2.md", "---\ndescription: two\n---\nPrompt two\n")
    _w(home / ".config/opencode/agent/u1.md", "---\ndescription: user\n---\nUser prompt\n")
    paths = [p for _, p in agent_dirs_(proj)]
    assert str(proj / ".opencode/agent") in paths
    assert str(proj / ".opencode/agents") in paths
    assert str(home / ".config/opencode/agent") in paths
    names = {a["name"]: a for a in agent_defs.load_agents(proj)}
    assert {"a1", "a2", "u1"} <= set(names)
    assert names["a1"]["prompt"] == "Prompt one"
    assert names["u1"]["source"] == "user"
    assert agent_defs.lookup("A1", proj)["description"] == "one"
    # env override dir
    alt = tmp_path / "alt"
    _w(alt / "agents" / "e1.md", "---\ndescription: e\n---\nE prompt\n")
    monkeypatch.setenv("OPENCODE_CONFIG_DIR", str(alt))
    assert str(alt / "agents") in [p for _, p in agent_dirs_(proj)]
    assert "e1" in {a["name"] for a in agent_defs.load_agents(proj)}


def agent_dirs_(cwd):
    return agent_defs.agent_dirs(cwd)


def _harness(workdir, slash):
    return types.SimpleNamespace(
        WORKDIR=str(workdir), _SLASH_DIR=str(slash), os=os,
        _cwd_effective=lambda: str(workdir),
    )


def test_slash_search_dirs_include_opencode(tmp_path, monkeypatch):
    home, proj, slash = tmp_path / "h", tmp_path / "p", tmp_path / "inst"
    monkeypatch.setenv("HOME", str(home))
    slash.mkdir()
    for d in (proj / ".opencode/command", proj / ".opencode/commands",
              home / ".config/opencode/command", home / ".config/opencode/commands"):
        d.mkdir(parents=True)
    got = [(s, p) for s, p in _slash_search_dirs(_harness(proj, slash))]
    paths = [os.path.realpath(p) for _, p in got]
    for d in (proj / ".opencode/command", proj / ".opencode/commands",
              home / ".config/opencode/command", home / ".config/opencode/commands"):
        assert os.path.realpath(d) in paths
    assert got[-1][0] == "install"
    alt = tmp_path / "alt"
    (alt / "commands").mkdir(parents=True)
    monkeypatch.setenv("OPENCODE_CONFIG_DIR", str(alt))
    paths = [os.path.realpath(p) for _, p in _slash_search_dirs(_harness(proj, slash))]
    assert os.path.realpath(alt / "commands") in paths
    assert os.path.realpath(home / ".config/opencode/command") not in paths


def test_apply_rejects_pivot_to_unlisted_file_within_allowed_dir(tmp_path):
    from gama_import import apply_import
    home, root = tmp_path / "h", tmp_path / "r"
    home.mkdir(); root.mkdir()
    d = home / ".claude" / "skills" / "s"
    d.mkdir(parents=True)
    legit = d / "SKILL.md"; legit.write_text("ok", encoding="utf-8")
    other = home / ".claude" / "secret-extra.md"; other.write_text("SECRET", encoding="utf-8")
    plan = {
        "dry_run": True,
        "sources": [{"tool": "claude", "kind": "skills", "path": str(home / ".claude" / "skills")}],
        "source_files": [str(legit.resolve())],
        "items": [{
            "tool": "claude", "kind": "skill", "source": str(other),
            "target": ".agents/skills/s/SKILL.md", "action": "create", "reason": "copy skill",
        }],
    }
    res = apply_import(plan, root)
    assert res["ok"] is False
    assert not (root / ".agents/skills/s/SKILL.md").exists()


def test_duplicate_targets_across_tools_deduped(tmp_path):
    from gama_import import plan_import
    home, root = tmp_path / "h", tmp_path / "r"
    for base in (home / ".claude" / "skills" / "same", root / ".opencode" / "skills" / "same"):
        base.mkdir(parents=True)
        (base / "SKILL.md").write_text("---\nname: same\ndescription: d\n---\nbody\n", encoding="utf-8")
    plan = plan_import(root=root, home=home)
    tgt = ".agents/skills/same/SKILL.md"
    items = [i for i in plan["items"] if i.get("target") == tgt]
    assert len(items) >= 2
    active = [i for i in items if i.get("action") != "skip"]
    skipped = [i for i in items if i.get("action") == "skip" and i.get("duplicate_of")]
    assert len(active) == 1 and skipped
