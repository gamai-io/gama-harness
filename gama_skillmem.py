#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_skillmem.py — skill-first izbor + memorija (CBR + semanticka) za GAMA harness-daemon."""
from __future__ import annotations
import hashlib, json, os, re, sqlite3, sys, threading, time, urllib.request
try:
    import requests as _requests
except Exception:
    _requests = None

WORKDIR = os.getcwd()
_HERE = os.path.dirname(os.path.abspath(__file__))
_HOME = os.path.expanduser("~")


def _skill_public():
    try:
        if str(os.environ.get("GAMA_ALLOW_OPERATOR") or "").strip() == "1":
            return False
        if getattr(sys, "frozen", False):
            return True
        if str(os.environ.get("GAMA_PUBLIC") or "").strip().lower() in ("1", "true", "yes", "on"):
            return True
        _pf = str(os.environ.get("GAMA_PROFILE") or "").strip().lower()
        return (not _pf) or _pf == "external"
    except Exception:
        return False


def _env(name, default):
    v = os.environ.get(name)
    return v if v not in (None, "") else default


def _isabs(p):
    try:
        return os.path.isabs(p)
    except Exception:
        return False


SKILLS_DIR = _env("GAMA_SKILLS_DIR", os.path.join(os.path.expanduser("~"), ".agents", "skills"))
if not _isabs(SKILLS_DIR):
    SKILLS_DIR = os.path.join(_HOME, ".agents", "skills")
for _c in (os.path.join(_HOME, ".agents", "skills"), os.path.join(WORKDIR, ".agents", "skills"), os.path.join(_HERE, ".agents", "skills")):
    if not os.path.isdir(SKILLS_DIR) and os.path.isdir(_c):
        SKILLS_DIR = _c
CASES_DB = _env("GAMA_CASES_DB", os.path.join(os.path.expanduser("~"), "gamacode", "cases.db"))
if not _isabs(CASES_DB):
    CASES_DB = os.path.join(_HOME, "gamacode", "cases.db")
MEM_DB = _env("GAMA_MEM_DB", os.path.join(os.path.expanduser("~"), "workspace", "harness_mem.db"))
if not _isabs(MEM_DB):
    MEM_DB = os.path.join(_HOME, "workspace", "harness_mem.db")
EMBED_URL = _env("GAMA_EMBED_URL", "http://127.0.0.1:8064/v1/embeddings")  # EMBED_LOCAL_V1: embed is on localnode (remote1 :8064 dead)
EMBED_MODEL = _env("GAMA_EMBED_MODEL", "bge-m3")
EMBED_TIMEOUT = float(_env("GAMA_EMBED_TIMEOUT", "8") or 8)
SCAN_CACHE = _env("GAMA_SCAN_CACHE", os.path.join(_HERE, "gama_skills_scan_cache.json"))  # SCAN_CACHE_V1
if _skill_public():
    if not os.environ.get("GAMA_SKILLS_DIR"):
        SKILLS_DIR = os.path.join(_HOME, ".gamacode", "skills")
    if not os.environ.get("GAMA_SCAN_CACHE"):
        SCAN_CACHE = os.path.join(_HOME, ".gamacode", "skills_scan_cache.json")
SCAN_TTL = float(_env("GAMA_SCAN_TTL", "3600") or 3600)

SYSTEM_CAPS = ("Ti si GAMACODE — GAMA harness agent i mozak sistema. Izvršavaš se na localnode (Linux) kontrolnom čvoru; "
               "NISI Windows mašina. Windows mašinama (workstation/server/nodeb/kuća) upravljaš PREKO remote (HC). "
               "Radiš tačno, bez izmišljanja. Za svaku akciju koristi odgovarajući alat. Prije nego kažeš da je gotovo, VERIFIKUJ dokazom. "
               "Odgovaraj kratko na bosanskom jeziku (ijekavica, latinica) SA DIJAKRITIKOM (č, ć, š, ž, đ) — NIKAD ne piši na engleskom i NIKAD ne ispisuj svoje razmišljanje/plan, samo krajnji odgovor.")

_ROUTER_PATHS = [_HERE, WORKDIR, os.path.join(os.path.expanduser("~"), "workspace"),
                 os.path.join(os.path.expanduser("~"), "gamacode"), os.path.join(_HOME, "workspace"), os.path.join(_HOME, "gamacode")]
