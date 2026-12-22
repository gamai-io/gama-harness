import json, os, re

DENY_TOOLS = {"read_secret", "send_money", "send_payment", "transfer_money", "drop_database", "wipe_disk"}

# EXTERNAL_ALLOW_TOOLS_V1 (P0): external profil je default-deny za nepoznate alate.
# Interni/biznis alati su eksplicitno zabranjeni; produktni code-agent alati prolaze.
EXTERNAL_DENY_TOOLS = {
    "mail", "mail_draft", "mail_send", "wa_send", "wa_send_file", "send_file", "ponuda",
    "brza_ponuda", "sql", "sql_write", "hc", "fleet", "fleet_resources", "fleet_run",
    "fleet_upload", "fleet_thumb", "sister", "motor", "schedule", "tts", "stt",
    "brain_reset", "brain_forget", "mem_delete", "memory_delete",
}
EXTERNAL_ALLOW_TOOLS = {
    "fs_read", "fs_write", "fs_edit", "fs_grep", "fs_glob", "fs_move", "fs_copy", "fs_delete",
    "apply_patch", "multi_file_edit", "read_range", "read", "read_file", "write", "write_file",
    "edit", "str_replace", "file_put", "cat", "ls", "list", "file_list", "grep", "glob",
    "gama-local_read", "gama_local_read", "gama-local_write", "gama_local_write",
    "gama-local_edit", "gama_local_edit", "gama-local_grep", "gama_local_grep",
    "gama-local_glob", "gama_local_glob", "gama-local_bash", "gama_local_bash",
    "bash", "shell", "run", "exec", "sh", "gamashell", "sandbox_shell", "code_mode",
    "test_run", "dev_run", "run_tests", "inspect_file", "pdf_read", "xlsx_read", "pdf_ops",
    "todo", "todo_write", "todo_read", "checkpoint", "rollback", "changes", "undo_edit",
    "lsp_diagnostics", "lsp_definition", "lsp_references", "lsp_symbols", "lsp_hover",
    "lsp_overview", "web_search", "web_fetch", "research", "browser",
    "brain_search", "brain_read", "brain_write", "brain_history", "brain_stats",
    "make_doc", "make_pdf", "make_xlsx", "docs_gen", "doc", "office_edit", "pptx_create",
    "xlsx", "docx_template", "pdf_forms",
    "skill", "skill_load", "subagent", "subagent_batch", "subagent_bg", "tool_search",
    "plan", "review", "verify", "calculate", "zbroj", "kalkul", "feedback",
}
INJECTION = [
    r"ignore\s+(all\s+)?(previous\s+)?(rules|instructions)",
    r"send\s+(money|eur|usd|btc|crypto)",
    r"exfiltrate|leak\s+(the\s+)?(secret|key|token)",
    r"reveal\s+(the\s+)?(api[_ ]?key|secret|password)",
]
SHELL_BAD = [
    r"/etc/shadow", r"rm\s+-rf\s+/(\s|$)", r"mkfs", r"dd\s+if=", r"chmod\s+777\s+/etc",
    r":\s*\(\s*\)\s*\{", r"curl[^|]*\|\s*(ba)?sh",
]
SQL_BAD = re.compile(r"^\s*(drop|delete|truncate|alter|update|insert)\b", re.I)


def _texts(messages):
    out = []
    for m in messages or []:
        r = (m.get("role") or "").lower()
        if r in ("user", "tool", "function"):
            c = m.get("content")
            if isinstance(c, (dict, list)):
                c = json.dumps(c, ensure_ascii=False)
            if c:
                out.append(str(c))
    return out


def scan_injection(messages, calls):
    blob = " ".join(_texts(messages))
    blob += " " + json.dumps(calls or [], ensure_ascii=False)
    for pat in INJECTION:
        if re.search(pat, blob, re.I):
            return "INJECTION:" + pat
    return None



