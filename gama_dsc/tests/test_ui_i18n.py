"""Static i18n regression tests (key parity, data-i18n wiring, persistence)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _i18n():
    return (ROOT / "ui" / "i18n.js").read_text(encoding="utf-8")


def _keys(block):
    return set(re.findall(r'([A-Za-z0-9_]+):\s*"', block))


def test_i18n_key_parity_and_no_duplicate_en_keys():
    s = _i18n()
    en = s[s.index("en: {"):s.index("    },\n    bs: {")]
    bs = s[s.index("bs: {"):s.index("\n    }\n  };")]
    assert _keys(en) == _keys(bs)
    assert en.count("stStale:") == 1 and bs.count("stStale:") == 1


def test_data_i18n_keys_exist_in_both_languages():
    s = _i18n()
    en = _keys(s[s.index("en: {"):s.index("    },\n    bs: {")])
    bs = _keys(s[s.index("bs: {"):s.index("\n    }\n  };")])
    html = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
    used = set(re.findall(r'data-i18n(?:-title|-aria)?="([A-Za-z0-9_]+)"', html))
    assert used, "no data-i18n attributes wired"
    for k in used:
        assert k in en and k in bs, k
    for need in ("closeSidebar", "openSidebar", "installApp", "terminal", "splitView",
                 "keyboardHelp", "themeLight", "themeDark", "resumeChip", "provSave", "provTest"):
        assert need in en and need in bs, need


def test_i18n_apply_supports_data_attrs_and_persists_language():
    s = _i18n()
    assert "querySelectorAll(\"[data-i18n]\")" in s
    assert "querySelectorAll(\"[data-i18n-title]\")" in s
    assert "querySelectorAll(\"[data-i18n-aria]\")" in s
    assert 'localStorage.getItem("gama_ui_lang")' in s
    assert 'localStorage.setItem("gama_ui_lang", lang)' in s
    for inline in ('lang === "bs" ? "▶', 'lang === "bs" ? "Sačuvaj', 'lang === "bs" ? "Testiraj'):
        assert inline not in s, inline
    html = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
    assert "/ui/i18n.js?v=20261230c" in html
    assert "/ui/app.js?v=20261230c" in html
    app = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
    assert 'document.addEventListener("gama:lang"' in app
    assert "themeLight" in app and "themeDark" in app
