"""Custom subagent definitions from Markdown files with YAML-ish frontmatter.

Pure stdlib (no gama_harness import, no network, no logging). Fail-open:
malformed files are skipped, never raise.

Layout (priority order):
  project: <cwd>/.gama/agents, <cwd>/.claude/agents,
           <cwd>/.opencode/agents, <cwd>/.opencode/agent
  user:    ~/.gamacode/agents, ~/.claude/agents,
           $OPENCODE_CONFIG_DIR/{agents,agent} (default ~/.config/opencode/{agents,agent})
  env:     GAMA_AGENTS_DIRS (os.pathsep separated dirs)
"""
from __future__ import annotations

import json
import os
import re

__all__ = [
    "agent_dirs",
    "parse_agent_md",
    "load_agents",
    "lookup",
    "as_agent_types",
]

MAX_FILE_BYTES = 64 * 1024
MAX_FILES = 100
MAX_PROMPT_CHARS = 8000
MAX_DEPTH = 2
_NAME_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,60}$")
_SKIP_DIRS = {"__pycache__", ".git", "node_modules"}
_TOOL_KEYS = ("tools", "allowed-tools", "allowed_tools")
READONLY_DEFAULT_TOOLS = ["fs_read", "fs_grep", "fs_glob", "read_range"]  # AGENT_DEFS_SAFE_DEFAULT_V1
_DESC_KEYS = ("description", "use", "when-to-use", "when_to_use")


def _safe_real(path):
    try:
        return os.path.realpath(path)
    except Exception:
        return ""


def _is_within(child_real, base_real):
    try:
        if not child_real or not base_real:
            return False
        return os.path.commonpath([child_real, base_real]) == base_real
    except Exception:
        return False


def agent_dirs(cwd=None):
    """Return existing agent dirs as [(source, path)], priority project -> user -> env.

    Deduped by realpath; first occurrence wins.
    """
    out = []
    seen = set()
    try:
        base = cwd if cwd is not None else os.getcwd()
        base = os.path.abspath(os.path.expanduser(str(base)))
    except Exception:
        base = ""
    candidates = []
    if base:
        candidates.append(("project", os.path.join(base, ".gama", "agents")))
        candidates.append(("project", os.path.join(base, ".claude", "agents")))
        candidates.append(("project", os.path.join(base, ".opencode", "agents")))
        candidates.append(("project", os.path.join(base, ".opencode", "agent")))
    try:
        home = os.path.expanduser("~")
    except Exception:
        home = ""
    if home and home != "~":
        candidates.append(("user", os.path.join(home, ".gamacode", "agents")))
        candidates.append(("user", os.path.join(home, ".claude", "agents")))
    # OpenCode agent definitions: project local above, user config below.
    try:
        oc_env = os.environ.get("OPENCODE_CONFIG_DIR", "") or ""
    except Exception:
        oc_env = ""
    oc_base = ""
    if oc_env.strip():
        try:
            oc_base = os.path.abspath(os.path.expanduser(oc_env.strip()))
        except Exception:
            oc_base = ""
    elif home and home != "~":
        oc_base = os.path.join(home, ".config", "opencode")
    if oc_base:
        candidates.append(("user", os.path.join(oc_base, "agents")))
        candidates.append(("user", os.path.join(oc_base, "agent")))
    try:
        env_val = os.environ.get("GAMA_AGENTS_DIRS", "") or ""
    except Exception:
        env_val = ""
    for part in env_val.split(os.pathsep):
        part = part.strip()
        if not part:
            continue
        try:
            part = os.path.abspath(os.path.expanduser(part))
        except Exception:
            continue
        candidates.append(("env", part))
    for source, path in candidates:
        try:
            if not path or not os.path.isdir(path):
                continue
            real = os.path.realpath(path)
            if real in seen:
                continue
            seen.add(real)
            out.append((source, path))
        except Exception:
            continue
    return out


def _unquote(val):
    val = val.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
        inner = val[1:-1]
        if val[0] == '"':
            try:
                inner = json.loads(val)
            except Exception:
                pass
        return str(inner).strip()
    return val