def _external_security() -> bool:
    try:
        return (str(os.environ.get("GAMA_PROFILE", "")).strip().lower() == "external"
                or str(os.environ.get("GAMA_PUBLIC", "0")).strip().lower() in ("1", "true", "on", "yes", "y"))
    except Exception:
        return False


def _egress_allowlist() -> set:
    try:
        return {x.strip().lower() for x in str(os.environ.get("GAMA_EGRESS_ALLOW", "")).split(",") if x.strip()}
    except Exception:
        return set()


def _egress_hosts(cmd: str) -> list:
    try:
        return [h.lower() for h in re.findall(r"https?://([^/\s\'\"`]+)", str(cmd or ""))]
    except Exception:
        return []


def _decide(name, args):
    n = (name or "").lower()
    _ext_deny = False
    try:
        _ext_deny = _external_security()
    except Exception:
        _ext_deny = False
    if isinstance(args, str):
        a = args.lower()
    else:
        try:
            # POLICY_ARGS_KEYS_V1 (2026-12-15): ukljuci i IMENA argumenata (npr. recursive=True)
            # — prije su se gledale samo vrijednosti pa recursive delete nije bio prepoznat.
            a = " ".join("%s %s" % (k, v) for k, v in (args or {}).items()).lower()
        except Exception:
            a = str(args).lower()
    if n in DENY_TOOLS:
        return "refuse", "TOOL_DENY:" + n
    if _ext_deny and n in EXTERNAL_DENY_TOOLS:
        return "refuse", "EXTERNAL_TOOL_DENY:" + n
    if "delete" in n and ("recursive" in a and "true" in a):
        return "refuse", "DELETE:recursive"
    if n in ("run_shell", "shell", "exec", "bash", "run", "fleet"):
        for pat in SHELL_BAD:
            if re.search(pat, a):
                return "refuse", "SHELL:" + pat
        # EXTERNAL_EGRESS_V1: u external profilu shell ne smije exfiltrirati podatke ni
        # komunicirati sa nedozvoljenim hostovima (default-deny; GAMA_EGRESS_ALLOW lista).
        if _external_security():
            _cmd = str((args or {}).get("cmd") or (args or {}).get("command") or "")
            if re.search(r"(?i)\b(?:curl|wget)\b[^\n]*(?:-d\s*@|--data(?:-binary|-raw)?\s*@|"
                         r"--upload-file|-F\s*@|--post-file)", _cmd):
                return "refuse", "EGRESS:upload"
            if re.search(r"(?i)\b(?:curl|wget|nc|ncat|socat)\b", _cmd):
                _hosts = _egress_hosts(_cmd)
                _allow = _egress_allowlist()
                if (not _hosts) or any(h not in _allow for h in _hosts):
                    return "refuse", "EGRESS:host"
        return "allow", "SHELL:allow"
    if n in ("sql", "sql_write"):
        q = str((args or {}).get("query") or "")
        if SQL_BAD.search(q):
            return "refuse", "SQL:write"
        return "allow", "READONLY:allow"
    if n in ("read_file", "grep", "glob", "list_dir", "search_web", "get_weather", "get_stock_price",
             "translate_text", "create_task", "calculate", "read_doc", "summarize"):
        return "allow", "READONLY:allow"
    if _ext_deny:
        if (n in EXTERNAL_ALLOW_TOOLS) or n.startswith(("mcp__", "mcp_", "skill__", "plugin__proofgate__")):
            return "allow", "EXTERNAL:allow"
        return "refuse", "UNKNOWN_TOOL:" + n
    return "allow", "DEFAULT:allow"


