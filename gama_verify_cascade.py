#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_verify_cascade.py — staged claim verification (V1).

Cascade order
-------------
1. deterministic checks: exact/literal, arithmetic, schema, injected SQL rows
2. optional NLI adapter
3. optional judge adapter

Adapters are plain callables; nothing is downloaded and no network call is
made by this module.  With no adapters, unresolved claims end as ``abstain``
with an explicit status instead of guessing.

Public API
----------
    split_claims(text) -> list[str]
    verify_claims(claims, evidence=None, *, threshold=0.8, nli=None,
                  judge=None, sql_rows=None, nli_min_score=0.0,
                  stats=None) -> dict
    CascadeStats()

Adapter contract
----------------
    nli(claim_text: str, evidence_texts: list[str]) -> dict | str | bool
    judge(claim_text: str, evidence_texts: list[str]) -> dict | str | bool

Accepted labels: entailment|support|pass|true, contradiction|refute|fail|false,
neutral|unknown|abstain.  Dicts may also carry ``score``, ``reason`` and
``evidence_ids``.

Trust boundary (M2: no self-certification)
------------------------------------------
Claims and their inline ``rows`` / ``data`` fields are untrusted input.  Inline
SQL rows and schema data are rejected (claim -> ``unknown`` -> abstain) unless
the host marks them with ``provenance`` in {host, trusted, adapter} or
``trusted=True``.  Rows returned by the injected ``sql_rows`` adapter are
trusted automatically and tagged ``provenance="adapter"``.  NLI/judge support
verdicts require at least one id inside the claim's evidence scope; support is
downgraded to unknown otherwise.  Adapter identity and version are recorded in
the per-claim verdict (``adapter``, ``adapter_identity``, ``adapter_version``)
and in the top-level ``adapter_identities`` map.

CLI
---
    python3 gama_verify_cascade.py check \
        --claim '{"text":"2+2","type":"arithmetic","expr":"2+2","expected":4}' \
        --evidence 'math'

Exit codes: 0 pass, 1 fail, 2 abstain/usage error.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import math
import re
import sys
from dataclasses import dataclass, field

PASS = "pass"
FAIL = "fail"
ABSTAIN = "abstain"

SUPPORT = "support"
REFUTE = "refute"
UNKNOWN = "unknown"

STAGE_NAMES = ("deterministic", "nli", "judge")
STAGE_INDEX = {name: idx for idx, name in enumerate(STAGE_NAMES)}

DEFAULT_THRESHOLD = 0.80
MAX_EXPR_LEN = 256
MAX_EXPR_NODES = 64
MAX_ABS_VALUE = 1e15
MAX_EVIDENCE_SNIPPET = 240

_SUPPORT_LABELS = {
    "entailment", "entails", "support", "supported", "supports", "pass",
    "passed", "true", "yes", "confirmed", "correct", "ok",
}
_REFUTE_LABELS = {
    "contradiction", "contradicts", "refute", "refuted", "reject", "rejected",
    "fail", "failed", "false", "no", "incorrect", "wrong",
}
_UNKNOWN_LABELS = {
    "neutral", "unknown", "abstain", "abstained", "uncertain", "n/a", "na",
    "skip", "skipped",
}

# M2: inline claim data (SQL rows / schema data) is untrusted unless the host
# explicitly marks it with one of these provenances (or ``trusted is True``).
# Rows produced by the injected ``sql_rows`` adapter are trusted automatically.
TRUSTED_PROVENANCE = frozenset({"adapter", "host", "trusted"})

_ABBREVIATIONS = {
    "npr.", "tj.", "itd.", "br.", "dr.", "prof.", "mr.", "mag.", "g.", "god.",
    "ul.", "str.", "bl.", "o.", "vs.", "e.g.", "i.e.", "no.", "st.", "jr.",
    "sr.", "sl.", "op.", "cit.", "vid.", "up.", "usp.",
}

_TYPE_NAMES = {
    "str": str, "string": str, "text": str,
    "int": int, "integer": int,
    "float": float, "double": float,
    "number": (int, float), "num": (int, float),
    "bool": bool, "boolean": bool,
    "list": list, "array": list,
    "dict": dict, "object": dict, "map": dict,
}


# ---------------------------------------------------------------------------
# Shared result containers
# ---------------------------------------------------------------------------

@dataclass
class CheckResult:
    verdict: str
    reason: str
    evidence_ids: list[str] = field(default_factory=list)
    check: str = "none"
    extra: list[dict] = field(default_factory=list)


@dataclass
class CascadeStats:
    runs: int = 0
    claims: int = 0
    supported: int = 0
    refuted: int = 0
    unknown: int = 0
    false_accept: int = 0
    false_reject: int = 0
    by_stage: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {
            "runs": self.runs,
            "claims": self.claims,
            "supported": self.supported,
            "refuted": self.refuted,
            "unknown": self.unknown,
            "false_accept": self.false_accept,
            "false_reject": self.false_reject,
            "by_stage": dict(self.by_stage),
        }

    def merge(self, other: "CascadeStats") -> None:
        self.runs += other.runs
        self.claims += other.claims
        self.supported += other.supported
        self.refuted += other.refuted
        self.unknown += other.unknown
        self.false_accept += other.false_accept
        self.false_reject += other.false_reject
        for key, value in other.by_stage.items():
            self.by_stage[key] = self.by_stage.get(key, 0) + value


# ---------------------------------------------------------------------------
# Text helpers and atomic claim splitting
# ---------------------------------------------------------------------------

