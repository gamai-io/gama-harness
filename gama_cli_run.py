#!/usr/bin/env python3
"""gama-harness run — headless CLI: sends text to harness /chat or /chat_stream.

Stdlib-only. Exit codes: 0 = ok, 1 = ok:false, 2 = error (connection/HTTP/JSON).

Streaming (SSE /chat_stream: delta / replace / error / done):
  - default: stream when stdout is a TTY and not --json
  - --stream: force stream; --no-stream: force legacy blocking /chat
  - --json: always blocking JSON (as before)
  - fallback to /chat if /chat_stream returns 404/405/501 or a non-SSE response
"""
import argparse
import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

ENV_FILE = "/etc/gama-harness.env"
USER_ENV_FILES = (os.path.expanduser("~/.config/gama/env"),
                  os.path.expanduser("~/.config/gama/gama-harness.env"))
CLI_STATE = os.environ.get("GAMA_CLI_STATE") or os.path.expanduser("~/.config/gama/cli_state.json")
MODES = ("default", "plan", "ask", "acceptEdits", "yolo")
ENV_KEYS = ("GAMA_HARNESS_TOKEN", "GAMA_OWNER_TOKEN", "GAMA_TOKEN")
DEFAULT_URL = "http://127.0.0.1:7125/chat"


def _chat_url(url):
    """Normalize URL: GAMA_HARNESS_URL is the base (http://host:port), append /chat.

    If the URL already has a path (e.g. /chat or /custom/chat), it stays unchanged.
    """
    u = str(url or "").strip() or DEFAULT_URL
    try:
        p = urllib.parse.urlsplit(u)
        if p.scheme and p.netloc and p.path in ("", "/"):
            return urllib.parse.urlunsplit((p.scheme, p.netloc, "/chat", p.query, p.fragment))
    except Exception:
        pass
    return u


def _stream_url(chat_url):
    """Izracunaj /chat_stream URL iz /chat URL-a (cuvaj base prefiks i query)."""
    u = _chat_url(chat_url)
    try:
        p = urllib.parse.urlsplit(u)
        path = p.path or ""
        if path.endswith("/chat"):
            path = path[:-len("/chat")] + "/chat_stream"
        elif path in ("", "/"):
            path = "/chat_stream"
        else:
            path = path.rstrip("/") + "/chat_stream"
        return urllib.parse.urlunsplit((p.scheme, p.netloc, path, p.query, p.fragment))
    except Exception:
        return u


def _stdout_isatty():
    """True if stdout is a TTY (without crashing on objects lacking isatty)."""
    try:
        return bool(sys.stdout.isatty())
    except Exception:
        return False


def _iter_sse(resp):
    """Yield (event_name, data_str) iz SSE daemon streama (stdlib parser)."""
    event = ""
    data_lines = []
    while True:
        raw = resp.readline()
        if not raw:
            break
        if isinstance(raw, bytes):
            line = raw.decode("utf-8", "replace")
        else:
            line = str(raw)
        line = line.rstrip("\r\n")
        if line == "":
            if data_lines:
                yield (event or "message", "\n".join(data_lines))
            event = ""
            data_lines = []
            continue
        if line.startswith(":"):
            continue
        if ":" in line:
            field, value = line.split(":", 1)
            if value.startswith(" "):
                value = value[1:]
        else:
            field, value = line, ""
        if field == "event":
            event = value
        elif field == "data":
            data_lines.append(value)
    if data_lines:
        yield (event or "message", "\n".join(data_lines))


def _token_from_envfile(path=None):
    """Procitaj token: /etc/gama-harness.env pa ~/.config/gama/{env,gama-harness.env}."""
    path = ENV_FILE if not path else path
    cands = [path]
    if path == ENV_FILE:
        cands += list(USER_ENV_FILES)
    for pth in cands:
        found = {}
        try:
            with open(pth, encoding="utf-8", errors="replace") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("export "):
                        line = line[7:].lstrip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    k = k.strip()
                    if k in ENV_KEYS and k not in found:
                        found[k] = v.strip().strip('"').strip("'")
        except OSError:
            continue
        for k in ENV_KEYS:
            if found.get(k):
                return found[k]
    return ""


