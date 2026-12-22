#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GAMA VERIFY GATE — verifikator: tvrdnje odgovora protiv izvora.

Pravilo (iz plana): odgovor je potvrđen samo ako
  potvrdjeno / (potvrdjeno + nepotvrdjeno) >= prag  (default 0.80)
Brojevi/šifre/cijene se provjeravaju EXACT match-om (ne NLI).

Dva režima
----------
1. DEFAULT (``GAMA_VERIFY_CASCADE=0``) — staro ponašanje, bez izmjena:
   number exact gate + harness ``POST /verify`` (NLI preko harnessa).

2. CASCADE (``GAMA_VERIFY_CASCADE=1``) — deterministički → opcionalni NLI →
   opcionalni judge, preko ``gama_verify_cascade.verify_claims``. Rezultat je
   ``pass`` / ``fail`` / ``abstain`` SA evidence listom. Nema adaptera ⇒
   ``abstain`` (nikad izmišljen pass). Pass se nikad ne tvrdi bez dokaza:
   ako pass dolazi samo iz adaptera, a nema nijednog evidence itema, gate
   spušta odluku na ``abstain`` (``status=abstain_no_evidence``).

Env / config (cascade režim)
----------------------------
Sve je opcionalno; bez ijedne varijable cascade radi deterministički i
abstainira na neriješenim tvrdnjama.

  GAMA_VERIFY_CASCADE=0|1|true|false|yes|no|on|off   (default 0)
  GAMA_VERIFY_CASCADE_CONFIG=/path/config.json       (opciono)
  GAMA_VERIFY_NLI=module:function                    (opciono)
  GAMA_VERIFY_JUDGE=module:function                  (opciono)
  GAMA_VERIFY_SQL=module:function                    (opciono, query -> rows)
  GAMA_VERIFY_THRESHOLD=0.80                         (opciono)
  GAMA_VERIFY_NLI_MIN_SCORE=0.0                      (opciono)

Config JSON (ključevi, svi opcioni)::

  {
    "enabled": true,
    "threshold": 0.80,
    "nli_min_score": 0.0,
    "nli": "my_adapters:nli",
    "judge": "my_adapters:judge",
    "sql": "my_adapters:sql_rows"
  }

Prioritet: eksplicitni Python argument > env varijabla > config fajl >
default. Adapter spec je ``"paket.modul:callable"`` ili
``"paket.modul.callable"``. Adapter koji se ne može učitati tretira se kao
``unavailable`` (abstain), nikad kao refutacija.

Adapter ugovor (isti kao u ``gama_verify_cascade``)::

  nli(claim_text: str, evidence_texts: list[str]) -> dict | str | bool
  judge(claim_text: str, evidence_texts: list[str]) -> dict | str | bool
  sql_rows(query: str) -> list[dict] | {"rows": list[dict]}

Limiti (cascade režim)
----------------------
- Brojevi u odgovoru: stari exact gate ostaje hard-refutation (missing ⇒ fail).
- Threshold: clamp [0.0, 1.0]; NLI min score: clamp >= 0.0.
- Deterministička aritmetika: izraz <= 256 znakova, <= 64 AST čvora,
  eksponent |e| <= 32, |rezultat| <= 1e15.
- Evidence snippet u izlazu: <= 240 znakova.
- Nema model download-a ni mrežnih poziva u ovom modulu; sve što radi mrežu
  radi isključivo injectirani adapter ili (default režim) harness /verify.
- Pass bez evidence itema dozvoljen je samo ako je SVaka support tvrdnja
  deterministička (npr. čista aritmetika). Adapter-pass bez izvora ⇒ abstain.

Uz svaku provjeru upisuje evidence (`verify`) i vraća exit kod:
  0 = potvrđeno (pass), 1 = nepotvrđeno/fail, 2 = abstain ili greška

CLI:
  python3 gama_verify_gate.py --answer "Kupaca je 1115." --source "baza vp2026: kupdob = 1115" [--min 0.8]
  python3 gama_verify_gate.py --file out.json      # {"answer": "...", "sources": ["...", {"text":"..."}]}
  GAMA_VERIFY_CASCADE=1 python3 gama_verify_gate.py --answer "..." --source "..."

