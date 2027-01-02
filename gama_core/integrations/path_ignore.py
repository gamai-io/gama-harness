"""Lightweight gitignore-aware filesystem walker (stdlib only).

Public API:
  parse_gitignore(path, base="") -> list of compiled IgnoreRule
  is_ignored(rel_path, is_dir, rules) -> bool (last matching rule wins)
  walk_files(root, exts=None, skip_dirs=None, max_files=0, use_gitignore=True)
      -> sorted list of absolute file paths

Paths are normalized to forward slashes relative to the repository root.
Nested .gitignore files are loaded during the walk and scoped to the
directory that contains them. Unreadable files/directories are skipped and
never raise.
"""
from __future__ import annotations

import fnmatch
import os
import re

_CACHE = {}


class IgnoreRule:
    """One compiled .gitignore rule."""

    __slots__ = (
        "pattern", "negated", "dir_only", "anchored", "base",
        "has_slash", "regex",
    )

    def __init__(self, pattern, negated, dir_only, anchored, base, has_slash, regex):
        self.pattern = pattern
        self.negated = negated
        self.dir_only = dir_only
        self.anchored = anchored
        self.base = base
        self.has_slash = has_slash
        self.regex = regex

    def __repr__(self):  # pragma: no cover - debug helper
        return "IgnoreRule(%r, negated=%r, dir_only=%r, base=%r)" % (
            self.pattern, self.negated, self.dir_only, self.base)


def _norm_rel(path):
    """Normalize a relative path to forward slashes without leading ./ or /."""
    p = str(path or "").replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    p = p.lstrip("/")
    while "//" in p:
        p = p.replace("//", "/")
    p = p.rstrip("/")
    return p


def _glob_to_re(pat):
    """Translate a gitignore glob (with **, *, ?, [...]) to a regex body."""
    out = []
    i = 0
    n = len(pat)
    while i < n:
        c = pat[i]
        if c == "*":
            if i + 1 < n and pat[i + 1] == "*":
                j = i
                while j < n and pat[j] == "*":
                    j += 1
                if j < n and pat[j] == "/":
                    out.append("(?:[^/]+/)*")
                    i = j + 1
                else:
                    out.append(".*")
                    i = j
            else:
                out.append("[^/]*")
                i += 1
        elif c == "?":
            out.append("[^/]")
            i += 1
        elif c == "[":
            j = i + 1
            if j < n and pat[j] in ("!", "^"):
                j += 1
            if j < n and pat[j] == "]":
                j += 1
            while j < n and pat[j] != "]":
                j += 1
            if j < n:
                token = pat[i:j + 1]
                try:
                    tr = fnmatch.translate(token)
                    if tr.startswith("(?s:") and tr.endswith(")\\Z"):
                        out.append(tr[4:-3])
                    elif tr.startswith("(?s:") and tr.endswith(r")\Z"):
                        out.append(tr[4:-3])
                    elif tr.endswith(r"\Z"):
                        out.append(re.escape(token))
                    else:
                        out.append(re.escape(token))
                except Exception:
                    out.append(re.escape(token))
                i = j + 1
            else:
                out.append(r"\[")
                i += 1
        elif c == "\\":
            if i + 1 < n:
                out.append(re.escape(pat[i + 1]))
                i += 2
            else:
                out.append(r"\\")
                i += 1
        else:
            out.append(re.escape(c))
            i += 1
    return "".join(out)


def _compile_pattern(pat, anchored):
    """Compile a rule pattern. Anchored/slash patterns match full relative
    paths; unanchored slash-free patterns match the basename at any depth."""
    has_slash = "/" in pat
    body = _glob_to_re(pat)
    try:
        # full-path match when the pattern is anchored or contains a slash;
        # otherwise match only the basename (handled in _rule_matches_path).
        if anchored or has_slash:
            return re.compile("^" + body + "$"), has_slash
        return re.compile("^" + body + "$"), has_slash
    except re.error:
        return re.compile("^" + re.escape(pat) + "$"), has_slash


def parse_gitignore(path, base=""):
    """Parse a .gitignore file into a list of compiled IgnoreRule objects.

    Rule syntax supported: blank/comment lines, `!` negation, trailing `/`
    for directory-only rules, leading `/` for anchored rules, `**`, `*`,
    `?` and character classes. Results are cached per (path, mtime, size,
    base) and a fresh list is returned so callers may append safely.
    """
    if not path:
        return []
    base_norm = _norm_rel(base)
    try:
        ap = os.path.abspath(str(path))
        st = os.stat(ap)
        key = (ap, st.st_mtime_ns, st.st_size, base_norm)
        cached = _CACHE.get(key)
        if cached is not None:
            return list(cached)
    except Exception:
        return []
    rules = []
    try:
        with open(ap, "r", encoding="utf-8", errors="replace") as fh:
            lines = fh.readlines()
    except Exception:
        return []
    for raw in lines:
        try:
            line = raw.rstrip("\r\n").rstrip()
            if not line:
                continue
            if line.startswith("#"):
                continue
            negated = False
            if line.startswith("!"):
                negated = True
                line = line[1:]
            elif line.startswith("\\#") or line.startswith("\\!"):
                line = line[1:]
            if not line:
                continue
            dir_only = line.endswith("/")
            if dir_only:
                line = line[:-1]
            if not line:
                continue
            anchored = line.startswith("/")
            if anchored:
                line = line[1:]
            if not line:
                continue
            regex, has_slash = _compile_pattern(line, anchored)
            rules.append(IgnoreRule(
                pattern=line,
                negated=negated,
                dir_only=dir_only,
                anchored=anchored,
                base=base_norm,
                has_slash=has_slash,
                regex=regex,
            ))
        except Exception:
            continue
    _CACHE[key] = rules
    return list(rules)