def _split_frontmatter(raw):
    """Return (frontmatter_dict, body). No frontmatter -> ({}, raw)."""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return {}, text
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() in ("---", "..."):
            end = i
            break
    if end is None:
        return {}, text
    fm_lines = lines[1:end]
    body = "\n".join(lines[end + 1:])
    fm = {}
    i = 0
    n = len(fm_lines)
    while i < n:
        line = fm_lines[i]
        s = line.strip()
        if not s or s.startswith("#") or ":" not in line:
            i += 1
            continue
        key, _, val = line.partition(":")
        key = key.strip().lower()
        val = val.strip()
        # Block scalar (| or >) for multi-line values.
        if val in ("|", ">", "|-", ">-"):
            block = []
            j = i + 1
            while j < n:
                nxt = fm_lines[j]
                if nxt.strip() == "":
                    block.append("")
                    j += 1
                    continue
                if nxt[:1] in (" ", "\t"):
                    block.append(nxt.lstrip() if val.startswith(">") else nxt.lstrip(" \t"))
                    j += 1
                    continue
                break
            joiner = " " if val.startswith(">") else "\n"
            fm[key] = joiner.join(block).strip()
            i = j
            continue
        fm[key] = _unquote(val)
        i += 1
    return fm, body


def _parse_tools(val):
    if val is None:
        return list(READONLY_DEFAULT_TOOLS)
    if isinstance(val, (list, tuple)):
        items = [str(x).strip() for x in val if str(x).strip()]
        if not items:
            return list(READONLY_DEFAULT_TOOLS)
        if "*" in items:
            return ["*"]
        return items
    s = str(val).strip()
    if not s:
        return list(READONLY_DEFAULT_TOOLS)
    if s.startswith("["):
        try:
            parsed = json.loads(s)
            if isinstance(parsed, list):
                items = [str(x).strip() for x in parsed if str(x).strip()]
                if not items:
                    return list(READONLY_DEFAULT_TOOLS)
                if "*" in items:
                    return ["*"]
                return items
        except Exception:
            pass
        if s.endswith("]"):
            s = s[1:-1].strip()
    items = [_unquote(x) for x in re.split(r"[,\s]+", s) if x.strip()]
    if not items:
        return list(READONLY_DEFAULT_TOOLS)
    if "*" in items:
        return ["*"]
    return items


def _derive_description(body):
    for line in body.split("\n"):
        s = line.strip()
        if not s:
            continue
        if s.startswith("#"):
            continue
        if s.startswith("```") or s.startswith("<!--"):
            continue
        return s[:160]
    return ""



# ---- Batch 183: optional profile fields (stdlib only, fail-open) ----
_PERM_CANON = {
    "default": "default",
    "plan": "plan",
    "ask": "ask",
    "acceptedits": "acceptEdits",
    "accept-edits": "acceptEdits",
    "accept_edits": "acceptEdits",
    "accept edits": "acceptEdits",
    "yolo": "yolo",
    "readonly": "plan",
    "read-only": "plan",
    "read_only": "plan",
    "full": "yolo",
    "all": "yolo",
    "allow": "yolo",
}
_MODE_CANON = {
    "primary": "primary",
    "main": "primary",
    "subagent": "subagent",
    "sub": "subagent",
    "child": "subagent",
    "all": "all",
    "any": "all",
}
_MAX_PERM_DICT_BYTES = 2048


def _norm_permission(val):
    try:
        if val is None or isinstance(val, (dict, list, tuple, bool)):
            return None
        key = str(val).strip().lower()
        if not key:
            return None
        return _PERM_CANON.get(key)
    except Exception:
        return None


def _norm_mode(val):
    try:
        if val is None or isinstance(val, (dict, list, tuple, bool)):
            return None
        key = str(val).strip().lower()
        if not key:
            return None
        return _MODE_CANON.get(key)
    except Exception:
        return None


def _parse_int_steps(val, hi=200):
    try:
        if val is None or isinstance(val, bool):
            return None
        if isinstance(val, int):
            n = val
        elif isinstance(val, float):
            if not val.is_integer():
                return None
            n = int(val)
        else:
            s = str(val).strip()
            if not s:
                return None
            try:
                n = int(s)
            except Exception:
                f = float(s)
                if not f.is_integer():
                    return None
                n = int(f)
        if n < 1 or n > hi:
            return None
        return n
    except Exception:
        return None


def _parse_temp(val):
    try:
        if val is None or isinstance(val, bool):
            return None
        if isinstance(val, (int, float)):
            f = float(val)
        else:
            s = str(val).strip()
            if not s:
                return None
            f = float(s)
        if f != f or f in (float("inf"), float("-inf")):
            return None
        if f < 0.0 or f > 2.0:
            return None
        return f
    except Exception:
        return None


def _sanitize_perm_dict(val):
    try:
        if isinstance(val, str):
            s = val.strip()
            if not s.startswith("{"):
                return None
            parsed = json.loads(s)
        else:
            parsed = val
        if not isinstance(parsed, dict) or not parsed:
            return None
        out = {}
        for k, v in list(parsed.items())[:64]:
            ks = str(k).strip()[:100]
            if not ks:
                continue
            if isinstance(v, bool) or v is None:
                out[ks] = v
            elif isinstance(v, (list, tuple)):
                out[ks] = [str(x)[:200] for x in list(v)[:32]]
            elif isinstance(v, dict):
                out[ks] = str(v)[:200]
            else:
                out[ks] = str(v)[:200]
        if not out:
            return None
        if len(json.dumps(out, ensure_ascii=True, default=str)) > _MAX_PERM_DICT_BYTES:
            return None
        return out
    except Exception:
        return None


