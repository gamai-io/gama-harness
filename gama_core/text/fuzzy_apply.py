"""FUZZY_APPLY_V1 tolerant text replacement (trailing ws / quotes / context window).

Extracted from gama_harness; pure stdlib (os, re).
"""

import os
import re as _re


_FA_CHR_MAP = {"\u00a0": " ", "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'",
               "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u2013": "-", "\u2014": "-",
               "\u2212": "-", "\u2026": "..."}


def _fa_nch(ch):
    return _FA_CHR_MAP.get(ch, ch)


def _fa_norm_str(s, norm_chars=True):
    """FUZZY_APPLY_V1: normalizuj tekst za poredjenje (trailing ws po liniji + quote/dash)."""
    out = []
    for line in str(s if s is not None else "").splitlines(keepends=True):
        body = line.rstrip("\r\n")
        eol = line[len(body):]
        body = body.rstrip(" \t")
        if norm_chars:
            body = "".join(_fa_nch(c) for c in body)
        out.append(body + eol)
    return "".join(out)


def _fa_norm_map(text, norm_chars=True):
    """Return (normalized text, map normalized_index -> original_index)."""
    out, idx, pos = [], [], 0
    for raw in str(text if text is not None else "").splitlines(keepends=True):
        body = raw.rstrip("\r\n")
        eol = raw[len(body):]
        keep = len(body.rstrip(" \t"))
        for i in range(keep):
            c = body[i]
            out.append(_fa_nch(c) if norm_chars else c)
            idx.append(pos + i)
        for i in range(len(eol)):
            out.append(eol[i])
            idx.append(pos + len(body) + i)
        pos += len(raw)
    return "".join(out), idx


def _fa_line_of(text, pos):
    try:
        return str(text).count("\n", 0, max(0, int(pos))) + 1
    except Exception:
        return 1


def _fa_best_candidate(text, old):
    """Najblizi kandidat za gresku: {line, score, snippet}."""
    import difflib as _dl
    tl = str(text if text is not None else "").splitlines()
    ol = [l.strip() for l in _fa_norm_str(old).splitlines() if l.strip()]
    best = {"line": 0, "score": 0.0, "snippet": ""}
    if not ol:
        return best
    base = [l.strip() for l in tl]
    n = len(ol)
    for size in sorted(set([max(1, n - 2), max(1, n - 1), n, n + 1, n + 2])):
        if size > len(base):
            continue
        for i in range(0, len(base) - size + 1):
            r = _dl.SequenceMatcher(None, ol, base[i:i + size]).ratio()
            if r > best["score"]:
                best = {"line": i + 1, "score": round(r, 3),
                        "snippet": "\n".join(tl[i:i + min(size, 4)])[:400]}
    if best["score"] <= 0.0 and base:
        _needle = " ".join(ol)
        for _i, _l in enumerate(base, 1):
            _r = _dl.SequenceMatcher(None, _needle, _l).ratio()
            if _r > best["score"]:
                best = {"line": _i, "score": round(_r, 3), "snippet": tl[_i - 1].strip()[:200]}
    return best


def _fa_pick(starts, text, hint_line, mapper=None):
    if not starts:
        return 0
    if len(starts) == 1 or hint_line is None:
        return starts[0]

    def _d(k):
        try:
            p = mapper(k) if mapper else k
            return abs(_fa_line_of(text, p) - int(hint_line))
        except Exception:
            return 0
    return min(starts, key=_d)


# ---------------------------------------------------------------- extra levels (additive)

def _fa_split_eol(line):
    """Split a line into (body, eol) preserving CRLF/LF/CR."""
    s = str(line or "")
    if s.endswith("\r\n"):
        return s[:-2], "\r\n"
    if s.endswith("\n"):
        return s[:-1], "\n"
    if s.endswith("\r"):
        return s[:-1], "\r"
    return s, ""


def _fa_shift_new(new, delta, eol_ref):
    """Shift indentation of `new` by delta and preserve block trailing newline."""
    nb = str(new if new is not None else "")
    if delta:
        parts = []
        for ln in nb.splitlines(keepends=True):
            body, eol = _fa_split_eol(ln)
            if body.strip():
                cur = len(body) - len(body.lstrip(" \t"))
                tgt = max(0, cur + delta)
                body = " " * tgt + body.lstrip(" \t")
            parts.append(body + eol)
        nb = "".join(parts)
    ref = str(eol_ref or "")
    if ref.endswith("\r\n") and not nb.endswith("\r\n"):
        nb += "\r\n"
    elif ref.endswith("\n") and not nb.endswith(("\n", "\r")):
        nb += "\n"
    return nb


