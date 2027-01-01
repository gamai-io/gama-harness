"""Extracted from gama_harness (_merge_evidence) into gama_core.validation.merge_evidence; live harness context resolved at call time."""


def _merge_evidence(harness, *lists):
    h = harness
    json = h.json
    out, seen = ([], set())
    for lst in lists:
        for it in lst or []:
            if it is None:
                continue
            key = json.dumps(it, sort_keys=True, ensure_ascii=False) if isinstance(it, (dict, list)) else str(it)
            if key in seen:
                continue
            seen.add(key)
            out.append(it)
    return out
