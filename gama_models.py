#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GAMA model catalog — jedinstveni spisak modela iz OpenRoutera, DeepInfre,
lokalnog providers.json + Groq, Mistral, NVIDIA i ZAI /models API-ja.

Javne funkcije (nikad ne bacaju, uvijek vracaju dict):
  catalog(providers=None, cache_s=600) -> {ok, models:[{provider, id, ctx?}], count, cached, errors}
  search(q, limit=20, providers=None)  -> {ok, query, models, count, total, cached}

Kes: /tmp/gama_work/models_cache.json (ts + models + errors po izboru provajdera).
Mreza: timeout 15 s; pad jednog provajdera ne rusi katalog. Kljucevi se nikad
ne ispisuju niti vracaju; greske se redaktuju ("***").
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

OPENROUTER_MODELS_URL = "https://openrouter.ai/api/v1/models"
DEEPINFRA_MODELS_URL = "https://api.deepinfra.com/v1/openai/models"
GROQ_MODELS_URL = "https://api.groq.com/openai/v1/models"
MISTRAL_MODELS_URL = "https://api.mistral.ai/v1/models"
NVIDIA_MODELS_URL = "https://integrate.api.nvidia.com/v1/models"
ZAI_MODELS_URL = "https://api.z.ai/api/paas/v4/models"
# ime -> (url, naziv za greske, kljuc obavezan); kljuc se cita iz providers.json
API_SOURCES = {
    "groq": (GROQ_MODELS_URL, "Groq", True),
    "mistral": (MISTRAL_MODELS_URL, "Mistral", True),
    "nvidia": (NVIDIA_MODELS_URL, "NVIDIA", True),
    "zai": (ZAI_MODELS_URL, "ZAI", True),
}
TIMEOUT = 15
CACHE_PATH = os.environ.get("GAMA_MODELS_CACHE", "/tmp/gama_work/models_cache.json")
PROVIDERS_JSON = os.environ.get("GAMA_PROVIDERS_JSON", "/opt/gama-harness/providers.json")
OPENROUTER_KEY_FILE = os.environ.get(
    "GAMA_OPENROUTER_KEY_FILE", "/opt/gama-harness/config/secrets/openrouter.key")
ENV_FILE = os.environ.get("GAMA_HARNESS_ENV", "/etc/gama-harness.env")

PROVIDERS = ("openrouter", "deepinfra", "local", "groq", "mistral", "nvidia", "zai")
ALIASES = {"providers": "local", "providers.json": "local", "providers_json": "local",
           "local:providers": "local", "z.ai": "zai", "z-ai": "zai"}
MAX_LIMIT = 500


def _redact(value, secrets):
    out = str(value)
    for sec in secrets:
        if sec:
            out = out.replace(sec, "***")
    return out


