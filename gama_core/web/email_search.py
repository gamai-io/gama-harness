"""Read-only IMAP email search tool extracted from gama_harness (NATIVE_TOOLS_5_V1)."""
from __future__ import annotations
import json
import re as _re

from gama_text_utils import folda as _folda, otp_mask as _otp_mask


def nt5_plain(s):
    s = _re.sub(r"(?is)<(script|style).*?</\1>", " ", s or "")
    s = _re.sub(r"(?s)<[^>]+>", " ", s)
    s = _re.sub(r"&nbsp;?", " ", s)
    return _re.sub(r"\s+", " ", s).strip()


def nt5_hdr(v):
    try:
        import email.header as _eh
        return str(_eh.make_header(_eh.decode_header(v or "")))
    except Exception:
        return str(v or "")


def nt5_body_text(msg, maxchars=4000):
    try:
        if msg.is_multipart():
            for _part in msg.walk():
                if _part.get_content_type() == "text/plain" and "attachment" not in str(_part.get("Content-Disposition") or ""):
                    _p = _part.get_payload(decode=True) or b""
                    return _p.decode(_part.get_content_charset() or "utf-8", "replace")[:maxchars]
            for _part in msg.walk():
                if _part.get_content_type() == "text/html":
                    _p = _part.get_payload(decode=True) or b""
                    return nt5_plain(_p.decode(_part.get_content_charset() or "utf-8", "replace")[:maxchars * 2])
        else:
            _p = msg.get_payload(decode=True) or b""
            _txt = _p.decode(msg.get_content_charset() or "utf-8", "replace")
            return nt5_plain(_txt[:maxchars * 2]) if msg.get_content_type() == "text/html" else _txt[:maxchars]
    except Exception:
        return ""
    return ""


