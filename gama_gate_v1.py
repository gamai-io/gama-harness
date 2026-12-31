"""Extracted from gama_harness (gama_gate_v1); live harness context resolved at call time."""


def review_blocked(harness, finding):
    """True = nalaz sadrzi blokirajucu klasu. Negacija NEPOSREDNO uz kljucnu rijec ne blokira."""
    h = harness
    _REVIEW_BLOCK_RE = h._REVIEW_BLOCK_RE
    _re = h._re
    txt = str(finding or "")
    if not txt.strip():
        return False
    for m in _REVIEW_BLOCK_RE.finditer(txt):
        pre = txt[max(0, m.start() - 40):m.start()]
        if _re.search(r'(?:\bnema|\bnije|\bbez|\bno|\bnot|\bwithout)\s+(?:[^\W\d_]+\s+){0,2}$', pre, _re.I):
            continue
        if _re.search(r'\b(clean|pass(?:ed)?|no\s+issues?)\b[\s,.;:\-\u2013\u2014]*$', pre, _re.I):
            continue
        post = txt[m.end():m.end() + 40]
        if _re.match(r'\s*[:=\-\u2013\u2014]?\s*(nema|nije|bez|no\s+issues?|clean|pass(?:ed)?)\b', post, _re.I):
            continue
        return True
    return False


def gate_mode(harness, flag):
    """warn (default) | enforce | off"""
    h = harness
    os = h.os
    v = str(os.environ.get(flag, "warn") or "warn").strip().lower()
    if v in ("0", "false", "off", "no", "none", "disabled"):
        return "off"
    if v in ("enforce", "strict", "block", "1", "true", "on", "yes"):
        return "enforce"
    return "warn"


def gate_traj_json(harness, out):
    h = harness
    json = h.json
    try:
        return json.dumps(out.get("trajectory") or [], ensure_ascii=False)
    except Exception:
        return str(out.get("trajectory") or "")


def gate_cmd_text(harness, e):
    """Command text from the trajectory entry (shell/ssh/run/sandbox/...)."""
    h = harness
    json = h.json
    args = e.get("args") if isinstance(e, dict) else None
    if isinstance(args, dict):
        for k in ("command", "cmd", "script", "script_path"):
            v = args.get(k)
            if isinstance(v, str) and v.strip():
                return v
    try:
        return json.dumps(args or {}, ensure_ascii=False)
    except Exception:
        return str(args or "")


def gate_test_evidence(harness, out):
    """TEST_EVIDENCE_V2: evidence is only a SUCCESSFULLY executed test/compile.
    ok=False (e.g. pytest failed) is NOT evidence. Without "ok" only a static
    check is accepted (py_compile / node --check / bash -n) because its execution is deterministic."""
    h = harness
    _GATE_TEST_CHK_RE = h._GATE_TEST_CHK_RE
    _GATE_TEST_RE = h._GATE_TEST_RE
    _gate_cmd_text = h._gate_cmd_text
    for e in (out.get("trajectory") or []):
        if not isinstance(e, dict):
            continue
        blob = _gate_cmd_text(e)
        if not blob or not _GATE_TEST_RE.search(blob):
            continue
        ok = e.get("ok", None)
        if ok is None:
            if not _GATE_TEST_CHK_RE.search(blob):
                continue
        elif not ok:
            continue
        return True
    return False


def gate_touched_paths(harness, out):
    """Executable files (.py/.js/.sh) touched in this task (fs_write/fs_edit/file_put or shell/cmd)."""
    h = harness
    _GATE_CMD_TOOLS = h._GATE_CMD_TOOLS
    _GATE_EXT_RE = h._GATE_EXT_RE
    _GATE_INSPECT_TOOLS = h._GATE_INSPECT_TOOLS
    _GATE_PATH_RE = h._GATE_PATH_RE
    json = h.json
    paths = []
    for e in (out.get("trajectory") or []):
        if not isinstance(e, dict):
            continue
        tool = str(e.get("tool") or "")
        args = e.get("args") or {}
        blob = json.dumps(args, ensure_ascii=False) if isinstance(args, (dict, list)) else str(args)
        cand = []
        if tool in _GATE_INSPECT_TOOLS:
            p = ""
            if isinstance(args, dict):
                p = str(args.get("path") or args.get("dst_path") or args.get("dst") or "")
            if p and _GATE_EXT_RE.search(p):
                cand.append(p)
        if tool in _GATE_INSPECT_TOOLS or tool in _GATE_CMD_TOOLS:
            cand.extend(_GATE_PATH_RE.findall(blob))
        for c in cand:
            c = c.rstrip(".,;:)]}")
            if c.startswith(("/tmp/", "workspace/", "/opt/", "/home/", "/var/")) and c not in paths:
                paths.append(c)
    return paths[:6]


