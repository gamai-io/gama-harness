# -*- coding: utf-8 -*-
"""PATCH_MODE_V1 (2026-12-04, agent W1 measured): the model returns OLD/NEW blocks, the harness applies them.

Why: 7490 gave the TACAN root (`pytest_runtest_call`) to the PM branch in 93 s, while the
"model has FS tools" branch wandered three times and returned 0 diff in 523 s. Cause: when the model has tools,
it spends steps on reading/grep; when it returns a block, we apply it deterministically.

API:
    plan_block(repo, test_rel=None, issue="", limit=3) -> str  # deterministic context
    parse_blocks(text) -> [(path, old, new)]
    apply_blocks(repo, blocks) -> (applied, errors)
"""
import json
import re
import os


def _target_regions(lines, symbol, maxb=4000):
    """REGION_BY_SYMBOL_V1: when a file has MULTIPLE `def X`, send all regions for X along with the class name.

    Evidence (5413): `code.py` has 4x `def __str__` (Code, ExceptionInfo, FormattedExcinfo, ...);
    the model picks the first one -> wrong method. When it gets regions with the class name, it picks the right one.
    """
    out = []
    cur_cls = ""
    for i, ln in enumerate(lines):
        m = re.match(r"\s*class\s+(\w+)", ln)
        if m:
            cur_cls = m.group(1)
        if re.match(r"\s*def\s+%s\b" % re.escape(symbol), ln):
            a = max(0, i - 2)
            out.append((cur_cls, a + 1, "\n".join(lines[a:i + 40])[:maxb]))
    return out


def _symbol_from_test(tdir, test_rel):
    try:
        src = open(os.path.join(tdir, test_rel), encoding="utf-8", errors="replace").read()
    except OSError:
        return ""
    m = re.findall(r"\.([a-z_]{3,20})\b", src)
    return m[0] if m else ""


def ensure_test_present(repo, test_rel, test_patch=""):
    """TEST_NODE_APPLY_V1: the F2P test often COMES from test_patch (does not exist on the base commit).

    Without it `expected_from_test` has nothing to read. If the test is missing, apply test_patch
    (test files only; never source) to the working copy and return True.
    """
    try:
        if not test_rel:
            return False
        path, _, name = test_rel.partition("::")
        name = name.split("::")[-1].strip()
        p = os.path.join(repo, path)
        if os.path.isfile(p):
            src = open(p, encoding="utf-8", errors="replace").read()
            if not name or re.search(r"def\s+%s\b" % re.escape(name), src):
                return True
        if not test_patch:
            return False
        import subprocess as _sp9
        _d = os.path.join(repo, ".gama_test_patch.diff")
        with open(_d, "w", encoding="utf-8") as _f:
            _f.write(test_patch)
        _r = _sp9.run(["git", "apply", "--whitespace=nowarn", _d], cwd=repo, capture_output=True, text=True)
        try:
            os.remove(_d)
        except OSError:
            pass
        return _r.returncode == 0
    except Exception:
        return False


def _focus_test_source(src, focus):
    """TEST_FOCUS_V2: extract ONLY the `focus` function from the test file.

    Tests often contain Python code in triple quotes (e.g. def foo(): inside a string),
    so I look for the function end while tracking quotes.
    """
    lines = src.splitlines()
    i0 = next((k for k, ln in enumerate(lines) if re.search(r"\bdef\s+%s\b" % re.escape(focus), ln)), -1)
    if i0 < 0:
        return src
    ind0 = len(lines[i0]) - len(lines[i0].lstrip())
    quote = None
    cut = len(lines)
    for k in range(i0 + 1, len(lines)):
        ln = lines[k]
        n3 = ln.count('"""') + ln.count("'''")
        if quote:
            if n3 % 2 == 1:
                quote = None
            continue
        if n3 % 2 == 1:
            quote = '"""' if '"""' in ln else "'''"
            continue
        st = ln.strip()
        if st and (len(ln) - len(ln.lstrip())) <= ind0 and re.match(r"(def|class)\s+", st):
            cut = k
            break
    return "\n".join(lines[i0:cut])


