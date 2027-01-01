"""Extracted from gama_harness (_dev_bin) into gama_core.tools.dev_bin; live harness context resolved at call time."""


def _dev_bin(harness, cwd, name):
    """NATIVE_TOOLS_7_V1: local node_modules/.bin, global PATH, then npx --no-install (without network)."""
    h = harness
    _dev_have = h._dev_have
    os = h.os
    _loc = os.path.join(cwd, "node_modules", ".bin", name)
    if os.path.isfile(_loc) and os.access(_loc, os.X_OK):
        return [_loc]
    if _dev_have(name):
        return [name]
    if _dev_have("npx"):
        return ["npx", "--no-install", name]
    return []

