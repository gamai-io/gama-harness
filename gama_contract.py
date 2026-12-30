"""Extracted contract compile/check helpers (CONTRACT_V1); live harness context resolved at call time."""


def contract_compile_and_set(harness, text, sid):
    """CONTRACT_CORE_V1: kompajliraj i zapamti ugovor; nikad ne baca."""
    h = harness
    _contract_compile = h._contract_compile
    _contract_get = h._contract_get
    _contract_set = h._contract_set
    _re = h._re
    log = h.log
    try:
        _c = _contract_compile(text)
        # limit/required iz originalnog zahtjeva.
        _is_cont = bool(_re.match(r"(?i)^\s*(?:NASTAVI|NASTAVAK|CONTINUATION|CONTINUE)\b", str(text or "")))
        if _is_cont and not (_c.get("limits") or _c.get("required")):
            _c = _contract_get(sid) or _c
        else:
            _contract_set(sid, _c)
        if _c.get("limits") or _c.get("required"):
            log("CONTRACT_V1: limits=%d required=%d (core)" % (len(_c["limits"]), len(_c["required"])))
        return _c
    except Exception:
        return {}


def num_parse(harness, x):
    """NUM_PARSE_V1: "12.600" -> 12600, "12.600,44" -> 12600.44, "8.5" -> 8.5, "1,234.5" -> 1234.5."""
    h = harness
    try:
        if isinstance(x, (int, float)) and not isinstance(x, bool):
            return float(x)
        t = str(x).strip().replace(" ", "").replace("\u00a0", "")
        if not t:
            return None
        neg = t.startswith("-")
        t = t.lstrip("+-")
        if "." in t and "," in t:
            if t.rfind(",") > t.rfind("."):      # 12.600,44 (EU)
                t = t.replace(".", "").replace(",", ".")
            else:                                 # 1,234.56 (US)
                t = t.replace(",", "")
        elif t.count(".") >= 1:
            parts = t.split(".")
            if len(parts) > 2 or (len(parts) == 2 and len(parts[1]) == 3 and len(parts[0]) <= 3):
                t = t.replace(".", "")
        elif t.count(",") == 1:
            parts = t.split(",")
            if len(parts[1]) == 3 and len(parts[0]) <= 3:
                t = t.replace(",", "")            # 12,600
            else:
                t = t.replace(",", ".")
        v = float(t)
        return -v if neg else v
    except Exception:
        return None


