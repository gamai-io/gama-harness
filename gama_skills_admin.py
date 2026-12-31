"""Safe skills management helper (Claude Code / OpenCode style SKILL.md folders).

Pure stdlib. No import of gama_harness, no network, no logging.
Never raises on malformed input: errors are returned as dicts.
"""
from __future__ import annotations

import os
import re
import shutil
import tempfile

NAME_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.:-]{0,63}$")
MAX_SKILLS = 200
MAX_FILE_BYTES = 64 * 1024


def _home():
    try:
        return os.path.expanduser("~")
    except Exception:
        return os.environ.get("HOME", "")


def _is_safe_name(name):
    if not isinstance(name, str):
        return False
    if not NAME_RE.match(name):
        return False
    if name in (".", "..") or ".." in name:
        return False
    if "/" in name or "\\" in name or "\x00" in name:
        return False
    return True


def _inside(root_real, path):
    """True if realpath(path) is strictly inside realpath(root)."""
    try:
        rp = os.path.realpath(path)
        rr = os.path.realpath(root_real)
        return os.path.commonpath([rr, rp]) == rr and rp != rr
    except Exception:
        return False


def _no_symlink_components(base, *parts):
    """Reject when any existing path component below base is a symlink."""
    try:
        cur = os.path.abspath(base)
        if os.path.islink(cur):
            return False
        for part in parts:
            cur = os.path.join(cur, part)
            if os.path.islink(cur):
                return False
        return True
    except Exception:
        return False


def _safe_mutation_roots(scope, cwd=None):
    out = []
    if scope in (None, "project"):
        try:
            base = os.path.abspath(cwd if cwd is not None else os.getcwd())
        except Exception:
            base = os.path.abspath(".")
        for parts in ((".gama", "skills"), (".claude", "skills"), (".opencode", "skills"), (".codex", "skills")):
            if _no_symlink_components(base, *parts):
                out.append((base, os.path.join(base, *parts)))
    if scope in (None, "user"):
        base = _home()
        for parts in ((".gamacode", "skills"), (".claude", "skills"), (".agents", "skills"),
                      (".config", "opencode", "skills")):
            if _no_symlink_components(base, *parts):
                out.append((base, os.path.join(base, *parts)))
        _codex_home = os.path.expanduser(str(os.environ.get("CODEX_HOME") or os.path.join(base, ".codex")))
        if _no_symlink_components(_codex_home, "skills"):
            out.append((_codex_home, os.path.join(_codex_home, "skills")))
    return out


def _project_roots(cwd=None):
    try:
        base = os.path.abspath(cwd if cwd is not None else os.getcwd())
    except Exception:
        base = os.path.abspath(".")
    return [
        ("project", os.path.join(base, ".gama", "skills")),
        ("project", os.path.join(base, ".claude", "skills")),
        ("project", os.path.join(base, ".opencode", "skills")),
        ("project", os.path.join(base, ".codex", "skills")),
    ]


def _user_roots():
    home = _home()
    _codex_home = os.path.expanduser(str(os.environ.get("CODEX_HOME") or os.path.join(home, ".codex")))
    return [
        ("user", os.path.join(home, ".gamacode", "skills")),
        ("user", os.path.join(home, ".claude", "skills")),
        ("user", os.path.join(home, ".agents", "skills")),
        ("user", os.path.join(home, ".config", "opencode", "skills")),
        ("user", os.path.join(_codex_home, "skills")),
    ]


def _env_roots():
    out = []
    raw = os.environ.get("GAMA_SKILLS_DIRS", "")
    for part in raw.split(os.pathsep):
        part = part.strip()
        if part:
            out.append(("env", part))
    return out


def skill_dirs(cwd=None):
    """Return existing skill root dirs as [(source, abs_path)], deduped by realpath."""
    try:
        candidates = _project_roots(cwd) + _user_roots() + _env_roots()
        result = []
        seen = set()
        for source, path in candidates:
            try:
                ap = os.path.abspath(path)
                if not os.path.isdir(ap):
                    continue
                rp = os.path.realpath(ap)
                if rp in seen:
                    continue
                seen.add(rp)
                result.append((source, ap))
            except Exception:
                continue
        return result
    except Exception:
        return []


