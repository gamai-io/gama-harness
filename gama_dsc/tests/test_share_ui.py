"""Static regression checks for the SHARE_UI_V1 session share modal."""
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def _read(name):
    return (ROOT / "ui" / name).read_text(encoding="utf-8")


def _share_block(js):
    start = js.index("/* SHARE_UI_V1")
    end = js.index("function exportSession(", start)
    return js[start:end]


def _escape_block(js):
    start = js.index('var moreEl = $("moreMenu"), compEl = $("composerMenu")')
    end = js.index("if (sendIsStop())", start)
    return js[start:end]


def test_share_ui_js_markers():
    js = _read("app.js")
    for marker in (
        "SHARE_UI_V1",
        "function shareSession(",
        "shareModal",
        "shareClose",
        "shareStatus",
        "shareList",
        "shareModalTitle",
        "share-create-btn",
        "data-ttl",
        "/session/shares?sid=",
        "/session/share/revoke",
        "window.confirm(\"Revoke this share link?\")",
        "copyText",
        "No active share links.",
        "closeShareModal",
        "loadShares",
        "_shareFocus",
        "_shareSeq",
        "trapTab",
    ):
        assert marker in js, marker
    assert '"aria-modal", "true"' in js
    assert '"aria-labelledby", "shareModalTitle"' in js
    assert '"role", "status"' in js
    assert '"aria-live", "polite"' in js
    assert "Share session" in js
    assert "Share link created" in js
    assert "Copied ✓" in js
    assert "Revoked" in js
    assert "expires in " in js
    assert "expired" in js
    assert "toLocaleString()" in js
    assert "window.location.origin" in js
    assert "noopener noreferrer" in js
    block = _share_block(js)
    for ep in ("/session/share", "/session/share/revoke", "/session/shares?sid="):
        assert ep in block, ep
    for ttl in ("3600", "86400", "604800"):
        assert ttl in block, ttl
    assert "innerHTML" not in block


def test_share_escape_handler_checks_share_modal_before_dev_panel():
    js = _read("app.js")
    esc = _escape_block(js)
    needle = 'if ($("shareModal") && !$("shareModal").hidden) { closeShareModal(); ev.preventDefault(); return; }'
    assert needle in esc
    assert esc.index(needle) < esc.index("if (devPanelOpen())")
    assert "SHARE_UI_V1" in esc


def test_share_css_markers_present():
    css = _read("polish.css")
    assert "/* SHARE_UI_V1" in css
    for sel in (".share-box", ".share-row", ".share-url", ".share-exp",
                ".share-actions", ".share-create", ".share-status"):
        assert sel in css, sel
    idx = css.index("/* SHARE_UI_V1")
    tail = css[idx:]
    assert "@media (max-width:600px)" in tail
    assert "prefers-reduced-motion:reduce" in tail


def test_asset_queries_unchanged():
    html = _read("index.html")
    assert "/ui/app.js?v=20261230a" in html
    assert "/ui/i18n.js?v=20261230a" in html


def test_js_syntax():
    node = shutil.which("node")
    if not node:
        return
    r = subprocess.run([node, "--check", str(ROOT / "ui" / "app.js")],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
