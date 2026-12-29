# -*- coding: utf-8 -*-
"""Pure-stdlib permission rules for the code-mode internal API (OpenCode 2.7 style).

This module is intentionally standalone: pure stdlib, no internal imports,
no network I/O, and no diagnostics output.  All public helpers fail closed on
malformed input.

Rules are shaped like::

    {"tool": "gama_api" | "opencode_api",
     "pattern": "GET /jobs",
     "decision": "allow" | "deny" | "ask"}

Match precedence is deny > ask > allow.  In ``plan`` mode requests are denied
by default unless an explicit allow rule matches; other modes allow by
default unless a deny/ask rule matches.
"""
from __future__ import annotations

import fnmatch
import re
from urllib.parse import unquote, urlsplit

ALLOWED_METHODS = ("GET", "POST")
ALLOWED_RULE_TOOLS = ("gama_api", "opencode_api")
ALLOWED_DECISIONS = ("deny", "ask", "allow")
MAX_URL_LEN = 2000
MAX_PATTERN_PATH_LEN = 200

_VIRTUAL_SCHEMES = ("opencode", "gama")
_SCHEME_RE = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*):")
# Safe printable ASCII URL characters (path + query, without fragment).  Raw
# spaces, quotes, angle brackets, non-ASCII and other unsafe bytes are rejected.
_URL_CHARS_RE = re.compile(r"^[A-Za-z0-9\-._~!$&'()*+,;=:@/?#\[\]%]*$")
_BAD_PERCENT_RE = re.compile(r"%(?![0-9A-Fa-f]{2})")


def _is_control(ch: str) -> bool:
    o = ord(ch)
    return o < 0x20 or o == 0x7F or 0x80 <= o <= 0x9F


def _has_control(text: str) -> bool:
    return any(_is_control(ch) for ch in text)


def _validate_chars(text: str) -> str:
    """Return error string or '' when *text* is syntactically acceptable."""
    if not isinstance(text, str):
        return "value must be a string"
    if not text:
        return "value is empty"
    if len(text) > MAX_URL_LEN:
        return "value too long"
    if "#" in text:
        return "fragment not allowed"
    if "\\" in text:
        return "backslash not allowed"
    if _has_control(text):
        return "control character not allowed"
    if not _URL_CHARS_RE.match(text):
        return "invalid character in path/url"
    if _BAD_PERCENT_RE.search(text):
        return "invalid percent-encoding"
    return ""


def _check_decoded(path_part: str, query: str = "") -> str:
    """Validate percent-decoded path once for traversal/control/backslash."""
    try:
        decoded = unquote(path_part)
    except Exception:
        return "invalid percent-encoding"
    if _has_control(decoded):
        return "control character not allowed"
    if "\\" in decoded:
        return "backslash not allowed"
    if any(seg == ".." for seg in decoded.split("/")):
        return "path traversal not allowed"
    if query:
        try:
            dq = unquote(query)
        except Exception:
            return "invalid percent-encoding"
        if _has_control(dq):
            return "control character not allowed"
        if "\\" in dq:
            return "backslash not allowed"
    return ""


def _split_path_query(value: str) -> tuple[str, str]:
    if "?" in value:
        p, q = value.split("?", 1)
        return p, q
    return value, ""


def virtual_url_to_path(url):
    """Convert a virtual URL (``opencode://``/``gama://``) or path to local path.

    Returns ``(ok, path, err)``.  Query strings are preserved; fragments,
    traversal segments (including percent-encoded ``..`` after one unquote),
    backslashes, control characters, unsafe characters and overlong input are
    rejected.
    """
    try:
        if not isinstance(url, str) or not url:
            return False, "", "url must be a non-empty string"
        if len(url) > MAX_URL_LEN:
            return False, "", "url too long"

        m = _SCHEME_RE.match(url)
        if m:
            scheme = m.group(1).lower()
            if scheme not in _VIRTUAL_SCHEMES:
                return False, "", "unsupported scheme"
            if not url[len(m.group(1)) + 1:].startswith("//"):
                return False, "", "virtual url must use scheme://"
            rest = url.split("://", 1)[1]
            # Reject fragments/controls/etc. before parsing.
            if "#" in rest:
                return False, "", "fragment not allowed"
            if len(rest) > MAX_URL_LEN:
                return False, "", "url too long"
            try:
                parts = urlsplit(scheme + "://" + rest)
            except Exception:
                return False, "", "invalid url"
            raw_path = "/" + (parts.netloc + parts.path).lstrip("/")
            query = parts.query
            had_query = "?" in rest
        elif url.startswith("/"):
            raw_path_raw, query_raw = _split_path_query(url)
            raw_path = raw_path_raw
            query = query_raw
            had_query = "?" in url
        else:
            # No leading slash and no supported scheme -> reject.
            return False, "", "path must start with / or use opencode:// or gama://"

        if not raw_path or raw_path == "/":
            return False, "", "empty path"
        if len(raw_path) + (1 + len(query) if had_query else 0) > MAX_URL_LEN:
            return False, "", "url too long"

        combined = raw_path + (("?" + query) if had_query else "")
        err = _validate_chars(combined)
        if err:
            return False, "", err
        err = _check_decoded(raw_path, query)
        if err:
            return False, "", err
        return True, combined, ""
    except Exception as exc:  # never raise
        return False, "", "invalid url: %s" % str(exc)[:80]


