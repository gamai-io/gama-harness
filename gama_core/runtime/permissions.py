# -*- coding: utf-8 -*-
"""gama_permissions.py — PERMISSION_RULES_V1 (opencode/Codex-style glob rules).

Config (JSON, merged in order; precedence deny > ask > allow across all matches):
  /etc/gama/permissions.json
  ~/.gama/permissions.json
  <project>/.gama/permissions.json   (cwd and git root)
  $GAMA_PERMISSIONS_FILE (highest priority)
Format:
  {"rules": [
     {"action": "shell", "resource": "*", "effect": "ask"},
     {"action": "shell", "resource": "git status*", "effect": "allow"},
     {"action": "edit", "resource": "/tmp/gama_work/**", "effect": "allow"},
     {"action": "edit", "resource": "*", "effect": "deny"}
  ]}
Actions: shell, edit, read, webfetch, websearch, subagent, skill, mcp, tool, *.
Effects: allow | ask | deny.
Default when no rules match: allow unless GAMA_PERMISSIONS_DEFAULT=ask|deny.
Malformed existing rule file fails closed (ask-all), never silently ignored.
Resource supports * glob via fnmatch and optional re: prefix regex.
"""
import fnmatch
import json
import os
import re
import threading
import time

_LOCK = threading.Lock()
_CACHE = {"ts": 0.0, "sigs": tuple(), "rules": []}

_SHELL = {"shell", "run", "bash", "sh", "exec", "sandbox_shell", "gama_script", "ssh", "run_program",
          "process", "pty", "terminal", "cmd"}
_EDIT = {"fs_write", "fs_edit", "multi_file_edit", "apply_patch", "file_put", "write_file", "write",
         "edit", "str_replace", "delete_file", "file_move", "file_copy", "fs_delete", "fs_move",
         "fs_copy", "make_doc", "make_pdf", "make_xlsx", "docs_gen", "doc", "pdf_ops", "office_edit",
         "pptx_create", "xlsx", "mail", "mail_draft", "wa_send", "wa_send_file", "send_file", "ponuda",
         "docx_template", "pdf_forms"}
_READ = {"fs_read", "read_file", "fs_grep", "grep", "fs_glob", "glob", "read_range", "pdf_read",
         "xlsx_read", "changes", "repomap", "code_map", "session_recall", "git", "lsp_diagnostics",
         "lsp_definition", "lsp_references", "lsp_symbols", "lsp_overview", "lsp_hover"}
_WEB = {"web_fetch", "web_search", "browser", "sbrowse", "cdp", "research"}
_SUB = {"subagent", "subagent_batch", "subagent_bg", "subagent_cancel", "subagent_status", "swarm", "swarm_fast", "dag", "fanout_smart",
        "fanout_all", "crew", "director", "sister", "pool", "motor", "orchestrate"}
_SKILL = {"skill", "skill_load"}


_TOOL_ALIASES = {
    "read": "fs_read", "read_file": "fs_read", "readfile": "fs_read", "cat": "fs_read",
    "write": "fs_write", "write_file": "fs_write", "file_put": "fs_write",
    "edit": "fs_edit", "str_replace": "fs_edit", "multiedit": "fs_edit",
    "delete_file": "fs_delete", "file_delete": "fs_delete",
    "bash": "shell", "sh": "shell", "execute": "exec", "gamashell": "shell",
    "gama_shell": "shell", "super_sh": "shell", "gama-super_sh": "shell", "gama-super_shell": "shell",
    "gama-local_bash": "run", "gama_local_bash": "run", "gama-local-run": "run", "gama_run": "run",
    "read_file": "fs_read", "gama-local_read": "fs_read", "gama_local_read": "fs_read",
    "gama-local_write": "fs_write", "gama_local_write": "fs_write",
    "gama-local_edit": "fs_edit", "gama_local_edit": "fs_edit",
    "gama-local_grep": "fs_grep", "gama_local_grep": "fs_grep",
    "gama-local_glob": "fs_glob", "gama_local_glob": "fs_glob",
    "gama-local_list": "file_list", "gama_local_list": "file_list",
    "list": "file_list", "ls": "file_list", "list_dir": "file_list",
    "grep": "fs_grep", "glob": "fs_glob",
    "webfetch": "web_fetch", "web_fetch": "web_fetch", "websearch": "web_search", "web_search": "web_search",
    "task": "subagent", "gama-super_agent": "subagent", "gama_super_agent": "subagent",
    "todowrite": "todo_write",
}