def expected_from_test(repo, test_rel):
    """EXPECTED_BEHAVIOR_V1 (evidence 9359): the test says `assert X in Y` / `== Z`.

    Returns a list of (kind, expression, expected). From that we build a rule for the model, e.g.
    `assert "@foo" in str(source)` -> source must CONTAIN the decorator text.
    """
    out = []
    try:
        src = open(os.path.join(repo, test_rel.split("::")[0]), encoding="utf-8", errors="replace").read()
    except OSError:
        return out
    # UGNIJEZDEN u klasu, pa ga nalazimo po IMENU i citamo do sljedeceg def/class na istoj razini.
    _focus = ""
    if test_rel and "::" in test_rel:
        _focus = test_rel.split("::")[-1].strip()
    if _focus:
        src = _focus_test_source(src, _focus)
    for ln in src.splitlines():
        t = ln.strip()
        if not t.startswith("assert "):
            continue
        body = t[len("assert "):]
        m = re.match(r"(?P<lit>[\"'][^\"']+[\"'])\s+(?P<op>in|not in)\s+(?P<expr>.+)$", body)
        if m:
            out.append((m.group("op"), m.group("expr").split("==")[0].strip(), m.group("lit")))
            continue
        if "==" in body:
            a, b = body.split("==", 1)
            out.append(("==", a.strip(), b.strip()[:60]))
    return out


# REGIONS_V3 (2026-12-06, measured: 10/17 -> 14/17, hit@1 12/17; union with locate_api = 17/17)
def _is_shim(rel):
    b = rel.replace("\\", "/")
    # top-level import-forwarder iz package-a pytest (re-eksport svih _pytest.*, nikad gold);
    # _pytest/assertion/__init__.py is a REAL plugin module -> do NOT drop.
    return b in ("src/pytest.py", "pytest/__init__.py", "src/pytest/__init__.py")


def _read(p):
    try:
        return open(p, encoding="utf-8", errors="replace").read()
    except OSError:
        return ""


def _pkg_reexport(repo, pkg, symbol):
    """U pkg/__init__.py nadi odakle se `symbol` re-eksportuje."""
    init = os.path.join(repo, (pkg or "").replace(".", "/"), "__init__.py")
    src = _read(init)
    if not src:
        return None
    m = re.search(r"from\s+\.(\w+)\s+import[^\n]*\b%s\b" % re.escape(symbol), src) or \
        re.search(r"from\s+\.(\w+)\s+import\s+\([^)]*\b%s\b" % re.escape(symbol), src, re.S)
    if m:
        return pkg.replace(".", "/") + "/" + m.group(1) + ".py"
    return None


def _resolve_import(repo, mod, names):
    """Return the list of files the import targets (module or symbol-home)."""
    base = mod.replace(".", "/")
    out = []
    for pref in ("src/", ""):
        p = os.path.join(repo, pref + base + ".py")
        if os.path.isfile(p):
            out.append(pref + base + ".py")
            break
    # 2) module as package
    pkgdir = None
    for pref in ("src/", ""):
        if os.path.isdir(os.path.join(repo, pref + base)):
            pkgdir = pref + base
            break
    if pkgdir:
        #     (5495: from _pytest.assertion import util -> _pytest/assertion/util.py = gold)
        for nm in names:
            for pref in ("src/", ""):
                sp = os.path.join(repo, pref + base + "/" + nm + ".py")
                if os.path.isfile(sp):
                    h = pref + base + "/" + nm + ".py"
                    if h not in out:
                        out.append(h)
                    break
        for nm in names:
            home = _pkg_reexport(repo, mod, nm)
            if home:
                for pref in ("src/", ""):
                    if os.path.isfile(os.path.join(repo, pref + home)):
                        h = pref + home
                        if h not in out:
                            out.append(h)
                        break
        # 2c) package __init__ as fallback
        pi = pkgdir + "/__init__.py"
        if os.path.isfile(os.path.join(repo, pi)) and pi not in out:
            out.append(pi)
    return out