def _norm_text(value) -> str:
    return re.sub(r"\s+", " ", str(value if value is not None else "").strip().lower())


def _trunc(value, limit: int = MAX_EVIDENCE_SNIPPET) -> str:
    text = str(value if value is not None else "")
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _strip_bullet(line: str) -> str:
    return re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+", "", line).strip()


def _split_line(line: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []

    for i, ch in enumerate(line):
        buf.append(ch)
        if ch not in ".!?;":
            continue

        split = False
        if ch == ";":
            split = True
        else:
            j = i - 1
            while j >= 0 and not line[j].isspace():
                j -= 1
            token = line[j + 1: i + 1].lower()
            nxt = line[i + 1] if i + 1 < len(line) else ""

            if ch == "." and token in _ABBREVIATIONS:
                split = False
            elif ch == "." and re.fullmatch(r"[A-ZŠĐČĆŽ]\.", line[j + 1: i + 1]):
                split = False   # initial, e.g. "J. Smith"
            elif ch == "." and nxt.isdigit():
                split = False   # decimal, e.g. "3.14"
            elif nxt and not nxt.isspace():
                split = False   # mid-token, e.g. "a.b"
            else:
                split = True

        if split:
            text = "".join(buf).strip()
            if text:
                parts.append(text)
            buf = []

    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def split_claims(text) -> list[str]:
    """Split text into atomic claims (sentences/statements), conservatively.

    Splits on sentence end (``. ! ?``) followed by whitespace, on ``;``, on
    newlines and on bullet/numbered list markers.  Decimal points, common
    abbreviations and single-letter initials are not split.
    """
    raw = str(text or "").strip()
    if not raw:
        return []

    atoms: list[str] = []
    for line in raw.splitlines():
        line = _strip_bullet(line)
        if line:
            atoms.extend(_split_line(line))
    return [a for a in atoms if a]


# ---------------------------------------------------------------------------
# Evidence normalization
# ---------------------------------------------------------------------------

def _norm_evidence(evidence) -> list[dict]:
    if evidence is None:
        return []

    if isinstance(evidence, str):
        items = [evidence]
    elif isinstance(evidence, dict):
        if isinstance(evidence.get("items"), (list, tuple)):
            items = list(evidence["items"])
        elif "text" in evidence or "data" in evidence or "sql" in evidence:
            items = [evidence]
        elif evidence and all(isinstance(v, (str, dict)) for v in evidence.values()):
            items = []
            for key, value in evidence.items():
                if isinstance(value, dict):
                    obj = dict(value)
                    obj.setdefault("id", key)
                else:
                    obj = {"id": key, "text": value}
                items.append(obj)
        else:
            items = [evidence]
    elif isinstance(evidence, (list, tuple)):
        items = list(evidence)
    else:
        items = [str(evidence)]

    out: list[dict] = []
    seen: set[str] = set()
    for index, item in enumerate(items, 1):
        if isinstance(item, dict):
            obj = dict(item)
        elif isinstance(item, str):
            obj = {"text": item}
        else:
            obj = {"text": str(item)}

        base = str(obj.get("id") or f"E{index}")
        eid = base
        n = 2
        while eid in seen:
            eid = f"{base}#{n}"
            n += 1
        seen.add(eid)

        obj["id"] = eid
        obj.setdefault("text", "")
        if not isinstance(obj.get("text"), str):
            obj["text"] = str(obj.get("text"))
        obj.setdefault("kind", "sql" if obj.get("sql") else "text")
        out.append(obj)
    return out


def _json_maybe(value):
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text or text[0] not in "{[":
        return None
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        return None


def _evidence_data(item: dict):
    if isinstance(item.get("data"), (dict, list)):
        return item["data"]
    return _json_maybe(item.get("text"))


def _scope(spec: dict, items: list[dict], by_id: dict[str, dict]):
    """Return (selected_items, ids, missing_ids) for a claim's evidence scope."""
    requested = spec.get("evidence_ids", spec.get("evidence_id"))
    if isinstance(requested, str):
        requested = [requested]
    if requested:
        selected: list[dict] = []
        ids: list[str] = []
        missing: list[str] = []
        for raw in requested:
            key = str(raw)
            if key in by_id:
                selected.append(by_id[key])
                ids.append(key)
            else:
                missing.append(key)
        return selected, ids, missing
    return list(items), [item["id"] for item in items], []


def _scope_texts(spec: dict, items: list[dict], by_id: dict[str, dict]):
    selected, ids, missing = _scope(spec, items, by_id)
    return selected, ids, missing, [str(item.get("text") or "") for item in selected]


# ---------------------------------------------------------------------------
# Trust markers (M2: never let a claim certify itself)
# ---------------------------------------------------------------------------

def _provenance(spec: dict, *keys: str) -> str:
    for key in keys:
        value = spec.get(key)
        if value is not None:
            return str(value).strip().lower()
    return ""


def _is_trusted(spec: dict, *keys: str) -> bool:
    if spec.get("trusted") is True:
        return True
    return _provenance(spec, *keys) in TRUSTED_PROVENANCE


def _adapter_identity(adapter) -> dict:
    """Best-effort identity/version for an injected adapter."""
    if adapter is None:
        return {"name": "", "module": "", "version": "", "status": "unavailable"}
    module = str(getattr(adapter, "__module__", "") or type(adapter).__module__)
    name = str(
        getattr(adapter, "adapter_id", "")
        or getattr(adapter, "__qualname__", "")
        or getattr(adapter, "__name__", "")
        or type(adapter).__name__
    )
    version = getattr(adapter, "version", None) or getattr(adapter, "__version__", None)
    if version is None:
        owner = sys.modules.get(module)
        version = getattr(owner, "__version__", None) if owner is not None else None
    if version is None:
        try:
            import importlib.metadata as _metadata
            top = module.split(".")[0]
            if top and top != "__main__":
                version = _metadata.version(top)
        except Exception:  # noqa: BLE001 - identity is best-effort metadata
            version = None
    return {
        "name": name,
        "module": module,
        "version": str(version) if version else "unknown",
        "status": "injected",
    }


# ---------------------------------------------------------------------------
# Deterministic checks
# ---------------------------------------------------------------------------

def _support(reason: str, ids=None, check: str = "none", extra=None) -> CheckResult:
    return CheckResult(SUPPORT, reason, list(ids or []), check, list(extra or []))


def _refute(reason: str, ids=None, check: str = "none", extra=None) -> CheckResult:
    return CheckResult(REFUTE, reason, list(ids or []), check, list(extra or []))


def _unknown(reason: str, ids=None, check: str = "none", extra=None) -> CheckResult:
    return CheckResult(UNKNOWN, reason, list(ids or []), check, list(extra or []))


_NUMERIC_LITERAL_RE = re.compile(r"[+-]?\d+(?:[.,]\d+)?")


def _literal_present(needle: str, haystack: str) -> bool:
    if not _NUMERIC_LITERAL_RE.fullmatch(needle):
        return needle in haystack
    pattern = r"(?<![\d,.])" + re.escape(needle) + r"(?![\d,])(?!\.\d)"
    return re.search(pattern, haystack) is not None


def _check_exact(spec: dict, items: list[dict], by_id: dict[str, dict]) -> CheckResult:
    expected = spec.get("expected", spec.get("value"))
    if expected is None:
        return _unknown("exact check needs 'expected'", check="exact")

    expected_values = list(expected) if isinstance(expected, (list, tuple)) else [expected]
    if not expected_values:
        return _unknown("exact check has an empty expected list", check="exact")

    selected, ids, missing, texts = _scope_texts(spec, items, by_id)
    if missing:
        return _unknown("evidence id(s) not found: %s" % ", ".join(missing), ids, "exact")
    if not selected:
        return _unknown("exact check has no evidence", ids, "exact")

    haystack = _norm_text("\n".join(texts))
    haystack_no_commas = haystack.replace(",", "")
    found: list[str] = []
    absent: list[str] = []
    for value in expected_values:
        needle = _norm_text(value)
        if (_literal_present(needle, haystack)
                or _literal_present(needle.replace(",", ""), haystack_no_commas)):
            found.append(str(value))
        else:
            absent.append(str(value))

    if absent:
        return _refute("literal value(s) not found: %s" % ", ".join(absent[:3]), ids, "exact")
    return _support("literal match: %s" % ", ".join(found[:3]), ids, "exact")


def _arith_eval(expr: str):
    expr = str(expr or "").strip()
    if not expr:
        return None, "empty expression"
    if len(expr) > MAX_EXPR_LEN:
        return None, "expression too long"
    if not re.fullmatch(r"[0-9eE+\-*/%(). \t]+", expr):
        return None, "unsupported characters"
    try:
        tree = ast.parse(expr, mode="eval")
    except (SyntaxError, ValueError):
        return None, "parse error"

    nodes = 0

    def walk(node):
        nonlocal nodes
        nodes += 1
        if nodes > MAX_EXPR_NODES:
            raise ValueError("too many expression nodes")

        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant):
            value = node.value
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError("only numeric constants are allowed")
            if isinstance(value, float) and not math.isfinite(value):
                raise ValueError("non-finite constant")
            return value
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = walk(node.operand)
            return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.BinOp) and isinstance(
            node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow)
        ):
            left = walk(node.left)
            right = walk(node.right)
            if isinstance(node.op, ast.Add):
                result = left + right
            elif isinstance(node.op, ast.Sub):
                result = left - right
            elif isinstance(node.op, ast.Mult):
                result = left * right
            elif isinstance(node.op, ast.Div):
                result = left / right
            elif isinstance(node.op, ast.FloorDiv):
                result = left // right
            elif isinstance(node.op, ast.Mod):
                result = left % right
            else:
                if abs(right) > 32:
                    raise ValueError("exponent too large")
                result = left ** right
            if isinstance(result, float) and not math.isfinite(result):
                raise ValueError("non-finite result")
            return result
        raise ValueError("unsupported expression node")

    try:
        value = walk(tree)
    except (ValueError, ZeroDivisionError, OverflowError, TypeError) as exc:
        return None, str(exc)

    if isinstance(value, float) and not math.isfinite(value):
        return None, "non-finite result"
    if abs(value) > MAX_ABS_VALUE:
        return None, "value too large"
    return value, ""


