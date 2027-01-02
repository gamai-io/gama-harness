"""Dry-run importer for common coding-agent configuration.

The importer deliberately produces a plan first.  Only the small, explicitly
listed artifacts in a plan can be written by :func:`apply_import`.
"""

from __future__ import annotations

import json
import os
import re
import stat
import tempfile
import tomllib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


_SECRET_FILE_NAMES = {".env", "auth.json", "credentials"}
_SECRET_WORDS = re.compile(
    r"(?:password|passwd|token|api[_-]?key|apikey|secret|credential|"
    r"authorization|cookie|private[_-]?key|access[_-]?key|session[_-]?id|bearer)",
    re.I,
)
_SECRET_VALUE = re.compile(
    r"(?:sk-[A-Za-z0-9._-]+|ghp_[A-Za-z0-9]+|github_pat_[A-Za-z0-9_]+|AKIA[0-9A-Z]{16}|"
    r"xoxb-[A-Za-z0-9-]+|Bearer\s+[A-Za-z0-9._~+/=-]{4,}|Basic\s+[A-Za-z0-9+/=]{4,})",
)
_REDACTED = "[REDACTED]"
_JSONC_MAX_BYTES = 2 * 1024 * 1024
_OPENCODE_CONFIG_KEYS = (
    "model",
    "small_model",
    "provider",
    "mcp",
    "permission",
    "permissions",
    "instructions",
    "plugins",
)


