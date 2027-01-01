"""Extracted from gama_harness (_ext_prefixes_for) into gama_core.tools.ext_prefixes_for; live harness context resolved at call time."""


def _ext_prefixes_for(harness, text):
    """EXT_TRIGGERS_V1: which EXTERNAL MCP servers are needed for this query (by keywords)."""
    h = harness
    _EXT_SERVER_NAMES = h._EXT_SERVER_NAMES
    _folda = h._folda
    t = _folda(str(text or "").lower())
    out = []
    for _nm in _EXT_SERVER_NAMES:
        if _nm in t and _nm not in out:
            out.append(_nm)
    if any(k in t for k in ("internet", "web", "sajt", "site", "istrazi", "research", "scrape", "crawl", "pretrazi", "skini sa", "url", "stranic", "clanak", "link", "pdf sa", "na netu", "pretraga", "google", "vijest", "novos")):
        out += ["firecrawl", "tavily", "scrapling"]
    if any(k in t for k in ("kod", "funkcij", "klas", "simbol", "refaktor", "debug", "python", "skript", "program", "repo", "grep", "def ", "import ", "bug")):
        out += ["serena", "find_symbol", "get_symbols", "rename", "replace_symbol", "codebase"]
    if any(k in t for k in ("memorij", "graf", "znanje", "knowledge", "cognee", "pamet", "sjeti", "nauci")):
        out += ["cognee", "graphify"]
    if any(k in t for k in ("browser", "klikni na sajtu", "chrome", "playwright", "otvori sajt", "popuni formu", "prijavi se")):
        out += ["chrome", "playwright", "browser", "chrome-devtools"]
    if any(k in t for k in ("dokumentacij", "docs", "bibliotek", "api za", "context7", "how to", "primjer za")):
        out += ["context7"]
    if any(k in t for k in ("fajl", "file", "direktorij", "folder", "procitaj fajl", "listaj", "diraj")):
        out += ["filesystem"]
    return out

