#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_intent_registry.py — INTENT REGISTRY v1 (pravila kao podaci + auto-verifikacija).

Po uzoru na Naver intent routing: deterministicka pravila NISU u kodu, nego u
YAML-u (config/intents.yaml). Ovaj modul ih ucitava, validira i matcha.

Javni API:
    load(path=None)          -> dict registry (nikad ne baca; fail-open)
    validate(path=None)      -> dict {ok, errors, warnings, stats}
    match(text, path=None)   -> {id, action, risk, confidence, ...} ili None
    shadow(text, path=None)  -> isto kao match + JSONL log, BEZ izvrsenja
    list_rules(path=None)    -> [dict, ...]

CLI:
    python3 gama_intent_registry.py --validate
    python3 gama_intent_registry.py --test "koji si model"
    python3 gama_intent_registry.py --list
    python3 gama_intent_registry.py --test "zdravo" --shadow

Napomene:
    * Runtime je stdlib-only; PyYAML je opciona zavisnost (extra `yaml`).
    * Modul je SAMOSTALAN: ne dira gama_harness.py; integracija je odvojena.
    * Fail-open: greska u citanju/validaciji vraca prazan registry i match None,
      nikad ne prekida pozivaca izuzetkom.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import logging
import os
import pathlib
import re
import sys
from typing import Any, Dict, List, Optional

try:  # opciona zavisnost
    import yaml as _yaml
except Exception:  # pragma: no cover - okruzenja bez PyYAML
    _yaml = None

DEFAULT_PATH = os.environ.get(
    "GAMA_INTENT_FILE",
    "/opt/gama-harness/config/intents.yaml",
)
DEFAULT_SHADOW_LOG = os.environ.get(
    "GAMA_INTENT_SHADOW_LOG",
    "/opt/gama-harness/out/intent_shadow.jsonl",
)

TIERS = ("READ", "DRAFT", "SEND", "IRREVERSIBLE")
RISKS = ("low", "medium", "high")
REQUIRED_FIELDS = (
    "id", "match", "normalize", "tier_hint", "action", "risk",
    "examples", "negatives", "enabled", "since", "owner",
)
OPTIONAL_FIELDS = ("response_template", "description", "priority")

_ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Jedan keš kao u gama_policy.py: (putanja, mtime_ns) -> registry.
_CACHE: Dict[str, Any] = {"path": None, "mtime": None, "registry": None}

_LOG = logging.getLogger("gama.intent_registry")

_TRANSLIT = str.maketrans(
    "\u010d\u0107\u0161\u017e\u0111\u010c\u0106\u0160\u017d\u0110",
    "ccszdCCSZD",
)


# ---------------------------------------------------------------------------
# Normalizacija
# ---------------------------------------------------------------------------
def normalize_text(text: Any) -> str:
    """Lower + fold dijakritike + sazet whitespace (deterministicki)."""
    s = str(text if text is not None else "").translate(_TRANSLIT).lower()
    return " ".join(s.split())


def _rule_text(rule: Dict[str, Any], text: Any) -> str:
    return normalize_text(text) if rule.get("normalize") else str(text or "")


def rule_matches(rule: Dict[str, Any], text: Any) -> bool:
    """Da li JEDNO pravilo matcha dati tekst (koristi se u validaciji i testovima)."""
    try:
        rx = re.compile(str(rule.get("match") or ""))
    except re.error:
        return False
    hay = _rule_text(rule, text)
    try:
        return rx.search(hay) is not None
    except Exception:  # pragma: no cover - defanzivno
        return False


# ---------------------------------------------------------------------------
# Validacija
# ---------------------------------------------------------------------------
def _err(rule_ref: Any, field: str, msg: str) -> Dict[str, str]:
    return {"rule": rule_ref, "field": field, "msg": msg}


