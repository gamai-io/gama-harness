"""Extracted from gama_harness (_risk_shadow_v2) into gama_core.validation.risk_shadow_v2; live harness context resolved at call time."""


def _risk_shadow_v2(harness, text, sid=''):
    """RISK_SHADOW_V2: measures v2 risk and logs only high risk; does NOT change the decision."""
    h = harness
    CONFIG = h.CONFIG
    _RISK_SHADOW_T1 = h._RISK_SHADOW_T1
    _RISK_SHADOW_T2 = h._RISK_SHADOW_T2
    hashlib = h.hashlib
    json = h.json
    os = h.os
    re = h.re
    time = h.time
    try:
        if str(os.environ.get('GAMA_RISK_SHADOW', '1')).strip().lower() in ('0', 'false', 'no', 'off'):
            return None
        if h._RISK_SHADOW_T1_RE is None:
            h._RISK_SHADOW_T1_RE = [re.compile(x, re.I) for x in _RISK_SHADOW_T1]
            h._RISK_SHADOW_T2_RE = [re.compile(x, re.I) for x in _RISK_SHADOW_T2]
        t = str(text or '')
        c1 = sum((1 for rx in h._RISK_SHADOW_T1_RE if rx.search(t)))
        c2 = sum((1 for rx in h._RISK_SHADOW_T2_RE if rx.search(t)))
        risk = 0.9 if c1 else 0.7 if c2 else 0.0
        if risk < 0.7 and str(os.environ.get('GAMA_RISK_SHADOW_ALL', '0')).strip().lower() not in ('1', 'true', 'yes', 'on'):
            return None
        rec = {'ts': int(time.time()), 'risk': risk, 'would_block': bool(risk >= 0.85), 't1': c1, 't2': c2, 'chars': len(t), 'sha16': hashlib.sha256(t.encode('utf-8', 'replace')).hexdigest()[:16], 'sid': str(sid or '')[:64], 'model': str(CONFIG.get('model') or '')}
        try:
            os.makedirs('workspace/out', exist_ok=True)
            with open('workspace/out/risk_shadow.jsonl', 'a', encoding='utf-8') as f:
                f.write(json.dumps(rec, ensure_ascii=False) + '\n')
        except Exception:
            pass
        return rec
    except Exception:
        return None
