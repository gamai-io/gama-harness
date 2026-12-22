#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_introspect.py — SAMOSPOZNAJA GAMA harness-a (GAMA_INTROSPECT_V1).

Cilj: harness moze TACNO opisati SAM SEBE (alate, skillove, module, cvorove
flote, pamcenje) bez halucinacije — svaka brojka/lista je izmjereno stanje
iz zivih izvora (HTTP / fajl-sistem), a ne iz pamcenja modela.

Izvor po polju:
  - gama_harness : HTTP GET http://127.0.0.1:7125/health         (verzija)
  - tools        : regex nad TOOLS listom u /opt/gama-harness/gama_harness.py
                   (NAMJERNO bez import-a gama_harness -> nema side-efekata)
  - skills       : broj podfoldera u /opt/gama-harness/gama_skills_lib
  - modules      : lista gama_*.py u /opt/gama-harness
  - nodes        : HTTP POST http://127.0.0.1:7200/fleet {"cmd":"who"}
  - memory       : HTTP GET http://127.0.0.1:8065/stats          (GAMA brain)

Sve vanjske provjere su DEFENSIVE (timeout 6s) i nikad ne pucaju —
u slucaju greske polje dobije {"...": {"_err": "..."}} ili None.

Upotreba:
  python3 gama_introspect.py        # self-test: about() + summary() + capabilities()

Integracija (harness moze pozvati summary() da tacno odgovori "ko si / sta mozes"):
  import gama_introspect as GI
  answer = GI.summary()          # kratak, grounded opis sistema na bosanskom
  caps   = GI.capabilities("napravi ponudu")   # sta sistem moze za taj upit