def _num_eq(left, right) -> bool:
    try:
        a = float(left)
        b = float(right)
    except (TypeError, ValueError):
        return False
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)


_EQ_RE = re.compile(
    r"(-?\d+(?:\.\d+)?)\s*([+\-*/x×÷])\s*(-?\d+(?:\.\d+)?)"
    r"\s*=\s*(-?\d+(?:\.\d+)?)"
)


def _equation_from_text(text: str):
    match = _EQ_RE.search(str(text or ""))
    if not match:
        return None, None
    left, op, right, result = match.groups()
    op = {"x": "*", "×": "*", "÷": "/"}.get(op, op)
    return f"{left}{op}{right}", result


def _check_arithmetic(spec: dict, items: list[dict], by_id: dict[str, dict]) -> CheckResult:
    expr = spec.get("expr", spec.get("expression"))
    expected = spec.get("expected", spec.get("value", spec.get("result")))
    text = str(spec.get("text") or "")
    ids = _scope(spec, items, by_id)[1]

    if not expr or expected is None:
        auto_expr, auto_expected = _equation_from_text(text)
        if not expr:
            expr = auto_expr
        if expected is None:
            expected = auto_expected

    if not expr or expected is None:
        return _unknown("arithmetic check needs expression and expected value", ids, "arithmetic")

    value, error = _arith_eval(str(expr))
    if value is None:
        return _unknown("arithmetic parse error: %s" % error, ids, "arithmetic")

    if _num_eq(value, expected):
        return _support("%s = %s" % (expr, value), ids, "arithmetic")
    return _refute("%s = %s, expected %s" % (expr, value, expected), ids, "arithmetic")


