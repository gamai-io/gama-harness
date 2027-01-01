"""Extracted from gama_harness (wa_send_file) into gama_core.integrations.wa_send_file; live harness context resolved at call time."""


def wa_send_file(harness, path=None, number=None, caption=None):
    """WASEND_FILE_V1: send a file (PDF/image/doc) to WhatsApp via WAHA (default owner)."""
    h = harness
    CONFIG = h.CONFIG
    _FS_DENY_ABS = h._FS_DENY_ABS
    _find_local_file = h._find_local_file
    _fs_deny_name = h._fs_deny_name
    _pull_remote = h._pull_remote
    _wa_base = h._wa_base
    _wa_chatid = h._wa_chatid
    _wa_guard = h._wa_guard
    _wa_headers = h._wa_headers
    _wa_session = h._wa_session
    os = h.os
    requests = h.requests
    if requests is None:
        return {"ok": False, "err": "requests is not installed"}
    _p=_find_local_file(path); _p = None if (_p and (_fs_deny_name(_p) or any(_p == _a or _p.startswith(_a + "/") for _a in _FS_DENY_ABS))) else _p
    if not _p and path and (".pdf" in str(path).lower()):
        b=os.path.basename(str(path))
        _p=_pull_remote("remote1", "~/gama_offer/"+b)
    if not _p or not os.path.exists(_p):
        return {"ok": False, "err": "file not found: %s" % path, "hint": "daj punu putanju ili ime iz out/"}
    num = number or CONFIG.get("wa_owner") or ""
    ok, g = _wa_guard(num, None)
    if not ok:
        return {"ok": False, "err": g}
    try:
        import base64 as _b64, mimetypes as _mt
        data=_b64.b64encode(open(_p,"rb").read()).decode()
        fn=os.path.basename(_p)
        mt=_mt.guess_type(fn)[0] or "application/octet-stream"
        body={"session":_wa_session(),"chatId":_wa_chatid(num),
              "file":{"mimetype":mt,"filename":fn,"data":data}}
        if caption:
            body["caption"]=str(caption)
        r=requests.post(_wa_base()+"/api/sendFile", headers=_wa_headers(), json=body, timeout=120)
        if not r.ok:
            return {"ok": False, "err": "http %s %s" % (r.status_code, r.text[:200])}
        return {"ok": True, "to": _wa_chatid(num), "file": fn}
    except Exception as e:
        return {"ok": False, "err": "wa_send_file: %s" % str(e)[:200]}