def normalize_request(method, path):
    """Normalize an internal API request.

    Returns ``(ok, method, clean_path, query, err)``.  Method is uppercased and
    restricted to GET/POST.  Duplicate slashes are collapsed, trailing slash is
    stripped except for ``/``, and the query is returned separately.
    """
    try:
        if not isinstance(method, str):
            return False, "", "", "", "method must be a string"
        method_norm = method.strip().upper()
        if method_norm not in ALLOWED_METHODS:
            return False, "", "", "", "method not allowed: only GET and POST"
        if not isinstance(path, str):
            return False, method_norm, "", "", "path must be a string"
        if not path:
            return False, method_norm, "", "", "path is empty"
        if len(path) > MAX_URL_LEN:
            return False, method_norm, "", "", "path too long"
        if not path.startswith("/"):
            return False, method_norm, "", "", "path must start with /"
        if "#" in path:
            return False, method_norm, "", "", "fragment not allowed"

        path_part, query = _split_path_query(path)
        err = _validate_chars(path_part)
        if err:
            return False, method_norm, "", "", err
        if query:
            # Query may legitimately be empty after '?'; validate if present.
            qerr = _validate_chars(query)
            if qerr:
                return False, method_norm, "", "", "invalid query: " + qerr
        elif "?" in path and query == "":
            pass
        err = _check_decoded(path_part, query)
        if err:
            return False, method_norm, "", "", err

        # Collapse duplicate slashes and remove trailing slash (except root).
        clean = re.sub(r"/+", "/", path_part)
        if len(clean) > 1 and clean.endswith("/"):
            clean = clean.rstrip("/") or "/"
        if not clean.startswith("/"):
            clean = "/" + clean
        # Re-check traversal after normalization as defense in depth.
        if any(seg == ".." for seg in clean.split("/")):
            return False, method_norm, "", "", "path traversal not allowed"
        return True, method_norm, clean, query, ""
    except Exception as exc:
        return False, "", "", "", "invalid request: %s" % str(exc)[:80]


def parse_rule_pattern(pattern):
    """Parse a rule pattern into ``(ok, method, path_pattern, err)``.

    Accepts ``"GET /jobs"``, ``"* /jobs"``, ``"/jobs"`` (any method), and
    wildcard paths such as ``"/sessions*"``.
    """
    try:
        if not isinstance(pattern, str):
            return False, "", "", "pattern must be a string"
        if _has_control(pattern) or "\\" in pattern or "#" in pattern:
            return False, "", "", "invalid character in rule pattern"
        pat = pattern.strip()
        if not pat:
            return False, "", "", "pattern is empty"
        if len(pat) > MAX_URL_LEN:
            return False, "", "", "pattern too long"

        if pat.startswith("/"):
            method = "*"
            path_pattern = pat
        else:
            parts = pat.split(None, 1)
            if len(parts) != 2:
                return False, "", "", "pattern must be 'METHOD /path' or '/path'"
            method = parts[0].strip().upper()
            path_pattern = parts[1].strip()
            if method not in ("*",) + ALLOWED_METHODS:
                return False, "", "", "invalid rule method"

        if not path_pattern.startswith("/"):
            return False, "", "", "rule path must start with /"
        if len(path_pattern) > MAX_PATTERN_PATH_LEN:
            return False, "", "", "rule path too long"
        if len(pat) > MAX_PATTERN_PATH_LEN + 8:
            return False, "", "", "pattern too long"
        if "#" in path_pattern or "\\" in path_pattern or _has_control(path_pattern):
            return False, "", "", "invalid character in rule pattern"
        if not re.match(r"^[A-Za-z0-9\-._~!$&'()*+,;=:@/?#\[\]%?*]*$", path_pattern):
            return False, "", "", "invalid character in rule pattern"
        if _BAD_PERCENT_RE.search(path_pattern):
            return False, "", "", "invalid percent-encoding in rule pattern"
        # Path patterns must not smuggle traversal segments.
        try:
            decoded = unquote(path_pattern)
        except Exception:
            return False, "", "", "invalid percent-encoding in rule pattern"
        if _has_control(decoded) or "\\" in decoded:
            return False, "", "", "invalid character in rule pattern"
        if any(seg == ".." for seg in decoded.split("/")):
            return False, "", "", "path traversal not allowed in rule pattern"
        return True, method, path_pattern, ""
    except Exception as exc:
        return False, "", "", "invalid pattern: %s" % str(exc)[:80]


