"""Static regression checks for read-only MCP resources/prompts/skills browser (MCP_BROWSER_UI_V1)."""
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _read(name):
    return (ROOT / "ui" / name).read_text(encoding="utf-8")


def _browse_block(js):
    start = js.index("/* MCP_BROWSER_UI_V1")
    end = js.index("function loadMcpServersPanel()", start)
    return js[start:end]


def test_browser_js_markers_and_endpoints():
    js = _read("app.js")
    block = _browse_block(js)
    assert block.count("MCP_BROWSER_UI_V1") == 1
    for marker in (
        "MCP_BROWSER_UI_V1",
        "_mcpBrowserSection",
        "_mcpBrowseLoad",
        "_mcpBrowseRead",
        "_mcpBrowseTab",
        "_mcpBrowseSeq",
        "_mcpBrowseData",
        "mcpBrowseResources",
        "mcpBrowsePrompts",
        "mcpBrowseSkills",
        "mcpBrowseRefresh",
        "mcpBrowseMeta",
        "mcpBrowseBody",
        "/mcp/resources",
        "/mcp/prompts",
        "/mcp/skills",
        "/mcp/resource?uri=",
        "/mcp/prompt?name=",
        "/mcp/skill?name=",
        "No resources exposed.",
        "No prompts exposed.",
        "No skills exposed.",
        "MCP resources & prompts",
        "mcp-browse-row",
        "mcp-browse-read",
        "mcp-browse-get",
        "mcp-browse-detail",
        "mcp-browse-server",
        "mcp-browse-desc",
        "mcp-browse-args",
        "mcp-browse-tabs",
        "fetchJSON(",
        "_mcpSoft(",
        "_mcpErrText(",
        "_uiT(",
        "showToast(",
        "timeout: 12000",
        "aria-pressed",
        "aria-live",
        "role",
        "isConnected",
        "encodeURIComponent",
        "_mcpBrowseDetailSeq++",
        "mcp-browse-args-input",
        "argsInput",
        "timeout=8",
    ):
        assert marker in block, marker
    assert 'el("div", "mcp-browser")' in block
    assert 'el("pre", "mcp-browse-detail' in block
    assert "innerHTML" not in block
    assert "insertAdjacentHTML" not in block
    assert "outerHTML" not in block
    assert "document.write" not in block
    assert "btn.disabled = true" in block
    assert "disabled" in block
    # no collision with the existing MCP panel sequence counter
    assert "_mcpSeq" not in block
    # detail extraction
    assert "result.contents[0].text" not in block or "contents" in block
    assert "contents" in block and "JSON.stringify" in block and "messages" in block


def test_browser_wired_in_servers_panel():
    js = _read("app.js")
    start = js.index("function loadMcpServersPanel()")
    end = js.index("function _fmtUptime(", start)
    fn = js[start:end]
    assert "body.appendChild(_mcpBrowserSection());" in fn
    main_idx = fn.rindex("body.appendChild(_mcpBrowserSection());")
    assert main_idx > fn.index("mcpToolsBy")
    assert main_idx < fn.index("meta.textContent = fmtTime")
    # also exposed on gateway early-error path
    assert fn.count("body.appendChild(_mcpBrowserSection());") == 2
    for kept in ("_mcpCards(", "_mcpTable(", "_mcpToolList(", "/mcp/servers", "/mcp/tools", "srv.remote1"):
        assert kept in fn, kept


def test_browser_css_block():
    css = _read("polish.css")
    assert "MCP_BROWSER_UI_V1" in css
    block = css[css.index("/* MCP_BROWSER_UI_V1 */"):]
    for needle in (
        ".mcp-browser",
        ".mcp-browse-tabs",
        ".mcp-browse-row",
        ".mcp-browse-name",
        ".mcp-browse-server",
        ".mcp-browse-desc",
        ".mcp-browse-args",
        ".mcp-browse-detail",
        "@media (max-width:600px)",
        "prefers-reduced-motion:reduce",
        "flex-wrap:wrap",
        "var(--p-line, #e7e9ee)",
    ):
        assert needle in block, needle


def test_asset_query_strings_unchanged():
    html = _read("index.html")
    assert "/ui/app.js?v=20261230b" in html
    assert "/ui/i18n.js?v=20261230b" in html


def test_app_js_syntax():
    node = shutil.which("node")
    if not node:
        return
    r = subprocess.run([node, "--check", str(ROOT / "ui" / "app.js")],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