def _norm_tool(name):
    try:
        n = str(name or "").strip().lower()
        return _TOOL_ALIASES.get(n, n)
    except Exception:
        return ""


def action_for_tool(tool):
    n = _norm_tool(tool)
    if n in _SHELL:
        return "shell"
    if n in _EDIT:
        return "edit"
    if n in _READ:
        return "read"
    if n in _WEB:
        return "websearch" if n in ("web_search",) else "webfetch"
    if n in _SUB:
        return "subagent"
    if n in _SKILL:
        return "skill"
    if n.startswith(("mcp__", "plugin__", "mcp_", "harness_")):
        return "mcp"
    return "tool"


def _resources_for_tool(tool, args):
    """Return ALL resources from the tool (multi-path edit/move/copy are all checked)."""
    a = args if isinstance(args, dict) else {}
    act = action_for_tool(tool)
    out = []
    def _add(v):
        if isinstance(v, str) and v.strip() and v.strip() not in out:
            out.append(v.strip())
    if act == "shell":
        _add(a.get("cmd") or a.get("command") or a.get("script") or a.get("code") or "")
    elif act in ("edit", "read"):
        if action_for_tool(tool) == "edit" and str(tool or "") in ("apply_patch", "patch", "multi_file_edit"):
            _ptxt = "\n".join(str(a.get(k) or "") for k in ("patch", "input", "diff", "text"))
            import re as _re_ap
            for _m in _re_ap.finditer(r"(?m)^\*\*\* (?:Update|Add|Delete) File:\s*(.+?)\s*$", _ptxt):
                _add(_m.group(1))
            for _m in _re_ap.finditer(r"(?m)^(?:\+\+\+ b/|--- a/)\s*(.+?)\s*$", _ptxt):
                _add(_m.group(1))
            _add(a.get("repo") or a.get("cwd") or "")
        for k in ("path", "file", "filePath", "pattern", "src", "dst", "src_path", "dst_path", "name", "to", "from"):
            _add(a.get(k))
        for k in ("files", "paths"):
            v = a.get(k)
            if isinstance(v, (list, tuple)):
                for it in v:
                    if isinstance(it, str):
                        _add(it)
                    elif isinstance(it, dict):
                        for kk in ("path", "file", "filePath", "from", "to", "src", "dst"):
                            _add(it.get(kk))
        v = a.get("edits")
        if isinstance(v, (list, tuple)):
            for it in v:
                if isinstance(it, dict):
                    for kk in ("path", "file", "filePath"):
                        _add(it.get(kk))
    elif act in ("webfetch", "websearch"):
        _add(a.get("url") or a.get("query") or a.get("q") or a.get("text") or "")
        for k in ("urls",):
            v = a.get(k)
            if isinstance(v, (list, tuple)):
                for it in v:
                    _add(it)
    elif act == "subagent":
        _add(a.get("task") or a.get("agent") or a.get("kind") or "")
    elif act == "skill":
        _add(a.get("name") or a.get("query") or "")
    if not out:
        try:
            out.append(json.dumps(a, ensure_ascii=False, sort_keys=True)[:300])
        except Exception:
            out.append("")
    return out


def _resource_for_tool(tool, args):
    return _resources_for_tool(tool, args)[0]


def _config_files():
    out = []
    try:
        out.append("/etc/gama/permissions.json")
        home = os.path.expanduser("~")
        out.append(os.path.join(home, ".gama", "permissions.json"))
        cwd = os.path.abspath(os.getcwd())
        out.append(os.path.join(cwd, ".gama", "permissions.json"))
        try:
            import subprocess
            r = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=cwd,
                               capture_output=True, text=True, timeout=2)
            root = (r.stdout or "").strip().splitlines()
            if r.returncode == 0 and root:
                out.append(os.path.join(root[-1].strip(), ".gama", "permissions.json"))
        except Exception:
            pass
        envf = os.environ.get("GAMA_PERMISSIONS_FILE") or ""
        for f in str(envf).split(":"):
            if f.strip():
                out.append(f.strip())
    except Exception:
        pass
    # dedup preserving order
    return list(dict.fromkeys(out))


