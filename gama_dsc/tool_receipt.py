"""GTL receipts for harness tool calls (hash + optional HMAC chain).

Stores full receipts in sqlite; exposes a compact receipt on each tool result.
Args are never stored raw: only sha256(canonical args). Result is bound by hash.
"""
from __future__ import annotations
import hashlib, json, os, sqlite3, threading, time
from .detector import poa_record, poa_verify
from .sigil import (generate_keypair, load_private, load_public, sign_receipt,
                    verify_signature)

_DB = os.environ.get("GTL_RECEIPT_DB", "/opt/gama-harness/_gtl_receipts.db")
_KEY_ENV = ("GTL_CHAIN_KEY", "GAMA_HARNESS_TOKEN")
_SIGN_KEY = os.environ.get("GTL_SIGN_KEY", "/opt/gama-harness/_gtl_ed25519.pem")
_SIGN_PUB = os.environ.get("GTL_SIGN_PUB", "/opt/gama-harness/_gtl_ed25519.pub")
_KEYS_DIR = os.environ.get("GTL_KEYS_DIR", "/opt/gama-harness/_gtl_keys")
# F6.5: per-call short-lived connections with bounded lock wait. Appends are
# serialized by SQLite BEGIN IMMEDIATE (retry once on busy), not by the Python
# lock, so a busy DB can never block every tool call for 10s.
_DB_TIMEOUT = 0.3
_DB_BUSY_MS = 300


def _is_busy(exc):
    s = str(exc).lower()
    return isinstance(exc, sqlite3.OperationalError) and ("locked" in s or "busy" in s)


def _truthy(v):
    return str(v or "").strip().lower() in ("1", "true", "yes", "on")


