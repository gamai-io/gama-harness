"""Small authenticated web UI for the GAMA approval queue.

Stdlib only. Wraps ``gama_approval`` (no live harness change, no service
install). Binds loopback by default and refuses to start without a bearer
token.

Env:
  GAMA_APPROVAL_WEB_TOKEN              shared secret (never printed); precedence
  GAMA_APPROVAL_WEB_TOKEN_FILE         path to a file holding the secret
  GAMA_APPROVAL_WEB_OPERATORS_FILE     JSON object token -> {name, role}; when
                                       set it replaces the shared token and
                                       binds each decision to an operator name
  GAMA_APPROVAL_WEB_PORT               default 8797
  GAMA_APPROVAL_WEB_HOST               default 127.0.0.1
  GAMA_APPROVAL_WEB_MAX_FAILS          failed auth per IP before 429 (default 10)
  GAMA_APPROVAL_WEB_FAIL_WINDOW_S      failure window seconds (default 60)
  GAMA_APPROVAL_WEB_MAX_TRACKED_IPS    bounded IP table size (default 1024)
  GAMA_APPROVAL_DB                     passed through to gama_approval

At least one of operators-file/token/token-file is required; startup refuses
otherwise. The operators file must be a regular non-symlink file readable only
by its owner (mode 0600 or stricter).

Routes:
  GET  /                     HTML list of pending approvals (no raw args)
                             optional ?limit=&offset= (default 100, max 500)
  GET  /api/pending          JSON list of pending approvals (no raw args)
                             optional ?limit=&offset= (default 100, max 500)
  POST /approve/<id>         form/JSON fields: by, note, csrf
  POST /deny/<id>            form/JSON fields: by, note, csrf
  POST /expire               expire overdue pending approvals

With an operators file the authenticated operator name is used for ``decided_by``;
a posted ``by`` that differs is rejected with 403 ``by_mismatch``. Decisions
(approve/deny/expire) require an operator with role ``approver`` or ``admin``.
Without an operators file, legacy shared-token mode is read-only (decisions are
rejected with 403); self-asserted ``by`` is not accepted as authorization.

Failed authentication is rate limited per client IP. A valid token is always
accepted and clears the caller's failure record, so rate limiting cannot lock
out the legitimate operator.
"""
from __future__ import annotations

import argparse
import hmac
import html
import ipaddress
import json
import logging
import os
import re
import stat
import sys
import threading
import time
import traceback
import urllib.parse
from http import cookies as http_cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import gama_approval as approvals

DEFAULT_PORT = 8797
DEFAULT_HOST = "127.0.0.1"
UNSAFE_REMOTE_ENV = "GAMA_APPROVAL_WEB_UNSAFE_REMOTE"
MAX_BODY = 64 * 1024
COOKIE_NAME = "gama_approval_token"
CSRF_HEADER = "X-CSRF-Token"
TOKEN_FILE_ENV = "GAMA_APPROVAL_WEB_TOKEN_FILE"
OPERATORS_FILE_ENV = "GAMA_APPROVAL_WEB_OPERATORS_FILE"

DEFAULT_LIST_LIMIT = 100
MAX_LIST_LIMIT = 500
MAX_BY_LEN = 128
MAX_NOTE_LEN = 1000
MAX_OPERATOR_NAME_LEN = 128
MAX_OPERATOR_ROLE_LEN = 64
DEFAULT_MAX_FAILED_AUTHS = 10
DEFAULT_FAIL_WINDOW_S = 60.0
DEFAULT_MAX_TRACKED_IPS = 1024

_TOKEN_IN_TEXT = re.compile(r"(?i)(token=)[^&\s]+")
_LOG = logging.getLogger("gama_approval_web")
_LEGACY_BY_LOCK = threading.Lock()
_legacy_by_warned = False


def _reset_legacy_by_warning() -> None:
    """Test helper: allow the legacy-mode deprecation warning to fire again."""
    global _legacy_by_warned
    with _LEGACY_BY_LOCK:
        _legacy_by_warned = False


