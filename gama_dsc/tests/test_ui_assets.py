"""Static checks for the polished web UI (assets, CSP boot, streaming invariants)."""
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[2]


def _read(name):
    return (ROOT / "ui" / name).read_text(encoding="utf-8")


def test_index_loads_polish_and_theme_boot_without_inline_script():
    html = _read("index.html")
    assert '/ui/polish.css' in html
    assert '/ui/theme-boot.js' in html
    assert html.index('/ui/clean.css') < html.index('/ui/polish.css')
    # CSP is script-src 'self': no inline <script> body in index.html.
    for m in re.finditer(r"<script\b([^>]*)>(.*?)</script>", html, re.S):
        attrs, body = m.group(1), m.group(2).strip()
        assert "src=" in attrs or body == "", "inline script would be blocked by CSP"
    assert 'class="empty-chip"' in html
    assert "empty-sub" in html


def test_polish_css_has_hidden_guard_and_responsive_fit():
    css = _read("polish.css")
    assert "[hidden]{ display:none !important; }" in css
    assert "@media (max-width:900px)" in css
    assert "@media (max-width:480px)" in css
    assert ".bubble.streaming .msg-line:last-child::after{ content:none" in css
    assert ".composer-box:focus-within" in css
    assert "--p-bg" in css and 'html[data-theme="dark"]' in css


def test_streaming_fixes_present_in_app_js():
    js = _read("app.js")
    for marker in (
        "SSE_DONE_KEEP_POST_V1",
        "MD_INCREMENTAL_V1",
        "FINAL_NO_FADE_V1",
        "_fallbackReplay",
        "_pendingHistoryRefresh",
        "scheduleReason",
    ):
        assert marker in js, marker
    # /chat response must remain the canonical finalizer after SSE done.
    done_block = js[js.index("SSE_DONE_KEEP_POST_V1") - 500: js.index("SSE_DONE_KEEP_POST_V1") + 400]
    assert "stO.streamDone = true" in js or "_stO.streamDone = true" in js
    assert "if (mySeq !== undefined)" in done_block


def test_theme_boot_is_external_self_hosted():
    boot = _read("theme-boot.js")
    assert "gama_theme" in boot
    assert 'data-theme' in boot
    assert "<script" not in boot and "</" not in boot


def test_ui_rev_fingerprint_includes_new_assets():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
    rev = src[src.index("def _ui_rev"): src.index("def _ui_static")]
    assert '"polish.css"' in rev
    assert '"theme-boot.js"' in rev
