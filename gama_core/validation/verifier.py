# -*- coding: utf-8 -*-
"""GAMA_VERIFIER_V1 — one verdict from evidence (no regex gates over text).

Input: user text, tool trajectory, final `out`, and flags
(`code_task`, `write_intent`). Output: {status: verified|unverified|failed, reason, gate}.

Rules (evidence only, not words):
  failed      — the last test/run AFTER the last change failed; or a code task with write
                intent and no changes at all; or all tools rejected by policy.
  unverified  — there are changes but no green test/run after them; or a tool was rejected
                and there is no other evidence.
  verified    — green test/run after the last change; or a non-code answer with no claims.
"""
import os
import re

_WRITE = ("fs_write", "fs_edit", "multi_file_edit", "apply_patch", "file_put", "write_file", "write", "edit",
          "mail_draft", "make_doc", "make_pdf")
_RUN = ("test_run", "run", "shell", "bash", "exec", "sandbox_shell")
_TEST_RE = re.compile(r"(?i)(pytest|unittest|go\s+test|go\s+build|go\s+run|npm\s+(?:run\s+)?test|"
                      r"node\s+--test\b|node\s+--check|node\s+\S+\.(?:js|mjs|cjs)|cargo\s+(?:test|build|run|check)|"
                      r"python3?\s+-m\s+(?:pytest|unittest)|python3?\s+-c\b|python3?\s+\S+\.py|"
                      r"rustc\s|gcc\s|javac\s|bash\s+-n|sh\s+-n)")
_EDIT_VERB_RE = re.compile(
    r"(?i)\b(?:napravi|kreiraj|upisi|upi[s\u0161]i|napi[s\u0161]i|izmijeni|izmeni|promijeni|dodaj|obri[s\u0161]i|preimenuj|"
    r"poprav\w*|isprav\w*|fix\w*|patch\w*|refaktor\w*|refactor\w*|debug\w*|"
    r"implement\w*|optimiz\w*|optimis\w*|optimize\w*|ubrzaj\w*|"
    r"create|write|edit|change|modify|replace|rename|append|delete|insert|"
    r"[\u00e4]ndere|[\u00e4]ndern|edite|editar|modifica|modifie|jemand|"
    r"\u0438\u0437\u043c\u0435\u043d\u0438|\u0441\u043e\u0437\u0434\u0430\u0439|\u0441\u043e\u0437\u0434\u0430\u0442\u044c|"
    r"\u4fee\u6539|\u521b\u5efa|\u65b0\u5efa|\u4f5c\u6210|"
    r"\u7de8\u96c6|\u4f5c\u6210|\uc218\uc815|\uc0dd\uc131|\ub9cc\ub4e4|"
    r"\u092c\u0928\u093e|\u0938\u0902\u092a\u093e\u0926\u093f\u0924|\u0627\u0646\u0634\u0626|"
    r"\u03b1\u03bb\u03bb\u03b1\u03b3|\u05e9\u05e0\u05d4)\b")
# SYNTAX_ONLY_V1 (2026-12-16, Codex sister): py_compile/node --check are syntax, not tests.
_SYNTAX_RE = re.compile(r"(?i)(python3?\s+-m\s+py_compile|node\s+--check|bash\s+-n|sh\s+-n)")
# FAIL_RE_V2 (2026-12-16): "0 errors" i "not found" u nebitnom ispisu nisu pad; ostaju
_FAIL_RE = re.compile(r"(?i)(\b[1-9]\d*\s+(?:failed|failing|error)|(?-i:\bFAILED\b)|"
                      r"Traceback \(most recent call last\)|AssertionError|SyntaxError|npm ERR!|"
                      r"\bE\s+assert\b)")


def _cmd(t):
    try:
        a = t.get("args") or {}
        c = str(a.get("cmd") or a.get("command") or "")
        if not c and isinstance(a, dict):
            import json as _j
            _d = _j.dumps(a, ensure_ascii=False)
            m = re.search(r'"(?:cmd|command)"\s*:\s*"((?:[^"\\]|\\.)*)"', _d)
            if m:
                c = m.group(1)
        return c
    except Exception:
        return ""


