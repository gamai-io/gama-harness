#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama-agents — thin CLI for background subagents and session roster.

Uses only existing harness HTTP endpoints:
  GET  /subagents/status   (active + background subagents)
  GET  /agents/view        (session roster)
  POST /subagents/cancel   (stop by id or all=true)

No new server state; no restart required.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from gama_http_client import get_api, get_token, post_json  # noqa: E402
from gama_cli_run import DEFAULT_URL, _chat_url  # noqa: E402


def _api_url_default():
    return os.environ.get("GAMA_HARNESS_URL") or DEFAULT_URL


def _find_item(items, ident):
    ident = str(ident or "").strip()
    if not ident:
        return None
    for key in ("id", "bg_id", "sub_sid"):
        for x in items or []:
            if isinstance(x, dict) and str(x.get(key) or "") == ident:
                return dict(x)
    return None


def _safe_ts(v):
    try:
        return float(v or 0)
    except Exception:
        return 0.0


def _is_active_status(st):
    return str(st or "").lower() in ("running", "queued", "pending", "starting", "in_progress")


def _status_payload(args, token):
    d, err = get_api(args.url, "/subagents/status", token, timeout=args.timeout)
    if err:
        return None, err
    if not isinstance(d, dict):
        return None, "neispravan odgovor"
    if d.get("ok") is False:
        return None, str(d.get("err") or "subagents/status failed")
    return d, None


def _clean_out(text, limit=160):
    s = "".join(" " if (ord(ch) < 32 or ord(ch) == 127) else ch for ch in str(text or ""))
    s = " ".join(s.split())
    return s[:limit]


def _fmt_item(x, full=False):
    x = x if isinstance(x, dict) else {}
    ident = _clean_out(x.get("id") or x.get("bg_id") or x.get("sub_sid") or "", 80)
    st = _clean_out(x.get("status") or ("done" if x.get("ok") else "unknown"), 40)
    task = _clean_out(x.get("task") or x.get("description") or "", 80)
    say = _clean_out(x.get("say") or x.get("err") or "", 400 if full else 80)
    if not full:
        say = say[:80]
    return "%-22s %-9s %s%s" % (ident[:22], st[:9], task, (" — " + say) if say else "")


def _all_items(d):
    out = []
    for k in ("active", "background"):
        for x in (d.get(k) or []):
            if isinstance(x, dict):
                out.append(x)
    return out


def _cmd_list(args, token):
    d, err = _status_payload(args, token)
    if err:
        print("greska: %s" % err, file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(d, ensure_ascii=False, indent=2))
        return 0
    items = _all_items(d)
    for x in sorted(items, key=lambda z: _safe_ts(z.get("ts")), reverse=True):
        print(_fmt_item(x))
    print("active=%d background=%d running=%s" % (
        len(d.get("active") or []), len(d.get("background") or []), d.get("running", 0)))
    return 0


def _cmd_sessions(args, token):
    path = "/agents/view?limit=%d%s" % (max(1, min(200, int(args.limit))), "&all=1" if args.all else "")
    d, err = get_api(args.url, path, token, timeout=args.timeout)
    if err:
        print("greska: %s" % err, file=sys.stderr)
        return 2
    if d.get("ok") is False:
        if args.json:
            print(json.dumps(d, ensure_ascii=False, indent=2))
        else:
            print("greska: %s" % str(d.get("err") or "agents/view failed")[:200], file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(d, ensure_ascii=False, indent=2))
        return 0
    for a in (d.get("agents") or []):
        if not isinstance(a, dict):
            continue
        print("%-14s %-28s %-18s %s" % (
            str(a.get("state") or "")[:14], str(a.get("sid") or "")[:28],
            str(a.get("name") or "")[:18], str(a.get("title") or "")[:70]))
    print("total=%s counts=%s" % (d.get("total", 0), json.dumps(d.get("counts") or {}, ensure_ascii=False)))
    return 0


