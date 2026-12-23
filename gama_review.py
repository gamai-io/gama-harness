#!/usr/bin/env python3
"""GAMA REVIEW PIPELINE (REVIEW_PIPELINE_V1)

diff -> chunk po fajlu -> 2 reviewera paralelno (codex exec read-only, claude -p plan)
-> normalizacija P0/P1/P2 -> dedup -> sort -> JSON izvjestaj + exit code.

Ne mijenja nista u repozitoriju i ne uvozi gama_harness.py.
"""
import argparse
import concurrent.futures as cf
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

MAX_CHUNK_LINES = 400
DEFAULT_TIMEOUT = 90
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

SEV_RANK = {"P0": 0, "P1": 1, "P2": 2}
SEV_LABEL = {"P0": "kriticno", "P1": "visoko", "P2": "srednje/nisko"}

SEC_RE = re.compile(
    r"sql\s*injection|sqli|hard[\s-]?coded|hardkod|secret|token|api[\s_-]?key|password|"
    r"credential|path\s*traversal|directory\s*traversal|command\s*injection|"
    r"os\.system|shell\s*=\s*true|eval\(|pickle|deserial|ssrf|xss|xxe|"
    r"plain\s*text|plaintext|bypass|neautoriz|authoriz|privilege|"
    r"injection|traversal|eksploat|otkriva|curi|leak",
    re.I,
)
CATEGORIES = [
    ("sqli", re.compile(r"sql\s*injection|sqli|sql upit|spaja u sql|konkatenacij\w* u upit", re.I)),
    ("secret", re.compile(r"hard[\s-]?cod|hardkod|secret|token|api[\s_-]?key|password|lozink|credential|tajnk", re.I)),
    ("traversal", re.compile(r"path\s*traversal|directory\s*traversal|\\.\\./|proizvoljn\w* fajl|izvan base|"
                             r"putanj\w*.{0,40}bez validacij|bez validacij\w*.{0,40}putanj|sanitiz\w* putanj", re.I)),
    ("cmdi", re.compile(r"command\s*injection|os\.system|shell\s*=\s*true|subprocess.*shell|komandn\w* injection", re.I)),
    ("deser", re.compile(r"pickle|deserial|yaml\.load|unserialize", re.I)),
    ("ssrf", re.compile(r"ssrf|server-side request", re.I)),
    ("xss", re.compile(r"\bxss\b|cross-site scripting", re.I)),
    ("authz", re.compile(r"authoriz|autoriz|privilege|idor|bypass", re.I)),
]

P0_RE = re.compile(r"\bp0\b|critical|kriti[cč]|blocker|blokiraj|catastroph|rce\b|remote code", re.I)
P1_RE = re.compile(r"\bp1\b|high|visok|serious|ozbilj|major", re.I)

REVIEW_PROMPT = """Ti si strogi code/security reviewer. Pregledaj SAMO diff ispod.

PRAVILA:
- Mozes citati fajlove iz repozitorija radi konteksta (read-only). NISTA ne mijenjaj.
- Prijavljuj samo stvarne probleme u NOVIM/IZMIJENJENIM linijama (ne u postojecem kodu koji diff ne dira).
- Ne prijavljuj stil, formatiranje, nedostatak docstringa, niti "moglo bi biti ljepse".
- Ako nema stvarnih problema, vrati {"findings": []}.

SEVERITY (samo ove tri vrijednosti):
- P0 = odmah eksploatabilno ili katastrofalno: RCE, SQL/command injection sa korisnickim ulazom,
  hardkodovan tajni kljuc/token/lozinka u kodu, path traversal do citanja proizvoljnog fajla, gubitak podataka.
- P1 = sigurnosna slabost ili bug koji ce pasti u produkciji: nedostajuca validacija/authorizacija,
  nebezbedan API, race condition, nehandlovana greska koja rusi proces, plaintext osjetljivi podaci.
- P2 = korektnost/odrzavanje sa realnim rizikom: resource leak, pogresna granica, tiha greska, N+1.

FORMAT: vrati ISKLJUCIVO validan JSON, bez dodatnog teksta:
{"findings":[{"file":"relativna/putanja.py","line":123,"severity":"P0|P1|P2","issue":"sta je problem (1-3 recenice)","fix":"konkretna popravka"}]}
- "line" = broj linije u NOVOJ verziji fajla (desna strana diffa, + linije i kontekst).
- "file" = tacna putanja iz diffa (bez a/ i b/ prefiksa).
- Jedan nalaz = jedan problem. Ne ponavljaj isti nalaz za vise linija.

DIFF:
"""