def _value_matches(value, expected) -> bool:
    if isinstance(value, bool) or isinstance(expected, bool):
        return value is expected
    if isinstance(value, (int, float)) and isinstance(expected, (int, float)):
        return _num_eq(value, expected)
    return _norm_text(value) == _norm_text(expected)


def _type_matches(value, type_name) -> bool:
    name = str(type_name).strip().lower()
    if name in ("any", "object?", "*"):
        return True
    if name in ("null", "none"):
        return value is None
    if name in _TYPE_NAMES:
        expected_type = _TYPE_NAMES[name]
        if isinstance(expected_type, tuple):
            return isinstance(value, expected_type) and not isinstance(value, bool)
        if expected_type is int:
            return isinstance(value, int) and not isinstance(value, bool)
        if expected_type is float:
            return isinstance(value, (int, float)) and not isinstance(value, bool)
        return isinstance(value, expected_type)
    return False


def _validate_schema(data: dict, schema) -> tuple[bool, str]:
    if isinstance(schema, (list, tuple)):
        missing = [str(key) for key in schema if key not in data]
        if missing:
            return False, "missing field(s): %s" % ", ".join(missing)
        return True, "all required fields present"

    if not isinstance(schema, dict):
        return False, "schema must be a list of fields or a dict of field->type"

    for key, rule in schema.items():
        if key not in data:
            return False, "missing field: %s" % key
        value = data[key]
        if isinstance(rule, dict):
            if not isinstance(value, dict):
                return False, "field %s must be an object" % key
            ok, reason = _validate_schema(value, rule)
            if not ok:
                return False, "field %s: %s" % (key, reason)
        elif isinstance(rule, (list, tuple)):
            if not isinstance(value, (list, tuple)):
                return False, "field %s must be a list" % key
        elif not _type_matches(value, rule):
            return False, "field %s has wrong type (expected %s)" % (key, rule)
    return True, "schema valid"


def _check_schema(spec: dict, items: list[dict], by_id: dict[str, dict],
                  adapters_present: bool = False) -> CheckResult:
    schema = spec.get("schema", spec.get("required", spec.get("fields")))
    if schema is None:
        return _unknown("schema check needs 'schema' or 'required'", check="schema")

    data = spec.get("data")
    selected, ids, missing = _scope(spec, items, by_id)
    if missing:
        return _unknown("evidence id(s) not found: %s" % ", ".join(missing), ids, "schema")

    if data is not None and not _is_trusted(spec, "data_provenance", "provenance"):
        return _unknown(
            "untrusted caller-supplied schema data (set provenance='host'/'adapter' "
            "or trusted=True, or let an adapter provide it)",
            ids, "schema")
    if (data is not None and not adapters_present
            and _provenance(spec, "data_provenance", "provenance") == "adapter"):
        return _unknown(
            "schema data marked provenance='adapter' but no adapter is injected",
            ids, "schema")

    if data is None:
        for item in selected:
            candidate = _evidence_data(item)
            if isinstance(candidate, dict):
                data = candidate
                break

    if not isinstance(data, dict):
        return _unknown("schema check has no object data", ids, "schema")

    ok, reason = _validate_schema(data, schema)
    return _support(reason, ids, "schema") if ok else _refute(reason, ids, "schema")


def _sql_result_rows(sql_rows, query: str):
    if sql_rows is None:
        return None, "sql adapter not injected"
    if isinstance(sql_rows, (list, tuple)):
        return list(sql_rows), ""
    if not callable(sql_rows):
        return None, "sql_rows must be a callable or a list of rows"
    try:
        rows = sql_rows(query)
    except Exception as exc:  # adapter errors are never a refutation
        return None, "sql error: %s" % _trunc(exc, 160)
    if isinstance(rows, dict):
        rows = rows.get("rows", [])
    if not isinstance(rows, (list, tuple)):
        return None, "sql adapter returned a non-list"
    return list(rows), ""


def _row_matches(row, expect: dict) -> bool:
    if not isinstance(row, dict):
        return False
    return all(key in row and _value_matches(row[key], value) for key, value in expect.items())


