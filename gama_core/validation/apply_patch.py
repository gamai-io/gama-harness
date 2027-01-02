# -*- coding: utf-8 -*-
"""APPLY_PATCH_V1 (2026-12-04, from Codex analysis: `seek_sequence` with 4 strictness levels).

Why: our fs_edit requires `old` to be an EXACT substring (identical indentation, no CRLF differences).
The model often returns a block that differs only in trailing whitespace or Unicode quotes, and
the edit fails ("OLD not found") -> empty patch (29% of our failures).

This module finds `old` in `text` at 4 increasingly permissive levels and returns (start, end, level):
  1 exact          - byte-identical (safest)
  2 trim_end       - ignore trailing whitespace per line
  3 trim           - ignore leading and trailing whitespace per line
  4 normalized     - + Unicode normalization (curly quotes, en/em dash, NBSP)

Safety rules:
  - if the block is found MORE than once at the same level -> NOT unique (return None, caller returns error)
  - `level` is returned to the caller so it can ask for confirmation at level>=3
  - never modifies the file itself; only returns the range.

API:
    find_block(text, old) -> dict | None
        {"start": int, "end": int, "level": 1..4, "matched": str}
    apply_edit(text, old, new, require_level=3) -> dict
        {"ok": bool, "text": str, "level": int, "err": str}
"""
import re
import unicodedata

_UNI_MAP = {
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"',
    "\u2013": "-", "\u2014": "-", "\u2212": "-",
    "\u00a0": " ", "\u2009": " ", "\u202f": " ",
    "\u2026": "...",
}


def _normalize_unicode(s):
    s = "".join(_UNI_MAP.get(ch, ch) for ch in s)
    return unicodedata.normalize("NFC", s)


def _norm_lines(s, mode):
    """Return (list_of_lines, key) where key is the line normalized according to the mode."""
    out = []
    for ln in s.splitlines():
        if mode == 2:
            k = ln.rstrip()
        elif mode == 3:
            k = ln.strip()
        else:  # 4
            k = " ".join(_normalize_unicode(ln).split())
        out.append(k)
    return out


def _find_normalized(text, old):
    """Level 4: normalize the entire text (same length per char? no — that's why we map positions)."""
    nt = _normalize_unicode(text)
    no = _normalize_unicode(old)
    if len(nt) == len(text):
        i = nt.find(no)
        if i >= 0:
            return [(i, i + len(no))]
        return []
    # lengths differ (e.g. "…" -> "..."): build an index map from normalized to original
    idx, buf = [], []
    for pos, ch in enumerate(text):
        rep = _UNI_MAP.get(ch, ch)
        for _ in rep:
            buf.append(_)
            idx.append(pos)
    buf.append("\x00")
    nt2 = "".join(buf)
    i = nt2.find(no)
    if i < 0 or i >= len(idx):
        return []
    start = idx[i]
    end_pos = i + len(no) - 1
    end = (idx[end_pos] + 1) if end_pos < len(idx) else len(text)
    return [(start, end)]


def _find_at_level(text, old, level):
    """Return all (start, end) positions where `old` matches at the given level."""
    if level == 4:
        return _find_normalized(text, old)
    if level == 1:
        pos = []
        i = text.find(old)
        while i >= 0:
            pos.append((i, i + len(old)))
            i = text.find(old, i + 1)
        return pos
    # linijski nivoi: poklopi linije, pa izracunaj baztovne pozicije
    src_lines = text.splitlines(keepends=True)
    old_lines = old.splitlines()
    if not old_lines:
        return []
    mode = level
    src_keys = _norm_lines(text, mode)
    old_keys = _norm_lines(old, mode)
    out = []
    n, m = len(src_keys), len(old_keys)
    for i in range(n - m + 1):
        if src_keys[i:i + m] == old_keys:
            start = sum(len(x) for x in src_lines[:i])
            end = sum(len(x) for x in src_lines[:i + m])
            if not old.endswith("\n") and end > start and text[end - 1:end] == "\n":
                end -= 1
            out.append((start, end))
    return out


def find_block(text, old, max_level=4):
    """Search for `old` in `text`; return the first unique match at the strictest possible level."""
    if not old or not text:
        return None
    for level in range(1, max_level + 1):
        pos = _find_at_level(text, old, level)
        if not pos:
            continue
        if len(pos) > 1:
            return {"start": pos[0][0], "end": pos[0][1], "level": level,
                    "matched": text[pos[0][0]:pos[0][1]], "ambiguous": len(pos)}
        s, e = pos[0]
        return {"start": s, "end": e, "level": level, "matched": text[s:e]}
    return None


