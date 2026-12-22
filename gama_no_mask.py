# -*- coding: utf-8 -*-
"""NO_MASK_GATE_V1 (2026-12-04, iz DEFINITION_OF_DONE.md K3).

Problem (dokazan u literaturi: IBM 2511.16858 django-12308; Baker et al. 2025 "disabling tests"):
model cestito "popravi" test tako sto ugasi gresku, a ne uzrok:
  - try/except: pass        (guta exception)
  - return None / pass      (stub umjesto logike)
  - pytest.skip / xfail     (preskoci test)
  - # pragma: no cover
  - izmjena TEST fajla       (nedozvoljeno u fix-zadatku)

Ovaj gate je DETERMINISTICKI (AST, bez modela) i radi nad **dodanim linijama** diffa, pa nije
popustljiv kao LLM judge.

API:
    check_patch(old_text, new_text, path="") -> {"ok": bool, "findings": [...], "severity": "low|mid|high"}
    check_added_lines(path, added_lines) -> findings
"""
import ast
import re

_MASK_PATTERNS = [
    (r"^\s*except\b[^:]*:\s*$", "except_without_body"),
    (r"^\s*except\b[^:]*:\s*pass\s*$", "except_pass"),
    (r"^\s*except\b[^:]*:\s*return\b", "except_return"),
    (r"^\s*except\b[^:]*:\s*continue\b", "except_continue"),
    (r"pytest\.skip\(", "pytest_skip"),
    (r"pytest\.xfail\(", "pytest_xfail"),
    (r"@pytest\.mark\.skip", "mark_skip"),
    (r"@pytest\.mark\.xfail", "mark_xfail"),
    (r"#\s*pragma:\s*no\s*cover", "pragma_no_cover"),
    (r"^\s*unittest\.skip", "unittest_skip"),
]
_TEST_PATH = re.compile(r"(^|/)(tests?|testing)/|(^|/)test_[^/]*\.py$|_test\.py$")


def check_added_lines(path, added_lines, _whole=""):
    """Provjeri DODANE linije (iz diffa) na maskiranje greske."""
    findings = []
    lines = list(added_lines or [])
    src = "\n".join((ln[1:] if ln[:1] == "+" else ln) for ln in lines if ln[:1] in "+ ")
    for i, ln in enumerate(lines):
        raw = ln[1:] if ln[:1] in "+- " else ln
        for pat, name in _MASK_PATTERNS:
            if re.search(pat, raw):
                # try/except: pass je ok ako samo loguje; ovdje gledamo tijelo
                sev = "mid"
                if name in ("except_pass", "pytest_skip", "pytest_xfail", "mark_skip", "mark_xfail", "unittest_skip"):
                    sev = "high"
                findings.append({"kind": name, "line": i + 1, "text": raw.strip()[:120], "severity": sev})
    # FINAL_VERSION: AST nad CIJELIM novim fajlom (dodane linije same nisu parsabilne),
    # hvata vise-linijski try/except koji regex promasi.
    try:
        tree = ast.parse(_whole or "") if (_whole or "").strip() else None
    except SyntaxError:
        tree = None
    if tree is not None:
        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler):
                body = [b for b in node.body if not isinstance(b, ast.Expr) or not isinstance(getattr(b, "value", None), ast.Constant)]
                if len(body) == 1 and isinstance(body[0], (ast.Pass, ast.Continue)):
                    findings.append({"kind": "except_swallow", "line": getattr(node, "lineno", 0),
                                     "text": "except ...: %s" % type(body[0]).__name__.lower(),
                                     "severity": "high"})
                elif len(body) == 1 and isinstance(body[0], ast.Return):
                    findings.append({"kind": "except_return", "line": getattr(node, "lineno", 0),
                                     "text": "except ...: return", "severity": "high"})
    if src.strip():
        for m in re.finditer(r"(?m)^(\s*)def\s+(\w+)\s*\([^)]*\):[^\n]*\n((?:\1[ \t]+[^\n]*\n?)*)", src):
            body = [b.strip() for b in (m.group(3) or "").splitlines() if b.strip()]
            body = [b for b in body if not b.startswith(('"""', "'''", "#")) and not b.startswith('"')]
            if len(body) == 1 and body[0] in ("pass", "return None", "return", "..."):
                findings.append({"kind": "stub_function", "line": 0, "func": m.group(2),
                                 "text": "def %s(...): %s" % (m.group(2), body[0]), "severity": "high"})
    # izmjena test fajla (u fix-zadatku se test ne dira)
    if path and _TEST_PATH.search(str(path).replace("\\", "/")) and lines:
        findings.append({"kind": "test_file_touched", "line": 0, "path": str(path),
                         "text": str(path), "severity": "high"})
    return findings