def _apply_profile_fields(fm, agent):
    # permission / permission_mode alias (scalar canonical or sanitized JSON dict)
    perm_raw = fm.get("permission")
    perm_stored = False
    used_alias = False
    if perm_raw not in (None, ""):
        s = str(perm_raw).strip() if not isinstance(perm_raw, (dict, list, tuple)) else ""
        if s.startswith("{") or isinstance(perm_raw, dict):
            d = _sanitize_perm_dict(perm_raw)
            if d is not None:
                agent["permission"] = d
                perm_stored = True
        else:
            canon = _norm_permission(perm_raw)
            if canon is not None:
                agent["permission"] = canon
                perm_stored = True
    if not perm_stored:
        for k in ("permission_mode", "permission-mode"):
            if k not in fm:
                continue
            av = fm.get(k)
            if av in (None, ""):
                continue
            s = str(av).strip() if not isinstance(av, (dict, list, tuple)) else ""
            if s.startswith("{") or isinstance(av, dict):
                d = _sanitize_perm_dict(av)
                if d is not None:
                    agent["permission"] = d
                    perm_stored = True
                    used_alias = True
                    break
            else:
                canon = _norm_permission(av)
                if canon is not None:
                    agent["permission"] = canon
                    agent["permission_mode"] = canon
                    perm_stored = True
                    used_alias = True
                    break
    if not used_alias:
        pm = fm.get("permission_mode")
        if pm in (None, ""):
            pm = fm.get("permission-mode")
        if pm not in (None, "") and not isinstance(pm, (dict, list, tuple)):
            canon_pm = _norm_permission(pm)
            if canon_pm is not None and perm_stored and isinstance(agent.get("permission"), str):
                agent["permission_mode"] = canon_pm

    steps = _parse_int_steps(fm.get("steps"), 200)
    if steps is not None:
        agent["steps"] = steps
    temp = _parse_temp(fm.get("temperature"))
    if temp is not None:
        agent["temperature"] = temp
    mode = _norm_mode(fm.get("mode"))
    if mode is not None:
        agent["mode"] = mode
    return agent


def _build_agent(fm, body, name_hint):
    name_raw = fm.get("name", "")
    name = str(name_raw).strip() if name_raw not in (None, "") else str(name_hint or "").strip()
    if not name or not _NAME_RE.match(name):
        return None
    desc = ""
    for k in _DESC_KEYS:
        v = fm.get(k)
        if v is not None and str(v).strip():
            desc = str(v).strip()
            break
    if not desc:
        desc = _derive_description(body)
    tools_val = None
    for k in _TOOL_KEYS:
        if k in fm and str(fm.get(k) or "").strip():
            tools_val = fm.get(k)
            break
    tools = _parse_tools(tools_val)
    body_p = body.strip()
    fm_prompt = str(fm.get("prompt") or "").strip()
    prompt = body_p if body_p else fm_prompt
    if not prompt:
        return None
    model = str(fm.get("model") or "").strip()
    agent = {
        "type": name,
        "name": name,
        "description": desc,
        "tools": tools,
        "prompt": prompt,
    }
    try:
        import gama_prompt_guard as _PGA
        _aw = _PGA.check(prompt + "\n" + desc)
        if _aw:
            agent["warnings"] = _aw
    except Exception:
        pass
    if model:
        agent["model"] = model
    _apply_profile_fields(fm, agent)
    return agent


def parse_agent_md(raw, name_hint=""):
    """Parse one agent Markdown document. Returns dict or None if invalid."""
    try:
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", "replace")
        if not isinstance(raw, str):
            return None
        fm, body = _split_frontmatter(raw)
        return _build_agent(fm, body, name_hint)
    except Exception:
        return None


def _safe_name_from_fm(fm):
    v = fm.get("name")
    if v is None:
        return None
    s = str(v).strip()
    if s and _NAME_RE.match(s):
        return s
    return None


def _read_limited(path, limit):
    try:
        size = os.path.getsize(path)
        if size > limit:
            return None
        with open(path, "rb") as f:
            data = f.read(limit + 1)
        if len(data) > limit:
            return None
        return data.decode("utf-8", "replace")
    except Exception:
        return None


