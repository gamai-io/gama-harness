"""Extracted from gama_harness (tool_mail_draft) into gama_core.tools.tool_mail_draft; live harness context resolved at call time."""


def tool_mail_draft(harness, args):
    """NATIVE mail_draft: create a .md/.eml draft (without sending). body optional; otherwise from the last offer."""
    h = harness
    _cur_sid_now = h._cur_sid_now
    _mail_draft_kupac = h._mail_draft_kupac
    _mail_draft_polish = h._mail_draft_polish
    _mail_draft_template = h._mail_draft_template
    _mail_draft_write_files = h._mail_draft_write_files
    _ponuda_last_get = h._ponuda_last_get
    _u8 = h._u8
    log = h.log
    try:
        a = args if isinstance(args, dict) else {}
        sid = a.get("sid") or _cur_sid_now()
        rec = _ponuda_last_get(sid) or {}
        cust = None
        term = str(a.get("kupac") or a.get("customer") or "").strip()
        if term:
            cust = _mail_draft_kupac(term)
        if not cust and rec:
            cust = rec.get("kupac") or None
        body = str(a.get("body") or a.get("text") or "").strip()
        if not body:
            body = _mail_draft_polish(_u8(_mail_draft_template(cust, rec)))
        md, eml, subj = _mail_draft_write_files(cust, rec, body, a.get("subject"), a.get("to"))
        if not md:
            return {"ok": False, "err": "cannot write draft to out/", "sent": False, "no_send": True}
        return {"ok": True, "sent": False, "no_send": True, "mail_draft": True,
                "subject": subj, "body": body, "md": md, "eml": eml, "file": eml or md,
                "files": [x for x in (eml, md) if x],
                "kupac": ((cust or {}).get("naziv") or ""),
                "trajectory": [{"tool": "mail_draft", "args": {"kupac": term, "sid": sid}, "ok": True}]}
    except Exception as _e:
        log("mail_draft tool greska: %s" % str(_e)[:140])
        return {"ok": False, "err": str(_e)[:160], "sent": False, "no_send": True}

