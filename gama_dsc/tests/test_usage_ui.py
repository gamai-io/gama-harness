"""Static regression tests for GAMACODE usage modal details UI (USAGE_DETAILS_UI_V1)."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _app():
    return (ROOT / "ui" / "app.js").read_text(encoding="utf-8")


def _polish():
    return (ROOT / "ui" / "polish.css").read_text(encoding="utf-8")


def _usage_block():
    s = _app()
    start = s.index("USAGE_DETAILS_UI_V1")
    end = s.index("function diffModalOpen", start)
    return s[start:end]


def test_usage_ui_markers_present():
    s = _app()
    block = _usage_block()
    for marker in ("USAGE_DETAILS_UI_V1", "_usageSeq", "today_cost_usd", "by_day", "by_sid",
                   "prompt_tokens", "completion_tokens", "cache_hit_tokens",
                   "usage_source", "cost_price_source", "usage_rows", "usage-open-btn",
                   "By model", "By day", "By session", "openUsageModal", "closeUsageModal"):
        assert marker in block, marker
    assert "function openUsageModal()" in s
    assert "openSession(String(sid))" in block


def test_usage_ui_no_innerhtml_and_uses_textcontent():
    block = _usage_block()
    assert "innerHTML" not in block
    assert "textContent" in block
    assert "Error: " in block


def test_usage_css_marker_and_styles():
    css = _polish()
    assert "USAGE_DETAILS_UI_V1" in css
    for sel in (".usage-section", ".usage-table", ".usage-open-btn", ".usage-meta"):
        assert sel in css, sel


def test_asset_queries_unchanged():
    html = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
    assert "/ui/app.js?v=20261230c" in html
    assert "/ui/i18n.js?v=20261230c" in html


def test_usage_ui_syntax_node_check():
    p = subprocess.run(["node", "--check", str(ROOT / "ui" / "app.js")],
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
