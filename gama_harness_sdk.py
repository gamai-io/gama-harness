# -*- coding: utf-8 -*-
"""gama_harness_sdk.py — small stdlib SDK + headless CLI for GAMA Harness HTTP API.

Examples:
  python3 gama_harness_sdk.py --url http://127.0.0.1:7125 --token "$TOKEN" health
  python3 gama_harness_sdk.py --token "$TOKEN" --sid sdk-1 chat "Explain this repo"
  python3 gama_harness_sdk.py --token "$TOKEN" --sid sdk-2 --json --schema schema.json chat "Return JSON..."

Env fallbacks: GAMA_HARNESS_URL, GAMA_HARNESS_TOKEN or GAMA_OWNER_TOKEN.
"""
import argparse
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_URL = os.environ.get("GAMA_HARNESS_URL") or "http://127.0.0.1:7125"


class GamaError(Exception):
    pass


def _ssl_context(verify_tls=True):
    try:
        if verify_tls:
            return ssl.create_default_context()
        return ssl._create_unverified_context()
    except Exception:
        return None


def _origin(url):
    try:
        p = urllib.parse.urlsplit(str(url or ""))
        port = p.port
        if port is None:
            port = 443 if (p.scheme or "").lower() == "https" else (80 if (p.scheme or "").lower() == "http" else None)
        return ((p.scheme or "").lower(), (p.hostname or "").lower(), port)
    except Exception:
        return ("", "", None)