def _scope_of_file(path):
    """PERM_RULE_SCOPE_V1: classify rule source file as project/global/all."""
    try:
        rp = os.path.realpath(str(path or ""))
        gfile = os.path.realpath(os.path.join(os.path.expanduser("~"), ".gama", "permissions.json"))
        pfile = os.path.realpath(os.path.join(os.path.abspath(os.getcwd()), ".gama", "permissions.json"))
        if rp == pfile:
            return "project"
        if rp == gfile:
            return "global"
    except Exception:
        pass
    return "all"


def _normalize_rule(raw, source=""):
    if not isinstance(raw, dict):
        return None
    act = str(raw.get("action") or "*").strip().lower()
    res = str(raw.get("resource") or raw.get("pattern") or "*").strip() or "*"
    eff = str(raw.get("effect") or raw.get("permission") or raw.get("decision") or "allow").strip().lower()
    if eff in ("ask", "approve", "prompt"):
        eff = "ask"
    elif eff in ("deny", "block", "forbid"):
        eff = "deny"
    elif eff in ("allow", "ok", "permit"):
        eff = "allow"
    else:
        return None
    if act not in ("*", "tool", "shell", "edit", "read", "webfetch", "websearch", "subagent", "skill", "mcp"):
        return None
    return {"action": act, "resource": res, "effect": eff, "source": str(source or "")}


def _load_rules():
    files = _config_files()
    sigs = []
    for f in files:
        try:
            st = os.stat(f)
            sigs.append((f, st.st_mtime_ns, st.st_size))
        except Exception:
            pass
    sig_t = tuple(sigs)
    now = time.time()
    with _LOCK:
        if _CACHE["sigs"] == sig_t and (now - _CACHE["ts"]) < 5.0:
            return list(_CACHE["rules"])
        rules = []
        for f in files:
            if not os.path.isfile(f):
                continue
            try:
                with open(f, "r", encoding="utf-8", errors="replace") as fh:
                    data = json.load(fh)
                if isinstance(data, dict):
                    raw = data.get("rules")
                    if not isinstance(raw, list):
                        # opencode-ish per-action map: {"shell": {"*": "ask", "git *": "allow"}}
                        raw = []
                        for act, mp in data.items():
                            if act in ("action", "resource", "effect", "rules") or not isinstance(mp, dict):
                                continue
                            if act not in ("shell", "edit", "read", "webfetch", "websearch", "subagent", "skill", "mcp", "tool"):
                                continue
                            for pat, eff in mp.items():
                                if isinstance(eff, str):
                                    raw.append({"action": act, "resource": pat, "effect": eff})
                                elif isinstance(eff, dict):
                                    raw.append({"action": act, "resource": pat,
                                                "effect": eff.get("effect") or eff.get("permission") or "allow"})
                elif isinstance(data, list):
                    raw = data
                else:
                    raw = []
                for item in raw:
                    nr = _normalize_rule(item, f)
                    if nr:
                        nr["scope"] = _scope_of_file(f)
                        rules.append(nr)
            except Exception as _pe:
                # PERM_PARSE_FAIL_CLOSED_V1: a broken rule file must not silently drop its deny rules.
                rules.append({"action": "*", "resource": "*", "effect": "ask",
                              "source": f, "parse_error": str(_pe)[:120]})
                continue
        _CACHE.update({"ts": now, "sigs": sig_t, "rules": rules})
        return list(rules)


def _path_norm(v):
    try:
        return os.path.realpath(os.path.abspath(os.path.normpath(os.path.expanduser(str(v or "")))))
    except Exception:
        return str(v or "")


def _path_glob_match(pattern, resource):
    """Glob za putanje: * i ? NE prelaze '/', ** prelazi; normalizuje .. i ~."""
    try:
        p = _path_norm(pattern)
        r = _path_norm(resource)
        i, n = 0, len(p)
        out = ["^"]
        while i < n:
            c = p[i]
            if c == "*":
                if i + 1 < n and p[i + 1] == "*":
                    i += 2
                    if i < n and p[i] == "/":
                        out.append("(?:.*/)?")
                        i += 1
                    else:
                        out.append(".*")
                    continue
                out.append("[^/]*")
            elif c == "?":
                out.append("[^/]")
            else:
                out.append(re.escape(c))
            i += 1
        out.append("$")
        return bool(re.match("".join(out), r))
    except Exception:
        return False