_FOLD = str.maketrans({"č": "c", "ć": "c", "ž": "z", "š": "s", "đ": "d", "Č": "c", "Ć": "c", "Ž": "z", "Š": "s", "Đ": "d"})
_STOP = set(("i na u za se da je li sa od do po kao koji koja koje kako sta the a of to in on and or "
             "daj navedi nabroji izlistaj pokazi kazi reci napisi sastavi objasni opisi predlozi molim "
             "tri dva jedan jedna cetiri pet sest sedam osam devet deset sto "
             "kratak kratka kratko ukratko razlog razloga prednost prednosti nedostatak mana "
             "primjer primjera primjeri ideja ideje savjet savjeta korak koraka lista listu "
             "write give list name short briefly reason reasons example examples explain tell show "
             "please help about more best main thing things using use").split())
_WORD = re.compile(r"[A-Za-z0-9]{3,}")
_META_GUARD = {"ref", "referenca", "referencija", "referal", "referral", "referencu", "reference"}
_ROUTER = None
_ROUTER_TRIED = False
_SCAN = None
_SCAN_LOCK = threading.Lock()
_BODY = {}


def _fold(s):
    try:
        return (s or "").translate(_FOLD).lower()
    except Exception:
        return (s or "").lower()


def _toks(s):
    try:
        return [w for w in _WORD.findall(_fold(s)) if w not in _STOP]
    except Exception:
        return []


def _distinct_toks(s):
    """DISTINCT_TOK_V1: only content words (>=5 characters or containing a digit). Generic words are not counted."""
    out = []
    try:
        for w in _toks(s):
            if len(w) >= 5 or any(ch.isdigit() for ch in w):
                if w not in out:
                    out.append(w)
    except Exception:
        pass
    return out


def _shared_distinct(q, cand):
    """Koliko nosivih rijeci upita se javlja u kandidatu (prefix 5 zbog morfologije)."""
    try:
        qd = _distinct_toks(q)
        cd = _distinct_toks(cand)
        if not qd or not cd:
            return 0
        cp = set(w[:5] for w in cd)
        return sum(1 for w in qd if w[:5] in cp)
    except Exception:
        return 0


def _steps_tools(steps_json):
    """Return a list of unique tools in the recipe (string or JSON list)."""
    try:
        st = json.loads(steps_json) if isinstance(steps_json, str) else (steps_json or [])
    except Exception:
        st = []
    out = []
    for x in st if isinstance(st, list) else []:
        if not isinstance(x, dict):
            continue
        n = str(x.get("tool") or x.get("name") or "")
        if n and n not in out:
            out.append(n)
    return out


def _jaccard(a, b):
    try:
        return len(a & b) / max(1, len(a | b)) if a and b else 0.0
    except Exception:
        return 0.0


def _ensure_parent(path):
    try:
        d = os.path.dirname(path)
        if d and not os.path.isdir(d):
            os.makedirs(d, exist_ok=True)
    except Exception:
        pass


def _load_router():
    global _ROUTER, _ROUTER_TRIED
    if _ROUTER_TRIED:
        return _ROUTER
    _ROUTER_TRIED = True
    for p in _ROUTER_PATHS:
        try:
            if p and os.path.isdir(p) and p not in sys.path:
                sys.path.insert(0, p)
        except Exception:
            pass
    try:
        import gama_skill_router as r
        _ROUTER = r
    except Exception:
        _ROUTER = None
    return _ROUTER