class _SameOriginRedirect(urllib.request.HTTPRedirectHandler):
    """Block cross-origin redirects (prevents X-Token/body leaking to another host)."""

    def __init__(self, follow=True):
        self.follow = bool(follow)

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not self.follow:
            raise urllib.error.HTTPError(newurl, code, "redirect blocked", headers, fp)
        if _origin(req.full_url) != _origin(newurl):
            raise urllib.error.HTTPError(newurl, code, "cross-origin redirect blocked", headers, fp)
        if code in (307, 308) and req.get_method() not in ("GET", "HEAD"):
            # stdlib rejects POST 307/308; same-origin RFC behavior keeps method + body
            _nu = str(newurl).replace(" ", "%20")
            return urllib.request.Request(
                _nu, data=req.data, headers=dict(req.headers.items()),
                origin_req_host=req.origin_req_host, unverifiable=True, method=req.get_method())
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class GamaClient:
    def __init__(self, base_url=None, token=None, timeout=180, verify_tls=True,
                 follow_redirects=True, stream_timeout=None):
        self.base_url = str(base_url or DEFAULT_URL).rstrip("/")
        self.token = str(token if token is not None else (os.environ.get("GAMA_HARNESS_TOKEN") or os.environ.get("GAMA_OWNER_TOKEN") or ""))
        self.timeout = float(timeout or 180)
        self.verify_tls = bool(verify_tls)
        self.follow_redirects = bool(follow_redirects)
        self.stream_timeout = float(stream_timeout) if stream_timeout is not None else self.timeout
        handlers = [_SameOriginRedirect(self.follow_redirects)]
        _ctx = _ssl_context(self.verify_tls)
        if _ctx is not None:
            handlers.append(urllib.request.HTTPSHandler(context=_ctx))
        self._opener = urllib.request.build_opener(*handlers)

    def _headers(self, extra=None):
        h = {"Accept": "application/json"}
        if self.token:
            h["X-Token"] = self.token
        if extra:
            h.update(extra)
        return h

    def request(self, method, path, body=None, params=None, timeout=None):
        url = self.base_url + str(path)
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        data = None
        headers = self._headers()
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=str(method or "GET").upper())
        try:
            with self._opener.open(req, timeout=float(timeout or self.timeout)) as r:
                raw = r.read().decode("utf-8", "replace")
                try:
                    return json.loads(raw) if raw else {}
                except Exception:
                    return {"ok": True, "raw": raw}
        except urllib.error.HTTPError as e:
            raw = ""
            try:
                raw = e.read().decode("utf-8", "replace")
            except Exception:
                pass
            try:
                j = json.loads(raw) if raw else {}
            except Exception:
                j = {"raw": raw}
            if isinstance(j, dict):
                j.setdefault("ok", False)
                j.setdefault("status", e.code)
                if "redirect blocked" in str(getattr(e, "reason", "") or ""):
                    j["err"] = str(e.reason)[:200]
                elif "err" not in j and getattr(e, "reason", None):
                    j["err"] = str(e.reason)[:200]
            return j
        except Exception as e:
            raise GamaError(str(e))

    def health(self, full=False):
        return self.request("GET", "/health", params={"full": "1"} if full else None, timeout=10)

    def chat(self, text, sid=None, max_steps=None, model=None, timeout=None, **extra):
        body = {"text": str(text or "")}
        if sid:
            body["sid"] = str(sid)
        if max_steps is not None:
            body["max_steps"] = int(max_steps)
        if model:
            body["model"] = str(model)
        for k, v in (extra or {}).items():
            if v is not None:
                body[k] = v
        return self.request("POST", "/chat", body=body, timeout=timeout or self.timeout)

    def stop(self, sid):
        return self.request("POST", "/stop", body={"sid": str(sid)}, timeout=10)

    def sessions(self, limit=100):
        return self.request("GET", "/sessions", params={"limit": int(limit)}, timeout=15)

    def session(self, sid):
        return self.request("GET", "/session", params={"sid": str(sid)}, timeout=15)

    def chat_text(self, text, sid=None, **kw):
        r = self.chat(text, sid=sid, **kw)
        return str(r.get("say") or r.get("answer") or r.get("err") or "")

    def iter_sse(self, path, body=None, params=None, timeout=None):
        """Yield (event, data) from an SSE endpoint; data is JSON-decoded when possible.

        Reads line by line (no full-body buffering). Stops after [DONE]. Raises GamaError on
        non-SSE responses, HTTP errors, or stream interruption/timeouts.
        """
        url = self.base_url + str(path)
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        data = None
        headers = self._headers({"Accept": "text/event-stream"})
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers,
                                     method="POST" if data is not None else "GET")
        try:
            resp = self._opener.open(req, timeout=float(timeout or self.stream_timeout))
        except urllib.error.HTTPError as e:
            raw = ""
            try:
                raw = e.read(65536).decode("utf-8", "replace")
            except Exception:
                pass
            raise GamaError("HTTP %s: %s" % (e.code, (raw[:200] or str(e.reason) or "")[:200]))
        except Exception as e:
            raise GamaError(str(e))
        try:
            try:
                ctype = str(resp.headers.get("Content-Type") or "").lower()
            except Exception:
                ctype = ""
            if "text/event-stream" not in ctype:
                raw = ""
                try:
                    raw = resp.read(65536).decode("utf-8", "replace")
                except Exception:
                    pass
                raise GamaError("expected text/event-stream, got %s: %s" % (
                    ctype or "?", raw[:200]))
            event = "message"
            data_lines = []

            def _decode(lines, ev):
                raw_data = "\n".join(lines)
                if raw_data.strip() == "[DONE]":
                    return ev, "[DONE]"
                try:
                    return ev, json.loads(raw_data)
                except Exception:
                    return ev, raw_data

            while True:
                try:
                    line_b = resp.readline()
                except Exception as e:
                    raise GamaError("stream interrupted: %s" % type(e).__name__)
                if not line_b:
                    break
                try:
                    line = line_b.decode("utf-8")
                except Exception:
                    line = line_b.decode("utf-8", "replace")
                line = line.rstrip("\r\n")
                if line == "":
                    if data_lines:
                        ev_out, payload = _decode(data_lines, event)
                        data_lines = []
                        event = "message"
                        yield ev_out, payload
                        if payload == "[DONE]":
                            return
                    else:
                        event = "message"
                    continue
                if line.startswith(":"):
                    continue
                if line.startswith("event:"):
                    event = line[6:].strip() or "message"
                elif line.startswith("data:"):
                    _dv = line[5:]
                    if _dv.startswith(" "):
                        _dv = _dv[1:]
                    data_lines.append(_dv)
                # id:/retry: ignored (we do not reconnect automatically)
        finally:
            try:
                resp.close()
            except Exception:
                pass

    def chat_stream(self, text, sid=None, timeout=None, on_event=None, **extra):
        """POST /chat_stream and yield SSE (event, data) pairs."""
        body = {"text": str(text or "")}
        if sid:
            body["sid"] = str(sid)
        for k, v in (extra or {}).items():
            if v is not None:
                body[k] = v
        for ev, payload in self.iter_sse("/chat_stream", body=body, timeout=timeout):
            if callable(on_event):
                try:
                    on_event(ev, payload)
                except Exception:
                    pass
            yield ev, payload

    def chat_stream_text(self, text, sid=None, timeout=None, on_event=None, **extra):
        """Return the final streamed answer text (done.say or joined deltas)."""
        final = ""
        parts = []
        terminated = False
        for ev, payload in self.chat_stream(text, sid=sid, timeout=timeout,
                                            on_event=on_event, **extra):
            if payload == "[DONE]":
                terminated = True
                continue
            if isinstance(payload, dict):
                if ev in ("done", "result_meta"):
                    terminated = True
                    if payload.get("say"):
                        final = str(payload.get("say"))
                elif ev == "delta" and payload.get("text"):
                    parts.append(str(payload.get("text")))
                elif ev == "error":
                    raise GamaError(str(payload.get("err") or payload.get("message") or "stream error"))
        if not terminated:
            raise GamaError("stream ended before done")
        return final or "".join(parts)

    def chat_json(self, text, sid=None, schema=None, max_retries=1, **kw):
        """Ask model for JSON, extract/parse, validate against a small JSON-schema subset."""
        prompt = str(text or "")
        if schema is not None:
            prompt += ("\n\nReturn ONLY valid JSON (no prose, no markdown fences) that matches this JSON schema:\n"
                       + json.dumps(schema, ensure_ascii=False))
        last_err = ""
        for attempt in range(int(max_retries) + 1):
            r = self.chat(prompt if not last_err else (prompt + "\n\nPrevious response was invalid: " + last_err[:300] + "\nReturn ONLY corrected JSON."),
                          sid=sid, **kw)
            if not isinstance(r, dict) or r.get("ok") is False:
                last_err = "API error: " + str((r or {}).get("err") if isinstance(r, dict) else r)[:200]
                continue
            txt = str(r.get("say") or r.get("answer") or r.get("text") or "")
            obj, err = parse_json_output(txt)
            if err:
                last_err = err
                continue
            if schema is not None:
                errs = validate_schema(obj, schema)
                if errs:
                    last_err = "; ".join(errs[:4])
                    continue
            return obj
        raise GamaError("chat_json failed: " + (last_err or "no valid JSON"))


