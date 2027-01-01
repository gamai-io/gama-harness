"""Extracted from gama_harness (_mail_draft_write_files) into gama_core.integrations.mail_draft_write_files; live harness context resolved at call time."""


def _mail_draft_write_files(harness, cust, rec, body, subject=None, to=None):
    """MAIL_DRAFT_FILES_V1: write the draft to out/ as .md AND .eml — NEVER SMTP, NEVER send."""
    h = harness
    DATA_DIR = h.DATA_DIR
    log = h.log
    os = h.os
    time = h.time
    try:
        _out = os.path.join(DATA_DIR, "out")
        os.makedirs(_out, exist_ok=True)
        _ts = time.strftime("%Y%m%d_%H%M%S")
        _base = os.path.join(_out, "mail_draft_%s" % _ts)
        _md = _base + ".md"
        _eml = _base + ".eml"
        _name = str((cust or {}).get("naziv") or "").strip()
        _subj = subject or ("Follow-up%s — %s" % ((" — " + _name) if _name else "", os.environ.get("GAMA_COMPANY_NAME", "GAMA Harness")))
        with open(_md, "w", encoding="utf-8") as _f:
            _f.write("# %s\n\nTo: %s\nCustomer: %s\n\n%s\n" % (_subj, to or "", _name or "-", body))
        try:
            from email.message import EmailMessage as _EM
            _m = _EM()
            _m["Subject"] = _subj
            _m["From"] = os.environ.get("GAMA_MAIL_FROM", "noreply@localhost")
            if to:
                _m["To"] = to
            _m["X-GAMA-Draft"] = "1"
            _m.set_content(body)
            with open(_eml, "wb") as _f:
                _f.write(_m.as_bytes())
        except Exception:
            _eml = ""
        return (_md, _eml, _subj)
    except Exception as _e:
        log("MAIL_DRAFT_FILES_V1 greska: %s" % str(_e)[:140])
        return ("", "", "")

