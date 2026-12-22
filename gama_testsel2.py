#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_testsel2 — prosirena selekcija testova: reverse-import + dir-susjedi.

Nadgradnja `gama_testsel` (koji ostaje nepromijenjen i koristi se kao osnova za
pomocne funkcije). Standalone: stdlib only, bez importa gama_harness.

    from gama_testsel2 import select2, explain2

    r = select2("/repo", ["src/pkg/mod.py"], cap=20, budget_s=120)
    # {"tests": [...], "tier": "import", "est_s": 15.5, "why": "...",
    #  "tiers": {"A": 1, "reverse": 2, "name": 0, "dir_near": 0, "dir": 0}}

Tierovi (redom; A i A2 se rangiraju zajedno pa B, C, D dopunjuju do cap):
  A)  forward import — test fajl importuje izmijenjeni modul (kao gama_testsel).
  A2) reverse import — moduli koji importuju izmijenjeni modul (1 hop), pa:
        * sami su test fajlovi            -> direktan pogodak,
        * ili test fajlovi importuju njih -> indirektan pogodak (1 hop naprijed),
      plus (ograniceno) importovi RODITELJSKOG paketa izmijenjenog modula
      (`_pytest/mark/evaluate.py` -> `from _pytest.mark import ...`).
  B)  ime — `test_<stem>.py` / `<stem>_test.py` / `test_<stem>*` / `*<stem>*`.
  C)  dir(near) — susjedni test direktorij istog imena kao modul/paket
      (`src/_pytest/python.py` -> `testing/python/`), max 2 fajla po direktoriju.
  D)  dir fallback — `tests/` ili `testing/` (samo ako A/A2/B/C daju 0).

Determinizam: score desc, pa putanja; svi setovi se sortiraju.
Kes: `/var/cache/gama/testsel2/<sha1(repo|HEAD|v2)>.json`; pri ucitavanju se
provjerava (size, mtime_ns) svih izmijenjenih fajlova — izmjena u radnom stablu
bez commita obara kes (za razliku od gama_testsel koji kesira samo po HEAD-u).
`GAMA_TESTSEL2_NO_CACHE=1` (ili GAMA_TESTSEL_NO_CACHE=1) gasi kes.

CLI:
    python3 gama_testsel2.py --repo . --files a.py b.py [--cap 20] [--json]
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys

import gama_testsel as _base

__all__ = ["select2", "explain2"]

VERSION = 2
CACHE_DIR = "/var/cache/gama/testsel2"
SKIP_DIRS = _base.SKIP_DIRS
MAX_SCAN = 8000
STRIP_PREFIX = _base.STRIP_PREFIX
_TEST_DIRS = _base._TEST_DIRS
_TEST_DEF_RE = _base._TEST_DEF_RE

_FROM_RE = re.compile(r"^[ \t]*from[ \t]+([.\w]*)[ \t]+import[ \t]+([^\n#]+)", re.M)
_IMPORT_RE = re.compile(r"^[ \t]*import[ \t]+([A-Za-z_][\w., \t]*)", re.M)
_IMPORT_ITEM_RE = re.compile(r"^[A-Za-z_][\w.]*$")

# tezine tierova (deterministicno; vece = jaci dokaz)
W_CHANGED_TEST = 1000
W_IMPORT = 40          # * broj pogodjenih izmijenjenih modula
W_REV_TEST = 30        # test fajl direktno importuje izmijenjeni modul
W_REV_1HOP = 26        # test fajl importuje modul koji importuje izmijenjeni
W_REV_PKG = 22         # test fajl importuje roditeljski paket izmijenjenog modula
W_REV_PKG1HOP = 14     # test importuje modul koji importuje roditeljski paket
W_NAME = {"exact": 30, "suffix": 25, "prefix": 20, "substr": 10}
W_DIR_NEAR = 27
REV_PKG_MAX_IMPORTERS = 60   # izbjegni `_pytest` (root paket) eksploziju
REV_1HOP_MAX_IMPORTERS = 6    # 1-hop reverse samo za specificne module
REV_1HOP_MAX_FILES = 3        # ... i najvise 3 test fajla
REV_PKG_MAX_TESTS = 4         # test fajlovi koji direktno importuju roditeljski paket
REV_PKG_MAX_1HOP = 2          # testovi importera roditeljskog paketa


# ---------------------------------------------------------------- helpers
def _hf(text):
    return hashlib.sha1(text.encode("utf-8", "replace")).hexdigest()