def _redact(value: Any, key: str = "") -> Any:
    k = str(key or "")
    if k and _SECRET_WORDS.search(k) and isinstance(value, (dict, list)):
        return _REDACTED
    if isinstance(value, dict):
        if k.lower() in ("env", "environment") or k.lower().endswith("_env"):
            return {str(kk): _REDACTED for kk in value.keys()}
        return {str(k): _redact(v, str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact(v, k) for v in value]
    if isinstance(value, str):
        if _SECRET_WORDS.search(k):
            return _REDACTED
        return _SECRET_VALUE.sub(_REDACTED, value)
    return value


def _strip_jsonc(text: str) -> str:
    """Strip JSONC // and /* */ comments and trailing commas outside strings.

    Pure stdlib, no ``eval``; raises ValueError for unterminated constructs or
    oversized input so callers can turn the problem into a warning.
    """
    if not isinstance(text, str):
        raise ValueError("JSONC input must be text")
    if len(text.encode("utf-8")) > _JSONC_MAX_BYTES:
        raise ValueError("JSONC input exceeds size cap")
    if text.startswith("\ufeff"):
        text = text[1:]
    out: list[str] = []
    i, n = 0, len(text)
    in_str = False
    esc = False
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n:
            nxt = text[i + 1]
            if nxt == "/":
                i += 2
                while i < n and text[i] not in "\r\n":
                    i += 1
                out.append(" ")
                continue
            if nxt == "*":
                end = text.find("*/", i + 2)
                if end == -1:
                    raise ValueError("unterminated block comment")
                comment = text[i + 2:end]
                out.append("".join("\n" if c == "\n" else " " for c in comment))
                i = end + 2
                continue
        out.append(ch)
        i += 1
    if in_str:
        raise ValueError("unterminated string")
    stripped = "".join(out)
    out = []
    in_str = False
    esc = False
    i, n = 0, len(stripped)
    while i < n:
        ch = stripped[i]
        if in_str:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
            continue
        if ch == ",":
            j = i + 1
            while j < n and stripped[j] in " \t\r\n":
                j += 1
            if j < n and stripped[j] in "}]":
                i += 1
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def _loads_jsonc(text: str) -> Any:
    """Parse JSONC text using stdlib json only (never eval)."""
    return json.loads(_strip_jsonc(text))


# Convenience aliases for callers/tests that prefer a more explicit name.
parse_jsonc = _loads_jsonc
_parse_jsonc = _loads_jsonc


def _safe_source(path: Path) -> bool:
    """Return false without opening known secret files."""
    return path.name.lower() not in _SECRET_FILE_NAMES and path.suffix.lower() != ".env"


def _read_text(path: Path, max_bytes: int | None = None) -> str | None:
    if not _safe_source(path) or not path.is_file() or path.is_symlink():
        return None
    if max_bytes is not None and _size(path) > max_bytes:
        return None
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None


def _size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _source(sources: list[dict[str, Any]], tool: str, kind: str, path: Path, items_count: int = 0) -> None:
    exists = _safe_source(path) and path.exists() and (path.is_file() or path.is_dir())
    sources.append({
        "tool": tool,
        "kind": kind,
        "path": str(path),
        "exists": bool(exists),
        "bytes": _size(path) if exists and path.is_file() else 0,
        "items_count": items_count,
    })


def _item(items: list[dict[str, Any]], tool: str, kind: str, source: Path | str,
          target: str | None, action: str, reason: str, preview: Any = None) -> None:
    entry: dict[str, Any] = {
        "tool": tool, "kind": kind, "source": str(source), "target": target,
        "action": action, "reason": reason,
    }
    if preview is not None:
        entry["preview"] = _redact(preview)
    items.append(entry)


def _action(root: Path, target: str) -> str:
    return "exists" if (root / target).exists() or (root / target).is_symlink() else "create"


def _json_preview(data: Any) -> str:
    return json.dumps(_redact(data), ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def _files(path: Path, pattern: str, limit: int) -> list[Path]:
    if not path.is_dir() or path.is_symlink():
        return []
    try:
        result = [p for p in path.glob(pattern) if p.is_file() and not p.is_symlink() and _safe_source(p)]
    except OSError:
        return []
    return sorted(result, key=lambda p: str(p))[:limit]


def _within_dir(base: Path, path: Path) -> bool:
    try:
        base_real = os.path.realpath(str(base))
        file_real = os.path.realpath(str(path))
        return file_real == base_real or file_real.startswith(base_real.rstrip(os.sep) + os.sep)
    except OSError:
        return False


def _parse_tool_filter(value: Any) -> set[str] | None:
    if value is None:
        return None
    if isinstance(value, (list, tuple, set)):
        parts = [str(x) for x in value]
    else:
        parts = str(value).split(",")
    names: set[str] = set()
    for part in parts:
        name = part.strip().lower().replace("_", "-")
        if not name:
            continue
        if name in ("all", "*"):
            return None
        names.add(name)
    return names or None


def _opencode_config_dir(home_path: Path) -> Path:
    raw = ""
    try:
        raw = str(os.environ.get("OPENCODE_CONFIG_DIR") or "").strip()
    except Exception:
        raw = ""
    if raw:
        try:
            return Path(raw).expanduser().resolve()
        except OSError:
            return Path(raw).expanduser()
    return home_path / ".config" / "opencode"


def _sessions_index(path: Path, limit: int) -> list[dict[str, Any]]:
    """Return names/sizes only; never opens session or database files."""
    try:
        max_entries = max(0, int(limit))
    except (TypeError, ValueError):
        max_entries = 0
    if max_entries <= 0:
        return []
    entries: list[dict[str, Any]] = []
    if path.is_symlink():
        return entries
    if path.is_file():
        return [{"name": path.name, "type": "file", "bytes": _size(path)}]
    if not path.is_dir():
        return entries
    queue: list[tuple[Path, int]] = [(path, 0)]
    while queue and len(entries) < max_entries:
        current, depth = queue.pop(0)
        try:
            children = sorted(current.iterdir(), key=lambda p: p.name)
        except OSError:
            continue
        next_dirs: list[tuple[Path, int]] = []
        for child in children:
            if len(entries) >= max_entries:
                break
            try:
                if child.is_symlink():
                    continue
                rel = str(child.relative_to(path))
                if child.is_dir():
                    entries.append({"name": rel, "type": "dir", "bytes": 0})
                    if depth < 2:
                        next_dirs.append((child, depth + 1))
                elif child.is_file():
                    entries.append({"name": rel, "type": "file", "bytes": _size(child)})
            except (OSError, ValueError):
                continue
        queue.extend(next_dirs)
    return entries


def plan_import(root=None, home="~", include_sessions=True, max_files=200,
                from_tool=None, tool_filter=None) -> dict:
    """Discover importable configuration and return a non-writing plan.

    ``from_tool`` (alias ``tool_filter``) accepts None/"all" for every source or
    a single/comma-separated tool name such as ``"opencode"`` or
    ``"opencode,codex"``.
    """
    root_path = Path(root or os.getcwd()).expanduser().resolve()
    home_path = Path(home).expanduser().resolve()
    try:
        limit = max(0, int(max_files))
    except (TypeError, ValueError):
        limit = 200
    filter_value = from_tool
    if filter_value in (None, "") and tool_filter is not None:
        filter_value = tool_filter
    selected_tools = _parse_tool_filter(filter_value)

    def _enabled(tool: str) -> bool:
        return selected_tools is None or tool in selected_tools

    sources: list[dict[str, Any]] = []
    items: list[dict[str, Any]] = []
    warnings: list[str] = []
    errors: list[str] = []

    if _enabled("codex"):
        codex = home_path / ".codex"
        config = codex / "config.toml"
        config_data: dict[str, Any] = {}
        if config.is_file() and _safe_source(config):
            try:
                with config.open("rb") as handle:
                    parsed = tomllib.load(handle)
                config_data = parsed if isinstance(parsed, dict) else {}
            except (OSError, tomllib.TOMLDecodeError) as exc:
                errors.append(f"codex config: {exc}")
        _source(sources, "codex", "config", config)
        if config.exists():
            summary = {"model": config_data.get("model"), "mcp_servers": {}}
            servers = config_data.get("mcp_servers", {})
            if isinstance(servers, dict):
                summary["mcp_servers"] = {
                    str(name): _redact(value) if isinstance(value, dict) else {"configured": True}
                    for name, value in servers.items()
                }
            target = ".gama/import/codex/config-summary.json"
            _item(items, "codex", "config-summary", config, target, _action(root_path, target), "sanitized TOML summary", _json_preview(summary))
        agents = codex / "AGENTS.md"
        _source(sources, "codex", "instructions", agents)
        if agents.is_file():
            target = ".gama/import/codex/AGENTS.md"
            _item(items, "codex", "instructions", agents, target, _action(root_path, target), "copy instructions")
        sessions = codex / "sessions"
        session_files = _files(sessions, "*.jsonl", limit) if include_sessions else []
        _source(sources, "codex", "sessions", sessions, len(session_files))
        if include_sessions and sessions.is_dir():
            index = [{"name": p.name, "bytes": _size(p)} for p in session_files]
            target = ".gama/import/codex/sessions-index.json"
            _item(items, "codex", "sessions-index", sessions, target, _action(root_path, target), "index only; session contents are not copied", _json_preview(index))

    if _enabled("claude"):
        claude = home_path / ".claude"
        claude_md = claude / "CLAUDE.md"
        settings = claude / "settings.json"
        _source(sources, "claude", "instructions", claude_md)
        _source(sources, "claude", "settings", settings)
        if claude_md.is_file():
            target = ".gama/import/claude/CLAUDE.md"
            _item(items, "claude", "instructions", claude_md, target, _action(root_path, target), "copy instructions")
        if settings.is_file() and _safe_source(settings):
            try:
                setting_data = json.loads(settings.read_text(encoding="utf-8"))
                summary = {k: _redact(setting_data.get(k)) for k in ("permissions", "hooks", "mcpServers", "mcp_servers", "env") if k in setting_data}
            except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                warnings.append(f"claude settings: {exc}")
                summary = {}
            target = ".gama/import/claude/settings-summary.json"
            _item(items, "claude", "settings-summary", settings, target, _action(root_path, target), "sanitized settings summary", _json_preview(summary))
        skill_root = claude / "skills"
        skills = _files(skill_root, "*/SKILL.md", limit)
        _source(sources, "claude", "skills", skill_root, len(skills))
        for skill in skills:
            name = skill.parent.name
            target = f".agents/skills/{name}/SKILL.md"
            _item(items, "claude", "skill", skill, target, _action(root_path, target), "copy skill")
        projects = claude / "projects"
        project_logs = _files(projects, "*/*.jsonl", limit) if include_sessions else []
        _source(sources, "claude", "projects", projects, len(project_logs))
        if include_sessions and projects.is_dir():
            summary = [{"name": str(p.relative_to(projects)), "bytes": _size(p)} for p in project_logs]
            target = ".gama/import/claude/projects-index.json"
            _item(items, "claude", "projects-index", projects, target, _action(root_path, target), "index only; project logs are not copied", _json_preview(summary))

    if _enabled("cline"):
        cline = root_path / ".clinerules"
        _source(sources, "cline", "rules", cline)
        if cline.exists():
            target = ".gama/import/cline/rules.md"
            if cline.is_dir() and not cline.is_symlink():
                parts = []
                for rule in _files(cline, "**/*", limit):
                    text = _read_text(rule)
                    if text is not None:
                        parts.append(f"# {rule.relative_to(cline)}\n{text.rstrip()}\n")
                preview = "\n".join(parts)
                _item(items, "cline", "rules", cline, target, _action(root_path, target), "directory contents summarized", preview)
            elif cline.is_file():
                _item(items, "cline", "rules", cline, target, _action(root_path, target), "copy rules")

    if _enabled("gemini"):
        gemini = root_path / "GEMINI.md"
        extensions = root_path / ".gemini" / "extensions"
        _source(sources, "gemini", "instructions", gemini)
        _source(sources, "gemini", "extensions", extensions)
        if gemini.is_file():
            _item(items, "gemini", "instructions", gemini, None, "skip", "project instruction already belongs to the instruction stack")
        if extensions.is_dir():
            names = sorted(p.name for p in extensions.iterdir() if p.is_dir() and not p.is_symlink())
            _item(items, "gemini", "extensions-summary", extensions, ".gama/import/gemini/extensions-summary.json", _action(root_path, ".gama/import/gemini/extensions-summary.json"), "extension names only", _json_preview({"extensions": names}))

    if _enabled("pi"):
        for base in (home_path / ".pi" / "agent" / "skills", home_path / ".pi" / "skills"):
            _source(sources, "pi", "skills", base)
            if base.is_dir():
                names = sorted(p.name for p in base.iterdir() if p.is_dir() and not p.is_symlink())
                _item(items, "pi", "skills-summary", base, ".gama/import/pi/skills-summary.json", _action(root_path, ".gama/import/pi/skills-summary.json"), "directory names only", _json_preview({"path": str(base), "skills": names}))
        pi_packages = home_path / ".pi" / "packages"
        _source(sources, "pi", "packages", pi_packages)
        if pi_packages.is_dir():
            names = sorted(p.name for p in pi_packages.iterdir() if p.is_dir() and not p.is_symlink())
            _item(items, "pi", "packages-summary", pi_packages, ".gama/import/pi/packages-summary.json", _action(root_path, ".gama/import/pi/packages-summary.json"), "package names only", _json_preview({"packages": names}))

    if _enabled("open-interpreter"):
        for base in (root_path / ".agents" / "skills", home_path / ".agents" / "skills"):
            _source(sources, "open-interpreter", "skills", base)
            if base.is_dir():
                _item(items, "open-interpreter", "skills-report", base, None, "skip", "standard .agents/skills location; report only")

    if _enabled("project"):
        for name in ("AGENTS.md", "CLAUDE.md"):
            path = root_path / name
            _source(sources, "project", "instructions", path)
            if path.is_file():
                _item(items, "project", "instructions", path, None, "skip", "project instruction already exists; not duplicated")

    if _enabled("opencode"):
        oc_dir = _opencode_config_dir(home_path)
        # Low -> high precedence for shallow merging of config summaries.
        config_candidates: list[Path] = [
            oc_dir / "opencode.json",
            oc_dir / "opencode.jsonc",
        ]
        for extra_name in ("opencode.json", "opencode.jsonc"):
            extra = home_path / ".opencode" / extra_name
            if extra.is_file() or extra.is_symlink():
                config_candidates.append(extra)
        config_candidates.extend([
            root_path / "opencode.json",
            root_path / "opencode.jsonc",
            root_path / ".opencode" / "opencode.json",
            root_path / ".opencode" / "opencode.jsonc",
        ])
        seen_configs: set[str] = set()
        unique_configs: list[Path] = []
        for cand in config_candidates:
            key = str(cand)
            if key not in seen_configs:
                seen_configs.add(key)
                unique_configs.append(cand)
        existing_configs: list[Path] = []
        merged_summary: dict[str, Any] = {}
        for cand in unique_configs:
            _source(sources, "opencode", "config", cand)
            if not cand.exists():
                continue
            existing_configs.append(cand)
            if cand.is_symlink():
                warnings.append(f"opencode config {cand.name}: symlink skipped")
                continue
            if _size(cand) > _JSONC_MAX_BYTES:
                warnings.append(f"opencode config {cand}: too large")
                continue
            text = _read_text(cand, _JSONC_MAX_BYTES)
            if text is None:
                warnings.append(f"opencode config {cand.name}: unreadable or unsafe")
                continue
            try:
                parsed = _loads_jsonc(text)
            except (ValueError, json.JSONDecodeError) as exc:
                warnings.append(f"opencode config {cand.name}: {exc}")
                continue
            if not isinstance(parsed, dict):
                warnings.append(f"opencode config {cand.name}: expected a JSON object")
                continue
            for key in _OPENCODE_CONFIG_KEYS:
                if key in parsed:
                    merged_summary[key] = _redact(parsed[key], key)
        if existing_configs:
            target = ".gama/import/opencode/config-summary.json"
            _item(items, "opencode", "config-summary", existing_configs[0], target,
                  _action(root_path, target), "sanitized OpenCode JSON/JSONC summary",
                  _json_preview(merged_summary))

        remaining = [limit]
        oc_seen_targets: set[str] = set()

        def _collect(dirs: list[Path], pattern: str, source_kind: str, item_kind: str,
                     reason: str, target_fn) -> None:
            for base_dir in dirs:
                count = 0
                if remaining[0] > 0 and base_dir.is_dir() and not base_dir.is_symlink():
                    for path in _files(base_dir, pattern, limit):
                        if remaining[0] <= 0:
                            break
                        if not _within_dir(base_dir, path):
                            continue
                        try:
                            target = target_fn(path)
                        except Exception:
                            target = None
                        if not target:
                            continue
                        key = target.casefold()
                        if key in oc_seen_targets:
                            continue
                        oc_seen_targets.add(key)
                        _item(items, "opencode", item_kind, path, target,
                              _action(root_path, target), reason)
                        remaining[0] -= 1
                        count += 1
                _source(sources, "opencode", source_kind, base_dir, count)

        def _md_name(path: Path) -> str | None:
            name = path.name
            if not name or name.startswith(".") or "/" in name or "\\" in name:
                return None
            return name

        def _agent_target(path: Path) -> str | None:
            name = _md_name(path)
            return f".gama/agents/{name}" if name else None

        def _command_target(path: Path) -> str | None:
            name = _md_name(path)
            return f".gama/commands/{name}" if name else None

        def _skill_target(path: Path) -> str | None:
            name = path.parent.name
            if not name or name.startswith(".") or name in (".", "..") or "/" in name or "\\" in name:
                return None
            return f".agents/skills/{name}/SKILL.md"

        _collect(
            [root_path / ".opencode" / "agent", root_path / ".opencode" / "agents",
             oc_dir / "agent", oc_dir / "agents"],
            "*.md", "agents", "agent", "copy OpenCode agent", _agent_target,
        )
        _collect(
            [root_path / ".opencode" / "command", root_path / ".opencode" / "commands",
             oc_dir / "command", oc_dir / "commands"],
            "*.md", "commands", "command", "copy OpenCode command", _command_target,
        )
        _collect(
            [root_path / ".opencode" / "skills", oc_dir / "skills"],
            "*/SKILL.md", "skills", "skill", "copy OpenCode skill", _skill_target,
        )

        sessions_root = home_path / ".local" / "share" / "opencode"
        if include_sessions:
            index = _sessions_index(sessions_root, limit)
            _source(sources, "opencode", "sessions", sessions_root, len(index))
            if sessions_root.is_dir() and not sessions_root.is_symlink():
                target = ".gama/import/opencode/sessions-index.json"
                _item(items, "opencode", "sessions-index", sessions_root, target,
                      _action(root_path, target),
                      "index only; OpenCode session/DB contents are not read",
                      _json_preview(index))
        else:
            _source(sources, "opencode", "sessions", sessions_root)

    # Deduplicate targets globally (e.g. Claude + OpenCode skill with same name):
    # first item wins; later duplicates become explicit skips instead of double-writes.
    _seen_targets: dict[str, str] = {}
    _deduped: list[dict[str, Any]] = []
    for _it in items:
        _tgt = _it.get("target")
        _act = _it.get("action")
        if _tgt and _act != "skip":
            _key = str(_tgt).casefold()
            if _key in _seen_targets:
                _it = dict(_it)
                _it["action"] = "skip"
                _it["duplicate_of"] = _seen_targets[_key]
                _it["reason"] = "duplicate target already planned by %s" % _seen_targets[_key]
            else:
                _seen_targets[_key] = str(_it.get("tool") or "?")
        _deduped.append(_it)
    items = _deduped
    source_files = sorted({
        os.path.realpath(str(_it.get("source")))
        for _it in items
        if _it.get("preview") is None and _it.get("source")
        and Path(str(_it.get("source"))).is_file()
    })
    return {"ok": not errors, "dry_run": True, "generated_at": datetime.now(timezone.utc).isoformat(),
            "sources": sources, "items": items, "source_files": source_files,
            "warnings": warnings, "errors": errors}


def _validate_target(root: Path, target: str) -> Path:
    candidate = Path(target)
    if candidate.is_absolute() or any(part in ("", ".", "..") for part in candidate.parts):
        raise ValueError("unsafe target path")
    current = root
    for part in candidate.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("target path contains symlink")
    resolved = current.resolve(strict=False)
    if os.path.commonpath((str(root), str(resolved))) != str(root):
        raise ValueError("target escapes root")
    return current


def _content(item: dict[str, Any], allowed_roots=None, allowed_files=None) -> tuple[bytes, int]:
    preview = item.get("preview")
    if preview is not None:
        return (preview.encode("utf-8") if isinstance(preview, str) else json.dumps(preview, ensure_ascii=False, indent=2).encode("utf-8"), 0o600)
    source = Path(str(item["source"]))
    if not _safe_source(source) or not source.is_file() or source.is_symlink():
        raise ValueError("unsafe or unavailable source")
    _sr = os.path.realpath(str(source))
    if allowed_files is not None:
        if _sr not in allowed_files:
            raise ValueError("source is not the exact planned file")
    if allowed_roots is not None:
        _ok = False
        for _root in allowed_roots:
            _rr = os.path.realpath(str(_root))
            if _sr == _rr or _sr.startswith(_rr.rstrip(os.sep) + os.sep):
                _ok = True; break
        if not _ok:
            raise ValueError("source is not listed in plan sources")
    if source.stat().st_size > 8 * 1024 * 1024:
        raise ValueError("source file too large")
    return source.read_bytes(), 0o644


def apply_import(plan, root, overwrite=False) -> dict:
    """Apply only createable plan entries beneath *root*, atomically."""
    result = {"ok": True, "written": [], "skipped": [], "conflicts": [], "errors": []}
    root_path = Path(root).expanduser().resolve()
    if not isinstance(plan, dict) or plan.get("dry_run") is not True:
        result["ok"] = False
        result["errors"].append("expected a dry-run import plan")
        return result
    _allowed_roots = []
    for _sr in (plan.get("sources") or []):
        if isinstance(_sr, dict) and _sr.get("path"):
            _allowed_roots.append(str(_sr.get("path")))
    _allowed_files = None
    if "source_files" in plan:
        _allowed_files = {
            os.path.realpath(str(_sf))
            for _sf in (plan.get("source_files") or []) if str(_sf or "").strip()
        }
    for item in plan.get("items", []):
        if not isinstance(item, dict):
            result["ok"] = False
            result["errors"].append("invalid plan item")
            continue
        if item.get("action") == "skip" or not item.get("target"):
            result["skipped"].append(item.get("target") or item.get("source"))
            continue
        target = item.get("target")
        try:
            destination = _validate_target(root_path, target)
            if destination.exists() or destination.is_symlink():
                if not overwrite:
                    result["conflicts"].append(target)
                    result["ok"] = False
                    continue
            _roots = _allowed_roots if item.get("preview") is None else None
            _files = _allowed_files if item.get("preview") is None else None
            if item.get("preview") is None and not _roots:
                raise ValueError("missing allowed source roots")
            if item.get("preview") is None and _files is None:
                raise ValueError("missing allowed source files")
            data, mode = _content(item, _roots, _files)
            destination.parent.mkdir(parents=True, exist_ok=True)
            fd, temp_name = tempfile.mkstemp(prefix=".gama-import-", dir=str(destination.parent))
            try:
                os.fchmod(fd, mode)
                with os.fdopen(fd, "wb") as handle:
                    handle.write(data)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(temp_name, destination)
            finally:
                if os.path.exists(temp_name):
                    os.unlink(temp_name)
            result["written"].append(target)
        except Exception as exc:  # boundary API: report one bad item, continue safely
            result["ok"] = False
            result["errors"].append(f"{target}: {exc}")
    return result


def main(argv=None):
    """gama-import CLI: dry-run plan by default; --apply writes safely inside --root."""
    import argparse
    ap = argparse.ArgumentParser(prog="gama-import", description="GAMACODE import plan (dry-run default)")
    ap.add_argument("--root", default=".", help="project root (default .)")
    ap.add_argument("--home", default="~", help="home directory (default ~)")
    ap.add_argument("--no-sessions", action="store_true", help="skip session index scan")
    ap.add_argument("--max-files", type=int, default=200)
    ap.add_argument(
        "--from", dest="from_tool", default="all",
        help="source tool filter: all or comma-separated "
             "codex,claude,cline,gemini,pi,open-interpreter,opencode (default all)",
    )
    ap.add_argument("--apply", action="store_true", help="apply create actions (default: dry-run only)")
    ap.add_argument("--overwrite", action="store_true", help="with --apply, overwrite existing files")
    ap.add_argument("--json", action="store_true", help="machine-readable JSON output")
    a = ap.parse_args(argv)
    plan = plan_import(root=a.root, home=a.home, include_sessions=not a.no_sessions,
                       max_files=a.max_files, from_tool=a.from_tool)
    out = dict(plan)
    if a.apply:
        out["apply"] = apply_import(plan, a.root, overwrite=bool(a.overwrite))
    if a.json:
        print(json.dumps(out, ensure_ascii=False, indent=1))
    else:
        print("gama-import %s | sources=%d items=%d warnings=%d errors=%d" % (
            "APPLIED" if a.apply else "DRY-RUN", len(out.get("sources") or []),
            len(out.get("items") or []), len(out.get("warnings") or []), len(out.get("errors") or [])))
        for it in (out.get("items") or [])[:80]:
            print("  %-9s %-7s %-18s -> %s" % (
                it.get("action"), it.get("tool"), it.get("kind"), it.get("target") or "-"))
        for w in (out.get("warnings") or [])[:20]:
            print("  WARN:", w)
        if a.apply:
            apres = out.get("apply") or {}
            print("written=%d conflicts=%d skipped=%d errors=%d" % (
                len(apres.get("written") or []), len(apres.get("conflicts") or []),
                len(apres.get("skipped") or []), len(apres.get("errors") or [])))
    return 0 if plan.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
