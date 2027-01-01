"""Extracted from gama_harness (_no_progress_evidence) into gama_core.validation.no_progress_evidence; live harness context resolved at call time."""


def _no_progress_evidence(harness, result):
    """New evidence the result carries: files/paths, diff, added lines."""
    h = harness
    _no_progress_evidence = h._no_progress_evidence
    hashlib = h.hashlib
    json = h.json
    ev = set()
    try:
        if not isinstance(result, dict):
            return frozenset()
        for key in ("path", "file", "local"):
            v = result.get(key)
            if isinstance(v, str) and v.strip():
                ev.add(("path", v.strip()))
        for key in ("files", "paths", "new_files", "created"):
            v = result.get(key)
            if isinstance(v, (list, tuple)):
                for it in v:
                    if isinstance(it, str) and it.strip():
                        ev.add(("path", it.strip()))
                    elif isinstance(it, dict):
                        p = it.get("path") or it.get("file")
                        if isinstance(p, str) and p.strip():
                            ev.add(("path", p.strip()))
        d = result.get("diff")
        if isinstance(d, str) and d.strip():
            ev.add(("diff", hashlib.sha256(d.encode("utf-8", "replace")).hexdigest()[:24]))
        for key in ("added", "removed", "lines_added", "lines_removed",
                    "insertions", "deletions", "new_lines"):
            v = result.get(key)
            if isinstance(v, int) and v:
                ev.add((key, v))
        for _ik in ("items", "todos", "steps"):
            _iv = result.get(_ik)
            if isinstance(_iv, (list, dict)) and _iv:
                try:
                    _ib = json.dumps(_iv, sort_keys=True, ensure_ascii=False, default=str)
                    ev.add(("state", _ik, hashlib.sha256(_ib.encode("utf-8", "replace")).hexdigest()[:24]))
                except Exception:
                    pass
        out = result.get("out")
        if isinstance(out, dict):
            ev |= _no_progress_evidence(out)
        return frozenset(ev)
    except Exception:
        return frozenset()

