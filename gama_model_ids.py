"""gama_model_ids.py — MODEL_ID_SANE (extracted from the monolith, SPLIT_PLAN phase 2).

Without providers.json (e.g. Crusoe), the direct API expects 'deepseek-chat', not 'deepseek/deepseek-chat'.
When providers exist, the prefix remains (needed for routing).
"""


def sane_model(mid, has_providers=True):
    try:
        m = str(mid or "")
        if (not has_providers) and "/" in m:
            return m.split("/", 1)[1]
        return m
    except Exception:
        return str(mid or "")
