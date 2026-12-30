"""Static checks for the refined model picker polish (provider identity, current card, badges, pill)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _read(name):
    return (ROOT / "ui" / name).read_text(encoding="utf-8")


def test_index_has_pill_dot_search_wrap_and_hint():
    html = _read("index.html")
    assert 'id="modelPillDot"' in html
    assert 'class="model-menu-search"' in html
    assert 'class="model-menu-hint"' in html
    assert '/ui/polish.css?v=20261230c' in html
    assert '/ui/app.js?v=20261230c' in html


def test_provider_metadata_and_polish_markers():
    js = _read("app.js")
    for marker in (
        "MODEL_PICKER_POLISH_V2",
        "MODEL_PROVIDER_META",
        "MODEL_PROVIDER_PALETTE",
        "function modelProviderSlug(",
        "function modelProviderMeta(",
        "model-menu-current",
        "model-menu-avatar",
        "model-menu-current-badges",
        "model-badge",
        "model-menu-dot",
        "model-menu-prov-badge",
        "model-menu-head-label",
    ):
        assert marker in js, marker
    # provider normalization covers the main presets + custom fallback
    for prov in ("deepseek", "openai", "anthropic", "google", "openrouter", "ollama", "configured"):
        assert re.search(r'\b%s\s*:\s*\{\s*label:' % prov, js), prov
    # pill updates provider identity and colored dot
    sync = js[js.index("function syncModelPillLabel("):js.index("function modelMenuOpen(")]
    assert 'pill.setAttribute("data-provider", _pmeta.slug)' in sync
    assert 'pill.style.setProperty("--prov-color", _pmeta.color)' in sync
    assert '_pd.style.background = _pmeta.color' in sync
    assert 'pv.textContent = _provNice' in sync
    # rows carry provider slug/color and health badge
    row = js[js.index("function modelRow("):js.index("function modelHead(")]
    assert 'row.setAttribute("data-provider", pmeta.slug)' in row
    assert 'row.style.setProperty("--prov-color", pmeta.color)' in row
    assert 'model-menu-dot' in row
    assert 'e.healthy === "down"' in row
    # groups render a colored provider badge and pretty provider label
    grp = js[js.index("function modelGroup("):js.index("function modelVisibleRows(")]
    assert 'model-menu-prov-badge' in grp
    assert 'pmeta.label + " (" + entries.length + ")"' in grp
    # current model card is rendered before effort/rows
    rend = js[js.index("function renderModelMenuList("):js.index("function openModelMenu(")]
    assert 'ccard.className' not in rend
    assert 'el("div", "model-menu-current")' in rend
    assert 'model-menu-current-name' in rend and 'model-menu-current-sub' in rend
    assert rend.index("model-menu-current") < rend.index("Reasoning effort")


def test_polish_v2_css_present():
    css = _read("polish.css")
    assert "MODEL_PICKER_POLISH_V2" in css
    tail = css[css.index("/* ===== MODEL_PICKER_POLISH_V2"):]
    for needle in (
        '.model-menu[role="dialog"]',
        ".model-menu-search",
        ".model-menu-current",
        ".model-menu-avatar",
        ".model-menu-prov-badge",
        ".model-menu-dot",
        ".model-menu-current-badges",
        ".model-badge",
        ".model-menu-hint",
        ".model-pill-dot",
        "--prov-color",
        "@media (max-width:900px)",
        "@media (max-width:480px)",
        "@media (prefers-reduced-motion:reduce)",
    ):
        assert needle in tail, needle


def test_model_picker_js_syntax():
    import shutil
    import subprocess

    node = shutil.which("node")
    if not node:
        return
    res = subprocess.run([node, "--check", str(ROOT / "ui" / "app.js")], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