def _skill_dirs():
    """SKILLS_MULTI_DIR_V3: SKILLS_DIR + extra + opencode/claude/.agents compatibility discovery."""
    dirs = [SKILLS_DIR] if os.path.isdir(SKILLS_DIR) else []
    try:
        _home = os.path.expanduser("~")
        if _skill_public():
            _cands = [
                os.path.join(WORKDIR, ".opencode", "skills"),
                os.path.join(WORKDIR, ".claude", "skills"),
                os.path.join(WORKDIR, ".agents", "skills"),
                os.path.join(WORKDIR, ".codex", "skills"),
            ]
        else:
            _codex_home = os.path.expanduser(str(os.environ.get("CODEX_HOME") or os.path.join(_home, ".codex")))
            _cands = [
                os.path.join(_home, ".config", "opencode", "skills"),
                os.path.join(_home, ".claude", "skills"),
                os.path.join(_home, ".agents", "skills"),
                os.path.join(_codex_home, "skills"),
                os.path.join(WORKDIR, ".opencode", "skills"),
                os.path.join(WORKDIR, ".claude", "skills"),
                os.path.join(WORKDIR, ".agents", "skills"),
                os.path.join(WORKDIR, ".codex", "skills"),
            ]
        try:
            import subprocess as _sps
            _r = _sps.run(["git", "rev-parse", "--show-toplevel"], cwd=os.getcwd(),
                          capture_output=True, text=True, timeout=2)
            _top = (str(_r.stdout or "").strip().splitlines() or [""])[-1].strip()
            if _r.returncode == 0 and _top:
                _cands += [os.path.join(_top, ".opencode", "skills"),
                           os.path.join(_top, ".claude", "skills"),
                           os.path.join(_top, ".agents", "skills"),
                           os.path.join(_top, ".codex", "skills")]
        except Exception:
            pass
        for d in _cands:
            if d and os.path.isdir(d) and d not in dirs:
                dirs.append(d)
    except Exception:
        pass
    extra = os.environ.get("GAMA_SKILLS_EXTRA", "" if _skill_public() else os.path.expanduser("~/.agents/skills_lib"))
    for d in str(extra or "").split(":"):
        d = d.strip()
        if d and os.path.isdir(d) and d not in dirs:
            dirs.append(d)
    return dirs


def _scan_fingerprint():
    """SKILL_FP_V2 (2026-12-15, deep audit): fingerprint includes SKILL.md paths, mtime_ns and
    size (top-dir mtime missed SKILL.md changes inside an existing folder)."""
    info, parts = [], []
    for d in _skill_dirs():
        try:
            mt = os.path.getmtime(d)
        except Exception:
            mt = 0.0
        rows = []
        _dl = time.time() + 2.0  # SKILL_FP_BUDGET_V1 (21.12.2026): scan hung for minutes on ~/.gamacode/.agents/skills/quarantine
        try:
            for root, dirs, files in os.walk(d):
                if time.time() > _dl:
                    break
                dirs[:] = [x for x in sorted(dirs) if x not in (".git", "__pycache__", "node_modules")
                           and x.lower() != ".trash"
                           and not x.startswith(("_auto_quarantine", "skills_quarantine", "skills.bak", "_auto"))]
                if "SKILL.md" in files:
                    fp0 = os.path.join(root, "SKILL.md")
                    try:
                        st = os.stat(fp0)
                        rows.append((os.path.relpath(fp0, d), int(st.st_mtime_ns), int(st.st_size)))
                    except Exception:
                        pass
        except Exception:
            pass
        rows.sort()
        cnt = len(rows)
        info.append({"path": d, "mtime": round(mt, 3), "count": cnt})
        parts.append("%s|%.3f|%d|%s" % (d, mt, cnt, hashlib.sha256(repr(rows).encode("utf-8", "replace")).hexdigest()[:24]))
    fp = hashlib.sha1("||".join(parts).encode("utf-8", "replace")).hexdigest()
    return fp, info


def _cache_read():
    """Read scan cache. Returns dict, or None on missing/corrupt (-> rescan)."""
    try:
        with open(SCAN_CACHE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return None
        if not isinstance(data.get("items"), list):
            return None
        return data
    except Exception:
        return None


def _cache_write(items, fp, dirs_info):
    """Atomic cache write (tmp + os.replace); never raises."""
    tmp = None
    try:
        payload = {"version": 1, "ts": time.time(), "fingerprint": fp,
                   "dirs": dirs_info, "count": len(items), "items": items}
        _ensure_parent(SCAN_CACHE)
        tmp = "%s.tmp.%d" % (SCAN_CACHE, os.getpid())
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False)
        os.replace(tmp, SCAN_CACHE)
        return True
    except Exception:
        try:
            if tmp:
                os.remove(tmp)
        except Exception:
            pass
        return False


