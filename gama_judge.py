# -*- coding: utf-8 -*-
"""JUDGE_GATE_V1 (2026-12-04, iz DEFINITION_OF_DONE.md K1).

Problem: nas najveci uzrok promasaja (51%) je **djelimicna ispravka** — agent popravi SIMPTOM
(na mjestu gdje test puca) a ne KORIJEN (uzrok). Deterministicki gate-ovi to ne vide: test je zelen.

Rjesenje: poslije zelenog testa, **drugi model** procita issue + diff i vrati JSON verdict:
  {"complete": bool, "missing": "<sto konkretno nedostaje>", "root_cause": bool}

Sigurnost (mitigacija rizika iz literature — judge moze lazno odbiti dobar fix):
  - default = WARN + JEDAN re-prompt (nikad hard-fail)
  - ako judge vrati nevalidan JSON -> nema blokade (fail-open)
  - diff se salje skracen (<=6000 znakova), bez test fajlova

API:
    judge(issue, diff, files_used, call=None, timeout=60) -> dict
      {"ok": True, "complete": bool, "missing": str, "root_cause": bool, "model": str}
      {"ok": False, "err": str}
    build_prompt(issue, diff, files_used) -> str
    parse_verdict(text) -> dict|None
"""
import json
import os
import re

SYS = ("Ti si STROG reviewer koda. Dobijas ISSUE i DIFF (nasa izmjena). Odgovori SAMO JSON-om:\n"
       '{"complete": true|false, "root_cause": true|false, "missing": "kratko sta konkretno nedostaje"}\n\n'
       "PROVJERA 1 — PONASANJE: iz issue-a izvuci TACNO ocekivano ponasanje (npr. 'str(x) mora biti repr oblik "
       "'<...>'', 'test X mora vratiti Y', 'funkcija F ne smije postojati'). Pa pitaj: da li diff proizvodi "
       "BAS TO ponasanje? Ako diff dodaje ponasanje koje issue trazi da NE postoji, ili mijenja izlaz u "
       "suprotnom smjeru — complete=false.\n"
       "PROVJERA 2 — UZROK: diff mora dirati UZROK (funkciju/liniju koja proizvodi pogresno ponasanje), "
       "ne samo mjesto gdje se pojavljuje.\n"
       "PROVJERA 3 — MASKIRANJE: try/except:pass, return None stub, pytest.skip, brisanje assert-a = complete=false.\n"
       "Ako diff nema dovoljno konteksta da dokazes da je ispravan — complete=false i u 'missing' reci sta provjeriti.\n"
       "Ne budi ljubazan; trazi DOKAZ.")


def _code_context(repo, files_used, added_or_removed, max_lines=60, max_files=3):
    """JUDGE_CONTEXT_V1: sudija mora vidjeti KONTEKST (klasa, okolne linije, ocekivani izlaz),
    inace presudi na osnovu oblika diffa (mjereno: los diff na 5413 dobio 'complete=true')."""
    out = []
    if not repo:
        return ""
    seen = set()
    for f in list(files_used or [])[:max_files]:
        p = os.path.join(repo, str(f))
        if not os.path.isfile(p):
            continue
        try:
            lines = open(p, encoding="utf-8", errors="replace").read().splitlines()
        except OSError:
            continue
        # nadji gdje se pojavljuje bilo koja dodana/uklonjena linija (po tekstu)
        hits = []
        _lows = [ln.strip() for ln in lines]
        _seqs = [str(x) for x in added_or_removed[:40] if len(str(x).strip()) >= 6]
        # niz 3+ uzastopnih linija (signature) => tacno mjesto; inace pojedinacne linije
        for _k in range(len(_seqs) - 2):
            _pats = [_seqs[_k].strip(), _seqs[_k + 1].strip(), _seqs[_k + 2].strip()]
            for i in range(len(_lows) - 2):
                if _lows[i] == _pats[0] and _lows[i + 1] == _pats[1] and _lows[i + 2] == _pats[2]:
                    hits.append(i)
                    break
            if hits:
                break
        if not hits:
            _tt = {s.strip() for s in _seqs}
            for i, ln in enumerate(_lows):
                if ln in _tt:
                    hits.append(i)
        for i in hits[:2]:
            a = max(0, i - 25)
            b = min(len(lines), i + 35)
            # ime klase iznad
            cls = ""
            for k in range(i - 1, max(0, i - 120), -1):
                m = re.match(r"\s*class\s+(\w+)", lines[k])
                if m:
                    cls = m.group(1)
                    break
            key = (f, a)
            if key in seen:
                continue
            seen.add(key)
            hdr = "FILE %s%s (linije %d-%d)" % (f, (" klasa " + cls) if cls else "", a + 1, b)
            body = []
            for li in range(a, b):
                mark = ">>" if li in hits else "  "
                body.append("%s%4d| %s" % (mark, li + 1, lines[li]))
            out.append(hdr + " (>> = mjesto izmjene):\n" + "\n".join(body)[:3500])
    return "\n\n".join(out)