# ---------- diff parsing ----------
class FileDiff:
    def __init__(self, path):
        self.path = path
        self.hunks = []          # list of dict(new_start, new_len, body=[(kind, no, text)])
        self.added = 0
        self.removed = 0
        self.total_new_lines = 0
        self.binary = False


def parse_unified_diff(text):
    files = []
    cur = None
    new_ln = 0
    in_hunk = False
    for raw in text.splitlines():
        line = raw.rstrip("\n")
        if line.startswith("diff --git "):
            m = re.match(r"diff --git a/(.+?) b/(.+)$", line)
            cur = FileDiff(m.group(2) if m else line[11:].strip())
            files.append(cur)
            in_hunk = False
            continue
        if line.startswith("--- ") or line.startswith("+++ ") or line.startswith("index "):
            continue
        if line.startswith("Binary files ") or line.startswith("GIT binary patch"):
            if cur:
                cur.binary = True
            continue
        if line.startswith("@@"):
            m = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
            if not cur:
                continue
            if m:
                new_ln = int(m.group(3))
                cur.hunks.append({"new_start": new_ln, "new_len": int(m.group(4) or 1),
                                  "header": line, "body": []})
            in_hunk = True
            continue
        if not in_hunk or cur is None or not cur.hunks:
            continue
        if line.startswith("\\"):
            continue
        kind, body = line[:1], line[1:]
        h = cur.hunks[-1]
        if kind == "+":
            h["body"].append(("+", new_ln, body))
            cur.added += 1
            cur.total_new_lines = max(cur.total_new_lines, new_ln)
            new_ln += 1
        elif kind == "-":
            h["body"].append(("-", None, body))
            cur.removed += 1
        elif kind == " " or line == "":
            h["body"].append((" ", new_ln, body))
            cur.total_new_lines = max(cur.total_new_lines, new_ln)
            new_ln += 1
        else:
            in_hunk = False
    return [f for f in files if f.hunks and not f.binary]


def _render_hunk(new_start, new_len, body):
    return "@@ -0,0 +%d,%d @@" % (new_start, max(new_len, 1)) + "\n" + "\n".join(
        k + t for k, _, t in body)


def split_file(fd, max_lines=MAX_CHUNK_LINES):
    """Split the file into chunks of max N lines, breaking between hunks (or within a huge hunk)."""
    chunks, cur_s, cur_len, cur_body = [], None, 0, []

    def flush():
        nonlocal cur_s, cur_len, cur_body
        if cur_body:
            chunks.append((cur_s, cur_len, cur_body))
        cur_s, cur_len, cur_body = None, 0, []

    for h in fd.hunks:
        pieces = [h["body"]] if len(h["body"]) <= max_lines else [
            h["body"][i:i + max_lines] for i in range(0, len(h["body"]), max_lines)]
        for part in pieces:
            if cur_len and cur_len + len(part) > max_lines:
                flush()
            if cur_s is None:
                first_no = next((no for k, no, _ in part if no is not None), h["new_start"])
                cur_s = first_no
            cur_body.extend(part)
            cur_len += len(part)
            if cur_len >= max_lines:
                flush()
    flush()
    return chunks


# ---------- reviewers ----------
def _clean(txt):
    return ANSI_RE.sub("", txt or "").strip()


def _run(cmd, prompt, timeout, cwd=None, stdin=True):
    if stdin:
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True,
                           timeout=timeout, cwd=cwd)
    else:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd)
    return _clean(r.stdout), _clean(r.stderr), r.returncode


def call_codex(prompt, repo, timeout, workdir):
    exe = shutil.which("codex")
    if not exe:
        raise RuntimeError("codex nije instaliran")
    schema = os.path.join(workdir, "schema.json")
    out = os.path.join(workdir, "codex_out.json")
    cmd = [exe, "exec", "--skip-git-repo-check", "-s", "read-only", "-C", repo,
           "--output-schema", schema, "-o", out, "-"]
    stdout, stderr, rc = _run(cmd, prompt, timeout)
    txt = ""
    try:
        if os.path.exists(out):
            with open(out, encoding="utf-8", errors="replace") as fh:
                txt = fh.read().strip()
    except Exception:
        txt = ""
    return txt or stdout, stderr


def call_claude(prompt, repo, timeout, workdir):
    exe = shutil.which("claude")
    if not exe:
        raise RuntimeError("claude nije instaliran")
    cmd = [exe, "-p", "--permission-mode", "plan"]
    stdout, stderr, rc = _run(cmd, prompt, timeout, cwd=repo)
    return stdout, stderr