def _match(pattern, resource):
    try:
        p = str(pattern or "*")
        r = str(resource or "")
        if p.startswith("re:"):
            return bool(re.search(p[3:], r, re.I))
        # PATH_GLOB_SAFE_V1: putanje se normalizuju (.. , ~) i * ne prelazi '/'.
        if p.startswith(("/", "~", "./", "../")) or (r.startswith(("/", "~")) and "/" in p and "://" not in p):
            return _path_glob_match(p, r)
        if fnmatch.fnmatchcase(r, p):
            return True
        # path glob ** convenience: also try basename/absolute equality
        if p.endswith("/**") and r.startswith(p[:-3].rstrip("/") + "/"):
            return True
        return False
    except Exception:
        return False


def _shell_segments(cmd):
    """PERM_SHELL_SPLIT_V1: split top-level shell operators outside quotes; backticks/$() force extra check."""
    s = str(cmd or "")
    segs, cur = [], []
    i, n = 0, len(s)
    quote = None
    while i < n:
        ch = s[i]
        if quote:
            cur.append(ch)
            if ch == "\\" and i + 1 < n:
                i += 1; cur.append(s[i])
            elif ch == quote:
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch; cur.append(ch); i += 1; continue
        if ch == "\\" and i + 1 < n:
            cur.append(ch); i += 1; cur.append(s[i]); i += 1; continue
        if ch in ";|&\n":
            seg = "".join(cur).strip()
            if seg:
                segs.append(seg)
            cur = []
            while i < n and s[i] in ";|&\n":
                i += 1
            continue
        cur.append(ch); i += 1
    seg = "".join(cur).strip()
    if seg:
        segs.append(seg)
    return segs or [s.strip()]


def _rules_effect(rules, act, resource):
    matches = []
    for rule in rules:
        if rule["action"] not in ("*", act) and not (rule["action"] == "tool" and act == "tool"):
            continue
        if _match(rule["resource"], resource):
            matches.append(rule)
    if not matches:
        return None, None
    rank = {"allow": 0, "ask": 1, "deny": 2}
    worst = matches[0]
    for r in matches[1:]:
        if rank.get(r["effect"], 1) > rank.get(worst["effect"], 1):
            worst = r
    return worst["effect"], worst


def check(tool, args=None, sid="", context=None):
    """Return {effect, action, resource, rule, rules_loaded}. Precedence deny > ask > allow; shell cmds split."""
    try:
        act = action_for_tool(tool)
        resources = _resources_for_tool(tool, args)
        rules = _load_rules()
        _rank = {"allow": 0, "ask": 1, "deny": 2}
        default_eff = str(os.environ.get("GAMA_PERMISSIONS_DEFAULT", "allow") or "allow").strip().lower()
        if default_eff not in ("allow", "ask", "deny"):
            default_eff = "allow"
        worst = None
        for res in resources:
            parts = _shell_segments(res) if act == "shell" else [res]
            multi = len(parts) > 1
            for part in parts:
                eff, matched = _rules_effect(rules, act, part)
                if eff is None:
                    # multi-command shell: an allow rule for one part must not cover unmatched parts
                    eff = "ask" if ((multi or bool(re.search(r"(\$\(|`|\$\{|\$\(|<\(|>\(|(?:^|[^0-9&])[<>])", part))) and rules) else default_eff
                # PERM_SHELL_SUBST_V1: command substitution/redirection requires explicit confirmation
                if act == "shell" and eff != "deny" and re.search(r"(\$\(|`|\$\{|<\(|>\(|(?:^|[^0-9&])[<>])", part):
                    eff = "ask"
                cand = {"effect": eff, "action": act, "resource": part[:300],
                        "rule": dict(matched) if matched else None, "rules_loaded": len(rules)}
                if worst is None or _rank.get(eff, 1) > _rank.get(worst.get("effect"), 1):
                    worst = cand
        return worst or {"effect": default_eff, "action": act, "resource": "", "rule": None,
                         "rules_loaded": len(rules)}
    except Exception as e:
        return {"effect": "ask", "action": "tool", "resource": "", "rule": None,
                "rules_loaded": 0, "err": str(e)[:120]}


def rules_snapshot():
    try:
        return {"files": _config_files(), "rules": _load_rules()}
    except Exception as e:
        return {"files": [], "rules": [], "err": str(e)[:120]}


