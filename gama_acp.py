#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GAMA ACP (Agent Client Protocol) server — F2: transport + images + permission gate.

JSON-RPC 2.0 over stdio, newline-delimited, protocolVersion 1.
No own agent loop: each session/prompt = POST /chat_stream (SSE delta/tool
events) with fallback to POST /chat (+ GET /stream) when the server does not support SSE.
session/load replays history from harness GET /session?sid= (if available).

F2 adds:
  - image parts in the prompt -> /tmp/gama_acp/img-<id>.<ext> -> harness vision/ocr tool
  - session/list (active sessions from _acp_sessions.json)
  - session/load ({ok:true} or -32602)
  - session/request_permission (fail-closed for sensitive actions, 30 s timeout)

Run:         python3 gama_acp.py            (stdio)
             python3 gama_acp.py --selftest (CI: initialize and print result)
Env:         GAMA_HARNESS_URL (default http://127.0.0.1:7125)
             GAMA_HARNESS_TOKEN (fallback: /etc/gama-harness.env)
             GAMA_ACP_CHAT_TIMEOUT (default 900)
             GAMA_ACP_CHUNK (default 64)
             GAMA_ACP_IMG_DIR (default /tmp/gama_acp)
             GAMA_ACP_PERM_TIMEOUT (default 30)
             GAMA_ACP_SSE (default 1; 0 = skip /chat_stream and use /chat)
             GAMA_ACP_HIST_TIMEOUT (default 8)
Secrets are never logged.
"""
import base64
import io
import json
import mimetypes
import os
import re
import sys
import threading
import time
import uuid
import http.client
import socket
from urllib.parse import urlparse, quote

PROTOCOL_VERSION = 1


def _pkg_version():
    """VERSION_SYNC_V1: installed CLI version must match package metadata (no stale literal)."""
    try:
        from importlib.metadata import version as _pv
        _v = str(_pv("gama-harness") or "").strip()
        if _v:
            return _v
    except Exception:
        pass
    _here = os.path.dirname(os.path.abspath(__file__))
    for _p in (os.path.join(_here, "VERSION"),
               os.path.join(_here, "..", "share", "gama-harness", "VERSION"),
               os.path.join(os.path.dirname(_here), "share", "gama-harness", "VERSION")):
        try:
            _v = open(_p, encoding="utf-8").read().strip()
            if _v:
                return _v
        except Exception:
            pass
    return "unknown"


ACP_VERSION = _pkg_version()
USAGE = """gama-acp %s — GAMA Harness ACP server (JSON-RPC 2.0, stdio)

Koristenje: gama_acp.py [opcije]

  (bez opcija)  pokreni ACP server na stdin/stdout (newline-delimited JSON-RPC)
  --selftest    izvrsi initialize i ispisi JSON rezultat (CI)
  -h, --help    prikazi ovu pomoc
  -V, --version prikazi verziju

Metode: initialize, session/new, session/list, session/load,
        session/prompt, session/cancel (notifikacija)

Env: GAMA_HARNESS_URL (default http://127.0.0.1:7125)
     GAMA_HARNESS_TOKEN (fallback: /etc/gama-harness.env)
     GAMA_ACP_CHAT_TIMEOUT (default 900), GAMA_ACP_CHUNK (default 64)
     GAMA_ACP_IMG_DIR (default /tmp/gama_acp), GAMA_ACP_PERM_TIMEOUT (default 30)
     GAMA_ACP_SSE (default 1; 0 = /chat bez /chat_stream)
     GAMA_ACP_INSECURE_TLS=1 (dozvoli self-signed TLS u labu)
""" % ACP_VERSION
HARNESS_URL = (os.environ.get("GAMA_HARNESS_URL") or "http://127.0.0.1:7125").rstrip("/")
CHAT_TIMEOUT = float(os.environ.get("GAMA_ACP_CHAT_TIMEOUT") or 900)
HIST_TIMEOUT = float(os.environ.get("GAMA_ACP_HIST_TIMEOUT") or 8)
CHUNK = max(16, int(os.environ.get("GAMA_ACP_CHUNK") or 64))
IMG_DIR = os.environ.get("GAMA_ACP_IMG_DIR") or "/tmp/gama_acp"
PERM_TIMEOUT = float(os.environ.get("GAMA_ACP_PERM_TIMEOUT") or 30)
MAX_IMG_BYTES = int(os.environ.get("GAMA_ACP_MAX_IMG") or 12 * 1024 * 1024)
HERE = os.path.dirname(os.path.abspath(__file__))
SESS_FILE = os.path.join(HERE, "_acp_sessions.json")

RISK_RE = re.compile(r"(posalji|poslati|mail|wa_send|obrisi|izbrisi|\bdrop\b|rm\s+-rf|restart)", re.I)
DOC_MIME = ("application/pdf", "image/tiff", "image/tif", "image/bmp")

_LOG_LOCK = threading.Lock()


def log(msg):
    try:
        with _LOG_LOCK:
            sys.stderr.write("[acp] %s\n" % msg)
            sys.stderr.flush()
    except Exception:
        pass


def _load_token():
    tok = os.environ.get("GAMA_HARNESS_TOKEN") or ""
    if tok:
        return tok.strip()
    try:
        with open("/etc/gama-harness.env", "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if line.startswith("export "):
                    line = line[7:].strip()
                if line.startswith("GAMA_HARNESS_TOKEN="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    except Exception:
        pass
    return ""


_TOKEN_CACHE = None


def _token():
    """LAZY_SECRETS_V1: token is read on first use, not at import time."""
    global _TOKEN_CACHE
    if _TOKEN_CACHE is None:
        _TOKEN_CACHE = _load_token()
    return _TOKEN_CACHE


def _acp_ssl_context():
    """ACP_TLS_VERIFY_V1 (2026-12-15, deep audit): TLS is verified by default (previously always
    _create_unverified_context). Self-signed lab can explicitly set GAMA_ACP_INSECURE_TLS=1."""
    import ssl
    if str(os.environ.get("GAMA_ACP_INSECURE_TLS", "0")).strip().lower() in ("1", "true", "on", "yes"):
        return ssl._create_unverified_context()
    return ssl.create_default_context()


# ---------------------------------------------------------------- JSON-RPC io
class Out(object):
    def __init__(self, stream):
        self.stream = stream
        self.lock = threading.Lock()

    def send(self, obj):
        line = json.dumps(obj, ensure_ascii=False)
        with self.lock:
            try:
                self.stream.write(line + "\n")
                self.stream.flush()
            except Exception:
                pass

    def result(self, rid, res, meta=None):
        o = {"jsonrpc": "2.0", "id": rid, "result": res}
        if meta:
            o["_meta"] = meta
        self.send(o)

    def error(self, rid, code, message, data=None):
        e = {"code": code, "message": message}
        if data is not None:
            e["data"] = data
        self.send({"jsonrpc": "2.0", "id": rid, "error": e})

    def notify(self, method, params):
        self.send({"jsonrpc": "2.0", "method": method, "params": params})


OUT = Out(sys.stdout)

SESSIONS = {}
SESS_LOCK = threading.Lock()


def _claim_prompt(session):
    """ACP_PROMPT_CLAIM_V1 (2026-12-15, deep audit): atomic busy claim; prevent two
    parallel prompt processing for the same sid (previously: check busy then thread start race)."""
    try:
        with SESS_LOCK:
            if not isinstance(session, dict) or session.get("busy"):
                return False
            session["busy"] = True
            session["cancelled"] = False
            return True
    except Exception:
        return False


def _release_prompt(session):
    try:
        with SESS_LOCK:
            if isinstance(session, dict):
                session["busy"] = False
    except Exception:
        pass


def _quota_exhausted(data):
    """Return true for provider/harness quota, rate-limit, or budget failures."""
    if not isinstance(data, dict):
        return False
    code = data.get("code")
    if code == 429 or str(code).strip() == "429":
        return True
    status = data.get("status")
    if status == 429 or str(status).strip() == "429":
        return True
    needles = ("quota", "rate limit", "rate-limit", "ratelimit", "budget exceeded",
               "token-cost budget exceeded", "token cost budget exceeded")
    for key in ("err", "error", "message", "reason", "detail", "type"):
        value = data.get(key)
        if isinstance(value, dict):
            if _quota_exhausted(value):
                return True
        elif isinstance(value, str):
            text = value.lower()
            if any(needle in text for needle in needles) or "429" in text:
                return True
    return False


def _quota_error_data(code):
    # Do not echo provider responses: they can contain prompts, tokens, or URLs.
    return {"http": code, "reason": "quota_exhausted"}


def _is_cancelled(session):
    try:
        with SESS_LOCK:
            return bool(isinstance(session, dict) and session.get("cancelled"))
    except Exception:
        return False

# id -> {"ev": Event, "resp": dict|None} za odgovore klijenta na session/request_permission
PENDING = {}
PERM_LOCK = threading.Lock()


def _persist_sessions():
    try:
        _merged = {}
        for _r in _disk_sessions():
            if isinstance(_r, dict) and _r.get("sid"):
                _merged[_r["sid"]] = _r
        with SESS_LOCK:
            for s in SESSIONS.values():
                _merged[s["sid"]] = {"sid": s["sid"], "cwd": s.get("cwd"), "busy": bool(s.get("busy")),
                                     "cancelled": bool(s.get("cancelled")), "created": s.get("created")}
        items = list(_merged.values())[-200:]
        tmp = "%s.%d.%s.tmp" % (SESS_FILE, os.getpid(), os.urandom(4).hex())
        _fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(_fd, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False)
        os.replace(tmp, SESS_FILE)
    except Exception:
        try:
            if 'tmp' in locals() and os.path.exists(tmp):
                os.remove(tmp)
        except Exception:
            pass


def _disk_sessions():
    try:
        with open(SESS_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except Exception:
        return []


def _all_session_records():
    """Merge memory and _acp_sessions.json (memory takes priority)."""
    recs = {}
    for r in _disk_sessions():
        if isinstance(r, dict) and r.get("sid"):
            recs[r["sid"]] = r
    with SESS_LOCK:
        for s in SESSIONS.values():
            recs[s["sid"]] = {"sid": s["sid"], "cwd": s.get("cwd"),
                              "created": s.get("created") or int(time.time())}
    return sorted(recs.values(), key=lambda r: int(r.get("created") or 0), reverse=True)


def _session_record(sid):
    if not isinstance(sid, str) or not sid:
        return None
    with SESS_LOCK:
        s = SESSIONS.get(sid)
    if s:
        return {"sid": s["sid"], "cwd": s.get("cwd"), "created": s.get("created")}
    for r in _disk_sessions():
        if isinstance(r, dict) and r.get("sid") == sid:
            return r
    return None


# ---------------------------------------------------------------- harness http
def _hostport(path):
    u = urlparse(HARNESS_URL)
    host = u.hostname or "127.0.0.1"
    port = u.port or (443 if u.scheme == "https" else 80)
    base = u.path or ""
    return host, port, base + path, (u.scheme == "https")


def harness_post(path, payload, timeout=None):
    import ssl
    host, port, full, https = _hostport(path)
    conn = (http.client.HTTPSConnection(host, port, timeout=timeout or CHAT_TIMEOUT,
                                        context=_acp_ssl_context())
            if https else http.client.HTTPConnection(host, port, timeout=timeout or CHAT_TIMEOUT))
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json; charset=utf-8",
               "X-Token": _token(), "X-Gama-Source": "acp"}
    try:
        conn.request("POST", full, body=body, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        code = resp.status
        try:
            data = json.loads(raw.decode("utf-8", "replace") or "{}")
        except Exception:
            data = {"ok": False, "err": "bad json from harness", "raw": raw[:400].decode("utf-8", "replace")}
        return code, data
    except Exception as e:
        return 0, {"ok": False, "err": "harness unreachable: %s" % type(e).__name__}
    finally:
        try:
            conn.close()
        except Exception:
            pass


def _chat(prompt, sid, timeout=None):
    """Single POST /chat to harness. Returns (http_code, data). Separate function for mocking."""
    return harness_post("/chat", {"text": prompt, "sid": sid, "source": "acp"},
                        timeout=timeout or CHAT_TIMEOUT)


def _chat_stream(prompt, sid, on_event=None, timeout=None):
    """POST /chat_stream (SSE) to harness. Returns (used, http_code, data).

    used=True  -> SSE was delivered; data is the final meta/say (done/result_meta).
    used=False -> server did not return SSE (non-SSE response, empty stream, or connection
                  dropped before the first event); caller then falls back to /chat.
    on_event receives each SSE event as a dict with "type" = SSE event name
    (delta/replace/tool_use/tool_result/result_meta/done/error/...).
    """
    import ssl
    host, port, full, https = _hostport("/chat_stream")
    conn = None
    acc = []
    state = {"say": None, "meta": {}, "err": None, "events": 0}

    def dispatch(ev_name, data_lines):
        if not data_lines:
            return
        raw = "\n".join(data_lines).strip()
        if not raw or raw == "[DONE]":
            return
        try:
            obj = json.loads(raw)
        except Exception:
            return
        if not isinstance(obj, dict):
            return
        t = ev_name or str(obj.get("type") or "")
        ev = dict(obj)
        ev["type"] = t
        state["events"] += 1
        if t == "delta":
            tx = str(ev.get("text") or "")
            if tx:
                acc.append(tx)
        elif t == "replace":
            state["say"] = str(ev.get("text") or "")
        elif t == "result_meta":
            state["meta"].update(obj)
        elif t == "done":
            state["meta"].update(obj)
            if "say" in obj:
                state["say"] = str(obj.get("say") or "")
        elif t == "error":
            state["err"] = str(ev.get("err") or ev.get("error") or "stream error")
        if on_event is not None:
            try:
                on_event(ev)
            except Exception as e:
                log("stream on_event: %s" % type(e).__name__)

    body = json.dumps({"text": prompt, "sid": sid, "source": "acp"},
                      ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json; charset=utf-8",
               "Accept": "text/event-stream",
               "X-Token": _token(), "X-Gama-Source": "acp"}
    try:
        conn = (http.client.HTTPSConnection(host, port, timeout=timeout or CHAT_TIMEOUT,
                                            context=_acp_ssl_context())
                if https else http.client.HTTPConnection(host, port, timeout=timeout or CHAT_TIMEOUT))
        conn.request("POST", full, body=body, headers=headers)
        resp = conn.getresponse()
        code = resp.status
        ctype = str(resp.getheader("Content-Type") or "").lower()
        if code != 200 or "text/event-stream" not in ctype:
            raw = resp.read(65536)
            try:
                data = json.loads(raw.decode("utf-8", "replace") or "{}")
            except Exception:
                data = {"ok": False, "err": "non-sse HTTP %s" % code,
                        "raw": raw[:300].decode("utf-8", "replace")}
            if not isinstance(data, dict):
                data = {"ok": False, "err": "non-sse HTTP %s" % code}
            data.setdefault("ok", False)
            data["_non_sse"] = True
            return False, code, data
        ev_name = ""
        data_lines = []
        while True:
            raw_line = resp.readline()
            if not raw_line:
                break
            line = raw_line.decode("utf-8", "replace").rstrip("\r\n")
            if line == "":
                if data_lines:
                    dispatch(ev_name, data_lines)
                ev_name = ""
                data_lines = []
                continue
            if line.startswith(":"):
                continue
            if line.startswith("event:"):
                ev_name = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].lstrip(" "))
        if data_lines:
            dispatch(ev_name, data_lines)
        if state["events"] == 0:
            return False, code, {"ok": False, "err": "sse bez dogadjaja"}
        data = dict(state["meta"])
        if state["say"] is not None:
            data["say"] = state["say"]
        elif "say" not in data:
            data["say"] = "".join(acc)
        if state["err"]:
            data.setdefault("err", state["err"])
            if "ok" not in data:
                data["ok"] = False
        data.setdefault("ok", True)
        data["events"] = state["events"]
        return True, code, data
    except Exception as e:
        if state["events"] > 0:
            data = dict(state["meta"])
            data.setdefault("say", state["say"] if state["say"] is not None else "".join(acc))
            data["ok"] = False
            data["err"] = "stream prekinut: %s" % type(e).__name__
            return True, 200, data
        return False, 0, {"ok": False, "err": "chat_stream nedostupan: %s" % type(e).__name__}
    finally:
        try:
            if conn is not None:
                conn.close()
        except Exception:
            pass


def harness_get(path, timeout=15):
    """GET na harness (npr. /session?sid=...). Vraca (http_code, data); nikad ne baca."""
    import ssl
    host, port, full, https = _hostport(path)
    conn = (http.client.HTTPSConnection(host, port, timeout=timeout,
                                        context=_acp_ssl_context())
            if https else http.client.HTTPConnection(host, port, timeout=timeout))
    headers = {"Accept": "application/json", "X-Token": _token(), "X-Gama-Source": "acp"}
    try:
        conn.request("GET", full, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        code = resp.status
        try:
            data = json.loads(raw.decode("utf-8", "replace") or "{}")
        except Exception:
            data = {"ok": False, "err": "bad json from harness",
                    "raw": raw[:400].decode("utf-8", "replace")}
        return code, data
    except Exception as e:
        return 0, {"ok": False, "err": "harness unreachable: %s" % type(e).__name__}
    finally:
        try:
            conn.close()
        except Exception:
            pass


def harness_stop(sid):
    import ssl
    host, port, full, https = _hostport("/stop?sid=" + quote(sid, safe=""))
    conn = (http.client.HTTPSConnection(host, port, timeout=15,
                                        context=_acp_ssl_context())
            if https else http.client.HTTPConnection(host, port, timeout=15))
    try:
        conn.request("POST", full, body=b"{}", headers={"X-Token": _token(), "Content-Type": "application/json"})
        resp = conn.getresponse()
        resp.read()
        return resp.status == 200
    except Exception:
        return False
    finally:
        try:
            conn.close()
        except Exception:
            pass


def harness_tool(name, args, timeout=180):
    """Call harness tool via /mcp/call and return (ok, result_dict, via)."""
    code, data = harness_post("/mcp/call", {"name": name, "arguments": args}, timeout=timeout)
    if code == 0 or not isinstance(data, dict):
        return False, {"ok": False, "err": (data or {}).get("err") or "http %s" % code}, "http"
    wrapped = data.get("result") if isinstance(data.get("result"), dict) else None
    res = wrapped if wrapped is not None else data
    ok = bool(res.get("ok")) and bool(data.get("ok", True)) and code == 200
    via = data.get("via") or res.get("via") or "harness"
    return ok, res, via


class StreamReader(object):
    """Scoped /stream subscriber. Opened SYNCHRONOUSLY (headers) before the POST."""

    def __init__(self, sid, on_event):
        self.sid = sid
        self.on_event = on_event
        self.conn = None
        self.resp = None
        self.thread = None
        self.stop = threading.Event()
        self.ready = False

    def start(self):
        import ssl
        # ACP_STREAM_NO_TOKEN_URL_V1 (2026-12-15, deep audit): master token vise ne ide u URL;
        # harness /stream prihvata X-Token header (i ticket). Header ne curi u access logove.
        host, port, full, https = _hostport("/stream?sid=" + quote(self.sid, safe=""))
        try:
            self.conn = (http.client.HTTPSConnection(host, port, timeout=900,
                                                     context=_acp_ssl_context())
                         if https else http.client.HTTPConnection(host, port, timeout=900))
            self.conn.request("GET", full, headers={"Accept": "text/event-stream", "X-Token": _token()})
            self.resp = self.conn.getresponse()
            if self.resp.status != 200:
                log("stream ne radi: HTTP %s" % self.resp.status)
                self.close()
                return False
            self.ready = True
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()
            return True
        except Exception as e:
            log("stream greska: %s" % type(e).__name__)
            self.close()
            return False

    def _run(self):
        try:
            while not self.stop.is_set():
                line = self.resp.readline()
                if not line:
                    break
                line = line.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                try:
                    ev = json.loads(line[5:].strip())
                except Exception:
                    continue
                try:
                    self.on_event(ev)
                except Exception as e:
                    log("on_event: %s" % type(e).__name__)
        except Exception:
            pass

    def close(self):
        """Do not block: socket shutdown makes readline() return."""
        self.stop.set()
        sock = None
        try:
            sock = self.conn.sock
        except Exception:
            sock = None
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except Exception:
                pass
            try:
                sock.close()
            except Exception:
                pass


# ---------------------------------------------------------------- prompt parts
_TRANSLIT = str.maketrans({"š": "s", "đ": "d", "č": "c", "ć": "c", "ž": "z",
                           "Š": "s", "Đ": "d", "Č": "c", "Ć": "c", "Ž": "z"})


def _ascii(s):
    return (s or "").translate(_TRANSLIT)


def risk_match(text):
    """Return the matched sensitive token or '' (fail-closed gate)."""
    m = RISK_RE.search(_ascii(text or ""))
    return m.group(1) if m else ""


def prompt_parts(params):
    """Return (text, images[]). images: [{data, mimeType}] (base64 string)."""
    parts = params.get("prompt")
    if isinstance(parts, str):
        return parts, []
    if not isinstance(parts, list):
        return None, []
    texts, images = [], []
    for p in parts:
        if not isinstance(p, dict):
            continue
        t = p.get("type")
        if t == "text" and isinstance(p.get("text"), str):
            texts.append(p["text"])
        elif t == "image":
            data = p.get("data") or p.get("base64") or p.get("blob") or ""
            if isinstance(data, str) and data.strip():
                images.append({"data": data, "mimeType": str(p.get("mimeType") or p.get("mime_type") or "image/png")})
    text = "\n".join(texts) if texts else None
    if text is None and images:
        text = ""
    return text, images


def _save_image(part):
    """Save base64 image/document to IMG_DIR. Return (path, mime, err)."""
    mime = (part.get("mimeType") or "image/png").split(";")[0].strip() or "image/png"
    data = part.get("data") or ""
    try:
        raw = base64.b64decode(data, validate=False)
    except Exception:
        return None, mime, "neispravan base64"
    if not raw:
        return None, mime, "prazna slika"
    if len(raw) > MAX_IMG_BYTES:
        return None, mime, "prevelika slika (>%d B)" % MAX_IMG_BYTES
    ext = mimetypes.guess_extension(mime) or ".png"
    if ext == ".jpe":
        ext = ".jpg"
    try:
        os.makedirs(IMG_DIR, exist_ok=True)
        path = os.path.join(IMG_DIR, "img-%s%s" % (uuid.uuid4().hex[:16], ext))
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
        return path, mime, ""
    except Exception as e:
        return None, mime, "upis greska: %s" % type(e).__name__


def _vision_text(path):
    ok, res, via = harness_tool("vision", {
        "path": path,
        "prompt": "Opisi detaljno sta vidis na slici na bosanskom jeziku. Ako ima teksta, prenesi ga tacno.",
    }, timeout=180)
    txt = str(res.get("opis") or res.get("text") or res.get("say") or "").strip()
    return (ok and bool(txt)), txt, via, str(res.get("err") or "")


def _ocr_text(path):
    ok, res, via = harness_tool("ocr", {"image": path, "lang": "bos+eng"}, timeout=120)
    txt = str(res.get("text") or res.get("say") or "").strip()
    return (ok and bool(txt)), txt, via, str(res.get("err") or "")


def describe_image(path, mime):
    """Dokument -> OCR prvo (fallback vision); slika -> vision (fallback OCR)."""
    is_doc = mime in DOC_MIME
    if is_doc:
        ok, txt, via, err = _ocr_text(path)
        if not ok:
            ok2, txt2, via2, err2 = _vision_text(path)
            if ok2:
                return True, txt2, "vision(ocr-fallback)", ""
            return False, "", via or via2, err or err2 or "ocr/vision nedostupni"
        return True, txt, via, ""
    ok, txt, via, err = _vision_text(path)
    if ok:
        return True, txt, via, ""
    ok2, txt2, via2, err2 = _ocr_text(path)
    if ok2:
        return True, txt2, "ocr(vision-fallback)", ""
    return False, "", via or via2, err or err2 or "vision/ocr nedostupni"


def prepare_images(images):
    """Save + describe all images. Return (prefix_text, meta_list)."""
    blocks, metas = [], []
    for i, part in enumerate(images, 1):
        path, mime, err = _save_image(part)
        rec = {"path": path or "", "mimeType": mime, "ok": False, "via": "", "chars": 0}
        if path:
            ok, txt, via, derr = describe_image(path, mime)
            rec.update({"ok": ok, "via": via, "chars": len(txt)})
            if ok:
                blocks.append("[SLIKA %d] %s\nOpis slike: %s" % (i, path, txt))
            else:
                rec["err"] = derr[:200]
                blocks.append("[SLIKA %d] %s\n(Slika nije mogla biti analizirana: %s)" % (i, path, derr[:120]))
        else:
            rec["err"] = err
            blocks.append("[SLIKA %d]\n(Slika nije primljena: %s)" % (i, err))
        metas.append(rec)
        log("image %d mime=%s ok=%s via=%s path=%s" % (i, mime, rec["ok"], rec["via"], path or "-"))
    return "\n\n".join(blocks), metas


# ---------------------------------------------------------------- permission
def _perm_allowed(resp):
    if not isinstance(resp, dict):
        return False
    if resp.get("error"):
        return False
    r = resp.get("result") if "result" in resp else resp
    if not isinstance(r, dict):
        return False
    if r.get("allow") is True:
        return True
    outcome = r.get("outcome")
    if isinstance(outcome, dict):
        kind = str(outcome.get("outcome") or "")
        oid = str(outcome.get("optionId") or outcome.get("option_id") or "")
    else:
        kind = str(outcome or "")
        oid = str(r.get("optionId") or "")
    if kind in ("allow", "approved", "allow_once", "allow_always"):
        return True
    if kind == "selected" and oid.lower().startswith("allow"):
        return True
    return False


def request_permission(session, text, risk):
    """Ask the client for approval. Return (allowed, outcome, ms, perm_id)."""
    pid = "perm_" + uuid.uuid4().hex[:12]
    tool_id = "tc_" + uuid.uuid4().hex[:12]
    slot = {"ev": threading.Event(), "resp": None}
    with PERM_LOCK:
        PENDING[pid] = slot
    OUT.send({
        "jsonrpc": "2.0", "id": pid, "method": "session/request_permission",
        "params": {
            "sessionId": session["sid"],
            "toolCall": {
                "toolCallId": tool_id,
                "title": "GAMA: akcija trazi odobrenje (%s)" % risk,
                "kind": "execute",
                "status": "pending",
                "content": [{"type": "text", "text": str(text)[:400]}],
                "rawInput": {"text": str(text)[:400], "risk": risk},
            },
            "options": [
                {"optionId": "allow_once", "name": "Dozvoli", "kind": "allow_once"},
                {"optionId": "allow_always", "name": "Dozvoli uvijek", "kind": "allow_always"},
                {"optionId": "reject_once", "name": "Odbij", "kind": "reject_once"},
                {"optionId": "reject_always", "name": "Odbij uvijek", "kind": "reject_always"},
            ],
        },
    })
    t0 = time.time()
    outcome = "timeout"
    while time.time() - t0 < PERM_TIMEOUT:
        if slot["ev"].wait(0.05):
            break
        if session.get("cancelled"):
            outcome = "cancelled"
            break
    with PERM_LOCK:
        PENDING.pop(pid, None)
    ms = int((time.time() - t0) * 1000)
    if session.get("cancelled"):
        return False, "cancelled", ms, pid
    if slot["ev"].is_set():
        allowed = _perm_allowed(slot["resp"])
        return allowed, ("allow" if allowed else "deny"), ms, pid
    return False, outcome, ms, pid


def resolve_permission(msg):
    """Client response to session/request_permission (no 'method')."""
    rid = msg.get("id")
    with PERM_LOCK:
        slot = PENDING.get(rid)
        if slot is None:
            slot = PENDING.get(str(rid))
    if slot is None:
        log("permission: nepoznat id (ignorisano)")
        return
    slot["resp"] = msg
    slot["ev"].set()


# ---------------------------------------------------------------- tool updates (ACP)
TOOL_KIND = {
    "bash": "execute", "shell": "execute", "run": "execute", "exec": "execute",
    "gamashell": "execute", "sandbox_shell": "execute", "terminal": "execute",
    "read": "read", "read_file": "read", "write": "edit", "write_file": "edit",
    "edit": "edit", "edit_file": "edit", "patch": "edit", "apply_patch": "edit",
    "glob": "search", "grep": "search", "find": "search", "list": "search",
    "ls": "search", "websearch": "search", "web_search": "search",
    "webfetch": "fetch", "web_fetch": "fetch", "fetch": "fetch",
    "think": "think",
}


def _tool_kind(name):
    return TOOL_KIND.get(str(name or "").strip().lower(), "other")


def _emit_tool_call(sid, ev, tool_ids):
    """SSE tool_use -> ACP session/update tool_call (in_progress)."""
    name = str(ev.get("name") or ev.get("tool") or ev.get("tool_name") or "").strip()
    tid = ev.get("id")
    if tid is None or str(tid).strip() == "":
        tool_ids["seq"] = int(tool_ids.get("seq") or 0) + 1
        tid = "acp_tc_%s_%d" % (str(sid).rsplit(":", 1)[-1][:8], tool_ids["seq"])
    tid = str(tid)
    seen = tool_ids.setdefault("seen", set())
    if tid in seen:
        return
    seen.add(tid)
    if name:
        tool_ids.setdefault("last", {})[name] = tid
    preview = str(ev.get("preview") or "")
    args = ev.get("args") if isinstance(ev.get("args"), dict) else None
    title = name or "tool"
    if preview:
        title = "%s: %s" % (title, preview[:120])
    upd = {"sessionUpdate": "tool_call", "toolCallId": tid, "title": title,
           "kind": _tool_kind(name), "status": "in_progress"}
    if args is not None:
        upd["rawInput"] = args
    elif preview:
        upd["rawInput"] = {"preview": preview[:400]}
    if preview:
        upd["content"] = [{"type": "text", "text": preview[:400]}]
    OUT.notify("session/update", {"sessionId": sid, "update": upd})


def _emit_tool_result(sid, ev, tool_ids):
    """SSE tool_result -> ACP session/update tool_call_update (completed/failed)."""
    name = str(ev.get("name") or ev.get("tool") or ev.get("tool_name") or "").strip()
    tid = ev.get("id")
    if tid is None or str(tid).strip() == "":
        tid = (tool_ids.get("last") or {}).get(name)
    tid = str(tid) if tid else "acp_tc_unknown"
    okv = ev.get("ok")
    status = "failed" if okv is False else "completed"
    upd = {"sessionUpdate": "tool_call_update", "toolCallId": tid, "status": status}
    text = str(ev.get("text") or "")
    if text:
        upd["content"] = [{"type": "text", "text": text[:2000]}]
    raw = {k: ev.get(k) for k in ("ok", "ms", "rc", "name", "tool") if ev.get(k) is not None}
    if raw:
        upd["rawOutput"] = raw
    OUT.notify("session/update", {"sessionId": sid, "update": upd})


# ---------------------------------------------------------------- prompt run
def run_prompt(rid, session, text, images=None):
    sid = session["sid"]
    msg_id = "msg_acp_" + uuid.uuid4().hex[:16]
    with SESS_LOCK:
        session["busy"] = True
        session["cancelled"] = False
    images = images or []
    t_start = time.time()

    def emit_simple(t):
        if t:
            OUT.notify("session/update", {
                "sessionId": sid,
                "update": {"sessionUpdate": "agent_message_chunk", "messageId": msg_id,
                           "content": {"type": "text", "text": t}},
            })

    risk = risk_match(text)
    perm = {"risk": risk}
    if risk:
        allowed, outcome, pms, pid = request_permission(session, text, risk)
        perm.update({"id": pid, "outcome": outcome, "ms": pms})
        log("permission sid=%s risk=%s outcome=%s ms=%s" % (sid, risk, outcome, pms))
        if not allowed:
            if outcome == "cancelled":
                session["busy"] = False
                OUT.result(rid, {"stopReason": "cancelled", "usage": {},
                                 "_meta": {"gama": {"sid": sid, "http": 0, "ms": int((time.time() - t_start) * 1000),
                                                    "permission": perm, "chunks": 0, "cancelled": True}}})
                return
            emit_simple("Odbijeno: akcija '%s' zahtijeva odobrenje klijenta (fail-closed)." % risk)
            session["busy"] = False
            OUT.result(rid, {"stopReason": "refusal", "usage": {},
                             "_meta": {"gama": {"sid": sid, "http": 0, "ms": int((time.time() - t_start) * 1000),
                                                "permission": perm, "chunks": 1, "cancelled": False,
                                                "err": "permission %s" % outcome}}})
            log("prompt refused sid=%s perm=%s" % (sid, outcome))
            return

    img_metas = []
    if images:
        prefix, img_metas = prepare_images(images)
        text = (prefix + ("\n\n" + text if text else "")).strip()

    if not text:
        _release_prompt(session)
        return OUT.error(rid, -32602, "prompt must contain text or image")

    sent = {"n": 0}
    buf = {"s": ""}
    streamed = {"s": ""}
    lock = threading.Lock()
    tool_ids = {"seen": set(), "last": {}, "seq": 0}

    def emit(chunk):
        if not chunk:
            return
        OUT.notify("session/update", {
            "sessionId": sid,
            "update": {
                "sessionUpdate": "agent_message_chunk",
                "messageId": msg_id,
                "content": {"type": "text", "text": chunk},
            },
        })
        with lock:
            sent["n"] += 1

    def feed(txt):
        if not txt:
            return
        with lock:
            buf["s"] += txt
            streamed["s"] += txt
            ready = ""
            if len(buf["s"]) >= CHUNK:
                cut = (len(buf["s"]) // CHUNK) * CHUNK
                ready, buf["s"] = buf["s"][:cut], buf["s"][cut:]
        for i in range(0, len(ready), CHUNK):
            emit(ready[i:i + CHUNK])

    def flush():
        with lock:
            rest, buf["s"] = buf["s"], ""
        emit(rest)

    def on_event(ev):
        if not isinstance(ev, dict):
            return
        t = str(ev.get("type") or "")
        if t == "gama_text":  # legacy /stream event bus
            feed(str(ev.get("text") or ""))
        elif t == "delta":  # /chat_stream SSE
            feed(str(ev.get("text") or ""))
        elif t == "replace":
            rep = str(ev.get("text") or "")
            with lock:
                already = streamed["s"]
            if rep.startswith(already) and len(rep) > len(already):
                feed(rep[len(already):])
        elif t == "tool_use":
            _emit_tool_call(sid, ev, tool_ids)
        elif t == "tool_result":
            _emit_tool_result(sid, ev, tool_ids)

    transport = "chat_stream"
    used_stream = False
    code, data = 0, {}
    t0 = time.time()
    sse_on = str(os.environ.get("GAMA_ACP_SSE", "1")).strip().lower() not in (
        "0", "false", "off", "no")
    if sse_on:
        try:
            used_stream, code, data = _chat_stream(text, sid, on_event, timeout=CHAT_TIMEOUT)
        except Exception as e:
            log("chat_stream: %s" % type(e).__name__)
            used_stream, code, data = False, 0, {"ok": False, "err": "chat_stream: %s" % type(e).__name__}
    dt = time.time() - t0

    if not used_stream and not _quota_exhausted(data):
        transport = "chat"
        on_event_legacy = on_event

        sr = StreamReader(sid, on_event_legacy)
        ok_stream = sr.start()

        t0 = time.time()
        code, data = _chat(text, sid, CHAT_TIMEOUT)
        dt = time.time() - t0

        # sacekaj kratko da stream isporuci zaostale chunkove
        if ok_stream:
            deadline = time.time() + 1.2
            while time.time() < deadline and not _is_cancelled(session):
                time.sleep(0.05)
            sr.close()

    if _quota_exhausted(data):
        _release_prompt(session)
        OUT.error(rid, -32003, "quota exhausted", _quota_error_data(code))
        log("prompt quota exhausted sid=%s http=%s" % (sid, code))
        return

    say = str((data or {}).get("say") or "")
    with lock:
        already = streamed["s"]

    if say and not already:
        feed(say)
    elif say and say.startswith(already) and len(say) > len(already):
        feed(say[len(already):])
    elif say and not already.startswith(say[:120]) and len(say) > len(already) + 40:
        feed("\n" + say)
    flush()

    stop_reason = "end_turn"
    if _is_cancelled(session):
        stop_reason = "cancelled"
    elif code == 0:
        stop_reason = "refusal"
    elif not (data or {}).get("ok") and (data or {}).get("stopped"):
        stop_reason = "cancelled"
    elif not (data or {}).get("ok") and code >= 500:
        stop_reason = "refusal"

    meta = {"gama": {
        "sid": sid,
        "http": code,
        "ms": int(dt * 1000),
        "total_ms": int((time.time() - t_start) * 1000),
        "steps": (data or {}).get("steps"),
        "provider": (data or {}).get("provider"),
        "verified": (data or {}).get("verified"),
        "evidence_id": (data or {}).get("evidence_id"),
        "verify": (data or {}).get("verify"),
        "chunks": sent["n"],
        "transport": transport,
        "cancelled": _is_cancelled(session),
    }}
    if used_stream:
        meta["gama"]["sse_events"] = (data or {}).get("events")
    if img_metas:
        meta["gama"]["images"] = img_metas
    if perm.get("id"):
        meta["gama"]["permission"] = perm
    if not (data or {}).get("ok"):
        meta["gama"]["err"] = str((data or {}).get("err") or "")[:300]

    _release_prompt(session)
    OUT.result(rid, {"stopReason": stop_reason, "usage": {}, "_meta": meta})
    log("prompt done sid=%s http=%s chunks=%s ms=%s stop=%s imgs=%d" %
        (sid, code, sent["n"], int(dt * 1000), stop_reason, len(img_metas)))


# ---------------------------------------------------------------- methods
def m_initialize(rid, params):
    OUT.result(rid, {
        "protocolVersion": PROTOCOL_VERSION,
        "agentCapabilities": {
            "loadSession": True,
            "mcpCapabilities": {"http": False, "sse": False},
            "promptCapabilities": {"image": True, "audio": False,
                                   "embeddedContext": False, "resource": False},
            "sessionCapabilities": {"list": True, "resume": False,
                                    "fork": False, "close": False},
        },
        "authMethods": [],
        "agentInfo": {"name": "GAMA Harness", "version": ACP_VERSION},
    })


def m_session_new(rid, params):
    if not isinstance(params, dict):
        return OUT.error(rid, -32602, "invalid params", {"expected": "object"})
    cwd = params.get("cwd") or os.getcwd()
    sid = "acp:" + uuid.uuid4().hex[:24]
    created = int(time.time())
    with SESS_LOCK:
        SESSIONS[sid] = {"sid": sid, "cwd": str(cwd), "busy": False,
                         "cancelled": False, "created": created}
    _persist_sessions()
    mcp = params.get("mcpServers") or []
    if mcp:
        log("session/new: mcpServers ignorisan u F2 (%d)" % len(mcp))
    OUT.result(rid, {"sessionId": sid, "configOptions": []})


def m_session_list(rid, params):
    recs = _all_session_records()
    out = []
    for r in recs:
        created = int(r.get("created") or 0)
        out.append({
            "sessionId": r.get("sid"),
            "cwd": r.get("cwd") or "",
            "created": created,
            "updatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(created)) if created else None,
        })
    OUT.result(rid, {"sessions": out})


def _session_history(sid):
    """GET /session?sid= -> (msgs|None, err). None means history is unavailable (we do not fabricate)."""
    code, data = harness_get("/session?sid=" + quote(sid, safe=""), timeout=HIST_TIMEOUT)
    if code == 200 and isinstance(data, dict) and data.get("ok") is True \
            and isinstance(data.get("msgs"), list):
        return data.get("msgs"), ""
    err = ""
    if isinstance(data, dict):
        err = str(data.get("err") or "")
    if not err:
        err = "http %s" % code
    return None, err


def m_session_load(rid, params):
    if not isinstance(params, dict):
        return OUT.error(rid, -32602, "invalid params", {"expected": "object"})
    sid = params.get("sessionId")
    rec = _session_record(sid)
    if not rec:
        return OUT.error(rid, -32602, "unknown sessionId", {"sessionId": sid})
    with SESS_LOCK:
        if sid not in SESSIONS:
            SESSIONS[sid] = {"sid": sid, "cwd": rec.get("cwd") or os.getcwd(),
                             "busy": False, "cancelled": False,
                             "created": int(rec.get("created") or time.time())}
    msgs, herr = _session_history(sid)
    replayed = 0
    if msgs is not None:
        for i, m in enumerate(msgs):
            if not isinstance(m, dict):
                continue
            role = str(m.get("role") or "")
            content = m.get("content")
            if isinstance(content, list):
                content = "\n".join(
                    str(p.get("text") or "") for p in content
                    if isinstance(p, dict) and p.get("type") == "text")
            if not isinstance(content, str) or not content:
                continue
            if role == "user":
                kind = "user_message_chunk"
            elif role == "assistant":
                kind = "agent_message_chunk"
            else:
                continue
            OUT.notify("session/update", {
                "sessionId": sid,
                "update": {
                    "sessionUpdate": kind,
                    "messageId": "hist_%s_%d" % (sid.rsplit(":", 1)[-1][:8], i),
                    "content": {"type": "text", "text": content},
                },
            })
            replayed += 1
        hist = {"available": True, "source": "harness:/session",
                "msgs": len(msgs), "replayed": replayed}
    else:
        hist = {"available": False, "source": "harness:/session",
                "msgs": 0, "replayed": 0, "err": (herr or "nedostupno")[:200]}
    OUT.result(rid, {"ok": True, "sessionId": sid, "cwd": rec.get("cwd") or "",
                     "history": hist})


def _get_session(params):
    if not isinstance(params, dict):
        return None
    sid = params.get("sessionId")
    if not isinstance(sid, str) or not sid:
        return None
    return SESSIONS.get(sid)


def m_session_prompt(rid, params):
    session = _get_session(params)
    if not session:
        return OUT.error(rid, -32602, "unknown sessionId", {"sessionId": (params or {}).get("sessionId")})
    text, images = prompt_parts(params if isinstance(params, dict) else {})
    if not text and not images:
        return OUT.error(rid, -32602, "prompt must contain at least one text or image part")
    if not _claim_prompt(session):
        return OUT.error(rid, -32000, "busy: prompt already running for this session",
                         {"sessionId": session["sid"]})
    try:
        threading.Thread(target=run_prompt, args=(rid, session, text or "", images), daemon=True).start()
    except Exception:
        _release_prompt(session)
        raise


def session_cancel(session):
    with SESS_LOCK:
        session["cancelled"] = True
    ok = harness_stop(session["sid"])
    log("cancel sid=%s harness_stop=%s" % (session["sid"], ok))
    return ok


def m_session_cancel(rid, params):
    session = _get_session(params)
    if not session:
        return OUT.error(rid, -32602, "unknown sessionId", {"sessionId": (params or {}).get("sessionId")})
    session_cancel(session)
    OUT.result(rid, {"cancelled": True})


METHODS = {
    "initialize": m_initialize,
    "session/new": m_session_new,
    "session/list": m_session_list,
    "session/load": m_session_load,
    "session/prompt": m_session_prompt,
    "session/cancel": m_session_cancel,
}


def handle(msg):
    if not isinstance(msg, dict):
        return OUT.error(None, -32600, "invalid request")
    # odgovor klijenta na nas session/request_permission (id mora biti skalar)
    if "method" not in msg and ("result" in msg or "error" in msg) and msg.get("id") is not None:
        if not isinstance(msg.get("id"), (str, int)):
            return OUT.error(None, -32600, "invalid id")
        return resolve_permission(msg)
    if msg.get("jsonrpc") != "2.0" or "method" not in msg:
        return OUT.error(msg.get("id"), -32600, "invalid request")
    method = str(msg.get("method"))
    rid = msg.get("id")
    params = msg.get("params")
    if rid is None:  # notification from client: no response
        if method == "session/cancel":  # ACP: cancel arrives as a notification
            s = _get_session(params)
            if s:
                session_cancel(s)
            return
        log("notifikacija ignorisana: %s" % method)
        return
    fn = METHODS.get(method)
    if not fn:
        return OUT.error(rid, -32601, "method not found", {"method": method})
    try:
        r = fn(rid, params if params is not None else {})
        return r
    except Exception as e:
        log("handler %s: %s" % (method, type(e).__name__))
        return OUT.error(rid, -32602, "invalid params", {"detail": type(e).__name__})


def selftest():
    """CI: run initialize and print JSON result (without stdio loop)."""
    global OUT
    cap = io.StringIO()
    old, OUT = OUT, Out(cap)
    try:
        m_initialize("selftest", {})
    finally:
        OUT = old
    lines = [ln for ln in cap.getvalue().splitlines() if ln.strip()]
    res = json.loads(lines[0]).get("result") if lines else {}
    ok = isinstance(res, dict) and res.get("protocolVersion") == PROTOCOL_VERSION
    print(json.dumps({"ok": bool(ok), "protocolVersion": PROTOCOL_VERSION,
                      "initialize": res}, ensure_ascii=False))
    return 0 if ok else 1


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if "-h" in args or "--help" in args:
        sys.stdout.write(USAGE)
        return 0
    if "-V" in args or "--version" in args:
        print("gama-acp %s" % ACP_VERSION)
        return 0
    if "--selftest" in args:
        return selftest()
    unknown = [a for a in args if a.startswith("-")]
    if unknown:
        sys.stderr.write("gama-acp: nepoznata opcija: %s\n" % unknown[0])
        sys.stderr.write(USAGE)
        return 2
    if args:
        sys.stderr.write("gama-acp: neocekivani argument: %s\n" % args[0])
        sys.stderr.write(USAGE)
        return 2
    log("start url=%s token=%s protocol=%d perm_timeout=%ss img_dir=%s" %
        (urlparse(HARNESS_URL).netloc, ("set" if _token() else "MISSING"), PROTOCOL_VERSION,
         int(PERM_TIMEOUT), IMG_DIR))
    if not _token():
        log("UPOZORENJE: nema GAMA_HARNESS_TOKEN (harness ce vratiti 401 za /stream)")
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except Exception:
            OUT.error(None, -32700, "parse error")
            continue
        if isinstance(msg, list):
            for m in msg:
                try:
                    handle(m)
                except Exception as _he:
                    log("handle error: %s" % type(_he).__name__)
        else:
            try:
                handle(msg)
            except Exception as _he:
                log("handle error: %s" % type(_he).__name__)


if __name__ == "__main__":
    try:
        sys.exit(main() or 0)
    except KeyboardInterrupt:
        pass
