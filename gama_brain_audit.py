#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_brain_audit.py — samostalni audit zajednicke memorije (~/.agents/memory).

Detektuje (bez brisanja):
  STALE      — tema bez potvrde/reference X dana (default 14, env GAMA_BRAIN_AUDIT_STALE_DAYS)
  CONFLICT   — dvije cinjenice iste teme sa suprotnim brojem/stopom (npr. PDV 17% vs 20%)
  SUPERSEDES — novija cinjenica istog topic-a i kljucnih rijeci sa vecim confidence
               oznacava stariju kao superseded
  RECOVERED  — tema koja je bila stale, a sada ima svjezu referencu (skida stale)

Rezimi:
  --dry-run  samo analiza i prikaz (default; nista ne mijenja)
  --apply    upisuje flagove: frontmatter audit_* + marker na tacnu liniju
             + JSONL ledger + brain /write (kind=conflict za kontradikcije)
  --report   markdown izvjestaj u <out>/brain_audit_<YYYY-MM-DD>.md

Primjeri:
  python3 gama_brain_audit.py --dry-run
  python3 gama_brain_audit.py --apply --report
  python3 gama_brain_audit.py --dry-run --json --days 30

Izlaz (JSON): {"ok":true,"dry_run":true,"counts":{...},"stale":[...],"conflicts":[...],
               "superseded":[...],"recovered":[...]}
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.request
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

try:
    import gama_brain_auth as _brain_auth
except Exception:  # pragma: no cover
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import gama_brain_auth as _brain_auth
    except Exception:
        _brain_auth = None

DEFAULT_ROOT = Path(os.environ.get("GAMA_MEMORY_ROOT", os.path.expanduser("~/.agents/memory")))
DEFAULT_OUT = Path(os.environ.get("GAMA_BRAIN_AUDIT_OUT", "/opt/gama-harness/out"))
DEFAULT_BRAIN = os.environ.get("GAMA_BRAIN_URL", "http://127.0.0.1:8065")
DEFAULT_DAYS = int(os.environ.get("GAMA_BRAIN_AUDIT_STALE_DAYS", "14"))

AGENT = "brain-audit"
AUDIT_MARK = "[audit:"

FM_RE = re.compile(r"^---\r?\n(.*?)\r?\n---\r?\n", re.S)
LESSON_RE = re.compile(
    r"^(?P<indent>\s*)-\s*\[(?P<date>\d{4}-\d{2}-\d{2})\]\s*"
    r"\[(?P<agent>[^\]\n]{1,60})\](?:\s*\[[^\]\n]*\])?:\s*(?P<text>.+?)\s*$"
)
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# --- brojevi / stope -------------------------------------------------------
RATE_RE = re.compile(r"(?<![\w.,])(\d{1,3}(?:[.,]\d+)?)\s*%")
KV_RE = re.compile(
    r"(?<![\w./-])([A-Za-zCcSsDdZz_][\w./-]{1,39})\s*(?:=|:)\s*"
    r"(-?\d+(?:[.,]\d+)?)\s*(%|ms|µs|us|GB|MB|KB|EUR|BAM|din)?(?![A-Za-z])",
    re.I,
)

STOP = {
    "i", "u", "na", "za", "od", "do", "je", "su", "se", "da", "ne", "li", "sa", "bez",
    "po", "iz", "ko", "sto", "što", "koji", "koja", "koje", "te", "pa", "ali", "ili",
    "the", "and", "for", "with", "from", "that", "this", "are", "was", "were", "is",
    "a", "an", "of", "to", "in", "on", "at", "as", "by", "it", "its", "be", "or",
}
LABEL_STOP = STOP | {
    "povecan", "povećan", "povecanje", "povećanje", "povecano", "smanjen", "smanjenje",
    "smanjeno", "rast", "pad", "raste", "pada", "sporije", "brze", "brže", "brzo",
    "sporo", "manje", "vise", "više", "ukupno", "oko", "cca", "cak", "čak", "samo",
    "max", "min", "avg", "prosjek", "prosjecno", "prosječno", "otprilike", "skoro",
    "preko", "ispod", "iznad", "novo", "novi", "nova", "staro", "stari", "stara",
    "rezultat", "ukupna", "ukupan", "ukupni", "test", "testa", "testu", "provjera",
    "iznosi", "iznos", "iznosio", "vazi", "važi", "dostize", "dostiže", "jednak",
    "jednaka", "sadrzi", "sadrži", "bila", "bio", "bilo", "ima", "imaju", "sada",
    "trenutno", "trenutna", "trenutni", "wynosi", "postavljen", "postavljena",
}
NOISE_KEYS = {
    "sha", "sha1", "sha256", "hash", "md5", "id", "job", "sid", "session", "sess",
    "ts", "time", "vrijeme", "datum", "date", "code", "line", "linija", "http",
    "https", "epoch", "unix", "pid", "port", "n", "version", "ver", "rrf", "score",
    "q", "k", "max_tokens", "tokens", "temp", "temperature", "seed", "uid", "gid",
    "proc", "cpu", "ram", "vram", "gpu",
    "arxiv", "doi", "isbn", "issn", "pmid", "url", "uri", "ref", "paper", "cve",
    "task", "issue", "pr", "commit", "branch", "tag", "release", "build", "run",
}
UPDATE_CUE_RE = re.compile(
    r"(\bod sada\b|\bsada\b|\bnovo\b|\bnovi\b|\bnova\b|\bpromijen|\bpromen|"
    r"\bumjesto\b|\bpostaje\b|\bpresao\b|\bprešao\b|\bprelaz|->|→|"
    r"\bkorekt|\bisprav|\bazurir|\bažurir|\bupdate\b|\bmigrat|\bod\s+\d+\s+(?:na|ka)\s+\d+)",
    re.I,
)
# za brojeve bez jedinice: samo domenski pojmovi smiju u conflict/supersede
DOMAIN_RE = re.compile(
    r"(kupac|kupci|kupaca|stanje|zalih|lager|cijen|cjen|pdv|porez|stopa|limit|prag|"
    r"broj|kolicin|količin|tezin|težin|dug|saldo|promet|marz|marž|rabat|popust|"
    r"kvota|target|threshold)",
    re.I,
)
# stroze: za isti dan (cesto tabele/mjerenja) samo poslovne cinjenice
STRICT_DOMAIN_RE = re.compile(
    r"(pdv|porez|stopa|cijen|cjen|kupac|kupci|kupaca|stanje|zalih|lager|kolicin|"
    r"količin|promet|saldo|dug|rabat|popust|marz|marž)",
    re.I,
)
# metrike (diskar/vram/bench) nisu "cinjenice" za conflict/supersede
METRIC_RE = re.compile(
    r"(disk|cpu|vram|ram|gpu|memory|memorij|latenc|latency|timeout|load|usage|"
    r"iskorist|zauzec|zauzeć|score|skor|accuracy|tacnost|tačnost|precision|recall|"
    r"\bf1\b|loss|perplex|mfu|throughput|propusnost|\btool\b|upit|query|overall|"
    r"\bbench\b|pass rate|success rate|illusion|tool selection|argument)",
    re.I,
)