def _pkg_parts(relpath):
    """['src','_pytest','mark','evaluate.py'] -> ['_pytest','mark'] (src/lib skinuti)."""
    p = relpath.replace("\\", "/")
    for pre in STRIP_PREFIX:
        if p.startswith(pre):
            p = p[len(pre):]
            break
    parts = [x for x in p.split("/") if x]
    if parts:
        parts = parts[:-1]
    return parts


def _resolve_relative(relpath, dots, mod):
    """`from ..x import y` -> puno dotted ime; nerjesivo -> None."""
    parts = _pkg_parts(relpath)
    up = len(dots) - 1
    if up > len(parts):
        return None
    base = parts[: len(parts) - up] if up else parts
    if mod:
        base = base + mod.split(".")
    return ".".join([x for x in base if x]) or None


def _parse_imports(text, relpath):
    """Skup dotted imena koje fajl importuje (apsolutna + rjesena relativna).

    Za `from a.b import c, d` dodaju se `a.b`, `a.b.c`, `a.b.d` (imena mogu biti
    moduli ili simboli — visak nikad ne skodi jer se poredi tacno/prefiks).
    """
    out = set()
    for m in _FROM_RE.finditer(text):
        mod, names = m.group(1), m.group(2)
        if mod.startswith("."):
            base = _resolve_relative(relpath, mod[: len(mod) - len(mod.lstrip("."))],
                                     mod.lstrip(".") or None)
            if not base:
                continue
            mod = base
        elif not mod:
            continue
        out.add(mod)
        for raw in names.replace("\\", " ").replace("(", " ").split(","):
            tok = raw.strip().split(" as ")[0].strip()
            if _IMPORT_ITEM_RE.match(tok):
                out.add(mod + "." + tok)
    for m in _IMPORT_RE.finditer(text):
        for tok in m.group(1).split(","):
            tok = tok.strip().split(" as ")[0].strip()
            if _IMPORT_ITEM_RE.match(tok):
                out.add(tok)
    return out


def _scan2(repo):
    """Indeks: {rel: [sorted(imports), n_test_def]} za SVE .py, reverse mapa, fingerprint."""
    files, rev, fp = {}, {}, {}
    seen = 0
    for root, dirs, names in os.walk(repo, topdown=True):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.endswith(".egg-info"))
        names.sort()
        for name in names:
            if not name.endswith(".py"):
                continue
            seen += 1
            if seen > MAX_SCAN:
                return files, rev, fp
            full = os.path.join(root, name)
            rel = os.path.relpath(full, repo).replace("\\", "/")
            try:
                st = os.stat(full)
                fp[rel] = [st.st_size, st.st_mtime_ns]
                with open(full, "r", encoding="utf-8", errors="replace") as f:
                    text = f.read(400_000)
            except OSError:
                continue
            imports = _parse_imports(text, rel)
            files[rel] = [sorted(imports), len(_TEST_DEF_RE.findall(text))]
            for tok in imports:
                rev.setdefault(tok, set()).add(rel)
    return files, rev, fp


def _head(repo):
    return _base._head(repo)


def _cache_path(repo):
    key = _hf("%s|%s|v%d" % (os.path.abspath(repo), _head(repo), VERSION))
    return os.path.join(CACHE_DIR, key + ".json")


def _fingerprint(repo, rels):
    out = {}
    for rel in rels:
        try:
            st = os.stat(os.path.join(repo, rel))
            out[rel] = [st.st_size, st.st_mtime_ns]
        except OSError:
            out[rel] = [0, 0]
    return out


def _load_index(repo, changed):
    """(files, rev, cached); kes pada ako se (size,mtime) bilo kog izmijenjenog fajla promijenio."""
    no_cache = (os.environ.get("GAMA_TESTSEL2_NO_CACHE")
                or os.environ.get("GAMA_TESTSEL_NO_CACHE"))
    cur = _fingerprint(repo, changed)
    if not no_cache:
        cp = _cache_path(repo)
        try:
            with open(cp, "r", encoding="utf-8") as f:
                data = json.load(f)
            fp_all = data.get("fp_all") or {}
            fresh = all(fp_all.get(rel) == cur[rel] for rel in cur)
            if (data.get("v") == VERSION and isinstance(data.get("files"), dict)
                    and isinstance(data.get("rev"), dict) and fresh):
                rev = {k: set(v) for k, v in data["rev"].items()}
                return data["files"], rev, True
        except (OSError, ValueError, KeyError, TypeError):
            pass
    files, rev, fp = _scan2(repo)
    if not no_cache:
        try:
            os.makedirs(CACHE_DIR, exist_ok=True)
            cp = _cache_path(repo)
            tmp = "%s.tmp%d" % (cp, os.getpid())
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"v": VERSION, "repo": os.path.abspath(repo),
                           "head": _head(repo), "fp_all": fp,
                           "files": files,
                           "rev": {k: sorted(v) for k, v in rev.items()}}, f)
            os.replace(tmp, cp)
        except OSError:
            pass
    return files, rev, False


