#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_otel.py — lightweight OpenTelemetry-compatible JSON span exporter.

Standard library only. No external dependencies, no network.
Spans are written as one JSON per line (JSONL) to a file at the path from
the GAMA_OTEL_EXPORT env variable, or default /opt/gama-harness/out/otel_spans.jsonl.

Contract:
- new_trace_id() -> str  (32 hex chars)
- new_span_id()  -> str  (16 hex chars)
- start_span(name, trace_id=None, parent_span_id=None, attributes=None) -> dict
- end_span(span, status='ok', attributes=None) -> dict
- emit_span(span) -> bool
- span(name, attributes=None) -> context manager (yields span dict)
- export_path() -> str

Env:
- GAMA_OTEL_EXPORT: output JSONL file path.
- GAMA_OTEL_DISABLED=1: disables emitting. emit_span then is a no-op and
  returns True (no write).
- GAMA_OTEL_EXPORT_URL: optional OTLP/HTTP JSON endpoint. When set,
  end_span sends the span via urllib POST in a daemon thread (fail-open).
  Base URL (without path) gets /v1/traces; full URL is used as-is.
- GAMA_OTEL_EXPORT_TIMEOUT_S: OTLP HTTP call timeout in seconds (default 2).

Safety: emit_span never raises an exception; on error returns False.
Likewise, importing this module never fails due to the environment.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Iterator, List, Optional

__all__ = [
    "new_trace_id",
    "new_span_id",
    "start_span",
    "end_span",
    "emit_span",
    "span",
    "export_path",
    "export_url",
    "export_timeout_s",
    "export_otlp",
    "wait_exports",
    "DEFAULT_EXPORT_PATH",
]

DEFAULT_EXPORT_PATH = "/opt/gama-harness/out/otel_spans.jsonl"
DEFAULT_EXPORT_TIMEOUT_S = 2.0
DEFAULT_SERVICE_NAME = "gama-harness"

_log = logging.getLogger("gama_otel")

_SECRET_KEY_RE = re.compile(
    r"(?i)(?:^|[_.\-/])("
    r"pass(?:word|wd|phrase)?|secret|token|api[_-]?key|apikey|"
    r"access[_-]?key|private[_-]?key|authorization|auth|"
    r"cookie|set[_-]?cookie|credential|credentials|session[_-]?id|"
    r"bearer|signature|key"
    r")(?:$|[_.\-/])"
)
_SECRET_VALUE_RE = re.compile(
    r"(?i)^\s*(?:bearer\s+\S+|basic\s+\S+|sk-[a-z0-9_\-]{8,}|"
    r"gh[pousr]_[a-z0-9]{8,}|xox[baprs]-[a-z0-9\-]{8,})\s*$"
)
_SECRET_INLINE_RE = re.compile(
    r"(?i)\b(password|passwd|secret|token|api[_-]?key|authorization|bearer)"
    r"(\s*[=:]\s*)\S+"
)
_REDACTED = "[REDACTED]"
_EXPORTERS_LOCK = threading.Lock()
_EXPORTERS: "set[threading.Thread]" = set()


def _env_disabled() -> bool:
    """True if emitting is disabled via GAMA_OTEL_DISABLED=1."""
    val = os.environ.get("GAMA_OTEL_DISABLED", "")
    return val.strip() in ("1", "true", "True", "yes", "on")


def export_path() -> str:
    """Output file path: GAMA_OTEL_EXPORT or default."""
    raw = os.environ.get("GAMA_OTEL_EXPORT")
    if raw and raw.strip():
        return raw.strip()
    return DEFAULT_EXPORT_PATH


def export_url() -> str:
    """OTLP/HTTP endpoint: GAMA_OTEL_EXPORT_URL or empty string."""
    raw = os.environ.get("GAMA_OTEL_EXPORT_URL", "")
    return raw.strip() if raw else ""


