"""Static regression checks for session import modal and worktree dev-panel UI."""
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def _read(name):
    return (ROOT / "ui" / name).read_text(encoding="utf-8")


def _import_block(js):
    start = js.index("/* SESSION_IMPORT_UI_V1: import")
    end = js.index("function toggleHelp()", start)
    return js[start:end]


def _worktree_block(js):
    start = js.index("/* WORKTREE_UI_V1")
    end = js.index("function humanSize(", start)
    return js[start:end]


def _escape_block(js):
    start = js.index('var moreEl = $("moreMenu"), compEl = $("composerMenu")')
    end = js.index("if (sendIsStop())", start)
    return js[start:end]


def test_index_import_menu_and_worktree_panel_markup():
    html = _read("index.html")
    assert ('<button type="button" role="menuitem" data-more="import">'
            'Import session…</button>') in html
    assert html.index('data-more="export_html"') < html.index('data-more="import"')
    assert 'id="devTabWorktree"' in html
    assert 'aria-controls="devPaneWorktree"' in html
    assert 'id="devPaneWorktree"' in html
    assert 'id="wtRefresh"' in html
    assert 'id="wtMeta"' in html
    assert 'id="wtStatus"' in html
    assert 'id="wtBody"' in html


def test_import_ui_js_markers_and_no_inner_html():
    js = _read("app.js")
    for marker in (
        "SESSION_IMPORT_UI_V1",
        "openImportModal",
        "closeImportModal",
        "/session/import",
        "importFile",
        "importText",
        "importFormat",
        "importSid",
        "importAppend",
        "importSubmit",
        "importStatus",
        "importFilename",
        "importModalTitle",
        "Import session",
        "f.text()",
        "FileReader",
        "1500000",
        "timeout: 30000",
    ):
        assert marker in js, marker
    assert 'showToast("Imported " + (j.count || j.messages || 0) + " messages")' in js
    assert "openSession(_target)" in js
    block = _import_block(js)
    assert "innerHTML" not in block
    assert "el(\"textarea\"" in block
    assert "getSid()" in block
    assert "Content-Type" in block
    assert "session/import" in block
    assert "warnings" in block


def test_import_escape_handler_checks_modal():
    js = _read("app.js")
    esc = _escape_block(js)
    assert 'if (_imEsc && !_imEsc.hidden)' in esc
    assert 'closeImportModal()' in esc
    assert "importModal" in esc
    assert "SESSION_IMPORT_UI_V1" in esc
    assert esc.index("if (_imEsc && !_imEsc.hidden)") < esc.index("if (devPanelOpen())")
    assert '$("importModal")' in js


def test_worktree_ui_js_markers_and_no_inner_html():
    js = _read("app.js")
    for marker in (
        "WORKTREE_UI_V1",
        "devTabWorktree",
        "devPaneWorktree",
        "setDevTab(\"worktree\")",
        "wtRefresh",
        "wtMeta",
        "wtStatus",
        "wtBody",
        "wtCreate",
        "wtRemove",
        "wtRepo",
        "wtName",
        "/session/worktree",
        "loadWorktreePanel",
        "Worktree created: ",
        "Worktree removed",
        "Remove session worktree?\\n",
        "Repo path (optional)",
        "name (optional)",
        "Append to existing session",
    ):
        assert marker in js, marker
    assert 'else if (action === "import") { openImportModal(); }' in js
    assert ('{ id: "import_session", label: "Import session…", key: "", run: openImportModal },') in js
    block = _worktree_block(js)
    assert "innerHTML" not in block
    assert 'action: "status"' in block
    assert 'action: action' in block
    assert "window.confirm" in block


def test_css_markers_present():
    css = _read("polish.css")
    assert "/* SESSION_IMPORT_UI_V1" in css
    assert "/* WORKTREE_UI_V1" in css
    for sel in (".import-text", ".import-status", ".wt-cards", ".wt-btn", ".wt-status"):
        assert sel in css, sel


def test_asset_queries_unchanged():
    html = _read("index.html")
    assert "/ui/app.js?v=20261229a" in html
    assert "/ui/i18n.js?v=20261229a" in html


def test_js_syntax():
    node = shutil.which("node")
    if not node:
        return
    r = subprocess.run([node, "--check", str(ROOT / "ui" / "app.js")],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
