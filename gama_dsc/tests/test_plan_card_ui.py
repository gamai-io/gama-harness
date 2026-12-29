"""Static checks for the polished plan approval card (PLAN_CARD_V2 / PLAN_CARD_V1)."""
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _read(name):
    return (ROOT / "ui" / name).read_text(encoding="utf-8")


def _plan_fn(js):
    start = js.index("function renderPlanCard(")
    # next top-level helper in app.js after the card
    end = js.index("\n  function renderDiffCard(", start)
    return js[start:end]


def test_plan_card_v2_function_and_markers():
    js = _read("app.js")
    assert "PLAN_CARD_V2" in js
    assert "function renderPlanCard(wrap, planId, planPath)" in js
    fn = _plan_fn(js)
    assert '"plan-card"' in fn
    assert "plan-head" in fn
    assert "plan-title" in fn
    assert "plan-path" in fn
    assert "plan-status" in fn
    assert 'setAttribute("role", "status")' in fn


def test_plan_card_actions_and_endpoints():
    fn = _plan_fn(_read("app.js"))
    assert '"/build"' in fn and "/build" in fn
    assert "/reject" in fn
    assert 'fetchJSON("/plan/" + encodeURIComponent(planId)' in fn
    assert 'encodeURIComponent(planId) + "/build"' in fn
    assert 'encodeURIComponent(planId) + "/reject"' in fn
    assert "JSON.stringify({ sid: getSid() })" in fn
    for method in ("POST",):
        assert method in fn
    assert "timeout: 6000" in fn
    # continuation after approval reuses send() with localized prompt
    assert "send(_uiT(" in fn
    assert 'setTimeout(' in fn and ", 40)" in fn
    # approve/reject API results drive card state classes and statuses
    assert 'classList.add("approved")' in fn
    assert 'classList.add("rejected")' in fn
    assert "Approving…" in fn
    assert "Keeping plan mode…" in fn
    assert "Plan approved ✓ — executing…" in fn
    assert "Stayed in plan mode — refine the request." in fn


def test_plan_card_safe_preview_and_i18n():
    fn = _plan_fn(_read("app.js"))
    assert "details" in fn and '"plan-details"' in fn
    assert '"plan-body"' in fn
    assert "Plan preview unavailable" in fn
    assert "textContent" in fn
    # plan markdown must never be injected as HTML
    assert "innerHTML" not in fn
    assert "insertAdjacentHTML" not in fn
    assert "16000" in fn
    for en, bs in (
        ("Plan ready", "Plan spreman"),
        ("View plan", "Prikaži plan"),
        ("Execute plan", "Izvrši plan"),
        ("Keep planning", "Nastavi planiranje"),
    ):
        assert ('_uiT("%s", "%s")' % (en, bs)) in fn, (en, bs)
    # preview fetch is guarded from duplicate loads
    assert "planLoaded" in fn and "planLoading" in fn


def test_plan_card_css_block_and_responsive():
    css = _read("polish.css")
    assert "PLAN_CARD_V1" in css
    block = css[css.index("/* ===== PLAN_CARD_V1"):]
    for needle in (
        ".plan-card",
        ".plan-head",
        ".plan-title",
        ".plan-path",
        ".plan-status",
        ".plan-details summary",
        ".plan-body",
        ".plan-actions",
        ".plan-btn-primary",
        ".plan-btn-secondary",
        ".plan-card.approved",
        ".plan-card.rejected",
        ".plan-note",
        "@media (max-width:600px)",
        "prefers-reduced-motion:reduce",
        "white-space:pre-wrap",
        "max-height:320px",
        "font-family:var(--p-mono",
    ):
        assert needle in block, needle
    assert "border-radius" in block and "linear-gradient" in block


def test_plan_card_js_syntax():
    node = shutil.which("node")
    if not node:
        return
    r = subprocess.run([node, "--check", str(ROOT / "ui" / "app.js")],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
