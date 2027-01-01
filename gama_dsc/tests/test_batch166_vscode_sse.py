"""Batch 166: VS Code extension read-only structured SSE summaries."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

EXT = Path(__file__).resolve().parents[2] / "packaging" / "vscode-extension"
JS = (EXT / "extension.js").read_text(encoding="utf-8")
README = (EXT / "README.md").read_text(encoding="utf-8")
PKG = json.loads((EXT / "package.json").read_text(encoding="utf-8"))

FORBIDDEN = re.compile(
    r"WorkspaceEdit|applyEdit|\.edit\(|writeFile|createWebviewPanel|\beval\s*\(|"
    r"new Function|setInterval|applyDiff|rejectDiff"
)


@pytest.mark.parametrize("name", ["diff", "edit_pending", "tool_use", "tool_result"])
def test_sse_event_handled(name):
    assert re.search(r"""['"]%s['"]""" % name, JS)


@pytest.mark.parametrize("marker", ["[diff]", "[pending edit]", "[tool"])
def test_summary_markers(marker):
    assert marker in JS


@pytest.mark.parametrize("field", ["obj.path", "obj.added", "obj.removed", "obj.name", "obj.ok"])
def test_summary_fields(field):
    assert field in JS


@pytest.mark.parametrize("name", ["delta", "status", "error", "done"])
def test_existing_events_kept(name):
    assert name in JS


def test_no_forbidden_patterns():
    assert not FORBIDDEN.search(JS)


def test_version_unchanged():
    assert PKG["version"] == "0.3.0"


@pytest.mark.parametrize("word", ["diff", "edit_pending", "tool_use", "tool_result"])
def test_readme_mentions_events(word):
    assert word in README


def test_readme_read_only_vs_server_edits():
    low = README.lower()
    assert "read-only" in low or "read only" in low
    assert "acceptedits" in low
    assert "yolo" in low
    assert "/approve" in low or "web ui" in low


@pytest.mark.parametrize(
    "word", ["not published", "SecretStorage", "loopback", "scripts/package_vscode.py"]
)
def test_readme_retained(word):
    assert word.lower() in README.lower()


@pytest.mark.skipif(shutil.which("node") is None, reason="node not available")
def test_node_check():
    r = subprocess.run(
        ["node", "--check", str(EXT / "extension.js")],
        capture_output=True, text=True, timeout=60,
    )
    assert r.returncode == 0, r.stderr