def _load_cli_state():
    try:
        with open(CLI_STATE, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save_cli_state(state):
    try:
        d = os.path.dirname(CLI_STATE)
        if d:
            os.makedirs(d, exist_ok=True)
        tmp = CLI_STATE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=1)
        os.replace(tmp, CLI_STATE)
    except Exception:
        pass


def _build_parser():
    p = argparse.ArgumentParser(prog="gama-harness run",
                                description="Posalji zadatak GAMA harnessu (/chat) i ispisi odgovor.")
    p.add_argument("text", nargs="*", help="tekst zadatka ('-' = citaj sa stdin)")
    p.add_argument("--json", action="store_true", help="ispisi cijeli JSON odgovor (uvijek blokirajuci /chat)")
    p.add_argument("--version", action="version", version="gama-harness run")
    sg = p.add_mutually_exclusive_group()
    sg.add_argument("--stream", action="store_true",
                    help="forsiraj SSE streaming preko /chat_stream (default kad je stdout TTY)")
    sg.add_argument("--no-stream", dest="no_stream", action="store_true",
                    help="forsiraj blokirajuci POST /chat (bez SSE)")
    p.add_argument("--verbose", "-v", action="store_true",
                   help="minimalni SSE progres (meta/phase/tool) na stderr")
    p.add_argument("--url", default=os.environ.get("GAMA_HARNESS_URL") or DEFAULT_URL)
    p.add_argument("--token", default=os.environ.get("GAMA_TOKEN") or os.environ.get("GAMA_HARNESS_TOKEN") or "")
    p.add_argument("--sid", default=None)
    p.add_argument("--continue", "-c", dest="cont", action="store_true",
                   help="nastavi zadnju CLI sesiju za ovaj URL (cita ~/.config/gama/cli_state.json)")
    p.add_argument("--permission-mode", choices=list(MODES), default=None,
                   help="postavi per-session permission mode prije upita (admin token)")
    p.add_argument("--model", default=None)
    p.add_argument("--max-steps", type=int, default=30)
    p.add_argument("--timeout", type=int, default=300)
    p.add_argument("--max-budget-usd", type=float, default=None,
                   help="tvrda granica potrosnje za ovaj zahtjev (USD, > 0)")
    p.add_argument("--fallback-model", default=None,
                   help="model koji se koristi ako primarni model padne (timeout/429/5xx)")
    p.add_argument("--disabled-tools", action="append", default=None,
                   help="ime alata ili coma lista alata koje treba iskljuciti (server-side allowlist)")
    p.add_argument("--list-tools", action="store_true",
                   help="ispiši dostupne alate sa servera i izađi (bez slanja /chat)")
    p.add_argument("--json-schema", default=None,
                   help="putanja JSON Schema fajla; validiraj JSON odgovor i ponovi do N puta")
    p.add_argument("--json-schema-retries", type=int, default=2,
                   help="broj ponovnih pokusaja za --json-schema (default 2, max 5)")
    return p


def _api_root_url(base_url):
    u = _chat_url(base_url)
    try:
        p = urllib.parse.urlsplit(u)
        return urllib.parse.urlunsplit((p.scheme, p.netloc, "", "", ""))
    except Exception:
        return ""


