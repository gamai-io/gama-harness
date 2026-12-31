"""Extracted from gama_harness (gama_udiff_parse); live harness context resolved at call time."""


def udiff_parse(harness, patch):
    """Returns {relpath: [hunk]} — hunk={header, start, old:[lines], new:[lines]}."""
    h = harness
    _re = h._re
    files, cur, hunk = {}, None, None
    for raw in str(patch or "").splitlines(keepends=True):
        line = raw.rstrip("\r\n")
        if line.startswith("+++ "):
            p = line[4:].strip().split("\t")[0]
            if p in ("/dev/null", "nul"):
                cur = None
            else:
                p = p[2:] if p.startswith(("b/", "a/")) else p
                cur = p
                files.setdefault(cur, [])
            hunk = None
            continue
        if line.startswith("--- ") or line.startswith("diff --git") or line.startswith("index ") \
                or line.startswith("new file mode") or line.startswith("deleted file mode") \
                or line.startswith("similarity index") or line.startswith("rename ") \
                or line.startswith("\\ No newline"):
            continue
        if line.startswith("@@"):
            if cur is None:
                continue
            m = _re.match(r'^@@\s+-(\d+)(?:,(\d+))?\s+\+(\d+)(?:,(\d+))?\s+@@', line)
            if not m:
                hunk = None
                continue
            hunk = {"header": line[:120], "start": int(m.group(3) or 1),
                    "start_old": int(m.group(1) or 1), "old": [], "new": []}  # UDIFF_DRIFT_V1
            files[cur].append(hunk)
            continue
        if hunk is None:
            continue
        if line.startswith("+"):
            hunk["new"].append(raw[1:])
        elif line.startswith("-"):
            hunk["old"].append(raw[1:])
        elif line.startswith(" "):
            hunk["old"].append(raw[1:])
            hunk["new"].append(raw[1:])
    return {k: v for k, v in files.items() if v}


