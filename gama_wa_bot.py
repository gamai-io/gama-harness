#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GAMA_WA_BOT_V1 (2026-11-11) - minimalni WhatsApp bot preko WAHA REST API-ja.

Default je DRY-RUN: dohvati poruke, draftuj odgovore kroz harness /chat, NIKAD ne salji.
Slanje je moguce samo sa `--send` I `GAMA_WA_ALLOW_SEND=1`.
Kljuc i token se citaju iz env-a (/etc/gama-harness.env preko gama_secrets); nikad se ne loguju.
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

WAHA_URL = os.environ.get("GAMA_WAHA_URL", "http://127.0.0.1:3000").rstrip("/")
HARNESS_URL = os.environ.get("GAMA_HARNESS_URL", "http://127.0.0.1:7125").rstrip("/")
DEFAULT_SESSION = os.environ.get("GAMA_WAHA_SESSION", "default")
TIMEOUT = float(os.environ.get("GAMA_WA_TIMEOUT", "10"))
CHAT_TIMEOUT = float(os.environ.get("GAMA_WA_CHAT_TIMEOUT", "120"))


def _ensure_env():
    if os.environ.get("GAMA_WAHA_KEY") and os.environ.get("GAMA_HARNESS_TOKEN"):
        return
    try:
        sys.path.insert(0, "/opt/gama-harness")
        import gama_secrets
        gama_secrets.ensure_loaded()
    except Exception:
        pass


def waha_key():
    _ensure_env()
    return (os.environ.get("GAMA_WAHA_KEY") or os.environ.get("WAHA_API_KEY")
            or os.environ.get("WAHA_KEY") or "")


def harness_token():
    _ensure_env()
    return os.environ.get("GAMA_HARNESS_TOKEN") or os.environ.get("GAMA_HC_TOKEN") or ""


def _req(method, url, headers=None, obj=None, timeout=None):
    data = None
    h = dict(headers or {})
    if obj is not None:
        data = json.dumps(obj).encode()
        h.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout or TIMEOUT) as r:
            raw = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:300]
        raise RuntimeError("%s %s: HTTP %s %s" % (method, url, e.code, body))
    except Exception as e:
        raise RuntimeError("%s %s: %s" % (method, url, str(e)[:160]))
    try:
        return json.loads(raw) if raw.strip() else {}
    except ValueError:
        return {"raw": raw[:300]}


def _waha_headers():
    return {"X-Api-Key": waha_key()}


def fetch_sessions():
    d = _req("GET", WAHA_URL + "/api/sessions", headers=_waha_headers())
    out = []
    for s in (d if isinstance(d, list) else []):
        me = s.get("me") or {}
        out.append({"name": s.get("name"), "status": s.get("status"),
                    "me": me.get("id") if isinstance(me, dict) else None})
    return out


def _session_status(session):
    for s in fetch_sessions():
        if s.get("name") == session:
            return s.get("status")
    return None


def fetch_messages(session=None, limit=10, chat_id=None):
    """Zadnje poruke (max `limit`) iz sesije; grupisano po najnovijem chatu."""
    session = session or DEFAULT_SESSION
    status = _session_status(session)
    if status != "WORKING":
        raise RuntimeError("WAHA sesija %s nije spremna (status=%s)" % (session, status))
    if chat_id:
        chats = [chat_id]
    else:
        d = _req("GET", WAHA_URL + "/api/%s/chats?limit=5&offset=0" % session,
                 headers=_waha_headers())
        chats = [c.get("id") for c in (d if isinstance(d, list) else []) if c.get("id")][:5]
    per = max(3, min(50, int(limit)))
    msgs = []
    for cid in chats:
        q = urllib.parse.urlencode({"chatId": cid, "limit": per, "downloadMedia": "false"})
        d = _req("GET", WAHA_URL + "/api/%s/messages?%s" % (session, q), headers=_waha_headers())
        for m in (d if isinstance(d, list) else []):
            msgs.append({
                "id": m.get("id"),
                "chatId": m.get("chatId") or cid,
                "from": m.get("from"),
                "fromMe": bool(m.get("fromMe")),
                "body": m.get("body") or "",
                "timestamp": m.get("timestamp") or 0,
            })
    msgs.sort(key=lambda m: m.get("timestamp") or 0, reverse=True)
    return msgs[:per]


