"""Extracted from gama_harness (_mem_root) into gama_core.memory.mem_root; live harness context resolved at call time."""


def _mem_root(harness):
    """MEM_ROOT_V1: root zajednicke memorije; GAMA_MEMORY_ROOT za testove."""
    h = harness
    _GAMA_AGENTS_DIR = h._GAMA_AGENTS_DIR
    os = h.os
    try:
        return os.environ.get("GAMA_MEMORY_ROOT") or os.path.expanduser("~/.agents/memory")
    except Exception:
        return (_GAMA_AGENTS_DIR + "/memory")

