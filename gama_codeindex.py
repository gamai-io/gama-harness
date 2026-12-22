#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_codeindex — semantički (embed) / leksički indeks koda.

index_repo(path, max_files=500)  -> skenira .py/.md/.ts, chunkuje po def/class
                                    granicama (~800 znakova), upisuje u SQLite
                                    /tmp/gama_work/codeindex.db (chunks + meta).
search(path, query, k=10, db_path=None, include=None, exclude=None,
       symbol=None)
                                  -> top-k [{file, line, symbol, snippet, score,
                                     mode}]; include/exclude = glob po
                                     relativnoj putanji, symbol = substring.
stats(db_path=None)               -> {ok, chunks, files, db_bytes, mode}.
prune(db_path=None, keep_files=0, max_db_mb=200)
                                  -> brise chunkove fajlova kojih nema na disku;
                                     VACUUM ako je DB > max_db_mb.

KORUPCIJA: indeks je CACHE. Ako DB nije validan SQLite (pogresan magic ili
ostecena unutrasnjost), automatski se premjesta u `<db>.corrupt_<ts>` i pravi
se nova baza. Zato index_repo/search/stats/prune nikad ne bacaju zbog
korumpiranog DB fajla; stats/index_repo tada vracaju "recovered"/"quarantined".

CLI:
  python3 gama_codeindex.py stats [--db DB] [--json]
  python3 gama_codeindex.py prune [--db DB] [--keep N] [--max-mb M] [--json]
  python3 gama_codeindex.py search <q> [--path DIR] [--db DB] [-k N] [--json]

Embed: localhost POST http://127.0.0.1:8064/embed ili DeepInfra OpenAI-compat
endpoint (vidi GAMA_CODEINDEX_EMBED_URL / GAMA_CODEINDEX_EMBED_HOSTS /
GAMA_CODEINDEX_EMBED_ALLOW); ako servis ne radi -> LEKSIČKI fallback (TF +
substring bonus), indeks radi BEZ mreže. Vektori se cuvaju u chunks.vec (JSON),
search miješa 0.7*cos + 0.3*lex_norm kad vektori postoje. DeepInfra: Bearer
DEEPINFRA_API_KEY, model GAMA_CODEINDEX_EMBED_MODEL, batch <= 32.
Puni inkr. reindex po mtime (novi/izmijenjeni fajlovi).
NE dira gama_harness.py.
"""
import contextlib
import fnmatch
import json
import math
import os
import re
import sqlite3
import struct
import time
import urllib.request
from urllib.parse import urlsplit

DB_PATH = os.environ.get("GAMA_CODEINDEX_DB", "/var/lib/gama/codeindex.db")
EMBED_URL = os.environ.get("GAMA_CODEINDEX_EMBED_URL", "http://127.0.0.1:8064/embed")
EMBED_TIMEOUT = float(os.environ.get("GAMA_CODEINDEX_EMBED_TIMEOUT", "10"))
EMBED_BATCH = 32
EMBED_MODEL_DEFAULT = "Qwen/Qwen3-Embedding-8B"
EMBED_DEFAULT_HOSTS = "api.deepinfra.com"
# SSRF guard: embed POST smije ici na localhost + hostove iz GAMA_CODEINDEX_EMBED_HOSTS
# (osim uz eksplicitni GAMA_CODEINDEX_EMBED_ALLOW=1).
EMBED_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
EXTS = (".py", ".md", ".ts")
MAX_CHUNK = 800
MAX_FILES = 500
SKIP_DIRS = {"__pycache__", "node_modules", ".git", ".venv", "venv", "dist", "build"}

_BOUNDARY = re.compile(
    r"^\s*(?:def\s+\w+|class\s+\w+|async\s+def\s+\w+|function\s+\w+|"
    r"export\s+(?:function|class|interface|type|const)\s+\w+|interface\s+\w+|"
    r"type\s+\w+\s*=|#{1,4}\s+\S)"
)
_SYMBOL_PY = re.compile(
    r"^\s*(?:async\s+)?def\s+(\w+)|^\s*class\s+(\w+)|^\s*function\s+(\w+)|"
    r"^\s*export\s+(?:function|class|interface|type)\s+(\w+)|^\s*interface\s+(\w+)",
    re.M,
)
_HEAD = re.compile(r"^#{1,4}\s+(.+)$", re.M)
_TOKEN = re.compile(r"\w{3,}", re.UNICODE)


# --------------------------------------------------------------------- db ----
SQLITE_MAGIC = b"SQLite format 3\x00"


def _looks_like_sqlite(path):
    """Brza provjera magic headera. Prazan fajl = validna nova baza (SQLite
    tretira 0-bajtni fajl kao praznu bazu) -> True. Ako se ne moze citati,
    prepusti sqlite3 da odluci (True)."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(16)
    except OSError:
        return True
    if head == b"":
        return True
    return head == SQLITE_MAGIC