def parse_json_output(text):
    """Extract JSON object/array from plain or fenced model output -> (obj, err)."""
    try:
        s = str(text or "").strip()
        if not s:
            return None, "empty output"
        if s.startswith("```"):
            m = re.search(r"```(?:json)?\s*([\s\S]*?)```", s, re.I)
            if m:
                s = m.group(1).strip()
        try:
            return json.loads(s), ""
        except Exception:
            pass
        # first {...} or [...] balanced-ish
        m = re.search(r"(\{[\s\S]*\}|\[[\s\S]*\])", s)
        if m:
            try:
                return json.loads(m.group(1)), ""
            except Exception:
                pass
        # last line fallback
        for ln in reversed(s.splitlines()):
            ln = ln.strip().rstrip(",")
            if ln.startswith(("{", "[")):
                try:
                    return json.loads(ln), ""
                except Exception:
                    continue
        return None, "no valid JSON found in output"
    except Exception as e:
        return None, str(e)[:160]


def _type_ok(v, t):
    if t == "object":
        return isinstance(v, dict)
    if t == "array":
        return isinstance(v, list)
    if t == "string":
        return isinstance(v, str)
    if t == "integer":
        return isinstance(v, int) and not isinstance(v, bool)
    if t == "number":
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    if t == "boolean":
        return isinstance(v, bool)
    if t == "null":
        return v is None
    if isinstance(t, list):
        return any(_type_ok(v, x) for x in t)
    return True


def validate_schema(obj, schema, path="$"):
    """Minimal JSON Schema subset: type, required, properties, items, enum, additionalProperties."""
    errs = []
    try:
        if not isinstance(schema, dict):
            return errs
        if "type" in schema and not _type_ok(obj, schema.get("type")):
            errs.append("%s: expected type %s, got %s" % (path, schema.get("type"), type(obj).__name__))
            return errs
        if "enum" in schema and isinstance(schema.get("enum"), list):
            if obj not in schema.get("enum"):
                errs.append("%s: value not in enum" % path)
        if isinstance(obj, dict):
            req = schema.get("required") or []
            if isinstance(req, list):
                for k in req:
                    if k not in obj:
                        errs.append("%s: missing required property '%s'" % (path, k))
            props = schema.get("properties") or {}
            if isinstance(props, dict):
                for k, sch in props.items():
                    if k in obj:
                        errs.extend(validate_schema(obj[k], sch, path + "." + str(k)))
                if schema.get("additionalProperties") is False:
                    extra = [k for k in obj.keys() if k not in props]
                    if extra:
                        errs.append("%s: additional properties not allowed: %s" % (path, ", ".join(map(str, extra))[:120]))
        if isinstance(obj, list):
            items = schema.get("items")
            if isinstance(items, dict):
                for i, v in enumerate(obj[:200]):
                    errs.extend(validate_schema(v, items, "%s[%d]" % (path, i)))
            elif isinstance(items, list):
                for i, v in enumerate(obj[:min(len(obj), len(items))]):
                    errs.extend(validate_schema(v, items[i], "%s[%d]" % (path, i)))
        return errs
    except Exception as e:
        return [str(e)[:160]]


