"""Extracted from gama_harness (_gen_direct_blocked) into gama_core.security.gen_direct_blocked; live harness context resolved at call time."""


def _gen_direct_blocked(harness, text=None):
    """W4 guard: GEN_DIRECT must not swallow file-writing tasks or honor nofast=false paths.

    Returns True when the request must go to the agent loop (with tools):
      - fastpath is explicitly off for this request (nofast=true / toolset),
      - text contains an absolute path with a file extension,
      - text contains a literal <fs_write>/<fs_edit>/... tool tag,
      - text clearly asks to write a file (verb + "fajl/datoteka").
    """
    h = harness
    _ABS_FILE_RE = h._ABS_FILE_RE
    _GEN_FILE_VERB_RE = h._GEN_FILE_VERB_RE
    _GEN_TOOL_TAG_RE = h._GEN_TOOL_TAG_RE
    _WIN_FILE_RE = h._WIN_FILE_RE
    _fastpath_off = h._fastpath_off
    _re = h._re
    try:
        if _fastpath_off():
            return True
    except Exception:
        pass
    _s = str(text or "")
    if not _s:
        return False
    try:
        if _GEN_TOOL_TAG_RE.search(_s):
            return True
        if _ABS_FILE_RE.search(_s) or _WIN_FILE_RE.search(_s):
            return True
        if _GEN_FILE_VERB_RE.search(_s):
            return True
    except Exception:
        return False
    return bool(_re.search(r"\b(gpu|vram|nvidia-smi|nvidia)\b", _s, _re.I))

