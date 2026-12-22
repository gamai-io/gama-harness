#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GAMA harness usage/cost statistika (stdlib only, read-only).

Izvori (svi opcioni, fajl moze i ne postojati):
  /var/log/gama/harness_req.jsonl     po zahtjevu: engine, total_ms, ok, cached,
                                      fallback_used, tool_calls/tool_errors, ts, sid
  <workdir>/out/usage.jsonl           tokeni po LLM pozivu: prompt_tokens, cache_hit_tokens
                                      (nema model/sid -> samo dnevni nivo)
  <workdir>/out/cost.jsonl            po LLM pozivu: model, prompt, completion, add_usd, sid, ts
  <workdir>/out/audit.jsonl           privilegovani alati: tool, ok, ts (ako postoji)
  <workdir>/prices.json               model -> {in_per_1m, out_per_1m}; nepoznat = null

Primjeri:
  python3 gama_stats.py --days 7
  python3 gama_stats.py --days 1 --by engine
  python3 gama_stats.py --days 30 --by day,model,engine,tool --json

Napomena o pokrivenosti (ne izmisljamo brojeve):
  - engine/dan: latencija i ok_rate iz harness_req.jsonl (svi zahtjevi).
  - model: samo LLM pozivi koji su prosli costguard (cost.jsonl); ostali modeli
    se ne mogu pripisati jer usage.jsonl ne nosi model.
  - tokeni po danu: usage.jsonl (ulaz + cache hit) i cost.jsonl (izlaz).
  - alat: audit.jsonl nosi IMENA alata; ako ga nema, prikazuje se agregat
    tool_calls/tool_errors iz harness_req.jsonl bez imena alata.