def _scan_walk():
    """Full filesystem scan (slow) -> list of {name, path, desc}."""
    items, seen = [], set()
    for _sd in _skill_dirs():
        try:
            for root, dirs, files in os.walk(_sd):
                # SCAN_SKIP_JUNK_V1 (2026-11-27): karantin/backup i auto-skillovi iz pitanja
                # are not scanned (264 contaminants were entering recommendations).
                _rl = root.lower()
                if "_auto_quarantine" in _rl or "_bak" in _rl or "node_modules" in _rl:
                    continue
                if ".trash" in [p.lower() for p in root.split(os.sep)]:
                    continue
                if os.path.basename(root).startswith("gama-auto-"):
                    continue
                if "SKILL.md" not in files:
                    continue
                p = os.path.join(root, "SKILL.md")
                if p in seen:
                    continue
                seen.add(p)
                name = os.path.basename(root)
                try:
                    txt = open(p, "r", encoding="utf-8", errors="replace").read()
                except Exception:
                    txt = ""
                m = re.search(r"^name:\s*(.+?)\s*$", txt, re.M)
                if m:
                    name = m.group(1).strip().strip("'\"")
                m = re.search(r"^description:\s*(.+?)\s*$", txt, re.M)
                desc = m.group(1).strip().strip("'\"") if m else txt[:200]
                items.append({"name": name, "path": p, "desc": desc})
        except Exception:
            pass
    return items


_SCAN_TS = 0.0
_SCAN_FP = ""


def _scan_skills(force=False):
    """SCAN_CACHE_V1 + SKILL_REFRESH_V2: cache is refreshed when the fingerprint changes or TTL expires
    (previously the in-memory _SCAN forever returned the old list)."""
    global _SCAN, _SCAN_TS, _SCAN_FP
    if _SCAN is not None and not force:
        age0 = time.time() - float(_SCAN_TS or 0.0)
        if SCAN_TTL <= 0 or age0 <= min(SCAN_TTL, 60.0):
            return _SCAN
        try:
            fp_now, _ = _scan_fingerprint()
        except Exception:
            fp_now = ""
        if fp_now == _SCAN_FP and age0 <= SCAN_TTL:
            return _SCAN
    with _SCAN_LOCK:
        fp, dirs_info = _scan_fingerprint()
        if _SCAN is not None and not force:
            age = time.time() - float(_SCAN_TS or 0.0)
            if fp == _SCAN_FP and (SCAN_TTL <= 0 or age <= SCAN_TTL):
                return _SCAN
        if not force:
            cache = _cache_read()
            if cache is not None and cache.get("fingerprint") == fp:
                age = time.time() - float(cache.get("ts") or 0.0)
                if SCAN_TTL <= 0 or age <= SCAN_TTL:
                    cached = cache.get("items")
                    if isinstance(cached, list):
                        _SCAN = cached
                        _SCAN_FP = fp
                        _SCAN_TS = float(cache.get("ts") or 0.0) or time.time()
                        return _SCAN
        items = _scan_walk()
        _cache_write(items, fp, dirs_info)
        _SCAN = items
        _SCAN_FP = fp
        _SCAN_TS = time.time()
        return items


def rescan():
    """Force a full rescan + cache rewrite. Returns item count."""
    _scan_skills(force=True)
    return len(_SCAN or [])


def _read_body(p):
    try:
        return open(p, "r", encoding="utf-8", errors="replace").read()
    except Exception:
        return ""


def _guess_path(name):
    try:
        c = os.path.join(SKILLS_DIR, name, "SKILL.md")
        if os.path.isfile(c):
            return c
        for it in _scan_skills():
            if it["name"] == name:
                return it["path"]
    except Exception:
        pass
    return ""


def skill_body(name):
    try:
        if name in _BODY:
            return _BODY[name]
        p = _guess_path(name)
        _BODY[name] = _read_body(p) if p else ""
        return _BODY[name]
    except Exception:
        return ""


def _summary(name, path):
    try:
        body = _read_body(path or _guess_path(name))
        body = re.sub(r"^---.*?---\s*", "", body, count=1, flags=re.S)
        return body.strip()[:600]
    except Exception:
        return ""