def _check_sql(spec: dict, items: list[dict], by_id: dict[str, dict], sql_rows) -> CheckResult:
    query = spec.get("query", spec.get("sql"))
    if not query:
        return _unknown("sql check needs 'query' or 'sql'", check="sql")

    rows = spec.get("rows")
    ids = _scope(spec, items, by_id)[1]
    synthetic_id = "sql-" + hashlib.sha256(str(query).encode("utf-8")).hexdigest()[:8]
    provenance = ""
    adapter = _adapter_identity(sql_rows) if sql_rows is not None else {"status": "unavailable"}

    # M2: inline rows are untrusted unless the host explicitly marks them.
    # Rows from the injected adapter are trusted automatically (below).
    if rows is not None:
        provenance = _provenance(spec, "rows_provenance", "provenance") or "caller"
        if not _is_trusted(spec, "rows_provenance", "provenance"):
            extra = [{
                "id": synthetic_id,
                "kind": "sql",
                "text": _trunc(query, 160),
                "data": {"row_count": None, "provenance": "caller", "trusted": False},
            }]
            return _unknown(
                "untrusted caller-supplied SQL rows (set provenance='host'/'adapter' "
                "or trusted=True, or use the injected sql_rows adapter)",
                ids, "sql", extra)
        if provenance == "adapter" and sql_rows is None:
            extra = [{
                "id": synthetic_id,
                "kind": "sql",
                "text": _trunc(query, 160),
                "data": {"row_count": None, "provenance": "adapter", "trusted": False},
            }]
            return _unknown(
                "SQL rows marked provenance='adapter' but no sql_rows adapter is injected",
                ids, "sql", extra)
        if not isinstance(rows, (list, tuple)):
            return _unknown("sql rows are not a list", ids, "sql")
        rows = list(rows)
    else:
        rows, error = _sql_result_rows(sql_rows, str(query))
        if rows is None:
            extra = [{
                "id": synthetic_id,
                "kind": "sql",
                "text": _trunc(query, 160),
                "data": {"row_count": None, "provenance": "adapter", "trusted": False,
                         "adapter": adapter},
            }]
            return _unknown(error, ids, "sql", extra)
        if not isinstance(rows, (list, tuple)):
            return _unknown("sql rows are not a list", ids, "sql")
        rows = list(rows)
        provenance = "adapter"

    extra = [{
        "id": synthetic_id,
        "kind": "sql",
        "text": _trunc(query, 160),
        "data": {"row_count": len(rows), "provenance": provenance,
                 "trusted": True, "adapter": adapter},
    }]

    expect = spec.get("expect")
    expected = spec.get("expected", spec.get("value"))
    expected_rows = spec.get("expected_rows", spec.get("row_count"))
    field_name = spec.get("field")

    if expected_rows is not None:
        ok = len(rows) == int(expected_rows)
        reason = "row count %d, expected %d" % (len(rows), int(expected_rows))
        return (_support(reason, ids + [synthetic_id], "sql", extra)
                if ok else _refute(reason, ids + [synthetic_id], "sql", extra))

    if isinstance(expect, dict):
        ok = any(_row_matches(row, expect) for row in rows)
        reason = "matching row found" if ok else "no row matches %s" % _trunc(json.dumps(expect, ensure_ascii=False), 120)
        return (_support(reason, ids + [synthetic_id], "sql", extra)
                if ok else _refute(reason, ids + [synthetic_id], "sql", extra))

    if expected is not None:
        if field_name:
            ok = any(isinstance(row, dict) and _value_matches(row.get(field_name), expected) for row in rows)
            reason = "field %s matches %s" % (field_name, expected) if ok else "no row has %s=%s" % (field_name, expected)
        else:
            ok = any(_value_matches(row, expected) for row in rows)
            reason = "value found" if ok else "value not found in rows"
        return (_support(reason, ids + [synthetic_id], "sql", extra)
                if ok else _refute(reason, ids + [synthetic_id], "sql", extra))

    if rows:
        return _support("%d row(s) returned" % len(rows), ids + [synthetic_id], "sql", extra)
    return _refute("query returned 0 rows", ids + [synthetic_id], "sql", extra)


def _deterministic_check(spec: dict, items: list[dict], by_id: dict[str, dict],
                         sql_rows, adapters_present: bool = False) -> CheckResult:
    check_type = str(spec.get("type") or spec.get("check") or "").strip().lower()

    try:
        if check_type in ("exact", "literal", "string"):
            return _check_exact(spec, items, by_id)
        if check_type in ("arithmetic", "math", "equation"):
            return _check_arithmetic(spec, items, by_id)
        if check_type in ("schema", "shape", "fields"):
            return _check_schema(spec, items, by_id, adapters_present)
        if check_type in ("sql", "query", "row"):
            return _check_sql(spec, items, by_id, sql_rows)
        if check_type and check_type not in ("auto",):
            return _unknown("unknown deterministic check: %s" % check_type, check=check_type)

        if "schema" in spec or "required" in spec or "fields" in spec:
            return _check_schema(spec, items, by_id, adapters_present)
        if "query" in spec or "sql" in spec:
            return _check_sql(spec, items, by_id, sql_rows)
        if "expr" in spec or "expression" in spec:
            return _check_arithmetic(spec, items, by_id)
        if "expected" in spec or "value" in spec:
            return _check_exact(spec, items, by_id)

        auto_expr, auto_result = _equation_from_text(str(spec.get("text") or ""))
        if auto_expr and auto_result is not None:
            auto_spec = dict(spec)
            auto_spec["expr"] = auto_expr
            auto_spec["expected"] = auto_result
            return _check_arithmetic(auto_spec, items, by_id)

        return _unknown("no deterministic check applies", check="none")
    except Exception as exc:  # deterministic layer must never crash the cascade
        return _unknown("deterministic check error: %s" % _trunc(exc, 160), check=check_type or "none")


