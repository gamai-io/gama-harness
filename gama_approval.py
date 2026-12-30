"""Durable approval queue for GAMA policy ``ask`` decisions.

Requests are stored in SQLite, signed with HMAC-SHA256 (plus an unkeyed
SHA-256 digest), and decided exactly once. The queue never changes the live
harness; a policy gate opts in by calling ``create_request`` and then
``is_approved_for`` (non-consuming peek) plus ``consume_request`` /
``consume_approved`` (atomic one-shot claim).

Env:
  GAMA_APPROVAL_DB       SQLite path (default ~/.gamacode/_approvals.db)
  GAMA_APPROVAL_SECRET   HMAC key material; when unset a 32-byte key file
                         ``<db>.key`` (mode 0600) is created next to the DB.
  GAMA_APPROVAL_TTL_S    default TTL seconds when ``ttl`` is None (default 900)
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import pathlib
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid

DB_PATH = os.path.expanduser(os.environ.get("GAMA_APPROVAL_DB", "~/.gamacode/_approvals.db"))
DEFAULT_TTL_S = float(os.environ.get("GAMA_APPROVAL_TTL_S", "900") or 900)

PENDING = "pending"
CONSUMED = "consumed"
APPROVED = "approved"
DENIED = "denied"
EXPIRED = "expired"
_DECIDED = {APPROVED, DENIED}
_KNOWN = {PENDING, APPROVED, DENIED, EXPIRED, CONSUMED}


class ApprovalError(Exception):
    pass


class ApprovalNotFound(ApprovalError):
    pass


class ApprovalConflict(ApprovalError):
    pass


class ApprovalIntegrityError(ApprovalError):
    pass


def _canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), default=str)


def _args_text(args) -> str:
    if args is None:
        args = {}
    try:
        return _canon(args)
    except (TypeError, ValueError):
        return _canon(str(args))


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _key_path() -> str:
    return str(DB_PATH) + ".key"


def _key() -> bytes:
    secret = os.environ.get("GAMA_APPROVAL_SECRET")
    if secret:
        return hashlib.sha256(secret.encode("utf-8")).digest()
    path = pathlib.Path(_key_path())
    if path.exists():
        try:
            raw = path.read_text(encoding="utf-8").strip()
            if len(raw) != 64:
                raise ValueError("bad key length")
            return bytes.fromhex(raw)
        except (OSError, ValueError) as exc:
            raise ApprovalIntegrityError("approval key unreadable") from exc
    path.parent.mkdir(parents=True, exist_ok=True)
    key = os.urandom(32)
    try:
        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="ascii") as fh:
            fh.write(key.hex())
        return key
    except FileExistsError:
        pass
    except OSError as exc:
        raise ApprovalIntegrityError("approval key unwritable") from exc
    try:
        return bytes.fromhex(path.read_text(encoding="utf-8").strip())
    except (OSError, ValueError) as exc:
        raise ApprovalIntegrityError("approval key unreadable") from exc


def _sign(request_json: str) -> tuple[str, str]:
    return _sha256(request_json), hmac.new(_key(), request_json.encode("utf-8"),
                                           hashlib.sha256).hexdigest()


def _verify(request_json: str, digest: str, signature: str) -> bool:
    try:
        want_digest, want_sig = _sign(request_json)
    except (ApprovalError, OSError, TypeError, ValueError):
        return False
    return (hmac.compare_digest(str(digest or ""), want_digest)
            and hmac.compare_digest(str(signature or ""), want_sig))


def _migrate(con: sqlite3.Connection) -> None:
    """Additive schema migrations; safe to run on every open."""
    cols = {r[1] for r in con.execute("PRAGMA table_info(approvals)").fetchall()}
    if "requested_by" not in cols:
        try:
            con.execute("ALTER TABLE approvals ADD COLUMN requested_by TEXT")
        except sqlite3.OperationalError as exc:
            if "duplicate column" not in str(exc).lower():
                raise


def _init_schema(con: sqlite3.Connection) -> None:
    """Create the schema, tolerating concurrent first-open database locks.

    The statements are idempotent (``IF NOT EXISTS``); the retry only covers a
    second process racing the initial WAL/schema setup.
    """
    script = """
        CREATE TABLE IF NOT EXISTS approvals (
            id TEXT PRIMARY KEY,
            tool TEXT NOT NULL,
            args TEXT NOT NULL,
            reason TEXT,
            run_id TEXT,
            step_id TEXT,
            status TEXT NOT NULL DEFAULT 'pending',
            ttl REAL,
            created_at REAL NOT NULL,
            expires_at REAL,
            decided_at REAL,
            decided_by TEXT,
            decision_note TEXT,
            request_json TEXT NOT NULL,
            request_sha256 TEXT NOT NULL,
            request_hmac TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS approvals_status ON approvals(status, created_at);
        CREATE INDEX IF NOT EXISTS approvals_run ON approvals(run_id, step_id);
    """
    for attempt in range(4):
        try:
            con.executescript(script)
            _migrate(con)
            return
        except sqlite3.OperationalError as exc:
            if "locked" not in str(exc).lower() or attempt == 3:
                raise
            time.sleep(0.05 * (attempt + 1))


def _conn() -> sqlite3.Connection:
    path = pathlib.Path(DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path), timeout=30)
    try:
        os.chmod(str(path), 0o600)
    except OSError:
        pass
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout=30000")
    for _w in range(6):
        try:
            con.execute("PRAGMA journal_mode=WAL")
            break
        except sqlite3.OperationalError as _we:
            if "locked" not in str(_we).lower() or _w == 5:
                raise
            time.sleep(0.05 * (_w + 1))
    con.execute("PRAGMA synchronous=NORMAL")
    _init_schema(con)
    return con


def _normalize_ttl(ttl):
    if ttl is None:
        ttl = DEFAULT_TTL_S
    try:
        ttl = float(ttl)
    except (TypeError, ValueError) as exc:
        raise ApprovalError("ttl must be a number") from exc
    return ttl if ttl > 0 else None


def _expire_one(con: sqlite3.Connection, rid: str, now: float) -> None:
    con.execute(
        "UPDATE approvals SET status=?, decided_at=?, decision_note=?"
        " WHERE id=? AND status=? AND expires_at IS NOT NULL AND expires_at <= ?",
        (EXPIRED, now, "ttl expired", rid, PENDING, now),
    )


def _row(con: sqlite3.Connection, rid: str) -> sqlite3.Row | None:
    return con.execute("SELECT * FROM approvals WHERE id=?", (rid,)).fetchone()


_MONEY_KEYS = ("total", "total_bam", "iznos", "amount", "cijena", "unit_price",
               "price", "rabat", "discount", "vrijednost")
_QTY_KEYS = ("kolicina", "količina", "qty", "quantity", "kom", "pieces")
_OPERATORS_ENV = ("GAMA_APPROVAL_OPERATORS_FILE",
                  "GAMA_APPROVAL_WEB_OPERATORS_FILE")


def _num(value):
    try:
        return float(str(value).replace(",", ".").replace(" ", ""))
    except (TypeError, ValueError):
        return None


def _fmt_amount(value: float, currency: str) -> str:
    text = f"{value:,.2f}"
    text = text.replace(",", "\x00").replace(".", ",").replace("\x00", ".")
    return f"{text} {currency}"


def commitment_view(args) -> dict:
    """Human-readable business commitment derived from tool arguments.

    Deterministic; never calls a model. Safe to show to an approver (no raw
    JSON blob, no unrelated fields).
    """
    a = args if isinstance(args, dict) else {}
    money: dict[str, float] = {}
    qty: dict[str, float] = {}
    for key, value in a.items():
        num = _num(value)
        if num is None:
            continue
        low = str(key).lower()
        if any(m in low for m in _MONEY_KEYS):
            money[str(key)] = num
        elif any(q in low for q in _QTY_KEYS):
            qty[str(key)] = num
    total = None
    for key in ("total", "total_bam", "iznos", "amount"):
        if key in money:
            total = money[key]
            break
    if total is None and money:
        total = max(money.values())
    currency = str(a.get("currency") or a.get("valuta") or "BAM")
    counterparty = a.get("kupac") or a.get("customer") or a.get("partner")
    deadline = a.get("rok") or a.get("deadline") or a.get("isporuka")
    parts = []
    if counterparty:
        parts.append(str(counterparty))
    if qty:
        parts.append(" / ".join(f"{v:g}" for v in qty.values()) + " kom")
    if total is not None:
        parts.append(_fmt_amount(total, currency))
    if deadline:
        parts.append("rok " + str(deadline))
    return {
        "counterparty": counterparty,
        "total": total,
        "currency": currency,
        "deadline": deadline,
        "money_keys": sorted(money),
        "qty_keys": sorted(qty),
        "summary": " · ".join(parts) if parts else "",
    }


def _operators_path() -> str:
    for name in _OPERATORS_ENV:
        path = os.environ.get(name, "").strip()
        if path:
            return path
    return ""


def _operators() -> dict | None:
    path = _operators_path()
    if not path:
        return None
    try:
        data = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ApprovalIntegrityError("operators file unreadable") from exc
    if not isinstance(data, dict):
        raise ApprovalIntegrityError("operators file invalid")
    return data


def operator_name_for_token(token: str | None) -> str | None:
    """Return the operator name bound to ``token`` (constant-time compare)."""
    if not token:
        return None
    try:
        operators = _operators()
    except ApprovalError:
        return None
    if operators is None:
        return None
    matched = None
    for stored, entry in operators.items():
        if hmac.compare_digest(str(stored), str(token)):
            matched = entry
    if not isinstance(matched, dict):
        return None
    name = str(matched.get("name") or "").strip()
    return name or None


def operator_role_for_token(token: str | None) -> str | None:
    if not token:
        return None
    try:
        operators = _operators()
    except ApprovalError:
        return None
    if operators is None:
        return None
    matched = None
    for stored, entry in operators.items():
        if hmac.compare_digest(str(stored), str(token)):
            matched = entry
    if not isinstance(matched, dict):
        return None
    role = str(matched.get("role") or "").strip().lower()
    if role in ("owner", "superadmin"):
        role = "admin"
    return role or None


def _authenticate_operator(by: str, token: str | None) -> bool:
    name = operator_name_for_token(token)
    role = operator_role_for_token(token)
    return (bool(name) and hmac.compare_digest(name, str(by))
            and role in ("approver", "admin"))


SIGN_NAMESPACE = "gama-approval"


def _signers_path() -> str:
    return os.environ.get("GAMA_APPROVAL_SIGNERS_FILE", "").strip()


def approval_payload(rid: str, tool: str, args_text, requested_by,
                     status_value: str, note: str | None = "") -> str:
    """Canonical bytes a human signs off-host with their private key."""
    return _canon({
        "v": 1,
        "id": str(rid),
        "tool": str(tool or ""),
        "args_sha256": _sha256(str(args_text or "{}")),
        "requested_by": (str(requested_by) if requested_by else None),
        "decision": "approved" if status_value == APPROVED else "denied",
        "note": str(note or ""),
    })


def sign_approval(payload: str, key_path: str) -> str:
    """Sign a payload locally with an OpenSSH private key (host-held)."""
    path = str(key_path or "").strip()
    if not path or not os.path.exists(path):
        raise ApprovalError("signing key not found")
    with tempfile.TemporaryDirectory() as td:
        data = os.path.join(td, "payload")
        with open(data, "w", encoding="utf-8") as fh:
            fh.write(payload + "\n")
        try:
            proc = subprocess.run(
                ["ssh-keygen", "-Y", "sign", "-f", path, "-n", SIGN_NAMESPACE, data],
                capture_output=True, text=True, timeout=15)
        except (OSError, subprocess.SubprocessError) as exc:
            raise ApprovalError("signing failed: %s" % str(exc)[:160]) from exc
        if proc.returncode != 0:
            raise ApprovalError("signing failed: %s" % (proc.stderr or "")[:160])
        with open(data + ".sig", encoding="utf-8") as fh:
            return fh.read()


def verify_approval_signature(payload: str, name: str, signature: str) -> bool:
    """Verify an OpenSSH signature against the allowed-signers file."""
    signers = _signers_path()
    if not signers:
        raise ApprovalIntegrityError("GAMA_APPROVAL_SIGNERS_FILE is not set")
    if not signature:
        return False
    with tempfile.TemporaryDirectory() as td:
        sig = os.path.join(td, "payload.sig")
        with open(sig, "w", encoding="utf-8") as fh:
            fh.write(signature)
        try:
            proc = subprocess.run(
                ["ssh-keygen", "-Y", "verify", "-f", signers, "-I", str(name),
                 "-n", SIGN_NAMESPACE, "-s", sig],
                input=payload + "\n", capture_output=True, text=True, timeout=15)
        except (OSError, subprocess.SubprocessError):
            return False
    return proc.returncode == 0


def _present(row: sqlite3.Row) -> dict:
    request_json = row["request_json"] or ""
    integrity_ok = _verify(request_json, row["request_sha256"],
                           row["request_hmac"])
    args = {}
    request = {}
    try:
        request = json.loads(request_json)
        raw_args = request.get("args")
        args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
        if args is None:
            args = {}
    except (TypeError, ValueError):
        try:
            args = json.loads(row["args"])
        except (TypeError, ValueError):
            args = row["args"]
    return {
        "id": row["id"],
        "tool": row["tool"],
        "args": args,
        "commitment": commitment_view(args),
        "reason": row["reason"],
        "run_id": row["run_id"],
        "step_id": row["step_id"],
        "status": row["status"],
        "ttl": row["ttl"],
        "created_at": row["created_at"],
        "expires_at": row["expires_at"],
        "decided_at": row["decided_at"],
        "decided_by": row["decided_by"],
        "requested_by": (row["requested_by"]
                         if "requested_by" in row.keys() else None),
        "decision_note": row["decision_note"],
        "request_sha256": row["request_sha256"],
        "request_hmac": row["request_hmac"],
        "integrity_ok": integrity_ok,
    }


def _telegram_notify(rid: str, tool: str, reason: str, summary: str = "") -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token:
        try:
            _tenv = os.environ.get("GAMA_TELEGRAM_ENV") or os.path.expanduser("~/.config/gamacode/telegram.env")
            for line in open(_tenv, encoding="utf-8"):
                if line.strip().startswith("TELEGRAM_BOT_TOKEN="):
                    token = line.split("=", 1)[1].strip().strip('"').strip("'")
                    break
        except OSError:
            return
    if not token:
        return
    text = ("GAMA approval required\nid: %s\ntool: %s\n"
            "commitment: %s\nreason: %s\n\n"
            "Odobri kroz web UI the local approval UI (operator token) ili:\n"
            "python3 gama_approval.py approve %s --by <operator> --token <token>"
            % (rid, tool, summary or "-", reason or "-", rid))
    data = json.dumps({"chat_id": chat, "text": text[:3500]}).encode()
    req = urllib.request.Request(
        "https://api.telegram.org/bot%s/sendMessage" % token,
        data=data, headers={"Content-Type": "application/json"}, method="POST")
    try:
        urllib.request.urlopen(req, timeout=5).read(4096)
    except Exception:
        pass


def create_request(tool: str, args=None, reason: str = "", run_id: str | None = None,
                   step_id: str | None = None, ttl=None,
                   request_id: str | None = None,
                   requested_by: str | None = None) -> str:
    name = str(tool or "").strip()
    if not name:
        raise ApprovalError("tool is required")
    ttl_s = _normalize_ttl(ttl)
    rid = request_id or ("apr-" + uuid.uuid4().hex[:20])
    created = time.time()
    expires = (created + ttl_s) if ttl_s is not None else None
    args_text = _args_text(args)
    requester = str(requested_by or "").strip() or None
    request_json = _canon({
        "id": rid,
        "tool": name,
        "args": args_text,
        "reason": str(reason or ""),
        "run_id": run_id,
        "step_id": step_id,
        "ttl": ttl_s,
        "created_at": created,
        "expires_at": expires,
        "requested_by": requester,
    })
    digest, signature = _sign(request_json)
    with _conn() as con:
        con.execute(
            "INSERT INTO approvals(id, tool, args, reason, run_id, step_id, status,"
            " ttl, created_at, expires_at, request_json, request_sha256, request_hmac,"
            " requested_by)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (rid, name, args_text, str(reason or ""), run_id, step_id, PENDING,
             ttl_s, created, expires, request_json, digest, signature, requester),
        )
    summary = commitment_view(args).get("summary") or ""
    if os.environ.get("GAMA_APPROVAL_NOTIFY", "1") != "0":
        try:
            from gama_inbox import queue as _queue
            _queue("APPROVAL %s tool=%s commitment=%s reason=%s"
                   % (rid, name, summary[:160], str(reason or "")[:200]), "approval")
        except Exception:
            pass
    if os.environ.get("GAMA_APPROVAL_TELEGRAM", "0").strip().lower() in (
            "1", "true", "yes", "on"):
        _telegram_notify(rid, name, str(reason or ""), summary)
    return rid


def get(rid: str) -> dict | None:
    with _conn() as con:
        _expire_one(con, str(rid), time.time())
        row = _row(con, str(rid))
        return _present(row) if row else None


def status(rid: str) -> str | None:
    with _conn() as con:
        _expire_one(con, str(rid), time.time())
        row = _row(con, str(rid))
        return row["status"] if row else None


def pending_count() -> int:
    return len(list_pending())


def list_pending() -> list[dict]:
    now = time.time()
    with _conn() as con:
        con.execute(
            "UPDATE approvals SET status=?, decided_at=?, decision_note=?"
            " WHERE status=? AND expires_at IS NOT NULL AND expires_at <= ?",
            (EXPIRED, now, "ttl expired", PENDING, now),
        )
        rows = con.execute(
            "SELECT * FROM approvals WHERE status=? ORDER BY created_at ASC",
            (PENDING,),
        ).fetchall()
        return [_present(r) for r in rows]


def _decide(rid: str, status_value: str, by: str, note: str | None,
            operator_token: str | None = None,
            already_authenticated: bool = False,
            signature: str | None = None,
            sign_key: str | None = None) -> dict:
    who = str(by or "").strip()
    if not who:
        raise ApprovalError("by is required")
    if status_value not in _DECIDED:
        raise ApprovalError("invalid decision")
    rid = str(rid)
    now = time.time()
    operators = _operators()
    if operators is None and not already_authenticated:
        raise ApprovalConflict(
            "approval decisions require an operators file; legacy self-asserted by is disabled")
    if operators is not None and not already_authenticated:
        if not _authenticate_operator(who, operator_token):
            raise ApprovalConflict(
                "approver authentication failed: operator token missing/invalid or role cannot decide")
    allow = [x.strip() for x in
             os.environ.get("GAMA_APPROVAL_ALLOWLIST", "").split(",") if x.strip()]
    if allow and who not in allow:
        raise ApprovalConflict(
            f"approver {who!r} is not in GAMA_APPROVAL_ALLOWLIST")
    with _conn() as con:
        _expire_one(con, rid, now)
        row = _row(con, rid)
        if row is None:
            raise ApprovalNotFound(f"unknown approval {rid}")
        if row["status"] == EXPIRED:
            raise ApprovalConflict(f"approval {rid} has expired")
        if row["status"] != PENDING:
            raise ApprovalConflict(f"approval {rid} is already {row['status']}")
        requester = row["requested_by"] if "requested_by" in row.keys() else None
        requires_sig = os.environ.get(
            "GAMA_APPROVAL_REQUIRE_SIGNATURE", "0").strip().lower() in (
            "1", "true", "yes", "on")
        if requires_sig and not already_authenticated:
            try:
                req = json.loads(row["request_json"] or "")
            except (TypeError, ValueError) as exc:
                raise ApprovalIntegrityError("request payload unreadable") from exc
            payload = approval_payload(rid, row["tool"], req.get("args"),
                                       req.get("requested_by"), status_value, note)
            sig = signature
            if not sig and sign_key:
                sig = sign_approval(payload, sign_key)
            if not verify_approval_signature(payload, who, sig or ""):
                raise ApprovalConflict(
                    "approval signature missing or invalid for %r" % who)
        if requester and str(requester) == who:
            raise ApprovalConflict(
                f"requester {who!r} cannot decide their own request {rid}")
        cur = con.execute(
            "UPDATE approvals SET status=?, decided_at=?, decided_by=?, decision_note=?"
            " WHERE id=? AND status=? AND (expires_at IS NULL OR expires_at > ?)",
            (status_value, now, who, note, rid, PENDING, now),
        )
        if cur.rowcount == 1:
            return _present(_row(con, rid))
        row = _row(con, rid)
        if row is None:
            raise ApprovalNotFound(f"unknown approval {rid}")
        if row["status"] == EXPIRED:
            raise ApprovalConflict(f"approval {rid} has expired")
        raise ApprovalConflict(f"approval {rid} is already {row['status']}")


def approve(rid: str, by: str, note: str | None = None,
            operator_token: str | None = None,
            already_authenticated: bool = False,
            signature: str | None = None,
            sign_key: str | None = None) -> dict:
    return _decide(rid, APPROVED, by, note, operator_token,
                   already_authenticated, signature, sign_key)


def deny(rid: str, by: str, note: str | None = None,
         operator_token: str | None = None,
         already_authenticated: bool = False,
         signature: str | None = None,
         sign_key: str | None = None) -> dict:
    return _decide(rid, DENIED, by, note, operator_token,
                   already_authenticated, signature, sign_key)


def consume_request(rid: str, tool: str, args=None, run_id: str | None = None) -> bool:
    """Consume one approved request only if id, tool, args and run_id match.

    When ``run_id`` is supplied it must equal the stored run id exactly; a
    request stored with a NULL run id never matches a supplied value. Omitting
    ``run_id`` (``None``) keeps legacy behaviour and may consume a NULL/legacy
    request.
    """
    name = str(tool or "").strip()
    args_text = _args_text(args)
    now = time.time()
    with _conn() as con:
        row = _row(con, str(rid))
        if row is None or row["status"] != APPROVED:
            return False
        if row["expires_at"] is not None and row["expires_at"] <= now:
            return False
        if not _verify(row["request_json"] or "", row["request_sha256"], row["request_hmac"]):
            return False
        try:
            req = json.loads(row["request_json"])
        except (TypeError, ValueError):
            return False
        if str(req.get("tool") or "") != name or str(req.get("args") or "") != args_text:
            return False
        if run_id is not None:
            wanted = str(run_id)
            if req.get("run_id") is None or str(req.get("run_id")) != wanted:
                return False
            if row["run_id"] is None or str(row["run_id"]) != wanted:
                return False
        cur = con.execute(
            "UPDATE approvals SET status=?, decided_at=?, decided_by=?, decision_note=?"
            " WHERE id=? AND status=?",
            (CONSUMED, now, "system", "consumed by tool call", str(rid), APPROVED),
        )
        return cur.rowcount == 1


def consume_approved(tool: str, args=None, run_id: str | None = None) -> str | None:
    """Atomically consume one approved request for (tool, args[, run_id]).

    A supplied ``run_id`` must equal the stored run id exactly; NULL never
    matches a supplied value. Omitting ``run_id`` keeps legacy behaviour.
    """
    name = str(tool or "").strip()
    args_text = _args_text(args)
    wanted_run = None if run_id is None else str(run_id)
    now = time.time()
    with _conn() as con:
        rows = con.execute(
            "SELECT * FROM approvals WHERE tool=? AND args=? AND status=?"
            " AND (expires_at IS NULL OR expires_at > ?)"
            " ORDER BY created_at",
            (name, args_text, APPROVED, now),
        ).fetchall()
        for row in rows:
            if not _verify(row["request_json"] or "", row["request_sha256"],
                           row["request_hmac"]):
                continue
            try:
                req = json.loads(row["request_json"])
            except (TypeError, ValueError):
                continue
            if str(req.get("tool") or "") != name or str(req.get("args") or "") != args_text:
                continue
            if wanted_run is not None:
                if req.get("run_id") is None or str(req.get("run_id")) != wanted_run:
                    continue
                if row["run_id"] is None or str(row["run_id"]) != wanted_run:
                    continue
            cur = con.execute(
                "UPDATE approvals SET status=?, decided_at=?, decided_by=?, decision_note=?"
                " WHERE id=? AND status=?",
                (CONSUMED, now, "system", "consumed by tool call", row["id"], APPROVED),
            )
            if cur.rowcount == 1:
                return row["id"]
        return None


def expire(now: float | None = None) -> int:
    moment = time.time() if now is None else float(now)
    with _conn() as con:
        cur = con.execute(
            "UPDATE approvals SET status=?, decided_at=?, decision_note=?"
            " WHERE status=? AND expires_at IS NOT NULL AND expires_at <= ?",
            (EXPIRED, moment, "ttl expired", PENDING, moment),
        )
        return int(cur.rowcount or 0)


def is_approved_for(rid: str, tool: str, args=None,
                    run_id: str | None = None) -> bool:
    """Safe, non-consuming check that an approval matches this call.

    Binds the request id to the exact tool, canonical args and (when supplied)
    the exact run id. A request stored with a NULL run id never matches a
    supplied ``run_id``. This function never changes state; use
    ``consume_request``/``consume_approved`` for the one-shot claim. A
    non-consuming check can be replayed, so the consumer must still perform the
    atomic consume before executing a side effect.
    """
    name = str(tool or "").strip()
    args_text = _args_text(args)
    wanted_run = None if run_id is None else str(run_id)
    try:
        with _conn() as con:
            _expire_one(con, str(rid), time.time())
            row = _row(con, str(rid))
        if row is None or row["status"] != APPROVED:
            return False
        if not _verify(row["request_json"] or "", row["request_sha256"],
                       row["request_hmac"]):
            return False
        req = json.loads(row["request_json"] or "")
        if str(req.get("tool") or "") != name:
            return False
        if str(req.get("args") or "") != args_text:
            return False
        if wanted_run is not None:
            if req.get("run_id") is None or str(req.get("run_id")) != wanted_run:
                return False
            if row["run_id"] is None or str(row["run_id"]) != wanted_run:
                return False
        return True
    except (ApprovalError, OSError, TypeError, ValueError, sqlite3.Error):
        return False


def is_approved(rid: str) -> bool:
    """Deprecated: status-only check, does not bind tool/args/run_id.

    Kept for compatibility with existing callers. Do not use in live execution
    paths; prefer ``is_approved_for`` for a bound (still non-consuming) check
    and ``consume_request``/``consume_approved`` for an atomic one-shot claim.
    """
    try:
        with _conn() as con:
            _expire_one(con, str(rid), time.time())
            row = _row(con, str(rid))
        if row is None or row["status"] != APPROVED:
            return False
        return _verify(row["request_json"], row["request_sha256"],
                       row["request_hmac"])
    except (ApprovalError, OSError, TypeError, ValueError, sqlite3.Error):
        return False


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="gama_approval.py")
    parser.add_argument("--db", help="override GAMA_APPROVAL_DB")
    parser.add_argument("--json", action="store_true", help="JSON output")
    sub = parser.add_subparsers(dest="cmd")

    sub.add_parser("list", help="list pending requests")
    sub.add_parser("count", help="print pending request count")

    p_show = sub.add_parser("show", help="show one request")
    p_show.add_argument("id")

    p_ok = sub.add_parser("approve", help="approve a pending request")
    p_ok.add_argument("id")
    p_ok.add_argument("--by", default=None, help="authenticated operator name")
    p_ok.add_argument("--token", default=None,
                      help="operator token (or GAMA_APPROVAL_OPERATOR_TOKEN)")
    p_ok.add_argument("--note", default=None)
    p_ok.add_argument("--signature", default=None,
                      help="path to an off-host OpenSSH signature of the payload")
    p_ok.add_argument("--sign-key", dest="sign_key", default=None,
                      help="path to a local OpenSSH private key to sign the payload")

    p_no = sub.add_parser("deny", help="deny a pending request")
    p_no.add_argument("id")
    p_no.add_argument("--by", default=None, help="authenticated operator name")
    p_no.add_argument("--token", default=None,
                      help="operator token (or GAMA_APPROVAL_OPERATOR_TOKEN)")
    p_no.add_argument("--note", default=None)
    p_no.add_argument("--signature", default=None,
                      help="path to an off-host OpenSSH signature of the payload")
    p_no.add_argument("--sign-key", dest="sign_key", default=None,
                      help="path to a local OpenSSH private key to sign the payload")

    p_payload = sub.add_parser(
        "payload", help="print canonical payload to sign off-host")
    p_payload.add_argument("id")
    p_payload.add_argument("--deny", action="store_true")
    p_payload.add_argument("--note", default=None)

    sub.add_parser("expire", help="expire pending requests past their TTL")

    args = parser.parse_args(argv)
    if args.db:
        global DB_PATH
        DB_PATH = args.db
    if not args.cmd:
        parser.print_usage(sys.stderr)
        return 2

    try:
        if args.cmd == "list":
            rows = list_pending()
            if args.json:
                print(json.dumps(rows, ensure_ascii=False, indent=2))
            else:
                for r in rows:
                    summary = (r.get("commitment") or {}).get("summary") or "-"
                    print(f"{r['id']}\t{r['tool']}\t{summary}\t{r['reason'] or '-'}"
                          f"\t{r['created_at']}")
            return 0
        if args.cmd == "count":
            n = pending_count()
            print(json.dumps({"pending": n}) if args.json else n)
            return 0
        if args.cmd == "show":
            row = get(args.id)
            if row is None:
                print(f"unknown approval {args.id}", file=sys.stderr)
                return 1
            print(json.dumps(row, ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "payload":
            row = get(args.id)
            if row is None:
                print(f"unknown approval {args.id}", file=sys.stderr)
                return 1
            print(approval_payload(
                args.id, row["tool"], _args_text(row["args"]),
                row["requested_by"],
                DENIED if args.deny else APPROVED, args.note))
            return 0
        if args.cmd in ("approve", "deny"):
            fn = approve if args.cmd == "approve" else deny
            token = args.token or os.environ.get("GAMA_APPROVAL_OPERATOR_TOKEN")
            by = (args.by or "").strip()
            if not by and token:
                by = operator_name_for_token(token) or ""
            if not by:
                print("approval requires --by <operator> and --token "
                      "(or GAMA_APPROVAL_OPERATOR_TOKEN)", file=sys.stderr)
                return 2
            sig = None
            if args.signature:
                try:
                    sig = pathlib.Path(args.signature).read_text(encoding="utf-8")
                except OSError as exc:
                    print("cannot read signature: %s" % exc, file=sys.stderr)
                    return 2
            row = fn(args.id, by, args.note, operator_token=token,
                     signature=sig, sign_key=args.sign_key)
            print(json.dumps(row, ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "expire":
            count = expire()
            print(json.dumps({"expired": count}) if args.json else count)
            return 0
    except ApprovalNotFound as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except ApprovalConflict as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except ApprovalError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    parser.print_usage(sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
