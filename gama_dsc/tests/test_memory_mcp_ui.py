"""Static regression checks for Settings > Memory (MEMORY_UI_V1) and
Settings > MCP servers add/remove (MCP_REGISTRY_UI_V1)."""
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _read(name):
    return (ROOT / "ui" / name).read_text(encoding="utf-8")


def test_memory_tab_and_pane_markup():
    html = _read("index.html")
    assert 'id="mcpTabMemory"' in html
    assert 'role="tab"' in html
    assert 'aria-controls="mcpPaneMemory"' in html
    assert '>Memory</button>' in html
    assert 'id="mcpPaneMemory" class="diff-modal-body" role="tabpanel" aria-labelledby="mcpTabMemory" hidden' in html
    assert 'id="memRefresh"' in html
    assert 'id="memMeta"' in html and 'aria-live="polite"' in html and 'role="status"' in html
    assert 'id="memSearchInput"' in html
    assert 'placeholder="Search memory"' in html
    assert 'id="memBody"' in html
    # Memory tab sits after Skills inside the settings tablist
    assert html.index('id="mcpTabSkills"') < html.index('id="mcpTabMemory"')
    assert html.index('id="mcpPaneSkills"') < html.index('id="mcpPaneMemory"')
    # existing tabs must remain intact
    for kept in ("mcpTabProviders", "mcpTabServers", "mcpTabStatus", "mcpTabPermissions",
                 "mcpTabSkills", "mcpPaneProviders", "mcpPaneServers", "mcpPaneStatus",
                 "mcpPanePermissions", "mcpPaneSkills"):
        assert kept in html, kept
    # asset query versions must not change
    assert "/ui/i18n.js?v=20261230c" in html
    assert "/ui/app.js?v=20261230c" in html


def _memory_block(js):
    return js[js.index("/* MEMORY_UI_V1"):js.index("function loadProvidersPanel(")]


def test_memory_js_markers_and_endpoints():
    js = _read("app.js")
    block = _memory_block(js)
    for marker in (
        "MEMORY_UI_V1",
        "function loadMemoryPanel(",
        "function _memOpen(",
        "function _memDelete(",
        "function _memNewForm(",
        "function _memRenderTopics(",
        "function _memRenderHits(",
        "function _memPost(",
        "function _memErrText(",
        "/memory/list",
        "/memory/search?q=",
        "/memory/get?topic=",
        "/memory/save",
        "/memory/delete",
        "confirm: true",
        'mode: "replace"',
        'backup: true',
        "memMeta",
        "memBody",
        "memSearchInput",
        "memEditContent",
        "memEditSave",
        "memEditMode",
        "memNewName",
        "memNewContent",
        "memNewSave",
        "memEditor",
        "memNewStatus",
        "memEditStatus",
        "memStatus",
        "No memory topics yet.",
        "Delete memory topic ",
        "(moves to trash)",
        "window.confirm",
        "encodeURIComponent",
        "relTime(",
        "fmtTime(",
        "showToast(",
        "role",
        "aria-live",
        "ta.rows = 14",
        "append",
        "replace",
        '"Content-Type": "application/json"',
        "JSON.stringify",
    ):
        assert marker in block, marker
    # edit save payload fields
    assert "topic: name" in block and "ta.value" in block and "mode: mode" in block
    # new topic payload fields
    assert "topic: name, content: content, mode: \"replace\"" in block
    # error includes server body.err
    assert "e.body && e.body.err" in block or "e.body.err" in block


def test_memory_js_safe_rendering():
    js = _read("app.js")
    block = _memory_block(js)
    for bad in ("innerHTML", "insertAdjacentHTML", "outerHTML", "document.write", "eval(", "new Function"):
        assert bad not in block, bad
    assert "el(" in block and "textContent" in block
    assert ".value = String(" in block


def test_memory_tab_wired_in_set_mcp_tab_and_listeners():
    js = _read("app.js")
    seg = js[js.index("function setMcpTab("):js.index("function openMcpSettings(")]
    assert 'memory: ["mcpTabMemory", "mcpPaneMemory"]' in seg
    assert '"memory"' in seg
    assert 'loadMemoryPanel()' in seg
    assert js.count('$("mcpTabMemory").addEventListener("click"') >= 1
    assert js.count('$("memRefresh").addEventListener("click"') >= 1
    assert js.count('$("memSearchInput").addEventListener("input"') >= 1
    assert js.count('$("memSearchInput").addEventListener("keydown"') >= 1
    assert "_memSearchTimer" in js


