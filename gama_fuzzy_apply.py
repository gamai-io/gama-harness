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
    # (c) line window: allow 1-2 lines of context difference.
    # Now: (1) measure COVERAGE of `old` within the block (>=0.90), not the aggregate line ratio;
    # (2) require the first and last non-empty lines to match (>=0.9) — those are the anchors;
    import difflib as _dl
    tl = text.splitlines(keepends=True)
    ol = [l.strip() for l in _fa_norm_str(old).splitlines()]
    while ol and not ol[-1]:
        ol.pop()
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
            cov, rat, size, i = _top[0]
            if hint_line is not None:
                _near = [c for c in _top if not (c[3] + c[2] <= i or c[3] >= i + size)]
                if _near:
                    _near.sort(key=lambda x: (abs((x[3] + 1) - int(hint_line)), -x[0]))
                    cov, rat, size, i = _near[0]
            _amb = [c for c in _top if c[3] + c[2] <= i or c[3] >= i + size]
            if _amb:
                return {"ok": False, "match": "none", "score": cov,
                        "err": "fuzzy: %d razlicita bloka podjednako dobro (pokrivenost %.2f, "
                               "linije %s) — posalji veci/tacniji `old`." % (
                                   len(_amb) + 1, cov, [x[3] + 1 for x in ([_top[0]] + _amb)][:6]),
                        "candidates": [{"line": x[3] + 1, "size": x[2], "score": x[0]}
                                       for x in ([_top[0]] + _amb)][:6]}
            _ob = [l for l in ol if l]
            _bl = [l for l in base[i:i + size] if l]
            if _ob and _bl:
                def _lr(x, y):
                    return _dl.SequenceMatcher(None, x, y).ratio()
                if _lr(_ob[0], _bl[0]) < 0.9 or _lr(_ob[-1], _bl[-1]) < 0.9:
                    return {"ok": False, "match": "none", "score": cov,
                            "err": "fuzzy: blok na liniji %d pokriva %.2f ali se NE poklapa na "
                                   "pocetku/kraju — posalji tacniji `old`." % (i + 1, cov),
                            "candidates": [{"line": i + 1, "size": size, "score": cov}]}
            _ops = _dl.SequenceMatcher(None, ol, base[i:i + size], autojunk=False).get_opcodes()
            _consuming = [o for o in _ops if o[0] in ("equal", "replace", "delete")]
            if len(_consuming) != 1 or _consuming[0][0] == "delete":
                return {"ok": False, "match": "none", "score": cov,
                        "err": "fuzzy: `old` matches block on line %d, but across"
                               "prekida (%d segmenata) — posalji tacan tekst iz fajla." % (
                                   i + 1, len(_consuming)),
                        "candidates": [{"line": cand[0][3] + 1, "size": cand[0][2],
                                        "score": cand[0][0]}]}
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
    c = _fa_best_candidate(text, old)
    return {"ok": False, "err": "old text not found (even fuzzy)", "match": "none",
            "score": c.get("score", 0.0), "candidate": c}