def _fa_unescape(s, allowed=None):
    """Unescape literal \\n, \\t, \\r, escaped quotes (optionally only `allowed` kinds)."""
    s = str(s if s is not None else "")
    out, used = [], set()
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == "\\" and i + 1 < n:
            d = s[i + 1]
            kind, rep = None, None
            if d == "n":
                kind, rep = "n", "\n"
            elif d == "t":
                kind, rep = "t", "\t"
            elif d == "r":
                kind, rep = "r", "\r"
            elif d in ('"', "'"):
                kind, rep = "quote", d
            elif d == "\\":
                kind, rep = "bs", "\\"
            if kind is not None:
                used.add(kind)
                if allowed is None or kind in allowed:
                    out.append(rep)
                    i += 2
                    continue
                out.append(c)
                i += 1
                continue
        out.append(c)
        i += 1
    return "".join(out), used


def _fa_indent_flexible(text, old, new, replace_all=False, hint_line=None):
    """Recover edits where the whole block is indented differently."""
    tl = text.splitlines(keepends=True)
    if not tl:
        return None
    ol = _fa_norm_str(old).splitlines()
    if not ol:
        return None
    old_non = [l for l in ol if l.strip()]
    if not old_non:
        return None
    old_ind = min(len(l) - len(l.lstrip(" \t")) for l in old_non)
    old_ded = [(l[old_ind:] if l.strip() else "") for l in ol]
    n = len(ol)
    if n > len(tl):
        return None
    bodies = []
    for raw in tl:
        b = raw.rstrip("\r\n")
        b = "".join(_fa_nch(c) for c in b).rstrip(" \t")
        bodies.append(b)
    matches = []
    for i in range(0, len(tl) - n + 1):
        bl = bodies[i:i + n]
        non = [x for x in bl if x.strip()]
        if not non:
            continue
        b_ind = min(len(x) - len(x.lstrip(" \t")) for x in non)
        if b_ind == old_ind:
            continue
        ded = [(x[b_ind:] if x.strip() else "") for x in bl]
        if ded == old_ded:
            matches.append((i, b_ind, tl[i + n - 1] if i + n - 1 < len(tl) else ""))
    if not matches:
        return None
    if len(matches) > 1 and not replace_all and hint_line is None:
        offs = []
        pos = 0
        for idx, raw in enumerate(tl):
            if idx in [m[0] for m in matches]:
                offs.append(_fa_line_of(text, pos))
            pos += len(raw)
        return {"ok": False,
                "err": "fuzzy(indent_flexible): old appears %dx (send replace_all=true)" % len(matches),
                "match": "indent_flexible", "score": 0.88, "count": len(matches),
                "lines": offs[:20]}
    if replace_all:
        sel = []
        for m in matches:
            if sel and m[0] < sel[-1][0] + n:
                continue
            sel.append(m)
        tl2 = list(tl)
        for i, b_ind, eol_ref in sorted(sel, key=lambda x: x[0], reverse=True):
            delta = b_ind - old_ind
            nb = _fa_shift_new(new, delta, eol_ref)
            tl2[i:i + n] = nb.splitlines(keepends=True) if nb else []
        return {"ok": True, "text": "".join(tl2), "match": "indent_flexible", "score": 0.88,
                "replaced": len(sel)}
    if hint_line is not None and len(matches) > 1:
        try:
            i, b_ind, eol_ref = min(matches, key=lambda m: abs((m[0] + 1) - int(hint_line)))
        except Exception:
            i, b_ind, eol_ref = matches[0]
    else:
        i, b_ind, eol_ref = matches[0]
    delta = b_ind - old_ind
    nb = _fa_shift_new(new, delta, eol_ref)
    out = "".join(tl[:i]) + nb + "".join(tl[i + n:])
    pos = sum(len(x) for x in tl[:i])
    return {"ok": True, "text": out, "match": "indent_flexible", "score": 0.88,
            "replaced": 1, "line": _fa_line_of(text, pos)}


