#!/usr/bin/env python3
"""LOC_EVAL — file-level localization quality on SWE-bench-Lite (offline, no LLM).

Question: given only `problem_statement` + repo at base_commit, how often does a
cheap deterministic heuristic put a GOLD file in top-k?

Ground truth: file list parsed from the GOLD `patch` field (`diff --git a/X b/Y`).
That field is used ONLY for scoring, never by the methods.

Contamination guard: measured trees under /tmp/swebench/pristine/<id> are exported
from `git archive HEAD` (= base_commit), because /tmp/swebench/work/* have the
gold patch applied in the working tree (see export_pristine.py).

Methods
  M1  identifiers from issue -> def/class/assignment hits (rarity weighted);
      if nothing defines them, fall back to plain occurrence hits
  M2  M1 + structure: test files demoted, src/ and same-name modules boosted,
      repo paths named in the issue (traceback frames) and CLI flags matched
  M3  BM25 between issue terms and code tokens per file (hand-rolled, no sklearn)

Usage:
  python3 loc_eval.py [--instances a,b,c] [--out results.json] [--md REPORT.md]
"""
import argparse
import json
import math
import os
import re
import hashlib
import statistics
import subprocess
import sys
import time
from collections import Counter, defaultdict

DATASET = "/opt/gama-harness/bench/swe_lite_tasks.json"
PRISTINE = "/tmp/swebench/pristine"
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".tox", ".venv", "venv",
             "build", "dist", "docs", ".mypy_cache", ".eggs", "site-packages"}
CODE_EXT = (".py",)
MAX_FILE_BYTES = 400_000

STOP = set("""
a an the and or but if then else when while for to of in on at by with from into
as is are was were be been being this that these those it its their there here
which who whom what why how not no yes do does did done have has had can could
should would may might must will shall we you they he she i me my our your
use used using add added fix fixed bug error errors issue problem case cases test
tests testing expected actual behavior behaviour instead currently now also only
just like make makes get gets set sets value values result results return returns
true false none null self cls args kwargs def class import from print
python pytest because since however example following work works working should
able need needs want wants see seen look looks
""".split())

BUILTIN = set("""
list dict set tuple str int float bool bytes object type len range open print
super property staticmethod classmethod isinstance issubclass getattr setattr
hasattr repr format iter next map filter zip enumerate sorted sum min max any all
""".split())

WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

# tunables (experimented in tune.py; defaults are the measured best)
USE_W = 0.35        # weight of a "mention" relative to a "definition"
PATH_BOOST = 3.0    # multiply when the issue names this exact file
FLAG_BOOST = 2.5    # multiply when the issue quotes a CLI flag this file handles
LEN_PRIOR = 0.0     # >0 damps very large files (1 / (1 + LEN_PRIOR*log2(size/4k)))


# ---------------------------------------------------------------- ground truth
def gold_files(patch):
    out = []
    for line in patch.splitlines():
        if not line.startswith("diff --git "):
            continue
        m = re.match(r"diff --git a/(\S+) b/(\S+)", line)
        if m:
            tgt = m.group(2)
            if tgt not in out and tgt != "/dev/null":
                out.append(tgt)
    return out


