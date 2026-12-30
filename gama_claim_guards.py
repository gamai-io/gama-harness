"""Claim/content guards extracted from gama_harness; live harness context resolved at call time."""


def claim_content_guard(harness, say, tools, text, guard):
    h = harness
    _re = h._re
    s = str(say or "")
    _draft = bool(_re.search(r"(?i)\b(?:nacrt\w*|draft|citir\w*)\b", str(text or "")))
    if not _draft:
        return guard(s, tools, text, True, _rep_state={"used": False})
    parts = _re.split(r'(?m)(^>[^\n]*(?:\n>[^\n]*)*|^```[^\n]*\n[\s\S]*?^```[^\n]*|^(?:Poštovani|Postovani|Pozdrav|Dragi)[^\n]*\n[\s\S]*?^(?:Srdačan pozdrav|Srdacan pozdrav|Lijep pozdrav|S poštovanjem|S postovanjem)[^\n]*\n(?:\[[^\n]+\]|[^\n]+))', s)
    hit = False
    for i in range(0, len(parts), 2):
        parts[i], changed = guard(parts[i], tools, text, True)
        hit = hit or changed
    return "".join(parts), hit


def deadline_scrub(harness, say, text):
    """DEADLINE_SCRUB_V1 (2026-10-21, T2_b2b #3): delivery/payment deadline ONLY from data.
    If the number of days is not in the user's text -> 'by agreement'. Never '10 working days' off the top of the head."""
    h = harness
    _DL_RE = h._DL_RE
    _folda = h._folda
    _re = h._re
    s = str(say or "")
    if not s:
        return s
    u = _folda(str(text or "").lower())

    def _r(m):
        val = m.group("val")
        nums = _re.findall(r"\d+", val)
        if nums and all(n in u for n in nums):
            return m.group(0)
        if _re.search(r"(?i)dogovor", val):
            return m.group(0)
        return m.group("label") + m.group("mid") + "po dogovoru"
    try:
        return _DL_RE.sub(_r, s)
    except Exception:
        return s


def dostava_claim_guard(harness, say):
    """DOSTAVA_CLAIM_GUARD_V1: never an unconfirmed claim 'delivery included' -> 'by agreement'."""
    h = harness
    _DOSTAVA_CLAIM_RE = h._DOSTAVA_CLAIM_RE
    _folda = h._folda
    _re = h._re
    s = str(say or "")
    if not s:
        return s, False
    if not _DOSTAVA_CLAIM_RE.search(s):
        return s, False

    def _r(m):
        _w = "Dostava" if _folda(m.group(0).lower()).startswith("dostav") else "Isporuka"
        return "%s: po dogovoru" % _w
    try:
        out = _DOSTAVA_CLAIM_RE.sub(_r, s)
        out = _re.sub(r"[ \t]{2,}", " ", out)
        return out, (out != s)
    except Exception:
        return s, False


def schedule_claim_guard(harness, say, tools, text=None, _inner=False, _rep_state=None):
    """SCHED_CLAIM_GATE_V1 (2026-10-21, T2_sys M08): 'Scheduled' WITHOUT a schedule tool call -> NOT scheduled."""
    h = harness
    _SCHED_CLAIM_RE = h._SCHED_CLAIM_RE
    _SCHED_NEG_RE = h._SCHED_NEG_RE
    _claim_content_guard = h._claim_content_guard
    _re = h._re
    _schedule_claim_guard = h._schedule_claim_guard
    if text is not None and not _inner:
        return _claim_content_guard(say, tools, text, lambda *a, **k: schedule_claim_guard(harness, *a, **k))
    s = str(say or "")
    if not s or not _SCHED_CLAIM_RE.search(s):
        return s, False
    if _SCHED_NEG_RE.search(s):
        return s, False
    if any(str(t.get("tool")) == "schedule" for t in (tools or []) if isinstance(t, dict)):
        return s, False
    out = _SCHED_CLAIM_RE.sub("Nisam zakazao (nema izvrsenog `schedule` poziva)", s)
    out = _re.sub(r"[ \t]{2,}", " ", out)
    return out, (out != s)