def _watch(args, token, ident, follow):
    deadline = time.time() + max(0.0, float(args.max_wait))
    last = None
    while True:
        d, err = _status_payload(args, token)
        if err:
            print("greska: %s" % err, file=sys.stderr)
            return 2
        items = _all_items(d)
        item = _find_item(items, ident)
        if item is None:
            if args.json:
                print(json.dumps({"ok": False, "err": "subagent not found", "id": ident}, ensure_ascii=False))
            else:
                print("nije nadjen subagent: %s" % ident, file=sys.stderr)
            return 1
        st = str(item.get("status") or "")
        if args.json:
            last = item
        else:
            line = _fmt_item(item, full=True)
            if line != last:
                print(line)
                last = line
        if not follow:
            if args.json:
                print(json.dumps({"ok": True, "subagent": item}, ensure_ascii=False, indent=2))
            return 0
        if st and not _is_active_status(st):
            if args.json:
                print(json.dumps({"ok": bool(item.get("ok", st == "done")), "subagent": item},
                                 ensure_ascii=False, indent=2))
            ok_done = bool(item.get("ok") is True or (st == "done" and item.get("ok") is not False))
            return 0 if ok_done else 1
        if time.time() >= deadline:
            if args.json:
                print(json.dumps({"ok": False, "timeout": True, "subagent": item},
                                 ensure_ascii=False, indent=2))
            else:
                print("timeout (%ss): jos je running" % args.max_wait, file=sys.stderr)
            return 1
        time.sleep(max(0.1, min(10.0, float(args.interval))))


def _cmd_stop(args, token):
    body = {"all": True} if args.all else {"id": str(args.id or "")}
    if not args.all and not str(args.id or "").strip():
        print("greska: stop trazi <id> ili --all", file=sys.stderr)
        return 2
    try:
        from gama_cli_run import _api_root_url
        root = _api_root_url(args.url)
    except Exception:
        root = ""
    if not root:
        print("greska: neispravan URL", file=sys.stderr)
        return 2
    d, err = post_json(root + "/subagents/cancel", body, token, timeout=max(5, args.timeout))
    if err:
        print("greska: %s" % err, file=sys.stderr)
        return 2
    ok = bool(d.get("ok"))
    if args.json:
        print(json.dumps(d, ensure_ascii=False, indent=2))
    else:
        for c in (d.get("cancelled") or []):
            print("cancelled %s" % (c.get("id") if isinstance(c, dict) else c))
        if not ok:
            print("greska: %s" % str(d.get("err") or "cancel failed"), file=sys.stderr)
    return 0 if ok else 1


def _add_sub_common(sp):
    sp.add_argument("--url", default=argparse.SUPPRESS, help="harness base URL")
    sp.add_argument("--token", default=argparse.SUPPRESS)
    sp.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                    help="machine-readable JSON output")
    sp.add_argument("--timeout", type=float, default=argparse.SUPPRESS)


def build_parser():
    p = argparse.ArgumentParser(prog="gama-agents",
                                description="GAMA background subagent/session CLI (HTTP client)")
    p.add_argument("--url", default=_api_url_default(), help="harness base URL")
    p.add_argument("--token", default=os.environ.get("GAMA_TOKEN") or os.environ.get("GAMA_HARNESS_TOKEN") or "")
    p.add_argument("--json", action="store_true", help="machine-readable JSON output")
    p.add_argument("--timeout", type=float, default=15.0, help="HTTP timeout seconds")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("list", aliases=["status"], help="list active/background subagents")
    _add_sub_common(sp)
    sp.set_defaults(func=_cmd_list)

    sp = sub.add_parser("sessions", help="show session roster (/agents/view)")
    _add_sub_common(sp)
    sp.add_argument("--limit", type=int, default=50)
    sp.add_argument("--all", action="store_true", help="include benchmark/hidden sessions")
    sp.set_defaults(func=_cmd_sessions)

    for nm, help_txt in (("logs", "show subagent task/result (optionally follow)"),
                         ("attach", "attach/follow a running subagent")):
        sp = sub.add_parser(nm, help=help_txt)
        _add_sub_common(sp)
        sp.add_argument("id", help="bg_... / sub-... id")
        sp.add_argument("--follow", action="store_true", default=(nm == "attach"),
                        help="poll until finished")
        sp.add_argument("--interval", type=float, default=1.0)
        sp.add_argument("--max-wait", type=float, default=60.0)
        sp.set_defaults(func=lambda a, t, _f=(nm == "attach"): _watch(
            a, t, a.id, bool(a.follow or _f)))

    sp = sub.add_parser("wait", help="wait until subagent finishes")
    _add_sub_common(sp)
    sp.add_argument("id", help="bg_... / sub-... id")
    sp.add_argument("--interval", type=float, default=1.0)
    sp.add_argument("--max-wait", type=float, default=60.0)
    sp.set_defaults(func=lambda a, t: _watch(a, t, a.id, True))

    for nm in ("stop", "cancel"):
        sp = sub.add_parser(nm, help="cancel subagent by id or --all")
        _add_sub_common(sp)
        sp.add_argument("id", nargs="?", default="")
        sp.add_argument("--all", action="store_true", help="cancel all running (admin token)")
        sp.set_defaults(func=_cmd_stop)
    return p


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    token = get_token(args.token)
    return int(args.func(args, token))


if __name__ == "__main__":
    raise SystemExit(main())
