#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_offpeak.py — OFF_PEAK_V1: non-critical jobs outside working hours.

Why: batch/off-peak jobs (embedding, dataset refresh, VACUUM, index)
should not run during working hours. This scheduler runs them at night, one by one,
with logging and measurement. It does not touch active services.

Usage:
  python3 gama_offpeak.py --list
  python3 gama_offpeak.py --run                 # all tasks
  python3 gama_offpeak.py --run --only vacuum
  python3 gama_offpeak.py --run --night-only    # only 22:00-07:00
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import time
from datetime import datetime

HARNESS = "/opt/gama-harness"
LOG = os.path.join(HARNESS, "out", "offpeak.log")
REPORT = os.path.join(HARNESS, "out", "offpeak_last.json")


def _log(msg: str):
    line = "[%s] %s" % (datetime.now().strftime("%F %T"), msg)
    print(line, flush=True)
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def _run_cmd(argv, timeout=1800):
    t = time.time()
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, cwd=HARNESS)
        return {"ok": p.returncode == 0, "rc": p.returncode,
                "ms": int((time.time() - t) * 1000),
                "out": (p.stdout or "")[-800:], "err": (p.stderr or "")[-400:]}
    except Exception as e:
        return {"ok": False, "err": str(e)[:300], "ms": int((time.time() - t) * 1000)}


# ---------------- zadaci ----------------
def task_vacuum():
    """VACUUM/optimize SQLite databases (ledger, receipts, caches) — at night, without locking the UI."""
    dbs = ["_token_ledger.db", "_gtl_receipts.db", "_decision_cache.db", "_exact_cache.db"]
    res = {}
    for db in dbs:
        p = os.path.join(HARNESS, db)
        if not os.path.exists(p):
            res[db] = "nema"
            continue
        t = time.time()
        try:
            c = sqlite3.connect(p, timeout=30)
            c.execute("PRAGMA optimize")
            c.execute("VACUUM")
            c.close()
            res[db] = "ok %d ms" % int((time.time() - t) * 1000)
        except Exception as e:
            res[db] = "err %s" % str(e)[:80]
    return {"ok": True, "detail": res}


def task_dataset_refresh():
    """Refresh DPO/tier datasets from ledger/receipts (deterministic, without LLM)."""
    out = {}
    for script, args in [
        ("dpo_near_miss.py", ["--db", "_gtl_receipts.db", "--output", "dpo_near_miss.jsonl"]),
        ("tier_dataset_v2.py", []),
    ]:
        p = os.path.join(HARNESS, script)
        if not os.path.exists(p):
            out[script] = "nema"
            continue
        out[script] = _run_cmd([sys.executable, p] + args, timeout=900)
    return {"ok": all(v == "nema" or (isinstance(v, dict) and v.get("ok")) for v in out.values()),
            "detail": out}


def task_embed_backfill():
    """Populate embedding row (if service is running); otherwise skip without error."""
    p = os.path.join(HARNESS, "gama_embed_queue.py")
    if not os.path.exists(p):
        return {"ok": True, "detail": "nema gama_embed_queue.py"}
    return _run_cmd([sys.executable, p, "--once"], timeout=1800)


def task_logs_rotate():
    """Archive large logs older than 7 days (without deleting data)."""
    import glob
    moved = []
    cutoff = time.time() - 7 * 86400
    for pattern in ("out/*.jsonl", "*.log"):
        for f in glob.glob(os.path.join(HARNESS, pattern)):
            try:
                if os.path.getmtime(f) < cutoff and os.path.getsize(f) > 50 * 1024 * 1024:
                    dst = f + ".old"
                    os.replace(f, dst)
                    moved.append(os.path.basename(dst))
            except Exception:
                pass
    return {"ok": True, "detail": {"moved": moved}}


TASKS = {
    "vacuum": ("SQLite optimize + VACUUM (ledger/receipts/keševi)", task_vacuum),
    "dataset": ("Refresh DPO i tier dataseta iz dokaza", task_dataset_refresh),
    "embed": ("Embedding backfill (ako servis radi)", task_embed_backfill),
    "logs": ("Arhiva velikih logova >7 dana", task_logs_rotate),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--only", default="")
    ap.add_argument("--night-only", action="store_true")
    a = ap.parse_args()

    if a.list or not a.run:
        for k, (desc, _) in TASKS.items():
            print("%-10s %s" % (k, desc))
        return 0

    if a.night_only:
        h = datetime.now().hour
        if not (h >= 22 or h < 7):
            _log("OFF_PEAK: van noćnog prozora (%02d h) — preskačem" % h)
            return 0

    names = [a.only] if a.only else list(TASKS.keys())
    results = {}
    t0 = time.time()
    for n in names:
        if n not in TASKS:
            _log("nepoznat zadatak: %s" % n)
            continue
        desc, fn = TASKS[n]
        _log("START %s — %s" % (n, desc))
        r = fn()
        results[n] = r
        _log("%s %s (%s)" % ("OK  " if r.get("ok") else "FAIL", n, json.dumps(r.get("detail"))[:300]))

    rep = {"ts": datetime.now().isoformat(timespec="seconds"),
           "total_ms": int((time.time() - t0) * 1000),
           "ok": all(r.get("ok") for r in results.values()),
           "results": results}
    try:
        os.makedirs(os.path.dirname(REPORT), exist_ok=True)
        with open(REPORT, "w", encoding="utf-8") as f:
            json.dump(rep, f, indent=2, ensure_ascii=False)
    except Exception:
        pass
    _log("DONE total=%d ms ok=%s" % (rep["total_ms"], rep["ok"]))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
