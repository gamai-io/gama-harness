"""Extracted from gama_harness (_rg2_compact) into gama_core.runtime.rg2_compact; live harness context resolved at call time."""


def _rg2_compact(harness, findings, file_map=None):
    h = harness
    _RG2_MAX_FINDINGS = h._RG2_MAX_FINDINGS
    os = h.os
    _out = []
    for _f in (findings or [])[:_RG2_MAX_FINDINGS]:
        if not isinstance(_f, dict):
            continue
        _fp = str(_f.get("file") or "")
        _ap = ""
        if file_map:
            _ap = file_map.get(_fp) or file_map.get(_fp.lstrip("/")) or ""
            if not _ap:
                _bn = os.path.basename(_fp)
                for _k, _v in file_map.items():
                    if _bn and _k.endswith(_bn):
                        _ap = _v
                        break
        _rec = {"severity": str(_f.get("severity") or "P2").upper()[:2],
                "file": _fp[:300], "line": int(_f.get("line") or 0),
                "issue": " ".join(str(_f.get("issue") or "").split())[:300],
                "fix": " ".join(str(_f.get("fix") or "").split())[:200]}
        if _ap:
            _rec["path"] = _ap
        _out.append(_rec)
    return _out

