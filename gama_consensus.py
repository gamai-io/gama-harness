#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gama_consensus.py — cross-model consensus / debate za odgovore visokog rizika.

Svrha
-----
Kad odgovor mora biti pouzdan (cijena, PDV, pravna/proceduralna tvrdnja,
destruktivna akcija), isti prompt se pusti na N RAZLICITIH provajdera/modela
paralelno. Zatim sudija (judge) spoji odgovore:
  - ako se vecina slaze  -> vrati taj odgovor + confidence,
  - ako se ne slazu       -> vrati SVE odgovore + status "disagree".

Cist stdlib + opcioni `requests`. Provajderi se citaju iz
`/opt/gama-harness/providers.json` (OpenAI-kompatibilni endpointi). Nista se
ne salje ako nema provajdera; svaki pad se preskace, nikad ne puca.

Integracija (snippet)
---------------------
    from gama_consensus import consensus, ask

    # 1) visok rizik: pusti na 3 razlicita modela, sudija = deepseek
    r = consensus(
        "Nasa cijena Widget X1 je 2.190 KM bez PDV. Kolika je MPC sa PDV 17%?",
        n=3,
        judge="deepseek",
    )
    if r["status"] == "majority":
        print("Slozili se:", r["answer"], "| confidence", r["confidence"])
    elif r["status"] == "judged":
        print("Sudija:", r["answer"], "| confidence", r["confidence"])
    else:
        print("NESLAGANJE — provjeri rucno:")
        for a in r["answers"]:
            print(" -", a["model"], "->", a["answer"][:200])

    # 2) jeftino, direktno na jedan provajder
    print(ask("groq", "Kratko: glavni grad BiH?"))

    # 3) sopstveni judge (callable) -> deterministicki / tvoj model
    def my_judge(prompt, answers):
        return {"answer": answers[0]["answer"], "confidence": 0.9, "agree": True}

    r = consensus("...", models=["deepseek", "groq"], judge=my_judge)

Self-test (bez mreze, monkeypatch `ask`)
----------------------------------------
    python3 /opt/gama-harness/gama_consensus.py
