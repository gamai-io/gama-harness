"""Extracted from gama_harness (_task_targets) into gama_core.tools.task_targets; live harness context resolved at call time."""


def _task_targets(harness, text):
    """TASK_TARGETS_V1: files from the task; support "in /dir: a.txt, b.txt" (name without path).

    SAFE_TARGETS_V1 (2026-12-16, sister Claude P1-2): nearest directory (by position, not longest),
    never system dirs (/proc,/sys,/dev,/etc,/boot,/usr,...), extension allowlist for bare names.
    """
    h = harness
    _re = h._re
    os = h.os
    try:
        t = str(text or "")
        _BLACK = ("/proc", "/sys", "/dev", "/etc", "/boot", "/usr", "/bin", "/sbin", "/lib")
        _EXT = ("txt", "md", "json", "yaml", "yml", "py", "js", "ts", "html", "css", "csv", "log",
                "sh", "ini", "toml", "xml", "sql", "go", "rs", "java", "c", "h", "cpp", "php", "rb")
        def _ok(p):
            ap = os.path.abspath(p)
            return not any(ap == b or ap.startswith(b + "/") for b in _BLACK)
        abs_p = _re.findall(r"(/[\w./@+-]+\.[A-Za-z0-9]{1,8})", t)
        out = [x for x in abs_p if _ok(x) and not _re.search(r"(?i)(^|/)(test_|conftest)", x)]
        for m in _re.finditer(r"(?<![\w/.-])([\w.-]+)\.([A-Za-z0-9]{1,8})\b", t):
            _nm, _ex = m.group(1), m.group(2).lower()
            if _ex not in _EXT:
                continue
            _prefix = t[:m.start()]
            _ds = [d.group(1) for d in _re.finditer(r"(/[\w./@+-]+)", _prefix)]
            _ds = [d for d in _ds if _ok(d) and not _re.search(r"\.[A-Za-z0-9]{1,8}$", d)]
            if not _ds:
                continue
            cand = os.path.join(_ds[-1], _nm + "." + _ex)
            if cand not in out:
                out.append(cand)
        return out
    except Exception:
        return []