def warn_legacy_self_asserted_by() -> None:
    """Log (once per process) that legacy self-asserted ``by`` is deprecated."""
    global _legacy_by_warned
    with _LEGACY_BY_LOCK:
        if _legacy_by_warned:
            return
        _legacy_by_warned = True
    _LOG.warning(
        "legacy single-token mode: self-asserted 'by' is deprecated and not "
        "verified; set %s to bind decisions to operator identities",
        OPERATORS_FILE_ENV)

_PAGE = """<!doctype html>
<html lang="bs"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>GAMA approvals</title>
<style>
 body{{font-family:system-ui,Segoe UI,Roboto,sans-serif;background:#0d1117;color:#c9d1d9;
       margin:0;padding:24px}}
 .wrap{{max-width:960px;margin:0 auto}}
 h1{{color:#58a6ff;font-size:20px;margin:0 0 4px}}
 .sub{{color:#8b949e;font-size:13px;margin-bottom:16px}}
 table{{width:100%;border-collapse:collapse;font-size:13px;
        background:#161b22;border:1px solid #30363d;border-radius:8px}}
 th,td{{padding:8px 10px;text-align:left;border-bottom:1px solid #21262d;
        vertical-align:top}}
 th{{color:#8b949e;font-weight:600;font-size:12px}}
 .mono{{font-family:ui-monospace,monospace;font-size:12px;color:#8b949e}}
 button{{background:#238636;border:0;color:#fff;padding:6px 12px;border-radius:6px;
         font-size:12px;cursor:pointer}}
 button.deny{{background:#da3633}}
 input{{background:#0d1117;border:1px solid #30363d;color:#c9d1d9;border-radius:5px;
        padding:5px;font-size:12px;width:100%;box-sizing:border-box}}
 form{{margin:0}}
 .acts{{display:flex;flex-direction:column;gap:6px;min-width:200px}}
 .empty{{color:#8b949e;padding:16px;background:#161b22;border:1px solid #30363d;
         border-radius:8px}}
</style></head><body><div class="wrap">
<h1>GAMA approval queue</h1>
<div class="sub">{count} pending &middot; raw tool arguments are never shown here
 &middot; {who}</div>
{body}
</div></body></html>"""


class _Operator:
    __slots__ = ("name", "role")

    def __init__(self, name: str, role: str):
        self.name = name
        self.role = role


class _OperatorTable:
    """Token -> operator map with constant-time lookup over every entry."""

    def __init__(self, mapping: dict[str, _Operator]):
        self._by_token = dict(mapping)

    def authenticate(self, token: str | None) -> _Operator | None:
        if not token:
            return None
        candidate = str(token)
        matched = None
        # Compare against *every* token so lookup time does not reveal which
        # entry (if any) matched.
        for stored, operator in self._by_token.items():
            if constant_time_equals(candidate, stored):
                matched = operator
        return matched

    def tokens(self) -> tuple[str, ...]:
        return tuple(self._by_token)

    def __len__(self) -> int:
        return len(self._by_token)


def _role_can_decide(role: str | None) -> bool:
    """APPROVAL_ROLE_GATE_V1: only approver/admin roles may decide approvals."""
    r = str(role or "").strip().lower()
    if r in ("owner", "superadmin"):
        r = "admin"
    return r in ("approver", "admin")


class _Config:
    def __init__(self, token: str, db_path: str | None = None,
                 csrf_token: str | None = None,
                 rate_limiter: "_RateLimiter | None" = None,
                 operators: _OperatorTable | None = None):
        self.token = token
        self.db_path = db_path
        self.csrf_token = csrf_token or os.urandom(24).hex()
        self.rate_limiter = rate_limiter or _RateLimiter()
        self.operators = operators

    def secret_tokens(self) -> tuple[str, ...]:
        tokens = [self.token] if self.token else []
        if self.operators is not None:
            tokens.extend(self.operators.tokens())
        return tuple(tokens)