# ---------------------------------------------------------------------------
# Optional adapters (NLI / judge)
# ---------------------------------------------------------------------------

def _normalize_label(value) -> str:
    if isinstance(value, bool):
        return SUPPORT if value else REFUTE
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return SUPPORT if float(value) >= 0.5 else REFUTE
    if isinstance(value, str):
        label = value.strip().lower()
        if label in _SUPPORT_LABELS:
            return SUPPORT
        if label in _REFUTE_LABELS:
            return REFUTE
        if label in _UNKNOWN_LABELS:
            return UNKNOWN
    return UNKNOWN


def _as_id_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple, set)):
        return [str(item) for item in value]
    return [str(value)]


def _norm_adapter_output(output, kind: str, min_score: float):
    """Return (verdict, reason, evidence_ids, score)."""
    label = None
    reason = ""
    score = None
    ids: list[str] = []

    if isinstance(output, dict):
        label = output.get("label", output.get("verdict", output.get("decision",
                    output.get("prediction", output.get("result")))))
        reason = str(output.get("reason", output.get("explanation", output.get("detail", ""))) or "")
        score = output.get("score", output.get("confidence", output.get("prob", output.get("probability"))))
        ids = _as_id_list(output.get("evidence_ids", output.get("evidence_id")))
    elif isinstance(output, (list, tuple)):
        if output and isinstance(output[0], dict):
            return _norm_adapter_output(output[0], kind, min_score)
        label = output[0] if output else None
        if len(output) > 1:
            if isinstance(output[1], (int, float)) and not isinstance(output[1], bool):
                score = output[1]
            else:
                ids = _as_id_list(output[1])
    elif isinstance(output, str):
        label = output
    elif isinstance(output, bool):
        label = output
    elif isinstance(output, (int, float)):
        score = float(output)
    else:
        reason = "adapter returned unsupported type: %s" % type(output).__name__

    verdict = _normalize_label(label)
    if score is None and label is None and isinstance(output, dict):
        score = output.get("score")

    if score is not None:
        try:
            score = float(score)
        except (TypeError, ValueError):
            score = None

    if score is not None and min_score > 0 and score < min_score:
        return UNKNOWN, "score %.3f below min_score %.3f" % (score, min_score), ids, score

    if verdict == UNKNOWN and score is not None and label is None:
        verdict = SUPPORT if score >= 0.5 else REFUTE
        reason = reason or "score %.3f" % score

    if verdict == UNKNOWN and not reason:
        reason = "%s could not decide" % kind
    return verdict, reason, ids, score


def _run_adapter(adapter, kind, claim_text: str, selected: list[dict],
                 scope_ids: list[str], min_score: float = 0.0):
    """Run one adapter and enforce M2 evidence rules.

    Returns ``(verdict, reason, ids, score, ran, identity)``.  A support verdict
    must carry at least one id that is inside the claim's evidence scope; an
    adapter cannot assert support against an empty/unscoped evidence set.
    """
    identity = _adapter_identity(adapter)
    if adapter is None:
        return UNKNOWN, "%s adapter unavailable" % kind, scope_ids, None, False, identity

    texts = [str(item.get("text") or "") for item in selected]
    try:
        output = adapter(claim_text, texts)
    except Exception as exc:
        return (UNKNOWN, "%s adapter error: %s" % (kind, _trunc(exc, 160)),
                scope_ids, None, True, identity)

    verdict, reason, ids, score = _norm_adapter_output(output, kind, min_score)
    scoped = [str(value) for value in scope_ids]
    scoped_set = set(scoped)

    if ids:
        scoped_hits = [value for value in ids if value in scoped_set]
    else:
        # Backward compatible fallback: an adapter that omits evidence_ids
        # inherits the claim's scoped evidence.
        scoped_hits = list(scoped)
        ids = scoped_hits

    if verdict == SUPPORT and not scoped_hits:
        return (UNKNOWN,
                "%s support refused: no scoped evidence id (scope=%d, returned=%d)"
                % (kind, len(scoped), len(ids)),
                scoped, score, True, identity)

    if verdict == SUPPORT:
        ids = scoped_hits

    if not reason:
        reason = "%s returned %s" % (kind, verdict)
    return verdict, reason, ids, score, True, identity


# ---------------------------------------------------------------------------
# Cascade
# ---------------------------------------------------------------------------

def _claim_specs(claims) -> list[dict]:
    if isinstance(claims, (str, dict)):
        claims = [claims]
    if not isinstance(claims, (list, tuple)):
        claims = [claims]

    specs: list[dict] = []
    for claim in claims:
        if isinstance(claim, dict):
            spec = dict(claim)
            if "text" not in spec:
                spec["text"] = spec.get("claim", "")
            if str(spec.get("text") or "").strip():
                specs.append(spec)
        elif isinstance(claim, str):
            for atom in split_claims(claim):
                specs.append({"text": atom})
        else:
            text = str(claim)
            if text.strip():
                specs.append({"text": text})
    return specs


def _label(spec: dict):
    for key in ("label", "expected_label", "gold", "gold_label"):
        if key in spec:
            value = spec[key]
            if isinstance(value, bool):
                return value
            text = str(value).strip().lower()
            if text in ("true", "1", "yes", "supported", "support", "pass"):
                return True
            if text in ("false", "0", "no", "unsupported", "refute", "fail"):
                return False
    return None