def build_prompt(issue, diff, files_used=None, repo=""):
    d = str(diff or "")
    if len(d) > 6000:
        d = d[:3000] + "\n...\n" + d[-3000:]
    parts = ["ISSUE:\n" + str(issue or "")[:3000], "DIFF:\n" + d]
    # ISSUE_RESOLVED_BEHAVIOR_V1: bez ovoga sudija pomijesa klase sa ISTIM imenom metode
    # (5413: TracebackEntry.__str__ i ExceptionInfo.__str__ su oboje "def __str__").
    try:
        _types = sorted(set(re.findall(r"(?:ExceptionInfo|\b[A-Z]\w{3,}\b)\s*\(|str\(\s*(\w+)\s*\)", str(issue or ""))))
        _hint = []
        for _m in re.finditer(r"(str|repr)\(\s*([A-Za-z_]\w*)\s*\)\s*(?:==|shows?|returns?|prints?|daje|vra[cć]a)\s*[\"']([^\"']{1,80})", str(issue or "")):
            _hint.append("- %s(%s) mora dati: %s" % (_m.group(1), _m.group(2), _m.group(3).strip()))
        for _m in re.finditer(r"assert\s+(.+?)\s*==\s*(.+)", str(issue or "")):
            if len(_hint) < 6:
                _hint.append("- mora vaziti: %s == %s" % (_m.group(1).strip()[:60], _m.group(2).strip()[:60]))
        if _hint:
            parts.append("OCEKIVANO PONASANJE IZ ISSUE-a (diff mora proizvesti TACNO ovo):\n"
                         + "\n".join(_hint[:6]))
        parts.append("PRAVILO O KLASAMA: ako vise klasa ima metodu istog imena (npr. __str__), "
                     "diff mora dirati KLASU koja je u ocekivanom ponasanju — ne onu koja se prva pojavi.")
    except Exception:
        pass
    # kontekst: linije oko promjena (sa imenom klase) — bez toga sudija gleda samo oblik diffa
    try:
        _chg = [ln[1:] for ln in d.splitlines() if ln[:1] in "+-" and not ln.startswith(("+++", "---"))]
        _ctx = _code_context(repo, files_used, _chg)
        if _ctx:
            parts.append("KONTEKST KODA (okolne linije — procitaj ponasanje, ne samo oblik):\n" + _ctx)
    except Exception:
        pass
    if files_used:
        parts.append("DODIRNUTI FAJLOVI:\n" + "\n".join("- " + str(f) for f in list(files_used)[:8]))
    return "\n\n".join(parts)


def parse_verdict(text):
    t = str(text or "")
    # prvo probaj ceo JSON, pa prvi {...} blok
    try:
        j = json.loads(t.strip())
        if isinstance(j, dict):
            return j
    except Exception:
        pass
    m = re.search(r"\{[^{}]*\"complete\"[^{}]*\}", t, re.S)
    if m:
        try:
            j = json.loads(m.group(0))
            if isinstance(j, dict):
                return j
        except Exception:
            return None
    # fallback: procitaj kljucne rijeci
    low = t.lower()
    if "complete" in low:
        return {"complete": ("false" not in low.split("complete", 1)[1][:20]), "root_cause": ("simptom" not in low),
                "missing": ""}
    return None


def judge(issue, diff, files_used=None, call=None, timeout=60, model="", repo=""):
    """Pozovi `call(messages, model=, timeout=)` (npr. llm_chat). Bez call -> {"ok": False}."""
    if not diff or not str(diff).strip():
        return {"ok": False, "err": "nema diffa"}
    if call is None:
        return {"ok": False, "err": "nema modela"}
    msgs = [{"role": "system", "content": SYS},
            {"role": "user", "content": build_prompt(issue, diff, files_used, repo=repo)}]
    try:
        r = call(msgs, model=model, timeout=timeout) if model else call(msgs, timeout=timeout)
    except TypeError:
        r = call(msgs)
    except Exception as e:
        return {"ok": False, "err": "poziv: %s" % str(e)[:120]}
    try:
        say = str((r.get("message") or {}).get("content") or r.get("text") or "") if isinstance(r, dict) else str(r)
    except Exception:
        say = str(r)
    v = parse_verdict(say)
    if not v or "complete" not in v:
        return {"ok": False, "err": "nevalidan verdict", "raw": say[:300]}
    return {"ok": True, "complete": bool(v.get("complete")), "root_cause": bool(v.get("root_cause", True)),
            "missing": str(v.get("missing") or "")[:400], "model": model or "default"}