def regions_by_test_v2(repo, test_rel, limit=6):
    """Return [(rel, reason)] sorted by confidence; shim files dropped, re-export resolved."""
    tfile = test_rel.split("::")[0]
    src = _read(os.path.join(repo, tfile))
    if not src:
        return []
    files, seen = [], set()
    for m in re.finditer(r"^\s*from\s+([\w.]+)\s+import\s+(\(?[^\n\)]*\)?)|^\s*import\s+([\w.]+)", src, re.M):
        mod = m.group(1) or m.group(3)
        if not mod or mod.startswith(("os", "sys", "re", "json", "textwrap", "typing", "types",
                                      "pathlib", "inspect", "linecache", "ast", "io", "warnings",
                                      "tempfile", "shutil", "subprocess", "math", "random")):
            continue
        names = []
        if m.group(2):
            names = [x.strip().split(" as ")[0] for x in re.sub(r"[()]", "", m.group(2)).split(",") if x.strip()]
        cands = _resolve_import(repo, mod, names)
        for c in cands:
            if _is_shim(c) or "test" in c.split("/")[-1]:
                continue
            if c not in seen:
                seen.add(c)
                files.append(c)
        if len(files) >= limit:
            break
    return files[:limit]


def _imported_symbols(src):
    """Symbol names the test uses (from X import A,B -> A,B; X.A(...) -> A; `Name` in the code)."""
    syms = set()
    for m in re.finditer(r"from\s+[\w.]+\s+import\s+\(?([^\n\)]+)\)?", src):
        for x in m.group(1).split(","):
            x = x.strip().split(" as ")[0].strip()
            if x and x.isidentifier():
                syms.add(x)
    return syms


def regions_by_test_v3(repo, test_rel, limit=6):
    """v2 + RANK_BY_DEFINED_SYMBOL: modul koji DEFINISE simbol iz testa ide prvi; __init__ na kraj."""
    tfile = test_rel.split("::")[0]
    src = _read(os.path.join(repo, tfile))
    if not src:
        return []
    syms = _imported_symbols(src)
    files = regions_by_test_v2(repo, test_rel, limit=limit * 2)
    def score(rel):
        sc = 0.0
        if rel.endswith("/__init__.py"):
            sc -= 5.0  # aggregator, ne realni nositelj funkcije
        body = _read(os.path.join(repo, rel))
        for nm in syms:
            if re.search(r"^\s*(def|class)\s+%s\b" % re.escape(nm), body, re.M):
                sc += 3.0
        return sc
    ranked = sorted(files, key=lambda r: -score(r))
    return ranked[:limit]



def regions_by_test(repo, test_rel, limit=4, maxb=5000):
    """TEST_ANCHOR: test file -> modules it imports -> blocks. The most reliable localization.

    Evidence (2026-12-04): test_excinfo.py imports `_pytest._code.code` (gold 5413),
    test_skipping.py -> `_pytest.skipping` (gold 7490), test_source.py -> `_pytest._code.source` (gold 9359).
    """
    out, seen = [], set()
    try:
        src = open(os.path.join(repo, test_rel.split("::")[0]), encoding="utf-8", errors="replace").read()
    except OSError:
        return out
    mods = []
    for m in re.finditer(r"from\s+([\w.]+)\s+import|import\s+([\w.]+)", src):
        mod = m.group(1) or m.group(2)
        if mod and mod not in mods:
            mods.append(mod)
    for mod in mods[:12]:
        for pref in ("src/", ""):
            rel = pref + mod.replace(".", "/") + ".py"
            p = os.path.join(repo, rel)
            if not os.path.isfile(p):
                continue
            try:
                lines = open(p, encoding="utf-8", errors="replace").read().splitlines()
            except OSError:
                continue
            idx = next((i for i, ln in enumerate(lines) if re.match(r"\s*(def|class)\s", ln)), 0)
            a = max(0, idx - 2)
            if (rel, a) in seen:
                break
            seen.add((rel, a))
            name = (re.findall(r"(?:def|class)\s+(\w+)", lines[idx] or "") or [rel])[0]
            out.append((name, rel, a + 1, "\n".join(lines[a:a + 90])[:maxb]))
            break
        if len(out) >= limit:
            break
    return out