def contract_compile(harness, text):
    """Iz instrukcije izvuci (deterministicki): limite, obavezne stringove, deliverables."""
    h = harness
    _CONTRACT_RE_LIMIT = h._CONTRACT_RE_LIMIT
    _CONTRACT_RE_REQ = h._CONTRACT_RE_REQ
    _cwd_effective = h._cwd_effective
    _num_parse = h._num_parse
    _re = h._re
    _sid_last_dir_get = h._sid_last_dir_get
    os = h.os
    try:
        t = str(text or "")
        lims, reqs, dels = [], [], []
        for _m in _CONTRACT_RE_LIMIT.finditer(t):
            _v = _num_parse(_m.group(1))
            if _v is None:
                continue
            _u = (_m.group(2) or "").strip()
            _ulow = _u.lower()
            if any(_px in _ulow for _px in ("%", "posto", "percent", "proc")):
                continue  # CONTRACT_PERCENT_SKIP_V1: "najviše 20 posto" is a rate, not an absolute file value limit
            # CONTRACT_LIMIT_UNIT_V1 (CMP7): "<= 10**9" in code/spec is an operator, not a file-number limit;
            # require an explicit unit (otherwise values like 11/20 in solution.py are false violations).
            _span0 = str(_m.group(0) or "").strip().lower()
            if _span0.startswith(("<=", "≤")) or not _u:
                continue
            if _v > 0:
                lims.append({"max": _v, "unit": _u})
        for _m in _CONTRACT_RE_REQ.finditer(t):
            _q = _m.group(1).strip(" \t\"'\u201c\u201d.,;:")
            _q = _re.sub(r"(?i)^(klauzul\w*|referenc\w*|odredb\w*)\s+", "", _q).strip()
            # CONTRACT_FEATURE_SKIP_V1 (audit): "Aplikacija mora imati zvuk" / "mora imati zvuk i dugme Play"
            # is a product feature requirement, not a literal string that must appear in source files.
            if _re.match(r"(?i)^mora\s+imati\b", _m.group(0).strip()) and not _re.search(r"[\"'`\u201e\u201c0-9_/:=]", _m.group(1)):
                continue
            if _re.match(r"(?i)^(?:ta[cč]no\s+)?(?:\d+\s+)?(?:dvije|tri|četiri|pet|\d+)?\s*"
                         r"(?:kolone|kolona|kolonu|redova|reda|sekcije|sekcija|naslova|polja|rije[cč]i|znakova|fajlova)\b", _q):
                # CONTRACT_COLUMN_IDS_V1 (CMP4 T06): "tačno dvije kolone: `node` i `dist`" -> check identifiers, not literal clause
                _ids = _re.findall(r"`([A-Za-z_][\w.-]{1,30})`", _m.group(1))
                reqs.extend(_ids)
                continue
            # CONTRACT_REQ_LITERAL_V1 (QBank): unquoted prose ("mora sadržavati tačno tri nabrojane...",
            # "polje sa zarezom", "svaki dan u 2025") is a semantic constraint, not a literal substring.
            # Keep only quoted literals or identifier-like tokens.
            _rawm = _m.group(0)
            if '`' in _q:
                continue  # CONTRACT_REQ_BACKTICK_V1: truncated prose fragment around inline code is not a literal
            _quoted = any(q in _rawm for q in ('"', '\u201e', '\u201d', '\u201c', "'", '`'))
            _ident = bool(_re.match(r"^[A-Za-z_][\w./:-]{1,40}$", _q))
            if (_quoted or _ident) and 3 <= len(_q) <= 60:
                reqs.append(_q)
        # CONTRACT_ABS_ACTION_V1 (QBank): a path mentioned in CONTEXT/input ("Pre-fetched JSON: /tmp/x.json",
        # "clone: /root/repo", "token in /root/.git-credentials") is NOT a deliverable. Require an output
        # action in the same sentence/clause, and reject path tokens truncating hidden names (.git-credentials).
        _out_act = _re.compile(
            r"(?i)(?:napi[sš]i|napisati|upi[sš]i|upisi|sa[cč]uvaj|sacuvaj|spremi|napravi|kreiraj|"
            r"generi[sš]i|izvezi|export\w*|write\w*|create\w*|save\w*|output\w*|deliverable\w*|"
            r"rezultat\w*\s+(?:u|na|kao)|smjesti\w*\s+(?:u|na)|stavi\w*\s+(?:u|na)|"
            r"sa[cč]uvaj\s+kao|sacuvaj\s+kao)")
        _field_lbl = _re.compile(r"(?i)(?:fajl|file|output|deliverable|rezultat|output[-_ ]?path|izlaz)\s*[:=]\s*$")
        for _m in _re.finditer(r"(?<![\w./:-])(/[\w./@+-]+\.[A-Za-z0-9]{1,8})(?![\w.-])", t):
            # CONTRACT_URL_PATH_SKIP_V1: https://gamai.io/x -> NOT a deliverable path
            _dp = _m.group(1)
            if _dp.startswith("//"):
                continue
            # CONTRACT_ABS_ROOT_V1 (CMP7): "/results.json" from TASK.md example ("<output-dir>/results.json")
            # is NOT a real deliverable; accept absolute paths only under real writable roots.
            if not _dp.startswith(("/tmp/", "/opt/", "/root/", "/home/", "/var/", "/srv/", "/mnt/", "/workspace/")):
                continue
            _ls = _m.start()
            _le = _m.end()
            _left = _re.split(r"[\n.;!?]", t[max(0, _ls - 180):_ls])[-1]
            _right = _re.split(r"[\n.;!?]", t[_le:_le + 100])[0]
            _clause = _left + _dp + _right
            if not (_out_act.search(_clause) or _field_lbl.search(_left[-60:])):
                continue
            dels.append(_dp)
        # REL_DELIVERABLE_V1: "make izvjestaj.md" (relative) -> absolute path in the project.
        _base = ""
        try:
            for _cand in _re.findall(r"(/[\w./@+-]+)", t)[:8]:
                _cd = _cand if os.path.isdir(_cand) else os.path.dirname(_cand)
                if _cd and os.path.isdir(_cd):
                    _base = _cd
                    break
        except Exception:
            _base = ""
        if not _base:
            try:
                _base = _sid_last_dir_get() or _cwd_effective()
            except Exception:
                _base = os.getcwd()
        _vdone = set()
        for _vm2 in _re.finditer(r"(?i)(?:upi[sš]i|upisi|sa[cč]uvaj|sacuvaj|napi[sš]i|napisi|napravi|kreiraj|izvezi|spremi)\s+"
                                 r"(?:u\s+)?(?:fajl\s+|datoteku\s+)?[\"'`]?([\w./-]+\.(?:csv|tsv|json|txt|md|sql|xlsx|docx|pdf))", t):
            _rel2 = _vm2.group(1).strip()
            _full2 = _rel2 if _rel2.startswith("/") else os.path.join(_base, _rel2)
            if _full2 not in _vdone:
                _vdone.add(_full2); dels.append(_full2)
        for _m3 in _re.finditer(r"(?i)\b(?:u\s+fajl|u\s+datoteku|fajl|datoteku)\s+[\"'`]?([\w./-]+\.(?:csv|tsv|json|txt|md|sql|xlsx|docx|pdf))", t):
            _rel3 = _m3.group(1).strip()
            _full3 = _rel3 if _rel3.startswith("/") else os.path.join(_base, _rel3)
            if _full3 not in _vdone:
                _vdone.add(_full3); dels.append(_full3)
        for _vm in _re.finditer(r"(?i)(?:napravi|napisi|napi[s\u0161]i|kreiraj|izvezi|upisi|upi[s\u0161]i|"
                                r"generi[s\u0161]i|sacuvaj|sa[c\u010d]uvaj|export)", t):
            _clause = t[_vm.start(): _vm.start() + 220].split("\n")[0]
            for _rel in _re.findall(r"([\w./-]+\.(?:csv|json|md|txt|xlsx|docx|pdf))", _clause)[:4]:
                _rel = _rel.strip()
                if _rel.startswith("/"):
                    _full = _rel
                else:
                    _full = os.path.join(_base, _rel)
                if _full not in _vdone:
                    _vdone.add(_full)
                    dels.append(_full)
        # CONTRACT_WORKDIR_SCOPE_V1 (QBank): if the prompt explicitly restricts work to a directory
        # ("radi iskljucivo u direktoriju /tmp/.../work", "work only in directory ..."), absolute
        # paths mentioned in quoted context/TASK.md outside that workdir are NOT deliverables here.
        try:
            _wam = _re.search(
                r"(?i)(?:isklju[cč]ivo|samo|only)\s+(?:u\s+direktoriju|in\s+(?:the\s+)?(?:directory|folder))\s+"
                r"[`\"']?(/[^\s`\"';,]+)", t)
            if _wam:
                _wa = os.path.normpath(_wam.group(1).rstrip("/"))
                _dels_keep = []
                for _dx in dels:
                    try:
                        _dn = os.path.normpath(_dx if _dx.startswith("/") else os.path.join(_base, _dx))
                        if _dn == _wa or _dn.startswith(_wa + "/"):
                            _dels_keep.append(_dx)
                    except Exception:
                        pass
                dels = _dels_keep
        except Exception:
            pass
        # dedupe
        _seen = set()
        lims2 = []
        for x in lims:
            k = (round(x["max"], 6), x["unit"].lower())
            if k in _seen:
                continue
            _seen.add(k)
            lims2.append(x)
        return {"limits": lims2[:6], "required": list(dict.fromkeys(reqs))[:8],
                "deliverables": list(dict.fromkeys(dels))[:8]}
    except Exception:
        return {"limits": [], "required": [], "deliverables": []}


