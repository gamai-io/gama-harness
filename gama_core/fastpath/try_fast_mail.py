"""Extracted from gama_harness (gama_try_fast_mail); live harness context resolved at call time."""


def try_fast_mail(harness, text):
    """MAIL_FAST_V1 (20.10.2026): 'last N mails/emails (from X)' -> IMAP directly (no LLM and no MCP)."""
    h = harness
    WORKDIR = h.WORKDIR
    _biz_fp_allowed = h._biz_fp_allowed
    _folda = h._folda
    _otp_mask = h._otp_mask
    _re = h._re
    json = h.json
    log = h.log
    os = h.os
    if not _biz_fp_allowed():  # GAMA_PROFILE_V1
        return None
    try:
        _t = str(text or "")
        _tf = _folda(_t.lower())
        if _re.search(r"(follow[\s-]?up|nacrt|nacrtaj|pripremi|napi[sš]i|draft|sastavi)", _tf):
            if not _re.search(r"(pretra[zž]i\s+mail|inbox|sandu[cč]e|provjeri\s+po[sš]tu|prika[zž]i\s+inbox|izlistaj\s+inbox)", _tf):
                return None
        _m = _re.search(r"\b(?:zadnjih|posljednjih|zadnja|zadnje|last)\s+(\d{1,2})\s*(?:mail|mejl|e-?mail)", _t, _re.I)
        if not _m:
            if not (_re.search(r"\b(prika[zž]i|prikazi|izlistaj|lista|pregledaj|provjeri|otvori)\b", _t, _re.I)
                    and _re.search(r"\b(inbox|sandu[cč]e|po[sš]t[au]|mailov\w*)\b", _t, _re.I)):
                return None
        if "@" in _t:
            return None
        _n = int(_m.group(1)) if _m else 5
        _n = max(1, min(_n, 20))
        _low = _t.lower()
        _id = "default"
        import imaplib as _imaplib, email as _email, json as _json
        from email.header import decode_header as _dh, make_header as _mh
        _d = json.load(open(os.environ.get("GAMA_MAIL_ACCOUNTS", os.path.join(WORKDIR, "shared", "mail_accounts.json")), encoding="utf-8"))
        _acc = None
        for _a in (_d.get("accounts") or []):
            if _a.get("id") == _id:
                _acc = _a
                break
        if not _acc:
            return None
        _pwd = _acc.get("app_password") or _acc.get("password") or ""
        if not _pwd:
            return None
        _im = _acc.get("imap") or {}
        _M = _imaplib.IMAP4_SSL(_im.get("host") or "example.com", int(_im.get("port") or 993), timeout=12)
        _M.login(_acc.get("email"), _pwd)
        _M.select("INBOX", readonly=True)
        _ids = _M.search(None, "ALL")[1][0].split()[-_n:]
        _rows = []
        for _i in reversed(_ids):
            try:
                _tp, _dd = _M.fetch(_i, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
                _msg = _email.message_from_bytes(_dd[0][1])

                def _dec(_v):
                    try:
                        return str(_mh(_dh(_v or "")))
                    except Exception:
                        return _v or ""
                _rows.append("- %s | %s | %s" % (_dec(_msg.get("Date"))[:25], _dec(_msg.get("From"))[:38], _dec(_msg.get("Subject"))[:70]))
            except Exception:
                continue
        try:
            _M.logout()
        except Exception:
            pass
        if not _rows:
            return {"ok": True, "say": "No emails in mailbox %s." % _acc.get("email"), "steps": 1, "fastpath": "mail"}
        return {"ok": True, "say": _otp_mask("Zadnjih %d mailova (%s):\n%s" % (len(_rows), _acc.get("email"), "\n".join(_rows))), "steps": 1, "fastpath": "mail"}
    except Exception as _me:
        log("try_fast_mail greska: %s" % str(_me)[:120])
        return None


