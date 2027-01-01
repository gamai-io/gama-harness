"""Extracted from gama_harness (load_providers) into gama_core.llm.load_providers; live harness context resolved at call time."""


def load_providers(harness):
    h = harness
    DATA_DIR = h.DATA_DIR
    json = h.json
    os = h.os
    try:
        p = os.path.join(DATA_DIR, 'providers.json')
        if os.path.exists(p):
            data = json.load(open(p, encoding='utf-8-sig'))
            if isinstance(data, list) and data:
                h.PROVIDERS = [x for x in data if isinstance(x, dict) and x.get('base') and x.get('model')]
    except Exception:
        h.PROVIDERS = []
    return h.PROVIDERS
