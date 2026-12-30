"""Static regression checks for SCHED_EDIT_UI_V1 and PERM_RULE_SCOPE_UI_V1."""
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _read(name):
    return (ROOT / "ui" / name).read_text(encoding="utf-8")


def _sched_block(js):
    return js[js.index("/* SCHEDULE_UI_V1"):js.index("function loadProvidersPanel(")]


def _perm_rules_block(js):
    return js[js.index("/* PERM_RULES_UI_V1"):js.index("function loadProvidersPanel(")]


def test_sched_edit_markers():
    js = _read("app.js")
    block = _sched_block(js)
    for needle in (
        "SCHED_EDIT_UI_V1",
        "_schedEditing",
        "sched-edit-btn",
        "schedEditCancel",
        "Save changes",
        "Cancel edit",
        'action:"edit"',
        "Updated: ",
        "_schedResetForm",
        "Edit ",
        "Editing ",
        "det.open = true",
        "scrollIntoView",
    ):
        assert needle in block, needle
    # edit button is added before Pause/Resume
    assert block.index("sched-edit-btn") < block.index('mkBtn("Pause"')


def test_sched_edit_safe_rendering_and_syntax():
    js = _read("app.js")
    block = _sched_block(js)
    for bad in ("innerHTML", "insertAdjacentHTML", "outerHTML", "document.write"):
        assert bad not in block, bad
    # _schedResetForm clears editing state and fields
    fn = block[block.index("function _schedResetForm("):block.index("function _schedErrText(") if "function _schedErrText(" in block[block.index("function _schedResetForm("):] else block.index("function _schedPost(")]
    assert '_schedEditing = ""' in fn
    assert "Create job" in fn
    assert ".value = \"\"" in fn


def test_perm_rule_scope_markers():
    js = _read("app.js")
    block = _perm_rules_block(js)
    for needle in (
        "PERM_RULE_SCOPE_UI_V1",
        "r.scope",
        "perm-rule-scope",
        "scope: (r.scope",
        'r.scope === "global"',
        'r.scope === "project"',
        "r.parse_error",
        "rj.removed",
    ):
        assert needle in block, needle
    assert "innerHTML" not in block


def test_asset_query_unchanged():
    html = _read("index.html")
    assert "/ui/app.js?v=20261230a" in html
    assert "/ui/i18n.js?v=20261230a" in html


def test_app_js_syntax():
    node = shutil.which("node")
    if not node:
        return
    r = subprocess.run([node, "--check", str(ROOT / "ui" / "app.js")],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
