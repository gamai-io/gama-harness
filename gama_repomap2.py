#!/usr/bin/env python3
"""gama_repomap2.py — Aider-style repo map (tree-sitter + fallback regex).

Samostalan alat: NE dira gama_harness.py. Gradi:
  1) simbole (def/class/function/method/import) po fajlu,
  2) graf referenci (ime -> fajlovi koji ga zovu; fajl -> fajl),
  3) PageRank nad fajlovima (obicna power iteracija, bez networkx),
  4) ranking simbola prema upitu + referencama + PageRanku,
  5) tree-like ispis u token budzetu (4 chars ~ 1 token).

Primjeri:
  python3 gama_repomap2.py --root /opt/gama-harness --query "tool exec" --budget 4000
  python3 gama_repomap2.py --root /opt/gama-harness/gama_repos/agentmujo-gms --query "chat" --json
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import time
from collections import Counter, defaultdict

# ----------------------------------------------------------------------------
# config
# ----------------------------------------------------------------------------
SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "dist", "build", "out",
    "__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".tox",
    ".venv", "venv", "env", ".idea", ".gradle", "target", "vendor",
    "lsp", "rustup", "toolchains", "goroot", ".cargo",
    ".next", ".nuxt", "coverage", "site-packages", ".serena", ".crush",
    # REPOMAP_SKIP_V2 (2026-12-13, mjereno: na /opt/gama-harness mapa repoa je trosila
    # 30-46 s CPU bez izlaza — jer je parsirala 1.2 GB `research/`, tri kopije harnessa
    # (3.7 MB svaka) i arhive; rezultat je i dalje None zbog timeouta).
    "dist_sync", "research", "archive", "archives", "backups", "backup", "_changes",
    ".venv-swe", ".venv_ftv", ".venv37", "patches", "logs", "shots", "tmp",
}
SKIP_FILE_RE = re.compile(r"(^\.#|\.bak($|_)|~$|\.pyc$|\.min\.(js|css)$)")
MAX_FILE_BYTES = 512 * 1024
MAX_FILES = int(os.environ.get("GAMA_REPOMAP_MAX_FILES", "1500") or 4000)
MAX_TOTAL_BYTES = int(os.environ.get("GAMA_REPOMAP_MAX_BYTES", str(48 * 1024 * 1024)) or (48 * 1024 * 1024))

# lang -> extensions
EXT_LANG = {
    ".py": "python", ".pyi": "python",
    ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript", ".cjs": "javascript",
    ".ts": "typescript", ".tsx": "tsx", ".mts": "typescript", ".cts": "typescript",
    ".go": "go",
    # regex fallback
    ".kt": "kotlin", ".kts": "kotlin", ".java": "java", ".cs": "csharp",
    ".rs": "rust", ".rb": "ruby", ".php": "php", ".swift": "swift",
    ".scala": "scala", ".c": "c", ".h": "c", ".cc": "cpp", ".cpp": "cpp",
    ".hpp": "cpp", ".hh": "cpp", ".m": "objc", ".mm": "objc",
}

TS_KINDS = {
    "python": {
        "function_definition": "def",
        "class_definition": "class",
    },
    "javascript": {
        "function_declaration": "function",
        "generator_function_declaration": "function",
        "class_declaration": "class",
        "method_definition": "method",
        "arrow_function": "function",
        "function_expression": "function",
    },
    "typescript": {
        "function_declaration": "function",
        "generator_function_declaration": "function",
        "class_declaration": "class",
        "abstract_class_declaration": "class",
        "method_definition": "method",
        "method_signature": "method",
        "interface_declaration": "interface",
        "type_alias_declaration": "type",
        "enum_declaration": "enum",
        "arrow_function": "function",
        "function_expression": "function",
    },
    "go": {
        "function_declaration": "function",
        "method_declaration": "method",
        "type_spec": "type",
    },
}
TS_KINDS["tsx"] = TS_KINDS["typescript"]

CLASS_LIKE = {"class_definition", "class_declaration", "abstract_class_declaration",
              "interface_declaration", "enum_declaration", "type_declaration"}
FUNC_LIKE = {"function_declaration", "generator_function_declaration",
             "method_definition", "function_definition", "method_declaration",
             "constructor_declaration"}

IMPORT_NODE = {
    "python": {"import_statement", "import_from_statement"},
    "javascript": {"import_statement"},
    "typescript": {"import_statement"},
    "tsx": {"import_statement"},
    "go": {"import_declaration"},
}
MODULE_RE = re.compile(r"""['"]([^'"]+)['"]""")
IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
STOP_NAMES = {
    "__init__", "__repr__", "__str__", "__len__", "__iter__", "__call__", "__eq__",
    "__hash__", "__enter__", "__exit__", "__getattr__", "__setattr__", "__getitem__",
    "__setitem__", "__contains__", "__bool__", "__del__", "__new__",
    "get", "set", "add", "put", "run", "start", "stop", "open", "close", "read",
    "write", "send", "recv", "load", "dump", "dumps", "loads", "copy", "clear",
    "update", "pop", "push", "insert", "remove", "append", "extend", "keys",
    "values", "items", "split", "join", "strip", "format", "encode", "decode",
    "main", "init", "setup", "teardown", "test", "render", "handle", "process",
    "execute", "call", "apply", "parse", "build", "create", "delete", "list",
    "find", "search", "filter", "map", "reduce", "sort", "next", "index",
}
KIND_WEIGHT = {"def": 1.0, "function": 1.0, "fun": 1.0, "method": 1.0, "func": 1.0,
               "class": 1.15, "interface": 1.15, "type": 1.1, "enum": 1.1,
               "val": 0.55, "import": 0.1}

# regex fallback patterns (ordered, first match wins per line)
REGEX_PATTERNS = {
    "python": [
        (re.compile(r"^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)\s*\("), "def"),
        (re.compile(r"^\s*class\s+([A-Za-z_]\w*)\s*[:(]"), "class"),
        (re.compile(r"^\s*(?:from|import)\s+([\w.]+)"), "import"),
    ],
    "javascript": [
        (re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s+\*?\s*([A-Za-z_]\w*)\s*\("), "function"),
        (re.compile(r"^\s*(?:export\s+)?(?:default\s+)?class\s+([A-Za-z_]\w*)"), "class"),
        (re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_]\w*)\s*=\s*(?:async\s*)?(?:function|\()"), "function"),
        (re.compile(r"^\s*import\s+.*?['\"]([^'\"]+)['\"]"), "import"),
    ],
    "typescript": [
        (re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:abstract\s+)?class\s+([A-Za-z_]\w*)"), "class"),
        (re.compile(r"^\s*(?:export\s+)?interface\s+([A-Za-z_]\w*)"), "interface"),
        (re.compile(r"^\s*(?:export\s+)?type\s+([A-Za-z_]\w*)\s*="), "type"),
        (re.compile(r"^\s*(?:export\s+)?enum\s+([A-Za-z_]\w*)"), "enum"),
        (re.compile(r"^\s*(?:export\s+)?(?:async\s+)?function\s+\*?\s*([A-Za-z_]\w*)\s*\("), "function"),
        (re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_]\w*)\s*=\s*(?:async\s*)?(?:function|\()"), "function"),
        (re.compile(r"^\s*import\s+.*?['\"]([^'\"]+)['\"]"), "import"),
    ],
    "go": [
        (re.compile(r"^func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)\s*\("), "function"),
        (re.compile(r"^type\s+([A-Za-z_]\w*)\s+(?:struct|interface|func|map|\[|\w)"), "type"),
        (re.compile(r"^import\s+(?:\w+\s+)?[\"`]([^\"`]+)[\"`]"), "import"),
        (re.compile(r"^\s+[\"`]([^\"`]+)[\"`]\s*$"), "import"),
    ],
    "kotlin": [
        (re.compile(r"^\s*(?:data\s+|sealed\s+|abstract\s+|open\s+|internal\s+|private\s+|public\s+|protected\s+)*(?:class|object|interface)\s+([A-Za-z_]\w*)"), "class"),
        (re.compile(r"^\s*(?:[a-z]+\s+)*fun\s+(?:<[^>]*>\s*)?(?:[A-Za-z_][\w.<>?]*\.)?([A-Za-z_]\w*)\s*\("), "fun"),
        (re.compile(r"^\s*(?:val|var)\s+([A-Za-z_]\w*)\s*[:=]"), "val"),
        (re.compile(r"^\s*(?:import|package)\s+([\w.]+)"), "import"),
    ],
    "java": [
        (re.compile(r"^\s*(?:public\s+|private\s+|protected\s+|abstract\s+|final\s+|static\s+)*(?:class|interface|enum|record)\s+([A-Za-z_]\w*)"), "class"),
        (re.compile(r"^\s*(?:@\w+\s*)*(?:public|private|protected)\s+(?:static\s+|final\s+|abstract\s+|synchronized\s+|native\s+)*[\w<>\[\], ?.]+\s+([A-Za-z_]\w*)\s*\("), "method"),
        (re.compile(r"^\s*import\s+([\w.]+)"), "import"),
    ],
    "csharp": [
        (re.compile(r"^\s*(?:public\s+|private\s+|protected\s+|internal\s+|abstract\s+|sealed\s+|static\s+)*(?:class|interface|record|struct|enum)\s+([A-Za-z_]\w*)"), "class"),
        (re.compile(r"^\s*(?:public|private|protected|internal)\s+(?:static\s+|async\s+|virtual\s+|override\s+|sealed\s+)*[\w<>\[\], ?.]+\s+([A-Za-z_]\w*)\s*\("), "method"),
        (re.compile(r"^\s*using\s+([\w.]+)"), "import"),
    ],
    "rust": [
        (re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)*(?:struct|enum|trait|union)\s+([A-Za-z_]\w*)"), "type"),
        (re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?fn\s+([A-Za-z_]\w*)"), "fn"),
        (re.compile(r"^\s*(?:pub\s+)?(?:mod|use)\s+([A-Za-z_][\w:]*)"), "import"),
    ],
    "ruby": [
        (re.compile(r"^\s*(?:class|module)\s+([A-Z][\w:]*)"), "class"),
        (re.compile(r"^\s*def\s+(?:self\.)?([A-Za-z_]\w*[?!=]?)"), "def"),
    ],
    "php": [
        (re.compile(r"^\s*(?:abstract\s+|final\s+)?(?:class|interface|trait)\s+([A-Za-z_]\w*)"), "class"),
        (re.compile(r"^\s*(?:public|private|protected|static|\s)*function\s+([A-Za-z_]\w*)\s*\("), "function"),
    ],
    "swift": [
        (re.compile(r"^\s*(?:public\s+|private\s+|internal\s+|open\s+|final\s+)*(?:class|struct|enum|protocol|extension)\s+([A-Za-z_]\w*)"), "type"),
        (re.compile(r"^\s*(?:public\s+|private\s+|internal\s+|open\s+|static\s+|override\s+)*func\s+([A-Za-z_]\w*)"), "func"),
    ],
    "scala": [
        (re.compile(r"^\s*(?:case\s+)?(?:class|object|trait)\s+([A-Za-z_]\w*)"), "class"),
        (re.compile(r"^\s*(?:override\s+|private\s+|protected\s+)*def\s+([A-Za-z_]\w*)"), "def"),
    ],
    "c": [
        (re.compile(r"^\s*(?:typedef\s+)?(?:struct|enum|union)\s+([A-Za-z_]\w*)"), "type"),
        (re.compile(r"^[A-Za-z_][\w \t*]*\b([A-Za-z_]\w*)\s*\([^;]*$"), "function"),
    ],
}
REGEX_PATTERNS["tsx"] = REGEX_PATTERNS["typescript"]
REGEX_PATTERNS["cpp"] = REGEX_PATTERNS["c"]
REGEX_PATTERNS["objc"] = REGEX_PATTERNS["c"]


def est_tokens(text: str) -> int:
    return max(1, math.ceil(len(text) / 4))


# ----------------------------------------------------------------------------
# tree-sitter loading
# ----------------------------------------------------------------------------
def load_parsers():
    parsers, errors = {}, {}
    if os.environ.get("GAMA_REPOMAP_FORCE_REGEX") == "1":
        return {}, {"forced": "GAMA_REPOMAP_FORCE_REGEX=1"}
    try:
        from tree_sitter import Language, Parser
    except Exception as e:  # pragma: no cover
        return {}, {"tree_sitter": str(e)}
    mods = {
        "python": ("tree_sitter_python", None),
        "javascript": ("tree_sitter_javascript", None),
        "typescript": ("tree_sitter_typescript", "language_typescript"),
        "tsx": ("tree_sitter_typescript", "language_tsx"),
        "go": ("tree_sitter_go", None),
    }
    for lang, (modname, attr) in mods.items():
        try:
            mod = __import__(modname)
            fn = getattr(mod, attr) if attr else mod.language
            parsers[lang] = Parser(Language(fn()))
        except Exception as e:
            errors[lang] = f"{type(e).__name__}: {e}"
    return parsers, errors


# ----------------------------------------------------------------------------
# discovery
# ----------------------------------------------------------------------------
def iter_files(root: str):
    root = os.path.abspath(root)
    _seen = 0
    _bytes = 0
    for dirpath, dirnames, filenames in os.walk(root):
        if _seen >= MAX_FILES or _bytes >= MAX_TOTAL_BYTES:
            return
        dirnames[:] = sorted(d for d in dirnames
                             if d not in SKIP_DIRS and not d.startswith(".cache"))
        for fn in sorted(filenames):
            if SKIP_FILE_RE.search(fn):
                continue
            ext = os.path.splitext(fn)[1].lower()
            lang = EXT_LANG.get(ext)
            if not lang:
                continue
            full = os.path.join(dirpath, fn)
            try:
                size = os.path.getsize(full)
            except OSError:
                continue
            if size == 0 or size > MAX_FILE_BYTES:
                continue
            if _seen >= MAX_FILES or _bytes >= MAX_TOTAL_BYTES:
                return
            _seen += 1
            _bytes += size
            yield full, os.path.relpath(full, root).replace(os.sep, "/"), lang, size


# ----------------------------------------------------------------------------
# symbol extraction
# ----------------------------------------------------------------------------
def _slice(node, src: bytes) -> str:
    try:
        return src[node.start_byte:node.end_byte].decode("utf-8", "replace")
    except Exception:
        return ""


def _line_text(src: bytes, row: int) -> str:
    try:
        lines = src.splitlines()
        if 0 <= row < len(lines):
            return lines[row].decode("utf-8", "replace").strip()
    except Exception:
        pass
    return ""


def extract_ts(lang: str, parser, src: bytes, rel: str):
    """Return (symbols, imports). symbols: list of dicts."""
    syms, imports = [], []
    kinds = TS_KINDS.get(lang, {})
    imp_nodes = IMPORT_NODE.get(lang, set())
    try:
        tree = parser.parse(src)
    except Exception:
        return syms, imports
    stack = [(tree.root_node, ())]
    seen = set()
    while stack:
        node, chain = stack.pop()
        ntype = node.type

        if ntype in imp_nodes:
            for m in MODULE_RE.finditer(_slice(node, src)):
                imports.append(m.group(1))

        kind = kinds.get(ntype)
        name_node = None
        if kind:
            name_node = node.child_by_field_name("name")
            if name_node is None and ntype == "method_definition":
                name_node = node.child_by_field_name("name")
            if name_node is None and ntype in ("arrow_function", "function_expression"):
                # only named via parent declarator; skip here
                kind = None
        # JS/TS: const foo = () => {}
        if ntype in ("lexical_declaration", "variable_declaration", "field_definition"):
            for ch in node.children:
                if ch.type == "variable_declarator":
                    val = ch.child_by_field_name("value")
                    if val is not None and val.type in ("arrow_function", "function_expression", "function"):
                        nm = ch.child_by_field_name("name")
                        if nm is not None:
                            qname = ".".join(chain + (_slice(nm, src),))
                            sig = _line_text(src, ch.start_point[0])[:160]
                            key = (rel, qname, ch.start_point[0])
                            if key not in seen:
                                seen.add(key)
                                syms.append({"name": _slice(nm, src), "qname": qname,
                                             "kind": "function", "line": ch.start_point[0] + 1,
                                             "signature": sig})
        elif kind and name_node is not None:
            name = _slice(name_node, src)
            if name and re.match(r"^[A-Za-z_]\w*$", name):
                qname = ".".join(chain + (name,))
                key = (rel, qname, node.start_point[0])
                if key not in seen:
                    seen.add(key)
                    syms.append({"name": name, "qname": qname, "kind": kind,
                                 "line": node.start_point[0] + 1,
                                 "signature": _line_text(src, node.start_point[0])[:160]})

        next_chain = chain
        if ntype in CLASS_LIKE and name_node is not None:
            nm = _slice(name_node, src)
            if nm and re.match(r"^[A-Za-z_]\w*$", nm):
                next_chain = chain + (nm,)
        for ch in reversed(node.children):
            stack.append((ch, next_chain))
    return syms, imports


def extract_regex(lang: str, text: str, rel: str):
    syms, imports = [], []
    pats = REGEX_PATTERNS.get(lang, [])
    if not pats:
        return syms, imports
    seen = set()
    for i, line in enumerate(text.splitlines(), 1):
        if len(line) > 2000:
            continue
        for pat, kind in pats:
            m = pat.search(line)
            if not m:
                continue
            name = m.group(1)
            if kind == "import":
                imports.append(name)
                break
            if not re.match(r"^[A-Za-z_]\w*[?!=]?$", name):
                continue
            key = (name, i)
            if key in seen:
                break
            seen.add(key)
            syms.append({"name": name, "qname": name, "kind": kind, "line": i,
                         "signature": line.strip()[:160]})
            break
    return syms, imports


# ----------------------------------------------------------------------------
# graph + pagerank
# ----------------------------------------------------------------------------
def pagerank(nodes, edges, personal, iters=40, damping=0.85):
    n = len(nodes)
    if n == 0:
        return {}
    idx = {f: i for i, f in enumerate(nodes)}
    out = [0.0] * n
    incoming = [[] for _ in range(n)]
    for (src, dst), w in edges.items():
        i, j = idx.get(src), idx.get(dst)
        if i is None or j is None or i == j:
            continue
        w = max(0.05, float(w))
        out[i] += w
        incoming[j].append((i, w))
    psum = sum(personal.values()) or 1.0
    p = [personal.get(f, 0.0) / psum for f in nodes]
    rank = p[:]
    for _ in range(iters):
        new = [0.0] * n
        dangling = 0.0
        for i in range(n):
            if out[i] == 0.0:
                dangling += rank[i]
        base = [(1.0 - damping) * pi for pi in p]
        for i in range(n):
            new[i] = base[i] + damping * dangling * p[i]
        for j in range(n):
            acc = 0.0
            for i, w in incoming[j]:
                acc += rank[i] * (w / out[i])
            new[j] += damping * acc
        delta = sum(abs(new[i] - rank[i]) for i in range(n))
        rank = new
        if delta < 1e-7:
            break
    return dict(zip(nodes, rank))


def norm_query(q: str):
    return [t for t in re.findall(r"[A-Za-z0-9_]+", q.lower()) if len(t) >= 2]


def sym_match(sym, terms):
    if not terms:
        return 0.0
    name = sym["name"].lower()
    qname = sym["qname"].lower()
    score = 0.0
    for t in terms:
        if t == name:
            score += 3.0
        elif name.startswith(t) or t in name:
            score += 1.6
        elif t in qname:
            score += 0.8
    return score


# ----------------------------------------------------------------------------
# core build
# ----------------------------------------------------------------------------
def build_map(root: str, query: str = "", budget: int = 4000,
              max_sym_per_file: int = 12) -> dict:
    t0 = time.time()
    root = os.path.abspath(root)
    parsers, parser_errors = load_parsers()
    terms = norm_query(query)

    files = {}
    symbols = defaultdict(list)
    imports = defaultdict(list)
    backend = Counter()

    for full, rel, lang, size in iter_files(root):
        try:
            raw = open(full, "rb").read()
        except OSError:
            continue
        src = raw.decode("utf-8", "replace")
        if lang in parsers:
            syms, imps = extract_ts(lang, parsers[lang], raw, rel)
            backend[f"tree-sitter:{lang}"] += 1
        else:
            syms, imps = extract_regex(lang, src, rel)
            backend[f"regex:{lang}"] += 1
        files[rel] = {"size": size, "lang": lang, "lines": src.count("\n") + 1, "text": src}
        symbols[rel] = syms
        imports[rel] = imps

    code_files = sorted(files)
    # name -> defining files (only real definitions, not imports)
    name_defs = defaultdict(set)
    for rel, syms in symbols.items():
        for s in syms:
            name_defs[s["name"]].add(rel)

    # reference scan
    refs = Counter()
    xrefs = Counter()                  # refs from files other than the defining file
    ref_files = defaultdict(Counter)   # symbol name -> file -> count
    edges = Counter()
    for rel in code_files:
        text = files[rel]["text"]
        local = Counter()
        for m in IDENT_RE.finditer(text):
            tok = m.group(0)
            defs = name_defs.get(tok)
            if not defs:
                continue
            local[tok] += 1
            ref_files[tok][rel] += 1
            cross = False
            for d in defs:
                if d != rel:
                    edges[(rel, d)] += 1
                    cross = True
            if cross:
                xrefs[tok] += 1
        for tok, c in local.items():
            refs[tok] += c

    # import edges (light)
    stems = defaultdict(set)
    for rel in code_files:
        stem = os.path.splitext(os.path.basename(rel))[0]
        stems[stem].add(rel)
    for rel, imps in imports.items():
        for mod in imps:
            last = mod.split(".")[-1].split("/")[-1]
            for dst in stems.get(last, ()):
                if dst != rel:
                    edges[(rel, dst)] += 0.3

    # personalization for PageRank
    personal = {f: 1.0 for f in code_files}
    if terms:
        for rel, syms in symbols.items():
            hit = 0
            for s in syms:
                if sym_match(s, terms) > 0:
                    hit += 1
            if hit:
                personal[rel] = 1.0 + min(8.0, 2.0 * math.log1p(hit))
            if any(t in rel.lower() for t in terms):
                personal[rel] = personal.get(rel, 1.0) * 1.5
    ranks = pagerank(code_files, edges, personal)
    max_rank = max(ranks.values()) if ranks else 1.0
    rank_norm = {f: (r / max_rank if max_rank else 0.0) for f, r in ranks.items()}

    # all symbols ranked
    all_syms = []
    for rel, syms in symbols.items():
        for s in syms:
            m = sym_match(s, terms)
            r = refs.get(s["name"], 0)
            kw = KIND_WEIGHT.get(s["kind"], 0.9)
            df = len(ref_files.get(s["name"], ()))
            idf = math.log((1.0 + len(code_files)) / (1.0 + df)) / math.log(1.0 + len(code_files))
            idf = max(0.03, idf)
            xr = xrefs.get(s["name"], 0)
            ref_part = 1.0 + 3.0 * math.log1p(xr) * (idf ** 1.5)
            score = kw * (1.0 + 3.0 * m) * ref_part * (0.15 + 6.0 * rank_norm.get(rel, 0.0))
            if m == 0.0:
                if s["name"].lower() in STOP_NAMES:
                    score *= 0.02
                if s["name"].startswith("_"):
                    score *= 0.6
                if len(s["name"]) <= 3:
                    score *= 0.6
            all_syms.append({**s, "file": rel, "refs": r, "xrefs": xr, "score": round(score, 4)})
    all_syms.sort(key=lambda x: (-x["score"], x["file"], x["line"]))

    # file ordering: best symbol score per file, then rank
    file_score = defaultdict(float)
    for s in all_syms:
        file_score[s["file"]] = max(file_score[s["file"]], s["score"])
    ordered_files = sorted(code_files, key=lambda f: (-file_score.get(f, 0.0), -rank_norm.get(f, 0.0), f))

    # ---- render within token budget ----
    total_syms = sum(len(v) for v in symbols.values())
    header = (f"{os.path.basename(root)}/  ({len(files)} files, {total_syms} symbols, "
              f"{len(ordered_files)} ranked, budget {budget} tokens)")
    lines = [header]
    used = est_tokens(header)
    included = []
    for rel in ordered_files:
        if used >= budget:
            break
        syms = [s for s in all_syms if s["file"] == rel]
        if not syms:
            continue
        fhead = f"{rel}  [{files[rel]['lang']}, {files[rel]['lines']}L, rank {rank_norm.get(rel, 0):.2f}]"
        cand = [fhead]
        for s in syms[:max_sym_per_file]:
            line = f"  {s['kind']} {s['qname']} (L{s['line']}) refs={s['refs']} cross={s.get('xrefs', 0)}"
            cand.append(line)
        block = "\n".join(cand)
        need = est_tokens(block)
        if used + need > budget:
            # try to fit a shrunk block (at least the file header + 1 symbol)
            room_lines = []
            for ln in cand:
                if used + est_tokens("\n".join(room_lines + [ln])) > budget:
                    break
                room_lines.append(ln)
            if len(room_lines) < 2:
                break
            block = "\n".join(room_lines)
            need = est_tokens(block)
        lines.append(block)
        used += need
        included.append(rel)

    text = "\n".join(lines)
    elapsed_ms = int((time.time() - t0) * 1000)

    top_syms = []
    for s in all_syms[:10]:
        top_syms.append({
            "name": s["name"], "qname": s["qname"], "kind": s["kind"],
            "file": s["file"], "line": s["line"], "refs": s["refs"], "xrefs": s.get("xrefs", 0),
            "score": s["score"],
            "ref_files": [f for f, _ in ref_files.get(s["name"], Counter()).most_common(5)],
        })

    return {
        "root": root,
        "query": query,
        "budget_tokens": budget,
        "used_tokens_est": used,
        "ms": elapsed_ms,
        "files_scanned": len(files),
        "symbols_total": total_syms,
        "files_included": len(included),
        "output_chars": len(text),
        "output_bytes": len(text.encode("utf-8")),
        "backends": dict(backend),
        "parser_errors": parser_errors,
        "includes_gama_harness_py": "gama_harness.py" in included,
        "included": included,
        "graph": {"nodes": len(code_files), "edges": len(edges),
                  "cross_file_refs": sum(edges.values())},
        "top_symbols": top_syms,
        "map": text,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Aider-style repo map (tree-sitter)")
    ap.add_argument("--root", default=".", help="repo root")
    ap.add_argument("--query", default="", help="query for ranking")
    ap.add_argument("--budget", type=int, default=4000, help="token budget")
    ap.add_argument("--json", action="store_true", help="JSON output")
    ap.add_argument("--max-symbols-per-file", type=int, default=12)
    args = ap.parse_args(argv)
    if not os.path.isdir(args.root):
        sys.stderr.write(f"root nije direktorij: {args.root}\n")
        return 2
    res = build_map(args.root, args.query, args.budget, args.max_symbols_per_file)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(res["map"])
        print(f"\n-- {res['files_scanned']} files, {res['symbols_total']} symbols, "
              f"{res['files_included']} shown, ~{res['used_tokens_est']}/{res['budget_tokens']} tokens, "
              f"{res['ms']} ms, {res['output_bytes']} B, GAMA_HARNESS={res['includes_gama_harness_py']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