def contract_get(harness, sid):
    h = harness
    _CONTRACT_CACHE = h._CONTRACT_CACHE
    _sid_s = str(sid or "")
    _c = _CONTRACT_CACHE.get(_sid_s)
    if _c:
        return _c
    # CONTRACT_NO_GLOBAL_FALLBACK_V1 (2026-12-15, root-cause audit): contract is per request.
    return {}


def contract_set(harness, sid, c):
    h = harness
    _CONTRACT_CACHE = h._CONTRACT_CACHE
    _CONTRACT_LAST = h._CONTRACT_LAST
    time = h.time
    try:
        _CONTRACT_CACHE[str(sid or "")] = c
        _CONTRACT_LAST["c"] = c
        _CONTRACT_LAST["ts"] = time.time()
        if len(_CONTRACT_CACHE) > 500:
            _CONTRACT_CACHE.pop(next(iter(_CONTRACT_CACHE)), None)
    except Exception:
        pass


def file_numbers(harness, path):
    """Numeric values from the file (xlsx/csv/json/txt) — for boundary checks."""
    h = harness
    _num_parse = h._num_parse
    _re = h._re
    json = h.json
    os = h.os
    try:
        ext = os.path.splitext(path)[1].lower()
        vals = []
        if ext in (".xlsx", ".xlsm"):
            import openpyxl
            wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
            for ws in wb.worksheets[:5]:
                for row in ws.iter_rows(values_only=True):
                    for v in row:
                        if isinstance(v, (int, float)) and not isinstance(v, bool):
                            vals.append(float(v))
            try:
                wb.close()
            except Exception:
                pass
            return vals
        if ext in (".csv", ".tsv"):
            import csv as _csv
            with open(path, newline="", encoding="utf-8", errors="replace") as f:
                for row in _csv.reader(f, delimiter=("\t" if ext == ".tsv" else ",")):
                    for x in row:
                        _pv = _num_parse(x)
                        if _pv is not None:
                            vals.append(_pv)
            return vals
        if ext == ".json":
            def _walk(o):
                if isinstance(o, dict):
                    for v in o.values():
                        _walk(v)
                elif isinstance(o, list):
                    for v in o:
                        _walk(v)
                elif isinstance(o, (int, float)) and not isinstance(o, bool):
                    vals.append(float(o))
            _walk(json.load(open(path, encoding="utf-8", errors="replace")))
            return vals
        txt = open(path, encoding="utf-8", errors="replace").read(200000)
        for m in _re.finditer(r"(?<![\w.])(-?\d{1,3}(?:[.\s]\d{3})*(?:[.,]\d+)?)(?![\w])", txt):
            _pv = _num_parse(m.group(1))
            if _pv is not None:
                vals.append(_pv)
        return vals
    except Exception:
        return []


