"""Extracted from gama_harness (_fix_typos) into gama_core.text.fix_typos; live harness context resolved at call time."""


def _fix_typos(harness, t):
    """Fuzzy-correct obvious typos into known words (no LLM)."""
    h = harness
    _TYPO_VOCAB = h._TYPO_VOCAB
    try:
        import difflib as _df
        out = []
        for w in str(t).split():
            core = w.strip('.,!?;:()[]"\'')
            if len(core) >= 5 and core.isalpha() and core.lower() not in ("kupca", "kupcu", "kupcem", "kupcima"):
                m = _df.get_close_matches(core.lower(), _TYPO_VOCAB, n=1,
                                          cutoff=(0.82 if len(core) < 8 else 0.72))
                _DESTR = {"obrisi", "izbrisi", "brisi", "ukloni", "delete", "remove", "drop",
                          "truncate", "format", "resetuj", "restartuj", "uninstall", "kill"}
                if m and m[0] in _DESTR and core.lower() not in _DESTR:
                    m = None
                if m and m[0] != core.lower() and m[0][0] == core.lower()[0] and m[0][-1] == core.lower()[-1]:
                    out.append(w.replace(core, m[0]))
                    continue
            out.append(w)
        return " ".join(out)
    except Exception:
        return t

