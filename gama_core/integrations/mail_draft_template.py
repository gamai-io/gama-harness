"""Extracted from gama_harness (_mail_draft_template) into gama_core.integrations.mail_draft_template; live harness context resolved at call time."""


def _mail_draft_template(harness, cust, rec):
    """Deterministic template: greeting + 1 context sentence + 1 CTA + signature. No prices/deadlines."""
    h = harness
    name = (cust or {}).get("naziv") or ""
    ponuda_no = str((rec or {}).get("num") or "").strip()
    items = []
    try:
        for x in ((rec or {}).get("items") or [])[:3]:
            n = str(x.get("naziv") or x.get("code") or "").strip()
            if n:
                items.append(n)
    except Exception:
        items = []
    ctx = ""
    if ponuda_no and items:
        ctx = "Javljam se u vezi ponude %s (%s), koju smo pripremili%s." % (
            ponuda_no, ", ".join(items), (" za " + name) if name else "")
    elif ponuda_no:
        ctx = "Javljam se u vezi ponude %s, koju smo pripremili%s." % (
            ponuda_no, (" za " + name) if name else "")
    elif items:
        ctx = "Javljam se u vezi ponude sa stavkama %s, koju smo pripremili%s." % (
            ", ".join(items), (" za " + name) if name else "")
    elif name:
        ctx = "Javljam se u vezi naše prethodne komunikacije i ponude pripremljene za %s." % name
    else:
        ctx = "Javljam se u vezi naše prethodne komunikacije i pripremljene ponude."
    cta = "Zanima me da li ste imali priliku pregledati ponudu i da li imate dodatnih pitanja; ako želite, mogu poslati dopunu ili pojasniti detalje."
    body = "Poštovani,\n\n%s\n\n%s\n\nSrda\u010dan pozdrav,\nthe company" % (ctx, cta)
    if not name:
        body = body.replace("Postovani,", "Poštovani,", 1)
    return body