UNAVAIL_RE = re.compile(
    r"session limit|hit your limit|rate.?limit|not logged in|please run /login|"
    r"credit balance|quota|usage limit|too many requests", re.I)


def reviewer(name, prompt, repo, timeout, workdir):
    t0 = time.time()
    try:
        if name == "codex":
            txt, err = call_codex(prompt, repo, timeout, workdir)
        else:
            txt, err = call_claude(prompt, repo, timeout, workdir)
    except subprocess.TimeoutExpired:
        return {"name": name, "ok": False, "reason": "timeout", "ms": int((time.time() - t0) * 1000),
                "text": ""}
    except Exception as e:
        return {"name": name, "ok": False, "reason": str(e)[:160],
                "ms": int((time.time() - t0) * 1000), "text": ""}
    blob = (txt + "\n" + err)
    if UNAVAIL_RE.search(blob) and not re.search(r'"findings"', txt):
        return {"name": name, "ok": False, "reason": UNAVAIL_RE.search(blob).group(0),
                "ms": int((time.time() - t0) * 1000), "text": txt or err}
    if not txt:
        return {"name": name, "ok": False, "reason": "prazan izlaz",
                "ms": int((time.time() - t0) * 1000), "text": ""}
    return {"name": name, "ok": True, "reason": None,
            "ms": int((time.time() - t0) * 1000), "text": txt}


