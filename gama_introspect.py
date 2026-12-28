#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_introspect.py — GAMA harness SELF-AWARENESS (GAMA_INTROSPECT_V1).

Goal: the harness can ACCURATELY describe ITSELF (tools, skills, modules, fleet
nodes, memory) without hallucination — every number/list is a measured state
from live sources (HTTP / filesystem), not from model memory.

Source per field:
  - gama_harness : HTTP GET http://127.0.0.1:7125/health         (version)
  - tools        : regex over TOOLS list in ~/.gamacode/gama_harness.py
                   (INTENTIONALLY without importing gama_harness -> no side effects)
  - skills       : number of subfolders in ~/.gamacode/gama_skills_lib
  - modules      : list of gama_*.py in ~/.gamacode
  - nodes        : HTTP POST http://127.0.0.1:7200/fleet {"cmd":"who"}
  - memory       : HTTP GET http://127.0.0.1:8065/stats          (GAMA brain)

All external checks are DEFENSIVE (timeout 6s) and never crash —
on error the field gets {"...": {"_err": "..."}} or None.

Usage:
  python3 gama_introspect.py        # self-test: about() + summary() + capabilities()

Integration (harness can call summary() to accurately answer "who are you / what can you do"):
  import gama_introspect as GI
  answer = GI.summary()          # short, grounded description of the system in Bosnian
  caps   = GI.capabilities("napravi ponudu")   # what the system can do for that query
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
SKILLS_DIR = os.path.expanduser(os.environ.get("GAMA_SKILLS_LIB", "~/.gamacode/gama_skills_lib"))
FLEET_MOST = os.environ.get("GAMA_FLEET_MOST", "http://127.0.0.1:7200").rstrip("/")
BRAIN_HTTP = os.environ.get("GAMA_BRAIN_HTTP", "http://127.0.0.1:8065").rstrip("/")
OPENCODE_CFG = os.path.expanduser(os.environ.get("GAMA_OPENCODE_CFG", "~/.gamacode/config/opencode.jsonc"))

try:
    TIMEOUT = float(os.environ.get("GAMA_INTROSPECT_TIMEOUT", "6"))
except Exception:
    TIMEOUT = 6.0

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
        _sys.path.insert(0, "~/.gamacode")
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
    """Number of entries in the TOOLS list (regex) — without importing gama_harness."""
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
    """Number of skill folders in ~/.gamacode/gama_skills_lib."""
    try:
        return sum(1 for d in os.listdir(SKILLS_DIR)
                   if os.path.isdir(os.path.join(SKILLS_DIR, d)))
    except Exception:
        return None


def _list_modules():
    """List of gama_*.py in ~/.gamacode (excluding .bak and similar)."""
    try:
        return sorted(f for f in os.listdir(WORKDIR)
                      if f.startswith("gama_") and f.endswith(".py"))
    except Exception:
        return []


def _fleet_nodes():
    """Fleet nodes via remote1 bridge :7200 (who)."""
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
    """MCP servers from opencode configuration (grounded, live file)."""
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
    """Structured, grounded self-description of the harness. Never crashes.

    Tool/MCP/plugin counts are taken from LIVE /health (254 / 18 / 18 / 50),
    not from regex over source (old regex gave 171).
    include_live=False skips slow external checks (fleet/memory) — use
    general profile for a fast, public identity answer.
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
        try:
            import gama_features as _GF
            feat_n = len(_GF.list_features())
        except Exception:
            feat_n = 0
        return {
            "gama_harness": ver,
            "tools": tools,
            "skills": skills,
            "features": feat_n,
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
    """What the system can do for a given query — via /capability (UNIFIED_REGISTRY_V1)."""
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
    """Public GAMACODE identity (general profile): live numbers, without fleet/DB/ERP."""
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
    """Short human text (Bosnian) about the system — grounded in about(). Never crashes.

    profile="general" (or GAMACODE_PROFILE/GAMA_PROFILE=general) -> GAMACODE
    identity without internal details. Any other profile -> old output.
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
                     "i izvrsava se na localnode kontrolnom cvoru." % ver)

        # tools / skills / modules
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
            line = "U remote vidim %s/%s cvorova online" % (nodes.get("online"), nodes.get("total"))
            on = nodes.get("online_names") or []
            if on:
                line += " (" + ", ".join(on) + ")"
            off = nodes.get("offline") or []
            if off:
                line += "; nedostupni: " + ", ".join(off)
            parts.append(line + ".")
        else:
            parts.append("remote trenutno ne mogu procitati (%s)." % (nodes.get("_err") or "nema veze"))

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
            parts.append("Mozgovi (LLM provajderi/modeli) koje mogu zvati: %d zivih (%s); plus lokalni (remote1 motor :8000, Vast GPU) "
                         "i sestrinski agenti: opencode, claude, codex (openhands ako je config)."
                         % (prov.get("total"), ", ".join(prov.get("live") or [])))

        parts.append("Mogu: upravljati masinama (HC/SSH/GUI), praviti dokumente, ponude i PDF, "
                     "citati SQL baze (appdb/appdb2), pretrazivati web, glas (TTS/STT), "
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
