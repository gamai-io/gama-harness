#!/usr/bin/env python3
"""GAMA harness telemetry — per-request JSONL (stdlib only, thread-safe, never raises).

Usage:
  GAMA_TELEMETRY_PATH=/tmp/x.jsonl python3 gama_telemetry.py --summary --hours 24
  python3 gama_telemetry.py --tail 20

API:
  log_req(rec: dict) -> bool
  summary(path=None, since_hours=24) -> dict
"""
import argparse
import json
import math
import os
import sys
import threading
import time
from collections import Counter, deque

DEFAULT_PATH = "/var/log/gama/harness_req.jsonl"
DEFAULT_ERR = "/var/log/gama/telemetry_err.log"
MAX_ROTATE = 20 * 1024 * 1024  # 20 MB, then .1
_LOCK = threading.Lock()       # brief state/config snapshot only (never held across I/O)
_IO_LOCK = threading.Lock()    # serializes rotation; never blocks log_req (non-blocking acquire)
_ERR_LOCK = threading.Lock()


def _log_path():
    return os.environ.get("GAMA_TELEMETRY_PATH") or DEFAULT_PATH


def _err_path():
    return os.environ.get("GAMA_TELEMETRY_ERRLOG") or DEFAULT_ERR


def _safe_err(msg):
    """Write error line; never raise. Rotates at 1 MB."""
    try:
        p = _err_path()
        d = os.path.dirname(p)
        if d:
            os.makedirs(d, exist_ok=True)
        line = "[%s] %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S"), str(msg).replace("\n", " ")[:500])
        with _ERR_LOCK:
            try:
                if os.path.exists(p) and os.path.getsize(p) > 1024 * 1024:
                    os.replace(p, p + ".1")
            except Exception:
                pass
            with open(p, "a", encoding="utf-8", errors="replace") as f:
                f.write(line)
    except Exception:
        pass


def _rotate(path, max_bytes=None):
    try:
        if max_bytes is None:
            max_bytes = MAX_ROTATE
        if os.path.exists(path) and os.path.getsize(path) > max_bytes:
            os.replace(path, path + ".1")
    except Exception:
        pass


def log_req(rec):
    """Append one JSON object as a line. Returns True/False; never raises."""
    try:
        if not isinstance(rec, dict):
            rec = {"value": str(rec)}
        rec = dict(rec)  # do not mutate caller's dict
        if not rec.get("ts"):
            rec["ts"] = time.time()
        if "req_id" not in rec:
            rec["req_id"] = "gen-%d-%d" % (int(time.time() * 1000), threading.get_ident())
        line = json.dumps(rec, ensure_ascii=False, default=str, separators=(",", ":"))
        with _LOCK:
            path = _log_path()
            max_rotate = MAX_ROTATE
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        # Rotation + append happen outside _LOCK. Rotation is best-effort and
        # non-blocking: if another thread is rotating we simply append to the
        # current file. A single O_APPEND write is atomic for regular files.
        if _IO_LOCK.acquire(blocking=False):
            try:
                _rotate(path, max_rotate)
            finally:
                _IO_LOCK.release()
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            try:
                os.fchmod(fd, 0o600)
            except Exception:
                pass
            data = (line + "\n").encode("utf-8", "replace")
            while data:
                n = os.write(fd, data)
                if n <= 0:
                    raise OSError("short write")
                data = data[n:]
        finally:
            os.close(fd)
        return True
    except Exception as e:
        _safe_err("log_req: %r" % (e,))
        return False


def _to_epoch(v):
    """Best-effort ts -> epoch seconds. Accepts number, ISO string, 'YYYY-mm-dd HH:MM:SS'."""
    try:
        if v is None or v == "":
            return None
        if isinstance(v, (int, float)):
            x = float(v)
            return x / 1000.0 if x > 1e11 else x  # ms epoch -> s
        s = str(v).strip()
        try:
            x = float(s)
            return x / 1000.0 if x > 1e11 else x
        except Exception:
            pass
        if s.endswith("Z"):
            s = s[:-1]
        s2 = s.replace("T", " ")[:19]
        for fmt, n in (("%Y-%m-%d %H:%M:%S", 19), ("%Y-%m-%d %H:%M", 16), ("%Y-%m-%d", 10)):
            try:
                return time.mktime(time.strptime(s2[:n], fmt))
            except Exception:
                continue
        return None
    except Exception:
        return None


def _num(v):
    try:
        if v is None or v == "":
            return None
        f = float(v)
        return f if math.isfinite(f) else None
    except Exception:
        return None


def _pct(sorted_vals, q):
    """Nearest-rank percentile (q in 0..1)."""
    if not sorted_vals:
        return None
    n = len(sorted_vals)
    if n == 1:
        return float(sorted_vals[0])
    k = int(math.ceil(q * n)) - 1
    k = max(0, min(n - 1, k))
    return float(sorted_vals[k])