def _validate_data(data: Any) -> Dict[str, Any]:
    errors: List[Dict[str, str]] = []
    warnings: List[Dict[str, str]] = []
    stats = {
        "version": None,
        "rules": 0,
        "enabled": 0,
        "by_tier": {},
        "by_risk": {},
        "actions": [],
    }
    invalid_indexes: set = set()

    if not isinstance(data, dict):
        errors.append(_err("-", "root", "root mora biti map (dict)"))
        return {"errors": errors, "warnings": warnings, "stats": stats,
                "invalid_indexes": invalid_indexes}

    version = data.get("version")
    if not isinstance(version, int) or version < 1:
        errors.append(_err("-", "version", "version mora biti int >= 1"))
    stats["version"] = version

    rules = data.get("rules")
    if not isinstance(rules, list):
        errors.append(_err("-", "rules", "rules mora biti lista"))
        return {"errors": errors, "warnings": warnings, "stats": stats,
                "invalid_indexes": invalid_indexes}
    if not rules:
        errors.append(_err("-", "rules", "registry nema nijedno pravilo"))

    stats["rules"] = len(rules)
    seen_ids: Dict[str, int] = {}
    by_tier: Dict[str, int] = {}
    by_risk: Dict[str, int] = {}
    actions = set()

    for idx, rule in enumerate(rules):
        ref: Any = idx
        if not isinstance(rule, dict):
            errors.append(_err(idx, "rule", "pravilo mora biti map (dict)"))
            invalid_indexes.add(idx)
            continue
        rid = rule.get("id")
        ref = rid if isinstance(rid, str) and rid else idx
        rule_errs: List[Dict[str, str]] = []

        for field in REQUIRED_FIELDS:
            if field not in rule:
                rule_errs.append(_err(ref, field, "nedostaje obavezno polje"))

        # id
        if not isinstance(rid, str) or not _ID_RE.match(rid or ""):
            rule_errs.append(_err(ref, "id", "mora matchati ^[a-z][a-z0-9_]{1,63}$"))
        elif rid in seen_ids:
            rule_errs.append(_err(ref, "id", "duplikat (vec postoji na indeksu %d)" % seen_ids[rid]))
            invalid_indexes.add(seen_ids[rid])
        else:
            seen_ids[rid] = idx

        # match / regex
        pat = rule.get("match")
        if not isinstance(pat, str) or not pat.strip():
            rule_errs.append(_err(ref, "match", "regex mora biti neprazan string"))
        else:
            try:
                re.compile(pat)
            except re.error as e:
                rule_errs.append(_err(ref, "match", "regex se ne kompajlira: %s" % e))

        # normalize / enabled
        if not isinstance(rule.get("normalize"), bool):
            rule_errs.append(_err(ref, "normalize", "mora biti bool"))
        if not isinstance(rule.get("enabled"), bool):
            rule_errs.append(_err(ref, "enabled", "mora biti bool"))

        # tier / risk / action / owner
        tier = rule.get("tier_hint")
        if tier not in TIERS:
            rule_errs.append(_err(ref, "tier_hint", "mora biti jedan od %s" % (TIERS,)))
        risk = rule.get("risk")
        if risk not in RISKS:
            rule_errs.append(_err(ref, "risk", "mora biti jedan od %s" % (RISKS,)))
        action = rule.get("action")
        if not isinstance(action, str) or not action.strip():
            rule_errs.append(_err(ref, "action", "mora biti neprazan string"))
        owner = rule.get("owner")
        if not isinstance(owner, str) or not owner.strip():
            rule_errs.append(_err(ref, "owner", "mora biti neprazan string"))

        # response_template (opciono)
        if "response_template" in rule and not isinstance(rule["response_template"], str):
            rule_errs.append(_err(ref, "response_template", "ako postoji, mora biti string"))

        # since
        since = rule.get("since")
        ok_date = False
        if isinstance(since, str) and _DATE_RE.match(since):
            try:
                _dt.date.fromisoformat(since)
                ok_date = True
            except ValueError:
                pass
        if not ok_date:
            rule_errs.append(_err(ref, "since", "mora biti ISO datum YYYY-MM-DD"))

        # examples / negatives
        examples = rule.get("examples")
        negatives = rule.get("negatives")
        if not isinstance(examples, list) or len(examples) < 2:
            rule_errs.append(_err(ref, "examples", "potrebna su bar 2 pozitivna primjera"))
        elif len(examples) > 5:
            warnings.append(_err(ref, "examples", "vise od 5 primjera (preporuka 2-3)"))
        if not isinstance(negatives, list) or len(negatives) < 2:
            rule_errs.append(_err(ref, "negatives", "potrebna su bar 2 negativna primjera"))

        # semanticka provjera primjera (samo ako je regex ispravan)
        regex_ok = isinstance(pat, str) and pat.strip() and not any(
            e["field"] == "match" for e in rule_errs)
        if regex_ok:
            if isinstance(examples, list):
                for ex in examples:
                    if not isinstance(ex, str) or not ex.strip():
                        rule_errs.append(_err(ref, "examples", "primjer mora biti neprazan string"))
                        continue
                    if not rule_matches(rule, ex):
                        rule_errs.append(_err(ref, "examples", "primjer NE matcha: %r" % ex))
            if isinstance(negatives, list):
                for neg in negatives:
                    if not isinstance(neg, str) or not neg.strip():
                        rule_errs.append(_err(ref, "negatives", "negativ mora biti neprazan string"))
                        continue
                    if rule_matches(rule, neg):
                        rule_errs.append(_err(ref, "negatives", "negativ MATCHA (mora NE): %r" % neg))

        if rule_errs:
            invalid_indexes.add(idx)
            errors.extend(rule_errs)
        else:
            if rule.get("enabled"):
                stats["enabled"] += 1
            if isinstance(tier, str):
                by_tier[tier] = by_tier.get(tier, 0) + 1
            if isinstance(risk, str):
                by_risk[risk] = by_risk.get(risk, 0) + 1
            if isinstance(action, str):
                actions.add(action)

    stats["by_tier"] = dict(sorted(by_tier.items()))
    stats["by_risk"] = dict(sorted(by_risk.items()))
    stats["actions"] = sorted(actions)
    return {"errors": errors, "warnings": warnings, "stats": stats,
            "invalid_indexes": invalid_indexes}