def _fallback_best(query, k=2):
    q = set(_toks(query))
    if not q:
        return []
    if len(q) == 1 and next(iter(q)) in _META_GUARD:
        return []
    out = []
    for it in _scan_skills():
        nm = set(_toks(it["name"].replace("-", " ")))
        text = nm | set(_toks(it["desc"]))
        if not text:
            continue
        _cand = it["name"].replace("-", " ") + " " + str(it.get("desc") or "")
        _sh = _shared_distinct(query, _cand)
        if _sh < 1:
            continue
        sc = sum((3.0 if w in nm else 1.0) for w in q if w in text)
        if sc > 0 and (sc / (3.0 * max(1, len(q)))) >= float(_env("GAMA_SKILL_MIN_SCORE", "0.45")):
            out.append((sc, it))
    out.sort(key=lambda x: -x[0])
    _den = 3.0 * max(1, len(q))
    return [{"name": it["name"], "score": round(min(1.0, sc / _den), 3), "path": it["path"],
             "summary": _summary(it["name"], it["path"])} for sc, it in out[:max(1, k)]]


def skill_best(query, k=2):
    try:
        r = _load_router()
        if r is not None and hasattr(r, "best"):
            res = None
            try:
                res = r.best(query, k=k)
            except Exception:
                res = None
            if res:
                out = []
                for it in res[:max(1, k)]:
                    nm = (it.get("name") or "").strip()
                    if not nm:
                        continue
                    sc = float(it.get("score") or 0.0)
                    # SKILL_RELEVANCE_GATE_V1 (2026-11-27): skill se NE preporucuje na puko poklapanje
                    # generic words ("give three ..."). A content word + score threshold is required.
                    sh = _shared_distinct(query, nm.replace("-", " ") + " " + str(it.get("description") or ""))
                    if nm.startswith("gama-auto-"):
                        if str(_env("GAMA_SKILL_AUTO_INJECT", "0")).strip().lower() not in ("1", "true", "on", "yes"):
                            continue
                        if sh < 2 or sc < 0.70:
                            continue
                    elif sh < 1 or sc < float(_env("GAMA_SKILL_MIN_SCORE", "0.45")):
                        continue
                    p = it.get("path") or _guess_path(nm)
                    out.append({"name": nm, "score": sc, "path": p or "", "summary": _summary(nm, p)})
                if out:
                    return out
    except Exception:
        pass
    return _fallback_best(query, k)


def _embed(text):
    try:
        t = str(text or "").strip()
        if not t:
            return None
        payload = {"model": EMBED_MODEL, "input": [t]}
        j = None
        if _requests is not None:
            try:
                r = _requests.post(EMBED_URL, json=payload, timeout=EMBED_TIMEOUT)
                r.raise_for_status()
                j = r.json()
            except Exception:
                j = None
        if j is None:
            try:
                req = urllib.request.Request(EMBED_URL, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=EMBED_TIMEOUT) as f:
                    j = json.loads(f.read().decode("utf-8", "replace"))
            except Exception:
                j = None
        if isinstance(j, dict):
            if isinstance(j.get("data"), list) and j["data"]:
                v = j["data"][0].get("embedding") if isinstance(j["data"][0], dict) else None
                if isinstance(v, list) and v:
                    return [float(x) for x in v]
    except Exception:
        return None
    return None


def _cos(a, b):
    try:
        if not a or not b:
            return 0.0
        s = na = nb = 0.0
        for i in range(min(len(a), len(b))):
            s += a[i] * b[i]; na += a[i] * a[i]; nb += b[i] * b[i]
        return s / ((na ** 0.5) * (nb ** 0.5)) if na > 0 and nb > 0 else 0.0
    except Exception:
        return 0.0


def _case_conn():
    _ensure_parent(CASES_DB)
    c = sqlite3.connect(CASES_DB, timeout=10)
    c.execute("""CREATE TABLE IF NOT EXISTS cases(id INTEGER PRIMARY KEY AUTOINCREMENT, app TEXT, intent TEXT, goal TEXT, steps_json TEXT, ok INTEGER DEFAULT 0, fail INTEGER DEFAULT 0, ts REAL, last_ok_ts REAL)""")
    return c


def _traj_ok(trajectory):
    try:
        if trajectory is None:
            return True
        if isinstance(trajectory, dict):
            if "ok" in trajectory:
                return bool(trajectory.get("ok"))
            trajectory = trajectory.get("steps", [])
        if isinstance(trajectory, (list, tuple)):
            oks = [s.get("ok") for s in trajectory if isinstance(s, dict) and "ok" in s]
            if oks and not all(oks):
                return False
        return True
    except Exception:
        return True