# ------------------------------------------------------------ issue parsing
def issue_signals(text):
    """Extract symbols{name:weight}, path hints, CLI flags from the issue text."""
    t = str(text or "")
    syms, paths, flags = {}, [], []

    def add(name, w):
        name = name.strip(".,:;()[]'\"")
        if not name or len(name) < 3 or len(name) > 60:
            return
        if name.lower() in STOP or name.lower() in BUILTIN:
            return
        syms[name] = max(syms.get(name, 0.0), w)

    # 1) traceback frames: file + function -> strongest hint
    for m in re.finditer(r'File "([^"]+)", line \d+(?:, in ([\w.<>]+))?', t):
        paths.append(m.group(1).replace("\\", "/"))
        if m.group(2):
            fn = m.group(2).split(".")[0]
            if fn not in ("<module>", "<lambda>"):
                add(fn, 2.5)

    # 2) explicit *.py paths mentioned in prose
    for m in re.finditer(r"\b([\w./-]+\.py)\b", t):
        paths.append(m.group(1))

    # 3) CLI flags (--collect-only, --msg-template) -> grep-able literal
    for m in re.finditer(r"(?<![\w-])(--[a-z][a-z0-9][a-z0-9-]{1,40})", t):
        if m.group(1) not in flags:
            flags.append(m.group(1))

    # 4) backticked code: identifiers inside, high weight
    for m in re.finditer(r"`([^`\n]{1,120})`", t):
        body = m.group(1)
        for w in WORD.findall(body):
            add(w, 3.0)
        for d in re.findall(r"\b([A-Za-z_]\w*\.[A-Za-z_][\w.]*)", body):
            add(d.split(".")[-1], 3.0)

    # 5) foo(...) calls
    for m in re.finditer(r"\b([a-z_][a-z0-9_]{2,40})\s*\(", t):
        add(m.group(1), 1.6)

    # 6) CamelCase
    for m in re.finditer(r"\b([A-Z][a-zA-Z0-9]{2,40})\b", t):
        n = m.group(1)
        if re.search(r"[a-z]", n) and re.search(r"[A-Z]", n[1:]):
            add(n, 1.5)

    # 7) snake_case
    for m in re.finditer(r"\b([a-z][a-z0-9]*(?:_[a-z0-9]+){1,4})\b", t):
        add(m.group(1), 2.0)

    # 8) attributes A.b
    for m in re.finditer(r"\b([A-Za-z_]\w*)\.([A-Za-z_]\w*)\b", t):
        add(m.group(2), 1.2)

    syms = {k: v for k, v in syms.items() if not re.fullmatch(r"\d+", k)}
    return {"syms": syms, "paths": paths, "flags": flags[:6]}


def subwords(name):
    """flask_blueprints -> [flask, blueprints]; CamelCase -> [camel, case]."""
    out = []
    for part in name.split("_"):
        if not part:
            continue
        for c in re.findall(r"[A-Z]+(?![a-z])|[A-Z][a-z0-9]*|[a-z0-9]+", part):
            c = c.lower()
            if len(c) > 1 and c not in STOP:
                out.append(c)
    return out


# --------------------------------------------------------------- repo index
DEF_RE = re.compile(r"^[ \t]*(?:async[ \t]+)?def[ \t]+(\w+)", re.M)
CLASS_RE = re.compile(r"^[ \t]*class[ \t]+(\w+)", re.M)
ASSIGN_RE = re.compile(r"^([A-Za-z_]\w*)[ \t]*[:=]", re.M)