def _empty_registry(path: str, errors: List[Dict[str, str]]) -> Dict[str, Any]:
    return {
        "version": 1,
        "rules": [],
        "path": path,
        "ok": False,
        "errors": errors,
        "warnings": [],
        "stats": {"version": 1, "rules": 0, "enabled": 0, "by_tier": {},
                  "by_risk": {}, "actions": []},
        "_invalid_indexes": set(),
    }


# ---------------------------------------------------------------------------
# Load (mtime kes, fail-open)
# ---------------------------------------------------------------------------
def load(path: Optional[str] = None) -> Dict[str, Any]:
    """Ucitaj registry; nikad ne baca. Greske su u registry['errors']."""
    p = pathlib.Path(path or DEFAULT_PATH)
    try:
        mtime = p.stat().st_mtime_ns
    except OSError as e:
        reg = _empty_registry(str(p), [_err("-", "file", "ne mogu procitati: %s" % e)])
        _CACHE.update(path=None, mtime=None, registry=None)
        return reg

    if _CACHE.get("path") == str(p) and _CACHE.get("mtime") == mtime:
        return _CACHE["registry"]

    if _yaml is None:
        reg = _empty_registry(str(p), [_err("-", "yaml", "PyYAML nije instaliran (pip install pyyaml)")])
        _CACHE.update(path=None, mtime=None, registry=None)
        return reg

    try:
        data = _yaml.safe_load(p.read_text(encoding="utf-8"))
    except Exception as e:  # fail-open (parse/IO)
        reg = _empty_registry(str(p), [_err("-", "yaml", "parse greska: %s" % e)])
        _CACHE.update(path=None, mtime=None, registry=None)
        return reg

    v = _validate_data(data)
    reg = {
        "version": data.get("version") if isinstance(data, dict) else None,
        "rules": data.get("rules") if isinstance(data, dict) and isinstance(data.get("rules"), list) else [],
        "path": str(p),
        "ok": not v["errors"],
        "errors": v["errors"],
        "warnings": v["warnings"],
        "stats": v["stats"],
        "_invalid_indexes": v["invalid_indexes"],
    }
    _CACHE.update(path=str(p), mtime=mtime, registry=reg)
    return reg


def validate(path: Optional[str] = None) -> Dict[str, Any]:
    """Validiraj registry na zadatoj putanji (bez keširanja rezultata osim load-a)."""
    reg = load(path)
    return {
        "ok": bool(reg.get("ok")),
        "errors": list(reg.get("errors") or []),
        "warnings": list(reg.get("warnings") or []),
        "stats": dict(reg.get("stats") or {}),
        "path": reg.get("path"),
    }


# ---------------------------------------------------------------------------
# Match
# ---------------------------------------------------------------------------
def _confidence(rule: Dict[str, Any]) -> float:
    """Deterministicka pouzdanost iz oblika pravila (bez ucenja)."""
    pat = str(rule.get("match") or "")
    conf = 0.80
    if pat.startswith("^"):
        conf += 0.05
    if len(pat) >= 24:
        conf += 0.05
    if rule.get("normalize") is True:
        conf += 0.03
    if isinstance(rule.get("examples"), list) and len(rule["examples"]) >= 3:
        conf += 0.05
    return round(min(conf, 0.99), 2)


