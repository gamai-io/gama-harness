#!/usr/bin/env python3
"""gama_testsel — pametan izbor testova poslije izmjene u Python repou.

Standalone (stdlib only). Ne importuje gama_harness.

    from gama_testsel import select, explain

    r = select("/path/to/repo", ["src/pkg/mod.py"], cap=15, budget_s=120)
    # {"tests": ["tests/test_mod.py"], "tier": "import", "est_s": 4.2, "why": "..."}

    explain("/path/to/repo", ["src/pkg/mod.py"])
    # [("tests/test_mod.py", "import", 40), ...]

Tierovi (redom, dok se ne skupi cap):
  A) import-graph — test fajl sadrzi `import <dotted>` / `from <dotted> import`
     gdje je <dotted> modul izmijenjenog fajla (src/ i lib/ se skidaju).
  B) ime — `**/test_*<stem>*.py` i `<stem>_test.py`.
  C) dir — `tests/` ili `testing/` (samo ako A+B daju 0), cap 15 fajlova.

CLI:
    python3 gama_testsel.py --repo . --files a.py b.py [--json]
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys

__all__ = ["select", "explain"]

MAX_SCAN = 4000
SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv",
    "build", "dist", "docs", "doc", ".tox", ".mypy_cache", ".pytest_cache",
    ".eggs", "site-packages", ".idea", ".vscode",
}
CACHE_DIR = "/var/cache/gama/testsel"
STRIP_PREFIX = ("src/", "lib/")

_FROM_RE = re.compile(r"^[ \t]*from[ \t]+([A-Za-z_][\w.]*)[ \t]+import\b", re.M)
_IMPORT_RE = re.compile(r"^[ \t]*import[ \t]+([A-Za-z_][\w., \t]*)", re.M)
_TEST_DEF_RE = re.compile(r"^[ \t]*(?:async[ \t]+)?def[ \t]+test\w*", re.M)
_TEST_DIRS = ("tests", "testing", "test")


# ---------------------------------------------------------------- helpers
def _rel(repo, p):
    """Normalizuj putanju na repo-relative, sa / separatorima."""
    p = str(p).replace("\\", "/").strip()
    if not p:
        return ""
    if os.path.isabs(p):
        try:
            p = os.path.relpath(p, repo).replace("\\", "/")
        except ValueError:
            return ""
    while p.startswith("./"):
        p = p[2:]
    return p.strip("/")


def _dotted(relpath):
    """src/pkg/mod.py -> pkg.mod ; src/pkg/__init__.py -> pkg."""
    p = relpath.replace("\\", "/")
    for pre in STRIP_PREFIX:
        if p.startswith(pre):
            p = p[len(pre):]
            break
    if not p.endswith(".py"):
        return None
    p = p[:-3]
    parts = [x for x in p.split("/") if x]
    if not parts:
        return None
    if parts[-1] == "__init__":
        parts = parts[:-1]
    if not parts or not all(re.match(r"^[A-Za-z_]\w*$", x) for x in parts):
        return None
    return ".".join(parts)


def _stem(relpath):
    base = relpath.rsplit("/", 1)[-1]
    if base.endswith(".py"):
        base = base[:-3]
    if base.startswith("test_"):
        base = base[5:]
    elif base.endswith("_test"):
        base = base[:-5]
    return base


def _is_test_file(relpath):
    base = relpath.rsplit("/", 1)[-1]
    if not base.endswith(".py"):
        return False
    if base.startswith("test_") or base.endswith("_test.py"):
        return True
    parts = relpath.split("/")[:-1]
    return any(x in _TEST_DIRS for x in parts)


def _test_dir_of(relpath):
    """Vrati (ime test roota, dubina) ili None."""
    parts = relpath.split("/")[:-1]
    for i, part in enumerate(parts):
        if part in _TEST_DIRS:
            return part, len(parts) - i - 1
    return None


def _head(repo):
    """HEAD sha bez subprocessa; 'nohead' ako nije git repo."""
    git = os.path.join(repo, ".git")
    try:
        with open(os.path.join(git, "HEAD"), "r", encoding="utf-8", errors="replace") as f:
            head = f.read().strip()
    except OSError:
        return "nohead"
    if head.startswith("ref:"):
        ref = head[4:].strip()
        try:
            with open(os.path.join(git, *ref.split("/")), "r", encoding="utf-8") as f:
                return f.read().strip() or ref
        except OSError:
            return ref
    return head or "nohead"


def _parse_py(text):
    """Vrati (skup dotted importa, broj test funkcija)."""
    imports = set()
    for m in _FROM_RE.finditer(text):
        imports.add(m.group(1))
    for m in _IMPORT_RE.finditer(text):
        for tok in m.group(1).split(","):
            tok = tok.strip().split(" as ")[0].strip()
            if tok and re.match(r"^[A-Za-z_][\w.]*$", tok):
                imports.add(tok)
    return imports, len(_TEST_DEF_RE.findall(text))


def _scan(repo):
    """Skeniraj repo (max MAX_SCAN .py fajlova). Vrati {rel: [imports, ndef]}."""
    out = {}
    seen = 0
    for root, dirs, files in os.walk(repo, topdown=True):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.endswith(".egg-info"))
        files.sort()
        for name in files:
            if not name.endswith(".py"):
                continue
            seen += 1
            if seen > MAX_SCAN:
                return out
            full = os.path.join(root, name)
            rel = os.path.relpath(full, repo).replace("\\", "/")
            if not _is_test_file(rel):
                continue
            try:
                with open(full, "r", encoding="utf-8", errors="replace") as f:
                    text = f.read(400_000)
            except OSError:
                continue
            imports, ndef = _parse_py(text)
            out[rel] = [sorted(imports), ndef]
    return out


def _cache_path(repo):
    key = hashlib.sha1((os.path.abspath(repo) + "|" + _head(repo)).encode("utf-8")).hexdigest()
    return os.path.join(CACHE_DIR, key + ".json")


def _load_files(repo):
    """Test fajlovi + importi; iz kesa ako postoji (greske se ignorisu)."""
    if os.environ.get("GAMA_TESTSEL_NO_CACHE"):
        return _scan(repo), False
    cp = _cache_path(repo)
    try:
        with open(cp, "r", encoding="utf-8") as f:
            data = json.load(f)
        if data.get("v") == 1 and isinstance(data.get("files"), dict):
            return data["files"], True
    except (OSError, ValueError):
        pass
    files = _scan(repo)
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        tmp = cp + ".tmp%d" % os.getpid()
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"v": 1, "repo": os.path.abspath(repo), "head": _head(repo),
                       "files": files}, f)
        os.replace(tmp, cp)
    except OSError:
        pass  # nema prava pisanja -> bez kesa
    return files, False


def _matches(imports, variants):
    """Koliko razlicitih izmijenjenih modula test fajl importuje."""
    hit = 0
    for v in variants:
        for tok in imports:
            if tok == v or tok.startswith(v + "."):
                hit += 1
                break
    return hit


def _est_s(files, tests):
    """Gruba procjena: 1.5 s po fajlu (start/kolekcija) + 90 ms po test funkciji (cap 90 s).

    Kalibrisano na 6 stvarnih pytest pokretanja (vidi REPORT.md): greska -30%..+140%,
    tipicno +10-40%. Nije garancija — samo za budzet/odluku.
    """
    total = 0.0
    for t in tests:
        ndef = files.get(t, [None, 0])[1] or 0
        total += min(90.0, 1.5 + 0.09 * ndef)
    return round(total, 1)


def _near_dirs(repo, changed, files):
    """Podfolderi test roota koji odgovaraju imenu modula/paketa (npr. testing/python/).

    Vraca uredjenu listu kandidata (max 2 po podfolderu): unutar podfoldera
    prvo fajlovi sa najvise test funkcija (najveca pokrivenost modula), pa putanja.
    Koristi se samo kao dopuna kad import-graph promasi (npr. testing/python/fixtures.py
    ne importuje _pytest.python, a testira ga).
    """
    names = set()
    for c in changed:
        d = _dotted(c)
        if not d:
            continue
        parts = d.split(".")
        names.add(parts[-1])
        for p in parts[:-1]:
            names.add(p.lstrip("_"))
        names.add(_stem(c))
    names = {n for n in names if len(n) >= 3}
    if not names:
        return []
    per = {}
    for path in files:
        td = _test_dir_of(path)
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


def _select(repo, changed_files, cap=15, budget_s=120):
    repo = os.path.abspath(str(repo))
    res = {"tests": [], "tier": "none", "est_s": 0.0, "why": ""}
    if not os.path.isdir(repo):
        res["why"] = "repo ne postoji"
        return res
    if isinstance(changed_files, (str, bytes, os.PathLike)):
        changed_files = [changed_files]
    changed = [p for p in (_rel(repo, c) for c in (changed_files or [])) if p]
    if not changed:
        res["why"] = "nema izmjena"
        return res
    try:
        cap = max(1, int(cap))
    except (TypeError, ValueError):
        cap = 15

    files, cached = _load_files(repo)

    # --- varijante dotted imena za A tier
    variants, stems, changed_tests = [], [], []
    for c in changed:
        d = _dotted(c)
        if d:
            variants.append(d)
            stems.append(d.split(".")[-1])
        stems.append(_stem(c))
        if _is_test_file(c) and c.endswith(".py"):
            changed_tests.append(c)
    variants = sorted(set(variants))
    stems = [s for s in dict.fromkeys(stems) if len(s) >= 3]
    changed_tests = sorted(set(changed_tests))

    cand = {}  # path -> [tier, score]

    # --- A) import-graph (+ direktno izmijenjeni test fajlovi)
    for path, (imports, _ndef) in files.items():
        n = _matches(imports, variants) if variants else 0
        if n:
            cand[path] = ["import", 40 * n]
    for t in changed_tests:
        if t in files:
            cand[t] = ["import", 1000]
        elif os.path.isfile(os.path.join(repo, t)):
            cand[t] = ["import", 1000]

    picked, tier_a = _take(cand, cap)

    # --- A0) dopuna: test-podfolder koji odgovara imenu modula (bounded, max ~2/podfolder)
    extra = 0
    if picked and len(picked) < cap:
        near = _near_dirs(repo, changed, files)
        for p in near:
            if len(picked) >= cap or extra >= 2:
                break
            if p in picked:
                continue
            picked.append(p)
            extra += 1
    if len(picked) >= cap:
        return _finish(res, files, picked, "import", cached, variants, stems, changed, extra)

    # --- B) ime
    cand = {}
    for path in files:
        base = path.rsplit("/", 1)[-1]
        for s in stems:
            if base == "test_%s.py" % s:
                score = 30
            elif base == "%s_test.py" % s:
                score = 25
            elif base.startswith("test_%s" % s):
                score = 20
            elif s in base:
                score = 10
            else:
                continue
            if path not in cand or cand[path][1] < score:
                cand[path] = ["name", score]
    for t in changed_tests:
        if t in files:
            cand[t] = ["name", 1000]
    more, _ = _take(cand, cap - len(picked))
    picked += more
    picked = list(dict.fromkeys(picked))
    if picked:
        return _finish(res, files, picked, "import" if tier_a else "name",
                       cached, variants, stems, changed, extra)

    # --- C) dir fallback (tests/ ili testing/)
    cand = {}
    for path in files:
        td = _test_dir_of(path)
        if td and td[0] in ("tests", "testing") and not path.endswith("__init__.py"):
            cand[path] = ["dir", max(1, 20 - td[1])]
    more, _ = _take(cand, min(cap, 15))
    picked = more
    if picked:
        return _finish(res, files, picked, "dir", cached, variants, stems, changed, 0)

    res["why"] = "nema kandidata (ni import, ni ime, ni tests/testing dir)"
    return res


def _take(cand, limit):
    """Sortiraj (score desc, putanja) i uzmi do limit."""
    items = sorted(cand.items(), key=lambda kv: (-kv[1][1], kv[0]))
    out = [p for p, _ in items[:max(0, limit)]]
    tier = items[0][1][0] if items else None
    return out, tier


def _finish(res, files, picked, tier, cached, variants, stems, changed, extra=0):
    picked = list(dict.fromkeys(picked))
    res["tests"] = picked
    res["tier"] = tier
    res["est_s"] = _est_s(files, picked)
    note = "; +%d dir(near)" % extra if extra else ""
    res["why"] = (
        "%d izmijenjenih (%s); moduli=%s; izabrano %d; tier=%s%s; est %.1fs; %s"
        % (len(changed), ",".join(changed[:3]), "/".join(variants[:3]) or "-",
           len(picked), tier, note, res["est_s"], "kes" if cached else "scan")
    )
    return res


# ---------------------------------------------------------------- public API
def explain(repo, changed_files):
    """Za debug: [(test, tier, score)] za sve kandidate, sortirano."""
    repo = os.path.abspath(str(repo))
    res = select(repo, changed_files, cap=10 ** 6)
    if isinstance(changed_files, (str, bytes, os.PathLike)):
        changed_files = [changed_files]
    files, _ = _load_files(repo)
    changed = [p for p in (_rel(repo, c) for c in (changed_files or [])) if p]
    variants = sorted({d for d in (_dotted(c) for c in changed) if d})
    stems = [s for s in dict.fromkeys(_stem(c) for c in changed) if len(s) >= 3]
    rows = []
    for t in res["tests"]:
        if t in files and _matches(files[t][0], variants):
            rows.append((t, "import", 40 * _matches(files[t][0], variants)))
        elif t.split("/")[-1].startswith("test_") or t.split("/")[-1].endswith("_test.py"):
            base = t.rsplit("/", 1)[-1]
            best = 0
            for s in stems:
                if base == "test_%s.py" % s:
                    best = max(best, 30)
                elif base == "%s_test.py" % s:
                    best = max(best, 25)
                elif base.startswith("test_%s" % s):
                    best = max(best, 20)
                elif s in base:
                    best = max(best, 10)
            rows.append((t, "name" if best else "dir", best or 1))
        else:
            rows.append((t, "dir", 1))
    rows.sort(key=lambda r: (r[1] != "import", -r[2], r[0]))
    return rows


def select(repo, changed_files, cap=15, budget_s=120):
    """Izaberi testove za izmijenjene fajlove.

    Vraca {"tests": [relpaths], "tier": "import|name|dir|none",
            "est_s": float, "why": str}
    """
    res = _select(repo, changed_files, cap=cap, budget_s=budget_s)
    try:
        budget = float(budget_s)
    except (TypeError, ValueError):
        budget = 0.0
    if budget > 0 and res["est_s"] > budget and len(res["tests"]) > 1:
        files, _ = _load_files(os.path.abspath(str(repo)))
        kept = list(res["tests"])
        while len(kept) > 1 and _est_s(files, kept) > budget:
            kept.pop()
        res["tests"] = kept
        res["est_s"] = _est_s(files, kept)
        res["why"] += "; skraceno na budzet %.0fs" % budget
    return res


def _cli(argv):
    repo, changed, as_json = ".", [], False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--repo" and i + 1 < len(argv):
            repo = argv[i + 1]; i += 2
        elif a == "--files":
            i += 1
            while i < len(argv) and not argv[i].startswith("--"):
                changed.append(argv[i]); i += 1
        elif a == "--json":
            as_json = True; i += 1
        elif a == "--explain":
            as_json = False; i += 1
            return {"explain": explain(repo, changed)}
        else:
            i += 1
    return select(repo, changed)


if __name__ == "__main__":
    r = _cli(sys.argv[1:])
    print(json.dumps(r, indent=2, ensure_ascii=False))