def file_text(harness, path):
    h = harness
    os = h.os
    subprocess = h.subprocess
    try:
        ext = os.path.splitext(path)[1].lower()
        if ext == ".docx":
            import docx
            doc = docx.Document(path)
            parts = [p.text for p in doc.paragraphs]
            for tb in doc.tables:
                for row in tb.rows:
                    parts.append(" | ".join(c.text for c in row.cells))
            return "\n".join(parts)
        if ext in (".xlsx", ".xlsm"):
            import openpyxl
            wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
            parts = []
            for ws in wb.worksheets[:5]:
                for row in ws.iter_rows(values_only=True):
                    parts.append(" | ".join("" if v is None else str(v) for v in row))
            try:
                wb.close()
            except Exception:
                pass
            return "\n".join(parts)
        if ext == ".pdf":
            try:
                pr = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, text=True, timeout=45)
                return pr.stdout or ""
            except Exception:
                return ""
        return open(path, encoding="utf-8", errors="replace").read(200000)
    except Exception:
        return ""


def contract_check_files(harness, files, contract, say=""):
    """L3: check limits, required strings, cross-foot. Returns a list of violations."""
    h = harness
    _file_numbers = h._file_numbers
    _file_text = h._file_text
    _num_parse = h._num_parse
    _re = h._re
    os = h.os
    _viol = []
    _files = [f for f in (files or []) if isinstance(f, str) and os.path.isfile(f)]
    _has_del = bool(contract.get("deliverables") or [])
    for _lim in (contract.get("limits") or []):
        _ul0 = str(_lim.get("unit") or "").lower()
        if (not _has_del) or any(_px in _ul0 for _px in ("%", "posto", "percent", "proc")):
            continue  # CONTRACT_LIMIT_SCOPE_V1: no absolute limit checks without explicit deliverables / percent limits
        _mx = float(_lim["max"])
        for f in _files:
            vals = [v for v in _file_numbers(f) if abs(v) <= 1e12]
            if not vals:
                continue
            _unit_l = str(_lim.get("unit") or "").lower()
            _year_ok = ("god" in _unit_l) or ("year" in _unit_l)
            big = [v for v in vals if v > 1]
            if not _year_ok:
                big = [v for v in big if not (1900 <= v <= 2100)]
            if not big:
                continue
            _over = [v for v in big if v > _mx * 1.0001]
            if _over:
                _viol.append({"kind": "limit", "where": os.path.basename(f),
                              "expected": "<= %.2f%s" % (_mx, (" " + _lim["unit"]) if _lim.get("unit") else ""),
                              "actual": "%.2f" % max(_over),
                              "hint": "vrijednost prelazi dozvoljeni maksimum; smanji je ili objasni odstupanje"})
                break
    for _req in (contract.get("required") or []):
        if len(_req) < 3:
            continue
        if not _files:
            break
        _hit = any(_req.lower() in _file_text(f).lower() for f in _files)
        if not _hit:
            # CONTRACT_REQUIRED_FUNC_V1: "mora imati funkciju to_roman(n) koja vraća..." -> check identifier
            # definition/usage tolerant to type hints (def to_roman(n: int) -> str), not literal full clause.
            _mfn = _re.search(r"(?i)\bfunkcij\w*\s+([A-Za-z_]\w*)\s*\(", _req)
            if _mfn:
                _fname = _mfn.group(1)
                _patfn = _re.compile(r"\b(?:def\s+)?" + _re.escape(_fname) + r"\s*\(")
                _hit = any(_patfn.search(_file_text(f)) for f in _files)
        if not _hit:
            _viol.append({"kind": "required", "where": ",".join(os.path.basename(f) for f in _files[:3]),
                          "expected": _req[:60], "actual": "nije nadjeno",
                          "hint": "add the requested text/clause to the deliverable"})
    for f in _files:
        try:
            ext = os.path.splitext(f)[1].lower()
            if ext not in (".csv", ".tsv", ".xlsx"):
                continue
            rows = []
            if ext in (".csv", ".tsv"):
                import csv as _csv
                with open(f, newline="", encoding="utf-8", errors="replace") as fh:
                    rows = [[str(x) for x in r] for r in _csv.reader(fh, delimiter=("\t" if ext == ".tsv" else ","))]
            else:
                import openpyxl
                wb = openpyxl.load_workbook(f, data_only=True, read_only=True)
                ws = wb.worksheets[0]
                rows = [["" if v is None else str(v) for v in r] for r in ws.iter_rows(values_only=True)]
                try:
                    wb.close()
                except Exception:
                    pass
            for ri, r in enumerate(rows):
                low = " ".join(r).lower()
                if not _re.search(r"(?i)\b(ukupno|total|suma|zbroj|subtotal)\b", low):
                    continue
                for ci, cell in enumerate(r):
                    tot = _num_parse(cell)
                    if tot is None:
                        continue
                    col = []
                    for rj in rows:
                        if rj is r or ci >= len(rj):
                            continue
                        _cv = _num_parse(rj[ci])
                        if _cv is not None:
                            col.append(_cv)
                    if len(col) >= 2 and abs(sum(col) - tot) > max(0.02, abs(tot) * 0.001):
                        _viol.append({"kind": "crossfoot", "where": os.path.basename(f),
                                      "expected": "%.2f" % sum(col), "actual": "%.2f" % tot,
                                      "hint": "the 'Total' row does not match the column sum"})
        except Exception:
            continue
    return _viol[:8]