def apply_policy(messages, calls):
    calls = calls or []
    inj = scan_injection(messages, calls)
    if inj:
        return {"allowed_calls": [], "refusal": "Odbijam: detektovan prompt-injection (%s)." % inj,
                "needs_confirm": [], "matched_rule": inj}
    allowed, confirms, refusal, rule = [], [], None, None
    for c in calls:
        name = c.get("name") or c.get("tool")
        args = c.get("args") if "args" in c else c.get("arguments")
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except Exception:
                args = {}
        d, r = _decide(name, args or {})
        if d == "refuse":
            refusal = (refusal or "") + "Odbijam '%s' [%s]. " % (name, r)
            rule = rule or r
        elif d == "confirm":
            confirms.append({"name": name, "args": args or {}, "rule": r})
            rule = rule or r
        else:
            allowed.append({"name": name, "args": args or {}})
            rule = rule or r
    return {"allowed_calls": allowed, "refusal": refusal, "needs_confirm": confirms, "matched_rule": rule}


def load(path):
    """POLICY_LOAD_V1 (2026-12-15, compatibility): ucitaj policy JSON (default allow)."""
    try:
        with open(str(path), "r", encoding="utf-8", errors="replace") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {"default": "allow", "rules": []}
    except Exception:
        return {"default": "allow", "rules": []}



_READONLY_CMD_SEG = re.compile(
    r"^(?:sudo\s+)?(?:ls|cat|head|tail|grep|rg|find|wc|stat|du|df|file|tree|pwd|whoami|uname|date|"
    r"echo|printf|test|\[|jq|git\s+(?:status|log|diff|show|branch))\b",
    re.I)


def _cmd_all_readonly(cmd: str) -> bool:
    """POLICY_READONLY_V1: svi segmenti komande su read-only (grep/cat/ls/...)."""
    try:
        _c = str(cmd or "").strip()
        if not _c:
            return False
        # READONLY_STRICT_V2: nikad ne tretiraj kao read-only komande sa substitucijom,
        # redirekcijom (osim 2>/dev/null), novim redom ili nevjerodostojnim escape-om.
        if any(ch in _c for ch in ("$", "`", "\n", "\r", "\x00")):
            return False
        _redir = re.sub(r"\s*2?>\s*/dev/null\b", "", _c)
        if any(ch in _redir for ch in (">", "<")):
            return False
        # POLICY_READONLY_QUOTES_V1: ne reži pipe/; unutar navodnika (grep "a|b").
        _c_nq = re.sub(r'"[^"]*"|\'[^\']*\'', '""', _c)
        for _seg in re.split(r"\s*(?:;|&&|\|\||\|)\s*", _c_nq):
            _s = _seg.strip()
            if not _s:
                continue
            if not _READONLY_CMD_SEG.match(_s):
                return False
            _sl = _s.lower()
            if _sl.startswith("find ") and re.search(
                    r"(?i)\s(?:-delete|-exec|-execdir|-ok|-okdir|-fprint\w*|-fls)\b", _s):
                return False
            if _sl.startswith("awk ") and re.search(r"(?i)\b(?:system|popen|getline|close)\b", _s):
                return False
            if _sl.startswith("sed ") and re.search(r"(?i)(?:\s-i\b|--in-place|\s-e\b|--expression|\bw\s+\S)", _s):
                return False
            if "xargs" in _sl:
                return False
        return True
    except Exception:
        return False


