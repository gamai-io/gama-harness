"""Extracted from gama_harness (_skills_import) into gama_core.agent.skills_import; live harness context resolved at call time."""


def _skills_import(harness, args):
    h = harness
    _GAMA_AGENTS_DIR = h._GAMA_AGENTS_DIR
    a = args or {}
    act = str(a.get("action") or "scan").lower()
    try:
        import gama_skills_import as _si
        if act == "scan":
            return _si.scan()
        if act == "import":
            return _si.import_skills(dest=str(a.get("dest") or (_GAMA_AGENTS_DIR + "/skills")),
                                     dry_run=not bool(a.get("apply")), roots=a.get("roots"))
        return {"ok": False, "err": "unknown action: %s" % act}
    except Exception as e:
        return {"ok": False, "err": "skills_import: %s" % str(e)[:200]}