class _CliRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old = urllib.parse.urlsplit(req.full_url)
        new = urllib.parse.urlsplit(newurl)
        if (old.scheme, old.netloc) != (new.scheme, new.netloc):
            raise urllib.error.HTTPError(newurl, code, "cross-host redirect blocked", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_CLI_OPENER = urllib.request.build_opener(_CliRedirect())


def _safe_url(url, token=""):
    try:
        p = urllib.parse.urlsplit(str(url or ""))
        scheme = (p.scheme or "").lower()
        host = (p.hostname or "").lower()
        if scheme not in ("http", "https") or not host:
            return "URL mora biti http(s) sa hostom"
        if token and scheme == "http" and host not in ("127.0.0.1", "localhost", "::1"):
            return "token preko http je dozvoljen samo za loopback (127.0.0.1/localhost/::1); koristi https"
        return ""
    except Exception:
        return "neispravan URL"


def _http_get_json(url, token, timeout=15):
    headers = {"Accept": "application/json"}
    if token:
        headers["X-Token"] = token
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with _CLI_OPENER.open(req, timeout=timeout) as resp:
            raw = resp.read()
        d = json.loads(raw.decode("utf-8", "replace") or "{}")
        if not isinstance(d, dict):
            raise ValueError("odgovor nije JSON objekat")
        return d, None
    except urllib.error.HTTPError as e:
        return None, "HTTP %s %s" % (e.code, str(e.reason)[:60])
    except Exception as e:
        return None, type(e).__name__


def _tools_from_mcp_response(d):
    names = []
    def _add(seq):
        if isinstance(seq, dict):
            seq = list(seq.keys())
        if isinstance(seq, (list, tuple)):
            for x in seq:
                if isinstance(x, str) and x:
                    names.append(x)
    if not isinstance(d, dict):
        return []
    _add(d.get("native"))
    for k in ("remote1", "remote", "stdio"):
        _add(d.get(k))
    return sorted(set(names))


def _fetch_tool_names(base_url, token, timeout=15):
    root = _api_root_url(base_url)
    if not root:
        return None, "neispravan URL"
    d, err = _http_get_json(root + "/mcp/tools", token, timeout=timeout)
    if err:
        return None, err
    names = _tools_from_mcp_response(d)
    if not names:
        return None, "server nije vratio listu alata"
    return names, None


def _parse_disabled_tools(raw_list):
    out = []
    for item in (raw_list or []):
        for part in str(item or "").split(","):
            n = part.strip()
            if n and n not in out:
                out.append(n)
    return out


def _set_permission_mode(base_url, sid, mode, token, timeout=15):
    """Best-effort POST /permissions/mode; vraca (ok, err_msg)."""
    u = _chat_url(base_url)
    try:
        p = urllib.parse.urlsplit(u)
        mode_url = urllib.parse.urlunsplit((p.scheme, p.netloc, "/permissions/mode", "", ""))
    except Exception:
        return False, "neispravan URL"
    headers = {"Content-Type": "application/json"}
    if token:
        headers["X-Token"] = token
    body = json.dumps({"sid": sid, "mode": mode}).encode("utf-8")
    req = urllib.request.Request(mode_url, data=body, headers=headers, method="POST")
    try:
        with _CLI_OPENER.open(req, timeout=timeout) as resp:
            d = json.loads(resp.read().decode("utf-8", "replace") or "{}")
            return bool(d.get("ok")), str(d.get("err") or "")
    except urllib.error.HTTPError as e:
        return False, "HTTP %s %s" % (e.code, str(e.reason)[:60])
    except Exception as e:
        return False, type(e).__name__


def _save_last_sid(state, url, sid):
    try:
        last = state.get("last_sid") if isinstance(state.get("last_sid"), dict) else {}
        last[url] = sid
        state["last_sid"] = last
        _save_cli_state(state)
    except Exception:
        pass


def _run_blocking(args, body, headers, state, sid):
    """Stari tok: POST /chat -> JSON -> ispis. Vraca exit kod."""
    req = urllib.request.Request(args.url, data=json.dumps(body).encode("utf-8"),
                                 headers=headers, method="POST")
    try:
        with _CLI_OPENER.open(req, timeout=args.timeout + 15) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:
        try:
            detail = e.read(500).decode("utf-8", "replace").strip()
        except Exception:
            detail = ""
        token = headers.get("X-Token") or ""
        if token and token in detail:
            detail = detail.replace(token, "***")
        print("greska: HTTP %s %s%s" % (e.code, e.reason, (" — " + detail) if detail else ""), file=sys.stderr)
        return 2
    except (urllib.error.URLError, OSError, ValueError) as e:
        reason = getattr(e, "reason", e)
        print("greska: veza na %s nije uspjela: %s" % (args.url, reason), file=sys.stderr)
        return 2

    try:
        data = json.loads(raw.decode("utf-8", "replace"))
        if not isinstance(data, dict):
            raise ValueError("odgovor nije JSON objekat")
    except ValueError as e:
        print("greska: neispravan JSON odgovor: %s" % e, file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        say = data.get("say")
        txt = (say if isinstance(say, str) else ("" if say is None else str(say))).strip()
        if txt:
            print(txt)
        elif data.get("ok") is not True:
            err = str(data.get("err") or data.get("error") or "nepoznata greska")
            print("greska: %s" % err[:500], file=sys.stderr)

    if data.get("ok") is True:
        _save_last_sid(state, args.url, sid)

    return 0 if data.get("ok") is True else 1


def _run_stream(args, body, headers, state, sid):
    """SSE /chat_stream tok. Vraca (handled, rc); handled=False => fallback na /chat."""
    stream_url = _stream_url(args.url)
    s_headers = dict(headers)
    s_headers["Accept"] = "text/event-stream"
    req = urllib.request.Request(stream_url, data=json.dumps(body).encode("utf-8"),
                                 headers=s_headers, method="POST")
    try:
        resp = _CLI_OPENER.open(req, timeout=args.timeout + 15)
    except urllib.error.HTTPError as e:
        if e.code in (404, 405, 501):
            try:
                e.close()
            except Exception:
                pass
            return False, 0
        try:
            detail = e.read(500).decode("utf-8", "replace").strip()
        except Exception:
            detail = ""
        token = s_headers.get("X-Token") or ""
        if token and token in detail:
            detail = detail.replace(token, "***")
        print("greska: HTTP %s %s%s" % (e.code, e.reason, (" — " + detail) if detail else ""), file=sys.stderr)
        return True, 2
    except (urllib.error.URLError, OSError, ValueError) as e:
        reason = getattr(e, "reason", e)
        print("greska: veza na %s nije uspjela: %s" % (stream_url, reason), file=sys.stderr)
        return True, 2

    try:
        ctype = (resp.headers.get("Content-Type") or "").lower()
    except Exception:
        ctype = ""
    if "text/event-stream" not in ctype:
        # non-SSE response (e.g. JSON from an older server) -> fallback to /chat
        try:
            resp.close()
        except Exception:
            pass
        return False, 0

    stream_text = ""   # what the server sent as delta (accumulated)
    state_out = {"tail": "\n", "wrote": False}

    def _out(piece):
        if not piece:
            return
        try:
            sys.stdout.write(piece)
            sys.stdout.flush()
        except Exception:
            pass
        state_out["wrote"] = True
        state_out["tail"] = piece[-1]

    def _verbose(msg):
        if getattr(args, "verbose", False):
            try:
                print("stream: %s" % msg, file=sys.stderr)
                sys.stderr.flush()
            except Exception:
                pass

    done_seen = False
    done_payload = {}
    stream_err = ""
    saw_event = False
    try:
        try:
            for ev_name, raw_data in _iter_sse(resp):
                name = (ev_name or "message").strip().lower()
                trimmed = (raw_data or "").strip()
                if not trimmed or trimmed == "[DONE]":
                    continue
                try:
                    payload = json.loads(trimmed)
                except ValueError:
                    continue
                if not isinstance(payload, dict):
                    continue
                if name == "delta":
                    piece = payload.get("text")
                    if isinstance(piece, str) and piece:
                        saw_event = True
                        stream_text += piece
                        _out(piece)
                elif name == "replace":
                    saw_event = True
                    repl = payload.get("text")
                    repl = repl if isinstance(repl, str) else ""
                    if repl == stream_text:
                        pass
                    elif stream_text and repl.startswith(stream_text):
                        _out(repl[len(stream_text):])
                        stream_text = repl
                    else:
                        if state_out["wrote"] and state_out["tail"] != "\n":
                            _out("\n")
                        _out("[replace]\n")
                        _out(repl)
                        stream_text = repl
                elif name == "error":
                    saw_event = True
                    stream_err = str(payload.get("err") or payload.get("error") or "stream greska")
                elif name == "done":
                    saw_event = True
                    done_seen = True
                    done_payload = payload
                    if payload.get("ok") is False and not stream_err:
                        stream_err = str(payload.get("err") or "nepoznata greska")
                    break
                elif name == "meta":
                    _verbose("sid=%s model=%s profile=%s" % (
                        payload.get("sid"), payload.get("model"), payload.get("profile")))
                elif name == "phase":
                    _verbose("faza: %s" % (payload.get("phase") or payload.get("label") or ""))
                elif name in ("tool_use", "tool", "tool_call"):
                    _verbose("alat: %s" % (payload.get("name") or payload.get("tool") or ""))
                elif name == "tool_result":
                    _verbose("alat gotov: %s ok=%s" % (
                        payload.get("name") or payload.get("tool") or "", payload.get("ok")))
                elif name == "status":
                    _verbose("status elapsed=%s" % payload.get("elapsed_s"))
                elif name in ("result_meta", "message", "reason", "edit_pending", "diff"):
                    pass  # ignorisi (interni/UI dogadjaji)
        except Exception as e:
            if state_out["wrote"] and state_out["tail"] != "\n":
                _out("\n")
            print("greska: stream prekinut: %s" % type(e).__name__, file=sys.stderr)
            return True, 2
    finally:
        try:
            resp.close()
        except Exception:
            pass

    if not saw_event:
        print("greska: stream je vratio 200 bez ijednog dogadjaja (ne ponavljam /chat)", file=sys.stderr)
        return True, 2

    if state_out["wrote"] and state_out["tail"] != "\n":
        _out("\n")

    if stream_err:
        print("greska: %s" % stream_err[:500], file=sys.stderr)
        return True, 1
    if not done_seen:
        print("greska: stream se prekinuo prije done", file=sys.stderr)
        return True, 2
    if done_payload.get("ok") is False:
        print("greska: %s" % str(done_payload.get("err") or "nepoznata greska")[:500], file=sys.stderr)
        return True, 1
    _save_last_sid(state, args.url, sid)
    return True, 0


def _run_json_schema(args, body, headers, state, sid, schema, token):
    """Blocking /chat loop: validate say against JSON schema, retry up to args.json_schema_retries.

    Streaming is disabled when --json-schema is used. If --max-budget-usd is set,
    retries share the same cumulative USD cap (server enforcement per request).
    """
    from gama_http_client import chat_post
    from gama_json_schema import parse_and_validate
    retries = max(0, min(5, int(getattr(args, "json_schema_retries", 2) or 0)))
    last_data = None
    last_errs = []
    body = dict(body)
    cap = body.get("max_cost_usd")
    spent = 0.0
    try:
        cap = float(cap) if cap is not None else None
    except Exception:
        cap = None
    for attempt in range(retries + 1):
        data, err = chat_post(args.url, body, token, timeout=args.timeout + 15)
        if err:
            print("greska: %s" % err, file=sys.stderr)
            return 2
        last_data = data
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        try:
            spent += max(0.0, float(usage.get("cost_usd") or 0.0))
        except Exception:
            pass
        say = str(data.get("say") or "")
        if data.get("ok") is not True:
            print("greska: %s" % str(data.get("err") or data.get("error") or "chat nije uspio")[:500],
                  file=sys.stderr)
            return 1
        obj, errs = parse_and_validate(say, schema)
        if not errs:
            if args.json:
                print(json.dumps(obj, ensure_ascii=False, indent=2))
            else:
                print(say.strip())
            _save_last_sid(state, args.url, sid)
            return 0
        last_errs = errs
        if attempt < retries:
            if cap is not None:
                if spent > 0:
                    rem = cap - spent
                else:
                    rem = cap / float(retries + 1)
                if rem <= 0:
                    last_errs = ["budget exhausted before retry"]
                    break
                body["max_cost_usd"] = round(rem, 8)
            corr = (
                "Tvoj prethodni odgovor NIJE validan prema JSON shemi. Greske: %s\n"
                "Vrati ISKLJUCIVO ispravan JSON (bez markdown ograda, bez dodatnog teksta) "
                "koji zadovoljava shemu:\n%s" % ("; ".join(errs[:8]),
                                                  json.dumps(schema, ensure_ascii=False, separators=(",", ":"))))
            nb = {"text": corr, "sid": sid, "max_steps": min(int(args.max_steps or 30), 10),
                  "timeout": args.timeout}
            for k in ("model", "fallback_model", "max_cost_usd", "tools"):
                if k in body:
                    nb[k] = body[k]
            body = nb
    print("greska: JSON schema validacija nije prosla: %s" % "; ".join(last_errs[:8])[:500],
          file=sys.stderr)
    if isinstance(last_data, dict):
        if args.json:
            print(json.dumps(last_data, ensure_ascii=False, indent=2))
        elif str(last_data.get("say") or "").strip():
            print(str(last_data.get("say")).strip())
    return 1


def cli_run(argv=None):
    args = _build_parser().parse_args(argv)

    token = (args.token or "").strip() or _token_from_envfile()
    _uerr = _safe_url(args.url, token)
    if _uerr:
        print("greska: %s" % _uerr, file=sys.stderr)
        return 2
    if args.list_tools:
        names, err = _fetch_tool_names(args.url, token, timeout=min(15, max(2, args.timeout)))
        if err:
            print("greska: lista alata nije dostupna: %s" % err, file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps({"ok": True, "count": len(names), "tools": names},
                             ensure_ascii=False, indent=2))
        else:
            for n in names:
                print(n)
        return 0

    if args.text == ["-"]:
        text = sys.stdin.read()
    else:
        text = " ".join(args.text)
    text = text.strip()
    if not text:
        print("greska: prazan tekst", file=sys.stderr)
        return 2

    schema = None
    if getattr(args, "json_schema", None):
        try:
            with open(args.json_schema, encoding="utf-8") as sf:
                schema = json.load(sf)
            if not isinstance(schema, (dict, bool)):
                raise ValueError("schema must be an object or boolean")
            from gama_json_schema import check_schema_supported
            _serrs = check_schema_supported(schema)
            if _serrs:
                raise ValueError("; ".join(_serrs[:5]))
        except Exception as e:
            print("greska: --json-schema nije citljiva/validna JSON shema: %s" % type(e).__name__,
                  file=sys.stderr)
            return 2
        text = (text + "\n\nOUTPUT_FORMAT_JSON_SCHEMA: Vrati ISKLJUCIVO validan JSON "
                "(bez markdown ograda i bez teksta prije/poslije) koji zadovoljava ovu JSON shemu:\n"
                + json.dumps(schema, ensure_ascii=False, separators=(",", ":"))).strip()

    if args.max_budget_usd is not None:
        if (not math.isfinite(args.max_budget_usd)) or args.max_budget_usd <= 0:
            print("greska: --max-budget-usd mora biti konacan broj > 0", file=sys.stderr)
            return 2
    fallback_model = str(args.fallback_model or "").strip()
    if len(fallback_model) > 120 or any(ord(c) < 32 for c in fallback_model):
        print("greska: --fallback-model nije validan", file=sys.stderr)
        return 2

    disabled_tools = _parse_disabled_tools(args.disabled_tools)
    allowed_tools = None
    if disabled_tools:
        names, err = _fetch_tool_names(args.url, token, timeout=min(15, max(2, args.timeout)))
        if err:
            print("greska: --disabled-tools ne moze doci do liste alata: %s" % err, file=sys.stderr)
            return 2
        known = set(names)
        unknown = [n for n in disabled_tools if n not in known]
        if unknown:
            print("greska: nepoznat alat u --disabled-tools: %s" % ",".join(unknown[:8]),
                  file=sys.stderr)
            return 2
        dis = set(disabled_tools)
        allowed_tools = [n for n in names if n not in dis]
        if not allowed_tools:
            print("greska: --disabled-tools iskljucuje sve alate", file=sys.stderr)
            return 2

    args.url = _chat_url(args.url)
    state = _load_cli_state()
    saved_sid = str((state.get("last_sid") or {}).get(args.url) or "")
    if args.sid:
        sid = args.sid
    elif args.cont and saved_sid:
        sid = saved_sid
    elif args.cont:
        sid = "cli-%d" % os.getpid()
    else:
        sid = "cli-%d" % os.getpid()
    args.sid = sid
    if args.permission_mode:
        ok_m, err_m = _set_permission_mode(args.url, sid, args.permission_mode, token, timeout=15)
        if not ok_m:
            print("greska: permission-mode '%s' nije postavljen: %s" % (args.permission_mode, err_m),
                  file=sys.stderr)
            return 2

    body = {"text": text, "sid": args.sid, "max_steps": args.max_steps, "timeout": args.timeout}
    if args.model:
        body["model"] = args.model
    if args.max_budget_usd is not None:
        body["max_cost_usd"] = float(args.max_budget_usd)
    if fallback_model:
        body["fallback_model"] = fallback_model
    if allowed_tools is not None:
        body["tools"] = allowed_tools

    headers = {"Content-Type": "application/json"}
    if token:
        headers["X-Token"] = token

    if schema is not None:
        return _run_json_schema(args, body, headers, state, sid, schema, token)

    want_stream = (not args.json) and (
        args.stream or (not args.no_stream and _stdout_isatty()))
    if want_stream:
        handled, rc = _run_stream(args, body, headers, state, sid)
        if handled:
            return rc

    return _run_blocking(args, body, headers, state, sid)


if __name__ == "__main__":
    raise SystemExit(cli_run())
