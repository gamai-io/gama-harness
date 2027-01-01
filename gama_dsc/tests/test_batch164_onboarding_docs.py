"""Batch 164: onboarding docs checks (offline, stdlib only)."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"


def read(p):
    assert p.exists(), f"missing {p}"
    return p.read_text(encoding="utf-8")


def has_any(text, *alts):
    return any(a.lower() in text for a in alts)


def test_first_10_minutes():
    raw = read(DOCS / "FIRST_10_MINUTES.md")
    t = raw.lower()
    assert len(raw.splitlines()) > 80
    assert "pip install gama-harness" in t
    assert "docker compose" in t
    assert has_any(t, "install.sh", "desktop")
    assert "/health" in t
    assert "gama-harness doctor" in t or "gama-harness onboard" in t
    assert "harness_llm_base" in t and "harness_llm_key" in t
    for m in ("lean", "general", "code"):
        assert m in t
    assert "chat" in t
    assert "ui" in t
    assert has_any(t, "gama-harness run", "cli")
    assert "gama_data_dir" in t and "workdir" in t
    assert "next" in t
    assert "](" in raw
    assert "serve --port" not in t


def test_troubleshooting():
    raw = read(DOCS / "TROUBLESHOOTING.md")
    t = raw.lower()
    assert len(raw.splitlines()) > 100
    assert "401" in t
    assert has_any(t, "bad token", "invalid token")
    assert "connection failed" in t
    assert "llm provider is not configured" in t
    assert "harness_port" in t
    assert "doctor" in t
    assert "640" in t
    assert "rootless" in t
    assert "wrapper" in t and "pip" in t
    assert "sandbox_required" in t
    assert "backup" in t and "rollback" in t
    assert "docker" in t and "migrat" in t
    assert "xattr" in t and "quarantine" in t


def test_readme_links():
    raw = read(ROOT / "README.md")
    for link in ("docs/FIRST_10_MINUTES.md", "docs/TROUBLESHOOTING.md",
                 "docs/CLI.md", "docs/UPGRADE.md", "docs/SUPPORT.md"):
        assert link in raw, link
    assert "default `acceptEdits`" in raw
    assert "~5.1k-line monolith" in raw


def test_cross_links():
    q = read(DOCS / "QUICKSTART.md")
    assert "FIRST_10_MINUTES.md" in q and "TROUBLESHOOTING.md" in q
    assert "TROUBLESHOOTING.md" in read(DOCS / "UPGRADE.md")
    assert "TROUBLESHOOTING.md" in read(DOCS / "SUPPORT.md")


def test_comparison_and_vscode_version():
    c = read(DOCS / "COMPARISON.md")
    assert "still says 0.0.1" not in c
    assert "0.3.0" in c or "v0.3" in c
    pkg = json.loads(read(ROOT / "packaging" / "vscode-extension" / "package.json"))
    assert pkg["version"] == "0.3.0"


def test_no_secret_literals():
    for n in ("FIRST_10_MINUTES.md", "TROUBLESHOOTING.md"):
        raw = read(DOCS / n)
        assert not re.search(r"sk-[A-Za-z0-9]{20,}", raw), n
        assert "ghp_" not in raw, n
        assert "BEGIN PRIVATE KEY" not in raw, n
    assert "gama-harness serve --port" not in read(DOCS / "FIRST_10_MINUTES.md")
