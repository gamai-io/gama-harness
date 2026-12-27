#!/usr/bin/env python3
"""gama_interop: interop layer for instructions from other agent tools.

Reads AGENTS.md, CLAUDE.md, GEMINI.md, CLAUDE.local.md, .cursorrules,
.clinerules (file or .clinerules/*.md, max 20), .github/copilot-instructions.md,
README.md (first paragraph only) and docs/*.md (max 5) under the given root,
plus per-directory AGENTS.md/CLAUDE.md/GEMINI.md/CLAUDE.local.md in
subdirectories (depth <= 3, max 30 files). An optional top-of-file
"applies" glob comment (<!-- applies: src/**/*.py --> or # applies: ...) is
reported as metadata. Redacts secrets and returns a compact system prompt,
skills, precedence list and warnings.

Read-only, no network, never reads outside the root.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

VERSION = "1.0.0"
DEFAULT_MAX_CHARS = 20000
MAX_FILE_BYTES = 200_000
MAX_DOC_FILES = 5
MAX_SKILLS = 50
MAX_SKILL_NAME = 80
MAX_SKILL_DESC = 200
MAX_CLINE_FILES = 20
MAX_NESTED_FILES = 30
MAX_NESTED_DEPTH = 3

_FIXED_SOURCES = (
    "AGENTS.md",
    "CLAUDE.md",
    "GEMINI.md",
    "CLAUDE.local.md",
    ".cursorrules",
    ".clinerules",
    ".github/copilot-instructions.md",
    "README.md",
)
_NESTED_NAMES = ("AGENTS.md", "CLAUDE.md", "GEMINI.md", "CLAUDE.local.md")
_SKIP_DIRS = frozenset((".git", "node_modules", ".venv", "dist", "build"))
_APPLIES_RE = re.compile(
    r"^\s*(?:<!--\s*applies(?:[-_ ]to)?\s*:\s*(.+?)\s*-->"
    r"|#\s*applies(?:[-_ ]to)?\s*:\s*(.+?))\s*$",
    re.I,
)

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*$")
_BULLET_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.+?)\s*$")
_FENCE_RE = re.compile(r"^\s*```")
_SPLIT_RE = re.compile(r"\s+[\u2014\u2013-]\s+|\s*:\s+", re.UNICODE)

_SECRET_PATTERNS = (
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{10,}\b"), "[REDACTED:OPENAI_KEY]"),
    (re.compile(r"\bghp_[A-Za-z0-9]{10,}\b"), "[REDACTED:GITHUB_TOKEN]"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{10,}\b"), "[REDACTED:GITHUB_TOKEN]"),
    (re.compile(r"\bAKIA[0-9A-Z]{12,}\b"), "[REDACTED:AWS_KEY]"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{10,}\b"), "[REDACTED:SLACK_TOKEN]"),
)

_ASSIGN_SECRET_RE = re.compile(
    r"(?i)\b([A-Za-z0-9_.\-]*(?:password|passwd|pwd|secret|token|api[_-]?key|"
    r"private[_-]?key|access[_-]?key|client[_-]?secret)[A-Za-z0-9_.\-]*)"
    r"\s*[:=]\s*(['\"]?)(?!\[REDACTED)([^\s'\";,]{3,})\2"
)


def _redact(text: str) -> str:
    if not text:
        return text
    out = text
    for rx, repl in _SECRET_PATTERNS:
        out = rx.sub(repl, out)
    out = _ASSIGN_SECRET_RE.sub(lambda m: "%s=[REDACTED]" % m.group(1), out)
    return out


def _clean(text: str) -> str:
    t = text.strip().strip("|").strip()
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", t)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = t.replace("`", "")
    t = re.sub(r"\*\*(.+?)\*\*", r"\1", t)
    t = re.sub(r"(?<!\w)\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"\1", t)
    t = re.sub(r"\s+", " ", t)
    return t.strip()


def _real(path) -> Path:
    return Path(os.path.realpath(str(path)))


def _resolve_inside(root_real: Path, path: Path):
    try:
        rp = _real(path)
    except OSError:
        return None
    if rp == root_real or root_real in rp.parents:
        return rp
    return None


def _candidate_sources(root_real: Path, warnings=None):
    """Yield (rel, is_readme): root-level sources first, then nested ones."""
    if warnings is None:
        warnings = []
    for rel in _FIXED_SOURCES:
        if rel == ".clinerules":
            cl = _resolve_inside(root_real, root_real / ".clinerules")
            if cl is not None and cl.is_dir():
                try:
                    names = sorted(
                        e.name for e in cl.iterdir()
                        if e.suffix.lower() == ".md" and e.is_file()
                    )
                except OSError:
                    names = []
                if len(names) > MAX_CLINE_FILES:
                    warnings.append({
                        "kind": "too-many", "path": ".clinerules",
                        "detail": "%d files, limit %d" % (len(names), MAX_CLINE_FILES),
                    })
                for n in names[:MAX_CLINE_FILES]:
                    yield ".clinerules/%s" % n, False
                continue
        yield rel, rel == "README.md"
    safe_docs = _resolve_inside(root_real, root_real / "docs")
    if safe_docs is not None and safe_docs.is_dir():
        try:
            entries = sorted(safe_docs.iterdir(), key=lambda p: p.name)
        except OSError:
            entries = []
        count = 0
        for entry in entries:
            if count >= MAX_DOC_FILES:
                break
            if entry.suffix.lower() != ".md" or not entry.is_file():
                continue
            count += 1
            yield "docs/%s" % entry.name, False
    for rel in _nested_sources(root_real, warnings):
        yield rel, False


def _nested_sources(root_real: Path, warnings):
    found = []
    level = [(root_real, 0)]
    while level:
        nxt = []
        for d, depth in level:
            if depth >= MAX_NESTED_DEPTH:
                continue
            try:
                entries = sorted(d.iterdir(), key=lambda p: p.name)
            except OSError:
                continue
            for e in entries:
                if e.name in _SKIP_DIRS or e.is_symlink():
                    continue
                try:
                    if not e.is_dir():
                        continue
                except OSError:
                    continue
                if _resolve_inside(root_real, e) is None:
                    continue
                nxt.append((e, depth + 1))
                for name in _NESTED_NAMES:
                    if (e / name).is_file():
                        found.append((e / name).relative_to(root_real).as_posix())
        level = nxt
    if len(found) > MAX_NESTED_FILES:
        warnings.append({
            "kind": "too-many", "path": ".",
            "detail": "%d nested files, limit %d" % (len(found), MAX_NESTED_FILES),
        })
    return found[:MAX_NESTED_FILES]


def _parse_applies(text: str):
    seen = 0
    for line in text.splitlines():
        if not line.strip():
            continue
        seen += 1
        if seen > 3:
            break
        m = _APPLIES_RE.match(line)
        if m:
            raw = (m.group(1) or m.group(2) or "").strip()
            globs = [g.strip() for g in raw.split(",") if g.strip()]
            if globs:
                return globs
    return []


def _next_desc(lines, start: int) -> str:
    for j in range(start, min(start + 8, len(lines))):
        s = lines[j].strip()
        if not s:
            continue
        if _HEADING_RE.match(s) or _FENCE_RE.match(s):
            return ""
        m = _BULLET_RE.match(s)
        if m:
            s = m.group(1)
        return _clean(s)
    return ""


def _add_skill(skills, seen, name: str, desc: str, source: str) -> None:
    name = _clean(name)[:MAX_SKILL_NAME].strip()
    if not name or len(skills) >= MAX_SKILLS:
        return
    key = name.casefold()
    if key in seen:
        return
    seen.add(key)
    skills.append(
        {
            "name": name,
            "desc": _clean(desc)[:MAX_SKILL_DESC],
            "source": source,
        }
    )


def _extract_skills(text: str, source: str, skills, seen) -> None:
    lines = text.splitlines()
    current = ""
    in_fence = False
    for i, line in enumerate(lines):
        if _FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = _HEADING_RE.match(line)
        if m:
            title = _clean(m.group(2))
            current = title
            if title:
                _add_skill(skills, seen, title, _next_desc(lines, i + 1), source)
            continue
        b = _BULLET_RE.match(line)
        if b:
            body = _clean(b.group(1))
            if not body:
                continue
            parts = _SPLIT_RE.split(body, maxsplit=1)
            name = parts[0]
            desc = parts[1] if len(parts) > 1 else current
            _add_skill(skills, seen, name, desc, source)


def _first_paragraph(text: str) -> str:
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text.strip()) if b.strip()]
    for block in blocks:
        lines = [ln for ln in block.splitlines() if ln.strip()]
        if lines and all(_HEADING_RE.match(ln) for ln in lines):
            continue
        return block
    return blocks[0] if blocks else ""


def import_instructions(root, max_chars: int = DEFAULT_MAX_CHARS) -> dict:
    try:
        max_chars = int(max_chars)
    except (TypeError, ValueError):
        max_chars = DEFAULT_MAX_CHARS
    if max_chars < 0:
        max_chars = 0

    empty = {
        "ok": False,
        "sources": [],
        "system_prompt": "",
        "skills": [],
        "total_chars": 0,
        "precedence": [],
        "warnings": [],
    }
    root_p = Path(str(root)).expanduser()
    if not root_p.exists():
        empty["error"] = "root ne postoji"
        return empty
    root_real = _real(root_p)
    if not root_real.is_dir():
        empty["error"] = "root nije direktorij"
        return empty

    sources = []
    skills = []
    seen = set()
    chunks = []
    precedence = []
    warnings = []
    same_dir = {}

    for rel, is_readme in _candidate_sources(root_real, warnings):
        full = root_real / rel
        safe = _resolve_inside(root_real, full)
        if safe is None or not safe.is_file():
            continue
        try:
            st = safe.stat()
        except OSError:
            continue
        if st.st_size > MAX_FILE_BYTES:
            warnings.append({
                "kind": "oversize", "path": rel,
                "detail": "%d bytes > %d, skipped" % (st.st_size, MAX_FILE_BYTES),
            })
            continue
        try:
            raw = safe.read_bytes()
        except OSError:
            continue
        text = _redact(raw.decode("utf-8", "replace"))
        applies = _parse_applies(text)
        if is_readme:
            text = _first_paragraph(text)
        if not text.strip():
            continue
        scope = os.path.dirname(rel) or "."
        sources.append({"path": rel, "bytes": int(st.st_size)})
        precedence.append({
            "path": rel, "scope": scope, "depth": rel.count("/"),
            "bytes": int(st.st_size), "applies_to": applies,
        })
        if os.path.basename(rel) in ("AGENTS.md", "CLAUDE.md", "GEMINI.md"):
            same_dir.setdefault(scope, []).append((rel, text.strip()))
        _extract_skills(text, rel, skills, seen)
        chunks.append("## %s\n%s" % (rel, text.strip()))

    for scope in sorted(same_dir):
        items = same_dir[scope]
        if len(items) > 1 and len(set(t for _, t in items)) > 1:
            warnings.append({
                "kind": "conflict", "path": scope,
                "detail": "differing instructions in: " + ", ".join(r for r, _ in items),
            })

    prompt = "\n\n".join(chunks).strip()
    if len(prompt) > max_chars:
        prompt = prompt[:max_chars].rstrip()
        warnings.append({
            "kind": "oversize", "path": "system_prompt",
            "detail": "truncated to max_chars=%d" % max_chars,
        })

    return {
        "ok": bool(sources),
        "sources": sources,
        "system_prompt": prompt,
        "skills": skills,
        "total_chars": len(prompt),
        "precedence": precedence,
        "warnings": warnings,
    }


def to_prompt(ctx) -> str:
    if not isinstance(ctx, dict):
        return ""
    prompt = ctx.get("system_prompt") or ""
    if isinstance(prompt, str) and prompt.strip():
        return prompt.strip()
    lines = []
    for skill in ctx.get("skills") or []:
        if not isinstance(skill, dict):
            continue
        name = str(skill.get("name", "")).strip()
        desc = str(skill.get("desc", "")).strip()
        if not name:
            continue
        lines.append("- %s: %s" % (name, desc) if desc else "- %s" % name)
    if not lines:
        return ""
    return "SKILLS:\n" + "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gama_interop",
        description="Uvezi instrukcije drugih agent alata u jedan system prompt.",
    )
    parser.add_argument("root", help="korijen repozitorija")
    parser.add_argument(
        "--max-chars",
        type=int,
        default=DEFAULT_MAX_CHARS,
        help="maksimalna duzina system prompta (default %d)" % DEFAULT_MAX_CHARS,
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--json", action="store_true", help="ispisi pun JSON")
    group.add_argument("--prompt", action="store_true", help="ispisi system prompt")
    return parser


def main(argv=None) -> int:
    args = _build_parser().parse_args(argv)
    ctx = import_instructions(args.root, max_chars=args.max_chars)
    if args.json:
        print(json.dumps(ctx, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(to_prompt(ctx))
    return 0 if ctx.get("ok") else 3


if __name__ == "__main__":
    sys.exit(main())