def _quarantine_db(db):
    """Premjesti korumpirani DB u `<db>.corrupt_<ts>` i vrati novu putanju.
    Vraca None ako premjestanje nije moguce."""
    ts = time.strftime("%Y%m%d_%H%M%S")
    target = "%s.corrupt_%s" % (db, ts)
    base = target
    n = 1
    while os.path.exists(target):
        target = "%s_%d" % (base, n)
        n += 1
    try:
        os.replace(db, target)
    except OSError:
        return None
    return target


def _init_schema(conn):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS chunks("
        "id INTEGER PRIMARY KEY, file TEXT, line INTEGER, symbol TEXT,"
        "text TEXT, mtime REAL, vec BLOB)"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_chunks_file ON chunks(file)")
    conn.execute("CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT)")


def _connect_ex(db_path=None):
    """Vrati (conn, quarantined_path|None).

    Politika korupcije: indeks je CACHE, pa se nevalidan DB automatski
    premjesta u `<db>.corrupt_<ts>` i pravi se nova baza. Tako index_repo/
    search/stats nikad ne padaju zbog korumpiranog fajla."""
    db = db_path or DB_PATH
    d = os.path.dirname(db)
    if d:
        os.makedirs(d, exist_ok=True)
    quarantined = None
    if os.path.exists(db) and not _looks_like_sqlite(db):
        quarantined = _quarantine_db(db)
    conn = sqlite3.connect(db)
    try:
        _init_schema(conn)
    except sqlite3.DatabaseError:
        # Validan magic ali ostecen unutrasnji format -> isto tretiraj kao cache.
        with contextlib.suppress(Exception):
            conn.close()
        quarantined = _quarantine_db(db) or quarantined
        conn = sqlite3.connect(db)
        _init_schema(conn)
    return conn, quarantined


def _connect(db_path=None):
    conn, _ = _connect_ex(db_path)
    return conn


def _meta_get(conn, key, default=None):
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return row[0] if row else default


def _meta_set(conn, key, value):
    conn.execute("DELETE FROM meta WHERE key=?", (key,))
    conn.execute("INSERT INTO meta(key, value) VALUES(?, ?)", (key, str(value)))


def _forced_mode():
    v = os.environ.get("GAMA_CODEINDEX_MODE", "").strip().lower()
    return v if v in ("embed", "lexical") else None


# ----------------------------------------------------------------- embed ----
def _parse_embed(data, n):
    if isinstance(data, dict):
        for key in ("embeddings", "vectors", "data", "results", "output"):
            if key in data:
                data = data[key]
                break
        else:
            for key in ("embedding", "vector"):
                if key in data:
                    data = [data[key]]
                    break
    if isinstance(data, list) and data and isinstance(data[0], dict):
        items = []
        for i, d in enumerate(data):
            emb = d.get("embedding")
            if emb is None:
                emb = d.get("vector")
            idx = d.get("index")
            items.append((idx if isinstance(idx, int) else i, emb))
        items.sort(key=lambda x: x[0])
        data = [emb for _, emb in items]
    if isinstance(data, list) and data and isinstance(data[0], (int, float)):
        data = [data]
    if not isinstance(data, list) or not data:
        raise ValueError("lose formatirana embedding")
    return data[:n]


def _embed_hosts():
    """Dozvoljeni NE-lokalni hostovi. Env GAMA_CODEINDEX_EMBED_HOSTS (comma);
    ako nije postavljen -> default "api.deepinfra.com"."""
    raw = os.environ.get("GAMA_CODEINDEX_EMBED_HOSTS")
    if raw is None:
        raw = EMBED_DEFAULT_HOSTS
    return {h.strip().lower() for h in raw.split(",") if h.strip()}


def _embed_url_ok(url):
    """SSRF guard za embed endpoint.

    Dozvoljeni su SAMO http/https ka localhostu (127.0.0.1, localhost, ::1) i ka
    hostovima iz GAMA_CODEINDEX_EMBED_HOSTS (default api.deepinfra.com).
    Uz GAMA_CODEINDEX_EMBED_ALLOW=1 dozvoljen je bilo koji host, ali i dalje samo
    http/https. Nikad ne pravi mrežni poziv.
    """
    try:
        parts = urlsplit(url or "")
    except Exception:
        return False
    if parts.scheme not in ("http", "https"):
        return False
    if os.environ.get("GAMA_CODEINDEX_EMBED_ALLOW", "").strip() == "1":
        return True
    host = (parts.hostname or "").strip().lower()
    return host in EMBED_LOCAL_HOSTS or host in _embed_hosts()


def _embed_batch(texts, target, timeout):
    """Jedan HTTP POST (<= EMBED_BATCH tekstova). DeepInfra = OpenAI-compat
    {"model","input"} + Bearer; lokalni servis = {"texts"}."""
    deep = "deepinfra" in target.lower()
    if deep:
        model = os.environ.get("GAMA_CODEINDEX_EMBED_MODEL") or EMBED_MODEL_DEFAULT
        payload_obj = {"model": model, "input": texts}
    else:
        payload_obj = {"texts": texts}
    headers = {"Content-Type": "application/json"}
    if deep:
        key = os.environ.get("DEEPINFRA_API_KEY")
        if key:
            headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(
        target,
        data=json.dumps(payload_obj).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8", "replace"))
    return _parse_embed(data, len(texts))


def _embed(texts, timeout=None, url=None):
    """Vrati listu vektora (isti redoslijed kao texts) ili None ako host nije
    dozvoljen. Dijeli na batcheve od EMBED_BATCH (32)."""
    target = url or EMBED_URL
    if not _embed_url_ok(target):
        # Nedozvoljen host -> preskoči embed (leksički fallback), BEZ mrežnog poziva.
        return None
    if not texts:
        return []
    timeout = EMBED_TIMEOUT if timeout is None else timeout
    out = []
    for i in range(0, len(texts), EMBED_BATCH):
        out.extend(_embed_batch(texts[i:i + EMBED_BATCH], target, timeout))
    return out[:len(texts)]


def _probe_embed(url=None):
    try:
        vecs = _embed(["gama"], url=url)
        if vecs and vecs[0]:
            return vecs[0]
    except Exception:
        pass
    return None


def _pack_vec(vec):
    """VEC_BLOB_V1: float32 BLOB (5x manji DB od JSON-a)."""
    try:
        return struct.pack("<%df" % len(vec), *[float(x) for x in vec])
    except Exception:
        return None


def _unpack_vec(raw):
    """Cita i BLOB (novo) i JSON string (stari indeks)."""
    if raw is None:
        return None
    if isinstance(raw, (bytes, bytearray)):
        try:
            n = len(raw) // 4
            return list(struct.unpack("<%df" % n, bytes(raw)[:n * 4]))
        except Exception:
            return None
    try:
        return json.loads(raw)
    except Exception:
        return None


def _cos(a, b):
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


# -------------------------------------------------------------- chunking ----
def _chunk_file(text, max_chars=MAX_CHUNK):
    """Vrati [(line, text)] — nove granice na def/class/funkciji/headingu,
    hard-split ako je komad > max_chars."""
    lines = text.splitlines()
    parts = []
    cur, start = [], 1
    for i, ln in enumerate(lines, 1):
        if _BOUNDARY.match(ln) and cur:
            parts.append((start, "\n".join(cur)))
            cur, start = [], i
        cur.append(ln)
    if cur:
        parts.append((start, "\n".join(cur)))

    out = []
    for start, body in parts:
        if len(body) <= max_chars:
            out.append((start, body))
            continue
        buf, ln0 = [], start
        acc = 0
        for j, ln in enumerate(body.splitlines()):
            if buf and acc + len(ln) + 1 > max_chars:
                out.append((ln0, "\n".join(buf)))
                ln0 = start + j
                buf, acc = [], 0
            buf.append(ln)
            acc += len(ln) + 1
        if buf:
            out.append((ln0, "\n".join(buf)))
    return out


def _symbol(body, path):
    m = _SYMBOL_PY.search(body)
    if m:
        return next(g for g in m.groups() if g)
    m = _HEAD.search(body)
    if m:
        return m.group(1).strip()[:60]
    return os.path.basename(path)


def _iter_files(root, max_files):
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [
            d for d in sorted(dirnames)
            if d not in SKIP_DIRS and not d.startswith(".")
        ]
        for fn in sorted(filenames):
            if not fn.startswith(".") and fn.endswith(EXTS):
                out.append(os.path.join(dirpath, fn))
                if len(out) >= max_files:
                    return out
    return out


# ------------------------------------------------------------ index_repo ----
def index_repo(path, max_files=MAX_FILES, db_path=None, embed_url=None):
    """Skenira `path` i puni/inkrementalno osvježava SQLite indeks.

    Vraća {ok, files, new, skipped, removed, chunks, mode, db[, recovered,
    quarantined]}. Ako je DB korumpiran, automatski se premjesta u
    `<db>.corrupt_<ts>` i pravi novi indeks (indeks je cache); nikad ne baca."""
    root = os.path.abspath(path)
    url = embed_url or EMBED_URL
    try:
        conn, quarantined = _connect_ex(db_path)
        forced = _forced_mode()

        if forced == "lexical":
            vec_probe, mode = None, "lexical"
        else:
            vec_probe = _probe_embed(url)
            if vec_probe is not None:
                mode = "embed"
                _meta_set(conn, "embed_dim", len(vec_probe))
            else:
                mode = _meta_get(conn, "mode", "lexical")

        files = _iter_files(root, max_files)
        existing = dict(conn.execute("SELECT file, MAX(mtime) FROM chunks GROUP BY file"))
        seen = set()
        n_new = n_skip = 0

        for f in files:
            seen.add(f)
            try:
                mt = os.path.getmtime(f)
            except OSError:
                continue
            if f in existing and abs(existing[f] - mt) < 1e-3:
                n_skip += 1
                continue
            try:
                with open(f, encoding="utf-8", errors="replace") as fh:
                    text = fh.read()
            except OSError:
                continue
            chunks = _chunk_file(text)
            vecs = None
            if mode == "embed" and chunks:
                try:
                    vecs = _embed([b for _, b in chunks], url=url)
                except Exception:
                    vecs = None
            conn.execute("DELETE FROM chunks WHERE file=?", (f,))
            for i, (ln, body) in enumerate(chunks):
                vecj = _pack_vec(vecs[i]) if vecs and i < len(vecs) else None
                conn.execute(
                    "INSERT INTO chunks(file, line, symbol, text, mtime, vec)"
                    " VALUES(?, ?, ?, ?, ?, ?)",
                    (f, ln, _symbol(body, f), body, mt, vecj),
                )
            n_new += 1

        n_removed = 0
        for f in list(existing):
            if f.startswith(root + os.sep) and f not in seen:
                conn.execute("DELETE FROM chunks WHERE file=?", (f,))
                n_removed += 1

        _meta_set(conn, "mode", mode)
        _meta_set(conn, "indexed_at", time.strftime("%Y-%m-%dT%H:%M:%S"))
        _meta_set(conn, "root", root)
        conn.commit()

        total = conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
        conn.close()
        out = {
            "ok": True,
            "files": len(files),
            "new": n_new,
            "skipped": n_skip,
            "removed": n_removed,
            "chunks": total,
            "mode": mode,
            "db": db_path or DB_PATH,
        }
        if quarantined:
            out["recovered"] = True
            out["quarantined"] = quarantined
        return out
    except sqlite3.DatabaseError as e:
        return {"ok": False, "err": "db corrupt: %s: %s" % (type(e).__name__, e)}
    except Exception as e:
        return {"ok": False, "err": "%s: %s" % (type(e).__name__, e)}


# ---------------------------------------------------------------- search ----
def _lexical_score(query, text):
    ql = query.lower()
    tl = text.lower()
    if ql and ql in tl:
        return 3.0 + 0.5 * tl.count(ql)
    toks = _TOKEN.findall(ql)
    if not toks:
        return 0.0
    words = set(_TOKEN.findall(tl))
    s = 0.0
    for t in toks:
        t = t.lower()
        if t in words:
            s += 1.0
            continue
        fuzzy = False
        for w in words:
            if t in w or w in t:
                fuzzy = True
                break
            n = 0
            for c1, c2 in zip(t, w, strict=False):
                if c1 != c2:
                    break
                n += 1
            if n >= 3:  # zajednički prefiks >=3 (npr. sabira~saberi)
                fuzzy = True
                break
        if fuzzy:
            s += 0.5
    return s / len(toks)


def _as_patterns(v):
    """Normalizuj include/exclude u listu globova (str -> [str], None -> [])."""
    if v is None:
        return []
    if isinstance(v, str):
        v = [v]
    return [str(p).replace(os.sep, "/").strip() for p in v if str(p).strip()]


def _rel_path(f, root):
    """Relativna putanja fajla u odnosu na root, uvijek sa '/' (glob stil)."""
    if root:
        try:
            rel = os.path.relpath(f, root)
        except ValueError:
            rel = f
    else:
        rel = f
    return rel.replace(os.sep, "/")


def _glob_any(rel, patterns):
    return any(fnmatch.fnmatch(rel, p) for p in patterns)


def search(path, query, k=10, db_path=None, include=None, exclude=None,
           symbol=None):
    """Top-k chunkova za upit. Ako embed ne pogodi (ili servis ne radi) ->
    leksički fallback. Bez pogotka -> prazna lista. Korumpiran DB -> [].

    Filtri (primjenjuju se PRIJE rangiranja):
      include/exclude — glob(ovi) po relativnoj putanji fajla (fnmatch),
                        npr. "*.py", "src/*".
      symbol          — substring match na symbol (case-insensitive).
    Kad su svi None ponasanje je identicno starom (bez filtera)."""
    inc = _as_patterns(include)
    exc = _as_patterns(exclude)
    sym = (symbol or "").strip().lower() or None
    try:
        conn, _ = _connect_ex(db_path)
        root = os.path.abspath(path) if path else None
        try:
            mode = _forced_mode() or _meta_get(conn, "mode", "lexical")
            sql = "SELECT file, line, symbol, text, vec FROM chunks"
            args = ()
            if sym:
                sql += " WHERE LOWER(COALESCE(symbol, '')) LIKE ?"
                args = ("%" + sym + "%",)
            rows = conn.execute(sql, args).fetchall()
        finally:
            conn.close()
    except Exception:
        return []
    if root:
        rows = [r for r in rows if r[0].startswith(root + os.sep)]
    if inc or exc:
        kept = []
        for r in rows:
            rel = _rel_path(r[0], root)
            if inc and not _glob_any(rel, inc):
                continue
            if exc and _glob_any(rel, exc):
                continue
            kept.append(r)
        rows = kept
    if not rows or not (query or "").strip():
        return []

    qvec = None
    if mode == "embed":
        try:
            qv = _embed([query])
            qvec = qv[0] if qv else None
        except Exception:
            qvec = None

    scored = []
    for f, ln, symb, txt, vecj in rows:
        lex = _lexical_score(query, txt)
        cos = None
        if qvec and vecj:
            try:
                cos = _cos(qvec, _unpack_vec(vecj))
            except Exception:
                cos = None
        if cos is not None:
            # hibrid: 0.7*kosinus + 0.3*normalizovan leksički (lex/3 -> [0,1])
            s = 0.7 * max(0.0, cos) + 0.3 * min(1.0, lex / 3.0)
            hit_mode = "hybrid"
        else:
            s = lex
            hit_mode = "lexical"
        if s > 0:
            scored.append((s, f, ln, symb, txt, hit_mode))

    scored.sort(key=lambda x: (-x[0], x[1], x[2]))
    return [
        {
            "file": f,
            "line": ln,
            "symbol": symb,
            "snippet": txt.strip()[:300],
            "score": round(s, 4),
            "mode": hit_mode,
        }
        for s, f, ln, symb, txt, hit_mode in scored[:k]
    ]


# ---------------------------------------------------------- stats / prune ----
def stats(db_path=None):
    """Statistika indeksa: {ok, chunks, files, db_bytes, mode[, recovered,
    quarantined]}. Korumpiran DB se premjesta i prijavljuje kao prazan."""
    db = db_path or DB_PATH
    mode = _forced_mode() or "lexical"
    try:
        if not os.path.exists(db):
            return {"ok": True, "chunks": 0, "files": 0, "db_bytes": 0, "mode": mode}
        conn, quarantined = _connect_ex(db)
        try:
            chunks = conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
            files = conn.execute("SELECT COUNT(DISTINCT file) FROM chunks").fetchone()[0]
            mode = _forced_mode() or _meta_get(conn, "mode", "lexical")
        finally:
            conn.close()
        out = {
            "ok": True,
            "chunks": chunks,
            "files": files,
            "db_bytes": os.path.getsize(db),
            "mode": mode,
        }
        if quarantined:
            out["recovered"] = True
            out["quarantined"] = quarantined
        return out
    except Exception as e:
        return {"ok": False, "err": f"{type(e).__name__}: {e}"}


def prune(db_path=None, keep_files=0, max_db_mb=200):
    """Ukloni chunkove fajlova kojih više nema na disku; VACUUM po limitu.

    keep_files: koliko najsvježijih NESTALIH fajlova (po mtime) ipak zadržati.
    Briše SAMO redove u indeksu — nikad fajlove na disku.
    Vraća {ok, removed_chunks, vacuumed, db_bytes}.
    """
    db = db_path or DB_PATH
    if not os.path.exists(db):
        return {"ok": True, "removed_chunks": 0, "vacuumed": False, "db_bytes": 0}
    removed = 0
    vacuumed = False
    try:
        conn, _quarantined = _connect_ex(db)
        try:
            rows = conn.execute(
                "SELECT file, MAX(mtime) FROM chunks GROUP BY file"
            ).fetchall()
            mtimes = dict(rows)
            missing = [f for f, _ in rows if not os.path.isfile(f)]
            missing.sort(key=lambda f: mtimes.get(f) or 0.0, reverse=True)
            keep = max(0, int(keep_files or 0))
            for f in missing[keep:]:
                cur = conn.execute("DELETE FROM chunks WHERE file=?", (f,))
                removed += max(0, cur.rowcount)
            conn.commit()
            limit = max(0.0, float(max_db_mb)) * 1024 * 1024
            if os.path.getsize(db) > limit:
                conn.execute("VACUUM")
                vacuumed = True
        finally:
            conn.close()
        return {
            "ok": True,
            "removed_chunks": removed,
            "vacuumed": vacuumed,
            "db_bytes": os.path.getsize(db),
        }
    except Exception as e:
        return {"ok": False, "err": f"{type(e).__name__}: {e}"}


def _emit(obj, as_json):
    text = json.dumps(obj, ensure_ascii=False) if as_json else json.dumps(
        obj, ensure_ascii=False, indent=2
    )
    print(text)


def _cli(argv):
    """CLI: stats|prune|search <q> [--path DIR] [--db DB] [--json].

    Legacy: `gama_codeindex.py <root> [query]` i dalje radi (index + search).
    """
    import argparse

    known = {"stats", "prune", "search"}
    if argv and argv[0] not in known and not argv[0].startswith("-"):
        root = argv[0]
        print(json.dumps(index_repo(root), ensure_ascii=False, indent=2))
        if len(argv) > 1:
            print(json.dumps(search(root, argv[1]), ensure_ascii=False, indent=2))
        return 0

    ap = argparse.ArgumentParser(prog="gama_codeindex.py")
    sub = ap.add_subparsers(dest="cmd")

    sp = sub.add_parser("stats", help="statistika indeksa")
    sp.add_argument("--db")
    sp.add_argument("--json", action="store_true")

    pp = sub.add_parser("prune", help="ocisti nestale fajlove / VACUUM")
    pp.add_argument("--db")
    pp.add_argument("--keep", type=int, default=0)
    pp.add_argument("--max-mb", type=float, default=200.0)
    pp.add_argument("--json", action="store_true")

    sr = sub.add_parser("search", help="pretraga indeksa")
    sr.add_argument("query")
    sr.add_argument("--path", default=os.getcwd())
    sr.add_argument("--db")
    sr.add_argument("-k", type=int, default=10)
    sr.add_argument("--include", action="append", default=None)
    sr.add_argument("--exclude", action="append", default=None)
    sr.add_argument("--symbol")
    sr.add_argument("--json", action="store_true")

    args = ap.parse_args(argv)
    if args.cmd == "stats":
        res = stats(db_path=args.db)
        _emit(res, args.json)
        return 0 if res.get("ok") else 1
    if args.cmd == "prune":
        res = prune(db_path=args.db, keep_files=args.keep, max_db_mb=args.max_mb)
        _emit(res, args.json)
        return 0 if res.get("ok") else 1
    if args.cmd == "search":
        res = search(args.path, args.query, k=args.k, db_path=args.db,
                     include=args.include, exclude=args.exclude,
                     symbol=args.symbol)
        _emit(res, args.json)
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    import sys

    sys.exit(_cli(sys.argv[1:]))