def scale_equivalent(a: float, b: float) -> bool:
    """0.17 i 17 su ista stopa (razlomak vs procenat), ne kontradikcija."""
    if a == b:
        return True
    lo, hi = sorted((abs(a), abs(b)))
    if lo == 0:
        return False
    return lo < 1 and abs(hi / lo - 100.0) < 0.5


def claim_comparable(c: Claim) -> bool:
    """Da li je broj dovoljno specifican za conflict/supersede poredjenje."""
    if c.family != "num":
        return True
    if c.unit:
        return True
    return bool(DOMAIN_RE.search(c.label))


HEDGE_RE = re.compile(
    r"\b(mozda|možda|pretpostav|nagad|vjerovatno|verovatno|mislim|trebalo bi|"
    r"nije provjereno|neprovjereno|tbd|todo)\b",
    re.I,
)
PROOF_RE = re.compile(
    r"(sha256|sha1|md5|https?://|\bjob\s*\d+|\bexit\s*code\b|\bpytest\b|"
    r"\b\d+\s*passed\b|\bHTTP\s*[1-5]\d{2}\b|\bOK\b|\bprovjeren|"
    r"\bdokaz|\bverified\b|\bpotvrdjen|\bpotvrđen)",
    re.I,
)


def bs_norm(s: str) -> str:
    s = s.lower()
    for a, b in (("č", "c"), ("ć", "c"), ("š", "s"), ("đ", "d"), ("ž", "z")):
        s = s.replace(a, b)
    return s


def norm_tokens(text: str, minlen: int = 4) -> list[str]:
    """Tokeni za poredjenje; spaja se po '-', '_' i '.' (stara-tema -> stara, tema)."""
    out: list[str] = []
    for raw in re.findall(r"[0-9A-Za-zčćšđžČĆŠĐŽ][0-9A-Za-zčćšđžČĆŠĐŽ_.-]*", text or ""):
        w = bs_norm(raw).strip("._-")
        for part in re.split(r"[._-]+", w):
            if not part or part in STOP:
                continue
            if len(part) < minlen and not part.isdigit():
                continue
            out.append(part)
    return out


def hash_id(*parts: Any, n: int = 12) -> str:
    h = hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8", "ignore"))
    return h.hexdigest()[:n]


# --- frontmatter -----------------------------------------------------------
def parse_fm(text: str) -> tuple[dict[str, str], tuple[int, int] | None]:
    m = FM_RE.match(text)
    if not m:
        return {}, None
    fm: dict[str, str] = {}
    for line in m.group(1).splitlines():
        mm = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*?)\s*$", line)
        if mm:
            fm[mm.group(1)] = mm.group(2)
    return fm, (m.start(), m.end())


def _yaml_val(v: Any) -> str:
    s = str(v)
    if s == "" or re.search(r"[:#\[\]{}]|^\s|\s$", s):
        return json.dumps(s, ensure_ascii=False)
    return s