def gate_repo_for_path(harness, p):
    h = harness
    os = h.os
    try:
        d = os.path.dirname(os.path.abspath(p))
        for _ in range(10):
            if os.path.isdir(os.path.join(d, ".git")):
                return d
            nd = os.path.dirname(d)
            if nd == d:
                break
            d = nd
    except Exception:
        pass
    return None


def gate_git_diff(harness, paths):
    """Diff ONLY for touched files (max 14000 chars); untracked -> --no-index."""
    h = harness
    _gate_repo_for_path = h._gate_repo_for_path
    os = h.os
    subprocess = h.subprocess
    try:
        import shutil as _sh
        if not _sh.which("git"):
            return ""
        repos = {}
        for p in (paths or [])[:4]:
            r = _gate_repo_for_path(p)
            if r:
                repos.setdefault(r, []).append(os.path.abspath(p))
        chunks = []
        for r, ps in repos.items():
            rels = []
            for p in ps:
                try:
                    rels.append(os.path.relpath(p, r))
                except Exception:
                    pass
            try:
                d = subprocess.run(["git", "-C", r, "diff", "--no-color", "--"] + rels,
                                   capture_output=True, text=True, timeout=15).stdout or ""
            except Exception:
                d = ""
            if not d.strip():
                for rel in rels:
                    try:
                        d += subprocess.run(["git", "-C", r, "diff", "--no-color", "--no-index", "--", "/dev/null", rel],
                                            capture_output=True, text=True, timeout=10).stdout or ""
                    except Exception:
                        pass
            if d.strip():
                chunks.append(d)
        return ("\n".join(chunks))[:14000]
    except Exception:
        return ""


def gate_review_call(harness, prompt, timeout=60):
    """ONE review via sister: codex (if available), otherwise claude -p. Empty/fail -> \\"\\"."""
    h = harness
    _re = h._re
    log = h.log
    subprocess = h.subprocess
    try:
        import shutil as _sh
        wd = "/tmp"
        if _sh.which("codex"):
            try:
                r = subprocess.run(["codex", "exec", "--skip-git-repo-check", "-s", "read-only", "-C", wd, "-"],
                                   input=prompt, stdin=None, capture_output=True, text=True, timeout=timeout, cwd=wd)
                txt = _re.sub(r"\x1b\[[0-9;]*m", "", (r.stdout or "")).strip()
                if txt:
                    return txt[:6000]
            except subprocess.TimeoutExpired:
                log("REVIEW_GATE_V1 codex timeout %ss" % timeout, "warn")
            except Exception as _ce:
                log("REVIEW_GATE_V1 codex err: %s" % str(_ce)[:120], "warn")
        if _sh.which("claude"):
            try:
                r = subprocess.run(["claude", "-p", "--permission-mode", "plan", prompt],
                                   capture_output=True, text=True, timeout=timeout)
                txt = (r.stdout or "").strip()
                bad = (txt + " " + (r.stderr or "")).lower()
                if txt and "not logged in" not in bad and "please run /login" not in bad:
                    return txt[:6000]
            except subprocess.TimeoutExpired:
                log("REVIEW_GATE_V1 claude timeout %ss" % timeout, "warn")
            except Exception as _ce:
                log("REVIEW_GATE_V1 claude err: %s" % str(_ce)[:120], "warn")
    except Exception as _e:
        log("REVIEW_GATE_V1 reviewer err: %s" % str(_e)[:160], "warn")
    return ""


