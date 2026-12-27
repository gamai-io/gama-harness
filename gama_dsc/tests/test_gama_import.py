import json
from pathlib import Path

from gama_import import apply_import, plan_import


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_import_is_redacted_dry_run_and_safe_apply(tmp_path):
    home = tmp_path / "home"
    root = tmp_path / "project"
    home.mkdir()
    root.mkdir()

    _write(
        home / ".codex/config.toml",
        'model = "gpt-test"\n[mcp_servers.demo]\ncommand = "run"\nenv = { API_KEY = "sk-super-secret" }\n',
    )
    _write(home / ".codex/AGENTS.md", "Codex instructions")
    _write(home / ".codex/sessions/one.jsonl", '{"secret":"sk-session-secret"}\n')
    _write(home / ".claude/settings.json", '{"permissions":{"allow":["Read"]},"env":{"TOKEN":"ghp-secret"}}')
    _write(home / ".claude/CLAUDE.md", "Claude instructions")
    _write(home / ".claude/skills/demo/SKILL.md", "# Demo skill")
    _write(home / ".claude/projects/p/one.jsonl", "session")
    _write(root / ".clinerules", "be careful")
    _write(root / "GEMINI.md", "already loaded")
    _write(root / ".agents/skills/local/SKILL.md", "local")
    _write(home / ".codex/.env", "sk-must-never-be-read")

    before = sorted(str(p.relative_to(root)) for p in root.rglob("*"))
    plan = plan_import(root=root, home=home)
    after = sorted(str(p.relative_to(root)) for p in root.rglob("*"))

    assert plan["ok"] and plan["dry_run"] is True
    assert before == after
    dumped = json.dumps(plan, sort_keys=True)
    assert "sk-super-secret" not in dumped
    assert "ghp-secret" not in dumped
    assert "sk-must-never-be-read" not in dumped
    assert "[REDACTED]" in dumped
    assert any(i["kind"] == "sessions-index" for i in plan["items"])
    assert any(i["kind"] == "skill" for i in plan["items"])
    assert any(i["action"] == "skip" and i["tool"] == "gemini" for i in plan["items"])

    existing = root / ".gama/import/codex/config-summary.json"
    existing.parent.mkdir(parents=True)
    existing.write_text("keep me", encoding="utf-8")
    result = apply_import(plan, root)
    assert str(existing.relative_to(root)) in result["conflicts"]
    assert existing.read_text(encoding="utf-8") == "keep me"

    result = apply_import(plan, root, overwrite=True)
    assert result["ok"]
    assert json.loads(existing.read_text(encoding="utf-8"))["model"] == "gpt-test"
    assert (root / ".agents/skills/demo/SKILL.md").read_text(encoding="utf-8") == "# Demo skill"


def test_apply_rejects_path_traversal(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    plan = {
        "dry_run": True,
        "items": [{
            "tool": "test", "kind": "test", "source": "ignored",
            "target": "../outside.txt", "action": "create", "reason": "test",
            "preview": "no write",
        }],
    }
    result = apply_import(plan, root)
    assert not result["ok"]
    assert result["errors"]
    assert not (tmp_path / "outside.txt").exists()


def test_apply_rejects_symlink_component(tmp_path):
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    (root / "link").symlink_to(outside, target_is_directory=True)
    plan = {
        "dry_run": True,
        "items": [{
            "tool": "test", "kind": "test", "source": "ignored",
            "target": "link/file.txt", "action": "create", "reason": "test",
            "preview": "no write",
        }],
    }
    result = apply_import(plan, root)
    assert not result["ok"]
    assert not (outside / "file.txt").exists()
