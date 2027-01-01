"""HTML readability helpers extracted from gama_harness (WEB_READABILITY_V1)."""
from __future__ import annotations
import os
import re


def html_to_text(html):
    """WEB_READABILITY_V1: linear HTMLParser extraction, strip chrome/scripts, prefer article/main, unescape."""
    from html.parser import HTMLParser
    _src = str(html or "")
    try:
        _maxc = int(os.environ.get("GAMA_WEB_HTML_MAX_CHARS", "400000") or 400000)
    except Exception:
        _maxc = 400000
    if len(_src) > _maxc:
        _src = _src[:_maxc]

    class _P(HTMLParser):
        _IGNORE = {"script", "style", "noscript", "svg", "head", "template", "iframe"}
        _CHROME = {"nav", "header", "footer", "aside", "form", "menu"}
        _BLOCK = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr",
                  "section", "article", "blockquote", "pre", "main"}

        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.title = []
            self.in_title = 0
            self.ignore = {}
            self._ignore_depth = 0
            self.chrome = {}
            self._chrome_depth = 0
            self._pref_flags = []
            self._pref_depth = 0
            self.every, self.clean, self.pref = [], [], []

        def _emit(self, txt):
            if self._ignore_depth > 0 or not txt:
                return
            self.every.append(txt)
            if self._chrome_depth == 0:
                self.clean.append(txt)
                if self._pref_depth > 0:
                    self.pref.append(txt)

        def handle_starttag(self, tag, attrs):
            tag = (tag or "").lower()
            if tag == "title":
                self.in_title += 1
            if tag in self._IGNORE:
                self.ignore[tag] = self.ignore.get(tag, 0) + 1
                self._ignore_depth += 1
            if tag in self._CHROME:
                self.chrome[tag] = self.chrome.get(tag, 0) + 1
                self._chrome_depth += 1
            _is_pref = (tag in ("article", "main")) or (
                tag in ("div", "section") and any(
                    str(k or "").lower() == "role" and str(v or "").strip().lower() == "main"
                    for k, v in (attrs or [])))
            self._pref_flags.append(_is_pref)
            if _is_pref:
                self._pref_depth += 1
            if tag == "br":
                self._emit("\n")
            elif tag == "li":
                self._emit("\n- ")

        def handle_endtag(self, tag):
            tag = (tag or "").lower()
            if tag == "title" and self.in_title > 0:
                self.in_title -= 1
            if tag in self._IGNORE and self.ignore.get(tag, 0) > 0:
                self.ignore[tag] -= 1
                self._ignore_depth -= 1
            if tag in self._CHROME and self.chrome.get(tag, 0) > 0:
                self.chrome[tag] -= 1
                self._chrome_depth -= 1
            if tag in self._BLOCK:
                self._emit("\n")
            if self._pref_flags:
                _f = self._pref_flags.pop()
                if _f and self._pref_depth > 0:
                    self._pref_depth -= 1

        def handle_data(self, data):
            if self.in_title > 0:
                self.title.append(str(data))
                return
            if self._ignore_depth > 0:
                return
            self._emit(str(data))

    _p = _P()
    try:
        _p.feed(_src)
        _p.close()
    except Exception:
        pass

    def _norm(parts):
        _t = "".join(parts)
        _t = re.sub(r"[ \t\r\f\v]+", " ", _t)
        _t = re.sub(r" *\n *", "\n", _t)
        _t = re.sub(r"\n{2,}", "\n", _t)
        return _t.strip()

    _title = re.sub(r"\s+", " ", "".join(_p.title)).strip()
    _txt = ""
    _pref_txt = _norm(_p.pref)
    if len(_pref_txt) >= 200:
        _txt = _pref_txt
    if not _txt:
        _txt = _norm(_p.clean)
    if len(_txt) < 40:
        _all_txt = _norm(_p.every)
        if len(_all_txt) > len(_txt):
            _txt = _all_txt
    if _title and _title.lower() not in _txt.lower()[:160]:
        _txt = (_title + "\n" + _txt).strip()
    return _txt
