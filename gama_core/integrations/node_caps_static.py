"""Extracted from gama_harness (node_caps_static) into gama_core.integrations.node_caps_static; live harness context resolved at call time."""


def node_caps_static(harness, node):
    h = harness
    NODE_OS = h.NODE_OS
    _AND_CAPS = h._AND_CAPS
    _LIN_CAPS = h._LIN_CAPS
    _WIN_CAPS = h._WIN_CAPS
    os_ = NODE_OS.get(node, "")
    if os_ == "windows":
        return _WIN_CAPS
    if os_ == "linux":
        return _LIN_CAPS
    if os_ == "android":
        return _AND_CAPS
    return []