def _importers(rev, module, include_children=True):
    """Fajlovi koji importuju `module` (i njegove podmodule ako include_children)."""
    out = set(rev.get(module) or ())
    if include_children:
        pre = module + "."
        for tok, fset in rev.items():
            if tok.startswith(pre):
                out.update(fset)
    return out


def _forward_tests(files, modules):
    """Test fajlovi koji importuju neki od `modules` (tacno ili kao prefiks)."""
    out = set()
    mods = sorted(modules)
    for path, (imports, _n) in files.items():
        if not _base._is_test_file(path):
            continue
        for tok in imports:
            for m in mods:
                if tok == m or tok.startswith(m + "."):
                    out.add(path)
                    break
            else:
                continue
            break
    return out


def _dir_near(changed, files):
    """Susjedni test direktorij ciji je naziv ime modula/paketa; max 2 fajla/dir."""
    names = set()
    for c in changed:
        d = _base._dotted(c)
        if d:
            names.update(p.lstrip("_") for p in d.split("."))
            names.update(d.split("."))
        names.add(_base._stem(c))
    names = {n for n in names if len(n) >= 3}
    if not names:
        return []
    per = {}
    for path in files:
        if not _base._is_test_file(path):
            continue
        td = _base._test_dir_of(path)
        if not td or td[0] not in ("tests", "testing") or td[1] < 1:
            continue
        sub = path.split("/")[-2]
        if sub in names or sub.lstrip("_") in names:
            per.setdefault(sub, []).append(path)
    out = []
    for sub in sorted(per):
        ranked = sorted(per[sub], key=lambda p: (-(files[p][1] or 0), p))
        out.extend(ranked[:2])
    return out


def _take(cand, limit):
    """Sortiraj (score desc, plica putanja, putanja) i uzmi do limit."""
    items = sorted(cand.items(), key=lambda kv: (-kv[1][1], kv[0].count("/"), kv[0]))
    return [p for p, _ in items[:max(0, limit)]]


def _est(files, tests):
    """Ista kalibracija kao gama_testsel._est_s (1.5 s/fajl + 90 ms/test def)."""
    return _base._est_s(files, tests)