def export_timeout_s() -> float:
    """Timeout za OTLP HTTP poziv: GAMA_OTEL_EXPORT_TIMEOUT_S (default 2)."""
    raw = os.environ.get("GAMA_OTEL_EXPORT_TIMEOUT_S", "")
    if not raw or not raw.strip():
        return DEFAULT_EXPORT_TIMEOUT_S
    try:
        val = float(raw.strip())
    except (TypeError, ValueError):
        return DEFAULT_EXPORT_TIMEOUT_S
    if val <= 0 or val != val:
        return DEFAULT_EXPORT_TIMEOUT_S
    return val


def _otlp_endpoint(url: str) -> str:
    """Normalizuj endpoint: bazni URL dobija /v1/traces, pun URL ostaje."""
    parts = urllib.parse.urlsplit(url)
    path = parts.path
    if not path or path == "/":
        path = "/v1/traces"
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, parts.query, ""))


def _is_secret_key(key: str) -> bool:
    return bool(key) and bool(_SECRET_KEY_RE.search(key))


def _redact_string(value: str) -> str:
    if _SECRET_VALUE_RE.match(value):
        return _REDACTED
    if _SECRET_INLINE_RE.search(value):
        return _SECRET_INLINE_RE.sub(r"\1\2" + _REDACTED, value)
    return value


def _sanitize_value(value: Any) -> Any:
    """Rekurzivno ukloni tajne iz ugnijezdjenih vrijednosti."""
    if isinstance(value, dict):
        out: Dict[str, Any] = {}
        for k, v in value.items():
            key = str(k)
            out[key] = _REDACTED if _is_secret_key(key) else _sanitize_value(v)
        return out
    if isinstance(value, (list, tuple)):
        return [_sanitize_value(v) for v in value]
    if isinstance(value, str):
        return _redact_string(value)
    return value


def _otlp_any_value(value: Any) -> Dict[str, Any]:
    if isinstance(value, bool):
        return {"boolValue": value}
    if isinstance(value, int):
        return {"intValue": str(value)}
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            return {"stringValue": str(value)}
        return {"doubleValue": value}
    if isinstance(value, str):
        return {"stringValue": _redact_string(value)}
    if value is None:
        return {"stringValue": ""}
    try:
        return {
            "stringValue": json.dumps(
                _sanitize_value(value), ensure_ascii=False, default=str
            )
        }
    except Exception:
        return {"stringValue": _redact_string(str(value))}


def _otlp_attributes(attrs: Any) -> List[Dict[str, Any]]:
    if not isinstance(attrs, dict):
        return []
    out: List[Dict[str, Any]] = []
    for raw_key, value in attrs.items():
        key = str(raw_key)
        if _is_secret_key(key):
            out.append({"key": key, "value": {"stringValue": _REDACTED}})
        else:
            out.append({"key": key, "value": _otlp_any_value(value)})
    return out


def _to_unix_nano(ts: Any) -> str:
    try:
        return str(int(float(ts) * 1_000_000_000))
    except (TypeError, ValueError):
        return "0"


def _status_code(status: Any) -> int:
    s = str(status or "").strip().lower()
    if s in ("error", "err", "failed", "failure"):
        return 2  # STATUS_CODE_ERROR
    if s in ("ok", "success"):
        return 1  # STATUS_CODE_OK
    return 0  # STATUS_CODE_UNSET


