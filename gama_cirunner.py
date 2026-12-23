"""GAMA headless CI runner (without HTTP) — extension of the gama_pr module.

Calls gama_pr.review() and adds a verdict for CI:
  - BLOCK if there are diagnostics (errors) OR test rc != 0
  - PASS otherwise

Returns: {ok, verdict, summary:{files, diagnostics_n, tests_rc}, markdown}
"""
import argparse
import contextlib
import json
import os
import sys
import tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import gama_pr as PR  # noqa: E402


def _summary(files, diags, tests):
    rc = tests.get("rc") if isinstance(tests, dict) else None
    return {"files": len(files or []),
            "diagnostics_n": len(diags or []),
            "tests_rc": rc}


def _verdict(diags, tests, run_tests):
    if diags:
        return "BLOCK"
    if run_tests and isinstance(tests, dict) and tests.get("rc") != 0:
        return "BLOCK"
    return "PASS"


def run_pr(repo, pr=None, base=None, run_tests=True, timeout=300):
    r = PR.review(repo, pr=pr, base=base, run_tests=run_tests, timeout=timeout)
    if not isinstance(r, dict) or not r.get("ok"):
        err = (r or {}).get("err") or "review nije uspio"
        md = "\n".join(["## GAMA PR review — BLOCK", "",
                        "- greška: %s" % err])
        return {"ok": False, "verdict": "BLOCK",
                "summary": {"files": 0, "diagnostics_n": 0, "tests_rc": None},
                "markdown": md, "err": err}
    diags = r.get("diagnostics") or []
    tests = r.get("tests")
    return {"ok": True, "verdict": _verdict(diags, tests, run_tests),
            "summary": _summary(r.get("files"), diags, tests),
            "markdown": r.get("markdown") or "",
            "pr": r.get("pr"), "base": r.get("base")}


def run_branch(repo, base="main", run_tests=True, timeout=300):
    return run_pr(repo, pr=None, base=base, run_tests=run_tests, timeout=timeout)


def _report(result):
    s = result.get("summary") or {}
    verdict = str(result.get("verdict") or "BLOCK")
    lines = ["## GAMA PR review — %s" % verdict, "",
             "**Verdict:** %s  |  **Fajlova:** %s  |  **Dijagnostika:** %s  |  **Testovi rc:** %s"
             % (verdict, s.get("files"), s.get("diagnostics_n"), s.get("tests_rc")), ""]
    md = str(result.get("markdown") or "").rstrip()
    if md:
        for ln in md.splitlines():
            # step-summary friendly: demote top-level "#" na "##"
            lines.append(("#" + ln) if ln.startswith("# ") else ln)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def emit(result, out_path):
    """Atomic write of the Markdown report (tmp + os.replace); return the path."""
    path = os.path.abspath(str(out_path))
    d = os.path.dirname(path) or "."
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    content = _report(result)
    fd, tmp = tempfile.mkstemp(prefix=".gama_ci_", suffix=".md", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        os.replace(tmp, path)
    except Exception:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description="GAMA headless CI/PR runner")
    ap.add_argument("--repo", required=True, help="putanja do git repozitorija")
    ap.add_argument("--pr", type=int, default=None, help="GitHub PR broj")
    ap.add_argument("--base", default=None, help="base branch za lokalni diff")
    ap.add_argument("--no-tests", action="store_true", help="ne pokreni pytest")
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--out", default=None, help="putanja za Markdown izvjestaj")
    ap.add_argument("--json", action="store_true", help="JSON na stdout")
    args = ap.parse_args(argv)

    run_tests = not args.no_tests
    if args.pr is not None:
        res = run_pr(args.repo, pr=args.pr, run_tests=run_tests, timeout=args.timeout)
    else:
        res = run_branch(args.repo, base=args.base or "main",
                         run_tests=run_tests, timeout=args.timeout)
    if args.out:
        emit(res, args.out)
    if args.json:
        print(json.dumps(res, ensure_ascii=False))
    else:
        print(_report(res))
    ok = bool(res.get("ok")) and res.get("verdict") == "PASS"
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
