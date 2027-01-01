"""Extracted from gama_harness (gama_decode_body); live harness context resolved at call time."""


def decode_body(harness, raw, content_type="", truncated=False):
    """WEB_FETCH_UTF8_V1: decode raw bytes using header charset, meta charset, then UTF-8/cp1250."""
    h = harness
    _re = h._re
    try:
        if isinstance(raw, str):
            return raw
        raw = bytes(raw or b"")
        if not raw:
            return ""
        encs = []
        try:
            m = _re.search(r"charset\s*=\s*[\"']?([A-Za-z0-9._-]+)", str(content_type or ""), _re.I)
            if m:
                encs.append(m.group(1))
        except Exception:
            pass
        try:
            head = raw[:4096]
            m = _re.search(br"<meta[^>]+charset\s*=\s*[\"']?\s*([A-Za-z0-9._-]+)", head, _re.I)
            if not m:
                m = _re.search(br"<\?xml[^>]+encoding\s*=\s*[\"']([A-Za-z0-9._-]+)", head, _re.I)
            if m:
                _me = m.group(1).decode("ascii", "ignore").strip()
                if _me:
                    encs.append(_me)
        except Exception:
            pass
        if raw.startswith(b"\xef\xbb\xbf"):
            encs.insert(0, "utf-8-sig")
        elif raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            encs.insert(0, "utf-16")
        encs += ["utf-8", "cp1250", "iso-8859-2", "latin-1"]
        seen = set()
        for _enc in encs:
            _e = str(_enc or "").strip().lower()
            if not _e or _e in seen:
                continue
            seen.add(_e)
            try:
                return raw.decode(_e)
            except UnicodeDecodeError:
                if truncated and _e in ("utf-8", "utf-8-sig", "ascii"):
                    # fetch cap can cut a multibyte char at the end -> trim 1..3 bytes, never fall to cp1250 mojibake
                    for _cut in (1, 2, 3):
                        if len(raw) > _cut:
                            try:
                                return raw[:-_cut].decode(_e)
                            except UnicodeDecodeError:
                                continue
                continue
            except LookupError:
                continue
        return raw.decode("utf-8", "replace")
    except Exception:
        try:
            return bytes(raw or b"").decode("utf-8", "replace")
        except Exception:
            return ""


