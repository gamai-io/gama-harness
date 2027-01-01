"""Extracted from gama_harness (_mail_draft_customer_term) into gama_core.integrations.mail_draft_customer_term; live harness context resolved at call time."""


def _mail_draft_customer_term(harness, text):
    """Extract the customer name from 'for ACME' / 'to customer ACME' / 'for customer ACME, without sending'."""
    h = harness
    re = h.re
    try:
        raw = re.sub(r"\s+", " ", str(text or "")).strip()
        m = re.search(r"\b(?:za|kupcu|kupca|kupac|komitentu|komitenta|firmu|firme)\b\s*[:\-]?\s*(.+)$", raw, re.I)
        if not m:
            return ""
        cand = m.group(1)
        cand = re.split(r"(?:,|;|\bbez\b|\bi\s+ne\b|\bne\s+[sš]alji\b|\bnemoj\b|\bpa\b|\bte\b)", cand, maxsplit=1, flags=re.I)[0]
        cand = re.sub(r"^(?:kupca|kupcu|kupac|komitenta|komitentu|firmu|firme)\s+", "", cand.strip(), flags=re.I)
        cand = re.sub(r"\b(molim|te|daj|napisi|napi\u0161i|nacrtaj|pripremi|follow[\s-]?up|mail|mejl|e-?mail|draft|sastavi)\b", " ", cand, flags=re.I)
        cand = re.sub(r"\s+", " ", cand).strip(" .,:;-\"'")
        if len(cand) < 2:
            return ""
        words = [w for w in cand.split(" ") if len(w) >= 2][:4]
        return " ".join(words)
    except Exception:
        return ""