class _RateLimiter:
    """Bounded in-memory failed-auth limiter keyed by client IP.

    Only *failed* authentication attempts are counted. A request carrying the
    valid token is always allowed and clears the caller's failure record, so a
    legitimate client is never locked out by someone else on the same address.
    """

    def __init__(self, max_failures: int = DEFAULT_MAX_FAILED_AUTHS,
                 window_s: float = DEFAULT_FAIL_WINDOW_S,
                 max_ips: int = DEFAULT_MAX_TRACKED_IPS,
                 clock=time.monotonic):
        self.max_failures = max(1, int(max_failures))
        self.window_s = max(1.0, float(window_s))
        self.max_ips = max(1, int(max_ips))
        self._clock = clock
        self._fails: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _prune(self, now: float) -> None:
        for ip in list(self._fails):
            kept = [t for t in self._fails[ip] if now - t < self.window_s]
            if kept:
                self._fails[ip] = kept
            else:
                self._fails.pop(ip, None)

    def check(self, ip: str) -> tuple[bool, int]:
        """Return ``(allowed, retry_after_s)`` without recording a failure."""
        with self._lock:
            now = self._clock()
            self._prune(now)
            stamps = self._fails.get(ip, [])
            if len(stamps) < self.max_failures:
                return True, 0
            waited = now - stamps[0]
            retry = max(1, int(self.window_s - waited + 0.999))
            return False, retry

    def record(self, ip: str) -> None:
        with self._lock:
            now = self._clock()
            self._prune(now)
            stamps = self._fails.get(ip)
            if stamps is None:
                if len(self._fails) >= self.max_ips:
                    oldest = min(self._fails, key=lambda k: self._fails[k][-1])
                    self._fails.pop(oldest, None)
                stamps = []
                self._fails[ip] = stamps
            stamps.append(now)

    def reset(self, ip: str) -> None:
        with self._lock:
            self._fails.pop(ip, None)

    def tracked(self) -> int:
        with self._lock:
            return len(self._fails)


def _sanitize_text(value, limit: int) -> str:
    if value is None:
        return ""
    text = "".join(" " if (ord(ch) < 32 or ord(ch) == 127) else ch
                   for ch in str(value))
    text = " ".join(text.split())
    return text[:limit]


def sanitize_by(value) -> str:
    """Bound and clean the approval ``by`` field (keeps it printable)."""
    return _sanitize_text(value, MAX_BY_LEN)


def constant_time_equals(left, right) -> bool:
    """Compare two strings in constant time (UTF-8 safe for non-ASCII names)."""
    return hmac.compare_digest(str(left).encode("utf-8"),
                               str(right).encode("utf-8"))


def sanitize_note(value) -> str | None:
    if value is None:
        return None
    return _sanitize_text(value, MAX_NOTE_LEN)


def parse_limit(raw) -> int:
    try:
        value = int(str(raw))
    except (TypeError, ValueError):
        return DEFAULT_LIST_LIMIT
    if value < 1:
        return DEFAULT_LIST_LIMIT
    return min(value, MAX_LIST_LIMIT)


def parse_offset(raw) -> int:
    try:
        value = int(str(raw))
    except (TypeError, ValueError):
        return 0
    return max(0, value)


def redact_token(text, token: str = "") -> str:
    """Remove a bearer token from text destined for a log line."""
    text = str(text)
    if token:
        text = text.replace(str(token), "***")
    return _TOKEN_IN_TEXT.sub(r"\1***", text)


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def _is_loopback_host(host: str) -> bool:
    value = str(host or "").strip()
    if value.startswith("[") and value.endswith("]"):
        value = value[1:-1]
    if value.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(value).is_loopback
    except ValueError:
        return False


def _check_bind_host(host: str) -> None:
    """Refuse a non-loopback bind unless the explicit unsafe override is set."""
    if _is_loopback_host(host):
        return
    unsafe = os.environ.get(UNSAFE_REMOTE_ENV, "0").strip().lower() in (
        "1", "true", "yes", "on")
    if unsafe:
        _LOG.warning(
            "gama-approval-web binding to non-loopback host %r because %s=1",
            host, UNSAFE_REMOTE_ENV)
        return
    raise ValueError(
        f"refusing to bind non-loopback host {host!r}; set "
        f"{UNSAFE_REMOTE_ENV}=1 to override")