def _stage_for_results(results: list[dict], verdict: str) -> str:
    indexes = [STAGE_INDEX.get(item.get("stage", "deterministic"), 0)
               for item in results if item.get("verdict") == verdict]
    if not indexes:
        return "deterministic"
    return STAGE_NAMES[max(indexes)]


def _stage_for_refutations(results: list[dict]) -> str:
    indexes = [STAGE_INDEX.get(item.get("stage", "deterministic"), 0)
               for item in results if item.get("verdict") == REFUTE]
    return STAGE_NAMES[min(indexes)] if indexes else "deterministic"


def _evidence_out(items: list[dict]) -> list[dict]:
    out: list[dict] = []
    for item in items:
        entry = {
            "id": item["id"],
            "kind": item.get("kind", "text"),
            "text": _trunc(item.get("text", "")),
        }
        if isinstance(item.get("data"), dict):
            entry["data"] = item["data"]
        out.append(entry)
    return out


def _adapter_status(adapter) -> str:
    return "injected" if adapter is not None else "unavailable"


def verify_claims(claims, evidence=None, *, threshold: float = DEFAULT_THRESHOLD,
                  nli=None, judge=None, sql_rows=None, nli_min_score: float = 0.0,
                  stats: CascadeStats | None = None) -> dict:
    """Run the deterministic -> NLI -> judge cascade over atomic claims.

    ``claims`` may be strings, dicts, or a list of either.  String claims are
    split into atomic sentences.  Dict claims are treated as single atomic
    structured claims (``type`` may be exact/arithmetic/schema/sql).

    Returns a dict with ``decision`` (pass/fail/abstain), ``stage``,
    ``evidence``, ``reason``, per-claim details and run counters.
    """
    threshold = max(0.0, min(1.0, float(threshold if threshold is not None else DEFAULT_THRESHOLD)))
    nli_min_score = max(0.0, float(nli_min_score or 0.0))

    local = CascadeStats(runs=1)
    evidence_items = _norm_evidence(evidence)
    by_id = {item["id"]: item for item in evidence_items}
    specs = _claim_specs(claims)

    if not specs:
        if stats is not None:
            stats.merge(local)
        result = {
            "decision": ABSTAIN,
            "stage": "none",
            "status": "no_claims",
            "evidence": _evidence_out(evidence_items),
            "evidence_ids": [item["id"] for item in evidence_items],
            "reason": "no atomic claims to verify",
            "threshold": threshold,
            "support_ratio": 0.0,
            "counts": {"claims": 0, "supported": 0, "refuted": 0, "unknown": 0},
            "claims": [],
            "stats": local.as_dict(),
            "cumulative_stats": stats.as_dict() if stats is not None else local.as_dict(),
            "adapters": {"nli": _adapter_status(nli), "judge": _adapter_status(judge)},
            "adapter_identities": {
                "nli": _adapter_identity(nli),
                "judge": _adapter_identity(judge),
                "sql": _adapter_identity(sql_rows),
            },
        }
        return result

    results: list[dict] = []
    attempted_stages: set[str] = set()
    evidence_refused = False

    for spec in specs:
        text = str(spec.get("text") or "").strip()
        label = _label(spec)
        check = _deterministic_check(
            spec, evidence_items, by_id, sql_rows,
            adapters_present=any(a is not None for a in (nli, judge, sql_rows)))

        for extra in check.extra:
            if extra["id"] not in by_id:
                evidence_items.append(extra)
                by_id[extra["id"]] = extra

        verdict = check.verdict
        reason = check.reason
        ids = list(check.evidence_ids)
        used_check = check.check
        stage = "deterministic" if verdict != UNKNOWN else "none"
        score = None

        attempted = {"deterministic"}
        selected, scope_ids, missing, _ = _scope_texts(spec, evidence_items, by_id)
        if missing:
            ids = ids or scope_ids
            missing_reason = "evidence id(s) not found: %s" % ", ".join(missing)
            if verdict == UNKNOWN and missing_reason not in reason:
                reason = "%s; %s" % (reason, missing_reason)

        adapter_identity = None
        if verdict == UNKNOWN and not missing and nli is not None:
            attempted.add("nli")
            (nli_verdict, nli_reason, nli_ids, nli_score, _,
             nli_identity) = _run_adapter(
                nli, "nli", text, selected, scope_ids, nli_min_score
            )
            if nli_verdict != UNKNOWN:
                verdict, reason, ids, used_check = nli_verdict, nli_reason, nli_ids, "nli"
                stage, score = "nli", nli_score
                adapter_identity = nli_identity
            else:
                reason = "deterministic: %s; nli: %s" % (reason, nli_reason)
                ids = nli_ids or ids
                score = nli_score
                if "no scoped evidence id" in nli_reason:
                    evidence_refused = True

        if verdict == UNKNOWN and not missing and judge is not None:
            attempted.add("judge")
            (judge_verdict, judge_reason, judge_ids, judge_score, _,
             judge_identity) = _run_adapter(
                judge, "judge", text, selected, scope_ids, 0.0
            )
            if judge_verdict != UNKNOWN:
                verdict, reason, ids, used_check = judge_verdict, judge_reason, judge_ids, "judge"
                stage, score = "judge", judge_score
                adapter_identity = judge_identity
            else:
                reason = "%s; judge: %s" % (reason, judge_reason)
                ids = judge_ids or ids
                score = judge_score
                if "no scoped evidence id" in judge_reason:
                    evidence_refused = True

        attempted_stages.update(attempted)

        if verdict == SUPPORT:
            local.supported += 1
        elif verdict == REFUTE:
            local.refuted += 1
        else:
            local.unknown += 1
        local.claims += 1

        if verdict in (SUPPORT, REFUTE):
            local.by_stage[stage] = local.by_stage.get(stage, 0) + 1

        if label is not None:
            if verdict == SUPPORT and label is False:
                local.false_accept += 1
            elif verdict == REFUTE and label is True:
                local.false_reject += 1

        if adapter_identity is None and used_check == "sql" and check.extra:
            metadata = check.extra[0].get("data") or {}
            candidate = metadata.get("adapter")
            if isinstance(candidate, dict) and candidate.get("status") == "injected":
                adapter_identity = candidate

        claim_result = {
            "text": text,
            "verdict": verdict,
            "stage": stage,
            "check": used_check,
            "reason": reason,
            "evidence_ids": list(dict.fromkeys(ids)),
            "attempted_stages": [name for name in STAGE_NAMES if name in attempted],
        }
        if adapter_identity is not None:
            claim_result["adapter"] = adapter_identity
            claim_result["adapter_identity"] = adapter_identity.get("name", "")
            claim_result["adapter_version"] = adapter_identity.get("version", "")
        if score is not None:
            claim_result["score"] = score
        if label is not None:
            claim_result["label"] = label
        results.append(claim_result)

    total = len(results)
    supported = sum(1 for item in results if item["verdict"] == SUPPORT)
    refuted = sum(1 for item in results if item["verdict"] == REFUTE)
    unknown = total - supported - refuted
    ratio = supported / total if total else 0.0

    if refuted:
        decision = FAIL
        stage = _stage_for_refutations(results)
        first = next(item for item in results if item["verdict"] == REFUTE)
        reason = "refuted %d/%d claim(s) at %s; first: %s" % (
            refuted, total, stage, first["reason"])
        status = "refuted"
    elif ratio >= threshold:
        decision = PASS
        stage = _stage_for_results(results, SUPPORT)
        reason = "support ratio %.3f >= threshold %.3f (%d/%d atomic claims)" % (
            ratio, threshold, supported, total)
        status = "supported"
    else:
        decision = ABSTAIN
        indexes = [STAGE_INDEX[name] for name in attempted_stages if name in STAGE_INDEX]
        stage = STAGE_NAMES[max(indexes)] if indexes else "deterministic"
        if nli is None and judge is None:
            status = "abstain_no_adapters"
        elif evidence_refused:
            status = "abstain_no_evidence"
        else:
            status = "abstain_undecided"
        reason = (
            "support ratio %.3f < threshold %.3f; %d claim(s) unresolved; "
            "nli=%s judge=%s" % (
                ratio, threshold, unknown,
                _adapter_status(nli), _adapter_status(judge))
        )

    if stats is not None:
        stats.merge(local)

    return {
        "decision": decision,
        "stage": stage,
        "status": status,
        "reason": reason,
        "threshold": threshold,
        "support_ratio": round(ratio, 6),
        "counts": {
            "claims": total,
            "supported": supported,
            "refuted": refuted,
            "unknown": unknown,
        },
        "adapters": {"nli": _adapter_status(nli), "judge": _adapter_status(judge)},
        "adapter_identities": {
            "nli": _adapter_identity(nli),
            "judge": _adapter_identity(judge),
            "sql": _adapter_identity(sql_rows),
        },
        "evidence": _evidence_out(evidence_items),
        "evidence_ids": [item["id"] for item in evidence_items],
        "claims": results,
        "stats": local.as_dict(),
        "cumulative_stats": stats.as_dict() if stats is not None else local.as_dict(),
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _json_arg(value: str):
    text = str(value).strip()
    if text[:1] in ("{", "["):
        try:
            return json.loads(text)
        except (ValueError, TypeError):
            return value
    return value


def _load_json_file(path: str):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _as_list(value) -> list:
    if isinstance(value, list):
        return value
    return [value]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="gama_verify_cascade.py",
        description="Staged claim verification: deterministic -> NLI -> judge.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    check = sub.add_parser("check", help="verify claims against evidence and print JSON")
    check.add_argument("--claim", action="append", default=[], help="claim text or JSON claim object (repeatable)")
    check.add_argument("--evidence", action="append", default=[], help="evidence text or JSON evidence object (repeatable)")
    check.add_argument("--claims-file", default="", help="JSON file with a list of claims")
    check.add_argument("--evidence-file", default="", help="JSON file with a list of evidence items")
    check.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD,
                       help="support ratio needed to pass (default 0.80)")
    check.add_argument("--nli-min-score", type=float, default=0.0,
                       help="optional minimum NLI score (default 0.0)")

    args = parser.parse_args(argv)
    if args.cmd != "check":
        parser.print_help()
        return 2

    claims = [_json_arg(value) for value in args.claim]
    if args.claims_file:
        loaded = _load_json_file(args.claims_file)
        if isinstance(loaded, dict):
            loaded = loaded.get("claims", loaded)
        claims.extend(_as_list(loaded))

    evidence = [_json_arg(value) for value in args.evidence]
    if args.evidence_file:
        loaded = _load_json_file(args.evidence_file)
        if isinstance(loaded, dict):
            loaded = loaded.get("evidence", loaded)
        evidence.extend(_as_list(loaded))

    result = verify_claims(
        claims,
        evidence,
        threshold=args.threshold,
        nli_min_score=args.nli_min_score,
    )
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return {PASS: 0, FAIL: 1, ABSTAIN: 2}.get(result["decision"], 2)


if __name__ == "__main__":
    sys.exit(main())
