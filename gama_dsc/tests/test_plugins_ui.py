"""Static regression checks for Settings > Plugins (PLUGINS_UI_V1)."""
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _read(name):
    return (ROOT / "ui" / name).read_text(encoding="utf-8")


def test_plugins_tab_and_pane_markup():
    html = _read("index.html")
    assert 'id="mcpTabPlugins"' in html
    assert 'role="tab"' in html
    assert 'aria-controls="mcpPanePlugins"' in html
    assert '>Plugins</button>' in html
    assert 'id="mcpPanePlugins" class="diff-modal-body" role="tabpanel" aria-labelledby="mcpTabPlugins" hidden' in html
    assert 'id="pluginsRefresh"' in html
    assert 'id="pluginsReload"' in html
    assert '>Refresh</button>' in html
    assert '>Reload plugins</button>' in html
    assert 'id="pluginsMeta"' in html and 'aria-live="polite"' in html and 'role="status"' in html
    assert 'id="pluginsBody"' in html
    # Plugins tab sits after Automation inside the settings tablist
    assert html.index('id="mcpTabSchedules"') < html.index('id="mcpTabPlugins"')
    assert html.index('id="mcpPaneSchedules"') < html.index('id="mcpPanePlugins"')
    # existing tabs intact
    for kept in ("mcpTabProviders", "mcpTabServers", "mcpTabStatus", "mcpTabPermissions",
                 "mcpTabSkills", "mcpTabMemory", "mcpTabSchedules", "mcpPaneProviders",
                 "mcpPaneServers", "mcpPaneStatus", "mcpPanePermissions", "mcpPaneSkills",
                 "mcpPaneMemory", "mcpPaneSchedules"):
        assert kept in html, kept
    # asset query versions unchanged
    assert "/ui/i18n.js?v=20261230a" in html
    assert "/ui/app.js?v=20261230a" in html


def _plugins_block(js):
    return js[js.index("/* PLUGINS_UI_V1"):js.index("function loadProvidersPanel(")]


def test_plugins_js_markers_and_endpoints():
    js = _read("app.js")
    block = _plugins_block(js)
    for marker in (
        "PLUGINS_UI_V1",
        "function loadPluginsPanel(",
        "function _pluginsPost(",
        "function _pluginsErrText(",
        "function _pluginsRow(",
        "function _pluginsShowInfo(",
        "function _pluginsReload(",
        "function _pluginsEnsure(",
        "function _pluginsSetStatus(",
        "_pluginsSeq",
        "_mcpCards(",
        "_mcpErrText(",
        "fetchJSON(",
        '"/plugins"',
        '"pluginsBody"',
        '"pluginsMeta"',
        '"pluginsStatus"',
        '"pluginsRefresh"',
        '"pluginsReload"',
        'action:"list"',
        'action:"reload"',
        'action:"enable"',
        'action:"disable"',
        'action:"info"',
        "timeout: 12000",
        "plugin-row",
        "plugin-badge",
        "plugin-toggle-btn",
        "plugin-info-btn",
        "plugin-detail",
        "No plugins installed.",
        "Reloaded plugins",
        "Enabled: ",
        "Disabled: ",
        "no tools",
        "effects: ",
        "Enable",
        "Disable",
        "Info",
        "skipped",
        "side_effects",
        "JSON.stringify(",
        "20000",
        "token()",
        "noToken",
        "fmtTime(",
        "showToast(",
        '"Content-Type": "application/json"',
        'method: "POST"',
        "e.body && e.body.err",
    ):
        assert marker in block, marker


def test_plugins_js_safe_rendering():
    js = _read("app.js")
    block = _plugins_block(js)
    for bad in ("innerHTML", "insertAdjacentHTML", "outerHTML", "document.write", "eval(", "new Function"):
        assert bad not in block, bad
    assert "el(" in block and "textContent" in block


def test_plugins_tab_wired_in_set_mcp_tab_and_listeners():
    js = _read("app.js")
    seg = js[js.index("function setMcpTab("):js.index("function openMcpSettings(")]
    assert 'plugins: ["mcpTabPlugins", "mcpPanePlugins"]' in seg
    assert '"plugins"' in seg
    assert "loadPluginsPanel()" in seg
    assert js.count('$("mcpTabPlugins").addEventListener("click"') >= 1
    assert js.count('$("pluginsRefresh").addEventListener("click"') >= 1
    assert js.count('$("pluginsReload").addEventListener("click"') >= 1


def test_plugins_css_block():
    css = _read("polish.css")
    assert "/* PLUGINS_UI_V1 */" in css
    block = css[css.index("/* PLUGINS_UI_V1 */"):]
    for needle in (
        ".plugin-row",
        ".plugin-badge",
        ".plugin-badge.on",
        ".plugin-badge.off",
        ".plugin-tools",
        ".plugin-effects",
        ".plugin-dir",
        ".plugin-actions",
        ".plugin-toggle-btn",
        ".plugin-info-btn",
        ".plugin-detail",
        "@media (max-width:600px)",
        "prefers-reduced-motion:reduce",
        "flex-wrap:wrap",
        "var(--p-line, #e7e9ee)",
    ):
        assert needle in block, needle


def test_asset_query_strings_unchanged():
    html = _read("index.html")
    assert "/ui/app.js?v=20261230a" in html
    assert "/ui/i18n.js?v=20261230a" in html


def test_app_js_syntax():
    node = shutil.which("node")
    if not node:
        return
    r = subprocess.run([node, "--check", str(ROOT / "ui" / "app.js")],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