class RepoIndex:
    def __init__(self, root):
        self.root = root
        self.files = {}
        self._scan()
        n = len(self.files) or 1
        df = Counter()
        dl = []
        for f in self.files.values():
            df.update(set(f["tokens"]))
            dl.append(sum(f["tokens"].values()) or 1)
        self.n = n
        self.avgdl = statistics.mean(dl) if dl else 1.0
        self.idf = {t: math.log((1.0 + n) / (1.0 + c)) + 1.0 for t, c in df.items()}
        defdf = defaultdict(set)
        for rel, f in self.files.items():
            for d in f["defs"]:
                defdf[d].add(rel)
        self.defdf = defdf

    def _scan(self):
        # LOC_ROOT_GUARD_V1 (2026-12-08, STALL_GUARD: os.walk na /tmp = 27k ulaza, chat umro
        # poslije 176s). Krovni/temp folderi nisu "repo" — odustani odmah.
        _rp = os.path.abspath(str(self.root or "")).rstrip("/")
        if _rp in ("", "/", "/tmp", "/root", "/opt", "/home", os.path.expanduser("~")):
            return
        _t0 = __import__("time").time()
        for dirpath, dirnames, filenames in os.walk(self.root):
            if __import__("time").time() - _t0 > 8.0:
                break
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            dirnames[:] = [d for d in dirnames if d not in ("venv", ".venv", "site-packages", "node_modules")]
            for fn in filenames:
                if not fn.endswith(CODE_EXT):
                    continue
                p = os.path.join(dirpath, fn)
                try:
                    if os.path.getsize(p) > MAX_FILE_BYTES:
                        continue
                    src = open(p, encoding="utf-8", errors="replace").read()
                except OSError:
                    continue
                rel = os.path.relpath(p, self.root).replace(os.sep, "/")
                lines = {}
                for rx in (DEF_RE, CLASS_RE, ASSIGN_RE):
                    for m in rx.finditer(src):
                        lines.setdefault(m.group(1), src.count("\n", 0, m.start()) + 1)
                defs = set(DEF_RE.findall(src)) | set(CLASS_RE.findall(src))
                defs |= set(ASSIGN_RE.findall(src))
                self.files[rel] = {"defs": defs, "text": src, "lines": lines,
                                   "tokens": Counter(WORD.findall(src)),
                                   "size": len(src)}

    def def_idf(self, name):
        c = len(self.defdf.get(name, ()))
        return math.log((1.0 + self.n) / (1.0 + c)) + 0.2

    def doc_tokens(self, rel, f):
        """Code-aware document tokens: path + symbol names + body identifiers."""
        c = Counter()
        for part in rel.replace(".", "/").split("/"):
            for w in subwords(part):
                c[w] += 2
        for name in f["defs"]:
            for w in subwords(name):
                c[w] += 3
        for w, k in f["tokens"].items():
            if len(w) > 2 and w.lower() not in STOP:
                c[w.lower()] += min(k, 12)
        return c

    def resolve_hint(self, hint):
        """Map a path fragment mentioned in the issue onto a repo file."""
        h = hint.replace("\\", "/").strip()
        if "site-packages/" in h:
            h = h.split("site-packages/", 1)[1]
        h = h.lstrip("./")
        if not h.endswith(CODE_EXT):
            return []
        parts = [p for p in h.split("/") if p and p not in (".", "..")]
        for i in range(len(parts)):
            frag = "/".join(parts[i:])
            hits = [rel for rel in self.files if rel == frag or rel.endswith("/" + frag)]
            if hits and len(hits) <= 3:
                return hits
        return []


# -------------------------------------------------------------- index cache
def index_cache_key(root):
    """Key = repo path + git HEAD (falls back to mtime of .git/HEAD)."""
    root = os.path.abspath(root)
    sha = ""
    try:
        sha = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"],
                             capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception:
        pass
    if not sha:
        try:
            sha = str(os.path.getmtime(os.path.join(root, ".git", "HEAD")))
        except OSError:
            sha = "nosha"
    return hashlib.sha1((root + "|" + sha).encode("utf-8", "replace")).hexdigest()[:16]


def build_index(root, cache_dir=None):
    """Build RepoIndex; reuse <cache_dir>/<key>.pkl when available."""
    import pickle
    key = None
    path = None
    if cache_dir:
        key = index_cache_key(root)
        path = os.path.join(cache_dir, key + ".pkl")
        try:
            with open(path, "rb") as fh:
                idx = pickle.load(fh)
            if isinstance(idx, RepoIndex) and idx.n == len(idx.files):
                return idx, "hit"
        except Exception:
            pass
    idx = RepoIndex(root)
    if path:
        tmp = path + ".%d.tmp" % os.getpid()
        try:
            os.makedirs(cache_dir, exist_ok=True)
            with open(tmp, "wb") as fh:
                pickle.dump(idx, fh, protocol=4)
            os.replace(tmp, path)
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
    return idx, "miss"


# ------------------------------------------------------------------- methods
def is_test_path(rel):
    low = rel.lower()
    return ("/tests/" in low or low.startswith("tests/") or "/testing/" in low
            or low.startswith("testing/") or "/testutils/" in low
            or low.startswith("testutils/") or "/test/" in low
            or os.path.basename(low).startswith("test_")
            or os.path.basename(low).endswith("_test.py"))


