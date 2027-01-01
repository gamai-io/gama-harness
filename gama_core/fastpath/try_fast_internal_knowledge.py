"""Extracted from gama_harness (gama_try_fast_internal_knowledge); live harness context resolved at call time."""


def try_fast_internal_knowledge(harness, text):
    """KNOWLEDGE_FAST_V1 (2026-11-26): 'what is/where is <internal term> used' -> 1x memory_search + 1 LLM,
    without wandering through hc/run/fs (previously 152 s). Does not touch actions ('make/run/fix')."""
    h = harness
    _GAMAOS_DIR = h._GAMAOS_DIR
    _brain_hdr = h._brain_hdr
    _brain_url = h._brain_url
    _folda = h._folda
    _re = h._re
    _sane_model = h._sane_model
    llm_chat = h.llm_chat
    os = h.os
    requests = h.requests
    try:
        t = str(text or "").strip()
        if not (6 <= len(t) <= 400):
            return None
        _tl = _folda(t.lower())
        if _re.search(r"(?i)\b(napravi|napisi|napi[sš]i|kreiraj|pokreni|popravi|refaktor|deploy|instaliraj|posalji|obrisi|izbrisi)\b", _tl):
            return None
        # KNOWLEDGE_LOCAL_PATH_GUARD_V1 (2026-12-15, live audit): "/tmp/harness_chat_probe/tax.py
        if _re.search(r"(?i)(https?://|(?:^|\s)(?:/[\w.\-/]+|~/[\w.\-/]+)|\.(?:py|js|ts|tsx|jsx|json|md|txt|csv|sql|sh|html|css|ya?ml|toml)\b)", t):
            return None
        if _re.search(r"(?i)\b(procitaj|pro\u010ditaj|citaj|\u010ditaj|otvori|fajl\w*|datotek\w*|file\w*|repo\w*|"
                      r"kod\w*|skript\w*|pytest\w*|test\w*|pokreni\w*|izvrsi\w*|izvr\u0161i\w*|provjeri\w*|"
                      r"dijagnost\w*|bug\w*|gre[s\u0161]k\w*|linij\w*|funkcij\w*|modul\w*)\b", _tl):
            return None
        _internal = bool(_re.search(r"(?i)(sigil|harness|gamacode|local|mandate|proofgate|tripwire|polymorph|"
                                    r"nodev4|k3s|firecracker|memory|gama brain|brain_|\bbrain\b(?!.{0,20}(covek|human|mozak))|"
                                    r"skill ?router|flashpath|fastpath|"
                                    r"opencode|local-model|local-9b|gama8b|gama ?8b)", _tl)) \
            and not _re.search(r"(?i)(mozak\s+covek|mozak\s+\u010dovjek|human\s+brain|ljudski\s+mozak)", _tl)
        _qform = bool(_re.search(r"(?i)(sta je|šta je|kako radi|gde se koristi|gdje se koristi|jel radi|radi li|"
                                 r"objasni|ko je|koji je|what is)", _tl))
        if not (_internal and _qform):
            return None
        _hits = []
        try:
            _r = requests.get(_brain_url() + "/search", headers=_brain_hdr(),
                              params={"q": t[:200], "k": 5}, timeout=15)
            for _h in ((_r.json() or {}).get("hits") or [])[:5]:
                _tx = str(_h.get("text") or _h.get("snippet") or "").strip()
                if _tx:
                    _hits.append(_tx[:400])
        except Exception:
            pass
        if len(_hits) < 3:
            try:
                import subprocess as _spk
                _term = None
                for _cand in ("sigil", "harness", "local", "nodev4", "firecracker", "k3s", "proofgate", "tripwire", "polymorph", "gamacode"):
                    if _cand in _tl:
                        _term = _cand
                        break
                if _term:
                    # KNOWLEDGE_GREP_FAST_V1: prvo mali, ciljani direktoriji (brze i pod opterecenjem)
                    _dirs = ["workspace/docs", "workspace/gama_dsc", "workspace"]
                    _g = None
                    for _d in _dirs:
                        try:
                            _g = _spk.run(["grep", "-ril", "--include=*.py", "--include=*.md", "-m", "3", _term, _d],
                                          capture_output=True, text=True, timeout=8)
                            if (_g.stdout or "").strip():
                                break
                        except Exception:
                            _g = None
                    if _g is None:
                        _g = _spk.run(["grep", "-ril", _term, _GAMAOS_DIR], capture_output=True, text=True, timeout=10)
                    _files = [x for x in (_g.stdout or "").splitlines() if x][:5]
                    if _files:
                        _hits.append("Fajlovi koji pominju '%s':\n" % _term + "\n".join(_files))
                        # read the first 30 lines of the best file (evidence without wandering)
                        try:
                            _head = "".join(open(_files[0], encoding="utf-8", errors="replace").readlines()[:30])
                            if _head.strip():
                                _hits.append("Sadrzaj %s (prvih 30 linija):\n%s" % (_files[0], _head[:1200]))
                        except Exception:
                            pass
            except Exception:
                pass
        _ctx = ("\n---\n".join(_hits))[:2500] if _hits else ""
        _sys = ("Odgovori kratko i tacno o NASEM sistemu. Koristi SAMO dati kontekst; ako u kontekstu nema, "
                "reci 'nemam taj podatak'. Bez izmisljanja brojeva.")
        _msg = [{"role": "system", "content": _sys},
                {"role": "user", "content": ("PITANJE: " + t + "\n\nKONTEKST IZ MEMORIJE:\n" + (_ctx or "(nema pogodaka)"))}]
        _llm = llm_chat(_msg, tools=None, timeout=35, temperature=0.2,
                        model=_sane_model(os.environ.get("GAMA_EXPLAIN_MODEL") or "deepseek/deepseek-flash"))
        _say = ((_llm or {}).get("message") or {}).get("content") or ""
        if not str(_say).strip():
            return None
        return {"ok": True, "say": str(_say).strip()[:2500], "steps": 1, "engine": "knowledge",
                "fastpath": "knowledge",
                "evidence_sources": [{"tool": "memory_search", "ref": "brain:%d" % len(_hits)}] if _hits else [],
                "trajectory": [{"tool": "memory_search", "ok": True}]}
    except Exception:
        return None


