"""Extracted from gama_harness (_code_like) into gama_core.validation.code_like; live harness context resolved at call time."""


def _code_like(harness, text):
    """CODE_LIKE_V3: use TurnPlan for app/code artifacts (EN+BS), then fall back to structural signals."""
    h = harness
    _CODE_HARD_RE = h._CODE_HARD_RE
    _re = h._re
    re = h.re
    try:
        t = str(text or "")
        if not t.strip():
            return False
        try:
            import gama_turnplan as _TPl
            _pl = _TPl.classify(t)
            if _pl.get("artifact") in ("app", "code") or _pl.get("kind") == "code_fix":
                return True
            if _pl.get("kind") in ("question", "compare", "research") and _pl.get("artifact") in ("none", "doc", "mail", "ponuda"):
                # keep bench/folder issue heuristic fallback below only if explicit path+fix
                if not (re.search(r"(?i)(/tmp/|workspace|\bfolder\b|\brepo\b|ISSUE:)", t) and re.search(r"(?i)(fix|popravi|bug|pytest|test)", t)):
                    return False
        except Exception:
            pass
        _path = bool(_re.search(r"/\S+\.(?:py|js|ts|tsx|jsx|go|rs|java|rb|php|cs|c|cpp|h|sql|sh)\b", t))
        if not _path and _re.match(r"(?i)^\s*(objasni|obja\u0161ni|kako\s+(?:radi|funkcioni)|\u0161ta\s+je|sta\s+je|za\u0161to|zasto|uporedi|razlika|defini\u0161i|definisi)\b", t):
            return False
        if (_re.search(r"(?i)\b(docx|xlsx|pptx|pdf|word|excel|dokument\w*|tabel\w*|ponud\w*|predracun\w*|faktur\w*)\b", t)
                and not _path):
            return False
        if _CODE_HARD_RE.search(t):
            return True
        if _path and _re.search(r"(?i)(popravi|ispravi|izmijeni|izmeni|dodaj|refaktor\w*|napravi|implement\w*|test|pytest|pokreni)", t):
            return True
        # CODE_LIKE_BENCH_V1 (2026-12-06, dokaz 11143: _code_like=False -> CHAT_FIRST_TOOLS_V1
        # SWE-bench prompt is: "In folder /tmp/... fix bug ... ISSUE: ..." -- directory path
        # (without .py extension) + fix/bug/test = CODE task.
        if (_re.search(r"(?i)(u\s+folderu|in\s+(?:the\s+)?(?:folder|directory|repo)|/tmp/|workspace)\s*\S*", t)
                and _re.search(r"(?i)(popravi|ispravi|fix|bug|gre[sš]k|neuspje|test|pytest|failing|issue)", t)):
            return True
        if _re.search(r"(?i)\bISSUE:\s", t) and _re.search(r"(?i)(popravi|ispravi|fix|bug|test|pytest)", t):
            return True
        return False
    except Exception:
        return False