def _is_green(t):
    if not isinstance(t, dict) or t.get("ok") is False:
        return False
    rc = t.get("rc")
    if rc is not None:
        try:
            _rci = int(rc)
        except (TypeError, ValueError):
            return False
        # VERIFIER_RC5_NOT_GREEN_V1: pytest rc=5 means "no tests collected", not success
        if _rci != 0:
            return False
    _rr = t.get("result") if isinstance(t.get("result"), dict) else {}
    out = " ".join(str(x or "") for x in (t.get("out"), t.get("out_tail"), t.get("out_tail_n"),
                                          t.get("err"), _rr.get("out"), _rr.get("out_tail"), _rr.get("err")))
    if _FAIL_RE.search(out):
        return False
    if rc is None:
        # VERIFIER_RC_NONE_V1: no exit code and no explicit success marker is unverified, not green
        if not out.strip():
            return False
        if not re.search(r"(?i)(\b\d+\s+passed\b|\b0\s+(?:errors|failed|issues)\b|\bno issues\b|\b(?:success|ok|compiled)\b)", out):
            return False
    return True


# VERIFIER_SHELL_WRITE_V1 (2026-12-26): shell writes are evidence for ANY file type, not only code ext.
# SQL query files (.sql) are data outputs like .json/.csv/.txt/.md; they do not need a code test run.
_CODE_EXT_E = (".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java",
               ".c", ".h", ".cpp", ".cs", ".rb", ".php", ".sh")
_FILE_EXT_RE = (r"\.(?:py|js|mjs|cjs|ts|tsx|jsx|go|rs|java|c|h|cpp|cs|rb|php|sh|sql|"
                r"json|jsonl|txt|csv|tsv|md|markdown|xml|ya?ml|toml|ini|cfg|"
                r"html|htm|css|vue|svelte|pdf|docx|xlsx|pptx)\b")


def _is_code_path(p):
    p = str(p or "").strip().lower()
    return bool(p) and any(p.endswith(e) for e in _CODE_EXT_E)


def _shell_targets(t):
    """Paths a shell/run tool wrote to: redirection, tee, python open(...,'w'),
    Path.write_text, pandas to_csv/to_json, sed -i. (stderr/fd redirects like 2>/dev/null ignored.)"""
    try:
        c = _cmd(t)
        if not c:
            return []
        cand = []
        cand += re.findall(r"(?i)(?<![-0-9&])>>?\s*([^\s;|&)'\"]+)", c)
        cand += re.findall(r"(?i)\btee\s+(?:-a\s+)?([^\s;|&)'\"]+)", c)
        cand += re.findall(
            r"""(?i)(?:[frbu]{0,2})?open\(\s*['"]([^'"]+)['"]\s*,\s*['"][^'"]*[wax+][^'"]*['"]""", c)
        cand += re.findall(
            r"""(?i)(?:pathlib\s*\.\s*)?Path\(\s*['"]([^'"]+)['"]\s*\)\s*\.\s*(?:write_text|write_bytes|open)\s*\(""", c)
        cand += re.findall(
            r"""(?i)\.(?:to_csv|to_json|to_parquet|to_excel|to_html)\(\s*['"]([^'"]+)['"]""", c)
        m = re.search(r"(?i)\bsed\s+(?:-[A-Za-z]*i[A-Za-z]*)\s+"
                      r"(?:-[A-Za-z]+\s+|'[^']*'\s+|\"[^\"]*\"\s+)*([^\s;|&]+)", c)
        if m:
            cand.append(m.group(1))
        out = []
        for x in cand:
            x = str(x or "").strip().strip("'\"")
            if not x or x in ("/dev/null", "/dev/stderr", "/dev/stdout"):
                continue
            if x.startswith(("&", "-", "$")):
                continue
            if not re.search(_FILE_EXT_RE, x, re.I):
                continue
            if x not in out:
                out.append(x)
        return out
    except Exception:
        return []


