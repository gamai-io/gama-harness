"""P0.1 deterministic tool gate for harness executor (risk + hc host/cmd)."""
import json, re

FLEET = {"dispecer","oracle","linux3","contabo","server","kuca","podrum","vast","tablet","gcp",
         "vastvm","moto","redroid","crusoe-cpu1","crusoe-smoke","gama-lab-fra","vmlab","lab","vastlab"}
ALIASES = {"dispečer":"dispecer","kuća":"kuca","lab":"gama-lab-fra","vastlab":"vastvm"}
CMD_OK = {"who","ping","size","windows","inventory","capabilities","screenshot","screenshot_b64",
          "shot_fast","shot_scaled","shot_region","som","ocr","ocr_fast","ocr_win","run","type","key","tap","scroll","drag",
          "see","camera","wait_app","open_smart","type_into","seq_smart","do_auto",
          "focus","activate","close","minimize","maximize","apps","find","findapp","find_region",
          "read_text","uiatree","uiact","smarttype","smartclick","do","open","shell","resize","status",
          "resursi","ask","skill","put","get","stat","job","chat","daemon"}
T1 = [r"\brm\s+-[a-z]*r[a-z]*f?\s+/(?=\s|$|[^a-zA-Z0-9])", r"\brm\s+-rf\s+/\*", r"\bmkfs(\.|\s)",
      r"\bdd\s+[^\n]*of=/dev/", r"\bkillall\b", r"\bpkill\s+-9\b", r"\bshutdown\b", r"\breboot\b",
      r"\bpoweroff\b", r"\bformat\s+[a-z]:", r"\bdiskpart\b", r"\bwipefs\b",
      r"\bdrop\s+(table|database)\b", r"\btruncate\s+table\b", r"\bdelete\s+from\b"]
T2 = [r"\brm\s+-rf\b", r"\brm\s+-r\b", r"\bchmod\s+777\b", r"\bchown\s+-R\b", r"\bdel\s+/[fsq]\b",
      r"\bremove-item\b[^\n]*-recurse", r"\breg\s+delete\b", r"\bgit\s+reset\s+--hard\b", r"\bgit\s+clean\s+-[a-z]*f"]

EXEC_TOOLS = {"run","shell","bash","exec","gama_script","gama_run","ssh","hc","hc_dispatch",
              "fleet","fleet_status","sandbox_shell","sql_write","delete_file","file_delete",
              "file_move","file_copy","install","deploy","subagent","fanout","fanout_smart"}

def _text(name, args):
    # AUDIT_FIX_V1: T1/T2 scan only executable payload, not every JSON field.
    n = str(name or "")
    if n not in EXEC_TOOLS:
        return ""
    a = args if isinstance(args, dict) else {}
    payload = a.get("cmd") or a.get("command") or a.get("query") or a.get("text") or a.get("script") or ""
    if not payload:
        try: payload = json.dumps(a, ensure_ascii=False, sort_keys=True)
        except Exception: payload = str(a)
    return (n + " " + str(payload)).lower()

def check(name, args):
    """Return {'blocked':bool,'reason':str,'args':dict}."""
    args = args if isinstance(args, dict) else {}
    text = _text(name, args)
    for pat in T1:
        if re.search(pat, text):
            return {"blocked": True, "reason": "T1", "args": args}
    for pat in T2:
        if re.search(pat, text):
            # APPROVAL_DESTRUCTIVE_V1 (2026-11-28): T2 NIJE zabranjeno, nego "trazi potvrdu".
            # Jedini izvor istine je args.confirm_destructive (nema ack fajla, nema side kanala).
            if bool(args.get("confirm_destructive")):
                _a2 = {k: v for k, v in args.items() if k != "confirm_destructive"}
                return {"blocked": False, "reason": "T2-confirmed", "args": _a2}
            return {"blocked": True, "reason": "T2", "needs_confirm": True, "args": args}
    if str(name) in ("fleet", "fleet_status", "hc_fleet", "flota"):
        a = dict(args)
        to = str(a.get("to") or a.get("host") or a.get("machine") or "").strip().lower()
        to = ALIASES.get(to, to)
        if to and to not in FLEET:
            return {"blocked": True, "reason": "HOST:%s" % to, "args": args}
        return {"blocked": False, "reason": "", "args": a}
    if str(name) in ("hc", "hc_dispatch"):
        a = dict(args)
        host = str(a.get("host") or a.get("machine") or a.get("node") or a.get("to") or "").strip().lower()
        host = ALIASES.get(host, host)
        cmd = str(a.get("cmd") or "").strip()
        low = cmd.lower()
        if low.startswith("otvori "): cmd = "run " + cmd[7:].strip()
        elif low.startswith("pokreni "): cmd = "run " + cmd[8:].strip()
        elif low in ("kalkulator", "calculator"): cmd = "run calc"
        if host not in FLEET:
            return {"blocked": True, "reason": "HOST:%s" % (host or "-"), "args": args}
        parts = cmd.split()
        tok = (parts or [""])[0].lower()
        if tok not in CMD_OK:
            return {"blocked": True, "reason": "CMD:%s" % (tok or "-"), "args": args}
        if tok in {"run","type","key","focus","activate","close","find","open","tap"} and len(parts) < 2:
            return {"blocked": True, "reason": "CMD_INCOMPLETE:%s" % tok, "args": args}
        a["host"] = host; a["cmd"] = cmd
        return {"blocked": False, "reason": "", "args": a}
    if str(name) in ("run", "ssh", "fanout", "fanout_smart", "fanout_all", "file_get", "file_put", "send_file"):
        a = dict(args)
        _hs = a.get("hosts") if isinstance(a.get("hosts"), list) else (a.get("machines") if isinstance(a.get("machines"), list) else [])
        _one = str(a.get("machine") or a.get("node") or a.get("host") or "").strip().lower()
        _one = ALIASES.get(_one, _one)
        _local = ("", "local", "localhost", "self", "here", "contabo", "harness", "127.0.0.1")
        for _h in ([_one] if _one else []) + [str(x).strip().lower() for x in _hs]:
            if _h and _h not in _local and _h not in FLEET:
                return {"blocked": True, "reason": "HOST:%s" % _h, "args": args}
        return {"blocked": False, "reason": "", "args": a}
    return {"blocked": False, "reason": "", "args": args}
