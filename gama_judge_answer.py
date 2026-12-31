"""Extracted from gama_harness (gama_judge_answer); live harness context resolved at call time."""


def judge_answer(harness, text, out, timeout=20):
    """JUDGE_V1: our 9B (mujo) scores the answer 0-10; suspicious ones are marked as unconfirmed.

    Called ONLY when the answer claims something (numbers >=3 digits or 'made/sent/done'),
    and never for deterministic shortcuts (math/db/file) — there the proof already exists.
    """
    h = harness
    _dec_available = h._dec_available
    _dec_note_fail = h._dec_note_fail
    _dec_note_ok = h._dec_note_ok
    _decision_url = h._decision_url
    _re = h._re
    json = h.json
    log = h.log
    os = h.os
    time = h.time
    urllib = h.urllib
    try:
        if not isinstance(out, dict) or not str(out.get("say") or "").strip():
            return out
        if str(os.environ.get("GAMA_JUDGE", "1")).strip().lower() in ("0", "false", "off", "no"):
            return out
        eng = str(out.get("engine") or out.get("fastpath") or "")
        if eng in ("math", "pct", "sql_count", "db", "file_io", "doc", "web", "memory", "deterministic", "vision"):
            return out
        say = str(out.get("say") or "")
        if len(say) < 80:
            return out
        if not (_re.search(r"\b\d{3,}\b", say) or _re.search(r"(?i)(napravio|napravljen|poslao|poslan|izvr[sš]io|"
                                                                r"provjereno|potvr[d\u0111]eno|zakazano|obrisano)", say)):
            return out
        ctx = ""
        try:
            _tr = out.get("trajectory") or []
            ctx = "\n".join("%s -> %s" % (str(t.get("tool")), str(t.get("out_tail") or t.get("err") or "")[:200])
                            for t in _tr[-5:] if isinstance(t, dict))
        except Exception:
            ctx = ""
        # JUDGE_BREAKER_V1 (2026-12-13): the judge lives on the same unavailable machine as the router;
        # skip the judge (the answer stays as it is, without a falsely added confirmation).
        if not _dec_available():
            return out
        body = json.dumps({"question": str(text)[:1200], "answer": say[:2000], "context": ctx[:1200]}).encode()
        r = urllib.request.Request(_decision_url() + "/judge", data=body,
                                   headers={"Content-Type": "application/json"})
        t0 = time.time()
        try:
            with urllib.request.urlopen(r, timeout=min(4.0, float(timeout or 4))) as x:
                d = json.loads(x.read().decode("utf-8", "replace"))
            _dec_note_ok()
        except Exception as _jex:
            _dec_note_fail("judge: " + str(_jex)[:60])
            log("JUDGE_V1 skip: %s" % str(_jex)[:100], "warn")
            return out
        if not d.get("ok"):
            return out
        sc = d.get("score")
        out["judge"] = {"score": sc, "verdict": d.get("verdict"), "razlog": str(d.get("razlog") or "")[:160],
                        "ms": int((time.time() - t0) * 1000), "model": "mujo-9b"}
        try:
            log("JUDGE_V1 score=%s verdict=%s eng=%s" % (sc, d.get("verdict"), eng))
        except Exception:
            pass
        if isinstance(sc, (int, float)) and sc <= 3:
            out["verified"] = False
            _v = out.get("verify") if isinstance(out.get("verify"), dict) else {}
            _v["judge"] = {"score": sc, "verdict": d.get("verdict"), "razlog": str(d.get("razlog") or "")[:160]}
            out["verify"] = _v
        if isinstance(sc, (int, float)) and sc <= 2:
            out["say"] = (say.rstrip() + "\n\n\u26a0\ufe0f Sudija (mujo-9b): %s (ocjena %s/10)."
                          % (str(d.get("razlog") or "nepotvrdjeno")[:160], sc))
    except Exception as _je:
        try:
            log("JUDGE_V1 skip: %s" % str(_je)[:100])
        except Exception:
            pass
    return out