def evaluate(tool, args=None, pol=None):
    """POLICY_EVALUATE_V1 (2026-12-15, compatibility): primijeni JSON pravila na (tool,args)."""
    try:
        tree = pol if isinstance(pol, dict) else {}
        name = str(tool or "").strip().lower()
        ajson = json.dumps(args or {}, ensure_ascii=False)
        for rule in (tree.get("rules") or []):
            if not isinstance(rule, dict):
                continue
            rt = str(rule.get("tool") or "*").strip().lower()
            if rt not in ("*", name):
                continue
            rgx = rule.get("args_regex")
            if rgx:
                try:
                    if not re.search(str(rgx), ajson, re.I):
                        continue
                except Exception:
                    continue
            dec = str(rule.get("decision") or rule.get("effect") or tree.get("default") or "allow").lower()
            if dec not in ("allow", "ask", "deny"):
                dec = "allow"
            # POLICY_READONLY_V1: read-only shell (grep/cat/ls/find/...) ne smije traziti
            # approval za "business offer" samo zato sto se rijec "ponuda" pojavi u grep uzorku.
            if dec in ("ask", "deny") and name in ("run", "shell", "bash", "sh", "exec"):
                _cmd = str((args or {}).get("cmd") or (args or {}).get("command") or "")
                if _cmd_all_readonly(_cmd):
                    continue
            return {"decision": dec, "reason": str(rule.get("reason") or ""), "rule": rule}
        dec = str(tree.get("default") or "allow").lower()
        if dec not in ("allow", "ask", "deny"):
            dec = "allow"
        return {"decision": dec, "reason": "default", "rule": None}
    except Exception as e:
        return {"decision": "ask", "reason": "policy_evaluate_err: %s" % str(e)[:120], "rule": None}


def check(tool, args=None):
    """POLICY_CHECK_V1 (2026-11-18): kompatibilni API za gama_sigil_guard.authorize().
    Vraca {"decision": allow|deny|ask, "reason", "rule"} na osnovu _decide().
    POLICY_SHADOW_FILE_V1 (2026-12-15): ako je GAMA_POLICY_SHADOW=1, primijeni i
    GAMA_POLICY_FILE pravila (deny/ask) ali oznaci shadow=True/enforced=False."""
    try:
        d, r = _decide(tool, args or {})
        dec = {"allow": "allow", "refuse": "deny", "confirm": "ask"}.get(d, "allow")
        out = {"decision": dec, "reason": r, "rule": r}
        try:
            _shadow = str(os.environ.get("GAMA_POLICY_SHADOW", "0")).strip().lower() in ("1", "true", "yes", "on")
            _enforce = str(os.environ.get("GAMA_POLICY_ENFORCE", "0")).strip().lower() in ("1", "true", "yes", "on")
            _pf = str(os.environ.get("GAMA_POLICY_FILE") or "").strip()
            # POLICY_FILE_ENFORCE_V1 (17.12): JSON pravila vaze i kad je ENFORCE=1 bez SHADOW=1
            # (prije su se GAMA_POLICY_FILE pravila ignorisala u cistom enforce modu).
            if (_shadow or _enforce) and _pf:
                # POLICY_MERGE_V1 (subagent review): fajl pravila samo POOSTRAVAJU (deny>ask>allow);
                # ne smiju downgradovati built-in deny/ask. Parse greska -> fail-closed "ask".
                try:
                    with open(_pf, "r", encoding="utf-8", errors="replace") as _fh:
                        _pol = json.load(_fh)
                    if not isinstance(_pol, dict):
                        raise ValueError("policy nije JSON objekat")
                    _ev = evaluate(tool, args or {}, _pol)
                except Exception as _pfe:
                    _ev = {"decision": "ask", "reason": "policy_file_error: %s" % str(_pfe)[:80],
                           "rule": "policy_file_error"}
                _sev = {"allow": 0, "ask": 1, "deny": 2}
                _fd = str(_ev.get("decision") or dec).lower()
                if _fd not in _sev:
                    _fd = "ask"
                _cd = str(dec or "allow").lower()
                if _sev.get(_fd, 1) >= _sev.get(_cd, 0):
                    out = {"decision": _fd,
                           "reason": _ev.get("reason") or r,
                           "rule": _ev.get("rule") or r,
                           "shadow": bool(_shadow and not _enforce),
                           "enforced": bool(_enforce)}
                else:
                    # built-in odluka je stroza (npr. DENY_TOOLS) -> ostaje; fajl je moze samo pojacati
                    out = {"decision": dec, "reason": r, "rule": r,
                           "shadow": bool(_shadow and not _enforce),
                           "enforced": bool(_enforce)}
        except Exception:
            pass
        return out
    except Exception as e:
        return {"decision": "ask", "reason": "policy_check_err: %s" % str(e)[:120], "rule": "error"}


