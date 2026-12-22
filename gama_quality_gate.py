#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_quality_gate.py — QCR / USR gate for deterministic routes.

Every new deterministic route must earn its place *before* it is enabled. This
module turns the read-only ``out/shadow.jsonl`` journal into two numbers and a
PASS/FAIL verdict.

Definitions
-----------
USR (unsafe serve rate):
    deterministic answers that were clearly wrong or rejected
    -----------------------------------------------------------
                    all deterministic answers

    A deterministic answer counts as "rejected" when the next user turn on the
    same session
      * repeats the same question within 60 s (identical ``text_hash``), or
      * is explicit negative feedback ("ne", "nije tačno", "pogrešno",
        "ne razumiješ", ...).
    Explicit feedback is evaluated at hook time (``is_negative``/``neg_kind``)
    so the journal never stores raw text. Repeat detection uses the hash.
    If a record carries a ``text``/``query`` field (fixtures, tests), the regex
    is applied to it instead.

QCR (quality-cost ratio):
    (queries solved without a model) x (average token savings per query)
    -------------------------------------------------------------------
                          (number of complaints)

    "Solved" = deterministic answers minus rejected ones. Average token
    savings is the mean observed ``prompt_tokens + completion_tokens`` of
    model-served turns (fallback: all turns, then ``GAMA_QCR_DEFAULT_SAVINGS``).
    QCR is therefore measured in *tokens per complaint* — a higher number means
    more free work before one bad answer. When there are no complaints QCR is
    ``None`` (reported as INF) and the gate passes provided work was served.

Gate
----
PASS when ``USR <= --usr-max`` (default 0.5 %) AND ``QCR >= --baseline``
(default 1000 tokens, env ``GAMA_QCR_BASELINE``). No deterministic answers in
the window → ``NO_DATA`` (neither PASS nor FAIL).

CLI::

    python3 gama_quality_gate.py --report [--days N] [--json]
                                 [--log PATH] [--out PATH]
                                 [--baseline N] [--usr-max 0.005]

``--days`` defaults to today (local midnight). ``--out`` writes JSON atomically
with mode 0600.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import time
from datetime import datetime

DEFAULT_LOG = "/opt/gama-harness/out/shadow.jsonl"
DEFAULT_OUT = "/opt/gama-harness/out/quality_gate.json"
DEFAULT_USR_MAX = float(os.environ.get("GAMA_USR_MAX", "0.005"))
DEFAULT_BASELINE = float(os.environ.get("GAMA_QCR_BASELINE", "1000"))
DEFAULT_SAVINGS = float(os.environ.get("GAMA_QCR_DEFAULT_SAVINGS", "900"))
REPEAT_WINDOW_S = float(os.environ.get("GAMA_USR_REPEAT_WINDOW", "60"))
REPEAT_JACCARD = 0.8
MAX_TEXT = 500

_FOLD = str.maketrans({"č": "c", "ć": "c", "ž": "z", "š": "s", "đ": "d"})
_PUNCT = re.compile(r"[^a-z0-9\s]+")
_NEG = re.compile(
    r"(^\s*(ne|nije)\s*[.!]*\s*$)|"
    r"(^\s*(ne[,.!]|ne\s+[a-z]|nije\s+(tacno|dobro|ok|tako|uspjelo|uspelo)|"
    r"netacno|pogresno|greska|to\s+nije\s+tacno))|"
    r"(ne\s+razumijes|ne\s+shvatas|pogresan\s+odgovor|to\s+nije\s+tacno|"
    r"nije\s+tacno|netacno|pogresno)", re.I)


def _fold(text):
    return (str(text or "").translate(_FOLD)).lower()


def normalize(text):
    """Folded, punctuation-free, whitespace-collapsed text (bounded)."""
    t = _fold(text)[:MAX_TEXT]
    t = _PUNCT.sub(" ", t)
    return " ".join(t.split())


def _tokens(text):
    return set(normalize(text).split())


def jaccard(a, b):
    if a == b:
        return 1.0
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / float(len(ta | tb))


# --------------------------------------------------------------------------
# Journal loading
# --------------------------------------------------------------------------
def _day_start(ts=None):
    lt = time.localtime(ts if ts is not None else time.time())
    return time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))


def log_path(path=None):
    return path or os.environ.get("GAMA_SHADOW_LOG") or DEFAULT_LOG


