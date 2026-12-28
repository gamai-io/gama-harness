#!/usr/bin/env python3
"""OpenCode ``session.http.request`` hooks (stdlib only).

Each plugin is described by ``<plugins_root>/*/plugin.json`` and uses the
same ``hooks: [{"event": ..., "cmd": ...}]`` shape as :mod:`gama_hooks`.
Hooks receive one JSON event on stdin.  A response from the first hook that
returns one is used; hook failures are deliberately fail-open.
"""
from __future__ import annotations

import glob
import json
import os
import re
import shlex
import subprocess
import signal


EVENT = "session.http.request"
TIMEOUT_MAX = 10.0
MAX_OUTPUT = 10_000
MAX_PLUGINS = 50


def _safe_command(cmd):
    if isinstance(cmd, list):
        if not cmd or not all(isinstance(part, str) and part for part in cmd):
            raise ValueError("invalid command")
        return list(cmd)
    if not isinstance(cmd, str) or not cmd.strip():
        raise ValueError("invalid command")
    return shlex.split(cmd)


def _safe_relative(value):
    if not isinstance(value, str) or not value.strip():
        return False
    value = value.strip()
    if os.path.isabs(value) or value.startswith("\\\\"):
        return False
    if re.match(r"^[A-Za-z]:[\\/]", value):
        return False
    return ".." not in re.split(r"[\\/]+", value)


def _argv(cmd, plugin_dir):
    argv = _safe_command(cmd)
    if _safe_relative(argv[0]):
        candidate = os.path.join(plugin_dir, argv[0])
        if os.path.exists(candidate):
            argv[0] = candidate
    return argv


_SAFE_ENV_KEYS = {
    "PATH", "HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "LC_CTYPE", "TMPDIR", "TMP", "TEMP",
    "SYSTEMROOT", "COMSPEC", "PATHEXT", "WINDIR", "APPDATA", "LOCALAPPDATA",
    "NODE_EXTRA_CA_CERTS", "SSL_CERT_FILE", "SSL_CERT_DIR",
    "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE",
    "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY",
    "http_proxy", "https_proxy", "all_proxy", "no_proxy",
}
_SECRET_KEY_RE = re.compile(r"(?i)(TOKEN|SECRET|PASSW|PASSWORD|AUTH|API_?KEY|CREDENTIAL|COOKIE|PRIVATE)")


def _clean_env():
    # REVIEW_ENV_ALLOWLIST_V1: never leak API keys/tokens from the harness environment to plugins.
    out = {}
    for key, value in os.environ.items():
        if _SECRET_KEY_RE.search(str(key)):
            continue
        if key in _SAFE_ENV_KEYS:
            if "proxy" in key.lower() and "@" in str(value):
                continue  # proxy URL with embedded credentials
            out[key] = value
        elif key.startswith("XDG_"):
            out[key] = value
    return out


def _timeout(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        value = 5.0
    if value != value or value <= 0:
        value = 5.0
    return min(value, TIMEOUT_MAX)


def _hooks(plugins_root):
    result = []
    root = plugins_root or os.path.expanduser(os.environ.get("GAMA_PLUGINS_DIR", "~/.gamacode/plugins"))
    root = os.path.expanduser(root)
    try:
        paths = sorted(glob.glob(os.path.join(root, "*", "plugin.json")))
    except Exception:
        return result
    for path in paths[:MAX_PLUGINS]:
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception:
            continue
        if not isinstance(data, dict) or not isinstance(data.get("hooks"), list):
            continue
        plugin_dir = os.path.dirname(os.path.abspath(path))
        for hook in data["hooks"]:
            if isinstance(hook, dict) and hook.get("event") == EVENT:
                result.append((hook.get("cmd"), plugin_dir,
                               data.get("name", os.path.basename(plugin_dir))))
    return result


def _response(value):
    if not isinstance(value, dict):
        return None
    try:
        status = int(value.get("status", 200))
    except (TypeError, ValueError):
        return None
    headers = value.get("headers", {})
    if not isinstance(headers, dict):
        headers = {}
    return {"status": status, "headers": dict(headers), "body": value.get("body")}


def dispatch(url, method="POST", headers=None, body=None, sid="",
             plugins_root=None, timeout=5.0):
    """Dispatch an OpenCode HTTP request hook and return a fail-open report."""
    report = {"handled": False, "response": None, "errors": []}
    if os.environ.get("GAMA_HTTP_HOOKS") == "0":
        return report
    event = {"event": EVENT, "url": url, "method": method,
             "headers": headers if isinstance(headers, dict) else {},
             "body": body, "sid": sid}
    try:
        stdin_data = json.dumps(event, ensure_ascii=False, default=str)
    except Exception as exc:
        report["errors"].append("event nije JSON-serijalizabilan: %s" % exc)
        return report

    for cmd, plugin_dir, name in _hooks(plugins_root):
        _proc = None
        try:
            _proc = subprocess.Popen(_argv(cmd, plugin_dir), stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     text=True, cwd=plugin_dir, env=_clean_env(), shell=False,
                                     start_new_session=(os.name == "posix"))
            try:
                _stdout, _stderr = _proc.communicate(input=stdin_data, timeout=_timeout(timeout))
            except subprocess.TimeoutExpired:
                try:
                    if os.name == "posix":
                        os.killpg(_proc.pid, signal.SIGKILL)
                    else:
                        _proc.kill()
                except Exception:
                    pass
                try:
                    _proc.communicate(timeout=1)
                except Exception:
                    pass
                report["errors"].append("%s: timeout" % name)
                continue
            proc = subprocess.CompletedProcess(_proc.args, _proc.returncode, _stdout, _stderr)
        except Exception as exc:
            report["errors"].append("%s: %s" % (name, exc))
            continue
        if proc.returncode != 0:
            report["errors"].append("%s: rc=%d" % (name, proc.returncode))
        raw = (proc.stdout or "").strip()
        if len(raw.encode("utf-8", "replace")) > MAX_OUTPUT:
            report["errors"].append("%s: output too large" % name)
            continue
        try:
            data = json.loads(raw) if raw else None
        except (TypeError, ValueError) as exc:
            report["errors"].append("%s: invalid JSON (%s)" % (name, exc))
            continue
        if not isinstance(data, dict):
            continue
        response = data.get("response")
        if response is None and isinstance(data.get("event"), dict):
            response = data["event"].get("response")
        response = _response(response)
        if response is not None:
            report["handled"] = True
            report["response"] = response
            return report
    return report