def _strip_quotes(val):
    val = val.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
        return val[1:-1]
    return val


def _parse_tools(val):
    val = val.strip()
    if not val:
        return []
    if val.startswith("[") and val.endswith("]"):
        val = val[1:-1]
    parts = [p.strip().strip("'\"") for p in re.split(r"[,\n]", val)]
    return [p for p in parts if p]


def parse_skill_md(raw, name_hint=""):
    """Parse SKILL.md content. Return dict or None on malformed input (fail-open)."""
    try:
        if isinstance(raw, (bytes, bytearray)):
            raw = bytes(raw).decode("utf-8", "replace")
        if not isinstance(raw, str):
            return None
        text = raw.lstrip("\ufeff")
        lines = text.splitlines()
        if not lines or lines[0].strip() != "---":
            return None
        end = None
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                end = i
                break
        if end is None:
            return None
        fm = {}
        last_key = None
        for line in lines[1:end]:
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if line.startswith((" ", "\t")) and line.strip().startswith("- "):
                if last_key:
                    fm.setdefault(last_key, "")
                    fm[last_key] = (fm[last_key] + "," + line.strip()[2:].strip()).strip(",")
                continue
            if ":" not in line:
                continue
            key, val = line.split(":", 1)
            key = key.strip().lower()
            last_key = key
            fm[key] = val.strip()
        name = _strip_quotes(fm.get("name", "")) or (name_hint if isinstance(name_hint, str) else "")
        if not _is_safe_name(name):
            return None
        description = _strip_quotes(fm.get("description", ""))
        body = "\n".join(lines[end + 1:]).strip()
        if not description and not body:
            return None
        out = {
            "name": name,
            "description": description,
            "body": body,
        }
        model = _strip_quotes(fm.get("model", ""))
        if model:
            out["model"] = model
        tools_raw = fm.get("allowed-tools", fm.get("tools", ""))
        tools = _parse_tools(_strip_quotes(tools_raw))
        if tools:
            out["tools"] = tools
        return out
    except Exception:
        return None


def _read_skill_file(root, skill_dir, source, hint):
    """Read + parse <root>/<dir>/SKILL.md safely. Return dict or None."""
    try:
        skill_md = os.path.join(skill_dir, "SKILL.md")
        # refuse symlinks for SKILL.md and anything escaping root
        if os.path.islink(skill_md) or not os.path.isfile(skill_md):
            return None
        if not _inside(root, skill_dir) or not _inside(root, skill_md):
            return None
        st = os.lstat(skill_md)
        if st.st_size > MAX_FILE_BYTES:
            return None
        with open(skill_md, "rb") as f:
            raw = f.read(MAX_FILE_BYTES + 1)
        if len(raw) > MAX_FILE_BYTES:
            return None
        parsed = parse_skill_md(raw, name_hint=hint)
        if not parsed:
            return None
        parsed["path"] = os.path.abspath(skill_md)
        parsed["dir"] = os.path.abspath(skill_dir)
        parsed["source"] = source
        parsed["bytes"] = len(raw)
        return parsed
    except Exception:
        return None


def _iter_root_skill_dirs(root):
    """Yield (name_hint, abs_dir) for direct non-hidden subdirs of root, safely."""
    try:
        root_real = os.path.realpath(root)
        entries = sorted(os.listdir(root))
    except Exception:
        return
    for entry in entries:
        if not entry or entry.startswith("."):
            continue
        d = os.path.join(root, entry)
        try:
            if os.path.islink(d):
                continue
            if not os.path.isdir(d):
                continue
            if not _inside(root, d):
                continue
            if not _inside(root_real, d):
                continue
        except Exception:
            continue
        yield entry, d


