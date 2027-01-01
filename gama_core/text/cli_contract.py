"""Extracted from gama_harness (_cli_contract) into gama_core.text.cli_contract; live harness context resolved at call time."""


def _cli_contract(harness, text):
    """Extract from prompt the CONCRETE test example `python3 -m mod <absolute file> --top N` + 'ONLY valid JSON'."""
    h = harness
    _re = h._re
    os = h.os
    try:
        raw = str(text or "")
        m = _re.search(r"python3?\s+-m\s+([A-Za-z_]\w*)\s+(/\S+)\s+--top\s+(\d+)", raw)
        if not m:
            return None
        if not _re.search(r"(?i)(samo\s+validan\s+json|samo\s+json|only\s+json)", raw):
            return None
        mod, argv, n = m.group(1), m.group(2).rstrip(".,;:"), int(m.group(3))
        # CLI_CONTRACT_SAFE_V1 (security audit 19.12.2026): ne izvrsavati shell string;
        if mod in ("gama_harness", "gama_hooks", "gama_policy", "gama_sigil_guard",
                   "gama_permissions", "gama_auth", "gama_router2", "gama_cliagents",
                   "pytest", "unittest", "pip", "ensurepip", "timeit", "pdb",
                   "profile", "cProfile", "doctest", "venv", "__main__"):
            return None
        if not os.path.isabs(argv):
            return None
        _avr = os.path.realpath(argv)
        if not os.path.isfile(_avr):
            return None
        cands = []
        for p in _re.findall(r"(/[^\s`'\"),;:]+)", raw):
            p = p.rstrip(".,;:")
            d = p if os.path.isdir(p) else os.path.dirname(p)
            if d and os.path.isdir(d):
                cands.append(d)
        for d in sorted(set(cands), key=lambda x: -len(x)):
            _dr = os.path.realpath(d)
            if not (_avr == _dr or _avr.startswith(_dr + os.sep)):
                continue
            if os.path.isdir(os.path.join(d, mod)) or os.path.isfile(os.path.join(d, mod + ".py")):
                _args = ["python3", "-m", mod, _avr, "--top", str(n)]
                return {"mod": mod, "cwd": d, "n": n, "input": _avr,
                        "cmd": "python3 -m %s %s --top %d" % (mod, _avr, n), "args": _args}
        return None
    except Exception:
        return None

