"""Static regression checks for the Session Tree / Branches sidebar UI (SESSION_TREE_UI_V1)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _read(name):
    return (ROOT / "ui" / name).read_text(encoding="utf-8")


def test_index_has_branches_toggle_and_container():
    html = _read("index.html")
    assert 'id="sessionTreeToggle"' in html
    assert 'aria-controls="sessionTree"' in html
    assert 'aria-expanded="false"' in html
    assert 'id="sessionTree"' in html
    assert 'id="sessionTree" class="session-tree" role="tree"' in html
    tree_tag = html[html.index('id="sessionTree"'):]
    tree_tag = tree_tag[:tree_tag.index(">")]
    assert " hidden" in tree_tag
    assert 'id="sessionTreeCount"' in html
    # existing query strings asserted by other tests must remain unchanged
    assert "/ui/app.js?v=20261229a" in html
    assert "/ui/i18n.js?v=20261229a" in html


def test_app_js_session_tree_functions_and_endpoint():
    js = _read("app.js")
    for marker in (
        "SESSION_TREE_UI_V1",
        "function loadSessionTree(",
        "function renderSessionTree(",
        '"/session/tree"',
        "SESSION_TREE_STALE_GUARD_V1",
        "SESSION_TREE_CYCLE_GUARD_V1",
        "_SESSION_TREE_MAX_DEPTH",
        "sessionTreeToggle",
        "sessionTree",
        "sessionTreeCount",
    ):
        assert marker in js, marker
    # fetch guard: stale responses dropped by sequence
    load = js[js.index("function loadSessionTree("):js.index("function renderSessionTree(")]
    assert "mySeq !== _sessionTreeSeq" in load
    assert 'fetchJSON("/session/tree"' in load
    assert "method:" not in load  # GET (default fetch method), no method override
    # tree walk: visited set + depth cap + orphan/cycle handling
    render = js[js.index("function renderSessionTree("):js.index("function syncSessionSelect(")]
    assert "visited" in render
    assert "pathSeen" in render
    assert "depth > _SESSION_TREE_MAX_DEPTH" in render
    assert "orphan" in render
    assert "parent_sid" in render and "edges" in render
    # active highlight + aria-current
    assert '" active"' in render
    assert 'setAttribute("aria-current", "true")' in render
    # fork reuses existing helper, stops propagation, refreshes tree
    assert "forkSession(sid)" in render
    assert "stopPropagation()" in render
    assert "loadSessionTree" in render
    assert "Fork session" in render
    assert "openSession(sid)" in render


def test_render_uses_text_content_only_not_innerhtml():
    js = _read("app.js")
    render = js[js.index("function renderSessionTree("):js.index("function syncSessionSelect(")]
    assert "innerHTML" not in render
    assert "insertAdjacentHTML" not in render
    assert "outerHTML" not in render
    assert "el(" in render
    assert "textContent" in render
    assert ".title" in render


def test_fork_reuses_post_session_fork_helper():
    js = _read("app.js")
    fork = js[js.index("function forkSession("):js.index("function shareSession(")]
    assert '"/session/fork"' in fork
    assert 'method: "POST"' in fork
    assert "JSON.stringify" in fork
    # tree refresh hooked after fork success
    assert "loadSessionTree()" in fork
    # fork button in tree calls forkSession(node.sid)
    render = js[js.index("function renderSessionTree("):js.index("function syncSessionSelect(")]
    assert "forkSession(sid)" in render


def test_css_has_session_tree_block():
    css = _read("polish.css")
    assert "/* SESSION_TREE_UI_V1 */" in css
    block = css[css.index("/* SESSION_TREE_UI_V1 */"):]
    for needle in (
        ".session-tree-toggle",
        ".session-tree{",
        ".session-tree-row",
        ".session-tree-row::before",
        ".session-tree-row.active",
        ".session-tree-main",
        ".session-tree-fork",
        ".session-tree-empty",
        "@media (max-width:600px)",
        "prefers-reduced-motion:reduce",
    ):
        assert needle in block, needle
    # existing invariants preserved
    assert "[hidden]{ display:none !important; }" in css
