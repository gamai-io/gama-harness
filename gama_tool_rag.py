#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gama_tool_rag.py — Lexical RAG for selecting RELEVANT tools (reduces context).

Problem: the harness sends ~87 OpenAI tool-schemas on EVERY call. This module
builds a lightweight lexical index (name + description, lowercase, diacritic folding) and
returns a ranked SUBSET of relevant tools, with a guaranteed CORE set.

Standalone module: pure stdlib + optional `requests`. Changes nothing else.

Integration (3 lines) for a caller that has `all_tools()` and `query`:
    from gama_tool_rag import pick
    _tools = pick(query, all_tools(), k=12, core_names=("gama_ask","sql","ponuda","doc"))
    resp = llm_chat(messages, tools=_tools, tool_choice="auto", model=_model)

CLI:
    python3 gama_tool_rag.py "napravi ponudu za kupca"
    python3 gama_tool_rag.py "posalji pdf na whatsapp" --k 8
    python3 gama_tool_rag.py --list            # list all loaded tools
    python3 gama_tool_rag.py --demo "sql upit" # use built-in demo list
    python3 gama_tool_rag.py "x" --json        # machine output
"""

from __future__ import annotations

import json
import math
import os
import re
import sys
import unicodedata
from collections import Counter

try:
    import requests  # noqa: F401  (opciono; ne koristi se za scoring)
    _HAS_REQUESTS = True
except Exception:  # pragma: no cover
    _HAS_REQUESTS = False

# ---------------------------------------------------------------------------
# Konfiguracija
# ---------------------------------------------------------------------------
HARNESS_PATH = os.path.expanduser(os.environ.get("GAMA_HARNESS_PATH", "~/.gamacode/gama_harness.py"))

DEFAULT_CORE = (
    "gama_ask",
    "memory_search",
    "sql",
    "ponuda",
    "doc",
    "shell",
    "hc",
    "web_search",
)

_STOP = frozenset((
    "za", "na", "u", "i", "o", "se", "da", "je", "mi", "moj", "moja", "mi",
    "the", "a", "an", "to", "of", "for", "with", "and", "or", "on", "in",
    "is", "are", "be", "by", "it", "as", "at", "me", "my", "we", "you",
))

# Dijakritika (bosanski) -> ASCII.
_DIAC_MAP = str.maketrans({
    "č": "c", "ć": "c", "š": "s", "ž": "z", "đ": "d",
    "Č": "c", "Ć": "c", "Š": "s", "Ž": "z", "Đ": "d",
})

_TOKEN_RE = re.compile(r"[a-z0-9_]+")

_W_NAME = 3.0          # token pogodak u imenu
_W_NAME_SUB = 1.5
_W_DOC = 1.0           # token u opisu
_W_PHRASE = 4.0        # cijelo ime (underscore->space) prisutno u upitu


# ---------------------------------------------------------------------------
# Normalizacija / tokenizacija
# ---------------------------------------------------------------------------
def _fold(s) -> str:
    """Lowercase + fold dijakritike + strip combining marks."""
    if not s:
        return ""
    s = str(s).lower().translate(_DIAC_MAP)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return s


def _tokens(s):
    """Tokens (folded) without stop-words and single-letter words."""
    return [t for t in _TOKEN_RE.findall(_fold(s)) if len(t) >= 2 and t not in _STOP]


def _tool_name(t) -> str:
    if not isinstance(t, dict):
        return ""
    fn = t.get("function") if isinstance(t.get("function"), dict) else t
    return str(fn.get("name") or "")


def _tool_desc(t) -> str:
    if not isinstance(t, dict):
        return ""
    fn = t.get("function") if isinstance(t.get("function"), dict) else t
    parts = [str(fn.get("description") or "")]
    params = fn.get("parameters")
    if isinstance(params, dict):
        props = params.get("properties")
        if isinstance(props, dict):
            for pname, pdef in props.items():
                parts.append(str(pname))
                if isinstance(pdef, dict) and pdef.get("description"):
                    parts.append(str(pdef["description"]))
    return " ".join(parts)


def _doc_text(t) -> str:
    return "%s %s" % (_tool_name(t), _tool_desc(t))


# ---------------------------------------------------------------------------
# Indeks + scoring
# ---------------------------------------------------------------------------
def _build_index(tools):
    docs = []            # list[set[str]]
    idf = {}
    df = Counter()
    for t in tools:
        toks = set(_tokens(_doc_text(t)))
        docs.append(toks)
        for tok in toks:
            df[tok] += 1
    n = max(1, len(tools))
    for tok, c in df.items():
        idf[tok] = math.log((n + 1) / (c + 1)) + 1.0
    return docs, idf


def rank(query, tools, k=12, core_names=DEFAULT_CORE):
    """
    Return list (score, index, is_core) sorted: CORE first, then by score desc.

    - query: user text
    - tools: OpenAI list of schemas
    - k: target number of tools (CORE is NEVER dropped, even if > k)
    - core_names: names that are ALWAYS included if present in `tools`
    """
    tools = [t for t in (tools or []) if isinstance(t, dict) and _tool_name(t)]
    if not tools:
        return []

    core_names = tuple(core_names or DEFAULT_CORE)
    by_name = {_tool_name(t): i for i, t in enumerate(tools)}

    docs, idf = _build_index(tools)

    q = _tokens(query or "")
    qset = set(q)
    qstr = " " + " ".join(q) + " "

    scores = []
    for i, t in enumerate(tools):
        name = _fold(_tool_name(t))
        name_tokens = set(_TOKEN_RE.findall(name))
        name_sub = name.replace("_", "")
        doc = docs[i]
        s = 0.0
        for qt in qset:
            w = idf.get(qt, 0.5)
            if qt in name_tokens:
                s += _W_NAME * w
            elif qt in name_sub:
                s += _W_NAME_SUB * w
            if qt in doc:
                s += _W_DOC * w
        name_phrase = name.replace("_", " ")
        if name_phrase and (" " + name_phrase + " ") in qstr:
            s += _W_PHRASE
        scores.append((s, i))

    score_by_idx = {i: s for (s, i) in scores}
    core_found = []
    for cn in core_names:
        if cn in by_name:
            core_found.append(by_name[cn])
    core_idx = set(core_found)

    rest = [(s, i) for (s, i) in scores if i not in core_idx]
    rest.sort(key=lambda x: (-x[0], _tool_name(tools[x[1]])))

    out = [(score_by_idx.get(i, 0.0), i, True) for i in core_found]
    target = max(k, len(core_found))            # CORE se nikad ne odbacuje
    for s, i in rest:
        if len(out) >= target:
            break
        out.append((s, i, False))
    return out


def pick(query, tools, k=12, core_names=DEFAULT_CORE):
    """
    Return a ranked SUBSET of OpenAI tool-schemas for the given query.

    Always includes CORE (core_names) + best-ranked others, up to `k`.
    If CORE is larger than k, returns the entire CORE (so the model never loses basic capabilities).

    :param query: user text
    :param tools: list of OpenAI schema dicts
    :param k: target number of tools
    :param core_names: iterable of names that are always included
    :return: list[dict] — subset of `tools`
    """
    tools = [t for t in (tools or []) if isinstance(t, dict) and _tool_name(t)]
    ranked = rank(query, tools, k=k, core_names=core_names)
    return [tools[i] for (_s, i, _c) in ranked]


# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
_TOOL_LINE_RE = re.compile(
    r'"name":\s*"([A-Za-z0-9_]+)",\s*"description":\s*"(.*?)",\s*"parameters"'
)


def load_harness_tools(path=HARNESS_PATH):
    """
    Read (name, description) from gama_harness.py via regex.
    INTENTIONALLY without `import` — the harness has side effects (server/MCP).
    Return list of OpenAI-like schema dicts; [] if it fails.
    """
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            src = f.read()
    except Exception:
        return []
    seen = set()
    out = []
    for m in _TOOL_LINE_RE.finditer(src):
        name, desc = m.group(1), m.group(2)
        if name in seen:
            continue
        seen.add(name)
        out.append({"type": "function",
                    "function": {"name": name, "description": desc, "parameters": {}}})
    return out


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------
def health():
    """Quick self-check of the module and tool source."""
    present = os.path.isfile(HARNESS_PATH)
    tools = load_harness_tools(HARNESS_PATH) if present else []
    return {
        "ok": True,
        "module": "gama_tool_rag",
        "python": sys.version.split()[0],
        "requests": _HAS_REQUESTS,
        "harness_path": HARNESS_PATH,
        "harness_present": present,
        "harness_tools_loaded": len(tools),
        "default_core": list(DEFAULT_CORE),
    }


# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
_DEMO_TOOLS = [
    {"type": "function", "function": {"name": "ponuda", "description": "Create a GAMA quote via brza_ponuda.py for a customer (PDF on dispatcher desktop)."}},
    {"type": "function", "function": {"name": "sql", "description": "Read-only SQL query over GAMA databases (appdb/appdb2): customers, items, prices, stock, turnover."}},
    {"type": "function", "function": {"name": "gama_ask", "description": "Ask GAMA engine knowledge (databases, VAT, customers, web) in plain language."}},
    {"type": "function", "function": {"name": "mail", "description": "Send an email via configured SMTP with optional attachments."}},
    {"type": "function", "function": {"name": "wa_send", "description": "Send WhatsApp text to a number (owner/whitelist only)."}},
    {"type": "function", "function": {"name": "wa_send_file", "description": "Send a FILE (PDF/image/doc) to WhatsApp via WAHA."}},
    {"type": "function", "function": {"name": "make_doc", "description": "Create a Word (docx) or Excel (xlsx) document and save it."}},
    {"type": "function", "function": {"name": "make_pdf", "description": "Create a PDF document and return it in chat."}},
    {"type": "function", "function": {"name": "web_search", "description": "Search the web (DuckDuckGo) and return links."}},
    {"type": "function", "function": {"name": "shell", "description": "Run a shell (cmd) command and return output."}},
    {"type": "function", "function": {"name": "hc", "description": "Run an HC command on ANY fleet machine (screenshot, run, type, key, tap)."}},
    {"type": "function", "function": {"name": "fleet_status", "description": "Live status svih cvorova remote (online/offline)."}},
    {"type": "function", "function": {"name": "ocr", "description": "Procita tekst sa slike (OCR)."}},
    {"type": "function", "function": {"name": "image", "description": "Generate an image from the description (AI)."}},
    {"type": "function", "function": {"name": "kalkul", "description": "Deterministicka poslovna kalkulacija: rabat, PDV (17%), marza/markup."}},
    {"type": "function", "function": {"name": "notify", "description": "Javi vlasniku na WhatsApp kratko stanje + link."}},
]


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _cli(argv):
    import argparse

    p = argparse.ArgumentParser(description="Lexical tool RAG — izaberi relevantne alate za upit.")
    p.add_argument("query", nargs="?", default="napravi ponudu za kupca", help="korisnicki upit")
    p.add_argument("--k", type=int, default=12, help="ciljni broj alata (default 12)")
    p.add_argument("--core", default=None, help="comma lista CORE imena (default ugradjeni)")
    p.add_argument("--file", default=HARNESS_PATH, help="putanja gama_harness.py")
    p.add_argument("--demo", action="store_true", help="koristi ugradjenu demo listu")
    p.add_argument("--list", action="store_true", help="izlistaj sve ucitane alate i izadji")
    p.add_argument("--json", action="store_true", help="strojni (JSON) izlaz")
    args = p.parse_args(argv)

    core = tuple(x.strip() for x in args.core.split(",") if x.strip()) if args.core else DEFAULT_CORE

    if args.demo:
        source, tools = "demo", list(_DEMO_TOOLS)
    else:
        tools = load_harness_tools(args.file)
        if tools:
            source = args.file
        else:
            source, tools = "demo", list(_DEMO_TOOLS)

    h = health()

    if args.list:
        print("# source: %s (%d alata)" % (source, len(tools)))
        for t in tools:
            print("  - %s" % _tool_name(t))
        return 0

    ranked = rank(args.query, tools, k=args.k, core_names=core)

    if args.json:
        print(json.dumps({
            "health": h,
            "source": source,
            "tools_total": len(tools),
            "query": args.query,
            "k": args.k,
            "core": list(core),
            "selected": [
                {"rank": n + 1, "name": _tool_name(tools[i]),
                 "score": round(s, 4), "core": bool(c)}
                for n, (s, i, c) in enumerate(ranked)
            ],
        }, ensure_ascii=False, indent=2))
        return 0

    print("== gama_tool_rag ==")
    print("health: python=%s requests=%s harness_present=%s harness_tools=%d"
          % (h["python"], h["requests"], h["harness_present"], h["harness_tools_loaded"]))
    print("source: %s (%d alata)" % (source, len(tools)))
    print("query : %s" % args.query)
    print("k=%d  core=%s" % (args.k, ",".join(core)))
    print("selected %d alata:" % len(ranked))
    for n, (s, i, c) in enumerate(ranked):
        tag = " [CORE]" if c else ""
        print("  %2d. %-22s score=%.3f%s" % (n + 1, _tool_name(tools[i]), s, tag))
    return 0


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