"""

import json
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed

try:  # opciono
    import requests  # type: ignore
    _HAS_REQUESTS = True
except Exception:  # pragma: no cover - fallback na urllib
    _HAS_REQUESTS = False

import urllib.request
import urllib.error

__all__ = [
    "consensus", "ask", "load_providers", "pick_models",
    "majority", "DEFAULT_SYSTEM", "PROVIDERS_PATH", "MAX_MODELS",
]

PROVIDERS_PATH = os.environ.get(
    "GAMA_PROVIDERS", "/opt/gama-harness/providers.json")
MAX_MODELS = int(os.environ.get("GAMA_CONSENSUS_MAX_MODELS", "8"))

DEFAULT_SYSTEM = (
    "Ti si pouzdan GAMA asistent. Odgovaraj tacno i kratko, na bosanskom "
    "(ijekavica, latinica). Ako nisi siguran u broj/cijenu/cinjenicu, jasno "
    "navedi da nisi siguran umjesto da izmislis. Bez uvoda i zakljucka."
)

_JUDGE_SYSTEM = (
    "Ti si sudija koji spaja odgovore vise modela na ISTO pitanje. "
    "Ako se vecina sustinski slaze, izdvoji zajednicki odgovor. "
    "Ako se ne slazu, vrati agree=false i kratko obrazlozi. "
    "Odgovori ISKLJUCIVO jednim JSON objektom bez teksta prije/poslije: "
    '{"answer": "...", "confidence": 0.0-1.0, "agree": true|false, "note": "..."}'
)


# ------------------------------------------------------------------ providers
def load_providers(path=None):
    """Ucitaj listu provajdera iz providers.json. Nikad ne puca -> [] na gresku."""
    p = path or PROVIDERS_PATH
    try:
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return []
    if isinstance(data, dict):
        # dozvoli {"providers": [...]} ili {"name": {...}}
        if isinstance(data.get("providers"), list):
            data = data["providers"]
        else:
            data = list(data.values())
    if not isinstance(data, list):
        return []
    out = []
    for item in data:
        if isinstance(item, dict) and item.get("base"):
            out.append(item)
    return out


def _resolve(model):
    """Pretvori model (dict ili ime provajdera) u spec dict sa base/model/key/name."""
    if isinstance(model, dict):
        spec = dict(model)
        if not spec.get("base"):
            raise ValueError("model spec bez 'base'")
        spec.setdefault("name", spec.get("model") or "model")
        return spec
    if isinstance(model, str):
        for p in load_providers():
            if p.get("name") == model:
                return p
        raise ValueError("nepoznat provajder: %r" % model)
    raise ValueError("model mora biti dict ili ime provajdera")


def _post_json(url, body, headers, timeout):
    data = json.dumps(body).encode("utf-8")
    if _HAS_REQUESTS:
        r = requests.post(url, data=data, headers=headers, timeout=timeout)
        r.raise_for_status()
        return r.json()
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def ask(model, prompt, system=None, timeout=60):
    """Posalji prompt na jedan provajder (OpenAI-kompatibilno) i vrati tekst.

    `model` = ime iz providers.json ili dict {name,base,key,model}.
    Baca izuzetak na gresku (poziv od `consensus` hvata i preskace).
    """
    spec = _resolve(model)
    base = str(spec.get("base") or "").rstrip("/")
    if not base:
        raise ValueError("provajder bez base URL-a")
    mname = spec.get("model") or spec.get("name")
    url = base + "/chat/completions"

    messages = []
    if system:
        messages.append({"role": "system", "content": str(system)})
    messages.append({"role": "user", "content": str(prompt)})

    body = {
        "model": mname,
        "messages": messages,
        "temperature": 0.3,
        "stream": False,
    }
    headers = {"Content-Type": "application/json"}
    key = spec.get("key") or ""
    if key:
        headers["Authorization"] = "Bearer " + str(key)

    j = _post_json(url, body, headers, timeout)
    try:
        return j["choices"][0]["message"]["content"]
    except Exception as e:
        raise RuntimeError("neocekivan odgovor provajdera: %s" % e)


def pick_models(n, models=None):
    """Izaberi do `n` RAZLICITIH provajdera (po imenu).

    - models zadat: koristi te (ime ili dict), dedup po imenu, cap n.
    - models None : main -> free -> local -> ostalo, dedup po imenu.
    """
    try:
        n = int(n)
    except Exception:
        n = 3
    n = max(1, min(n, MAX_MODELS))

    if models:
        raw = list(models)
    else:
        order = {"main": 0, "free": 1, "local": 2}
        raw = sorted(load_providers(),
                     key=lambda p: order.get(p.get("tier"), 3))

    seen, out = set(), []
    for m in raw:
        name = m.get("name") if isinstance(m, dict) else str(m)
        if not name or name in seen:
            continue
        seen.add(name)
        out.append(m)
        if len(out) >= n:
            break
    return out


# ------------------------------------------------------------------- majority
def _normalize(text):
    """Normalizuj tekst za poredjenje (lower, bez interpunkcije/viska razmaka)."""
    s = (text or "").strip().lower()
    s = re.sub(r"[\u2018\u2019\u201c\u201d]", "'", s)
    s = re.sub(r"[^\w\s]", " ", s, flags=re.UNICODE)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _tokens(text):
    return set(_normalize(text).split())


def _similar(a, b, threshold=0.75):
    """Da li su dva odgovora 'isti' (normalizovano jednaki ili Jaccard >= prag)."""
    na, nb = _normalize(a), _normalize(b)
    if not na or not nb:
        return na == nb
    if na == nb:
        return True
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return False
    inter = len(ta & tb)
    union = len(ta | tb)
    return (inter / union) >= threshold


def majority(answers):
    """Grupisi odgovore po slicnosti i odluci da li postoji stroga vecina.

    answers: lista dict {"model":..., "answer":...} (samo uspjesni).
    Vraca dict: {majority, answer, confidence, groups, n}.
    """
    groups = []  # [{"count":int, "members":[str]}]
    for item in answers:
        a = item.get("answer") if isinstance(item, dict) else str(item)
        placed = False
        for g in groups:
            if _similar(g["_rep"], a):
                g["members"].append(a)
                g["count"] += 1
                placed = True
                break
        if not placed:
            groups.append({"_rep": a, "members": [a], "count": 1})

    total = len(answers)
    if total == 0:
        return {"majority": False, "answer": None, "confidence": 0.0,
                "groups": [], "n": 0}

    groups.sort(key=lambda g: g["count"], reverse=True)
    top = groups[0]
    is_majority = top["count"] > (total / 2.0)
    return {
        "majority": is_majority,
        "answer": top["members"][0] if is_majority else None,
        "confidence": round(top["count"] / float(total), 4),
        "groups": [{"count": g["count"], "members": g["members"]} for g in groups],
        "n": total,
    }


# --------------------------------------------------------------------- judge
def _extract_json(text):
    """Robusno izvuci JSON objekat iz (mozda prljavog) teksta. Vrati dict|None."""
    if not text:
        return None
    s = str(text).strip()
    try:
        obj = json.loads(s)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    start = s.find("{")
    if start != -1:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(s)):
            c = s[i]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
                continue
            if c == '"':
                in_str = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    try:
                        obj = json.loads(s[start:i + 1])
                        if isinstance(obj, dict):
                            return obj
                    except Exception:
                        break
    m = re.search(r"\{.*\}", s, re.DOTALL)
    if m:
        try:
            obj = json.loads(m.group(0))
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return None


def _judge_prompt(prompt, answers):
    lines = []
    for a in answers:
        lines.append("- %s: %s" % (a.get("model"), a.get("answer")))
    return (
        "PITANJE:\n" + str(prompt) + "\n\n"
        "ODGOVORI MODELĀ:\n" + "\n".join(lines) + "\n\n"
        "Spoji odgovore. Vrati SAMO JSON: "
        '{"answer": "...", "confidence": 0.0-1.0, "agree": true|false, "note": "..."}'
    )


def _apply_judgement(out, result, answers):
    """Primijeni rezultat sudije (dict) na `out`. Vrati True ako je primijenjeno."""
    if not isinstance(result, dict):
        return False
    ans = result.get("answer")
    if ans is None:
        return False
    conf = result.get("confidence", None)
    try:
        conf = round(float(conf), 4)
    except Exception:
        conf = 0.5
    agree = result.get("agree", True)
    if isinstance(agree, str):
        agree = agree.strip().lower() in ("true", "1", "yes", "da")
    out["answer"] = ans
    out["confidence"] = max(0.0, min(1.0, conf))
    out["status"] = "judged" if agree else "disagree"
    if not agree:
        out["answer"] = None
    note = result.get("note")
    if note:
        out["note"] = note
    return True


# ------------------------------------------------------------------ consensus
def _one(spec, prompt, system, timeout):
    """Pokreni jedan model; vrati (name, answer|None, err)."""
    name = spec.get("name") if isinstance(spec, dict) else str(spec)
    try:
        ans = ask(spec, prompt, system=system, timeout=timeout)
        ans = (ans or "").strip()
        if not ans:
            return (name, None, "empty")
        return (name, ans, "")
    except Exception as e:
        return (name, None, str(e)[:200])


def consensus(prompt, models=None, n=3, judge=None, system=None, timeout=60):
    """Pusti isti prompt na n razlicitih modela i konsenzusom spoji odgovor.

    Parametri
    ---------
    prompt  : str        — pitanje/zadatak (isto za sve modele)
    models  : list|None  — imena/dictovi; None -> auto (main->free->local)
    n       : int        — koliko RAZLICITIH modela (cap MAX_MODELS)
    judge   : callable|str|dict|None
               callable(prompt, answers) -> dict|str      (tvoj sudija)
               str/dict = provajder/model koji sudi (parsira JSON)
               None     = deterministicka vecina (bez mreze)
    system  : str|None   — system prompt (None -> DEFAULT_SYSTEM)
    timeout : int        — timeout po modelu (sekunde)

    Vraca dict:
      {"ok", "status": majority|judged|disagree|single|no_answers,
       "answer": str|None, "confidence": float,
       "answers": [{"model","answer"}], "n_ok", "n_failed",
       "judge": str, "groups": [...], "err"}
    """
    out = {
        "ok": False, "status": "no_answers", "answer": None,
        "confidence": 0.0, "answers": [], "n_ok": 0, "n_failed": 0,
        "judge": "none", "groups": [], "err": "",
    }

    if not prompt or not str(prompt).strip():
        out["err"] = "empty_prompt"
        return out

    try:
        timeout = int(timeout)
    except Exception:
        timeout = 60

    specs = pick_models(n, models)
    if not specs:
        out["err"] = "no_providers"
        return out

    sysp = system if system is not None else DEFAULT_SYSTEM

    # paralelno na sve modele; svaki pad se preskace
    results = []
    try:
        with ThreadPoolExecutor(max_workers=max(1, len(specs))) as ex:
            futs = [ex.submit(_one, s, prompt, sysp, timeout) for s in specs]
            for fu in as_completed(futs):
                try:
                    results.append(fu.result())
                except Exception as e:
                    results.append(("?", None, "future: %s" % e))
    except Exception as e:
        out["err"] = "pool_error: %s" % str(e)[:200]
        return out

    answers, failed = [], 0
    for name, ans, err in results:
        if ans is not None:
            answers.append({"model": name, "answer": ans})
        else:
            failed += 1
    out["answers"] = answers
    out["n_ok"] = len(answers)
    out["n_failed"] = failed

    if not answers:
        out["status"] = "no_answers"
        out["err"] = "all_providers_failed"
        return out

    if len(answers) == 1:
        out["ok"] = True
        out["status"] = "single"
        out["answer"] = answers[0]["answer"]
        out["confidence"] = 0.5
        out["groups"] = [{"count": 1, "members": [answers[0]["answer"]]}]
        return out

    judged = False
    # 1) callable sudija
    if callable(judge):
        out["judge"] = "callable"
        try:
            jd = judge(str(prompt), answers)
        except Exception as e:
            jd = None
            out["err"] = "judge_error: %s" % str(e)[:200]
        if isinstance(jd, str):
            jd = {"answer": jd, "confidence": 1.0, "agree": True}
        judged = _apply_judgement(out, jd, answers)
    # 2) model sudija
    elif judge is not None:
        out["judge"] = "model:%s" % (
            judge.get("name") if isinstance(judge, dict) else judge)
        try:
            raw = ask(judge, _judge_prompt(prompt, answers),
                      system=_JUDGE_SYSTEM, timeout=timeout)
            judged = _apply_judgement(out, _extract_json(raw), answers)
        except Exception as e:
            out["err"] = "judge_error: %s" % str(e)[:200]
        if not judged:
            out["judge"] = "model:%s(fallback:majority)" % (
                judge.get("name") if isinstance(judge, dict) else judge)

    # 3) deterministicka vecina (ako nema sudije ili sudija nije odlucio)
    if not judged:
        m = majority(answers)
        out["groups"] = m["groups"]
        if m["majority"]:
            out["ok"] = True
            out["status"] = "majority"
            out["answer"] = m["answer"]
            out["confidence"] = m["confidence"]
        else:
            out["status"] = "disagree"
            out["answer"] = None
            out["confidence"] = m["confidence"]
        if out["judge"] == "none":
            out["judge"] = "majority"
    else:
        out["ok"] = out["status"] == "judged"
        # popuni grupe i kad sudija odluci (za pregled)
        out["groups"] = majority(answers)["groups"]

    return out


# ---------------------------------------------------------------- self-test
def _self_test():
    global ask

    results = []
    real_ask = ask

    def check(name, cond, info=None):
        results.append((name, bool(cond), info))

    try:
        # --- test 1: svi se slazu -> majority, confidence 1.0 -------------
        ask = lambda model, prompt, system=None, timeout=60: "Paris"
        r = consensus("Glavni grad BiH?", models=["a", "b", "c"], n=3)
        check("majority_agree",
              r["status"] == "majority" and r["answer"] == "Paris"
              and r["confidence"] == 1.0 and r["n_ok"] == 3, r)

        # --- test 2: svi se ne slazu (1-1-1) -> disagree, answer None -----
        mv = {"a": "Paris", "b": "London", "c": "Berlin"}
        ask = lambda model, prompt, system=None, timeout=60: mv[model]
        r = consensus("Glavni grad?", models=["a", "b", "c"], n=3)
        check("disagree_all",
              r["status"] == "disagree" and r["answer"] is None
              and len(r["answers"]) == 3 and r["n_ok"] == 3, r)

        # --- test 3: vecina 2/3 -> majority, confidence ~0.667 ------------
        mv = {"a": "17 posto", "b": "17 posto", "c": "18 posto"}
        ask = lambda model, prompt, system=None, timeout=60: mv[model]
        r = consensus("PDV?", models=["a", "b", "c"], n=3)
        check("majority_2of3",
              r["status"] == "majority" and r["confidence"] >= 0.66
              and r["n_ok"] == 3, r)

        # --- test 4: blizak tekst (case/interpunkcija) se broji kao slaganje
        ask = lambda model, prompt, system=None, timeout=60: "DA!" if model == "a" else (
            "da" if model == "b" else "Ne")
        r = consensus("x", models=["a", "b", "c"], n=3)
        check("near_dup_majority",
              r["status"] == "majority" and r["confidence"] == round(2 / 3.0, 4), r)

        # --- test 5: jedan provajder padne -> preskoci, ne puca ------------
        def ask_flaky(model, prompt, system=None, timeout=60):
            if model == "b":
                raise RuntimeError("boom")
            return "odgovor"
        ask = ask_flaky
        r = consensus("x", models=["a", "b", "c"], n=3)
        check("skip_failure",
              r["n_ok"] == 2 and r["n_failed"] == 1
              and r["status"] == "majority", r)

        # --- test 6: svi padnu -> no_answers, bez crasha -------------------
        def ask_dead(model, prompt, system=None, timeout=60):
            raise RuntimeError("down")
        ask = ask_dead
        r = consensus("x", models=["a", "b"], n=2)
        check("all_fail",
              r["status"] == "no_answers" and r["ok"] is False
              and r["n_ok"] == 0 and r["n_failed"] == 2, r)

        # --- test 7: jedan uspjeh -> single --------------------------------
        def ask_one(model, prompt, system=None, timeout=60):
            if model == "a":
                return "samo ja"
            raise RuntimeError("down")
        ask = ask_one
        r = consensus("x", models=["a", "b"], n=2)
        check("single",
              r["status"] == "single" and r["answer"] == "samo ja"
              and r["ok"] is True, r)

        # --- test 8: callable sudija spaja --------------------------------
        ask = lambda model, prompt, system=None, timeout=60: mv2[model]
        mv2 = {"a": "A1", "b": "B1", "c": "C1"}

        def my_judge(prompt, answers):
            return {"answer": "spojeno", "confidence": 0.9, "agree": True}
        r = consensus("x", models=["a", "b", "c"], n=3, judge=my_judge)
        check("judge_callable",
              r["status"] == "judged" and r["answer"] == "spojeno"
              and r["confidence"] == 0.9 and r["judge"] == "callable", r)

        # --- test 9: cap n (n=99 -> <= MAX_MODELS i distinct) -------------
        ask = lambda model, prompt, system=None, timeout=60: "x"
        r = consensus("x", models=["a", "b", "c", "d"], n=99)
        check("cap_n", r["n_ok"] <= MAX_MODELS and r["n_ok"] == 4, r)

        # --- test 10: prazan prompt -> empty_prompt, bez poziva -------------
        def ask_should_not_run(*a, **k):
            raise AssertionError("ask ne smije biti pozvan")
        ask = ask_should_not_run
        r = consensus("   ", models=["a"], n=1)
        check("empty_prompt",
              r["err"] == "empty_prompt" and r["status"] == "no_answers", r)

        # --- test 11: majority() cist helper ------------------------------
        m = majority([{"model": "a", "answer": "da"},
                      {"model": "b", "answer": "DA"},
                      {"model": "c", "answer": "ne"}])
        check("majority_helper",
              m["majority"] is True and m["confidence"] == round(2 / 3.0, 4)
              and len(m["groups"]) == 2, m)

        # --- test 12: pick_models distinct + auto (nema mreze) ------------
        got = pick_models(3, models=["x", "x", "y", "z"])
        names = [g.get("name") if isinstance(g, dict) else g for g in got]
        check("pick_distinct",
              names == ["x", "y", "z"] and len(got) == 3, names)

        # --- test 13: load_providers ne puca na los put -------------------
        check("load_providers_safe",
              load_providers("/tmp/nema_ovog_fajla_xyz.json") == []
              and isinstance(load_providers(), list), None)

    finally:
        ask = real_ask

    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print("=== gama_consensus self-test ===")
    for name, ok, info in results:
        line = ""
        if info is not None:
            line = json.dumps(info, ensure_ascii=False, default=str)[:200]
        print("[%s] %-20s %s" % ("OK" if ok else "FAIL", name, line))
    print("REZULTAT: %d/%d %s" % (passed, total, "OK" if passed == total else "FAIL"))
    return passed == total


if __name__ == "__main__":
    import sys
    sys.exit(0 if _self_test() else 1)
