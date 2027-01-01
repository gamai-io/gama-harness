"""Extracted from gama_harness (_continue_if_cut) into gama_core.runtime.continue_if_cut; live harness context resolved at call time."""


def _continue_if_cut(harness, text, say, sid=None):
    h = harness
    llm_chat = h.llm_chat
    log = h.log
    os = h.os
    try:
        if os.environ.get("GAMA_CONTINUATION", "0").strip().lower() in ("0", "false", "off", "no"):
            return say
        _s = str(say or "")
        if len(_s.split()) < 120:
            return _s
        _t = _s.rstrip()
        if not _t or _t[-1] in ".!?:;\"'`)]}":
            return _s
        _msgs = [{"role": "system",
                  "content": "Nastavi TAČNO od mjesta gdje je tekst stao. Ne ponavljaj nijednu riječ, ne dodaj uvod ni zaključak, samo dopuni do kraja misli."},
                 {"role": "user", "content": str(text or "")[:500]},
                 {"role": "assistant", "content": _s[-1200:]}]
        log("CONTINUE_IF_CUT_V1: pokusaj rijeci=%d zadnji='%s'" % (len(_s.split()), _t[-24:]))
        _r = llm_chat(_msgs, tools=None, timeout=60, temperature=0.2)
        _add = str((((_r or {}).get("message") or {}).get("content") or "")).strip()
        if not _add:
            log("CONTINUE_IF_CUT_V1: prazan nastavak (err=%s)" % str(((_r or {}).get("error") or _r))[:100])
        if _add and not _s.endswith(_add[:20]):
            log("CONTINUE_IF_CUT_V1: +%d rijeci" % len(_add.split()))
            return _s + " " + _add
    except Exception:
        pass
    return say