def cbr_learn(goal, trajectory, ok=None):
    try:
        if ok is None:
            ok = _traj_ok(trajectory)
        try:
            steps_json = json.dumps(trajectory, ensure_ascii=False)[:8000]
        except Exception:
            steps_json = str(trajectory)[:8000]
        g = set(_toks(goal))
        # CBR_LEARN_STRICT_V1 (2026-11-27): 0.34 was merging different tasks (reservoir recipe
        # overwrote the case for "three benefits of testing"). Now requires 2 content words + 0.45.
        _gl = str(goal or "")
        if re.match(r"(?i)\s*(daj|navedi|nabroji|izlistaj|pokazi|kazi|reci|objasni|opisi|koliko|koji|"
                    r"koja|koje|sta|zasto|kako|list|give|tell|explain)\b", _gl) and len(trajectory or []) < 2:
            return {"skipped": "question_without_tools"}
        if len(_steps_tools(trajectory)) < 2:
            return {"skipped": "not_a_procedure"}
        con = _case_conn()
        rows = con.execute("SELECT id,goal,steps_json,ok,fail FROM cases").fetchall()
        best = None
        for cid, cgoal, csteps, cok, cfail in rows:
            j = _jaccard(g, set(_toks(cgoal)))
            if _shared_distinct(goal, cgoal) < 2 or j < 0.45:
                continue
            if j >= 0.45 and (best is None or j > best[0]):
                best = (j, cid)
        now = time.time()
        if best is not None:
            cid = best[1]
            if ok:
                con.execute("UPDATE cases SET ok=ok+1, last_ok_ts=?, steps_json=? WHERE id=?", (now, steps_json, cid))
            else:
                con.execute("UPDATE cases SET fail=fail+1 WHERE id=?", (cid,))
            con.commit(); con.close()
            return {"id": cid, "updated": True, "ok": bool(ok)}
        con.execute("INSERT INTO cases(app,intent,goal,steps_json,ok,fail,ts,last_ok_ts) VALUES(?,?,?,?,?,?,?,?)",
                    ("", " ".join(sorted(g)[:6]), str(goal or ""), steps_json, 1 if ok else 0, 0 if ok else 1, now, now if ok else 0.0))
        cid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
        con.commit(); con.close()
        return {"id": cid, "updated": False, "ok": bool(ok)}
    except Exception:
        return None


def cbr_recall(goal):
    try:
        g = set(_toks(goal))
        if not g:
            return None
        con = _case_conn()
        rows = con.execute("SELECT id,goal,steps_json,ok,fail FROM cases WHERE ok>0").fetchall()
        con.close()
        best = None
        qd = set(_distinct_toks(goal))
        _min_ok = int(_env("GAMA_CBR_MIN_OK", "1"))
        for cid, cgoal, steps, ok, fail in rows:
            if int(ok or 0) < _min_ok:
                continue
            if len(_steps_tools(steps)) < 2:
                continue

            j = _jaccard(g, set(_toks(cgoal)))
            # CBR_RELEVANCE_GATE_V1: recept se ne nudi na poklapanje generickih rijeci
            sh = _shared_distinct(goal, cgoal)
            if sh < 2 or j < float(_env("GAMA_CBR_MIN_JACCARD", "0.45")):
                continue
            if j >= 0.34 and (best is None or j > best[0]):
                best = (j, cid, cgoal, steps)
        if best is None:
            return None
        j, cid, cgoal, steps = best
        try:
            st = json.loads(steps or "[]")
        except Exception:
            st = []
        return {"id": cid, "goal": cgoal, "steps": st, "score": round(j, 3)}
    except Exception:
        return None


def _mem_conn():
    _ensure_parent(MEM_DB)
    c = sqlite3.connect(MEM_DB, timeout=10)
    c.execute("CREATE TABLE IF NOT EXISTS mem(id INTEGER PRIMARY KEY AUTOINCREMENT, hash TEXT UNIQUE, text TEXT, ts REAL, vec_json TEXT)")
    return c