def _rule_matches_path(rule, rel_path, is_dir):
    if rule.dir_only and not is_dir:
        return False
    sub = rel_path
    base = rule.base
    if base:
        if sub == base:
            return False
        prefix = base + "/"
        if not sub.startswith(prefix):
            return False
        sub = sub[len(prefix):]
    if not sub:
        return False
    target = sub if (rule.anchored or rule.has_slash) else sub.rsplit("/", 1)[-1]
    try:
        return rule.regex.match(target) is not None
    except Exception:
        return False


def is_ignored(rel_path, is_dir, rules):
    """Evaluate rules in order; the last matching rule wins.

    A rule matching any ancestor directory (as a directory) also applies to
    the path beneath it, so files inside ignored directories are ignored.
    """
    rel = _norm_rel(rel_path)
    if not rel or not rules:
        return False
    candidates = []
    parts = rel.split("/")
    for i in range(1, len(parts)):
        candidates.append(("/".join(parts[:i]), True))
    candidates.append((rel, bool(is_dir)))
    ignored = False
    for rule in rules:
        try:
            for cpath, cis_dir in candidates:
                if _rule_matches_path(rule, cpath, cis_dir):
                    ignored = not rule.negated
                    break
        except Exception:
            continue
    return ignored


def clear_cache():
    """Clear the parsed .gitignore cache (useful in tests)."""
    _CACHE.clear()


def _load_rules(dir_abs, rel_dir, parent_rules):
    rules = list(parent_rules)
    gi = os.path.join(dir_abs, ".gitignore")
    try:
        if os.path.isfile(gi):
            rules.extend(parse_gitignore(gi, base=rel_dir))
    except Exception:
        pass
    return rules


def walk_files(root, exts=None, skip_dirs=None, max_files=0, use_gitignore=True,
               skip_hidden_dirs=True, skip_hidden_files=False, max_depth=None):
    """Walk `root` returning sorted absolute file paths.

    Respects .gitignore (including nested files and `!` negation), skips
    `skip_dirs` and hidden directories by default, skips `.gitignore` files
    themselves, and never raises on unreadable entries. `exts` filters by
    lowercase extension (e.g. (".py", ".md")). `max_files > 0` caps the
    result; 0 means unlimited.
    """
    try:
        root_abs = os.path.abspath(str(root))
    except Exception:
        return []
    try:
        if not os.path.isdir(root_abs):
            return []
    except Exception:
        return []
    skip = set(skip_dirs or ())
    ext_set = None
    if exts is not None:
        try:
            if isinstance(exts, str):
                exts = (exts,)
            ext_set = set()
            for e in exts:
                s = str(e).lower()
                if s and not s.startswith("."):
                    s = "." + s
                if s:
                    ext_set.add(s)
        except Exception:
            ext_set = None
    try:
        limit = max(0, int(max_files or 0))
    except Exception:
        limit = 0
    out = []
    stop = [False]

    def _rec(dir_abs, rel_dir, rules):
        if stop[0]:
            return
        if max_depth is not None and rel_dir and rel_dir.count("/") > int(max_depth):
            return
        try:
            entries = sorted(os.listdir(dir_abs))
        except Exception:
            return
        if use_gitignore:
            rules = _load_rules(dir_abs, rel_dir, rules)
        dirs = []
        files = []
        for name in entries:
            fp = os.path.join(dir_abs, name)
            rel = (rel_dir + "/" + name) if rel_dir else name
            try:
                isd = os.path.isdir(fp)
            except Exception:
                isd = False
            if isd:
                try:
                    if os.path.islink(fp):
                        continue
                except Exception:
                    continue
                if skip_hidden_dirs and name.startswith("."):
                    continue
                if name in skip:
                    continue
                if use_gitignore and is_ignored(rel, True, rules):
                    continue
                dirs.append((fp, rel))
            else:
                if name == ".gitignore":
                    continue
                if skip_hidden_files and name.startswith("."):
                    continue
                if use_gitignore and is_ignored(rel, False, rules):
                    continue
                if ext_set is not None:
                    ext = os.path.splitext(name)[1].lower()
                    if ext not in ext_set:
                        continue
                files.append(fp)
        for fp in files:
            if limit > 0 and len(out) >= limit:
                stop[0] = True
                return
            out.append(fp)
        for fp, rel in dirs:
            if stop[0]:
                return
            _rec(fp, rel, rules)

    try:
        _rec(root_abs, "", [])
    except Exception:
        pass
    out.sort()
    return out


def iter_files(root, exts=None, skip_dirs=None, max_files=0, use_gitignore=True):
    """Alias helper returning the same sorted list as walk_files."""
    return walk_files(
        root, exts=exts, skip_dirs=skip_dirs, max_files=max_files,
        use_gitignore=use_gitignore,
    )
