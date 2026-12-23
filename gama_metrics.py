#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GAMA metrics — thread-safe counters and latencies, stdlib only, no network.

Example:
    import gama_metrics as m
    m.inc("calls")
    with m.timed("db_query"):
        ...
    m.observe("db_query", 12.5)
    m.snapshot()
    m.dump()            # /tmp/gama_work/metrics.json (atomic)
    m.load()
    m.reset()
    m.merge(other_snapshot)

Persistence is atomic (tmp + os.replace). `load` never throws an exception:
missing or corrupt file => empty state.

Latencies are kept as rolling samples (max 500 per name), counters max 1000
names. Percentiles are linearly interpolated (numpy "linear" method):
p50 of [10,20,30,40] = 25.0, p95 = 38.5.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import tempfile
import threading
import time
from collections import deque
from pathlib import Path

DEFAULT_PATH = Path("/tmp/gama_work/metrics.json")

MAX_LAT_SAMPLES = 500
MAX_COUNTER_NAMES = 1000
MAX_LAT_NAMES = 1000
MAX_SUMMARIES_PER_NAME = 100
MAX_NAME_LEN = 200
VERSION = 1

_LOCK = threading.RLock()

_counters: dict[str, int] = {}
_lat: dict[str, deque] = {}
_lat_total: dict[str, int] = {}
_summary: dict[str, list] = {}


class MetricsError(ValueError):
    """Nevalidan argument metrike."""


def _check_name(name) -> str:
    if not isinstance(name, str):
        raise MetricsError("ime metrike mora biti string")
    name = name.strip()
    if not name or len(name) > MAX_NAME_LEN:
        raise MetricsError("ime metrike je prazno ili predugo")
    return name


def _pct(sorted_vals: list, q: float):
    """Linearno interpolirani percentil (q u [0,1])."""
    n = len(sorted_vals)
    if n == 0:
        return None
    if n == 1:
        return float(sorted_vals[0])
    pos = (n - 1) * q
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return float(sorted_vals[lo])
    frac = pos - lo
    return float(sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * frac)


def _stats_from_samples(samples: list, total=None) -> dict:
    vals = sorted(float(v) for v in samples)
    return {
        "count": int(total if total is not None else len(vals)),
        "min_ms": float(vals[0]),
        "p50_ms": _pct(vals, 0.50),
        "p95_ms": _pct(vals, 0.95),
        "max_ms": float(vals[-1]),
    }


def _combine_summaries(summaries: list) -> dict:
    if len(summaries) == 1:
        return dict(summaries[0])
    total = sum(int(s["count"]) for s in summaries) or 1
    return {
        "count": sum(int(s["count"]) for s in summaries),
        "min_ms": min(float(s["min_ms"]) for s in summaries),
        "p50_ms": sum(float(s["p50_ms"]) * int(s["count"]) for s in summaries) / total,
        "p95_ms": sum(float(s["p95_ms"]) * int(s["count"]) for s in summaries) / total,
        "max_ms": max(float(s["max_ms"]) for s in summaries),
    }


def inc(name, n: int = 1) -> int:
    """Increment counter `name` by `n`. Return the new value."""
    name = _check_name(name)
    try:
        step = int(n)
    except (TypeError, ValueError) as exc:
        raise MetricsError("n mora biti cijeli broj") from exc
    with _LOCK:
        cur = _counters.get(name)
        if cur is None and len(_counters) >= MAX_COUNTER_NAMES:
            return 0
        cur = int(cur or 0) + step
        _counters[name] = cur
        return cur


def observe(name, ms) -> float:
    """Zabiljezi latenciju `ms` (milisekunde). Negativno se klampuje na 0."""
    name = _check_name(name)
    try:
        val = float(ms)
    except (TypeError, ValueError) as exc:
        raise MetricsError("ms mora biti broj") from exc
    if not math.isfinite(val):
        raise MetricsError("ms mora biti konacan broj")
    if val < 0:
        val = 0.0
    with _LOCK:
        dq = _lat.get(name)
        if dq is None:
            if len(_lat) >= MAX_LAT_NAMES:
                return val
            dq = deque(maxlen=MAX_LAT_SAMPLES)
            _lat[name] = dq
        dq.append(val)
        _lat_total[name] = int(_lat_total.get(name, 0)) + 1
    return val