def draft_reply(text, sid="wa-bot"):
    tok = harness_token()
    if not tok:
        raise RuntimeError("GAMA_HARNESS_TOKEN nije postavljen")
    d = _req("POST", HARNESS_URL + "/chat", headers={"X-Token": tok},
             obj={"text": text, "sid": sid}, timeout=CHAT_TIMEOUT)
    reply = d.get("say") or d.get("reply") or d.get("text") or ""
    return {"ok": bool(d.get("ok", True)) and bool(reply), "reply": reply, "err": d.get("err")}


def send_allowed():
    return os.environ.get("GAMA_WA_ALLOW_SEND") == "1"


def send_text(chat_id, text, session=None):
    if not send_allowed():
        raise RuntimeError("slanje iskljuceno (GAMA_WA_ALLOW_SEND != 1)")
    session = session or DEFAULT_SESSION
    obj = {"session": session, "chatId": chat_id, "text": text}
    return _req("POST", WAHA_URL + "/api/sendText", headers=_waha_headers(), obj=obj, timeout=25)


def run_once(session=None, limit=10, dry_run=True, send=False):
    session = session or DEFAULT_SESSION
    msgs = fetch_messages(session=session, limit=limit)
    items = []
    for m in msgs:
        if m.get("fromMe"):
            continue
        try:
            dr = draft_reply(m.get("body") or "", sid="wa-bot")
        except Exception as e:
            dr = {"ok": False, "reply": "", "err": str(e)[:200]}
        it = {"id": m.get("id"), "chatId": m.get("chatId"),
              "in": (m.get("body") or "")[:200], "draft": dr.get("reply", ""),
              "ok": dr.get("ok"), "sent": False, "err": dr.get("err")}
        if send and not dry_run and dr.get("reply"):
            try:
                send_text(m.get("chatId"), dr["reply"], session=session)
                it["sent"] = True
            except Exception as e:
                it["err"] = str(e)[:200]
        items.append(it)
    mode = "send" if (send and not dry_run) else "dry_run"
    return {"ok": True, "session": session, "mode": mode, "count": len(items), "items": items}


def probe(session=None):
    session = session or DEFAULT_SESSION
    out = {"ok": False, "waha_url": WAHA_URL, "session": session,
           "key_present": bool(waha_key()), "harness": HARNESS_URL, "harness_ok": False}
    try:
        out["sessions"] = fetch_sessions()
        st = next((s for s in out["sessions"] if s.get("name") == session), None)
        out["session_status"] = (st or {}).get("status")
        out["ok"] = bool(st) and st.get("status") == "WORKING"
        if st is None:
            out["err"] = "sesija %s ne postoji" % session
        elif not out["ok"]:
            out["err"] = "sesija nije WORKING (status=%s)" % st.get("status")
    except Exception as e:
        out["err"] = str(e)[:200]
    try:
        _req("GET", HARNESS_URL + "/", timeout=5)
        out["harness_ok"] = True
    except Exception:
        pass
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description="GAMA WA bot (dry-run default)")
    p.add_argument("cmd", choices=["probe", "draft", "run"])
    p.add_argument("--session", default=DEFAULT_SESSION)
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--text", default="")
    p.add_argument("--send", action="store_true", help="posalji (trazi i GAMA_WA_ALLOW_SEND=1)")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)

    if a.cmd == "probe":
        res = probe(session=a.session)
    elif a.cmd == "draft":
        text = a.text
        if not text:
            msgs = [m for m in fetch_messages(session=a.session, limit=a.limit) if not m.get("fromMe")]
            text = (msgs[0].get("body") if msgs else "")
        if not text:
            print("nema poruke za draft")
            return 0
        res = draft_reply(text, sid="wa-bot")
        res["in"] = text
    else:
        res = run_once(session=a.session, limit=a.limit, dry_run=not a.send, send=a.send)

    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    elif a.cmd == "probe":
        print("WAHA %s sesija=%s status=%s key=%s harness=%s -> %s" % (
            res.get("waha_url"), res.get("session"), res.get("session_status"),
            "da" if res.get("key_present") else "ne", "ok" if res.get("harness_ok") else "fail",
            "OK" if res.get("ok") else "ERR: " + str(res.get("err"))))
    elif a.cmd == "draft":
        print(res.get("reply") or ("ERR: " + str(res.get("err"))))
    else:
        print("[%s] %d odgovora (poslano 0)" % (res.get("mode"), res.get("count")))
        for it in res.get("items", []):
            print("- %s\n  in : %s\n  out: %s" % (it.get("chatId"), it.get("in")[:80], it.get("draft")[:120]))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
