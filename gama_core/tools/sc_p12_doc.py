"""Extracted from gama_harness (_sc_p12_doc) into gama_core.tools.sc_p12_doc; live harness context resolved at call time."""


def _sc_p12_doc(harness, t, raw=None):
    h = harness
    _SC_P12_RE = h._SC_P12_RE
    _re = h._re
    _sc_call = h._sc_call
    _sc_file_from_result = h._sc_file_from_result
    _m = _SC_P12_RE.search(t)
    if not _m:
        return None
    _kind = _m.group(1)
    _rest = t[_m.end():].strip(" .:;-")
    _tm = _re.search(r"(?:o|na\s+temu|za)\s+(.+)$", _rest)
    _topic = _tm.group(1).strip() if _tm else _rest
    _topic = _re.sub(r"^(?:mi\s+)", "", _topic).strip()
    if _kind == "sliku":
        if len(_topic) < 3:
            return None
        try:
            _r = _sc_call("image", {"prompt": _topic})
        except Exception:
            return None
        if not isinstance(_r, dict) or _r.get("ok") is False:
            return None
        _fp = _sc_file_from_result(_r, "img")
        return {"say": _r.get("say") or ("Slika: %s" % _topic), "file": _fp,
                "draft": True, "doc_kind": _kind}
    _title = (_topic[:80] or "Dokument")
    _title = _title[0].upper() + _title[1:]
    _paras = (["Nacrt dokumenta: %s." % _topic, "Sadržaj će biti dopunjen nakon potvrde."]
              if _topic else ["Nacrt dokumenta."])
    try:
        if _kind == "pdf":
            _r = _sc_call("make_pdf", {"title": _title, "paras": _paras})
        else:
            _r = _sc_call("make_doc", {"kind": "docx", "title": _title, "paras": _paras})
    except Exception:
        return None
    if not isinstance(_r, dict) or _r.get("ok") is False:
        return None
    _fp = _sc_file_from_result(_r, "doc")
    _say = _r.get("say") or ("Nacrt dokumenta: **%s**" % _title)
    return {"say": _say, "file": _fp, "draft": True, "doc_kind": _kind, "title": _title}