# ---------------------------------------------------------------- core
def _select2(repo, changed_files, cap=20, budget_s=120):
    repo = os.path.abspath(str(repo))
    res = {"tests": [], "tier": "none", "est_s": 0.0, "why": "",
           "tiers": {"A": 0, "reverse": 0, "name": 0, "dir_near": 0, "dir": 0}}
    if not os.path.isdir(repo):
        res["why"] = "repo ne postoji"
        return res
    if isinstance(changed_files, (str, bytes, os.PathLike)):
        changed_files = [changed_files]
    changed = [p for p in (_base._rel(repo, c) for c in (changed_files or [])) if p]
    if not changed:
        res["why"] = "nema izmjena"
        return res
    try:
        cap = max(1, int(cap))
    except (TypeError, ValueError):
        cap = 20

    files, rev, cached = _load_index(repo, changed)

    variants, stems, changed_tests = [], [], []
    for c in changed:
        d = _base._dotted(c)
        if d:
            variants.append(d)
        stems.append(_base._stem(c))
        if _base._is_test_file(c) and c.endswith(".py"):
            changed_tests.append(c)
    variants = sorted(set(variants))
    stems = [s for s in dict.fromkeys(stems) if len(s) >= 3]
    changed_tests = sorted(set(changed_tests))

    # --- zajednicki rang: [tier, score]; prvi upis cuva red, veci score pobjedjuje
    cand = {}
    def _add(path, tier, score):
        old = cand.get(path)
        if old is None or score > old[1]:
            cand[path] = [tier, score]

    # --- A) forward import
    for path, (imports, _n) in files.items():
        if not _base._is_test_file(path):
            continue
        hit = 0
        for v in variants:
            for tok in imports:
                if tok == v or tok.startswith(v + "."):
                    hit += 1
                    break
        if hit:
            _add(path, "A", W_IMPORT * hit)
    for t in changed_tests:
        if t in files or os.path.isfile(os.path.join(repo, t)):
            _add(t, "A", W_CHANGED_TEST)

    # --- A2) reverse import (1 hop) + roditeljski paket
    rev_detail = {}
    for v in variants:
        direct = _importers(rev, v) - {t for t in changed_tests}
        for f in sorted(direct):
            if _base._is_test_file(f):
                _add(f, "reverse", W_REV_TEST)
                rev_detail.setdefault(f, "direct")
        src = [f for f in direct if not _base._is_test_file(f)]
        # 1 hop samo kad je importera malo (specifican modul); inace je to sum
        if 0 < len(src) <= REV_1HOP_MAX_IMPORTERS:
            srcmods = {_base._dotted(s) for s in src if _base._dotted(s)}
            for f in sorted(_forward_tests(files, srcmods),
                            key=lambda x: (x.count("/"), x))[:REV_1HOP_MAX_FILES]:
                if f not in changed_tests:
                    _add(f, "reverse", W_REV_1HOP)
                    rev_detail.setdefault(f, "1hop")
        parent = v.rsplit(".", 1)[0] if "." in v else ""
        if parent and parent.count(".") >= 1:  # preskoci root pakete (npr. _pytest)
            allp = _importers(rev, parent, include_children=False)
            if 0 < len(allp) <= REV_PKG_MAX_IMPORTERS:
                ti = [f for f in sorted(allp) if _base._is_test_file(f)]
                for f in ti[:REV_PKG_MAX_TESTS]:
                    _add(f, "reverse", W_REV_PKG)
                    rev_detail.setdefault(f, "pkg")
                pimp = {f for f in allp if not _base._is_test_file(f)}
                for f in sorted(_forward_tests(files, {_base._dotted(s) for s in pimp
                                                       if _base._dotted(s)}),
                                key=lambda x: (x.count("/"), x))[:REV_PKG_MAX_1HOP]:
                    _add(f, "reverse", W_REV_PKG1HOP)
                    rev_detail.setdefault(f, "pkg1hop")

    # --- C) dir(near) — susjedni test direktorij imena modula/paketa (max 2/dir)
    near = _dir_near(changed, files)
    for f in near:
        _add(f, "dir_near", W_DIR_NEAR)

    # --- B) ime
    for path in files:
        if not _base._is_test_file(path):
            continue
        base = path.rsplit("/", 1)[-1]
        best = 0
        for s in stems:
            if base == "test_%s.py" % s:
                sc = W_NAME["exact"]
            elif base == "%s_test.py" % s:
                sc = W_NAME["suffix"]
            elif base.startswith("test_%s" % s):
                sc = W_NAME["prefix"]
            elif s in base:
                sc = W_NAME["substr"]
            else:
                continue
            if sc > best:
                best = sc
        if best:
            _add(path, "name", best)
    for t in changed_tests:
        if t in files or os.path.isfile(os.path.join(repo, t)):
            _add(t, "name", W_CHANGED_TEST)

    picked = _take(cand, cap)

    # --- D) dir fallback (samo ako nemamo nista)
    if picked:
        counts = {"A": 0, "reverse": 0, "name": 0, "dir_near": 0}
        for p in picked:
            tier = cand[p][0]
            if tier in counts:
                counts[tier] += 1
        revs = {p for p in picked if cand[p][0] == "reverse"}
        return _finish2(res, files, picked, cached, changed, variants, counts["A"],
                        counts["reverse"], {k: v for k, v in rev_detail.items()
                                            if k in revs}, counts["name"],
                        counts["dir_near"], 0)

    cand_d = {}
    for path in files:
        if not _base._is_test_file(path):
            continue
        td = _base._test_dir_of(path)
        if td and td[0] in ("tests", "testing") and not path.endswith("__init__.py"):
            cand_d[path] = ["dir", max(1, 20 - td[1])]
    picked = _take(cand_d, min(cap, 15))
    if picked:
        return _finish2(res, files, picked, cached, changed, variants, 0, 0,
                        rev_detail, 0, 0, len(picked))

    res["why"] = "nema kandidata (ni import, ni reverse, ni ime, ni tests dir)"
    return res