Python:
  from gama_verify_gate import gate
  gate(answer, sources)   # -> {ok, decision, verdict, evidence, ...}
"""
from __future__ import annotations

import argparse
import importlib
import json
import os
import re
import sys
import urllib.request

HAR = os.environ.get("GAMA_HARNESS", "http://127.0.0.1:7125")
TOK_FILES = ("/etc/gama-harness.env", "/etc/gama-cli.env")

CASCADE_ENV = "GAMA_VERIFY_CASCADE"
CONFIG_ENV = "GAMA_VERIFY_CASCADE_CONFIG"
NLI_ENV = "GAMA_VERIFY_NLI"
JUDGE_ENV = "GAMA_VERIFY_JUDGE"
SQL_ENV = "GAMA_VERIFY_SQL"
THRESHOLD_ENV = "GAMA_VERIFY_THRESHOLD"
NLI_MIN_SCORE_ENV = "GAMA_VERIFY_NLI_MIN_SCORE"

_TRUTHY = {"1", "true", "yes", "on", "y", "t"}
_FALSY = {"0", "false", "no", "off", "n", "f", ""}


def _tok() -> str:
    v = os.getenv("GAMA_HARNESS_TOKEN")
    if v:
        return v
    for f in TOK_FILES:
        try:
            for ln in open(f, encoding="utf-8", errors="replace"):
                if ln.startswith("GAMA_HARNESS_TOKEN="):
                    return ln.split("=", 1)[1].strip().strip('"\'')
        except OSError:
            pass
    return ""


def _post(path: str, body: dict, timeout: int = 120) -> dict:
    req = urllib.request.Request(HAR + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "X-Token": _tok()})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


def _nums(text: str) -> set[str]:
    out = set()
    # VERIFY_NUM_SINGLE_DIGIT_V1 + NUM_DECIMAL_SIGN_V1: cuva decimale i znak;
    # hiljade se skidaju samo kod grupisanih 3-cifrenih grupa (1.114 / 1,234,567).
    for m in re.finditer(r"(?<![\w.])[+-]?\d+(?:[.,]\d+)*", text or ""):
        tok = m.group(0)
        sign = ""
        if tok[0] in "+-":
            sign, tok = tok[0] if tok[0] == "-" else "", tok[1:]
        if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", tok):
            out.add(sign + tok.replace(".", "").replace(",", ""))
        else:
            out.add(sign + tok.replace(",", "."))
    return out


# ---------------------------------------------------------------------------
# Cascade configuration / adapter injection
# ---------------------------------------------------------------------------

def _truthy(value) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value if value is not None else "").strip().lower()
    if text in _TRUTHY:
        return True
    if text in _FALSY:
        return False
    return False


def _as_float(value, default=None):
    if value is None or value == "":
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def load_cascade_config(path: str = "") -> dict:
    """Load cascade config from JSON + env overrides (env wins over file)."""
    cfg = {
        "enabled": False,
        "threshold": None,
        "nli_min_score": 0.0,
        "nli": None,
        "judge": None,
        "sql": None,
        "config_error": "",
    }

    path = path or os.getenv(CONFIG_ENV, "")
    if path:
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key in ("enabled", "threshold", "nli_min_score", "nli", "judge", "sql"):
                    if key in data:
                        cfg[key] = data[key]
            else:
                cfg["config_error"] = "config is not a JSON object"
        except (OSError, ValueError) as exc:
            cfg["config_error"] = "config error: %s" % str(exc)[:160]

    if CASCADE_ENV in os.environ:
        cfg["enabled"] = _truthy(os.environ.get(CASCADE_ENV))
    if THRESHOLD_ENV in os.environ:
        cfg["threshold"] = _as_float(os.environ.get(THRESHOLD_ENV), cfg["threshold"])
    if NLI_MIN_SCORE_ENV in os.environ:
        cfg["nli_min_score"] = _as_float(os.environ.get(NLI_MIN_SCORE_ENV), cfg["nli_min_score"])
    for env, key in ((NLI_ENV, "nli"), (JUDGE_ENV, "judge"), (SQL_ENV, "sql")):
        if os.environ.get(env):
            cfg[key] = os.environ[env]

    cfg["enabled"] = _truthy(cfg.get("enabled"))
    return cfg


def load_adapter(spec):
    """Resolve an adapter spec to a callable.

    Accepts a callable directly, ``"module:function"`` or ``"module.function"``.
    Returns ``(callable_or_None, error_string)``. Import/lookup errors are
    reported but never raised: the cascade treats the stage as unavailable.
    """
    if spec is None or spec == "":
        return None, ""
    if callable(spec):
        return spec, ""

    text = str(spec).strip()
    module_name = func_name = ""
    if ":" in text:
        module_name, func_name = text.rsplit(":", 1)
    elif "." in text:
        module_name, func_name = text.rsplit(".", 1)
    else:
        return None, "adapter spec must be 'module:function': %s" % text[:80]

    try:
        module = importlib.import_module(module_name)
        func = getattr(module, func_name)
    except Exception as exc:  # noqa: BLE001 - unavailable adapter must not crash
        return None, "adapter load error (%s): %s" % (text[:80], str(exc)[:120])

    if not callable(func):
        return None, "adapter is not callable: %s" % text[:80]
    return func, ""


def _resolve_adapters(nli=None, judge=None, sql_rows=None, cfg=None):
    cfg = cfg or {}
    resolved = {}
    errors = []

    specs = {
        "nli": nli if nli is not None else cfg.get("nli"),
        "judge": judge if judge is not None else cfg.get("judge"),
        "sql": sql_rows if sql_rows is not None else cfg.get("sql"),
    }
    for name, spec in specs.items():
        func, error = load_adapter(spec)
        if error:
            errors.append("%s: %s" % (name, error))
        resolved[name] = func
    resolved["errors"] = errors
    return resolved


def _import_cascade():
    try:
        import gama_verify_cascade as cascade
        return cascade
    except Exception as exc:  # noqa: BLE001
        return exc


# ---------------------------------------------------------------------------
# Default (legacy) gate
# ---------------------------------------------------------------------------

def _gate_legacy(answer: str, src_texts, min_ratio: float) -> dict:
    # VERIFY_NO_EVIDENCE_ABSTAIN_V1: bez ijednog izvora ne smije biti "confirmed".
    if not src_texts:
        return {"ok": False, "decision": "abstain", "status": "abstain_no_evidence",
                "ratio": 0.0, "min_ratio": min_ratio, "missing_numbers": [], "claims": [],
                "n_sources": 0, "verdict": "abstain", "cascade": False,
                "reason": "no sources/evidence"}
    joined = " ".join(src_texts)

    # 1) EXACT gate za brojeve: svaki broj iz odgovora mora postojati u izvorima
    ans_nums = _nums(answer)
    src_nums = _nums(joined)
    missing = sorted(n for n in ans_nums if n not in src_nums)

    # 2) NLI/claim gate preko harnessa
    claims, ratio = [], 0.0
    try:
        r = _post("/verify", {"answer": answer, "sources": [{"text": t} for t in src_texts]})
        claims = r.get("claims") or []
        v = r.get("verification") or {}
        sup = int(v.get("potvrdjeno") or r.get("supported") or 0)
        uns = int(v.get("nepotvrdjeno") or r.get("unsupported") or 0)
        ratio = (sup / (sup + uns)) if (sup + uns) else 0.0
        ok_nli = (ratio >= min_ratio) or (not claims and not uns)
    except Exception as e:
        claims = [{"error": str(e)[:120]}]
        ok_nli = False

    ok = ok_nli and not missing
    return {
        "ok": ok,
        "decision": "pass" if ok else "fail",
        "ratio": round(ratio, 3),
        "min_ratio": min_ratio,
        "missing_numbers": missing,
        "claims": claims,
        "n_sources": len(src_texts),
        "verdict": "confirmed" if ok else "unconfirmed",
        "cascade": False,
    }


# ---------------------------------------------------------------------------
# Cascade gate
# ---------------------------------------------------------------------------

def _gate_cascade(answer: str, src_texts, min_ratio: float, *,
                  nli=None, judge=None, sql_rows=None, nli_min_score: float = 0.0) -> dict:
    cascade = _import_cascade()
    answer = str(answer if answer is not None else "")
    if isinstance(cascade, Exception):
        return {
            "ok": False,
            "decision": "abstain",
            "ratio": 0.0,
            "min_ratio": min_ratio,
            "missing_numbers": [],
            "claims": [],
            "n_sources": len(src_texts),
            "verdict": "abstain",
            "cascade": True,
            "status": "abstain_cascade_unavailable",
            "reason": "gama_verify_cascade import failed: %s" % str(cascade)[:160],
            "evidence": [],
            "evidence_ids": [],
            "adapters": {"nli": "unavailable", "judge": "unavailable"},
        }

    evidence_items = [{"id": "E%d" % (i + 1), "text": str(t)}
                      for i, t in enumerate(src_texts)]
    claims = cascade.split_claims(answer)
    if not claims and str(answer or "").strip():
        claims = [str(answer).strip()]

    result = cascade.verify_claims(
        claims,
        evidence_items,
        threshold=min_ratio,
        nli=nli,
        judge=judge,
        sql_rows=sql_rows,
        nli_min_score=max(0.0, float(nli_min_score or 0.0)),
    )

    # VERIFY_NO_SOURCES_NO_NUMBER_REFUTE_V1: bez izvora nema sta da refutuje brojeve;
    # deterministic arithmetic smije pass (docstring), a pass-without-evidence se i dalje odbija.
    if src_texts:
        ans_nums = _nums(answer)
        src_nums = _nums(" ".join(src_texts))
        missing = sorted(n for n in ans_nums if n not in src_nums)
    else:
        missing = []

    decision = result.get("decision", "abstain")
    status = result.get("status", "")
    reason = result.get("reason", "")
    supported_claims = [c for c in result.get("claims", [])
                        if c.get("verdict") == cascade.SUPPORT]

    # 1) Stari number-exact gate je hard refutation.
    if missing:
        decision = "fail"
        status = "refuted_missing_numbers"
        reason = "number(s) missing from sources: %s; %s" % (
            ", ".join(missing[:5]), reason)

    # 2) Nikad pass bez dokaza: adapter-pass bez ijednog evidence itema ⇒ abstain.
    if decision == "pass":
        has_evidence = bool(result.get("evidence_ids"))
        all_deterministic = all(
            c.get("stage") == "deterministic" for c in supported_claims) if supported_claims else False
        if not has_evidence and not all_deterministic:
            decision = "abstain"
            status = "abstain_no_evidence"
            reason = "pass claimed by adapter without evidence items; refusing"

    evidence_id = ""
    ok = decision == "pass"
    verdict = {"pass": "confirmed", "fail": "unconfirmed"}.get(decision, "abstain")

    try:
        import gama_evidence as EV
        evidence_id = EV.record(
            "verify",
            {"decision": decision, "status": status, "stage": result.get("stage"),
             "ratio": result.get("support_ratio"), "min": min_ratio,
             "missing_numbers": missing[:5],
             "counts": result.get("counts"),
             "adapters": result.get("adapters"),
             "n_evidence": len(result.get("evidence_ids", []))},
            tool="verifier", ok=ok, verdict=verdict,
        )
    except Exception:
        pass

    return {
        "ok": ok,
        "decision": decision,
        "ratio": result.get("support_ratio", 0.0),
        "min_ratio": min_ratio,
        "missing_numbers": missing,
        "claims": result.get("claims", []),
        "n_sources": len(src_texts),
        "verdict": verdict,
        "cascade": True,
        "stage": result.get("stage"),
        "status": status,
        "reason": reason,
        "counts": result.get("counts"),
        "adapters": result.get("adapters"),
        "nli_min_score": max(0.0, float(nli_min_score or 0.0)),
        "evidence": result.get("evidence", []),
        "evidence_ids": result.get("evidence_ids", []),
        "evidence_id": evidence_id,
        "support_ratio": result.get("support_ratio", 0.0),
        "threshold": result.get("threshold", min_ratio),
        "stats": result.get("stats"),
    }


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def gate(answer: str, sources, min_ratio: float = 0.80, *,
         cascade=None, nli=None, judge=None, sql_rows=None,
         nli_min_score=None, config=None) -> dict:
    """Verify an answer against sources.

    ``cascade``/``nli``/``judge``/``sql_rows``/``nli_min_score`` may be passed
    explicitly (tests, library use). When omitted, env/config is used.
    Default behaviour (cascade disabled) is byte-for-byte the legacy gate.
    """
    if isinstance(sources, str):
        sources = [sources]
    src_texts = []
    for s in sources or []:
        if isinstance(s, dict):
            src_texts.append(str(s.get("text") or s.get("content") or ""))
        else:
            src_texts.append(str(s))

    # NAPOMENA: bez izvora cascade smije deterministic arithmetic pass; legacy put
    # (_gate_legacy) i cascade pass-without-evidence vec vracaju abstain.
    config = config if isinstance(config, dict) else {}
    cfg = load_cascade_config(str(config.get("config_path") or ""))
    for key in ("enabled", "threshold", "nli_min_score", "nli", "judge", "sql"):
        if key in config:
            cfg[key] = config[key]
    cfg["enabled"] = _truthy(cfg.get("enabled"))

    enabled = _truthy(cascade) if cascade is not None else _truthy(cfg.get("enabled"))

    if not enabled:
        return _gate_legacy(answer, src_texts, min_ratio)

    adapters = _resolve_adapters(nli=nli, judge=judge, sql_rows=sql_rows, cfg=cfg)

    threshold = _as_float(cfg.get("threshold"), min_ratio)
    if threshold is None:
        threshold = min_ratio
    threshold = max(0.0, min(1.0, float(threshold)))

    min_score = nli_min_score
    if min_score is None:
        min_score = cfg.get("nli_min_score")

    result = _gate_cascade(
        answer, src_texts, threshold,
        nli=adapters["nli"], judge=adapters["judge"], sql_rows=adapters["sql"],
        nli_min_score=max(0.0, float(_as_float(min_score, 0.0) or 0.0)),
    )
    if adapters["errors"]:
        result["adapter_errors"] = adapters["errors"]
    return result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--answer", default="")
    ap.add_argument("--source", action="append", default=[])
    ap.add_argument("--file", default="")
    ap.add_argument("--min", type=float, default=0.80)
    ap.add_argument("--cascade", default=None,
                    help="override GAMA_VERIFY_CASCADE (0/1)")
    ap.add_argument("--config", default="", help="cascade JSON config path")
    ap.add_argument("--nli", default="", help="NLI adapter 'module:function'")
    ap.add_argument("--judge", default="", help="judge adapter 'module:function'")
    ap.add_argument("--sql", default="", help="SQL rows adapter 'module:function'")
    ap.add_argument("--nli-min-score", type=float, default=None)
    ap.add_argument("pos", nargs="*", help="<answer> [<source> ...] (alternativa za --answer/--source)")
    a = ap.parse_args()

    if a.file:
        try:
            with open(a.file, "r", encoding="utf-8") as _f:
                d = json.load(_f)
            if not isinstance(d, dict):
                raise ValueError("JSON mora biti objekat")
            ans, srcs = d.get("answer", ""), d.get("sources") or []
        except Exception as _fe:
            print(json.dumps({"ok": False, "err": "file_error: %s" % str(_fe)[:160]},
                             ensure_ascii=False))
            return 2
    else:
        ans, srcs = a.answer, a.source
    if not ans and a.pos:
        ans, srcs = a.pos[0], a.pos[1:]
    if not (0.0 <= float(a.min) <= 1.0):
        print(json.dumps({"ok": False, "err": "--min mora biti u [0,1]"})); return 2
    if not ans:
        print(json.dumps({"ok": False, "err": "nema odgovora (--answer/--file ili pozicioni)"})); return 2

    config = {}
    if a.config:
        config["config_path"] = a.config
    r = gate(ans, srcs, a.min, cascade=a.cascade, config=config,
             nli=a.nli or None, judge=a.judge or None, sql_rows=a.sql or None,
             nli_min_score=a.nli_min_score)
    print(json.dumps(r, ensure_ascii=False, indent=1))

    if not r.get("cascade"):
        return 0 if r["ok"] else 1
    return {"pass": 0, "fail": 1}.get(r.get("decision"), 2)


if __name__ == "__main__":
    sys.exit(main())
