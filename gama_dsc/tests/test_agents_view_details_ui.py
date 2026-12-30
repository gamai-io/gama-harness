"""Static regression tests for AGENTS_VIEW_DETAILS_V1 (Agents View modal details + Stop)."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def _row_block():
    js = _read("ui/app.js")
    start = js.index("/* AGENTS_VIEW_DETAILS_V1")
    end = js.index('body.appendChild(b);', start)
    return js[start:end + len('body.appendChild(b);')]


def test_app_js_has_details_markers():
    js = _read("ui/app.js")
    for marker in (
        "AGENTS_VIEW_DETAILS_V1",
        "av-live-badge",
        "av-stop-btn",
        'fetchJSON("/stop"',
        "Stop session ",
        "a.live",
        "a.path",
        'setAttribute("title"',
        "ev.stopPropagation",
        "ev.preventDefault",
        "loadAgentsView",
        "window.confirm",
        "No active turn",
        "Stop failed: ",
        "_avSeq",
    ):
        assert marker in js, marker
    assert "a.last_ms" in js


def test_session_row_uses_text_only_no_innerhtml():
    blk = _row_block()
    assert "AGENTS_VIEW_DETAILS_V1" in blk
    assert "innerHTML" not in blk
    assert 'data-stop-sid' in blk
    assert "JSON.stringify({ sid: sidStr })" in blk
    assert 'headers: { "Content-Type": "application/json" }' in blk
    assert "timeout: 8000" in blk
    assert "window.confirm(\"Stop session \" + sidStr + \"?\")" in blk


def test_live_badge_and_stop_only_for_working_or_blocked():
    blk = _row_block()
    assert 'if (a.live === true) titleRow.appendChild(_avEl("span", "av-live-badge", "live"))' in blk
    assert 'if (kind === "working" || kind === "blocked")' in blk


def test_load_agents_view_sequence_guard():
    js = _read("ui/app.js")
    blk = js[js.index("function loadAgentsView()"):js.index("function openAgentsModal()")]
    assert "var _seq = ++_avSeq;" in blk
    assert blk.count("if (_seq !== _avSeq || !agentsModalOpen()) return;") >= 2
    assert "_avStopping" in js and "data-stop-sid" in js
    # existing focus-keep + poll preserved
    assert "AGENTS_FOCUS_KEEP_V1" in blk
    assert '_avPoll = setInterval(function () { if (agentsModalOpen() && !document.hidden) loadAgentsView(); }, 5000);' in js


def test_polish_css_has_details_block():
    css = _read("ui/polish.css")
    assert "/* AGENTS_VIEW_DETAILS_V1" in css
    for sel in (".av-live-badge", ".av-stop-btn", ".av-path"):
        assert sel in css, sel
    blk = css[css.index("/* AGENTS_VIEW_DETAILS_V1"):]
    assert "@media (max-width:600px)" in blk
    assert "@media (prefers-reduced-motion:reduce)" in blk


def test_ui_asset_queries_unchanged():
    html = _read("ui/index.html")
    assert "/ui/app.js?v=20261230a" in html
    assert "/ui/i18n.js?v=20261230a" in html


def test_node_check_app_js():
    r = subprocess.run(["node", "--check", str(ROOT / "ui" / "app.js")],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
