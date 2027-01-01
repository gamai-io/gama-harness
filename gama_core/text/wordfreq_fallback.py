"""Extracted from gama_harness (_wordfreq_fallback) into gama_core.text.wordfreq_fallback; live harness context resolved at call time."""


def _wordfreq_fallback(harness, _c):
    """Deterministically correct package per the given specification (split non-alnum, lowercase, len>=2,
    count, sort (-count, word), top N, JSON only)."""
    h = harness
    _cli_contract_check = h._cli_contract_check
    io = h.io
    os = h.os
    try:
        d = os.path.join(_c["cwd"], _c["mod"])
        os.makedirs(d, exist_ok=True)
        io.open(os.path.join(d, "__init__.py"), "w", encoding="utf-8").write("from .core import top_words\\n")
        io.open(os.path.join(d, "core.py"), "w", encoding="utf-8").write(
            "import re\\nfrom collections import Counter\\n\\n\\n"
            "def top_words(text: str, n: int):\\n"
            "    words = [w.lower() for w in re.split(r\\\"[^0-9A-Za-z]+\\\", text) if len(w) >= 2]\\n"
            "    c = Counter(words)\\n"
            "    items = sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))[:int(n)]\\n"
            "    return [[w, k] for w, k in items]\\n")
        io.open(os.path.join(d, "__main__.py"), "w", encoding="utf-8").write(
            "import argparse, json\\nfrom .core import top_words\\n\\n"
            "ap = argparse.ArgumentParser()\\n"
            "ap.add_argument(\\\"file\\\")\\n"
            "ap.add_argument(\\\"--top\\\", type=int, default=10)\\n"
            "a = ap.parse_args()\\n"
            "print(json.dumps(top_words(open(a.file, encoding=\\\"utf-8\\\").read(), a.top)))\\n")
        ok, det, _out = _cli_contract_check(_c)
        return ok, det
    except Exception as e:
        return False, {"err": "%s: %s" % (type(e).__name__, e)}

