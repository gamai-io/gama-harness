"""Extracted from gama_harness (gama_plugin_validate); live harness context resolved at call time."""


def plugin_validate(harness, mf, dirname):
    """Returns list of errors; empty list = manifest valid (fail-closed)."""
    h = harness
    PLUGIN_API_VERSION = h.PLUGIN_API_VERSION
    _PLUGIN_NAME_RE = h._PLUGIN_NAME_RE
    _PLUGIN_SIDE_EFFECTS = h._PLUGIN_SIDE_EFFECTS
    _PLUGIN_TOOL_RE = h._PLUGIN_TOOL_RE
    errs = []
    if not isinstance(mf, dict):
        return ["manifest nije JSON objekat"]
    name = str(mf.get("name") or "").strip()
    if not name:
        errs.append("missing name")
    elif not _PLUGIN_NAME_RE.match(name):
        errs.append("name nevalidan (%s)" % name[:40])
    elif name != dirname:
        errs.append("name '%s' != folder '%s'" % (name[:40], dirname[:40]))
    ver = mf.get("apiVersion")
    if str(ver).strip() != PLUGIN_API_VERSION:
        errs.append("apiVersion mora biti \"1\" (nadeno %r)" % (ver,))
    if not isinstance(mf.get("description"), str) or not str(mf.get("description")).strip():
        errs.append("nema description")
    perms = mf.get("permissions")
    if perms is not None and not isinstance(perms, dict):
        errs.append("permissions mora biti objekat")
    tools = mf.get("tools")
    if not isinstance(tools, list) or not tools:
        errs.append("tools mora biti neprazna lista")
        tools = []
    seen = set()
    for i, t in enumerate(tools):
        p = "tools[%d]" % i
        if not isinstance(t, dict):
            errs.append("%s nije objekat" % p)
            continue
        tn = str(t.get("name") or "").strip()
        if not tn or not _PLUGIN_TOOL_RE.match(tn):
            errs.append("%s.name nevalidan" % p)
            continue
        if tn in seen:
            errs.append("%s.name duplikat (%s)" % (p, tn))
        seen.add(tn)
        if not str(t.get("description") or "").strip():
            errs.append("%s.description prazan" % p)
        sch = t.get("parameters", t.get("schema"))
        if not isinstance(sch, dict) or sch.get("type") != "object":
            errs.append("%s.parameters mora biti JSON schema objekta" % p)
        cmd = t.get("command")
        if not isinstance(cmd, list) or not cmd or not all(isinstance(x, str) and x.strip() for x in cmd):
            errs.append("%s.command mora biti neprazna lista stringova" % p)
        se = str(t.get("side_effect") or "none").strip().lower()
        if se not in _PLUGIN_SIDE_EFFECTS:
            errs.append("%s.side_effect nevalidan (%s)" % (p, se))
        try:
            to = float(t.get("timeout_s") or 20)
            if to <= 0:
                raise ValueError()
        except Exception:
            errs.append("%s.timeout_s mora biti broj > 0" % p)
    return errs