def match(text: Any, path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Vrati prvo enabled pravilo koje matcha ili None. Nikad ne baca."""
    try:
        if text is None or not str(text).strip():
            return None
        reg = load(path)
        invalid = reg.get("_invalid_indexes") or set()
        for idx, rule in enumerate(reg.get("rules") or []):
            if idx in invalid or not isinstance(rule, dict):
                continue
            if rule.get("enabled") is not True:
                continue
            if not rule_matches(rule, text):
                continue
            return {
                "id": rule.get("id"),
                "action": rule.get("action"),
                "risk": rule.get("risk"),
                "confidence": _confidence(rule),
                "tier_hint": rule.get("tier_hint"),
                "normalize": bool(rule.get("normalize")),
                "response_template": rule.get("response_template"),
            }
        return None
    except Exception as e:  # fail-open (nikad ne prekidaj pozivaca)
        _LOG.warning("intent match fail-open: %s", e)
        return None


# ---------------------------------------------------------------------------
# Shadow mode (log samo, bez izvrsenja)
# ---------------------------------------------------------------------------
def shadow(text: Any, path: Optional[str] = None,
           log_path: Optional[str] = None) -> Dict[str, Any]:
    """Izracunaj match i upisi JSONL red; NISTA ne izvrsava."""
    m = match(text, path)
    dest = pathlib.Path(log_path or DEFAULT_SHADOW_LOG)
    row = {
        "ts": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "text": str(text if text is not None else ""),
        "match": m,
        "mode": "shadow",
    }
    logged = False
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        logged = True
    except OSError as e:
        _LOG.warning("shadow log nije upisan (%s): %s", dest, e)
    _LOG.info("intent shadow: %s -> %s", row["text"][:80],
              (m or {}).get("id"))
    return {"shadow": True, "text": row["text"], "match": m,
            "log": str(dest), "logged": logged}


def list_rules(path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Vrati kopiju liste pravila (bez internih polja)."""
    reg = load(path)
    out = []
    for rule in reg.get("rules") or []:
        if isinstance(rule, dict):
            out.append({k: v for k, v in rule.items()})
    return out


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _fmt_err(e: Dict[str, str]) -> str:
    return "[%s] %s: %s" % (e.get("rule"), e.get("field"), e.get("msg"))


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        prog="gama_intent_registry",
        description="INTENT REGISTRY v1 — validacija, test i lista pravila.",
    )
    ap.add_argument("--path", default=None, help="putanja do intents.yaml")
    ap.add_argument("--validate", action="store_true", help="validiraj sva pravila")
    ap.add_argument("--test", metavar="UPIT", action="append", default=None,
                    help="testiraj match za upit (moze vise puta)")
    ap.add_argument("--list", action="store_true", help="lista pravila")
    ap.add_argument("--shadow", action="store_true",
                    help="uz --test upisi shadow log (bez izvrsenja)")
    ap.add_argument("--json", action="store_true", help="JSON izlaz")
    args = ap.parse_args(argv)

    if not (args.validate or args.test or args.list):
        ap.print_help()
        return 0

    rc = 0

    if args.validate:
        res = validate(args.path)
        stats = res.get("stats") or {}
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2, default=str))
        else:
            for e in res.get("errors") or []:
                print("ERROR " + _fmt_err(e))
            for w in res.get("warnings") or []:
                print("WARN  " + _fmt_err(w))
            if res.get("ok"):
                print("OK: %d pravila (%d enabled) | tier=%s risk=%s | putanja=%s" % (
                    stats.get("rules", 0), stats.get("enabled", 0),
                    stats.get("by_tier", {}), stats.get("by_risk", {}),
                    res.get("path")))
            else:
                print("FAIL: %d greske | putanja=%s" % (
                    len(res.get("errors") or []), res.get("path")))
        if not res.get("ok"):
            rc = 1

    if args.list:
        reg = load(args.path)
        rows = []
        for rule in reg.get("rules") or []:
            if not isinstance(rule, dict):
                continue
            rows.append({
                "id": rule.get("id"),
                "tier": rule.get("tier_hint"),
                "risk": rule.get("risk"),
                "action": rule.get("action"),
                "enabled": rule.get("enabled"),
                "match": rule.get("match"),
            })
        if args.json:
            print(json.dumps(rows, ensure_ascii=False, indent=2, default=str))
        else:
            for r in rows:
                print("%-22s %-12s %-7s %-18s %s  %s" % (
                    r["id"], r["tier"], r["risk"], r["action"],
                    "on " if r["enabled"] else "off", r["match"]))

    if args.test:
        for text in args.test:
            if args.shadow:
                res = shadow(text, args.path)
                out = {"text": text, "match": res["match"],
                       "shadow": True, "logged": res["logged"], "log": res["log"]}
            else:
                out = {"text": text, "match": match(text, args.path)}
            print(json.dumps(out, ensure_ascii=False, default=str))

    return rc


if __name__ == "__main__":
    sys.exit(main())