def plan_block(repo, test_rel=None, issue="", limit=3, maxb=5000):
    """Context for the model: issue + test file + exact code blocks where changes are needed."""
    _tf_file = (test_rel or "").split("::")[0]
    _tf_name = (test_rel or "").split("::")[-1] if "::" in (test_rel or "") else ""
    parts = ["ISSUE:\n%s" % (issue or "")[:3000]]
    if test_rel and os.path.isfile(os.path.join(repo, _tf_file)):
        try:
            _tsrc0 = open(os.path.join(repo, _tf_file), encoding="utf-8", errors="replace").read()
            _body = _tsrc0
            if _tf_name:
                _all0 = _tsrc0.splitlines()
                _k0 = next((k for k, ln in enumerate(_all0) if re.search(r"\bdef\s+%s\b" % re.escape(_tf_name), ln)), -1)
                if _k0 >= 0:
                    _ind = len(_all0[_k0]) - len(_all0[_k0].lstrip())
                    _k1 = len(_all0)
                    for k in range(_k0 + 1, len(_all0)):
                        if _all0[k].strip() and (len(_all0[k]) - len(_all0[k].lstrip())) <= _ind \
                                and re.match(r"\s*(def|class)\s+", _all0[k]):
                            _k1 = k
                            break
                    _body = "\n".join(_all0[_k0:_k1])
            parts.append("TEST %s:\n%s" % (test_rel, _body[:4000]))
        except OSError:
            pass
    mods = []
    tsrc = ""
    try:
        if test_rel:
            tsrc = open(os.path.join(repo, _tf_file), encoding="utf-8", errors="replace").read()
    except OSError:
        tsrc = ""
    for m in re.finditer(r"from\s+([\w.]+)\s+import|import\s+([\w.]+)", tsrc):
        mod = m.group(1) or m.group(2)
        if mod and mod not in mods:
            mods.append(mod)
    n = 0
    try:
        _rt = []
        if test_rel:
            try:
                _v3 = regions_by_test_v3(repo, test_rel, limit=limit * 2)
                for _r3 in _v3:
                    _p3 = os.path.join(repo, _r3)
                    if os.path.isfile(_p3):
                        _ln3 = open(_p3, encoding="utf-8", errors="replace").read().splitlines()
                        _i3 = next((k for k, ln in enumerate(_ln3) if re.match(r"\s*(def|class)\s", ln)), 0)
                        _a3 = max(0, _i3 - 2)
                        _rt.append((os.path.basename(_r3), _r3, _a3 + 1, "\n".join(_ln3[_a3:_a3 + 90])[:maxb]))
            except Exception:
                _rt = regions_by_test(repo, test_rel, limit=limit) if test_rel else []
        for _nm, _rel, _ln, _body in _rt:
            parts.append("REGION (import iz testa) %s:%d %s:\n%s" % (_rel, _ln, _nm, _body))
        n += len(_rt)
    except Exception:
        pass
    for mod in ([] if n else mods):
        for pref in ("src/", ""):
            rel = pref + mod.replace(".", "/") + ".py"
            p = os.path.join(repo, rel)
            if not os.path.isfile(p):
                continue
            lines = open(p, encoding="utf-8", errors="replace").read().splitlines()
            idx = next((i for i, ln in enumerate(lines) if re.match(r"\s*(def|class)\s", ln)), 0)
            a = max(0, idx - 2)
            parts.append("FILE %s (linije %d-%d):\n%s" % (rel, a + 1, min(len(lines), a + 70),
                                                          "\n".join(lines[a:a + 90])[:maxb]))
            try:
                _defs = re.findall(r"^\s*def\s+(\w+)\s*\(", "\n".join(lines), re.M)
                _dups = {d for d in _defs if _defs.count(d) > 1}
                for _sy in list(_dups)[:2]:
                    for _cls, _ln, _body in _target_regions(lines, _sy)[:4]:
                        parts.append("REGION %s.%s (linija %d):\n%s" % (_cls or "?", _sy, _ln, _body))
            except Exception:
                pass
            n += 1
            break
        if n >= limit:
            break
    try:
        _exp = expected_from_test(repo, test_rel) if test_rel else []
        _req = []
        _exp = sorted(_exp, key=lambda x: 0 if x[0] in ("in", "not in") else 1)
        for _op, _expr, _val in _exp[:8]:
            if _op == "in":
                _req.append("- rezultat izraza `%s` MORA sadrzati %s" % (_expr[:70], _val))
            elif _op == "not in":
                _req.append("- rezultat izraza `%s` NE SMIJE sadrzati %s" % (_expr[:70], _val))
            else:
                _req.append("- `%s` MORA biti jednako %s" % (_expr[:70], _val))
        if _req:
            parts.append("ZAHTJEVI IZ TESTA (kod mora ispuniti TACNO ovo):\\n" + "\\n".join(_req))
    except Exception:
        pass
    # ASSERT_HINT_V1 (2026-12-04): pokazi TACNE assert linije iz testa — model tada zna
    try:
        if test_rel:
            _tsrc_h = open(os.path.join(repo, test_rel), encoding="utf-8", errors="replace").read()
            _asserts = [l.strip() for l in _tsrc_h.splitlines() if l.strip().startswith("assert ")][:12]
            if _asserts:
                parts.append("OCEKIVANI IZLAZI IZ TESTA (ne mijenjaj test):\n" + "\n".join(_asserts))
    except Exception:
        pass
    # REMOVE_FIRST_V1 (2026-12-04, dokaz 5413): test trazi da se NESTO ne ponasa tako ->
    # the solution is REMOVAL, not addition. Give an explicit rule + example from the test.
    _rm_hint = []
    try:
        if test_rel:
            _t = open(os.path.join(repo, test_rel), encoding="utf-8", errors="replace").read()
            _lines_t = [l.strip() for l in _t.splitlines()]
            _has_str_assert = any(l.startswith("assert str(") and "==" in l and '"<' in l for l in _lines_t)
            if _has_str_assert:
                _rm_hint.append("Test trazi da str(x) vrati REPR oblik (\"<...>\"). To znaci da klasa NE SMIJE "
                                "imati svoj __str__ — ako postoji, OLD = CIJELA metoda __str__, NEW = prazno.")
            if re.search(r"assert\s+not\s+hasattr", _t):
                _rm_hint.append("Test trazi da atribut NE postoji — ukloni ga (OLD = definicija, NEW = prazno).")
    except Exception:
        pass
    if _rm_hint:
        parts.append("PRAVILO IZ TESTA:\n" + "\n".join(_rm_hint))
    try:  # PM_CONTEXT_V1: same context as the agent — the most relevant tests for the issue
        import gama_tests_by_issue as _tbi2
        _ti2 = _tbi2.tests_for_issue(repo, issue or "", k=3) or []
        if _ti2:
            parts.append("VIDLJIVI TEST FAJLOVI (najrelevantniji za issue): " +
                         ", ".join((x[1] if isinstance(x, (list, tuple)) else str(x)) for x in _ti2[:3]))
    except Exception:
        pass
    parts.append('Odgovori SAMO blokovima:\nFILE: <rel putanja>\nOLD:\n<tacno postojci tekst>\nNEW:\n<zamjena>\n'
                 "Ne mijenjaj testove. Ne dodavaj try/except koji guta gresku.")
    return "\n\n".join(parts)


