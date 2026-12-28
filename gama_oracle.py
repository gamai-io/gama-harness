#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama-oracle — read-only second opinion from another model + usage ledger.

Calls harness /chat with `tools: []` and `max_steps: 1`, so the oracle cannot
execute tools or mutate files. Advice/usage is appended to a 0600 JSONL ledger.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from gama_cli_run import DEFAULT_URL  # noqa: E402
from gama_http_client import chat_post, get_token  # noqa: E402


def ledger_path_default():
    return os.path.expanduser(os.environ.get("GAMA_ORACLE_LEDGER") or "~/.gamacode/oracle_ledger.jsonl")


def _redact_text(text):
    s = str(text or "")
    try:
        import gama_redact as _gr
        s = _gr._redact_secrets(s)
    except Exception:
        pass
    s = re.sub(r"\b(?:sk-[A-Za-z0-9_\-]{8,}|ghp_[A-Za-z0-9]{8,}|github_pat_[A-Za-z0-9_]{8,}|AKIA[A-Z0-9]{12,}|xoxb-[A-Za-z0-9-]{8,})\b",
               "[REDACTED]", s)
    s = re.sub(r"(?i)\b(password|token|api[_-]?key)\s*[:=]\s*([^\s,;]+)", r"\1=[REDACTED]", s)
    s = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{8,}", r"\1[REDACTED]", s)
    return s


def _to_int(v, default=0):
    try:
        return int(float(v))
    except Exception:
        return default


def _to_float(v, default=0.0):
    try:
        return float(v)
    except Exception:
        return default


def _append_ledger(path, rec):
    try:
        d = os.path.dirname(path) or "."
        os.makedirs(d, mode=0o700, exist_ok=True)
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        fd = os.open(path, flags, 0o600)
        try:
            os.write(fd, (json.dumps(rec, ensure_ascii=False) + "\n").encode("utf-8"))
        finally:
            os.close(fd)
        try:
            os.chmod(path, 0o600)
        except Exception:
            pass
        return True
    except Exception:
        return False


def build_prompt(question, primary_answer="", diff="", context=""):
    parts = [
        "Ti si ORACLE — read-only drugi misljenje (second opinion). NE koristi alate, NE mijenjaj fajlove.",
        "Zadatak: %s" % _redact_text(str(question or "").strip()),
    ]
    if primary_answer:
        parts.append("Primarni odgovor / predlog (kriticki provjeri):\n%s" % _redact_text(str(primary_answer))[:8000])
    if diff:
        parts.append("Diff / kod (max 12000 chars):\n%s" % _redact_text(str(diff))[:12000])
    if context:
        parts.append("Kontekst:\n%s" % _redact_text(str(context))[:4000])
    parts.append("Vrati kratko i konkretno: (1) greske/rizici, (2) sta popraviti, (3) eventualno drugaciji pristup. Samo savjet.")
    return "\n\n".join(parts)