def _canon(o):
    return json.dumps(o, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _sha(o):
    if isinstance(o, bytes):
        b = o
    elif isinstance(o, str):
        b = o.encode("utf-8", "replace")
    else:
        b = _canon(o).encode("utf-8", "replace")
    return hashlib.sha256(b).hexdigest()


def _safe(o):
    try:
        return json.loads(json.dumps(o, ensure_ascii=False, default=str))
    except Exception:
        return str(o)[:2000]


def _key():
    for k in _KEY_ENV:
        v = os.environ.get(k)
        if v:
            return hashlib.sha256(("gtl1:" + v).encode()).digest()
    return None


class ReceiptLedger:
    def __init__(self, path: str | None = None, key: bytes | None = None, auto_sign: bool = False):
        self.path = path or _DB
        self.key = key if key is not None else _key()
        self.sign_key = None
        self._pub = None
        self.key_id = None
        self._pubs = {}
        self.require_signature = _truthy(os.environ.get("GTL_REQUIRE_SIGNATURE"))
        if auto_sign:
            self._load_signing_key()
        # _lock only guards short in-memory state swaps (never SQLite I/O or signing).
        self._lock = threading.RLock()
        self._rotate_lock = threading.Lock()
        d = os.path.dirname(os.path.abspath(self.path))
        if d:
            os.makedirs(d, exist_ok=True)
        c = self._connect()
        try:
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("""CREATE TABLE IF NOT EXISTS receipts(
                seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT UNIQUE, hash TEXT, prev TEXT,
                chain TEXT, tool TEXT, ok INTEGER, status TEXT, ts REAL, json TEXT)""")
            # GTL_RECEIPT_INDEX_V1 (21.12.2026): find_for je radio full SCAN 135k+ redova
            # (270MB _gtl_receipts.db) i blokirao /chat poslije zavrsetka zadatka minutima.
            try:
                c.execute("CREATE INDEX IF NOT EXISTS idx_receipts_tool_ts ON receipts(tool, ts DESC)")
                c.execute("CREATE INDEX IF NOT EXISTS idx_receipts_hash ON receipts(hash)")
            except Exception:
                pass
            row = c.execute("SELECT hash,chain,seq FROM receipts ORDER BY seq DESC LIMIT 1").fetchone()
        finally:
            c.close()
        self._prev = row[0] if row else None
        self._prev_chain = (row[1] or "") if row else ""
        self._seq = int(row[2] or 0) if row else 0

    def _connect(self):
        c = sqlite3.connect(self.path, check_same_thread=False, timeout=_DB_TIMEOUT,
                             isolation_level=None)
        try:
            c.execute("PRAGMA busy_timeout=%d" % _DB_BUSY_MS)
        except Exception:
            pass
        return c

    def _load_keyring(self):
        pubs = {}
        try:
            os.makedirs(_KEYS_DIR, exist_ok=True)
            for fn in os.listdir(_KEYS_DIR):
                if not fn.endswith(".pub"):
                    continue
                kid = fn[:-4]
                try:
                    pubs[kid] = load_public(os.path.join(_KEYS_DIR, fn))
                except Exception:
                    pass
        except Exception:
            pass
        if self._pub is not None and self.key_id:
            pubs[self.key_id] = self._pub
        self._pubs = pubs
        return pubs

    def _archive_pub(self, pub, kid):
        try:
            os.makedirs(_KEYS_DIR, exist_ok=True)
            fp = os.path.join(_KEYS_DIR, "%s.pub" % kid)
            if not os.path.exists(fp):
                from cryptography.hazmat.primitives import serialization
                pem = pub.public_bytes(serialization.Encoding.PEM,
                                       serialization.PublicFormat.SubjectPublicKeyInfo)
                with open(fp, "wb") as f:
                    f.write(pem)
        except Exception:
            pass

    def _load_signing_key(self):
        try:
            if not os.path.exists(_SIGN_KEY):
                os.makedirs(os.path.dirname(_SIGN_KEY), exist_ok=True)
                generate_keypair(_SIGN_KEY, _SIGN_PUB)
            self.sign_key = load_private(_SIGN_KEY)
            self._pub = load_public(_SIGN_PUB)
            raw = self._pub.public_bytes_raw()
            self.key_id = hashlib.sha256(raw.hex().encode()).hexdigest()[:16]
            self._archive_pub(self._pub, self.key_id)
            self._load_keyring()
        except Exception:
            self.sign_key = None; self._pub = None; self.key_id = None
            self._pubs = {}

    def rotate(self):
        """Generate a new active signing key; archive the old public key by key_id."""
        with self._rotate_lock:
            old = self.key_id
            try:
                if self._pub is not None and old:
                    self._archive_pub(self._pub, old)
                generate_keypair(_SIGN_KEY, _SIGN_PUB)
                priv = load_private(_SIGN_KEY)
                pub = load_public(_SIGN_PUB)
                raw = pub.public_bytes_raw()
                kid = hashlib.sha256(raw.hex().encode()).hexdigest()[:16]
                self._archive_pub(pub, kid)
                with self._lock:
                    self.sign_key = priv
                    self._pub = pub
                    self.key_id = kid
                self._load_keyring()
                return {"ok": bool(self.sign_key), "old_key_id": old,
                        "key_id": self.key_id, "keys": sorted(self._pubs)}
            except Exception as e:
                return {"ok": False, "old_key_id": old, "err": str(e)[:160]}

    def keys(self):
        return sorted(self._pubs)

    def public_pem(self):
        try:
            if self._pub is None and self.sign_key is not None:
                self._pub = self.sign_key.public_key()
            if self._pub is None:
                return ""
            from cryptography.hazmat.primitives import serialization
            return self._pub.public_bytes(serialization.Encoding.PEM,
                                          serialization.PublicFormat.SubjectPublicKeyInfo).decode()
        except Exception:
            return ""

    def record(self, tool, args, result, *, ok=True, status="ok", elapsed_ms=None, extra=None):
        """Append a receipt, preserving the global chain order.

        Ordering/integrity: a short-lived connection opens BEGIN IMMEDIATE, reads
        the last row from SQLite, signs, inserts and commits. SQLite's write lock
        serializes threads/processes; busy waits are bounded (~0.3s) and retried
        once. The Python lock is only taken to snapshot key material and to update
        cached prev/seq after commit, never across DB I/O or signing.
        """
        ah = _sha({"tool": tool, "args": _safe(args)})
        rr = _safe(result)
        with self._lock:
            sign_key, key_id = self.sign_key, self.key_id
            require_signature = self.require_signature
        last_err = None
        for attempt in range(2):
            c = None
            try:
                c = self._connect()
                c.execute("BEGIN IMMEDIATE")
                # SYNC_SEQ_V1: vise procesa moze pisati u istu bazu -> osvjezi prev/seq iz DB
                _last = c.execute("SELECT json FROM receipts ORDER BY seq DESC LIMIT 1").fetchone()
                prev, prev_chain, seq0 = self._prev, self._prev_chain, self._seq
                if _last:
                    try:
                        _lj = json.loads(_last[0])
                        prev = _lj.get("hash") or prev
                        prev_chain = _lj.get("chain") or ""
                        seq0 = int(_lj.get("seq") or seq0)
                    except Exception:
                        pass
                seq = seq0 + 1
                rec = poa_record("tool_call", inputs={"tool": tool, "args_sha256": ah},
                                 tools=[str(tool)], result=rr, prev=prev,
                                 prev_chain=prev_chain, seq=seq,
                                 key=self.key,
                                 extra={"ok": bool(ok), "status": status,
                                        "elapsed_ms": round(elapsed_ms, 3) if elapsed_ms is not None else None,
                                        **(extra or {})})
                if sign_key is not None:
                    rec = sign_receipt(rec, sign_key, key_id)
                elif require_signature:
                    try:
                        c.execute("ROLLBACK")
                    except Exception:
                        pass
                    return {"error": "E_SIGNING_UNAVAILABLE", "id": None, "ts": time.time()}
                c.execute("INSERT INTO receipts(id,hash,prev,chain,tool,ok,status,ts,json) "
                          "VALUES(?,?,?,?,?,?,?,?,?)",
                          (rec["id"], rec["hash"], rec["prev"], rec["chain"], str(tool),
                           1 if ok else 0, status, rec["ts"],
                           json.dumps(rec, ensure_ascii=False)))
                c.execute("COMMIT")
                with self._lock:
                    self._prev, self._prev_chain, self._seq = rec["hash"], rec["chain"] or "", seq
                return rec
            except Exception as e:
                last_err = e
                if c is not None:
                    try:
                        c.execute("ROLLBACK")
                    except Exception:
                        pass
                if attempt == 0 and _is_busy(e):
                    continue
                break
            finally:
                if c is not None:
                    try:
                        c.close()
                    except Exception:
                        pass
        return {"id": None, "hash": None, "chain": None, "ts": time.time(),
                "error": "receipt_failed:%s" % str(last_err)[:120]}

    def compact(self, rec: dict) -> dict:
        if not isinstance(rec, dict):
            return {}
        return {"id": rec.get("id"), "hash": rec.get("hash"), "chain": rec.get("chain"),
                "seq": rec.get("seq"), "ts": rec.get("ts"),
                "status": (rec.get("payload", {}).get("extra", {}) or {}).get("status"),
                "trust": (rec.get("payload", {}).get("extra", {}) or {}).get("level") or "VERSIONED",
                "signed": bool(rec.get("signature")),
                "key_id": (rec.get("signature") or {}).get("key_id")}

    def find_for(self, tool, args, since: float = 0.0):
        """Find a receipt matching tool+args (hash) created at/after `since`."""
        try:
            ah = _sha({"tool": tool, "args": _safe(args)})
            c = self._connect()
            try:
                rows = c.execute("SELECT json FROM receipts WHERE tool=? AND ts>=? ORDER BY seq DESC",
                                 (str(tool), float(since))).fetchall()
            finally:
                c.close()
            for (rj,) in rows:
                rec = json.loads(rj)
                if (rec.get("payload", {}).get("inputs", {}) or {}).get("args_sha256") == ah:
                    return rec
        except Exception:
            pass
        return None

    def get(self, receipt_id: str):
        try:
            c = self._connect()
            try:
                row = c.execute("SELECT json FROM receipts WHERE id=? OR hash=? LIMIT 1",
                                (receipt_id, receipt_id)).fetchone()
            finally:
                c.close()
            return json.loads(row[0]) if row else None
        except Exception:
            return None

    def verify(self, rec_or_id, result=None, public_key=None):
        rec = rec_or_id if isinstance(rec_or_id, dict) else self.get(str(rec_or_id))
        if not rec:
            return {"ok": False, "err": "not_found"}
        ok = poa_verify(rec, key=self.key, prev_chain=rec.get("prev_chain"))
        res_ok = None
        if result is not None:
            res_ok = _sha(_safe(result)) == rec.get("payload", {}).get("result_hash")
        sig_ok = None
        _sig = rec.get("signature") or {}
        if _sig:
            _kid = _sig.get("key_id")
            pub = public_key or self._pubs.get(_kid) or self._pub
            sig_ok = bool(verify_signature(rec, pub)) if pub is not None else False
        if self.require_signature and not _sig:
            sig_ok = False
        return {"ok": bool(ok and (res_ok is not False) and (sig_ok is not False)),
                "hash_ok": bool(ok), "result_ok": res_ok, "signature_ok": sig_ok,
                "signed": bool(rec.get("signature")),
                "key_id": (rec.get("signature") or {}).get("key_id"),
                "chain": rec.get("chain"), "id": rec.get("id"), "seq": rec.get("seq")}

    def stats(self):
        n = 0
        try:
            c = self._connect()
            try:
                n = c.execute("SELECT COUNT(*) FROM receipts").fetchone()[0]
                _last = c.execute("SELECT json FROM receipts ORDER BY seq DESC LIMIT 1").fetchone()
            finally:
                c.close()
            if _last:
                try:
                    seq = int(json.loads(_last[0]).get("seq") or 0)
                    if seq:
                        with self._lock:
                            self._seq = seq
                except Exception:
                    pass
        except Exception:
            pass
        return {"receipts": int(n), "seq": self._seq, "chained": self.key is not None,
                "db": self.path, "signed": self.sign_key is not None,
                "key_id": self.key_id, "keys": sorted(self._pubs),
                "require_signature": self.require_signature}


def args_hash(tool, args):
    return _sha({"tool": tool, "args": _safe(args)})


LEDGER = ReceiptLedger(auto_sign=True)
