# -*- coding: utf-8 -*-
"""Missions-lite: mission state + fix-item injection when validation fails.

A mission has an objective, a list of items and a validation loop:
  - passing validation marks it verified;
  - failed validation appends fix items (deterministic from failures or fix_fn) and
    retries up to max_rounds; exceeding the cap marks it failed.
State is persisted as 0600 JSON under ~/.gamacode/missions (GAMA_MISSIONS_DIR).
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
import secrets
import sys
import tempfile
import time

VERSION = "MISSIONS_LITE_V1"
MAX_ITEMS = 200
MAX_FAILURES_PER_ROUND = 10


def missions_dir():
    return os.path.expanduser(os.environ.get("GAMA_MISSIONS_DIR") or "~/.gamacode/missions")


def _safe_id(mid):
    s = re.sub(r"[^A-Za-z0-9_.-]", "_", str(mid or ""))
    return s[:120] or ("mission-" + secrets.token_hex(4))


def _redact(text):
    s = str(text or "")
    try:
        import gama_redact as _gr
        s = _gr._redact_secrets(s)
    except Exception:
        pass
    s = re.sub(r"\b(?:sk-[A-Za-z0-9_\-]{8,}|ghp_[A-Za-z0-9]{8,}|github_pat_[A-Za-z0-9_]{8,}|AKIA[A-Z0-9]{12,})\b",
               "[REDACTED]", s)
    s = re.sub(r"(?i)\b(password|token|api[_-]?key)\s*[:=]\s*([^\s,;]+)", r"\1=[REDACTED]", s)
    return s


def _to_int(v, default=0, lo=None, hi=None):
    try:
        n = int(float(v))
    except Exception:
        n = int(default)
    if lo is not None and n < lo:
        n = lo
    if hi is not None and n > hi:
        n = hi
    return n


def _write_state(path, state):
    try:
        d = os.path.dirname(path) or "."
        os.makedirs(d, mode=0o700, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".mission-", dir=d)
        try:
            os.chmod(tmp, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(state, f, ensure_ascii=False, indent=1)
            os.replace(tmp, path)
            try:
                os.chmod(path, 0o600)
            except Exception:
                pass
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except Exception:
                    pass
        return True
    except Exception:
        return False


def add_item(mission, title, kind="task", failure=None):
    """Append a pending item (idempotent by title+kind). Returns item dict or None."""
    try:
        items = mission.setdefault("items", [])
        t = _redact(str(title or "").strip())[:300]
        if not t or len(items) >= MAX_ITEMS:
            return None
        k = str(kind or "task")[:24]
        for ex in items:
            if isinstance(ex, dict) and ex.get("title") == t and ex.get("kind") == k and ex.get("status") == "pending":
                return ex
        it = {"id": "it-%d" % (int(mission.get("next_item") or 1)),
              "title": t, "kind": k, "status": "pending"}
        if failure:
            it["failure"] = _redact(str(failure))[:300]
        mission["next_item"] = int(it["id"].split("-", 1)[1]) + 1
        items.append(it)
        return it
    except Exception:
        return None


def new_mission(objective, steps=None, max_rounds=2, mission_id=None):
    objective = _redact(str(objective or "").strip())
    mid = _safe_id(mission_id or ("mission-%s-%s" % (
        time.strftime("%Y%m%d-%H%M%S"), secrets.token_hex(3))))
    st = {
        "version": VERSION,
        "id": mid,
        "objective": objective[:4000],
        "status": "open",
        "round": 0,
        "max_rounds": _to_int(max_rounds, 2, 1, 20),
        "items": [],
        "next_item": 1,
        "fix_rounds": [],
        "last_validation": None,
        "reason": "",
        "created_ts": time.time(),
        "updated_ts": time.time(),
    }
    if steps:
        if not isinstance(steps, (list, tuple)):
            steps = [steps]
        for s in list(steps)[:MAX_ITEMS]:
            if isinstance(s, dict):
                add_item(st, s.get("title") or s.get("task") or "", kind=s.get("kind") or "task")
            else:
                add_item(st, s, kind="task")
    if not st["items"] and objective:
        add_item(st, objective, kind="task")
    return st


def record_validation(mission, ok, failures=None, max_rounds=None):
    """Apply a validation result; on failure add fix items if rounds remain.

    Returns list of newly added fix items (empty if passed/capped).
    """
    if not isinstance(mission, dict):
        return []
    fails = []
    if isinstance(failures, str):
        fails = [failures]
    elif isinstance(failures, (list, tuple)):
        fails = [str(x) for x in failures if str(x or "").strip()]
    fails = [_redact(x)[:300] for x in fails[:MAX_FAILURES_PER_ROUND]] or ([] if ok else ["validation failed"])
    mission["last_validation"] = {"ok": bool(ok), "failures": list(fails),
                                  "ts": time.time()}
    mission["updated_ts"] = time.time()
    if ok:
        mission["status"] = "verified"
        mission["reason"] = "validation passed"
        return []
    if max_rounds is not None:
        mission["max_rounds"] = _to_int(max_rounds, mission.get("max_rounds") or 2, 1, 20)
    if int(mission.get("round") or 0) >= int(mission.get("max_rounds") or 0):
        mission["status"] = "failed"
        mission["reason"] = "max rounds reached (%s)" % mission.get("max_rounds")
        return []
    mission["round"] = int(mission.get("round") or 0) + 1
    added = []
    before_ids = {x.get("id") for x in (mission.get("items") or [])
                  if isinstance(x, dict)}
    for f in fails:
        it = add_item(mission, "Fix: %s" % f, kind="fix", failure=f)
        if it is not None and it.get("id") not in before_ids:
            before_ids.add(it.get("id"))
            added.append(dict(it))
    mission.setdefault("fix_rounds", []).append({
        "round": mission["round"], "failures": list(fails),
        "items": [x.get("id") for x in added], "ts": time.time()})
    mission["status"] = "running"
    mission["reason"] = "validation failed; fix items added"
    return added


def run_mission(objective, validate_fn, fix_fn=None, steps=None, max_rounds=2,
                state_path=None, mission_id=None):
    """Run validation rounds, appending fix items on failures. Never raises."""
    st = new_mission(objective, steps=steps, max_rounds=max_rounds, mission_id=mission_id)
    if not st["objective"]:
        st.update({"status": "error", "reason": "empty objective"})
        return st
    if not callable(validate_fn):
        st.update({"status": "error", "reason": "validate_fn must be callable"})
        return st
    if state_path is None:
        state_path = os.path.join(missions_dir(), st["id"] + ".json")
    st["state_path"] = state_path
    st["status"] = "running"
    _write_state(state_path, st)
    while True:
        try:
            vr = validate_fn(copy.deepcopy(st))
        except Exception as e:
            st.update({"status": "error", "reason": "validate error: %s" % type(e).__name__})
            break
        if isinstance(vr, bool):
            vr = {"ok": vr}
        if not isinstance(vr, dict):
            vr = {"ok": bool(vr)}
        ok = bool(vr.get("ok"))
        failures = vr.get("failures")
        if failures is None:
            failures = vr.get("errors") or []
        if not ok and callable(fix_fn):
            try:
                fx = fix_fn(dict(st), failures if isinstance(failures, list) else [str(failures)])
            except Exception as e:
                st.update({"status": "error", "reason": "fix_fn error: %s" % type(e).__name__})
                break
            if isinstance(fx, dict) and isinstance(fx.get("items"), list) and fx.get("items"):
                failures = fx.get("items")
            elif isinstance(fx, list) and fx:
                failures = fx
        added = record_validation(st, ok, failures)
        if ok or st.get("status") != "running":
            st["updated_ts"] = time.time()
            _write_state(state_path, st)
            break
        if not added and not st.get("items"):
            # safety: no item could be added
            pass
        st["updated_ts"] = time.time()
        _write_state(state_path, st)
    st["updated_ts"] = time.time()
    okw = _write_state(state_path, st)
    if not okw:
        st["persist_error"] = True
        if st.get("status") not in ("verified", "failed", "error"):
            st["status"] = "error"
            st["reason"] = (st.get("reason") or "") + " | state write failed"
    return st


def load_mission(mission_id, directory=None):
    p = os.path.join(os.path.expanduser(directory or missions_dir()), _safe_id(mission_id) + ".json")
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except Exception:
        return None


def list_missions(directory=None, limit=100):
    d = os.path.expanduser(directory or missions_dir())
    out = []
    try:
        names = sorted(x for x in os.listdir(d) if x.endswith(".json") and not x.startswith("."))
    except Exception:
        return out
    for n in names[:max(1, int(limit or 100))]:
        try:
            with open(os.path.join(d, n), encoding="utf-8") as f:
                st = json.load(f)
            if isinstance(st, dict):
                out.append(st)
        except Exception:
            continue
    def _ts(s):
        try:
            return float(s.get("updated_ts") or 0)
        except Exception:
            return 0.0
    out.sort(key=_ts, reverse=True)
    return out[:max(1, int(limit or 100))]

def main(argv=None):
    ap = argparse.ArgumentParser(prog="gama-missions",
                                 description="GAMACODE missions-lite state viewer")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--state-dir", default=None)
    sub = ap.add_subparsers(dest="command", required=True)
    def _common(sp):
        sp.add_argument("--state-dir", default=argparse.SUPPRESS)
        sp.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
    sp = sub.add_parser("list", aliases=["status"], help="list missions")
    _common(sp)
    sp.add_argument("--limit", type=int, default=20)
    sp = sub.add_parser("show", help="show one mission")
    _common(sp)
    sp.add_argument("id")
    args = ap.parse_args(argv)
    directory = args.state_dir or None
    if args.command in ("list", "status"):
        ms = list_missions(directory, limit=args.limit)
        if args.json:
            print(json.dumps(ms, ensure_ascii=False, indent=2))
        else:
            for m in ms:
                print("%-34s %-10s round=%s/%s items=%d" % (
                    m.get("id"), m.get("status"), m.get("round"), m.get("max_rounds"),
                    len(m.get("items") or [])))
            print("total=%d" % len(ms))
        return 0
    m = load_mission(args.id, directory)
    if not m:
        print("greska: misija nije nadjena: %s" % args.id, file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(m, ensure_ascii=False, indent=2))
    else:
        print("mission=%s status=%s round=%s/%s" % (
            m.get("id"), m.get("status"), m.get("round"), m.get("max_rounds")))
        if m.get("reason"):
            print("reason: %s" % m.get("reason"))
        for it in (m.get("items") or []):
            print("  [%s] %s %s" % (it.get("status"), it.get("kind"), it.get("title")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