def _open_perm_dir(path, create=True):
    """PERM_SYMLINK_SAFE_V1: open <base>/<sub> dir with O_NOFOLLOW; return (fd, filename, path)."""
    d = os.path.dirname(os.path.abspath(path))
    base = os.path.dirname(d) or os.sep
    sub = os.path.basename(d)
    fname = os.path.basename(path)
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    base_fd = os.open(base, flags)
    try:
        if create:
            try:
                os.mkdir(sub, 0o700, dir_fd=base_fd)
            except FileExistsError:
                pass
        dir_fd = os.open(sub, flags, dir_fd=base_fd)
    finally:
        try:
            os.close(base_fd)
        except Exception:
            pass
    return dir_fd, fname, path


def _read_rules_file(dir_fd, fname):
    """Read JSON rules file relative to dir_fd; O_NOFOLLOW rejects symlinked file."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(fname, flags, dir_fd=dir_fd)
    except FileNotFoundError:
        return {}
    with os.fdopen(fd, "r", encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except Exception:
            return {}
    return data if isinstance(data, dict) else {}


def _write_rules_file(dir_fd, fname, data):
    """Atomic dirfd-relative write with O_NOFOLLOW temp file, fsync and replace."""
    tmp = "%s.tmp.%d.%d" % (fname, os.getpid(), threading.get_ident())
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(tmp, flags, 0o600, dir_fd=dir_fd)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1)
            try:
                fh.flush()
                os.fsync(fh.fileno())
            except Exception:
                pass
        os.replace(tmp, fname, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
        try:
            os.chmod(fname, 0o600, dir_fd=dir_fd)
        except Exception:
            pass
    except Exception:
        try:
            os.unlink(tmp, dir_fd=dir_fd)
        except Exception:
            pass
        raise


def add_rule(action, resource, effect, scope="project"):
    """Persist a rule in ~/.gama/permissions.json or <cwd>/.gama/permissions.json (atomic)."""
    dir_fd = None
    try:
        act = str(action or "tool").strip().lower()
        res = str(resource or "*").strip() or "*"
        eff = str(effect or "ask").strip().lower()
        if eff not in ("allow", "ask", "deny"):
            return {"ok": False, "err": "effect mora biti allow|ask|deny"}
        sc = str(scope or "project").strip().lower()
        if sc == "global":
            path = os.path.join(os.path.expanduser("~"), ".gama", "permissions.json")
        else:
            path = os.path.join(os.path.abspath(os.getcwd()), ".gama", "permissions.json")
        dir_fd, fname, _p = _open_perm_dir(path, create=True)
        data = _read_rules_file(dir_fd, fname)
        rules = data.get("rules") if isinstance(data.get("rules"), list) else []
        nr = {"action": act, "resource": res, "effect": eff}
        rules.append(nr)
        data["rules"] = rules
        _write_rules_file(dir_fd, fname, data)
        return {"ok": True, "path": path, "rule": nr}
    except Exception as e:
        return {"ok": False, "err": str(e)[:160]}
    finally:
        if dir_fd is not None:
            try:
                os.close(dir_fd)
            except Exception:
                pass


def remove_rule(action, resource, scope="project"):
    try:
        sc = str(scope or "project").strip().lower()
        if sc == "all":
            files = _config_files()
        elif sc == "global":
            files = [os.path.join(os.path.expanduser("~"), ".gama", "permissions.json")]
        else:
            files = [os.path.join(os.path.abspath(os.getcwd()), ".gama", "permissions.json")]
        removed = 0
        for path in files:
            dir_fd = None
            try:
                if not os.path.exists(path) or os.path.islink(path):
                    continue
                dir_fd, fname, _p = _open_perm_dir(path, create=False)
                data = _read_rules_file(dir_fd, fname)
                rules = data.get("rules") if isinstance(data.get("rules"), list) else []
                keep = []
                for it in rules:
                    if isinstance(it, dict) and str(it.get("action") or "*") == str(action or "*") and str(it.get("resource") or "") == str(resource or ""):
                        removed += 1
                    else:
                        keep.append(it)
                if len(keep) != len(rules):
                    data["rules"] = keep
                    _write_rules_file(dir_fd, fname, data)
            except Exception:
                continue
            finally:
                if dir_fd is not None:
                    try:
                        os.close(dir_fd)
                    except Exception:
                        pass
        return {"ok": True, "removed": removed}
    except Exception as e:
        return {"ok": False, "err": str(e)[:160]}
