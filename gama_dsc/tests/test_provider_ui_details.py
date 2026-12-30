"""Static regression tests for PROVIDER_TEST_UI_V1 (provider details + per-row test)."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "ui" / "app.js"
CSS = ROOT / "ui" / "polish.css"
HTML = ROOT / "ui" / "index.html"


def _read(path):
    return path.read_text(encoding="utf-8")


def _fn_body(app, name):
    m = re.search(r'function %s\([^)]*\)\s*\{(.*?)\n  \}' % re.escape(name), app, re.S)
    assert m, "missing %s" % name
    return m.group(1)


def test_provider_details_and_test_markers_present():
    app = _read(APP)
    assert "PROVIDER_TEST_UI_V1" in app
    body = _fn_body(app, "_provRenderState")
    for marker in ("Base URL", "Model", "API format", "Stored", "Missing", "Tier", "main",
                   "Status", "Active provider", "act.base", "act.model", "act.api",
                   "act.key_set", "act.tier", "p.tier || \"main\""):
        assert marker in body, marker
    assert '"Tier"' in body and '"Status"' in body
    assert '"API format"' in body
    assert "act.api || \"openai\"" in body
    assert 'act.key_set ? "Stored" : "Missing"' in body
    assert 'act.tier || "main"' in body


def test_saved_table_headers_and_row_test_button():
    app = _read(APP)
    body = _fn_body(app, "_provRenderState")
    assert '["Provider", "Base URL", "Model", "API", "Tier", "API key", "Status", ""]' in body
    assert "prov-test-state" in body
    assert "prov-test-btn" in body
    assert "Testing…" in body
    assert "_provTestRow(p, testBtn, stEl)" in body
    # Test button is created before Edit in the action cell.
    assert body.index("prov-test-btn") < body.index('"Edit"')
    # Initial muted dash placeholder for status span.
    assert 'el("span", "prov-test-state", "—")' in body


def test_prov_test_row_posts_to_provider_endpoint_and_handles_result():
    app = _read(APP)
    body = _fn_body(app, "_provTestRow")
    assert "/settings/providers" in body
    assert "action: \"test\"" in body or 'action:"test"' in body
    assert "name: p.name" in body
    assert "base: p.base" in body
    assert "model: p.model" in body
    assert 'api: p.api || ""' in body
    assert 'key: ""' in body
    assert "timeout: 25000" in body
    assert "Date.now() - t0" in body
    assert "j.ok === false" in body
    assert "● OK" in body
    assert "✕ Error" in body
    assert "prov-test-state ok" in body
    assert "prov-test-state err" in body
    assert "_provSetStatus" in body
    assert 'btn.textContent = "Test"' in body
    assert "btn.disabled = false" in body
    assert "HTTP " in body and "ms" in body and "models: " in body
    assert "e.body.err" in body and "e.message" in body


def test_render_and_test_row_use_safe_text_rendering():
    app = _read(APP)
    for fn in ("_provRenderState", "_provTestRow"):
        body = _fn_body(app, fn)
        assert "innerHTML" not in body, fn
        assert "outerHTML" not in body and "insertAdjacentHTML" not in body, fn


def test_test_button_guards_double_click_and_edits_are_es5_style():
    app = _read(APP)
    body = _fn_body(app, "_provRenderState")
    assert "if (testBtn.disabled || _provTestBusy) return;" in body
    assert "_provSetTestButtonsDisabled(true);" in body
    assert "function _provTestRow(p, btn, stEl)" in app
    assert "=>" not in _fn_body(app, "_provTestRow")


def test_provider_test_css_markers():
    css = _read(CSS)
    assert "/* PROVIDER_TEST_UI_V1 */" in css
    for sel in (".prov-test-state{", ".prov-test-state.ok{", ".prov-test-state.err{",
                ".prov-test-btn{", "prefers-reduced-motion:reduce"):
        assert sel in css, sel
    assert ".prov-table th, .prov-table td{" in css


def test_asset_query_versions_unchanged():
    html = _read(HTML)
    assert "/ui/app.js?v=20261230a" in html
    assert "/ui/i18n.js?v=20261230a" in html


def test_app_js_syntax_with_node():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not available")
    res = subprocess.run([node, "--check", str(APP)], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
