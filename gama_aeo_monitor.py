#!/usr/bin/env python3
# GAMA_AEO_MONITOR_V1 (2026-10-15): nadzor AEO/SEO za example.com.
# Provjerava: llms.txt (AI mapa), robots.txt (da AI botovi NISU blokirani), sitemap,
# i JSON-LD Product na kljucnim proizvodima. Salje regresije na WhatsApp (bot) vlasniku.
import urllib.request, ssl, json, re, time, os

BASE = os.environ.get("GAMA_AEO_BASE", "https://example.com").rstrip("/")
OWNER = os.environ.get("GAMA_WATCH_OWNER", "38763277572")
WAHA_URL = os.environ.get("GAMA_WAHA_URL", "http://127.0.0.1:3000").rstrip("/")
WAHA_KEY = os.environ.get("GAMA_WAHA_KEY", "")
SESSION = os.environ.get("GAMA_WAHA_SESSION", "default")
STATE = "/opt/gama-harness/_aeo_state.json"
CTX = ssl._create_unverified_context()
UA = "Mozilla/5.0 (compatible; GAMA-AEO/1.0)"
AI_BOTS = ["GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "anthropic-ai",
           "PerplexityBot", "CCBot", "Google-Extended", "Bytespider"]
PROBE = ["/proizvod/masina-za-pjeskarenje-pjeskara/",
         "/proizvod/graco-t-max-6912-masina-za-gletovanje/",
         "/proizvod/graco-ultra-795-zrakom-farba/"]


def get(url, t=15):
    try:
        r = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(r, timeout=t, context=CTX) as x:
            return x.status, x.read(400000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:
        return None, str(e)[:80]


def wa_send(text):
    if os.path.exists("/opt/gama-harness/MUTE_ALERTS") or os.environ.get("GAMA_NOTIFY","")=="0":
        return "muted"
    try:
        body = json.dumps({"session": SESSION, "chatId": OWNER + "@c.us", "text": text}).encode()
        req = urllib.request.Request(WAHA_URL + "/api/sendText", data=body,
                                     headers={"Content-Type": "application/json", "X-Api-Key": WAHA_KEY})
        with urllib.request.urlopen(req, timeout=30, context=CTX) as r:
            return r.status
    except Exception as e:
        return "ERR:" + str(e)[:60]


def check():
    P = []
    # llms.txt
    s, b = get(BASE + "/llms.txt")
    if s != 200 or len(b) < 200:
        P.append("llms.txt problem (status=%s, len=%d)" % (s, len(b or "")))
    # robots.txt - AI botovi ne smiju biti blokirani
    s, rb = get(BASE + "/robots.txt")
    if s != 200:
        P.append("robots.txt nedostupan (%s)" % s)
    else:
        cur = None
        blocked = set()
        for ln in rb.splitlines():
            ln = ln.strip()
            m = re.match(r'(?i)user-agent:\s*(.+)', ln)
            if m:
                cur = m.group(1).strip()
            elif re.match(r'(?i)disallow:\s*/\s*$', ln) and cur:
                for bot in AI_BOTS:
                    if cur.lower() == bot.lower():
                        blocked.add(cur)
        if blocked:
            P.append("AI botovi BLOKIRANI u robots.txt: " + ", ".join(sorted(blocked)))
    # sitemap
    s, _ = get(BASE + "/sitemap_index.xml")
    if s != 200:
        P.append("sitemap_index.xml -> %s" % s)
    # JSON-LD Product na kljucnim stranicama
    for p in PROBE:
        s, h = get(BASE + p)
        if s != 200:
            P.append("stranica %s -> %s" % (p, s)); continue
        if '"@type":"Product"' not in h.replace(" ", "") and '"@type": "Product"' not in h:
            P.append("nema Product JSON-LD: %s" % p)
    return P


def main():
    P = check()
    st = {}
    try:
        st = json.load(open(STATE))
    except Exception:
        pass
    key = "|".join(P)
    prev = st.get("key", "")
    ts = st.get("ts", 0)
    if P:
        if key != prev or (time.time() - ts > 3600):
            wa_send("\u26A0\uFE0F AEO/seo example.com:\n" + "\n".join("\u2022 " + x for x in P[:10]))
            st = {"key": key, "ts": time.time()}
    else:
        if prev:
            wa_send("\u2705 AEO/seo example.com: sve OK ponovo.")
        st = {"key": "", "ts": time.time()}
    json.dump(st, open(STATE, "w"))
    print("AEO: " + (" | ".join(P) if P else "OK (llms.txt, robots, sitemap, JSON-LD Product)"))


if __name__ == "__main__":
    main()