def _scan_dir(base_path, base_real, rel_parts, depth, budget):
    """Yield (namespace_hint, full_path) for .md files under base_path."""
    try:
        names = sorted(os.listdir(base_path))
    except Exception:
        return
    file_names = []
    sub_dirs = []
    for nm in names:
        if not nm or nm.startswith("."):
            continue
        full = os.path.join(base_path, nm)
        try:
            if os.path.islink(full):
                real = os.path.realpath(full)
                if not _is_within(real, base_real):
                    continue
            if os.path.isdir(full):
                if nm in _SKIP_DIRS:
                    continue
                if depth < MAX_DEPTH:
                    sub_dirs.append((nm, full))
            elif os.path.isfile(full):
                if nm.lower().endswith(".md"):
                    file_names.append((nm, full))
        except Exception:
            continue
    for nm, full in file_names:
        if budget[0] >= MAX_FILES:
            return
        real = os.path.realpath(full)
        if not _is_within(real, base_real):
            continue
        budget[0] += 1
        stem = nm[:-3]
        hint = ":".join(list(rel_parts) + [stem])
        yield hint, real
    for nm, full in sub_dirs:
        if budget[0] >= MAX_FILES:
            return
        real = os.path.realpath(full)
        if not _is_within(real, base_real):
            continue
        yield from _scan_dir(full, base_real, list(rel_parts) + [nm], depth + 1, budget)


def load_agents(cwd=None):
    """Load custom agent definitions, project overriding user overriding env."""
    out = []
    seen_names = set()
    try:
        dirs = agent_dirs(cwd)
    except Exception:
        return out
    budget = [0]
    for source, dpath in dirs:
        if budget[0] >= MAX_FILES:
            break
        try:
            base_real = os.path.realpath(dpath)
        except Exception:
            continue
        try:
            entries = list(_scan_dir(dpath, base_real, [], 0, budget))
        except Exception:
            continue
        for hint, real in entries:
            try:
                raw = _read_limited(real, MAX_FILE_BYTES)
                if raw is None:
                    continue
                fm, body = _split_frontmatter(raw)
                nm = _safe_name_from_fm(fm) or hint
                if not nm or not _NAME_RE.match(nm):
                    continue
                key = nm.casefold()
                if key in seen_names:
                    continue
                fm2 = dict(fm)
                fm2["name"] = nm
                agent = _build_agent(fm2, body, nm)
                if agent is None:
                    continue
                agent["type"] = nm
                agent["name"] = nm
                agent["source"] = source
                agent["path"] = real
                agent["custom"] = True
                seen_names.add(key)
                out.append(agent)
            except Exception:
                continue
    try:
        out.sort(key=lambda a: (str(a.get("name", "")).casefold(), str(a.get("path", ""))))
    except Exception:
        pass
    return out


def lookup(name, cwd=None):
    """Case-insensitive lookup by type/name. Returns agent dict or None."""
    try:
        if not name:
            return None
        want = str(name).strip().casefold()
        if not want:
            return None
        for agent in load_agents(cwd):
            if str(agent.get("type", "")).casefold() == want or str(agent.get("name", "")).casefold() == want:
                return agent
    except Exception:
        pass
    return None


def as_agent_types(cwd=None):
    """Return agent defs in harness _AGENT_TYPES compatible shape."""
    out = []
    try:
        for agent in load_agents(cwd):
            try:
                _tools = list(agent.get("tools") or READONLY_DEFAULT_TOOLS)
                if "*" in _tools:
                    _star_ok = str(os.environ.get("GAMA_AGENT_STAR_FULL") or "").strip().lower() in (
                        "1", "true", "on", "yes")
                    if _star_ok:
                        _tools = ["*"]  # BATCH 183: explicit opt-in full access for tools: *
                    else:
                        _tools = list(READONLY_DEFAULT_TOOLS)  # AGENT_DEFS_NO_WILDCARD_V1: custom agents cannot wildcard all tools
                item = {
                    "type": agent.get("type"),
                    "tools": _tools,
                    "use": agent.get("description") or "",
                }
                if agent.get("model"):
                    item["model"] = agent["model"]
                item["prompt"] = str(agent.get("prompt") or "")[:MAX_PROMPT_CHARS]
                item["source"] = agent.get("source")
                item["custom"] = True
                if agent.get("warnings"):
                    item["warnings"] = list(agent.get("warnings"))
                if "permission" in agent:
                    _perm = agent.get("permission")
                    item["permission"] = dict(_perm) if isinstance(_perm, dict) else _perm
                if "permission_mode" in agent:
                    item["permission_mode"] = agent.get("permission_mode")
                if "steps" in agent:
                    item["steps"] = agent.get("steps")
                if "temperature" in agent:
                    item["temperature"] = agent.get("temperature")
                if "mode" in agent:
                    item["mode"] = agent.get("mode")
                out.append(item)
            except Exception:
                continue
    except Exception:
        pass
    return out