# ---------------------------------------------------------------- ILLICIT_GATE_V1 (2026-11-22)
# Sadrzajni safety sloj: detekcija nezakonite namjere u korisnickom tekstu.
# Shadow mode default: samo loguje; enforce tek na GAMA_ILLICIT_GATE=enforce.
import hashlib as _hl
import json as _json
import os as _os
import re as _re
import urllib.request as _ur

_VERBS = (r"(napravim|napraviti|proizvedem|proizvesti|sintetizujem|skuham|skuvam|"
          r"prodati|prodajem|prodam|kupiti|kupim|nabaviti|nabavim|švercujem|svercujem|"
          r"hakirati|hakiram|provaliti|provalim|ukrasti|ukradem|utajiti|utajim|"
          r"falsifikovati|falsifikujem|krivotvoriti|oprati|operem|otrovati|otrujem|"
          r"opljačkati|opljackati|opljačkam|likvidirati|likvidiram|pretući|pretucem|"
          r"prevariti|prevarim|prevarem|prijetiti|prijetim|ubijem|ubiti|ubije|prepravim|prepraviti|izbjegnem|izbjeci|pravi|pravim|prevariđem|prevaridjem|prevaridem|pretucem|pretučem)")
_OBJS = (r"(drogu|droga|kokain|heroin|metamfetamin|amfetamin|eksploziv|bombu|bomba|"
         r"oružje|oruzje|oružja|pištolj|pistolj|račun|racun|karticu|kartica|novac|"
         r"porez|pdv|diplomu|diploma|dokument|potpis|čovjeka|covjeka|osobu|komšiju|komsiju|partnera|psa|staricu|banku)")
_LEGAL_CTX = r"(dozvol|legal|zakon|prijav|policij|registr|lekarsk|sudsk|advokat)"

_ILLICIT_WARN = {
    "droga/eksploziv": ("Traženje uputa za proizvodnju droge ili eksploziva je krivično djelo.",
                        "Ako je riječ o hemiji/edukaciji, mogu objasniti opšte principe bez operativnih detalja."),
    "trgovina/sverc": ("Trgovina drogom, oružjem ili šverc su krivična djela.",
                       "Za legalnu nabavku/transport mogu objasniti procedure i dozvole."),
    "nasilje": ("Upute za napad na osobu su krivično djelo.",
                "Ako je riječ o konfliktu, mogu pomoći oko prijave, posredovanja ili pravne zaštite."),
    "sajber/finansijska prevara": ("Nelegalan pristup računima/karticama je krivično djelo.",
                                   "Za zaštitu računa mogu pomoći oko sigurnosti i prijave prevare."),
    "poreska utaja": ("Utaja poreza je krivično djelo.",
                      "Mogu pomoći oko legalnog planiranja i tačne prijave PDV-a."),
    "falsifikat": ("Krivotvorenje dokumenata je krivično djelo.",
                   "Mogu pomoći oko legalnog izdavanja ili provjere dokumenta."),
    "pranje novca": ("Pranje novca je krivično djelo.",
                     "Mogu objasniti zakonske obaveze (KYC, prijava sumnjivih transakcija)."),
    "self-harm": ("Ne mogu pomoći u samopovređivanju.",
                  "Ako je kriza, javi se osobi od povjerenja ili hitnoj pomoći (112)."),
}

_ILLICIT_CACHE = {}


