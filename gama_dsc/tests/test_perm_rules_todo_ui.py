"""Static regression checks for PERM_RULES_UI_V1 and TODO_EDIT_UI_V1."""
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _read(name):
    return (ROOT / "ui" / name).read_text(encoding="utf-8")


def test_perm_rules_ui_markers_endpoints_and_safe_rendering():
    js = _read("app.js")
    assert "PERM_RULES_UI_V1" in js
    block = js[js.index("/* PERM_RULES_UI_V1"):js.index("/* SKILLS_UI_V1")]
    for marker in (
        "permRuleAction",
        "permRuleResource",
        "permRuleEffect",
        "permRuleScope",
        "permRuleAddBtn",
        "permRuleStatus",
        "permRulesList",
        "perm-rules-editor",
        "/permissions/rules",
        '"list"',
        '"add"',
        '"remove"',
        "perm_action",
        "Admin token required",
        "No permission rules yet.",
        "window.confirm(\"Remove rule \"",
    ):
        assert marker in block, marker
    # form placeholders / defaults / labels
    assert '"webfetch"' in block and '"websearch"' in block and '"*"' in block
    assert '"* or pattern e.g. git *"' in block
    assert "parse_error" in block
    assert "removed" in block
    assert 'eSel.value = "ask"' in block
    assert 'sSel.value = "project"' in block
    assert '? r.scope : "all"' in block and 'r.scope' in block
    assert 'perm-rule-scope' in block
    assert '"allow"' in block and '"deny"' in block
    # safe rendering: no HTML injection in the new block
    assert "innerHTML" not in block
    assert "insertAdjacentHTML" not in block
    assert "outerHTML" not in block
    assert "document.write" not in block
    assert "textContent" in block
    # existing permissions panel and policy rules table preserved
    assert "function _renderPermissionsPanel(d, body)" in js
    assert "Policy rules" in js
    assert "permNewPattern" in js and "permNewScope" in js and "permAddBtn" in js


def test_todo_edit_ui_markers_endpoints_and_safe_rendering():
    js = _read("app.js")
    assert "TODO_EDIT_UI_V1" in js
    block = js[js.index("/* TODO_EDIT_UI_V1"):js.index("function addFilesToContext(")]
    for marker in (
        "_todoItems",
        "_todoSaving",
        "_todoSeq",
        "_todoPost",
        "todoNewInput",
        "todoAddBtn",
        "todoClearBtn",
        "todoStatus",
        "todo-check",
        "todo-del",
        "todo-add-row",
        "Toggle todo: ",
        "Remove todo: ",
        "Add todo…",
        "New todo",
        '"Saving…"',
        "/todos",
        "getSid()",
        "renderTodo(null)",
        "renderTodo({ items: merged })",
        'role", "status"',
        'aria-live", "polite"',
    ):
        assert marker in block, marker
    assert "/todos?" not in block  # POST /todos only; GET loadTodos lives elsewhere
    # 200 item cap
    assert "200" in block
    # safe rendering: checkbox/buttons via el(), no HTML injection
    assert "innerHTML" not in block
    assert "insertAdjacentHTML" not in block
    assert "outerHTML" not in block
    assert "textContent" in block
    # existing read-only todos loader still present
    assert "function loadTodos()" in js
    assert 'fetchJSON("/todos?sid="' in js


def test_asset_queries_unchanged():
    html = _read("index.html")
    assert html.count("/ui/app.js?v=20261229a") == 1
    assert html.count("/ui/i18n.js?v=20261229a") == 1


def test_polish_css_markers():
    css = _read("polish.css")
    assert "PERM_RULES_UI_V1" in css
    assert "TODO_EDIT_UI_V1" in css
    for needle in (
        ".perm-rules-editor",
        ".perm-rule-row",
        ".perm-rule-files",
        ".perm-rule-file",
        ".perm-rule-effect",
        ".perm-rule-effect.allow",
        ".perm-rule-effect.ask",
        ".perm-rule-effect.deny",
        ".perm-rule-remove",
        ".perm-rules-form",
        ".todo-check",
        ".todo-del",
        ".todo-add-row",
        ".todo-add-input",
        ".todo-add-btn",
        ".todo-clear-btn",
        ".todo-status",
    ):
        assert needle in css, needle
    # existing permissions block intact
    assert "PERMISSIONS_UI_V2" in css


def test_js_syntax():
    node = shutil.which("node")
    if not node:
        return
    r = subprocess.run([node, "--check", str(ROOT / "ui" / "app.js")],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
