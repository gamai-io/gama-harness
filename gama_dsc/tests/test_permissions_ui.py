"""Static regression checks for the Settings > Permissions panel and approval allow buttons."""
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _read(name):
    return (ROOT / "ui" / name).read_text(encoding="utf-8")


def test_permissions_tab_and_panel_markup():
    html = _read("index.html")
    assert 'id="mcpTabPermissions"' in html
    assert 'id="mcpPanePermissions"' in html
    assert 'aria-controls="mcpPanePermissions"' in html
    assert '<div id="mcpPanePermissions" class="diff-modal-body" role="tabpanel" aria-labelledby="mcpTabPermissions" hidden>' in html
    assert 'id="permRefresh"' in html
    assert 'id="permMeta"' in html and 'aria-live="polite"' in html
    assert 'id="permBody"' in html
    # existing tabs must remain intact
    for kept in ("mcpTabProviders", "mcpTabServers", "mcpTabStatus",
                 "mcpPaneProviders", "mcpPaneServers", "mcpPaneStatus"):
        assert kept in html, kept
    # query strings used by test_ui_i18n must not change
    assert "/ui/i18n.js?v=20261230b" in html
    assert "/ui/app.js?v=20261230b" in html


def test_permissions_js_markers_and_endpoints():
    js = _read("app.js")
    for marker in (
        "loadPermissionsPanel",
        "/permissions?sid=",
        "/permissions/add",
        "/permissions/remove",
        "/permissions/mode",
        "permNewPattern",
        "permNewScope",
        "permPanelMode",
        "permAddBtn",
        "mcpTabPermissions",
        "mcpPanePermissions",
        "permissions: [\"mcpTabPermissions\", \"mcpPanePermissions\"]",
    ):
        assert marker in js, marker
    assert 'loadPermissionsPanel();' in js
    # tab is wired in setMcpTab and click listener
    seg = js[js.index("function setMcpTab("):js.index("function openMcpSettings(")]
    assert '"permissions"' in seg
    assert "loadPermissionsPanel()" in seg
    assert 'setMcpTab("permissions")' in js
    # safe text rendering: no innerHTML in the permissions panel block
    block = js[js.index("function loadPermissionsPanel("):js.index("function loadProvidersPanel(")]
    assert "innerHTML" not in block
    assert "insertAdjacentHTML" not in block
    assert "textContent" in block


def test_approval_quick_allow_buttons():
    js = _read("app.js")
    fn = js[js.index("function renderApproval("):js.index("function recordFeedback(")]
    assert "permission_pattern" in fn
    assert '_uiT("Allow for session", "Dozvoli za sesiju")' in fn
    assert '_uiT("Always allow", "Uvijek dozvoli")' in fn
    assert "btn-allow" in fn
    assert "/permissions/add" in fn
    assert 'scope: scope' in fn
    assert "approve" in fn and "decide" in js
    # existing approve/deny behavior preserved
    assert 'decide(a.id, "approve", box)' in fn
    assert 'decide(a.id, "deny", box)' in fn
    assert "approval-status" in fn
    assert "approval error" in fn


def test_permissions_css_block():
    css = _read("polish.css")
    assert "PERMISSIONS_UI_V2" in css
    block = css[css.index("/* ===== PERMISSIONS_UI_V2"):]
    for needle in (
        ".perm-panel",
        ".perm-mode-row",
        ".perm-mode-select",
        ".perm-section",
        ".perm-patterns",
        ".perm-pattern-row",
        ".perm-pattern-code",
        ".perm-add-row",
        ".perm-status",
        ".approval",
        ".approval .btn-allow",
        "@media (max-width:600px)",
        "prefers-reduced-motion:reduce",
        "flex-wrap:wrap",
    ):
        assert needle in block, needle
    assert "var(--p-line, #e7e9ee)" in block


def test_permissions_js_syntax():
    node = shutil.which("node")
    if not node:
        return
    r = subprocess.run([node, "--check", str(ROOT / "ui" / "app.js")],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