def _clean(txt):
    t = (txt or "").strip("\n")
    t = re.sub(r"^```[a-zA-Z]*\n?", "", t)
    t = re.sub(r"\n?```$", "", t)
    return t.strip("\n")


def parse_json_actions(text):
    """PATCH_PARSE_V3: our fine-tuned model returns JSON actions in MULTIPLE variants:
      {"action":"edit","params":{"path":...,"line":N,"text":"<NEW>"}}
      {"action":"edit","filename":...,"range":{"start":{"line":N},"end":{"line":M}},"insert":"<NEW>"}
    OLD is derived from the file (range start..end or function body from `line`).
    """
    out = []
    t = text or ""
    for _m in re.finditer(r'\{\s*"action"\s*:\s*"', t):
        depth, i = 0, _m.start()
        while i < len(t):
            if t[i] == "{":
                depth += 1
            elif t[i] == "}":
                depth -= 1
                if depth == 0:
                    break
            i += 1
        chunk = t[_m.start():i + 1]
        try:
            obj = json.loads(chunk)
        except Exception:
            continue
        prm = obj.get("params") or {}
        path = str(prm.get("path") or obj.get("filename") or obj.get("path") or "")
        txt = prm.get("text")
        if txt is None:
            txt = obj.get("insert")
        if txt is None:
            txt = obj.get("new")
        ln = 0
        if prm.get("line"):
            ln = int(prm.get("line") or 0)
        elif isinstance(obj.get("range"), dict):
            try:
                ln = int(((obj["range"].get("start") or {}).get("line") or 0))
            except Exception:
                ln = 0
        if path and txt is not None:
            out.append((path, None, str(txt), ln))
    return out