def _fa_escape_level(text, old, new, replace_all=False, hint_line=None):
    """Recover edits where old/new arrived with literal \\n, \\t or escaped quotes."""
    old_u, used = _fa_unescape(old)
    if not used or old_u == old:
        return None
    new_eff, _ = _fa_unescape(new, allowed=used)
    for nc in (False, True):
        tn, mp = _fa_norm_map(text, nc)
        on = _fa_norm_str(old_u, nc)
        if not on:
            continue
        starts, frm = [], 0
        while True:
            k = tn.find(on, frm)
            if k < 0:
                break
            starts.append(k)
            frm = k + 1
        if not starts:
            continue
        if len(starts) > 1 and not replace_all and hint_line is None:
            return {"ok": False,
                    "err": "fuzzy(escape_normalized): old appears %dx (send replace_all=true)" % len(starts),
                    "match": "escape_normalized", "score": 0.87, "count": len(starts)}
        if replace_all:
            t2 = text
            for k in sorted(starts, reverse=True):
                a = mp[k]
                b = mp[min(k + len(on) - 1, len(mp) - 1)] + 1
                t2 = t2[:a] + new_eff + t2[b:]
            return {"ok": True, "text": t2, "match": "escape_normalized", "score": 0.87,
                    "replaced": len(starts)}
        k = _fa_pick(starts, text, hint_line, lambda kk: mp[kk])
        a = mp[k]
        b = mp[min(k + len(on) - 1, len(mp) - 1)] + 1
        return {"ok": True, "text": text[:a] + new_eff + text[b:],
                "match": "escape_normalized", "score": 0.87,
                "replaced": 1, "line": _fa_line_of(text, a)}
    return None


def _fa_block_anchor(text, old, new, replace_all=False, hint_line=None):
    """First/last line anchors + difflib similarity block replacement."""
    import difflib as _dl
    tl = text.splitlines(keepends=True)
    if not tl:
        return None
    ol_all = _fa_norm_str(old).splitlines()
    ob = [l.strip() for l in ol_all if l.strip()]
    if len(ob) < 2:
        return None
    base = []
    for raw in tl:
        b = raw.rstrip("\r\n")
        b = "".join(_fa_nch(c) for c in b).rstrip(" \t").strip()
        base.append(b)

    def _ratio(a, b):
        return _dl.SequenceMatcher(None, a, b, autojunk=False).ratio()

    first, last = ob[0], ob[-1]
    n = len(ol_all)
    lo, hi = max(2, n - 2), n + 2
    starts = [i for i, b in enumerate(base) if b and _ratio(first, b) >= 0.85]
    ends = [j for j, b in enumerate(base) if b and _ratio(last, b) >= 0.85]
    cand = []
    for i in starts:
        for j in ends:
            if j <= i:
                continue
            size = j - i + 1
            if size < lo or size > hi:
                continue
            block_non = [base[k] for k in range(i, j + 1) if base[k]]
            if len(block_non) < 2:
                continue
            cov = _ratio("\n".join(ob), "\n".join(block_non))
            if cov < 0.80:
                continue
            cand.append((round(cov, 4), i, j, size))
    if not cand:
        return None
    cand.sort(key=lambda x: (-x[0], abs(x[3] - n), x[1]))
    regions = []
    for c in cand:
        i, j = c[1], c[2]
        if any(not (j < r[1] or i > r[2]) for r in regions):
            continue
        regions.append(c)
    if len(regions) > 1 and not replace_all and hint_line is None:
        return {"ok": False,
                "err": "fuzzy(block_anchor): old appears %dx (send replace_all=true)" % len(regions),
                "match": "none", "score": 0.86, "count": len(regions),
                "candidates": [{"line": r[1] + 1, "size": r[3], "score": r[0]}
                               for r in regions[:6]]}
    if len(regions) > 1 and not replace_all and hint_line is not None:
        try:
            chosen = min(regions, key=lambda r: abs((r[1] + 1) - int(hint_line)))
        except Exception:
            chosen = regions[0]
        regions = [chosen]

    old_raw = str(old if old is not None else "").splitlines()
    old_first = next((l for l in old_raw if l.strip()), "")
    old_lead = len(old_first) - len(old_first.lstrip(" \t"))

    def _replace_region(tl2, i, j, eol_ref):
        body, _ = _fa_split_eol(tl[i])
        tgt_lead = len(body) - len(body.lstrip(" \t"))
        delta = tgt_lead - old_lead
        nb = _fa_shift_new(new, delta, eol_ref)
        tl2[i:j + 1] = nb.splitlines(keepends=True) if nb else []

    if replace_all:
        tl2 = list(tl)
        for cov, i, j, size in sorted(regions, key=lambda r: r[1], reverse=True):
            _replace_region(tl2, i, j, tl[j])
        return {"ok": True, "text": "".join(tl2), "match": "block_anchor", "score": 0.86,
                "replaced": len(regions), "line": min(r[1] for r in regions) + 1}
    cov, i, j, size = regions[0]
    tl2 = list(tl)
    _replace_region(tl2, i, j, tl[j])
    pos = sum(len(x) for x in tl[:i])
    return {"ok": True, "text": "".join(tl2), "match": "block_anchor", "score": 0.86,
            "replaced": 1, "line": _fa_line_of(text, pos)}