class _Timer:
    __slots__ = ("_name", "_t0")

    def __init__(self, name):
        self._name = _check_name(name)
        self._t0 = None

    def __enter__(self):
        self._t0 = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc, tb):
        if self._t0 is not None:
            observe(self._name, (time.perf_counter() - self._t0) * 1000.0)
            self._t0 = None
        return False


def timed(name) -> _Timer:
    """Context manager koji mjeri ms i poziva observe(name, ms)."""
    return _Timer(name)


def snapshot() -> dict:
    """Return {counters:{}, lat:{name:{count,min_ms,p50_ms,p95_ms,max_ms}}}."""
    with _LOCK:
        counters = {k: int(v) for k, v in _counters.items()}
        lat = {}
        for name in set(_lat) | set(_summary):
            summaries = list(_summary.get(name, ()))
            samples = _lat.get(name)
            if samples:
                total = _lat_total.get(name, len(samples))
                summaries.append(_stats_from_samples(list(samples), total))
            if not summaries:
                continue
            lat[name] = _combine_summaries(summaries)
        return {"counters": counters, "lat": lat}


def _payload() -> dict:
    with _LOCK:
        return {
            "version": VERSION,
            "counters": {k: int(v) for k, v in _counters.items()},
            "lat": {k: [float(x) for x in v] for k, v in _lat.items()},
            "lat_totals": {k: int(v) for k, v in _lat_total.items()},
        }


def _clear() -> None:
    _counters.clear()
    _lat.clear()
    _lat_total.clear()
    _summary.clear()


def reset() -> None:
    """Clear all metrics from memory."""
    with _LOCK:
        _clear()


def _resolve(path) -> Path:
    if path is None:
        return DEFAULT_PATH
    return Path(path)


def dump(path=None) -> str:
    """Atomically write state as JSON (tmp + os.replace). Return the path."""
    target = _resolve(path)
    payload = _payload()
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".metrics_", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, sort_keys=True)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, target)
    except Exception:
        try:
            if os.path.exists(tmp):
                os.unlink(tmp)
        except OSError:
            pass
        raise
    return str(target)