def _registry_block(js):
    return js[js.index("/* MCP_REGISTRY_UI_V1"):js.index("function loadMcpServersPanel()")]


def test_mcp_registry_js_markers_and_endpoints():
    js = _read("app.js")
    block = _registry_block(js)
    toggle = js[js.index("/* MCP_TOGGLE_UI_V1"):js.index("function loadMcpServersPanel()")]
    for marker in (
        "MCP_REGISTRY_UI_V1",
        "function _mcpAddBox(",
        "function _mcpParseCommand(",
        "function _mcpRemove(",
        "function _mcpAddSetStatus(",
        "/mcp/add",
        "/mcp/remove",
        'var q = "Remove MCP server "',
        "from registry?",
        "confirm: true",
        "mcp-add-box",
        "mcp-add-form",
        "mcp-add-actions",
        "mcp-add-status",
        "mcpAddName",
        "mcpAddType",
        "mcpAddCommand",
        "mcpAddUrl",
        "mcpAddSave",
        "mcpAddStatus",
        "mcp-remove-btn",
        "data-mcp-remove",
        "Add MCP server",
        "Add server",
        "Added: ",
        "Removed: ",
        "payload.command = parsed.value",
        "url",
        'type: type',
        'type === "remote"',
        "JSON.parse",
        "split(/\\s+/)",
        "Array.isArray",
        '"Content-Type": "application/json"',
        "JSON.stringify",
        "method: \"POST\"",
        "loadMcpServersPanel()",
        "showToast(",
        "_mcpToggleErrText(",
    ):
        assert marker in block, marker
    # toggle section appends add box even with zero servers and keeps existing toggles
    assert "_mcpAddBox()" in toggle
    assert "_mcpTogglePost(" in toggle
    assert "data-mcp-toggle" in toggle
    assert "data-mcp-action" in toggle
    assert "mcp-remove-btn" in toggle
    assert "data-mcp-remove" in toggle
    assert "No MCP servers configured." in toggle


def test_mcp_registry_js_safe_rendering():
    js = _read("app.js")
    block = _registry_block(js)
    for bad in ("innerHTML", "insertAdjacentHTML", "outerHTML", "document.write", "eval(", "new Function"):
        assert bad not in block, bad
    assert "el(" in block and "textContent" in block


def test_css_blocks():
    css = _read("polish.css")
    assert "/* MEMORY_UI_V1 */" in css
    mem = css[css.index("/* MEMORY_UI_V1 */"):css.index("/* MCP_REGISTRY_UI_V1 */")]
    for needle in (
        ".mem-search-row",
        ".mem-list",
        ".mem-row",
        ".mem-main",
        ".mem-name",
        ".mem-badge",
        ".mem-actions",
        ".mem-status",
        ".mem-new",
        ".mem-new-form",
        ".mem-editor",
        ".mem-editor-textarea",
        ".mem-editor-actions",
        "@media (max-width:600px)",
        "prefers-reduced-motion:reduce",
        "flex-wrap:wrap",
        "var(--p-line, #e7e9ee)",
    ):
        assert needle in mem, needle
    assert "/* MCP_REGISTRY_UI_V1 */" in css
    reg = css[css.index("/* MCP_REGISTRY_UI_V1 */"):]
    for needle in (
        ".mcp-add-box",
        ".mcp-add-form",
        ".mcp-add-actions",
        ".mcp-add-save",
        ".mcp-add-status",
        ".mcp-remove-btn",
        "@media (max-width:600px)",
        "prefers-reduced-motion:reduce",
        "flex-wrap:wrap",
        "var(--p-line, #e7e9ee)",
    ):
        assert needle in reg, needle


def test_asset_query_strings_unchanged():
    html = _read("index.html")
    assert "/ui/app.js?v=20261230c" in html
    assert "/ui/i18n.js?v=20261230c" in html


def test_app_js_syntax():
    node = shutil.which("node")
    if not node:
        return
    r = subprocess.run([node, "--check", str(ROOT / "ui" / "app.js")],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
