"""Extracted from gama_harness (gama_send_mail); live harness context resolved at call time."""


def send_mail(harness, to, subject, body, attachments=None):
    h = harness
    os = h.os
    import smtplib, ssl
    from email.message import EmailMessage
    host = os.environ.get("GAMA_SMTP_HOST", "").strip()
    port = int(os.environ.get("GAMA_SMTP_PORT", "587") or 587)
    user = os.environ.get("GAMA_SMTP_USER", "").strip()
    pw = os.environ.get("GAMA_SMTP_PASS", "")
    sender = os.environ.get("GAMA_MAIL_FROM", user).strip()
    if not host or not sender:
        return {"ok": False, "err": "mail: configure GAMA_SMTP_HOST, GAMA_MAIL_FROM, GAMA_SMTP_USER, GAMA_SMTP_PASS"}
    try:
        msg = EmailMessage()
        msg["From"] = sender
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(str(body or ""))
        for p in (attachments or []):
            try:
                with open(p, "rb") as f:
                    msg.add_attachment(f.read(), maintype="application", subtype="octet-stream",
                                       filename=os.path.basename(p))
            except Exception:
                pass
        s = smtplib.SMTP(host, port, timeout=30)
        s.ehlo()
        if port != 25:
            s.starttls(context=ssl.create_default_context())
        if user and pw:
            s.login(user, pw)
        s.send_message(msg)
        s.quit()
        return {"ok": True, "to": to, "subject": subject}
    except Exception as e:
        return {"ok": False, "err": "mail: %s" % e}