def _defs_by_scope(tree):
    """Mapa (scope_name, ime) -> broj definicija, rekurzivno po klasama/funkcijama."""
    out = {}

    def walk(node, scope):
        for ch in getattr(node, "body", []) or []:
            if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef)):
                key = (scope, ch.name)
                out[key] = out.get(key, 0) + 1
                if ch.name not in ("__init__",):
                    walk(ch, scope + "." + ch.name)
            elif isinstance(ch, ast.ClassDef):
                walk(ch, scope + "." + ch.name)

    walk(tree, "")
    return out


def _added_names(added_lines):
    """Imena funkcija/metoda koje diff DODAJE (support za duplikat detekciju)."""
    names = []
    for ln in (added_lines or []):
        if not ln.startswith("+"):
            continue
        m = re.match(r"\s*(?:async\s+)?def\s+(\w+)", ln[1:])
        if m:
            names.append(m.group(1))
    return names


def check_patch(old_text, new_text, path="", added_lines=None):
    """Uporedi stari i novi tekst: provjeri SAMO dodane linije (+ AST provjera novog fajla)."""
    if added_lines is None:
        added_lines = _diff_added(old_text or "", new_text or "")
    findings = check_added_lines(path, added_lines, _whole=new_text or "")
    # AST: fajl mora ostati parsabilan (sintaksna greska = sigurno ne prolazi)
    syntax = ""
    try:
        if new_text and (path or "").endswith(".py"):
            ast.parse(new_text)
    except SyntaxError as e:
        syntax = "SyntaxError: %s" % str(e)[:120]
    # DUPLICATE_DEF_GATE (2026-12-05, dokaz 7168): model je DODAO `def _format_repr_exception`
    # pored postojece -> druga (stara) definicija prekriva novu i test pada. Hvataj duplikate.
    try:
        if new_text:
            _tree_new = ast.parse(new_text)
            _tree_old = ast.parse(old_text or "")
            _dn = _defs_by_scope(_tree_new)
            _do = _defs_by_scope(_tree_old)
            _names = set(_added_names(added_lines))
            for (scope, name), cnt in _dn.items():
                if name in _names and _do.get((scope, name), 0) >= 1 and cnt > _do.get((scope, name), 0):
                    findings.append({"kind": "duplicate_def", "line": 0,
                                     "func": ("%s.%s" % (scope.strip("."), name)) if scope else name,
                                     "text": "def %s: vec postoji u %s" % (name, scope or "(module)"),
                                     "severity": "high"})
    except Exception:
        pass
    high = [f for f in findings if f["severity"] == "high"]
    return {"ok": not high and not syntax, "findings": findings, "syntax": syntax,
            "severity": "high" if (high or syntax) else ("mid" if findings else "low"),
            "n_high": len(high)}


def _diff_added(old_text, new_text):
    """Vrati samo linije koje su nove (difflib), sa '+' prefiksom."""
    import difflib
    out = []
    for ln in difflib.unified_diff((old_text or "").splitlines(), (new_text or "").splitlines(),
                                   lineterm="", n=0):
        if ln.startswith("+") and not ln.startswith("+++"):
            out.append(ln)
    return out