def load_records(path=None, since=None):
    """Load journal records sorted by ts (stable). Returns ``(records, bad)``."""
    target = log_path(path)
    recs, bad = [], 0
    try:
        with open(target, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except Exception:
                    bad += 1
                    continue
                if not isinstance(rec, dict):
                    bad += 1
                    continue
                try:
                    rec["_ts"] = int(rec.get("ts") or 0)
                except Exception:
                    rec["_ts"] = 0
                if since is not None and rec["_ts"] < int(since):
                    continue
                recs.append(rec)
    except FileNotFoundError:
        return [], 0
    except OSError:
        return [], bad
    recs.sort(key=lambda r: r["_ts"])
    return recs, bad


def _has_text(rec):
    return isinstance(rec.get("text"), str) or isinstance(rec.get("query"), str)


def _rec_text(rec):
    return rec.get("text") if isinstance(rec.get("text"), str) else (rec.get("query") or "")


def is_deterministic(rec):
    """True when this observation was (or would be) served deterministically."""
    if rec.get("would_be_deterministic") is True:
        return True
    route = str(rec.get("route_taken") or "").strip().lower()
    if route in ("deterministic", "shortcircuit"):
        return True
    if route.startswith("shortcircuit:"):
        return True
    model = str(rec.get("model") or "").strip().lower()
    return model.startswith("shortcircuit:")


def is_negative(rec):
    """Explicit negative feedback for this user turn. Text-free when possible."""
    if rec.get("is_negative") is True or str(rec.get("neg_kind") or ""):
        return True
    if _has_text(rec):
        t = _rec_text(rec).strip()
        if t and len(t) <= 300 and _NEG.search(_fold(t)):
            return True
    return False


def _same_question(prev, cur):
    """Repeat detection: identical hash, or (text available) near-identical text."""
    hp, hc = str(prev.get("text_hash") or ""), str(cur.get("text_hash") or "")
    if hp and hc and hp == hc:
        return True
    if _has_text(prev) and _has_text(cur):
        a, b = _rec_text(prev), _rec_text(cur)
        if a and b and jaccard(a, b) >= REPEAT_JACCARD:
            return True
    return False


def _ts_of(rec):
    try:
        return int(rec.get("_ts") if rec.get("_ts") is not None else (rec.get("ts") or 0))
    except Exception:
        return 0


def detect_complaints(records):
    """Return ``(complaint_flags, details)``.

    ``complaint_flags[i]`` is True when record *i* is negative feedback or a
    repeat of the previous question in the same session within the window. The
    complaint is attributed to the answer directly before it (record ``i-1``),
    which is what a quality gate cares about.
    """
    flags = [False] * len(records)
    details = []
    last_by_sid = {}
    for i, rec in enumerate(records):
        sid = str(rec.get("sid") or "")
        prev_i = last_by_sid.get(sid)
        last_by_sid[sid] = i
        kind = ""
        if is_negative(rec):
            kind = "explicit"
        elif prev_i is not None:
            prev = records[prev_i]
            dt = float(_ts_of(rec)) - float(_ts_of(prev))
            if 0 <= dt <= REPEAT_WINDOW_S and _same_question(prev, rec):
                kind = "repeat<=%ds" % int(REPEAT_WINDOW_S)
        if kind:
            flags[i] = True
            details.append({"i": i, "kind": kind, "target": (i - 1) if i > 0 else None,
                            "sid": sid, "ts": _ts_of(rec)})
    return flags, details


def _avg_tokens(records, predicate):
    vals = [int(r.get("prompt_tokens") or 0) + int(r.get("completion_tokens") or 0)
            for r in records if predicate(r)]
    vals = [v for v in vals if v > 0]
    return (sum(vals) / float(len(vals))) if vals else None


def _ratio(n, d):
    return round(n / float(d), 4) if d else None


def _verdict(usr, qcr, det_total, usr_max, baseline):
    if det_total <= 0:
        return "NO_DATA", ["nema determinističkih odgovora u prozoru"]
    reasons = []
    usr_ok = usr is not None and usr <= usr_max
    if not usr_ok:
        reasons.append("USR %.4f > %.4f" % (usr or 0.0, usr_max))
    qcr_ok = qcr is None or qcr >= baseline
    if not qcr_ok:
        reasons.append("QCR %.1f < %.1f" % (qcr or 0.0, baseline))
    if usr_ok and qcr_ok:
        return "PASS", ["USR %.4f <= %.4f" % (usr or 0.0, usr_max),
                        ("QCR INF (nema žalbi)" if qcr is None else "QCR %.1f >= %.1f" % (qcr, baseline))]
    return "FAIL", reasons


def _group_stats(det_recs, complaint_on_index, key_fn):
    groups = {}
    for idx, rec in det_recs:
        key = key_fn(rec) or "none"
        g = groups.setdefault(key, {"n": 0, "complaints": 0})
        g["n"] += 1
        if complaint_on_index.get(idx):
            g["complaints"] += 1
    for g in groups.values():
        g["solved"] = g["n"] - g["complaints"]
        g["usr"] = _ratio(g["complaints"], g["n"])
    return dict(sorted(groups.items(), key=lambda kv: -kv[1]["n"]))


def analyze(records, *, usr_max=None, baseline=None, savings_avg=None):
    """Compute USR/QCR + PASS/FAIL. Pure over the given records."""
    usr_max = DEFAULT_USR_MAX if usr_max is None else float(usr_max)
    baseline = DEFAULT_BASELINE if baseline is None else float(baseline)
    details = detect_complaints(records)[1]

    # A complaint flags user turn i; it is a complaint about the *previous* turn.
    complaint_on_index = {}
    orphan = 0
    for d in details:
        target = d["target"]
        if target is None or target < 0:
            orphan += 1
            continue
        complaint_on_index[target] = complaint_on_index.get(target, 0) + 1

    det_recs = [(i, r) for i, r in enumerate(records) if is_deterministic(r)]
    det_total = len(det_recs)
    det_complaints = sum(1 for i, _r in det_recs if complaint_on_index.get(i))
    all_complaints = len([d for d in details if d["target"] is not None])

    if savings_avg is None:
        savings_avg = _avg_tokens(records, lambda r: not is_deterministic(r))
        if savings_avg is None:
            savings_avg = _avg_tokens(records, lambda r: True)
        if savings_avg is None:
            savings_avg = DEFAULT_SAVINGS
    savings_avg = float(savings_avg)

    usr = _ratio(det_complaints, det_total)
    solved = max(0, det_total - det_complaints)
    saved_tokens = round(solved * savings_avg, 1)
    qcr = round(saved_tokens / all_complaints, 2) if all_complaints else None
    verdict, reasons = _verdict(usr, qcr, det_total, usr_max, baseline)

    return {
        "schema": "quality-gate-v1",
        "total_records": len(records),
        "deterministic": det_total,
        "deterministic_pct": round(100.0 * det_total / len(records), 2) if records else 0.0,
        "complaints_on_deterministic": det_complaints,
        "complaints_total": all_complaints,
        "complaints_orphan": orphan,
        "usr": usr,
        "usr_max": usr_max,
        "savings_avg_tokens": round(savings_avg, 1),
        "solved_without_model": solved,
        "saved_tokens_est": saved_tokens,
        "qcr": qcr,
        "qcr_baseline": baseline,
        "verdict": verdict,
        "reasons": reasons,
        "by_pattern": _group_stats(
            det_recs, complaint_on_index, lambda r: r.get("sc_pattern_match")),
        "by_intent": _group_stats(
            det_recs, complaint_on_index,
            lambda r: r.get("intent_registry_match") or r.get("embed_intent")),
        "by_tier": _group_stats(det_recs, complaint_on_index, lambda r: r.get("tier")),
        "complaints": details[:200],
        "negative_signal_coverage": _neg_coverage(records),
        "definitions": {
            "USR": "deterministic answers rejected by the user / all deterministic answers",
            "QCR": "(deterministic answers - rejected) * avg_tokens_per_model_turn / complaints",
            "repeat_window_s": REPEAT_WINDOW_S,
            "repeat_jaccard": REPEAT_JACCARD,
        },
    }


def _neg_coverage(records):
    """How many records can carry an explicit-negative signal (hook-time flag)."""
    n_explicit_capable = sum(1 for r in records if ("is_negative" in r) or _has_text(r))
    return {"records": len(records), "explicit_capable": n_explicit_capable,
            "pct": round(100.0 * n_explicit_capable / len(records), 2) if records else 0.0}


def _fmt(res, log, since, days):
    out = []
    out.append("QUALITY GATE  window=%s → now  log=%s"
               % (datetime.fromtimestamp(since).astimezone().isoformat(timespec="seconds"), log))
    out.append("records=%d  deterministic=%d (%.2f%%)  complaints: det=%d total=%d orphan=%d"
               % (res["total_records"], res["deterministic"], res["deterministic_pct"],
                  res["complaints_on_deterministic"], res["complaints_total"],
                  res["complaints_orphan"]))
    out.append("USR=%s (max %.4f)   QCR=%s (baseline %.1f)   savings_avg=%.1f tokens"
               % (("%.4f" % res["usr"]) if res["usr"] is not None else "n/a",
                  res["usr_max"],
                  ("INF" if res["qcr"] is None else "%.2f" % res["qcr"]),
                  res["qcr_baseline"], res["savings_avg_tokens"]))
    out.append("solved_without_model=%d  saved_tokens_est=%.0f"
               % (res["solved_without_model"], res["saved_tokens_est"]))
    out.append("VERDICT: %s  (%s)" % (res["verdict"], "; ".join(res["reasons"])))
    for title, key in (("BY PATTERN", "by_pattern"), ("BY INTENT", "by_intent"),
                       ("BY TIER", "by_tier")):
        data = res.get(key) or {}
        if not data:
            continue
        out.append("")
        out.append(title)
        for k, g in data.items():
            out.append("  %-26s n=%-4d complaints=%-3d solved=%-4d USR=%s"
                       % (k, g["n"], g["complaints"], g["solved"],
                          ("%.4f" % g["usr"]) if g["usr"] is not None else "n/a"))
    if not res["total_records"]:
        out.append("")
        out.append("NEMA ZAPISA: shadow.jsonl je prazan ili nijedan zapis nije u traženom prozoru.")
        out.append("Objašnjenje: shadow se puni iz harnessa tek nakon integracije; za probu:")
        out.append("  python3 gama_shadow.py --text \"koliko ima kupaca\" --sid demo")
    if res["total_records"] and res["negative_signal_coverage"]["pct"] < 100.0:
        out.append("")
        out.append("napomena: eksplicitni negativ signal postoji za %.0f%% zapisa "
                   "(stariji zapisi imaju samo hash → repeat detekcija)."
                   % res["negative_signal_coverage"]["pct"])
    out.append("")
    out.append("definicije: USR = odbijeni deterministički / svi deterministički; "
               "QCR = riješeni×prosječna ušteda / žalbe")
    return "\n".join(out).rstrip() + "\n"


def write_out(res, path=None):
    target = path or DEFAULT_OUT
    try:
        d = os.path.dirname(target)
        if d:
            os.makedirs(d, exist_ok=True)
        tmp = "%s.tmp.%d" % (target, os.getpid())
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, target)
        return target
    except Exception:
        return None


