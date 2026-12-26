#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_sisters_bridge.py — OpenAI bridge for the sisters CLI (127.0.0.1:8810).
The prompt is sent via stdin or @file (never as a huge argv) to avoid E2BIG.
"""
import json
import os
import re
import subprocess
import tempfile
import time
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST = "127.0.0.1"
PORT = int(os.environ.get("SISTERS_PORT", "8810"))
WORK = os.environ.get("SISTERS_WORK", "/tmp/sisters_work")

_ENV_CACHE = None
_SISTER_NAMES = ("claude", "codex", "gemini", "antigravity", "qwen", "goose",
                 "crush", "aichat", "pi", "sgpt", "gptme", "cn")


def _read(p, d=""):
    try:
        with open(os.path.expanduser(p), encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return d


def _base_env():
    """LAZY_SECRETS_V1: load sister env/key files only on first request, never at import."""
    global _ENV_CACHE
    if _ENV_CACHE is not None:
        return dict(_ENV_CACHE)
    env = dict(os.environ)
    try:
        for line in open(os.path.expanduser("~/.gamacode/.gamacode_keys.env"), encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    except Exception:
        pass
    env.update({"NO_COLOR": "1", "TERM": "dumb", "CI": "1",
                "GEMINI_CLI_TRUST_WORKSPACE": "true"})
    env.setdefault("HOME", os.path.expanduser("~"))
    env.setdefault("PATH", "/usr/local/bin:/usr/bin:/bin:/usr/local/sbin:/usr/sbin:/sbin")
    _ENV_CACHE = env
    return dict(env)


def _sisters():
    """Return sister CLI specs with credentials resolved lazily at call time."""
    ali_host = _read("~/.gamacode/~/.gamacode/secrets/alibaba.host")
    ali_key = _read("~/.gamacode/~/.gamacode/secrets/alibaba.key")
    ali_base = ("https://%s/compatible-mode/v1" % ali_host) if ali_host else ""
    litellm_key = _read("~/.gamacode/~/.gamacode/secrets/litellm.key")
    deepseek_key = _read("~/.gamacode/~/.gamacode/secrets/deepseek.key")
    return {
        "claude":   {"argv": ["claude", "-p"], "stdin": True, "t": 120,
                     "env": {"CLAUDE_CONFIG_DIR": "~/.gamacode/sister_config"}},
        "codex":    {"argv": ["codex", "exec", "--skip-git-repo-check"], "stdin": True, "t": 180,
                     "env": {"LITELLM_API_KEY": litellm_key}},
        "gemini":   {"http": {"url": "http://127.0.0.1:4000/v1/chat/completions", "model": "vertex", "key": litellm_key}, "t": 120},
        "antigravity": {"argv": ["agy", "-p", "{p}", "--mode", "plan"], "stdin": False, "t": 180},
        "qwen":     {"argv": ["qwen", "--auth-type", "openai", "--safe-mode"], "stdin": True, "t": 120,
                     "fresh_cwd": True,
                     "env": {"OPENAI_API_KEY": ali_key, "OPENAI_BASE_URL": ali_base,
                             "OPENAI_MODEL": "qwen3.8-flash"}},
        "goose":    {"argv": ["goose", "run", "-q", "--no-session", "-i", "-"], "stdin": True, "t": 120,
                     "env": {"GOOSE_PROVIDER": "openai", "OPENAI_HOST": "http://127.0.0.1:4000",
                             "OPENAI_BASE_PATH": "v1/chat/completions",
                             "OPENAI_API_KEY": litellm_key, "GOOSE_MODEL": "deepseek"}},
        "crush":    {"argv": ["crush", "run"], "stdin": True, "t": 180},
        "aichat":   {"argv": ["aichat"], "stdin": True, "t": 120},
        "pi":       {"argv": ["pi", "--provider", "deepseek", "--model", "deepseek-flash", "{file}"],
                     "file": True, "t": 120, "env": {"DEEPSEEK_API_KEY": deepseek_key}},
        "sgpt":     {"argv": ["sgpt"], "stdin": True, "t": 120},
        "gptme":    {"argv": ["gptme", "-n", "--output-format", "text", "-t", "none"],
                     "stdin": True, "t": 150, "clean": True,
                     "env": {"DEEPSEEK_API_KEY": deepseek_key, "OPENAI_API_KEY": deepseek_key}},
        "cn":       {"argv": ["cn", "-p"], "stdin": True, "t": 120},
    }


MODEL_INFO = {k: {"id": k, "object": "model", "owned_by": "cli-sister",
                  "name": k.capitalize() + " (CLI)"} for k in _SISTER_NAMES}


def build_prompt(messages):
    parts = []
    for m in messages:
        role = m.get("role", "user")
        c = m.get("content", "")
        if isinstance(c, list):
            c = " ".join(x.get("text", "") if isinstance(x, dict) else str(x) for x in c)
        parts.append("%s: %s" % (role, c))
    return "\n".join(parts).strip()


def _http_sister(spec, prompt):
    h = spec["http"]
    body = json.dumps({"model": h["model"],
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(
        h["url"], data=body, method="POST",
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + h.get("key", "")})
    try:
        with urllib.request.urlopen(req, timeout=spec.get("t", 120)) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
        txt = d.get("choices", [{}])[0].get("message", {}).get("content", "")
        return txt.strip(), 0
    except Exception as e:  # noqa: BLE001
        return "[http error: %s]" % e, 1


def run_sister(name, prompt):
    spec = _sisters()[name]
    if spec.get("http"):
        return _http_sister(spec, prompt)

    os.makedirs(WORK, exist_ok=True)
    env = _base_env()
    for k, v in (spec.get("env") or {}).items():
        if v is None:
            env.pop(k, None)
        else:
            env[k] = v
    cwd = WORK
    if spec.get("fresh_cwd"):
        cwd = tempfile.mkdtemp(prefix=name + "_", dir=WORK)

    pf = None
    if spec.get("file"):
        fd, pf = tempfile.mkstemp(prefix=name + "_", suffix=".txt", dir=WORK)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(prompt)
        argv = [a.replace("{file}", pf) for a in spec["argv"]]
        stdin = None
    elif spec.get("stdin"):
        argv = list(spec["argv"])
        stdin = prompt
    else:
        argv = [a.replace("{p}", prompt) for a in spec["argv"]]
        stdin = None

    try:
        pr = subprocess.run(
            argv, input=(stdin.encode() if stdin is not None else None),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            cwd=cwd, env=env, timeout=spec.get("t", 120))
        out = pr.stdout.decode("utf-8", "replace").strip()
        err = pr.stderr.decode("utf-8", "replace").strip()
        if not out and err:
            out = err
        if spec.get("clean"):
            out = re.sub(r"\x1b\[[0-9;]*m", "", out)
            lines = [ln for ln in out.splitlines()
                     if not re.match(r"^\s*(·|Warning:|⚠|Using model:|Using logdir:|Using workspace:)", ln)]
            out = "\n".join(lines).strip() or out
        return out, pr.returncode
    except subprocess.TimeoutExpired:
        return "[timeout %ss]" % spec.get("t", 120), 124
    except FileNotFoundError:
        return "[%s nije instaliran]" % name, 127
    except Exception as e:  # noqa: BLE001
        return "[error: %s]" % e, 1
    finally:
        if pf:
            try:
                os.remove(pf)
            except Exception:
                pass


class H(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path.startswith("/v1/models"):
            self._send(200, {"object": "list", "data": list(MODEL_INFO.values())})
        elif self.path.startswith("/health"):
            self._send(200, {"ok": True, "sisters": list(_sisters())})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        if not self.path.startswith("/v1/chat/completions"):
            self._send(404, {"error": "not found"})
            return
        n = int(self.headers.get("Content-Length", "0") or 0)
        try:
            req = json.loads(self.rfile.read(n) or b"{}")
        except Exception:  # noqa: BLE001
            req = {}
        model = (req.get("model") or "claude").split("/")[-1]
        if model not in _sisters():
            self._send(400, {"error": {"message": "unknown model %s" % model,
                                       "type": "invalid_request_error"}})
            return
        prompt = build_prompt(req.get("messages", []))
        text, rc = run_sister(model, prompt)
        rid = "chatcmpl-" + uuid.uuid4().hex
        now = int(time.time())
        if req.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            ch = {"id": rid, "object": "chat.completion.chunk", "created": now,
                  "model": model, "choices": [{"index": 0, "delta": {"role": "assistant",
                  "content": text}, "finish_reason": None}]}
            self.wfile.write(("data: " + json.dumps(ch, ensure_ascii=False) + "\n\n").encode())
            fin = {"id": rid, "object": "chat.completion.chunk", "created": now,
                   "model": model, "choices": [{"index": 0, "delta": {},
                   "finish_reason": "stop"}]}
            self.wfile.write(("data: " + json.dumps(fin, ensure_ascii=False) + "\n\n").encode())
            self.wfile.write(b"data: [DONE]\n\n")
            return
        self._send(200, {
            "id": rid, "object": "chat.completion", "created": now, "model": model,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": text},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": max(1, len(prompt) // 4),
                      "completion_tokens": max(1, len(text) // 4),
                      "total_tokens": max(2, (len(prompt) + len(text)) // 4)},
            "x_cli_rc": rc,
        })

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    os.makedirs(WORK, exist_ok=True)
    srv = ThreadingHTTPServer((HOST, PORT), H)
    print("sisters bridge on %s:%s" % (HOST, PORT), flush=True)
    srv.serve_forever()