def verify(text, traj, out=None, code_task=False, write_intent=False):
    tr = [t for t in (traj or []) if isinstance(t, dict)]

    def _editish(t):
        if not t.get("ok"):
            return False
        nm = str(t.get("tool") or "")
        if nm in _WRITE:
            return True
        # evidence bundle's shell_changed / trajectory marker
        if str(t.get("status") or "") == "shell_changed":
            return True
        # shell heredoc/sed -i/tee is a real change for ANY file type (Claude/OpenCode treat it the same)
        if nm in _RUN:
            if t.get("wrote") is True or t.get("_wrote") is True:
                return True
            if _shell_targets(t):
                return True
            c = _cmd(t)
            return bool(re.search(r"(?i)(\bsed\s+-i|\bperl\s+-pi|\bcat\s*>\s*\S+|\btee\s+\S+)", c))
        return False

    w_idx = [i for i, t in enumerate(tr) if _editish(t)]
    denied = sum(1 for t in tr if t.get("gated") or t.get("blocked")
                 or str(t.get("err") or "").startswith(("BH-DECISION", "INTENT_READ_ONLY",
                                                         "CHAT_NO_SHELL_WRITE", "NO_WRITE:")))
    # evidence bundle (gama_evidence.py) knows about shell_changed edits even when the traj entry is bare
    _bundle_shell_paths = []
    try:
        _evb = (out or {}).get("evidence_bundle") if isinstance(out, dict) else None
        if isinstance(_evb, dict):
            for _e in (_evb.get("edits") or []):
                if isinstance(_e, dict) and str(_e.get("status") or "") == "shell_changed":
                    _p = str(_e.get("path") or "").strip()
                    if _p:
                        _bundle_shell_paths.append(_p)
    except Exception:
        _bundle_shell_paths = []
    _edit_paths = []
    for i in w_idx:
        a = tr[i].get("args") or {}
        p = str(a.get("path") or a.get("file") or a.get("filename") or "").strip()
        if p:
            _edit_paths.append(p)
        elif str(tr[i].get("tool") or "") in _RUN:
            _edit_paths.extend(_shell_targets(tr[i]))
    _edit_paths.extend(_bundle_shell_paths)
    # VERIFIER_NONCODE_WRITE_V1: a written data/result/doc file (.json/.csv/.txt/.sql/.md) needs no code test,
    # whether written by fs_write or by a shell/python heredoc. A later failed test still fails the verdict.
    if (w_idx or _bundle_shell_paths) and _edit_paths and not any(_is_code_path(x) for x in _edit_paths):
        _last_w0 = max(w_idx) if w_idx else -1
        if _last_w0 >= 0:
            _post0 = [t for t in tr[_last_w0 + 1:] if str(t.get("tool") or "") in _RUN
                      and _TEST_RE.search(_cmd(t))]
            if _post0 and not _is_green(_post0[-1]):
                return {"status": "failed", "reason": "test/run after last edit failed", "gate": "test_failed"}
        return {"status": "verified", "reason": "file written (no code, no tests apply)", "gate": ""}
    if w_idx:
        # VERIFIER_LAST_CODE_EDIT_V1 (CMP6): final-answer/report .md write after a green test must not
        # invalidate evidence for the code edit.
        _code_widx = []
        for _i in w_idx:
            _a = tr[_i].get("args") or {}
            _p = str(_a.get("path") or _a.get("file") or _a.get("filename") or "")
            if str(tr[_i].get("tool") or "") in _RUN and not _p:
                _paths_i = _shell_targets(tr[_i])
                _p = _paths_i[0] if _paths_i else ""
            if _p and _is_code_path(_p):
                _code_widx.append(_i)
        last = _code_widx[-1] if _code_widx else w_idx[-1]

        def _is_server_run(t):
            c = _cmd(t)
            if re.search(r"(?i)(pytest|unittest)", c):
                return False
            return bool(re.search(r"(?i)\bpython3?\s+\S*(?:server|app|serve|main)\S*\.py\b", c)
                        or re.search(r"(?i)--port\b", c))

        runs = [t for t in tr[last + 1:] if str(t.get("tool") or "") in _RUN
                and _TEST_RE.search(_cmd(t)) and not _is_server_run(t)]
        _edb = set()
        for t in tr:
            if _editish(t):
                a = t.get("args") or {}
                p = str(a.get("path") or a.get("file") or "")
                if p:
                    _edb.add(os.path.basename(p))
        if runs and _edb:
            import re as _r2
            _rel = []
            _ed_all = list(_edit_paths or [])
            _ed_bn = {os.path.basename(x) for x in _ed_all if x}
            def _stem(x):
                b = os.path.basename(str(x))
                if b.endswith(".py"):
                    b = b[:-3]
                for pre in ("test_",):
                    if b.startswith(pre):
                        b = b[len(pre):]
                if b.endswith("_test"):
                    b = b[:-5]
                return b
            _edstems = {_stem(x) for x in _edb} | {_stem(x) for x in _ed_bn}
            for r in runs:
                _tf = _r2.findall(r"([\w./-]*test_[\w.-]+\.py|[\w./-]+_test\.py)", _cmd(r))
                if not _tf:
                    _rel.append(r)
                    continue
                _okrel = False
                for t in _tf:
                    if os.path.basename(t) in _edb or _stem(t) in _edstems:
                        _okrel = True
                        break
                    # VERIFIER_TEST_CONTENT_V1: test file references edited file (P03 loads script by path)
                    _cands = []
                    if os.path.isabs(t):
                        _cands.append(t)
                    else:
                        _ac = (r.get("args") or {})
                        _cw = str(_ac.get("cwd") or _ac.get("workdir") or "")
                        if _cw:
                            _cands.append(os.path.join(_cw, t))
                        for _ep in _ed_all:
                            if _ep and os.path.isabs(_ep):
                                _d = os.path.dirname(_ep)
                                for _ in range(6):
                                    _cands.append(os.path.join(_d, t))
                                    _nd = os.path.dirname(_d)
                                    if _nd == _d:
                                        break
                                    _d = _nd
                    for _cp in _cands:
                        try:
                            if os.path.isfile(_cp):
                                _ctx = open(_cp, encoding="utf-8", errors="replace").read(200000)
                                if any(bn and bn in _ctx for bn in _ed_bn) or any(st and len(st) >= 4 and st in _ctx for st in _edstems):
                                    _okrel = True
                                    break
                        except Exception:
                            pass
                    if _okrel:
                        break
                    # tests/ directory test suite in same project is related enough for project-level tests
                    if t.replace("\\", "/").startswith("tests/") or "/tests/" in ("/" + t.replace("\\", "/")):
                        _okrel = True
                        break
                if _okrel:
                    _rel.append(r)
            if not _rel:
                return {"status": "unverified", "reason": "test not related to edited files",
                        "gate": "unrelated_test"}
            runs = _rel
        if runs:
            if _is_green(runs[-1]):
                return {"status": "verified", "reason": "green test/run after last edit",
                        "gate": ""}
            return {"status": "failed", "reason": "test/run after last edit failed",
                    "gate": "test_failed"}
        _syn = [t for t in tr[last + 1:] if str(t.get("tool") or "") in _RUN
                and _SYNTAX_RE.search(_cmd(t))]
        if _syn and _is_green(_syn[-1]):
            return {"status": "verified", "reason": "syntax check passed (no tests ran)",
                    "gate": "", "syntax_only": True}
        return {"status": "unverified", "reason": "edits without green test/run", "gate": "no_proof"}
    if _bundle_shell_paths:
        return {"status": "unverified", "reason": "edits without green test/run", "gate": "no_proof"}
    if code_task and write_intent:
        if denied and not any(t.get("ok") for t in tr):
            return {"status": "failed", "reason": "all tools denied by policy", "gate": "denied_tool"}
        if not _EDIT_VERB_RE.search(str(text or "")):
            runs = [t for t in tr if str(t.get("tool") or "") in _RUN and _is_green(t)]
            if runs:
                return {"status": "verified", "reason": "run evidence (no edit requested)", "gate": ""}
        return {"status": "failed", "reason": "code task without any edit", "gate": "no_edit"}
    if denied and not any(t.get("ok") for t in tr):
        return {"status": "failed", "reason": "all tools denied by policy", "gate": "denied_tool"}
    if not code_task and any(str(t.get("tool") or "") == "sql" and t.get("ok") for t in tr):
        if any(str(t.get("tool") or "") == "sql" and t.get("ok") is False for t in tr[-2:]):
            return {"status": "unverified", "reason": "last sql attempt failed", "gate": "sql_failed"}
        return {"status": "verified", "reason": "sql evidence", "gate": ""}
    # VERIFIER_READONLY_CODE_V1: code_task=True with write_intent=False is an explanation/read-only
    # request (no explicit file output) — no edit is required, never fail it with no_edit.
    if code_task and not write_intent:
        return {"status": "verified", "reason": "no code evidence required", "gate": ""}
    return {"status": "verified" if (out or {}).get("verified") else "unverified",
            "reason": "no code evidence required", "gate": ""}
