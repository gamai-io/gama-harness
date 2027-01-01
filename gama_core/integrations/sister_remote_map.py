"""Extracted from gama_harness (_sister_remote_map) into gama_core.integrations.sister_remote_map; live harness context resolved at call time."""


def _sister_remote_map(harness):
    """SISTER_REMOTE_V1: GAMA_SISTER_REMOTE='claude=http://host:7125|TOKEN,codex=http://host:7125|TOKEN'."""
    h = harness
    os = h.os
    out = {}
    try:
        raw = str(os.environ.get("GAMA_SISTER_REMOTE") or "").strip()
        if not raw:
            return out
        for part in raw.split(","):
            part = part.strip()
            if not part or "=" not in part:
                continue
            nm, rest = part.split("=", 1)
            url, _sep, tok = rest.partition("|")
            out[nm.strip().lower()] = (url.strip(), tok.strip())
    except Exception:
        return {}
    return out

