"""Extracted from gama_harness (try_fast_codegen) into gama_core.fastpath.try_fast_codegen; live harness context resolved at call time."""


def try_fast_codegen(harness, text):
    h = harness
    _TL_FAST = h._TL_FAST
    _codegen_should = h._codegen_should
    _re = h._re
    llm_chat = h.llm_chat
    os = h.os
    time = h.time
    if str(os.environ.get('GAMA_FAST_CODEGEN', '1')).strip().lower() not in ('1', 'true', 'on', 'yes'):
        return None
    "CODEGEN_FAST_V1 (2026-11-18): 'napisi funkciju X' -> JEDAN LLM poziv + lokalni\n    self-test (python3 -I u /tmp), bez 70-tool agent loopa. Fallback None."
    try:
        if getattr(_TL_FAST, 'off', None) not in (None, False, 0):
            return None
        t = str(text or '').strip()
        if not _codegen_should(t):
            return None
        if h._CODEGEN_CALLS > 40:
            return None
        h._CODEGEN_CALLS += 1
        _msg = [{'role': 'system', 'content': "Ti si Python inzenjer. Vrati SAMO izvrsni Python kod, bez markdown ograda i bez objasnjenja. Kod mora imati kratki self-test u 'if __name__ == '__main__':'. Koristi samo standardnu biblioteku."}, {'role': 'user', 'content': t}]
        _r = llm_chat(_msg, tools=None, timeout=40, temperature=0.0)
        _code = ((_r or {}).get('message') or {}).get('content') or ''
        _code = _re.sub('^```[a-zA-Z0-9]*\\s*', '', _code.strip())
        _code = _re.sub('\\s*```$', '', _code).strip()
        if 'def ' not in _code and 'class ' not in _code or len(_code) < 40:
            return None
        import subprocess
        _dir = '/tmp'
        os.makedirs(_dir, exist_ok=True)
        _fp = os.path.join(_dir, 'codegen_%d.py' % int(time.time()))
        with open(_fp, 'w', encoding='utf-8') as _f:
            _f.write(_code[:20000])
        try:
            _p = subprocess.run(['python3', '-I', _fp], capture_output=True, text=True, timeout=15, cwd=_dir)
            _rc = int(_p.returncode)
            _out = (_p.stdout or '')[-1500:]
            _err = (_p.stderr or '')[-600:]
        except Exception as _e:
            _rc, _out, _err = (-1, '', str(_e)[:200])
        _say = '```python\n%s\n```' % _code[-4000:]
        _say += '\n\nSelf-test: rc=%s' % _rc
        if _out.strip():
            _say += '\n```\n%s\n```' % _out.strip()
        if _rc != 0 and _err.strip():
            _say += '\nGreska:\n```\n%s\n```' % _err.strip()
        return {'ok': _rc == 0, 'say': _say, 'steps': 1, 'engine': 'codegen', 'file': _fp, 'trajectory': [{'tool': 'codegen', 'args': {'file': _fp}, 'ok': _rc == 0}]}
    except Exception:
        return None