def set_fm_fields(text: str, updates: dict[str, Any], remove: Iterable[str] = ()) -> str:
    """Azurira/upisuje frontmatter polja, cuvajuci ostatak fajla bajt-identicnim."""
    remove = set(remove)
    m = FM_RE.match(text)
    if m:
        head = m.group(1)
        rest = text[m.end():]
        lines = head.splitlines()
        seen: set[str] = set()
        out: list[str] = []
        for line in lines:
            mm = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", line)
            key = mm.group(1) if mm else None
            if key in remove:
                seen.add(key)
                continue
            if key in updates:
                out.append("%s: %s" % (key, _yaml_val(updates[key])))
                seen.add(key)
            else:
                out.append(line)
        for k, v in updates.items():
            if k not in seen:
                out.append("%s: %s" % (k, _yaml_val(v)))
        return "---\n" + "\n".join(out) + "\n---\n" + rest
    body = "\n".join("%s: %s" % (k, _yaml_val(v)) for k, v in updates.items())
    return "---\n" + body + "\n---\n" + text


def add_line_marker(text: str, line_no: int, marker: str) -> str:
    """Dodaje marker na kraj tacne linije (idempotentno)."""
    lines = text.splitlines(keepends=True)
    idx = line_no - 1
    if idx < 0 or idx >= len(lines):
        return text
    line = lines[idx]
    if marker in line:
        return text
    body = line.rstrip("\r\n")
    end = line[len(body):]
    lines[idx] = body + " " + marker + (end or "\n")
    return "".join(lines)


def remove_audit_fields(text: str) -> str:
    return set_fm_fields(text, {}, remove=("audit_status", "audit_reason", "audit_at"))


# --- model -----------------------------------------------------------------
@dataclass
class Claim:
    topic: str
    label: str
    unit: str
    value: float
    raw: str
    date: str
    line_no: int
    agent: str
    text: str
    confidence: float

    @property
    def family(self) -> str:
        if self.unit == "%":
            return "rate"
        if self.unit.lower() in ("ms", "µs", "us", "s"):
            return "time"
        if self.unit.upper() in ("GB", "MB", "KB"):
            return "size"
        return "num"

    def hash(self, topic: str) -> str:
        return hash_id(topic, self.date, self.line_no, self.label, self.value, self.text[:160])

    def as_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "unit": self.unit,
            "value": self.value,
            "raw": self.raw,
            "date": self.date,
            "line": self.line_no,
            "agent": self.agent,
            "confidence": round(self.confidence, 3),
            "text": self.text[:300],
        }


@dataclass
class Lesson:
    topic: str
    date: str
    agent: str
    text: str
    line_no: int
    confidence: float = 0.0
    claims: list[Claim] = field(default_factory=list)

    def hash(self, topic: str) -> str:
        return hash_id(topic, self.date, self.line_no, self.text[:160])

    def as_dict(self) -> dict[str, Any]:
        return {
            "date": self.date,
            "line": self.line_no,
            "agent": self.agent,
            "confidence": round(self.confidence, 3),
            "text": self.text[:300],
        }


@dataclass
class Doc:
    topic: str
    path: Path
    text: str
    frontmatter: dict[str, str]
    updated: str | None
    status: str
    lessons: list[Lesson]
    claims: list[Claim]


@dataclass
class Finding:
    kind: str  # stale | conflict | superseded | recovered
    topic: str
    reason: str
    evidence: list[str]
    date: str = ""
    line_nos: list[int] = field(default_factory=list)
    claims: list[dict[str, Any]] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def id(self) -> str:
        return hash_id(self.kind, self.topic, self.reason, *self.line_nos)

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "topic": self.topic,
            "reason": self.reason,
            "evidence": self.evidence,
            "date": self.date,
            "lines": self.line_nos,
            "claims": self.claims,
            "extra": self.extra,
        }


# --- extraction ------------------------------------------------------------
def extract_label(text: str) -> str:
    """Posljednje 1-2 smislene rijeci prije broja (npr. 'PDV stopa je 17%' -> 'pdv stopa')."""
    seg = re.split(r"[,;:.()\[\]{}\n]", text)[-1]
    toks = [t for t in norm_tokens(seg, minlen=2) if t not in LABEL_STOP and not t.isdigit()]
    toks = [t for t in toks if len(t) >= 3 or t.isdigit()]
    if not toks:
        return ""
    return " ".join(sorted(toks[-2:]))


def normalize_key(key: str) -> str:
    key = bs_norm(key)
    key = re.sub(r"[_./-]+", " ", key)
    toks = [t for t in key.split() if t not in STOP and not t.isdigit()]
    return " ".join(toks[-3:])


def extract_claims(topic: str, lesson: Lesson, base_conf: float) -> list[Claim]:
    claims: list[Claim] = []
    seen: set[tuple[str, str, float]] = set()
    text = lesson.text
    for m in RATE_RE.finditer(text):
        label = extract_label(text[: m.start()])
        if not label:
            continue
        try:
            val = float(m.group(1).replace(",", "."))
        except ValueError:
            continue
        key = (label, "rate", val)
        if key in seen:
            continue
        seen.add(key)
        claims.append(Claim(topic, label, "%", val, m.group(0), lesson.date,
                            lesson.line_no, lesson.agent, text, base_conf))
    for m in KV_RE.finditer(text):
        key_raw = normalize_key(m.group(1))
        if not key_raw or key_raw in NOISE_KEYS:
            continue
        # kljuc od jedne rijeci koja je noise
        if all(t in NOISE_KEYS for t in key_raw.split()):
            continue
        unit = m.group(3) or ""
        try:
            val = float(m.group(2).replace(",", "."))
        except ValueError:
            continue
        label = key_raw
        key = (label, unit.lower(), val)
        if key in seen:
            continue
        seen.add(key)
        claims.append(Claim(topic, label, unit, val, m.group(0), lesson.date,
                            lesson.line_no, lesson.agent, text, base_conf))
    return claims


