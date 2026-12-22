# -*- coding: utf-8 -*-
"""TRACE_V1 (2026-12-04, iz HARNESS_THEORY.md: harness mora biti OPSERVABILAN).

Problem (mjereno danas): run je visio 48 minuta na 1/17 i niko nije znao gdje. Bez trace-a
nema pouzdanosti; trace je KPI (L2 nivo zrelosti: "trace coverage >= 80%").

Sta radi:
  - svaka faza agenta dobija span: start/end/status/duration
  - spanovi se pisu u JSONL (append, crash-safe) + drze u memoriji za zadnjih N
  - `slowest()` i `summary()` daju "gdje gubimo vrijeme" bez citanja logova
  - nulti overhead: jedno `time.time()` po spanu

API:
    with TRACE.span("locate", sid=sid, tool="") → ...
    TRACE.mark(sid, "anchor_timeout", {"sec": 240})
    TRACE.summary(sid) -> {"spans": n, "by_phase": {...}, "slowest": [...]}
    TRACE.dump(sid) -> lista spanova
"""
import json
import os
import threading
import time

_PATH = os.environ.get("GAMA_TRACE_FILE", "/opt/gama-harness/out/trace.jsonl")
_MAX_MEM = 4000
_LOCK = threading.Lock()
_MEM = {}          # sid -> [span, ...]
_T0 = {}           # (sid, phase) -> monotonic start


def _now():
    return time.time()


class _Span(object):
    __slots__ = ("sid", "phase", "start", "end", "status", "meta")

    def __init__(self, sid, phase, meta=None):
        self.sid = sid
        self.phase = phase
        self.start = _now()
        self.end = None
        self.status = "open"
        self.meta = meta or {}

    def close(self, status="ok", **extra):
        self.end = _now()
        self.status = status
        if extra:
            self.meta.update(extra)
        _record(self)
        return self

    def ms(self):
        return int(((self.end or _now()) - self.start) * 1000)


class _Ctx(object):
    def __init__(self, span):
        self.span = span

    def __enter__(self):
        return self.span

    def __exit__(self, exc_type, exc, tb):
        if exc_type is not None:
            self.span.close(status="error", error=str(exc)[:200])
        else:
            self.span.close(status=self.span.status if self.span.status != "open" else "ok")
        return False


def _record(span):
    try:
        with _LOCK:
            lst = _MEM.setdefault(span.sid or "-", [])
            lst.append({"phase": span.phase, "ms": span.ms(), "status": span.status,
                        "start": round(span.start, 3), **span.meta})
            if len(lst) > _MAX_MEM:
                del lst[:-_MAX_MEM]
    except Exception:
        pass
    try:
        with _LOCK:
            os.makedirs(os.path.dirname(_PATH), exist_ok=True)
            with open(_PATH, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"sid": span.sid, "phase": span.phase, "ms": span.ms(),
                                     "status": span.status, "start": round(span.start, 3),
                                     **span.meta}, ensure_ascii=False) + "\n")
    except Exception:
        pass


def span(phase, sid="", **meta):
    return _Ctx(_Span(sid, phase, meta))


def mark(sid, phase, **meta):
    s = _Span(sid, phase, meta)
    s.end = s.start
    s.status = "mark"
    _record(s)


def dump(sid):
    with _LOCK:
        return list(_MEM.get(sid or "-", []))


def summary(sid):
    sp = dump(sid)
    by, stat = {}, {}
    for s in sp:
        by[s["phase"]] = by.get(s["phase"], 0) + int(s.get("ms") or 0)
        stat[s.get("status") or "?"] = stat.get(s.get("status") or "?", 0) + 1
    slow = sorted(sp, key=lambda x: -int(x.get("ms") or 0))[:8]
    return {"spans": len(sp), "total_ms": sum(by.values()), "by_phase": by,
            "status": stat, "slowest": [{"phase": s["phase"], "ms": s.get("ms"), "status": s.get("status")} for s in slow]}


def tail_file(n=20):
    try:
        with open(_PATH, "r", encoding="utf-8", errors="replace") as fh:
            return [json.loads(x) for x in fh.read().splitlines()[-n:] if x.strip()]
    except Exception:
        return []