def mem_remember(text):
    try:
        t = str(text or "").strip()
        if not t:
            return None
        h = hashlib.sha1(_fold(t).encode("utf-8", "replace")).hexdigest()
        vec = _embed(t)
        vj = json.dumps(vec) if vec else ""
        con = _mem_conn()
        cur = con.execute("SELECT id FROM mem WHERE hash=?", (h,)).fetchone()
        if cur:
            con.execute("UPDATE mem SET text=?, ts=?, vec_json=? WHERE id=?", (t, time.time(), vj, cur[0]))
            mid = cur[0]
        else:
            con.execute("INSERT INTO mem(hash,text,ts,vec_json) VALUES(?,?,?,?)", (h, t, time.time(), vj))
            mid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
        con.commit(); con.close()
        return {"id": mid, "embedded": bool(vec)}
    except Exception:
        return None


def mem_recall(query, k=3):
    try:
        q = str(query or "").strip()
        if not q:
            return []
        qv = _embed(q)
        con = _mem_conn()
        rows = con.execute("SELECT id,text,vec_json FROM mem ORDER BY ts DESC LIMIT 5000").fetchall()
        con.close()
        scored = []
        if qv:
            for mid, text, vj in rows:
                try:
                    v = json.loads(vj) if vj else None
                except Exception:
                    v = None
                if v:
                    sc = _cos(qv, v)
                    if sc > 0:
                        scored.append((sc, text))
        if not scored:
            qt = set(_toks(q))
            for mid, text, vj in rows:
                j = _jaccard(qt, set(_toks(text)))
                if j > 0:
                    scored.append((j, text))
        scored.sort(key=lambda x: -x[0])
        return [{"text": t, "score": round(float(s), 3)} for s, t in scored[:max(1, k)]]
    except Exception:
        return []


def build_context(user_text, session_msgs=None):
    msgs = []
    try:
        msgs.append({"role": "system", "content": SYSTEM_CAPS})
        sk = skill_best(user_text, k=2)
        if sk:
            lines = ["Preporuceni skill: " + sk[0]["name"]]
            if len(sk) > 1:
                lines.append("Alternativa: " + sk[1]["name"])
            if sk[0].get("summary"):
                lines.append(sk[0]["summary"][:600])
            lines.append("Koristi alate i verifikuj dokazom prije nego zavrsis.")
            msgs.append({"role": "system", "content": "\n".join(lines)})
        rec = cbr_recall(user_text)
        if rec:
            try:
                stxt = json.dumps(rec.get("steps"), ensure_ascii=False)
            except Exception:
                stxt = str(rec.get("steps"))
            msgs.append({"role": "system", "content": ("DOKAZANI RECEPT: " + stxt)[:660]})
    except Exception:
        pass
    try:
        if session_msgs:
            for m in session_msgs:
                if isinstance(m, dict) and m.get("role"):
                    msgs.append({"role": m.get("role"), "content": str(m.get("content") or "")})
    except Exception:
        pass
    msgs.append({"role": "user", "content": str(user_text or "")})
    return msgs


def learn_from_trajectory(goal, trajectory, say=""):
    if _skill_public():
        return None
    out = {}
    try:
        out["cbr"] = cbr_learn(goal, trajectory)
    except Exception:
        out["cbr"] = None
    try:
        txt = (str(goal or "") + " => " + str(say or "")).strip()
        out["mem"] = mem_remember(txt) if txt else None
    except Exception:
        out["mem"] = None
    return out


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    print("SKILLS_DIR:", SKILLS_DIR)
    print("CASES_DB:", CASES_DB)
    print("MEM_DB:", MEM_DB)
    print("SCAN_CACHE:", SCAN_CACHE, "| SCAN_TTL:", SCAN_TTL)
    t0 = time.time()
    n_cold = len(_scan_skills(force=True))   # bypass cache -> real walk
    t1 = time.time()
    _SCAN = None                              # drop in-memory; cache file kept
    n_cache = len(_scan_skills())             # should load from JSON cache
    t2 = time.time()
    print("cold scan  : %.2fs, %d skills" % (t1 - t0, n_cold))
    print("cached load: %.3fs, %d skills" % (t2 - t1, n_cache))
    if (t1 - t0) > 0 and (t2 - t1) > 0:
        print("speedup    : %.1fx" % ((t1 - t0) / (t2 - t1)))
    print("skill_best('napravi ponudu'):", json.dumps(skill_best("napravi ponudu"), ensure_ascii=False))
    print("mem_recall('pdv'):", json.dumps(mem_recall("pdv"), ensure_ascii=False))