def lesson_confidence(text: str, when: str, topic_status: str, nclaims: int) -> float:
    c = 0.35
    if when:
        c += 0.10
    if PROOF_RE.search(text):
        c += 0.20
    if len(text) > 160:
        c += 0.10
    if nclaims:
        c += 0.10
    if HEDGE_RE.search(text):
        c -= 0.15
    if topic_status == "verified":
        c += 0.05
    return max(0.05, min(0.95, c))


def parse_doc(path: Path, topic: str) -> Doc:
    text = path.read_text(encoding="utf-8", errors="ignore")
    fm, span = parse_fm(text)
    body_start = span[1] if span else 0
    status = (fm.get("status") or "draft").strip().strip('"').lower()
    updated = fm.get("updated") or fm.get("datum") or None
    if updated:
        updated = updated.strip().strip('"')[:10]
        if not DATE_RE.match(updated):
            updated = None
    lessons: list[Lesson] = []
    offset = text[:body_start].count("\n")
    for i, line in enumerate(text.splitlines(), start=1):
        if i <= offset:
            continue
        m = LESSON_RE.match(line)
        if not m or AUDIT_MARK in line:
            continue
        lessons.append(Lesson(topic, m.group("date"), m.group("agent"), m.group("text").strip(), i))
    claims: list[Claim] = []
    for les in lessons:
        les.confidence = lesson_confidence(les.text, les.date, status, 0)
        les.claims = extract_claims(topic, les, les.confidence)
        if les.claims:
            les.confidence = lesson_confidence(les.text, les.date, status, len(les.claims))
            for cl in les.claims:
                cl.confidence = les.confidence
        claims.extend(les.claims)
    return Doc(topic, path, text, fm, updated, status, lessons, claims)


def load_docs(root: Path) -> tuple[list[Doc], list[Lesson], list[Path]]:
    gdir = root / "gama"
    txdir = root / "transakcije"
    docs: list[Doc] = []
    tx_lessons: list[Lesson] = []
    paths: list[Path] = []
    if gdir.is_dir():
        for p in sorted(gdir.glob("*.md")):
            try:
                docs.append(parse_doc(p, p.stem))
                paths.append(p)
            except Exception as e:  # fail-open: jedan los fajl ne rusi audit
                print("WARN: %s: %s" % (p, e), file=sys.stderr)
    if txdir.is_dir():
        for p in sorted(txdir.glob("*.md")):
            try:
                d = parse_doc(p, "transakcije/" + p.stem)
                tx_lessons.extend(d.lessons)
                paths.append(p)
            except Exception as e:
                print("WARN: %s: %s" % (p, e), file=sys.stderr)
    return docs, tx_lessons, paths