def _iter_records(path, since_hours):
    cutoff = None
    try:
        if since_hours and float(since_hours) > 0:
            cutoff = time.time() - float(since_hours) * 3600.0
    except Exception:
        cutoff = None
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if not isinstance(rec, dict):
                continue
            if cutoff is not None:
                ts = _to_epoch(rec.get("ts"))
                if ts is None:
                    ts = _to_epoch(rec.get("time"))
                if ts is not None and ts < cutoff:
                    continue
            yield rec


def summary(path=None, since_hours=24):
    """Aggregate JSONL telemetry. Never raises; on failure returns dict with 'error'."""
    empty = {"count": 0, "by_class": {}, "p50": None, "p95": None,
             "fallback_rate": 0.0, "ok_rate": 0.0, "avg_ms": None}
    try:
        p = path or _log_path()
        if not os.path.exists(p):
            out = dict(empty)
            out["path"] = p
            out["since_hours"] = since_hours
            out["error"] = "no file"
            return out
        count = 0
        cached = 0
        ok_n = 0
        fb_n = 0
        esc_n = 0
        by_class = Counter()
        by_engine = Counter()
        lat = []
        first_ts = None
        last_ts = None
        for rec in _iter_records(p, since_hours):
            count += 1
            cls = rec.get("class") or rec.get("domain") or "unknown"
            by_class[str(cls)] += 1
            eng = rec.get("engine") or rec.get("fastpath") or "unknown"
            by_engine[str(eng)] += 1
            if rec.get("cached") is True:
                cached += 1
            else:
                ms = _num(rec.get("total_ms"))
                if ms is not None and ms >= 0:
                    lat.append(ms)
            if rec.get("ok") is True or str(rec.get("ok")).lower() in ("1", "true", "yes"):
                ok_n += 1
            if rec.get("fallback_used") is True or str(rec.get("fallback_used")).lower() in ("1", "true", "yes"):
                fb_n += 1
            if rec.get("escalated") is True or str(rec.get("escalated")).lower() in ("1", "true", "yes"):
                esc_n += 1
            ts = _to_epoch(rec.get("ts")) or _to_epoch(rec.get("time"))
            if ts is not None:
                first_ts = ts if first_ts is None else min(first_ts, ts)
                last_ts = ts if last_ts is None else max(last_ts, ts)
        lat.sort()
        avg = round(sum(lat) / len(lat), 1) if lat else None
        return {
            "count": count,
            "by_class": dict(sorted(by_class.items(), key=lambda kv: (-kv[1], kv[0]))),
            "p50": round(_pct(lat, 0.50), 1) if lat else None,
            "p95": round(_pct(lat, 0.95), 1) if lat else None,
            "fallback_rate": round(fb_n / count, 4) if count else 0.0,
            "ok_rate": round(ok_n / count, 4) if count else 0.0,
            "avg_ms": avg,
            "escalated_rate": round(esc_n / count, 4) if count else 0.0,
            "cached_rate": round(cached / count, 4) if count else 0.0,
            "by_engine": dict(sorted(by_engine.items(), key=lambda kv: (-kv[1], kv[0]))),
            "latency_n": len(lat),
            "first_ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(first_ts)) if first_ts else None,
            "last_ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(last_ts)) if last_ts else None,
            "path": p,
            "since_hours": since_hours,
        }
    except Exception as e:
        _safe_err("summary: %r" % (e,))
        out = dict(empty)
        out["error"] = str(e)[:300]
        return out


def tail(n=20, path=None):
    """Last N raw lines (strings). Never raises."""
    try:
        p = path or _log_path()
        n = max(1, int(n))
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            return [ln.rstrip("\n") for ln in deque(f, maxlen=n)]
    except Exception as e:
        _safe_err("tail: %r" % (e,))
        return []


def main(argv=None):
    ap = argparse.ArgumentParser(description="GAMA harness per-request telemetry")
    ap.add_argument("--summary", action="store_true", help="aggregate JSONL")
    ap.add_argument("--hours", type=float, default=24.0, help="window for --summary (default 24)")
    ap.add_argument("--tail", type=int, default=0, help="print last N raw records")
    ap.add_argument("--path", default=None, help="override JSONL path (or env GAMA_TELEMETRY_PATH)")
    args = ap.parse_args(argv)
    try:
        if args.summary:
            print(json.dumps(summary(path=args.path, since_hours=args.hours), indent=2, ensure_ascii=False))
            return 0
        if args.tail:
            for ln in tail(args.tail, path=args.path):
                print(ln)
            return 0
        ap.print_help()
        return 0
    except Exception as e:
        _safe_err("main: %r" % (e,))
        print(json.dumps({"error": str(e)[:300]}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
