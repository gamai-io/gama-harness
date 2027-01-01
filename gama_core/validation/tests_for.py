"""Extracted from gama_harness (_tests_for) into gama_core.validation.tests_for; live harness context resolved at call time."""


def _tests_for(harness, path):
    """Test files relevant to the given file (same folder)."""
    h = harness
    os = h.os
    try:
        d = os.path.dirname(os.path.abspath(str(path))) or "."
        stem = os.path.splitext(os.path.basename(str(path)))[0]
        cands = []
        for nm in ("test_%s.py" % stem, "%s_test.py" % stem, "test_%s.js" % stem,
                   "%s.test.js" % stem, "%s_test.go" % stem):
            fp = os.path.join(d, nm)
            if os.path.isfile(fp):
                cands.append(fp)
        if not cands:
            for f in sorted(os.listdir(d))[:200]:
                if f.startswith("test_") and f.endswith(".py"):
                    cands.append(os.path.join(d, f))
        return cands[:4]
    except Exception:
        return []