def match_rule(method, path, pattern):
    """Return True when method+path matches *pattern* (fnmatch, path-sensitive)."""
    try:
        if not isinstance(method, str) or not isinstance(path, str):
            return False
        method_norm = method.strip().upper()
        if method_norm not in ALLOWED_METHODS:
            return False
        if not path.startswith("/") or len(path) > MAX_URL_LEN:
            return False
        if "#" in path:
            return False
        p, q = _split_path_query(path)
        err = _validate_chars(p)
        if err:
            return False
        if q:
            qerr = _validate_chars(q)
            if qerr:
                return False
        err = _check_decoded(p, q)
        if err:
            return False

        ok, pmethod, ppath, _ = parse_rule_pattern(pattern)
        if not ok:
            return False
        method_ok = pmethod == "*" or fnmatch.fnmatchcase(method_norm, pmethod)
        if not method_ok:
            return False
        return bool(fnmatch.fnmatchcase(p, ppath))
    except Exception:
        return False


def _parse_rules(rules):
    """Yield normalized valid rule dicts from *rules*; never raises."""
    if rules is None:
        return []
    if not isinstance(rules, (list, tuple)):
        return None  # signals malformed container
    out = []
    for item in rules:
        try:
            if not isinstance(item, dict):
                continue
            tool = item.get("tool")
            pattern = item.get("pattern")
            decision = item.get("decision")
            if not isinstance(tool, str) or not isinstance(pattern, str) or not isinstance(decision, str):
                continue
            tool_l = tool.strip().lower()
            if tool_l not in ALLOWED_RULE_TOOLS:
                continue
            decision_l = decision.strip().lower()
            if decision_l not in ALLOWED_DECISIONS:
                continue
            ok, method, path_pattern, _ = parse_rule_pattern(pattern)
            if not ok:
                continue
            pat_clean = pattern.strip()
            out.append({
                "tool": tool_l,
                "pattern": pat_clean,
                "method": method,
                "path": path_pattern,
                "decision": decision_l,
            })
        except Exception:
            continue
    return out


def check(method, path, rules=None, mode="default"):
    """Evaluate permission rules for a request.  Always returns a dict."""
    method_out = ""
    try:
        if isinstance(method, str):
            method_out = method.strip().upper()
        ok, m, clean_path, _query, err = normalize_request(method, path)
        if not ok:
            return {
                "allow": False,
                "effect": "deny",
                "rule": "default",
                "reason": "invalid request: " + str(err),
                "method": method_out,
                "path": "",
            }
        method_out = m

        parsed = _parse_rules(rules)
        if parsed is None:
            return {
                "allow": False,
                "effect": "deny",
                "rule": "default",
                "reason": "invalid rules",
                "method": m,
                "path": clean_path,
            }

        matches = []
        for rule in parsed:
            if match_rule(m, clean_path, rule["pattern"]):
                matches.append(rule)

        for decision in ("deny", "ask", "allow"):
            winning = next((r for r in matches if r["decision"] == decision), None)
            if winning is None:
                continue
            label = "%s:%s" % (winning["tool"], winning["pattern"])
            if decision == "deny":
                return {
                    "allow": False,
                    "effect": "deny",
                    "rule": label,
                    "reason": "denied by rule",
                    "method": m,
                    "path": clean_path,
                }
            if decision == "ask":
                return {
                    "allow": False,
                    "effect": "ask",
                    "rule": label,
                    "reason": "approval_required",
                    "method": m,
                    "path": clean_path,
                }
            return {
                "allow": True,
                "effect": "allow",
                "rule": label,
                "reason": "allowed by rule",
                "method": m,
                "path": clean_path,
            }

        mode_l = str(mode).strip().lower() if mode is not None else "default"
        if mode_l == "plan":
            return {
                "allow": False,
                "effect": "deny",
                "rule": "default",
                "reason": "plan mode: gama_api disabled by default",
                "method": m,
                "path": clean_path,
            }
        return {
            "allow": True,
            "effect": "allow",
            "rule": "default",
            "reason": "default mode",
            "method": m,
            "path": clean_path,
        }
    except Exception as exc:
        return {
            "allow": False,
            "effect": "deny",
            "rule": "default",
            "reason": "fail closed: %s" % str(exc)[:80],
            "method": method_out,
            "path": "",
        }


def summary(rules=None):
    """Small diagnostic summary of valid rules and default policy."""
    parsed = _parse_rules(rules)
    return {
        "rules": parsed if parsed is not None else [],
        "default": {"plan": "deny", "other": "allow"},
    }
