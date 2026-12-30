"""Static regression checks for HTML export UI and keyboard shortcut parity."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _read(name):
    return (ROOT / "ui" / name).read_text(encoding="utf-8")


def _export_block(js):
    start = js.index("function exportSession(")
    end = js.index("function rewindTo(", start)
    return js[start:end]


def _keydown_block(js):
    marker = "var _lastEscTs = 0;"
    start = js.index(marker)
    end = js.index("// AGENTS_VIEW_V1", start)
    return js[start:end]


def test_export_session_html_branch():
    js = _read("app.js")
    block = _export_block(js)
    assert '"html"' in block and '"htm"' in block
    assert "&format=html" in block
    assert "typeof j.html !== \"string\"" in block
    assert "j.ok === false" in block
    assert "text/html" in block
    assert "\".html\"" in block
    assert "HTML export downloaded." in block
    assert "gama-\" + sid.slice(0, 24) + _ext" in block
    # json/md behavior retained
    assert "&format=md" in block
    assert "typeof j.markdown !== \"string\"" in block
    assert "text/markdown" in block
    assert "Markdown export downloaded." in block
    assert "application/json" in block
    assert "innerHTML" not in block


def test_export_html_menu_button_and_handler():
    html = _read("index.html")
    js = _read("app.js")
    assert ('<button type="button" role="menuitem" data-more="export_html">'
            'Export (HTML)</button>') in html
    assert html.index('data-more="export_md"') < html.index('data-more="export_html"')
    assert 'else if (action === "export_html") { exportSession(getSid(), "html"); }' in js
    assert 'data-more="export_md"' in html


def test_export_html_palette_item():
    js = _read("app.js")
    marker = ('{ id: "export_html", label: "Export session (HTML)", key: "", '
              'run: function () { exportSession(getSid(), "html"); } },')
    assert marker in js
    assert js.index('{ id: "export_md"') < js.index('{ id: "export_html"')


def test_shortcut_esc_esc_rewind():
    js = _read("app.js")
    block = _keydown_block(js)
    assert 'if (ev.key !== "Escape") { _lastEscTs = 0; }' in block
    assert "<= 550" in block
    assert "_lastEscTs = _escNow" in block or "_lastEscTs = Date.now()" in block
    assert "try { rewindSession(); } catch (eEsc) {}" in block
    assert "rewindSession()" in block
    # double-Esc logic after stop check and before typing guard
    esc = block[block.index('if (ev.key === "Escape") {'):]
    esc = esc[:esc.index("if (ev.altKey && (ev.key === \"ArrowLeft\"")]
    stop_i = esc.index("if (sendIsStop()) { ev.preventDefault(); stopRun(); return; }")
    rewind_i = esc.index("rewindSession()")
    typing_i = esc.index("if (typing) return;")
    assert stop_i < rewind_i < typing_i


def test_shortcut_shift_tab_permission_cycle():
    js = _read("app.js")
    block = _keydown_block(js)
    assert 'ev.key === "Tab"' in block
    assert "ev.shiftKey && !ev.ctrlKey && !ev.altKey && !ev.metaKey" in block
    assert 'document.querySelector(".modal:not([hidden])")' in block
    assert "ev.preventDefault(); cyclePermissionMode(); return;" in block
    # placed before typing guard inside handler
    assert block.index("cyclePermissionMode()") < block.rindex("if (typing) return;")


def test_shortcut_ctrl_r_refresh_without_conflict():
    js = _read("app.js")
    block = _keydown_block(js)
    assert '(ev.key === "r" || ev.key === "R")' in block
    assert "try { loadSessions(); openSession(getSid()); } catch (eCr) {}" in block
    assert 'showToast("Session refreshed")' in block
    # neither the Ctrl+R handler nor the Alt+P handler hijacks Ctrl+Shift+R
    assert "!ev.shiftKey" in block
    assert block.index('ev.key === "r"') > block.index('ev.preventDefault(); openTranscript(); return;')


def test_shortcut_alt_p_toggle_mode():
    js = _read("app.js")
    block = _keydown_block(js)
    assert '(ev.key === "p" || ev.key === "P")' in block
    assert 'toggleMode(); showToast("Mode: " + loadMode()); return;' in block
    assert block.index('ev.key === "p"') < block.rindex("if (typing) return;")


def test_help_modal_rows_and_keybind_rows():
    html = _read("index.html")
    js = _read("app.js")
    for row in (
        "<tr><td><kbd>Esc</kbd> <kbd>Esc</kbd></td><td>Rewind session menu</td></tr>",
        "<tr><td><kbd>Shift+Tab</kbd></td><td>Cycle permission mode</td></tr>",
        "<tr><td><kbd>Ctrl+R</kbd></td><td>Refresh session</td></tr>",
        "<tr><td><kbd>Alt+P</kbd></td><td>Toggle plan/build mode</td></tr>",
    ):
        assert row in html, row
    kb = js[js.index("function renderKeybindTable()"):]
    kb = kb[:kb.index('document.addEventListener("keydown"')]
    for row in (
        '["Esc Esc", "Rewind session menu"]',
        '["Shift+Tab", "Cycle permission mode"]',
        '["Ctrl+R", "Refresh session"]',
        '["Alt+P", "Toggle plan/build mode"]',
    ):
        assert row in kb, row


def test_asset_query_versions_unchanged():
    html = _read("index.html")
    assert '/ui/app.js?v=20261230c' in html
    assert '/ui/i18n.js?v=20261230c' in html
    js = _read("app.js")
    assert "innerHTML" not in js
