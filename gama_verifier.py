# -*- coding: utf-8 -*-
"""GAMA_VERIFIER_V1 — jedan verdikt iz dokaza (bez regex kapija nad tekstom).

Ulaz: korisnički tekst, trajektorija alata, finalni `out`, i flagovi
(`code_task`, `write_intent`). Izlaz: {status: verified|unverified|failed, reason, gate}.

Pravila (samo dokaz, ne riječi):
  failed      — zadnji test/run POSLIJE zadnje izmjene je pao; ili kod zadatak sa write
                intentom bez ijedne izmjene; ili svi alati odbijeni policy-em.
  unverified  — ima izmjena ali nema zelenog testa/run-a poslije njih; ili alat odbijen
                a nema drugog dokaza.
  verified    — zelen test/run poslije zadnje izmjene; ili nekodni odgovor bez tvrdnji.
"""
import os
import re

_WRITE = ("fs_write", "fs_edit", "multi_file_edit", "apply_patch", "file_put", "write_file", "write", "edit",
          "mail_draft", "make_doc", "make_pdf")
_RUN = ("test_run", "run", "shell", "bash", "exec", "sandbox_shell")
_TEST_RE = re.compile(r"(?i)(pytest|unittest|go\s+test|go\s+build|go\s+run|npm\s+(?:run\s+)?test|"
                      r"node\s+--check|node\s+\S+\.(?:js|mjs|cjs)|cargo\s+(?:test|build|run|check)|"
                      r"python3?\s+-m\s+(?:pytest|unittest)|python3?\s+-c\b|python3?\s+\S+\.py|"
                      r"rustc\s|gcc\s|javac\s|bash\s+-n|sh\s+-n)")
_EDIT_VERB_RE = re.compile(
    r"(?i)\b(?:napravi|kreiraj|upisi|upi[s\u0161]i|izmijeni|izmeni|promijeni|dodaj|obri[s\u0161]i|preimenuj|"
    r"poprav\w*|isprav\w*|fix\w*|patch\w*|refaktor\w*|refactor\w*|debug\w*|"
    r"create|write|edit|change|modify|replace|rename|append|delete|insert|"
    r"[\u00e4]ndere|[\u00e4]ndern|edite|editar|modifica|modifie|jemand|"
    r"\u0438\u0437\u043c\u0435\u043d\u0438|\u0441\u043e\u0437\u0434\u0430\u0439|\u0441\u043e\u0437\u0434\u0430\u0442\u044c|"
    r"\u4fee\u6539|\u521b\u5efa|\u65b0\u5efa|\u4f5c\u6210|"
    r"\u7de8\u96c6|\u4f5c\u6210|\uc218\uc815|\uc0dd\uc131|\ub9cc\ub4e4|"
    r"\u092c\u0928\u093e|\u0938\u0902\u092a\u093e\u0926\u093f\u0924|\u0627\u0646\u0634\u0626|"
    r"\u03b1\u03bb\u03bb\u03b1\u03b3|\u05e9\u05e0\u05d4)\b")