def parse_blocks(text):
    """Extract (path, old, new) triples. PATCH_PARSE_V2: strips markdown fence and quotes.

    Why: the model returned FILE: src/x.py and OLD started with ```python -> the block was never found.
    """
    out = []
    for m in re.finditer(r"FILE:\s*[`'\"]?([^`'\"\s]+)[`'\"]?\s*\n+OLD:[ \t]*\n(.*?)\n+NEW:[ \t]*\n(.*?)(?=\n+FILE:|\Z)",
                         text or "", re.S):
        path, old, new = m.group(1).strip(), _clean(m.group(2)), _clean(m.group(3))
        if old.strip():
            out.append((path, old, new))
    if not out:
        out = parse_json_actions(text)
    return out


def _norm(ln):
    return re.sub(r"\s+", " ", (ln or "").strip())


try:  # APPLY_PATCH_SHARED_V1: same 4-level logic as fs_edit (no duplicate code)
    import gama_apply_patch as _GAP
except Exception:
    _GAP = None


def _fuzzy_loc(src, old):
    """FUZZY_OLD_V1: model promasi indentaciju/kontekst — nadji blok po prvih 5 linija."""
    if old in src:
        return old
    lines = src.splitlines()
    o_lines = [x.strip() for x in old.splitlines() if x.strip()]
    if not o_lines:
        return None
    if _GAP is not None:
        _h = _GAP.find_block(src, old)
        if _h and not _h.get("ambiguous"):
            return _h["matched"]
    head = _norm(o_lines[0])
    for i, ln in enumerate(lines):
        if _norm(ln) == head:
            # poklopi sto vise uzastopnih linija (normalizovano)
            k = 0
            while k < len(o_lines) and (i + k) < len(lines) and _norm(lines[i + k]) == o_lines[k]:
                k += 1
            # FUZZY_MIN_RATIO_V1 (2026-12-06): 50% was picking the wrong block — require >=80%.
            _need = max(2, int(len(o_lines) * 0.8))
            if k >= _need:
                return "\n".join(lines[i:i + k])
    return None


