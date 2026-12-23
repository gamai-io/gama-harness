"""FARM_V1: 20 HOT personas as a swarm via harness /chat.

Standard library. Does not touch gama_harness.py and does not restart the service.
Models are read from providers.json (if it exists); if the requested model is missing,
the first candidate for that tier is used.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import sys
import time
import urllib.request

PERSONAS = [
    {"name": "reason", "role": "analiticar koji razdvaja problem i provjerava logiku", "model_tier": "reasoner"},
    {"name": "plan", "role": "planer koji pravi korake, zavisnosti i redoslijed", "model_tier": "reasoner"},
    {"name": "kriticar", "role": "kriticar koji trazi slabe tacke i rizike", "model_tier": "reasoner"},
    {"name": "review", "role": "recenzent koji provjerava kvalitet i tacnost", "model_tier": "reasoner"},
    {"name": "researcher", "role": "istrazivac koji nalazi izvore i provjerava cinjenice", "model_tier": "reasoner"},
    {"name": "qa", "role": "QA inzenjer koji trazi greske i rubne slucajeve", "model_tier": "reasoner"},
    {"name": "explore", "role": "istrazivac koda i okruzenja", "model_tier": "flash"},
    {"name": "code", "role": "programer koji pise cist i ispravan kod", "model_tier": "flash"},
    {"name": "sql", "role": "SQL strucnjak za upite i baze", "model_tier": "flash"},
    {"name": "web", "role": "web inzenjer za frontend i HTTP", "model_tier": "flash"},
    {"name": "seo", "role": "SEO strucnjak za vidljivost i sadrzaj", "model_tier": "flash"},
    {"name": "data", "role": "analiticar podataka i statistike", "model_tier": "flash"},
    {"name": "logistika", "role": "logisticki strucnjak za robu i tokove", "model_tier": "pro"},
    {"name": "finansije", "role": "finansijski analiticar za troskove i PDV", "model_tier": "pro"},
    {"name": "arhitekta", "role": "softverski arhitekta za dizajn sistema", "model_tier": "pro"},
    {"name": "tehnicar", "role": "tehnicar za operacije i sisteme", "model_tier": "pro"},
    {"name": "ekspert-bezbjednost", "role": "strucnjak za bezbjednost i rizike", "model_tier": "pro"},
    {"name": "ekspert-pravo", "role": "pravni strucnjak za ugovore i uskladenost", "model_tier": "pro"},
    {"name": "agent-opce", "role": "opci asistent koji daje praktican odgovor", "model_tier": "pro"},
    {"name": "docs", "role": "tehnicki pisac za dokumentaciju", "model_tier": "pro"},
]

TIER_MODELS = {
    "reasoner": "deepseek-flash",
    "flash": "deepseek-ai/DeepSeek-V4.1-Flash",
    "pro": "deepseek-ai/DeepSeek-V4-Pro",
}

TIER_CANDIDATES = {
    "reasoner": ("deepseek-flash", "deepseek-reasoner"),
    "flash": ("deepseek-ai/DeepSeek-V4.1-Flash", "deepseek-v4-flash", "deepseek-flash"),
    "pro": ("deepseek-ai/DeepSeek-V4-Pro", "deepseek-v4-pro", "deepseek-flash"),
}

_MODELS = None
_ANSWER_KEYS = ("say", "answer", "reply", "text", "out", "content")


def _providers_path():
    return os.environ.get("GAMA_PROVIDERS") or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "providers.json")


def _available_models():
    try:
        with open(_providers_path(), encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return set()
    if not isinstance(data, list):
        return set()
    return {str(p.get("model")) for p in data if isinstance(p, dict) and p.get("model")}


def resolve_models():
    global _MODELS
    if _MODELS is None:
        have = _available_models()
        out = {}
        for tier, default in TIER_MODELS.items():
            pick = default
            if have:
                for cand in TIER_CANDIDATES.get(tier, (default,)):
                    if cand in have:
                        pick = cand
                        break
            out[tier] = pick
        _MODELS = out
    return dict(_MODELS)


def list_personas():
    models = resolve_models()
    return [
        {"name": p["name"], "role": p["role"], "model": models.get(p["model_tier"], TIER_MODELS.get(p["model_tier"], p["model_tier"]))}
        for p in PERSONAS
    ]


def _token(token=None):
    if token:
        return str(token)
    for key in ("GAMA_HARNESS_TOKEN", "GAMA_TOKEN"):
        val = os.environ.get(key)
        if val:
            return val
    path = os.environ.get("GAMA_HARNESS_ENV", "/etc/gama-harness.env")
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                if key.strip() in ("GAMA_HARNESS_TOKEN", "GAMA_TOKEN"):
                    return val.strip().strip('"').strip("'")
    except Exception:
        pass
    return ""


def _http_chat(base, token, timeout):
    url = str(base or "http://127.0.0.1:7125").rstrip("/") + "/chat"

    def chat(text, model, sid):
        body = json.dumps({"text": text, "sid": sid, "model": model}).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers={
            "Content-Type": "application/json",
            "X-Token": token or "",
        })
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace") or "{}"
        data = json.loads(raw)
        return data if isinstance(data, dict) else {"ok": False, "err": "neocekivan odgovor"}

    return chat


def _answer(res):
    if isinstance(res, str):
        return res.strip()
    if not isinstance(res, dict):
        return ""
    for key in _ANSWER_KEYS:
        val = res.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def _make_chat(chat, base, token, timeout):
    if chat is not None:
        return chat
    return _http_chat(base, _token(token), timeout)


def run(task, personas=None, base="http://127.0.0.1:7125", token=None, timeout=90, chat=None):
    """Send the task to each persona in parallel (max 8) and return the aggregate."""
    task = str(task or "").strip()
    if personas:
        if isinstance(personas, str):
            wanted = {x.strip() for x in personas.split(",") if x.strip()}
        else:
            wanted = {str(x).strip() for x in personas if str(x).strip()}
        selected = [p for p in PERSONAS if p["name"] in wanted]
    else:
        selected = list(PERSONAS)

    chat_fn = _make_chat(chat, base, token, timeout)
    models = resolve_models()
    stamp = int(time.time() * 1000)

    def work(persona):
        tier = persona["model_tier"]
        model = models.get(tier, TIER_MODELS.get(tier, tier))
        prompt = "Ti si %s. Zadatak: %s. Odgovori kratko (max 150 riječi)." % (persona["role"], task)
        sid = "farm-%s-%s" % (persona["name"], stamp)
        started = time.monotonic()
        ok = False
        answer = ""
        try:
            res = chat_fn(prompt, model, sid)
            ok = bool(res.get("ok")) if isinstance(res, dict) else bool(res)
            answer = _answer(res)
            if ok and not answer:
                ok = False
                answer = "prazan odgovor"
            if not ok and not answer and isinstance(res, dict):
                answer = str(res.get("err") or "greska")
        except Exception as exc:
            ok = False
            answer = "%s: %s" % (type(exc).__name__, str(exc)[:200])
        return {
            "persona": persona["name"],
            "model": model,
            "ok": ok,
            "ms": int((time.monotonic() - started) * 1000),
            "answer": answer,
        }

    workers = max(1, min(8, len(selected))) if selected else 1
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(work, selected))

    passed = sum(1 for r in results if r["ok"])
    total = len(results)
    return {
        "ok": total > 0 and passed == total,
        "task": task,
        "results": results,
        "passed": passed,
        "total": total,
    }


def _print_list(as_json):
    items = list_personas()
    if as_json:
        print(json.dumps(items, ensure_ascii=False, indent=2))
        return
    for item in items:
        print("%s\t%s\t%s" % (item["name"], item["role"], item["model"]))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="gama_farm.py", description="GAMA FARM (20 HOT persona)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list", help="prikazi persone")
    p_list.add_argument("--json", action="store_true")

    p_run = sub.add_parser("run", help="pokreni zadatak na farmi")
    p_run.add_argument("task")
    p_run.add_argument("--personas", default="", help="a,b,c")
    p_run.add_argument("--json", action="store_true")
    p_run.add_argument("--base", default=os.environ.get("GAMA_HARNESS_BASE", "http://127.0.0.1:7125"))
    p_run.add_argument("--timeout", type=int, default=90)

    args = parser.parse_args(argv)

    if args.cmd == "list":
        _print_list(args.json)
        return 0

    result = run(args.task, personas=args.personas or None, base=args.base, timeout=args.timeout)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("%d/%d persona ok" % (result["passed"], result["total"]))
        for item in result["results"]:
            print("%s\t%s\t%s\t%dms\t%s" % (
                "OK" if item["ok"] else "FAIL", item["persona"], item["model"],
                item["ms"], item["answer"].replace("\n", " ")[:160]))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