def ask_oracle(question, primary_answer="", diff="", context="", model="",
               base_url="", token="", timeout=60, max_tokens=1200,
               max_cost_usd=None, ledger_path=None, sid=None):
    q = str(question or "").strip()
    if not q:
        return {"ok": False, "err": "question is required", "read_only": True}
    prompt = build_prompt(q, primary_answer, diff, context)
    body = {
        "text": prompt,
        "sid": sid or ("oracle-%s" % uuid.uuid4().hex[:10]),
        "tools": [],
        "max_steps": 1,
        "timeout": int(max(5, min(600, timeout or 60))),
    }
    if model:
        body["model"] = str(model)[:120]
    if max_tokens is not None:
        try:
            mt = int(max_tokens)
        except Exception:
            return {"ok": False, "err": "max_tokens must be integer > 0", "read_only": True}
        if mt <= 0:
            return {"ok": False, "err": "max_tokens must be > 0", "read_only": True}
        body["max_tokens_budget"] = mt
    if max_cost_usd is not None:
        try:
            v = float(max_cost_usd)
        except Exception:
            return {"ok": False, "err": "max_cost_usd must be number > 0", "read_only": True}
        if v <= 0:
            return {"ok": False, "err": "max_cost_usd must be > 0", "read_only": True}
        body["max_cost_usd"] = v
        if v <= 0 or not (v == v):
            return {"ok": False, "err": "max_cost_usd must be finite > 0", "read_only": True}
    data, err = chat_post(base_url or DEFAULT_URL, body, token, timeout=timeout + 15)
    if err:
        return {"ok": False, "err": err, "read_only": True}
    if not isinstance(data, dict):
        return {"ok": False, "err": "invalid response", "read_only": True}
    say = str(data.get("say") or "")
    if data.get("ok") is not True and not say.strip():
        return {"ok": False, "err": str(data.get("err") or "chat failed")[:300], "read_only": True}
    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    lp = ledger_path or ledger_path_default()
    rec = {
        "ts": int(time.time()),
        "sid": body["sid"],
        "model": str(data.get("model") or data.get("via") or model or ""),
        "read_only": True,
        "tools": [],
        "chars": len(say),
        "prompt_tokens": _to_int(usage.get("prompt_tokens"), 0),
        "completion_tokens": _to_int(usage.get("completion_tokens"), 0),
        "total_tokens": _to_int(usage.get("total_tokens"), 0) or (
            _to_int(usage.get("prompt_tokens"), 0) + _to_int(usage.get("completion_tokens"), 0)),
        "cost_usd": _to_float(usage.get("cost_usd"), 0.0),
    }
    ok_ledger = _append_ledger(lp, rec)
    return {
        "ok": True,
        "advice": say,
        "model": rec["model"],
        "usage": usage,
        "ledger": lp if ok_ledger else "",
        "ledger_ok": ok_ledger,
        "ledger_error": None if ok_ledger else "ledger write failed",
        "read_only": True,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(prog="gama-oracle",
                                 description="GAMACODE read-only second opinion (no tools) + ledger")
    ap.add_argument("question", nargs="+")
    ap.add_argument("--primary", "--answer", dest="primary", default="", help="primary answer to critique")
    ap.add_argument("--diff", default=None, help="path to diff/code file")
    ap.add_argument("--context", default="")
    ap.add_argument("--model", default="")
    ap.add_argument("--url", default=os.environ.get("GAMA_HARNESS_URL") or DEFAULT_URL)
    ap.add_argument("--token", default=os.environ.get("GAMA_TOKEN") or os.environ.get("GAMA_HARNESS_TOKEN") or "")
    ap.add_argument("--timeout", type=int, default=60)
    ap.add_argument("--max-tokens", type=int, default=1200)
    ap.add_argument("--max-cost-usd", type=float, default=None)
    ap.add_argument("--ledger", default=None)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    q = " ".join(args.question).strip()
    if not q:
        print("greska: prazno pitanje", file=sys.stderr)
        return 2
    diff = ""
    if args.diff:
        try:
            if os.path.getsize(args.diff) > 500_000:
                print("greska: diff fajl je prevelik (max 500000 bajtova)", file=sys.stderr)
                return 2
            diff = open(args.diff, encoding="utf-8", errors="replace").read(500_001)
        except Exception as e:
            print("greska: ne mogu procitati diff: %s" % type(e).__name__, file=sys.stderr)
            return 2
        if len(diff) > 500_000:
            print("greska: diff fajl je prevelik (max 500000 bajtova)", file=sys.stderr)
            return 2
    token = get_token(args.token)
    res = ask_oracle(q, primary_answer=args.primary, diff=diff, context=args.context,
                     model=args.model, base_url=args.url, token=token,
                     timeout=args.timeout, max_tokens=args.max_tokens,
                     max_cost_usd=args.max_cost_usd, ledger_path=args.ledger)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    elif res.get("ok"):
        print(res.get("advice") or "")
    else:
        print("greska: %s" % res.get("err"), file=sys.stderr)
    if res.get("ok"):
        return 0
    return 1 if "err" in res and res.get("err") else 2


if __name__ == "__main__":
    raise SystemExit(main())
