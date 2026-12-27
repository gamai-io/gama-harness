"""Stdlib-only Cline-style memory bank and focus chain helpers."""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MEMORY_FILES = (
    "projectbrief.md",
    "activeContext.md",
    "systemPatterns.md",
    "techContext.md",
    "progress.md",
)
FOCUS_FILE = "focus-chain.md"
_SAFE_EXTRA = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*\.md$")
_SECRET_TOKEN = re.compile(
    r"(?:sk-[A-Za-z0-9_-]+|ghp_[A-Za-z0-9]+|github_pat_[A-Za-z0-9_]+|AKIA[0-9A-Z]{16}|xoxb-[A-Za-z0-9-]+)"
)
_ASSIGNMENT = re.compile(
    r"(?i)(\b(?:password|token|api_key)\b\s*[:=]\s*)([\"']?)([^\s,;\[\]}\)\"']+)\2"
)


def _redact(text: str) -> str:
    text = _SECRET_TOKEN.sub("[REDACTED]", text)
    return _ASSIGNMENT.sub(r"\1[REDACTED]", text)


def _root_path(root: os.PathLike[str] | str) -> Path:
    path = Path(root)
    if not path.is_absolute():
        path = Path.cwd() / path
    return path


def _not_symlink(path: Path, label: str) -> None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    if stat.S_ISLNK(info.st_mode):
        raise ValueError(f"{label} must not be a symlink")


def _bank_dir(root: os.PathLike[str] | str, create: bool = False) -> Path:
    base = _root_path(root)
    _not_symlink(base, "root")
    if not base.is_dir():
        raise ValueError("root must be an existing directory")
    gama = base / ".gama"
    bank = gama / "memory-bank"
    _not_symlink(gama, ".gama")
    _not_symlink(bank, "memory-bank")
    if create:
        gama.mkdir(exist_ok=True)
        _not_symlink(gama, ".gama")
        bank.mkdir(exist_ok=True)
        _not_symlink(bank, "memory-bank")
    if bank.exists() and not bank.is_dir():
        raise ValueError("memory-bank must be a directory")
    return bank


def _safe_file(bank: Path, name: str) -> Path:
    if name not in MEMORY_FILES and (not _SAFE_EXTRA.fullmatch(name) or ".." in name):
        raise ValueError("invalid memory-bank file name")
    path = bank / name
    _not_symlink(path, name)
    if path.exists() and not path.is_file():
        raise ValueError("memory-bank target must be a regular file")
    if path.parent != bank:
        raise ValueError("invalid memory-bank path")
    return path


def _atomic_write(path: Path, content: str) -> int:
    data = content.encode("utf-8")
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        return len(data)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def _result_error(exc: Exception) -> dict[str, Any]:
    return {"ok": False, "error": str(exc)}


def init_memory_bank(root: os.PathLike[str] | str, force: bool = False) -> dict[str, Any]:
    try:
        bank = _bank_dir(root, create=True)
        created: list[str] = []
        skipped: list[str] = []
        for name in MEMORY_FILES:
            path = _safe_file(bank, name)
            if path.exists() and not force:
                skipped.append(name)
                continue
            _atomic_write(path, f"# {name.removesuffix('.md')}\n\n")
            created.append(name)
        return {"ok": True, "root": str(_root_path(root)), "dir": str(bank), "created": created, "skipped": skipped}
    except (OSError, ValueError) as exc:
        return {"ok": False, "root": str(_root_path(root)), "dir": str(_root_path(root) / ".gama" / "memory-bank"), "created": [], "skipped": [], "error": str(exc)}


def read_memory_bank(root: os.PathLike[str] | str, max_chars: int = 6000) -> dict[str, Any]:
    try:
        if max_chars < 0:
            raise ValueError("max_chars must be non-negative")
        bank = _bank_dir(root)
        if not bank.exists():
            return {"ok": True, "exists": False, "files": [], "combined": "", "total_chars": 0}
        files: list[dict[str, Any]] = []
        sections: list[str] = []
        total = 0
        for name in MEMORY_FILES:
            path = _safe_file(bank, name)
            if not path.exists():
                continue
            text = _redact(path.read_text(encoding="utf-8"))
            total += len(text)
            files.append({"name": name, "chars": len(text), "preview": text[:500]})
            sections.append(f"## {name}\n\n{text}")
        combined = "\n\n".join(sections)[:max_chars]
        return {"ok": True, "exists": True, "files": files, "combined": combined, "total_chars": total}
    except (OSError, ValueError, UnicodeError) as exc:
        return {"ok": False, "exists": False, "files": [], "combined": "", "total_chars": 0, "error": str(exc)}


