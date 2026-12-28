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


def test_stream_polish_v3_rules_present():
    css = _read("polish.css")
    assert "STREAM_POLISH_V3" in css
    # exactly one streaming cursor source: pseudo cursors disabled, span cursor inline
    assert "html body .bubble.streaming::after{ content:none !important; display:none !important; }" in css
    assert "html body .bubble.streaming .msg-line:last-child::after{ content:none !important; display:none !important; }" in css
    assert ".msg.bot .bubble .streaming-cursor" in css
    # markdown stream must not jump to pre-wrap after .streaming is removed
    assert ".msg.bot .bubble.md" in css and "white-space:normal !important" in css
    assert ".md-tail-plain" in css
    # OpenCode-like collapsed steps summary with right chevron
    assert ".turn-steps > summary::after" in css
    assert ".tool-search-list" in css and ".tool-badge" in css


def test_streaming_v3_js_invariants():
    js = _read("app.js")
    for marker in (
        "STREAM_CURSOR_INLINE_V2",
        "MD_STABLE_TAIL_V2",
        "MD_TABLE_BQ_CUT_V2",
        "LIVE_TURN_KEEP_V1",
        "LIVE_SNAP_NO_DUP_V2",
        "LIVE_SNAP_CARDS_V2",
        "HISTORY_SIG_SKIP_V1",
        "SESSION_REQ_RACE_V2",
        "OPENCODE_STEPS_V2",
        "OPENCODE_STATUS_V2",
        "TOOL_RESULT_DEDUPE_V2",
        "SEARCH_CARD_V2",
        "REASON_DEDUPE_V3",
        "FINAL_SAME_GUARD_V2",
    ):
        assert marker in js, marker
    # legacy fixed plan panel must not be fed from the SSE tool stream anymore
    assert "planStart(d); onTool(d)" not in js
    assert "planEnd(d); onTool(d)" not in js
    # cutToBlock clears markdown class so the next step starts clean
    cut = js[js.index("cutToBlock: function"): js.index("text: function () { return fullText; }")]
    assert 'bubble.classList.remove("md")' in cut
    # live snapshot partial uses the streaming renderer (cursor + incremental markdown)
    snap = js[js.index("function _renderLiveSnapshot"): js.index("function _setLiveBubble")]
    assert "makeLineStream(pb)" in snap
    assert "_stepsSummary(tools" in snap
    # active tool cards owned by app.js only
    assert "__livePanelOwn = false" in js


def test_live_panels_does_not_duplicate_tool_cards():
    lp = _read("live-panels.js")
    assert "APP_TOOLCARD_OWNER_V2" in lp
    assert "window.__livePanelOwn === false" in lp


def test_opencode_v4_collapsed_thinking_steps_and_compact_changes():
    js = _read("app.js")
    for marker in (
        "OPENCODE_THINK_COLLAPSED_V1",
        "OPENCODE_STEPS_COLLAPSED_V1",
        "OPENCODE_NO_EMPTY_CURSOR_V1",
        "OPENCODE_CHANGES_V1",
        "OPENCODE_STEP_LABEL_V4",
    ):
        assert marker in js, marker
    # reasoning block starts collapsed (only the explicit open() API may open it)
    jsn = js.replace("\n", "")
    assert "THINKING_MODE_V1" not in js
    mb = js[js.index("function makeReasoningBlock"): js.index("function openStream")]
    assert "applyOpen(true)" in mb  # open() API stays
    assert "applyOpen(false);" in mb
    assert "block.classList.add(\"streaming\");\n    applyOpen(true);" not in js
    # steps never auto-open during streaming; only user click opens them
    assert "toolsDetails.open = true" not in js
    # no cursor when the streaming bubble is still empty
    ec = js[js.index("function ensureCursor"): js.index("function newLine")]
    assert "if (finished || !fullText)" in ec
    # gama_diff events are collected/deduped and rendered once as a compact summary
    assert "function renderDiff(d)" not in js
    assert "collectTurnDiff(d, sid)" in js
    assert "renderTurnChanges(wrap)" in js
    assert "_TURN_DIFFS_BY_SID" in js
    # live snapshot helpers stay collapsed by default
    snap = js[js.index("function _renderLiveSnapshot"): js.index("function _setLiveBubble")]
    assert "_liveSnap.reasonOpen === true" in snap
    assert "tdet.open = false" in snap
    lp = _read("live-panels.js")
    assert "reasonDetails.open = true" not in lp
    assert "reasonDetails.open = false" in lp
    css = _read("polish.css")
    assert "OPENCODE_STREAM_V4" in css
    assert ".bubble.streaming:empty" in css
    assert ".turn-changes" in css and ".turn-change-row" in css
