"""Static checks: command palette exposes new parity features (PALETTE_PARITY_UI_V1)."""
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _app():
    return (ROOT / "ui" / "app.js").read_text(encoding="utf-8")


def test_palette_has_parity_actions():
    s = _app()
    start = s.index("var PALETTE_COMMANDS = [")
    end = s.index("function sysAction(", start)
    blk = s[start:end]
    assert "PALETTE_PARITY_UI_V1" in blk
    for needle in (
        'id: "usage"', 'id: "agents-view"',
        'id: "settings-providers"', 'id: "settings-mcp"', 'id: "settings-status"',
        'id: "settings-permissions"', 'id: "settings-skills"', 'id: "settings-memory"',
        'id: "settings-schedules"', 'id: "settings-plugins"',
        'id: "dev-files"', 'id: "dev-worktree"', 'id: "context"',
        'id: "transcript"', 'id: "find"',
        'openUsageModal()', 'openAgentsModal()',
        'openMcpSettings("providers")', 'openMcpSettings("servers")', 'openMcpSettings("status")',
        'openMcpSettings("permissions")', 'openMcpSettings("skills")', 'openMcpSettings("memory")',
        'openMcpSettings("schedules")', 'openMcpSettings("plugins")',
        'openDevPanel("files")', 'openDevPanel("worktree")', 'toggleCtx()',
        'openTranscript()', 'openFind()',
    ):
        assert needle in blk, needle
    for fn in ("openUsageModal", "openAgentsModal", "openMcpSettings", "openDevPanel", "openFind"):
        assert ("function %s(" % fn) in s, fn


def test_palette_block_has_no_innerhtml_and_assets_unchanged():
    s = _app()
    start = s.index("var PALETTE_COMMANDS = [")
    end = s.index("function sysAction(", start)
    assert "innerHTML" not in s[start:end]
    html = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
    assert "/ui/app.js?v=20261229a" in html and "/ui/i18n.js?v=20261229a" in html
    node = shutil.which("node")
    if node:
        r = subprocess.run([node, "--check", str(ROOT / "ui" / "app.js")],
                           capture_output=True, text=True, timeout=30)
        assert r.returncode == 0, r.stderr
