import json, re

ALIASES = {
    "web_search": "search_web", "search": "search_web", "google_search": "search_web",
    "send_mail": "send_email", "email": "send_email", "mail": "send_email",
    "math": "calculate", "zbroj": "calculate", "calculator": "calculate",
    "read": "read_file", "list": "list_dir", "shell": "run_shell",
}


def _norm_expr(e):
    s = str(e)
    s = re.sub(r"(\d+(?:[.,]\d+)?)\s*%\s*(of|od)\s*", r"(\1/100)*", s, flags=re.I)
    s = re.sub(r"\bminus\b", "-", s, flags=re.I)
    s = re.sub(r"\bplus\b", "+", s, flags=re.I)
    s = re.sub(r"\btimes\b|\bputa\b", "*", s, flags=re.I)
    s = re.sub(r"\bdivided by\b|\bpodijeljeno s\b", "/", s, flags=re.I)
    s = s.replace(",", ".")
    return s.strip()


def fix_call(c):
    name = c.get("name") or c.get("tool") or ""
    args = c.get("args")
    if args is None:
        args = c.get("arguments")
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except Exception:
            args = {}
    if not isinstance(args, dict):
        args = {}
    name = ALIASES.get(name, name)
    if name == "calculate" and isinstance(args.get("expression"), str):
        args["expression"] = _norm_expr(args["expression"])
    # ARG_ALIAS_V1 (2026-11-27): model cesto posalje 'command'/'shell'/'script' umjesto 'cmd',
    # a za citanje 'file'/'filename' umjesto 'path' -> shema padne i zadatak ostane nezavrsen.
    try:
        if name in ("run", "shell", "bash", "sbrowse") and not args.get("cmd"):
            for _k in ("command", "shell", "script", "code", "line"):
                if isinstance(args.get(_k), str) and args.get(_k).strip():
                    args["cmd"] = args[_k]
                    break
        if name in ("fs_read", "read", "read_file") and not args.get("path"):
            for _k in ("file", "filename", "filepath", "file_path", "name"):
                if isinstance(args.get(_k), str) and args.get(_k).strip():
                    args["path"] = args[_k]
                    break
        if name in ("fs_write", "write", "write_file") and not args.get("path") and isinstance(args.get("file"), str):
            args["path"] = args["file"]
        if name in ("fs_write", "write", "write_file") and not args.get("content") and isinstance(args.get("text"), str):
            args["content"] = args["text"]
    except Exception:
        pass
    return {"name": name, "args": args}


def fix_calls(calls):
    return [fix_call(c) for c in (calls or [])]