"""

import argparse
import datetime as _dt
import json
import os
import sys
import time
from collections import defaultdict

WORKDIR = os.environ.get("GAMA_HARNESS_WORKDIR", "/opt/gama-harness")
REQ_LOG = os.environ.get("GAMA_REQ_LOG", "/var/log/gama/harness_req.jsonl")
USAGE_LOG = os.environ.get("GAMA_USAGE_LOG", os.path.join(WORKDIR, "out", "usage.jsonl"))
COST_LOG = os.environ.get("GAMA_COST_LOG", os.path.join(WORKDIR, "out", "cost.jsonl"))
AUDIT_LOG = os.environ.get("GAMA_AUDIT_LOG", os.path.join(WORKDIR, "out", "audit.jsonl"))
PRICES_PATH = os.environ.get("GAMA_PRICES_JSON", os.path.join(WORKDIR, "prices.json"))

DAY = 86400.0
JOIN_WINDOW = 900.0  # sekundi: max razmak cost<->req pri spajanju po sid


# ------------------------------------------------------------------ helpers
def _num(v):
    try:
        if v is None or v == "" or isinstance(v, bool):
            return None
        return float(v)
    except (TypeError, ValueError):
        return None


def _int(v):
    n = _num(v)
    return int(n) if n is not None else 0


def _ts(v):
    n = _num(v)
    if n is None:
        return None
    return n / 1000.0 if n > 1e11 else n


def load_jsonl(path):
    """Vrati listu dictova; neispravne linije preskace (read-only)."""
    out = []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if isinstance(d, dict):
                    out.append(d)
    except OSError:
        return out
    return out


def day_key(ts):
    return time.strftime("%Y-%m-%d", time.localtime(ts))


def percentile(values, pct):
    """Nearest-rank percentile (p50/p95); None za praznu listu."""
    if not values:
        return None
    s = sorted(values)
    if len(s) == 1:
        return s[0]
    k = max(0, min(len(s) - 1, int(round((pct / 100.0) * (len(s) - 1)))))
    return s[k]


def counts_name(v):
    v = (v or "").strip()
    return v if v else "(nepoznato)"


# ------------------------------------------------------------------ prices
def load_prices(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def price_for(prices, model):
    e = prices.get(model)
    if not isinstance(e, dict):
        return None
    i = _num(e.get("in_per_1m"))
    o = _num(e.get("out_per_1m"))
    if i is None or o is None:
        return None
    return i, o


def cost_from_prices(prices, model, tok_in, tok_out):
    """USD iz prices.json; None ako model/cijena nije poznata."""
    p = price_for(prices, model)
    if p is None:
        return None
    return (tok_in / 1e6) * p[0] + (tok_out / 1e6) * p[1]


# ------------------------------------------------------------------ join
def join_cost_to_req(reqs, costs):
    """Za svaki cost red nadji req istog sid-a najblizi po ts.

    Vraca listu (cost_row, req_row|None). Cost bez sid-a ostaje nespojen.
    """
    by_sid = defaultdict(list)
    for r in reqs:
        s = r.get("sid")
        t = _ts(r.get("ts"))
        if s and t is not None:
            by_sid[str(s)].append((t, r))
    for lst in by_sid.values():
        lst.sort(key=lambda x: x[0])
    joined = []
    for c in costs:
        s = c.get("sid")
        t = _ts(c.get("ts"))
        best = None
        if s and t is not None:
            for rt, rr in by_sid.get(str(s), ()):
                d = abs(rt - t)
                if d <= JOIN_WINDOW and (best is None or d < best[0]):
                    best = (d, rr)
        joined.append((c, best[1] if best else None))
    return joined


# ------------------------------------------------------------------ aggregate
def empty_acc():
    return {
        "count": 0,        # broj zahtjeva/callova
        "ms": [],
        "ok": 0,
        "ok_n": 0,         # koliko redova ima ok polje (za ok_rate)
        "cached": 0,
        "fallback": 0,
        "tool_calls": 0,
        "tool_errors": 0,
        "cache_hit_tokens": 0,
        "tokens_in": 0,
        "tokens_out": 0,
        "cost_usd": 0.0,
        "cost_known": False,
        "models": set(),
    }


def finalize(acc):
    n = acc["count"]
    ok_rate = (acc["ok"] / acc["ok_n"]) if acc["ok_n"] else None
    return {
        "count": n,
        "p50_ms": percentile(acc["ms"], 50),
        "p95_ms": percentile(acc["ms"], 95),
        "ok_rate": round(ok_rate, 4) if ok_rate is not None else None,
        "fallback": acc["fallback"],
        "cached": acc["cached"],
        "tool_calls": acc["tool_calls"],
        "tool_errors": acc["tool_errors"],
        "cache_hit_tokens": acc["cache_hit_tokens"],
        "tokens_in": acc["tokens_in"] if acc["tokens_in"] else None,
        "tokens_out": acc["tokens_out"] if acc["tokens_out"] else None,
        "cost_usd": round(acc["cost_usd"], 6) if acc["cost_known"] else None,
        "models": sorted(acc["models"]),
    }


def build(days, group_by, prices):
    now = time.time()
    since = now - days * DAY
    notes = []

    reqs_all = load_jsonl(REQ_LOG)
    reqs = []
    for r in reqs_all:
        t = _ts(r.get("ts"))
        if t is not None and t >= since:
            r["_ts"] = t
            reqs.append(r)
    if reqs_all:
        bad = sum(1 for r in reqs_all if _ts(r.get("ts")) is None)
        if bad:
            notes.append("harness_req: %d redova bez ispravnog ts preskoceno" % bad)
    if not reqs:
        notes.append("nema zahtjeva u harness_req.jsonl za zadati period")

    usage = []
    for u in load_jsonl(USAGE_LOG):
        t = _ts(u.get("ts"))
        if t is not None and t >= since:
            u["_ts"] = t
            usage.append(u)

    costs_all = load_jsonl(COST_LOG)
    costs = []
    skipped_selftest = 0
    for c in costs_all:
        t = _ts(c.get("ts"))
        if t is None or t < since:
            continue
        # costguard self-test redovi nisu produkcijski promet (10M tokena u testu)
        if str(c.get("sid") or "").startswith("selftest-"):
            skipped_selftest += 1
            continue
        c["_ts"] = t
        costs.append(c)
    if skipped_selftest:
        notes.append("preskoceno %d selftest cost redova (sid selftest-*)" % skipped_selftest)

    joined = join_cost_to_req(reqs, costs)
    joined_ok = sum(1 for _c, r in joined if r is not None)
    if costs and joined_ok < len(costs):
        notes.append("cost.jsonl: %d/%d LLM poziva spojeno sa zahtjevom po sid-u"
                     % (joined_ok, len(costs)))
    if usage:
        notes.append("usage.jsonl nema model/sid -> tokeni ulaz po danu, ne po modelu")

    # ---- acc skupovi
    acc = defaultdict(empty_acc)

    # requests -> dan / engine / (ukupno)
    for r in reqs:
        d = day_key(r["_ts"])
        eng = counts_name(r.get("engine"))
        ms = _num(r.get("total_ms"))
        okv = r.get("ok")
        for key in (("day", d), ("engine", eng)):
            a = acc[key]
            a["count"] += 1
            if ms is not None:
                a["ms"].append(ms)
            if isinstance(okv, bool):
                a["ok_n"] += 1
                a["ok"] += 1 if okv else 0
            if r.get("fallback_used") is True:
                a["fallback"] += 1
            if r.get("cached") is True:
                a["cached"] += 1
            a["tool_calls"] += _int(r.get("tool_calls"))
            a["tool_errors"] += _int(r.get("tool_errors"))

    # cost -> model / engine (preko sid join) / dan
    # NAPOMENA: cost red je LLM poziv, ne novi HTTP zahtjev -> u "day"/"engine"
    # grupe dodaje SAMO tokene/cost/model (count/ms/ok ostaju iz harness_req).
    for c, r in joined:
        model = counts_name(c.get("model"))
        tok_in = _int(c.get("prompt"))
        tok_out = _int(c.get("completion"))
        add = _num(c.get("add_usd"))
        d = day_key(c["_ts"])
        attach = [("day", d), ("model", model)]
        if r is not None:
            attach.append(("engine", counts_name(r.get("engine"))))
        for key in attach:
            a = acc[key]
            a["models"].add(model)
            a["tokens_in"] += tok_in
            a["tokens_out"] += tok_out
            if add is not None:
                a["cost_usd"] += add
                a["cost_known"] = True
        # model dimenzija: broj LLM poziva + latencija spojenog zahtjeva
        m = acc[("model", model)]
        m["count"] += 1
        if r is not None:
            ms = _num(r.get("total_ms"))
            if ms is not None:
                m["ms"].append(ms)
            if isinstance(r.get("ok"), bool):
                m["ok_n"] += 1
                m["ok"] += 1 if r.get("ok") else 0
            if r.get("fallback_used") is True:
                m["fallback"] += 1

    # usage tokeni -> dan / (ukupno)
    for u in usage:
        d = day_key(u["_ts"])
        hit = _int(u.get("cache_hit_tokens")) or _int(u.get("cached_tokens"))
        tin = _int(u.get("prompt_tokens"))
        for key in (("day", d),):
            a = acc[key]
            a["cache_hit_tokens"] += hit
            a["tokens_in"] += tin

    # ---- tool dimenzija
    audits = []
    for a in load_jsonl(AUDIT_LOG):
        t = _ts(a.get("ts"))
        if t is not None and t >= since:
            a["_ts"] = t
            audits.append(a)
    if not audits:
        for r in reqs:
            if _int(r.get("tool_calls")) or _int(r.get("tool_errors")):
                a = acc[("tool", "(bez imena alata)")]
                a["count"] += 1
                a["tool_calls"] += _int(r.get("tool_calls"))
                a["tool_errors"] += _int(r.get("tool_errors"))
                if isinstance(r.get("ok"), bool):
                    a["ok_n"] += 1
                    a["ok"] += 1 if r.get("ok") else 0
                ms = _num(r.get("total_ms"))
                if ms is not None:
                    a["ms"].append(ms)
        if acc.get(("tool", "(bez imena alata)"), {}).get("count"):
            notes.append("nema zapisa u out/audit.jsonl -> alat prikazan kao agregat, bez imena")
    else:
        for a in audits:
            tname = counts_name(a.get("tool"))
            g = acc[("tool", tname)]
            g["count"] += 1
            if isinstance(a.get("ok"), bool):
                g["ok_n"] += 1
                g["ok"] += 1 if a.get("ok") else 0

    # ---- rezultat
    rows = []
    for dim in group_by:
        for (d, name), a in sorted(acc.items(), key=lambda kv: (kv[0][0], -kv[1]["count"])):
            if d != dim or a["count"] == 0:
                continue
            rec = {"dim": dim, "key": name}
            rec.update(finalize(a))
            rows.append(rec)

    # ukupno: zahtjevi + tokeni + cost (bez dupliranja)
    tot = empty_acc()
    for r in reqs:
        ms = _num(r.get("total_ms"))
        tot["count"] += 1
        if ms is not None:
            tot["ms"].append(ms)
        if isinstance(r.get("ok"), bool):
            tot["ok_n"] += 1
            tot["ok"] += 1 if r.get("ok") else 0
        if r.get("fallback_used") is True:
            tot["fallback"] += 1
        if r.get("cached") is True:
            tot["cached"] += 1
        tot["tool_calls"] += _int(r.get("tool_calls"))
        tot["tool_errors"] += _int(r.get("tool_errors"))
    for u in usage:
        tot["cache_hit_tokens"] += _int(u.get("cache_hit_tokens")) or _int(u.get("cached_tokens"))
        tot["tokens_in"] += _int(u.get("prompt_tokens"))
    for c, _r in joined:
        tot["tokens_out"] += _int(c.get("completion"))
        add = _num(c.get("add_usd"))
        if add is not None:
            tot["cost_usd"] += add
            tot["cost_known"] = True
        if _r is None:
            tot["tokens_in"] += _int(c.get("prompt"))
    total_rec = finalize(tot)

    # cost fallback iz prices.json (kad add_usd nema)
    if total_rec["cost_usd"] is None and total_rec["tokens_out"] and total_rec["tokens_in"]:
        guess = cost_from_prices(prices, "deepseek", total_rec["tokens_in"], total_rec["tokens_out"])
        if guess is not None:
            total_rec["cost_usd"] = round(guess, 6)
            notes.append("ukupan cost procijenjen iz prices.json (nema add_usd)")

    return {
        "window": {
            "days": days,
            "since": _dt.datetime.fromtimestamp(since).strftime("%Y-%m-%dT%H:%M:%S"),
            "until": _dt.datetime.fromtimestamp(now).strftime("%Y-%m-%dT%H:%M:%S"),
            "files": {
                "requests": REQ_LOG,
                "usage": USAGE_LOG,
                "cost": COST_LOG,
                "audit": AUDIT_LOG,
                "prices": PRICES_PATH,
            },
        },
        "by": group_by,
        "total": total_rec,
        "rows": rows,
        "notes": notes,
    }


def _fmt(v, nd=0):
    if v is None:
        return "-"
    if isinstance(v, float):
        return ("%%.%df" % nd) % v
    return str(v)


def print_text(res):
    w = res["window"]
    print("GAMA stats  %s -> %s  (%d dana)" % (w["since"], w["until"], w["days"]))
    t = res["total"]
    print("UKUPNO: n=%s  p50=%sms  p95=%sms  ok=%s  fallback=%s  cache_hit_tok=%s  "
          "tok_in=%s  tok_out=%s  cost=$%s" % (
              t["count"], _fmt(t["p50_ms"]), _fmt(t["p95_ms"]),
              ("%.1f%%" % (100 * t["ok_rate"])) if t["ok_rate"] is not None else "-",
              t["fallback"], t["cache_hit_tokens"], _fmt(t["tokens_in"]),
              _fmt(t["tokens_out"]), _fmt(t["cost_usd"], 4)))
    for dim in res["by"]:
        rows = [r for r in res["rows"] if r["dim"] == dim]
        if not rows:
            print("\n[%s] (nema podataka)" % dim)
            continue
        print("\n[%s] %d grupa" % (dim, len(rows)))
        print("%-28s %6s %8s %8s %7s %6s %10s %10s %9s %9s" % (
            "KEY", "N", "P50ms", "P95ms", "OK%", "FB", "CACHE_HIT", "TOK_IN", "TOK_OUT", "COST$"))
        print("-" * 118)
        for r in rows:
            okp = ("%.1f" % (100 * r["ok_rate"])) if r["ok_rate"] is not None else "-"
            print("%-28s %6d %8s %8s %7s %6d %10d %10s %9s %9s" % (
                r["key"][:28], r["count"], _fmt(r["p50_ms"]), _fmt(r["p95_ms"]), okp,
                r["fallback"], r["cache_hit_tokens"], _fmt(r["tokens_in"]),
                _fmt(r["tokens_out"]), _fmt(r["cost_usd"], 4)))
    if res["notes"]:
        print("\nNAPOMENE:")
        for n in res["notes"]:
            print(" - %s" % n)


def main():
    ap = argparse.ArgumentParser(description="GAMA harness usage/cost statistika (read-only)")
    ap.add_argument("--days", type=int, default=7, help="period u danima (default 7)")
    ap.add_argument("--by", default="day", help="day|model|engine|tool (moze comma lista)")
    ap.add_argument("--json", action="store_true", help="JSON izlaz")
    args = ap.parse_args()

    dims = [d.strip().lower() for d in (args.by or "").split(",") if d.strip()]
    valid = ("day", "model", "engine", "tool")
    bad = [d for d in dims if d not in valid]
    if bad or not dims:
        print("GRESKA: --by mora biti %s (dobio %r)" % ("|".join(valid), args.by))
        return 2
    if args.days < 1:
        print("GRESKA: --days mora biti >= 1")
        return 2

    prices = load_prices(PRICES_PATH)
    res = build(args.days, dims, prices)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        print_text(res)
    return 0


if __name__ == "__main__":
    sys.exit(main())