def list_skills(cwd=None):
    """List available skills from all roots, first-wins dedupe by name."""
    out = []
    try:
        seen = set()
        for source, root in skill_dirs(cwd):
            for hint, d in _iter_root_skill_dirs(root):
                if len(out) >= MAX_SKILLS:
                    return sorted(out, key=lambda x: x["name"].lower())
                parsed = _read_skill_file(root, d, source, hint)
                if not parsed:
                    continue
                key = parsed["name"].lower()
                if key in seen:
                    continue
                seen.add(key)
                out.append({
                    "name": parsed["name"],
                    "description": parsed.get("description", ""),
                    "path": parsed["path"],
                    "dir": parsed["dir"],
                    "source": parsed["source"],
                    "enabled": True,
                    "bytes": parsed["bytes"],
                })
        return sorted(out, key=lambda x: x["name"].lower())
    except Exception:
        return sorted(out, key=lambda x: x.get("name", "").lower())


def get_skill(name, cwd=None):
    """Fetch a skill by folder name or frontmatter name (case-insensitive)."""
    try:
        if not isinstance(name, str) or not name.strip():
            return {"ok": False, "err": "invalid name", "name": name}
        want = name.strip().lower()
        for source, root in skill_dirs(cwd):
            for hint, d in _iter_root_skill_dirs(root):
                parsed = _read_skill_file(root, d, source, hint)
                if not parsed:
                    continue
                if hint.lower() == want or parsed["name"].lower() == want:
                    res = {
                        "ok": True,
                        "name": parsed["name"],
                        "description": parsed.get("description", ""),
                        "body": parsed.get("body", ""),
                        "path": parsed["path"],
                        "dir": parsed["dir"],
                        "source": parsed["source"],
                    }
                    if "tools" in parsed:
                        res["tools"] = parsed["tools"]
                    if "model" in parsed:
                        res["model"] = parsed["model"]
                    try:
                        import gama_prompt_guard as _PGS2
                        res["injection_warnings"] = _PGS2.check(str(parsed.get("description") or "") + "\n" + str(parsed.get("body") or ""))
                    except Exception:
                        res["injection_warnings"] = []
                    return res
        return {"ok": False, "err": "not found", "name": name}
    except Exception:
        return {"ok": False, "err": "not found", "name": name}


def _scope_root(scope, cwd=None):
    if scope == "user":
        return os.path.join(_home(), ".gamacode", "skills")
    if scope == "project":
        try:
            base = os.path.abspath(cwd if cwd is not None else os.getcwd())
        except Exception:
            base = os.path.abspath(".")
        return os.path.join(base, ".gama", "skills")
    return None


def create_skill(name, body, description="", scope="user", cwd=None, overwrite=False):
    """Create a skill folder with SKILL.md. Atomic write. Returns dict."""
    try:
        if not _is_safe_name(name):
            return {"ok": False, "err": "invalid name"}
        if scope not in ("user", "project"):
            return {"ok": False, "err": "invalid scope"}
        if not isinstance(body, str):
            return {"ok": False, "err": "invalid body"}
        if not isinstance(description, str):
            description = str(description)
        desc = " ".join(description.splitlines()).strip()
        if not body.strip() and not desc:
            return {"ok": False, "err": "empty skill (body or description required)"}
        if len(body.encode("utf-8")) > MAX_FILE_BYTES:
            return {"ok": False, "err": "body too large"}
        try:  # PROMPT_INJECTION_GUARD_V1: skills are injected into prompts
            import gama_prompt_guard as _PGS
            _pg_rej_s = _PGS.reject_reason(desc + "\n" + body)
            if _pg_rej_s:
                return {"ok": False, "err": _pg_rej_s}
        except Exception:
            pass
        root = _scope_root(scope, cwd)
        if not root:
            return {"ok": False, "err": "invalid scope"}
        root = os.path.abspath(root)
        if scope == "user":
            _mb, _mparts = _home(), (".gamacode", "skills")
        else:
            try:
                _mb = os.path.abspath(cwd if cwd is not None else os.getcwd())
            except Exception:
                _mb = os.path.abspath(".")
            _mparts = (".gama", "skills")
        if not _no_symlink_components(_mb, *_mparts):
            return {"ok": False, "err": "symlink refused in skill root"}
        skill_dir = os.path.join(root, name)
        # containment check against root
        if os.path.dirname(os.path.abspath(skill_dir)) != root:
            return {"ok": False, "err": "invalid name"}
        if os.path.islink(skill_dir):
            return {"ok": False, "err": "symlink refused"}
        skill_md = os.path.join(skill_dir, "SKILL.md")
        if os.path.islink(skill_md):
            return {"ok": False, "err": "symlink refused"}
        if os.path.exists(skill_md) and not overwrite:
            return {"ok": False, "err": "exists"}
        if os.path.exists(skill_dir) and not os.path.isdir(skill_dir):
            return {"ok": False, "err": "target is not a directory"}
        os.makedirs(skill_dir, exist_ok=True)
        # post-check: resolved target must stay under resolved managed root
        try:
            _rr = os.path.realpath(root)
            _dr = os.path.realpath(skill_dir)
            if os.path.dirname(_dr) != _rr or not _inside(_rr, _dr):
                return {"ok": False, "err": "path escape refused"}
        except Exception:
            return {"ok": False, "err": "path escape refused"}
        content = "---\nname: %s\ndescription: %s\n---\n\n%s\n" % (name, desc, body)
        fd, tmp = tempfile.mkstemp(prefix=".SKILL.", suffix=".tmp", dir=skill_dir)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(content)
                f.flush()
                try:
                    os.fsync(f.fileno())
                except Exception:
                    pass
            os.replace(tmp, skill_md)
        except Exception:
            try:
                if os.path.exists(tmp):
                    os.unlink(tmp)
            except Exception:
                pass
            return {"ok": False, "err": "write failed"}
        return {"ok": True, "name": name, "path": skill_md, "scope": scope}
    except Exception as e:
        return {"ok": False, "err": "error: %s" % type(e).__name__}


