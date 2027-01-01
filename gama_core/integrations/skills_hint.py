"""Extracted from gama_harness (_skills_hint) into gama_core.integrations.skills_hint; live harness context resolved at call time."""


def _skills_hint(harness, text, limit=2):
    """SKILLS_HINT_V1: find 1-2 relevant SKILL.md by keywords and inject the description (like opencode skills)."""
    h = harness
    _GAMA_AGENTS_DIR = h._GAMA_AGENTS_DIR
    _re = h._re
    os = h.os
    try:
        t = str(text or "").lower()
        toks = [w for w in _re.findall(r"[a-zA-Z][a-zA-Z0-9_\-]{3,}", t)][:12]
        if not toks:
            return ""
        roots = ["workspace/gama_skills_lib", (_GAMA_AGENTS_DIR + "/skills")]
        hits = []
        for root in roots:
            try:
                for nm in os.listdir(root):
                    nl = nm.lower()
                    if not any(w in nl for w in toks):
                        continue
                    fp = os.path.join(root, nm, "SKILL.md")
                    if not os.path.isfile(fp):
                        continue
                    try:
                        head = open(fp, encoding="utf-8", errors="replace").read(600)
                    except Exception:
                        head = ""
                    dm = _re.search(r"(?im)^description:\s*(.+)$", head)
                    desc = (dm.group(1).strip() if dm else head.strip().splitlines()[0] if head.strip() else "")[:160]
                    hits.append((nm, desc))
                    if len(hits) >= limit * 3:
                        break
            except Exception:
                continue
        if not hits:
            return ""
        out = ["RELEVANTNI SKILLOVI (koristi ako odgovaraju, ne obavezno):"]
        for nm, desc in hits[:limit]:
            out.append("- %s: %s" % (nm, desc))
        return "\n".join(out)
    except Exception:
        return ""