def nt5_email_search(args):
    """NATIVE_TOOLS_5_V1: READ-ONLY IMAP search (FROM/SUBJECT/BODY). Never sends."""
    import imaplib as _imaplib, email as _email, datetime as _dt
    _q = str(args.get("query") or "").strip()
    _folder = str(args.get("folder") or "INBOX").strip() or "INBOX"
    try:
        _limit = max(1, min(50, int(args.get("limit") or 10)))
    except Exception:
        _limit = 10
    try:
        _days = max(0, min(3650, int(args.get("since_days") if args.get("since_days") is not None else 30)))
    except Exception:
        _days = 30
    _unread = bool(args.get("unread_only"))
    try:
        with open("workspace/shared/mail_accounts.json", "r", encoding="utf-8") as _f:
            _accs = (json.load(_f) or {}).get("accounts") or []
    except Exception as _e:
        return {"ok": False, "err": "mail_accounts.json: %s" % str(_e)[:120]}

    def _pwd(_a):
        return _a.get("app_password") or _a.get("password") or ""

    _want = str(args.get("account") or "").strip().lower()
    _acc = None
    if _want:
        for _a in _accs:
            if _want in (str(_a.get("id") or "").lower(), str(_a.get("email") or "").lower()):
                _acc = _a
                break
        if _acc is None:
            return {"ok": False, "err": "unknown account: %s (available: %s)" % (
                _want, ", ".join(str(_a.get("id") or "") for _a in _accs)[:200])}
    else:
        for _a in _accs:
            if (_a.get("imap") or {}).get("host") and _pwd(_a):
                _acc = _a
                break
    if not _acc:
        return {"ok": False, "err": "no account with IMAP credentials"}
    if not _pwd(_acc):
        return {"ok": False, "err": "account %s has no password/app_password" % _acc.get("email")}
    _im = _acc.get("imap") or {}
    _M = None
    try:
        _M = _imaplib.IMAP4_SSL(_im.get("host") or "imap.gmail.com", int(_im.get("port") or 993), timeout=15)
        _M.login(_acc.get("email"), _pwd(_acc))
        _typ, _ = _M.select(_folder, readonly=True)
        if _typ != "OK":
            return {"ok": False, "err": "folder does not exist: %s" % _folder, "account": _acc.get("email")}
        _crit = []
        if _days > 0:
            _crit += ["SINCE", (_dt.date.today() - _dt.timedelta(days=_days)).strftime("%d-%b-%Y")]
        if _unread:
            _crit += ["UNSEEN"]
        _typ, _ids = _M.search(None, *(_crit or ["ALL"]))
        _idl = (_ids[0] if _ids else b"") or b""
        _idl = _idl.split()
        if not _idl:
            return {"ok": True, "account": _acc.get("email"), "folder": _folder,
                    "total_matched": 0, "scanned": 0, "results": []}
        _scan = _idl[-120:]
        _qfold = _folda(_q.lower()) if _q else ""
        # EMAIL_HEADERS_BATCH_V1: headerе po 40 id-eva u jednom FETCH-u (manje round-tripova)
        _hdr = []
        for _off in range(0, len(_scan), 40):
            _chunk = _scan[_off:_off + 40]
            try:
                _typ, _dd = _M.fetch(",".join(x.decode("ascii", "ignore") for x in _chunk),
                                     "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
            except Exception:
                _dd = []
            _j = 0
            while _j < len(_dd):
                _it = _dd[_j]
                _mid = ""
                _hb = b""
                if isinstance(_it, tuple):
                    _head = _it[0] if isinstance(_it[0], bytes) else b""
                    _mid = _head.split(b" ", 1)[0].decode("ascii", "ignore")
                    _hb = _it[1] if (len(_it) > 1 and isinstance(_it[1], bytes)) else b""
                    _j += 1
                elif isinstance(_it, bytes) and _it[:1].isdigit() and b"FETCH" in _it.upper():
                    _mid = _it.split(b" ", 1)[0].decode("ascii", "ignore")
                    _hb = _dd[_j + 1] if (_j + 1 < len(_dd) and isinstance(_dd[_j + 1], bytes)) else b""
                    _j += 2
                else:
                    _j += 1
                    continue
                if not _mid:
                    continue
                _msg = _email.message_from_bytes(_hb)
                _hdr.append((_mid, nt5_hdr(_msg.get("From"))[:160],
                             nt5_hdr(_msg.get("Subject"))[:220],
                             nt5_hdr(_msg.get("Date"))[:60]))
        _results = []
        _body_checks = 10
        for _mid, _from, _subj, _date in reversed(_hdr):
            if len(_results) >= _limit:
                break
            _hay = _folda(("%s %s" % (_from, _subj)).lower())
            _hit = (not _qfold) or (_qfold in _hay)
            _body = ""
            if (not _hit) and _body_checks > 0 and _qfold:
                _body_checks -= 1
                try:
                    try:
                        _typ, _bd = _M.fetch(_mid, "(BODY.PEEK[TEXT]<0.4000>)")
                    except Exception:
                        _typ, _bd = _M.fetch(_mid, "(BODY.PEEK[TEXT])")
                    _bmsg = _email.message_from_bytes(_bd[0][1])
                    _body = nt5_body_text(_bmsg, 4000)
                    _hit = _qfold in _folda(_body.lower())
                except Exception:
                    _body = ""
            if not _hit:
                continue
            _results.append({"date": _otp_mask(_date), "from": _otp_mask(_from), "subject": _otp_mask(_subj),
                             "snippet": _otp_mask(nt5_plain(_body)[:200] if _body else "")})
        return {"ok": True, "account": _acc.get("email"), "folder": _folder,
                "query": _q, "since_days": _days, "unread_only": _unread,
                "total_matched": len(_results), "scanned": len(_scan), "results": _results}
    except Exception as _e:
        return {"ok": False, "err": "IMAP: %s" % str(_e)[:180], "account": _acc.get("email"), "folder": _folder}
    finally:
        try:
            if _M is not None:
                _M.logout()
        except Exception:
            pass