def _read_secret_file(path: str, label: str) -> str:
    """Read a secret file, refusing symlinks/unsafe modes.

    The file must be a regular file (not a symlink) and must not be readable or
    writable by group/other (mode 0600 or stricter).
    """
    try:
        lst = os.lstat(path)
    except OSError as exc:
        raise ValueError(
            f"cannot read {label} ({path}): {exc.strerror or exc}") from exc
    if stat.S_ISLNK(lst.st_mode):
        raise ValueError(f"{label} must not be a symlink ({path})")
    if not stat.S_ISREG(lst.st_mode):
        raise ValueError(f"{label} must be a regular file ({path})")
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        raise ValueError(
            f"cannot read {label} ({path}): {exc.strerror or exc}") from exc
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError(f"{label} must be a regular file ({path})")
        if st.st_mode & 0o077:
            raise ValueError(
                f"{label} must not be group/world accessible "
                f"(chmod 600 required): {path}")
        with os.fdopen(fd, "r", encoding="utf-8") as fh:
            fd = -1
            return fh.read().strip()
    finally:
        if fd >= 0:
            os.close(fd)


def _read_token_file(path: str) -> str:
    return _read_secret_file(path, TOKEN_FILE_ENV)


def _reject_duplicate_keys(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            # Never include the key: it may be a bearer token.
            raise ValueError("duplicate key")
        seen[key] = value
    return seen


def _clean_operator_field(value, field: str, limit: int) -> str:
    if not isinstance(value, str):
        raise ValueError(f"operator {field} must be a string")
    raw = value.strip()
    if not raw:
        raise ValueError(f"operator {field} must not be empty")
    if len(raw) > limit:
        raise ValueError(f"operator {field} is longer than {limit} characters")
    cleaned = _sanitize_text(raw, limit)
    if cleaned != raw:
        raise ValueError(
            f"operator {field} must be printable single-spaced text")
    return cleaned


def load_operators(path: str) -> _OperatorTable:
    """Load and validate ``token -> {name, role}`` operator identities.

    The file is rejected when it is a symlink, not a regular file, group/world
    accessible, not valid JSON, not a non-empty object, contains duplicate
    tokens/names, or has malformed entries. Tokens are never logged.
    """
    raw = _read_secret_file(path, OPERATORS_FILE_ENV)
    try:
        data = json.loads(raw, object_pairs_hook=_reject_duplicate_keys)
    except ValueError as exc:
        raise ValueError(
            f"{OPERATORS_FILE_ENV} is not valid JSON ({path}): {exc}") from exc
    if not isinstance(data, dict) or not data:
        raise ValueError(
            f"{OPERATORS_FILE_ENV} must be a non-empty JSON object of "
            f"token -> {{name, role}} ({path})")
    mapping: dict[str, _Operator] = {}
    names: set[str] = set()
    for token, entry in data.items():
        if not isinstance(token, str) or not token.strip():
            raise ValueError(
                f"{OPERATORS_FILE_ENV} token keys must be non-empty strings "
                f"({path})")
        if token != token.strip():
            raise ValueError(
                f"{OPERATORS_FILE_ENV} token keys must not have surrounding "
                f"whitespace ({path})")
        if not isinstance(entry, dict):
            raise ValueError(
                f"{OPERATORS_FILE_ENV} entry for a token must be an object "
                f"with name and role ({path})")
        name = _clean_operator_field(
            entry.get("name"), "name", MAX_OPERATOR_NAME_LEN)
        role = _clean_operator_field(
            entry.get("role"), "role", MAX_OPERATOR_ROLE_LEN)
        if name in names:
            raise ValueError(
                f"{OPERATORS_FILE_ENV} contains duplicate operator name "
                f"{name!r} ({path})")
        names.add(name)
        mapping[token] = _Operator(name, role)
    return _OperatorTable(mapping)


def resolve_token(token: str | None = None) -> str:
    """Resolve the bearer token from an explicit value, env, or token file.

    Precedence: explicit arg > GAMA_APPROVAL_WEB_TOKEN >
    GAMA_APPROVAL_WEB_TOKEN_FILE. Returns an empty string when none is set.
    The value is never logged.
    """
    if token is not None:
        return str(token).strip()
    env_token = os.environ.get("GAMA_APPROVAL_WEB_TOKEN", "").strip()
    if env_token:
        return env_token
    token_file = os.environ.get(TOKEN_FILE_ENV, "").strip()
    if token_file:
        return _read_token_file(token_file)
    return ""


def _summary(row: dict) -> dict:
    created = float(row.get("created_at") or 0)
    return {
        "id": row.get("id"),
        "tool": row.get("tool"),
        "reason": row.get("reason") or "",
        "commitment": row.get("commitment") or {},
        "commitment_summary": (row.get("commitment") or {}).get("summary") or "",
        "status": row.get("status"),
        "age_s": max(0, int(time.time() - created)) if created else 0,
        "created_at": row.get("created_at"),
        "expires_at": row.get("expires_at"),
        "run_id": row.get("run_id"),
        "step_id": row.get("step_id"),
        "decided_at": row.get("decided_at"),
        "decided_by": row.get("decided_by"),
        "decision_note": row.get("decision_note"),
    }


def _esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _who_label(operator: _Operator | None, cfg: _Config) -> str:
    if cfg.operators is not None and operator is not None:
        return f"operator {operator.name} ({operator.role})"
    return "legacy shared token (self-asserted by)"


def _render_pending(items: list[dict], cfg: _Config,
                    operator: _Operator | None = None) -> str:
    if not items:
        return '<div class="empty">No pending approvals.</div>'
    bound_by = cfg.operators is not None
    rows = []
    for row in items:
        s = _summary(row)
        rid = urllib.parse.quote(str(s["id"] or ""), safe="")
        csrf = _esc(cfg.csrf_token)
        if bound_by:
            by_input = ""
        else:
            by_input = '<input name="by" placeholder="by" required>'
        rows.append(
            "<tr>"
            f'<td class="mono">{_esc(s["id"])}</td>'
            f"<td>{_esc(s['tool'])}</td>"
            f"<td>{_esc(s['reason'])}"
            + (f'<br><span class="mono">{_esc(s["commitment_summary"])}</span>'
               if s.get("commitment_summary") else "")
            + "</td>"
            f'<td class="mono">{s["age_s"]}s</td>'
            '<td><div class="acts">'
            f'<form method="post" action="/approve/{rid}">'
            f'<input type="hidden" name="csrf" value="{csrf}">'
            f'{by_input}'
            '<input name="note" placeholder="note (optional)">'
            '<button type="submit">Approve</button></form>'
            f'<form method="post" action="/deny/{rid}">'
            f'<input type="hidden" name="csrf" value="{csrf}">'
            f'{by_input}'
            '<input name="note" placeholder="note (optional)">'
            '<button type="submit" class="deny">Deny</button></form>'
            "</div></td></tr>"
        )
    return ("<table><thead><tr><th>id</th><th>tool</th><th>reason</th>"
            "<th>age</th><th>decision</th></tr></thead><tbody>"
            + "".join(rows) + "</tbody></table>")


def make_handler(cfg: _Config):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "gama-approval-web/1"
        timeout = 15

        def log_message(self, fmt, *args):
            if os.environ.get("GAMA_APPROVAL_WEB_LOG", "0") != "1":
                return
            message = redact_token(fmt % args, cfg.token)
            for secret in cfg.secret_tokens():
                message = redact_token(message, secret)
            super().log_message("%s", message)

        # ----- helpers -------------------------------------------------
        def _security_headers(self):
            self.send_header("Cache-Control", "no-store")
            self.send_header("Pragma", "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                "script-src 'self'; object-src 'none'; base-uri 'none'; "
                "form-action 'self'; frame-ancestors 'none'")
            self.send_header(
                "Permissions-Policy",
                "geolocation=(), microphone=(), camera=()")

        def _send(self, code: int, body: bytes, content_type: str,
                  extra: dict | None = None):
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self._security_headers()
            for key, value in (extra or {}).items():
                self.send_header(key, value)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, code: int, obj, extra: dict | None = None):
            data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self._send(code, data, "application/json; charset=utf-8", extra)

        def _unauthorized(self, message: str = "authentication required"):
            self._json(401, {"ok": False, "error": message},
                       {"WWW-Authenticate": 'Bearer realm="gama-approval"'})

        def _method_not_allowed(self, allow: str = "POST"):
            self._json(405, {"ok": False, "error": "method not allowed"},
                       {"Allow": allow})

        def _too_many(self, retry_after: int):
            self._json(
                429,
                {"ok": False,
                 "error": "too many failed authentication attempts"},
                {"Retry-After": str(max(1, int(retry_after)))})

        def _client_ip(self) -> str:
            return str(self.client_address[0]) if self.client_address else "?"

        def _cookie_redirect(self, token: str):
            self.send_response(303)
            self.send_header("Location", "/")
            self.send_header("Set-Cookie", self._cookie_header(token))
            self.send_header("Content-Length", "0")
            self._security_headers()
            self.end_headers()

        def _cookie_token(self) -> str | None:
            raw = self.headers.get("Cookie")
            if not raw:
                return None
            try:
                jar = http_cookies.SimpleCookie()
                jar.load(raw)
            except http_cookies.CookieError:
                return None
            morsel = jar.get(COOKIE_NAME)
            return morsel.value if morsel else None

        def _auth(self) -> tuple[str | None, str | None]:
            header = self.headers.get("Authorization", "")
            if header[:7].lower() == "bearer ":
                return header[7:].strip(), "header"
            alt = self.headers.get("X-GAMA-Token")
            if alt:
                return alt.strip(), "header"
            cookie = self._cookie_token()
            if cookie:
                return cookie, "cookie"
            return None, None

        def _identify(self, token: str | None) -> tuple[bool, _Operator | None]:
            if not token:
                return False, None
            if cfg.operators is not None:
                operator = cfg.operators.authenticate(token)
                return operator is not None, operator
            return constant_time_equals(token, cfg.token), None

        def _authorized(self, token: str | None) -> bool:
            return self._identify(token)[0]

        def _query(self) -> dict:
            return urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)

        def _query_one(self, name: str) -> str | None:
            values = self._query().get(name)
            return values[0] if values else None

        def _path(self) -> str:
            path = urllib.parse.urlsplit(self.path).path
            return path.rstrip("/") or "/"

        def _read_body(self) -> dict | None:
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return None
            if length < 0 or length > MAX_BODY:
                self.close_connection = True
                return None
            raw = self.rfile.read(length) if length else b""
            ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if ctype == "application/json":
                if not raw:
                    return {}
                try:
                    obj = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, ValueError):
                    return None
                if not isinstance(obj, dict):
                    return None
                return {str(k): v for k, v in obj.items()}
            try:
                parsed = urllib.parse.parse_qs(
                    raw.decode("utf-8", "replace"), keep_blank_values=True)
            except ValueError:
                return None
            return {k: v[0] for k, v in parsed.items()}

        def _csrf_ok(self, body: dict, source: str | None) -> bool:
            sent = self.headers.get(CSRF_HEADER) or body.get("csrf") or ""
            if not sent:
                return False
            return hmac.compare_digest(str(sent).encode("utf-8", "replace"),
                                       str(cfg.csrf_token).encode("utf-8", "replace"))

        def _cookie_header(self, token: str) -> str:
            jar = http_cookies.SimpleCookie()
            jar[COOKIE_NAME] = token
            morsel = jar[COOKIE_NAME]
            morsel["path"] = "/"
            morsel["httponly"] = True
            morsel["samesite"] = "Strict"
            morsel["max-age"] = 3600
            return morsel.OutputString()

        def _list_window(self):
            rows = approvals.list_pending()
            total = len(rows)
            limit = parse_limit(self._query_one("limit"))
            offset = parse_offset(self._query_one("offset"))
            return rows[offset:offset + limit], total, limit, offset

        def _resolve_by(self, body: dict,
                        operator: _Operator | None) -> str | None:
            """Return the decision identity or send an error and return None.

            With an operators file the name comes from the authenticated token;
            a posted ``by`` must match it (403 ``by_mismatch``) or be absent.
            Legacy mode keeps the self-asserted value (deprecated).
            """
            posted = sanitize_by(body.get("by"))
            if cfg.operators is not None:
                expected = operator.name if operator is not None else ""
                if not expected:
                    self._unauthorized()
                    return None
                if posted and not constant_time_equals(posted, expected):
                    self._json(403, {"ok": False, "error": "by_mismatch"})
                    return None
                return expected
            self._json(403, {"ok": False,
                             "error": "operator tokens required for approval decisions"})
            return None

        # ----- GET -----------------------------------------------------
        def do_GET(self):
            token, _source = self._auth()
            path = self._path()

            if path == "/health":
                self._json(200, {"ok": True, "service": "gama-approval-web"})
                return

            if path in ("/approve", "/deny", "/expire") or path.startswith(
                    "/approve/") or path.startswith("/deny/"):
                self._method_not_allowed("POST")
                return

            authorized, operator = self._identify(token)
            if not authorized:
                query_token = self._query_one("token")
                query_ok, _query_operator = self._identify(query_token)
                if path == "/" and query_ok:
                    cfg.rate_limiter.reset(self._client_ip())
                    self._cookie_redirect(str(query_token))
                    return
                ip = self._client_ip()
                allowed, retry = cfg.rate_limiter.check(ip)
                if not allowed:
                    self._too_many(retry)
                    return
                cfg.rate_limiter.record(ip)
                self._unauthorized()
                return

            cfg.rate_limiter.reset(self._client_ip())

            if path == "/":
                rows, total, _limit, _offset = self._list_window()
                page = _PAGE.format(count=total, who=_esc(
                    _who_label(operator, cfg)),
                    body=_render_pending(rows, cfg, operator))
                self._send(200, page.encode("utf-8"),
                           "text/html; charset=utf-8")
                return
            if path == "/api/pending":
                rows, total, limit, offset = self._list_window()
                items = [_summary(r) for r in rows]
                self._json(200, {"ok": True, "pending": total, "total": total,
                                 "limit": limit, "offset": offset,
                                 "returned": len(items), "items": items})
                return
            self._json(404, {"ok": False, "error": "not found"})

        # ----- POST ----------------------------------------------------
        def do_POST(self):
            token, source = self._auth()
            authorized, operator = self._identify(token)
            if not authorized:
                self.close_connection = True
                ip = self._client_ip()
                allowed, retry = cfg.rate_limiter.check(ip)
                if not allowed:
                    self._too_many(retry)
                    return
                cfg.rate_limiter.record(ip)
                self._unauthorized()
                return
            cfg.rate_limiter.reset(self._client_ip())
            path = self._path()
            body = self._read_body()
            if body is None:
                self._json(400, {"ok": False, "error": "invalid request body"})
                return
            if source == "cookie" and not self._csrf_ok(body, source):
                self._json(403, {"ok": False, "error": "csrf token required"})
                return
            _is_decision = (path == "/expire" or path.startswith("/approve/")
                            or path.startswith("/deny/"))
            if _is_decision:
                if cfg.operators is None:
                    self._json(403, {"ok": False,
                                     "error": "operator tokens required for approval decisions"})
                    return
                if operator is None or not _role_can_decide(operator.role):
                    self._json(403, {"ok": False,
                                     "error": "operator role cannot decide approvals"})
                    return

            try:
                if path == "/expire":
                    count = approvals.expire()
                    self._json(200, {"ok": True, "expired": count})
                    return
                if path.startswith("/approve/"):
                    rid = urllib.parse.unquote(path[len("/approve/"):])
                    by = self._resolve_by(body, operator)
                    if by is None:
                        return
                    row = approvals.approve(
                        rid, by, sanitize_note(body.get("note")),
                        already_authenticated=cfg.operators is not None)
                    self._json(200, {"ok": True, "item": _summary(row)})
                    return
                if path.startswith("/deny/"):
                    rid = urllib.parse.unquote(path[len("/deny/"):])
                    by = self._resolve_by(body, operator)
                    if by is None:
                        return
                    row = approvals.deny(
                        rid, by, sanitize_note(body.get("note")),
                        already_authenticated=cfg.operators is not None)
                    self._json(200, {"ok": True, "item": _summary(row)})
                    return
            except approvals.ApprovalNotFound:
                self._json(404, {"ok": False, "error": "unknown approval"})
                return
            except approvals.ApprovalConflict as exc:
                self._json(409, {"ok": False, "error": str(exc)})
                return
            except approvals.ApprovalError as exc:
                self._json(400, {"ok": False, "error": str(exc)})
                return
            except Exception:
                traceback.print_exc(file=sys.stderr)
                self._json(500, {"ok": False, "error": "internal error"})
                return

            self._json(404, {"ok": False, "error": "not found"})

        def do_PUT(self):
            self._method_not_allowed("GET, POST")

        def do_PATCH(self):
            self._method_not_allowed("GET, POST")

        def do_DELETE(self):
            self._method_not_allowed("GET, POST")

    return Handler


