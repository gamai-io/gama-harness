"""Static regression checks for Settings > Skills UI (SKILLS_UI_V1)."""
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _read(name):
    return (ROOT / "ui" / name).read_text(encoding="utf-8")


def test_skills_tab_and_pane_markup():
    html = _read("index.html")
    assert 'id="mcpTabSkills"' in html
    assert 'role="tab"' in html
    assert 'aria-controls="mcpPaneSkills"' in html
    assert '>Skills</button>' in html
    assert 'id="mcpPaneSkills" class="diff-modal-body" role="tabpanel" aria-labelledby="mcpTabSkills" hidden' in html
    assert 'id="skillsRefresh"' in html
    assert 'id="skillsMeta"' in html and 'aria-live="polite"' in html
    assert 'id="skillsBody"' in html
    # Skills tab sits after Permissions inside the settings tablist
    assert html.index('id="mcpTabPermissions"') < html.index('id="mcpTabSkills"')
    # existing tabs must remain intact
    for kept in ("mcpTabProviders", "mcpTabServers", "mcpTabStatus", "mcpTabPermissions",
                 "mcpPaneProviders", "mcpPaneServers", "mcpPaneStatus", "mcpPanePermissions"):
        assert kept in html, kept
    # asset query versions must not change
    assert "/ui/i18n.js?v=20261230c" in html
    assert "/ui/app.js?v=20261230c" in html
    assert "/ui/polish.css?v=20261230c" in html


def test_skills_js_markers_and_endpoints():
    js = _read("app.js")
    for marker in (
        "SKILLS_UI_V1",
        "function loadSkillsPanel(",
        "function _renderSkillsPanel(",
        "function _skillsView(",
        "function _skillsDelete(",
        "function _skillsNewForm(",
        "/skills/list",
        "/skills/get",
        "/skills/create",
        "/skills/delete",
        "mcpTabSkills",
        "mcpPaneSkills",
        'skills: ["mcpTabSkills", "mcpPaneSkills"]',
        "skillsRefresh",
        "skillsMeta",
        "skillsBody",
        "skillNewName",
        "skillNewDesc",
        "skillNewScope",
        "skillNewBody",
        "skillNewCreate",
        "window.confirm",
        "Delete skill",
        "encodeURIComponent",
        'method: "POST"',
        'scope: sk.source',
    ):
        assert marker in js, marker
    assert 'setMcpTab("skills")' in js
    assert "loadSkillsPanel();" in js
    # tab is wired in setMcpTab and via click listener
    seg = js[js.index("function setMcpTab("):js.index("function openMcpSettings(")]
    assert '"skills"' in seg
    assert "loadSkillsPanel()" in seg
    assert js.count('$("mcpTabSkills").addEventListener("click"') >= 1
    assert js.count('$("skillsRefresh").addEventListener("click"') >= 1


def test_skills_ui_uses_safe_text_rendering_only():
    js = _read("app.js")
    block = js[js.index("/* SKILLS_UI_V1"):js.index("function loadProvidersPanel(")]
    assert "innerHTML" not in block
    assert "insertAdjacentHTML" not in block
    assert "outerHTML" not in block
    assert "document.write" not in block
    assert "eval(" not in block
    assert "new Function" not in block
    assert "textContent" in block
    assert "el(" in block
    # create payload carries the expected fields and JSON content-type
    assert '"Content-Type": "application/json"' in block
    assert "JSON.stringify" in block
    assert "description: desc" in block and "body: body" in block and "scope: scope" in block
    # delete only enabled for user/project by payload guard
    assert 'sk.source !== "user" && sk.source !== "project"' in block
    assert "delBtn.disabled = true" in block


def test_skills_css_block():
    css = _read("polish.css")
    assert "/* SKILLS_UI_V1 */" in css
    block = css[css.index("/* SKILLS_UI_V1 */"):]
    for needle in (
        ".skills-panel",
        ".skills-new",
        ".skills-new-form",
        ".skills-list",
        ".skills-row",
        ".skills-main",
        ".skills-badge",
        ".skills-actions",
        ".skills-status",
        ".skills-detail",
        ".skills-detail-body",
        ".skills-dirs",
        "@media (max-width:600px)",
        "prefers-reduced-motion:reduce",
        "flex-wrap:wrap",
    ):
        assert needle in block, needle
    assert "[hidden]{ display:none !important; }" in css


def test_skills_js_syntax():
    node = shutil.which("node")
    if not node:
        return
    r = subprocess.run([node, "--check", str(ROOT / "ui" / "app.js")],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