def _fa_extra_enabled():
    v = str(os.environ.get("GAMA_FUZZY_EXTRA", "1")).strip().lower()
    if v in ("0", "false", "off", "no"):
        return False
    raw = os.environ.get("GAMA_FUZZY_WINDOW_MIN")
    if raw is not None and str(raw).strip():
        try:
            if float(raw) > 0.90:
                return False
        except Exception:
            pass
    return True


def fuzzy_apply(text, old, new, replace_all=False, hint_line=None):
    """FUZZY_APPLY_V1: exact -> trailing_ws -> normalized -> difflib window (>=0.85).
    Return {ok, text, match, score, replaced, line} or {ok:false, err, candidate}."""
    text = str(text if text is not None else "")
    old = str(old if old is not None else "")
    new = str(new if new is not None else "")
    if not old:
        return {"ok": False, "err": "no old text", "match": "none", "score": 0.0}
    cnt = text.count(old)
    if cnt:
        if cnt > 1 and not replace_all and hint_line is None:
            lines = [_fa_line_of(text, m.start()) for m in _re.finditer(_re.escape(old), text)]
            return {"ok": False, "err": "old appears %dx (send replace_all=true)" % cnt,
                    "match": "exact", "score": 1.0, "count": cnt, "lines": lines[:20]}
        if cnt > 1 and not replace_all:
            pos = _fa_pick([m.start() for m in _re.finditer(_re.escape(old), text)], text, hint_line)
            return {"ok": True, "text": text[:pos] + new + text[pos + len(old):],
                    "match": "exact", "score": 1.0, "replaced": 1, "line": _fa_line_of(text, pos)}
        return {"ok": True, "text": (text.replace(old, new) if replace_all else text.replace(old, new, 1)),
                "match": "exact", "score": 1.0, "replaced": cnt if replace_all else 1}
    for _mode, _nc, _sc in (("trailing_ws", False, 0.98), ("normalized", True, 0.95)):
        tn, mp = _fa_norm_map(text, _nc)
        on = _fa_norm_str(old, _nc)
        if not on:
            continue
        starts, frm = [], 0
        while True:
            k = tn.find(on, frm)
            if k < 0:
                break
            starts.append(k)
            frm = k + 1
        if not starts:
            continue
        if len(starts) > 1 and not replace_all and hint_line is None:
            return {"ok": False, "err": "fuzzy(%s): old appears %dx (send replace_all=true)"
                    % (_mode, len(starts)), "match": _mode, "score": _sc, "count": len(starts)}
        if replace_all:
            t2 = text
            for k in sorted(starts, reverse=True):
                a = mp[k]
                b = mp[min(k + len(on) - 1, len(mp) - 1)] + 1
                t2 = t2[:a] + new + t2[b:]
            return {"ok": True, "text": t2, "match": _mode, "score": _sc, "replaced": len(starts)}
        k = _fa_pick(starts, text, hint_line, lambda kk: mp[kk])
        a = mp[k]
        b = mp[min(k + len(on) - 1, len(mp) - 1)] + 1
        return {"ok": True, "text": text[:a] + new + text[b:], "match": _mode, "score": _sc,
                "replaced": 1, "line": _fa_line_of(text, a)}
    # indent_flexible: exact block content shifted by common indentation (preserve target indent).
    if _fa_extra_enabled():
        try:
            _ind_r = _fa_indent_flexible(text, old, new, replace_all, hint_line)
        except Exception:
            _ind_r = None
        if _ind_r is not None:
            return _ind_r
    # (c) line window: allow 1-2 lines of context difference.
    # Now: (1) measure COVERAGE of `old` within the block (>=0.90), not the aggregate line ratio;
    # (2) require the first and last non-empty lines to match (>=0.9) — those are the anchors;
    import difflib as _dl
    tl = text.splitlines(keepends=True)
    ol = [l.strip() for l in _fa_norm_str(old).splitlines()]
    while ol and not ol[-1]:
        ol.pop()
    _win_err = None
    if ol:
        base = [l.strip() for l in tl]
        n = len(ol)
        _oj = "\n".join(ol)
        _ojl = max(1, len(_oj))
        try:
            _cov_min = float(os.environ.get("GAMA_FUZZY_WINDOW_MIN", "0.90") or 0.90)
        except Exception:
            _cov_min = 0.90
        cand = []
        for size in (max(1, n - 2), max(1, n - 1), n, n + 1, n + 2):
            if size > len(base):
                continue
            for i in range(0, len(base) - size + 1):
                _bj = "\n".join(base[i:i + size])
                if len(_bj) > int(_ojl * 1.6) + 60:
                    continue
                _sm = _dl.SequenceMatcher(None, _oj, _bj, autojunk=False)
                _mc = sum(b.size for b in _sm.get_matching_blocks())
                _cov = _mc / float(_ojl)
                if _cov >= _cov_min:
                    cand.append((round(_cov, 4), round(_sm.ratio(), 4), size, i))
        if cand:
            _best = max(cand, key=lambda x: (x[0], -abs(x[2] - n), -x[2]))
            _top = [c for c in cand if c[0] >= _best[0] - 0.01]
            # FUZZY_SAME_REGION_V1: klizni prozori iste regije NISU razliciti blokovi.
            _top.sort(key=lambda x: (abs(x[2] - n), x[2], x[3]))
            if replace_all:
                _regs = []
                _err_r = None
                _ob2 = [l for l in ol if l]

                def _lr2(x, y):
                    return _dl.SequenceMatcher(None, x, y).ratio()

                for _c in sorted(_top, key=lambda x: (-x[0], abs(x[2] - n), x[2], x[3])):
                    _cov2, _rat2, _size2, _i2 = _c
                    if any(not (_i2 + _size2 <= _r[3] or _i2 >= _r[3] + _r[2]) for _r in _regs):
                        continue
                    _blk2 = tl[_i2:_i2 + _size2]
                    _bl2 = [l for l in base[_i2:_i2 + _size2] if l]
                    if _ob2 and _bl2:
                        if _lr2(_ob2[0], _bl2[0]) < 0.9 or _lr2(_ob2[-1], _bl2[-1]) < 0.9:
                            if _err_r is None:
                                _err_r = {"ok": False, "match": "none", "score": _cov2,
                                          "err": "fuzzy: blok na liniji %d pokriva %.2f ali se NE "
                                                 "poklapa na pocetku/kraju — posalji tacniji `old`." % (
                                                     _i2 + 1, _cov2),
                                          "candidates": [{"line": _i2 + 1, "size": _size2,
                                                          "score": _cov2}]}
                            continue
                    _ops2 = _dl.SequenceMatcher(None, ol, base[_i2:_i2 + _size2],
                                                autojunk=False).get_opcodes()
                    _cons2 = [o for o in _ops2 if o[0] in ("equal", "replace", "delete")]
                    if len(_cons2) != 1 or _cons2[0][0] == "delete":
                        if _err_r is None:
                            _err_r = {"ok": False, "match": "none", "score": _cov2,
                                      "err": "fuzzy: `old` matches block on line %d, but across"
                                             "prekida (%d segmenata) — posalji tacan tekst iz fajla." % (
                                                 _i2 + 1, len(_cons2)),
                                      "candidates": [{"line": _i2 + 1, "size": _size2,
                                                      "score": _cov2}]}
                        continue
                    _regs.append(_c)
                if _regs:
                    _tl2 = list(tl)
                    _okregs = []
                    for _cov2, _rat2, _size2, _i2 in sorted(_regs, key=lambda x: x[3], reverse=True):
                        _blk2 = tl[_i2:_i2 + _size2]
                        _ops2 = _dl.SequenceMatcher(None, ol, base[_i2:_i2 + _size2],
                                                    autojunk=False).get_opcodes()
                        _cons2 = [o for o in _ops2 if o[0] in ("equal", "replace", "delete")]
                        _tg2, _i12, _i22, _j12, _j22 = _cons2[0]
                        _nb2 = str(new or "")
                        _ref2 = _blk2[_j12] if _j12 < len(_blk2) else (_blk2[-1] if _blk2 else "")
                        if _ref2.endswith("\r\n") and not _nb2.endswith("\r\n"):
                            _nb2 += "\r\n"
                        elif _ref2.endswith("\n") and not _nb2.endswith(("\n", "\r")):
                            _nb2 += "\n"
                        _out2 = list(_blk2[:_j12]) + [_nb2] + list(_blk2[_j22:])
                        _tl2[_i2:_i2 + _size2] = _out2
                        _okregs.append((_cov2, _i2))
                    _okregs.sort(key=lambda x: x[1])
                    return {"ok": True, "text": "".join(_tl2), "match": "window",
                            "score": round(_okregs[0][0], 3), "replaced": len(_okregs),
                            "line": _okregs[0][1] + 1}
                if _err_r is not None:
                    _win_err = _err_r
            cov, rat, size, i = _top[0]
            if hint_line is not None:
                _near = [c for c in _top if not (c[3] + c[2] <= i or c[3] >= i + size)]
                if _near:
                    _near.sort(key=lambda x: (abs((x[3] + 1) - int(hint_line)), -x[0]))
                    cov, rat, size, i = _near[0]
            _amb = [c for c in _top if c[3] + c[2] <= i or c[3] >= i + size]
            if _amb and _win_err is None:
                _win_err = {"ok": False, "match": "none", "score": cov,
                            "err": "fuzzy: %d razlicita bloka podjednako dobro (pokrivenost %.2f, "
                                   "linije %s) — posalji veci/tacniji `old`." % (
                                       len(_amb) + 1, cov,
                                       [x[3] + 1 for x in ([_top[0]] + _amb)][:6]),
                            "candidates": [{"line": x[3] + 1, "size": x[2], "score": x[0]}
                                           for x in ([_top[0]] + _amb)][:6]}
            if _win_err is None:
                _ob = [l for l in ol if l]
                _bl = [l for l in base[i:i + size] if l]
                if _ob and _bl:
                    def _lr(x, y):
                        return _dl.SequenceMatcher(None, x, y).ratio()
                    if _lr(_ob[0], _bl[0]) < 0.9 or _lr(_ob[-1], _bl[-1]) < 0.9:
                        _win_err = {"ok": False, "match": "none", "score": cov,
                                    "err": "fuzzy: blok na liniji %d pokriva %.2f ali se NE poklapa na "
                                           "pocetku/kraju — posalji tacniji `old`." % (i + 1, cov),
                                    "candidates": [{"line": i + 1, "size": size, "score": cov}]}
            if _win_err is None:
                _ops = _dl.SequenceMatcher(None, ol, base[i:i + size], autojunk=False).get_opcodes()
                _consuming = [o for o in _ops if o[0] in ("equal", "replace", "delete")]
                if len(_consuming) != 1 or _consuming[0][0] == "delete":
                    _win_err = {"ok": False, "match": "none", "score": cov,
                                "err": "fuzzy: `old` matches block on line %d, but across"
                                       "prekida (%d segmenata) — posalji tacan tekst iz fajla." % (
                                           i + 1, len(_consuming)),
                                "candidates": [{"line": cand[0][3] + 1, "size": cand[0][2],
                                                "score": cand[0][0]}]}
                else:
                    _tg, _i1, _i2, _j1, _j2 = _consuming[0]
                    _blk = tl[i:i + size]
                    _nb = str(new or "")
                    _ref = _blk[_j1] if _j1 < len(_blk) else (_blk[-1] if _blk else "")
                    if _ref.endswith("\r\n") and not _nb.endswith("\r\n"):
                        _nb += "\r\n"
                    elif _ref.endswith("\n") and not _nb.endswith(("\n", "\r")):
                        _nb += "\n"
                    _out = list(_blk[:_j1]) + [_nb] + list(_blk[_j2:])
                    t2 = "".join(tl[:i]) + "".join(_out) + "".join(tl[i + size:])
                    return {"ok": True, "text": t2, "match": "window", "score": round(cov, 3),
                            "replaced": 1, "line": i + 1}
    if _fa_extra_enabled():
        for _fn in (_fa_escape_level, _fa_block_anchor):
            try:
                _er = _fn(text, old, new, replace_all, hint_line)
            except Exception:
                _er = None
            if _er is not None:
                return _er
    if _win_err is not None:
        return _win_err
    c = _fa_best_candidate(text, old)
    return {"ok": False, "err": "old text not found (even fuzzy)", "match": "none",
            "score": c.get("score", 0.0), "candidate": c}