def _has_any_symlink(path):
    try:
        if os.path.islink(path):
            return True
        for base, dirs, files in os.walk(path, followlinks=False):
            for n in list(dirs) + list(files):
                if os.path.islink(os.path.join(base, n)):
                    return True
    except Exception:
        return True
    return False


def _roots_for_scope(scope, cwd=None):
    if scope == "project":
        return [p for s, p in _project_roots(cwd) if s == "project"]
    if scope == "user":
        return [p for s, p in _user_roots() if s == "user"]
    if scope is None:
        return _roots_for_scope("project", cwd) + _roots_for_scope("user", cwd)
    return None


def delete_skill(name, scope=None, cwd=None):
    """Delete a skill folder directly under a managed root. Safe against traversal/symlinks."""
    try:
        if not _is_safe_name(name):
            return {"ok": False, "err": "invalid name"}
        if scope not in (None, "user", "project"):
            return {"ok": False, "err": "invalid scope"}
        roots = [r for _b, r in _safe_mutation_roots(scope, cwd)]
        for root in roots:
            try:
                if not os.path.isdir(root) or os.path.islink(root):
                    continue
                root_real = os.path.realpath(root)
                target = os.path.join(root, name)
                if not os.path.lexists(target):
                    continue
                if os.path.basename(target) != name:
                    return {"ok": False, "err": "invalid path"}
                if os.path.islink(target) or not os.path.isdir(target):
                    return {"ok": False, "err": "refused: not a regular directory"}
                target_real = os.path.realpath(target)
                if os.path.dirname(target_real) != root_real:
                    return {"ok": False, "err": "refused: outside root"}
                if not _inside(root_real, target_real):
                    return {"ok": False, "err": "refused: outside root"}
                skill_md = os.path.join(target, "SKILL.md")
                if os.path.islink(skill_md):
                    return {"ok": False, "err": "refused: symlink inside skill"}
                if not os.path.isfile(skill_md) or not _inside(root_real, skill_md):
                    return {"ok": False, "err": "refused: missing SKILL.md"}
                if _has_any_symlink(target):
                    return {"ok": False, "err": "refused: symlink inside skill"}
                shutil.rmtree(target)
                return {"ok": True, "name": name, "path": target}
            except Exception:
                continue
        return {"ok": False, "err": "not found"}
    except Exception as e:
        return {"ok": False, "err": "error: %s" % type(e).__name__}
