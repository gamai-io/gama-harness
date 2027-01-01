"""Extracted from gama_harness (gama_mention_expand); live harness context resolved at call time."""


def mention_expand(harness, text):
    """@git and @folder:<path> -> concrete context in the prompt (@file already exists via /files/search)."""
    h = harness
    WORKDIR = h.WORKDIR
    _nt_in_roots = h._nt_in_roots
    _re = h._re
    os = h.os
    subprocess = h.subprocess
    try:
        t = str(text or "")
        if "@" not in t:
            return t
        blocks = []
        if _re.search(r"(?<![\w.])@git\b", t):
            try:
                st = subprocess.run(["git", "-C", WORKDIR, "status", "--short"], capture_output=True, text=True, timeout=4)
                dt = subprocess.run(["git", "-C", WORKDIR, "diff", "--stat"], capture_output=True, text=True, timeout=4)
                _g = (st.stdout or "").strip()[:1500]
                _d = (dt.stdout or "").strip()[:1500]
                if _g or _d:
                    blocks.append("[@git status]\n" + _g + "\n[@git diff --stat]\n" + _d)
            except Exception:
                pass
        for m in _re.finditer(r"@(?:folder|dir):([^\s]+)", t):
            _raw = m.group(1).rstrip(".,;:!?)]}'\"")
            try:
                _raw = os.path.expanduser(_raw)
                if not os.path.isabs(_raw):
                    _raw = os.path.join(WORKDIR or os.getcwd(), _raw)
            except Exception:
                pass
            _p = _nt_in_roots(_raw) or ""  # MENTION_FOLDER_ROOTS_V1: enforce allowed roots
            if not _p or not os.path.isdir(_p):
                blocks.append("[@folder %s] ne postoji ili nije dozvoljen" % m.group(1))
                continue
            try:
                _names = []
                for _root, _dirs, _files in os.walk(_p):
                    _dirs[:] = [d for d in _dirs if not d.startswith(".") and d not in ("node_modules", "__pycache__", ".git")]
                    for _f in _files[:200]:
                        _names.append(os.path.relpath(os.path.join(_root, _f), _p))
                    if len(_names) >= 200:
                        break
                blocks.append("[@folder %s] %d fajlova:\n%s" % (_p, len(_names), "\n".join(sorted(_names)[:200])))
            except Exception:
                pass
        if not blocks:
            return t
        _ctx = "\n\n".join(blocks)[:6000]
        try:
            _budget = 6000 - len(t) - 2
        except Exception:
            _budget = len(_ctx)
        if _budget <= 0:
            return t
        return t + "\n\n" + _ctx[:min(6000, _budget)]
    except Exception:
        return text


