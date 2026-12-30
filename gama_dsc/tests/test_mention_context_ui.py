"""Static checks for MENTION_CONTEXT_UI_V1 (@git / @folder:<path> picker rows)."""
from pathlib import Path
import shutil
import subprocess


ROOT = Path(__file__).resolve().parents[2]


def _read(name):
    return (ROOT / "ui" / name).read_text(encoding="utf-8")


def _mention_block():
    js = _read("app.js")
    start = js.index("function hideMenu()")
    end = js.index("function initComposer()", start)
    return js[start:end]


def test_quick_context_helpers_and_tokens_present():
    js = _read("app.js")
    assert "MENTION_CONTEXT_UI_V1" in js
    assert "function mentionQuickItems(q)" in js
    block = _mention_block()
    for needle in (
        "mentionQuickItems",
        "@git",
        "@folder:",
        "@folder:.",
        'git status + diff --stat',
        'Folder listing context',
        'Workspace folder listing',
        "it.ctx",
        "it.insert",
        "_mentionQuery",
    ):
        assert needle in block, needle
    # mention regex accepts ':' for @folder:<path>
    assert r"/(^|[\s(])@([\w./:-]*)$/" in js
    # query tracked on update and reset on hide
    assert '_mentionQuery = m[2];' in block
    assert '_mentionQuery = "";' in js[js.index("function hideMenu()"):js.index("function mentionName", js.index("function hideMenu()"))]


def test_render_and_pick_handle_ctx_rows_safely():
    block = _mention_block()
    # quick items prepended for file kind, empty state only when all is empty
    assert "MENTION_DEDUPE_V1" in block
    assert "mentionQuickItems(_mentionQuery).concat(items || [])" in block
    assert "var all = items || [];" in block
    assert "_menuItems = all;" in block
    assert "if (!all.length)" in block
    # ctx row uses icon/label/desc spans via el()
    assert 'row.appendChild(el("span", "mp-icon", "@"));' in block
    assert 'row.appendChild(el("span", "mp-name", it.label));' in block
    assert 'row.appendChild(el("span", "mp-path", it.desc || ""));' in block
    # ctx pick inserts token and does not add to file context
    pick = block[block.index("function pickMention(it)"):block.index("var _mentionTimer")]
    assert "if (it && it.ctx && it.insert)" in pick
    ctx_pick = pick[:pick.index("var ins = ")]
    assert "addFilesToContext" not in ctx_pick
    assert "hideMenu();" in ctx_pick and "inp.focus();" in ctx_pick and "autoGrow();" in ctx_pick
    # no innerHTML in mention renderer
    assert "innerHTML" not in block


def test_quick_items_rendered_on_search_failure_paths():
    block = _mention_block()
    sf = block[block.index("function searchFiles(q)"):block.index("function updateMentionMenu()")]
    early = sf[:sf.index("if (_mentionTimer)")]
    assert "mentionQuickItems(_mentionQuery).length" in early
    assert 'renderMention([], "file")' in early
    fb = block[block.index("function filesSearchFallback"):block.index("function searchFiles(q)")]
    catch = fb[fb.index("}).catch(function (e)"):]
    assert "mentionQuickItems(_mentionQuery).length" in catch
    assert 'renderMention([], "file")' in catch


def test_index_hint_and_assets_unchanged():
    html = _read("index.html")
    assert "@git" in html
    assert "@folder:&lt;path&gt;" in html
    assert "Use @ to mention files, @git for git status, @folder:&lt;path&gt; for folder context." in html
    assert "/ui/app.js?v=20261230c" in html
    assert "/ui/i18n.js?v=20261230c" in html


def test_node_syntax_check_if_available():
    node = shutil.which("node")
    if not node:
        return
    r = subprocess.run([node, "--check", str(ROOT / "ui" / "app.js")],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
