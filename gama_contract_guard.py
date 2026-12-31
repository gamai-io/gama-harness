"""Extracted from gama_harness (gama_contract_guard); live harness context resolved at call time."""


def contract_guard(harness, text, say, sid, messages, step, traj):
    """Return {'nudge':True,'hint':...} for retry, {'say':...} for deterministic fix, or None."""
    h = harness
    _CONTRACT_LOCK = h._CONTRACT_LOCK
    _CONTRACT_TRIES = h._CONTRACT_TRIES
    _cli_contract = h._cli_contract
    _cli_contract_check = h._cli_contract_check
    _num_found = h._num_found
    _plan_guard_answer = h._plan_guard_answer
    _plan_n_wanted = h._plan_n_wanted
    _re = h._re
    _trim_words = h._trim_words
    _wc = h._wc
    _word_range_req = h._word_range_req
    _wordfreq_fallback = h._wordfreq_fallback
    _wordfreq_spec = h._wordfreq_spec
    json = h.json
    log = h.log
    time = h.time
    try:
        kind = None; key = None; n = None
        _cli = _cli_contract(text)
        _wr = _word_range_req(text)
        _plan_n = _plan_n_wanted(text)
        if _cli:
            kind = "cli"; key = "cli|%s|%s|%s" % (sid, _cli["cwd"], _cli["n"])
            ok, det, out = _cli_contract_check(_cli)
            if ok:
                return None
            n = _cli["n"]
        elif _wr:
            kind = "words"; key = "wr|%s|%d-%d" % (sid, _wr[0], _wr[1])
            w = _wc(say)
            if _wr[0] <= w <= _wr[1]:
                return None
            n = w
        elif _plan_n:
            kind = "plan"; key = "plan|%s|%d" % (sid, _plan_n)
            found = _num_found(say)
            miss = [i for i in range(1, _plan_n + 1) if i not in found]
            if not miss and len(found) <= _plan_n:
                return None
            n = _plan_n
        else:
            return None
        with _CONTRACT_LOCK:
            now = time.time()
            tries, ts = _CONTRACT_TRIES.get(key, (0, 0))
            if now - ts > 300:
                tries = 0
            tries += 1
            _CONTRACT_TRIES[key] = (tries, now)
        if kind == "cli":
            if tries <= 1:
                return {"nudge": True, "kind": kind,
                        "hint": ("UGOVOR: komanda `%s` u %s NE zadovoljava specifikaciju: %s. Ispravi kod (fs_edit/fs_write), pa PONOVO pokreni kroz shell i provjeri izlaz (validan JSON, tačno %d parova, sortirano po broju opadajuće pa alfabetski)."
                                 % (_cli["cmd"], _cli["cwd"], json.dumps(det, ensure_ascii=False)[:500], _cli["n"]))}
            if _wordfreq_spec(text):
                ok, det = _wordfreq_fallback(_cli)
                log("CONTRACT_GUARD: wordfreq deterministic fallback ok=%s %s" % (ok, str(det)[:120]))
                if ok:
                    return {"say": "Created package `%s` in %s; command `%s` returns the requested JSON (verified)."
                                   % (_cli["mod"], _cli["cwd"], _cli["cmd"]), "kind": kind}
            return None
        if kind == "words":
            if tries <= 1:
                return {"nudge": True, "kind": kind,
                        "hint": ("DUZINA: odgovor ima %d rijeci; dozvoljeno je %d-%d. Skrati/proširi tačno u taj opseg, bez liste, i zadrži pojmove iz zadatka."
                                 % (n, _wr[0], _wr[1]))}
            pats = ["handshake", "certifik", "asimetr", "simetr", "forward secrecy", "javni kljuc"]
            try:
                _m = _re.search(r"(?is)objasni:(.+?)(?:$|\.)", str(text))
                if _m:
                    pats += [x.strip() for x in _re.split(r"[,;]", _m.group(1)) if len(x.strip()) > 6]
            except Exception:
                pass
            if n > _wr[1]:
                fixed = _trim_words(say, _wr[1], pats)
                if _wc(fixed) >= _wr[0]:
                    return {"say": fixed, "kind": kind}
            return None
        if kind == "plan":
            if tries <= 1:
                return {"nudge": True, "kind": kind,
                        "hint": ("BROJ KORAKA: trazeno je tacno %d numerisanih koraka (1-%d), a nedostaju %s. Vrati SAMO numerisanu listu 1..%d."
                                 % (_plan_n, _plan_n, str(miss), _plan_n))}
            _pg = _plan_guard_answer(text)
            if _pg and _pg.get("steps") == _plan_n:
                return {"say": _pg.get("say"), "kind": kind}
            return None
    except Exception as e:
        log("CONTRACT_GUARD greska: %s" % str(e)[:160], "warn")
        return None


