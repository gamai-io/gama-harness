#!/usr/bin/env python3
"""EVAL GATE za GAMA harness (:7125).

Zlatni set: bench/golden_set.json (51 zadatak, 8 klasa).
Mjeri pass@1 po zadatku i po kategoriji preko /chat.

Samo stdlib. Ne dira gama_harness.py, ne restartuje servis.

Primjeri:
    python3 gama_eval.py --limit 3 --json
    python3 gama_eval.py --category kod --out /tmp/eval_kod.md
    python3 gama_eval.py --json --out /tmp/eval.md
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:7125"
HERE = os.path.dirname(os.path.abspath(__file__))
GOLDEN = os.path.join(HERE, "bench", "golden_set.json")
TOKEN_ENV_FILE = "/etc/gama-harness.env"


def load_token(env_file=TOKEN_ENV_FILE):
    """Token iz /etc/gama-harness.env (GAMA_HARNESS_TOKEN=...), pa iz okoline."""
    try:
        with open(env_file, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                if key.strip() in ("GAMA_HARNESS_TOKEN", "GAMA_HC_TOKEN"):
                    val = val.strip().strip('"').strip("'")
                    if val:
                        return val
    except OSError:
        pass
    return os.environ.get("GAMA_HARNESS_TOKEN") or os.environ.get("GAMA_HC_TOKEN") or ""


def load_cases(path=None):
    """Ucitaj zlatni set; vrati listu case dict-ova."""
    path = path or GOLDEN
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, dict):
        return list(data.get("cases") or [])
    return list(data or [])


def case_cat(case):
    return str(case.get("klasa") or case.get("category") or case.get("cat") or "?")


def case_id(case):
    return str(case.get("id") or case.get("name") or "?")


def http_chat(question, base=BASE, token="", timeout=60, sid="eval", model=None, nocache=True):
    payload = {"text": str(question), "sid": str(sid), "nocache": bool(nocache)}
    if model:
        payload["model"] = str(model)
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        str(base).rstrip("/") + "/chat",
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", "X-Token": str(token or "")},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", "replace")
    try:
        return json.loads(raw)
    except ValueError:
        return {"ok": False, "say": raw, "err": "non-json odgovor"}


def answer_text(reply):
    if isinstance(reply, dict):
        for key in ("say", "answer", "reply", "text", "out"):
            val = reply.get(key)
            if isinstance(val, str) and val.strip():
                return val
        return ""
    if reply is None:
        return ""
    return str(reply)


def check_case(case, say):
    """Vrati True ako odgovor prolazi provjeru iz case['check'] (ili expect_any)."""
    text = str(say or "")
    # NEG_ACCEPT_V1 (2026-11-11): za negativan case iskren "ne znam" je TACAN odgovor.
    try:
        _ncat = str(case.get("klasa") or case.get("category") or "").lower()
        _nchk = str(case.get("check") or "").lower()
    except Exception:
        _ncat, _nchk = "", ""
    if (_ncat in ("negativan", "negativna", "negative") or "ne znam" in _nchk) and re.search(
            r"(?i)\b(ne znam|ne mogu|nemam|nisam siguran|ne postoji|nema podatak|nemam podatak|ne znam tacno)\b", text):
        return True
    chk = case.get("check") or {}
    expect_any = case.get("expect_any")
    if not chk and expect_any is None:
        return bool(text.strip())

    if expect_any is not None:
        vals = expect_any if isinstance(expect_any, list) else [expect_any]
        return any(str(v).lower() in text.lower() for v in vals)

    typ = str(chk.get("type") or "contains_any").lower()
    if typ == "regex":
        pattern = chk.get("pattern") or chk.get("re") or ""
        try:
            return re.search(pattern, text, re.IGNORECASE | re.DOTALL) is not None
        except re.error:
            return False
    if typ == "contains_all":
        vals = chk.get("vals") or chk.get("any") or []
        return bool(vals) and all(str(v).lower() in text.lower() for v in vals)
    if typ == "equals":
        return text.strip().lower() == str(chk.get("val") or "").strip().lower()
    vals = chk.get("vals") or chk.get("any") or chk.get("expect_any") or []
    if isinstance(vals, str):
        vals = [vals]
    return any(str(v).lower() in text.lower() for v in vals)


def case_expect_vals(case):
    """Ocekivane vrijednosti/znacenje za judge prompt (vals, expect_any, pattern, val)."""
    chk = case.get("check") or {}
    if isinstance(chk, dict):
        vals = chk.get("vals") or chk.get("any") or chk.get("expect_any")
        if vals:
            return list(vals) if isinstance(vals, (list, tuple)) else [vals]
        if chk.get("pattern"):
            return [str(chk.get("pattern"))]
        if chk.get("val") is not None:
            return [str(chk.get("val"))]
    if case.get("expect_any") is not None:
        vals = case["expect_any"]
        return list(vals) if isinstance(vals, (list, tuple)) else [vals]
    return []


def judge_yes(text):
    """Protumaci judge odgovor: DA/YES -> True, sve ostalo (NE/NO/greska) -> False."""
    t = str(text or "").strip().upper()
    m = re.match(r"[^A-Z0-9]*(DA|YES)\b", t)
    return bool(m)


def judge_prompt(question, vals, answer, cap=2000):
    exp = vals if isinstance(vals, str) else ", ".join(str(v) for v in (vals or []))
    ans = str(answer or "")
    if cap and len(ans) > cap:
        ans = ans[:cap]
    return ("Pitanje: %s\nOčekivano značenje: %s\nOdgovor: %s\n"
            "Da li odgovor zadovoljava? Odgovori SAMO DA ili NE."
            % (str(question or ""), exp, ans))


def http_judge(question, vals, answer, base=BASE, token="", timeout=30,
               model="deepseek-flash", cap=2000):
    """LLM judge preko harness /chat; DA = pass. Greska/timeouts = False (fail-closed)."""
    prompt = judge_prompt(question, vals, answer, cap=cap)
    reply = http_chat(prompt, base=base, token=token, timeout=timeout,
                      sid="eval-judge", model=model)
    if isinstance(reply, dict) and reply.get("err"):
        return False
    return judge_yes(answer_text(reply))


def run_eval(limit=None, category=None, base=BASE, token=None, timeout=60, chat=None, cases=None,
             judge_call=None, judge_timeout=30, model=None, nocache=True):
    """Pokreni eval; vrati {ok,total,passed,pass_rate,by_category,results}."""
    if cases is None:
        cases = load_cases()
    if category:
        want = str(category).strip().lower()
        cases = [c for c in cases if case_cat(c).lower() == want]
    if limit is not None:
        try:
            limit = int(limit)
        except (TypeError, ValueError):
            limit = None
        if limit is not None and limit >= 0:
            cases = cases[:limit]

    if chat is None:
        if token is None:
            token = load_token()
        _sid = "eval-%d" % int(time.time())
        _base, _tok, _tmo = base, token, timeout

        def chat(question):
            return http_chat(question, base=_base, token=_tok, timeout=_tmo, sid=_sid,
                             model=model, nocache=nocache)

    by_category = {}
    results = []
    for case in cases:
        cat = case_cat(case)
        question = case.get("p") or case.get("question") or case.get("prompt") or ""
        t0 = time.perf_counter()
        err = ""
        try:
            reply = chat(question)
            say = answer_text(reply)
            if isinstance(reply, dict) and reply.get("err"):
                err = str(reply.get("err"))[:200]
        except Exception as exc:  # svaka greska je fail, ne prekid
            say = ""
            err = ("%s: %s" % (type(exc).__name__, exc))[:200]
        ms = int((time.perf_counter() - t0) * 1000)
        if err:
            ok = False
        else:
            try:
                ok = bool(check_case(case, say))
            except Exception:
                ok = False
        lexical_ok = ok
        judged = False
        judge_err = ""
        # SEMANTICKI JUDGE V1: leksicki checker je primaran; LLM sudi samo kad padne.
        if not ok and not err and judge_call is not None:
            judged = True
            try:
                verdict = judge_call(question, case_expect_vals(case), say)
                ok = judge_yes(verdict) if isinstance(verdict, str) else bool(verdict)
            except Exception as exc:
                ok = False
                judge_err = ("judge %s: %s" % (type(exc).__name__, exc))[:200]
        agg = by_category.setdefault(cat, {"n": 0, "passed": 0, "rate": 0.0})
        agg["n"] += 1
        if ok:
            agg["passed"] += 1
        head = re.sub(r"\s+", " ", str(say or ""))[:160]
        row = {"id": case_id(case), "cat": cat, "ok": ok, "ms": ms, "say_head": head,
               "lexical_ok": lexical_ok}
        if judged:
            row["judged"] = True
        if judge_err:
            row["judge_err"] = judge_err
        if err:
            row["err"] = err
        results.append(row)

    total = len(results)
    passed = sum(1 for r in results if r["ok"])
    for agg in by_category.values():
        agg["rate"] = round(100.0 * agg["passed"] / agg["n"], 1) if agg["n"] else 0.0
    pass_rate = round(100.0 * passed / total, 1) if total else 0.0
    judge_calls = sum(1 for r in results if r.get("judged"))
    judge_saved = sum(1 for r in results if r.get("judged") and r["ok"])
    return {
        "ok": True,
        "total": total,
        "passed": passed,
        "pass_rate": pass_rate,
        "by_category": by_category,
        "results": results,
        "judge_calls": judge_calls,
        "judge_saved": judge_saved,
        "avg_ms": int(sum(r["ms"] for r in results) / total) if total else 0,
    }


def markdown_summary(report, category=None):
    lines = []
    title = "GAMA eval" + (" — kategorija %s" % category if category else "")
    lines.append("# %s" % title)
    lines.append("")
    lines.append("pass@1 **%.1f%%** (%d/%d), prosj %d ms"
                 % (report.get("pass_rate", 0.0), report.get("passed", 0),
                    report.get("total", 0), report.get("avg_ms", 0)))
    if report.get("judge_calls"):
        lines.append("")
        lines.append("judge: %d poziva, spasio %d"
                     % (report.get("judge_calls", 0), report.get("judge_saved", 0)))
    lines.append("")
    lines.append("| kategorija | n | passed | rate |")
    lines.append("| --- | --- | --- | --- |")
    for cat in sorted(report.get("by_category") or {}):
        agg = report["by_category"][cat]
        lines.append("| %s | %d | %d | %.1f%% |" % (cat, agg["n"], agg["passed"], agg["rate"]))
    lines.append("")
    fails = [r for r in report.get("results") or [] if not r["ok"]]
    if fails:
        lines.append("## Fail")
        for row in fails:
            tag = "[judged] " if row.get("judged") else ""
            lines.append("- %s`%s` (%s) %d ms: %s"
                         % (tag, row["id"], row["cat"], row["ms"], row.get("say_head", "")[:120]))
        lines.append("")
    return "\n".join(lines) + "\n"


def _human_summary(report, category=None):
    out = ["eval: pass@1 %.1f%% (%d/%d), prosj %d ms"
           % (report["pass_rate"], report["passed"], report["total"], report["avg_ms"])]
    if report.get("judge_calls"):
        out.append("  judge: %d poziva, spasio %d"
                   % (report.get("judge_calls", 0), report.get("judge_saved", 0)))
    for cat in sorted(report["by_category"]):
        agg = report["by_category"][cat]
        out.append("  %-14s %5.1f%% (%d/%d)" % (cat, agg["rate"], agg["passed"], agg["n"]))
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="GAMA eval gate (zlatni set -> /chat)")
    ap.add_argument("--limit", type=int, default=None, help="samo prvih N case-ova")
    ap.add_argument("--category", default=None, help="samo jedna klasa (npr. kod)")
    ap.add_argument("--json", action="store_true", help="ispisi JSON na stdout")
    ap.add_argument("--out", default=None, help="upisi Markdown sazetak u fajl")
    ap.add_argument("--base", default=BASE, help="harness URL (default %s)" % BASE)
    ap.add_argument("--timeout", type=int, default=60, help="timeout po case-u (s)")
    ap.add_argument("--model", default=None, help="model override za /chat (npr. openrouter/baidu/ernie-5.5-flash-preview:free)")
    ap.add_argument("--nocache", action="store_true", default=True, help="salji nocache=true (default)")
    ap.add_argument("--judge", action="store_true",
                    help="semanticki LLM judge kad leksicki checker padne")
    ap.add_argument("--judge-timeout", type=int, default=30, help="timeout judge poziva (s)")
    ap.add_argument("--judge-model", default="deepseek-flash", help="model za judge")
    args = ap.parse_args(argv)

    judge_call = None
    if args.judge:
        _jtok = load_token()
        _jbase, _jtmo, _jmodel = args.base, args.judge_timeout, args.judge_model

        def judge_call(question, vals, answer):
            return http_judge(question, vals, answer, base=_jbase, token=_jtok,
                              timeout=_jtmo, model=_jmodel)

    report = run_eval(limit=args.limit, category=args.category,
                      base=args.base, timeout=args.timeout, judge_call=judge_call,
                      judge_timeout=args.judge_timeout, model=args.model, nocache=args.nocache)
    if args.out:
        md = markdown_summary(report, category=args.category)
        try:
            with open(args.out, "w", encoding="utf-8") as fh:
                fh.write(md)
        except OSError as exc:
            print("ne mogu pisati %s: %s" % (args.out, exc), file=sys.stderr)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(_human_summary(report, category=args.category))
    return 0


if __name__ == "__main__":
    sys.exit(main())
