"""Static checks for Worktree git status UI (WORKTREE_GIT_UI_V1)."""
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _read(name):
    return (ROOT / "ui" / name).read_text(encoding="utf-8")


def test_worktree_git_block_and_safe_rendering():
    js = _read("app.js")
    assert "WORKTREE_GIT_UI_V1" in js
    start = js.index("/* WORKTREE_GIT_UI_V1")
    end = js.index("if (active) {", start)
    seg = js[start:end]
    for marker in ("wtGit", "wt-git-title", "wt-git-meta", "wt-git-badge", "wt-git-clean",
                   "wt-git-dirty", "wt-git-branch", "wt-git-head", "wt-git-counts",
                   "wt-git-list", "wt-git-row", "wt-git-status", "wt-git-path",
                   "wt-git-from", "wt-git-trunc", "wt-git-err", "gitInfo.changes",
                   "gitInfo.target", "Working tree is clean."):
        assert marker in seg, marker
    for bad in ("innerHTML", "insertAdjacentHTML", "outerHTML", "document.write", "eval("):
        assert bad not in seg, bad
    assert "textContent" in seg or "el(" in seg
    assert "wtBody" in js and "loadWorktreePanel" in js


def test_worktree_git_css_and_asset_version():
    css = _read("polish.css")
    assert "/* WORKTREE_GIT_UI_V1 */" in css
    block = css[css.index("/* WORKTREE_GIT_UI_V1 */"):]
    for needle in (".wt-git", ".wt-git-meta", ".wt-git-badge", ".wt-git-clean",
                   ".wt-git-dirty", ".wt-git-list", ".wt-git-row", ".wt-git-path",
                   "@media (max-width:600px)", "prefers-reduced-motion:reduce"):
        assert needle in block, needle
    html = _read("index.html")
    assert "/ui/app.js?v=20261230b" in html and "/ui/i18n.js?v=20261230b" in html
    node = shutil.which("node")
    if node:
        r = subprocess.run([node, "--check", str(ROOT / "ui" / "app.js")],
                           capture_output=True, text=True, timeout=30)
        assert r.returncode == 0, r.stderr
