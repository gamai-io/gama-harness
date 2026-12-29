"""Static regression tests for native provider API format in the provider UI."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HTML = ROOT / "ui" / "index.html"
APP = ROOT / "ui" / "app.js"


def _read(path):
    return path.read_text(encoding="utf-8")


def test_prov_api_select_has_all_options():
    html = _read(HTML)
    assert '<label for="provApi">API format</label>' in html
    m = re.search(r'<select id="provApi">(.*?)</select>', html, re.S)
    assert m, "provApi select missing"
    block = m.group(1)
    for value, label in (
        ("openai", "OpenAI-compatible (/chat/completions)"),
        ("anthropic", "Anthropic Messages API"),
        ("gemini", "Google Gemini API"),
    ):
        opt = re.search(r'<option value="%s">(.*?)</option>' % value, block, re.S)
        assert opt, "missing option %s" % value
        assert label in opt.group(1)


def test_app_js_payload_and_preset_edit_handle_api_with_fallback():
    app = _read(APP)
    assert 'api: ($("provApi") && $("provApi").value || "openai")' in app
    assert '"anthropic"' in app and '"gemini"' in app and '"openai"' in app
    # Preset handler and edit handler both normalize api values with openai fallback.
    for fn in ("_provOnPreset", "_provEdit"):
        m = re.search(r'function %s\([^)]*\)\s*\{(.*?)\n  \}' % fn, app, re.S)
        assert m, "missing %s" % fn
        body = m.group(1)
        assert 'provApi' in body, fn
        assert '"anthropic"' in body and '"gemini"' in body and '"openai"' in body, fn


def test_saved_providers_table_shows_api_kind():
    app = _read(APP)
    m = re.search(r'function _provRenderState\([^)]*\)\s*\{(.*?)\n  \}', app, re.S)
    assert m, "missing _provRenderState"
    body = m.group(1)
    assert '"API"' in body and 'p.api || "openai"' in body


def test_no_hardcoded_api_keys_in_provider_ui():
    patterns = [
        r'sk-[A-Za-z0-9_-]{20,}',
        r'AIza[0-9A-Za-z_-]{30,}',
        r'x-api-key[\'"]?\s*[:=]\s*[\'"][A-Za-z0-9_-]{16,}',
    ]
    for path in (HTML, APP):
        text = _read(path)
        for pat in patterns:
            assert not re.search(pat, text), (path.name, pat)


def test_app_js_syntax_with_node():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not available")
    res = subprocess.run([node, "--check", str(APP)], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