def _read_key_file(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if line and not line.startswith("#"):
                    return line
    except OSError:
        return ""
    return ""


def _env_file_get(name):
    try:
        with open(ENV_FILE, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                if key.strip() == name:
                    return val.strip().strip("'\"")
    except OSError:
        return ""
    return ""


def _keys():
    or_key = (os.environ.get("OPENROUTER_API_KEY") or "").strip()
    if not or_key:
        or_key = _read_key_file(OPENROUTER_KEY_FILE).strip()
    di_key = (os.environ.get("DEEPINFRA_API_KEY") or "").strip()
    if not di_key:
        di_key = _env_file_get("DEEPINFRA_API_KEY").strip()
    return or_key, di_key


def _providers_key(name):
    """Kljuc za API izvor (groq/mistral/nvidia/zai) iz providers.json."""
    try:
        with open(PROVIDERS_JSON, encoding="utf-8", errors="replace") as fh:
            data = json.load(fh)
    except Exception:
        return ""
    for row in _rows(data):
        if not isinstance(row, dict):
            continue
        if str(row.get("name") or "").strip().lower() != name:
            continue
        key = str(row.get("key") or "").strip()
        if key:
            return key
    return ""


def _source_keys():
    """Svi kljucevi novih API izvora (za redakciju tajni u greskama)."""
    return {name: _providers_key(name) for name in API_SOURCES}


def _http_json(url, key=None):
    headers = {"Accept": "application/json", "User-Agent": "gama-models/1.0"}
    if key:
        headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        raw = resp.read()
    try:
        return json.loads(raw.decode("utf-8", errors="replace"))
    except ValueError:
        raise ValueError("invalid JSON from %s" % urlsplit(url).netloc) from None


def _rows(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for field in ("data", "models", "providers", "items"):
            val = data.get(field)
            if isinstance(val, list):
                return val
    return []


def _ctx_of(row):
    for field in ("context_length", "context_window", "max_context_length", "max_tokens"):
        val = row.get(field)
        if isinstance(val, bool):
            continue
        if isinstance(val, int) and val > 0:
            return val
        if isinstance(val, str) and val.isdigit():
            return int(val)
    return None


def _fetch_openrouter(secrets):
    key, _ = _keys()
    if not key:
        return [], "missing OpenRouter key"
    try:
        data = _http_json(OPENROUTER_MODELS_URL, key)
    except Exception as exc:
        return [], _redact("%s: %s" % (type(exc).__name__, exc), secrets)
    out = []
    for row in _rows(data):
        if not isinstance(row, dict):
            continue
        mid = row.get("id") or row.get("name")
        if not mid:
            continue
        item = {"provider": "openrouter", "id": str(mid)}
        ctx = _ctx_of(row)
        if ctx:
            item["ctx"] = ctx
        out.append(item)
    return out, None


def _fetch_deepinfra(secrets):
    _, key = _keys()
    if not key:
        return [], "missing DeepInfra key"
    try:
        data = _http_json(DEEPINFRA_MODELS_URL, key)
    except Exception as exc:
        return [], _redact("%s: %s" % (type(exc).__name__, exc), secrets)
    out = []
    for row in _rows(data):
        mid = row.get("id") if isinstance(row, dict) else row
        if not mid:
            continue
        item = {"provider": "deepinfra", "id": str(mid)}
        if isinstance(row, dict):
            ctx = _ctx_of(row)
            if ctx:
                item["ctx"] = ctx
        out.append(item)
    return out, None


def _fetch_local(secrets):
    if not os.path.isfile(PROVIDERS_JSON):
        return [], "providers.json missing"
    try:
        with open(PROVIDERS_JSON, encoding="utf-8", errors="replace") as fh:
            data = json.load(fh)
    except Exception as exc:
        return [], _redact("%s: %s" % (type(exc).__name__, exc), secrets)
    out = []
    for row in _rows(data):
        if not isinstance(row, dict):
            continue
        mid = row.get("model") or row.get("id")
        if not mid:
            continue
        item = {
            "provider": str(row.get("name") or row.get("provider") or "local"),
            "id": str(mid),
            "source": "providers.json",
        }
        if row.get("tier"):
            item["tier"] = str(row["tier"])
        out.append(item)
    return out, None


def _fetch_api(secrets, name):
    """GET {name}/models (OpenAI-kompatibilno) Bearer kljucem iz providers.json."""
    url, label, need_key = API_SOURCES[name]
    key = _providers_key(name)
    if not key and need_key:
        return [], "missing %s key" % label
    try:
        data = _http_json(url, key or None)
    except Exception as exc:
        return [], _redact("%s: %s" % (type(exc).__name__, exc), secrets)
    out = []
    for row in _rows(data):
        if not isinstance(row, dict):
            continue
        mid = row.get("id") or row.get("model")
        if not mid:
            continue
        item = {"provider": name, "id": str(mid)}
        ctx = _ctx_of(row)
        if ctx:
            item["ctx"] = ctx
        out.append(item)
    return out, None


def _fetch_groq(secrets):
    return _fetch_api(secrets, "groq")


def _fetch_mistral(secrets):
    return _fetch_api(secrets, "mistral")


def _fetch_nvidia(secrets):
    return _fetch_api(secrets, "nvidia")


def _fetch_zai(secrets):
    return _fetch_api(secrets, "zai")


_FETCHERS = {
    "openrouter": _fetch_openrouter,
    "deepinfra": _fetch_deepinfra,
    "local": _fetch_local,
    "groq": _fetch_groq,
    "mistral": _fetch_mistral,
    "nvidia": _fetch_nvidia,
    "zai": _fetch_zai,
}


def _normalize_providers(providers):
    if providers is None:
        return list(PROVIDERS)
    if isinstance(providers, str):
        raw = [p for p in re.split(r"[,\s]+", providers) if p]
    elif isinstance(providers, (list, tuple, set)):
        raw = [str(p) for p in providers if str(p).strip()]
    else:
        raise ValueError("invalid providers")
    out = []
    for name in raw:
        name = name.strip().lower()
        name = ALIASES.get(name, name)
        if name not in PROVIDERS:
            raise ValueError("unknown provider: %s (valid: %s)" % (name, ", ".join(PROVIDERS)))
        if name not in out:
            out.append(name)
    if not out:
        raise ValueError("providers must not be empty")
    return out


def _cache_key(providers=None):
    if providers is None:
        return "*"
    return ",".join(sorted(providers))


def _load_cache():
    try:
        with open(CACHE_PATH, encoding="utf-8", errors="replace") as fh:
            data = json.load(fh)
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _cache_entry(cache, key, cache_s):
    entries = cache.get("entries")
    if not isinstance(entries, dict):
        return None
    entry = entries.get(key)
    if not isinstance(entry, dict):
        return None
    try:
        ts = float(entry.get("ts"))
    except (TypeError, ValueError):
        return None
    ttl = max(0.0, float(cache_s))
    if time.time() - ts > ttl:
        return None
    return entry


def _save_cache(cache, key, models, errors, sources):
    entries = cache.get("entries")
    if not isinstance(entries, dict):
        entries = {}
    entries[key] = {
        "ts": time.time(),
        "models": models,
        "errors": errors,
        "sources": sources,
    }
    payload = {"entries": entries}
    try:
        folder = os.path.dirname(CACHE_PATH)
        if folder and not os.path.isdir(folder):
            os.makedirs(folder, exist_ok=True)
        tmp = "%s.tmp.%d" % (CACHE_PATH, os.getpid())
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False)
        os.replace(tmp, CACHE_PATH)
    except OSError:
        pass


def _result(models, cached, errors, sources):
    return {
        "ok": True,
        "models": models,
        "count": len(models),
        "cached": bool(cached),
        "errors": errors,
        "sources": sources,
    }


def catalog(providers=None, cache_s=600):
    try:
        requested = _normalize_providers(providers)
        cache_s = float(cache_s)
    except (TypeError, ValueError) as exc:
        return {"ok": False, "err": str(exc)}

    key = _cache_key(None if providers is None else requested)
    cache = _load_cache()
    entry = _cache_entry(cache, key, cache_s)
    if entry is not None:
        models = entry.get("models") or []
        return _result(models, True, entry.get("errors") or {}, entry.get("sources") or {})

    or_key, di_key = _keys()
    secrets = [s for s in (or_key, di_key) if s]
    secrets.extend(s for s in _source_keys().values() if s)
    errors = {}
    sources = {}
    models = []
    seen = set()
    for name in requested:
        fetched, err = _FETCHERS[name](secrets)
        sources[name] = len(fetched)
        if err:
            errors[name] = _redact(err, secrets)
        for item in fetched:
            dedupe = (item["provider"], item["id"])
            if dedupe in seen:
                continue
            seen.add(dedupe)
            models.append(item)

    models.sort(key=lambda m: (m.get("provider", ""), m.get("id", "")))
    ok = any(name not in errors for name in requested)
    if not ok:
        return {
            "ok": False,
            "err": "; ".join("%s: %s" % (k, v) for k, v in sorted(errors.items())),
            "models": [],
            "count": 0,
            "cached": False,
            "errors": errors,
            "sources": sources,
        }
    _save_cache(cache, key, models, errors, sources)
    return _result(models, False, errors, sources)


def _tokens(text):
    return [t for t in re.split(r"[^0-9A-Za-z._/\-]+", text.lower()) if t]


def search(q, limit=20, providers=None, cache_s=600):
    query = str(q or "").strip()
    if not query:
        return {"ok": False, "err": "query required"}
    try:
        lim = int(limit)
    except (TypeError, ValueError):
        lim = 20
    lim = max(1, min(MAX_LIMIT, lim))

    cat = catalog(providers=providers, cache_s=cache_s)
    if not cat.get("ok"):
        return cat

    ql = query.lower()
    toks = _tokens(query)
    hits = []
    for item in cat["models"]:
        mid = item.get("id", "").lower()
        prov = item.get("provider", "").lower()
        score = 0
        if mid == ql:
            score += 100
        elif mid.startswith(ql):
            score += 60
        elif ql in mid:
            score += 40
        if prov == ql:
            score += 30
        elif ql in prov:
            score += 20
        for tok in toks:
            if tok in mid or tok in prov:
                score += 5
        if score > 0:
            hit = dict(item)
            hit["score"] = score
            hits.append(hit)
    hits.sort(key=lambda m: (-m["score"], m.get("provider", ""), m.get("id", "")))
    return {
        "ok": True,
        "query": query,
        "models": hits[:lim],
        "count": len(hits[:lim]),
        "total": len(hits),
        "cached": cat.get("cached", False),
        "errors": cat.get("errors") or {},
    }


def _print_table(res):
    if res.get("models") is not None:
        for item in res.get("models") or []:
            line = "%-16s %s" % (item.get("provider", ""), item.get("id", ""))
            if item.get("ctx"):
                line += "  ctx=%s" % item["ctx"]
            if item.get("score"):
                line = "%-4s %s" % (item["score"], line)
            print(line)
    for name, err in sorted((res.get("errors") or {}).items()):
        print("# %s: %s" % (name, err), file=sys.stderr)
    print("# count=%s cached=%s" % (res.get("count", 0), res.get("cached", False)))


def main(argv=None):
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="JSON izlaz")
    common.add_argument("--providers",
                        help="openrouter,deepinfra,local,groq,mistral,nvidia,zai (default svi)")
    common.add_argument("--cache-s", type=int, default=600, help="TTL kesa u sekundama")

    parser = argparse.ArgumentParser(
        prog="gama_models.py",

    )
    subs = parser.add_subparsers(dest="cmd")
    subs.add_parser("list", parents=[common], help="svi modeli")
    sp_search = subs.add_parser("search", parents=[common], help="pretraga modela")
    sp_search.add_argument("query")
    sp_search.add_argument("--limit", type=int, default=20)

    args = parser.parse_args(argv)
    if not args.cmd:
        parser.print_help()
        return 2

    if args.cmd == "search":
        res = search(args.query, limit=args.limit, providers=args.providers,
                     cache_s=args.cache_s)
    else:
        res = catalog(providers=args.providers, cache_s=args.cache_s)

    if args.json:
        print(json.dumps(res, ensure_ascii=False))
    elif not res.get("ok"):
        print("GRESKA: %s" % res.get("err"), file=sys.stderr)
    else:
        _print_table(res)
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