# ---------- JSON extraction ----------
def extract_json(text):
    if not text:
        return None
    t = text.strip()
    try:
        return json.loads(t)
    except Exception:
        pass
    m = re.search(r"```(?:json)?\s*(.+?)```", t, re.S | re.I)
    if m:
        try:
            return json.loads(m.group(1).strip())
        except Exception:
            pass
    for opener, closer in (("{", "}"), ("[", "]")):
        start = t.find(opener)
        if start < 0:
            continue
        depth, in_str, esc = 0, False, False
        for i in range(start, len(t)):
            ch = t[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == opener:
                depth += 1
            elif ch == closer:
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(t[start:i + 1])
                    except Exception:
                        break
    return None


def normalize_severity(raw, issue):
    s = str(raw or "").strip()
    if P0_RE.search(s):
        return "P0"
    if P1_RE.search(s):
        return "P1"
    sev = "P2"
    if SEC_RE.search(str(issue or "")) and sev == "P2":
        sev = "P1"
    return sev


def normalize_findings(obj, files):
    if isinstance(obj, dict):
        items = obj.get("findings") or obj.get("nalazi") or obj.get("issues") or []
    elif isinstance(obj, list):
        items = obj
    else:
        items = []
    if not isinstance(items, list):
        return []
    out = []
    for it in items:
        if not isinstance(it, dict):
            continue
        f = str(it.get("file") or it.get("fajl") or "").strip().replace("\\", "/")
        f = re.sub(r"^(?:a|b)/", "", f)
        try:
            line = int(str(it.get("line") or it.get("linija") or 0).strip() or 0)
        except Exception:
            line = 0
        issue = str(it.get("issue") or it.get("problem") or it.get("opis") or "").strip()
        fix = str(it.get("fix") or it.get("popravka") or "").strip()
        if not issue:
            continue
        match = None
        if f in files:
            match = f
        else:
            for known in files:
                if f and (known.endswith("/" + f) or os.path.basename(known) == os.path.basename(f)):
                    match = known
                    break
        if not match:
            continue
        fd = files[match]
        valid = [no for h in fd.hunks for k, no, _ in h["body"] if k in ("+", " ",) and no]
        if line <= 0 or line not in valid:
            line = valid[0] if valid else 0
        out.append({"file": match, "line": line,
                    "severity": normalize_severity(it.get("severity") or it.get("ozbiljnost"), issue),
                    "issue": issue[:600], "fix": fix[:600]})
    return out


def _category(issue):
    for name, rx in CATEGORIES:
        if rx.search(issue or ""):
            return name
    return None


def _tokens(s):
    return set(re.findall(r"[a-zA-Z0-9_]{3,}", (s or "").lower()))


def dedup(findings):
    out = []
    for f in sorted(findings, key=lambda x: (x["file"], x["line"], SEV_RANK[x["severity"]])):
        merged = False
        cat_f = _category(f["issue"])
        for g in out:
            if g["file"] != f["file"] or abs(g["line"] - f["line"]) > 1:
                continue
            cat_g = _category(g["issue"])
            a0, b0 = _tokens(g["issue"]), _tokens(f["issue"])
            jac0 = len(a0 & b0) / max(1, len(a0 | b0))
            same_cat = bool(cat_f) and cat_f == cat_g and (
                g["line"] == f["line"] or jac0 >= 0.25)
            if same_cat:
                if SEV_RANK[f["severity"]] < SEV_RANK[g["severity"]] or (
                        f["severity"] == g["severity"] and len(f["issue"]) > len(g["issue"]) + 20):
                    g["severity"] = f["severity"]
                    g["issue"] = f["issue"]
                    g["fix"] = g["fix"] if len(g["fix"]) >= len(f["fix"]) else f["fix"]
                g["category"] = cat_f
                g["line"] = min(g["line"], f["line"])
                g["reviewers"] = sorted(set(g.get("reviewers", [])) | set(f.get("reviewers", [])))
                merged = True
                break
            a, b = _tokens(g["issue"]), _tokens(f["issue"])
            jac = len(a & b) / max(1, len(a | b))
            ratio = difflib.SequenceMatcher(None, g["issue"][:200], f["issue"][:200]).ratio()
            if jac >= 0.34 or ratio >= 0.62:
                if SEV_RANK[f["severity"]] < SEV_RANK[g["severity"]]:
                    g["severity"] = f["severity"]
                    g["issue"] = f["issue"]
                    g["fix"] = g["fix"] or f["fix"]
                g["line"] = min(g["line"], f["line"])
                g["reviewers"] = sorted(set(g.get("reviewers", [])) | set(f.get("reviewers", [])))
                merged = True
                break
        if not merged:
            if cat_f:
                f["category"] = cat_f
            out.append(f)
    return sorted(out, key=lambda x: (SEV_RANK[x["severity"]], x["file"], x["line"]))


# ---------- main pipeline ----------
def get_diff(args):
    if args.patch:
        with open(args.patch, encoding="utf-8", errors="replace") as fh:
            return fh.read(), "patch:" + args.patch
    if not os.path.isdir(os.path.join(args.repo, ".git")):
        raise SystemExit("nije git repo: %s" % args.repo)
    if args.base == "HEAD":
        cmd = ["git", "-C", args.repo, "diff", "HEAD"]
    else:
        cmd = ["git", "-C", args.repo, "diff", "%s...HEAD" % args.base]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    diff = r.stdout
    if not diff.strip() and args.base != "HEAD":
        r2 = subprocess.run(["git", "-C", args.repo, "diff", args.base],
                            capture_output=True, text=True, timeout=120)
        diff = r2.stdout
    return diff, cmd[3]


def main():
    ap = argparse.ArgumentParser(description="GAMA review pipeline (diff -> P0/P1/P2 nalazi)")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--base", default="HEAD", help="HEAD = radni tree; branch/sha = base...HEAD")
    ap.add_argument("--patch", help="unified diff fajl umjesto git diff-a")
    ap.add_argument("--json", dest="json_out", help="putanja za JSON izvjestaj")
    ap.add_argument("--fail-on", default="none", choices=["none", "P0", "P1", "P0,P1", "p0", "p1"])
    ap.add_argument("--reviewers", default=os.environ.get("GAMA_REVIEW_REVIEWERS", "codex,claude"))
    ap.add_argument("--timeout", type=int,
                    default=int(os.environ.get("GAMA_REVIEW_TIMEOUT", DEFAULT_TIMEOUT)))
    ap.add_argument("--max-chunks", type=int,
                    default=int(os.environ.get("GAMA_REVIEW_MAX_CHUNKS", "24")))
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    t0 = time.time()
    repo = os.path.abspath(args.repo)
    diff, src = get_diff(args)
    files = {f.path: f for f in parse_unified_diff(diff)}

    review_raw = []
    coverage = {"files_total": len(files), "files_reviewed": 0, "chunks": 0,
                "_reviewed": set(),
                "lines_changed": sum(f.added + f.removed for f in files.values()),
                "lines_added": sum(f.added for f in files.values()),
                "lines_removed": sum(f.removed for f in files.values()),
                "lines_reviewed": 0, "diff_bytes": len(diff)}

    names = [n.strip() for n in args.reviewers.split(",") if n.strip()]
    stats = {n: {"ok": 0, "failed": 0, "errors": [], "ms": 0} for n in names}
    tasks = []
    for path, fd in files.items():
        if fd.binary:
            continue
        for (s, ln, body) in split_file(fd):
            tasks.append((path, s, ln, body))
    tasks = tasks[:args.max_chunks]

    workroot = tempfile.mkdtemp(prefix="gama_review_")
    schema = {"type": "object", "properties": {"findings": {"type": "array", "items": {
        "type": "object",
        "properties": {"file": {"type": "string"}, "line": {"type": "integer"},
                       "severity": {"type": "string", "enum": ["P0", "P1", "P2"]},
                       "issue": {"type": "string"}, "fix": {"type": "string"}},
        "required": ["file", "line", "severity", "issue", "fix"],
        "additionalProperties": False}}},
        "required": ["findings"], "additionalProperties": False}
    for i, (path, s, ln, body) in enumerate(tasks):
        d = os.path.join(workroot, "c%d" % i)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "schema.json"), "w", encoding="utf-8") as fh:
            json.dump(schema, fh)

    def run_chunk(item):
        idx, (path, s, ln, body) = item
        chunk_diff = "diff --git a/%s b/%s\n--- a/%s\n+++ b/%s\n%s\n" % (
            path, path, path, path, _render_hunk(s, ln, body))
        prompt = REVIEW_PROMPT + chunk_diff
        wd = os.path.join(workroot, "c%d" % idx)
        local = []
        with cf.ThreadPoolExecutor(max_workers=max(1, len(names))) as ex:
            futs = {ex.submit(reviewer, n, prompt, repo, args.timeout, wd): n for n in names}
            for fut in cf.as_completed(futs):
                res = fut.result()
                n = res["name"]
                stats[n]["ms"] += res["ms"]
                if not res["ok"]:
                    stats[n]["failed"] += 1
                    stats[n]["errors"].append(res["reason"])
                    continue
                stats[n]["ok"] += 1
                obj = extract_json(res["text"])
                for f in normalize_findings(obj, files):
                    f["reviewers"] = [n]
                    local.append(f)
        return path, len(body), local

    all_findings = []
    with cf.ThreadPoolExecutor(max_workers=4) as ex:
        for path, nlines, local in ex.map(run_chunk, list(enumerate(tasks))):
            coverage["chunks"] += 1
            coverage["_reviewed"].add(path)
            coverage["lines_reviewed"] += nlines
            all_findings.extend(local)

    coverage["files_reviewed"] = len(coverage.pop("_reviewed"))
    findings = dedup(all_findings)
    degraded = any(v["failed"] > 0 for v in stats.values()) or not any(
        v["ok"] > 0 for v in stats.values())
    summary = {k: sum(1 for f in findings if f["severity"] == k) for k in ("P0", "P1", "P2")}
    fail_on = {s.upper() for s in args.fail_on.replace(" ", "").split(",") if s and s != "none"}
    threshold = set()
    for lvl in fail_on:
        if lvl == "P0":
            threshold |= {"P0"}
        elif lvl == "P1":
            threshold |= {"P0", "P1"}
        elif lvl == "P2":
            threshold |= {"P0", "P1", "P2"}
    failed = bool(threshold & {f["severity"] for f in findings})

    report = {
        "ok": not failed,
        "tool": "gama_review.py",
        "version": "REVIEW_PIPELINE_V1",
        "repo": repo,
        "diff_source": src,
        "base": args.base,
        "elapsed_ms": int((time.time() - t0) * 1000),
        "degraded": bool(degraded),
        "reviewers": {n: {"ok": v["ok"], "failed": v["failed"], "total_ms": v["ms"],
                          "errors": sorted(set(str(e) for e in v["errors"]))[:4]}
                      for n, v in stats.items()},
        "coverage": coverage,
        "summary": summary,
        "gate": {"fail_on": sorted(fail_on), "failed": failed},
        "findings": findings,
    }
    js = json.dumps(report, ensure_ascii=False, indent=2)
    if args.json_out:
        os.makedirs(os.path.dirname(os.path.abspath(args.json_out)), exist_ok=True)
        with open(args.json_out, "w", encoding="utf-8") as fh:
            fh.write(js + "\n")

    if not args.quiet:
        sys.stdout.write(js + "\n" if not args.json_out else "")
        err = ("review: %d fajlova / %d chunkova / %d linija | P0=%d P1=%d P2=%d | "
               "%dms | degraded=%s | %s\n") % (
            coverage["files_reviewed"], coverage["chunks"], coverage["lines_reviewed"],
            summary["P0"], summary["P1"], summary["P2"], report["elapsed_ms"],
            report["degraded"], ", ".join("%s ok=%d fail=%d" % (n, v["ok"], v["failed"])
                                          for n, v in stats.items()))
        sys.stderr.write(err)
        if failed:
            sys.stderr.write("GATE FAIL (%s)\n" % ",".join(sorted(fail_on)))
    return 1 if failed else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except SystemExit:
        raise
    except Exception as e:
        sys.stderr.write("gama_review: %s\n" % e)
        sys.exit(2)
