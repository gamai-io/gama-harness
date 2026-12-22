"""PERSONA_ONDEMAND_V1: 409 eksperata iz personas.json kao sestre (on-demand).
Ako se zada zadatak bez imena persone -> sam izabere najbolju (prefix + stopwords).
Odgovor: direktno cloud LLM (DeepSeek) sa personom kao system prompt (pouzdano, personа se postuje).
"""
import os
import re
import json
import urllib.request

PERSONAS = os.environ.get("GAMA_PERSONAS", "/opt/gama-harness/shared/personas.json")
PROVIDERS = os.environ.get("GAMA_PROVIDERS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "providers.json"))
_CACHE = None
_STOP = set("mi za i na u o se to da je su od do sa kao sto ti ja mi nam se koji koja koje plan savjet pomoc kratak kratko daj reci napravi treba kako sta".split())


def _load():
    global _CACHE
    if _CACHE is None:
        try:
            _CACHE = json.load(open(PERSONAS, encoding="utf-8"))
        except Exception:
            _CACHE = {}
    return _CACHE


def _tok(s):
    return [w for w in re.findall(r"[a-z\u010d\u0107\u017e\u0161\u01110-9]{3,}", str(s).lower()) if w not in _STOP]


def _score(task, name, prompt):
    tt = _tok(task)
    nt = set(_tok(name))
    pt = set(_tok(prompt))
    s = 0
    for w in tt:
        for n in nt:
            if w == n or (len(w) >= 4 and (n.startswith(w[:4]) or w.startswith(n[:4]))):
                s += 5
                break
        else:
            if w in pt:
                s += 1
    return s


def _ds_key():
    try:
        d = json.load(open(PROVIDERS, encoding="utf-8"))
        for p in d:
            if p.get("name") == "deepseek" and p.get("key"):
                return p["key"], p.get("base") or "https://api.deepseek.com/v1", p.get("model") or "deepseek-flash"
    except Exception:
        pass
    return "", "", ""


def pick(task):
    d = _load()
    best, bs = None, -1
    for k, v in d.items():
        sc = _score(task, k, v)
        if sc > bs:
            bs, best = sc, k
    return best


def list_personas():
    return sorted(_load().keys())


def ask(task, persona=None, timeout=90):
    d = _load()
    auto = False
    if not persona or persona not in d:
        persona = pick(task)
        auto = True
    sysp = d.get(persona) or "Ti si strucni pomocnik. Odgovori prakticno i konkretno."
    key, base, model = _ds_key()
    txt = ""
    if key:
        try:
            body = json.dumps({"model": model, "messages": [
                {"role": "system", "content": str(sysp)},
                {"role": "user", "content": str(task)}], "stream": False}).encode("utf-8")
            req = urllib.request.Request(str(base).rstrip("/") + "/chat/completions", data=body,
                                         headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
            r = json.loads(urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8"))
            txt = (((r.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        except Exception as e:
            txt = ""
    if not txt:
        try:
            body = json.dumps({"model": "agent", "messages": [
                {"role": "system", "content": str(sysp)},
                {"role": "user", "content": str(task)}], "stream": False}).encode("utf-8")
            req = urllib.request.Request("http://127.0.0.1:8000/v1/chat/completions", data=body,
                                         headers={"Content-Type": "application/json"})
            r = json.loads(urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8"))
            txt = (((r.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        except Exception as e:
            return {"ok": False, "persona": persona, "err": str(e)[:200]}
    return {"ok": bool(txt), "persona": persona, "auto": auto, "engine": "persona", "out": txt}


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "pick":
        print(pick(" ".join(sys.argv[2:])))
    elif len(sys.argv) > 1 and sys.argv[1] == "list":
        print("\n".join(list_personas()))
    else:
        t = " ".join(sys.argv[1:]) or "pomozi mi"
        print(json.dumps(ask(t), ensure_ascii=False))