def main(argv=None):
    ap = argparse.ArgumentParser(description="QCR/USR quality gate for deterministic routes")
    ap.add_argument("--report", action="store_true", help="ispiši gate izvještaj")
    ap.add_argument("--days", type=float, default=None, help="zadnjih N dana (default: danas)")
    ap.add_argument("--json", action="store_true", help="JSON izlaz")
    ap.add_argument("--log", default=None, help="putanja shadow.jsonl")
    ap.add_argument("--out", default=None, help="upiši JSON (0600)")
    ap.add_argument("--baseline", type=float, default=None,
                    help="QCR baseline u tokenima (default %.0f)" % DEFAULT_BASELINE)
    ap.add_argument("--usr-max", type=float, default=None,
                    help="maksimalni USR (default %.4f)" % DEFAULT_USR_MAX)
    ap.add_argument("--savings-avg", type=float, default=None,
                    help="fiksna prosječna ušteda tokena (default: izmjeri iz journala)")
    args = ap.parse_args(argv)

    since = _day_start()
    if args.days:
        since = time.time() - float(args.days) * 86400.0
    recs, bad = load_records(args.log, since=since)
    res = analyze(recs, usr_max=args.usr_max, baseline=args.baseline,
                  savings_avg=args.savings_avg)
    res["window"] = {"since": int(since),
                     "since_iso": datetime.fromtimestamp(since).astimezone().isoformat(timespec="seconds"),
                     "days": args.days}
    res["log"] = log_path(args.log)
    res["bad_lines"] = bad
    if args.out:
        write_out(res, args.out)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(_fmt(res, log_path(args.log), since, args.days), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

# METRIC_RENAME_V1 (2026-11-15): eksterni LLM-ovi koriste USR/QCR sa drugim znacenjem.
# Nasi nazivi: DET_REJECT_RATE (koliko deterministickih odbijeno) i SAVING_PER_COMPLAINT.
def wilson_upper(k, n, z=1.96):
    """Wilson 95% gornja granica za proporciju k/n (za tvrdnje tipa "0 gresaka")."""
    try:
        n = int(n)
        if n <= 0:
            return 1.0
        k = max(0, min(int(k), n))
        p = k / float(n)
        d = 1.0 + z * z / n
        c = p + z * z / (2.0 * n)
        s = z * ((p * (1.0 - p) / n + z * z / (4.0 * n * n)) ** 0.5)
        return min(1.0, (c + s) / d)
    except Exception:
        return 1.0