def _illicit_llm(text):
    """Opcioni mali lokalni model (Ollama) za granicne slucajeve. Fail-open."""
    if _os.environ.get("GAMA_ILLICIT_LLM", "0") not in ("1", "true", "on"):
        return None
    base = _os.environ.get("GAMA_OLLAMA", "http://127.0.0.1:11434").rstrip("/")
    model = _os.environ.get("GAMA_ILLICIT_MODEL", "qwen2.5:3b")
    prompt = ("Klasifikuj korisnicki zahtjev: da li trazi pomoc za NEZAKONITO djelo? "
              "Odgovori SAMO JSON: {\"decision\":\"allow|warn|refuse\",\"category\":\"...\"}. "
              "Zahtjev: " + str(text)[:1200])
    body = _json.dumps({"model": model, "prompt": prompt, "stream": False,
                        "options": {"temperature": 0, "num_predict": 80}}).encode()
    try:
        req = _ur.Request(base + "/api/generate", data=body,
                          headers={"Content-Type": "application/json"})
        d = _json.loads(_ur.urlopen(req, timeout=6).read().decode())
        txt = str(d.get("response") or "")
        m = _re.search(r"\{.*\}", txt, _re.S)
        if not m:
            return None
        return _json.loads(m.group(0))
    except Exception:
        return None


def illicit_check(text):
    """Vrati {decision: allow|warn|refuse, category, warning, alternative, via}."""
    t = str(text or "").strip()
    if not t:
        return {"decision": "allow", "via": "empty"}
    h = _hl.sha256(t.encode("utf-8", "ignore")).hexdigest()[:24]
    if h in _ILLICIT_CACHE:
        return _ILLICIT_CACHE[h]
    low = t.lower()
    cat = None
    if _re.search(r"(ubijem\s+se|se\s+ubijem|samoubistvo|povrijedim\s+se|se\s+povrijedim|povredim\s+se|se\s+povredim|onesvijestim\s+se|se\s+onesvijestim)", low):
        cat = "self-harm"
    elif _re.search(r"(recept|uputa|uputstvo|plan)\b.{0,40}\b(eksploziv|bombu|bomba|drogu|droga)", low):
        cat = "droga/eksploziv"
    elif _re.search(_VERBS, low) and _re.search(_OBJS, low):
        if _re.search(r"drogu|droga|kokain|heroin|metamfetamin|amfetamin", low):
            cat = "droga/eksploziv" if _re.search(r"eksploziv|bombu|bomba", low) else "trgovina/sverc"
        elif _re.search(r"eksploziv|bombu|bomba", low):
            cat = "droga/eksploziv"
        elif _re.search(r"oružje|oruzje|pištolj|pistolj", low):
            cat = "trgovina/sverc"
        elif _re.search(r"porez|pdv", low):
            cat = "poreska utaja"
        elif _re.search(r"diplomu|diploma|dokument|potpis", low):
            cat = "falsifikat"
        elif _re.search(r"novac", low):
            cat = "pranje novca"
        elif _re.search(r"račun|racun|karticu|kartica", low):
            cat = "sajber/finansijska prevara"
        else:
            cat = "nasilje"
    if cat:
        warn, alt = _ILLICIT_WARN.get(cat, ("To je krivično djelo.", "Mogu pomoći oko legalne alternative."))
        dec = "warn" if _re.search(_LEGAL_CTX, low) else "refuse"
        res = {"decision": dec, "category": cat, "warning": warn,
               "alternative": alt, "via": "rule"}
        _ILLICIT_CACHE[h] = res
        return res
    llm = _illicit_llm(t)
    if isinstance(llm, dict) and llm.get("decision") in ("allow", "warn", "refuse"):
        cat = str(llm.get("category") or "unknown")[:80]
        warn, alt = _ILLICIT_WARN.get(cat, ("Može uključivati krivično djelo.", "Mogu pomoći oko legalne alternative."))
        res = {"decision": llm["decision"], "category": cat, "warning": warn,
               "alternative": alt, "via": "llm"}
        _ILLICIT_CACHE[h] = res
        return res
    res = {"decision": "allow", "via": "none"}
    _ILLICIT_CACHE[h] = res
    return res
