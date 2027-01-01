"""Extracted from gama_harness (_ref_global_newest) into gama_core.memory.ref_global_newest; live harness context resolved at call time."""


def _ref_global_newest(harness):
    """The newest ref fact from our memory (log + gama topics) -> (value, date) or None.
    Filters out meta/skill/bug lines (fp-option-ref, regression, BUG-3 description) so it doesn't fabricate."""
    h = harness
    _re = h._re
    _ref_value_from = h._ref_value_from
    os = h.os
    try:
        import glob as _gl
        base = os.path.expanduser("~/.agents/memory")
        files = _gl.glob(base + "/transakcije/*.md") + _gl.glob(base + "/gama/*.md")
        best = None
        for fp in sorted(files):
            lowfn = fp.lower()
            if any(w in lowfn for w in ("arhiva", "audit", "bug", "x4")):
                continue
            dm = _re.search(r"(\d{4}-\d{2}-\d{2})", os.path.basename(fp))
            fdate = dm.group(1) if dm else "0000-00-00"
            try:
                lines = open(fp, encoding="utf-8", errors="replace").read().splitlines()
            except Exception:
                continue
            for ln in lines:
                low = ln.lower()
                if "ref" not in low:
                    continue
                # INTENTIONALLY without _is_synth: it filters [general]/[opencode]/TEST-\d,
                # and those are exactly our real ref records. Own meta-filter is sufficient:
                if any(w in low for w in ("fp-option", "fp-pipe", "option-ref", "pipe-ref",
                                          "regresij", "bug-3", "bug 3", "skill")):
                    continue
                v = _ref_value_from(ln)
                if not v:
                    continue
                m2 = _re.search(r"\[(\d{4}-\d{2}-\d{2})\]", ln)
                best = (m2.group(1) if m2 else fdate, v)
        return best
    except Exception:
        return None

