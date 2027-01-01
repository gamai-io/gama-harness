"""Extracted from gama_harness (_rules_sources) into gama_core.text.rules_sources; live harness context resolved at call time."""


def _rules_sources(harness):
    """Precedence user -> project -> team. Vraca [(source, path)]."""
    h = harness
    RULES_TEAM_FILE = h.RULES_TEAM_FILE
    _glob = h._glob
    os = h.os
    src = []
    seen = set()
    ud = os.path.expanduser(os.path.expanduser(os.environ.get("GAMA_RULES_DIR", "~/.gama/rules")))
    try:
        for fn in sorted(_glob.glob(os.path.join(ud, "*.md"))):
            if os.path.isfile(fn):
                ap = os.path.abspath(fn)
                if ap not in seen:
                    seen.add(ap)
                    src.append(("user", fn))
    except Exception:
        pass
    try:
        cwd = os.getcwd()
    except Exception:
        cwd = ""
    if cwd:
        p = os.path.join(cwd, "AGENTS.md")
        ap = os.path.abspath(p)
        if os.path.isfile(p) and ap not in seen and ap != os.path.abspath(RULES_TEAM_FILE):
            seen.add(ap)
            src.append(("project", p))
    if os.path.isfile(RULES_TEAM_FILE):
        ap = os.path.abspath(RULES_TEAM_FILE)
        if ap not in seen:
            seen.add(ap)
            src.append(("team", RULES_TEAM_FILE))
    return src