def m1_rank(idx, syms):
    """Definition hits, rarity weighted; occurrence hits if nothing is defined."""
    defs = {}
    uses = {}
    for rel, f in idx.files.items():
        sd = su = 0.0
        for name, w in syms.items():
            if name in f["defs"]:
                sd += w * idx.def_idf(name) + min(f["text"].count(name), 20) * 0.02
            tc = f["tokens"].get(name, 0)
            if tc:
                su += w * idx.idf.get(name, 1.0) * math.log1p(tc)
        if sd > 0:
            defs[rel] = sd
        if su > 0:
            uses[rel] = su
    # combined: a definition is much stronger evidence than a mere mention
    total = {k: defs.get(k, 0.0) + USE_W * uses.get(k, 0.0) for k in set(defs) | set(uses)}
    return sorted(total.items(), key=lambda kv: (-kv[1], kv[0]))


def m2_rank(idx, syms, paths, flags):
    base = dict(m1_rank(idx, syms))
    if not base:
        return []
    # repo paths named in the issue (traceback frames etc.)
    path_hits = Counter()
    for h in paths:
        for rel in idx.resolve_hint(h):
            path_hits[rel] += 1
    # CLI flags quoted in the issue
    flag_hits = Counter()
    for fl in flags:
        for rel, f in idx.files.items():
            if fl in f["text"]:
                flag_hits[rel] += 1

    sym_low = {k.lower() for k in syms}
    scores = {}
    for rel, s in base.items():
        low = rel.lower()
        base_name = os.path.basename(low)
        if is_test_path(rel):
            s *= 0.12
        if rel.startswith("src/") or "/src/" in rel:
            s *= 1.15
        if base_name in ("setup.py", "conftest.py", "__init__.py", "noxfile.py"):
            s *= 0.35
        if low.startswith("doc/") or low.startswith("docs/"):
            s *= 0.2
        mod = base_name[:-3]
        if mod.lower() in sym_low:
            s *= 1.6
        mw = set(subwords(mod))
        hitw = sum(1 for sym in syms if mw & set(subwords(sym)))
        if hitw:
            s *= 1.0 + 0.25 * min(hitw, 3)
        if path_hits.get(rel):
            s *= PATH_BOOST * min(path_hits[rel], 2)
        if flag_hits.get(rel):
            s *= FLAG_BOOST * min(flag_hits[rel], 2)
        if LEN_PRIOR:
            s /= (1.0 + LEN_PRIOR * max(0.0, math.log2(max(idx.files[rel]["size"], 4096) / 4096.0)))
        scores[rel] = s
    return sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))


def m3_rank(idx, syms, text, k1=1.2, b=0.75):
    """BM25 over code-aware per-file token counts."""
    q = Counter()
    for name, w in syms.items():
        for sw in subwords(name):
            q[sw] += w * 2.0
        q[name.lower()] += w * 2.0
    for w in WORD.findall(str(text or "")):
        lw = w.lower()
        if len(lw) > 2 and lw not in STOP and lw not in BUILTIN:
            q[lw] += 0.4
    if not q:
        return []
    scores = {}
    for rel, f in idx.files.items():
        d = idx.doc_tokens(rel, f)
        dl = sum(d.values()) or 1
        s = 0.0
        for tok in q:
            tf = d.get(tok, 0)
            if not tf:
                continue
            idf = idx.idf.get(tok, 1.0)
            s += q[tok] * idf * (tf * (k1 + 1.0)) / (tf + k1 * (1.0 - b + b * dl / idx.avgdl))
        if s > 0:
            scores[rel] = s
    return sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))


