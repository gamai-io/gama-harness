"""Static regression checks for per-server Enable/Disable toggles in Settings -> MCP servers."""
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _read(name):
    return (ROOT / "ui" / name).read_text(encoding="utf-8")


def _toggle_block(js):
    start = js.index("/* MCP_TOGGLE_UI_V1")
    end = js.index("function loadMcpServersPanel()", start)
    return js[start:end]


def test_toggle_js_markers_and_endpoints():
    js = _read("app.js")
    block = _toggle_block(js)
    for marker in (
        "MCP_TOGGLE_UI_V1",
        "/mcp/servers/",
        "\"/mcp/servers/\" + action",
        "mcpServerToggles",
        "mcpServerToggleMeta",
        "data-mcp-toggle",
        "data-mcp-action",
        "Admin/owner token required",
        "No MCP servers configured.",
        "Server toggles",
        "showToast(",
        "loadMcpServersPanel()",
        "_mcpErrText(",
    ):
        assert marker in block, marker
    assert '"disable"' in block and '"enable"' in block
    assert "method: \"POST\"" in block
    assert "application/json" in block
    assert "server: name" in block
    # never innerHTML/insertAdjacentHTML for server names; everything via el()/textContent
    assert "innerHTML" not in block
    assert "insertAdjacentHTML" not in block
    assert "outerHTML" not in block
    assert "document.write" not in block
    assert "el(\"button\"" in block


def test_toggle_js_wired_in_servers_panel():
    js = _read("app.js")
    start = js.index("function loadMcpServersPanel()")
    end = js.index("function _fmtUptime(", start)
    fn = js[start:end]
    assert "srv.disabled" in fn
    assert "cfg.disabled" in fn
    assert "cfg.enabled" in fn
    assert "cfg.servers" in fn
    assert "_mcpToggleSection(" in fn
    assert "Object.keys(stdio)" in fn
    assert "button.disabled = true" in js or "btn.disabled = true" in _toggle_block(js)
    assert "btn.disabled = false" in _toggle_block(js)
    # existing read-only sections preserved
    for kept in ("_mcpCards(", "_mcpTable(", "_mcpToolList(", "/mcp/servers", "/mcp/tools", "srv.remote1"):
        assert kept in fn, kept
    # no restart UI added
    assert "/mcp/servers/restart" not in js


def test_toggle_css_block():
    css = _read("polish.css")
    assert "MCP_TOGGLE_UI_V1" in css
    block = css[css.index("/* MCP_TOGGLE_UI_V1 */"):]
    for needle in (
        ".mcp-toggle-list",
        ".mcp-toggle-row",
        ".mcp-toggle-name",
        ".mcp-toggle-badge",
        ".mcp-toggle-btn",
        ".mcp-toggle-status",
        "@media (max-width:600px)",
        "prefers-reduced-motion:reduce",
        "flex-wrap:wrap",
        "var(--p-line, #e7e9ee)",
    ):
        assert needle in block, needle


def test_asset_query_strings_unchanged():
    html = _read("index.html")
    assert "/ui/app.js?v=20261229a" in html
    assert "/ui/i18n.js?v=20261229a" in html


def test_app_js_syntax():
    node = shutil.which("node")
    if not node:
        return
    r = subprocess.run([node, "--check", str(ROOT / "ui" / "app.js")],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
