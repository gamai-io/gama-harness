#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_repomap.py — Aider-style REPO-MAP za kod (GAMA_REPOMAP_V1).

Kompaktna mapa koda: fajlovi + kljucni simboli (funkcije/klase), rangirano po
relevantnosti (reference + poklapanje s upitom). Bez vanjskih zavisnosti.
Opciono se obogacuje graphify (ako postoji graph.json) i serena (LSP) ostaje kao
precizan simbol-lookup MCP za opencode.

Upotreba:
  python3 gama_repomap.py <putanja> [upit] [max_fajlova]
"""
import os
import re
import sys
import json
import math
import hashlib

EXTS = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".rs",
        ".java", ".cs", ".rb", ".php", ".c", ".h", ".cpp", ".sh", ".lua", ".sql"}
IGNORE = {".git", "node_modules", "__pycache__", "venv", ".venv", "dist",
          "build", ".cache", "checkpoints", ".next", ".turbo", "site-packages",
          "lsp", "rustup", "toolchains", "goroot", ".cargo"}
MAXFILES_SCAN = 4000
MAXSIZE = 400000

PAT = {
    ".py": [(re.compile(r'^(?P<i>[ \t]*)(?:async\s+)?def\s+(?P<n>\w+)', re.M), "fn"),
            (re.compile(r'^(?P<i>[ \t]*)class\s+(?P<n>\w+)', re.M), "class")],
}
RET = re.compile(r'(?:function|class)\s+([A-Za-z_$][\w$]*)')
RET2 = re.compile(r'(?:const|let|var|def|func|fn)\s+([A-Za-z_$][\w$]*)\s*[=(]')


def _sym_of(path, text):
    ext = os.path.splitext(path)[1].lower()
    out = []
    if ext in PAT:
        for rx, kind in PAT[ext]:
            for m in rx.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                out.append({"name": m.group("n"), "line": line, "kind": kind})
    else:
        for m in RET.finditer(text):
            out.append({"name": m.group(1), "line": text.count("\n", 0, m.start()) + 1, "kind": "fn"})
        for m in RET2.finditer(text):
            out.append({"name": m.group(1), "line": text.count("\n", 0, m.start()) + 1, "kind": "def"})
    # dedup
    seen = set(); res = []
    for s in out:
        k = (s["name"], s["line"])
        if k not in seen:
            seen.add(k); res.append(s)
    return res


def scan(root):
    files = []
    n = 0
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in IGNORE and not d.startswith(".")]
        for fn in fns:
            if os.path.splitext(fn)[1].lower() not in EXTS:
                continue
            fp = os.path.join(dp, fn)
            try:
                if os.path.getsize(fp) > MAXSIZE:
                    continue
                txt = open(fp, encoding="utf-8", errors="replace").read()
            except Exception:
                continue
            rel = os.path.relpath(fp, root)
            files.append({"path": rel, "syms": _sym_of(rel, txt), "text": txt})
            n += 1
            if n >= MAXFILES_SCAN:
                return files
    return files


def build_map(root, query="", max_files=20):
    files = scan(root)
    # reference counts imena
    allnames = {}
    for f in files:
        for s in f["syms"]:
            allnames[s["name"]] = allnames.get(s["name"], 0) + 1
    qtok = set(w for w in re.findall(r"[a-zA-Z0-9_]{3,}", (query or "").lower()))
    scored = []
    for f in files:
        score = 0.0
        for s in f["syms"]:
            score += 1.0 + math.log(1 + allnames.get(s["name"], 1))
        # bonus za upit
        hay = (f["path"] + " " + " ".join(s["name"] for s in f["syms"])).lower()
        score += 3.0 * sum(1 for t in qtok if t in hay)
        scored.append((score, f))
    scored.sort(key=lambda x: -x[0])
    lines = []
    for score, f in scored[:max_files]:
        if f["syms"] or score > 0:
            lines.append("%s  (score %.1f, %d simbola)" % (f["path"], score, len(f["syms"])))
            for s in sorted(f["syms"], key=lambda x: x["line"])[:12]:
                lines.append("    %-8s %-32s L%d" % (s["kind"], s["name"], s["line"]))
    if not files:
        return {"ok": False, "err": "nema code fajlova u: %s" % root, "root": root, "files": 0}
    return {"ok": True, "root": root, "files": len(files), "map": "\n".join(lines),
            "top": [{"path": f["path"], "score": round(sc, 2), "syms": len(f["syms"])} for sc, f in scored[:max_files]]}


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    query = sys.argv[2] if len(sys.argv) > 2 else ""
    mf = int(sys.argv[3]) if len(sys.argv) > 3 else 20
    print(json.dumps(build_map(root, query, mf), ensure_ascii=False)[:12000])


if __name__ == "__main__":
    main()
