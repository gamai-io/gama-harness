# -*- coding: utf-8 -*-
"""UNCERTAINTY_GATE_V1 (2026-12-04, from COGNITION_VS_AGENT.md #7: "I know that I don't know").

Problem: the agent keeps wandering when:
  - there is no evidence (no test, no command output)
  - there is a CONTRADICTION (claims X, but tool output says the opposite)
  - it repeats the same failure 2+ times
  - it doesn't understand where it is (hasn't read a single file before editing)

This is not an LLM — these are deterministic signals. It is returned to the agent as an explicit "YOU DON'T KNOW, do it here":
  "unclear: <signal>. Don't claim anything without evidence; either verify or ask."

API:
    signals(traj, text="", ok=None) -> [{"kind":..., "detail":...}]
    verdict(traj, text="", ok=None) -> {"level": "ok|weak|bad", "signals":[...], "say": "..."}
"""
import re

_TESTISH = re.compile(r"(pytest|go\s+test|cargo\s+test|npm\s+(?:run\s+)?test|yarn\s+test|pnpm\s+test|"
                      r"jest|vitest|unittest|tox|nox|node\s+--test|node\s+\S*test\S*\.(?:js|mjs|cjs)|"
                      r"(?:ba)?sh\s+\S*test\S*\.sh|python3?\s+\S*test\S*\.py|make\s+test)", re.I)
_CLAIM = re.compile(r"(rije[sš]eno|popravljeno|gotovo|rad[ií]|ispravljeno|fixed|done|works)", re.I)
_CLAIM_DONE = re.compile(r"(rije[sš]eno|popravljeno|gotovo|ispravljeno|fixed|done|zavr[sš]en[o]?|urad[ií]o\s+sam)", re.I)
_NEG = re.compile(r"(nije?\s+(radi|radilo|prosl|prolazi)|fail|error|traceback|pad\w*|ne\s+prolazi)", re.I)
_READ = re.compile(r"^fs_(read|grep|glob)$|^read_text$|^repomap$", re.I)
# make_pdf/mail_draft have their own check and must not trigger UNCERTAINTY CONTINUATION.
_EDIT = re.compile(r"^(fs_edit|fs_write|multi_file_edit|apply_patch|file_put|write_file|str_replace)$")


def _txt(t):
    r = t.get("result") or {}
    if isinstance(r, dict):
        return " ".join(str(r.get(k) or "") for k in ("out", "stdout", "err", "say", "detail", "message"))
    return str(r)


def signals(traj, text="", ok=None):
    tr = [t for t in (traj or []) if isinstance(t, dict)]
    sig = []
    edits = [i for i, t in enumerate(tr) if _EDIT.match(str(t.get("tool") or "")) and t.get("ok") is not False]
    # UNCERTAINTY_TESTRUN_V1 (2026-12-16): `test_run`/`python3 -c` with an assertion is evidence;
    def _cmd(t):
        a = t.get("args") or {}
        return str(a.get("cmd") or a.get("command") or "")
    _READISH = re.compile(r"(?i)(^|\s)(cat|head|tail|grep|rg|sed\s+-n|awk|wc|ls|stat|file)\s")
    tests = [i for i, t in enumerate(tr)
             if _TESTISH.search(_cmd(t)) or str(t.get("tool") or "") == "test_run"
             or re.search(r"python3?\s+-c\b", _cmd(t))]
    reads = [i for i, t in enumerate(tr)
             if _READ.search(str(t.get("tool") or ""))
             or (str(t.get("tool") or "") in ("run", "shell") and _READISH.search(_cmd(t)) and t.get("ok"))]
    if edits and not reads:
        sig.append({"kind": "edit_without_read",
                    "detail": "izmijenio si kod a da nisi procitao ni jedan fajl (grep/read)"})
    # KOD fajlove; .txt/.json/.md/.csv nemaju test i ne smiju rusiti verified.
    _CODE_EXT = (".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java",
                 ".c", ".h", ".cpp", ".cs", ".rb", ".php", ".sh", ".sql")
    _ed_paths = []
    for i in edits:
        a = tr[i].get("args") or {}
        pp = str(a.get("path") or a.get("file") or "")
        if pp:
            _ed_paths.append(pp.lower())
    _code_edit = (not _ed_paths) or any(p.endswith(_CODE_EXT) for p in _ed_paths)
    if _code_edit and edits and (not tests or max(tests) < max(edits)):
        sig.append({"kind": "edit_without_test",
                    "detail": "nema testa POSLIJE zadnje izmjene — ne znas da li radi"})
    say = str((tr[-1].get("say") if tr else "") or "")
    if _CLAIM.search(say):
        for t in reversed(tr):
            tx = _txt(t)
            if _NEG.search(tx):
                sig.append({"kind": "claim_vs_output",
                            "detail": "tvrdio si 'riješeno' ali izlaz alata ima gresku (%s)" % tx.strip()[:60]})
                break
    # 4) isti fail 2x (vrti se)
    fails = [1 for t in tr if t.get("ok") is False]
    if len(fails) >= 4 and len(tr) > 0 and (len(fails) / float(len(tr))) > 0.6:
        sig.append({"kind": "repeated_failure",
                    "detail": "%d od %d akcija je palo — pristup ne radi" % (len(fails), len(tr))})
    _tx0 = str(text or "")
    if not tr and _CLAIM_DONE.search(_tx0) and not re.search(r"(?i)\b(kako|zasto|zašto|šta|sta|koji|gdje|gde|da\s+li|li)\b", _tx0):
        sig.append({"kind": "no_evidence", "detail": "tvrdnja bez ijedne akcije"})
    return sig


def verdict(traj, text="", ok=None):
    s = signals(traj, text=text, ok=ok)
    if not s:
        return {"level": "ok", "signals": [], "say": ""}
    bad = [x for x in s if x["kind"] in ("claim_vs_output", "no_evidence", "edit_without_test")]
    level = "bad" if bad else "weak"
    return {"level": level, "signals": s,
            "say": "NE ZNAS DOVOLJNO: " + "; ".join(x["detail"] for x in s[:3]) +
                   ". Ne tvrdi ishod bez dokaza — ili provjeri (test/grep/read) ili reci tacno sto ti fali."}