def _finish2(res, files, picked, cached, changed, variants, n_a, n_r, rev_detail,
             n_b, n_c, n_d):
    picked = list(dict.fromkeys(picked))
    res["tests"] = picked
    res["tiers"] = {"A": n_a, "reverse": n_r, "name": n_b, "dir_near": n_c, "dir": n_d}
    if n_a:
        res["tier"] = "import"
    elif n_r:
        res["tier"] = "reverse"
    elif n_b:
        res["tier"] = "name"
    elif n_c:
        res["tier"] = "dir_near"
    elif n_d:
        res["tier"] = "dir"
    res["est_s"] = _est(files, picked)
    why = ("%d izmijenjenih (%s); moduli=%s; izabrano %d [A=%d rev=%d (%s) B=%d C=%d D=%d]; "
           "est %.1fs; %s" % (
               len(changed), ",".join(changed[:3]), "/".join(variants[:3]) or "-",
               len(picked), n_a, n_r,
               ",".join("%s:%s" % (k, rev_detail[k]) for k in sorted(rev_detail)) or "-",
               n_b, n_c, n_d, res["est_s"], "kes" if cached else "scan"))
    res["why"] = why
    return res


# ---------------------------------------------------------------- public API
def select2(repo, changed_files, cap=20, budget_s=120):
    """Izaberi testove: forward import -> reverse import -> ime -> dir(near) -> dir.

    Vraca {"tests": [relpath...], "tier": "import|reverse|name|dir_near|dir|none",
            "est_s": float, "why": str, "tiers": {A,reverse,name,dir_near,dir}}
    """
    res = _select2(repo, changed_files, cap=cap, budget_s=budget_s)
    try:
        budget = float(budget_s)
    except (TypeError, ValueError):
        budget = 0.0
    if budget > 0 and res["est_s"] > budget and len(res["tests"]) > 1:
        files, _rev, _c = _load_index(os.path.abspath(str(repo)),
                                      [p for p in (_base._rel(repo, c)
                                                   for c in (changed_files or [])) if p])
        kept = list(res["tests"])
        while len(kept) > 1 and _est(files, kept) > budget:
            kept.pop()
        res["tests"] = kept
        res["est_s"] = _est(files, kept)
        res["why"] += "; skraceno na budzet %.0fs" % budget
    return res


def explain2(repo, changed_files):
    """Debug: [(test, tier, score)] za sve kandidate koje select2 vidi."""
    repo = os.path.abspath(str(repo))
    res = select2(repo, changed_files, cap=10 ** 6)
    if isinstance(changed_files, (str, bytes, os.PathLike)):
        changed_files = [changed_files]
    changed = [p for p in (_base._rel(repo, c) for c in (changed_files or [])) if p]
    files, rev, _c = _load_index(repo, changed)
    variants = sorted({d for d in (_base._dotted(c) for c in changed) if d})
    stems = [s for s in dict.fromkeys(_base._stem(c) for c in changed) if len(s) >= 3]
    rows = []
    for t in res["tests"]:
        imports = set(files.get(t, [[], 0])[0])
        fwd = 0
        for v in variants:
            for tok in imports:
                if tok == v or tok.startswith(v + "."):
                    fwd += 1
                    break
        if fwd:
            rows.append((t, "import", W_IMPORT * fwd))
            continue
        revd = 0
        for v in variants:
            direct = _importers(rev, v)
            if t in direct:
                revd = max(revd, W_REV_TEST)
                break
            src = {_base._dotted(f) for f in direct
                   if not _base._is_test_file(f) and _base._dotted(f)}
            if src and t in _forward_tests(files, src):
                revd = max(revd, W_REV_1HOP)
        if revd:
            rows.append((t, "reverse", revd))
            continue
        base = t.rsplit("/", 1)[-1]
        best = 0
        for s in stems:
            if base == "test_%s.py" % s:
                best = max(best, W_NAME["exact"])
            elif base == "%s_test.py" % s:
                best = max(best, W_NAME["suffix"])
            elif base.startswith("test_%s" % s):
                best = max(best, W_NAME["prefix"])
            elif s in base:
                best = max(best, W_NAME["substr"])
        rows.append((t, "name" if best else "dir", best or 1))
    rows.sort(key=lambda r: (-r[2], r[0]))
    return rows


def _cli(argv):
    repo, changed, cap = ".", [], 20
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--repo" and i + 1 < len(argv):
            repo = argv[i + 1]; i += 2
        elif a == "--files":
            i += 1
            while i < len(argv) and not argv[i].startswith("--"):
                changed.append(argv[i]); i += 1
        elif a == "--cap" and i + 1 < len(argv):
            cap = int(argv[i + 1]); i += 2
        elif a == "--json":
            i += 1  # izlaz je uvijek JSON; flag ostaje radi kompatibilnosti
        elif a == "--explain":
            print(json.dumps(explain2(repo, changed), indent=1, ensure_ascii=False))
            return 0
        else:
            i += 1
    print(json.dumps(select2(repo, changed, cap=cap), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
