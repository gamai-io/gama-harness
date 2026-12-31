"""Extracted from gama_harness (gama_slash_files); live harness context resolved at call time."""


def slash_files(harness):
    """Load custom commands from install/user/project directories (namespaced by subdir with ':')."""
    h = harness
    _SLASH_MAX_BYTES = h._SLASH_MAX_BYTES
    _SLASH_MAX_FILES = h._SLASH_MAX_FILES
    _slash_parse_md = h._slash_parse_md
    _slash_search_dirs = h._slash_search_dirs
    os = h.os
    re = h.re
    out = {}
    count = 0
    for source, base in _slash_search_dirs():
        if not base or not os.path.isdir(base):
            continue
        try:
            base_real = os.path.realpath(base)
            for root, dirs, files in os.walk(base):
                dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in ("__pycache__", "node_modules", ".git"))[:20]
                depth = os.path.relpath(root, base).count(os.sep) if os.path.relpath(root, base) != "." else 0
                if depth >= 2:
                    dirs[:] = []
                for fn in sorted(files):
                    if not fn.endswith(".md") or fn.startswith("."):
                        continue
                    if count >= _SLASH_MAX_FILES:
                        break
                    rel = os.path.relpath(os.path.join(root, fn), base)[:-3]
                    parts = [p for p in rel.split(os.sep) if p]
                    name = ":".join(parts)
                    if not re.match(r"^[A-Za-z0-9_.:-]{1,80}$", name) or name in out:
                        continue
                    fp = os.path.join(root, fn)
                    try:
                        if not os.path.isfile(fp):
                            continue
                        if os.path.commonpath([os.path.realpath(fp), base_real]) != base_real:
                            continue  # SLASH_NO_SYMLINK_ESCAPE_V1
                        if os.path.getsize(fp) > _SLASH_MAX_BYTES:
                            continue
                        with open(fp, encoding="utf-8", errors="replace") as f:
                            raw = f.read(_SLASH_MAX_BYTES + 1)
                    except Exception:
                        continue
                    if len(raw) > _SLASH_MAX_BYTES:
                        continue
                    desc, body, meta = _slash_parse_md(raw)
                    extra = {}
                    if meta.get("model"):
                        extra["model"] = meta["model"]
                    if meta.get("argument_hint"):
                        extra["argument_hint"] = meta["argument_hint"]
                    if meta.get("allowed-tools"):
                        extra["allowed_tools"] = meta["allowed-tools"]
                        extra["allowed_tools_list"] = [x.strip() for x in re.split(r"[,\s]+", meta["allowed-tools"]) if x.strip()][:40]
                    out[name] = {"name": name, "description": desc, "body": body,
                                 "source": source, "path": fp, **extra}
                    count += 1
        except Exception:
            continue
    return out