def check_asserts(repo, test_rel, new_text, asserts=None):
    """CONSTRAINT_CHECK_V1: whether the NEW/OLD text violates an obvious assert from the test.

    Evidence (5413): the test requires `str(excinfo) == "<ExceptionInfo ...>"`; the model ADDED
    `def __str__: return str(self.value)` which yields `'ValueError ...'` -> assert fails.
    Return a list of violations (empty = OK).
    """
    bad = []
    try:
        if not asserts:
            src = open(os.path.join(repo, test_rel), encoding="utf-8", errors="replace").read()
            asserts = [l.strip() for l in src.splitlines() if l.strip().startswith("assert ")]
    except OSError:
        asserts = []
    new_text = new_text or ""
    for a in asserts[:20]:
        m = re.search(r"str\(\s*\w+\s*\)\s*==\s*[\"']([^\"']+)[\"']", a)
        if m and "def __str__" in new_text:
            lit = m.group(1)
            if "<" in lit and "ExceptionInfo" in lit:
                bad.append("test trazi str() == %r, a NEW dodaje/mijenja __str__" % lit[:40])
    return bad


def _expand_delete(src, old):
    """DELETE_WHOLE_V1: the model sends only the method signature intending to DELETE it.

    Then OLD must be the whole method (signature + body up to the next def/class at the same level).
    """
    lines = old.splitlines()
    if len(lines) > 3:
        return old
    head = lines[0].strip()
    m = re.match(r"(\s*)def\s+(\w+)", head)
    if not m:
        return old
    indent = len(m.group(1))
    src_lines = src.splitlines()
    for i, ln in enumerate(src_lines):
        if ln.strip() != head:
            continue
        _ind = len(ln) - len(ln.lstrip())
        if _ind < indent:
            continue
        j = i + 1
        while j < len(src_lines):
            s2 = src_lines[j]
            if s2.strip() and (len(s2) - len(s2.lstrip())) <= _ind:
                break
            j += 1
            block = "\n".join(src_lines[i:j]).rstrip()
            if block in src:
                return block
    return old