def make_server(host: str | None = None, port: int | None = None,
                token: str | None = None, db_path: str | None = None,
                max_failures: int | None = None,
                fail_window_s: float | None = None,
                max_tracked_ips: int | None = None,
                operators_file: str | None = None) -> ThreadingHTTPServer:
    if host is None:
        host = os.environ.get("GAMA_APPROVAL_WEB_HOST", DEFAULT_HOST)
    if port is None:
        port = int(os.environ.get("GAMA_APPROVAL_WEB_PORT", str(DEFAULT_PORT)))
    _check_bind_host(host)
    if operators_file is None:
        operators_file = os.environ.get(OPERATORS_FILE_ENV, "").strip() or None
    operators = load_operators(operators_file) if operators_file else None
    if operators is None:
        token = resolve_token(token)
        if not token:
            raise ValueError(
                "GAMA_APPROVAL_WEB_TOKEN, GAMA_APPROVAL_WEB_TOKEN_FILE, or "
                f"{OPERATORS_FILE_ENV} is required")
    else:
        # Operator tokens replace the shared token for authentication. The
        # shared token file is not read in this mode.
        token = ""
    if db_path:
        approvals.DB_PATH = db_path
    if max_failures is None:
        max_failures = _env_int("GAMA_APPROVAL_WEB_MAX_FAILS",
                                DEFAULT_MAX_FAILED_AUTHS)
    if fail_window_s is None:
        fail_window_s = _env_float("GAMA_APPROVAL_WEB_FAIL_WINDOW_S",
                                   DEFAULT_FAIL_WINDOW_S)
    if max_tracked_ips is None:
        max_tracked_ips = _env_int("GAMA_APPROVAL_WEB_MAX_TRACKED_IPS",
                                   DEFAULT_MAX_TRACKED_IPS)
    limiter = _RateLimiter(max_failures, fail_window_s, max_tracked_ips)
    cfg = _Config(token, db_path=db_path, rate_limiter=limiter,
                  operators=operators)
    server = ThreadingHTTPServer((host, int(port)), make_handler(cfg))
    server.daemon_threads = True
    server.config = cfg
    return server


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="gama_approval_web.py")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--db", default=None, help="override GAMA_APPROVAL_DB")
    args = parser.parse_args(argv)

    try:
        server = make_server(args.host, args.port, token=None, db_path=args.db)
    except (OSError, ValueError) as exc:
        print(f"refusing to start: {exc}", file=sys.stderr)
        return 2
    host, port = server.server_address[:2]
    mode = ("operator tokens" if server.config.operators is not None
            else "token required")
    print(f"gama_approval_web listening on http://{host}:{port} ({mode})",
          flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
