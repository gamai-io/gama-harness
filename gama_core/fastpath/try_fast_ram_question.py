"""Extracted from gama_harness (gama_try_fast_ram_question); live harness context resolved at call time."""


def try_fast_ram_question(harness, text):
    """RAM_QUESTION_FP_V1 (2026-11-23): 'koja masina ima najvise slobodnog RAM-a' -> fleet_resources + sort (no long agent loop)."""
    h = harness
    _FLEET_RES_CACHE = h._FLEET_RES_CACHE
    _re = h._re
    fleet_resources = h.fleet_resources
    log = h.log
    time = h.time
    t = text if isinstance(text, str) else str(text)
    if len(t) > 300:
        return None
    tl = t.lower()
    if _re.search(r"(?i)(?:\bu\s+|\biz\s+|\bpo\s+)memoriji|\bmemorij\w*\s+(?:na[sš]e|nase|gama|brain|zapis)|\bbrain\b|\bzapamti|\bzapis|\bpam[cć]enj|\bznanje", tl):
        return None
    if not _re.search(r"(?i)\bram\b|\bslobodn\w*\s+ram|\bmemorij\w*\s+(?:kapacitet|slobodn|zauzet)|\d+\s*(?:gb|mb)\b|\bzauze", tl):
        return None
    if not _re.search(r"(?i)\b(najvi[sš]e|najmanje|top|rang|poredaj|koja|koji|koliko)\b", tl):
        return None
    mode = "min" if _re.search(r"(?i)\b(najmanje|najmanj\w*)\b", tl) else "max"
    want_n = 3
    m = _re.search(r"(?i)\btop\s*(\d{1,2})\b", tl)
    if m:
        want_n = max(1, min(10, int(m.group(1))))
    try:
        _t0 = time.time()
        _fr = None
        if _FLEET_RES_CACHE["d"] and (time.time() - _FLEET_RES_CACHE["t"]) < 60:
            _fr = _FLEET_RES_CACHE["d"]
        else:
            _fr = fleet_resources()
            try:
                _FLEET_RES_CACHE["t"] = time.time(); _FLEET_RES_CACHE["d"] = _fr
            except Exception:
                pass
        nodes = (_fr or {}).get("nodes") or {}
        rows = [(k, int(v.get("avail_mb") or 0), int(v.get("total_mb") or 0), int(v.get("used_mb") or 0))
                for k, v in nodes.items() if isinstance(v, dict) and v.get("avail_mb")]
        if not rows:
            return None
        rows.sort(key=lambda x: x[1], reverse=(mode == "max"))
        _named = [r for r in rows if _re.search(r"(?<![\w-])" + _re.escape(r[0].lower()) + r"(?![\w-])", tl)
                  or _re.search(r"(?<![\w-])" + _re.escape(r[0].lower().replace("-", " ")) + r"(?![\w-])", tl)]
        if len(_named) == 1:
            top = _named
            label = "RAM čvora"
            lines = ["**%s (%s):**" % (label, top[0][0]), ""]
            k, a, tot, used = top[0]
            lines.append("- **Slobodno (avail):** %.1f GB" % (a / 1024.0))
            lines.append("- **Ukupno:** %.1f GB" % (tot / 1024.0))
            lines.append("- **Zauzeto:** %.1f GB" % (used / 1024.0))
            lines.append("")
            lines.append("Izvor: `fleet_resources` (free -m na čvoru).")
            return {"ok": True, "say": "\n".join(lines), "steps": 1, "engine": "fast", "fastpath": "fleet_ram",
                    "verified": True, "verify": {"verdict": "confirmed", "reason": "fleet_resources_live"},
                    "rows": [{"node": k, "avail_mb": a, "total_mb": tot}],
                    "evidence_sources": [{"tool": "fleet_resources", "ok": True}],
                    "ms": int((time.time() - _t0) * 1000),
                    "trajectory": [{"tool": "fleet_resources", "args": {"node": k}, "ok": True}]}
        top = rows[:want_n]
        label = "najviše slobodnog" if mode == "max" else "najmanje slobodnog"
        _seen_n = len(rows)
        _online_n = len(nodes)
        lines = ["**%s RAM-a (avail) — top %d od %d čvorova:**" % (label.capitalize(), len(top), max(_seen_n, _online_n)), ""]
        if _seen_n < _online_n:
            lines.append("_(podatke o RAM-u dalo %d od %d online čvorova; ostali nemaju `free -m`/HC shell)_" % (_seen_n, _online_n))
            lines.append("")
        for i, (k, a, tot, used) in enumerate(top, 1):
            lines.append("%d. **%s** — %.1f GB slobodno (ukupno %.1f GB, zauzeto %.1f GB)"
                         % (i, k, a / 1024.0, tot / 1024.0, used / 1024.0))
        lines.append("")
        lines.append("Izvor: `fleet_resources` (free -m po čvoru).")
        return {"ok": True, "say": "\n".join(lines), "steps": 1, "engine": "fast", "fastpath": "fleet_ram",
                "verified": True, "verify": {"verdict": "confirmed", "reason": "fleet_resources_live"},
                "rows": [{"node": k, "avail_mb": a, "total_mb": tot} for k, a, tot in [(r[0], r[1], r[2]) for r in top]],
                "evidence_sources": [{"tool": "fleet_resources", "ok": True}],
                "ms": int((time.time() - _t0) * 1000),
                "trajectory": [{"tool": "fleet_resources", "args": {}, "ok": True}]}
    except Exception as _e:
        log("RAM_QUESTION_FP_V1 greska: %s" % str(_e)[:120], "warn")
        return None