# --------------------------------------------------------------------- eval
def evaluate(task, root):
    gold = gold_files(task["patch"])
    res = {"instance_id": task["instance_id"], "repo": task["repo"],
           "gold_files": gold, "methods": {}}
    t0 = time.perf_counter()
    idx = RepoIndex(root)
    res["index_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    sig = issue_signals(task["problem_statement"])
    res["n_symbols"] = len(sig["syms"])
    res["n_flags"] = len(sig["flags"])
    res["n_files_indexed"] = idx.n
    res["gold_path_in_issue"] = bool(
        any(g in h or h.endswith(g) for h in sig["paths"] for g in gold)
        or any(os.path.basename(g) in str(task["problem_statement"]) for g in gold))
    runs = {}
    orders = {}
    spec = (("M1", lambda: m1_rank(idx, sig["syms"])),
            ("M2", lambda: m2_rank(idx, sig["syms"], sig["paths"], sig["flags"])),
            ("M3", lambda: m3_rank(idx, sig["syms"], task["problem_statement"])))
    for name, fn in spec:
        t1 = time.perf_counter()
        ranked = fn()
        dt = (time.perf_counter() - t1) * 1000
        order = [r for r, _ in ranked]
        orders[name] = order
        rank = next((i for i, rel in enumerate(order, 1) if rel in gold), None)
        runs[name] = {"ms": round(dt, 1), "rank": rank, "top5": order[:5],
                      "candidates": len(order)}
    # MRG: reciprocal-rank fusion of the two strongest lists (no extra IO)
    t1 = time.perf_counter()
    fused = Counter()
    for name, w in (("M2", 1.0), ("M3", 1.0), ("M1", 0.5)):
        for i, rel in enumerate(orders.get(name, [])[:200], 1):
            fused[rel] += w / (60.0 + i)
    order = [r for r, _ in sorted(fused.items(), key=lambda kv: (-kv[1], kv[0]))]
    runs["MRG"] = {"ms": round((time.perf_counter() - t1) * 1000, 1),
                   "rank": next((i for i, rel in enumerate(order, 1) if rel in gold), None),
                   "top5": order[:5], "candidates": len(order)}
    # UNI: candidate list for the LLM = M2 top-8, then M3-only files (diversity)
    top = orders["M2"][:8]
    for rel in orders.get("M3", []):
        if len(top) >= 12:
            break
        if rel not in top:
            top.append(rel)
    runs["UNI"] = {"ms": 0.0,
                   "rank": next((i for i, rel in enumerate(top, 1) if rel in gold), None),
                   "top5": top[:5], "candidates": len(top)}
    res["methods"] = runs
    res["symbols"] = sorted(sig["syms"], key=lambda k: -sig["syms"][k])[:8]
    res["total_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    return res


def summarize(rows, method):
    hit = {1: 0, 3: 0, 5: 0, 10: 0}
    rr = 0.0
    n = 0
    for r in rows:
        m = r["methods"].get(method)
        if not m:
            continue
        n += 1
        rk = m["rank"]
        if rk:
            for k in hit:
                if rk <= k:
                    hit[k] += 1
            rr += 1.0 / rk
    return {"n": n,
            "hit@1": round(hit[1] / n, 4) if n else 0,
            "hit@3": round(hit[3] / n, 4) if n else 0,
            "hit@5": round(hit[5] / n, 4) if n else 0,
            "hit@10": round(hit[10] / n, 4) if n else 0,
            "mrr": round(rr / n, 4) if n else 0,
            "avg_ms": round(statistics.mean([r["methods"][method]["ms"] for r in rows]), 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--instances", default="")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "results.json"))
    ap.add_argument("--md", default="")
    args = ap.parse_args()

    tasks = json.load(open(DATASET))
    if args.instances:
        want = set(args.instances.split(","))
        tasks = [t for t in tasks if t["instance_id"] in want]
    else:
        tasks = [t for t in tasks if os.path.isdir(os.path.join(PRISTINE, t["instance_id"]))]

    rows = []
    for i, t in enumerate(sorted(tasks, key=lambda x: x["instance_id"]), 1):
        root = os.path.join(PRISTINE, t["instance_id"])
        head = subprocess.run(["git", "-C", "/tmp/swebench/work/" + t["instance_id"],
                               "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        assert head == t["base_commit"], "HEAD mismatch for " + t["instance_id"]
        r = evaluate(t, root)
        rows.append(r)
        print("%2d/%d %-32s M1=%-4s M2=%-4s M3=%-4s %6.0fms" % (
            i, len(tasks), t["instance_id"],
            r["methods"]["M1"]["rank"], r["methods"]["M2"]["rank"],
            r["methods"]["M3"]["rank"], r["total_ms"]), flush=True)

    methods = ["M1", "M2", "M3", "MRG", "UNI"]
    overall = {m: summarize(rows, m) for m in methods}
    by_repo = {}
    for repo in sorted({r["repo"] for r in rows}):
        sub = [r for r in rows if r["repo"] == repo]
        by_repo[repo] = {m: summarize(sub, m) for m in methods}
        by_repo[repo]["n_tasks"] = len(sub)
    out = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "dataset": DATASET,
        "trees": PRISTINE + " (git archive HEAD = base_commit; gold patch NOT applied)",
        "n_tasks": len(rows),
        "zero_gold": [r["instance_id"] for r in rows if not r["gold_files"]],
        "gold_path_in_issue": sum(1 for r in rows if r["gold_path_in_issue"]),
        "overall": overall,
        "by_repo": by_repo,
        "per_task": [dict(r) for r in rows],
        "failures": {m: [{"instance_id": r["instance_id"], "gold": r["gold_files"],
                          "top5": r["methods"][m]["top5"], "rank": r["methods"][m]["rank"]}
                         for r in rows if not r["methods"][m]["rank"] or r["methods"][m]["rank"] > 5]
                     for m in methods},
    }
    with open(args.out, "w") as fh:
        json.dump(out, fh, indent=1)
    print("\nwrote", args.out)
    print(json.dumps(overall, indent=1))
    if args.md:
        write_md(out, args.md)
        print("wrote", args.md)


def pct(x):
    return "%.1f%%" % (100.0 * x)


def write_md(res, path):
    L = []
    A = L.append
    names = {"M1": "M1 identifikatori -> definicije",
             "M2": "M2 M1 + struktura (testovi/src/ime modula/putanja/flagovi)",
             "M3": "M3 BM25 (issue vs kod)",
             "MRG": "MRG RRF spoj M1+M2+M3",
             "UNI": "UNI M2 top-8 + M3 dopuna (lista za LLM)"}
    A("## Ukupno (%d zadataka)\n" % res["n_tasks"])
    A("| metoda | hit@1 | hit@3 | hit@5 | hit@10 | MRR | ms/zadatak |")
    A("|---|---|---|---|---|---|---|")
    for m in ("M1", "M2", "M3", "MRG", "UNI"):
        s = res["overall"][m]
        A("| %s | %s | %s | %s | %s | %.3f | %.0f |" % (names[m], pct(s["hit@1"]), pct(s["hit@3"]),
                                                        pct(s["hit@5"]), pct(s["hit@10"]),
                                                        s["mrr"], s["avg_ms"]))
    A("")
    A("## Po repou — hit@1 / hit@3 / hit@5 · MRR\n")
    A("| repo | n | M1 | M2 | M3 | MRG | UNI |")
    A("|---|---|---|---|---|---|---|")
    for repo, d in res["by_repo"].items():
        cells = ["%s/%s/%s · %.2f" % (pct(d[m]["hit@1"]), pct(d[m]["hit@3"]),
                                      pct(d[m]["hit@5"]), d[m]["mrr"]) for m in ("M1", "M2", "M3", "MRG", "UNI")]
        A("| %s | %d | %s | %s | %s | %s | %s |" % (repo, d["n_tasks"], *cells))
    A("")
    A("## Vrijeme\n")
    idx_ms = statistics.mean([r["index_ms"] for r in res["per_task"]])
    tot_ms = statistics.mean([r["total_ms"] for r in res["per_task"]])
    mx = max((r["total_ms"], r["instance_id"]) for r in res["per_task"])
    A("- indeksiranje repo-a: **%.0f ms** prosjek (jednom po zadatku/commitu)" % idx_ms)
    A("- sve tri metode: **%.0f ms** prosjek, max %.0f ms (`%s`)" % (tot_ms, mx[0], mx[1]))
    A("")
    A("## Propušteni (gold nije u top-5)\n")
    for m in ("M1", "M2", "M3", "MRG", "UNI"):
        f = res["failures"][m]
        A("**%s** — %d: %s" % (m, len(f), ", ".join(x["instance_id"].split("__")[-1] for x in f) or "—"))
        A("")
    with open(path, "w") as fh:
        fh.write("\n".join(L) + "\n")


if __name__ == "__main__":
    sys.exit(main())
