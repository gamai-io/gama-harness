"""Extracted from gama_harness (_mail_draft_polish) into gama_core.integrations.mail_draft_polish; live harness context resolved at call time."""


def _mail_draft_polish(harness, body):
    """Neat: capital letter after the greeting + signature on its own line."""
    h = harness
    _re = h._re
    try:
        b = str(body or "").strip()
        b = _re.sub(r"(Poštovani,\s*\n\s*\n)([a-zčćžšđ])",
                    lambda m: m.group(1) + m.group(2).upper(), b)
        b = _re.sub(r"Srdačan pozdrav,\s*the company", "Best regards", b)
        b = _re.sub(r"\n{3,}", "\n\n", b).strip()
        return b
    except Exception:
        return str(body or "").strip()

