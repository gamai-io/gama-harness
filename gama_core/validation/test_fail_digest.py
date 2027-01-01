"""Extracted from gama_harness (gama_test_fail_digest); live harness context resolved at call time."""


def test_fail_digest(harness, out, limit_chars=1300):
    """TEST_FAIL_DIGEST_V1 (2026-11-29): extract a SUMMARY of failures from pytest output.

    Why: the model was getting 12k of raw output (or a truncated tail) and often didn't see WHICH test failed
    or on which assertion. This digest gives: names of failed tests + `E   ...` lines + first traceback file:line.
    """
    h = harness
    _re = h._re
    try:
        t = str(out or "")
        if not t:
            return ""
        fails = []
        asserts = []
        locs = []
        for ln in t.splitlines():
            _l = ln.strip()
            if not _l:
                continue
            if _l.startswith("FAILED ") or _l.startswith("ERROR "):
                fails.append(_l[:160])
                continue
            if _l.startswith("E   ") or _l.startswith("E  ") or _l.startswith("AssertionError"):
                if len(asserts) < 6:
                    asserts.append(_l[:200])
                continue
            m = _re.search(r"^([\w./-]+\.py):(\d+):", _l)
            if m and len(locs) < 5:
                locs.append("%s:%s" % (m.group(1), m.group(2)))
        if not (fails or asserts):
            return ""
        parts = []
        if fails:
            parts.append("PALI TESTOVI (%d):" % len(fails))
            parts.extend("- " + x for x in dict.fromkeys(fails))
        if asserts:
            parts.append("TVRDNJE/TACKE PADA:")
            parts.extend("- " + x for x in dict.fromkeys(asserts))
        if locs:
            parts.append("LOKACIJE: " + ", ".join(dict.fromkeys(locs)))
        return ("\n".join(parts))[:limit_chars]
    except Exception:
        return ""


