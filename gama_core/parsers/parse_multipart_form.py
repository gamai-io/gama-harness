"""Extracted from gama_harness (gama_parse_multipart_form); live harness context resolved at call time."""


def parse_multipart_form(harness, headers, rfile, max_bytes=None):
    """Parses multipart/form-data and returns a dict with fields and files."""
    h = harness
    os = h.os
    import email.parser, re
    try:
        ct = headers.get("Content-Type") or ""
        boundary = ""
        if "boundary=" in ct:
            boundary = ct.split("boundary=")[1].split(";")[0].strip()
        if not boundary:
            return None, "nema boundary"
        clen = int(headers.get("Content-Length") or 0)
        if clen <= 0:
            return None, "prazan body"
        _mx = int(max_bytes if max_bytes is not None else os.environ.get("GAMA_UPLOAD_MAX_BYTES", "26214400"))
        if clen > _mx:
            return None, "fajl prevelik (max %d B)" % _mx
        data = rfile.read(clen)
        msg_body = b"Content-Type: " + ct.encode("utf-8") + b"\r\n\r\n" + data
        msg = email.parser.BytesParser().parsebytes(msg_body)
        if not msg.is_multipart():
            return None, "nije multipart"
        fields = {}
        for part in msg.get_payload():
            cdisp = part.get("Content-Disposition") or ""
            name_match = re.search(r'name="([^"]+)"', cdisp)
            if not name_match:
                continue
            name = name_match.group(1)
            filename_match = re.search(r'filename="([^"]+)"', cdisp)
            if filename_match:
                filename = filename_match.group(1)
                file_data = part.get_payload(decode=True)
                fields[name] = {"filename": filename, "data": file_data, "content_type": part.get_content_type()}
            else:
                fields[name] = part.get_payload(decode=True).decode("utf-8", "replace")
        return fields, None
    except Exception as e:
        return None, str(e)