def build_otlp_payload(sp: Dict[str, Any]) -> Dict[str, Any]:
    """Build OTLP/HTTP JSON payload (ExportTraceServiceRequest) for a single span."""
    try:
        snapshot = json.loads(json.dumps(sp, ensure_ascii=False, default=str))
    except Exception:
        snapshot = dict(sp) if isinstance(sp, dict) else {}
    if not isinstance(snapshot, dict):
        snapshot = {}

    end_ts = snapshot.get("end_time")
    if end_ts is None:
        end_ts = snapshot.get("start_time") or _now()
    otlp_span: Dict[str, Any] = {
        "traceId": str(snapshot.get("trace_id") or ""),
        "spanId": str(snapshot.get("span_id") or ""),
        "name": str(snapshot.get("name") or ""),
        "kind": 1,  # SPAN_KIND_INTERNAL
        "startTimeUnixNano": _to_unix_nano(snapshot.get("start_time")),
        "endTimeUnixNano": _to_unix_nano(end_ts),
        "attributes": _otlp_attributes(snapshot.get("attributes")),
        "status": {"code": _status_code(snapshot.get("status"))},
    }
    parent = snapshot.get("parent_span_id")
    if parent:
        otlp_span["parentSpanId"] = str(parent)

    return {
        "resourceSpans": [
            {
                "resource": {
                    "attributes": [
                        {
                            "key": "service.name",
                            "value": {"stringValue": DEFAULT_SERVICE_NAME},
                        }
                    ]
                },
                "scopeSpans": [
                    {
                        "scope": {"name": "gama_otel", "version": "1"},
                        "spans": [otlp_span],
                    }
                ],
            }
        ]
    }