def _load_payload(target: Path) -> dict:
    with open(target, encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("payload nije objekat")
    counters = data.get("counters") or {}
    lat = data.get("lat") or {}
    totals = data.get("lat_totals") or {}
    if not isinstance(counters, dict) or not isinstance(lat, dict) or not isinstance(totals, dict):
        raise ValueError("payload nije validan")
    clean_counters = {}
    for k, v in list(counters.items())[:MAX_COUNTER_NAMES]:
        name = _check_name(k)
        try:
            clean_counters[name] = int(v)
        except (TypeError, ValueError):
            continue
    clean_lat = {}
    clean_totals = {}
    for k, v in list(lat.items()):
        if len(clean_lat) >= MAX_LAT_NAMES:
            break
        name = _check_name(k)
        if not isinstance(v, list):
            continue
        vals = []
        for x in v[-MAX_LAT_SAMPLES:]:
            try:
                fx = float(x)
            except (TypeError, ValueError):
                continue
            if math.isfinite(fx):
                vals.append(fx)
        if vals:
            clean_lat[name] = vals
            try:
                clean_totals[name] = max(int(totals.get(name, len(vals))), len(vals))
            except (TypeError, ValueError):
                clean_totals[name] = len(vals)
    return {"counters": clean_counters, "lat": clean_lat, "lat_totals": clean_totals}


def load(path=None) -> dict:
    """Load state from a JSON file. Missing/corrupt => empty, no exception."""
    target = _resolve(path)
    try:
        data = _load_payload(target)
    except (OSError, ValueError, TypeError, UnicodeDecodeError):
        data = {"counters": {}, "lat": {}}
    with _LOCK:
        _clear()
        for name, value in data["counters"].items():
            _counters[name] = int(value)
        for name, vals in data["lat"].items():
            dq = deque(vals, maxlen=MAX_LAT_SAMPLES)
            _lat[name] = dq
            _lat_total[name] = int(data.get("lat_totals", {}).get(name, len(vals)))
    return snapshot()


def merge(other) -> dict:
    """Merge another snapshot/payload into the current state. Return the new snapshot.

    Supports: counters (summed), lat as a list of samples or snapshot statistics
    {count,min_ms,p50_ms,p95_ms,max_ms} (statistics are combined approximately,
    count-weighted mean for percentiles).
    """
    if not isinstance(other, dict):
        raise MetricsError("merge ocekuje dict")
    counters = other.get("counters") or {}
    lat = other.get("lat") or {}
    if not isinstance(counters, dict) or not isinstance(lat, dict):
        raise MetricsError("merge ocekuje counters i lat dict")
    with _LOCK:
        for raw_name, raw_val in list(counters.items())[:MAX_COUNTER_NAMES]:
            name = _check_name(raw_name)
            try:
                step = int(raw_val)
            except (TypeError, ValueError):
                continue
            if name not in _counters and len(_counters) >= MAX_COUNTER_NAMES:
                continue
            _counters[name] = int(_counters.get(name, 0)) + step
        totals_in = other.get("lat_totals") or {}
        if not isinstance(totals_in, dict):
            totals_in = {}
        for raw_name, raw_val in lat.items():
            name = _check_name(raw_name)
            total_hint = None
            if isinstance(raw_val, list):
                samples = raw_val
            elif isinstance(raw_val, dict) and isinstance(raw_val.get("samples"), list):
                samples = raw_val["samples"]
                total_hint = raw_val.get("total")
            elif isinstance(raw_val, dict) and "count" in raw_val:
                try:
                    summary = {
                        "count": int(raw_val["count"]),
                        "min_ms": float(raw_val["min_ms"]),
                        "p50_ms": float(raw_val["p50_ms"]),
                        "p95_ms": float(raw_val["p95_ms"]),
                        "max_ms": float(raw_val["max_ms"]),
                    }
                except (KeyError, TypeError, ValueError):
                    continue
                if summary["count"] <= 0:
                    continue
                bucket = _summary.setdefault(name, [])
                bucket.append(summary)
                if len(bucket) > MAX_SUMMARIES_PER_NAME:
                    del bucket[0]
                continue
            else:
                continue
            if name not in _lat and len(_lat) >= MAX_LAT_NAMES:
                continue
            dq = _lat.get(name)
            if dq is None:
                dq = deque(maxlen=MAX_LAT_SAMPLES)
                _lat[name] = dq
            appended = 0
            for x in samples:
                try:
                    fx = float(x)
                except (TypeError, ValueError):
                    continue
                if math.isfinite(fx):
                    dq.append(fx if fx >= 0 else 0.0)
                    appended += 1
            if total_hint is None:
                total_hint = totals_in.get(raw_name, appended)
            try:
                incoming_total = max(int(total_hint), appended)
            except (TypeError, ValueError):
                incoming_total = appended
            _lat_total[name] = _lat_total.get(name, 0) + incoming_total
    return snapshot()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="GAMA metrics CLI")
    parser.add_argument("action", choices=["snapshot", "dump", "reset"])
    parser.add_argument("--json", action="store_true", help="JSON izlaz")
    parser.add_argument("--path", default=None, help="putanja do JSON stanja")
    args = parser.parse_args(argv)

    target = _resolve(args.path)

    if args.action == "snapshot":
        load(target)
        out = snapshot()
        print(json.dumps(out, ensure_ascii=False, sort_keys=True))
        return 0
    if args.action == "dump":
        load(target)
        saved = dump(target)
        print(json.dumps({"ok": True, "path": saved}, ensure_ascii=False, sort_keys=True))
        return 0
    reset()
    saved = dump(target)
    print(json.dumps({"ok": True, "reset": True, "path": saved}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
