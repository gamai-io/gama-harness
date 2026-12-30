"""Static regression checks for Settings > Automation (SCHEDULE_UI_V1)."""
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _read(name):
    return (ROOT / "ui" / name).read_text(encoding="utf-8")


def test_schedule_tab_and_pane_markup():
    html = _read("index.html")
    assert 'id="mcpTabSchedules"' in html
    assert 'role="tab"' in html
    assert 'aria-controls="mcpPaneSchedules"' in html
    assert '>Automation</button>' in html
    assert 'id="mcpPaneSchedules" class="diff-modal-body" role="tabpanel" aria-labelledby="mcpTabSchedules" hidden' in html
    assert 'id="schedRefresh"' in html
    assert 'id="schedMeta"' in html and 'aria-live="polite"' in html and 'role="status"' in html
    assert 'id="schedBody"' in html
    # Automation tab sits after Memory inside the settings tablist
    assert html.index('id="mcpTabMemory"') < html.index('id="mcpTabSchedules"')
    assert html.index('id="mcpPaneMemory"') < html.index('id="mcpPaneSchedules"')
    # existing tabs intact
    for kept in ("mcpTabProviders", "mcpTabServers", "mcpTabStatus", "mcpTabPermissions",
                 "mcpTabSkills", "mcpTabMemory", "mcpPaneProviders", "mcpPaneServers",
                 "mcpPaneStatus", "mcpPanePermissions", "mcpPaneSkills", "mcpPaneMemory"):
        assert kept in html, kept
    # asset query versions unchanged
    assert "/ui/i18n.js?v=20261230b" in html
    assert "/ui/app.js?v=20261230b" in html


def _sched_block(js):
    return js[js.index("/* SCHEDULE_UI_V1"):js.index("function loadProvidersPanel(")]


def test_schedule_js_markers_and_endpoints():
    js = _read("app.js")
    block = _sched_block(js)
    for marker in (
        "SCHEDULE_UI_V1",
        "function loadSchedulesPanel(",
        "function _schedNewForm(",
        "function _schedRow(",
        "function _schedCreate(",
        "function _schedDo(",
        "function _schedPost(",
        "function _schedErrText(",
        "_schedSeq",
        "_mcpCards(",
        "_mcpErrText(",
        '"/schedule"',
        'action:"add"',
        'action:"pause"',
        'action:"resume"',
        'action:"run_now"',
        'action:"remove"',
        'window.confirm("Remove scheduled job ',
        "No scheduled jobs.",
        "New scheduled job",
        "Create job",
        "schedRefresh",
        "schedMeta",
        "schedBody",
        "schedStatus",
        "schedList",
        "schedNewName",
        "schedNewText",
        "schedNewEvery",
        "schedNewCron",
        "schedNewAt",
        "schedNewCreate",
        "sched-row",
        "sched-badge",
        "Pause",
        "Resume",
        "Run now",
        "Remove",
        "overdue",
        "next in ",
        "toLocaleString()",
        "every: ",
        "cron: ",
        "at ",
        "event: ",
        "run_count",
        "last_ok",
        "last_out",
        "fmtTime(",
        "showToast(",
        "token()",
        "noToken",
        '"Content-Type": "application/json"',
        "JSON.stringify",
        "method: \"POST\"",
        "e.body && e.body.err",
    ):
        assert marker in block, marker


def test_schedule_js_safe_rendering():
    js = _read("app.js")
    block = _sched_block(js)
    for bad in ("innerHTML", "insertAdjacentHTML", "outerHTML", "document.write", "eval(", "new Function"):
        assert bad not in block, bad
    assert "el(" in block and "textContent" in block
    assert ".value" in block


def test_schedule_tab_wired_in_set_mcp_tab_and_listeners():
    js = _read("app.js")
    seg = js[js.index("function setMcpTab("):js.index("function openMcpSettings(")]
    assert 'schedules: ["mcpTabSchedules", "mcpPaneSchedules"]' in seg
    assert '"schedules"' in seg
    assert 'loadSchedulesPanel()' in seg
    assert js.count('$("mcpTabSchedules").addEventListener("click"') >= 1
    assert js.count('$("schedRefresh").addEventListener("click"') >= 1


def test_schedule_css_block():
    css = _read("polish.css")
    assert "/* SCHEDULE_UI_V1 */" in css
    block = css[css.index("/* SCHEDULE_UI_V1 */"):]
    for needle in (
        ".sched-row",
        ".sched-badge",
        ".sched-badge.active",
        ".sched-badge.running",
        ".sched-badge.paused",
        ".sched-new",
        ".sched-new-form",
        ".sched-new-form textarea",
        ".sched-actions",
        ".sched-btn",
        "@media (max-width:600px)",
        "prefers-reduced-motion:reduce",
        "flex-wrap:wrap",
        "var(--p-line, #e7e9ee)",
    ):
        assert needle in block, needle


def test_asset_query_strings_unchanged():
    html = _read("index.html")
    assert "/ui/app.js?v=20261230b" in html
    assert "/ui/i18n.js?v=20261230b" in html


def test_app_js_syntax():
    node = shutil.which("node")
    if not node:
        return
    r = subprocess.run([node, "--check", str(ROOT / "ui" / "app.js")],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