def _send_otlp(payload: Dict[str, Any], url: str, timeout: float) -> bool:
    """Synchronously send OTLP JSON via urllib; never raises an exception."""
    try:
        endpoint = _otlp_endpoint(url)
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        req = urllib.request.Request(
            endpoint,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            try:
                resp.read()
            except Exception:
                pass
            code = getattr(resp, "status", None) or getattr(resp, "code", 0)
            return 200 <= int(code) < 300
    except Exception as exc:  # noqa: BLE001 - fail-open
        _log.warning("gama_otel OTLP export nije uspio: %s", exc)
        return False


def export_otlp(sp: Dict[str, Any], wait: bool = False) -> bool:
    """Send a single span as OTLP/HTTP JSON if GAMA_OTEL_EXPORT_URL is set.

    - GAMA_OTEL_DISABLED or empty URL -> False (no network).
    - wait=False (default): daemon thread, call returns immediately.
    - wait=True: waits for response at most export_timeout_s() and returns success bool.
    - never raises an exception.
    """
    try:
        if _env_disabled():
            return False
        url = export_url()
        if not url:
            return False
        payload = build_otlp_payload(sp)
        timeout = export_timeout_s()
        if wait:
            return _send_otlp(payload, url, timeout)

        def _run() -> None:
            try:
                _send_otlp(payload, url, timeout)
            finally:
                with _EXPORTERS_LOCK:
                    _EXPORTERS.discard(threading.current_thread())

        t = threading.Thread(target=_run, name="gama-otel-export", daemon=True)
        with _EXPORTERS_LOCK:
            _EXPORTERS.add(t)
        t.start()
        return True
    except Exception as exc:  # noqa: BLE001 - fail-open
        _log.warning("gama_otel.export_otlp nije uspio: %s", exc)
        return False


def wait_exports(timeout: Optional[float] = 5.0) -> bool:
    """Wait for all active OTLP export threads to finish (mainly for tests)."""
    deadline = None if timeout is None else time.monotonic() + max(0.0, float(timeout))
    while True:
        with _EXPORTERS_LOCK:
            threads = list(_EXPORTERS)
        if not threads:
            return True
        for t in threads:
            remaining = None if deadline is None else max(0.0, deadline - time.monotonic())
            if remaining is not None and remaining <= 0:
                with _EXPORTERS_LOCK:
                    return not _EXPORTERS
            t.join(timeout=remaining)
        with _EXPORTERS_LOCK:
            if not _EXPORTERS:
                return True
        if deadline is not None and time.monotonic() >= deadline:
            with _EXPORTERS_LOCK:
                return not _EXPORTERS


def new_trace_id() -> str:
    """32 hex znaka (OpenTelemetry trace_id)."""
    return secrets.token_hex(16)


def new_span_id() -> str:
    """16 hex znakova (OpenTelemetry span_id)."""
    return secrets.token_hex(8)


def _now() -> float:
    return time.time()


def start_span(
    name: str,
    trace_id: Optional[str] = None,
    parent_span_id: Optional[str] = None,
    attributes: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Create (but do not emit) a new span dict.

    - trace_id: if not given, a new one is generated.
    - parent_span_id: optional, parent span ID.
    - attributes: optional initial attribute map (copied).
    """
    return {
        "trace_id": trace_id if trace_id else new_trace_id(),
        "span_id": new_span_id(),
        "parent_span_id": parent_span_id,
        "name": name,
        "start_time": _now(),
        "end_time": None,
        "duration_ms": None,
        "status": "unset",
        "attributes": dict(attributes) if attributes else {},
    }


def end_span(
    sp: Dict[str, Any],
    status: str = "ok",
    attributes: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Finish span: set end_time, duration_ms and status.

    Returns the same (modified) span dict. Idempotent for end_time: if the span
    is already finished, does not change end_time/duration (but updates status/attributes).
    """
    if not isinstance(sp, dict):
        return sp

    was_open = sp.get("end_time") is None
    if was_open:
        end = _now()
        sp["end_time"] = end
        start = sp.get("start_time")
        try:
            sp["duration_ms"] = max(0.0, (end - float(start)) * 1000.0)
        except (TypeError, ValueError):
            sp["duration_ms"] = 0.0

    sp["status"] = status if status else "ok"
    if attributes:
        attrs = sp.get("attributes")
        if not isinstance(attrs, dict):
            attrs = {}
            sp["attributes"] = attrs
        attrs.update(attributes)

    if was_open:
        # Opciona OTLP/HTTP JSON eksportacija: samostalna daemon nit,
        # fail-open i nikad ne blokira pozivaca.
        try:
            export_otlp(sp, wait=False)
        except Exception as exc:  # noqa: BLE001 - nikad ne podizi
            _log.warning("gama_otel.end_span export nije uspio: %s", exc)
    return sp


def emit_span(sp: Dict[str, Any]) -> bool:
    """Append span as a single JSON line to export_path().

    - GAMA_OTEL_DISABLED active -> no-op, return True (nothing is written).
    - creates parent directory if needed (best effort, mode 0o700).
    - file is opened in append mode; mode 600 is set best effort.
    - never raises an exception; on error returns False.
    """
    if _env_disabled():
        return True
    try:
        path = export_path()
        parent = os.path.dirname(os.path.abspath(path))
        if parent:
            try:
                os.makedirs(parent, mode=0o700, exist_ok=True)
            except OSError:
                pass
        line = json.dumps(sp, ensure_ascii=False, default=str)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        return True
    except Exception as exc:  # noqa: BLE001 - nikad ne podizi
        _log.warning("gama_otel.emit_span nije uspio: %s", exc)
        return False


@contextlib.contextmanager
def span(name: str, attributes: Optional[Dict[str, Any]] = None) -> Iterator[Dict[str, Any]]:
    """Context manager: yields span dict, on exit finishes and emits it.

    Emitting is skipped/does not raise: if emit fails, the error is
    swallowed (logged) and the context ends normally. If the body raises an exception,
    the span gets status='error' and the exception is propagated further.
    """
    sp = start_span(name, attributes=attributes)
    status = "ok"
    try:
        yield sp
    except BaseException:
        status = "error"
        raise
    finally:
        end_span(sp, status=status)
        try:
            emit_span(sp)
        except Exception as exc:  # noqa: BLE001 - emit nikad ne smije da prekine
            _log.warning("gama_otel.span emit nije uspio: %s", exc)


if __name__ == "__main__":  # pragma: no cover - rucni smoke
    with span("gama.otel.selftest", attributes={"kind": "smoke"}) as s:
        time.sleep(0.001)
        s["attributes"]["ok"] = True
    print(json.dumps({"emitted_to": export_path(), "disabled": _env_disabled()}))