def main(argv=None):
    ap = argparse.ArgumentParser(description="GAMA Harness SDK / headless CLI")
    ap.add_argument("--url", default=DEFAULT_URL)
    ap.add_argument("--token", default=None)
    ap.add_argument("--sid", default=None)
    ap.add_argument("--timeout", type=float, default=180)
    ap.add_argument("--json", action="store_true", help="print raw JSON response")
    ap.add_argument("--schema", default=None, help="path to JSON schema for structured output")
    ap.add_argument("--model", default=None)
    ap.add_argument("--max-steps", type=int, default=None)
    ap.add_argument("--insecure", action="store_true", help="disable TLS certificate verification (unsafe)")
    ap.add_argument("--stream", action="store_true", help="chat: use /chat_stream SSE output")
    ap.add_argument("cmd", nargs="?", default="health", choices=["health", "chat", "sessions", "session", "stop"])
    ap.add_argument("text", nargs="*", help="chat text")
    a = ap.parse_args(argv)
    cl = GamaClient(a.url, a.token, timeout=a.timeout, verify_tls=not a.insecure)
    if a.cmd == "health":
        res = cl.health()
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 0 if res.get("ok") else 1
    if a.cmd == "sessions":
        print(json.dumps(cl.sessions(), ensure_ascii=False, indent=1))
        return 0
    if a.cmd == "session":
        if not a.sid:
            print("--sid je obavezan", file=sys.stderr); return 2
        print(json.dumps(cl.session(a.sid), ensure_ascii=False, indent=1))
        return 0
    if a.cmd == "stop":
        if not a.sid:
            print("--sid je obavezan", file=sys.stderr); return 2
        print(json.dumps(cl.stop(a.sid), ensure_ascii=False, indent=1))
        return 0
    text = " ".join(a.text).strip()
    if not text:
        print("chat: text je obavezan", file=sys.stderr)
        return 2
    if a.stream and a.schema:
        print("--stream i --schema se ne mogu kombinovati", file=sys.stderr)
        return 2
    if a.schema:
        try:
            schema = json.load(open(a.schema, encoding="utf-8"))
        except Exception as e:
            print("schema greska: " + str(e), file=sys.stderr)
            return 2
        try:
            obj = cl.chat_json(text, sid=a.sid, schema=schema, model=a.model, max_steps=a.max_steps)
        except GamaError as e:
            print(json.dumps({"ok": False, "err": str(e)}, ensure_ascii=False), file=sys.stderr)
            return 1
        print(json.dumps(obj, ensure_ascii=False, indent=1))
        return 0
    if a.stream:
        try:
            if a.json:
                say = cl.chat_stream_text(text, sid=a.sid, model=a.model, max_steps=a.max_steps)
                print(json.dumps({"ok": True, "say": say}, ensure_ascii=False, indent=1))
            else:
                _printed = {"n": 0}
                def _on_sdk_ev(ev, pl):
                    if ev == "delta" and isinstance(pl, dict) and pl.get("text"):
                        _printed["n"] += 1
                        sys.stdout.write(str(pl.get("text")))
                        sys.stdout.flush()
                _say = cl.chat_stream_text(text, sid=a.sid, model=a.model,
                                           max_steps=a.max_steps, on_event=_on_sdk_ev)
                if not _printed["n"] and _say:
                    sys.stdout.write(str(_say))
                sys.stdout.write("\n")
                sys.stdout.flush()
        except GamaError as e:
            print(json.dumps({"ok": False, "err": str(e)}, ensure_ascii=False), file=sys.stderr)
            return 1
        return 0
    res = cl.chat(text, sid=a.sid, model=a.model, max_steps=a.max_steps)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        print(res.get("say") or res.get("answer") or json.dumps(res, ensure_ascii=False))
    return 0 if res.get("ok") is not False else 1


if __name__ == "__main__":
    sys.exit(main())