def update_memory_bank(root: os.PathLike[str] | str, name: str, content: str, mode: str = "replace") -> dict[str, Any]:
    try:
        if mode not in {"replace", "append"}:
            raise ValueError("mode must be 'replace' or 'append'")
        if not isinstance(content, str):
            raise ValueError("content must be a string")
        bank = _bank_dir(root, create=True)
        path = _safe_file(bank, name)
        new_content = _redact(content)
        if mode == "append" and path.exists():
            old = path.read_text(encoding="utf-8")
            stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
            new_content = old + f"\n\n## Update {stamp}\n\n" + new_content
        size = _atomic_write(path, new_content)
        return {"ok": True, "name": name, "path": str(path), "bytes": size}
    except (OSError, ValueError, UnicodeError) as exc:
        return {"ok": False, "name": name, "path": str(_root_path(root) / ".gama" / "memory-bank" / name), "bytes": 0, "error": str(exc)}


def set_focus(root: os.PathLike[str] | str, task: str, files: Iterable[str] | None = None, next_steps: Iterable[str] | None = None) -> dict[str, Any]:
    try:
        bank = _bank_dir(root, create=True)
        path = _safe_file(bank, FOCUS_FILE)
        file_lines = "\n".join(f"- {item}" for item in (files or [])) or "- None"
        step_lines = "\n".join(f"- {item}" for item in (next_steps or [])) or "- None"
        updated = datetime.now(timezone.utc).isoformat(timespec="seconds")
        text = f"# Focus Chain\n\n## Current Task\n{_redact(str(task)).strip()}\n\n## Files\n{_redact(file_lines)}\n\n## Next Steps\n{_redact(step_lines)}\n\n## Updated\n{updated}\n"
        size = _atomic_write(path, text)
        return {"ok": True, "path": str(path), "bytes": size}
    except (OSError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def get_focus(root: os.PathLike[str] | str) -> dict[str, Any]:
    empty = {"ok": True, "exists": False, "task": "", "files": [], "next_steps": [], "text": ""}
    try:
        bank = _bank_dir(root)
        if not bank.exists():
            return empty
        path = _safe_file(bank, FOCUS_FILE)
        if not path.exists():
            return empty
        text = _redact(path.read_text(encoding="utf-8"))
        sections: dict[str, str] = {}
        for match in re.finditer(r"^## (.+?)\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL):
            sections[match.group(1).strip()] = match.group(2).strip()
        def bullets(value: str) -> list[str]:
            return [line[2:].strip() for line in value.splitlines() if line.startswith("- ") and line[2:].strip() != "None"]
        return {"ok": True, "exists": True, "task": sections.get("Current Task", ""), "files": bullets(sections.get("Files", "")), "next_steps": bullets(sections.get("Next Steps", "")), "text": text}
    except (OSError, ValueError, UnicodeError) as exc:
        return {"ok": False, "exists": False, "task": "", "files": [], "next_steps": [], "text": "", "error": str(exc)}


def prompt_block(root: os.PathLike[str] | str, max_chars: int = 6000) -> str:
    if max_chars <= 0:
        return ""
    memory = read_memory_bank(root, max_chars=max_chars)
    focus = get_focus(root)
    parts = []
    if memory.get("combined"):
        parts.append("# Memory Bank\n\n" + memory["combined"])
    if focus.get("exists") and focus.get("text"):
        parts.append("# Focus Chain\n\n" + focus["text"])
    return "\n\n".join(parts)[:max_chars]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Manage GAMA memory bank and focus chain")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("init"); p.add_argument("root"); p.add_argument("--force", action="store_true"); p.add_argument("--json", action="store_true")
    p = sub.add_parser("read"); p.add_argument("root"); p.add_argument("--max-chars", type=int, default=6000); p.add_argument("--json", action="store_true")
    p = sub.add_parser("update"); p.add_argument("root"); p.add_argument("name"); p.add_argument("content"); p.add_argument("--mode", choices=("replace", "append"), default="replace"); p.add_argument("--json", action="store_true")
    p = sub.add_parser("focus"); p.add_argument("root"); p.add_argument("--json", action="store_true")
    p = sub.add_parser("set-focus"); p.add_argument("root"); p.add_argument("task"); p.add_argument("--files", nargs="*"); p.add_argument("--next-steps", nargs="*"); p.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "init": result = init_memory_bank(args.root, args.force)
    elif args.command == "read": result = read_memory_bank(args.root, args.max_chars)
    elif args.command == "update": result = update_memory_bank(args.root, args.name, args.content, args.mode)
    elif args.command == "focus": result = get_focus(args.root)
    else: result = set_focus(args.root, args.task, args.files, args.next_steps)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