# SYNTAX_ONLY_V1 (2026-12-16, sestra Codex): py_compile/node --check su sintaksa, ne test.
_SYNTAX_RE = re.compile(r"(?i)(python3?\s+-m\s+py_compile|node\s+--check|bash\s+-n|sh\s+-n)")
# FAIL_RE_V2 (2026-12-16): "0 errors" i "not found" u nebitnom ispisu nisu pad; ostaju
# samo pravi signali pada (N failed, FAILED, Traceback, AssertionError, SyntaxError, npm ERR!).
_FAIL_RE = re.compile(r"(?i)(\b[1-9]\d*\s+(?:failed|failing|error)|\bFAILED\b|"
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
    # PYTEST_NO_TESTS_V1 (2026-12-16): pytest rc=5 = "no tests collected", nije pad;
    # inace agent za .txt fajl prijavi "test failed" iako je fajl tacan.
    if rc is not None and int(rc) == 5 and "pytest" in str(_cmd(t)).lower():
        return True
    if rc is not None and int(rc) != 0:
        return False
    _rr = t.get("result") if isinstance(t.get("result"), dict) else {}
    out = " ".join(str(x or "") for x in (t.get("out"), t.get("out_tail"), t.get("out_tail_n"),
                                          t.get("err"), _rr.get("out"), _rr.get("out_tail"), _rr.get("err")))
    if _FAIL_RE.search(out):
        return False
    return True


def verify(text, traj, out=None, code_task=False, write_intent=False):
    tr = [t for t in (traj or []) if isinstance(t, dict)]
    def _editish(t):
        if not t.get("ok"):
            return False
        nm = str(t.get("tool") or "")
        if nm in _WRITE:
            return True
        # shell heredoc/sed -i/tee je stvarna izmjena (Claude/OpenCode isto tretiraju)
        if nm in _RUN:
            c = _cmd(t)
            # VERIFIER_SHELL_TARGETS_V1: diff/log redirect nije izmjena koda; /dev/null/2>&1 ignorisi.
            _tg = re.findall(r"(?i)(?:>>?|\btee\s+(?:-a\s+)?)\s*([^\s;|&)'\"]+)", c)
            # VERIFIER_REDIR_CODE_ONLY_V1 (21.12.2026): "> server.pid / > x.log / > out" nije
            # izmjena koda; prije je pomjerilo "last edit" poslije pytest-a -> lazni unverified.
            _real = [x for x in _tg if x and x not in ("/dev/null",) and not x.startswith("&")
                     and re.search(r"(?i)\.(?:py|js|mjs|cjs|ts|tsx|jsx|go|rs|java|c|h|cpp|cs|rb|php|sh|sql)$", x)]
            if _real:
                return True
            return bool(re.search(r"(?i)(sed\s+-i|perl\s+-pi|cat\s*>\s*\S+\.(?:py|js|ts|go|rs|java|c|cpp|h|sh|sql))", c))
        return False
    w_idx = [i for i, t in enumerate(tr) if _editish(t)]
    denied = sum(1 for t in tr if t.get("gated") or t.get("blocked")
                 or str(t.get("err") or "").startswith(("BH-DECISION", "INTENT_READ_ONLY",
                                                         "CHAT_NO_SHELL_WRITE", "NO_WRITE:")))
    # NONCODE_WRITE_VERIFIED_V1 (prije test-grane): upis .txt/.json/.md/.csv je dokaz sam po sebi.
    _CODE_EXT_E = (".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java",
                   ".c", ".h", ".cpp", ".cs", ".rb", ".php", ".sh", ".sql")
    _ep_e = [str((tr[i].get("args") or {}).get("path") or (tr[i].get("args") or {}).get("file") or "")
             for i in w_idx]
    _ep_e = [x for x in _ep_e if x.strip()]  # VERIFIER_EMPTY_PATH_FIX: shell args nemaju path
    if _ep_e and not any(x.lower().endswith(_CODE_EXT_E) for x in _ep_e):
        return {"status": "verified", "reason": "file written (no code, no tests apply)", "gate": ""}
    if w_idx:
        last = w_idx[-1]
        def _is_server_run(t):
            c = _cmd(t)
            if re.search(r"(?i)(pytest|unittest)", c):
                return False
            return bool(re.search(r"(?i)\bpython3?\s+\S*(?:server|app|serve|main)\S*\.py\b", c)
                        or re.search(r"(?i)--port\b", c))
        runs = [t for t in tr[last + 1:] if str(t.get("tool") or "") in _RUN
                and _TEST_RE.search(_cmd(t)) and not _is_server_run(t)]
        # TEST_RELEVANCE_V1 (2026-12-16, sestra Claude H4): samo test koji pominje izmijenjeni
        # fajl je dokaz; pytest cijelog direktorija sa TUDJIM padom ne smije dati "failed".
        _edb = set()
        for t in tr:
            if _editish(t):
                a = t.get("args") or {}
                p = str(a.get("path") or a.get("file") or "")
                if p:
                    _edb.add(os.path.basename(p))
        if runs and _edb:
            # Eksplicitno imenovani test fajl koji nije izmijenjen = nepovezan (pytest test_x.py).
            # `pytest -q` bez imena = cijeli suite -> relevantan.
            import re as _r2
            _rel = []
            for r in runs:
                _tf = _r2.findall(r"([\w./-]*test_[\w.-]+\.py|[\w./-]+_test\.py)", _cmd(r))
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
                _edstems = {_stem(x) for x in _edb}
                if not _tf or any(os.path.basename(t) in _edb or _stem(t) in _edstems for t in _tf):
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
    if code_task and write_intent:
        # NONCODE_WRITE_VERIFIED_V1 (2026-12-16): ako su sve izmjene .txt/.json/.md/.csv,
        # test ne postoji; upis je dokaz (prije: "code task without any edit" za hash.txt).
        _CODE_EXT = (".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java",
                     ".c", ".h", ".cpp", ".cs", ".rb", ".php", ".sh", ".sql")
        _ep = [str((t.get("args") or {}).get("path") or (t.get("args") or {}).get("file") or "")
               for t in tr if _editish(t)]
        if _ep and not any(x.lower().endswith(_CODE_EXT) for x in _ep):
            return {"status": "verified", "reason": "file written (no code, no tests apply)", "gate": ""}
        if denied and not any(t.get("ok") for t in tr):
            return {"status": "failed", "reason": "all tools denied by policy", "gate": "denied_tool"}
        # RUN_ONLY_EVIDENCE_V1 (2026-12-16): "pokreni/ejecuta/ausführen/выполни" ne trazi izmjenu;
        # uspjesan run/test_run sa izlazom je dokaz (prije: "code task without any edit").
        if not _EDIT_VERB_RE.search(str(text or "")):
            runs = [t for t in tr if str(t.get("tool") or "") in _RUN and t.get("ok")
                    and t.get("rc") in (None, 0)]
            if runs:
                return {"status": "verified", "reason": "run evidence (no edit requested)", "gate": ""}
        return {"status": "failed", "reason": "code task without any edit", "gate": "no_edit"}
    if denied and not any(t.get("ok") for t in tr):
        return {"status": "failed", "reason": "all tools denied by policy", "gate": "denied_tool"}
    # SQL_EVIDENCE_V1: uspjesan `sql` upit je dokaz za podatkovni odgovor (brojevi iz baze).
    if not code_task and any(str(t.get("tool") or "") == "sql" and t.get("ok") for t in tr):
        if any(str(t.get("tool") or "") == "sql" and t.get("ok") is False for t in tr[-2:]):
            return {"status": "unverified", "reason": "last sql attempt failed", "gate": "sql_failed"}
        return {"status": "verified", "reason": "sql evidence", "gate": ""}
    # nekodni odgovor: poštuj postojeći out.verified (chat/recall), ne izmišljaj dokaz
    return {"status": "verified" if (out or {}).get("verified") else "unverified",
            "reason": "no code evidence required", "gate": ""}