_PROSE_MARKS = ("OLD:", "NEW:", "FILE:", "```", "Let's", "Let me", "I'll", "Here is",
                "The fix", "The issue", "This change")


def _looks_like_prose(txt):
    """PROSE_LEAK_GUARD_V1: model reasoning leaked into the code (evidence: rewrite.py)."""
    lines = [l.strip() for l in str(txt or "").splitlines() if l.strip()]
    if not lines:
        return False
    hits = sum(1 for ln in lines if any(m in ln for m in _PROSE_MARKS))
    # 2+ markera u novom tekstu = gotovo sigurno reasoning
    return hits >= 2


def _syntax_ok(new_text, path=""):
    """PY_SYNTAX_GUARD_V1: .py file must remain parsable."""
    if not str(path or "").endswith(".py"):
        return True
    try:
        import ast as _ast
        _ast.parse(new_text)
        return True
    except SyntaxError:
        return False
    except Exception:
        return True


def _split_eol(ln):
    if ln.endswith("\r\n"):
        return ln[:-2], "\r\n"
    if ln.endswith("\n"):
        return ln[:-1], "\n"
    if ln.endswith("\r"):
        return ln[:-1], "\r"
    return ln, ""


def apply_edit(text, old, new, require_level=3, path=""):
    """Apply the replacement with recovery. `require_level`: max level we go to without asking."""
    hit = find_block(text, old)
    if not hit:
        return {"ok": False, "text": text, "level": 0,
                "err": "blok nije nadjen ni na jednom nivou (exact/trim_end/trim/normalized)"}
    if hit.get("ambiguous"):
        return {"ok": False, "text": text, "level": hit["level"],
                "err": "blok nije jedinstven (%d poklapanja na nivou %d)" % (hit["ambiguous"], hit["level"])}
    if hit["level"] > require_level:
        return {"ok": False, "text": text, "level": hit["level"],
                "err": "poklapanje zahtijeva nivo %d popustljivosti (limit %d) — trazi tacniji OLD"
                       % (hit["level"], require_level)}
    # INDENT_PRESERVE_V1 (2026-12-06, evidence 9359: `_new_src` has 12 spaces instead of 4
    try:
        _new_str = (new or "")
        _mlines = _new_str.splitlines(keepends=True)
        _bodies = [l.rstrip("\r\n") for l in _mlines]
        _oln = [l for l in (hit["matched"] or "").splitlines() if l.strip()]
        if _bodies and _oln:
            _ind_new = len(_bodies[0]) - len(_bodies[0].lstrip())
            _ind_old = len(_oln[0]) - len(_oln[0].lstrip())
            _delta = _ind_old - _ind_new
            if _delta:
                _fixed = []
                for _ln in _mlines:
                    _body, _eol = _split_eol(_ln)
                    if _body.strip():
                        _cur = len(_body) - len(_body.lstrip())
                        _tgt = max(0, _cur + _delta)
                        _fixed.append(" " * _tgt + _body.lstrip() + _eol)
                    else:
                        _fixed.append(_body + _eol)
                _new_str = "".join(_fixed)
    except Exception:
        pass
    if _looks_like_prose(_new_str):
        return {"ok": False, "text": text, "level": hit["level"],
                "err": "PROSE_LEAK_GUARD_V1: novi tekst izgleda kao reasoning modela (prose), ne kod"}
    if "".join(_new_str.split()) == "".join((hit.get("matched") or "").split()):
        return {"ok": False, "text": text, "level": hit["level"],
                "err": "izmjena nema sadrzajne razlike (isti kod uz razmaci) — "
                       "trazi STVARNU izmjenu ponasanja"}
    new_text = text[:hit["start"]] + _new_str + text[hit["end"]:]
    if not _syntax_ok(new_text, path):
        return {"ok": False, "text": text, "level": hit["level"],
                "err": "PY_SYNTAX_GUARD_V1: novi Python kod nije sintaksno validan"}
    if new_text.strip() == text.strip():
        return {"ok": False, "text": text, "level": hit["level"], "err": "izmjena ne mijenja fajl (no-op)"}
    return {"ok": True, "text": new_text, "level": hit["level"], "err": "",
            "matched": hit["matched"]}


LEVEL_NAMES = {1: "exact", 2: "trim_end", 3: "trim", 4: "normalized"}
