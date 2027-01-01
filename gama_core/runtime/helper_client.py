#!/usr/bin/env python3
"""Stdlib-only client for the GAMA root helper Unix socket.

Never raises on unavailable helper: returns {"ok": False, "err": "helper_unavailable"}.
"""
from __future__ import annotations

import json
import os
import socket
from typing import Any, Dict

DEFAULT_SOCKET = "/run/gama-helper/gama-helper.sock"
DEFAULT_TIMEOUT = 10.0
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
_UNAVAILABLE = {"ok": False, "err": "helper_unavailable"}


def socket_path() -> str:
    val = os.environ.get("GAMA_HELPER_SOCKET")
    return val if val else DEFAULT_SOCKET


def call(cmd: str, **params: Any) -> Dict[str, Any]:
    """Send one RPC request. ``timeout`` is a client-side keyword arg."""
    timeout = params.pop("timeout", DEFAULT_TIMEOUT)
    try:
        timeout = float(timeout)
    except (TypeError, ValueError):
        timeout = DEFAULT_TIMEOUT
    path = socket_path()
    if not path or not os.path.exists(path):
        return dict(_UNAVAILABLE)
    payload = {"cmd": cmd}
    payload.update(params)
    raw = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.settimeout(timeout)
        sock.connect(path)
        sock.sendall(raw)
        chunks = bytearray()
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                break
            chunks.extend(chunk)
            if len(chunks) > MAX_RESPONSE_BYTES:
                return dict(_UNAVAILABLE)
            if b"\n" in chunk:
                break
        line = bytes(chunks).split(b"\n", 1)[0]
        if not line:
            return dict(_UNAVAILABLE)
        resp = json.loads(line.decode("utf-8"))
        if not isinstance(resp, dict):
            return dict(_UNAVAILABLE)
        return resp
    except Exception:
        return dict(_UNAVAILABLE)
    finally:
        try:
            sock.close()
        except Exception:
            pass


def ping() -> Dict[str, Any]:
    return call("ping")


def available() -> bool:
    resp = ping()
    return bool(resp.get("ok"))


def restart_self() -> Dict[str, Any]:
    return call("restart_self")


def env_set(key: str, value: str) -> Dict[str, Any]:
    return call("env_set", key=key, value=value)


def run_code(code: str, timeout_s: float = 30.0, env: Dict[str, str] | None = None) -> Dict[str, Any]:
    client_timeout = max(10.0, float(timeout_s) + 5.0) if isinstance(timeout_s, (int, float)) else 35.0
    return call("run_code", code=code, timeout_s=timeout_s, env=env or {}, timeout=client_timeout)