def parse_date(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return datetime.strptime(s[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


# --- reference index -------------------------------------------------------
def build_ref_index(docs: list[Doc], tx_lessons: list[Lesson]) -> tuple[dict[str, list[tuple[str, str]]], dict[str, int]]:
    """token -> [(date, topic)] i df(token). Sluzi za 'ima li novijih referenci'."""
    idx: dict[str, list[tuple[str, str]]] = {}
    df: dict[str, int] = {}
    all_lessons = [les for d in docs for les in d.lessons] + tx_lessons
    for les in all_lessons:
        toks = set(norm_tokens(les.text, minlen=3))
        for t in toks:
            idx.setdefault(t, []).append((les.date, les.topic))
            df[t] = df.get(t, 0) + 1
    return idx, df


def latest_reference(doc: Doc, idx: dict[str, list[tuple[str, str]]], df: dict[str, int],
                     total_lessons: int) -> tuple[str | None, str]:
    """Najnoviji datum reference na temu iz DRUGIH izvora (tema ili transakcije)."""
    keys: set[str] = set()
    keys.update(norm_tokens(doc.topic.replace("-", " "), minlen=3))
    for tag in re.findall(r"[^\s,\[\]]+", doc.frontmatter.get("tags", "")):
        keys.update(norm_tokens(tag.replace("-", " "), minlen=3))
    if not keys:
        return None, ""
    limit = max(8, int(total_lessons * 0.05))
    rare = [t for t in keys if df.get(t, 0) <= limit]
    if not rare:
        return None, ""
    best_date: str | None = None
    best_token = ""
    for tok in rare:
        for d, topic in idx.get(tok, ()):
            if topic == doc.topic:
                continue
            if best_date is None or d > best_date:
                best_date, best_token = d, tok
    return best_date, best_token


# --- analysis --------------------------------------------------------------
def detect_stale(docs: list[Doc], tx_lessons: list[Lesson], now: date, days: int) -> list[Finding]:
    idx, df = build_ref_index(docs, tx_lessons)
    total = sum(len(d.lessons) for d in docs) + len(tx_lessons)
    out: list[Finding] = []
    for doc in docs:
        if doc.status in ("wrong", "rejected"):
            continue
        # mtime NIJE referenca: nas vlastiti apply ga mijenja; koristi samo
        # deklarisani updated i datume lekcija (+ vanjske reference nize).
        candidates = [parse_date(doc.updated)]
        candidates += [parse_date(les.date) for les in doc.lessons]
        last = max((d for d in candidates if d), default=None)
        ref_date, ref_token = latest_reference(doc, idx, df, total)
        ref = parse_date(ref_date)
        if ref and (last is None or ref > last):
            last = ref
        if last is None:
            age = None
            reason = "nema datuma ni referenci"
        else:
            age = max(0, (now - last).days)
            reason = "nema potvrde %d dana (zadnje %s)" % (age, last.isoformat())
            if ref and age > days:
                reason += ", nema novijih referenci"
        if age is None or age >= days:
            already = (doc.frontmatter.get("audit_status") or "").strip().strip('"').lower() == "stale"
            if already:
                continue
            ev = ["%s (updated=%s, status=%s)" % (doc.path, doc.updated or "-", doc.status)]
            if doc.lessons:
                newest = max(doc.lessons, key=lambda les: les.date)
                ev.append("%s:%d (zadnja lekcija %s)" % (doc.path, newest.line_no, newest.date))
            if ref:
                ev.append("najnovija referenca: %s (%s)" % (ref_date, ref_token))
            out.append(Finding("stale", doc.topic, reason, ev, date=(last.isoformat() if last else ""),
                               extra={"age_days": age, "last_seen": last.isoformat() if last else None}))
        elif doc.frontmatter.get("audit_status", "").strip().strip('"').lower() == "stale":
            out.append(Finding("recovered", doc.topic,
                               "svjeza referenca (%s), stale se skida" % (last.isoformat() if last else "?"),
                               ["%s (updated=%s)" % (doc.path, doc.updated or "-")],
                               date=last.isoformat() if last else ""))
    return out


def detect_conflicts(docs: list[Doc], now: date) -> list[Finding]:
    out: list[Finding] = []
    for doc in docs:
        groups: dict[tuple[str, str], list[Claim]] = {}
        for cl in doc.claims:
            groups.setdefault((cl.label, cl.family), []).append(cl)
        conflicts: list[Finding] = []
        used_pairs: set[tuple[str, str]] = set()
        for (label, family), claims in groups.items():
            if METRIC_RE.search(label):
                continue
            claims = sorted(claims, key=lambda c: (c.date, c.line_no))
            if len(claims) < 2:
                continue
            # dedupe po (value, line)
            uniq: dict[tuple[float, int], Claim] = {}
            for c in claims:
                uniq.setdefault((c.value, c.line_no), c)
            arr = list(uniq.values())
            if len({c.value for c in arr}) < 2:
                continue
            newest = arr[-1]
            for older in arr[:-1]:
                if older.value == newest.value:
                    continue
                if older.line_no == newest.line_no:
                    continue
                if older.family == "num" and newest.family == "num" and scale_equivalent(
                        older.value, newest.value):
                    continue
                pair = (label, min(older.value, newest.value), max(older.value, newest.value))
                if pair in used_pairs:
                    continue
                if not (claim_comparable(older) and claim_comparable(newest)):
                    continue
                if older.date == newest.date and not (
                        family == "rate" and STRICT_DOMAIN_RE.search(label)):
                    continue
                used_pairs.add(pair)
                cue = UPDATE_CUE_RE.search(newest.text)
                if cue and newest.date > older.date and newest.confidence >= older.confidence:
                    # eksplicitna promjena -> supersedes, ne conflict
                    out.append(Finding(
                        "superseded", doc.topic,
                        "novija vrijednost %s %s (%s) zamjenjuje %s %s (%s); cue='%s'" % (
                            _fmt(newest.value), newest.unit or "", newest.date,
                            _fmt(older.value), older.unit or "", older.date, cue.group(0)),
                        ["%s:%d" % (doc.path, older.line_no), "%s:%d" % (doc.path, newest.line_no)],
                        date=newest.date, line_nos=[older.line_no],
                        claims=[older.as_dict(), newest.as_dict()],
                        extra={"label": label, "family": family, "superseded_by": newest.hash(doc.topic)},
                    ))
                    continue
                reason = "%s: %s%s (%s) vs %s%s (%s)" % (
                    label, _fmt(older.value), older.unit, older.date,
                    _fmt(newest.value), newest.unit, newest.date)
                f = Finding(
                    "conflict", doc.topic, reason,
                    ["%s:%d" % (doc.path, older.line_no), "%s:%d" % (doc.path, newest.line_no)],
                    date=newest.date, line_nos=[older.line_no, newest.line_no],
                    claims=[older.as_dict(), newest.as_dict()],
                    extra={"label": label, "family": family},
                )
                conflicts.append(f)
                if len(conflicts) >= 3:
                    break
            if len(conflicts) >= 3:
                break
        out.extend(conflicts)
    return out


def _fmt(v: float) -> str:
    if float(v).is_integer():
        return str(int(v))
    return ("%g" % v)


def detect_supersedes(docs: list[Doc], already_conflict: set[tuple[str, int, int]]) -> list[Finding]:
    out: list[Finding] = []
    for doc in docs:
        lessons = sorted(doc.lessons, key=lambda les: (les.date, les.line_no))
        if len(lessons) < 2:
            continue
        marked: set[int] = set()
        count = 0
        for j in range(len(lessons) - 1, 0, -1):
            newer = lessons[j]
            ntoks = set(norm_tokens(newer.text, minlen=4))
            if len(ntoks) < 5:
                continue
            for i in range(j - 1, max(-1, j - 21), -1):
                older = lessons[i]
                if older.line_no in marked:
                    continue
                if (doc.topic, older.line_no, newer.line_no) in already_conflict:
                    continue
                if newer.date <= older.date:
                    continue
                otoks = set(norm_tokens(older.text, minlen=4))
                if len(otoks) < 5:
                    continue
                overlap = len(ntoks & otoks) / max(1, min(len(ntoks), len(otoks)))
                if overlap < 0.65:
                    continue
                if newer.confidence < older.confidence + 0.12:
                    continue
                # ista tvrdnja, bolji dokaz -> starija je superseded
                f = Finding(
                    "superseded", doc.topic,
                    "novija potvrda (%s, conf %.2f) istog sadrzaja (overlap %.2f) zamjenjuje %s (conf %.2f)" % (
                        newer.date, newer.confidence, overlap, older.date, older.confidence),
                    ["%s:%d" % (doc.path, older.line_no), "%s:%d" % (doc.path, newer.line_no)],
                    date=newer.date, line_nos=[older.line_no],
                    claims=[older.as_dict(), newer.as_dict()],
                    extra={"overlap": round(overlap, 3), "superseded_by": newer.hash(doc.topic)},
                )
                out.append(f)
                marked.add(older.line_no)
                count += 1
                break
            if count >= 5:
                break
    return out


def analyze(docs: list[Doc], tx_lessons: list[Lesson], now: date, days: int) -> dict[str, list[Finding]]:
    stale = detect_stale(docs, tx_lessons, now, days)
    conflicts = detect_conflicts(docs, now)
    conflict_pairs: set[tuple[str, int, int]] = set()
    for f in conflicts:
        if f.kind == "conflict" and len(f.line_nos) == 2:
            conflict_pairs.add((f.topic, min(f.line_nos), max(f.line_nos)))
    # numericki supersedes iz detect_conflicts
    numeric_sup = [f for f in conflicts if f.kind == "superseded"]
    plain_conflicts = [f for f in conflicts if f.kind == "conflict"]
    superseded = numeric_sup + detect_supersedes(docs, conflict_pairs)
    # dedupe: ista starija linija ne smije biti dva puta (numericki + generic)
    _seen: set[tuple[str, tuple[int, ...]]] = set()
    _dedup: list[Finding] = []
    for f in superseded:
        k = (f.topic, tuple(f.line_nos))
        if k in _seen:
            continue
        _seen.add(k)
        _dedup.append(f)
    superseded = _dedup
    stale_f = [f for f in stale if f.kind == "stale"]
    recovered = [f for f in stale if f.kind == "recovered"]
    return {
        "stale": stale_f,
        "conflict": plain_conflicts,
        "superseded": superseded,
        "recovered": recovered,
    }


# --- apply -----------------------------------------------------------------
def _brain_write(topic: str, fact: str, kind: str, brain_url: str, timeout: float = 12.0) -> dict[str, Any]:
    payload = {"topic": topic, "fact": fact, "kind": kind, "agent": AGENT}
    hdrs = {"Content-Type": "application/json"}
    if _brain_auth is not None:
        hdrs.update(_brain_auth.brain_headers())
    req = urllib.request.Request(
        brain_url.rstrip("/") + "/write",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=hdrs,
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "ignore"))
    except Exception as e:
        return {"ok": False, "err": "%s: %s" % (type(e).__name__, e)}


def apply_findings(docs_by_topic: dict[str, Doc], findings: dict[str, list[Finding]],
                   now: date, out_dir: Path, brain_url: str | None) -> dict[str, Any]:
    result: dict[str, Any] = {"changed": [], "brain": [], "errors": []}
    out_dir.mkdir(parents=True, exist_ok=True)
    ledger = out_dir / "brain_audit_conflicts.jsonl"

    def save(doc: Doc) -> None:
        doc.path.write_text(doc.text, encoding="utf-8")
        doc.text = doc.path.read_text(encoding="utf-8", errors="ignore")

    # 1) recovered: skini stale
    for f in findings.get("recovered", []):
        doc = docs_by_topic.get(f.topic)
        if not doc:
            continue
        prev = doc.frontmatter.get("status_prev", "").strip().strip('"')
        doc.text = remove_audit_fields(doc.text)
        if doc.status == "stale":
            doc.text = set_fm_fields(doc.text, {"status": prev or "verified"}, remove=("status_prev",))
        save(doc)
        result["changed"].append({"kind": f.kind, "topic": f.topic, "file": str(doc.path)})

    # 2) stale
    for f in findings.get("stale", []):
        doc = docs_by_topic.get(f.topic)
        if not doc:
            continue
        upd: dict[str, Any] = {
            "audit_status": "stale",
            "audit_reason": f.reason[:300],
            "audit_at": now.isoformat(),
        }
        if doc.status != "stale":
            upd["status_prev"] = doc.status
            upd["status"] = "stale"
        doc.text = set_fm_fields(doc.text, upd)
        save(doc)
        result["changed"].append({"kind": f.kind, "topic": f.topic, "file": str(doc.path)})

    # 3) conflicts: flag obje linije, ledger, brain kind=conflict
    for f in findings.get("conflict", []):
        doc = docs_by_topic.get(f.topic)
        if not doc:
            continue
        if len(f.line_nos) < 2:
            continue
        a, b = f.claims[0], f.claims[1]
        marker = "[audit:conflict:%s]" % now.isoformat()
        for ln in f.line_nos:
            doc.text = add_line_marker(doc.text, ln, marker)
        doc.text = set_fm_fields(doc.text, {
            "audit_status": "conflict",
            "audit_reason": ("%s; " % f.reason).strip("; ")[:300],
            "audit_at": now.isoformat(),
            "audit_conflicts": str(int((doc.frontmatter.get("audit_conflicts") or "0").strip('"') or 0) + 1),
        })
        save(doc)
        rec = {
            "at": now.isoformat(),
            "topic": f.topic,
            "label": f.extra.get("label"),
            "reason": f.reason,
            "sources": [{"date": a.get("date"), "line": a.get("line"), "text": a.get("text"),
                         "file": str(doc.path)} for a in (a, b)],
        }
        try:
            with open(ledger, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except Exception as e:
            result["errors"].append("ledger: %s" % e)
        if brain_url:
            fact = ("AUDIT CONFLICT (dokaz: %s:%s i %s:%s): %s. Oba izvora zadrzana: "
                    "'%s' (%s) vs '%s' (%s)." % (
                        doc.path.name, a.get("line"), doc.path.name, b.get("line"), f.reason,
                        (a.get("text") or "")[:200], a.get("date"),
                        (b.get("text") or "")[:200], b.get("date")))
            r = _brain_write("brain-audit", fact, "conflict", brain_url)
            result["brain"].append({"kind": "conflict", "topic": f.topic, "ok": bool(r.get("ok")),
                                    "err": r.get("err")})
        result["changed"].append({"kind": f.kind, "topic": f.topic, "file": str(doc.path),
                                  "lines": f.line_nos})

    # 4) superseded: marker na stariju liniju
    for f in findings.get("superseded", []):
        doc = docs_by_topic.get(f.topic)
        if not doc or not f.line_nos:
            continue
        marker = "[audit:superseded:%s:%s]" % (now.isoformat(), str(f.extra.get("superseded_by") or "")[:8])
        for ln in f.line_nos:
            doc.text = add_line_marker(doc.text, ln, marker)
        cur = (doc.frontmatter.get("audit_status") or "").strip().strip('"').lower()
        if cur not in ("conflict", "stale"):
            doc.text = set_fm_fields(doc.text, {
                "audit_status": "superseded",
                "audit_reason": ("%s; " % f.reason).strip("; ")[:300],
                "audit_at": now.isoformat(),
            })
        save(doc)
        result["changed"].append({"kind": f.kind, "topic": f.topic, "file": str(doc.path),
                                  "lines": f.line_nos})
    return result


# --- report ----------------------------------------------------------------
def _md_escape(s: str) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def write_report(findings: dict[str, list[Finding]], counts: dict[str, int],
                 path: Path, root: Path, now: date, days: int, applied: dict[str, Any] | None) -> Path:
    lines: list[str] = []
    lines.append("# Brain audit — %s" % now.isoformat())
    lines.append("")
    lines.append("- Root memorije: `%s`" % root)
    lines.append("- Prag za stale: **%d dana**" % days)
    lines.append("- Rezim: **%s**" % ("apply" if applied else "dry-run"))
    lines.append("- Generator: `gama_brain_audit.py` (agent `%s`)" % AGENT)
    lines.append("")
    lines.append("## Sazetak")
    lines.append("")
    lines.append("| Status | Kandidata |")
    lines.append("| --- | ---: |")
    for k in ("stale", "conflict", "superseded", "recovered"):
        lines.append("| %s | %d |" % (k, counts.get(k, 0)))
    if applied is not None:
        lines.append("")
        lines.append("Primijenjeno izmjena: **%d**, brain upisa: **%d**, greske: **%d**." % (
            len(applied.get("changed", [])), len(applied.get("brain", [])),
            len(applied.get("errors", []))))
    lines.append("")
    lines.append("## STALE (%d)" % counts.get("stale", 0))
    lines.append("")
    if findings.get("stale"):
        lines.append("| Tema | Status | Razlog | Dokaz |")
        lines.append("| --- | --- | --- | --- |")
        for f in findings["stale"][:300]:
            lines.append("| `%s` | stale | %s | %s |" % (
                _md_escape(f.topic), _md_escape(f.reason),
                _md_escape("; ".join(f.evidence[:3]))))
        if len(findings["stale"]) > 300:
            lines.append("| … | | još %d tema (vidi JSON) | |" % (len(findings["stale"]) - 300))
    else:
        lines.append("_Nema kandidata._")
    lines.append("")
    lines.append("## CONFLICT (%d)" % counts.get("conflict", 0))
    lines.append("")
    if findings.get("conflict"):
        lines.append("| Tema | Status | Razlog | Dokaz |")
        lines.append("| --- | --- | --- | --- |")
        for f in findings["conflict"]:
            lines.append("| `%s` | conflict | %s | %s |" % (
                _md_escape(f.topic), _md_escape(f.reason),
                _md_escape("; ".join(f.evidence))))
    else:
        lines.append("_Nema kontradikcija._")
    lines.append("")
    lines.append("## SUPERSEDED (%d)" % counts.get("superseded", 0))
    lines.append("")
    if findings.get("superseded"):
        lines.append("| Tema | Status | Razlog | Dokaz |")
        lines.append("| --- | --- | --- | --- |")
        for f in findings["superseded"][:300]:
            lines.append("| `%s` | superseded | %s | %s |" % (
                _md_escape(f.topic), _md_escape(f.reason),
                _md_escape("; ".join(f.evidence))))
        if len(findings["superseded"]) > 300:
            lines.append("| … | | još %d zapisa (vidi JSON) | |" % (len(findings["superseded"]) - 300))
    else:
        lines.append("_Nema kandidata._")
    lines.append("")
    lines.append("## RECOVERED (%d)" % counts.get("recovered", 0))
    lines.append("")
    if findings.get("recovered"):
        lines.append("| Tema | Status | Razlog | Dokaz |")
        lines.append("| --- | --- | --- | --- |")
        for f in findings["recovered"]:
            lines.append("| `%s` | verified | %s | %s |" % (
                _md_escape(f.topic), _md_escape(f.reason),
                _md_escape("; ".join(f.evidence))))
    else:
        lines.append("_Nema oporavljenih tema._")
    lines.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# --- CLI -------------------------------------------------------------------
def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="GAMA brain audit: stale / conflict / supersedes")
    ap.add_argument("--root", default=str(DEFAULT_ROOT), help="memorija root (default ~/.agents/memory)")
    ap.add_argument("--days", type=int, default=DEFAULT_DAYS, help="prag za stale u danima")
    ap.add_argument("--dry-run", action="store_true", help="samo prikazi (default)")
    ap.add_argument("--apply", action="store_true", help="upisi flagove")
    ap.add_argument("--report", action="store_true", help="napisi markdown izvjestaj")
    ap.add_argument("--json", action="store_true", help="JSON izlaz")
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="folder za izvjestaj/ledger")
    ap.add_argument("--brain-url", default=DEFAULT_BRAIN, help="brain base URL")
    ap.add_argument("--no-brain", action="store_true", help="ne pisi u brain")
    ap.add_argument("--now", default=os.environ.get("GAMA_BRAIN_AUDIT_NOW", ""),
                    help="danasnji datum YYYY-MM-DD (za test/repro)")
    ap.add_argument("--limit", type=int, default=20, help="koliko redova prikazati u konzoli")
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.apply and args.dry_run:
        print("Greska: --dry-run i --apply su iskljucivi.", file=sys.stderr)
        return 2
    apply = bool(args.apply)
    now = parse_date(args.now) or date.today()
    root = Path(os.path.expanduser(args.root))
    out_dir = Path(os.path.expanduser(args.out))
    if not (root / "gama").is_dir():
        print("Greska: nema %s/gama" % root, file=sys.stderr)
        return 2
    t0 = datetime.now()
    docs, tx_lessons, _paths = load_docs(root)
    findings = analyze(docs, tx_lessons, now, args.days)
    counts = {k: len(v) for k, v in findings.items()}
    applied = None
    report_path = None
    if apply:
        docs_by_topic = {d.topic: d for d in docs}
        applied = apply_findings(docs_by_topic, findings, now, out_dir,
                                 None if args.no_brain else args.brain_url)
        counts["applied"] = len(applied.get("changed", []))
    if args.report:
        rp = out_dir / ("brain_audit_%s.md" % now.isoformat())
        report_path = write_report(findings, counts, rp, root, now, args.days, applied)
    elapsed_ms = int((datetime.now() - t0).total_seconds() * 1000)
    payload = {
        "ok": True,
        "dry_run": not apply,
        "date": now.isoformat(),
        "root": str(root),
        "days": args.days,
        "files": len(docs),
        "transakcije_lessons": len(tx_lessons),
        "ms": elapsed_ms,
        "counts": counts,
        "stale": [f.as_dict() for f in findings["stale"]],
        "conflicts": [f.as_dict() for f in findings["conflict"]],
        "superseded": [f.as_dict() for f in findings["superseded"]],
        "recovered": [f.as_dict() for f in findings["recovered"]],
        "applied": applied,
        "report": str(report_path) if report_path else None,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print("brain_audit %s | root=%s | fajlova=%d | %d ms" % (
            "APPLY" if apply else "DRY-RUN", root, len(docs), elapsed_ms))
        print("stale=%d  conflict=%d  superseded=%d  recovered=%d" % (
            counts.get("stale", 0), counts.get("conflict", 0),
            counts.get("superseded", 0), counts.get("recovered", 0)))
        for label in ("stale", "conflict", "superseded", "recovered"):
            items = findings[label][: args.limit]
            if not items:
                continue
            print("\n%s (prikaz %d/%d):" % (label.upper(), len(items), counts[label]))
            for f in items:
                print("  - %s: %s | %s" % (f.topic, f.reason, "; ".join(f.evidence[:2])))
        if applied is not None:
            print("\nprimijenjeno=%d brain_upisa=%d greske=%d" % (
                len(applied.get("changed", [])), len(applied.get("brain", [])),
                len(applied.get("errors", []))))
        if report_path:
            print("izvjestaj: %s" % report_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