"""

import os
import re
import json
import urllib.parse
import urllib.request

try:
    import gama_brain_auth as _brain_auth
except Exception:  # pragma: no cover
    try:
        import sys as _sys
        _sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import gama_brain_auth as _brain_auth
    except Exception:
        _brain_auth = None

WORKDIR = os.path.dirname(os.path.abspath(__file__))
HARNESS_PY = os.path.join(WORKDIR, "gama_harness.py")
CONFIG_JSON = os.path.join(WORKDIR, "harness.json")

HARNESS_HTTP = os.environ.get("GAMA_HARNESS_HTTP", "http://127.0.0.1:7125").rstrip("/")
SKILLS_DIR = os.environ.get("GAMA_SKILLS_LIB", "/opt/gama-harness/gama_skills_lib")
FLEET_MOST = os.environ.get("GAMA_FLEET_MOST", "http://127.0.0.1:7200").rstrip("/")
BRAIN_HTTP = os.environ.get("GAMA_BRAIN_HTTP", "http://127.0.0.1:8065").rstrip("/")
OPENCODE_CFG = os.environ.get("GAMA_OPENCODE_CFG", "/opt/gama-harness/config/opencode.jsonc")

try:
    TIMEOUT = float(os.environ.get("GAMA_INTROSPECT_TIMEOUT", "6"))
except Exception:
    TIMEOUT = 6.0

# Flota je fan-out preko 11 cvorova (~7-8s) pa dobija malo veci, ali i dalje
# STROGO OGRANICEN timeout — nikad ne visi u nedogled. Override: env.
try:
    FLEET_TIMEOUT = float(os.environ.get("GAMA_INTROSPECT_FLEET_TIMEOUT", "12"))
except Exception:
    FLEET_TIMEOUT = 12.0


# ---------------------------------------------------------------- http helpers
def _get_json(url, timeout=None):
    """GET -> dict; nikad ne baca, vraca {"_err": "..."} na gresku."""
    try:
        hdrs = {"Accept": "application/json"}
        if _brain_auth is not None and url.startswith(BRAIN_HTTP):
            hdrs.update(_brain_auth.brain_headers())
        req = urllib.request.Request(url, headers=hdrs)
        with urllib.request.urlopen(req, timeout=(timeout or TIMEOUT)) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception as e:
        return {"_err": str(e)[:200]}


def _post_json(url, payload, timeout=None):
    """POST JSON -> dict; nikad ne baca."""
    try:
        data = json.dumps(payload).encode("utf-8")
        hdrs = {"Content-Type": "application/json", "Accept": "application/json"}
        if _brain_auth is not None and url.startswith(BRAIN_HTTP):
            hdrs.update(_brain_auth.brain_headers())
        req = urllib.request.Request(
            url, data=data,
            headers=hdrs)
        with urllib.request.urlopen(req, timeout=(timeout or TIMEOUT)) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception as e:
        return {"_err": str(e)[:200]}


def _harness_token():
    """Token iz env / /etc/gama-harness.env (SECRETS_ENV_V1); json fallback."""
    try:
        import sys as _sys
        _sys.path.insert(0, "/opt/gama-harness")
        import gama_secrets as _gs
        _gs.ensure_loaded()
    except Exception:
        pass
    _v = os.environ.get("GAMA_HARNESS_TOKEN") or os.environ.get("GAMA_HC_TOKEN") or os.environ.get("HARNESS_TOKEN")
    if _v:
        return _v
    try:
        with open(CONFIG_JSON, "r", encoding="utf-8") as f:
            cfg = json.load(f) or {}
        return str(cfg.get("hc_tok") or cfg.get("token") or "")
    except Exception:
        return ""


# ---------------------------------------------------------------- izvori
def _harness_health():
    return _get_json(HARNESS_HTTP + "/health")


def _count_tools():
    """Broj unosa u TOOLS listi (regex) — bez import-a gama_harness."""
    try:
        with open(HARNESS_PY, "r", encoding="utf-8") as f:
            src = f.read()
        i = src.index("\nTOOLS = [")
        j = src.index("\n]", i)
        names = re.findall(r'"name":\s*"([A-Za-z0-9_]+)"', src[i:j])
        return len(names)
    except Exception:
        return None


def _count_skills():
    """Broj skill foldera u /opt/gama-harness/gama_skills_lib."""
    try:
        return sum(1 for d in os.listdir(SKILLS_DIR)
                   if os.path.isdir(os.path.join(SKILLS_DIR, d)))
    except Exception:
        return None


def _list_modules():
    """Lista gama_*.py u /opt/gama-harness (bez .bak i slicnih)."""
    try:
        return sorted(f for f in os.listdir(WORKDIR)
                      if f.startswith("gama_") and f.endswith(".py"))
    except Exception:
        return []


def _fleet_nodes():
    """Cvorovi flote preko Oracle mosta :7200 (who)."""
    body = {"cmd": "who"}
    tok = _harness_token()
    if tok:
        body["tok"] = tok
    r = _post_json(FLEET_MOST + "/fleet", body, timeout=FLEET_TIMEOUT)
    if "_err" in r:
        return {"online": None, "total": None, "names": [], "offline": [], "_err": r["_err"]}
    res = r.get("results") or r.get("rezultati") or {}
    online, offline = [], []
    for n, v in res.items():
        if isinstance(v, dict) and v.get("ok"):
            online.append(n)
        else:
            offline.append(n)
    for n in (r.get("fails") or []):
        if n not in offline:
            offline.append(n)
    return {"online": len(online), "total": len(res),
            "names": sorted(res.keys()), "online_names": sorted(online),
            "offline": sorted(set(offline))}


def _brain_stats():
    """Statistika GAMA brain pamcenja (:8065/stats)."""
    return _get_json(BRAIN_HTTP + "/stats")


def _mcp_servers():
    """MCP serveri iz opencode konfiguracije (grounded, live fajl)."""
    try:
        with open(OPENCODE_CFG, "r", encoding="utf-8") as f:
            raw = f.read()
        raw = re.sub(r'^\s*//.*$', '', raw, flags=re.M)
        raw = re.sub(r'/\*.*?\*/', '', raw, flags=re.S)
        cfg = json.loads(raw)
        mcp = cfg.get("mcp") or {}
        names, disabled = [], []
        for k, v in mcp.items():
            if isinstance(v, dict) and v.get("enabled") is False:
                disabled.append(k)
            else:
                names.append(k)
        return {"total": len(names) + len(disabled), "enabled": sorted(names),
                "disabled": sorted(disabled), "names": sorted(mcp.keys())}
    except Exception as e:
        return {"_err": str(e)[:200], "total": None, "enabled": [], "disabled": [], "names": []}


def _providers():
    """Zivi LLM provajderi (mozgovi) iz providers.json."""
    try:
        with open(os.path.join(WORKDIR, "providers.json"), encoding="utf-8") as f:
            data = json.load(f)
        live, off = [], []
        for p in (data or []):
            if not isinstance(p, dict):
                continue
            nm = p.get("name")
            if not nm:
                continue
            if str(p.get("tier") or "") == "off":
                off.append(nm)
            else:
                live.append(nm)
        return {"total": len(live), "live": sorted(live), "off": sorted(off)}
    except Exception as e:
        return {"_err": str(e)[:150], "total": None, "live": [], "off": []}


# ---------------------------------------------------------------- API
def about(include_live=True):
    """Struktuirano, grounded samoopis harness-a. Nikad ne puca.

    Brojke alata/MCP/pluginova uzimaju se iz ZIVOG /health (254 / 18 / 18 / 50),
    ne iz regexa nad izvorom (stari regex davao 171).
    include_live=False preskace spore vanjske provjere (flota/memory) — koristi
    general profil za brz, javni identity odgovor.
    """
    try:
        health = _harness_health()
        if not isinstance(health, dict):
            health = {}
        ver = health.get("ver")
        tools = health.get("tools") if isinstance(health.get("tools"), int) else _count_tools()
        skills = _count_skills()
        modules = _list_modules()
        nodes = _fleet_nodes() if include_live else None
        memory = _brain_stats() if include_live else None
        mcp = _mcp_servers()
        if isinstance(health.get("mcp_servers"), int):
            mcp["total"] = health.get("mcp_servers")
        if isinstance(health.get("mcp_alive"), int):
            mcp["alive"] = health.get("mcp_alive")
        plugins = health.get("plugins") if isinstance(health.get("plugins"), dict) else {}
        prov = _providers()
        return {
            "gama_harness": ver,
            "tools": tools,
            "skills": skills,
            "modules": modules,
            "modules_count": len(modules),
            "nodes": nodes,
            "memory": memory,
            "mcp": mcp,
            "plugins": plugins,
            "providers": prov,
        }
    except Exception as e:
        return {"_err": "about: %s" % str(e)[:200]}


def capabilities(query):
    """Sta sistem moze za dati upit — preko /capability (UNIFIED_REGISTRY_V1)."""
    q = str(query or "").strip()
    if not q:
        return {"ok": False, "err": "prazan upit", "q": q, "results": []}
    try:
        url = HARNESS_HTTP + "/capability?q=" + urllib.parse.quote(q)
        r = _get_json(url)
        if "_err" in r:
            return {"ok": False, "q": q, "err": r["_err"], "results": []}
        results = r.get("results") or []
        return {"ok": bool(r.get("ok")), "q": q, "vec": r.get("vec"),
                "count": len(results), "results": results}
    except Exception as e:
        return {"ok": False, "q": q, "err": str(e)[:200], "results": []}


def _summary_profile(profile=""):
    """GAMACODE identity: general/GAMACODE_PROFILE=general -> GAMACODE ispis."""
    try:
        p = str(profile or os.environ.get("GAMACODE_PROFILE") or os.environ.get("GAMA_PROFILE") or "general").strip().lower()
    except Exception:
        p = "general"
    return p or "general"


def _summary_general():
    """Javni GAMACODE identity (general profil): zive brojke, bez flote/baze/ERP."""
    try:
        a = about(include_live=False)
        tools = a.get("tools")
        mcp = a.get("mcp") or {}
        mt = mcp.get("total")
        ma = mcp.get("alive")
        pl = a.get("plugins") or {}
        pn = pl.get("plugins") if isinstance(pl.get("plugins"), int) else None
        pt = pl.get("tools") if isinstance(pl.get("tools"), int) else None

        inv = []
        if isinstance(tools, int):
            inv.append("%d alata" % tools)
        if isinstance(mt, int):
            if isinstance(ma, int):
                inv.append("%d MCP servera (%d/%d zivih)" % (mt, ma, mt))
            else:
                inv.append("%d MCP servera" % mt)
        if isinstance(pn, int):
            if isinstance(pt, int):
                inv.append("%d pluginova (%d alata)" % (pn, pt))
            else:
                inv.append("%d pluginova" % pn)

        parts = ["Ja sam GAMACODE — general AI agent na vlastitoj infrastrukturi "
                 "(kod, istrazivanje, dokumenti i agentni alati)."]
        if inv:
            parts.append("Imam " + ", ".join(inv) + "; profil: general.")
        else:
            parts.append("Profil: general.")
        parts.append("Zajednicka memorija je dostupna.")
        parts.append("Benchmarkovne rezultate mjerim (sisters_health/bench) i ne izmisljam ih.")
        return " ".join(parts)
    except Exception as e:
        return "Ja sam GAMACODE — general AI agent na vlastitoj infrastrukturi. (samoopis: %s)" % str(e)[:120]


def summary(profile=""):
    """Kratak human tekst (bosanski) o sistemu — grounded u about(). Nikad ne puca.

    profile="general" (ili GAMACODE_PROFILE/GAMA_PROFILE=general) -> GAMACODE
    identity bez internih detalja. Svaki drugi profil -> stari ispis.
    """
    try:
        if _summary_profile(profile) == "general":
            return _summary_general()
        a = about()
        ver = a.get("gama_harness") or "nepoznato"
        tools = a.get("tools")
        skills = a.get("skills")
        mods = a.get("modules_count")
        nodes = a.get("nodes") or {}
        mem = a.get("memory") or {}

        parts = []
        parts.append("Ja sam GAMA harness (verzija %s) — jedinstveni agent koji spaja mozak i ruke "
                     "i izvrsava se na Contabo kontrolnom cvoru." % ver)

        # alati / skillovi / moduli
        inv = []
        if tools is not None:
            inv.append("%d ugradjenih alata" % tools)
        if skills is not None:
            inv.append("%d gotovih skillova" % skills)
        if mods:
            inv.append("%d gama_*.py modula" % mods)
        if inv:
            parts.append("Imam " + ", ".join(inv) + ".")

        # cvorovi
        if nodes.get("online") is not None:
            line = "U floti vidim %s/%s cvorova online" % (nodes.get("online"), nodes.get("total"))
            on = nodes.get("online_names") or []
            if on:
                line += " (" + ", ".join(on) + ")"
            off = nodes.get("offline") or []
            if off:
                line += "; nedostupni: " + ", ".join(off)
            parts.append(line + ".")
        else:
            parts.append("Flotu trenutno ne mogu procitati (%s)." % (nodes.get("_err") or "nema veze"))

        # pamcenje
        if mem.get("total") is not None:
            parts.append("Zajednicko pamcenje (GAMA brain): %s zapisa, %s vektorski ugradjeno."
                         % (mem.get("total"), mem.get("embedded")))

        # MCP serveri (grounded iz opencode konfiguracije)
        mcp = a.get("mcp") or {}
        if mcp.get("total"):
            ml = "Imam %d MCP servera" % mcp.get("total")
            en = mcp.get("enabled") or []
            if en:
                ml += " (" + ", ".join(en) + ")"
            dis = mcp.get("disabled") or []
            if dis:
                ml += "; iskljuceni: " + ", ".join(dis)
            parts.append(ml + ".")

        # mozgovi (LLM provajderi)
        prov = a.get("providers") or {}
        if prov.get("total"):
            parts.append("Mozgovi (LLM provajderi/modeli) koje mogu zvati: %d zivih (%s); plus lokalni (Oracle motor :8000, Vast GPU) "
                         "i sestrinski agenti: opencode, claude, codex (openhands ako je config)."
                         % (prov.get("total"), ", ".join(prov.get("live") or [])))

        parts.append("Mogu: upravljati masinama (HC/SSH/GUI), praviti dokumente, ponude i PDF, "
                     "citati SQL baze (vp2026/mp2026), pretrazivati web, glas (TTS/STT), "
                     "medije (slika/video/OCR), slati fajlove i poruke, te rjesavati slozene "
                     "zadatke preko svarm/DAG roja agenata.")

        if not (a.get("modules")):
            parts.append("(Napomena: listu modula nisam mogao procitati.)")
        return " ".join(parts)
    except Exception as e:
        return "GAMA harness — nisam mogao sastaviti samoopis (%s)." % str(e)[:160]


# ---------------------------------------------------------------- self-test
def _selftest():
    print("=== about() ===")
    print(json.dumps(about(), ensure_ascii=False, indent=2))
    print()
    print("=== summary() ===")
    print(summary())
    print()
    print("=== capabilities('napravi ponudu') ===")
    caps = capabilities("napravi ponudu")
    print("ok=%s count=%s" % (caps.get("ok"), caps.get("count")))
    for it in (caps.get("results") or [])[:3]:
        print("  - [%s] %s" % (it.get("kind"), it.get("name")))
    print()
    print("=== capabilities('ko si / sta mozes') ===")
    caps2 = capabilities("ko si sta mozes")
    print("ok=%s count=%s" % (caps2.get("ok"), caps2.get("count")))
    for it in (caps2.get("results") or [])[:3]:
        print("  - [%s] %s" % (it.get("kind"), it.get("name")))


if __name__ == "__main__":
    _selftest()
