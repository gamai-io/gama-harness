"""gama_model_ids.py — MODEL_ID_SANE (izdvojeno iz monolita, SPLIT_PLAN faza 2).

Bez providers.json (npr. Crusoe) direktni API trazi 'deepseek-chat', ne 'deepseek/deepseek-chat'.
Kad provajderi postoje, prefiks ostaje (potreban za rutiranje).
"""


def sane_model(mid, has_providers=True):
    try:
        m = str(mid or "")
        if (not has_providers) and "/" in m:
            return m.split("/", 1)[1]
        return m
    except Exception:
        return str(mid or "")