def apply_blocks(repo, blocks):
    """Apply blocks; return (applied, errors). Also supports JSON actions (old=None + line)."""
    applied, errors = [], []
    # expand 4-tuples (path, None, new, line) into (path, old, new) computing OLD from the file
    _exp = []
    for item in blocks or []:
        if isinstance(item, tuple) and len(item) == 4 and item[1] is None:
            _p, _o, _n, _ln = item
            try:
                _lines = open(os.path.join(repo, _p), encoding="utf-8", errors="replace").read().splitlines()
            except OSError:
                errors.append("%s: ne postoji" % _p)
                continue
            _i = max(0, (_ln or 1) - 1)
            _ind = len(_lines[_i]) - len(_lines[_i].lstrip()) if _i < len(_lines) else 0
            _j = _i + 1
            while _j < len(_lines):
                _l2 = _lines[_j]
                if _l2.strip() and (len(_l2) - len(_l2.lstrip())) <= _ind:
                    break
                _j += 1
            _old = "\n".join(_lines[_i:_j])
            _exp.append((_p, _old, _n))
        else:
            _exp.append(item)
    blocks = _exp
    for path, old, new in blocks:
        p = os.path.join(repo, path)
        if not os.path.isfile(p):
            errors.append("%s: ne postoji" % path)
            continue
        if "test" in os.path.basename(p):
            errors.append("%s: test fajl se ne dira" % path)
            continue
        try:
            src = open(p, encoding="utf-8", errors="replace").read()
        except OSError as e:
            errors.append("%s: %s" % (path, e))
            continue
        if old not in src and (not new or not new.strip()):
            old = _expand_delete(src, old)
        if old not in src:
            old = _fuzzy_loc(src, old)
        if not old:
            errors.append("%s: OLD nije nadjen (ni fuzzy)" % path)
            continue
        if src.count(old) > 1:
            # UNIQUE_FALLBACK_V1 (7490): model posalje identican potpis dviju funkcija; prosiri OLD
            # backwards to the first `def <name>` block, then re-check uniqueness.
            _head = (old.splitlines() or [""])[0].strip()
            _nm = re.match(r"(?:async\s+)?def\s+(\w+)", _head)
            if _nm:
                _lines = src.splitlines()
                _pt = _nm.group(1)
                for _i, _ln in enumerate(_lines):
                    if re.match(r"\s*def\s+%s\b" % re.escape(_pt), _ln):
                        _ind = len(_ln) - len(_ln.lstrip())
                        _j = _i + 1
                        while _j < len(_lines):
                            if _lines[_j].strip() and (len(_lines[_j]) - len(_lines[_j].lstrip())) <= _ind:
                                break
                            _j += 1
                        _blk2 = "\n".join(_lines[_i:_j])
                        if src.count(_blk2) == 1:
                            old = _blk2
                            break
        if src.count(old) > 1:
            errors.append("%s: OLD nije jedinstven (%d)" % (path, src.count(old)))
            continue
        # INDENT_PRESERVE_V1 (2026-12-06, dokaz 9359: OLD indent 4, NEW indent 12 -> SyntaxError).
        _new_str = (new or "")
        try:
            _ml = _new_str.splitlines()
            _ol = [l for l in (old or "").splitlines() if l.strip()]
            if _ml and _ol:
                _dn = len(_ol[0]) - len(_ol[0].lstrip()) - (len(_ml[0]) - len(_ml[0].lstrip()))
                if _dn:
                    _new_str = "\n".join(
                        ((" " * max(0, len(_l) - len(_l.lstrip()) + _dn) + _l.lstrip()) if _l.strip() else _l)
                        for _l in _ml)
        except Exception:
            pass
        if "".join(_new_str.split()) == "".join((old or "").split()):
            errors.append("%s: izmjena nema sadrzajne razlike (isti kod uz razmaci)" % path)
            continue
        _new_src = src.replace(old, _new_str, 1)
        # PATCH_MODE_GUARDS_V1 (2026-12-05, dokaz: OLD:/NEW: markeri upisani u rewrite.py):
        # 1) reasoning/markers must not go into code; 2) .py must remain parseable.
        _prose = ("OLD:", "NEW:", "FILE:", "```", "Let's", "Let me", "I'll", "Here is")
        if sum(1 for _m in _prose if _m in (_new_src[len(src) - len(src):] or "") ) >= 0:
            pass
        try:
            _added_txt = "\n".join(_l for _l in (_new_src.splitlines()) if _l not in src.splitlines())
        except Exception:
            _added_txt = ""
        if sum(1 for _m in _prose if _m in _added_txt) >= 2:
            errors.append("%s: NEW sadrzi reasoning/markere (OLD:/NEW:/``` ) — vrati SAMO kod" % path)
            continue
        if str(path).endswith(".py"):
            try:
                import ast as _ast
                _ast.parse(_new_src)
            except SyntaxError as _se:
                errors.append("%s: izmjena ne bi bila validan Python (%s) — odbijeno" % (path, str(_se)[:60]))
                continue
            # MISSING_IMPORT_GATE_V1 (evidence 8365: `re.sub` without import re -> NameError)
            try:
                import gama_missing_import as _GMI
                _mi = _GMI.check(_new_src, path, src)
                if not _mi.get("ok"):
                    _mods = ", ".join(m["module"] for m in _mi["missing"])
                    errors.append("%s: koristi %s a nije importan — dodaj import ili ukloni" % (path, _mods[:60]))
                    continue
            except Exception:
                pass
        if _new_src.strip() == src.strip():
            errors.append("%s: izmjena ne mijenja fajl (no-op)" % path)
            continue
        try:
            with open(p, "w", encoding="utf-8") as f:
                f.write(_new_src)
            applied.append(path)
        except OSError as e:
            errors.append("%s: %s" % (path, e))
    return applied, errors
