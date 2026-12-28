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
_SECRET_WORDS = re.compile(r"(?:password|token|api[_-]?key|secret|credential)", re.I)
_SECRET_VALUE = re.compile(
    r"(?:sk-[A-Za-z0-9._-]+|ghp_[A-Za-z0-9]+|github_pat_[A-Za-z0-9_]+|AKIA[0-9A-Z]{16}|xoxb-[A-Za-z0-9-]+)",
)
_REDACTED = "[REDACTED]"


def _redact(value: Any, key: str = "") -> Any:
    if isinstance(value, dict):
        return {str(k): _redact(v, str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact(v, key) for v in value]
    if isinstance(value, str):
        if _SECRET_WORDS.search(key):
            return _REDACTED
        return _SECRET_VALUE.sub(_REDACTED, value)
    return value


def _safe_source(path: Path) -> bool:
    """Return false without opening known secret files."""
    return path.name.lower() not in _SECRET_FILE_NAMES and path.suffix.lower() != ".env"


def _read_text(path: Path) -> str | None:
    if not _safe_source(path) or not path.is_file() or path.is_symlink():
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


def plan_import(root=None, home="~", include_sessions=True, max_files=200) -> dict:
    """Discover importable configuration and return a non-writing plan."""
    root_path = Path(root or os.getcwd()).expanduser().resolve()
    home_path = Path(home).expanduser().resolve()
    try:
        limit = max(0, int(max_files))
    except (TypeError, ValueError):
        limit = 200
    sources: list[dict[str, Any]] = []
    items: list[dict[str, Any]] = []
    warnings: list[str] = []
    errors: list[str] = []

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

    gemini = root_path / "GEMINI.md"
    extensions = root_path / ".gemini" / "extensions"
    _source(sources, "gemini", "instructions", gemini)
    _source(sources, "gemini", "extensions", extensions)
    if gemini.is_file():
        _item(items, "gemini", "instructions", gemini, None, "skip", "project instruction already belongs to the instruction stack")
    if extensions.is_dir():
        names = sorted(p.name for p in extensions.iterdir() if p.is_dir() and not p.is_symlink())
        _item(items, "gemini", "extensions-summary", extensions, ".gama/import/gemini/extensions-summary.json", _action(root_path, ".gama/import/gemini/extensions-summary.json"), "extension names only", _json_preview({"extensions": names}))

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

    for base in (root_path / ".agents" / "skills", home_path / ".agents" / "skills"):
        _source(sources, "open-interpreter", "skills", base)
        if base.is_dir():
            _item(items, "open-interpreter", "skills-report", base, None, "skip", "standard .agents/skills location; report only")

    for name in ("AGENTS.md", "CLAUDE.md"):
        path = root_path / name
        _source(sources, "project", "instructions", path)
        if path.is_file():
            _item(items, "project", "instructions", path, None, "skip", "project instruction already exists; not duplicated")

    return {"ok": not errors, "dry_run": True, "generated_at": datetime.now(timezone.utc).isoformat(),
            "sources": sources, "items": items, "warnings": warnings, "errors": errors}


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


def _content(item: dict[str, Any], allowed_roots=None) -> tuple[bytes, int]:
    preview = item.get("preview")
    if preview is not None:
        return (preview.encode("utf-8") if isinstance(preview, str) else json.dumps(preview, ensure_ascii=False, indent=2).encode("utf-8"), 0o600)
    source = Path(str(item["source"]))
    if not _safe_source(source) or not source.is_file() or source.is_symlink():
        raise ValueError("unsafe or unavailable source")
    if allowed_roots is not None:
        _sr = os.path.realpath(str(source))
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
                    continue
            _roots = _allowed_roots if item.get("preview") is None else None
            if item.get("preview") is None and not _roots:
                raise ValueError("missing allowed source roots")
            data, mode = _content(item, _roots)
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
    ap.add_argument("--apply", action="store_true", help="apply create actions (default: dry-run only)")
    ap.add_argument("--overwrite", action="store_true", help="with --apply, overwrite existing files")
    ap.add_argument("--json", action="store_true", help="machine-readable JSON output")
    a = ap.parse_args(argv)
    plan = plan_import(root=a.root, home=a.home, include_sessions=not a.no_sessions,
                       max_files=a.max_files)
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
